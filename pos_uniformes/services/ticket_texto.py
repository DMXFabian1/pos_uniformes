"""Renglones de texto para tickets térmicos de 38 columnas.

Sin Qt: los usan los textos de tickets de `services/` (venta, presupuesto,
apartado, corte...) y la API. Lo que sí necesita Qt (fuente, documento para
imprimir) sigue en `ui/helpers/ticket_print_layout_helper.py`, que reexporta
todo lo de aquí para no romper a quien ya lo importaba de allá.
"""

from __future__ import annotations

import textwrap

# ── Box-drawing helpers para tickets de 38 columnas ──────────────

TICKET_CHAR_WIDTH = 38
_IW = TICKET_CHAR_WIDTH - 4  # ancho interno sin "│ " y " │"


def tk_top() -> str:
    return "┌" + "─" * (TICKET_CHAR_WIDTH - 2) + "┐"


def tk_mid() -> str:
    return "├" + "─" * (TICKET_CHAR_WIDTH - 2) + "┤"


def tk_bot() -> str:
    return "└" + "─" * (TICKET_CHAR_WIDTH - 2) + "┘"


def tk_dbl() -> str:
    """Regla gruesa dentro del recuadro sencillo.

    Las esquinas van sencillas (├ ┤) y no ╞ ╡ a propósito: **CP850 no tiene las
    uniones simple↔doble**, y la térmica imprime en CP850. Con ╞ ╡ la impresora
    sacaba `?═══════?` — y lo venía haciendo desde antes de 2026-10-02, sin que
    nadie lo notara porque en pantalla se ve bien. Hay un test que ahora revisa
    carácter por carácter que todo el ticket sobreviva a esa codificación.
    """
    return "├" + "═" * (TICKET_CHAR_WIDTH - 2) + "┤"


def tk_dbl_top() -> str:
    """Arranque del recuadro del total. Doble entero: CP850 sí lo tiene."""
    return "╔" + "═" * (TICKET_CHAR_WIDTH - 2) + "╗"


def tk_dbl_bot() -> str:
    return "╚" + "═" * (TICKET_CHAR_WIDTH - 2) + "╝"


def tk_dbl_row(label: str, value: str) -> str:
    """Renglón del recuadro del total, con paredes dobles."""
    gap = _IW - len(label) - len(value)
    relleno = " " * max(1, gap)
    return f"║ {label}{relleno}{value} ║"


def tk_line(text: str) -> str:
    return f"│ {text:<{_IW}} │"


def tk_center(text: str) -> str:
    return f"│ {text:^{_IW}} │"


def tk_row(label: str, value: str) -> str:
    gap = _IW - len(label) - len(value)
    inner = f"{label}{' ' * max(1, gap)}{value}"
    return f"│ {inner:<{_IW}} │"


def tk_field(label: str, value: str, lines: list[str]) -> None:
    """Agrega un campo label: value al ticket, con wrap si es necesario."""
    if len(label + value) + 1 > _IW:
        lines.append(tk_line(label))
        for part in textwrap.wrap(value, width=_IW):
            lines.append(tk_line(part))
    else:
        lines.append(tk_row(label, value))


def tk_product_price(meta: str, value: str, lines: list[str]) -> None:
    """Agrega linea de precio, partiendo en dos si no cabe."""
    if len(meta) + 1 + len(value) > _IW:
        lines.append(tk_line(meta))
        lines.append(tk_line(value.rjust(_IW)))
    else:
        lines.append(tk_row(meta, value))


def tk_fmt(value: object) -> str:
    """Cantidad para el ticket, con coma de millares: 1395 → «1,395.00».

    Sin la coma, un ticket de uniformes —donde se va arriba de mil sin querer—
    enseñaba «$1395.00», y eso se lee de dos veces. La coma no es adorno: es la
    diferencia entre ver la cifra y tener que contar los dígitos.
    """
    try:
        from decimal import Decimal

        return f"{Decimal(str(value)).quantize(Decimal('0.01')):,}"
    except Exception:  # noqa: BLE001 — un ticket se imprime igual
        return str(value)
