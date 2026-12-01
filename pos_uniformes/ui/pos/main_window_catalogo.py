"""La pestaña Catálogo del POS principal: `CatalogoDelPOSMixin`.

`MainWindow` hereda este mixin: mismos métodos y mismo `self`. Aquí viven la
tabla del catálogo (búsqueda, filtros, chips, macros de uniforme y páginas de
`CATALOG_PAGE_SIZE`), la selección y el editor, alta/duplicado/edición,
activar, desactivar y borrar prendas y tallas, la foto, Rebajas, y el refresco
aplazado (`_asegura_catalogo`, `_refresh_catalog`). `_catalogo_oculto` se queda
en `main_window.py`, junto a `PESTANAS_MUDADAS_AL_KIOSKO`.

Salió de `ui/pos/main_window.py` el 2026-12-01, con el código idéntico (revisado
con el árbol de sintaxis). `_set_table_row_tint` también vive aquí y
`main_window.py` la importa. El `logger` de este módulo se llama
`pos_uniformes.ui.pos.main_window_catalogo`. Una prueba que parchee algo para un
método de aquí (por ejemplo `get_session` o `QMessageBox`) parchea
`pos_uniformes.ui.pos.main_window_catalogo`.
"""

from __future__ import annotations

import logging
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError
from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import (
    RolUsuario,
    Variante,
)
from pos_uniformes.services.active_filter_service import (
    build_active_filter_labels,
    build_active_filter_tokens,
)
from pos_uniformes.services.catalogo.catalog_snapshot_service import load_catalog_snapshot_rows
from pos_uniformes.services.catalogo.catalog_mutation_service import (
    delete_catalog_product,
    delete_catalog_variant,
    toggle_catalog_product_state,
    toggle_catalog_variant_state,
)
from pos_uniformes.services.search_filter_service import (
    CATALOG_SEARCH_ALIAS_MAP,
    CATALOG_SEARCH_GENERAL_FIELDS,
    compile_search_terms,
    row_matches_search,
)
from pos_uniformes.ui.dialogs.catalog_variant_dialog import build_catalog_variant_dialog
from pos_uniformes.ui.helpers.catalog_action_guard_helper import build_catalog_action_guard_feedback
from pos_uniformes.ui.helpers.catalog_action_feedback_helper import (
    build_catalog_delete_confirmation,
    build_catalog_error_title,
    build_catalog_success_result,
    build_product_delete_label,
    build_variant_delete_label,
)
from pos_uniformes.ui.helpers.catalog_filter_helper import (
    CatalogVisibleFilterState,
    filter_visible_catalog_rows,
)
from pos_uniformes.ui.helpers.catalog_pagination_helper import build_catalog_pagination_view
from pos_uniformes.ui.helpers.catalog_macro_filter_helper import (
    build_catalog_uniform_macro_button_states,
    resolve_catalog_uniform_macro_selection,
)
from pos_uniformes.ui.helpers.catalog_table_row_helper import build_catalog_table_row_views
from pos_uniformes.ui.helpers.catalog_selection_helper import (
    build_catalog_selection_view_from_row,
    build_empty_catalog_selection_view,
    find_catalog_row_index_by_variant_id,
    resolve_catalog_row,
)
from pos_uniformes.ui.helpers.active_filter_chip_helper import rebuild_active_filter_chips
from pos_uniformes.ui.helpers.catalog_summary_helper import build_catalog_summary_view
from pos_uniformes.ui.helpers.inventory_overview_helper import build_empty_inventory_overview_view
from pos_uniformes.ui.helpers.inventory_selection_helper import find_catalog_row_by_variant_id
from pos_uniformes.ui.helpers.inventory_toggle_helper import (
    confirmacion_desactivar_prenda,
    confirmacion_desactivar_talla,
    contar_tallas_de_prenda,
    preguntar as preguntar_desactivar,
)
from pos_uniformes.ui.helpers.tabla_lote_helper import (
    set_table_badge_style as _set_table_badge_style,
    table_item as _table_item,
)
from pos_uniformes.ui.views.products_view import build_products_tab
from pos_uniformes.utils.qr_generator import QrGenerator
from pos_uniformes.ui.pos.main_window_inventario import _normalize_filter_value

