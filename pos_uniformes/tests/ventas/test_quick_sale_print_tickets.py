"""Tests de venta rapida: impresion en un solo dialogo y carga de info.

- Un solo clic en "Ticket Venta" / "Ticket Apartado" abre UN dialogo con
  todos los tickets (antes abria uno por copia -> dos clics).
- _load_business_info evita pegar a la DB cuando esta offline (antes
  bloqueaba hasta el connect_timeout de 5s en cada ticket).
"""

from __future__ import annotations

import os
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit

from pos_uniformes.ui.helpers.ticket_print_layout_helper import tk_dbl_row, tk_row
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

_MOD = "pos_uniformes.ui.views.quick_sale_view"
_TRH = "pos_uniformes.ui.helpers.ticket_routing_helper"


def _items() -> list[dict]:
    return [
        {"sku": "SKU004838", "nombre": "Pants", "talla": "6", "color": "",
         "precio": Decimal("515.00"), "cantidad": 1},
    ]


class QuickSaleTicketDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_widget(self, offline: bool = True) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=offline, _kiosk_lookup_from_cache=None)
        widget = QuickSaleWidget(satellite)
        widget._employee_code = "VEND-1"
        widget._employee_name = "Daniel Fabian"
        widget._items = _items()
        return widget

    def test_venta_default_prints_only_customer_ticket(self) -> None:
        # Default: sin copia — la empleada contestó "Solo ticket del cliente".
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, False, False)), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_called_once()
        tickets = opd.call_args.args[2]
        self.assertEqual(len(tickets), 1)

    def test_venta_sin_ticket_registra_y_no_imprime(self) -> None:
        # "Sin ticket": la Libreta la anota (con forma de pago) y el carrito
        # se vacía, pero route_tickets ni se llama.
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, True, True)), \
                patch.object(widget, "_registrar_en_libreta") as registrar, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_not_called()
        registrar.assert_called_once_with("venta", cliente=None, pago_tarjeta=True)
        self.assertEqual(widget._items, [])

    def test_venta_por_transferencia_se_anota_como_transferencia(self) -> None:
        # 2026-12-17: el cuarto valor de la ventana de cobro llega a la Libreta.
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, False, True, True)), \
                patch.object(widget, "_registrar_en_libreta") as registrar, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_not_called()
        registrar.assert_called_once_with("venta", cliente=None, pago_tarjeta=False, pago_transferencia=True)

    def test_venta_with_copy_confirmed_prints_store_copy(self) -> None:
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(True, False, False)), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_called_once()
        tickets = opd.call_args.args[2]
        self.assertEqual(len(tickets), 2)
        self.assertIn("COPIA TIENDA", tickets[1])
        # Efectivo: la copia lleva el precio normal.
        self.assertIn("$515.00", tickets[1])

    def test_venta_con_tarjeta_imprime_copia_con_comision(self) -> None:
        # Contestó "con tarjeta": la copia sale con el 4.5% ya descontado
        # automáticamente — sin checkbox en el diálogo de impresión.
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(True, True, False)), \
                patch.object(widget, "_registrar_en_libreta") as registrar, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
            # El registro en la Libreta espera a que la impresión arranque.
            registrar.assert_not_called()
            opd.call_args.kwargs["on_printed"]()
        tickets = opd.call_args.args[2]
        self.assertEqual(len(tickets), 2)
        # T4 (M2): la copia lleva los precios cobrados y, bajo el total, la
        # comisión una sola vez: 515.00 - 4.5% = 491.82 -> redondeo -> 492.00.
        self.assertIn(tk_row("Neto tienda:", "$492.00"), tickets[1])
        self.assertIn(tk_row("Comisión terminal:", "-$23.00"), tickets[1])
        # El del cliente NO cambia.
        self.assertIn("$515.00", tickets[0])
        registrar.assert_called_once_with("venta", cliente=None, pago_tarjeta=True)

    def test_compra_de_empleada_sin_copia(self) -> None:
        """Daniel, 2026-11-12: «no necesito la copia del ticket». La compra
        de una empleada imprime solo el ticket de venta; la Libreta ya la
        registra (y si quedó a cuenta)."""
        widget = self._make_widget()
        widget._discount_active = True
        for tarjeta in (False, True):
            with self.subTest(tarjeta=tarjeta), \
                    patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                    patch.object(widget, "_ask_venta_options") as ask, \
                    patch.object(widget, "_ask_pago_empleada", return_value="tarjeta" if tarjeta else "efectivo"), \
                    patch.object(widget, "_revisar_con_servidor", return_value=True), \
                    patch(f"{_MOD}.route_tickets") as opd:
                widget._on_ticket_venta()
            opd.assert_called_once()
            tickets = opd.call_args.args[2]
            self.assertEqual(len(tickets), 1)
            self.assertIn("Ticket de venta", tickets[0])
            self.assertNotIn("COPIA", tickets[0])
            ask.assert_not_called()
        self.assertFalse(hasattr(widget, "_build_employee_copy_text"))

    def test_store_copy_hides_customer_facing_data(self) -> None:
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "Tel 123", "Calle 1")):
            customer = widget._build_venta_text()
            copy = widget._build_venta_text(store_copy=True)
        # La copia conserva formato: fecha/hora, articulos y total.
        self.assertIn("Fecha:", copy)
        self.assertIn("Pants", copy)
        self.assertIn("TOTAL A PAGAR:", copy)
        self.assertIn("COPIA TIENDA", copy)
        # Y oculta lo que ve el cliente.
        self.assertNotIn("MAXIMODA", copy)
        self.assertNotIn("Términos y Condiciones", copy)
        self.assertNotIn("Gracias por su compra", copy)
        # El ticket del cliente no cambia.
        self.assertIn("MAXIMODA", customer)
        self.assertIn("Términos y Condiciones", customer)
        self.assertIn("Gracias por su compra", customer)
        self.assertNotIn("COPIA TIENDA", customer)

    def test_terminal_commission_once_on_the_total(self) -> None:
        """T4 (M2): antes cada precio de la copia llevaba la comisión; ahora el
        total es el cobrado y la comisión va una sola vez debajo."""
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")):
            copy = widget._build_venta_text(store_copy=True, terminal_commission=True)
        # 515.00 - 4.5% = 491.82 -> regla de redondeo (.82 > .69) -> 492.00
        self.assertIn(tk_dbl_row("TOTAL A PAGAR:", "$515.00"), copy)
        self.assertIn(tk_row("Neto tienda:", "$492.00"), copy)

    def test_apartado_prints_two_copies_one_dialog(self) -> None:
        widget = self._make_widget()
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch(f"{_MOD}.QDialog.exec", return_value=QDialog.DialogCode.Accepted), \
                patch.object(QLineEdit, "text", return_value="Ana Lopez"), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_apartado()
        opd.assert_called_once()
        tickets = opd.call_args.args[2]
        self.assertEqual(len(tickets), 2)

    def _apartar_eligiendo(self, meses_disponibles, elegir=None):
        widget = self._make_widget()

        def _exec(*_a):
            if elegir is not None:
                widget._botones_plazo_apartado[elegir].click()
            return QDialog.DialogCode.Accepted

        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch("pos_uniformes.services.apartados.apartado_plazo_service.meses_disponibles",
                      return_value=meses_disponibles), \
                patch(f"{_MOD}.QDialog.exec", side_effect=_exec), \
                patch.object(QLineEdit, "text", return_value="Ana Lopez"), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_apartado()
        cliente, _tienda = opd.call_args.args[2]
        cliente = " ".join(cliente.split())  # los términos van en varios renglones
        with patch.object(widget, "_registrar_y_vaciar") as reg:
            opd.call_args.kwargs["on_printed"]()
        return widget, cliente, reg.call_args.kwargs

    def test_en_temporada_se_elige_el_plazo_y_sale_en_el_ticket(self) -> None:
        widget, cliente, kw = self._apartar_eligiendo((1, 2, 3), elegir=3)
        self.assertEqual(sorted(widget._botones_plazo_apartado), [1, 2, 3])
        self.assertIn("90 dias naturales", cliente)
        self.assertNotIn("30 dias naturales", cliente)
        self.assertEqual(kw["plazo_dias"], 90)

    def test_fuera_de_temporada_no_se_pregunta_y_es_un_mes(self) -> None:
        widget, cliente, kw = self._apartar_eligiendo((1,))
        self.assertFalse(hasattr(widget, "_botones_plazo_apartado"))
        self.assertIn("30 dias naturales", cliente)
        self.assertEqual(kw["plazo_dias"], 30)

    def test_el_plazo_viaja_en_la_cola_del_apartado(self) -> None:
        w = self._make_widget()
        with patch.object(w, "_drenar_libreta_en_background"), \
                patch.object(w, "_flash_scan_hint"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc:
            w._registrar_y_vaciar("apartado", cliente="Blanca", anticipo=Decimal("200"), plazo_dias=60)
        apartado, abono = (c.args[0] for c in enc.call_args_list)
        self.assertEqual(apartado["plazo_dias"], 60)
        self.assertNotIn("plazo_dias", abono)

    def test_empty_cart_does_not_open_dialog(self) -> None:
        widget = self._make_widget()
        widget._items = []
        with patch(f"{_MOD}.QMessageBox.information") as info, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_not_called()
        info.assert_called_once()


class AskStoreCopyScanTests(unittest.TestCase):
    """El gafete de LA empleada en sesión equivale a 'sí, con copia'."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        # Sin otras PCs: la ventana no consulta la base en las pruebas.
        p = patch(f"{_TRH}.destinos_para_cobro", return_value=[])
        self.destinos = p.start()
        self.addCleanup(p.stop)

    def _make_widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        widget = QuickSaleWidget(satellite)
        widget._employee_code = "VEND-1"
        return widget

    def test_dialog_returns_copy_and_card_tuple(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._fake_exec_scanning("EMPÑVEND-1")):
            self.assertEqual(widget._ask_venta_options(), (True, False, False, False))

    def test_scan_confirms_copy_only_for_session_employee(self) -> None:
        widget = self._make_widget()
        # Gafete propio, incluso con el mapeo del teclado español (Ñ por :)
        self.assertTrue(widget._scan_confirms_copy("EMP:VEND-1"))
        self.assertTrue(widget._scan_confirms_copy("EMPÑVEND-1"))
        # Gafete de OTRA empleada, un producto o vacío: no autorizan
        self.assertFalse(widget._scan_confirms_copy("EMP:VEND-2"))
        self.assertFalse(widget._scan_confirms_copy("SKU004838"))
        self.assertFalse(widget._scan_confirms_copy("   "))

    def _fake_exec_scanning(self, text: str):
        def _exec(dlg):
            field = dlg.findChildren(QLineEdit)[0]
            field.setText(text)
            field.returnPressed.emit()
            return 0

        return _exec

    def test_own_badge_scan_answers_yes(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._fake_exec_scanning("EMPÑVEND-1")):
            wants_copy, _card, _sin, _transferencia = widget._ask_venta_options()
        self.assertTrue(wants_copy)

    def test_boton_sin_ticket(self) -> None:
        widget = self._make_widget()

        def _exec(dlg):
            from PyQt6.QtWidgets import QPushButton

            [b for b in dlg.findChildren(QPushButton) if b.objectName() == "sinTicketButton"][0].click()
            return 0

        with patch.object(QDialog, "exec", _exec):
            self.assertEqual(widget._ask_venta_options(), (False, False, True, False))

    def test_foreign_scan_does_not_answer(self) -> None:
        # El gafete ajeno no contesta: la ventana sigue abierta y, si luego
        # se cierra, no se cobra nada (None).
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._fake_exec_scanning("EMP:VEND-2")):
            self.assertIsNone(widget._ask_venta_options())

    # ── Cobro en un paso (2026-11-24) ────────────────────────────────────

    def _exec_clic(self, nombre: str, *, tarjeta: bool = False):
        def _exec(dlg):
            from PyQt6.QtWidgets import QPushButton

            botones = dlg.findChildren(QPushButton)
            if tarjeta:
                [b for b in botones if "Tarjeta" in b.text()][0].click()
            [b for b in botones if b.objectName() == nombre][0].click()
            return 0

        return _exec

    def test_solo_ticket_contesta_sin_copia(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._exec_clic("soloTicketButton")):
            self.assertEqual(widget._ask_venta_options(), (False, False, False, False))

    def test_solo_ticket_con_tarjeta(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._exec_clic("soloTicketButton", tarjeta=True)):
            self.assertEqual(widget._ask_venta_options(), (False, True, False, False))

    def test_solo_ticket_con_transferencia(self) -> None:
        """2026-12-17: tercer botón de pago en la ventana de cobro."""
        widget = self._make_widget()

        def _exec(dlg):
            from PyQt6.QtWidgets import QPushButton

            botones = dlg.findChildren(QPushButton)
            [b for b in botones if "Transferencia" in b.text()][0].click()
            [b for b in botones if b.objectName() == "soloTicketButton"][0].click()
            return 0

        with patch.object(QDialog, "exec", _exec):
            self.assertEqual(widget._ask_venta_options(), (False, False, False, True))

    def test_ya_no_hay_boton_con_copia(self) -> None:
        # Daniel, 2026-11-24: se quitó; la copia sale escaneando el gafete.
        widget = self._make_widget()
        nombres = []

        def _exec(dlg):
            from PyQt6.QtWidgets import QPushButton

            nombres.extend(b.text() for b in dlg.findChildren(QPushButton))
            return 0

        with patch.object(QDialog, "exec", _exec):
            widget._ask_venta_options()
        self.assertFalse([n for n in nombres if "copia" in n.lower()])

    def test_imprimir_aqui_no_elige_otra_pc(self) -> None:
        widget = self._make_widget()
        widget._destino_ticket = {"identificador": "viejo", "nombre": "Vieja"}
        with patch.object(QDialog, "exec", self._exec_clic("soloTicketButton")):
            self.assertEqual(widget._ask_venta_options(), (False, False, False, False))
        self.assertIsNone(widget._destino_ticket)

    def test_mandar_a_la_pc_principal(self) -> None:
        self.destinos.return_value = [
            {"identificador": "PC-1", "nombre": "PC principal", "online": True},
        ]
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._exec_clic("mandarAButton", tarjeta=True)):
            self.assertEqual(widget._ask_venta_options(), (False, True, False, False))
        self.assertEqual(widget._destino_ticket, {"identificador": "PC-1", "nombre": "PC principal"})

    def test_pc_apagada_no_se_puede_elegir(self) -> None:
        self.destinos.return_value = [
            {"identificador": "PC-1", "nombre": "PC principal", "online": False},
        ]
        widget = self._make_widget()
        estado = []

        def _exec(dlg):
            from PyQt6.QtWidgets import QPushButton

            estado.extend(b.isEnabled() for b in dlg.findChildren(QPushButton) if b.objectName() == "mandarAButton")
            return 0

        with patch.object(QDialog, "exec", _exec):
            widget._ask_venta_options()
        self.assertEqual(estado, [False])

    def test_enter_con_el_campo_vacio_es_solo_ticket(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._fake_exec_scanning("")):
            self.assertEqual(widget._ask_venta_options(), (False, False, False, False))

    def test_regresar_o_cerrar_no_cobra(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", self._exec_clic("regresarVentaButton")):
            self.assertIsNone(widget._ask_venta_options())
        with patch.object(QDialog, "exec", lambda dlg: 0):   # ✕ o Esc
            self.assertIsNone(widget._ask_venta_options())

    def test_la_ventana_muestra_el_total(self) -> None:
        widget = self._make_widget()
        widget._items = _items()
        vistos = []

        def _exec(dlg):
            from PyQt6.QtWidgets import QLabel

            vistos.extend(l.text() for l in dlg.findChildren(QLabel) if l.objectName() == "cobroTotal")
            return 0

        with patch.object(QDialog, "exec", _exec):
            widget._ask_venta_options()
        self.assertEqual(len(vistos), 1)
        self.assertIn("$515.00", vistos[0])


class CobroEnUnPasoTests(unittest.TestCase):
    """Cobrar → «Solo ticket» imprime directo, sin la ventana de vista previa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        widget = QuickSaleWidget(satellite)
        widget._employee_code = "VEND-1"
        widget._employee_name = "Daniel Fabian"
        widget._items = _items()
        widget._discount_active = False
        return widget

    def test_la_venta_pide_impresion_directa(self) -> None:
        widget = self._make_widget()
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, False, False)), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        self.assertTrue(opd.call_args.kwargs.get("directo"))
        self.assertNotIn("on_back", opd.call_args.kwargs)
        self.assertIsNone(opd.call_args.kwargs.get("destino"))

    def test_la_pc_elegida_llega_a_la_impresion(self) -> None:
        widget = self._make_widget()
        pc = {"identificador": "PC-1", "nombre": "PC principal"}

        def _elige(*_a, **_k):
            widget._destino_ticket = pc
            return (False, False, False)

        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", side_effect=_elige), \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        self.assertEqual(opd.call_args.kwargs["destino"], pc)

    def test_regresar_no_imprime_ni_anota(self) -> None:
        widget = self._make_widget()
        with patch.object(widget, "_ask_venta_options", return_value=None), \
                patch.object(widget, "_registrar_y_vaciar") as registrar, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_not_called()
        registrar.assert_not_called()
        self.assertEqual(len(widget._items), 1)

    def test_empleada_que_cierra_forma_de_pago_no_cobra(self) -> None:
        widget = self._make_widget()
        widget._discount_active = True
        with patch.object(widget, "_ask_forma_pago", return_value=None), \
                patch.object(widget, "_opciones_a_cuenta", return_value=([], None)), \
                patch.object(widget, "_registrar_y_vaciar") as registrar, \
                patch(f"{_MOD}.route_tickets") as opd:
            widget._on_ticket_venta()
        opd.assert_not_called()
        registrar.assert_not_called()

    def test_cerrar_forma_de_pago_es_none(self) -> None:
        widget = self._make_widget()
        with patch.object(QDialog, "exec", lambda dlg: 0):
            self.assertIsNone(widget._ask_forma_pago())


class QuickSaleBusinessInfoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_widget(self, offline: bool) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=offline, _kiosk_lookup_from_cache=None)
        return QuickSaleWidget(satellite)

    def test_offline_uses_cache_and_skips_db(self) -> None:
        widget = self._make_widget(offline=True)
        with patch(f"{_MOD}.load_business_info_cache",
                   return_value=("CACHED", "555", "Centro")) as load_cache, \
                patch(f"{_MOD}.get_session") as get_session:
            info = widget._load_business_info()
        self.assertEqual(info, ("CACHED", "555", "Centro"))
        get_session.assert_not_called()  # offline NO toca la DB (evita 5s)
        load_cache.assert_called_once()

    def test_offline_without_cache_falls_back_to_default(self) -> None:
        widget = self._make_widget(offline=True)
        with patch(f"{_MOD}.load_business_info_cache", return_value=None), \
                patch(f"{_MOD}.get_session") as get_session:
            info = widget._load_business_info()
        self.assertEqual(info, ("Uniformes", "", ""))
        get_session.assert_not_called()

    def test_memoizes_within_session(self) -> None:
        widget = self._make_widget(offline=True)
        with patch(f"{_MOD}.load_business_info_cache",
                   return_value=("X", "", "")) as load_cache:
            widget._load_business_info()
            widget._load_business_info()
        load_cache.assert_called_once()  # una sola carga aunque se pida 2 veces

    def test_online_reads_db_and_refreshes_cache(self) -> None:
        widget = self._make_widget(offline=False)
        config = SimpleNamespace(nombre_negocio="DBNAME", telefono="111", direccion="Av")
        with patch(f"{_MOD}.get_session") as get_session, \
                patch(f"{_MOD}.BusinessSettingsService.get_or_create", return_value=config), \
                patch(f"{_MOD}.save_business_info_cache") as save_cache:
            get_session.return_value.__enter__.return_value = MagicMock()
            info = widget._load_business_info()
        self.assertEqual(info, ("DBNAME", "111", "Av"))
        save_cache.assert_called_once_with("DBNAME", "111", "Av")


