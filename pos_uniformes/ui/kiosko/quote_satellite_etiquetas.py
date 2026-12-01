"""Las etiquetas del kiosko: ofrecer e imprimir las de las piezas agregadas,
la de la presentación elegida (flujo guiado, catálogo o un SKU) y el diálogo
de etiqueta, y mandarlas a la impresora (o al satélite que imprime).

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(mejora 3 de legibilidad: terminar de partir la ventana).
`QuoteSatelliteWindow` hereda de `EtiquetasDelKioskoMixin`, así que se llaman
igual que antes (`self._print_label_for_sku(...)`, etc.). Las pruebas que
parchean `get_session` para estos métodos deben parchear este módulo.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QDialog, QMessageBox

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.inventario.inventory_label_service import (
    InventoryLabelContext,
    load_inventory_label_context,
    precio_por_defecto_de_fila,
    render_inventory_label,
    render_inventory_label_from_cache_row,
)
from pos_uniformes.ui.dialogs.inventory_label_dialog import build_inventory_label_dialog

# Mismo nombre que la ventana: estos métodos salieron de ahí (2026-11-30).
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


class EtiquetasDelKioskoMixin:
    """Métodos de `QuoteSatelliteWindow` que viven aquí (ver el docstring del módulo)."""

    def _offer_label_print_for_added_skus(self, skus: list[str]) -> None:
        """Confirmación con checkboxes (como caja) e impresión de etiquetas."""
        from pos_uniformes.ui.dialogs.label_print_confirmation_dialog import (
            build_label_entries,
            open_label_print_confirmation,
        )

        entries = build_label_entries(skus, self._find_row_by_sku)
        selected, mode = open_label_print_confirmation(self, entries)
        if selected:
            self._print_labels_for_skus(selected, mode)

    def _fila_con_multicolor(self, row: dict) -> dict:
        """La fila del catálogo + si su producto tiene varios colores (para que
        la etiqueta diga cuál: «Short Deportivo Rojo»)."""
        from pos_uniformes.services.nombre_con_color_service import multicolor_en_filas

        return {
            **row,
            "producto_multicolor": multicolor_en_filas(
                getattr(self, "catalog_snapshot_rows", None) or [], row.get("producto_id")
            ),
        }

    def _print_labels_for_skus(self, skus: list[str], mode: str = "standard") -> None:
        from pos_uniformes.services.inventario.inventory_label_service import (
            render_inventory_label_from_cache_row,
        )

        failed: list[str] = []
        for sku in skus:
            row = self._find_row_by_sku(sku)
            if row is None:
                failed.append(sku)
                continue
            try:
                result = render_inventory_label_from_cache_row(
                    self._fila_con_multicolor(row), mode=mode, requested_copies=1
                )
                # El tipo elegido decide la impresora: Normal/Split → rollo
                # continuo; Label (dk1221) → troquelada. paper_mode = mode.
                if not self._print_satellite_label(
                    result.image_path, title=f"Etiqueta {sku}", copies=1,
                    paper_mode=mode,
                ):
                    failed.append(sku)
            except Exception:  # noqa: BLE001 — una etiqueta fallida no aborta el resto
                logger.exception("Error imprimiendo etiqueta de %s", sku)
                failed.append(sku)
        if failed:
            QMessageBox.warning(
                self,
                "Etiquetas",
                "No se pudieron imprimir: " + ", ".join(failed),
            )

    def _print_satellite_label(
        self,
        image_path: "Path",
        *,
        title: str,
        copies: int,
        parent: "QDialog | None" = None,
        paper_mode: str = "die_cut",
    ) -> bool:
        from pos_uniformes.ui.helpers.label_routing_helper import maybe_route_label_to_satellite
        if maybe_route_label_to_satellite(
            image_path,
            sku=title.replace("Etiqueta ", "", 1),
            copies=copies,
            paper_mode=paper_mode,
            parent=parent or self,
        ):
            return True

        image = QImage(str(image_path))
        if image.isNull():
            raise ValueError(f"No se pudo abrir la imagen de etiqueta:\n{image_path}")
        if sys.platform.startswith("win"):
            from pos_uniformes.ui.helpers.inventory_label_windows_print_helper import (
                print_inventory_label_via_windows,
            )
            # Prioridad 1: config local de impresoras de etiquetas por modo
            # (menú admin). Normal/Split/Continua → una impresora, Label → otra.
            from pos_uniformes.services.negocio.label_printer_settings_cache_service import (
                load_label_printer_settings,
                resolve_label_printer_for_mode,
            )
            normal_printer, label_printer = load_label_printer_settings()
            preferred_printer = resolve_label_printer_for_mode(
                paper_mode, normal_printer=normal_printer, label_printer=label_printer
            )
            # Prioridad 2 (sin config local): impresora preferida de la BD.
            if not preferred_printer and not self.offline_mode:
                try:
                    with get_session() as session:
                        from pos_uniformes.services.negocio.business_print_settings_service import load_business_print_settings_snapshot
                        preferred_printer = load_business_print_settings_snapshot(session).preferred_printer
                except Exception:
                    preferred_printer = ""
            resolution = print_inventory_label_via_windows(
                image_path,
                sku=title.replace("Etiqueta ", "", 1),
                copies=copies,
                preferred_printer_name=preferred_printer,
                paper_mode=paper_mode,
            )
            if resolution.fallback_used:
                QMessageBox.information(
                    parent or self,
                    "Impresora ajustada",
                    (
                        f'Se envió la etiqueta a "{resolution.printer_name}" '
                        "porque la impresora preferida no estaba disponible en esta PC."
                    ),
                )
            return True
        # Fallback para macOS / Linux (entorno de desarrollo)
        from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
        from PyQt6.QtCore import QMarginsF, QSizeF
        from PyQt6.QtGui import QPageLayout, QPageSize
        from pos_uniformes.ui.helpers.inventory_label_print_helper import build_inventory_label_print_layout
        from pos_uniformes.ui.helpers.qt_image_scale_helper import normalize_printable_image
        image = normalize_printable_image(image)
        print_layout = build_inventory_label_print_layout(image.width(), image.height())
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setFullPage(True)
        printer.setResolution(300)
        printer.setPageOrientation(
            QPageLayout.Orientation.Landscape
            if print_layout.orientation == "landscape"
            else QPageLayout.Orientation.Portrait
        )
        printer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Millimeter)
        printer.setPageSize(
            QPageSize(
                QSizeF(print_layout.width_mm, print_layout.height_mm),
                QPageSize.Unit.Millimeter,
                "inventory-label",
            )
        )
        print_dialog = QPrintDialog(printer, parent or self)
        print_dialog.setWindowTitle(title)
        return print_dialog.exec() == QDialog.DialogCode.Accepted

    def _print_label_for_guided_selection(self) -> None:
        self._print_label_for_sku(self._gfs.sku)

    def _print_label_for_selected_catalog_row(self) -> None:
        self._print_label_for_sku(self._selected_catalog_sku())

    def _print_label_for_sku(self, sku: str) -> None:
        sku = (sku or "").strip()
        if not sku:
            return
        selected_row = self._find_row_by_sku(sku)
        if selected_row is None:
            return
        self._open_label_dialog_for_row(selected_row)

    def _open_label_dialog_for_row(self, selected_row: dict) -> None:
        if self.offline_mode:
            # Modo offline: renderizar desde cache, sin DB
            # Recopilar siblings del mismo producto para Anterior/Siguiente
            _product_name_off = str(selected_row.get("producto_nombre_base") or selected_row.get("producto_nombre") or "")
            _escuela_off = str(selected_row.get("escuela_nombre") or "")
            _nivel_off = str(selected_row.get("nivel_educativo_nombre") or "")
            offline_siblings = [
                r for r in self.catalog_snapshot_rows
                if str(r.get("producto_nombre_base") or r.get("producto_nombre") or "") == _product_name_off
                and str(r.get("escuela_nombre") or "") == _escuela_off
                and str(r.get("nivel_educativo_nombre") or "") == _nivel_off
            ] or [selected_row]
            _current_sku = str(selected_row["sku"])
            _off_index = next((i for i, r in enumerate(offline_siblings) if str(r["sku"]) == _current_sku), 0)

            def _make_offline_context(row: dict) -> "InventoryLabelContext":
                return InventoryLabelContext(
                    variant_id=0,
                    sku=str(row["sku"]),
                    product_name=str(row.get("producto_nombre_base") or row.get("producto_nombre") or ""),
                    talla=str(row.get("talla") or ""),
                    color=str(row.get("color") or ""),
                    precio_por_defecto=precio_por_defecto_de_fila(row),
                )

            offline_render_state: dict[str, object] = {"row": selected_row}

            def _render_label_offline(mode: str, requested_copies: int, show_price: bool | None = None) -> "object":
                return render_inventory_label_from_cache_row(
                    self._fila_con_multicolor(offline_render_state["row"]),
                    mode=mode, requested_copies=requested_copies, show_price=show_price,
                )

            def _load_context_offline(idx: int) -> "InventoryLabelContext":
                row = offline_siblings[idx] if 0 <= idx < len(offline_siblings) else selected_row
                offline_render_state["row"] = row
                return _make_offline_context(row)

            build_inventory_label_dialog(
                self,
                initial_context=_make_offline_context(selected_row),
                variant_ids=list(range(len(offline_siblings))),
                current_index=_off_index,
                load_context=_load_context_offline,
                render_label=_render_label_offline,
                print_label=lambda image_path, copies, sku_val, parent, mode: self._print_satellite_label(
                    image_path,
                    title=f"Etiqueta {sku_val}",
                    copies=copies,
                    parent=parent,
                    paper_mode=mode,
                ),
            )
            return

        # Modo online: cargar desde DB
        variant_id = int(selected_row["variante_id"])

        # Recopilar todas las variantes del mismo producto para habilitar Anterior/Siguiente
        product_name = str(selected_row.get("producto_nombre_base") or selected_row.get("producto_nombre") or "")
        escuela_nombre = str(selected_row.get("escuela_nombre") or "")
        nivel_nombre = str(selected_row.get("nivel_educativo_nombre") or "")
        sibling_rows = [
            r for r in self.catalog_snapshot_rows
            if str(r.get("producto_nombre_base") or r.get("producto_nombre") or "") == product_name
            and str(r.get("escuela_nombre") or "") == escuela_nombre
            and str(r.get("nivel_educativo_nombre") or "") == nivel_nombre
            and r.get("variante_id") is not None
        ]
        sibling_variant_ids = [int(r["variante_id"]) for r in sibling_rows]
        if variant_id not in sibling_variant_ids:
            sibling_variant_ids = [variant_id]
        current_index = sibling_variant_ids.index(variant_id)

        try:
            with get_session() as session:
                label_context = load_inventory_label_context(session, variant_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error al cargar etiqueta", str(exc))
            return

        render_state = {"variant_id": variant_id}

        def _render_label(mode: str, requested_copies: int, show_price: bool | None = None) -> "object":
            with get_session() as session:
                return render_inventory_label(
                    session,
                    render_state["variant_id"],
                    mode=mode,
                    requested_copies=requested_copies,
                    show_price=show_price,
                )

        def _load_context(vid: int) -> "InventoryLabelContext":
            with get_session() as session:
                ctx = load_inventory_label_context(session, vid)
            render_state["variant_id"] = ctx.variant_id
            return ctx

        build_inventory_label_dialog(
            self,
            initial_context=label_context,
            variant_ids=sibling_variant_ids,
            current_index=current_index,
            load_context=_load_context,
            render_label=_render_label,
            print_label=lambda image_path, copies, sku_val, parent, mode: self._print_satellite_label(
                image_path,
                title=f"Etiqueta {sku_val}",
                copies=copies,
                parent=parent,
                paper_mode=mode,
            ),
        )
