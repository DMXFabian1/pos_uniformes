"""Centro de WhatsApp (2026-12-04): reglas para no molestar a las clientas.

Dany eligió 1 promoción cada 14 días y máximo 2 al mes por clienta; además,
40 promociones al día, de 10 a 19 h, solo a quien compró en 12 meses, y los
avisos de servicio (Monedero, apartados) aparte, uno al día por clienta.
"""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Apartado,
    Cliente,
    ClienteEvento,
    EstadoApartado,
    LibretaVenta,
    Monedero,
    MonederoMovimiento,
    RolUsuario,
    Usuario,
    WhatsappMensaje,
)
from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw

D = Decimal
UTC = timezone.utc
AHORA = datetime(2026, 12, 4, 18, 0, tzinfo=UTC)  # 12:00 en la tienda


class ReglasPurasTest(unittest.TestCase):
    def test_sin_promos_previas_puede(self):
        self.assertIsNone(cw.motivo_descanso([], AHORA))

    def test_14_dias_entre_promos(self):
        self.assertIsNotNone(cw.motivo_descanso([AHORA - timedelta(days=13)], AHORA))
        self.assertIsNone(cw.motivo_descanso([AHORA - timedelta(days=14)], AHORA))

    def test_maximo_dos_en_30_dias(self):
        previas = [AHORA - timedelta(days=29), AHORA - timedelta(days=15)]
        self.assertIn("2 promociones", cw.motivo_descanso(previas, AHORA))
        viejas = [AHORA - timedelta(days=45), AHORA - timedelta(days=15)]
        self.assertIsNone(cw.motivo_descanso(viejas, AHORA))

    def test_horario_de_la_tienda(self):
        self.assertTrue(cw.en_horario(AHORA))                                       # 12:00
        self.assertFalse(cw.en_horario(datetime(2026, 12, 4, 15, 59, tzinfo=UTC)))  # 9:59
        self.assertTrue(cw.en_horario(datetime(2026, 12, 4, 16, 0, tzinfo=UTC)))    # 10:00
        self.assertFalse(cw.en_horario(datetime(2026, 12, 5, 1, 0, tzinfo=UTC)))    # 19:00

    def test_armar_texto_pone_nombre_saldo_y_pie_una_vez(self):
        texto = cw.armar_texto("Hola {cliente}, tienes {monedero}.", nombre="GABRIELA ruiz", monedero=D("32.8"))
        self.assertTrue(texto.startswith("Hola Gabriela, tienes $32.80."))
        self.assertTrue(texto.endswith(cw.PIE_BAJA))
        dos = cw.armar_texto(texto, nombre="Gabriela")
        self.assertEqual(dos.count(cw.PIE_BAJA), 1)


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.admin = Usuario(username="admin", nombre_completo="Dueño", password_hash="x",
                             rol=RolUsuario.ADMIN, activo=True)
        self.cajero = Usuario(username="caja", nombre_completo="Caja", password_hash="x",
                              rol=RolUsuario.CAJERO, activo=True)
        self.s.add_all([self.admin, self.cajero])
        self.s.flush()
        self._n = 0

    def _clienta(self, nombre, telefono="4421234567", *, compro_hace_dias=10) -> Cliente:
        self._n += 1
        c = Cliente(codigo_cliente=f"CLI-{self._n:06d}", nombre=nombre, telefono=telefono)
        self.s.add(c)
        self.s.flush()
        if compro_hace_dias is not None:
            self.s.add(LibretaVenta(
                employee_code="VEND-2", employee_name="V", tipo="venta", monto_total=D("100"),
                monto_neto=D("100"), operacion_uuid=str(uuid.uuid4()), detalle=[], cliente_id=c.id,
                created_at=AHORA - timedelta(days=compro_hace_dias),
            ))
            self.s.flush()
        return c

    def _abono(self, cliente, monto="32.80", *, hace_dias=1, vence_en_dias=365) -> MonederoMovimiento:
        monedero = self.s.scalar(select(Monedero).where(Monedero.cliente_id == cliente.id))
        if monedero is None:
            monedero = Monedero(cliente_id=cliente.id, estado="activo")
            self.s.add(monedero)
            self.s.flush()
        mov = MonederoMovimiento(
            monedero_id=monedero.id, tipo="cashback", monto=D(monto), idempotency_key=str(uuid.uuid4()),
            expira_at=AHORA + timedelta(days=vence_en_dias), created_at=AHORA - timedelta(days=hace_dias),
        )
        self.s.add(mov)
        self.s.flush()
        return mov

    def _promo_enviada(self, cliente, hace_dias, *, estado=cw.ENVIADO, clave=None):
        return cw.registrar(
            self.s, telefono=cliente.telefono, tipo=cw.PROMOCION, clave=clave or f"campana:vieja{hace_dias}",
            estado=estado, usuario_id=self.admin.id, cliente_id=cliente.id,
            momento=AHORA - timedelta(days=hace_dias),
        )


