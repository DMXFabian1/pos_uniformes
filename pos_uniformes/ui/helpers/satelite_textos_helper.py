"""Textos del kiosko: tickets de presupuesto y venta, mensaje de WhatsApp y
etiquetas del flujo guiado.

Código puro (sin Qt) sacado tal cual de `ui/kiosko/quote_satellite_window.py` el
2026-11-30 (fase 4 del plan de arquitectura). La ventana los sigue importando
con los mismos nombres.
"""

from __future__ import annotations

import logging

import textwrap
import unicodedata
from decimal import Decimal

from pos_uniformes.services.kiosko.quote_detail_service import QuoteDetailSnapshot

logger = logging.getLogger(__name__)


def _encabezado_del_negocio() -> list[str]:
    """Las primeras líneas del ticket, iguales a las del POS y el kiosko."""
    from pos_uniformes.services.negocio.business_info_cache_service import datos_del_negocio
    from pos_uniformes.services.ventas.sale_ticket_text_service import encabezado_de_ticket

    nombre, telefono, direccion = datos_del_negocio()
    return encabezado_de_ticket(nombre, direccion, telefono)


def _build_snapshot_ticket_text(snapshot: QuoteDetailSnapshot) -> str:
    from pos_uniformes.services.kiosko.quote_text_service import DEFAULT_QUOTE_TERMS_LINES
    from pos_uniformes.ui.helpers.ticket_print_layout_helper import (
        TICKET_CHAR_WIDTH as _W,
        tk_bot, tk_center, tk_dbl, tk_field, tk_fmt,
        tk_line, tk_mid, tk_product_price, tk_row, tk_top,
    )

    _IW = _W - 4
    lines: list[str] = []

    # — Encabezado —
    # El MISMO de los tickets de venta: logo cuando se puede, dirección
    # partida y teléfono. Un presupuesto es lo que el cliente se lleva para
    # volver o para llamar; es donde más falta hacen (2026-10-09).
    lines += _encabezado_del_negocio()
    lines.append("Presupuesto".center(_W))
    lines.append("")
    lines.append("ESTE NO ES UN COMPROBANTE".center(_W))
    lines.append("FISCAL NI DE COMPRA".center(_W))
    lines.append("Precios solo de referencia".center(_W))

    # — Datos —
    lines.append(tk_top())
    tk_field("Folio:", snapshot.folio, lines)
    tk_field("Estado:", snapshot.status_label, lines)
    tk_field("Cliente:", snapshot.customer_label, lines)
    if snapshot.phone_text and snapshot.phone_text.lower() != "sin telefono":
        tk_field("Telefono:", snapshot.phone_text, lines)
    if snapshot.validity_label and snapshot.validity_label.lower() != "sin vigencia":
        tk_field("Vigencia:", snapshot.validity_label, lines)

    # — Piezas (ordenadas por tipo de pieza) —
    lines.append(tk_mid())
    lines.append(tk_center("PIEZAS"))
    lines.append(tk_mid())
    from pos_uniformes.services.escuelas.school_tariff_service import _tariff_product_sort_key
    sorted_details = sorted(
        snapshot.detail_rows,
        key=lambda d: _tariff_product_sort_key(getattr(d, "tipo_pieza", "") or ""),
    )
    first_detail = True
    for detail in sorted_details:
        unit_price = Decimal(str(detail.unit_price)).quantize(Decimal("0.01"))
        subtotal = Decimal(str(detail.subtotal)).quantize(Decimal("0.01"))
        talla = str(detail.size_label or "").strip()
        if not first_detail:
            lines.append(tk_mid())
        first_detail = False
        for dl in textwrap.wrap(str(detail.description), width=_IW) or [str(detail.description)]:
            lines.append(tk_line(dl))
        if talla and talla != "-":
            lines.append(tk_line(f"Talla: {talla}"))
        tk_product_price(f"{detail.quantity} x ${unit_price}", f"${subtotal}", lines)

    # — Total —
    lines.append(tk_dbl())
    lines.append(tk_row("PRESUPUESTO ESTIMADO:", f"${tk_fmt(snapshot.total)}"))
    lines.append(tk_bot())

    # — Observaciones y términos —
    if snapshot.notes_text and snapshot.notes_text.lower() != "sin observaciones.":
        lines.append("")
        lines.append("Observaciones:")
        lines.extend(textwrap.wrap(snapshot.notes_text, width=_W))
    lines.append("")
    lines.append("Terminos y condiciones")
    lines.append("─" * _W)
    all_terms = list(DEFAULT_QUOTE_TERMS_LINES)
    promo_line = all_terms.pop() if all_terms else ""
    for term_line in all_terms:
        if term_line == "":
            lines.append("")
        else:
            lines.extend(textwrap.wrap(term_line, width=_W) or [""])
    if promo_line:
        lines.append("")
        lines.append("─" * _W)
        for wrapped in textwrap.wrap(promo_line, width=_W):
            lines.append(wrapped.center(_W))
    return "\n".join(lines)


