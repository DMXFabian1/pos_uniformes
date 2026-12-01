"""Promo 3pz (pants 2pz + playera) en Venta Rápida del satélite.

Reutiliza el flujo de caja (sale_sports_uniform_helper) sin tocarlo: las
filas del cache del satélite se envuelven en adaptadores que imitan la forma
variante.producto.tipo_prenda.nombre que esperan los detectores/diálogos.
Funciona igual online y offline porque el satélite siempre tiene
catalog_snapshot_rows cargado.
"""

from __future__ import annotations

from decimal import Decimal

from pos_uniformes.services.deportivo.sports_uniform_pricing_service import PROMO_NAME_SUFFIX, THREE_PIECE_PLAYERA_PRICE
from pos_uniformes.ui.helpers.sale_sports_uniform_helper import (
    belongs_to_same_school,
    is_deportivo_playera_variant,
)

_PROMO_NAME_SUFFIX = PROMO_NAME_SUFFIX

# Piezas que son deportivas POR DEFINICIÓN aunque el nombre no diga
# "deportivo" (ej. "Pants 2pz Punto Verde"). El cache no trae tipo_uniforme,
# así que la pieza es la señal. OJO: "Playera" NO va aquí — la pieza Playera
# mezcla las del conjunto deportivo con Tortuga/Chazarilla/Polos, y solo las
# del conjunto (con "Deportiva/o" en nombre o tipo de prenda) entran a la
# promo 3pz. Regla confirmada con datos reales: 48 deportivas la traen,
# las 15 excluidas (Básico/Oficial) no.
_DEPORTIVO_PIEZAS = ("pants 2pz", "pants 3pz", "pants suelto", "chamarra")


class _SchoolAdapter:
    def __init__(self, nombre: str) -> None:
        self.nombre = nombre


class _NamedAdapter:
    def __init__(self, nombre: str) -> None:
        self.nombre = nombre


class _ProductAdapter:
    def __init__(self, row: dict[str, object]) -> None:
        self.nombre = str(row.get("producto_nombre") or row.get("producto_nombre_base") or "")
        self.nombre_base = str(row.get("producto_nombre_base") or "")
        self.descripcion = str(row.get("producto_descripcion") or "")
        self.escuela_id = row.get("escuela_id")  # puede no existir → fallback por nombre
        self.escuela = _SchoolAdapter(str(row.get("escuela_nombre") or ""))
        self.tipo_prenda = _NamedAdapter(str(row.get("tipo_prenda_nombre") or ""))
        pieza = str(row.get("tipo_pieza_nombre") or "")
        self.tipo_pieza = _NamedAdapter(pieza)
        # Reinyectar la señal de taxonomía deportiva que el cache no trae:
        # sin esto, "Pants 2pz Punto Verde" o "Playera Tortuga" no disparan
        # la promo porque su nombre no contiene "deportivo".
        if pieza.strip().lower() in _DEPORTIVO_PIEZAS:
            self.descripcion = f"{self.descripcion} deportivo".strip()


class CacheRowVariantAdapter:
    """Duck-type de Variante sobre una fila del cache del satélite."""

    def __init__(self, row: dict[str, object]) -> None:
        self.row = row
        self.sku = str(row.get("sku") or "").strip().upper()
        self.talla = str(row.get("talla") or "")
        self.color = str(row.get("color") or "")
        self.precio_venta = Decimal(str(row.get("precio_venta") or "0")).quantize(Decimal("0.01"))
        self.producto = _ProductAdapter(row)


def adapt_cache_row(row: dict[str, object] | None) -> CacheRowVariantAdapter | None:
    if row is None:
        return None
    return CacheRowVariantAdapter(row)