class AudienciaTest(_Base):
    def test_quien_recibe_quien_descansa_y_quien_no_entra(self):
        ana = self._clienta("Ana", "4420000001")
        bety = self._clienta("Bety", "4420000002")
        self._promo_enviada(bety, hace_dias=5)
        baja = self._clienta("Carla", "4420000003")
        cw.marcar_baja(self.s, baja.id, usuario_id=self.admin.id, momento=AHORA)
        self._clienta("Dora", None)
        self._clienta("Eva", "4420000005", compro_hace_dias=400)
        self._clienta("Fany", "4420000006", compro_hace_dias=None)

        r = cw.audiencia(self.s, cw.Filtros(), AHORA)
        self.assertEqual([d.cliente_id for d in r.recibiran], [ana.id])
        self.assertEqual([d.cliente_id for d in r.descansan], [bety.id])
        self.assertEqual(r.bajas, 1)
        self.assertEqual(r.sin_telefono, 1)
        self.assertEqual(r.sin_compra_reciente, 2)

    def test_telefono_compartido_recibe_una_sola(self):
        self._clienta("Mamá Lupe", "4421111111")
        self._clienta("Lupe hija", "442 111 1111")
        r = cw.audiencia(self.s, cw.Filtros(), AHORA)
        self.assertEqual(len(r.recibiran), 1)

    def test_filtro_con_monedero(self):
        con = self._clienta("Con saldo", "4420000011")
        self._clienta("Sin saldo", "4420000012")
        self._abono(con)
        r = cw.audiencia(self.s, cw.Filtros(con_monedero=True), AHORA)
        self.assertEqual([d.cliente_id for d in r.recibiran], [con.id])
        self.assertEqual(r.recibiran[0].monedero, D("32.80"))

    def test_saltada_no_cuenta_como_promocion(self):
        ana = self._clienta("Ana", "4420000001")
        self._promo_enviada(ana, hace_dias=2, estado=cw.SALTADO)
        r = cw.audiencia(self.s, cw.Filtros(), AHORA)
        self.assertEqual([d.cliente_id for d in r.recibiran], [ana.id])


