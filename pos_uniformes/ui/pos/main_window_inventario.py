"""La pestaña Inventario del POS principal: `InventarioDelPOSMixin`.

`MainWindow` hereda este mixin: mismos métodos y mismo `self`. Aquí viven la
tabla de inventario (búsqueda, filtros, chips, páginas de
`INVENTORY_PAGE_SIZE` filas), el panel de la prenda seleccionada, el menú
contextual, conteo, ajustes y precios en lote, etiquetas, y la carga aplazada
del ↻ (`_inventario_a_la_vista`, `_refresh_inventory_variant_combos`).

Salió de `ui/pos/main_window.py` el 2026-12-01, con el código idéntico (revisado
con el árbol de sintaxis). `_normalize_filter_value` también vive aquí y
`main_window.py` la importa para sus botones de filtro. Una prueba que parchee
algo para un método de aquí (por ejemplo `get_session` o `INVENTORY_PAGE_SIZE`)
parchea `pos_uniformes.ui.pos.main_window_inventario`.
"""

from __future__ import annotations

import logging

from datetime import datetime
import unicodedata
from uuid import uuid4
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMessageBox,
    QWidget,
)
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import (
    RolUsuario,
    Variante,
)
from pos_uniformes.services.active_filter_service import (
    TITULOS_FILTROS_INVENTARIO,
    build_active_filter_labels,
    build_active_filters_summary,
    build_active_filter_tokens,
)
from pos_uniformes.services.inventario.inventory_label_service import (
    load_inventory_label_context,
    render_inventory_label,
)
from pos_uniformes.services.inventario.inventario_busqueda_service import combinar_hits_meili
from pos_uniformes.services.inventario.inventory_overview_service import load_inventory_overview_snapshot
from pos_uniformes.services.inventario.inventory_snapshot_service import load_inventory_snapshot_rows
from pos_uniformes.services.search_filter_service import (
    INVENTORY_SEARCH_ALIAS_MAP,
    INVENTORY_SEARCH_GENERAL_FIELDS,
    compile_search_terms,
    row_matches_search,
)
from pos_uniformes.ui.dialogs.inventory_context_menu_dialog import prompt_inventory_context_action
from pos_uniformes.ui.dialogs.inventory_count_dialog import prompt_inventory_count_data
from pos_uniformes.ui.dialogs.inventory_adjustment_dialog import prompt_inventory_adjustment_data
from pos_uniformes.ui.dialogs.inventory_bulk_adjustment_dialog import prompt_inventory_bulk_adjustment_data
from pos_uniformes.ui.dialogs.inventory_bulk_price_dialog import prompt_inventory_bulk_price_data
from pos_uniformes.ui.dialogs.inventory_label_batch_dialog import build_inventory_label_batch_dialog
from pos_uniformes.ui.dialogs.inventory_label_dialog import build_inventory_label_dialog
from pos_uniformes.ui.helpers.catalog_pagination_helper import build_catalog_pagination_view
from pos_uniformes.ui.helpers.catalog_selection_helper import find_catalog_row_index_by_variant_id
from pos_uniformes.ui.helpers.active_filter_chip_helper import rebuild_active_filter_chips
from pos_uniformes.ui.helpers.inventory_context_menu_helper import build_inventory_context_menu_actions
from pos_uniformes.ui.helpers.inventory_filter_helper import (
    InventoryVisibleFilterState,
    filter_visible_inventory_rows,
)
from pos_uniformes.ui.helpers.inventory_overview_helper import (
    build_empty_inventory_overview_view,
    build_error_inventory_overview_view,
    build_inventory_overview_view,
)
from pos_uniformes.ui.helpers.inventory_selection_helper import (
    collect_selected_inventory_variant_ids,
    find_catalog_row_by_variant_id,
    find_inventory_row_index_by_variant_id,
    normalize_inventory_variant_id,
)
from pos_uniformes.ui.helpers.inventory_summary_helper import (
    INVENTORY_SEARCH_LIMIT,
    build_inventory_summary_view,
)
from pos_uniformes.ui.helpers.inventory_table_row_helper import build_inventory_table_row_views
from pos_uniformes.ui.helpers import inventario_acciones
from pos_uniformes.ui.helpers.inventario_tabla_helper import pintar_filas_inventario
from pos_uniformes.ui.views.inventory_view import build_inventory_tab
from pos_uniformes.utils.product_name import sanitize_product_display_name