logger = logging.getLogger(__name__)


CATALOG_PAGE_SIZE = 25


def _catalog_toggle_feedback_action(target_state: bool) -> str:
    return "activate" if target_state else "deactivate"


def _set_table_row_tint(item: QTableWidgetItem, tone: str) -> None:
    palette = {
        "danger": ("#fff2ef", "#7a2b1d"),
        "warning": ("#fffaf0", "#7a5a14"),
        "muted": ("#f5f0ea", "#7a6d60"),
        "neutral": ("#fdfaf6", "#7a6d60"),
        "reserved": ("#f0ebe4", "#5a4a3f"),
    }
    background, foreground = palette.get(tone, palette["neutral"])
    item.setBackground(QColor(background))
    item.setForeground(QColor(foreground))


class CatalogoDelPOSMixin:
    """Métodos de `MainWindow` que viven aquí (ver el docstring del módulo)."""

    def _clear_catalog_capture(self) -> None:
        if hasattr(self, "catalog_search_input"):
            self.catalog_search_input.clear()
            self.catalog_search_input.setFocus()

    def _build_catalog_tab(self) -> QWidget:
        return build_products_tab(self)

    def _handle_open_rebajas(self) -> None:
        """E7: «Ofertas y liquidación» (solo ADMIN)."""
        if self.current_role != RolUsuario.ADMIN:
            QMessageBox.warning(self, "Sin permiso", "Solo ADMIN puede poner prendas en oferta o liquidación.")
            return
        from pos_uniformes.ui.dialogs.rebajas_dialog import RebajasDialog, imprimir_etiqueta_rebaja

        RebajasDialog(
            self, get_session, usuario_id=self.user_id,
            imprimir=lambda fila: imprimir_etiqueta_rebaja(fila, self._print_image_path),
        ).exec()
        # La columna «Precio» de Inventario muestra «Oferta $X»: que se vea al cerrar.
        self._invalidate_listing_snapshot_caches(catalog=False, inventory=True)
        self._handle_inventory_filters_changed()

    def _prompt_variant_data(
        self,
        initial: dict[str, object] | None = None,
        prefill: dict[str, object] | None = None,
        include_stock: bool = False,
        default_product_id: int | None = None,
    ) -> dict[str, object] | None:
        return build_catalog_variant_dialog(
            self,
            initial=initial,
            prefill=prefill,
            include_stock=include_stock,
            default_product_id=default_product_id,
        )

    def _handle_duplicate_variant(self) -> None:
        if self.current_role != RolUsuario.ADMIN:
            QMessageBox.warning(self, "Sin permisos", "Solo ADMIN puede crear presentaciones.")
            return
        inventory_variant_id = self._inventory_table_variant_id_at_row(self.inventory_table.currentRow())
        if inventory_variant_id is None:
            QMessageBox.warning(
                self,
                "Sin seleccion",
                "Selecciona una presentacion en la tabla de inventario para duplicar.",
            )
            return
        selected = self._selected_catalog_row()
        if selected is None:
            QMessageBox.warning(self, "Presentacion no encontrada", "No se pudo cargar la presentacion seleccionada.")
            return
        result = self._create_or_edit_presentation(
            prefill=selected,
            default_product_id=int(selected["producto_id"]),
            include_stock=True,
        )
        if result is None:
            return
        sku, variant_id = result
        self.refresh_all()
        self._set_combo_value(self.inventory_variant_combo, variant_id)
        QMessageBox.information(self, "Talla duplicada", self._mensaje_talla_creada(variant_id, sku))

    def _handle_catalog_selection(self) -> None:
        self._asegura_catalogo()
        row = resolve_catalog_row(self.catalog_rows, self.catalog_table.currentRow())
        if row is None:
            self.products_selection_label.setText(build_empty_catalog_selection_view().selection_label)
            return

        selection_view = build_catalog_selection_view_from_row(
            is_admin=self.current_role == RolUsuario.ADMIN,
            row=row,
        )
        self.products_selection_label.setText(selection_view.selection_label)

    def _handle_product_photo(self) -> None:
        """La foto del modelo seleccionado, con la webcam o un archivo (2026-10-20)."""
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="update_product",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None
        from pos_uniformes.ui.dialogs.foto_producto_dialog import abrir_foto_producto

        cambio = abrir_foto_producto(
            self,
            producto_id=int(selected["producto_id"]),
            titulo=str(selected.get("producto_nombre_base") or selected.get("producto_nombre") or ""),
        )
        if cambio:
            self._refresh_catalog()

    def _handle_update_variant(self) -> None:
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="update_variant",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None

        result = self._create_or_edit_presentation(initial=selected, include_stock=False)
        if result is None:
            return

        sku, variant_id = result
        old_sku = str(selected["sku"]).strip().upper()
        if old_sku != sku.upper():
            try:
                with get_session() as session:
                    variante = session.get(Variante, variant_id)
                    if variante is not None:
                        QrGenerator.sync_after_sku_change(old_sku, variante)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(
                    self,
                    "QR no sincronizado",
                    f"El SKU cambio de {old_sku} a {sku.upper()} pero el archivo QR no se pudo actualizar:\n{exc}",
                )
        self.refresh_all()
        self._set_combo_value(self.inventory_variant_combo, variant_id)
        self._select_catalog_variant(variant_id)
        result_view = build_catalog_success_result(
            action_key="update_variant",
            item_label=sku.upper(),
        )
        QMessageBox.information(self, result_view.title, result_view.message)

    def _handle_toggle_product(self) -> None:
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="toggle_product",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None

        target_state = not bool(selected["producto_activo"])
        action = _catalog_toggle_feedback_action(target_state)
        if not target_state and not preguntar_desactivar(
            self,
            confirmacion_desactivar_prenda(
                selected.get("producto_nombre"),
                contar_tallas_de_prenda(self._load_inventory_snapshot_rows(), selected.get("producto_id")),
            ),
        ):
            return

        try:
            with get_session() as session:
                toggle_catalog_product_state(
                    session,
                    user_id=self.user_id,
                    product_id=int(selected["producto_id"]),
                    target_state=target_state,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, build_catalog_error_title("toggle_product"), str(exc))
            return

        self.refresh_all()
        self._restore_catalog_selection_after_mutation(int(selected["variante_id"]))
        result_view = build_catalog_success_result(
            action_key=f"toggle_product_{action}",
            item_label=str(selected["producto_nombre"]),
        )
        QMessageBox.information(self, result_view.title, result_view.message)

    def _handle_toggle_variant(self) -> None:
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="toggle_variant",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None

        target_state = not bool(selected["variante_activo"])
        action = _catalog_toggle_feedback_action(target_state)
        if not target_state and not preguntar_desactivar(
            self,
            confirmacion_desactivar_talla(selected.get("producto_nombre"), selected.get("talla"), selected.get("color")),
        ):
            return

        try:
            with get_session() as session:
                toggle_catalog_variant_state(
                    session,
                    user_id=self.user_id,
                    variant_id=int(selected["variante_id"]),
                    target_state=target_state,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, build_catalog_error_title("toggle_variant"), str(exc))
            return

        self.refresh_all()
        self._restore_catalog_selection_after_mutation(int(selected["variante_id"]))
        result_view = build_catalog_success_result(
            action_key=f"toggle_variant_{action}",
            item_label=str(selected["sku"]),
        )
        QMessageBox.information(self, result_view.title, result_view.message)

    def _handle_delete_product(self) -> None:
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="delete_product",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None

        product_name = str(selected["producto_nombre"])
        confirmation_view = build_catalog_delete_confirmation(
            action_key="delete_product",
            item_label=build_product_delete_label(selected),
        )
        confirmation = QMessageBox.question(self, confirmation_view.title, confirmation_view.message)
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            with get_session() as session:
                delete_catalog_product(
                    session,
                    user_id=self.user_id,
                    product_id=int(selected["producto_id"]),
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, build_catalog_error_title("delete_product"), str(exc))
            return

        self.refresh_all()
        result_view = build_catalog_success_result(
            action_key="delete_product",
            item_label=product_name,
        )
        QMessageBox.information(self, result_view.title, result_view.message)

    def _handle_delete_variant(self) -> None:
        selected = self._selected_catalog_row()
        feedback = build_catalog_action_guard_feedback(
            action_key="delete_variant",
            has_selection=selected is not None,
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert selected is not None

        sku = str(selected["sku"])
        confirmation_view = build_catalog_delete_confirmation(
            action_key="delete_variant",
            item_label=build_variant_delete_label(selected),
        )
        confirmation = QMessageBox.question(self, confirmation_view.title, confirmation_view.message)
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            with get_session() as session:
                delete_catalog_variant(
                    session,
                    user_id=self.user_id,
                    variant_id=int(selected["variante_id"]),
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, build_catalog_error_title("delete_variant"), str(exc))
            return

        self.refresh_all()
        result_view = build_catalog_success_result(
            action_key="delete_variant",
            item_label=sku,
        )
        QMessageBox.information(self, result_view.title, result_view.message)

    def _load_catalog_snapshot_rows(self, session=None) -> list[dict[str, object]]:
        def loader() -> list[dict[str, object]]:
            if session is not None:
                return load_catalog_snapshot_rows(session)
            with get_session() as local_session:
                return load_catalog_snapshot_rows(local_session)

        return self.catalog_snapshot_cache.get_or_load(loader)

    def _asegura_catalogo(self) -> None:
        """Rehace el catálogo si el ↻ lo dejó pendiente, antes de leer sus datos."""
        if not self._pendientes.esta_pendiente("catalogo"):
            return
        try:
            self._refresh_catalog()
        except Exception:  # noqa: BLE001 — como en el ↻: si falla, se queda lo de antes
            logger.warning("No se pudo rehacer el catálogo pendiente", exc_info=True)
            self._pendientes.marcar("catalogo")
            self.status_label.setText("Estado: no se pudo cargar el catálogo.")

    def _refresh_catalog(self, session=None) -> None:
        self._pendientes.quitar("catalogo")
        selected_variant_id = None
        if self.catalog_preserve_selection_on_refresh:
            selected_row = self.catalog_table.currentRow()
            if 0 <= selected_row < len(self.catalog_rows):
                selected_variant_id = int(self.catalog_rows[selected_row]["variante_id"])
        self.catalog_preserve_selection_on_refresh = True

        catalog_snapshot_rows = self._load_catalog_snapshot_rows(session)

        search_text = self.catalog_search_input.text().strip()
        used_meili = False

        # Meilisearch resuelve el texto (matchingStrategy=all); el filtro local
        # de texto solo corre como fallback para no matar los typos/sinónimos.
        if search_text:
            try:
                from pos_uniformes.services import meilisearch_service
                if meilisearch_service.is_available():
                    hits = meilisearch_service.search(search_text, limit=500)
                    if hits:
                        hit_skus = {str(h.get("sku", "")) for h in hits}
                        catalog_snapshot_rows = [
                            r for r in catalog_snapshot_rows
                            if str(r.get("sku", "")) in hit_skus
                        ]
                        used_meili = True
            except Exception:
                logger.debug("Error ignorado en _refresh_catalog", exc_info=True)
                pass

        search_terms = compile_search_terms("" if used_meili else search_text)
        school_scope_filter = str(self.catalog_school_scope_filter_combo.currentData() or "")
        category_filters = (
            self.catalog_category_filter_combo.selected_values()
            if not self.catalog_category_filter_combo.isHidden()
            else set()
        )
        brand_filters = self.catalog_brand_filter_combo.selected_values()
        school_filters = self.catalog_school_filter_combo.selected_values()
        type_filters = self.catalog_type_filter_combo.selected_values()
        piece_filters = self.catalog_piece_filter_combo.selected_values()
        size_filters = self.catalog_size_filter_combo.selected_values()
        color_filters = self.catalog_color_filter_combo.selected_values()
        status_filter = (
            str(self.catalog_status_filter_combo.currentData() or "")
            if not self.catalog_status_filter_combo.isHidden()
            else "active"
        )
        stock_filter = str(self.catalog_stock_filter_combo.currentData() or "")
        catalog_filter = str(self.catalog_layaway_filter_combo.currentData() or "")
        origin_filter = str(self.catalog_origin_filter_combo.currentData() or "")
        duplicate_filter = str(self.catalog_duplicate_filter_combo.currentData() or "")

        self.catalog_filtered_rows = filter_visible_catalog_rows(
            catalog_snapshot_rows,
            filters=CatalogVisibleFilterState(
                search_text=search_text,
                school_scope_filter=school_scope_filter,
                category_filters=tuple(category_filters),
                brand_filters=tuple(brand_filters),
                school_filters=tuple(school_filters),
                type_filters=tuple(type_filters),
                piece_filters=tuple(piece_filters),
                size_filters=tuple(size_filters),
                color_filters=tuple(color_filters),
                status_filter=status_filter,
                stock_filter=stock_filter,
                layaway_filter=catalog_filter,
                origin_filter=origin_filter,
                duplicate_filter=duplicate_filter,
            ),
            search_matcher=lambda row, _search_text: row_matches_search(
                row,
                search_text=search_text,
                search_terms=search_terms,
                alias_map=CATALOG_SEARCH_ALIAS_MAP,
                general_fields=CATALOG_SEARCH_GENERAL_FIELDS,
            ),
        )

        if selected_variant_id is not None:
            selected_filtered_index = find_catalog_row_index_by_variant_id(
                self.catalog_filtered_rows,
                selected_variant_id,
            )
            if selected_filtered_index is not None:
                self.catalog_page_index = selected_filtered_index // CATALOG_PAGE_SIZE

        pagination_view = build_catalog_pagination_view(
            self.catalog_filtered_rows,
            current_page_index=self.catalog_page_index,
            page_size=CATALOG_PAGE_SIZE,
        )
        self.catalog_page_index = pagination_view.current_page_index
        self.catalog_rows = pagination_view.page_rows

        table_row_views = build_catalog_table_row_views(self.catalog_rows)
        self._reload_table_widget(
            self.catalog_table,
            row_count=len(table_row_views),
            populate_rows=lambda: self._populate_catalog_table_rows(table_row_views),
        )
        active_filter_labels = self._catalog_active_filter_labels()
        catalog_summary_view = build_catalog_summary_view(
            total_rows=len(catalog_snapshot_rows),
            visible_rows=self.catalog_filtered_rows,
            active_filter_labels=active_filter_labels,
        )
        self.catalog_results_label.setText(catalog_summary_view.results_summary)
        self.catalog_active_filters_label.setText(catalog_summary_view.active_filters_summary)
        self._refresh_catalog_active_filter_chips()
        self.catalog_pagination_label.setText(pagination_view.page_label)
        self.catalog_previous_page_button.setEnabled(pagination_view.previous_enabled)
        self.catalog_next_page_button.setEnabled(pagination_view.next_enabled)
        if selected_variant_id is not None and not self._select_catalog_variant(selected_variant_id):
            self._clear_catalog_editor()
        elif selected_variant_id is None:
            self._clear_catalog_editor()

    def _populate_catalog_table_rows(self, table_row_views) -> None:
        for row_index, row_view in enumerate(table_row_views):
            for column_index, value in enumerate(row_view.values):
                self.catalog_table.setItem(row_index, column_index, _table_item(value))
            if row_view.row_tone is not None:
                for column_index in range(len(row_view.values)):
                    item = self.catalog_table.item(row_index, column_index)
                    if item is not None:
                        _set_table_row_tint(item, row_view.row_tone)
            stock_item = self.catalog_table.item(row_index, 9)
            layaway_item = self.catalog_table.item(row_index, 10)
            status_item = self.catalog_table.item(row_index, 11)
            if stock_item is not None:
                _set_table_badge_style(stock_item, row_view.stock_tone)
            if layaway_item is not None and row_view.layaway_tone is not None:
                _set_table_badge_style(layaway_item, row_view.layaway_tone)
            if status_item is not None:
                _set_table_badge_style(status_item, row_view.status_tone)

    def _handle_catalog_previous_page(self) -> None:
        if self.catalog_page_index <= 0:
            return
        self.catalog_page_index -= 1
        self.catalog_preserve_selection_on_refresh = False
        self._handle_catalog_filters_changed()

    def _handle_catalog_next_page(self) -> None:
        self.catalog_page_index += 1
        self.catalog_preserve_selection_on_refresh = False
        self._handle_catalog_filters_changed()

    @staticmethod
    def _catalog_search_alias_map() -> dict[str, tuple[str, ...]]:
        return CATALOG_SEARCH_ALIAS_MAP

    @classmethod
    def _catalog_row_matches_search(cls, row: dict[str, object], search_text: str) -> bool:
        return row_matches_search(
            row,
            search_text=search_text,
            alias_map=cls._catalog_search_alias_map(),
            general_fields=CATALOG_SEARCH_GENERAL_FIELDS,
        )

    def _catalog_active_filter_labels(self) -> list[str]:
        return build_active_filter_labels(
            search_text=self.catalog_search_input.text(),
            multi_filters=(
                ("marca", self.catalog_brand_filter_combo.selected_labels()),
                ("escuela", self.catalog_school_filter_combo.selected_labels()),
                ("linea", self.catalog_type_filter_combo.selected_labels()),
                ("pieza", self.catalog_piece_filter_combo.selected_labels()),
                ("talla", self.catalog_size_filter_combo.selected_labels()),
                ("color", self.catalog_color_filter_combo.selected_labels()),
            ),
            combo_filters=(
                ("seccion", self.catalog_school_scope_filter_combo.currentData(), self.catalog_school_scope_filter_combo.currentText()),
                ("stock", self.catalog_stock_filter_combo.currentData(), self.catalog_stock_filter_combo.currentText()),
                ("apartados", self.catalog_layaway_filter_combo.currentData(), self.catalog_layaway_filter_combo.currentText()),
                ("origen", self.catalog_origin_filter_combo.currentData(), self.catalog_origin_filter_combo.currentText()),
                ("incidencias", self.catalog_duplicate_filter_combo.currentData(), self.catalog_duplicate_filter_combo.currentText()),
            ),
        )

    def _catalog_active_filter_tokens(self):
        return build_active_filter_tokens(
            search_text=self.catalog_search_input.text(),
            multi_filters=(
                ("marca", self.catalog_brand_filter_combo.selected_labels()),
                ("escuela", self.catalog_school_filter_combo.selected_labels()),
                ("linea", self.catalog_type_filter_combo.selected_labels()),
                ("pieza", self.catalog_piece_filter_combo.selected_labels()),
                ("talla", self.catalog_size_filter_combo.selected_labels()),
                ("color", self.catalog_color_filter_combo.selected_labels()),
            ),
            combo_filters=(
                ("seccion", self.catalog_school_scope_filter_combo.currentData(), self.catalog_school_scope_filter_combo.currentText()),
                ("stock", self.catalog_stock_filter_combo.currentData(), self.catalog_stock_filter_combo.currentText()),
                ("apartados", self.catalog_layaway_filter_combo.currentData(), self.catalog_layaway_filter_combo.currentText()),
                ("origen", self.catalog_origin_filter_combo.currentData(), self.catalog_origin_filter_combo.currentText()),
                ("incidencias", self.catalog_duplicate_filter_combo.currentData(), self.catalog_duplicate_filter_combo.currentText()),
            ),
        )

    def _refresh_catalog_active_filter_chips(self) -> None:
        rebuild_active_filter_chips(
            container=self.catalog_active_filters_wrap,
            layout=self.catalog_active_filters_flow_layout,
            tokens=self._catalog_active_filter_tokens(),
            on_remove=self._handle_remove_catalog_filter_token,
        )

    def _handle_remove_catalog_filter_token(self, token) -> None:
        combo_filters = {
            "seccion": self.catalog_school_scope_filter_combo,
            "stock": self.catalog_stock_filter_combo,
            "apartados": self.catalog_layaway_filter_combo,
            "origen": self.catalog_origin_filter_combo,
            "incidencias": self.catalog_duplicate_filter_combo,
        }
        multi_filters = {
            "marca": self.catalog_brand_filter_combo,
            "escuela": self.catalog_school_filter_combo,
            "linea": self.catalog_type_filter_combo,
            "pieza": self.catalog_piece_filter_combo,
            "talla": self.catalog_size_filter_combo,
            "color": self.catalog_color_filter_combo,
        }
        if token.key == "texto":
            self.catalog_search_input.blockSignals(True)
            self.catalog_search_input.clear()
            self.catalog_search_input.blockSignals(False)
            self._handle_catalog_filters_changed_reset_page()
            return
        combo = combo_filters.get(token.key)
        if combo is not None:
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
            self._handle_catalog_filters_changed_reset_page()
            return
        multi_filter = multi_filters.get(token.key)
        if multi_filter is not None:
            selected_values = {
                value
                for value in multi_filter.selected_values()
                if _normalize_filter_value(value) != _normalize_filter_value(token.value)
            }
            multi_filter.set_selected_values(selected_values)

    def _handle_catalog_filters_changed(self) -> None:
        self._refresh_catalog_uniform_macro_buttons()
        self._refresh_catalog_section_controls()
        if self.catalog_filter_debounce_timer.isActive():
            self.catalog_filter_debounce_timer.stop()
        self._run_catalog_filter_refresh()

    def _handle_catalog_filters_changed_reset_page(self) -> None:
        self.catalog_page_index = 0
        self._handle_catalog_filters_changed()

    def _schedule_catalog_filter_refresh(self) -> None:
        self.catalog_filter_debounce_timer.start()

    def _schedule_catalog_filter_refresh_reset_page(self) -> None:
        self.catalog_page_index = 0
        self._schedule_catalog_filter_refresh()

    def _run_catalog_filter_refresh(self) -> None:
        try:
            self._refresh_catalog()
        except SQLAlchemyError:
            self.status_label.setText("Estado: no se pudieron aplicar los filtros de productos.")

    def _handle_clear_catalog_filters(self) -> None:
        self.catalog_page_index = 0
        self.catalog_search_input.clear()
        for combo in (
            self.catalog_school_scope_filter_combo,
            self.catalog_status_filter_combo,
            self.catalog_stock_filter_combo,
            self.catalog_layaway_filter_combo,
            self.catalog_origin_filter_combo,
            self.catalog_duplicate_filter_combo,
        ):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        for widget in (
            self.catalog_category_filter_combo,
            self.catalog_brand_filter_combo,
            self.catalog_school_filter_combo,
            self.catalog_type_filter_combo,
            self.catalog_piece_filter_combo,
            self.catalog_size_filter_combo,
            self.catalog_color_filter_combo,
        ):
            widget.clear_selection()
        self._refresh_catalog_uniform_macro_buttons()
        self._refresh_catalog_section_controls()
        self._handle_catalog_filters_changed()

    def _set_catalog_uniform_macro_filter(self, macro_type: str) -> None:
        current_selection = self.catalog_type_filter_combo.selected_values()
        next_selection = resolve_catalog_uniform_macro_selection(
            current_selection=current_selection,
            macro_type=macro_type,
        )
        if not next_selection:
            self.catalog_type_filter_combo.clear_selection()
        else:
            self.catalog_type_filter_combo.set_selected_values(next_selection)
        self._refresh_catalog_uniform_macro_buttons()

    def _refresh_catalog_uniform_macro_buttons(self) -> None:
        macro_states = build_catalog_uniform_macro_button_states(
            available_macros=self.catalog_uniform_macro_buttons.keys(),
            selected_types=self.catalog_type_filter_combo.selected_values(),
        )
        for macro_type, button in self.catalog_uniform_macro_buttons.items():
            is_active = macro_states.get(macro_type, False)
            button.setProperty("active", "true" if is_active else "false")
            button.style().unpolish(button)
            button.style().polish(button)

    def _refresh_catalog_section_controls(self) -> None:
        is_general_only = str(self.catalog_school_scope_filter_combo.currentData() or "") in ("general_only", "unidentified")
        if is_general_only and self.catalog_school_filter_combo.selected_values():
            self.catalog_school_filter_combo.clear_selection()
        self.catalog_school_filter_combo.setEnabled(not is_general_only)

    def _selected_catalog_row(self) -> dict[str, object] | None:
        self._asegura_catalogo()
        inventory_variant_id = self._inventory_table_variant_id_at_row(self.inventory_table.currentRow())
        if inventory_variant_id is None:
            # Sin selección en inventario → usar la tabla de catálogo (pestaña Catálogo).
            return resolve_catalog_row(self.catalog_rows, self.catalog_table.currentRow())
        selected_from_inventory = find_catalog_row_by_variant_id(
            self.catalog_filtered_rows,
            inventory_variant_id,
        )
        if selected_from_inventory is not None:
            return selected_from_inventory
        return find_catalog_row_by_variant_id(
            self._load_catalog_snapshot_rows(),
            inventory_variant_id,
        )

    def _dialog_prefill_variant_id(self) -> int | None:
        """Variante a pre-seleccionar en dialogs de stock/compra: siempre desde inventory_table."""
        return self._inventory_table_variant_id_at_row(self.inventory_table.currentRow())

    def _clear_catalog_editor(self) -> None:
        self.catalog_selection_label.setText(build_empty_inventory_overview_view().catalog_selection_label)
        self.products_selection_label.setText(build_empty_catalog_selection_view().selection_label)
        empty_overview = build_empty_inventory_overview_view()
        self.toggle_product_button.setText(empty_overview.toggle_product_label)
        self.toggle_variant_button.setText(empty_overview.toggle_variant_label)

    def _restore_catalog_selection_after_mutation(self, variant_id: int) -> None:
        self._asegura_catalogo()
        restored = self._select_catalog_variant(variant_id)
        if restored:
            return
        self.catalog_table.clearSelection()
        self.catalog_table.setCurrentCell(-1, -1)
        self.inventory_table.clearSelection()
        self.inventory_table.setCurrentCell(-1, -1)
        self._clear_catalog_editor()

    def _select_catalog_variant(self, variant_id: int) -> bool:
        self._asegura_catalogo()
        filtered_row_index = find_catalog_row_index_by_variant_id(self.catalog_filtered_rows, variant_id)
        if filtered_row_index is None:
            return False
        target_page_index = filtered_row_index // CATALOG_PAGE_SIZE
        if target_page_index != self.catalog_page_index:
            self.catalog_page_index = target_page_index
            self._run_catalog_filter_refresh()
        row_index = find_catalog_row_index_by_variant_id(self.catalog_rows, variant_id)
        if row_index is None:
            return False
        self.catalog_table.blockSignals(True)
        try:
            self.catalog_table.setCurrentCell(row_index, 0)
            self.catalog_table.selectRow(row_index)
        finally:
            self.catalog_table.blockSignals(False)
        self._handle_catalog_selection()
        return True