def _build_cart_ticket_text(
    *,
    folio: str,
    client_name: str,
    cart: list[dict],
    total: object,
    validity_date: object,
    notes: str,
) -> str:
    from pos_uniformes.services.kiosko.quote_text_service import DEFAULT_QUOTE_TERMS_LINES
    from pos_uniformes.ui.helpers.ticket_print_layout_helper import (
        TICKET_CHAR_WIDTH as _W,
        tk_bot, tk_center, tk_dbl, tk_field, tk_fmt,
        tk_line, tk_mid, tk_product_price, tk_row, tk_top,
    )

    _IW = _W - 4
    lines: list[str] = []

    # — Encabezado —
    lines += _encabezado_del_negocio()
    lines.append("Presupuesto".center(_W))
    lines.append("")
    lines.append("ESTE NO ES UN COMPROBANTE".center(_W))
    lines.append("FISCAL NI DE COMPRA".center(_W))
    lines.append("Precios solo de referencia".center(_W))

    # — Datos —
    lines.append(tk_top())
    tk_field("Folio:", folio, lines)
    tk_field("Cliente:", client_name, lines)
    if validity_date is not None:
        try:
            tk_field("Vigencia:", validity_date.strftime("%d/%m/%Y"), lines)
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _build_cart_ticket_text", exc_info=True)
            pass

    # — Piezas (ordenadas por tipo de pieza) —
    lines.append(tk_mid())
    lines.append(tk_center("PIEZAS"))
    lines.append(tk_mid())
    from pos_uniformes.services.escuelas.school_tariff_service import _tariff_product_sort_key
    sorted_cart = sorted(
        cart,
        key=lambda item: _tariff_product_sort_key(
            str(item.get("tipo_pieza_nombre") or item.get("tipo_pieza", ""))
        ),
    )
    first_detail = True
    for item in sorted_cart:
        qty = int(item["cantidad"])
        unit_price = Decimal(str(item["precio_unitario"])).quantize(Decimal("0.01"))
        subtotal = (unit_price * qty).quantize(Decimal("0.01"))
        description = str(item.get("producto_nombre") or item.get("sku", ""))
        talla = str(item.get("talla") or "").strip()
        if not first_detail:
            lines.append(tk_mid())
        first_detail = False
        for dl in textwrap.wrap(description, width=_IW) or [description]:
            lines.append(tk_line(dl))
        if talla and talla != "-":
            lines.append(tk_line(f"Talla: {talla}"))
        tk_product_price(f"{qty} x ${unit_price}", f"${subtotal}", lines)

    # — Total —
    lines.append(tk_dbl())
    lines.append(tk_row("PRESUPUESTO ESTIMADO:", f"${tk_fmt(total)}"))
    # Mínimo para apartar (25% con la regla de redondeo de caja) — mismo dato
    # que muestra el ticket de apartado de Venta Rápida.
    from pos_uniformes.services.ventas.sale_rounding_service import resolve_sale_rounding
    _LAYAWAY_MIN_PCT = Decimal("25")
    minimo_apartado = resolve_sale_rounding(
        (Decimal(str(total)) * _LAYAWAY_MIN_PCT / Decimal("100")).quantize(Decimal("0.01"))
    ).collected_total
    lines.append(tk_mid())
    lines.append(tk_row(f"Apartado minimo ({_LAYAWAY_MIN_PCT:.0f}%):", f"${tk_fmt(minimo_apartado)}"))
    lines.append(tk_bot())

    # — Observaciones y términos —
    if notes:
        lines.append("")
        lines.append("Observaciones:")
        lines.extend(textwrap.wrap(notes, width=_W))
    lines.append("")
    lines.append("Terminos y condiciones")
    lines.append("─" * _W)
    all_terms = list(DEFAULT_QUOTE_TERMS_LINES)
    promo_line = all_terms.pop() if all_terms else ""
    for term_line in all_terms:
        if term_line == "":
            lines.append("")
        else:
            lines.extend(textwrap.wrap(term_line, width=_W) or [""])
    if promo_line:
        lines.append("")
        lines.append("─" * _W)
        for wrapped in textwrap.wrap(promo_line, width=_W):
            lines.append(wrapped.center(_W))
    return "\n".join(lines)