logger = logging.getLogger(__name__)


INVENTORY_PAGE_SIZE = 100  # tanda 3: 100 filas por página (pintarlas tarda milisegundos)


def _normalize_filter_value(value: object) -> str:
    text = str(value or "").strip().casefold()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


class InventarioDelPOSMixin:
    """Métodos de `MainWindow` que viven aquí (ver el docstring del módulo)."""

    def _build_inventory_tab(self) -> QWidget:
        return build_inventory_tab(self)

    def _prompt_inventory_adjustment_data(self) -> dict[str, object] | None:
        return prompt_inventory_adjustment_data(
            create_modal_dialog=self._create_modal_dialog,
            set_combo_value=self._set_combo_value,
            prefill_variant_id=self._dialog_prefill_variant_id,
        )

    def _prompt_inventory_count_data(self) -> dict[str, object] | None:
        payload = prompt_inventory_count_data(
            self,
            print_labels_callback=self._handle_inventory_count_print_labels,
        )
        if payload is None:
            return None
        return {
            "referencia": str(payload.get("reference", "")).strip(),
            "observacion": str(payload.get("observation", "")).strip(),
            "conteos": [
                {
                    "variante_id": int(row["variante_id"]),
                    "stock_sistema": int(row["stock_sistema"]),
                    "stock_contado": int(row["stock_contado"]),
                    "delta": int(row["delta"]),
                }
                for row in list(payload.get("rows", []))
            ],
            "todos_variante_ids": [int(v) for v in payload.get("all_variante_ids", [])],
        }

    @staticmethod
    def _generate_inventory_batch_reference(prefix: str = "AJL") -> str:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return f"{prefix}-{timestamp}-{uuid4().hex[:4].upper()}"

    def _prompt_inventory_bulk_adjustment_data(self) -> dict[str, object] | None:
        return prompt_inventory_bulk_adjustment_data(
            selected_ids=self._selected_inventory_variant_ids(),
            filtered_rows=list(self.inventory_filtered_rows),
            create_modal_dialog=self._create_modal_dialog,
            generate_reference=self._generate_inventory_batch_reference,
        )

    def _prompt_inventory_bulk_price_data(self) -> dict[str, object] | None:
        return prompt_inventory_bulk_price_data(
            selected_ids=self._selected_inventory_variant_ids(),
            filtered_rows=list(self.inventory_filtered_rows),
            create_modal_dialog=self._create_modal_dialog,
            generate_reference=self._generate_inventory_batch_reference,
        )

    def _handle_inventory_adjustment(self) -> None:
        inventario_acciones.corregir_existencia(self)

    def _handle_inventory_bulk_adjustment(self) -> None:
        inventario_acciones.corregir_existencias_en_lote(self)

    def _handle_inventory_bulk_price_update(self) -> None:
        inventario_acciones.cambiar_precios_en_lote(self)

    def _handle_inventory_count(self) -> None:
        inventario_acciones.conteo_fisico_viejo(self)

    def _load_inventory_snapshot_rows(self, session=None) -> list[dict[str, object]]:
        def loader() -> list[dict[str, object]]:
            if session is not None:
                return load_inventory_snapshot_rows(session)
            with get_session() as local_session:
                return load_inventory_snapshot_rows(local_session)

        return self.inventory_snapshot_cache.get_or_load(loader)

    @staticmethod
    def _inventory_search_alias_map() -> dict[str, tuple[str, ...]]:
        return INVENTORY_SEARCH_ALIAS_MAP

    @classmethod
    def _inventory_row_matches_search(cls, row: dict[str, object], search_text: str) -> bool:
        return row_matches_search(
            row,
            search_text=search_text,
            alias_map=cls._inventory_search_alias_map(),
            general_fields=INVENTORY_SEARCH_GENERAL_FIELDS,
        )

    def _inventory_active_filter_labels(self) -> list[str]:
        return build_active_filter_labels(
            search_text=self.inventory_search_input.text(),
            multi_filters=(
                ("marca", self.inventory_brand_filter_combo.selected_labels()),
                ("escuela", self.inventory_school_filter_combo.selected_labels()),
                ("tipo", self.inventory_type_filter_combo.selected_labels()),
                ("pieza", self.inventory_piece_filter_combo.selected_labels()),
                ("talla", self.inventory_size_filter_combo.selected_labels()),
                ("color", self.inventory_color_filter_combo.selected_labels()),
            ),
            combo_filters=(
                ("uso", self.inventory_use_filter_combo.currentData(), self.inventory_use_filter_combo.currentText()),
                ("estado", self.inventory_status_filter_combo.currentData(), self.inventory_status_filter_combo.currentText()),
                ("stock", self.inventory_stock_filter_combo.currentData(), self.inventory_stock_filter_combo.currentText()),
                ("conteo", self.inventory_conteo_filter_combo.currentData(), self.inventory_conteo_filter_combo.currentText()),
                ("precio", self.inventory_precio_filter_combo.currentData(), self.inventory_precio_filter_combo.currentText()),
                ("precio_exacto", self.inventory_precio_text_input.text().strip() or None, f"${self.inventory_precio_text_input.text().strip()}" if self.inventory_precio_text_input.text().strip() else ""),
            ),
        )

    def _inventory_active_filter_tokens(self):
        return build_active_filter_tokens(
            search_text=self.inventory_search_input.text(),
            multi_filters=(
                ("marca", self.inventory_brand_filter_combo.selected_labels()),
                ("escuela", self.inventory_school_filter_combo.selected_labels()),
                ("tipo", self.inventory_type_filter_combo.selected_labels()),
                ("pieza", self.inventory_piece_filter_combo.selected_labels()),
                ("talla", self.inventory_size_filter_combo.selected_labels()),
                ("color", self.inventory_color_filter_combo.selected_labels()),
            ),
            combo_filters=(
                ("uso", self.inventory_use_filter_combo.currentData(), self.inventory_use_filter_combo.currentText()),
                ("estado", self.inventory_status_filter_combo.currentData(), self.inventory_status_filter_combo.currentText()),
                ("stock", self.inventory_stock_filter_combo.currentData(), self.inventory_stock_filter_combo.currentText()),
                ("conteo", self.inventory_conteo_filter_combo.currentData(), self.inventory_conteo_filter_combo.currentText()),
                ("precio", self.inventory_precio_filter_combo.currentData(), self.inventory_precio_filter_combo.currentText()),
                ("precio_exacto", self.inventory_precio_text_input.text().strip() or None, f"${self.inventory_precio_text_input.text().strip()}" if self.inventory_precio_text_input.text().strip() else ""),
            ),
            titles=TITULOS_FILTROS_INVENTARIO,
        )

    def _build_inventory_active_filters_summary(self) -> str:
        return build_active_filters_summary(self._inventory_active_filter_labels())

    def _refresh_inventory_active_filter_chips(self) -> None:
        rebuild_active_filter_chips(
            container=self.inventory_active_filters_wrap,
            layout=self.inventory_active_filters_flow_layout,
            tokens=self._inventory_active_filter_tokens(),
            on_remove=self._handle_remove_inventory_filter_token,
        )

    def _handle_remove_inventory_filter_token(self, token) -> None:
        combo_filters = {
            "uso": self.inventory_use_filter_combo,
            "estado": self.inventory_status_filter_combo,
            "stock": self.inventory_stock_filter_combo,
            "conteo": self.inventory_conteo_filter_combo,
            "precio": self.inventory_precio_filter_combo,
        }
        multi_filters = {
            "marca": self.inventory_brand_filter_combo,
            "escuela": self.inventory_school_filter_combo,
            "tipo": self.inventory_type_filter_combo,
            "pieza": self.inventory_piece_filter_combo,
            "talla": self.inventory_size_filter_combo,
            "color": self.inventory_color_filter_combo,
        }
        text_inputs = {
            "texto": self.inventory_search_input,
            "precio_exacto": self.inventory_precio_text_input,
        }
        text_input = text_inputs.get(token.key)
        if text_input is not None:
            text_input.blockSignals(True)
            text_input.clear()
            text_input.blockSignals(False)
            self._handle_inventory_filters_changed_reset_page()
            return
        combo = combo_filters.get(token.key)
        if combo is not None:
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
            self._handle_inventory_filters_changed_reset_page()
            return
        multi_filter = multi_filters.get(token.key)
        if multi_filter is not None:
            selected_values = {
                value
                for value in multi_filter.selected_values()
                if _normalize_filter_value(value) != _normalize_filter_value(token.value)
            }
            multi_filter.set_selected_values(selected_values)

    def _inventario_a_la_vista(self) -> bool:
        if self.tabs is None:
            return True
        return self.tabs.tabText(self.tabs.currentIndex()).strip() == "Inventario"

    def _refresh_inventory_variant_combos(self, session) -> None:
        """Las dos listas de tallas (compra e inventario). Parte de `_refresh_combos` (2026-12-01)."""
        # Una sola pasada por las ~4,800 variantes (antes se hidrataban dos
        # veces) y con el producto precargado para no disparar un lazy-load
        # por fila. selectinload (no joinedload): el JOIN repetiría todas las
        # columnas de Producto en cada una de las ~4,800 filas por la red.
        from sqlalchemy.orm import selectinload

        variantes_inventario = session.scalars(
            select(Variante).options(selectinload(Variante.producto)).order_by(Variante.sku)
        ).all()
        variantes_activas = [v for v in variantes_inventario if v.activo]

        purchase_variant_items = [
            (
                f"{variante.sku} | {sanitize_product_display_name(variante.producto.nombre)} | "
                f"stock {variante.stock_actual}",
                variante.id,
            )
            for variante in variantes_activas
        ]
        inventory_variant_items = [
            (
                f"{variante.sku} | {sanitize_product_display_name(variante.producto.nombre)} | "
                f"stock {variante.stock_actual}",
                variante.id,
            )
            for variante in variantes_inventario
        ]
        self._populate_combo(self.purchase_variant_combo, purchase_variant_items)
        current_inventory_variant_id = self.inventory_variant_combo.currentData()
        self._populate_combo(self.inventory_variant_combo, inventory_variant_items)
        if current_inventory_variant_id is None:
            self.inventory_variant_combo.setCurrentIndex(-1)

    def _refresh_inventory_table(self, session=None) -> None:
        if self._pendientes.tomar("inventario"):
            # El ↻ lo dejó pendiente: primero sus listas y su ficha, como antes.
            if session is not None:
                self._refresh_inventory_variant_combos(session)
            else:
                with get_session() as combos_session:
                    self._refresh_inventory_variant_combos(combos_session)
            self._refresh_inventory_selection_panel()
        current_variant_id = self.inventory_variant_combo.currentData()
        inventory_snapshot_rows = self._load_inventory_snapshot_rows(session)

        search_text = self.inventory_search_input.text().strip()
        used_meili = False
        search_hits_count = None

        # Meilisearch resuelve el texto (matchingStrategy=all); el filtro local
        # de texto solo corre como fallback para no matar los typos/sinónimos.
        if search_text:
            try:
                from pos_uniformes.services import meilisearch_service
                if meilisearch_service.is_available():
                    hits = meilisearch_service.search(search_text, limit=INVENTORY_SEARCH_LIMIT)
                    if hits:
                        search_hits_count = len(hits)
                        hit_skus = {str(h.get("sku", "")) for h in hits}
                        local_terms = compile_search_terms(search_text)
                        inventory_snapshot_rows = combinar_hits_meili(
                            inventory_snapshot_rows,
                            hit_skus,
                            lambda row: row_matches_search(
                                row,
                                search_text=search_text,
                                search_terms=local_terms,
                                alias_map=INVENTORY_SEARCH_ALIAS_MAP,
                                general_fields=INVENTORY_SEARCH_GENERAL_FIELDS,
                            ),
                        )
                        used_meili = True
            except Exception:
                logger.debug("Error ignorado en _refresh_inventory_table", exc_info=True)
                pass
        search_terms = compile_search_terms("" if used_meili else search_text)
        use_filter = str(self.inventory_use_filter_combo.currentData() or "")
        category_filters = (
            self.inventory_category_filter_combo.selected_values()
            if not self.inventory_category_filter_combo.isHidden()
            else set()
        )
        brand_filters = self.inventory_brand_filter_combo.selected_values()
        school_filters = self.inventory_school_filter_combo.selected_values()
        type_filters = self.inventory_type_filter_combo.selected_values()
        piece_filters = self.inventory_piece_filter_combo.selected_values()
        size_filters = self.inventory_size_filter_combo.selected_values()
        color_filters = self.inventory_color_filter_combo.selected_values()
        status_filter = str(self.inventory_status_filter_combo.currentData() or "")
        stock_filter = str(self.inventory_stock_filter_combo.currentData() or "")
        conteo_filter = str(self.inventory_conteo_filter_combo.currentData() or "")
        precio_filter = str(self.inventory_precio_filter_combo.currentData() or "")
        precio_text_filter = self.inventory_precio_text_input.text().strip()

        self.inventory_filtered_rows = filter_visible_inventory_rows(
            inventory_snapshot_rows,
            filters=InventoryVisibleFilterState(
                search_text=search_text,
                use_filter=use_filter,
                category_filters=tuple(category_filters),
                brand_filters=tuple(brand_filters),
                school_filters=tuple(school_filters),
                type_filters=tuple(type_filters),
                piece_filters=tuple(piece_filters),
                size_filters=tuple(size_filters),
                color_filters=tuple(color_filters),
                status_filter=status_filter,
                stock_filter=stock_filter,
                conteo_filter=conteo_filter,
                precio_filter=precio_filter,
                precio_text_filter=precio_text_filter,
            ),
            search_matcher=lambda row, _search_text: row_matches_search(
                row,
                search_text=search_text,
                search_terms=search_terms,
                alias_map=INVENTORY_SEARCH_ALIAS_MAP,
                general_fields=INVENTORY_SEARCH_GENERAL_FIELDS,
            ),
        )
        # Tanda 3: la pestaña cuenta sus tarjetas, filtra por la tocada y ordena.
        self.inventory_filtered_rows = self.inventario_pantalla.preparar_filas(self.inventory_filtered_rows)

        summary_view = build_inventory_summary_view(
            total_rows=len(inventory_snapshot_rows),
            visible_rows=self.inventory_filtered_rows,
            active_filter_labels=self._inventory_active_filter_labels(),
            search_hits_count=search_hits_count,
        )
        self._set_badge_state(
            self.inventory_negative_counter,
            summary_view.negative_counter.text,
            summary_view.negative_counter.tone,
        )
        self._set_badge_state(self.inventory_out_counter, summary_view.out_counter.text, summary_view.out_counter.tone)
        self._set_badge_state(self.inventory_low_counter, summary_view.low_counter.text, summary_view.low_counter.tone)
        self._set_badge_state(
            self.inventory_inactive_counter,
            summary_view.inactive_counter.text,
            summary_view.inactive_counter.tone,
        )

        if current_variant_id is not None:
            selected_filtered_index = find_catalog_row_index_by_variant_id(
                self.inventory_filtered_rows,
                current_variant_id,
            )
            if selected_filtered_index is not None:
                self.inventory_page_index = selected_filtered_index // INVENTORY_PAGE_SIZE

        pagination_view = build_catalog_pagination_view(
            self.inventory_filtered_rows,
            current_page_index=self.inventory_page_index,
            page_size=INVENTORY_PAGE_SIZE,
        )
        if self.inventario_pantalla.por_prenda():
            # Tanda 4: en «Por prenda» la página cuenta prendas (con todas sus tallas).
            pagination_view = self.inventario_pantalla.paginar(
                self.inventory_page_index, INVENTORY_PAGE_SIZE, current_variant_id
            )
        self.inventory_page_index = pagination_view.current_page_index
        self.inventory_rows = pagination_view.page_rows
        table_row_views = build_inventory_table_row_views(self.inventory_rows)
        self._reload_table_widget(
            self.inventory_table,
            row_count=len(table_row_views),
            populate_rows=lambda: self._populate_inventory_table_rows(table_row_views),
        )
        self.inventory_results_label.setText(summary_view.results_summary)
        self.inventory_active_filters_label.setText(self._build_inventory_active_filters_summary())
        self._refresh_inventory_active_filter_chips()
        self.inventory_pagination_label.setText(pagination_view.page_label)
        self.inventory_previous_page_button.setEnabled(pagination_view.previous_enabled)
        self.inventory_next_page_button.setEnabled(pagination_view.next_enabled)
        self._sync_inventory_table_selection(current_variant_id)
        self._refresh_inventory_overview()
        self.inventario_pantalla.al_refrescar()

    def _populate_inventory_table_rows(self, table_row_views) -> None:
        pintar_filas_inventario(self.inventory_table, table_row_views)

    def _schedule_inventory_filter_refresh(self) -> None:
        self.inventory_filter_debounce_timer.start()

    def _schedule_inventory_filter_refresh_reset_page(self) -> None:
        self.inventory_page_index = 0
        self._schedule_inventory_filter_refresh()

    def _run_inventory_filter_refresh(self) -> None:
        try:
            self._refresh_inventory_table()
        except SQLAlchemyError:
            self.status_label.setText("Estado: no se pudieron aplicar los filtros de inventario.")

    def _handle_inventory_filters_changed(self) -> None:
        if self.inventory_filter_debounce_timer.isActive():
            self.inventory_filter_debounce_timer.stop()
        self._run_inventory_filter_refresh()

    def _handle_inventory_filters_changed_reset_page(self) -> None:
        self.inventory_page_index = 0
        self._handle_inventory_filters_changed()

    def _handle_clear_inventory_filters(self) -> None:
        self.inventory_page_index = 0
        self.inventory_search_input.blockSignals(True)
        self.inventory_search_input.clear()
        self.inventory_search_input.blockSignals(False)
        self.inventory_precio_text_input.blockSignals(True)
        self.inventory_precio_text_input.clear()
        self.inventory_precio_text_input.blockSignals(False)
        for combo in (
            self.inventory_use_filter_combo,
            self.inventory_status_filter_combo,
            self.inventory_stock_filter_combo,
            self.inventory_conteo_filter_combo,
            self.inventory_precio_filter_combo,
        ):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        for widget in (
            self.inventory_category_filter_combo,
            self.inventory_brand_filter_combo,
            self.inventory_school_filter_combo,
            self.inventory_type_filter_combo,
            self.inventory_piece_filter_combo,
            self.inventory_size_filter_combo,
            self.inventory_color_filter_combo,
        ):
            widget.blockSignals(True)
            widget.clear_selection()
            widget.blockSignals(False)
        self._clear_inventory_table_selection()
        self._handle_inventory_filters_changed()

    def _handle_inventory_previous_page(self) -> None:
        if self.inventory_page_index <= 0:
            return
        self.inventory_page_index -= 1
        self.inventory_variant_combo.setCurrentIndex(-1)
        self._handle_inventory_filters_changed()

    def _handle_inventory_next_page(self) -> None:
        self.inventory_page_index += 1
        self.inventory_variant_combo.setCurrentIndex(-1)
        self._handle_inventory_filters_changed()

    def _refresh_inventory_selection_panel(self) -> None:
        """Ficha de la talla elegida (la vista previa del QR salió en la tanda 2)."""
        variante_id = self.inventory_variant_combo.currentData()
        self._refresh_inventory_overview()
        if variante_id:
            self._sync_inventory_table_selection(variante_id)

    def _handle_inventory_print_label(self) -> None:
        inventario_acciones.imprimir_etiquetas_elegidas(self)

    def _handle_inventory_print_visible_labels(self) -> None:
        inventario_acciones.imprimir_etiquetas_filtradas(self)

    def _handle_inventory_count_print_labels(self, variant_ids: list[int]) -> None:
        ordered_variant_ids = [int(variant_id) for variant_id in variant_ids if int(variant_id)]
        if not ordered_variant_ids:
            QMessageBox.information(
                self,
                "Sin lecturas",
                "Aun no hay piezas capturadas para preparar etiquetas desde el conteo.",
            )
            return
        if len(ordered_variant_ids) == 1:
            self._open_inventory_label_dialog_for_variant(int(ordered_variant_ids[0]))
            return
        self._handle_inventory_print_label_batch(ordered_variant_ids)

    def _open_inventory_label_dialog_for_variant(self, variante_id: int) -> None:
        variant_ids = [
            int(item_data)
            for index in range(self.inventory_variant_combo.count())
            if (item_data := self.inventory_variant_combo.itemData(index))
        ]
        current_index = 0
        if int(variante_id) in variant_ids:
            current_index = variant_ids.index(int(variante_id))

        try:
            with get_session() as session:
                label_context = load_inventory_label_context(session, int(variante_id))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Impresion no disponible", str(exc))
            return

        def load_context(variant_id: int):
            with get_session() as session:
                return load_inventory_label_context(session, int(variant_id))

        label_render_state = {"variant_id": label_context.variant_id}

        def render_label(mode: str, requested_copies: int, show_price: bool | None = None):
            with get_session() as session:
                return render_inventory_label(
                    session,
                    int(label_render_state["variant_id"]),
                    mode=mode,
                    requested_copies=requested_copies,
                    show_price=show_price,
                )

        def load_context_for_dialog(variant_id: int):
            context = load_context(int(variant_id))
            label_render_state["variant_id"] = context.variant_id
            return context

        build_inventory_label_dialog(
            self,
            initial_context=label_context,
            variant_ids=variant_ids or [label_context.variant_id],
            current_index=current_index,
            load_context=load_context_for_dialog,
            render_label=render_label,
            print_label=lambda image_path, copies, sku, parent, mode: self._print_image_path(
                image_path,
                title=f"Etiqueta {sku}",
                copies=copies,
                parent=parent,
                paper_mode={"continuous": "continuous", "dk1221": "die_cut"}.get(mode, "standard"),
            ),
        )

    def _handle_inventory_print_label_batch(self, variant_ids: list[int]) -> None:
        ordered_variant_ids = [int(variant_id) for variant_id in variant_ids if int(variant_id)]
        if not ordered_variant_ids:
            QMessageBox.warning(
                self,
                "Sin seleccion",
                "Selecciona al menos dos presentaciones en Inventario para preparar el lote de etiquetas.",
            )
            return
        try:
            with get_session() as session:
                contexts = [
                    load_inventory_label_context(session, int(variant_id))
                    for variant_id in ordered_variant_ids
                ]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Impresion por lote no disponible", str(exc))
            return

        def render_label(variant_id: int, mode: str, requested_copies: int, show_price: bool | None = None):
            with get_session() as session:
                return render_inventory_label(
                    session,
                    int(variant_id),
                    mode=mode,
                    requested_copies=requested_copies,
                    show_price=show_price,
                )

        build_inventory_label_batch_dialog(
            self,
            contexts=contexts,
            render_label=render_label,
            print_label=lambda image_path, copies, sku, parent, mode: self._print_image_path(
                image_path,
                title=f"Etiqueta {sku}",
                copies=copies,
                parent=parent,
                paper_mode={"continuous": "continuous", "dk1221": "die_cut"}.get(mode, "standard"),
            ),
        )

    def _handle_inventory_table_selection(self) -> None:
        variant_id = self._inventory_table_variant_id_at_row(self.inventory_table.currentRow())
        if variant_id is None:
            return
        self._set_combo_value(self.inventory_variant_combo, variant_id)

    def _clear_inventory_table_selection(self) -> None:
        self.inventory_table.blockSignals(True)
        try:
            self.inventory_table.clearSelection()
            self.inventory_table.setCurrentCell(-1, -1)
        finally:
            self.inventory_table.blockSignals(False)
        self.inventory_variant_combo.blockSignals(True)
        try:
            self.inventory_variant_combo.setCurrentIndex(-1)
        finally:
            self.inventory_variant_combo.blockSignals(False)
        self._refresh_inventory_selection_panel()

    def _selected_inventory_variant_ids(self) -> list[int]:
        return collect_selected_inventory_variant_ids(
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.inventory_table.selectedItems()
            if item.column() == 0
        )

    def _handle_inventory_table_double_click(self) -> None:
        if self.current_role != RolUsuario.ADMIN:
            QMessageBox.information(
                self,
                "Solo consulta",
                "El doble clic para editar esta disponible solo para ADMIN.",
            )
            return
        self._handle_update_variant()

    def _show_inventory_context_menu(self, pos) -> None:
        row_index = self.inventory_table.rowAt(pos.y())
        if row_index < 0:
            return
        self.inventory_table.setCurrentCell(row_index, 0)
        self.inventory_table.selectRow(row_index)
        variant_id = self._inventory_table_variant_id_at_row(row_index)
        if variant_id is not None:
            self._set_combo_value(self.inventory_variant_combo, variant_id)

        selected = self._selected_catalog_row()
        if selected is None:
            return

        action_key = prompt_inventory_context_action(
            self,
            global_pos=self.inventory_table.viewport().mapToGlobal(pos),
            action_specs=build_inventory_context_menu_actions(
                is_admin=self.current_role == RolUsuario.ADMIN,
                variante_activa=bool(selected["variante_activo"]),
            ),
        )
        self._handle_inventory_context_action(action_key)

    def _handle_inventory_context_action(self, action_key: str | None) -> None:
        handlers = {
            "edit": self._handle_update_variant,
            "entry": self._handle_purchase,
            "adjust": self._handle_inventory_adjustment,
            "print": self._handle_inventory_print_label,
            "toggle": self._handle_toggle_variant,
        }
        handler = handlers.get(action_key or "")
        if handler is not None:
            handler()

    def _sync_inventory_table_selection(self, variant_id: object) -> None:
        if variant_id is None:
            self.inventory_table.blockSignals(True)
            try:
                self.inventory_table.clearSelection()
            finally:
                self.inventory_table.blockSignals(False)
            return
        row_variant_ids = [
            self._inventory_table_variant_id_at_row(row_index)
            for row_index in range(self.inventory_table.rowCount())
        ]
        row_index = find_inventory_row_index_by_variant_id(row_variant_ids, variant_id)
        if row_index is None:
            return
        self.inventory_table.blockSignals(True)
        try:
            self.inventory_table.setCurrentCell(row_index, 0)
            self.inventory_table.selectRow(row_index)
        finally:
            self.inventory_table.blockSignals(False)

    def _refresh_inventory_overview(self) -> None:
        variante_id = self.inventory_variant_combo.currentData()
        if not variante_id:
            self._apply_inventory_overview_view(build_empty_inventory_overview_view())
            return

        self._asegura_catalogo()
        try:
            with get_session() as session:
                overview_snapshot = load_inventory_overview_snapshot(
                    session,
                    variant_id=int(variante_id),
                    catalog_rows=self.catalog_filtered_rows,
                )
                # La rebaja ya viene pegada a la fila de la tabla: sin otra consulta.
                fila_tabla = find_catalog_row_by_variant_id(self.inventory_filtered_rows, variante_id) or {}
                self._apply_inventory_overview_view(
                    build_inventory_overview_view(
                        sku=overview_snapshot.sku,
                        product_name=overview_snapshot.product_name,
                        product_active=overview_snapshot.product_active,
                        variant_active=overview_snapshot.variant_active,
                        stock_actual=overview_snapshot.stock_actual,
                        stock_minimo=overview_snapshot.stock_minimo,
                        talla=overview_snapshot.talla,
                        color=overview_snapshot.color,
                        precio_venta=overview_snapshot.precio_venta,
                        origen_etiqueta=overview_snapshot.origen_etiqueta,
                        escuela_nombre=overview_snapshot.escuela_nombre,
                        tipo_prenda_nombre=overview_snapshot.tipo_prenda_nombre,
                        tipo_pieza_nombre=overview_snapshot.tipo_pieza_nombre,
                        movement_type=overview_snapshot.movement_type,
                        movement_quantity=overview_snapshot.movement_quantity,
                        movement_date=overview_snapshot.movement_date,
                        es_conjunto=overview_snapshot.es_conjunto,
                        rebaja_tipo=fila_tabla.get("rebaja_tipo"),
                        rebaja_precio=fila_tabla.get("rebaja_precio"),
                    )
                )
        except Exception:  # noqa: BLE001
            self._apply_inventory_overview_view(build_error_inventory_overview_view())

    def _apply_inventory_overview_view(self, overview_view) -> None:
        self.inventory_overview_label.setText(overview_view.overview_label)
        self.inventory_product_label.setText(overview_view.product_label)
        self._set_badge_state(
            self.inventory_status_badge,
            overview_view.status_badge.text,
            overview_view.status_badge.tone,
        )
        self._set_badge_state(
            self.inventory_stock_badge,
            overview_view.stock_badge.text,
            overview_view.stock_badge.tone,
        )
        self.inventory_stock_hint_label.setText(overview_view.stock_hint_label)
        self.inventory_meta_label.setText(overview_view.meta_label)
        self.inventory_last_movement_label.setText(overview_view.last_movement_label)
        self.catalog_selection_label.setText(overview_view.catalog_selection_label)
        self.toggle_product_button.setText(overview_view.toggle_product_label)
        self.toggle_variant_button.setText(overview_view.toggle_variant_label)
        self.inventario_pantalla.al_cambiar_ficha(overview_view)

    def _inventory_table_variant_id_at_row(self, row_index: int) -> int | None:
        if row_index < 0:
            return None
        item = self.inventory_table.item(row_index, 0)
        if item is None:
            return None
        return normalize_inventory_variant_id(item.data(Qt.ItemDataRole.UserRole))