def load_playera_candidates_from_rows(
    rows: list[dict[str, object]],
    base_adapter: CacheRowVariantAdapter,
) -> list[CacheRowVariantAdapter]:
    """Playeras deportivas activas de la misma escuela que el pants base."""
    candidates: list[CacheRowVariantAdapter] = []
    for row in rows:
        if not row.get("producto_activo", True) or not row.get("variante_activo", True):
            continue
        adapter = CacheRowVariantAdapter(row)
        if not adapter.sku or adapter.sku == base_adapter.sku:
            continue
        if is_deportivo_playera_variant(adapter) and belongs_to_same_school(base_adapter, adapter):
            candidates.append(adapter)
    return candidates


def build_promo_playera_item(
    playera: CacheRowVariantAdapter,
    *,
    base_sku: str,
) -> dict[str, object]:
    """Línea de carrito de Venta Rápida para la playera en promo 3pz."""
    base_name = playera.producto.nombre_base or playera.producto.nombre or playera.sku
    return {
        "sku": playera.sku,
        "nombre": f"{base_name}{_PROMO_NAME_SUFFIX}",
        "talla": playera.talla,
        "color": playera.color,
        "precio": THREE_PIECE_PLAYERA_PRICE,
        "cantidad": 1,
        "precio_base": playera.precio_venta,
        "sports_uniform_role": "playera",
        "sports_uniform_base_sku": str(base_sku or "").strip().upper(),
    }


def mark_promo_base_item(item: dict[str, object], *, playera_sku: str) -> None:
    item["sports_uniform_role"] = "base"
    item["sports_uniform_playera_sku"] = str(playera_sku or "").strip().upper()


def _base_de_la_playera(item: dict[str, object]) -> str:
    return str(item.get("sports_uniform_base_sku") or "").strip().upper()


def find_promo_playera_row(
    items: list[dict[str, object]],
    *,
    playera_sku: str,
    base_sku: str,
) -> dict[str, object] | None:
    """El renglón de la playera en promo de ESE pants base (o None).

    Un renglón por pants base (2026-11-12, E7 «Sí, que no aplique»): si dos
    pants distintos comparten playera, cada uno lleva la suya. Así, si uno
    queda en Oferta o Liquidación, solo su playera regresa a precio normal."""
    playera_sku = str(playera_sku or "").strip().upper()
    base_sku = str(base_sku or "").strip().upper()
    return next(
        (
            it
            for it in items
            if str(it.get("sku") or "").strip().upper() == playera_sku
            and str(it.get("sports_uniform_role") or "") == "playera"
            and _base_de_la_playera(it) in ("", base_sku)
        ),
        None,
    )


def restore_promo_playera_after_base_removed(
    items: list[dict[str, object]],
    removed_item: dict[str, object],
) -> str:
    """Si se quitó el pants base, la playera regresa a su precio original.

    Espejo de restore_sports_uniform_playera_price_if_needed de caja, con las
    llaves del carrito de Venta Rápida (precio/nombre).
    """
    if str(removed_item.get("sports_uniform_role") or "") != "base":
        return ""
    playera_sku = str(removed_item.get("sports_uniform_playera_sku") or "").strip().upper()
    if not playera_sku:
        return ""

    restored = False
    for item in items:
        if str(item.get("sku") or "").strip().upper() != playera_sku:
            continue
        if str(item.get("sports_uniform_role") or "") != "playera":
            continue
        # Solo la playera de ESE pants (la de otro pants sigue en promo).
        if _base_de_la_playera(item) not in ("", str(removed_item.get("sku") or "").strip().upper()):
            continue
        if "precio_base" not in item:
            continue
        item["precio"] = item["precio_base"]
        name = str(item.get("nombre") or "")
        if name.endswith(_PROMO_NAME_SUFFIX):
            item["nombre"] = name[: -len(_PROMO_NAME_SUFFIX)]
        item.pop("precio_base", None)
        item.pop("sports_uniform_role", None)
        item.pop("sports_uniform_base_sku", None)
        restored = True

    if not restored:
        return ""
    return "Se quito el pants 2pz; la playera regreso a su precio original."
