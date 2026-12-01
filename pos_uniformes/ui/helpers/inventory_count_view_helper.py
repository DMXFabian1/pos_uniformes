"""Helpers visibles para el lote de conteo fisico."""

from __future__ import annotations

from dataclasses import dataclass

from pos_uniformes.services.inventario.inventory_count_service import InventoryCountRow, build_inventory_count_summary


@dataclass(frozen=True)
class InventoryCountTableRowView:
    values: tuple[object, ...]
    variante_id: int


@dataclass(frozen=True)
class InventoryCountBatchView:
    rows: tuple[InventoryCountTableRowView, ...]
    summary_label: str
    status_label: str
    confirmation_lines: tuple[str, ...]


def build_inventory_count_batch_view(rows: list[InventoryCountRow]) -> InventoryCountBatchView:
    summary = build_inventory_count_summary(rows)
    table_rows = tuple(
        InventoryCountTableRowView(
            values=(
                row.sku,
                row.producto_nombre,
                row.stock_sistema,
                row.stock_contado,
                _format_delta_label(row.delta),
            ),
            variante_id=int(row.variante_id),
        )
        for row in rows
    )

    if not rows:
        return InventoryCountBatchView(
            rows=(),
            summary_label="Lote vacio.",
            status_label="Escanea sin detenerte. La tabla ira guardando solo los SKU que captures.",
            confirmation_lines=(),
        )

    summary_label = (
        f"Lecturas: {summary.counted_pieces} | "
        f"SKU distintos: {len(rows)} | "
        f"Sistema base: {summary.system_pieces} | "
        f"Filas con diferencia: {summary.changed_rows} | "
        f"Suben: {summary.increases} | "
        f"Bajan: {summary.decreases}"
    )
    if summary.zero_rows:
        summary_label += f" | Sin cambio: {summary.zero_rows}"

    confirmation_lines = (
        f"Filas capturadas: {len(rows)}",
        f"Filas con diferencia: {summary.changed_rows}",
        f"Suben: {summary.increases}",
        f"Bajan: {summary.decreases}",
    )
    if summary.zero_rows:
        confirmation_lines += (f"Sin cambio: {summary.zero_rows}",)

    return InventoryCountBatchView(
        rows=table_rows,
        summary_label=summary_label,
        status_label="Piscina de datos lista. Sigue escaneando o revisa al final; solo se guardaran filas con diferencia.",
        confirmation_lines=confirmation_lines,
    )


def build_inventory_count_confirm_text(
    batch_view: InventoryCountBatchView,
    *,
    mode_label: str,
    reference: str,
) -> str:
    return "\n".join(
        (
            f"Modo: {mode_label}",
            f"Referencia: {reference}",
            *batch_view.confirmation_lines,
            "",
            "Solo se aplicaran filas con diferencia. ¿Deseas continuar?",
        )
    )


def _format_delta_label(delta: int) -> str:
    if delta > 0:
        return f"+{delta}"
    return str(delta)
