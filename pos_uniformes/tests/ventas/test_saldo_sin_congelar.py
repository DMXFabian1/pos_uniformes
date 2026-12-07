"""Cobro con saldo del Monedero sin congelar el kiosko (2026-12-06).

Daniel: «lo sentí medio lageado […] necesito que funcione a velocidad». El
cobro con saldo son unas 30 idas a la caja; en la PC de la tienda eso
congelaba la pantalla. Ahora:

- la venta, el canje, el cashback y el saldo final van en otro hilo
  (`correr_sin_congelar`), con el aviso «Cobrando con saldo…»;
- escanear el QR lee de una vez si la clienta tiene teléfono, y «Usar saldo»
  ya no vuelve a la caja para eso;
- la venta con saldo guarda el nombre de la clienta (antes quedaba vacío).
"""

from __future__ import annotations

import os
import threading
import unittest
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.helpers import quick_sale_monedero_helper as helper
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

D = Decimal


def _cliente(**kw):
    base = {
        "id": 7, "codigo": "CLI-000007", "nombre": "Ana", "por_qr": True, "en_linea": True,
        "tiene_monedero": True, "estado": "activo", "disponible": D("37.42"), "tasa": D("5"),
        "proximo_vencimiento": None, "monto_proximo_vencimiento": D("0"),
    }
    base.update(kw)
    return base


def _sesion(session):
    @contextmanager
    def _cm():
        yield session
    return _cm


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self):
        sat = SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True)
        w = QuickSaleWidget(sat)
        w._employee_code = "VEND-2"
        w._employee_name = "Fanny"
        w._items = [{"sku": "SKU1", "nombre": "Pants", "talla": "6", "color": "",
                     "precio": D("450.00"), "cantidad": 1}]
        return w


class CobroEnOtroHiloTest(_Base):
    def test_la_base_se_trabaja_fuera_de_la_pantalla_y_guarda_el_nombre(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        hilos: list[str] = []

        def _registrar(*_a, **_kw):
            hilos.append(threading.current_thread().name)
            return SimpleNamespace(monto_monedero=D("37.00")), MagicMock(), SimpleNamespace(monto=D("20.65"))

        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
             patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.database.connection.get_session", _sesion(MagicMock())), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   side_effect=_registrar) as reg, \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente",
                   return_value=SimpleNamespace(disponible=D("21.07"))), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.disponible_de_cliente",
                   return_value=D("21.07")), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route:
            w._on_ticket_venta()
        self.assertEqual(hilos, ["sin-congelar"])
        self.assertEqual(reg.call_args.kwargs["cliente"], "Ana")
        route.assert_called_once()
        self.assertEqual(w._items, [])
        self.assertIsNone(w._monedero_op)


class TelefonoUnaSolaVezTest(_Base):
    def test_escanear_lee_si_tiene_telefono(self):
        w = self._widget()
        resumen = SimpleNamespace(
            cliente_id=7, codigo="CLI-000007", nombre="Ana", tiene_monedero=True, estado="activo",
            disponible=D("37.42"), tasa=D("5"), proximo_vencimiento=None, monto_proximo_vencimiento=D("0"),
        )
        with patch("pos_uniformes.database.connection.get_session", _sesion(MagicMock())), \
             patch("pos_uniformes.services.ventas.sale_selected_client_service.find_active_sale_client_by_code",
                   return_value=SimpleNamespace(id=7, activo=True)), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente", return_value=resumen), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.tiene_telefono", return_value=True):
            w._identificar_cliente("CLI-000007", por_qr=True)
        self.assertTrue(w._cliente["con_telefono"])
        self.assertEqual(w._cliente["nombre"], "Ana")

    def test_usar_saldo_no_vuelve_a_preguntar_a_la_caja_si_tiene_telefono(self):
        w = self._widget()
        w._cliente = _cliente(con_telefono=True)
        with patch("pos_uniformes.database.connection.get_session", _sesion(MagicMock())), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.tiene_telefono") as tiene, \
             patch("pos_uniformes.services.fidelizacion.monedero_service.titular_de_cliente",
                   return_value=SimpleNamespace(id=7)), \
             patch.object(helper.QInputDialog, "getText", return_value=("1234", True)):
            self.assertTrue(w._verificar_titular())
        tiene.assert_not_called()
        self.assertTrue(w._cliente["titular_ok"])

    def test_sin_el_dato_lo_pregunta_como_antes(self):
        w = self._widget()
        w._cliente = _cliente()
        with patch("pos_uniformes.database.connection.get_session", _sesion(MagicMock())), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.tiene_telefono", return_value=True) as tiene, \
             patch("pos_uniformes.services.fidelizacion.monedero_service.titular_de_cliente", return_value=None), \
             patch.object(helper.QInputDialog, "getText", return_value=("0000", True)), \
             patch.object(helper.QMessageBox, "warning") as aviso:
            self.assertFalse(w._verificar_titular())
        tiene.assert_called_once()
        self.assertIn("no coinciden", aviso.call_args.args[2])
        self.assertEqual(w._cliente["intentos_titular"], 1)


if __name__ == "__main__":
    unittest.main()


class SinRevisionDobleTest(_Base):
    """Daniel eligió (2026-12-07) «Quitarla en cobros con saldo»: la caja ya
    revisa todo dentro del cobro (T3), así que el kiosko no la lee antes."""

    def _cobrar(self, w):
        with patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch.object(w, "_revisar_con_servidor", return_value=True) as revisar, \
             patch.object(w, "_cobrar_con_monedero") as con_saldo, \
             patch.object(w, "_registrar_y_vaciar", return_value=True), \
             patch.object(w, "_registrar_en_libreta", return_value=True), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets"), \
             patch("pos_uniformes.ui.views.quick_sale_view.route_tickets"):
            w._on_ticket_venta()
        return revisar, con_saldo

    def test_con_saldo_no_hay_revision_previa(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        revisar, con_saldo = self._cobrar(w)
        revisar.assert_not_called()
        con_saldo.assert_called_once()

    def test_sin_saldo_se_revisa_como_siempre(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = False
        revisar, con_saldo = self._cobrar(w)
        revisar.assert_called_once()
        con_saldo.assert_not_called()

    def test_el_servidor_frena_el_cobro_si_algo_cambio(self):
        """Sin revisión previa, el cobro con saldo sigue sin cobrar a ciegas:
        si la caja calcula otro total, no se registra nada y se avisa."""
        from pos_uniformes.services.beneficios_servidor import CalculoCambio

        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        with patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch.object(w, "_revisar_con_servidor") as revisar, \
             patch.object(w, "_refrescar_contexto_motor", return_value=True), \
             patch("pos_uniformes.database.connection.get_session", _sesion(MagicMock())), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   side_effect=CalculoCambio({"saldo_usado": ("37.00", "20.00")})), \
             patch.object(helper.QMessageBox, "warning") as aviso, \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route:
            w._on_ticket_venta()
        revisar.assert_not_called()
        route.assert_not_called()
        self.assertEqual(aviso.call_args.args[1], "El total cambió")
        self.assertEqual(len(w._items), 1)
