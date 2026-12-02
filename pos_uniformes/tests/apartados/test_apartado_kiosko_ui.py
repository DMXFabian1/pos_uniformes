"""Pantallas del apartado en el kiosko (entrega 2, 2026-12-01): la ventana
del apartado, el buscador del botón «Abono» y el folio en el ticket."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog

from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.ui.dialogs.apartado_buscar_dialog import ApartadoBuscarDialog, texto_renglon
from pos_uniformes.ui.dialogs.apartado_dialog import ApartadoDialog, estado_visible
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

U = "3f9a12bc-2222-4333-8444-555555555555"


def _resumen(**cambios) -> k.ResumenApartado:
    base = dict(
        id=7, folio="3F9A-12BC", operacion_uuid=U, cliente="María López", empleada="Cristal",
        creado=datetime.now(timezone.utc), vence=datetime.now(timezone.utc) + timedelta(days=20),
        estado="ACTIVO", total=D("300.00"), abonado=D("100.00"), saldo=D("200.00"),
        piezas=(k.PiezaApartada("Pants", "10", 1),),
        abonos=(k.AbonoVisto(datetime.now(timezone.utc), D("100.00"), "Efectivo", True),),
    )
    base.update(cambios)
    return k.ResumenApartado(**base)


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])


class ApartadoDialogTests(_Qt):
    def test_abonar_valida_contra_lo_que_debe_y_repinta(self):
        abonar = MagicMock(return_value=None)
        d = ApartadoDialog(_resumen(), abonar=abonar, entregar=MagicMock())
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.btn_entregar.isVisibleTo(d))
        d.monto.setText("250")
        d._on_abonar()
        abonar.assert_not_called()
        self.assertIn("no puede pasar", d.error.text())

        d.monto.setText("200")
        d.btn_tarjeta.click()
        d._on_abonar()
        abonar.assert_called_once_with(D("200.00"), True)
        self.assertEqual(d.resumen.saldo, D("0.00"))
        self.assertIsNone(d.monto)              # ya no lleva abonos
        self.assertTrue(d.btn_entregar.isVisibleTo(d))

    def test_si_no_se_anoto_lo_dice_y_no_cambia_el_saldo(self):
        d = ApartadoDialog(_resumen(), abonar=MagicMock(return_value="No se pudo guardar"), entregar=MagicMock())
        self.addCleanup(d.deleteLater)
        d.monto.setText("50")
        d._on_abonar()
        self.assertEqual(d.resumen.saldo, D("200.00"))
        self.assertIn("No se pudo", d.error.text())

    def test_entregar(self):
        entregado = _resumen(estado="ENTREGADO", saldo=D("0"), abonado=D("300"), entregado=datetime.now(timezone.utc))
        entregar = MagicMock(return_value=entregado)
        d = ApartadoDialog(_resumen(estado="LIQUIDADO", saldo=D("0"), abonado=D("300")), abonar=MagicMock(), entregar=entregar)
        self.addCleanup(d.deleteLater)
        self.assertTrue(d.btn_entregar.isVisibleTo(d))
        d.btn_entregar.click()
        self.assertEqual(d.resumen.estado, "ENTREGADO")
        self.assertFalse(d.btn_entregar.isVisibleTo(d))
        self.assertIn("Entregado", d.ficha_estado.text())

    def test_entregar_con_problema_lo_dice(self):
        d = ApartadoDialog(_resumen(estado="LIQUIDADO", saldo=D("0")), entregar=MagicMock(return_value="Sin conexión"))
        self.addCleanup(d.deleteLater)
        d.btn_entregar.click()
        self.assertEqual(d.error.text(), "Sin conexión")

    def test_estado_visible(self):
        self.assertIn("Vence", estado_visible(_resumen())[0])
        self.assertIn("Venció", estado_visible(_resumen(vence=datetime.now(timezone.utc) - timedelta(days=3)))[0])
        self.assertIn("listo para entregar", estado_visible(_resumen(saldo=D("0")))[0])


class BuscadorTests(_Qt):
    def test_busca_y_elige(self):
        buscar = MagicMock(return_value=[_resumen()])
        d = ApartadoBuscarDialog(buscar=buscar)
        self.addCleanup(d.deleteLater)
        buscar.assert_called_with("")
        self.assertEqual(d.lista.count(), 1)
        self.assertIn("debe $200.00", d.lista.item(0).text())
        d.btn_abrir.click()
        self.assertEqual(d.elegido.id, 7)
        self.assertFalse(d.suelto)

    def test_sin_resultados_y_abono_suelto(self):
        d = ApartadoBuscarDialog(buscar=MagicMock(return_value=[]))
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.btn_abrir.isEnabled())
        self.assertIn("No hay apartados", d.vacio.text())
        d.btn_suelto.click()
        self.assertTrue(d.suelto)
        self.assertIsNone(d.elegido)

    def test_renglon(self):
        self.assertIn("folio 3F9A-12BC", texto_renglon(_resumen()))


class KioskoTests(_Qt):
    def _kiosko(self, online=True) -> QuickSaleWidget:
        w = QuickSaleWidget(SimpleNamespace(offline_mode=not online, _kiosk_lookup_from_cache=None, _db_online=online))
        self.addCleanup(w.deleteLater)
        w._employee_code, w._employee_name = "VEND-3", "Cristal"
        return w

    def test_abono_sin_red_es_el_de_siempre(self):
        w = self._kiosko(online=False)
        with patch.object(w, "_on_abono_suelto") as suelto:
            w._on_abono()
        suelto.assert_called_once()

    def test_abono_elige_apartado_y_abre_su_ventana(self):
        w = self._kiosko()
        elegido = _resumen()

        falso = MagicMock(suelto=False, elegido=elegido)
        falso.exec.return_value = int(QDialog.DialogCode.Accepted)

        with patch("pos_uniformes.ui.dialogs.apartado_buscar_dialog.ApartadoBuscarDialog", return_value=falso), \
                patch.object(w, "_buscar_apartados", return_value=[]), \
                patch.object(w, "_abrir_apartado") as abrir:
            w._on_abono()
        abrir.assert_called_once_with(elegido)

    def test_el_abono_viaja_ligado_a_su_apartado(self):
        w = self._kiosko()
        with patch.object(w, "_despues_de_encolar"), patch.object(w, "_flash_scan_hint"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc:
            self.assertIsNone(w._abonar_a_apartado(_resumen(), D("50"), True))
        entrada = enc.call_args.args[0]
        self.assertEqual((entrada["tipo"], entrada["apartado_uuid"], entrada["cliente"]), ("abono", U, "María López"))
        self.assertTrue(entrada["operacion_uuid"])
        self.assertTrue(entrada["pago_tarjeta"])

    def test_entregar_sin_red_no_escribe(self):
        w = self._kiosko(online=False)
        self.assertIn("Sin conexión", w._entregar_apartado(_resumen(saldo=D("0"))))

    def test_qr_de_apartado_abre_el_apartado(self):
        w = self._kiosko()
        venta = SimpleNamespace(id=5, tipo="apartado")
        with patch.object(w, "_buscar_venta_por_folio", return_value=venta), \
                patch.object(w, "_apartado_de_venta", return_value=_resumen()), \
                patch.object(w, "_abrir_apartado") as abrir:
            w._abrir_venta_por_folio("3F9A-12BC")
        abrir.assert_called_once()
        self.assertIs(abrir.call_args.kwargs["venta"], venta)

    def test_ticket_de_apartado_lleva_el_folio_que_guarda_la_libreta(self):
        w = self._kiosko()
        w._items = [{"sku": "PNT-10", "nombre": "Pants", "talla": "10", "color": "", "precio": D("300"), "cantidad": 1}]
        capturado = {}

        def _route(_p, _t, tickets, *, on_printed=None, **_kw):
            capturado["tickets"], capturado["on_printed"] = tickets, on_printed

        from PyQt6.QtWidgets import QLineEdit

        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch("pos_uniformes.ui.views.quick_sale_view.QDialog.exec", return_value=QDialog.DialogCode.Accepted), \
                patch.object(QLineEdit, "text", side_effect=lambda: "Ana"), \
                patch("pos_uniformes.ui.views.quick_sale_view.route_tickets", side_effect=_route):
            w._on_ticket_apartado()
        cliente, tienda = capturado["tickets"]
        self.assertIn("[[IMG:qr_VTA", cliente)
        self.assertIn("Folio: ", tienda)
        with patch.object(w, "_drenar_libreta_en_background"), patch.object(w, "_flash_scan_hint"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc:
            capturado["on_printed"]()
        apartado = enc.call_args_list[0].args[0]
        from pos_uniformes.services.ventas.folio_venta_service import folio_corto

        self.assertIn(f"Folio: {folio_corto(apartado['operacion_uuid'])}", tienda)


if __name__ == "__main__":
    unittest.main()
