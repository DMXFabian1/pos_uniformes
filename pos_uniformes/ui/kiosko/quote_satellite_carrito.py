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
from pos_uniformes.ui.helpers import piezas_agregadas_helper as piezas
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

    def _build_sidebar_pieces_footer(self) -> QFrame:
        """Pie del recuadro «Piezas agregadas»: total, ahorro y «Ver detalle»."""
        pie = QFrame()
        pie.setObjectName("piezasPie")
        pie.setStyleSheet(piezas.ESTILO_PIE)
        ly = QVBoxLayout(pie)
        ly.setContentsMargins(0, 10, 0, 0)
        ly.setSpacing(6)
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        etiqueta = QLabel("TOTAL")
        etiqueta.setObjectName("piezasPieEtiqueta")
        self.sidebar_pieces_total_label = QLabel("$0.00")
        self.sidebar_pieces_total_label.setObjectName("piezasPieTotal")
        fila.addWidget(etiqueta, 0, Qt.AlignmentFlag.AlignVCenter)
        fila.addStretch(1)
        fila.addWidget(self.sidebar_pieces_total_label)
        ly.addLayout(fila)
        self.sidebar_pieces_savings_label = QLabel("")
        self.sidebar_pieces_savings_label.setObjectName("piezasAhorro")
        self.sidebar_pieces_savings_label.setWordWrap(True)
        self.sidebar_pieces_savings_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sidebar_pieces_savings_label.setVisible(False)
        ly.addWidget(self.sidebar_pieces_savings_label)
        # «Ver todo» va arriba, junto al conteo (lo pone la ventana con
        # `_build_sidebar_pieces_count_row`); abre lo mismo que el doble clic.
        self.sidebar_pieces_detail_button = QPushButton("Ver todo ⤢")
        self.sidebar_pieces_detail_button.setObjectName("piezasVerDetalle")
        self.sidebar_pieces_detail_button.setStyleSheet(piezas.ESTILO_PIE)
        self.sidebar_pieces_detail_button.setToolTip("También se abre con doble clic en una pieza")
        self.sidebar_pieces_detail_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_pieces_detail_button.setAutoDefault(False)
        self.sidebar_pieces_detail_button.setEnabled(False)
        self.sidebar_pieces_detail_button.clicked.connect(lambda checked=False: self._show_cart_popup())
        return pie

    def _build_sidebar_pieces_count_row(self) -> QHBoxLayout:
        """«5 líneas · 6 piezas» …… «Ver todo ⤢». Llamar después del pie."""
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(self.sidebar_items_count_label, 0, Qt.AlignmentFlag.AlignVCenter)
        fila.addStretch(1)
        fila.addWidget(self.sidebar_pieces_detail_button)
        return fila

    def _refresh_sidebar_quote_items(self) -> None:
        # Al apretar −/+ el recuadro se vuelve a armar; sin esto la lista
        # brincaba hasta arriba y la empleada perdía la pieza que tocaba.
        barra = self.sidebar_items_scroll.verticalScrollBar()
        posicion = barra.value()
        _clear_layout(self.sidebar_items_layout)
        resumen = piezas.resumir(self.quote_cart)
        self.sidebar_items_count_label.setText(resumen.texto_conteo)
        total_label = getattr(self, "sidebar_pieces_total_label", None)
        if total_label is not None:
            total_label.setText(resumen.texto_total)
            self.sidebar_pieces_savings_label.setText(resumen.texto_ahorro)
            self.sidebar_pieces_savings_label.setVisible(bool(resumen.texto_ahorro))
            self.sidebar_pieces_detail_button.setEnabled(bool(self.quote_cart))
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
        if posicion:
            from PyQt6.QtCore import QTimer

            QTimer.singleShot(0, lambda: barra.setValue(min(posicion, barra.maximum())))

    def _build_sidebar_quote_item_card(self, row_index: int, line_item: dict[str, object]) -> QFrame:
        """Una pieza en la barra (rediseño 2026-12-02): renglón compacto.

        ┌──────────────────────────────┐
        │ Chamarra Acolchada       [🗑] │
        │ Talla Surtida  ★ −50%         │
        │ [−] 1 [+]      $̶3̶9̶9̶ $199.00 │
        └──────────────────────────────┘
        """
        card = _DoubleClickFrame()
        card.setObjectName("satSidebarItemCard")
        card.setStyleSheet(piezas.ESTILO_TARJETA)
        card.setToolTip("Doble clic para ver todas las piezas")
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(4)

        quantity = max(int(line_item.get("cantidad") or 0), 0)
        oferta = _oferta_de_linea(line_item)

        # Fila 1: nombre + quitar la línea
        name_label = QLabel(piezas.nombre_de(line_item))
        name_label.setObjectName("piezaNombre")
        name_label.setWordWrap(True)
        remove_button = QPushButton("")
        remove_button.setObjectName("sidebarItemRemoveButton")
        remove_button.setToolTip("Quitar esta pieza")
        remove_button.setFixedSize(36, 36)
        remove_button.setStyleSheet(piezas.ESTILO_BOTE)
        try:
            remove_button.setIcon(_icon_from_asset("kiosk_icons/trash.svg"))
            remove_button.setIconSize(QSize(16, 16))
        except Exception:  # noqa: BLE001 — sin icono, cae al texto
            remove_button.setText("✕")
        remove_button.clicked.connect(lambda checked=False, index=row_index: self._remove_quote_item_at_index(index))
        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(6)
        name_row.addWidget(name_label, 1)
        name_row.addWidget(remove_button, 0, Qt.AlignmentFlag.AlignTop)

        # Fila 2: talla y la cinta de la oferta …… el de antes tachado / c/u
        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(6)
        detalle = piezas.detalle_de(line_item, con_sku=False)
        if detalle:
            meta_label = QLabel(detalle)
            meta_label.setObjectName("piezaDetalle")
            meta_row.addWidget(meta_label)
        if oferta is not None:
            chip = QLabel(f"★ {oferta.porcentaje}" if oferta.porcentaje else f"★ {oferta.titulo}")
            chip.setObjectName("piezaChip")
            chip.setToolTip(f"{oferta.titulo} {oferta.porcentaje} · {oferta.ahorro}")
            meta_row.addWidget(chip)
        meta_row.addStretch(1)
        nota = piezas.html_nota_precio(line_item, oferta)
        if nota:
            nota_label = QLabel(nota)
            nota_label.setObjectName("piezaDetalle")
            nota_label.setTextFormat(Qt.TextFormat.RichText)
            meta_row.addWidget(nota_label)

        # Fila 3: − n +  ……  importe
        minus_btn = QPushButton("−")
        minus_btn.setObjectName("sidebarItemQtyButton")
        minus_btn.setToolTip("Quitar 1 pieza")
        minus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, -1))
        qty_label = QLabel(str(quantity))
        qty_label.setObjectName("piezaCantidad")
        qty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qty_label.setFixedWidth(26)
        plus_btn = QPushButton("+")
        plus_btn.setObjectName("sidebarItemQtyButton")
        plus_btn.setToolTip("Agregar 1 pieza")
        plus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, 1))
        # Tamaño dedo (Dany, 2026-12-02: «fácil de mover con la pantalla
        # táctil»): 40×38, como los del carrito de Venta rápida.
        for b in (minus_btn, plus_btn):
            b.setFixedSize(40, 38)
            b.setStyleSheet(piezas.ESTILO_MAS_MENOS)
        price_label = QLabel(piezas.html_precio(line_item, oferta))
        price_label.setObjectName("satSidebarItemQty")
        price_label.setTextFormat(Qt.TextFormat.RichText)
        price_label.setStyleSheet("background: transparent; padding: 0; font-size: 15px;")
        price_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        qty_row = QHBoxLayout()
        qty_row.setContentsMargins(0, 2, 0, 0)
        qty_row.setSpacing(4)
        qty_row.addWidget(minus_btn)
        qty_row.addWidget(qty_label)
        qty_row.addWidget(plus_btn)
        qty_row.addStretch(1)
        qty_row.addWidget(price_label)

        layout.addLayout(name_row)
        if meta_row.count() > 1:
            layout.addLayout(meta_row)
        layout.addLayout(qty_row)
        card.setLayout(layout)

        card.double_clicked.connect(self._show_cart_popup)
        return card

    def _show_cart_popup(self) -> None:
        """Ventana «Piezas agregadas» (doble clic en una pieza o «Ver detalle»).

        Rediseño 2026-12-02: el mismo lenguaje que el carrito de Venta rápida.
        Nombre con talla y SKU debajo (ya no se corta), precio rebajado en
        rojo con el de antes tachado, el total con lo que se ahorra y las
        mismas acciones de antes: Imprimir, WhatsApp, Limpiar y Cerrar.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle("Piezas agregadas")
        dlg.setMinimumWidth(900)
        dlg.setMinimumHeight(560)
        primario = piezas.PRIMARIO_DE_FABRICA
        try:
            tema = self._tema_de_hoy()
            primario = getattr(tema, "color_barra", "") or primario
        except Exception:  # noqa: BLE001 — sin tema, la terracota de siempre
            logger.debug("Ventana de piezas sin tema", exc_info=True)
        dlg.setStyleSheet(piezas.estilo_ventana(primario))
        dlg_layout = QVBoxLayout()
        dlg_layout.setContentsMargins(22, 18, 22, 18)
        dlg_layout.setSpacing(14)

        # --- Encabezado ---
        header = QHBoxLayout()
        header.setSpacing(12)
        titulo = QLabel("Piezas agregadas")
        titulo.setObjectName("piezasTitulo")
        conteo = QLabel()
        conteo.setObjectName("piezasConteo")
        header.addWidget(titulo)
        header.addWidget(conteo, 0, Qt.AlignmentFlag.AlignBottom)
        header.addStretch(1)

        # --- Tabla dentro de su tarjeta ---
        tarjeta = QFrame()
        tarjeta.setObjectName("piezasTarjeta")
        tarjeta_ly = QVBoxLayout(tarjeta)
        tarjeta_ly.setContentsMargins(12, 8, 12, 8)
        columns = ["Producto", "Cantidad", "Precio c/u", "Subtotal", ""]
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header_view = table.horizontalHeader()
        header_view.setStretchLastSection(False)
        header_view.setHighlightSections(False)
        header_view.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 180), (2, 140), (3, 120), (4, 84)):
            table.setColumnWidth(col, width)
        _ALTO_FILA = 72
        vacio = QLabel("El presupuesto está vacío.\nEscanea o busca una pieza para agregarla.")
        vacio.setObjectName("piezasVacio")
        vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Con el dedo: arrastrar la lista la mueve (como la barra del kiosko).
        try:
            from PyQt6.QtWidgets import QScroller

            QScroller.grabGesture(table.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)
        except Exception:  # noqa: BLE001 — sin gesto queda la barra de scroll
            logger.debug("Ventana de piezas sin arrastre táctil", exc_info=True)
        table.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        tarjeta_ly.addWidget(table, 1)
        tarjeta_ly.addWidget(vacio, 1)

        # --- Pie: acciones a la izquierda, total a la derecha ---
        total_etiqueta = QLabel("TOTAL")
        total_etiqueta.setObjectName("piezasTotalEtiqueta")
        total_label = QLabel()
        total_label.setObjectName("piezasTotal")
        ahorro_label = QLabel()
        ahorro_label.setObjectName("piezasAhorro")

        def _celda(widget: QWidget, alinear=Qt.AlignmentFlag.AlignLeft) -> QWidget:
            caja = QWidget()
            ly = QHBoxLayout(caja)
            ly.setContentsMargins(10, 0, 10, 0)
            ly.setSpacing(4)
            ly.setAlignment(alinear | Qt.AlignmentFlag.AlignVCenter)
            ly.addWidget(widget)
            return caja

        def _rich(texto: str, nombre: str = "") -> QLabel:
            lbl = QLabel(texto)
            lbl.setTextFormat(Qt.TextFormat.RichText)
            if nombre:
                lbl.setObjectName(nombre)
            return lbl

        def _refresh_table():
            table.setRowCount(0)
            for original_idx, item in enumerate(self.quote_cart):
                qty = max(int(item.get("cantidad") or 0), 0)
                oferta = _oferta_de_linea(item)
                row = table.rowCount()
                table.insertRow(row)

                # Producto: nombre y debajo talla · SKU (y la cinta si va rebajada)
                detalle = piezas.detalle_de(item, con_sku=True)
                if oferta is not None:
                    detalle += (
                        f"&nbsp;&nbsp;<span style='color:{piezas.ROJO}; font-weight:900;'>"
                        f"★ {oferta.titulo} {oferta.porcentaje}</span>"
                    )
                producto = _rich(
                    f"<div style='font-size:15px; font-weight:700; color:{piezas.TEXTO};'>"
                    f"{piezas.nombre_de(item)}</div>"
                    f"<div style='font-size:12px; color:{piezas.TENUE};'>{detalle}</div>"
                )
                producto.setWordWrap(True)
                celda_producto = QWidget()
                cp = QHBoxLayout(celda_producto)
                cp.setContentsMargins(10, 0, 10, 0)
                cp.addWidget(producto, 1)
                table.setCellWidget(row, 0, celda_producto)

                # Cantidad: − [n] + (tamaño dedo)
                minus_btn = QPushButton("−")
                plus_btn = QPushButton("+")
                minus_btn.setToolTip("Quitar 1 pieza")
                plus_btn.setToolTip("Agregar 1 pieza")
                for b in (minus_btn, plus_btn):
                    b.setFixedSize(52, 46)
                    b.setAutoDefault(False)
                    b.setStyleSheet(piezas.ESTILO_MAS_MENOS.replace("border-radius: 8px", "border-radius: 12px")
                                    .replace("font-size: 18px", "font-size: 22px"))
                qty_lbl = QLabel(str(qty))
                qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_lbl.setFixedWidth(32)
                qty_lbl.setStyleSheet(f"font-weight: 800; font-size: 18px; color: {piezas.TEXTO};")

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
                qty_widget = QWidget()
                qty_hl = QHBoxLayout(qty_widget)
                qty_hl.setContentsMargins(0, 0, 0, 0)
                qty_hl.setSpacing(4)
                qty_hl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_hl.addWidget(minus_btn)
                qty_hl.addWidget(qty_lbl)
                qty_hl.addWidget(plus_btn)
                table.setCellWidget(row, 1, qty_widget)

                # Precio c/u y subtotal (rebajado: rojo con el de antes tachado)
                table.setCellWidget(row, 2, _celda(
                    _rich(piezas.html_unitario(item, oferta)), Qt.AlignmentFlag.AlignRight))
                subtotal = _rich(piezas.html_precio(item, oferta, apilado=True))
                subtotal.setStyleSheet("font-size: 16px;")
                table.setCellWidget(row, 3, _celda(subtotal, Qt.AlignmentFlag.AlignRight))

                # Quitar la línea
                remove_btn = QPushButton("")
                remove_btn.setFixedSize(52, 46)
                remove_btn.setAutoDefault(False)
                remove_btn.setStyleSheet(piezas.ESTILO_BOTE.replace("border-radius: 8px", "border-radius: 12px"))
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
                celda_bote = _celda(remove_btn, Qt.AlignmentFlag.AlignCenter)
                celda_bote.layout().setContentsMargins(0, 0, 0, 0)
                table.setCellWidget(row, 4, celda_bote)
                table.setRowHeight(row, _ALTO_FILA)

            resumen = piezas.resumir(self.quote_cart)
            conteo.setText(resumen.texto_conteo)
            total_label.setText(resumen.texto_total)
            ahorro_label.setText(resumen.texto_ahorro)
            ahorro_label.setVisible(bool(resumen.texto_ahorro))
            hay = bool(self.quote_cart)
            table.setVisible(hay)
            vacio.setVisible(not hay)
            for b in (print_btn, whatsapp_btn, clear_btn):
                b.setEnabled(hay)

        # --- Acciones (las mismas de antes) ---
        _post_action = None

        def _close_and_run(action):
            nonlocal _post_action
            _post_action = action
            dlg.accept()

        print_btn = QPushButton("🖨  Imprimir")
        print_btn.setObjectName("piezasPrimario")
        print_btn.clicked.connect(lambda: _close_and_run(self._handle_print_cart))

        whatsapp_btn = QPushButton("WhatsApp")
        whatsapp_btn.setObjectName("piezasSuave")
        whatsapp_btn.clicked.connect(lambda: _close_and_run(self._handle_open_quote_whatsapp))

        clear_btn = QPushButton("Limpiar todo")
        clear_btn.setObjectName("piezasPeligro")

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
        close_btn.setObjectName("piezasSuave")
        close_btn.clicked.connect(dlg.accept)
        for b in (print_btn, whatsapp_btn, clear_btn, close_btn):
            b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor)

        _refresh_table()

        total_box = QVBoxLayout()
        total_box.setSpacing(2)
        total_box.addWidget(total_etiqueta, 0, Qt.AlignmentFlag.AlignRight)
        total_box.addWidget(total_label, 0, Qt.AlignmentFlag.AlignRight)
        total_box.addWidget(ahorro_label, 0, Qt.AlignmentFlag.AlignRight)
        resumen_row = QHBoxLayout()
        resumen_row.addWidget(clear_btn, 0, Qt.AlignmentFlag.AlignBottom)
        resumen_row.addStretch(1)
        resumen_row.addLayout(total_box)

        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(10)
        actions_layout.addWidget(close_btn, 1)
        actions_layout.addStretch(1)
        actions_layout.addWidget(whatsapp_btn, 1)
        actions_layout.addWidget(print_btn, 2)

        dlg_layout.addLayout(header)
        dlg_layout.addWidget(tarjeta, 1)
        dlg_layout.addLayout(resumen_row)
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