class LibretaCarritoTests(unittest.TestCase):
    """Al arrancar la impresión, el carrito se vacía en el mismo acto.

    El hueco real: imprimir 3 pzs, agregar una más al MISMO carrito y
    reimprimir anotaba 3 y luego 4 en la Libreta (7 pzs de 4 reales), y la
    siguiente clienta heredaba piezas ajenas."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        widget = QuickSaleWidget(satellite)
        widget._employee_code = "VEND-1"
        widget._employee_name = "Daniel Fabian"
        widget._items = _items()
        return widget

    def _vender(self, widget: QuickSaleWidget, registros: list) -> None:
        """Corre el flujo de venta y simula que la impresión arrancó."""
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, False, False)), \
                patch.object(widget, "_drenar_libreta_en_background"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion",
                      side_effect=lambda op: registros.append(op)), \
                patch(f"{_MOD}.route_tickets") as route:
            widget._on_ticket_venta()
            route.assert_called_once()
            route.call_args.kwargs["on_printed"]()  # la impresión arrancó

    def test_imprimir_vacia_el_carrito_y_no_duplica_piezas(self) -> None:
        widget = self._make_widget()
        widget._discount_active = False
        registros: list = []

        self._vender(widget, registros)
        self.assertEqual(len(registros), 1)
        self.assertEqual(len(registros[0]["items"]), 1)  # anotó ANTES de vaciar
        self.assertEqual(widget._items, [])  # carrito vacío tras imprimir
        self.assertFalse(widget._discount_active)

        # "Cierra, añade otro producto y vuelve a imprimir": es una venta
        # nueva con SOLO la pieza nueva — ya no arrastra las anteriores.
        widget._items = [
            {"sku": "SKU000001", "nombre": "Playera", "talla": "8", "color": "",
             "precio": Decimal("120.00"), "cantidad": 1},
        ]
        self._vender(widget, registros)
        self.assertEqual(len(registros), 2)
        self.assertEqual(
            [it["sku"] for it in registros[1]["items"]], ["SKU000001"]
        )
        self.assertEqual(widget._items, [])

    def test_cerrar_sin_imprimir_conserva_el_carrito(self) -> None:
        # Si NO se imprime (on_printed nunca dispara), el carrito sigue ahí:
        # cancelar la impresión no le borra la captura a la empleada.
        widget = self._make_widget()
        widget._discount_active = False
        with patch.object(widget, "_load_business_info", return_value=("MAXIMODA", "", "")), \
                patch.object(widget, "_ask_venta_options", return_value=(False, False, False)), \
                patch(f"{_MOD}.route_tickets"):
            widget._on_ticket_venta()
        self.assertEqual(len(widget._items), 1)


if __name__ == "__main__":
    unittest.main()


class BotonesCarritoTests(unittest.TestCase):
    """Cada renglón del carrito trae − / + / 🗑 (táctil): restar quita 1,
    sumar agrega 1 y el bote elimina la línea completa."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self):
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        w = QuickSaleWidget(satellite)
        w._employee_code = "VEND-2"
        w._items = [
            {"sku": "S1", "nombre": "Chamarra", "talla": "2", "color": "",
             "precio": Decimal("175.00"), "cantidad": 2},
            {"sku": "S2", "nombre": "Playera", "talla": "10", "color": "",
             "precio": Decimal("145.00"), "cantidad": 1},
        ]
        w._refresh_items_table()
        return w

    def test_sumar_restar_y_eliminar_linea(self) -> None:
        w = self._widget()
        w._on_add_one(0)
        self.assertEqual(w._items[0]["cantidad"], 3)
        w._on_remove(0)
        self.assertEqual(w._items[0]["cantidad"], 2)
        w._on_delete_line(0)  # elimina la línea aunque tenga 2 piezas
        self.assertEqual(len(w._items), 1)
        self.assertEqual(w._items[0]["sku"], "S2")

    def test_cada_renglon_trae_sus_tres_botones(self) -> None:
        from PyQt6.QtWidgets import QPushButton

        w = self._widget()
        acciones = w._items_table.cellWidget(0, 4)
        botones = acciones.findChildren(QPushButton)
        self.assertEqual(len(botones), 3)
        textos = {b.text() for b in botones}
        self.assertIn("−", textos)
        self.assertIn("+", textos)
        # El bote lleva icono SVG (o el emoji de respaldo si el asset falta).
        trash = next(b for b in botones if b.text() in ("", "🗑"))
        self.assertTrue(trash.text() == "🗑" or not trash.icon().isNull())