class CampanaTest(_Base):
    def _campana(self, **kw):
        return cw.crear_campana(self.s, nombre="Regreso a clases", texto="Hola {cliente}, tienes {monedero}.",
                                filtros=cw.Filtros(), usuario_id=self.admin.id, **kw)

    def test_solo_admin(self):
        with self.assertRaises(cw.CentroWhatsappError):
            cw.crear_campana(self.s, nombre="x", texto="y", filtros=cw.Filtros(), usuario_id=self.cajero.id)

    def test_enviar_una_la_quita_de_pendientes_y_la_pone_a_descansar(self):
        ana = self._clienta("Ana", "4420000001")
        bety = self._clienta("Bety", "4420000002")
        c = self._campana()
        avance = cw.pendientes_de_campana(self.s, c.id, AHORA)
        self.assertEqual(len(avance.pendientes), 2)
        primera = avance.pendientes[0]
        self.assertIsNone(cw.puede_enviar_promo(self.s, c.id, primera, AHORA))
        m = cw.registrar_promo(self.s, c, primera, estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertIn(cw.PIE_BAJA, m.texto)
        self.assertEqual(m.tipo, cw.PROMOCION)
        avance = cw.pendientes_de_campana(self.s, c.id, AHORA)
        self.assertEqual([d.cliente_id for d in avance.pendientes], [bety.id])
        self.assertEqual(avance.hechas, 1)
        self.assertEqual(avance.restantes_hoy, cw.REGLAS.max_promos_dia - 1)
        # Otra campaña al día siguiente: Ana descansa.
        otra = self._campana()
        siguiente = cw.pendientes_de_campana(self.s, otra.id, AHORA + timedelta(days=1))
        self.assertEqual([d.cliente_id for d in siguiente.pendientes], [bety.id])
        self.assertIsNotNone(cw.puede_enviar_promo(self.s, otra.id, primera, AHORA + timedelta(days=1)))
        del ana

    def test_marcar_dos_veces_no_duplica(self):
        self._clienta("Ana", "4420000001")
        c = self._campana()
        d = cw.pendientes_de_campana(self.s, c.id, AHORA).pendientes[0]
        a = cw.registrar_promo(self.s, c, d, estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        b = cw.registrar_promo(self.s, c, d, estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertEqual(a.id, b.id)
        self.assertEqual(len(self.s.scalars(select(WhatsappMensaje)).all()), 1)

    def test_fuera_de_horario_y_tope_del_dia(self):
        self._clienta("Ana", "4420000001")
        self._clienta("Bety", "4420000002")
        c = self._campana()
        d = cw.pendientes_de_campana(self.s, c.id, AHORA).pendientes
        noche = datetime(2026, 12, 5, 3, 0, tzinfo=UTC)  # 21:00
        self.assertIn("10:00", cw.puede_enviar_promo(self.s, c.id, d[0], noche))
        reglas = cw.Reglas(max_promos_dia=1)
        cw.registrar_promo(self.s, c, d[0], estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertIn("Sigue mañana", cw.puede_enviar_promo(self.s, c.id, d[1], AHORA, reglas))

    def test_baja_a_media_campana(self):
        ana = self._clienta("Ana", "4420000001")
        c = self._campana()
        d = cw.pendientes_de_campana(self.s, c.id, AHORA).pendientes[0]
        cw.marcar_baja(self.s, ana.id, usuario_id=self.admin.id, momento=AHORA)
        self.assertIn("no recibir", cw.puede_enviar_promo(self.s, c.id, d, AHORA))
        self.assertEqual(cw.pendientes_de_campana(self.s, c.id, AHORA).pendientes, [])


class BajasTest(_Base):
    def test_marcar_y_quitar_dejan_bitacora(self):
        ana = self._clienta("Ana")
        cw.marcar_baja(self.s, ana.id, usuario_id=self.admin.id, momento=AHORA)
        self.assertIsNotNone(ana.whatsapp_baja_en)
        self.assertEqual([c.id for c in cw.bajas(self.s)], [ana.id])
        with self.assertRaises(cw.CentroWhatsappError):
            cw.quitar_baja(self.s, ana.id, usuario_id=self.admin.id, motivo="")
        cw.quitar_baja(self.s, ana.id, usuario_id=self.admin.id, motivo="Ella lo pidió")
        self.assertIsNone(ana.whatsapp_baja_en)
        tipos = [e.tipo for e in self.s.scalars(select(ClienteEvento).order_by(ClienteEvento.id)).all()]
        self.assertEqual(tipos, [cw.EVENTO_BAJA, cw.EVENTO_QUITAR_BAJA])

    def test_solo_admin(self):
        ana = self._clienta("Ana")
        with self.assertRaises(cw.CentroWhatsappError):
            cw.marcar_baja(self.s, ana.id, usuario_id=self.cajero.id)


class AvisosTest(_Base):
    def test_monedero_abonado_aparece_y_se_va_al_mandarlo(self):
        gaby = self._clienta("Gabriela Ruiz", "4420000026")
        self._abono(gaby, "32.80")
        avisos = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual(len(avisos), 1)
        aviso = avisos[0]
        self.assertEqual(aviso.tipo, cw.AVISO_MONEDERO_ABONO)
        self.assertIn("$32.80", aviso.texto)
        self.assertIn("Gabriela", aviso.texto)
        self.assertNotIn(cw.PIE_BAJA, aviso.texto)
        cw.registrar_aviso(self.s, aviso, estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA), [])

    def test_abono_viejo_no_se_avisa(self):
        gaby = self._clienta("Gabriela")
        self._abono(gaby, hace_dias=10)
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA), [])

    def test_varios_abonos_van_sumados_en_un_aviso(self):
        # Dany, 2026-12-06: «no sería mejor ir sumándolos?»
        xochitl = self._clienta("Xochitl Machuca", "4420000085")
        self._abono(xochitl, "13.45", hace_dias=2)
        self._abono(xochitl, "14.45", hace_dias=1)
        avisos = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual(len(avisos), 1)
        aviso = avisos[0]
        self.assertIsNone(aviso.pospuesto)
        self.assertIn("$27.90", aviso.texto)
        self.assertIn("$27.90 ($13.45 + $14.45)", aviso.descripcion)
        self.assertLessEqual(len(aviso.clave), 80)
        cw.registrar_aviso(self.s, aviso, estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA), [])
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA + timedelta(days=1)), [])
        # Un abono nuevo después sí avisa, solo con lo nuevo.
        self._abono(xochitl, "5", hace_dias=0)
        nuevo = cw.avisos_pendientes(self.s, AHORA + timedelta(days=1))
        self.assertEqual(len(nuevo), 1)
        self.assertIn("Monedero abonado $5.00", nuevo[0].descripcion)

    def test_saltar_el_aviso_sumado_salta_todos(self):
        gaby = self._clienta("Gabriela")
        self._abono(gaby, "10")
        self._abono(gaby, "20")
        aviso = cw.avisos_pendientes(self.s, AHORA)[0]
        cw.registrar_aviso(self.s, aviso, estado=cw.SALTADO, usuario_id=self.admin.id, momento=AHORA)
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA), [])

    def test_aviso_de_un_solo_abono_guarda_la_clave_de_siempre(self):
        gaby = self._clienta("Gabriela")
        mov = self._abono(gaby, "10")
        self.assertEqual(cw.avisos_pendientes(self.s, AHORA)[0].clave, f"monedero_abono:{mov.id}")

    def test_uno_al_dia_por_clienta(self):
        gaby = self._clienta("Gabriela")
        self._abono(gaby, "10")
        self._abono(gaby, "20", hace_dias=350, vence_en_dias=10)  # además, saldo por vencer
        avisos = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual([a.pospuesto is None for a in avisos], [True, False])
        with self.assertRaises(cw.CentroWhatsappError):
            cw.registrar_aviso(self.s, avisos[1], estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        cw.registrar_aviso(self.s, avisos[0], estado=cw.ENVIADO, usuario_id=self.admin.id, momento=AHORA)
        hoy = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual(len(hoy), 1)
        self.assertIn("mañana", hoy[0].pospuesto)
        manana = cw.avisos_pendientes(self.s, AHORA + timedelta(days=1))
        self.assertIsNone(manana[0].pospuesto)

    def test_la_baja_no_quita_los_avisos(self):
        gaby = self._clienta("Gabriela")
        self._abono(gaby)
        cw.marcar_baja(self.s, gaby.id, usuario_id=self.admin.id, momento=AHORA)
        self.assertEqual(len(cw.avisos_pendientes(self.s, AHORA)), 1)

    def test_monedero_por_vencer(self):
        rocio = self._clienta("Rocío")
        self._abono(rocio, "85", hace_dias=350, vence_en_dias=10)
        avisos = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual([a.tipo for a in avisos], [cw.AVISO_MONEDERO_VENCE])
        self.assertIn("$85.00", avisos[0].texto)

    def test_apartados_por_vencer_y_liquidados(self):
        eli = self._clienta("Eli Galván", "4420000099")
        self.s.add_all([
            Apartado(folio="A-118", cliente_id=eli.id, cliente_nombre="Eli Galván", estado=EstadoApartado.ACTIVO,
                     saldo_pendiente=D("420"), fecha_compromiso=AHORA + timedelta(days=2)),
            Apartado(folio="A-121", cliente_nombre="Laura M", cliente_telefono="4420000077",
                     estado=EstadoApartado.LIQUIDADO, liquidado_at=AHORA - timedelta(days=1)),
            Apartado(folio="A-050", cliente_nombre="Vieja", cliente_telefono="4420000066",
                     estado=EstadoApartado.LIQUIDADO, liquidado_at=AHORA - timedelta(days=90)),
            Apartado(folio="A-200", cliente_nombre="Lejos", cliente_telefono="4420000055",
                     estado=EstadoApartado.ACTIVO, fecha_compromiso=AHORA + timedelta(days=20)),
        ])
        self.s.flush()
        avisos = {a.tipo: a for a in cw.avisos_pendientes(self.s, AHORA)}
        self.assertEqual(set(avisos), {cw.AVISO_APARTADO_VENCE, cw.AVISO_APARTADO_LIQUIDADO})
        self.assertIn("A-118", avisos[cw.AVISO_APARTADO_VENCE].texto)
        self.assertIn("420.00", avisos[cw.AVISO_APARTADO_VENCE].texto)
        self.assertEqual(avisos[cw.AVISO_APARTADO_LIQUIDADO].telefono, "524420000077")


if __name__ == "__main__":
    unittest.main()


class ResumenTelegramTest(_Base):
    """Paso 1 (2026-12-05): lo del Centro de WhatsApp llega en el resumen diario."""

    def test_sin_nada_no_dice_nada(self):
        self._clienta("Ana", "4420000001")
        self.assertEqual(cw.texto_resumen(self.s, AHORA), "")
        self.assertEqual(cw.linea_avisos(self.s, AHORA), "")

    def test_cuenta_avisos_por_mandar_con_desglose(self):
        ana = self._clienta("Ana", "4420000001")
        bety = self._clienta("Bety", "4420000002")
        self._abono(ana)
        self._abono(bety)
        self._abono(bety, "10", hace_dias=350, vence_en_dias=10)  # segundo aviso de Bety: se pospone
        texto = cw.texto_resumen(self.s, AHORA)
        self.assertTrue(texto.startswith("📱 WHATSAPP"))
        self.assertIn("Por mandar: 2 avisos (2 Monedero abonado)", texto)
        self.assertIn("Para mañana: 1", texto)
        self.assertIn("2 avisos por mandar", cw.linea_avisos(self.s, AHORA))

    def test_lo_mandado_hoy_y_las_bajas(self):
        ana = self._clienta("Ana", "4420000001")
        bety = self._clienta("Bety", "4420000002")
        aviso = cw.avisos_pendientes(self.s, AHORA)
        self.assertEqual(aviso, [])
        self._promo_enviada(ana, hace_dias=0, clave="campana:hoy")
        cw.registrar(self.s, telefono=bety.telefono, tipo=cw.AVISO, clave="monedero_abono:999",
                     estado=cw.SALTADO, usuario_id=self.admin.id, cliente_id=bety.id, momento=AHORA)
        cw.marcar_baja(self.s, bety.id, usuario_id=self.admin.id, momento=AHORA)
        texto = cw.texto_resumen(self.s, AHORA)
        self.assertIn("Mandado hoy: 1 promo · saltados 1", texto)
        self.assertIn("Pidieron BAJA hoy: 1", texto)

    def test_campana_abierta_con_pendientes(self):
        self._clienta("Ana", "4420000001")
        cw.crear_campana(self.s, nombre="Regreso a clases", texto="Hola {cliente}",
                         filtros=cw.Filtros(), usuario_id=self.admin.id)
        self.assertIn("Campaña «Regreso a clases»: faltan 1", cw.texto_resumen(self.s, AHORA))


class HistorialDeClientaTest(_Base):
    """Paso 2 (2026-12-05, Dany: «solo haz lo del historial»): la ficha
    muestra qué se le ha mandado a la clienta."""

    def test_sin_mensajes_lista_vacia(self):
        ana = self._clienta("Ana", "4420000001")
        self.assertEqual(cw.historial_de_clienta(self.s, ana), [])

    def test_avisos_y_campanas_mas_reciente_primero(self):
        ana = self._clienta("Ana", "4420000001")
        campana = cw.crear_campana(self.s, nombre="Regreso a clases", texto="Hola {cliente}",
                                   filtros=cw.Filtros(), usuario_id=self.admin.id)
        cw.registrar(self.s, telefono=ana.telefono, tipo=cw.AVISO, clave="monedero_abono:1",
                     estado=cw.ENVIADO, usuario_id=self.admin.id, cliente_id=ana.id,
                     texto="Hola Ana,\n tu Monedero", momento=AHORA - timedelta(days=3))
        cw.registrar(self.s, telefono=ana.telefono, tipo=cw.PROMOCION, clave=f"campana:{campana.id}",
                     campana_id=campana.id, estado=cw.SALTADO, usuario_id=self.admin.id,
                     cliente_id=ana.id, momento=AHORA)
        h = cw.historial_de_clienta(self.s, ana)
        self.assertEqual([(m.tipo, m.que, m.estado) for m in h], [
            ("Promoción", "Campaña «Regreso a clases»", "Saltado"),
            ("Aviso", "Monedero abonado", "Enviado"),
        ])
        self.assertEqual(h[1].texto, "Hola Ana, tu Monedero")

    def test_telefono_compartido_se_ve_en_las_dos_fichas(self):
        mama = self._clienta("Mamá Lupe", "4421111111")
        hija = self._clienta("Lupe hija", "442 111 1111")
        cw.registrar(self.s, telefono=cw.normalizar_telefono(mama.telefono), tipo=cw.AVISO,
                     clave="apartado_liquidado:7", estado=cw.ENVIADO, usuario_id=self.admin.id,
                     cliente_id=mama.id, momento=AHORA)
        self.assertEqual(len(cw.historial_de_clienta(self.s, hija)), 1)
        self.assertEqual(cw.historial_de_clienta(self.s, hija)[0].que, "Apartado listo")


class GraciasCompraTest(_Base):
    """2026-12-06, Dany eligió «Gracias tras la compra»: aviso el día
    siguiente, salvo que la compra le haya abonado Monedero (ese aviso ya da
    las gracias) o que haya pedido BAJA."""

    def _gracias(self):
        return [a for a in cw.avisos_pendientes(self.s, AHORA) if a.tipo == cw.AVISO_GRACIAS_COMPRA]

    def test_compra_de_ayer_da_gracias_una_vez(self):
        ana = self._clienta("Ana", "4420000001", compro_hace_dias=1)
        self.s.add(LibretaVenta(employee_code="VEND-2", employee_name="V", tipo="venta", monto_total=D("50"),
                                monto_neto=D("50"), operacion_uuid=str(uuid.uuid4()), detalle=[],
                                cliente_id=ana.id, created_at=AHORA - timedelta(days=1, minutes=5)))
        self.s.flush()
        g = self._gracias()
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0].texto, "Hola Ana 👋, gracias por tu compra en MAXIMODA. Te recomendamos guardar "
                                     "tu ticket: lo necesitas para cualquier cambio de talla.")

    def test_compra_de_hoy_espera_a_manana_y_la_vieja_ya_no(self):
        self._clienta("Hoy", "4420000002", compro_hace_dias=0)
        self._clienta("Vieja", "4420000003", compro_hace_dias=5)
        self.assertEqual(self._gracias(), [])

    def test_si_la_compra_abono_monedero_no_repite(self):
        ana = self._clienta("Ana", "4420000001", compro_hace_dias=1)
        venta = self.s.scalar(select(LibretaVenta).where(LibretaVenta.cliente_id == ana.id))
        mov = self._abono(ana, hace_dias=1)
        mov.libreta_venta_id = venta.id
        self.s.flush()
        self.assertEqual(self._gracias(), [])

    def test_menciona_su_monedero_si_tiene_saldo(self):
        ana = self._clienta("Ana", "4420000001", compro_hace_dias=1)
        self._abono(ana, hace_dias=40)  # saldo de otra compra
        g = self._gracias()
        self.assertEqual(len(g), 1)
        self.assertTrue(g[0].texto.endswith("🎁 Tu Monedero MAXIMODA tiene $32.80 esperándote para tu próxima compra."))

    def test_baja_y_empleada_no(self):
        ana = self._clienta("Ana", "4420000001", compro_hace_dias=1)
        cw.marcar_baja(self.s, ana.id, usuario_id=self.admin.id, momento=AHORA)
        bety = self._clienta("Bety", "4420000002", compro_hace_dias=None)
        self.s.add(LibretaVenta(employee_code="VEND-2", employee_name="V", tipo="venta", monto_total=D("50"),
                                monto_neto=D("50"), operacion_uuid=str(uuid.uuid4()), detalle=[],
                                descuento_empleada=True, cliente_id=bety.id,
                                created_at=AHORA - timedelta(days=1)))
        self.s.flush()
        self.assertEqual(self._gracias(), [])

    def test_cuenta_como_su_aviso_del_dia(self):
        ana = self._clienta("Ana", "4420000001", compro_hace_dias=1)
        self._abono(ana, hace_dias=2)  # aviso de Monedero de otra compra: va primero
        avisos = [a for a in cw.avisos_pendientes(self.s, AHORA) if a.telefono == "524420000001" or a.cliente_id == ana.id]
        gracias = [a for a in avisos if a.tipo == cw.AVISO_GRACIAS_COMPRA]
        self.assertEqual(len(gracias), 1)
        self.assertIsNotNone(gracias[0].pospuesto)
