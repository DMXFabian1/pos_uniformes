"""Ligar desde la oficina una venta ya cobrada a un cliente (2026-12-04).

Caso real: la venta #2056 ($656, efectivo) se cobró a las 12:04:56 y la
clienta se dio de alta (Maximoda Club, 5 %) a las 12:05. Al ligarla debe
ganar $32.80 con el programa que tiene al ligar. Lo demás: lo que NO debe
pasar (ligar dos veces, ventas viejas, sin ser dueño, abonar doble).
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
    Cliente,
    ClienteEvento,
    LibretaVenta,
    MonederoMovimiento,
    RolUsuario,
    Usuario,
)
from pos_uniformes.services.fidelizacion import identificacion_cliente_service as ident
from pos_uniformes.services.fidelizacion import ligar_venta_service as lig
from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.tests._programa_de_prueba import inscribir, programa_de_prueba

D = Decimal
UTC = timezone.utc
VENTA = datetime(2026, 12, 4, 18, 4, 56, tzinfo=UTC)      # 12:04:56 en México
ALTA = VENTA + timedelta(seconds=30)                       # se registró después
AHORA = VENTA + timedelta(hours=1)


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.admin = Usuario(username="admin", nombre_completo="Dueño", password_hash="x",
                             rol=RolUsuario.ADMIN, activo=True)
        self.cajero = Usuario(username="caja", nombre_completo="Caja", password_hash="x",
                              rol=RolUsuario.CAJERO, activo=True)
        self.gaby = Cliente(codigo_cliente="CLI-000026", nombre="Gabriela")
        self.s.add_all([self.admin, self.cajero, self.gaby])
        self.s.flush()
        cfg = mon.guardar_config(self.s, tasa="5", habilitado=True, usuario_id=self.admin.id)
        cfg.vigente_desde = datetime(2020, 1, 1, tzinfo=UTC)
        self.club = programa_de_prueba(self.s, "5", clave="CLUB")
        inscribir(self.s, self.gaby.id, self.club, desde=ALTA)

    def _venta(self, total="656", *, cuando=VENTA, tipo="venta", **kw) -> LibretaVenta:
        v = LibretaVenta(
            employee_code="VEND-4", employee_name="Vend 4", tipo=tipo,
            monto_total=D(total), monto_neto=D(total), monto_monedero=D("0"),
            operacion_uuid=str(uuid.uuid4()), origen="kiosko", created_at=cuando, detalle=[], **kw,
        )
        self.s.add(v)
        self.s.flush()
        return v

    def _ligar(self, venta, cliente=None, *, usuario=None, motivo="Se registró después de cobrar"):
        return lig.ligar(self.s, venta_id=venta.id, cliente_id=(cliente or self.gaby).id,
                         usuario_id=(usuario or self.admin).id, motivo=motivo, momento=AHORA)


class CasoRealTest(_Base):
    def test_revisar_no_cambia_nada_y_dice_cuanto_gana(self):
        v = self._venta()
        r = lig.revisar(self.s, venta_id=v.id, cliente_id=self.gaby.id, momento=AHORA)
        self.assertEqual(r.cashback, D("32.80"))
        self.assertEqual(r.tasa, D("5"))
        self.assertIsNone(r.sin_monedero_por)
        self.assertIsNone(v.cliente_id)
        self.assertEqual(self.s.scalars(select(MonederoMovimiento)).all(), [])

    def test_ligar_pone_al_cliente_y_abona_su_monedero(self):
        v = self._venta()
        r = self._ligar(v)
        self.assertEqual(r.cashback, D("32.80"))
        self.assertEqual(v.cliente_id, self.gaby.id)
        self.assertEqual(v.cliente, "Gabriela")
        self.assertEqual(v.cliente_por, lig.CLIENTE_POR_OFICINA)
        self.assertEqual(v.calculo[lig.MARCA_LIGADA]["usuario_id"], self.admin.id)
        self.assertEqual(mon.resumen_cliente(self.s, self.gaby.id, AHORA).disponible, D("32.80"))
        # Vence a los 12 meses de abonado, como cualquier cashback.
        mov = self.s.get(MonederoMovimiento, r.movimiento_id)
        self.assertEqual(mon._con_zona(mov.expira_at), mon.vencimiento_de(AHORA))
        evento = self.s.scalars(select(ClienteEvento).where(ClienteEvento.tipo == lig.EVENTO_VENTA_LIGADA)).one()
        self.assertEqual(evento.detalle["libreta_venta_id"], v.id)
        self.assertEqual(evento.usuario_id, self.admin.id)

    def test_la_red_de_seguridad_no_abona_otra_vez(self):
        v = self._venta()
        self._ligar(v)
        self.assertEqual(mon.acreditar_faltantes(self.s, momento=AHORA), 0)
        self.assertEqual(len(self.s.scalars(select(MonederoMovimiento)).all()), 1)

    def test_con_tarjeta_gana_la_mitad_sin_comision(self):
        v = self._venta("1000", pago_tarjeta=True)
        r = self._ligar(v)
        # Base sin el 4.5 % de la terminal ($955) × 2.5 %.
        self.assertEqual(r.cashback, D("23.87"))

    def test_si_ya_era_cliente_el_dia_de_la_venta_usa_ese_programa(self):
        # Era Club el día de la venta y su membresía terminó después: gana
        # con el programa de ese día, no con el de hoy (ninguno).
        ana = Cliente(codigo_cliente="CLI-000001", nombre="Ana")
        self.s.add(ana)
        self.s.flush()
        inscribir(self.s, ana.id, self.club, hasta=VENTA + timedelta(minutes=10))
        r = self._ligar(self._venta("100"), ana)
        self.assertEqual(r.cashback, D("5.00"))


class LoQueNoSeDebeTest(_Base):
    def test_solo_el_dueno(self):
        v = self._venta()
        with self.assertRaises(mon.SinPermiso):
            self._ligar(v, usuario=self.cajero)
        self.assertIsNone(v.cliente_id)

    def test_motivo_obligatorio(self):
        with self.assertRaises(lig.NoSePuedeLigar):
            self._ligar(self._venta(), motivo=" ")

    def test_no_dos_veces(self):
        v = self._venta()
        self._ligar(v)
        with self.assertRaises(lig.NoSePuedeLigar):
            self._ligar(v)

    def test_solo_ventas(self):
        with self.assertRaises(lig.NoSePuedeLigar):
            self._ligar(self._venta(tipo="apartado"))

    def test_venta_vieja_no(self):
        v = self._venta(cuando=AHORA - timedelta(days=lig.PLAZO_DIAS + 1))
        with self.assertRaises(lig.NoSePuedeLigar):
            self._ligar(v)

    def test_cliente_archivado_no(self):
        self.gaby.archivado_en = AHORA
        with self.assertRaises(lig.NoSePuedeLigar):
            self._ligar(self._venta())

    def test_descuento_de_empleada_se_liga_pero_no_gana(self):
        v = self._venta(descuento_empleada=True)
        r = lig.revisar(self.s, venta_id=v.id, cliente_id=self.gaby.id, momento=AHORA)
        self.assertIn("empleada", r.sin_monedero_por)
        self.assertEqual(self._ligar(v).cashback, D("0"))
        self.assertEqual(v.cliente_id, self.gaby.id)

    def test_sin_programa_no_gana(self):
        bea = Cliente(codigo_cliente="CLI-000002", nombre="Bea")
        self.s.add(bea)
        self.s.flush()
        v = self._venta()
        r = lig.revisar(self.s, venta_id=v.id, cliente_id=bea.id, momento=AHORA)
        self.assertIsNotNone(r.sin_monedero_por)
        self.assertEqual(self._ligar(v, bea).cashback, D("0"))

    def test_lista_de_ventas_sin_cliente(self):
        a = self._venta()
        self._venta(cuando=AHORA - timedelta(days=lig.PLAZO_DIAS + 1))
        self._venta(tipo="apartado")
        self.assertEqual([v.id for v in lig.ventas_sin_cliente(self.s, momento=AHORA)], [a.id])
        self._ligar(a)
        self.assertEqual(lig.ventas_sin_cliente(self.s, momento=AHORA), [])


class DesdeLaLibretaTest(_Base):
    """«⭐ Ligar clienta» en la Libreta del kiosko: gafete del dueño (VEND-1)."""

    def test_el_dueno_liga_con_su_gafete(self):
        v = self._venta()
        r = lig.ligar_por_dueno(self.s, venta_id=v.id, cliente_id=self.gaby.id, actor="vend-1",
                                motivo="Desde la Libreta", momento=AHORA)
        self.assertEqual(r.cashback, D("32.80"))
        self.assertEqual(v.calculo[lig.MARCA_LIGADA]["donde"], "libreta")
        self.assertEqual(v.calculo[lig.MARCA_LIGADA]["employee_code"], "VEND-1")
        evento = self.s.scalars(select(ClienteEvento).where(ClienteEvento.tipo == lig.EVENTO_VENTA_LIGADA)).one()
        self.assertEqual(evento.employee_code, "VEND-1")
        self.assertIsNone(evento.usuario_id)

    def test_otra_empleada_no(self):
        v = self._venta()
        with self.assertRaises(mon.SinPermiso):
            lig.ligar_por_dueno(self.s, venta_id=v.id, cliente_id=self.gaby.id, actor="VEND-4",
                                motivo="Desde la Libreta", momento=AHORA)
        self.assertIsNone(v.cliente_id)

    def test_mismas_reglas_no_dos_veces(self):
        v = self._venta()
        self._ligar(v)
        with self.assertRaises(lig.NoSePuedeLigar):
            lig.ligar_por_dueno(self.s, venta_id=v.id, cliente_id=self.gaby.id, actor="VEND-1",
                                motivo="Desde la Libreta", momento=AHORA)


class AvisoPorWhatsappTest(_Base):
    """El mensaje que se abre en su WhatsApp al ligar (Dany eligió «un toque»)."""

    def test_mensaje_y_enlace(self):
        from pos_uniformes.services.fidelizacion import aviso_monedero_ligado as aviso

        self.gaby.telefono = "55 1234 7799"
        v = self._venta()
        r = self._ligar(v)
        listo = aviso.preparar(self.s, cliente_id=self.gaby.id, abono=r.cashback, venta_id=v.id)
        self.assertIn("¡Hola Gabriela!", listo.mensaje)
        self.assertIn("$32.80", listo.mensaje)
        self.assertIn("4 de diciembre", listo.mensaje)
        self.assertIn("CLI-000026", listo.mensaje)
        self.assertTrue(listo.url_web.startswith("https://web.whatsapp.com/send?phone=5512347799&text="))

    def test_sin_telefono_o_sin_abono_no_hay_aviso(self):
        from pos_uniformes.services.fidelizacion import aviso_monedero_ligado as aviso

        v = self._venta()
        r = self._ligar(v)
        self.assertIsNone(aviso.preparar(self.s, cliente_id=self.gaby.id, abono=r.cashback, venta_id=v.id))
        self.gaby.telefono = "5512347799"
        self.assertIsNone(aviso.preparar(self.s, cliente_id=self.gaby.id, abono=D("0"), venta_id=v.id))

    def test_queda_anotado_en_el_centro_y_ya_no_sale_pendiente(self):
        """Con el Centro de WhatsApp (PR #125): el aviso abierto al ligar queda
        en su historial con la clave de «Monedero abonado», una sola vez."""
        from pos_uniformes.database.models import WhatsappMensaje
        from pos_uniformes.services.fidelizacion import aviso_monedero_ligado as aviso
        from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw

        self.gaby.telefono = "5512347799"
        v = self._venta()
        r = self._ligar(v)
        clave = f"{cw.AVISO_MONEDERO_ABONO}:{r.movimiento_id}"
        pendientes = [a.clave for a in cw.avisos_pendientes(self.s, AHORA)]
        self.assertIn(clave, pendientes)

        listo = aviso.preparar(self.s, cliente_id=self.gaby.id, abono=r.cashback, venta_id=v.id)
        # Desde la Libreta no hay usuario del POS: firma el primer ADMIN.
        m = aviso.anotar_en_centro(self.s, listo, movimiento_id=r.movimiento_id)
        aviso.anotar_en_centro(self.s, listo, movimiento_id=r.movimiento_id, usuario_id=self.admin.id)
        self.assertEqual((m.clave, m.tipo, m.estado, m.usuario_id), (clave, cw.AVISO, cw.ENVIADO, self.admin.id))
        self.assertEqual(m.cliente_id, self.gaby.id)
        self.assertEqual(len(self.s.scalars(select(WhatsappMensaje)).all()), 1)
        self.assertNotIn(clave, [a.clave for a in cw.avisos_pendientes(self.s, AHORA)])

    def test_sin_movimiento_no_anota(self):
        from pos_uniformes.services.fidelizacion import aviso_monedero_ligado as aviso

        self.gaby.telefono = "5512347799"
        v = self._venta()
        r = self._ligar(v)
        listo = aviso.preparar(self.s, cliente_id=self.gaby.id, abono=r.cashback, venta_id=v.id)
        self.assertIsNone(aviso.anotar_en_centro(self.s, listo, movimiento_id=None))

    def test_abre_su_chat_y_limpia_el_portapapeles(self):
        import os
        from contextlib import contextmanager
        from unittest.mock import patch

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication

        from pos_uniformes.ui.helpers import libreta_ligar_clienta_helper as h

        AvisoPorWhatsappTest.app = QApplication.instance() or QApplication([])
        self.gaby.telefono = "5512347799"
        v = self._venta()
        r = self._ligar(v)
        QApplication.clipboard().setText("credencial vieja")

        @contextmanager
        def _sesion():
            yield self.s

        with patch("pos_uniformes.database.connection.get_session", _sesion), \
                patch("pos_uniformes.ui.helpers.abrir_consultas.abrir_whatsapp_web", return_value=True) as abrir:
            texto = h.avisar_por_whatsapp(None, cliente_id=self.gaby.id, abono=r.cashback, venta_id=v.id,
                                          movimiento_id=r.movimiento_id)
        self.assertIn("revisa y da Enviar", texto)
        from pos_uniformes.database.models import WhatsappMensaje

        anotado, = self.s.scalars(select(WhatsappMensaje)).all()
        self.assertEqual(anotado.clave, f"monedero_abono:{r.movimiento_id}")
        self.assertIn("web.whatsapp.com/send?phone=5512347799", abrir.call_args.args[0])
        self.assertEqual(abrir.call_args.kwargs["paso"], h.PASO_WHATSAPP)
        self.assertEqual(QApplication.clipboard().text(), "")


class ReporteDeEmpleadasTest(_Base):
    def test_lo_ligado_en_oficina_no_se_le_cuenta_a_la_empleada(self):
        self._ligar(self._venta())
        fila, = ident.por_empleada(self.s, VENTA - timedelta(days=1), AHORA + timedelta(days=1))
        self.assertEqual((fila.por_oficina, fila.total), (1, 0))


if __name__ == "__main__":
    unittest.main()


class PestanaTest(_Base):
    """La pestaña de la oficina, de punta a punta con la base de prueba."""

    def test_elegir_ver_cuanto_gana_y_ligar(self):
        import os
        from contextlib import contextmanager
        from unittest.mock import patch

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QMessageBox

        from pos_uniformes.ui.dialogs import ligar_venta_tab as tab_mod

        PestanaTest.app = QApplication.instance() or QApplication([])  # vivo toda la prueba
        v = self._venta()
        self.s.commit()

        @contextmanager
        def _sesion():
            yield self.s

        with patch.object(tab_mod, "get_session", _sesion), \
                patch.object(lig, "PLAZO_DIAS", 100_000), \
                patch.object(tab_mod.QInputDialog, "getText", return_value=("Se registró después", True)), \
                patch.object(tab_mod.QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
                patch.object(tab_mod.QMessageBox, "information") as aviso, \
                patch("pos_uniformes.ui.helpers.libreta_ligar_clienta_helper.avisar_por_whatsapp",
                      return_value="Se abrió su WhatsApp") as whatsapp:
            tab = tab_mod.LigarVentaTab(None, usuario_id=self.admin.id)
            tab.cargar()
            self.assertEqual(tab.tabla_ventas.rowCount(), 1)
            tab.tabla_ventas.selectRow(0)
            tab.tabla_clientes.selectRow(0)
            self.assertIn("32.80", tab.detalle.text())
            self.assertTrue(tab.btn_ligar.isEnabled())
            tab.btn_ligar.click()
        self.assertEqual(v.cliente_id, self.gaby.id)
        self.assertIn("32.80", aviso.call_args.args[2])
        self.assertEqual(tab.tabla_ventas.rowCount(), 0)
        self.assertEqual(whatsapp.call_args.kwargs["abono"], D("32.80"))
        self.assertIn("WhatsApp", tab.detalle.text())
