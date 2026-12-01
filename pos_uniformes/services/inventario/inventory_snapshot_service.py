"""Carga el snapshot base del listado de Inventario."""

from __future__ import annotations

import logging
from decimal import Decimal

from pos_uniformes.services.search_filter_service import (
    INVENTORY_SEARCH_ALIAS_MAP,
    INVENTORY_SEARCH_GENERAL_FIELDS,
    attach_row_search_cache,
)

from pos_uniformes.services.inventario.inventario_precio_service import adjuntar_rebajas
from pos_uniformes.services.talla_orden_service import clave_talla
from pos_uniformes.utils.product_name import sanitize_product_display_name


logger = logging.getLogger(__name__)


def load_inventory_snapshot_rows(session) -> list[dict[str, object]]:
    rows = [
        _build_inventory_snapshot_row(raw_row)
        for raw_row in _execute_inventory_snapshot_query(session)
    ]
    # Ofertas y liquidaciones vigentes: UNA consulta para todo el listado.
    adjuntar_rebajas(rows, _rebajas_vigentes(session))
    return ordenar_filas_inventario(rows)


def _rebajas_vigentes(session) -> dict:
    """Si la base local no tiene la tabla de rebajas, el listado sale igual."""
    from pos_uniformes.services.rebaja_service import vigentes_por_sku

    try:
        with session.begin_nested():
            return vigentes_por_sku(session)
    except Exception:  # noqa: BLE001
        logger.warning("Inventario: no se pudieron leer las ofertas vigentes", exc_info=True)
        return {}


def clave_orden_inventario(row: dict[str, object]) -> tuple[object, ...]:
    """Agrupa por producto (y color) y ordena las tallas como talla, no como SKU.

    Usa el mismo orden de tallas que los filtros y Bodega
    (`talla_orden_service.clave_talla`): números y rangos ascendentes,
    luego XCH, CH…EXG, XS…XXL, UNI/UNITALLA y al final lo raro.
    """
    return (
        str(row.get("producto_nombre") or "").casefold(),
        int(row.get("producto_id") or 0),
        str(row.get("color") or "").casefold(),
        clave_talla(row.get("talla")),
        str(row.get("sku") or ""),
    )


