"""Elegir cuánto saldo usar: Todo / La mitad / Otro monto (Daniel, 2026-12-02).

Antes «Usar saldo» usaba siempre todo lo que se podía. Ahora, después de
confirmar al titular, una ventanita táctil pregunta cuánto. Lo que se cobra
sigue cayendo en pesos o medios pesos (`canje_ajustado`).
"""

from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services.beneficios_carrito import entrada_desde_carrito
from pos_uniformes.services.fidelizacion import monedero_service as mon

D = Decimal


class OpcionesTest(unittest.TestCase):
    def test_saldo_menor_que_la_compra(self):
        o = mon.opciones_saldo(D("450"), D("120"))
        self.assertEqual((o.todo, o.mitad), (D("120.00"), D("60.00")))

    def test_saldo_mayor_que_la_compra_la_mitad_es_de_la_compra(self):
        o = mon.opciones_saldo(D("300"), D("500"))
        self.assertEqual((o.todo, o.mitad), (D("300"), D("150.00")))

    def test_centavos_se_ajustan_a_medio_peso(self):
        o = mon.opciones_saldo(D("450"), D("37.42"))
        self.assertEqual(o.todo, D("37.00"))          # por cobrar $413.00
        self.assertEqual(o.mitad, D("18.50"))         # por cobrar $431.50

    def test_sin_saldo_o_muy_poco(self):
        self.assertEqual(mon.opciones_saldo(D("450"), D("0")), mon.OpcionesSaldo(D("0.00"), D("0.00")))
        o = mon.opciones_saldo(D("450"), D("0.60"))
        self.assertEqual((o.todo, o.mitad), (D("0.50"), D("0.00")))   # la mitad no tiene caso

    def test_otro_monto(self):
        f = mon.revisar_monto_saldo
        self.assertEqual(f(D("450"), D("120"), "50"), (D("50.00"), None))
        self.assertEqual(f(D("450"), D("120"), "50.30"), (D("50.00"), None))   # por cobrar $400.00
        self.assertEqual(f(D("450"), D("120"), "120"), (D("120.00"), None))
        self.assertIn("$120.00", f(D("450"), D("120"), "121")[1])
        self.assertIn("mayor a $0", f(D("450"), D("120"), "0")[1])
        self.assertIsNotNone(f(D("450"), D("120"), "abc")[1])
        self.assertIsNotNone(f(D("450"), D("120"), "0.20")[1])                 # no cae en medio peso


class CarritoTest(unittest.TestCase):
    def _entrada(self, **kw):
        items = [{"sku": "S1", "nombre": "Pants", "talla": "6", "precio": D("450"), "cantidad": 1}]
        return entrada_desde_carrito(items, fecha_venta=datetime(2026, 12, 2, tzinfo=timezone.utc),
                                     usar_saldo=True, saldo_disponible=D("120"), **kw)

    def test_sin_monto_elegido_es_todo(self):
        self.assertEqual(self._entrada().saldo_a_usar, D("120.00"))

    def test_monto_elegido_y_nunca_mas_que_el_saldo(self):
        self.assertEqual(self._entrada(saldo_a_usar=D("60")).saldo_a_usar, D("60.00"))
        self.assertEqual(self._entrada(saldo_a_usar=D("500")).saldo_a_usar, D("120.00"))
        self.assertEqual(self._entrada(saldo_a_usar=D("60")).saldo_disponible, D("120.00"))


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])


