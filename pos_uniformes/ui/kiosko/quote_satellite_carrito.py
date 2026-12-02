"""El carrito del kiosko: agregar, quitar y cambiar piezas, y cómo se ve.

Los métodos del carrito salieron tal cual de `ui/kiosko/quote_satellite_window.py` el
2026-11-30 (fase 4 del plan de arquitectura, sección 2). `QuoteSatelliteWindow`
hereda de `CarritoDelKioskoMixin`, así que se llaman igual que antes
(`self._refresh_quote_cart_table()`, etc.) y usan el mismo estado
(`self.quote_cart`, `self.quote_cart_table`...).

Para las pruebas: lo que aquí se usa de `get_session` y de los servicios se
parcha en ESTE módulo (`pos_uniformes.ui.kiosko.quote_satellite_carrito`), no en la
ventana.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.presupuesto_service import PresupuestoService
from pos_uniformes.services.ventas.sale_cart_update_service import update_sale_cart_item_quantity
from pos_uniformes.ui.dialogs.printable_text_dialog import open_printable_text_dialog
from pos_uniformes.ui.helpers.quote_cart_view_helper import build_quote_cart_view, normalize_cart_row_index
from pos_uniformes.ui.helpers.quote_feedback_helper import build_quote_guard_feedback
from pos_uniformes.ui.helpers.quote_sports_uniform_helper import add_quote_scan_variants
from pos_uniformes.ui.helpers.sale_sports_uniform_helper import restore_sports_uniform_playera_price_if_needed
from pos_uniformes.ui.helpers.satelite_pantalla_helper import (
    _clear_layout,
    _configure_satellite_table,
    _icon_from_asset,
    _table_item,
)
from pos_uniformes.ui.helpers.satelite_textos_helper import _build_cart_ticket_text

# El mismo logger de antes, para que el log del kiosko no cambie.
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


class _DoubleClickFrame(QFrame):
    """QFrame que emite una señal dedicada al hacer doble clic."""

    from PyQt6.QtCore import pyqtSignal as _pyqtSignal
    double_clicked = _pyqtSignal()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
        try:
            super().mouseDoubleClickEvent(event)
        except RuntimeError:
            pass


class CarritoDelKioskoMixin:
    """Métodos del carrito de `QuoteSatelliteWindow` (ver el docstring del módulo)."""

    def _build_editor_cart_panel(self) -> QGroupBox:
        """Construye el panel del carrito: tabla de líneas, totales y resumen."""
        cart_box = QGroupBox("Carrito")
        cart_layout = QVBoxLayout()
        cart_layout.setSpacing(10)

        self.quote_cart_table.setColumnCount(7)
        self.quote_cart_table.setHorizontalHeaderLabels(
            ["Cantidad", "Producto", "Talla", "Nivel", "Escuela", "Precio", "Subtotal"]
        )
        self.quote_cart_table.setObjectName("cashierCartTable")
        self.quote_cart_table.verticalHeader().setVisible(False)
        self.quote_cart_table.verticalHeader().setDefaultSectionSize(46)
        self.quote_cart_table.setAlternatingRowColors(True)
        self.quote_cart_table.setSelectionBehavior(self.quote_cart_table.SelectionBehavior.SelectRows)
        self.quote_cart_table.setMinimumHeight(320)
        _configure_satellite_table(
            self.quote_cart_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5, 6),
        )

        totals_card = QFrame()
        totals_card.setObjectName("satTotalsCard")
        totals_layout = QVBoxLayout()
        totals_layout.setContentsMargins(16, 14, 16, 14)
        totals_layout.setSpacing(4)
        totals_title = QLabel("Presupuesto estimado")
        totals_title.setObjectName("satMeta")
        self.quote_total_label.setObjectName("satTotal")
        totals_layout.addWidget(totals_title)
        totals_layout.addWidget(self.quote_total_label)
        totals_card.setLayout(totals_layout)

        self.quote_summary_label.setObjectName("satSummary")
        self.quote_school_summary_label.setObjectName("satDetailMeta")
        self.quote_school_summary_label.setWordWrap(True)

        cart_layout.addWidget(self.quote_cart_table)
        cart_layout.addWidget(totals_card, 0, Qt.AlignmentFlag.AlignRight)
        cart_layout.addWidget(self.quote_summary_label)
        cart_layout.addWidget(self.quote_school_summary_label)
        cart_box.setLayout(cart_layout)
        return cart_box

    def _handle_add_lookup_to_quote(self) -> None:
        if self.lookup_snapshot is None:
            QMessageBox.warning(self, "Sin consulta", "Consulta primero un SKU para agregarlo al presupuesto.")
            self.kiosk_scan_input.setFocus()
            return
        self._add_quote_item_by_sku(self.lookup_snapshot.sku, 1)

    def _add_quote_item_by_sku(self, sku: str, quantity: int) -> None:
        feedback = build_quote_guard_feedback(
            "add_item",
            can_operate=self._can_build_cart(),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return

        normalized_sku = sku.strip().upper()
        if not normalized_sku:
            QMessageBox.warning(self, "Datos incompletos", "Captura un SKU antes de agregarlo.")
            return

        if self.offline_mode:
            self._add_quote_item_from_cache(normalized_sku, quantity)
            return

        try:
            with get_session() as session:
                variant = PresupuestoService.obtener_variante_por_sku(session, normalized_sku)
                if variant is None:
                    raise ValueError(f"El SKU '{normalized_sku}' no existe o esta inactivo.")
                result = add_quote_scan_variants(
                    self,
                    session,
                    quote_cart=self.quote_cart,
                    scanned_variant=variant,
                    quantity=quantity,
                    variant_loader=PresupuestoService.obtener_variante_por_sku,
                )
                if result is None:
                    self.kiosk_scan_input.setFocus()
                    return
        except SQLAlchemyError as db_exc:
            # Conexión caída: agregar desde el catálogo local en vez de fallar.
            logger.warning("Agregar online falló, usando catálogo local: %s", db_exc)
            self._add_quote_item_from_cache(normalized_sku, quantity)
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo agregar", str(exc))
            return

        self._rebajar_presupuesto()
        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()
        self._set_status(result.feedback_message)

    def _add_quote_item_from_cache(self, normalized_sku: str, quantity: int) -> None:
        row = self._find_row_by_sku(normalized_sku)
        if row is None:
            QMessageBox.warning(self, "SKU no encontrado", f"'{normalized_sku}' no esta en el catalogo local.")
            return
        from pos_uniformes.services.nombre_con_color_service import multicolor_en_filas, nombre_con_color

        product_name = nombre_con_color(
            str(row.get("producto_nombre_base") or row.get("producto_nombre") or normalized_sku),
            row.get("color"),
            multicolor=multicolor_en_filas(self.catalog_snapshot_rows, row.get("producto_id")),
        )
        unit_price = Decimal(str(row.get("precio_venta") or "0"))
        existing = next((i for i in self.quote_cart if str(i.get("sku", "")) == normalized_sku), None)
        if existing:
            existing["cantidad"] = int(existing["cantidad"]) + quantity
        else:
            self.quote_cart.append({
                "sku": normalized_sku,
                "producto_nombre": product_name,
                "cantidad": quantity,
                "precio_unitario": unit_price,
                "talla": str(row.get("talla") or ""),
                "nivel_educativo_nombre": str(row.get("nivel_educativo_nombre") or ""),
                "escuela_nombre": str(row.get("escuela_nombre") or ""),
                "tipo_pieza_nombre": str(row.get("tipo_pieza_nombre") or ""),
            })
        self._rebajar_presupuesto()
        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()
        self._set_status(f"Agregado: {product_name} ({normalized_sku})")

    def _rebajar_presupuesto(self) -> None:
        """Oferta y Liquidación también en el presupuesto (Daniel, 2026-12-01:
        «Sí, cotizar a precio de liquidación»). Lee la rebaja de la fila del
        catálogo del kiosko, igual con o sin conexión. Si algo falla, el
        presupuesto sigue con el precio normal."""
        from pos_uniformes.services.rebaja_service import rebajar_lineas_presupuesto

        try:
            rebajar_lineas_presupuesto(self.quote_cart, self._find_row_by_sku)
        except Exception:  # noqa: BLE001 — sin rebaja, precio normal
            logger.warning("No se pudo poner la rebaja en el presupuesto", exc_info=True)

    def _handle_remove_quote_item(self) -> None:
        selected_row = self.quote_cart_table.currentRow()
        feedback = build_quote_guard_feedback(
            "remove_item",
            has_selection=0 <= selected_row < len(self.quote_cart),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        self._remove_quote_item_at_index(selected_row)

    def _change_sidebar_item_quantity(self, row_index: int, delta: int) -> None:
        index = normalize_cart_row_index(row_index, len(self.quote_cart))
        if index is None:
            return
        item = self.quote_cart[index]
        new_qty = max(1, int(item.get("cantidad") or 1) + delta)
        if self.offline_mode:
            item["cantidad"] = new_qty
        else:
            try:
                with get_session() as session:
                    update_sale_cart_item_quantity(
                        session,
                        sale_cart=self.quote_cart,
                        row_index=index,
                        new_quantity=new_qty,
                        variant_loader=PresupuestoService.obtener_variante_por_sku,
                        stock_validator=lambda _v, _c: None,
                    )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Cantidad no actualizada", str(exc))
                return
        self._refresh_quote_cart_table()

    def _remove_quote_item_at_index(self, row_index: int) -> None:
        index = normalize_cart_row_index(row_index, len(self.quote_cart))
        if index is None:
            return
        removed_line_item = dict(self.quote_cart[index])
        self.quote_cart.pop(index)
        restore_message = restore_sports_uniform_playera_price_if_needed(
            self.quote_cart,
            removed_line_item=removed_line_item,
        )
        self._refresh_quote_cart_table()
        if self.quote_cart:
            self.quote_cart_table.selectRow(min(index, len(self.quote_cart) - 1))
        if restore_message:
            self._set_status(restore_message)

    def _change_selected_quote_item_quantity(self, delta: int) -> None:
        selected_row = self.quote_cart_table.currentRow()
        if selected_row < 0 or selected_row >= len(self.quote_cart):
            QMessageBox.warning(self, "Sin seleccion", "Selecciona una linea del presupuesto.")
            return

        selected_item = self.quote_cart[selected_row]
        current_quantity = int(selected_item.get("cantidad") or 1)
        new_quantity = current_quantity + int(delta)
        if new_quantity <= 0:
            QMessageBox.information(
                self,
                "Cantidad minima",
                "Usa 'Quitar linea' si quieres sacar por completo el articulo del presupuesto.",
            )
            return
        if self.offline_mode:
            selected_item["cantidad"] = new_quantity
        else:
            try:
                with get_session() as session:
                    update_sale_cart_item_quantity(
                        session,
                        sale_cart=self.quote_cart,
                        row_index=selected_row,
                        new_quantity=new_quantity,
                        variant_loader=PresupuestoService.obtener_variante_por_sku,
                        stock_validator=lambda _variante, _cantidad: None,
                    )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Cantidad no actualizada", str(exc))
                return
        self._refresh_quote_cart_table()
        self.quote_cart_table.selectRow(selected_row)

    def _handle_decrease_quote_item_quantity(self) -> None:
        self._change_selected_quote_item_quantity(-1)

    def _handle_increase_quote_item_quantity(self) -> None:
        self._change_selected_quote_item_quantity(1)

    def _handle_clear_quote_cart(self) -> None:
        self.quote_cart.clear()
        self._refresh_quote_cart_table()
        self._reset_quote_form()
        self._set_status("Armado limpiado.")

    def _handle_sidebar_clear_pieces(self) -> None:
        """Papelera de la barra 'Piezas agregadas': vacía el armado actual."""
        if not self.quote_cart:
            return  # nada que limpiar
        confirm = QMessageBox.question(
            self,
            "Limpiar piezas",
            "¿Quitar todas las piezas agregadas del presupuesto actual?",
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self._handle_clear_quote_cart()

    def _handle_print_cart(self) -> None:
        if not self.quote_cart:
            QMessageBox.warning(self, "Presupuesto vacio", "Agrega al menos un producto al presupuesto.")
            return
        folio = self._generate_quote_folio()
        client_name = self.quote_client_combo.currentText().strip() or "Mostrador / sin cliente"
        notes = self.quote_note_input.toPlainText().strip()
        validity_date = self.quote_validity_input.date().toPyDate()
        cart_view = build_quote_cart_view(self.quote_cart)
        content = _build_cart_ticket_text(
            folio=folio,
            client_name=client_name,
            cart=self.quote_cart,
            total=cart_view.total,
            validity_date=validity_date,
            notes=notes,
        )
        open_printable_text_dialog(self, f"Presupuesto {folio}", content)

    def _refresh_quote_cart_table(self) -> None:
        overall_cart_view = build_quote_cart_view(self.quote_cart)
        cart_view = overall_cart_view
        self.quote_cart_table.setRowCount(len(cart_view.rows))
        for row_index, row in enumerate(cart_view.rows):
            for column_index, value in enumerate(row.values):
                self.quote_cart_table.setItem(row_index, column_index, _table_item(value))
        self.quote_total_label.setText(cart_view.summary.total_label)
        self.quote_summary_label.setText(cart_view.summary.summary_label)
        self.quote_school_summary_label.setText(overall_cart_view.summary.school_summary_label)
        self.sidebar_total_label.setText(overall_cart_view.summary.total_label)
        self.sidebar_summary_label.setText(
            f"{overall_cart_view.summary.summary_label}\n{overall_cart_view.summary.school_summary_label}"
        )
        self._refresh_sidebar_quote_items()
        self.kiosk_budget_total_label.setText(overall_cart_view.summary.total_label)
        self.kiosk_budget_summary_label.setText(
            f"{overall_cart_view.summary.summary_label}\n{overall_cart_view.summary.school_summary_label}"
        )
        self._apply_action_state()

    def _refresh_sidebar_quote_items(self) -> None:
        _clear_layout(self.sidebar_items_layout)
        line_count = len(self.quote_cart)
        piece_count = sum(max(int(item.get("cantidad") or 0), 0) for item in self.quote_cart)
        line_label = "linea" if line_count == 1 else "lineas"
        piece_label = "pza" if piece_count == 1 else "pzas"
        self.sidebar_items_count_label.setText(f"{line_count} {line_label} | {piece_count} {piece_label}")
        if not self.quote_cart:
            empty_label = QLabel("Aun no agregas piezas.\nAqui veras el armado listo para revisar.")
            empty_label.setObjectName("satSidebarItemEmpty")
            empty_label.setWordWrap(True)
            self.sidebar_items_layout.addWidget(empty_label)
            self.sidebar_items_layout.addStretch()
            return
        for row_index, line_item in enumerate(self.quote_cart):
            self.sidebar_items_layout.addWidget(self._build_sidebar_quote_item_card(row_index, line_item))
        self.sidebar_items_layout.addStretch()

    def _build_sidebar_quote_item_card(self, row_index: int, line_item: dict[str, object]) -> QFrame:
        card = _DoubleClickFrame()
        card.setObjectName("satSidebarItemCard")
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        quantity = max(int(line_item.get("cantidad") or 0), 0)
        unit_price = Decimal(str(line_item.get("precio_unitario") or "0")).quantize(Decimal("0.01"))
        subtotal = (unit_price * Decimal(quantity)).quantize(Decimal("0.01"))

        product_name = str(
            line_item.get("producto_nombre")
            or line_item.get("descripcion")
            or line_item.get("sku")
            or "Producto"
        )
        talla = str(line_item.get("talla") or "").strip()
        sku = str(line_item.get("sku") or "").strip()

        # Fila superior: nombre + quitar
        name_label = QLabel(product_name)
        name_label.setObjectName("satSidebarItemName")
        name_label.setWordWrap(True)
        remove_button = QPushButton("✕")
        remove_button.setObjectName("sidebarItemRemoveButton")
        remove_button.setFixedSize(26, 26)
        remove_button.clicked.connect(lambda checked=False, index=row_index: self._remove_quote_item_at_index(index))
        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(4)
        name_row.addWidget(name_label, 1)
        name_row.addWidget(remove_button, 0, Qt.AlignmentFlag.AlignTop)

        # Fila meta: talla + sku
        meta_parts = []
        if talla and talla != "-":
            meta_parts.append(f"Talla {talla}")
        if sku:
            meta_parts.append(sku)
        if meta_parts:
            meta_label = QLabel(" · ".join(meta_parts))
            meta_label.setObjectName("satSidebarItemMeta")

        # Precio en SU PROPIA fila: con "c/u" ensanchaba la tarjeta y
        # empujaba los botones ± fuera del sidebar (bug de 2 piezas).
        price_label = QLabel(
            f"${subtotal}" + (f"  (${unit_price} c/u)" if quantity > 1 else "")
        )
        price_label.setObjectName("satSidebarItemQty")
        price_label.setWordWrap(True)
        oferta = _oferta_de_linea(line_item)
        if oferta is not None:
            # Rebajada (2026-12-01): el de antes tachado junto al de hoy, en rojo.
            from pos_uniformes.ui.helpers.oferta_kiosko_widgets import GRIS_ANTES, ROJO

            antes = (Decimal(str(line_item.get("precio_normal"))) * Decimal(quantity)).quantize(Decimal("0.01"))
            price_label.setTextFormat(Qt.TextFormat.RichText)
            price_label.setText(
                f"<span style='color:{GRIS_ANTES}; text-decoration:line-through;'>${antes}</span>&nbsp; "
                f"<span style='color:{ROJO}; font-weight:900;'>${subtotal}</span>"
                f"<br><span style='color:{ROJO}; font-weight:900;'>★ {oferta.titulo} {oferta.porcentaje}</span>"
            )

        minus_btn = QPushButton("−")
        minus_btn.setObjectName("sidebarItemRemoveButton")
        minus_btn.setFixedSize(34, 34)
        minus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, -1))

        qty_label = QLabel(str(quantity))
        qty_label.setObjectName("satSidebarItemQty")
        qty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qty_label.setFixedWidth(28)

        plus_btn = QPushButton("+")
        plus_btn.setObjectName("sidebarItemRemoveButton")
        plus_btn.setFixedSize(34, 34)
        plus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, 1))

        qty_row = QHBoxLayout()
        qty_row.setContentsMargins(0, 0, 0, 0)
        qty_row.setSpacing(6)
        qty_row.addStretch()
        qty_row.addWidget(minus_btn)
        qty_row.addWidget(qty_label)
        qty_row.addWidget(plus_btn)

        layout.addLayout(name_row)
        if meta_parts:
            layout.addWidget(meta_label)
        layout.addWidget(price_label)
        layout.addLayout(qty_row)
        card.setLayout(layout)

        card.double_clicked.connect(self._show_cart_popup)
        return card

    def _show_cart_popup(self) -> None:
        """Popup "Piezas agregadas" — rediseño táctil (2026-09-06): tabla
        limpia (sin columna Color), cantidad con −/+ grandes, bote por
        renglón y solo las acciones útiles: Imprimir, WhatsApp, Limpiar y
        Cerrar. "Guardar borrador" y "Ticket de venta" se RETIRARON (Daniel
        no los usa; sus handlers siguen vivos por si se reviven)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Piezas agregadas")
        dlg.setMinimumWidth(820)
        dlg.setMinimumHeight(520)
        dlg.setStyleSheet(
            "QDialog { background: #f4ede2; }"
            "QLabel { color: #2c2a27; background: transparent; }"
            "QTableWidget { background: #fffdf8; border: 1px solid #ddd0c0;"
            "  border-radius: 12px; font-size: 16px; color: #2c2a27; }"
            "QTableWidget::item { padding: 6px 10px; border-bottom: 1px solid #f0e6db; }"
            "QTableWidget::item:selected { background: #f7e3d8; color: #2c2a27; }"
            "QHeaderView::section { background: #f4ede2; color: #73341c;"
            "  font-weight: 800; font-size: 13px; padding: 10px 10px; border: none;"
            "  border-bottom: 2px solid #ddd0c0; }"
        )
        dlg_layout = QVBoxLayout()
        dlg_layout.setContentsMargins(18, 16, 18, 16)
        dlg_layout.setSpacing(12)

        # --- Resumen superior ---
        summary_frame = QFrame()
        summary_frame.setStyleSheet(
            "QFrame { background: #fffdf8; border: 1px solid #ddd0c0; border-radius: 14px; }"
        )
        summary_layout = QHBoxLayout()
        summary_layout.setContentsMargins(16, 12, 16, 12)
        summary_layout.setSpacing(24)
        lines_label = QLabel()
        pieces_label = QLabel()
        for lbl in (lines_label, pieces_label):
            lbl.setStyleSheet("font-size: 15px; font-weight: 600; color: #5f594f; border: none;")
        summary_total_label = QLabel()
        summary_total_label.setStyleSheet(
            "font-size: 22px; font-weight: 800; color: #87492c; border: none;"
        )
        summary_layout.addWidget(lines_label)
        summary_layout.addWidget(pieces_label)
        summary_layout.addStretch()
        summary_layout.addWidget(summary_total_label)
        summary_frame.setLayout(summary_layout)

        # --- Tabla ---
        columns = ["Producto", "Talla", "SKU", "Cantidad", "Precio", "Subtotal", ""]
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(False)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 80), (2, 130), (3, 170), (4, 110), (5, 120), (6, 64)):
            table.setColumnWidth(col, width)
        # Fila = botones(40) + padding(6+6) + holgura (misma lección del carrito)
        _ALTO_FILA = 56

        _BTN_QTY = (
            "QPushButton { background: #ffffff; color: #2c2a27;"
            "  border: 1.5px solid #ddd0c0; border-radius: 10px;"
            "  font-size: 20px; font-weight: 800; }"
            "QPushButton:pressed { background: #f1e6d6; }"
        )
        _BTN_DEL = (
            "QPushButton { background: #ffffff; color: #a33b25;"
            "  border: 1.5px solid #e2b7ad; border-radius: 10px;"
            "  font-size: 18px; font-weight: 800; }"
            "QPushButton:pressed { background: #fde3dd; }"
        )

        def _refresh_table():
            table.setRowCount(0)
            total = Decimal("0")
            total_pieces = 0
            for original_idx, item in enumerate(self.quote_cart):
                qty = max(int(item.get("cantidad") or 0), 0)
                unit_price = Decimal(str(item.get("precio_unitario") or "0")).quantize(Decimal("0.01"))
                subtotal = (unit_price * Decimal(qty)).quantize(Decimal("0.01"))
                total += subtotal
                total_pieces += qty
                pname = str(
                    item.get("producto_nombre") or item.get("descripcion") or item.get("sku") or "Producto"
                )
                talla = str(item.get("talla") or "—").strip()
                sku = str(item.get("sku") or "—").strip()

                row = table.rowCount()
                table.insertRow(row)
                values = [pname, talla, sku, "", f"${unit_price:,.2f}", f"${subtotal:,.2f}"]
                for col_idx, value in enumerate(values):
                    cell = QTableWidgetItem(value)
                    align = Qt.AlignmentFlag.AlignVCenter | (
                        Qt.AlignmentFlag.AlignRight if col_idx >= 4
                        else Qt.AlignmentFlag.AlignCenter if col_idx == 1
                        else Qt.AlignmentFlag.AlignLeft
                    )
                    cell.setTextAlignment(align)
                    if col_idx == 5:
                        font = cell.font(); font.setBold(True); cell.setFont(font)
                    table.setItem(row, col_idx, cell)
                oferta = _oferta_de_linea(item)
                if oferta is not None:
                    # Rebajada (2026-12-01): «★ $199.00 · antes $399» en rojo.
                    from PyQt6.QtGui import QColor as _QColor

                    from pos_uniformes.ui.helpers.oferta_kiosko_widgets import ROJO

                    table.setColumnWidth(4, max(table.columnWidth(4), 190))
                    precio_cell = table.item(row, 4)
                    precio_cell.setText(f"★ ${unit_price:,.2f} · antes {oferta.antes}")
                    precio_cell.setToolTip(f"{oferta.titulo} {oferta.porcentaje} · {oferta.ahorro}")
                    for col_idx in (4, 5):
                        table.item(row, col_idx).setForeground(_QColor(ROJO))

                # Cantidad: − [n] + (tamaño dedo)
                qty_widget = QWidget()
                qty_hl = QHBoxLayout(qty_widget)
                qty_hl.setContentsMargins(0, 0, 0, 0)
                qty_hl.setSpacing(4)
                qty_hl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                minus_btn = QPushButton("−")
                plus_btn = QPushButton("+")
                for b in (minus_btn, plus_btn):
                    b.setFixedSize(44, 40)
                    b.setAutoDefault(False)
                    b.setStyleSheet(_BTN_QTY)
                qty_lbl = QLabel(str(qty))
                qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_lbl.setFixedWidth(34)
                qty_lbl.setStyleSheet("font-weight: 800; font-size: 18px; color: #2c2a27;")

                # clicked pasa checked como primer argumento posicional:
                # sin absorberlo, index recibiría False (== fila 0).
                def _on_minus(checked=False, index=original_idx):
                    self._change_sidebar_item_quantity(index, -1)
                    _refresh_table()

                def _on_plus(checked=False, index=original_idx):
                    self._change_sidebar_item_quantity(index, 1)
                    _refresh_table()

                minus_btn.clicked.connect(_on_minus)
                plus_btn.clicked.connect(_on_plus)
                qty_hl.addWidget(minus_btn)
                qty_hl.addWidget(qty_lbl)
                qty_hl.addWidget(plus_btn)
                table.setCellWidget(row, 3, qty_widget)

                # Eliminar línea
                remove_holder = QWidget()
                rh = QHBoxLayout(remove_holder)
                rh.setContentsMargins(0, 0, 0, 0)
                rh.setAlignment(Qt.AlignmentFlag.AlignCenter)
                remove_btn = QPushButton("")
                remove_btn.setFixedSize(44, 40)
                remove_btn.setAutoDefault(False)
                remove_btn.setStyleSheet(_BTN_DEL)
                remove_btn.setToolTip("Quitar esta pieza")
                try:
                    remove_btn.setIcon(_icon_from_asset("kiosk_icons/trash.svg"))
                    remove_btn.setIconSize(QSize(18, 18))
                except Exception:  # noqa: BLE001
                    remove_btn.setText("✕")

                def _on_remove(checked=False, index=original_idx):
                    self._remove_quote_item_at_index(index)
                    _refresh_table()

                remove_btn.clicked.connect(_on_remove)
                rh.addWidget(remove_btn)
                table.setCellWidget(row, 6, remove_holder)
                table.setRowHeight(row, _ALTO_FILA)

            n_lines = len(self.quote_cart)
            lines_label.setText(f"{n_lines} línea{'s' if n_lines != 1 else ''}")
            pieces_label.setText(f"{total_pieces} pieza{'s' if total_pieces != 1 else ''}")
            summary_total_label.setText(f"Total: ${total.quantize(Decimal('0.01')):,.2f}")
            if not self.quote_cart:
                lines_label.setText("Presupuesto vacío")
                pieces_label.setText("")
                summary_total_label.setText("$0.00")

        _refresh_table()

        # --- Acciones (solo las útiles) ---
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(10)
        _post_action = None

        def _close_and_run(action):
            nonlocal _post_action
            _post_action = action
            dlg.accept()

        _BTN_PRIMARIO = (
            "QPushButton { background: #a84f2d; color: #ffffff; border: none;"
            "  border-radius: 14px; min-height: 58px; padding: 0 26px;"
            "  font-size: 17px; font-weight: 800; }"
            "QPushButton:pressed { background: #8a4326; }"
        )
        _BTN_SUAVE = (
            "QPushButton { background: #f8f2e9; color: #73341c;"
            "  border: 1px solid #ddd0c0; border-radius: 14px; min-height: 58px;"
            "  padding: 0 22px; font-size: 16px; font-weight: 700; }"
            "QPushButton:pressed { background: #e8dbc7; }"
        )
        _BTN_PELIGRO = (
            "QPushButton { background: #ffffff; color: #a33b25;"
            "  border: 1.5px solid #e2b7ad; border-radius: 14px; min-height: 58px;"
            "  padding: 0 22px; font-size: 16px; font-weight: 700; }"
            "QPushButton:pressed { background: #fde3dd; }"
        )

        print_btn = QPushButton("🖨  Imprimir")
        print_btn.setStyleSheet(_BTN_PRIMARIO)
        print_btn.clicked.connect(lambda: _close_and_run(self._handle_print_cart))

        whatsapp_btn = QPushButton("WhatsApp")
        whatsapp_btn.setStyleSheet(_BTN_SUAVE)
        whatsapp_btn.clicked.connect(lambda: _close_and_run(self._handle_open_quote_whatsapp))

        clear_btn = QPushButton("Limpiar")
        clear_btn.setStyleSheet(_BTN_PELIGRO)

        def _handle_clear():
            confirm = QMessageBox.question(
                dlg,
                "Limpiar presupuesto",
                "¿Eliminar todas las piezas del presupuesto actual?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm == QMessageBox.StandardButton.Yes:
                self.quote_cart.clear()
                _refresh_table()
                self._refresh_quote_cart_table()

        clear_btn.clicked.connect(_handle_clear)

        close_btn = QPushButton("Cerrar")
        close_btn.setStyleSheet(_BTN_SUAVE)
        close_btn.clicked.connect(dlg.accept)
        for b in (print_btn, whatsapp_btn, clear_btn, close_btn):
            b.setAutoDefault(False)

        actions_layout.addWidget(print_btn, 2)
        actions_layout.addWidget(whatsapp_btn, 1)
        actions_layout.addWidget(clear_btn, 1)
        actions_layout.addStretch(1)
        actions_layout.addWidget(close_btn, 1)

        dlg_layout.addWidget(summary_frame)
        dlg_layout.addWidget(table, 1)
        dlg_layout.addLayout(actions_layout)
        dlg.setLayout(dlg_layout)
        dlg.exec()
        if _post_action is not None:
            _post_action()


def _oferta_de_linea(line_item):
    """El letrero de un renglón rebajado del presupuesto, o None."""
    from pos_uniformes.services.rebaja_service import oferta_de_linea_presupuesto

    try:
        return oferta_de_linea_presupuesto(line_item)
    except Exception:  # noqa: BLE001 — un renglón raro se pinta como siempre
        logger.debug("Renglón del presupuesto sin letrero de oferta", exc_info=True)
        return None
