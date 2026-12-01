"""Los presupuestos guardados del kiosko: lista, detalle, emitir, cancelar,
imprimir, WhatsApp, los guardados sin conexión y el tarifario por escuela.

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(fase 4 del plan de arquitectura, sección 3). `QuoteSatelliteWindow` hereda de
`PresupuestosGuardadosMixin`, así que se llaman igual que antes
(`self._refresh_quotes(...)`, etc.) y usan el mismo estado (`self.quote_table`,
`self.tariff_school_combo`...).

Para las pruebas: lo que aquí se usa de `get_session` y de los servicios se
parcha en ESTE módulo (`pos_uniformes.ui.kiosko.quote_satellite_presupuestos`), no en
la ventana.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from urllib.parse import quote
import webbrowser

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.offline_quote_storage_service import (
    delete_offline_quote,
    get_offline_quote,
    list_offline_quotes,
)
from pos_uniformes.services.kiosko.quote_action_service import cancel_quote, emit_quote
from pos_uniformes.services.kiosko.quote_detail_service import load_quote_detail_snapshot
from pos_uniformes.services.kiosko.quote_editor_service import load_quote_editor_snapshot
from pos_uniformes.services.kiosko.quote_snapshot_service import build_quote_history_input_rows, load_quote_snapshot_rows
from pos_uniformes.services.kiosko.quote_whatsapp_service import build_quote_whatsapp_view
from pos_uniformes.ui.dialogs.printable_text_dialog import open_printable_text_dialog
from pos_uniformes.ui.helpers.quote_cart_view_helper import build_quote_cart_view
from pos_uniformes.ui.helpers.quote_detail_helper import (
    build_empty_quote_detail_view,
    build_error_quote_detail_view,
    build_quote_detail_view,
)
from pos_uniformes.ui.helpers.quote_feedback_helper import build_quote_guard_feedback
from pos_uniformes.ui.helpers.quote_satellite_filter_helper import build_quote_satellite_rows
from pos_uniformes.ui.helpers.quote_summary_helper import build_quote_summary_view
from pos_uniformes.ui.helpers.quote_table_row_helper import build_quote_table_row_views
from pos_uniformes.ui.helpers.satelite_pantalla_helper import (
    _configure_satellite_table,
    _style_badge,
    _table_item,
)
from pos_uniformes.ui.helpers.satelite_textos_helper import (
    _build_cart_ticket_text,
    _build_offline_whatsapp_message,
    _build_snapshot_ticket_text,
    _normalize_whatsapp_phone,
    _quote_result_message,
)

# El mismo logger de antes, para que el log del kiosko no cambie.
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


class PresupuestosGuardadosMixin:
    """Métodos de presupuestos guardados de `QuoteSatelliteWindow` (ver el docstring del módulo)."""

    def _build_share_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        action_card = QGroupBox("Salida del presupuesto")
        action_layout = QVBoxLayout()
        action_layout.setSpacing(10)
        self.share_status_label.setObjectName("satStatus")
        self.share_back_search_button.setObjectName("ghostButton")
        self.share_refresh_button.setObjectName("secondaryButton")
        self.quote_whatsapp_button.setObjectName("secondaryButton")
        self.quote_print_button.setObjectName("primaryButton")
        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        button_row.addWidget(self.share_back_search_button)
        button_row.addWidget(self.share_refresh_button)
        button_row.addStretch()
        button_row.addWidget(self.quote_whatsapp_button)
        button_row.addWidget(self.quote_print_button)
        action_layout.addWidget(self.share_status_label)
        action_layout.addLayout(button_row)
        action_card.setLayout(action_layout)

        detail_card = QGroupBox("Detalle listo para salida")
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        self.share_customer_label.setObjectName("satDetailTitle")
        self.share_meta_label.setObjectName("satDetailMeta")
        self.share_meta_label.setWordWrap(True)
        self.share_notes_label.setObjectName("satDetailNotes")
        self.share_notes_label.setWordWrap(True)
        self.share_detail_table.setColumnCount(6)
        self.share_detail_table.setHorizontalHeaderLabels(["SKU", "Producto", "Talla", "Cantidad", "Precio", "Subtotal"])
        self.share_detail_table.verticalHeader().setVisible(False)
        self.share_detail_table.setAlternatingRowColors(True)
        self.share_detail_table.setSelectionBehavior(self.share_detail_table.SelectionBehavior.SelectRows)
        _configure_satellite_table(
            self.share_detail_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5),
        )
        detail_layout.addWidget(self.share_customer_label)
        detail_layout.addWidget(self.share_meta_label)
        detail_layout.addWidget(self.share_notes_label)
        detail_layout.addWidget(self.share_detail_table)
        detail_card.setLayout(detail_layout)

        layout.addWidget(action_card)
        layout.addWidget(detail_card, 1)
        page.setLayout(layout)
        return page

    def _build_tariff_page(self) -> QWidget:
        from PyQt6.QtGui import QFontDatabase
        from pos_uniformes.ui.helpers.ticket_print_layout_helper import TICKET_FONT_POINT_SIZE

        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # — Selector de escuela —
        selector_card = QGroupBox("Selecciona una escuela")
        selector_layout = QHBoxLayout()
        selector_layout.setSpacing(10)
        self.tariff_school_combo.setMinimumWidth(280)
        self.tariff_school_combo.setPlaceholderText("Elige escuela...")
        self.tariff_generate_button.setObjectName("primaryButton")
        self.tariff_print_button.setObjectName("secondaryButton")
        self.tariff_print_button.setEnabled(False)
        selector_layout.addWidget(self.tariff_school_combo, 1)
        selector_layout.addWidget(self.tariff_generate_button)
        selector_layout.addWidget(self.tariff_print_button)
        selector_card.setLayout(selector_layout)

        # — Vista previa —
        preview_card = QGroupBox("Vista previa del tarifario")
        preview_layout = QVBoxLayout()
        mono_family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        self.tariff_preview.setStyleSheet(
            f'QTextEdit {{ font-family: "{mono_family}"; font-size: {TICKET_FONT_POINT_SIZE}pt;'
            f" font-weight: bold; }}"
        )
        self.tariff_preview.setPlaceholderText("Selecciona una escuela y presiona Generar.")
        preview_layout.addWidget(self.tariff_preview)
        preview_card.setLayout(preview_layout)

        layout.addWidget(selector_card)
        layout.addWidget(preview_card, 1)
        page.setLayout(layout)
        return page

    def _build_offline_saved_panel(self) -> QGroupBox:
        box = QGroupBox("Guardados localmente (sin conexion)")
        box.setObjectName("infoCard")
        layout = QVBoxLayout()
        layout.setSpacing(8)

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Folio", "Cliente", "Total", "Acciones"])
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(table.SelectionBehavior.SelectRows)
        table.setEditTriggers(table.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setMinimumHeight(120)
        table.setMaximumHeight(220)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, header.ResizeMode.Stretch)
        header.setSectionResizeMode(2, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, header.ResizeMode.ResizeToContents)

        self.offline_saved_quotes_table = table
        self.offline_saved_box = box
        layout.addWidget(table)
        box.setLayout(layout)
        box.setVisible(False)
        return box

    def _refresh_offline_saved_list(self) -> None:
        if self.offline_saved_quotes_table is None or self.offline_saved_box is None:
            return
        quotes = list_offline_quotes()
        self.offline_saved_box.setVisible(bool(quotes))
        table = self.offline_saved_quotes_table
        table.setRowCount(len(quotes))
        for row_idx, q in enumerate(quotes):
            folio = str(q.get("folio", ""))
            table.setItem(row_idx, 0, _table_item(folio))
            table.setItem(row_idx, 1, _table_item(str(q.get("client_name", ""))))
            table.setItem(row_idx, 2, _table_item(f"${q.get('total', '0')}"))
            btn_widget = QWidget()
            btn_layout = QHBoxLayout()
            btn_layout.setContentsMargins(4, 2, 4, 2)
            btn_layout.setSpacing(4)
            print_btn = QPushButton("Imprimir")
            print_btn.setObjectName("ghostButton")
            del_btn = QPushButton("Eliminar")
            del_btn.setObjectName("dangerButton")
            print_btn.clicked.connect(lambda _checked, f=folio: self._handle_print_offline_quote(f))
            del_btn.clicked.connect(lambda _checked, f=folio: self._handle_delete_offline_quote(f))
            btn_layout.addWidget(print_btn)
            btn_layout.addWidget(del_btn)
            btn_widget.setLayout(btn_layout)
            table.setCellWidget(row_idx, 3, btn_widget)

    def _handle_print_offline_quote(self, folio: str) -> None:
        q = get_offline_quote(folio)
        if q is None:
            QMessageBox.warning(self, "No encontrado", f"El presupuesto {folio} no existe.")
            return
        from datetime import date
        try:
            validity_str = q.get("validity_date", "")
            validity_date = date.fromisoformat(validity_str) if validity_str else None
        except Exception:
            validity_date = None
        cart_view = build_quote_cart_view(q.get("cart", []))
        content = _build_cart_ticket_text(
            folio=folio,
            client_name=str(q.get("client_name", "Sin cliente")),
            cart=q.get("cart", []),
            total=cart_view.total,
            validity_date=validity_date,
            notes=str(q.get("notes", "")),
        )
        open_printable_text_dialog(self, f"Presupuesto {folio}", content)

    def _handle_delete_offline_quote(self, folio: str) -> None:
        reply = QMessageBox.question(
            self,
            "Eliminar presupuesto local",
            f"¿Eliminar el presupuesto {folio} del almacenamiento local?\nEsta accion no se puede deshacer.",
        )
        if reply == QMessageBox.StandardButton.Yes:
            delete_offline_quote(folio)
            # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
            logger.info(
                "Presupuesto local %s eliminado (atiende %s)", folio, self._quien_esta_atendiendo()
            )
            self._refresh_offline_saved_list()

    def _refresh_offline_quotes(self) -> None:
        """Popula quote_table con los presupuestos guardados localmente."""
        from datetime import date as _date
        quotes = list_offline_quotes()
        self.quote_table.setRowCount(len(quotes))
        for row_index, q in enumerate(quotes):
            folio = str(q.get("folio", ""))
            client = str(q.get("client_name", ""))
            total = f"${q.get('total', '0')}"
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_label = _date.fromisoformat(validity_str).strftime("%d/%m/%Y") if validity_str else ""
            except Exception:
                validity_label = validity_str
            created_str = str(q.get("created_at", ""))[:10]
            values = [folio, client, "LOCAL", total, "", validity_label, created_str]
            for col, val in enumerate(values):
                self.quote_table.setItem(row_index, col, _table_item(val))
            item = self.quote_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, folio)
        self.quote_status_label.setText(
            f"{len(quotes)} presupuesto(s) guardado(s) localmente."
            if quotes else "Sin presupuestos locales aun."
        )
        self._offline_selected_quote = None
        self.selected_quote_state = ""
        self.selected_quote_phone = ""
        self._apply_quote_detail_view(build_empty_quote_detail_view())
        self._apply_share_detail_view(build_empty_quote_detail_view())
        self.share_status_label.setText("Selecciona un presupuesto local para compartirlo.")
        self._apply_action_state()

    def _build_history_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(12)

        history_box = QGroupBox("Presupuestos recientes")
        history_layout = QVBoxLayout()
        history_layout.setSpacing(10)
        self.quote_search_input.setPlaceholderText("Buscar por folio, cliente, telefono o SKU")
        self.quote_search_input.setClearButtonEnabled(True)
        self.quote_state_combo.addItem("Estado: todos", "")
        self.quote_state_combo.addItem("Emitidos", "EMITIDO")
        self.quote_state_combo.addItem("Vencidos", "VENCIDO")
        self.quote_state_combo.addItem("Borradores", "BORRADOR")
        self.quote_state_combo.addItem("Cancelados", "CANCELADO")
        self.quote_state_combo.addItem("Convertidos", "CONVERTIDO")
        self.quote_refresh_button.setObjectName("ghostButton")
        self.quote_resume_button.setObjectName("secondaryButton")
        self.quote_emit_selected_button.setObjectName("secondaryButton")
        self.quote_open_share_button.setObjectName("ghostButton")
        self.quote_cancel_button.setObjectName("dangerButton")
        self.quote_status_label.setObjectName("satStatus")

        filters = QHBoxLayout()
        filters.setSpacing(8)
        filters.addWidget(self.quote_search_input, 1)
        filters.addWidget(self.quote_state_combo)
        filters.addWidget(self.quote_refresh_button)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.quote_resume_button)
        actions.addWidget(self.quote_emit_selected_button)
        actions.addWidget(self.quote_open_share_button)
        actions.addStretch()
        actions.addWidget(self.quote_cancel_button)

        self.quote_table.setColumnCount(7)
        self.quote_table.setHorizontalHeaderLabels(
            ["Folio", "Cliente", "Estado", "Total", "Usuario", "Vigencia", "Fecha"]
        )
        self.quote_table.verticalHeader().setVisible(False)
        self.quote_table.setAlternatingRowColors(True)
        self.quote_table.setSelectionBehavior(self.quote_table.SelectionBehavior.SelectRows)
        self.quote_table.setMinimumHeight(320)
        _configure_satellite_table(
            self.quote_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5, 6),
        )

        self.quote_action_hint_label.setObjectName("quoteActionHint")
        history_layout.addWidget(self.quote_status_label)
        history_layout.addLayout(filters)
        history_layout.addLayout(actions)
        history_layout.addWidget(self.quote_action_hint_label)
        history_layout.addWidget(self.quote_table)
        history_box.setLayout(history_layout)

        detail_box = QGroupBox("Detalle seleccionado")
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        self.quote_customer_label.setObjectName("satDetailTitle")
        self.quote_meta_label.setObjectName("satDetailMeta")
        self.quote_meta_label.setWordWrap(True)
        self.quote_notes_label.setObjectName("satDetailNotes")
        self.quote_notes_label.setWordWrap(True)
        self.quote_detail_table.setColumnCount(6)
        self.quote_detail_table.setHorizontalHeaderLabels(["SKU", "Producto", "Talla", "Cantidad", "Precio", "Subtotal"])
        self.quote_detail_table.verticalHeader().setVisible(False)
        self.quote_detail_table.setAlternatingRowColors(True)
        self.quote_detail_table.setSelectionBehavior(self.quote_detail_table.SelectionBehavior.SelectRows)
        _configure_satellite_table(
            self.quote_detail_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5),
        )
        detail_layout.addWidget(self.quote_customer_label)
        detail_layout.addWidget(self.quote_meta_label)
        detail_layout.addWidget(self.quote_notes_label)
        detail_layout.addWidget(self.quote_detail_table)
        detail_box.setLayout(detail_layout)

        layout.addWidget(history_box)
        layout.addWidget(detail_box, 1)
        panel.setLayout(layout)
        return panel

    def _handle_quote_filters_changed(self) -> None:
        if self.offline_mode:
            # Los presupuestos locales no tienen estados que filtrar; solo se
            # re-pinta la lista local (sin tocar la DB, que bloquearia 5s).
            self._refresh_offline_quotes()
            return
        try:
            with get_session() as session:
                self._refresh_quotes(session)
            self._set_status("Filtros aplicados.")
        except SQLAlchemyError as exc:
            QMessageBox.critical(self, "No se pudo filtrar", str(exc))

    def _refresh_quotes(self, session, preferred_quote_id: int | None = None) -> None:
        selected_quote_id = preferred_quote_id if preferred_quote_id is not None else self._selected_quote_id()
        quote_snapshots = build_quote_history_input_rows(load_quote_snapshot_rows(session, limit=300))
        rows = build_quote_satellite_rows(
            quote_snapshots=quote_snapshots,
            search_text=self.quote_search_input.text(),
            state_filter=str(self.quote_state_combo.currentData() or ""),
        )
        summary_view = build_quote_summary_view(
            visible_count=len(rows),
            search_text=self.quote_search_input.text(),
            state_filter_value=self.quote_state_combo.currentData(),
            state_filter_text=self.quote_state_combo.currentText(),
        )
        self.quote_rows = rows

        row_views = build_quote_table_row_views(rows)
        self.quote_table.setRowCount(len(row_views))
        for row_index, row_view in enumerate(row_views):
            for column_index, value in enumerate(row_view.values):
                self.quote_table.setItem(row_index, column_index, _table_item(value))
            item = self.quote_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, row_view.quote_id)
            _style_badge(self.quote_table.item(row_index, 2), row_view.status_tone)
            _style_badge(self.quote_table.item(row_index, 3), row_view.total_tone)
        self.quote_status_label.setText(summary_view.status_label)

        restored = False
        if selected_quote_id is not None:
            self.quote_table.blockSignals(True)
            for row_index in range(self.quote_table.rowCount()):
                item = self.quote_table.item(row_index, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == selected_quote_id:
                    self.quote_table.setCurrentCell(row_index, 0)
                    self.quote_table.selectRow(row_index)
                    restored = True
                    break
            self.quote_table.blockSignals(False)
        if not restored and self.quote_table.rowCount() > 0:
            self.quote_table.selectRow(0)

        self._refresh_quote_detail(self._selected_quote_id())
        self._apply_action_state()

    def _reveal_saved_quote(self, *, quote_id: int, state_filter: str) -> None:
        self._set_quote_state_filter(state_filter)
        with get_session() as session:
            self._refresh_quotes(session, preferred_quote_id=quote_id)
        self._set_page("search")

    def _set_quote_state_filter(self, state_filter: str) -> None:
        normalized_filter = str(state_filter or "").strip().upper()
        self.quote_state_combo.blockSignals(True)
        try:
            target_index = 0
            for index in range(self.quote_state_combo.count()):
                item_value = str(self.quote_state_combo.itemData(index) or "").strip().upper()
                if item_value == normalized_filter:
                    target_index = index
                    break
            self.quote_state_combo.setCurrentIndex(target_index)
        finally:
            self.quote_state_combo.blockSignals(False)

    def _handle_quote_selection(self) -> None:
        if self.offline_mode:
            self._refresh_offline_quote_detail(self._selected_offline_folio())
        else:
            self._refresh_quote_detail(self._selected_quote_id())
        self._apply_action_state()

    def _handle_open_share_page(self) -> None:
        if self.offline_mode:
            if self._offline_selected_quote is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto antes de abrir Compartir.")
                return
        elif self._selected_quote_id() is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto antes de abrir Compartir.")
            return
        self._set_page("share")

    def _handle_refresh_selected_quote_detail(self) -> None:
        self._refresh_quote_detail(self._selected_quote_id())
        if self._selected_quote_id() is not None:
            self._set_status("Detalle actualizado para compartir.")

    def _refresh_offline_quote_detail(self, folio: str | None) -> None:
        from datetime import date as _date
        from decimal import Decimal as _Decimal
        if folio is None:
            self._offline_selected_quote = None
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._apply_quote_detail_view(build_empty_quote_detail_view())
            self._apply_share_detail_view(build_empty_quote_detail_view())
            self.share_status_label.setText("Selecciona un presupuesto local para compartirlo.")
            return
        q = get_offline_quote(folio)
        if q is None:
            self._offline_selected_quote = None
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._apply_quote_detail_view(build_error_quote_detail_view(f"No se encontro el presupuesto {folio}"))
            self._apply_share_detail_view(build_error_quote_detail_view(f"No se encontro el presupuesto {folio}"))
            self.share_status_label.setText(f"No se encontro el presupuesto {folio}.")
            return
        self._offline_selected_quote = q
        self.selected_quote_state = "EMITIDO"
        phone = str(q.get("client_phone", ""))
        self.selected_quote_phone = phone if phone.strip() else ""
        validity_str = str(q.get("validity_date", ""))
        try:
            validity_label = _date.fromisoformat(validity_str).strftime("%d/%m/%Y") if validity_str else "Sin vigencia"
        except Exception:
            validity_label = validity_str or "Sin vigencia"
        cart = q.get("cart", [])
        detail_rows = [
            {
                "sku": str(item.get("sku", "")),
                "description": str(item.get("producto_nombre") or item.get("sku", "")),
                "size_label": str(item.get("talla") or "-"),
                "quantity": int(item.get("cantidad", 1)),
                "unit_price": str(_Decimal(str(item.get("precio_unitario", "0"))).quantize(_Decimal("0.01"))),
                "subtotal": str((_Decimal(str(item.get("precio_unitario", "0"))) * int(item.get("cantidad", 1))).quantize(_Decimal("0.01"))),
                "tipo_pieza": str(item.get("tipo_pieza_nombre") or item.get("tipo_pieza", "")),
            }
            for item in cart
        ]
        detail_view = build_quote_detail_view(
            folio=folio,
            client_name=str(q.get("client_name", "Sin cliente")),
            status_label="LOCAL",
            phone_text=phone or "Sin telefono",
            total=str(q.get("total", "0")),
            validity_label=validity_label,
            user_label="local",
            notes_text=str(q.get("notes", "")),
            detail_rows=detail_rows,
        )
        self._apply_quote_detail_view(detail_view)
        self._apply_share_detail_view(detail_view)
        self.share_status_label.setText(f"Presupuesto local {folio} listo para imprimir o compartir.")

    def _refresh_quote_detail(self, quote_id: int | None) -> None:
        if quote_id is None:
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._current_share_snapshot = None
            self._apply_quote_detail_view(build_empty_quote_detail_view())
            self._apply_share_detail_view(build_empty_quote_detail_view())
            self.share_status_label.setText("Selecciona un presupuesto desde Buscar.")
            return
        try:
            with get_session() as session:
                quote_snapshot = load_quote_detail_snapshot(session, quote_id=quote_id)
            self._current_share_snapshot = quote_snapshot
            self.selected_quote_state = str(quote_snapshot.status_label)
            self.selected_quote_phone = (
                ""
                if str(quote_snapshot.phone_text).strip().lower() == "sin telefono"
                else str(quote_snapshot.phone_text)
            )
            detail_view = build_quote_detail_view(
                folio=quote_snapshot.folio,
                client_name=quote_snapshot.customer_label,
                status_label=quote_snapshot.status_label,
                phone_text=quote_snapshot.phone_text,
                total=quote_snapshot.total,
                validity_label=quote_snapshot.validity_label,
                user_label=quote_snapshot.user_label,
                notes_text=quote_snapshot.notes_text,
                detail_rows=[
                    {
                        "sku": detail.sku,
                        "description": detail.description,
                        "size_label": detail.size_label,
                        "quantity": detail.quantity,
                        "unit_price": detail.unit_price,
                        "subtotal": detail.subtotal,
                    }
                    for detail in quote_snapshot.detail_rows
                ],
            )
            self._apply_quote_detail_view(detail_view)
            self._apply_share_detail_view(detail_view)
            self.share_status_label.setText(
                f"Presupuesto {quote_snapshot.folio} listo para compartir por WhatsApp o imprimir."
            )
        except Exception as exc:  # noqa: BLE001
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._current_share_snapshot = None
            self._apply_quote_detail_view(build_error_quote_detail_view(str(exc)))
            self._apply_share_detail_view(build_error_quote_detail_view(str(exc)))
            self.share_status_label.setText("No se pudo cargar el detalle para compartir.")

    def _apply_quote_detail_view(self, detail_view) -> None:
        self.quote_customer_label.setText(detail_view.customer_label)
        self.quote_meta_label.setText(detail_view.meta_label)
        self.quote_notes_label.setText(detail_view.notes_label)
        self.quote_detail_table.setRowCount(len(detail_view.detail_rows))
        for row_index, detail in enumerate(detail_view.detail_rows):
            values = [
                detail.sku,
                detail.description,
                detail.size_label,
                detail.quantity,
                detail.unit_price,
                detail.subtotal,
            ]
            for column_index, value in enumerate(values):
                self.quote_detail_table.setItem(row_index, column_index, _table_item(value))

    def _apply_share_detail_view(self, detail_view) -> None:
        self.share_customer_label.setText(detail_view.customer_label)
        self.share_meta_label.setText(detail_view.meta_label)
        self.share_notes_label.setText(detail_view.notes_label)
        self.share_detail_table.setRowCount(len(detail_view.detail_rows))
        for row_index, detail in enumerate(detail_view.detail_rows):
            values = [
                detail.sku,
                detail.description,
                detail.size_label,
                detail.quantity,
                detail.unit_price,
                detail.subtotal,
            ]
            for column_index, value in enumerate(values):
                self.share_detail_table.setItem(row_index, column_index, _table_item(value))

    def _refresh_tariff_schools(self, session=None) -> None:
        previous = self.tariff_school_combo.currentData()
        self.tariff_school_combo.blockSignals(True)
        self.tariff_school_combo.clear()

        if session is not None:
            from pos_uniformes.services.escuelas.school_tariff_service import list_schools_for_tariff
            schools = list_schools_for_tariff(session)
            for s in schools:
                # userData = (escuela_id, nivel_id) para poder filtrar al generar
                self.tariff_school_combo.addItem(s["display_name"], (s["escuela_id"], s["nivel_id"]))
        else:
            # Modo offline: extraer escuelas del cache local
            seen: set[str] = set()
            schools_offline: list[str] = []
            for row in self.catalog_snapshot_rows:
                name = str(row.get("escuela_nombre") or "").strip()
                if name and name not in seen:
                    seen.add(name)
                    schools_offline.append(name)
            schools_offline.sort()
            for name in schools_offline:
                self.tariff_school_combo.addItem(name, name)

        if previous is not None:
            for i in range(self.tariff_school_combo.count()):
                if self.tariff_school_combo.itemData(i) == previous:
                    self.tariff_school_combo.setCurrentIndex(i)
                    break
        self.tariff_school_combo.blockSignals(False)

    def _handle_generate_tariff(self) -> None:
        from pos_uniformes.services.escuelas.school_tariff_text_service import build_school_tariff_text

        escuela_data = self.tariff_school_combo.currentData()
        if escuela_data is None:
            self._set_status("Selecciona una escuela primero.")
            return
        try:
            if self.offline_mode:
                tariff = self._build_tariff_from_cache(str(self.tariff_school_combo.currentText()))
            else:
                from pos_uniformes.services.escuelas.school_tariff_service import build_school_tariff
                escuela_id, nivel_id = escuela_data if isinstance(escuela_data, tuple) else (escuela_data, None)
                with get_session() as session:
                    tariff = build_school_tariff(session, escuela_id, nivel_id=nivel_id)
            from pos_uniformes.services.negocio.business_info_cache_service import (
                datos_del_negocio,
            )

            nombre, telefono, direccion = datos_del_negocio()
            text = build_school_tariff_text(
                tariff=tariff,
                business_name=nombre,
                business_phone=telefono,
                business_address=direccion,
            )
            self._current_tariff = tariff
            # Vista previa HTML moderna; plain text solo va a impresión
            try:
                from pos_uniformes.services.escuelas.school_tariff_preview_service import build_school_tariff_html
                self.tariff_preview.setHtml(build_school_tariff_html(
                    tariff=tariff,
                    business_name=business_name,
                    business_phone=business_phone,
                ))
            except Exception:
                self.tariff_preview.setPlainText(text)
            self.tariff_print_button.setEnabled(True)
            n = len(tariff.get("productos", []))
            self._set_status(f"Tarifario generado: {tariff['escuela_nombre']} — {n} productos.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al generar tarifario", str(exc))

    def _build_tariff_from_cache(self, escuela_nombre: str) -> dict:
        """Construye tarifario desde catalog_snapshot_rows (modo offline)."""
        from decimal import Decimal
        from pos_uniformes.services.escuelas.school_tariff_service import (
            _merge_same_price_products,
            _talla_sort_key,
            _tariff_product_sort_key,
        )

        rows = [
            r for r in self.catalog_snapshot_rows
            if str(r.get("escuela_nombre") or "").strip() == escuela_nombre
        ]

        # Agrupar por nombre_base (producto)
        import re
        products: dict[str, dict] = {}
        for r in rows:
            name = str(r.get("producto_nombre_base") or r.get("producto_nombre") or "")
            tipo_pieza = str(r.get("tipo_pieza_nombre") or "")
            # Limpiar nombre de escuela y "Ad hoc"
            cleaned = re.sub(re.escape(escuela_nombre), "", name, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r"\bAd\s+hoc\b", "", cleaned, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
            genero = str(r.get("producto_genero") or "").strip().upper()
            color = str(r.get("color") or "").strip()
            key = cleaned or name
            if key not in products:
                products[key] = {"tipo_pieza": tipo_pieza, "tallas": [], "genero": genero, "colores": set()}
            products[key]["tallas"].append({
                "talla": str(r.get("talla") or "U"),
                "precio": Decimal(str(r.get("precio_venta") or 0)),
            })
            if color:
                products[key]["colores"].add(color)

        result_products: list[dict] = []
        for nombre, data in products.items():
            # Deduplicar y ordenar tallas
            seen: set[str] = set()
            unique: list[dict] = []
            for t in data["tallas"]:
                if t["talla"] not in seen:
                    seen.add(t["talla"])
                    unique.append(t)
            unique.sort(key=lambda t: _talla_sort_key(t["talla"]))
            result_products.append({
                "nombre": nombre,
                "tipo_pieza": data["tipo_pieza"],
                "tallas": unique,
                "genero": data.get("genero", ""),
                "colores": sorted(data.get("colores", set())),
            })

        result_products.sort(key=lambda p: _tariff_product_sort_key(p.get("tipo_pieza", "")))
        merged = _merge_same_price_products(result_products)

        return {"escuela_nombre": escuela_nombre, "productos": merged}

    def _handle_print_tariff(self) -> None:
        if not self._current_tariff:
            self._set_status("Genera un tarifario primero.")
            return

        # ── Diálogo táctil de selección de género ───────────────────────
        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton,
        )
        from PyQt6.QtCore import Qt

        _SS_CARD = (
            "QFrame { background:#FFF8F5; border:2px solid #E2C9BE;"
            " border-radius:14px; }"
        )
        _SS_CARD_PRESSED = (
            "QFrame { background:#7B2D14; border:3px solid #C96030;"
            " border-radius:14px; }"
        )

        genero_result: list = [None]

        class _GenderCard(QFrame):
            def __init__(self_, icon_str, label_str, value):
                super().__init__()
                self_._value = value
                self_.setCursor(Qt.CursorShape.PointingHandCursor)
                self_.setFixedSize(148, 172)
                self_.setStyleSheet(_SS_CARD)
                vbox = QVBoxLayout(self_)
                vbox.setAlignment(Qt.AlignmentFlag.AlignCenter)
                vbox.setSpacing(6)
                vbox.setContentsMargins(8, 16, 8, 16)
                lbl_icon = QLabel(icon_str)
                lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_icon.setStyleSheet(
                    "font-size:52px; background:transparent; border:none;"
                )
                lbl_text = QLabel(label_str)
                lbl_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_text.setWordWrap(True)
                lbl_text.setStyleSheet(
                    "font-size:13px; font-weight:bold;"
                    " background:transparent; border:none; color:#4A1505;"
                )
                vbox.addWidget(lbl_icon)
                vbox.addWidget(lbl_text)

            def mousePressEvent(self_, _ev):
                self_.setStyleSheet(_SS_CARD_PRESSED)
                genero_result[0] = self_._value
                dlg.accept()

        dlg = QDialog(self)
        dlg.setWindowTitle("¿Para quién es el tarifario?")
        dlg.setFixedWidth(520)

        outer = QVBoxLayout(dlg)
        outer.setSpacing(20)
        outer.setContentsMargins(24, 24, 24, 20)

        ttl = QLabel("¿Para quién es el tarifario?")
        ttl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ttl.setStyleSheet(
            "font-size:17px; font-weight:bold; color:#4A1505; margin-bottom:4px;"
        )
        outer.addWidget(ttl)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)
        for icon_s, label_s, val in [
            ("👨‍👩‍👧‍👦", "Ambos\n(Niño y Niña)", None),
            ("👦", "Solo\nNiño", "NIÑO"),
            ("👧", "Solo\nNiña", "NIÑA"),
        ]:
            cards_row.addWidget(_GenderCard(icon_s, label_s, val))
        outer.addLayout(cards_row)

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setFlat(True)
        cancel_btn.setStyleSheet(
            "color:#A07060; font-size:12px; padding:6px 16px;"
        )
        cancel_btn.clicked.connect(dlg.reject)
        outer.addWidget(cancel_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        genero_filter: str | None = genero_result[0]

        # ── Regenerar texto con el filtro elegido ───────────────────────
        from pos_uniformes.services.negocio.business_info_cache_service import datos_del_negocio
        from pos_uniformes.services.escuelas.school_tariff_text_service import build_school_tariff_text

        nombre, telefono, direccion = datos_del_negocio()
        content = build_school_tariff_text(
            tariff=self._current_tariff,
            business_name=nombre,
            business_phone=telefono,
            business_address=direccion,
            genero_filter=genero_filter,
        )
        from pos_uniformes.ui.dialogs.printable_text_dialog import open_printable_text_dialog
        open_printable_text_dialog(
            parent=self,
            title="Tarifario",
            content=content,
        )

    def _handle_resume_quote(self) -> None:
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un borrador para reanudarlo.")
            return
        if self.selected_quote_state.strip().upper() != "BORRADOR":
            QMessageBox.warning(self, "Solo borradores", "Solo se pueden reanudar presupuestos en borrador.")
            return
        if self.quote_cart and QMessageBox.question(
            self,
            "Reanudar borrador",
            "El armado actual se reemplazara por el borrador seleccionado. ¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            with get_session() as session:
                snapshot = load_quote_editor_snapshot(session, quote_id=quote_id)
            self._apply_editor_snapshot(snapshot)
            self._set_status(f"Borrador {snapshot.folio} cargado.")
            self._set_page("quote")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo reanudar", str(exc))

    def _apply_editor_snapshot(self, snapshot) -> None:
        self.quote_editing_id = int(snapshot.quote_id)
        self.quote_folio_input.setText(str(snapshot.folio))
        self.quote_note_input.setPlainText(str(snapshot.notes_text or ""))
        if snapshot.validity_at is not None:
            self.quote_validity_input.setDate(
                QDate(snapshot.validity_at.year, snapshot.validity_at.month, snapshot.validity_at.day)
            )
        else:
            self.quote_validity_input.setDate(self._default_quote_validity_date())
        self.quote_cart = [
            {
                "sku": line.sku,
                "producto_nombre": line.description,
                "talla": line.size_label,
                "escuela_nombre": line.school_name,
                "nivel_educativo_nombre": line.education_level_name,
                "cantidad": line.quantity,
                "precio_unitario": Decimal(line.unit_price),
            }
            for line in snapshot.detail_rows
        ]
        self._select_client_id(snapshot.customer_id)
        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()

    def _handle_emit_selected_quote(self) -> None:
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un borrador para emitirlo.")
            return
        if self.selected_quote_state.strip().upper() != "BORRADOR":
            QMessageBox.warning(self, "Solo borradores", "Solo se pueden emitir presupuestos en borrador.")
            return
        try:
            with get_session() as session:
                emit_quote(session, quote_id=quote_id, user_id=self.user_id)
                session.commit()
            # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
            logger.info(
                "Presupuesto id %s emitido (usuario %s, atiende %s)",
                quote_id, self.user_id, self._quien_esta_atendiendo(),
            )
            self.refresh_all()
            folio = self._selected_quote_folio() or str(quote_id)
            title, message = _quote_result_message("emit_quote", folio)
            QMessageBox.information(self, title, message)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo emitir", str(exc))

    def _handle_cancel_quote(self) -> None:
        quote_id = self._selected_quote_id()
        feedback = build_quote_guard_feedback("cancel_quote", has_selection=quote_id is not None)
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert quote_id is not None
        if QMessageBox.question(
            self,
            "Cancelar presupuesto",
            "El presupuesto seleccionado quedara marcado como cancelado. ¿Continuar?",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            with get_session() as session:
                cancel_quote(session, quote_id=quote_id, user_id=self.user_id)
                session.commit()
            # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
            logger.info(
                "Presupuesto id %s cancelado (usuario %s, atiende %s)",
                quote_id, self.user_id, self._quien_esta_atendiendo(),
            )
            self.refresh_all()
            title, message = _quote_result_message("cancel_quote", "")
            QMessageBox.information(self, title, message)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo cancelar", str(exc))

    def _handle_print_quote(self) -> None:
        if self.offline_mode:
            q = self._offline_selected_quote
            if q is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para imprimirlo.")
                return
            from datetime import date as _date
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_date = _date.fromisoformat(validity_str) if validity_str else None
            except Exception:
                validity_date = None
            cart_view = build_quote_cart_view(q.get("cart", []))
            content = _build_cart_ticket_text(
                folio=str(q.get("folio", "")),
                client_name=str(q.get("client_name", "Sin cliente")),
                cart=q.get("cart", []),
                total=cart_view.total,
                validity_date=validity_date,
                notes=str(q.get("notes", "")),
            )
            open_printable_text_dialog(self, f"Presupuesto {q.get('folio', '')}", content)
            return
        snapshot = self._current_share_snapshot
        if snapshot is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para imprimirlo.")
            return
        content = _build_snapshot_ticket_text(snapshot)
        open_printable_text_dialog(self, f"Presupuesto {snapshot.folio}", content)

    def _handle_open_quote_whatsapp(self) -> None:
        if self.offline_mode:
            q = self._offline_selected_quote
            if q is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para compartirlo.")
                return
            phone = str(q.get("client_phone", ""))
            normalized_phone = _normalize_whatsapp_phone(phone)
            if not normalized_phone:
                QMessageBox.warning(self, "Telefono faltante", "El presupuesto seleccionado no tiene telefono valido.")
                return
            from datetime import date as _date
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_date = _date.fromisoformat(validity_str) if validity_str else None
            except Exception:
                validity_date = None
            message = _build_offline_whatsapp_message(
                folio=str(q.get("folio", "")),
                client_name=str(q.get("client_name", "cliente")),
                cart=q.get("cart", []),
                total=q.get("total", "0"),
                validity_date=validity_date,
                notes=str(q.get("notes", "")),
            )
            whatsapp_url = f"https://wa.me/{normalized_phone}?text={quote(message)}"
            if not webbrowser.open(whatsapp_url):
                QMessageBox.warning(
                    self,
                    "No se pudo abrir WhatsApp",
                    "No se pudo abrir WhatsApp automaticamente. Verifica que tengas navegador disponible.",
                )
                return
            self._set_status(f"WhatsApp preparado para {q.get('client_name', 'cliente')}.")
            return
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para compartirlo.")
            return
        if not self.selected_quote_phone:
            QMessageBox.warning(self, "Telefono faltante", "El presupuesto seleccionado no tiene telefono.")
            return
        try:
            with get_session() as session:
                whatsapp_view = build_quote_whatsapp_view(session, quote_id=quote_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "WhatsApp no disponible", str(exc))
            return

        normalized_phone = _normalize_whatsapp_phone(whatsapp_view.phone_number)
        if not normalized_phone:
            QMessageBox.warning(self, "WhatsApp no disponible", "El telefono del presupuesto no es valido.")
            return
        whatsapp_url = f"https://wa.me/{normalized_phone}?text={quote(whatsapp_view.message)}"
        if not webbrowser.open(whatsapp_url):
            QMessageBox.warning(
                self,
                "No se pudo abrir WhatsApp",
                "No se pudo abrir WhatsApp automaticamente. Verifica que tengas navegador disponible.",
            )
            return
        self._set_status(f"WhatsApp preparado para {whatsapp_view.customer_label}.")

    def _selected_quote_id(self) -> int | None:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return None
        item = self.quote_table.item(selected_row, 0)
        if item is None:
            return None
        quote_id = item.data(Qt.ItemDataRole.UserRole)
        if quote_id is None:
            return None
        try:
            return int(quote_id)
        except (ValueError, TypeError):
            return None

    def _selected_offline_folio(self) -> str | None:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return None
        item = self.quote_table.item(selected_row, 0)
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return str(data) if data is not None else None

    def _selected_quote_folio(self) -> str:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return ""
        item = self.quote_table.item(selected_row, 0)
        return item.text().strip() if item is not None else ""
