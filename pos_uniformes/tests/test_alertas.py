"""Alertas por Telegram: cola en la base, textos, vigilante y enganches."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from pos_uniformes.database.models import AlertaTelegram, CajaRetiro, LibretaCorte, LibretaVenta
from pos_uniformes.services import alertas_service as al

#: El vigilante también revisa el respaldo, que vive en el disco. Este archivo
#: no habla de respaldos, y sin esto cada test dependería de lo que haya en la
#: carpeta de la máquina que lo corre: pasaría en la tienda y fallaría aquí.
#: Los tests del respaldo lo vuelven a parchar con lo que les interesa.
_PARCHE_RESPALDO = None


def setUpModule() -> None:  # noqa: N802 — API de unittest
    global _PARCHE_RESPALDO
    from pos_uniformes.services.respaldos import respaldo_estado_service as est

    _PARCHE_RESPALDO = patch.object(
        est, "leer_estado",
        return_value=est.EstadoRespaldo(ultimo=datetime.now(timezone.utc), archivo=None),
    )
    _PARCHE_RESPALDO.start()


def tearDownModule() -> None:  # noqa: N802 — API de unittest
    if _PARCHE_RESPALDO is not None:
        _PARCHE_RESPALDO.stop()


def _sqlite(*tablas):
    engine = create_engine("sqlite://")
    for t in tablas:
        t.__table__.create(engine)
    return sessionmaker(bind=engine)


class ColaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.factory = _sqlite(AlertaTelegram)

    def test_encolar_y_enviar(self) -> None:
        with self.factory() as s:
            self.assertTrue(al.encolar(s, "uno"))
            self.assertTrue(al.encolar(s, "dos"))
            self.assertFalse(al.encolar(s, "   "))
            salidas = []
            # Un enviador de UN argumento tiene que seguir sirviendo: los
            # avisos sin teclado son casi todos (2026-10-08).
            self.assertEqual(al.enviar_pendientes(s, salidas.append), 2)
            self.assertEqual(salidas, ["uno", "dos"])
            self.assertEqual(al.pendientes(s), [])
            self.assertEqual(al.enviar_pendientes(s, salidas.append), 0)

    def test_sin_red_se_queda_pendiente_sin_gastar_intentos(self) -> None:
        """En un apagón de internet el bot da una vuelta cada 25-40 s: contar
        intentos ahí descartaba la alerta a los 3 minutos (2026-10-10)."""
        def falla(_t):
            raise OSError("sin red")

        with self.factory() as s:
            al.encolar(s, "uno")
            al.encolar(s, "dos")
            for _ in range(al.MAX_INTENTOS * 3):
                self.assertEqual(al.enviar_pendientes(s, falla), 0)
            pend = al.pendientes(s)
            self.assertEqual([p.texto for p in pend], ["uno", "dos"])
            self.assertEqual([p.intentos for p in pend], [0, 0])

    def test_si_telegram_rechaza_el_mensaje_si_se_cuenta_y_se_descarta(self) -> None:
        def rechaza(_t):
            raise RuntimeError("Telegram respondió: Bad Request: message is too long")

        with self.factory() as s:
            al.encolar(s, "uno")
            al.encolar(s, "dos")
            for _ in range(al.MAX_INTENTOS):
                al.enviar_pendientes(s, rechaza)
            self.assertEqual([p.texto for p in al.pendientes(s)], ["dos"])  # "uno" agotó intentos

    def test_una_alerta_atrasada_dice_de_cuando_es(self) -> None:
        salidas = []
        ahora = datetime(2026, 10, 10, 9, 0).astimezone()
        with self.factory() as s:
            al.encolar(s, "⏰ Ya cerró la tienda y no se ha hecho corte")
            vieja = al.pendientes(s)[0]
            vieja.created_at = datetime(2026, 10, 9, 18, 10).astimezone()
            al.encolar(s, "fresca")
            al.pendientes(s)[1].created_at = ahora - timedelta(minutes=5)
            s.commit()
            al.enviar_pendientes(s, salidas.append, ahora=ahora)
        self.assertEqual(salidas[0], "🕒 (de ayer 18:10) ⏰ Ya cerró la tienda y no se ha hecho corte")
        self.assertEqual(salidas[1], "fresca")

    def test_encolar_sin_tabla_no_rompe(self) -> None:
        factory = _sqlite()  # sin alerta_telegram
        with factory() as s:
            self.assertFalse(al.encolar(s, "x"))


class TextosTests(unittest.TestCase):
    def _corte(self, **extra):
        base = dict(
            creado_por="ENC-1", hasta=datetime(2026, 9, 9, 17, 31), created_at=None, monto_final=Decimal("13000.00"),
            reactivo_final=Decimal("11160.00"), retiros_pagos=Decimal("1390.00"), otros_retiros=Decimal("0"),
            monto_esperado=Decimal("13000.00"), nota=None,
        )
        base.update(extra)
        return SimpleNamespace(**base)

    def test_corte_encargado(self) -> None:
        pago = SimpleNamespace(employee_name="Ana López", employee_code="VEND-2", total=Decimal("1390.00"))
        t = al.texto_alerta_corte(self._corte(), Decimal("3230.00"), pagos=[pago])
        # Formato común (2026-11-20): encabezado con la hora y la venta arriba.
        self.assertEqual(t.splitlines()[0], "🧾 CORTE DE CAJA · mié 9 sep · 17:31")
        self.assertEqual(t.splitlines()[1], "💰 $3,230.00 de venta en efectivo")
        self.assertIn("Hecho por ENC-1", t)
        self.assertIn("Pagos $1,390.00", t)
        self.assertIn("💵 Ana: $1,390.00", t)
        self.assertIn("Se saca $1,840.00 · reactivo queda $11,160.00", t)
        self.assertNotIn("FALTARON", t)

    def test_corte_encargado_con_faltante(self) -> None:
        t = al.texto_alerta_corte(self._corte(creado_por="ENC-1", monto_final=Decimal("12900.00"), nota="cambio"), Decimal("3230.00"))
        self.assertIn("⚠️ FALTARON $100.00", t)
        self.assertIn("Nota: cambio", t)
        t2 = al.texto_alerta_corte(self._corte(creado_por="ENC-1", monto_final=Decimal("13010.00")), Decimal("0"))
        self.assertIn("Sobraron $10.00", t2)
        self.assertNotIn("⚠️", t2)

    def test_corte_del_dueno_muestra_ajuste_solo_a_daniel(self) -> None:
        # Su cifra es la oficial; en SU Telegram ve el real y el ajuste (no "faltaron").
        t = al.texto_alerta_corte(self._corte(creado_por="VEND-1", monto_final=Decimal("12900.00")), Decimal("3230.00"))
        self.assertNotIn("FALTARON", t)
        self.assertIn("Ajuste: real $13,000.00 → oficial $12,900.00 (−$100.00)", t)
        # Sin cambios: todo normal, ninguna línea extra.
        t2 = al.texto_alerta_corte(self._corte(creado_por="VEND-1"), Decimal("3230.00"))
        self.assertNotIn("Ajuste", t2)

    def test_retiro(self) -> None:
        r = SimpleNamespace(monto=Decimal("500"), motivo="Proveedor", creado_por="enc-1", created_at=datetime(2026, 9, 9, 12, 5))
        self.assertEqual(
            al.texto_alerta_retiro(r),
            "💸 RETIRO DEL CAJÓN · mié 9 sep · 12:05\n💰 $500.00 — Proveedor\n\nLo sacó ENC-1",
        )


def _venta(s, momento: datetime, monto="300", nombre="Ana López"):
    row = LibretaVenta(employee_code="VEND-2", employee_name=nombre, tipo="venta", piezas=1, monto_total=Decimal(monto), monto_neto=Decimal(monto), created_at=momento)
    s.add(row)
    s.commit()
    return row


def _corte_db(s, dia: date):
    s.add(LibretaCorte(fecha=dia, periodo_label="x", monto_final=Decimal("1"), creado_por="ENC-1", created_at=datetime.now().astimezone()))
    s.commit()


class VigilanteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.factory = _sqlite(LibretaVenta, LibretaCorte)
        self.lunes = date(2026, 9, 7)

    def test_primera_vuelta_no_reclama_lo_viejo(self) -> None:
        v = al.Vigilante()
        with self.factory() as s:
            _venta(s, datetime(2026, 9, 6, 22, 0))  # viejo, fuera de horario
            self.assertEqual(v.revisar(s, datetime(2026, 9, 7, 10, 0)), [])
            self.assertEqual(v.ultimo_id, 1)

    def test_movimiento_fuera_de_horario(self) -> None:
        v = al.Vigilante()
        with self.factory() as s:
            v.revisar(s, datetime(2026, 9, 7, 10, 0))
            _venta(s, datetime(2026, 9, 7, 12, 0))          # en horario
            _venta(s, datetime(2026, 9, 7, 18, 40), "450")  # lunes cierra 18:00
            textos = v.revisar(s, datetime(2026, 9, 7, 18, 41))
            fuera = [t for t in textos if "fuera de horario" in t]
            self.assertEqual(len(fuera), 1)
            # Formato común (2026-11-20): la cifra arriba, la hora y el horario abajo.
            self.assertIn("💰 $450.00 venta por Ana", fuera[0])
            self.assertIn("a las 18:40 (horario 09:00–18:00)", fuera[0])
            # también avisa el cierre sin corte (ese llega con botón: (texto, botones))
            self.assertTrue(any("no se ha hecho corte" in (t[0] if isinstance(t, tuple) else t) for t in textos))
            self.assertEqual(v.revisar(s, datetime(2026, 9, 7, 18, 42)), [])  # no repite
            _venta(s, datetime(2026, 9, 10, 17, 30), "80")  # jueves cierra 17:00
            self.assertIn("17:00)", v.revisar(s, datetime(2026, 9, 10, 17, 31))[0])

    def test_cierre_sin_corte_una_vez_al_dia(self) -> None:
        v = al.Vigilante()
        with self.factory() as s:
            v.revisar(s, datetime(2026, 9, 7, 10, 0))
            _venta(s, datetime(2026, 9, 7, 12, 0, tzinfo=timezone.utc) + timedelta(hours=0))
            self.assertEqual(v.revisar(s, datetime(2026, 9, 7, 18, 5)), [])   # todavía no (cierre + 10 min)
            textos = v.revisar(s, datetime(2026, 9, 7, 18, 12))
            self.assertEqual(len(textos), 1)
            # Llega con el botón de la propuesta en vez de «Manda /corte» (2026-11-20).
            texto, botones = textos[0]
            self.assertIn("Ya cerró la tienda (18:00) y hoy no se ha hecho corte", texto)
            self.assertIn('"cc:volver"', botones)
            self.assertNotIn("/corte", texto)
            self.assertEqual(v.revisar(s, datetime(2026, 9, 7, 19, 0)), [])   # ya avisó hoy

    def test_con_corte_o_sin_movimiento_no_avisa(self) -> None:
        with self.factory() as s:
            v = al.Vigilante()
            v.revisar(s, datetime(2026, 9, 7, 10, 0))
            self.assertEqual(v.revisar(s, datetime(2026, 9, 7, 18, 30)), [])  # sin movimientos hoy
            v2 = al.Vigilante()
            v2.revisar(s, datetime(2026, 9, 8, 10, 0))
            # A media mañana, NO a la hora real: corrida después del corte
            # (17:30), `now()` caía "fuera de horario" y el test explotaba
            # solo por la hora del reloj.
            _venta(s, datetime.combine(date.today(), datetime.min.time()).replace(hour=10).astimezone())
            _corte_db(s, date.today())
            self.assertEqual(v2.revisar(s, datetime.combine(date.today(), datetime.min.time()).replace(hour=23)), [])


class ProcesarTests(unittest.TestCase):
    def test_manda_cola_y_vigilante(self) -> None:
        factory = _sqlite(AlertaTelegram, LibretaVenta, LibretaCorte)
        with factory() as s:
            al.encolar(s, "pendiente")
        salidas = []

        def _enviar(texto, botones=""):
            salidas.append(texto)

        v = al.Vigilante(ultimo_id=0)
        with factory() as s:
            _venta(s, datetime(2026, 9, 7, 20, 0))
        with patch.object(al, "datetime", wraps=datetime) as dt:
            dt.now.return_value = datetime(2026, 9, 7, 20, 1).astimezone()
            n = al.procesar(factory, _enviar, v)
        self.assertEqual(n, 3)
        self.assertEqual(salidas[0], "pendiente")
        self.assertIn("fuera de horario", salidas[1])
        self.assertIn("no se ha hecho corte", salidas[2])

    def test_nunca_truena(self) -> None:
        def factory():
            raise RuntimeError("sin base")

        self.assertEqual(al.procesar(factory, lambda t: None, al.Vigilante()), 0)


class EnganchesTests(unittest.TestCase):
    def test_retiro_encola_alerta(self) -> None:
        from pos_uniformes.services.cajon.retiros_service import registrar_retiro

        factory = _sqlite(CajaRetiro, AlertaTelegram)
        with factory() as s:
            registrar_retiro(s, monto="500", motivo="Renta", creado_por="ENC-1")
            pend = al.pendientes(s)
            self.assertEqual(len(pend), 1)
            self.assertIn("$500.00 — Renta\n\nLo sacó ENC-1", pend[0].texto)

    def test_retiro_sin_tabla_de_alertas_sigue_funcionando(self) -> None:
        from pos_uniformes.services.cajon.retiros_service import registrar_retiro

        factory = _sqlite(CajaRetiro)
        with factory() as s:
            r = registrar_retiro(s, monto="20", motivo="Cambio", creado_por="VEND-1")
            self.assertEqual(r.monto, Decimal("20.00"))

    def test_cerrar_corte_encola_alerta(self) -> None:
        from pos_uniformes.services.cortes import corte_caja_service as caja

        estado = caja.EstadoCaja(
            desde=None, hasta=datetime(2026, 9, 9, 17, 30).astimezone(), reactivo=Decimal("11160.00"),
            resumen=caja.ResumenPeriodo(3, 5, Decimal("2000"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("2000.00")),
            pagos=Decimal("0.00"),
        )
        factory = _sqlite(LibretaCorte, AlertaTelegram)
        with factory() as s, patch.object(caja, "estado_caja", return_value=estado), patch.object(
            caja, "guardar_parametros", side_effect=lambda session, **k: session.commit()
        ), patch.object(caja, "pagos_registrados_del_periodo", return_value=[]):
            corte = caja.cerrar_corte(s, contado=Decimal("13100.00"), creado_por="VEND-1", reactivo_final=Decimal("11160.00"), ahora=estado.hasta)
            pend = al.pendientes(s)
            self.assertEqual(corte.monto_final, Decimal("13100.00"))
        self.assertEqual(len(pend), 1)
        self.assertTrue(pend[0].texto.startswith("🧾 CORTE DE CAJA · "))
        self.assertIn(" · 17:30\n", pend[0].texto)
        self.assertIn("Hecho por VEND-1", pend[0].texto)
        self.assertNotIn("FALTARON", pend[0].texto)
        self.assertIn("Ajuste: real $13,160.00 → oficial $13,100.00 (−$60.00)", pend[0].texto)
        self.assertEqual(corte.monto_esperado, Decimal("13160.00"))  # el real se guarda; solo Daniel lo ve


class BotIntegraTests(unittest.TestCase):
    def test_escuchar_manda_alertas_pendientes(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        factory = _sqlite(AlertaTelegram, LibretaVenta, LibretaCorte)
        with factory() as s:
            al.encolar(s, "🧾 corte")
        with patch("pos_uniformes.services.telegram.telegram_service._llamar", return_value={"result": []}), patch(
            "pos_uniformes.services.telegram.telegram_service.enviar_mensaje"
        ) as enviar:
            bot.escuchar(session_factory=factory, token="t", chat_id="123", una_vez=True)
        enviar.assert_called_once()
        self.assertEqual(enviar.call_args.args[0], "🧾 corte")
        self.assertEqual(enviar.call_args.kwargs["chat_id"], "123")


if __name__ == "__main__":
    unittest.main()


class ReiniciarElBotNoRepiteLosAvisosTests(unittest.TestCase):
    """Daniel recibió dos «el último respaldo es de hace 2 días» iguales a las
    14:42 (2026-10-10): el bot se reinició y el vigilante nuevo no sabía que
    el de antes ya había avisado. Reiniciar no es un día nuevo."""

    def _ahora(self):
        # Hora LOCAL de la tienda: antes de las 10 el vigilante no avisa.
        return datetime(2026, 10, 10, 14, 42).astimezone()

    def test_un_vigilante_nuevo_sabe_que_hoy_ya_se_aviso(self) -> None:
        from pos_uniformes.services.respaldos import respaldo_estado_service as est

        estado = SimpleNamespace(al_dia=False, dias=2)
        with patch.object(est, "leer_estado", return_value=estado), \
             patch.object(est, "texto_sin_respaldo", return_value="⚠️ viejo"):
            primero = al.Vigilante()
            self.assertEqual(len(primero._respaldo_viejo(self._ahora())), 1)
            # «Se reinicia el bot»: otro objeto, mismo día.
            segundo = al.Vigilante()
            self.assertEqual(segundo._respaldo_viejo(self._ahora()), [])
            # Al día siguiente vuelve a avisar.
            manana = self._ahora() + timedelta(days=1)
            self.assertEqual(len(segundo._respaldo_viejo(manana)), 1)

    def test_una_memoria_rota_no_tumba_al_vigilante(self) -> None:
        al.ruta_memoria().write_text("{esto no es json", encoding="utf-8")
        v = al.Vigilante()
        self.assertIsNone(v.dia_respaldo_avisado)


class ElVigilanteNoSeEngañaTests(unittest.TestCase):
    """Cuatro huecos vistos el 2026-10-10 en la auditoría del bot."""

    def _ahora(self):
        return datetime(2026, 10, 10, 14, 42).astimezone()

    def test_si_no_puede_leer_el_respaldo_lo_dice_en_vez_de_callarse(self) -> None:
        from pos_uniformes.services.respaldos import respaldo_estado_service as est

        with patch.object(est, "leer_estado", side_effect=OSError("carpeta inaccesible")):
            v = al.Vigilante()
            textos = v._respaldo_viejo(self._ahora())
        self.assertEqual(len(textos), 1)
        self.assertIn("No pude revisar el respaldo", textos[0])
        self.assertEqual(v._respaldo_viejo(self._ahora()), [])   # una vez al día

    def test_con_propuesta_de_hoy_no_se_repite_el_cierre_sin_corte(self) -> None:
        from pos_uniformes.services.cortes import corte_propuesta_service as prop

        v = al.Vigilante()
        session = MagicMock()
        session.scalar.side_effect = [0, 5]          # sin corte, con movimiento
        propuesta = prop.Propuesta(fecha=date(2026, 10, 10), momento=None, recordado=True, cancelado=False)
        with patch.object(prop, "leer", return_value=propuesta):
            noche = datetime(2026, 10, 10, 18, 20).astimezone()
            self.assertEqual(v._cierre_sin_corte(session, al._local(noche)), [])

    def test_sin_propuesta_el_cierre_sin_corte_sigue_avisando(self) -> None:
        from pos_uniformes.services.cortes import corte_propuesta_service as prop

        v = al.Vigilante()
        session = MagicMock()
        session.scalar.side_effect = [0, 5]
        with patch.object(prop, "leer", return_value=prop.Propuesta()):
            noche = datetime(2026, 10, 10, 18, 20).astimezone()
            self.assertEqual(len(v._cierre_sin_corte(session, al._local(noche))), 1)

    def test_el_ultimo_id_sobrevive_al_reinicio(self) -> None:
        v = al.Vigilante()
        session = MagicMock()
        session.scalar.return_value = 40
        self.assertEqual(v._movimientos_fuera_de_horario(session, al._local(self._ahora())), [])
        self.assertEqual(v.ultimo_id, 40)
        # «Se reinicia el bot»: el nuevo sigue desde el 40, no desde el máximo actual.
        v2 = al.Vigilante()
        self.assertEqual(v2.ultimo_id, 40)

    def test_si_la_base_no_contesta_la_siembra_de_pantallas_se_repite(self) -> None:
        from datetime import timezone

        v = al.Vigilante()
        muerto_hace = self._ahora() - timedelta(minutes=30)
        pantallas = [{"identificador": "k1", "nombre": "Kiosko 1", "online": False,
                      "ultimo_visto": muerto_hace.astimezone(timezone.utc)}]
        with patch("pos_uniformes.services.satelite_registry_service.listar_con_estado",
                   side_effect=RuntimeError("base dormida")):
            self.assertEqual(v._pantalla_apagada(object(), self._ahora()), [])
        with patch("pos_uniformes.services.satelite_registry_service.listar_con_estado",
                   return_value=pantallas):
            # Ya con la base: la siembra ve que k1 trabajó hoy y lleva 30 min
            # muerto → avisa (el reloj corre desde el último latido).
            textos = v._pantalla_apagada(object(), self._ahora())
        self.assertTrue(any("Kiosko 1" in t for t in textos), textos)


class LaTablaSeLimpiaSolaTests(unittest.TestCase):
    def test_las_enviadas_viejas_se_van_y_las_mudas_se_quedan(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from pos_uniformes.database.models import AlertaTelegram, Base

        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        with sessionmaker(engine)() as s:
            vieja = AlertaTelegram(texto="vieja", enviado_at=datetime.now().astimezone() - timedelta(days=40))
            fresca = AlertaTelegram(texto="fresca", enviado_at=datetime.now().astimezone() - timedelta(days=2))
            muda = AlertaTelegram(texto="muda", intentos=al.MAX_INTENTOS)
            s.add_all([vieja, fresca, muda])
            s.commit()
            self.assertEqual(al.limpiar_viejas(s), 1)
            self.assertEqual(sorted(a.texto for a in s.query(AlertaTelegram).all()), ["fresca", "muda"])
