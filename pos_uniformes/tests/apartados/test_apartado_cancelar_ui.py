"""Entrega 3 (2026-12-02): «Vencidos» en el buscador y «Cancelar apartado»
con el PIN del dueño en la ventana del apartado."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMessageBox

from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.ui.dialogs.apartado_buscar_dialog import ApartadoBuscarDialog
from pos_uniformes.ui.dialogs.apartado_dialog import ApartadoDialog
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

U = "3f9a12bc-2222-4333-8444-555555555555"
SI, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


def _resumen(**cambios) -> k.ResumenApartado:
    base = dict(
        id=7, folio="3F9A-12BC", operacion_uuid=U, cliente="María López", empleada="Cristal",
        creado=datetime.now(timezone.utc) - timedelta(days=40), vence=datetime.now(timezone.utc) - timedelta(days=10),
        estado="ACTIVO", total=D("300.00"), abonado=D("100.00"), saldo=D("200.00"),
        piezas=(k.PiezaApartada("Pants", "10", 2),),
    )
    base.update(cambios)
    return k.ResumenApartado(**base)


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])


class BuscadorVencidosTests(_Qt):
    def test_vencidos_pide_solo_los_vencidos_y_enseña_cuantos(self):
        buscar = MagicMock(return_value=[_resumen()])
        d = ApartadoBuscarDialog(buscar=buscar, contar_vencidos=lambda: 3)
        self.addCleanup(d.deleteLater)
        buscar.assert_called_with("")
        self.assertEqual(d.btn_vencidos.text(), "⚠ Vencidos (3)")
        d.btn_vencidos.click()
        buscar.assert_called_with("", solo_vencidos=True)
        self.assertTrue(d.btn_vencidos.isChecked())
        self.assertFalse(d.btn_todos.isChecked())
        d.btn_todos.click()
        buscar.assert_called_with("")

    def test_sin_vencidos_lo_dice(self):
        d = ApartadoBuscarDialog(buscar=MagicMock(return_value=[]), contar_vencidos=lambda: 0)
        self.addCleanup(d.deleteLater)
        d.btn_vencidos.click()
        self.assertEqual(d.vacio.text(), "No hay apartados vencidos.")
        self.assertEqual(d.btn_vencidos.text(), "⚠ Vencidos")

    def test_si_contar_truena_el_buscador_abre_igual(self):
        def truena():
            raise RuntimeError("sin base")

        d = ApartadoBuscarDialog(buscar=MagicMock(return_value=[]), contar_vencidos=truena)
        self.addCleanup(d.deleteLater)
        self.assertEqual(d.btn_vencidos.text(), "⚠ Vencidos")


class VentanaCancelarTests(_Qt):
    def test_cancelar_repinta_como_cancelado(self):
        cancelar = MagicMock(return_value=_resumen(estado="CANCELADO"))
        d = ApartadoDialog(_resumen(), abonar=MagicMock(), entregar=MagicMock(), cancelar=cancelar)
        self.addCleanup(d.deleteLater)
        d.btn_cancelar.click()
        cancelar.assert_called_once()
        self.assertEqual(d.ficha_estado.text(), "Cancelado")
        self.assertIsNone(d.btn_cancelar)  # ya no se ofrece

    def test_si_se_arrepiente_no_cambia_nada(self):
        d = ApartadoDialog(_resumen(), cancelar=MagicMock(return_value=None))
        self.addCleanup(d.deleteLater)
        d.btn_cancelar.click()
        self.assertEqual(d.resumen.estado, "ACTIVO")
        self.assertFalse(d.error.isVisibleTo(d))

    def test_problema_al_cancelar_lo_dice(self):
        d = ApartadoDialog(_resumen(), cancelar=MagicMock(return_value="Sin conexión"))
        self.addCleanup(d.deleteLater)
        d.btn_cancelar.click()
        self.assertEqual(d.error.text(), "Sin conexión")

    def test_entregado_no_ofrece_cancelar(self):
        d = ApartadoDialog(_resumen(estado="ENTREGADO", saldo=D("0")), cancelar=MagicMock())
        self.addCleanup(d.deleteLater)
        self.assertIsNone(d.btn_cancelar)


class KioskoCancelarTests(_Qt):
    def _kiosko(self, online=True):
        w = QuickSaleWidget(SimpleNamespace(offline_mode=not online, _kiosk_lookup_from_cache=None, _db_online=online))
        self.addCleanup(w.deleteLater)
        w._employee_code, w._employee_name = "VEND-3", "Cristal"
        return w

    def test_sin_red_no_cancela(self):
        w = self._kiosko(online=False)
        self.assertIn("Sin conexión", w._cancelar_apartado(_resumen()))

    def test_si_dice_que_no_no_pide_pin(self):
        w = self._kiosko()
        with patch.object(QMessageBox, "question", return_value=NO), \
                patch.object(w, "_pedir_pin_dueno") as pin:
            self.assertIsNone(w._cancelar_apartado(_resumen()))
        pin.assert_not_called()

    def test_sin_pin_no_cancela(self):
        w = self._kiosko()
        with patch.object(QMessageBox, "question", return_value=SI), \
                patch.object(w, "_pedir_pin_dueno", return_value=False), \
                patch.object(k, "cancelar") as cancelar:
            self.assertIsNone(w._cancelar_apartado(_resumen()))
        cancelar.assert_not_called()

    def test_con_pin_cancela_y_guarda(self):
        w = self._kiosko()
        sesion = MagicMock()
        ctx = MagicMock()
        ctx.__enter__.return_value = sesion
        hecho = _resumen(estado="CANCELADO")
        with patch.object(QMessageBox, "question", return_value=SI) as pregunta, \
                patch.object(w, "_pedir_pin_dueno", return_value=True), \
                patch("pos_uniformes.database.connection.get_session", return_value=ctx), \
                patch.object(k, "cancelar", return_value=hecho) as cancelar:
            self.assertIs(w._cancelar_apartado(_resumen()), hecho)
        cancelar.assert_called_once_with(sesion, 7, employee_code="VEND-3", employee_name="Cristal")
        sesion.commit.assert_called_once()
        aviso = pregunta.call_args.args[2]
        self.assertIn("2 pieza(s) regresan", aviso)
        self.assertIn("$100.00", aviso)

    def test_error_del_servicio_se_ensena(self):
        w = self._kiosko()
        ctx = MagicMock()
        ctx.__enter__.return_value = MagicMock()
        with patch.object(QMessageBox, "question", return_value=SI), \
                patch.object(w, "_pedir_pin_dueno", return_value=True), \
                patch("pos_uniformes.database.connection.get_session", return_value=ctx), \
                patch.object(k, "cancelar", side_effect=k.ApartadoError("Este apartado ya se entregó: no se puede cancelar.")):
            self.assertIn("ya se entregó", w._cancelar_apartado(_resumen()))


if __name__ == "__main__":
    unittest.main()
