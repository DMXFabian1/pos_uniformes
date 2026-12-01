"""Helpers puros para snapshot y filas visibles del listado de Catalogo."""

from __future__ import annotations

# Las filas del snapshot se arman en services/catalogo/catalog_snapshot_service.py
# (desde 2026-11-30); aquí se re-exportan con el mismo nombre.
from pos_uniformes.services.catalogo.catalog_snapshot_service import (  # noqa: F401
    _normalize_catalog_snapshot_row,
    build_catalog_snapshot_rows,
)


def build_catalog_table_values(visible_rows: list[dict[str, object]]) -> tuple[tuple[object, ...], ...]:
    return tuple(
        (
            row["sku"],
            row["escuela_nombre"],
            row["tipo_prenda_nombre"],
            row["tipo_pieza_nombre"],
            row["marca_nombre"],
            row["producto_nombre_base"],
            row["talla"],
            row["color"],
            row["precio_venta"],
            row["stock_actual"],
            row["apartado_cantidad"],
            row["variante_estado"],
        )
        for row in visible_rows
    )
