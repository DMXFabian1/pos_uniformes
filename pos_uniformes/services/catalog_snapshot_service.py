"""Carga el snapshot base del listado de Catalogo."""

from __future__ import annotations

from pos_uniformes.services.search_filter_service import (
    CATALOG_SEARCH_ALIAS_MAP,
    CATALOG_SEARCH_GENERAL_FIELDS,
    attach_row_search_cache,
)
from pos_uniformes.utils.product_name import sanitize_product_display_name


def load_catalog_snapshot_rows(session) -> list[dict[str, object]]:
    return build_catalog_snapshot_rows(_execute_catalog_snapshot_query(session))


def _execute_catalog_snapshot_query(session) -> list[tuple[object, ...]]:
    from sqlalchemy import func, select

    from pos_uniformes.database.models import (
        Apartado,
        ApartadoDetalle,
        Categoria,
        Escuela,
        EstadoApartado,
        ImportacionCatalogoFila,
        Marca,
        NivelEducativo,
        Producto,
    ProductoFoto,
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

    return list(
        session.execute(
            select(
                Variante.id,
                Producto.id,
                Categoria.id,
                Marca.id,
                Escuela.id,
                Variante.sku,
                Categoria.nombre,
                Marca.nombre,
                Escuela.nombre,
                NivelEducativo.nombre,
                Producto.genero,
                TipoPrenda.nombre,
                TipoPieza.nombre,
                Producto.nombre,
                Producto.nombre_base,
                Producto.descripcion,
                Variante.nombre_legacy,
                Variante.origen_legacy,
                Variante.talla,
                Variante.color,
                Variante.precio_venta,
                Variante.costo_referencia,
                Variante.stock_actual,
                func.coalesce(layaway_reserved_subquery.c.apartado_cantidad, 0),
                Producto.activo,
                Variante.activo,
                func.coalesce(ImportacionCatalogoFila.producto_fallback, False),
                Variante.stock_minimo,
                Producto.por_identificar,
                ProductoFoto.hash,
            )
            .join(Variante.producto)
            .join(Producto.categoria)
            .join(Producto.marca)
            .outerjoin(Producto.escuela)
            .outerjoin(Producto.nivel_educativo)
            .outerjoin(Producto.tipo_prenda)
            .outerjoin(Producto.tipo_pieza)
            .outerjoin(ImportacionCatalogoFila, ImportacionCatalogoFila.variante_id == Variante.id)
            .outerjoin(ProductoFoto, ProductoFoto.producto_id == Producto.id)
            .outerjoin(layaway_reserved_subquery, layaway_reserved_subquery.c.variante_id == Variante.id)
            .order_by(
                Categoria.nombre.asc(),
                Escuela.nombre.asc().nullslast(),
                Marca.nombre.asc(),
                Producto.nombre.asc(),
                Variante.sku.asc(),
            )
        ).all()
    )


def build_catalog_snapshot_rows(rows: list[tuple[object, ...]]) -> list[dict[str, object]]:
    return [
        attach_row_search_cache(
            {
                "variante_id": normalized_row["variante_id"],
                "producto_id": normalized_row["producto_id"],
                "categoria_id": normalized_row["categoria_id"],
                "marca_id": normalized_row["marca_id"],
                "escuela_id": normalized_row["escuela_id"],
                "sku": normalized_row["sku"],
                "categoria_nombre": normalized_row["categoria_nombre"],
                "marca_nombre": normalized_row["marca_nombre"],
                "escuela_nombre": normalized_row["escuela_nombre"] or "General",
                "nivel_educativo_nombre": normalized_row["nivel_educativo_nombre"] or "Sin nivel",
                "producto_genero": normalized_row["producto_genero"] or "",
                "tipo_prenda_nombre": normalized_row["tipo_prenda_nombre"] or "-",
                "tipo_pieza_nombre": normalized_row["tipo_pieza_nombre"] or "-",
                "producto_nombre": sanitize_product_display_name(normalized_row["producto_nombre"]),
                "producto_nombre_base": normalized_row["producto_nombre_base"],
                "producto_descripcion": normalized_row["producto_descripcion"],
                "nombre_legacy": normalized_row["nombre_legacy"],
                "origen_legacy": bool(normalized_row["origen_legacy"]),
                "talla": normalized_row["talla"],
                "color": normalized_row["color"],
                "precio_venta": normalized_row["precio_venta"],
                "costo_referencia": normalized_row["costo_referencia"],
                "stock_actual": normalized_row["stock_actual"],
                "apartado_cantidad": normalized_row["apartado_cantidad"],
                "producto_activo": normalized_row["producto_activo"],
                "variante_activo": normalized_row["variante_activo"],
                "producto_estado": "ACTIVO" if normalized_row["producto_activo"] else "INACTIVO",
                "variante_estado": "ACTIVA" if normalized_row["variante_activo"] else "INACTIVA",
                "origen_etiqueta": "LEGACY" if normalized_row["origen_legacy"] else "NUEVO",
                "fallback_importacion": bool(normalized_row["fallback_importacion"]),
                "fallback_text": "fallback" if bool(normalized_row["fallback_importacion"]) else "",
                "stock_minimo": normalized_row.get("stock_minimo"),
                "por_identificar": bool(normalized_row.get("por_identificar", False)),
                "foto_hash": str(normalized_row.get("foto_hash") or ""),
            },
            alias_map=CATALOG_SEARCH_ALIAS_MAP,
            general_fields=CATALOG_SEARCH_GENERAL_FIELDS,
        )
        for normalized_row in (_normalize_catalog_snapshot_row(row) for row in rows)
    ]


def _normalize_catalog_snapshot_row(row: tuple[object, ...]) -> dict[str, object]:
    if len(row) == 30:
        # Desde el 2026-10-20: la última es el hash de la foto del modelo (o None).
        base = _normalize_catalog_snapshot_row(tuple(row[:29]))
        base["foto_hash"] = str(row[29]) if row[29] else ""
        return base
    if len(row) == 29:
        # Desde el 2026-10-20: la última es `producto.por_identificar`.
        base = _normalize_catalog_snapshot_row(tuple(row[:28]))
        base["por_identificar"] = bool(row[28])
        return base
    if len(row) == 28:
        return {
            "variante_id": row[0],
            "producto_id": row[1],
            "categoria_id": row[2],
            "marca_id": row[3],
            "escuela_id": row[4],
            "sku": row[5],
            "categoria_nombre": row[6],
            "marca_nombre": row[7],
            "escuela_nombre": row[8],
            "nivel_educativo_nombre": row[9],
            "producto_genero": row[10],
            "tipo_prenda_nombre": row[11],
            "tipo_pieza_nombre": row[12],
            "producto_nombre": row[13],
            "producto_nombre_base": row[14],
            "producto_descripcion": row[15],
            "nombre_legacy": row[16],
            "origen_legacy": row[17],
            "talla": row[18],
            "color": row[19],
            "precio_venta": row[20],
            "costo_referencia": row[21],
            "stock_actual": row[22],
            "apartado_cantidad": row[23],
            "producto_activo": row[24],
            "variante_activo": row[25],
            "fallback_importacion": row[26],
            "stock_minimo": int(row[27]) if row[27] is not None else None,
        }
    if len(row) == 27:
        return {
            "variante_id": row[0],
            "producto_id": row[1],
            "categoria_id": row[2],
            "marca_id": row[3],
            "escuela_id": row[4],
            "sku": row[5],
            "categoria_nombre": row[6],
            "marca_nombre": row[7],
            "escuela_nombre": row[8],
            "nivel_educativo_nombre": row[9],
            "producto_genero": row[10],
            "tipo_prenda_nombre": row[11],
            "tipo_pieza_nombre": row[12],
            "producto_nombre": row[13],
            "producto_nombre_base": row[14],
            "producto_descripcion": row[15],
            "nombre_legacy": row[16],
            "origen_legacy": row[17],
            "talla": row[18],
            "color": row[19],
            "precio_venta": row[20],
            "costo_referencia": row[21],
            "stock_actual": row[22],
            "apartado_cantidad": row[23],
            "producto_activo": row[24],
            "variante_activo": row[25],
            "fallback_importacion": row[26],
            "stock_minimo": None,
        }
    if len(row) == 25:
        return {
            "variante_id": row[0],
            "producto_id": row[1],
            "categoria_id": row[2],
            "marca_id": row[3],
            "escuela_id": row[4],
            "sku": row[5],
            "categoria_nombre": row[6],
            "marca_nombre": row[7],
            "escuela_nombre": row[8],
            "nivel_educativo_nombre": None,
            "producto_genero": None,
            "tipo_prenda_nombre": row[9],
            "tipo_pieza_nombre": row[10],
            "producto_nombre": row[11],
            "producto_nombre_base": row[12],
            "producto_descripcion": row[13],
            "nombre_legacy": row[14],
            "origen_legacy": row[15],
            "talla": row[16],
            "color": row[17],
            "precio_venta": row[18],
            "costo_referencia": row[19],
            "stock_actual": row[20],
            "apartado_cantidad": row[21],
            "producto_activo": row[22],
            "variante_activo": row[23],
            "fallback_importacion": row[24],
            "stock_minimo": None,
        }
    raise ValueError(f"Formato de snapshot de catalogo no soportado: {len(row)} columnas")
