"""Corte desde el celular con modificaciones: retirar menos y sin tarjeta."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pos_uniformes.services.cortes import corte_remoto_service as crs
from pos_uniformes.services.cortes.corte_caja_service import EstadoCaja, ResumenPeriodo

_HASTA = datetime(2026, 9, 9, 23, 30, tzinfo=timezone.utc)


def _estado(efectivo="7480", tarjeta="1200", pagos="0", retiros="0"):
    return EstadoCaja(
        desde=datetime(2026, 9, 9, 1, tzinfo=timezone.utc),
        hasta=_HASTA,
        reactivo=Decimal("1000.00"),
        resumen=ResumenPeriodo(
            11, 23, Decimal(efectivo), Decimal(tarjeta), Decimal("0"), Decimal("0"), Decimal(efectivo)
        ),
        pagos=Decimal(pagos),
        retiros=Decimal(retiros),
    )


class TicketConRetiroTests(unittest.TestCase):
    def _correr(self, *, retirar=None, sin_tarjeta=False, pagos_del_corte=(), retiros="0", entradas=()):
        estado = _estado(retiros=retiros)
        corte = SimpleNamespace(
            monto_final=Decimal("1000.00") + (retirar or Decimal("6480")),
            reactivo_final=Decimal("1000.00"),
            reactivo_inicial=Decimal("1000.00"),
            periodo_label="09/09", nota=None, created_at=_HASTA,
            retiros_pagos=Decimal("0"), otros_retiros=Decimal(retiros),
            operaciones=11, piezas=23, creado_por="VEND-1",
        )
        auto = SimpleNamespace(corte=corte, estado=estado, pagos=list(pagos_del_corte))
        datos = SimpleNamespace(por_empleada=[], tarjeta=Decimal("0.00"), tarjeta_ops=0, retiros=[])
        with patch.object(crs, "ResultadoCorte", crs.ResultadoCorte), patch(
            "pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado
        ), patch(
            "pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=[]
        ), patch(
            "pos_uniformes.services.cortes.corte_caja_service.cerrar_corte_automatico", return_value=auto
        ) as cerrar, patch(
            "pos_uniformes.services.cortes.corte_caja_service.operaciones_del_periodo", return_value=[]
        ), patch(
            "pos_uniformes.services.cortes.corte_caja_service.datos_ticket_encargado", return_value=datos
        ), patch(
            "pos_uniformes.services.libreta.libreta_service.marcar_privadas_del_periodo", return_value=2
        ) as ocultar, patch(
            "pos_uniformes.services.cortes.corte_ticket_texto_service.pagos_previos_del_periodo", return_value=[]
        ), patch(
            "pos_uniformes.services.cortes.corte_ticket_texto_service.texto_ticket_corte_encargado", return_value="TICKET"
        ) as ticket, patch(
            "pos_uniformes.services.trabajos.trabajos_service.enviar_ticket"
        ), patch(
            "pos_uniformes.services.cajon.entradas_service.entradas_del_periodo", return_value=list(entradas)
        ):
            resultado = crs.hacer_corte_y_avisar(
                MagicMock(), creado_por="VEND-1", ahora=_HASTA,
                retirar=retirar, sin_tarjeta=sin_tarjeta,
            )
        return resultado, ticket, cerrar, ocultar

    def test_sin_modificaciones_el_papel_lleva_la_venta_real(self) -> None:
        _r, ticket, cerrar, ocultar = self._correr()
        self.assertEqual(ticket.call_args.args[1], Decimal("7480"))
        self.assertIsNone(cerrar.call_args.kwargs["retirar"])
        ocultar.assert_not_called()

    def test_retirar_menos_cuadra_el_papel_con_esa_cifra(self) -> None:
        """venta declarada − pagos − lo que ya salió = lo que se retira."""
        pago = SimpleNamespace(total=Decimal("1304.00"), employee_name="Fanny", employee_code="VEND-4")
        _r, ticket, cerrar, _o = self._correr(
            retirar=Decimal("5000"), pagos_del_corte=[pago], retiros="300",
        )
        self.assertEqual(cerrar.call_args.kwargs["retirar"], Decimal("5000"))
        # 5000 + 1304 (pago) + 300 (ya salió) = 6604
        self.assertEqual(ticket.call_args.args[1], Decimal("6604.00"))

    def test_el_fondo_de_papa_sale_en_el_ticket_y_no_es_venta(self) -> None:
        """El ticket del corte del celular no traía las entradas; con /corte N
        además las contaba como venta (auditoría 2026-11-07)."""
        fondo = SimpleNamespace(monto=Decimal("1750"), motivo="Fondo de papá")
        pago = SimpleNamespace(total=Decimal("1304.00"), employee_name="Fanny", employee_code="VEND-4")
        resultado, ticket, _c, _o = self._correr(retirar=Decimal("5000"), pagos_del_corte=[pago], entradas=[fondo])
        self.assertEqual(ticket.call_args.kwargs["entradas"], [fondo])
        # 5000 + 1304 (pago) − 1750 (no es venta) = 4554
        self.assertEqual(ticket.call_args.args[1], Decimal("4554.00"))
        self.assertIn("Entró sin ser venta (Fondo de papá): +$1,750.00", resultado.mensaje)

    def test_el_mensaje_le_dice_a_daniel_cuanto_se_queda(self) -> None:
        resultado, _t, _c, _o = self._correr(retirar=Decimal("5000"))
        self.assertIn("El ticket dice venta", resultado.mensaje)
        self.assertIn("te quedas", resultado.mensaje)
        # El mensaje es solo para él: la venta real sigue ahí.
        self.assertIn("7,480.00", resultado.mensaje)

    def test_sintarjeta_oculta_los_cobros_del_periodo(self) -> None:
        resultado, _t, _c, ocultar = self._correr(sin_tarjeta=True)
        ocultar.assert_called_once()
        self.assertEqual(ocultar.call_args.kwargs["creado_por"], "VEND-1")
        self.assertIn("no salieron en el ticket", resultado.mensaje)


if __name__ == "__main__":
    unittest.main()


class ElCorteSeGuardaAntesDelPapelTests(unittest.TestCase):
    """El commit del corte iba después de encolar el ticket: si encolar
    fallaba, rollback, y el celular ya había dicho «Corte hecho» con un corte
    que no existía (2026-10-10)."""

    def _correr(self, *, enviar, retiros_error=None):
        estado = _estado()
        corte = SimpleNamespace(
            monto_final=Decimal("7480.00"), reactivo_final=Decimal("1000.00"),
            reactivo_inicial=Decimal("1000.00"), periodo_label="09/09", nota=None,
            created_at=_HASTA, retiros_pagos=Decimal("0"), otros_retiros=Decimal("0"),
            operaciones=11, piezas=23, creado_por="VEND-1",
        )
        auto = SimpleNamespace(corte=corte, estado=estado, pagos=[])
        datos = SimpleNamespace(por_empleada=[], tarjeta=Decimal("0.00"), tarjeta_ops=0, retiros=[])
        manager = MagicMock()
        session = manager.session
        with patch("pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado), \
             patch("pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_caja_service.cerrar_corte_automatico", return_value=auto), \
             patch("pos_uniformes.services.cortes.corte_caja_service.operaciones_del_periodo", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_caja_service.datos_ticket_encargado", return_value=datos), \
             patch("pos_uniformes.services.cortes.corte_caja_service.cargar_parametros", return_value=SimpleNamespace(ocultar_tarjeta=False)), \
             patch("pos_uniformes.services.cajon.retiros_service.retiros_del_periodo", return_value=[], side_effect=retiros_error), \
             patch("pos_uniformes.services.cajon.entradas_service.entradas_del_periodo", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_ticket_texto_service.pagos_previos_del_periodo", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_ticket_texto_service.texto_ticket_corte_encargado", return_value="TICKET"), \
             patch("pos_uniformes.services.trabajos.trabajos_service.enviar_corte", manager.enviar):
            manager.enviar.side_effect = enviar
            resultado = crs.hacer_corte_y_avisar(session, creado_por="VEND-1", ahora=_HASTA)
        return resultado, manager

    def test_el_commit_del_corte_va_antes_de_encolar_el_ticket(self) -> None:
        resultado, manager = self._correr(enviar=None)
        nombres = [c[0] for c in manager.mock_calls]
        self.assertIn("session.commit", nombres)
        self.assertLess(nombres.index("session.commit"), nombres.index("enviar"))
        self.assertTrue(resultado.impreso)

    def test_si_encolar_falla_el_corte_ya_quedo_y_el_mensaje_lo_dice(self) -> None:
        resultado, manager = self._correr(enviar=RuntimeError("sin impresora"))
        nombres = [c[0] for c in manager.mock_calls]
        self.assertLess(nombres.index("session.commit"), nombres.index("enviar"))
        self.assertTrue(resultado.hecho)
        self.assertFalse(resultado.impreso)
        self.assertIn("quedó guardado", resultado.mensaje)

    def test_sin_retiros_no_sale_un_papel_incompleto(self) -> None:
        """Revisión de deuda, 2026-11-12: si no se leían los retiros, el papel
        salía sin ellos, como si no hubiera habido."""
        resultado, manager = self._correr(enviar=None, retiros_error=RuntimeError("se cayó la red"))
        manager.enviar.assert_not_called()
        self.assertTrue(resultado.hecho)
        self.assertFalse(resultado.impreso)
        self.assertIn("no se pudieron leer sus retiros o entradas", resultado.mensaje)
        self.assertIn("Reimprímelo desde 🧾 Cortes", resultado.mensaje)


class NoSeRetiraMasDeLoQueHayTests(unittest.TestCase):
    def test_un_dedo_de_mas_no_cierra_el_corte(self) -> None:
        """«/corte 50000» cerraba un corte con más dinero del que había y el
        ticket declaraba venta inflada (2026-10-10)."""
        estado = _estado()
        with patch("pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado), \
             patch("pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_caja_service.cerrar_corte_automatico") as cerrar, \
             patch("pos_uniformes.services.cortes.corte_caja_service.cargar_parametros", return_value=SimpleNamespace(ocultar_tarjeta=False)):
            r = crs.hacer_corte_y_avisar(MagicMock(), creado_por="VEND-1", ahora=_HASTA, retirar=Decimal("50000"))
        cerrar.assert_not_called()
        self.assertFalse(r.hecho)
        self.assertIn("No hay tanto en el cajón", r.mensaje)


    def _intentar(self, retirar, *, efectivo="4000", avisos=(), fondo=None):
        estado = EstadoCaja(
            desde=datetime(2026, 9, 9, 1, tzinfo=timezone.utc), hasta=_HASTA,
            reactivo=Decimal("2000.00"),
            resumen=ResumenPeriodo(5, 9, Decimal(efectivo), Decimal("0"), Decimal("0"), Decimal("0"), Decimal(efectivo)),
            pagos=Decimal("0"),
        )
        with patch("pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado), \
             patch("pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=list(avisos)), \
             patch("pos_uniformes.services.cortes.corte_caja_service.ultimo_corte", return_value=None), \
             patch("pos_uniformes.services.cortes.corte_caja_service.cerrar_corte_automatico") as cerrar, \
             patch("pos_uniformes.services.cortes.corte_caja_service.cargar_parametros", return_value=SimpleNamespace(ocultar_tarjeta=False)):
            cerrar.side_effect = RuntimeError("lo dejó pasar")
            try:
                r = crs.hacer_corte_y_avisar(MagicMock(), creado_por="VEND-1", ahora=_HASTA,
                                             retirar=Decimal(retirar), fondo=fondo)
            except RuntimeError:
                return None
        return r

    def test_el_fondo_y_la_nomina_de_hoy_no_se_pueden_sacar(self) -> None:
        """Fondo $2,000, efectivo $4,000, nómina de hoy $1,400: «/corte 5500»
        pasaba (5,500 ≤ 6,000) y declaraba una venta de $6,900 (auditoría
        2026-11-07). Lo más que se puede sacar es 4,000 − 1,400 = $2,600."""
        nomina = [SimpleNamespace(employee_name="Fanny Ruiz", total_estimado=Decimal("1400"))]
        r = self._intentar("5500", avisos=nomina)
        self.assertIsNotNone(r)
        self.assertFalse(r.hecho)
        self.assertIn("lo más que se puede sacar es $2,600.00", r.mensaje)
        self.assertIn("pagos de hoy $1,400.00", r.mensaje)
        self.assertIsNone(self._intentar("2600", avisos=nomina))   # justo lo que hay: pasa

    def test_dejar_menos_fondo_deja_sacar_mas(self) -> None:
        self.assertIsNone(self._intentar("5000", fondo=Decimal("1000")))   # 6,000 − 1,000
        self.assertFalse(self._intentar("5001", fondo=Decimal("1000")).hecho)


class DosCortesElMismoDiaTests(unittest.TestCase):
    def _correr(self, nota=None, hace=timedelta(minutes=5)):
        estado = _estado()
        previo = SimpleNamespace(fecha=_HASTA.date(), created_at=_HASTA - hace, hasta=_HASTA - hace)
        with patch("pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado), \
             patch("pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=[]), \
             patch("pos_uniformes.services.cortes.corte_caja_service.ultimo_corte", return_value=previo), \
             patch("pos_uniformes.services.cortes.corte_caja_service.cerrar_corte_automatico") as cerrar, \
             patch("pos_uniformes.services.cortes.corte_caja_service.cargar_parametros", return_value=SimpleNamespace(ocultar_tarjeta=False)):
            cerrar.side_effect = RuntimeError("hasta aquí")   # si llega, es que lo dejó pasar
            try:
                r = crs.hacer_corte_y_avisar(MagicMock(), creado_por="VEND-1", ahora=_HASTA, nota=nota)
            except RuntimeError:
                return "paso"
        return r

    def test_el_segundo_del_dia_se_detiene(self) -> None:
        """Dos toques con una venta en medio hacían dos cortes (2026-10-10)."""
        r = self._correr()
        self.assertFalse(r.hecho)
        self.assertIn("ya hay un corte", r.mensaje)
        self.assertIn("/corte segundo", r.mensaje)

    def test_con_la_palabra_segundo_pasa(self) -> None:
        self.assertEqual(self._correr(nota="segundo"), "paso")

    def test_el_de_la_tarde_pasa_aunque_haya_uno_de_mediodia(self) -> None:
        """Con un corte a mediodía el de la tarde no se podía hacer: ningún
        botón manda «segundo» y el cierre automático fallaba (auditoría
        2026-11-07)."""
        self.assertEqual(self._correr(hace=timedelta(hours=5)), "paso")

    def test_a_la_media_hora_todavia_se_frena(self) -> None:
        self.assertFalse(self._correr(hace=timedelta(minutes=40)).hecho)
