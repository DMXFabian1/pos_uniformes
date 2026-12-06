"""Antes de cobrar, la revisión del cliente con el servidor no congela la
pantalla (revisión de la Venta rápida, 2026-12-06).

T3 (`_revisar_con_servidor`) vuelve a leer de la base el monedero del cliente
y el tope de quien compra antes de cada cobro con cliente o precio especial.
Esa lectura corría en el hilo de la pantalla: con el Wi-Fi lento, el kiosko se
quedaba congelado al tocar «Cobrar». Ahora corre en otro hilo (como el cobro
con saldo, #141) y el resultado es el mismo.
"""

from __future__ import annotations

import os
import threading
import unittest
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services.nomina import incentivo_empleada_service as inc

D = Decimal


class RevisarClienteSinCongelarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _kiosko(self):
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        w = QuickSaleWidget(SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True))
        self.addCleanup(w.deleteLater)
        w._employee_code, w._employee_name = "VEND-2", "Fanny"
        w._cliente = {"id": 7, "codigo": "CLI-000007", "estado": "activo", "tasa": D("5"),
                      "descuento_disponible": None, "disponible": D("0"), "programa": None}
        w._compradora = inc.EstadoCompradora("VEND-3", "Ana", D("20"), D("3000"), D("0"))
        return w

    def test_la_base_se_lee_fuera_de_la_pantalla_y_se_aplica(self) -> None:
        w = self._kiosko()
        hilos: list[threading.Thread] = []

        @contextmanager
        def _sesion():
            hilos.append(threading.current_thread())
            yield object()

        resumen = SimpleNamespace(tiene_monedero=True, estado="activo", disponible=D("42.50"), tasa=D("5"),
                                  descuento_disponible=None, programa=None)
        nueva = inc.EstadoCompradora("VEND-3", "Ana", D("20"), D("3000"), D("2700"))
        with patch("pos_uniformes.database.connection.get_session", _sesion), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente", return_value=resumen), \
             patch.object(inc, "estado_compradora", return_value=nueva):
            self.assertTrue(w._refrescar_contexto_motor())
        self.assertEqual(len(hilos), 1)
        self.assertIsNot(hilos[0], threading.main_thread())
        self.assertEqual(w._cliente["disponible"], D("42.50"))
        self.assertTrue(w._cliente["tiene_monedero"])
        self.assertIs(w._compradora, nueva)

    def test_sin_conexion_se_cobra_con_lo_que_hay(self) -> None:
        w = self._kiosko()

        @contextmanager
        def _sin_base():
            raise OSError("la PC principal no contesta")
            yield  # pragma: no cover

        antes = dict(w._cliente)
        with patch("pos_uniformes.database.connection.get_session", _sin_base):
            self.assertFalse(w._refrescar_contexto_motor())
        self.assertEqual(w._cliente, antes)

    def test_sin_cliente_ni_quien_compra_no_va_a_la_base(self) -> None:
        w = self._kiosko()
        w._cliente = None
        w._compradora = None
        with patch("pos_uniformes.database.connection.get_session") as sesion:
            self.assertTrue(w._refrescar_contexto_motor())
        sesion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