def _build_sale_ticket_text(
    *,
    authorized_by: str,
    cart: list[dict],
    total: object,
) -> str:
    import datetime

    from pos_uniformes.ui.helpers.ticket_print_layout_helper import (
        TICKET_CHAR_WIDTH as _W,
        tk_bot, tk_center, tk_dbl, tk_field, tk_fmt,
        tk_line, tk_mid, tk_product_price, tk_row, tk_top,
    )

    _IW = _W - 4
    lines: list[str] = []

    lines += _encabezado_del_negocio()
    lines.append("Ticket de Venta".center(_W))
    lines.append("")

    lines.append(tk_top())
    now = datetime.datetime.now()
    tk_field("Fecha:", now.strftime("%d/%m/%Y %H:%M"), lines)
    tk_field("Autorizado:", authorized_by, lines)

    lines.append(tk_mid())
    lines.append(tk_center("PIEZAS"))
    lines.append(tk_mid())
    from pos_uniformes.services.escuelas.school_tariff_service import _tariff_product_sort_key
    sorted_cart = sorted(
        cart,
        key=lambda item: _tariff_product_sort_key(
            str(item.get("tipo_pieza_nombre") or item.get("tipo_pieza", ""))
        ),
    )
    first_detail = True
    for item in sorted_cart:
        qty = int(item["cantidad"])
        unit_price = Decimal(str(item["precio_unitario"])).quantize(Decimal("0.01"))
        subtotal = (unit_price * qty).quantize(Decimal("0.01"))
        description = str(item.get("producto_nombre") or item.get("sku", ""))
        talla = str(item.get("talla") or "").strip()
        if not first_detail:
            lines.append(tk_mid())
        first_detail = False
        for dl in textwrap.wrap(description, width=_IW) or [description]:
            lines.append(tk_line(dl))
        if talla and talla != "-":
            lines.append(tk_line(f"Talla: {talla}"))
        tk_product_price(f"{qty} x ${unit_price}", f"${subtotal}", lines)

    lines.append(tk_dbl())
    lines.append(tk_row("TOTAL:", f"${tk_fmt(total)}"))
    lines.append(tk_bot())

    lines.append("")
    lines.append("Terminos y Condiciones".center(_W))
    _SALE_TERMS = (
        "1. Revise su mercancia antes de retirarse del establecimiento.\n"
        "2. Tiene 15 dias naturales para realizar cambios presentando este ticket."
        " La prenda debe estar en buen estado y con sus etiquetas.\n"
        "3. Conserve este ticket como comprobante de pago.\n"
        "4. Para cualquier aclaracion, presente este ticket.\n"
        "5. No se aceptan devoluciones.\n"
        "6. Para solicitar factura, presente este ticket y sus datos fiscales."
    )
    for term_line in _SALE_TERMS.split("\n"):
        lines.extend(textwrap.wrap(term_line, width=_W, subsequent_indent="   "))

    lines.append("")
    lines.append("Gracias por su compra.".center(_W))

    return "\n".join(lines)


