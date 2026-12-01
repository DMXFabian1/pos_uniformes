"""Reconoce el pants deportivo de 2 piezas y la playera deportiva de la misma escuela.

Lógica pura (sin Qt): la usan la caja, el kiosko y el recibo de apartado.
Vivía en `ui/helpers/sale_sports_uniform_helper.py` hasta 2026-11-30, que la
sigue exponiendo con los mismos nombres.
"""

from __future__ import annotations

from pos_uniformes.utils.text_normalization import normalize_text_unicode as _normalize_text

_TWO_PIECE_PATTERNS = ("2pz", "2 pz", "2 piezas", "dos piezas", "conjunto 2", "set 2")
# "deportiva" cubre nombres en femenino ("Playera Deportiva") que el patrón
# masculino no detectaba.
_SPORT_PATTERNS = ("deportivo", "deportiva", "deporte")
_PLAYERA_PATTERNS = ("playera", "camiseta", "jersey", "camisa deportiva")


def is_deportivo_two_piece_variant(variante) -> bool:
    searchable = _variant_searchable_text(variante)
    return _contains_any(searchable, _SPORT_PATTERNS) and _contains_any(searchable, _TWO_PIECE_PATTERNS)


def is_deportivo_playera_variant(variante) -> bool:
    searchable = _variant_searchable_text(variante)
    return _contains_any(searchable, _SPORT_PATTERNS) and _contains_any(searchable, _PLAYERA_PATTERNS)


def belongs_to_same_school(first_variant, second_variant) -> bool:
    first_product = getattr(first_variant, "producto", None)
    second_product = getattr(second_variant, "producto", None)
    first_school_id = getattr(first_product, "escuela_id", None)
    second_school_id = getattr(second_product, "escuela_id", None)
    if first_school_id is not None and second_school_id is not None:
        return first_school_id == second_school_id

    first_school_name = _normalize_text(getattr(getattr(first_product, "escuela", None), "nombre", ""))
    second_school_name = _normalize_text(getattr(getattr(second_product, "escuela", None), "nombre", ""))
    if first_school_name or second_school_name:
        return first_school_name == second_school_name
    return True


def _variant_searchable_text(variante) -> str:
    product = getattr(variante, "producto", None)
    return " ".join(
        [
            _normalize_text(getattr(variante, "sku", "")),
            _normalize_text(getattr(variante, "talla", "")),
            _normalize_text(getattr(variante, "color", "")),
            _normalize_text(getattr(product, "nombre", "")),
            _normalize_text(getattr(product, "nombre_base", "")),
            _normalize_text(getattr(product, "descripcion", "")),
            _normalize_text(getattr(getattr(product, "tipo_prenda", None), "nombre", "")),
            _normalize_text(getattr(getattr(product, "tipo_pieza", None), "nombre", "")),
        ]
    )


def _contains_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(pattern in text for pattern in patterns)