class DialogoTest(_Qt):
    def _dlg(self, total="450", disponible="120"):
        from pos_uniformes.ui.dialogs.usar_saldo_dialog import UsarSaldoDialog

        dlg = UsarSaldoDialog(None, nombre="Ana", total=D(total), disponible=D(disponible))
        self.addCleanup(dlg.deleteLater)
        return dlg

    def test_botones_con_sus_montos(self):
        dlg = self._dlg()
        self.assertIn("$120.00", dlg.btn_todo.text())
        self.assertIn("$60.00", dlg.btn_mitad.text())
        self.assertFalse(dlg.btn_mitad.isHidden())
        self.assertTrue(dlg.panel_otro.isHidden())

    def test_todo_y_mitad(self):
        dlg = self._dlg()
        dlg.btn_todo.click()
        self.assertEqual((dlg.eleccion.todo, dlg.eleccion.monto), (True, D("120.00")))
        dlg = self._dlg()
        dlg.btn_mitad.click()
        self.assertEqual((dlg.eleccion.todo, dlg.eleccion.monto), (False, D("60.00")))

    def test_mitad_escondida_si_no_tiene_caso(self):
        self.assertTrue(self._dlg(disponible="0.60").btn_mitad.isHidden())

    def test_otro_monto_revisa_y_muestra_lo_que_queda(self):
        dlg = self._dlg()
        dlg.btn_otro.click()
        self.assertFalse(dlg.panel_otro.isHidden())
        dlg.monto_input.setText("200")
        self.assertFalse(dlg.btn_usar_otro.isEnabled())
        self.assertIn("$120.00", dlg.aviso_label.text())
        dlg.monto_input.setText("50")
        self.assertIn("por cobrar $400.00", dlg.vista_label.text())
        dlg.btn_usar_otro.click()
        self.assertEqual((dlg.eleccion.todo, dlg.eleccion.monto), (False, D("50.00")))

    def test_cancelar(self):
        dlg = self._dlg()
        dlg.btn_cancelar.click()
        self.assertIsNone(dlg.eleccion)

    def test_sin_pantalla_elige_todo_como_antes(self):
        from pos_uniformes.ui.dialogs.usar_saldo_dialog import preguntar_saldo

        e = preguntar_saldo(None, nombre="Ana", total=D("450"), disponible=D("120"))
        self.assertEqual((e.todo, e.monto), (True, D("120.00")))


class KioskoTest(_Qt):
    def _widget(self):
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        sat = SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True)
        w = QuickSaleWidget(sat)
        self.addCleanup(w.deleteLater)
        w._items = [{"sku": "SKU1", "nombre": "Pants", "talla": "6", "color": "", "precio": D("450.00"), "cantidad": 1}]
        w._cliente = {
            "id": 7, "codigo": "CLI-000007", "nombre": "Ana", "por_qr": True, "en_linea": True,
            "tiene_monedero": True, "estado": "activo", "disponible": D("120.00"), "tasa": D("5"),
            "proximo_vencimiento": None, "monto_proximo_vencimiento": D("0"), "titular_ok": True,
        }
        return w

    @contextmanager
    def _elige(self, eleccion):
        with patch("pos_uniformes.ui.dialogs.usar_saldo_dialog.preguntar_saldo", return_value=eleccion) as p:
            yield p

    def _activar(self, w):
        w._btn_usar_saldo.setChecked(True)
        w._toggle_usar_saldo()

    def test_la_mitad_cobra_solo_eso(self):
        from pos_uniformes.ui.dialogs.usar_saldo_dialog import EleccionSaldo

        w = self._widget()
        with self._elige(EleccionSaldo(False, D("60.00"))):
            self._activar(w)
        self.assertTrue(w._usar_saldo)
        self.assertEqual(w._canje_actual(D("450")), D("60.00"))
        self.assertEqual(w._entrada_motor().saldo_a_usar, D("60.00"))

    def test_todo_sigue_al_total(self):
        from pos_uniformes.ui.dialogs.usar_saldo_dialog import EleccionSaldo

        w = self._widget()
        with self._elige(EleccionSaldo(True, D("120.00"))):
            self._activar(w)
        self.assertIsNone(w._saldo_deseado)
        self.assertEqual(w._canje_actual(D("80")), D("80"))

    def test_cancelar_no_usa_saldo(self):
        w = self._widget()
        with self._elige(None):
            self._activar(w)
        self.assertFalse(w._usar_saldo)
        self.assertEqual(w._canje_actual(D("450")), D("0.00"))

    def test_quitarlo_borra_el_monto_elegido(self):
        from pos_uniformes.ui.dialogs.usar_saldo_dialog import EleccionSaldo

        w = self._widget()
        with self._elige(EleccionSaldo(False, D("60.00"))):
            self._activar(w)
        w._btn_usar_saldo.setChecked(False)
        w._toggle_usar_saldo()
        self.assertIsNone(w._saldo_deseado)
        self.assertFalse(w._usar_saldo)


if __name__ == "__main__":
    unittest.main()
