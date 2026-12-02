"""Usar saldo pide los últimos 4 del teléfono (2026-12-02, hueco 2).

Daniel, «hazlo»: el QR del cliente es solo su código (`CLI-000123`) y se
puede teclear. Para USAR saldo ahora se piden los últimos 4 dígitos de su
teléfono; sin teléfono registrado, el PIN del dueño; a los 3 fallos no se
puede usar su saldo en esa venta. Ganar Monedero no cambia.
"""

from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services.fidelizacion import monedero_service as mon

D = Decimal


class ReglaPuraTest(unittest.TestCase):
    def test_ultimos_cuatro(self):
        self.assertTrue(mon.titular_por_telefono("4771234567", None, "4567"))
        self.assertTrue(mon.titular_por_telefono(None, "(477) 123-45 67", " 45-67 "))
        self.assertFalse(mon.titular_por_telefono("4771234567", None, "4566"))
        self.assertFalse(mon.titular_por_telefono("4771234567", None, "567"))      # menos de 4
        self.assertFalse(mon.titular_por_telefono("4771234567", None, "34567"))    # más de 4
        self.assertFalse(mon.titular_por_telefono("4771234567", None, ""))

    def test_sin_telefono_es_none(self):
        self.assertIsNone(mon.titular_por_telefono(None, None, "1234"))
        self.assertIsNone(mon.titular_por_telefono("", "123", "0123"))


class KioskoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _widget(self):
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        sat = SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True)
        w = QuickSaleWidget(sat)
        self.addCleanup(w.deleteLater)
        w._items = [{"sku": "SKU1", "nombre": "Pants", "talla": "6", "color": "", "precio": D("450.00"), "cantidad": 1}]
        w._cliente = {
            "id": 7, "codigo": "CLI-000007", "nombre": "Ana", "por_qr": True, "en_linea": True,
            "tiene_monedero": True, "estado": "activo", "disponible": D("37.42"), "tasa": D("5"),
            "proximo_vencimiento": None, "monto_proximo_vencimiento": D("0"),
        }
        return w

    @contextmanager
    def _base(self, telefono="4771234567"):
        @contextmanager
        def sesion():
            yield SimpleNamespace(get=lambda _m, _id: SimpleNamespace(telefono_normalizado=telefono, telefono=telefono))

        with patch("pos_uniformes.database.connection.get_session", sesion):
            yield

    def _activar(self, w):
        w._btn_usar_saldo.setChecked(True)
        w._toggle_usar_saldo()

    def test_con_los_digitos_correctos_usa_el_saldo(self):
        w = self._widget()
        with self._base(), patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QInputDialog.getText",
                                 return_value=("4567", True)):
            self._activar(w)
        self.assertTrue(w._usar_saldo)
        self.assertEqual(w._canje_actual(D("450")), D("37.00"))
        # Ya verificado: no se vuelve a preguntar en la misma venta.
        with patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QInputDialog.getText") as pide:
            w._btn_usar_saldo.setChecked(False)
            w._toggle_usar_saldo()
            self._activar(w)
        pide.assert_not_called()
        self.assertTrue(w._usar_saldo)

    def test_digitos_equivocados_no_usa_y_a_los_3_se_bloquea(self):
        w = self._widget()
        with self._base(), \
             patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QInputDialog.getText",
                   return_value=("0000", True)) as pide, \
             patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QMessageBox.warning") as aviso:
            for _ in range(4):
                self._activar(w)
        self.assertFalse(w._usar_saldo)
        self.assertEqual(w._canje_actual(D("450")), D("0.00"))
        self.assertEqual(pide.call_count, 3)                 # el 4.º ni pregunta
        self.assertIn("3 veces", aviso.call_args.args[2])

    def test_sin_telefono_pide_el_pin_del_dueno(self):
        w = self._widget()
        with self._base(telefono=None), patch.object(w, "_pedir_pin_dueno", return_value=True) as pin, \
             patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QInputDialog.getText") as pide:
            self._activar(w)
        pin.assert_called_once()
        pide.assert_not_called()
        self.assertTrue(w._usar_saldo)

    def test_cancelar_no_usa_el_saldo(self):
        w = self._widget()
        with self._base(), patch("pos_uniformes.ui.helpers.quick_sale_monedero_helper.QInputDialog.getText",
                                 return_value=("", False)):
            self._activar(w)
        self.assertFalse(w._usar_saldo)