def ordenar_filas_inventario(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    return sorted(rows, key=clave_orden_inventario)


def _build_inventory_snapshot_row(row: tuple[object, ...]) -> dict[str, object]:
    return attach_row_search_cache(
        {
            "variante_id": row[0],
            "sku": row[1],
            "categoria_nombre": row[2],
            "marca_nombre": row[3],
            "producto_nombre": sanitize_product_display_name(row[4]),
            "producto_nombre_base": row[5],
            "escuela_nombre": row[6] or "General",
            "tipo_prenda_nombre": row[7] or "-",
            "tipo_pieza_nombre": row[8] or "-",
            "nombre_legacy": row[9],
            "origen_legacy": bool(row[10]),
            "talla": row[11],
            "color": row[12],
            "precio_venta": Decimal(row[13]).quantize(Decimal("0.01")),
            "costo_referencia": Decimal(row[14]).quantize(Decimal("0.01")) if row[14] is not None else None,
            "stock_actual": int(row[15]),
            "stock_bodega": int(row[16]),
            "stock_piso": int(row[17]),
            "apartado_cantidad": int(row[18]),
            "variante_activa": bool(row[19]),
            "fallback_importacion": bool(row[20]),
            "ultimo_conteo_at": row[21],
            "stock_minimo": int(row[22]) if row[22] is not None else None,
            "producto_id": int(row[23]) if len(row) > 23 and row[23] is not None else None,
            # Tiene receta en conjunto_componente (Pants 3pz / Chamarra armados
            # de piezas): mismo criterio que conjunto_service.filtro_sin_conjuntos.
            "es_conjunto": bool(row[24]) if len(row) > 24 else False,
            "origen_etiqueta": "LEGACY" if row[10] else "NUEVO",
            "variante_estado": "ACTIVA" if row[19] else "INACTIVA",
            "fallback_text": "fallback" if bool(row[20]) else "",
        },
        alias_map=INVENTORY_SEARCH_ALIAS_MAP,
        general_fields=INVENTORY_SEARCH_GENERAL_FIELDS,
    )


def _execute_inventory_snapshot_query(session) -> list[tuple[object, ...]]:
    from sqlalchemy import exists, func, literal, select, and_

    from pos_uniformes.database.models import (
        Apartado,
        ApartadoDetalle,
        BodegaCaja,
        BodegaContenido,
        BodegaUbicacion,
        Categoria,
        ConjuntoComponente,
        Escuela,
        EstadoApartado,
        ImportacionCatalogoFila,
        Marca,
        Producto,
        TipoPieza,
        TipoPrenda,
        Variante,
    )

    layaway_reserved_subquery = (
        select(
            ApartadoDetalle.variante_id.label("variante_id"),
            func.coalesce(func.sum(ApartadoDetalle.cantidad), 0).label("apartado_cantidad"),
        )
        .join(ApartadoDetalle.apartado)
        .where(Apartado.estado.in_([EstadoApartado.ACTIVO, EstadoApartado.LIQUIDADO]))
        .group_by(ApartadoDetalle.variante_id)
        .subquery()
    )

    stock_bodega_subq = (
        select(func.coalesce(func.sum(BodegaContenido.cantidad), 0))
        .join(BodegaCaja, BodegaContenido.caja_id == BodegaCaja.id)
        .join(BodegaUbicacion, BodegaCaja.ubicacion_id == BodegaUbicacion.id)
        .where(
            BodegaContenido.variante_id == Variante.id,
            func.upper(BodegaUbicacion.rack) != literal("PISO"),
        )
        .correlate(Variante)
        .scalar_subquery()
    )

    stock_piso_subq = (
        select(func.coalesce(func.sum(BodegaContenido.cantidad), 0))
        .join(BodegaCaja, BodegaContenido.caja_id == BodegaCaja.id)
        .join(BodegaUbicacion, BodegaCaja.ubicacion_id == BodegaUbicacion.id)
        .where(
            BodegaContenido.variante_id == Variante.id,
            func.upper(BodegaUbicacion.rack) == literal("PISO"),
        )
        .correlate(Variante)
        .scalar_subquery()
    )

    statement = (
        select(
            Variante.id,
            Variante.sku,
            Categoria.nombre,
            Marca.nombre,
            Producto.nombre,
            Producto.nombre_base,
            Escuela.nombre,
            TipoPrenda.nombre,
            TipoPieza.nombre,
            Variante.nombre_legacy,
            Variante.origen_legacy,
            Variante.talla,
            Variante.color,
            Variante.precio_venta,
            Variante.costo_referencia,
            Variante.stock_actual,
            stock_bodega_subq.label("stock_bodega"),
            stock_piso_subq.label("stock_piso"),
            func.coalesce(layaway_reserved_subquery.c.apartado_cantidad, 0),
            Variante.activo,
            func.coalesce(ImportacionCatalogoFila.producto_fallback, False),
            Variante.ultimo_conteo_at,
            Variante.stock_minimo,
            Producto.id,
            exists().where(ConjuntoComponente.conjunto_id == Producto.id).label("es_conjunto"),
        )
        .join(Variante.producto)
        .join(Producto.categoria)
        .join(Producto.marca)
        .outerjoin(Producto.escuela)
        .outerjoin(Producto.tipo_prenda)
        .outerjoin(Producto.tipo_pieza)
        .outerjoin(ImportacionCatalogoFila, ImportacionCatalogoFila.variante_id == Variante.id)
        .outerjoin(layaway_reserved_subquery, layaway_reserved_subquery.c.variante_id == Variante.id)
    )
    return list(session.execute(statement.order_by(Producto.nombre.asc(), Variante.sku.asc())).all())