class ReimpresionTicketTests(unittest.TestCase):
    """Reimprimir un ticket pasado (solo dueño): copia fiel con la fecha
    original y leyenda REIMPRESION, sin tocar el carrito ni registrar."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        w = QuickSaleWidget(satellite)
        w._employee_code = "VEND-1"
        w._employee_name = "Daniel"
        w._items = _items()  # carrito en curso que NO debe alterarse
        return w

    def test_venta_reimpresa_fiel_y_sin_tocar_carrito(self) -> None:
        from datetime import datetime

        w = self._widget()
        detalle = [{"sku": "SKU9", "nombre": "Sueter Claudia", "talla": "M",
                    "cantidad": 2, "precio": "299.00", "subtotal": "598.00"}]
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            texto = w.build_reprint_ticket(
                tipo="venta", detalle=detalle, cliente=None, employee_name="Fanny Ortiz",
                descuento_empleada=False, created_at=datetime(2026, 9, 5, 12, 24),
            )
        self.assertIn("REIMPRESIÓN", texto)
        self.assertIn("05/09/2026 12:24", texto)   # fecha ORIGINAL, no la de hoy
        self.assertIn("Fanny Ortiz", texto)
        self.assertIn("Sueter Claudia", texto)
        self.assertIn("$598.00", texto)
        # El carrito y la sesión quedan intactos.
        self.assertEqual(w._items, _items())
        self.assertEqual(w._employee_name, "Daniel")

    # ── WALLET-006: la reimpresión dice lo que se pagó con monedero ──────
    _DETALLE_450 = [{"sku": "SKU1", "nombre": "Pants", "talla": "6", "cantidad": 1, "precio": "450.00"}]

    def _reimprimir(self, w, **kw):
        from datetime import datetime

        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            return w.build_reprint_ticket(
                tipo="venta", detalle=self._DETALLE_450, cliente=None, employee_name="Fanny",
                descuento_empleada=False, created_at=datetime(2026, 11, 8, 12, 0), **kw,
            )

    def test_historica_sin_monedero_queda_identica(self) -> None:
        w = self._widget()
        antes = self._reimprimir(w)                                   # como se llamaba antes
        despues = self._reimprimir(w, monto_total=Decimal("450.00"), monto_monedero=Decimal("0.00"),
                                   pago_tarjeta=True)
        self.assertEqual(antes, despues)
        self.assertNotIn("monedero", despues.lower())

    def test_monedero_parcial_con_efectivo(self) -> None:
        w = self._widget()
        texto = self._reimprimir(w, monto_total=Decimal("450.00"), monto_monedero=Decimal("37.00"))
        self.assertIn(tk_row("Pagado con monedero:", "-$37.00"), texto)
        self.assertIn(tk_row("Efectivo:", "$413.00"), texto)
        self.assertNotIn("Saldo en monedero", texto)   # no se consulta el saldo de hoy
        self.assertNotIn("Cashback", texto)            # fuera de esta fase
        self.assertEqual(w._items, _items())           # el carrito sigue intacto

    def test_monedero_parcial_con_tarjeta(self) -> None:
        w = self._widget()
        texto = self._reimprimir(w, monto_total=Decimal("450.00"), monto_monedero=Decimal("37.00"),
                                 pago_tarjeta=True)
        self.assertIn(tk_row("Tarjeta:", "$413.00"), texto)
        self.assertNotIn("Efectivo:", texto)

    def test_todo_con_monedero_no_queda_nada_por_cobrar(self) -> None:
        w = self._widget()
        texto = self._reimprimir(w, monto_total=Decimal("450.00"), monto_monedero=Decimal("450.00"))
        self.assertIn(tk_row("Pagado con monedero:", "-$450.00"), texto)
        self.assertIn(tk_row("Efectivo:", "$0.00"), texto)

    def test_apartado_reimpreso_y_abono_sin_ticket(self) -> None:
        from datetime import datetime

        w = self._widget()
        detalle = [{"sku": "SKU9", "nombre": "Pants", "talla": "6",
                    "cantidad": 1, "precio": "515.00"}]
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            apartado = w.build_reprint_ticket(
                tipo="apartado", detalle=detalle, cliente="Ana Lopez", employee_name="Fanny",
                descuento_empleada=False, created_at=datetime(2026, 9, 5, 12, 0),
            )
            abono = w.build_reprint_ticket(
                tipo="abono", detalle=[], cliente="Ana", employee_name="Fanny",
                descuento_empleada=False, created_at=datetime(2026, 9, 5, 12, 0),
            )
        self.assertIn("apartado", apartado.lower())
        self.assertIn("Ana Lopez", apartado)
        self.assertIn("REIMPRESIÓN", apartado)
        self.assertIsNone(abono)



class ProductoSinCodigoTests(unittest.TestCase):
    """Venta de productos sin código: línea manual que se suma, imprime y
    registra como cualquier prenda; el hint "Enter para agregar" ya no existe."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        w = QuickSaleWidget(satellite)
        w._employee_code = "VEND-2"
        w._employee_name = "Ana"
        return w

    def test_agrega_suma_y_va_al_ticket(self) -> None:
        w = self._widget()
        w._agregar_sin_codigo("Listón rojo", Decimal("15"), 2)
        w._agregar_sin_codigo("  listón   ROJO ", "15.00", 1)  # misma línea → suma
        w._agregar_sin_codigo("Parche", Decimal("40"), 1)
        self.assertEqual(len(w._items), 2)
        self.assertEqual(w._items[0]["sku"], "SIN-CODIGO")
        self.assertEqual(w._items[0]["cantidad"], 3)
        self.assertEqual(w._items[0]["talla"], "")
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            texto = w._build_venta_text()
        self.assertIn("Listón rojo", texto)
        self.assertIn("3 x $15.00", texto)
        self.assertIn("$85.00", texto)  # 45 + 40
        self.assertNotIn("Talla:", texto)  # sin talla, sin renglón vacío

    def test_hint_enter_ya_no_existe_y_hay_boton(self) -> None:
        w = self._widget()
        self.assertEqual(w._SCAN_HINT_DEFAULT, "")
        self.assertIn("Sin código", w._btn_sin_codigo.text())

    def test_dialogo_valida_y_devuelve_datos(self) -> None:
        from PyQt6.QtWidgets import QLineEdit as _QLE, QPushButton as _QPB

        w = self._widget()

        def _exec(dlg):
            campos = dlg.findChildren(_QLE)
            campos[0].setText("Arreglo de bastilla")
            # precio tecleado con el teclado en pantalla: 8, 0, ., 5, 0
            botones = {b.text(): b for b in dlg.findChildren(_QPB)}
            for k in ("8", "0", ".", "5", "0"):
                botones[k].click()
            botones["+"].click()  # cantidad 2
            botones["🛒  Agregar al carrito"].click()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", _exec):
            datos = w._ask_producto_sin_codigo()
        self.assertEqual(datos, {"nombre": "Arreglo de bastilla", "precio": Decimal("80.50"), "cantidad": 2})

    def test_chip_de_prenda_llena_el_nombre(self) -> None:
        from PyQt6.QtWidgets import QLineEdit as _QLE, QPushButton as _QPB

        w = self._widget()
        vistos: dict = {}

        def _exec(dlg):
            botones = {b.text(): b for b in dlg.findChildren(_QPB)}
            chips = [b for b in dlg.findChildren(_QPB) if b.objectName() == "chipPrenda"]
            vistos["chips"] = [c.text() for c in chips]
            botones["Blusa"].click()
            vistos["nombre"] = dlg.findChildren(_QLE)[0].text()
            vistos["marcado"] = botones["Blusa"].isChecked()
            for k in ("1", "2", "0"):
                botones[k].click()
            botones["🛒  Agregar al carrito"].click()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", _exec):
            datos = w._ask_producto_sin_codigo()
        self.assertEqual(vistos["chips"], list(QuickSaleWidget.PRENDAS_RAPIDAS))
        self.assertEqual(len(vistos["chips"]), 8)
        self.assertEqual(vistos["nombre"], "Blusa")
        self.assertTrue(vistos["marcado"])
        self.assertEqual(datos, {"nombre": "Blusa", "precio": Decimal("120.00"), "cantidad": 1})

    def test_chip_otro_limpia_y_escribir_desmarca(self) -> None:
        from PyQt6.QtWidgets import QLineEdit as _QLE, QPushButton as _QPB

        w = self._widget()
        vistos: dict = {}

        def _exec(dlg):
            botones = {b.text(): b for b in dlg.findChildren(_QPB)}
            campo = dlg.findChildren(_QLE)[0]
            botones["Camisa"].click()
            botones["Otro"].click()
            vistos["tras_otro"] = campo.text()
            botones["Calceta"].click()
            campo.setText("Calcetas largas")
            campo.textEdited.emit("Calcetas largas")
            vistos["calceta_marcada"] = botones["Calceta"].isChecked()
            return QDialog.DialogCode.Rejected

        with patch.object(QDialog, "exec", _exec):
            self.assertIsNone(w._ask_producto_sin_codigo())
        self.assertEqual(vistos["tras_otro"], "")
        self.assertFalse(vistos["calceta_marcada"])