def _build_offline_whatsapp_message(
    *,
    folio: str,
    client_name: str,
    cart: list[dict],
    total: object,
    validity_date: object,
    notes: str,
) -> str:
    lines = [
        f"Hola {client_name}, te compartimos tu presupuesto {folio}.",
        "POS Uniformes",
        f"Presupuesto estimado: ${Decimal(str(total)).quantize(Decimal('0.01'))}",
    ]
    if validity_date is not None:
        try:
            lines.append(f"Vigencia: {validity_date.strftime('%d/%m/%Y')}")
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _build_offline_whatsapp_message", exc_info=True)
            pass
    lines.append("Piezas:")
    for item in cart:
        qty = int(item["cantidad"])
        unit_price = Decimal(str(item["precio_unitario"])).quantize(Decimal("0.01"))
        subtotal = (unit_price * qty).quantize(Decimal("0.01"))
        description = str(item.get("producto_nombre") or item.get("sku", ""))
        talla = str(item.get("talla") or "").strip()
        talla_suffix = f" T:{talla}" if talla and talla != "-" else ""
        lines.append(f"- {description}{talla_suffix}")
        lines.append(f"  SKU {item['sku']} | {qty} x {unit_price} = {subtotal}")
    if notes:
        lines.append(f"Observaciones: {notes}")
    lines.append(f"Para confirmar, menciona el folio {folio}.")
    return "\n".join(lines)


def _normalize_whatsapp_phone(phone: str) -> str:
    digits = "".join(character for character in str(phone) if character.isdigit())
    if digits.startswith("521") and len(digits) == 13:
        return f"52{digits[3:]}"
    if len(digits) == 10:
        return f"52{digits}"
    return digits


def _quote_result_message(action_key: str, folio: str) -> tuple[str, str]:
    if action_key == "save_quote_draft":
        return "Borrador guardado", f"Borrador {folio} guardado correctamente."
    if action_key == "update_quote_draft":
        return "Borrador actualizado", f"Borrador {folio} actualizado correctamente."
    if action_key == "save_quote":
        return "Presupuesto emitido", f"Presupuesto {folio} emitido correctamente."
    if action_key == "emit_quote":
        return "Presupuesto emitido", f"Presupuesto {folio} emitido correctamente."
    if action_key == "cancel_quote":
        return "Presupuesto cancelado", "El presupuesto se marco como cancelado."
    return "Operacion completada", f"Operacion completada para {folio}."


def _guided_segment_label(row: dict[str, object]) -> str:
    garment_type = str(row.get("tipo_prenda_nombre") or "").strip().lower()
    gender = str(row.get("producto_genero") or "").strip().lower()
    if "deport" in garment_type:
        return "Deportivo"
    if "niña" in gender or "nina" in gender or "femen" in gender or "dama" in gender:
        return "Oficial Niña"
    if "niño" in gender or "nino" in gender or "mascul" in gender or "caballero" in gender:
        return "Oficial Niño"
    return "Oficial"


def _guided_display_color_label(raw_value: object) -> str:
    color_label = str(raw_value or "").strip()
    normalized = color_label.lower().replace(" ", "").replace("-", "")
    if not color_label or normalized in {"sincolor", "adhoc"}:
        return ""
    return color_label


_FAV_PIECE_ORDER = [
    "pantalon",   # Pantalón
    "chaleco",    # Chaleco
    "falda",      # Falda
    "sueter",     # Suéter
    "camisa",     # Camisa
    "playera",    # Playera
    "calceta",    # Calceta
    "malla",      # Malla
]


def _fav_piece_sort_key(label: str) -> tuple[int, str]:
    """Orden personalizado para grupos de piezas en el dialog de favoritos.

    Quita acentos antes de comparar para que 'Pantalón' → 'pantalon' y
    'Suéter' → 'sueter' coincidan con las keywords sin acento.
    """
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", label.lower())
        if unicodedata.category(c) != "Mn"
    )
    for i, kw in enumerate(_FAV_PIECE_ORDER):
        if kw in stripped:
            return (i, stripped)
    return (len(_FAV_PIECE_ORDER), stripped)
