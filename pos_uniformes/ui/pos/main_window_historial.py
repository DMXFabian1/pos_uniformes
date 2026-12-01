"""La pestaña Historial del POS principal: `HistorialDelPOSMixin`.

`MainWindow` hereda este mixin: mismos métodos y mismo `self`. Aquí viven la
tabla del historial de movimientos, sus filtros (origen, fechas rápidas y
limpiar), el detalle del movimiento elegido y la exportación de lo filtrado.

Salió de `ui/pos/main_window.py` el 2026-12-01, con el código idéntico (revisado
con el árbol de sintaxis). Una prueba que parchee algo para un método de aquí
(por ejemplo `get_session`) parchea `pos_uniformes.ui.pos.main_window_historial`.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from PyQt6.QtCore import (
    QDate,
    Qt,
)
from PyQt6.QtWidgets import (
    QMessageBox,
    QWidget,
)
from pos_uniformes.database.connection import get_session
from pos_uniformes.services.history_snapshot_service import (
    HistorySnapshotFilters,
    load_history_snapshot_rows,
)
from pos_uniformes.ui.helpers.history_filter_helper import build_history_type_options
from pos_uniformes.ui.helpers.history_filter_state_helper import (
    build_history_clear_filter_state,
    build_history_current_month_filter_dates,
    build_history_filter_state,
    build_history_last_days_filter_dates,
    build_history_today_filter_dates,
    build_history_type_options_state,
)
from pos_uniformes.ui.helpers.history_detail_helper import build_history_detail_view
from pos_uniformes.ui.helpers.history_export_helper import (
    build_history_export_dir_name,
    build_history_export_rows,
)
from pos_uniformes.ui.helpers.history_summary_helper import build_history_summary_view
from pos_uniformes.ui.helpers.history_table_helper import build_history_table_rows
from pos_uniformes.ui.views.history_view import build_history_tab
from pos_uniformes.ui.helpers.tabla_lote_helper import (
    set_table_badge_style as _set_table_badge_style,
    table_item as _table_item,
)
from pos_uniformes.ui.pos.main_window_catalogo import _set_table_row_tint


class HistorialDelPOSMixin:
    """Métodos de `MainWindow` que viven aquí (ver el docstring del módulo)."""

    def _build_history_tab(self) -> QWidget:
        return build_history_tab(self)

    def _handle_history_filter(self) -> None:
        try:
            with get_session() as session:
                self._refresh_history(session)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Filtros invalidos", str(exc))

    def _refresh_history(self, session) -> None:
        filter_state = build_history_filter_state(
            source_filter=self.history_source_combo.currentData(),
            entity_filter=self.history_entity_combo.currentData(),
            sku_filter=self.history_sku_input.text(),
            type_filter=self.history_type_combo.currentData(),
            source_filter_text=self.history_source_combo.currentText(),
            entity_filter_text=self.history_entity_combo.currentText(),
            type_filter_text=self.history_type_combo.currentText(),
            from_date=self.history_from_input.date().toPyDate(),
            to_date=self.history_to_input.date().toPyDate(),
            minimum_date=self.history_from_input.minimumDate().toPyDate(),
        )
        rows = load_history_snapshot_rows(
            session,
            filters=HistorySnapshotFilters(
                source_filter=filter_state.source_filter,
                entity_filter=filter_state.entity_filter,
                sku_filter=filter_state.sku_filter,
                type_filter=filter_state.type_filter,
                start_datetime=filter_state.date_range.start_datetime,
                end_datetime=filter_state.date_range.end_datetime,
            ),
        )
        history_rows = build_history_table_rows(rows)
        self.history_rows = [row.source_row for row in history_rows]

        self.movements_table.setRowCount(len(history_rows))
        for row_index, row in enumerate(history_rows):
            for column_index, value in enumerate(row.values):
                item = _table_item(value)
                if column_index == 1:
                    _set_table_badge_style(item, row.source_tone)
                elif column_index == 3:
                    _set_table_badge_style(item, row.type_tone)
                elif column_index in {4, 5}:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if row.row_tone != "muted":
                    _set_table_row_tint(item, row.row_tone)
                self.movements_table.setItem(row_index, column_index, item)
        self.movements_table.resizeColumnsToContents()
        header = self.movements_table.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)
        history_summary = build_history_summary_view(
            visible_count=len(history_rows),
            search_text=filter_state.sku_filter,
            source_filter_value=filter_state.source_filter,
            source_filter_text=filter_state.source_filter_text,
            entity_filter_value=filter_state.entity_filter,
            entity_filter_text=filter_state.entity_filter_text,
            type_filter_value=filter_state.type_filter,
            type_filter_text=filter_state.type_filter_text,
            date_from_label=filter_state.date_range.start_date_label,
            date_to_label=filter_state.date_range.end_date_label,
        )
        self.history_status_label.setText(history_summary.status_label)
        self._refresh_history_detail()

    def _refresh_history_detail(self) -> None:
        selected_row = self.movements_table.currentRow()
        source_row = self.history_rows[selected_row] if 0 <= selected_row < len(self.history_rows) else None
        detail_view = build_history_detail_view(source_row)
        self.history_detail_summary_label.setText(detail_view.summary_label)
        self.history_detail_meta_label.setText(detail_view.meta_label)
        self.history_detail_change_label.setText(detail_view.change_label)
        self.history_detail_notes_label.setText(detail_view.notes_label)

    def _handle_history_source_changed(self) -> None:
        options_state = build_history_type_options_state(
            source_filter=str(self.history_source_combo.currentData() or ""),
            current_type=str(self.history_type_combo.currentData() or ""),
            build_options=build_history_type_options,
        )
        self.history_type_combo.blockSignals(True)
        self.history_type_combo.clear()
        for label, value in options_state.options:
            self.history_type_combo.addItem(label, value)
        if options_state.selected_type_value:
            index = self.history_type_combo.findData(options_state.selected_type_value)
            if index >= 0:
                self.history_type_combo.setCurrentIndex(index)
        self.history_type_combo.blockSignals(False)
        self._handle_history_filter()

    def _set_history_today(self) -> None:
        today = QDate.currentDate().toPyDate()
        from_date, to_date = build_history_today_filter_dates(today)
        self.history_from_input.setDate(QDate(from_date.year, from_date.month, from_date.day))
        self.history_to_input.setDate(QDate(to_date.year, to_date.month, to_date.day))
        self._handle_history_filter()

    def _set_history_last_7_days(self) -> None:
        range_state = build_history_last_days_filter_dates(today=QDate.currentDate().toPyDate(), days=7)
        self.history_from_input.setDate(QDate(range_state.from_date.year, range_state.from_date.month, range_state.from_date.day))
        self.history_to_input.setDate(QDate(range_state.to_date.year, range_state.to_date.month, range_state.to_date.day))
        self._handle_history_filter()

    def _set_history_last_30_days(self) -> None:
        range_state = build_history_last_days_filter_dates(today=QDate.currentDate().toPyDate(), days=30)
        self.history_from_input.setDate(QDate(range_state.from_date.year, range_state.from_date.month, range_state.from_date.day))
        self.history_to_input.setDate(QDate(range_state.to_date.year, range_state.to_date.month, range_state.to_date.day))
        self._handle_history_filter()

    def _set_history_current_month(self) -> None:
        range_state = build_history_current_month_filter_dates(QDate.currentDate().toPyDate())
        self.history_from_input.setDate(QDate(range_state.from_date.year, range_state.from_date.month, range_state.from_date.day))
        self.history_to_input.setDate(QDate(range_state.to_date.year, range_state.to_date.month, range_state.to_date.day))
        self._handle_history_filter()

    def _clear_history_filters(self) -> None:
        reset_state = build_history_clear_filter_state(self.history_from_input.minimumDate().toPyDate())
        self.history_sku_input.clear()
        self.history_source_combo.setCurrentIndex(reset_state.source_index)
        self.history_entity_combo.setCurrentIndex(reset_state.entity_index)
        self.history_type_combo.setCurrentIndex(reset_state.type_index)
        self.history_from_input.setDate(QDate(reset_state.from_date.year, reset_state.from_date.month, reset_state.from_date.day))
        self.history_to_input.setDate(QDate(reset_state.to_date.year, reset_state.to_date.month, reset_state.to_date.day))
        self._handle_history_filter()

    @staticmethod
    def _history_export_dir() -> Path:
        output_dir = Path(__file__).resolve().parents[2] / "exports" / "history"
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    def _export_history_filtered(self) -> None:
        export_rows = build_history_export_rows(self.history_rows)
        export_dir = self._history_export_dir() / build_history_export_dir_name()
        export_dir.mkdir(parents=True, exist_ok=True)
        json_path = export_dir / "history_filtered.json"
        json_path.write_text(
            json.dumps(export_rows, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        csv_path = export_dir / "history_filtered.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            if export_rows:
                fieldnames = list(export_rows[0].keys())
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                for row in export_rows:
                    writer.writerow(row)
            else:
                fh.write("")
        QMessageBox.information(
            self,
            "Historial exportado",
            f"Se exporto el historial filtrado actual en:\n{export_dir}",
        )