class AnticipoApartadoTests(unittest.TestCase):
    """El anticipo del apartado es dinero que SÍ entró al cajón: va en el
    ticket (anticipo + restante) y se anota en la Libreta como abono."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_widget(self) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        widget = QuickSaleWidget(satellite)
        widget._employee_code = "VEND-2"
        widget._employee_name = "Ana"
        widget._items = _items()
        return widget

    def test_ticket_imprime_anticipo_y_restante(self) -> None:
        w = self._make_widget()
        _s, _d, total = w._compute_totals()
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            texto = w._build_apartado_text(
                "Blanca Hernandez", anticipo=Decimal("200"), anticipo_tarjeta=False
            )
            sin = w._build_apartado_text("Blanca Hernandez")
        # Una sola vez, en el primer renglón del registro de abonos (nada de
        # repetirlo bajo el total — pedido de Daniel).
        restante = (Decimal(str(total)) - Decimal("200")).quantize(Decimal("0.01"))
        self.assertIn(f"$200.00   ${restante:,.2f}", texto)
        self.assertNotIn("Anticipo (", texto)
        self.assertNotIn("RESTANTE:", texto)
        # Sin anticipo (reimpresión vieja) el registro queda en blanco.
        self.assertNotIn("$200.00", sin)

    def test_apartado_con_anticipo_anota_abono_en_libreta(self) -> None:
        w = self._make_widget()
        with patch.object(w, "_drenar_libreta_en_background"), \
                patch.object(w, "_flash_scan_hint"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc:
            w._registrar_en_libreta(
                "apartado", cliente="Blanca", anticipo=Decimal("200"), anticipo_tarjeta=False
            )
        self.assertEqual(enc.call_count, 2)
        apartado = enc.call_args_list[0].args[0]
        abono = enc.call_args_list[1].args[0]
        self.assertEqual(apartado["tipo"], "apartado")
        self.assertEqual(abono["tipo"], "abono")
        self.assertEqual(abono["monto_total"], "200.00")
        self.assertEqual(abono["comisiones"], 0)  # el anticipo no comisiona
        self.assertIn("Blanca", abono["cliente"])
        self.assertIn("anticipo", abono["cliente"])
        self.assertFalse(abono["pago_tarjeta"])
        # El anticipo viaja ligado a SU apartado (2026-12-02).
        self.assertEqual(abono["apartado_uuid"], apartado["operacion_uuid"])

    def test_apartado_sin_anticipo_no_anota_abono(self) -> None:
        w = self._make_widget()
        with patch.object(w, "_drenar_libreta_en_background"), \
                patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc:
            w._registrar_en_libreta("apartado", cliente="Blanca")
        self.assertEqual(enc.call_count, 1)

    def test_venta_no_pasa_anticipo(self) -> None:
        w = self._make_widget()
        with patch.object(w, "_registrar_en_libreta") as reg:
            w._registrar_y_vaciar("venta", pago_tarjeta=True)
        reg.assert_called_once_with("venta", cliente=None, pago_tarjeta=True)


class ElTicketSeLeeTests(unittest.TestCase):
    """Lo que el cliente se lleva a su casa (Daniel, 02/10: hay que mejorarlo)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self, items) -> QuickSaleWidget:
        satellite = SimpleNamespace(offline_mode=True, _kiosk_lookup_from_cache=None)
        w = QuickSaleWidget(satellite)
        w._employee_code, w._employee_name = "VEND-3", "Evelyn Ortiz"
        w._biz_info = ("MAXIMODA", "", "")
        w._items = items
        return w

    @staticmethod
    def _item(nombre, precio, cantidad, talla="12"):
        return {
            "sku": nombre[:3], "nombre": nombre, "talla": talla, "color": "",
            "precio": Decimal(precio), "cantidad": cantidad,
        }

    def test_dice_cuantas_piezas_lleva(self) -> None:
        # Para verificar de un vistazo, sin recontar el ticket renglón por renglón.
        w = self._widget([self._item("Playera", "185", 3), self._item("Calceta", "45", 2)])
        texto = w._build_venta_text(fecha_str="31/10/2026 13:40")
        self.assertIn("2 artículos · 5 piezas", texto)

    def test_una_sola_pieza_va_en_singular(self) -> None:
        w = self._widget([self._item("Playera", "185", 1)])
        self.assertIn("1 artículo · 1 pieza", w._build_venta_text(fecha_str="31/10/2026 13:40"))

    def test_las_cantidades_llevan_coma_de_millares(self) -> None:
        # En uniformes se pasa de mil sin querer, y «$1395.00» se lee de dos veces.
        w = self._widget([self._item("Pants 3pz", "750", 2)])
        texto = w._build_venta_text(fecha_str="31/10/2026 13:40")
        self.assertIn("$1,500.00", texto)
        self.assertNotIn("$1500.00", texto)

    def test_el_ticket_lleva_acentos(self) -> None:
        # El pipeline imprime ┌─┐╞═╡, más exótico que una tilde: que fuera sin
        # acentos era costumbre, no limitación — y se leía como hecho a las
        # carreras, en el papel que el cliente se lleva.
        w = self._widget([self._item("Playera", "185", 1)])
        texto = w._build_venta_text(fecha_str="31/10/2026 13:40")
        self.assertIn("Atendió:", texto)
        self.assertIn("ARTÍCULOS", texto)
        self.assertIn("Términos y Condiciones", texto)

    def test_la_copia_de_la_tienda_no_lleva_el_conteo_de_mas(self) -> None:
        # La copia interna sigue siendo la misma de siempre en lo que importa.
        w = self._widget([self._item("Playera", "185", 3)])
        copia = w._build_venta_text(store_copy=True, fecha_str="31/10/2026 13:40")
        self.assertIn("COPIA TIENDA", copia)
        self.assertNotIn("Términos", copia)

    def test_cada_prenda_cabe_en_dos_renglones(self) -> None:
        # Antes eran tres por prenda (nombre, talla, precio): un ticket de diez
        # era una escalera de treinta renglones. La talla viaja con el precio.
        w = self._widget([self._item("Playera", "185", 3, talla="12")])
        texto = w._build_venta_text(fecha_str="31/10/2026 13:40")
        self.assertIn("T.12", texto)
        self.assertNotIn("Talla: 12", texto)
        renglones = texto.splitlines()
        i = next(n for n, l in enumerate(renglones) if "Playera" in l)
        self.assertIn("T.12", renglones[i + 1])
        self.assertIn("$555.00", renglones[i + 1])
        # Y ya viene la regla: no hubo un tercer renglón para la talla.
        self.assertTrue(renglones[i + 2].startswith("├"), renglones[i + 2])

    def test_una_prenda_sin_talla_no_deja_el_hueco(self) -> None:
        w = self._widget([self._item("Bolsa", "15", 1, talla="")])
        texto = w._build_venta_text(fecha_str="31/10/2026 13:40")
        self.assertIn("1 x $15.00", texto)
        self.assertNotIn("T.  ", texto)

    def test_el_total_va_en_su_propio_recuadro(self) -> None:
        # Es lo primero que se busca al mirar el papel, y pesaba lo mismo que
        # «Subtotal». Va aparte y en doble porque CP850 no tiene las uniones
        # simple↔doble que harían falta para pegarlo al recuadro de arriba.
        w = self._widget([self._item("Playera", "185", 1)])
        renglones = w._build_venta_text(fecha_str="31/10/2026 13:40").splitlines()
        i = next(n for n, l in enumerate(renglones) if "TOTAL A PAGAR" in l)
        self.assertTrue(renglones[i].startswith("║"), renglones[i])
        self.assertTrue(renglones[i - 1].startswith("╔"), renglones[i - 1])
        self.assertTrue(renglones[i + 1].startswith("╚"), renglones[i + 1])
        # Y el de los artículos quedó cerrado antes de abrir el del total.
        self.assertTrue(renglones[i - 2].startswith("└"), renglones[i - 2])

    def test_el_recuadro_queda_cerrado(self) -> None:
        w = self._widget([self._item("Playera", "185", 1)])
        copia = w._build_venta_text(store_copy=True, fecha_str="31/10/2026 13:40")
        self.assertTrue(copia.rstrip().endswith("╝"))
