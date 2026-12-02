from __future__ import annotations

from decimal import Decimal
import os
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QElapsedTimer, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFrame, QPushButton

from pos_uniformes.services.active_filter_service import ActiveFilterToken
from pos_uniformes.ui.helpers.flow_layout import FlowLayout
from pos_uniformes.ui.kiosko.quote_satellite_window import SATELLITE_SEARCH_DEBOUNCE_MS, QuoteSatelliteWindow


def _esperar_a(condicion, limite_ms: int = 10_000) -> bool:
    """Corre el ciclo de eventos hasta que `condicion()` se cumpla (PyQt6 no
    trae QTest.qWaitFor). El limite solo evita colgarse si nunca llega."""
    reloj = QElapsedTimer()
    reloj.start()
    while not condicion():
        if reloj.elapsed() > limite_ms:
            return False
        QTest.qWait(5)
    return True


class QuoteSatelliteWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    # El debounce se prueba sin margenes de reloj (2026-11-11). Antes:
    # «programa dos veces, espera interval + 80 ms, cuenta 1». Con -n 6 el
    # proceso podia no despertar a tiempo y contaba 0. Ahora:
    # - un QTimer solo dispara cuando corre el ciclo de eventos, asi que
    #   entre llamadas sin ciclo nada puede dispararse (se cuenta 0 exacto);
    # - `time.sleep` deja pasar tiempo SIN correr el ciclo: sirve para ver
    #   que reprogramar reinicia la cuenta (`remainingTime` vuelve a subir);
    # - se espera con `qWaitFor` a que llegue el disparo (sincronizacion
    #   explicita con `_esperar_a`, sin fijar cuanto tarda), y un QTimer de un solo disparo
    #   inactivo ya no puede volver a disparar: el 1 es definitivo.

    def _debounce_espiado(self, window):
        timer = window.catalog_browser_debounce_timer
        disparos: list[int] = []
        reloj = QElapsedTimer()
        timer.timeout.disconnect()
        timer.timeout.connect(lambda: disparos.append(reloj.elapsed()))
        return timer, disparos, reloj

    def test_catalog_search_refresh_uses_single_debounce_timer(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        timer, disparos, reloj = self._debounce_espiado(window)
        self.assertTrue(timer.isSingleShot())
        self.assertEqual(timer.interval(), SATELLITE_SEARCH_DEBOUNCE_MS)

        reloj.start()
        window._schedule_catalog_browser_refresh()
        window._schedule_catalog_browser_refresh()

        self.assertIs(window.catalog_browser_debounce_timer, timer)  # el mismo, no otro
        self.assertTrue(timer.isActive())
        self.assertEqual(disparos, [])  # sin ciclo de eventos no hay disparo
        self.assertTrue(_esperar_a(lambda: len(disparos) >= 1))
        self.assertFalse(timer.isActive())  # un solo disparo: ya no queda nada pendiente
        QApplication.processEvents()
        self.assertEqual(len(disparos), 1)
        # Un QTimer «grueso» puede adelantarse hasta 5 %; nunca dispara antes.
        self.assertGreaterEqual(disparos[0], int(timer.interval() * 0.95) - 1)

    def test_catalog_search_refresh_restarts_debounce_on_each_event(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        timer, disparos, reloj = self._debounce_espiado(window)

        window._schedule_catalog_browser_refresh()
        time.sleep(timer.interval() * 0.6 / 1000)  # pasa tiempo, el ciclo no corre
        antes = timer.remainingTime()
        self.assertLess(antes, timer.interval())
        reloj.start()
        window._schedule_catalog_browser_refresh()  # nueva tecla: reinicia
        despues = timer.remainingTime()

        self.assertGreater(despues, antes)
        self.assertGreaterEqual(despues, int(timer.interval() * 0.95) - 1)
        self.assertEqual(disparos, [])
        self.assertTrue(_esperar_a(lambda: len(disparos) >= 1))
        self.assertFalse(timer.isActive())
        QApplication.processEvents()
        self.assertEqual(len(disparos), 1)
        # Cuenta desde la segunda llamada, no desde la primera.
        self.assertGreaterEqual(disparos[0], int(timer.interval() * 0.95) - 1)

    def test_catalog_immediate_refresh_cancels_pending_debounce(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        callback = Mock()
        window._run_catalog_browser_refresh = callback
        timer, disparos, _ = self._debounce_espiado(window)
        timer.stop()

        window._schedule_catalog_browser_refresh()
        self.assertTrue(timer.isActive())
        window._handle_catalog_browser_filters_changed()

        self.assertEqual(callback.call_count, 1)  # corrio al momento
        self.assertFalse(timer.isActive())  # y el pendiente quedo cancelado
        QApplication.processEvents()
        self.assertEqual(disparos, [])
        self.assertEqual(callback.call_count, 1)

    def test_catalog_browser_limits_visible_rows_to_single_page(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        row_views = tuple(
            SimpleNamespace(
                sku=f"SKU-{index:03d}",
                values=(f"SKU-{index:03d}", "Primaria", "General", "Producto", "Prenda", "U", "Blanco", "199.00"),
            )
            for index in range(60)
        )
        summary = SimpleNamespace(status_label="60 producto(s) visibles")

        with patch(
            "pos_uniformes.ui.kiosko.quote_satellite_catalogo.build_quote_catalog_browser",
            return_value=(row_views, summary),
        ):
            window._refresh_catalog_browser()

        self.assertEqual(window.catalog_table.rowCount(), 25)
        self.assertEqual(window.catalog_pagination_label.text(), "Mostrando 1-25 de 60 | Pagina 1 de 3")
        self.assertFalse(window.catalog_previous_page_button.isEnabled())
        self.assertTrue(window.catalog_next_page_button.isEnabled())

    def test_catalog_defaults_to_escuela_mas_extras_generales_mode(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        # Default cambiado en 6c27540: de "Solo escuela" a
        # "Escuela + extras generales".
        self.assertEqual(window.catalog_include_general_combo.currentData(), "include_general")
        self.assertEqual(window.catalog_include_general_combo.currentText(), "Escuela + extras generales")

    def test_catalog_status_label_is_not_shown_in_browser_layout(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        # Desde 4d13bea las paginas van envueltas en QScrollArea y el catalogo
        # ocupa el indice 2 (el 1 es venta rapida).
        catalog_page = window.page_stack.widget(2).widget()
        browser_box = catalog_page.layout().itemAt(0).widget()
        browser_layout = browser_box.layout()

        self.assertEqual(browser_layout.indexOf(window.catalog_status_label), -1)
        self.assertFalse(window.catalog_status_label.isVisible())

    def test_catalog_table_keeps_header_row_visible(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        self.assertFalse(window.catalog_table.horizontalHeader().isHidden())

    def test_catalog_add_button_requires_real_selection(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        window.catalog_table.clearSelection()
        window.catalog_table.setCurrentCell(-1, -1)
        window._apply_action_state()

        self.assertFalse(window.catalog_add_button.isEnabled())

    def test_catalog_active_filter_chips_show_text_and_route(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.catalog_search_input.blockSignals(True)
        window.catalog_search_input.setText("pants")
        window.catalog_search_input.blockSignals(False)
        # "Solo escuela" ya no es el default (6c27540); se selecciona para
        # que el chip de ruta siga cubierto por el test.
        route_combo = window.catalog_include_general_combo
        route_combo.blockSignals(True)
        route_combo.setCurrentIndex(route_combo.findData("school_only"))
        route_combo.blockSignals(False)

        window._refresh_catalog_active_filter_chips()

        layout = window.catalog_active_filters_flow_layout
        texts = [layout.itemAt(index).widget().text() for index in range(layout.count())]
        self.assertFalse(window.catalog_active_filters_wrap.isHidden())
        self.assertEqual(
            texts,
            ['Texto: "pants"  ×', "Ruta: Solo escuela  ×"],
        )

    def test_remove_catalog_route_filter_token_resets_to_include_general(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        window._handle_remove_catalog_filter_token(
            ActiveFilterToken(
                key="ruta",
                display_text="Ruta: Solo escuela",
                value="Solo escuela",
            )
        )

        self.assertEqual(window.catalog_include_general_combo.currentData(), "include_general")
        window._refresh_catalog_active_filter_chips()
        texts = [
            window.catalog_active_filters_flow_layout.itemAt(index).widget().text()
            for index in range(window.catalog_active_filters_flow_layout.count())
        ]
        self.assertNotIn("Ruta: Escuela + extras generales  ×", texts)

    def test_add_from_catalog_keeps_current_page(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.catalog_snapshot_rows = [{"sku": "SKU000001"}]
        window.catalog_table.setRowCount(1)
        window.catalog_table.setColumnCount(1)
        window.catalog_table.setCurrentCell(0, 0)

        window._set_page("catalog")
        with patch.object(window, "_add_quote_item_by_sku") as add_item:
            window._handle_add_catalog_selection_to_quote()

        add_item.assert_called_once_with("SKU000001", 1)
        self.assertEqual(window.current_page_key, "catalog")

    def test_add_from_guided_keeps_current_page(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window._gfs.sku = "SKU000002"
        window.guided_qty_spin.setValue(3)

        window._set_page("guided")
        with patch.object(window, "_add_quote_item_by_sku") as add_item:
            window._handle_add_guided_selection_to_quote()

        add_item.assert_called_once_with("SKU000002", 3)
        self.assertEqual(window.current_page_key, "guided")
        self.assertEqual(window.guided_qty_spin.value(), 1)

    def test_add_from_kiosk_keeps_current_page(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.lookup_snapshot = SimpleNamespace(sku="SKU000003")

        window._set_page("kiosk")
        with patch.object(window, "_add_quote_item_by_sku") as add_item:
            window._handle_add_lookup_to_quote()

        add_item.assert_called_once_with("SKU000003", 1)
        self.assertEqual(window.current_page_key, "kiosk")

    def test_quote_and_search_nav_are_hidden_for_now(self) -> None:
        # Decisión 2026-07-05: "Presupuesto" y "Buscar" ocultos temporalmente;
        # las páginas siguen vivas para retomarlas después.
        window = QuoteSatelliteWindow(user_id=1)
        self.assertTrue(window.nav_quote_button.isHidden())
        self.assertTrue(window.nav_search_button.isHidden())
        self.assertTrue(window.kiosk_open_quote_button.isHidden())
        self.assertFalse(window.nav_kiosk_button.isHidden())
        self.assertFalse(window.nav_quicksale_button.isHidden())
        # 2026-09-02: la Libreta tomó el lugar de Tarifarios en el sidebar
        # (la página de tarifarios sigue viva, oculta).
        self.assertTrue(window.nav_tariff_button.isHidden())
        self.assertFalse(window.nav_libreta_button.isHidden())

    def test_stylesheet_includes_combo_hover_feedback(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        self.assertIn("QComboBox QAbstractItemView::item:hover", window.styleSheet())
        self.assertIn("QPushButton#secondaryButton:hover", window.styleSheet())
        self.assertIn("QPushButton#navButton:hover", window.styleSheet())
        self.assertIn("QComboBox:hover", window.styleSheet())
        self.assertIn("#a9c1d6", window.styleSheet())
        self.assertIn("QComboBox#satFilterCombo:hover", window.styleSheet())
        self.assertIn("QPushButton#chipButton[active=\"true\"]", window.styleSheet())
        self.assertIn("background: #fbf8f2;", window.styleSheet())
        self.assertIn("background: #f2ece3;", window.styleSheet())
        self.assertIn("background: #efe4d5;", window.styleSheet())

    def test_quote_cart_uses_size_column_and_cashier_style(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        self.assertEqual(window.quote_cart_table.columnCount(), 7)
        self.assertEqual(window.quote_cart_table.objectName(), "cashierCartTable")
        self.assertEqual(window.quote_cart_table.horizontalHeaderItem(0).text(), "Cantidad")
        self.assertEqual(window.quote_cart_table.horizontalHeaderItem(1).text(), "Producto")
        self.assertEqual(window.quote_cart_table.horizontalHeaderItem(2).text(), "Talla")

    def test_sidebar_shows_empty_state_without_quote_items(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.quote_cart = []

        window._refresh_quote_cart_table()

        self.assertEqual(window.sidebar_items_count_label.text(), "Sin piezas todavía")
        empty_labels = [label.text() for label in window.sidebar_items_content.findChildren(type(window.sidebar_total_label))]
        self.assertTrue(any("Aun no agregas piezas." in text for text in empty_labels))

    def test_sidebar_builds_compact_cards_for_quote_items(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.quote_cart = [
            {
                "sku": "SKU000001",
                "producto_nombre": "Bata Infantil Blanca",
                "talla": "CH",
                "escuela_nombre": "General",
                "nivel_educativo_nombre": "Sin nivel",
                "cantidad": 2,
                "precio_unitario": Decimal("65.00"),
            }
        ]

        window._refresh_quote_cart_table()

        self.assertEqual(window.quote_cart_table.item(0, 2).text(), "CH")
        cards = window.sidebar_items_content.findChildren(QFrame, "satSidebarItemCard")
        self.assertEqual(len(cards), 1)
        self.assertEqual(window.sidebar_items_count_label.text(), "1 línea · 2 piezas")
        texts = [label.text() for label in cards[0].findChildren(type(window.sidebar_total_label))]
        self.assertTrue(any("Bata Infantil Blanca" in text for text in texts))
        self.assertTrue(any("$130.00" in text for text in texts))

    def test_sidebar_remove_button_removes_quote_line(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.quote_cart = [
            {
                "sku": "SKU000001",
                "producto_nombre": "Bata Infantil Blanca",
                "escuela_nombre": "General",
                "nivel_educativo_nombre": "Sin nivel",
                "cantidad": 1,
                "precio_unitario": Decimal("65.00"),
            }
        ]
        window._refresh_quote_cart_table()

        card = window.sidebar_items_content.findChildren(QFrame, "satSidebarItemCard")[0]
        remove_button = card.findChild(QPushButton, "sidebarItemRemoveButton")
        self.assertIsNotNone(remove_button)

        QTest.mouseClick(remove_button, Qt.MouseButton.LeftButton)

        self.assertEqual(window.quote_cart, [])
        self.assertEqual(window.sidebar_items_count_label.text(), "Sin piezas todavía")

    def test_quote_line_buttons_require_selected_row(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.quote_cart = [
            {
                "sku": "SKU000001",
                "producto_nombre": "Bata Infantil Blanca",
                "escuela_nombre": "General",
                "nivel_educativo_nombre": "Sin nivel",
                "cantidad": 1,
                "precio_unitario": Decimal("65.00"),
            }
        ]

        window._refresh_quote_cart_table()
        window.quote_cart_table.clearSelection()
        window.quote_cart_table.setCurrentCell(-1, -1)
        window._apply_action_state()
        self.assertFalse(window.quote_qty_down_button.isEnabled())
        self.assertFalse(window.quote_qty_up_button.isEnabled())
        self.assertFalse(window.quote_remove_button.isEnabled())

        window.quote_cart_table.selectRow(0)
        window._apply_action_state()
        self.assertTrue(window.quote_qty_down_button.isEnabled())
        self.assertTrue(window.quote_qty_up_button.isEnabled())
        self.assertTrue(window.quote_remove_button.isEnabled())

    def test_share_button_requires_active_quote_state(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.quote_table.setRowCount(1)
        window.quote_table.setColumnCount(1)
        item = window.quote_table.item(0, 0)
        if item is None:
            from PyQt6.QtWidgets import QTableWidgetItem

            item = QTableWidgetItem("PRE-TEST")
            window.quote_table.setItem(0, 0, item)
        item.setData(Qt.ItemDataRole.UserRole, 10)
        window.quote_table.selectRow(0)

        window.selected_quote_state = "CANCELADO"
        window.selected_quote_phone = ""
        window._apply_action_state()
        self.assertFalse(window.quote_open_share_button.isEnabled())

        window.selected_quote_state = "EMITIDO"
        window._apply_action_state()
        self.assertTrue(window.quote_open_share_button.isEnabled())

    def test_window_title_and_version_show_kiosk_build_identity(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        self.assertIn("Kiosko de Presupuestos", window.windowTitle())
        self.assertTrue(window.version_label.text().startswith("Versión "))

    def test_grouped_kiosk_product_cards_use_compact_layout(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        # El flujo guiado ahora vive en el estado _gfs (refactor d4b547e).
        window._gfs.mode = "basics"
        window._gfs.piece = "Bata"
        window.catalog_snapshot_rows = [
            {
                "sku": "SKU000179",
                "producto_nombre_base": "Bata Infantil Amarillo",
                "tipo_pieza_nombre": "Bata",
            }
        ]

        card = SimpleNamespace(
            key="Bata||Bata Infantil Amarillo",
            sku="SKU000179",
            title="Bata Infantil Amarillo",
            subtitle="Tallas: Uni",
            price_label="$65.00",
        )

        button = window._build_guided_product_button(card)

        self.assertTrue(button.property("compactCard"))
        self.assertNotIn("$65.00", button.text())
        self.assertEqual(button.minimumHeight(), 68)
        self.assertEqual(button.minimumWidth(), 252)
        self.assertEqual(button.maximumWidth(), 252)
        self.assertEqual(button.sizePolicy().horizontalPolicy(), button.sizePolicy().Policy.Fixed)

    def test_school_guided_product_cards_use_same_compact_layout(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        # El flujo guiado ahora vive en el estado _gfs (refactor d4b547e).
        window._gfs.mode = "school"
        window._gfs.school = "Colegio Mexico"
        window.catalog_snapshot_rows = [
            {
                "sku": "SKU000200",
                "producto_nombre_base": "Falda Escolar Tabla",
                "tipo_pieza_nombre": "Falda",
            }
        ]

        card = SimpleNamespace(
            key="Falda||Falda Escolar Tabla",
            sku="SKU000200",
            title="Falda Escolar Tabla",
            subtitle="Tallas: 10, 12",
            price_label="$199.00",
        )

        button = window._build_guided_product_button(card)

        self.assertTrue(button.property("compactCard"))
        self.assertEqual(button.minimumHeight(), 68)
        self.assertEqual(button.minimumWidth(), 252)
        self.assertEqual(button.maximumWidth(), 252)
        self.assertEqual(button.sizePolicy().horizontalPolicy(), button.sizePolicy().Policy.Fixed)

    def test_guided_piece_buttons_use_compact_symmetric_grid(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)

        options = [
            SimpleNamespace(key="Camisa", label="Camisa", enabled=True, group_label="Prendas principales"),
            SimpleNamespace(key="Playera", label="Playera", enabled=True, group_label="Prendas principales"),
            SimpleNamespace(key="Calceta", label="Calceta", enabled=True, group_label="Accesorios"),
            SimpleNamespace(key="Corbata", label="Corbata", enabled=True, group_label="Accesorios"),
            SimpleNamespace(key="Bata", label="Bata", enabled=True, group_label="Especial"),
        ]

        window._rebuild_guided_piece_buttons(options)

        first_button = window.guided_piece_buttons["Camisa"]
        self.assertTrue(first_button.property("compactChoice"))
        self.assertEqual(first_button.minimumHeight(), 42)
        self.assertEqual(first_button.maximumWidth(), 170)
        self.assertEqual(window.guided_piece_groups_layout.count(), 6)

    def test_guided_product_cards_use_flow_layout(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.guided_mode = "basics"
        window.guided_selected_piece = "Camisa"
        cards = [
            SimpleNamespace(key="a", sku="SKU1", title="Camisa Azul", subtitle="5 tallas disponibles", price_label="$139.00"),
            SimpleNamespace(key="b", sku="SKU2", title="Camisa Blanca", subtitle="11 tallas disponibles", price_label="$139.00"),
        ]

        window._rebuild_guided_product_buttons(cards)

        self.assertIsInstance(window.guided_product_flow_layout, FlowLayout)
        self.assertEqual(window.guided_product_flow_layout.count(), 2)

    def test_guided_variant_buttons_use_flow_layout_and_compact_size(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        options = [
            SimpleNamespace(sku="SKU-1", label="Talla 10 · $239.00", price_label="$239.00"),
            SimpleNamespace(sku="SKU-2", label="Talla 12 · $239.00", price_label="$239.00"),
            SimpleNamespace(sku="SKU-3", label="Talla 14 · $259.00", price_label="$259.00"),
        ]

        window._rebuild_guided_variant_buttons(options)

        first_button = window.guided_variant_buttons["SKU-1"]
        first_group = window.guided_variant_groups_layout.itemAt(0).layout()
        second_group = window.guided_variant_groups_layout.itemAt(1).layout()
        self.assertIsInstance(first_group, FlowLayout)
        self.assertIsInstance(second_group, FlowLayout)
        self.assertTrue(first_button.property("compactChoice"))
        self.assertEqual(first_button.minimumHeight(), 42)
        self.assertEqual(window.guided_variant_groups_layout.count(), 2)

    def test_guided_reset_steps_returns_to_school_start(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window.guided_mode = "basics"
        window._gfs.level = "Primaria"
        window._gfs.school = "Colegio Mexico"
        window._gfs.gender = "OFICIAL"
        window._gfs.profile = "NINA"
        window._gfs.bucket = "EXTRAS"
        window._gfs.piece = "Bata"
        window._gfs.product_key = "Bata||Bata Infantil Blanca"
        window._gfs.sku = "SKU000001"
        window.guided_qty_spin.setValue(4)

        with patch.object(window, "_refresh_guided_browser") as refresh_guided_browser:
            window._handle_guided_reset_steps()

        self.assertEqual(window._gfs.mode, "school")
        self.assertEqual(window._gfs.level, "")
        self.assertEqual(window._gfs.school, "")
        self.assertEqual(window._gfs.gender, "TODOS")
        self.assertEqual(window._gfs.profile, "TODOS")
        self.assertEqual(window._gfs.bucket, "TODOS")
        self.assertEqual(window._gfs.piece, "")
        self.assertEqual(window._gfs.product_key, "")
        self.assertEqual(window._gfs.sku, "")
        self.assertEqual(window.guided_qty_spin.value(), 1)
        refresh_guided_browser.assert_called_once()

    def test_guided_basics_button_moves_to_clean_basics_route(self) -> None:
        window = QuoteSatelliteWindow(user_id=1)
        window._gfs.mode = "school"
        window._gfs.level = "Primaria"
        window._gfs.school = "Colegio Mexico"
        window._gfs.piece = "Camisa"
        window._gfs.sku = "SKU000002"
        window.guided_qty_spin.setValue(3)

        with patch.object(window, "_refresh_guided_browser") as refresh_guided_browser:
            window._handle_guided_go_to_basics()

        self.assertEqual(window._gfs.mode, "basics")
        self.assertEqual(window._gfs.level, "")
        self.assertEqual(window._gfs.school, "")
        self.assertEqual(window._gfs.bucket, "BASICO")
        self.assertEqual(window._gfs.piece, "")
        self.assertEqual(window._gfs.sku, "")
        self.assertEqual(window.guided_qty_spin.value(), 1)
        refresh_guided_browser.assert_called_once()

    def test_reveal_saved_quote_switches_filter_and_search_page(self) -> None:
        # Regresión de 4d13bea (reparada): la página "search" quedó fuera del
        # stack pero _reveal_saved_quote y "Ir a buscar" seguían navegando a
        # ella (KeyError tras guardar/emitir). Restaurada al final del stack.
        window = QuoteSatelliteWindow(user_id=1)
        fake_session = Mock()
        session_cm = MagicMock()
        session_cm.__enter__.return_value = fake_session
        session_cm.__exit__.return_value = False

        window._set_page("quote")
        window.quote_state_combo.setCurrentIndex(0)

        with (
            # Los presupuestos guardados viven en quote_satellite_presupuestos desde 2026-11-30.
            patch("pos_uniformes.ui.kiosko.quote_satellite_presupuestos.get_session", return_value=session_cm),
            patch.object(window, "_refresh_quotes") as refresh_quotes,
        ):
            window._reveal_saved_quote(quote_id=77, state_filter="EMITIDO")

        self.assertEqual(window.quote_state_combo.currentData(), "EMITIDO")
        refresh_quotes.assert_called_once_with(fake_session, preferred_quote_id=77)
        self.assertEqual(window.current_page_key, "search")


if __name__ == "__main__":
    unittest.main()
