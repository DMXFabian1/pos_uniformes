"""Las «Piezas agregadas» del kiosko: el recuadro de la barra y su ventana.

Rediseño del 2026-12-02 (Dany: «siento que están desfasadas en cuanto al
diseño, y que deberían funcionar un poco mejor»). Se alinean con el carrito
de Venta rápida, que es el más nuevo del kiosko: tarjetas blancas sobre el
crema, renglones compactos, botones −/+/bote del mismo estilo y la oferta en
rojo con el precio de antes tachado.

Aquí viven los textos y cuentas (puras, se prueban sin Qt) y los estilos.
Los widgets los arma `ui/kiosko/quote_satellite_carrito.py`. Ni el precio ni
lo que se cobra cambian: el renglón trae su precio y aquí solo se pinta.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Mapping

from pos_uniformes.services import rebaja_service as reb

_CENT = Decimal("0.01")

# Los mismos tonos del carrito de Venta rápida (ui/views/quick_sale_view.py).
TEXTO = "#3d2e22"
TENUE = "#9a8a7c"
BORDE = "#e8d5c4"
BORDE_SUAVE = "#f1ebe3"
FONDO_TARJETA = "#ffffff"
PELIGRO = "#b9402e"
MARCA = "#87492c"
#: Los de la oferta llamativa (ui/helpers/oferta_kiosko_widgets.py). Copiados
#: aquí para que este módulo no cargue Qt; una prueba vigila que sigan iguales.
ROJO = "#d7261e"
GRIS_ANTES = "#8a8177"
#: El botón principal toma el color de la temporada; sin tema, la terracota.
PRIMARIO_DE_FABRICA = "#a84f2d"


@dataclass(frozen=True)
class ResumenPiezas:
    lineas: int
    piezas: int
    total: Decimal
    ahorro: Decimal
    texto_conteo: str   # «3 líneas · 5 piezas»
    texto_total: str    # «$1,503.00»
    texto_ahorro: str   # «★ ¡Ahorras $200 en liquidación! ★» o vacío


def _cantidad(linea: Mapping) -> int:
    try:
        return max(int(linea.get("cantidad") or 0), 0)
    except (TypeError, ValueError):
        return 0


def _precio(linea: Mapping) -> Decimal:
    try:
        return Decimal(str(linea.get("precio_unitario") or "0")).quantize(_CENT)
    except ArithmeticError:
        return Decimal("0.00")


def subtotal_de(linea: Mapping) -> Decimal:
    return (_precio(linea) * _cantidad(linea)).quantize(_CENT)


def _como_renglon(linea: Mapping) -> dict:
    """El renglón del presupuesto con la llave `precio` que usa rebaja_service."""
    return {**linea, "precio": linea.get("precio_unitario")}


def texto_conteo(lineas: int, piezas: int) -> str:
    if lineas == 0:
        return "Sin piezas todavía"
    return f"{lineas} línea{'' if lineas == 1 else 's'} · {piezas} pieza{'' if piezas == 1 else 's'}"


def resumir(carrito: Iterable[Mapping]) -> ResumenPiezas:
    carrito = list(carrito)
    piezas = sum(_cantidad(l) for l in carrito)
    total = sum((subtotal_de(l) for l in carrito), Decimal("0.00")).quantize(_CENT)
    renglones = [_como_renglon(l) for l in carrito]
    ahorro = reb.ahorro_total(renglones)
    texto_ahorro = ""
    if ahorro > 0:
        tipos = {str(r.get(reb.LLAVE) or "") for r in renglones if reb.es_rebajado(r)}
        donde = "en liquidación" if tipos == {reb.LIQUIDACION} else "en ofertas"
        texto_ahorro = f"★ ¡Ahorras {reb.fmt_corto(ahorro)} {donde}! ★"
    return ResumenPiezas(
        lineas=len(carrito),
        piezas=piezas,
        total=total,
        ahorro=ahorro,
        texto_conteo=texto_conteo(len(carrito), piezas),
        texto_total=f"${total:,.2f}",
        texto_ahorro=texto_ahorro,
    )


def nombre_de(linea: Mapping) -> str:
    return str(
        linea.get("producto_nombre") or linea.get("descripcion") or linea.get("sku") or "Producto"
    )


def detalle_de(linea: Mapping, *, con_sku: bool) -> str:
    """«Talla 8 · SKU001234» (sin la talla si no tiene)."""
    partes = []
    talla = str(linea.get("talla") or "").strip()
    if talla and talla not in {"-", "—"}:
        partes.append(f"Talla {talla}")
    sku = str(linea.get("sku") or "").strip()
    if con_sku and sku:
        partes.append(sku)
    return " · ".join(partes)


def html_precio(linea: Mapping, oferta, *, apilado: bool = False) -> str:
    """El importe del renglón; rebajado, en rojo (el de antes va aparte).

    `apilado` pone el de antes tachado arriba del de hoy (ventana)."""
    subtotal = subtotal_de(linea)
    if oferta is not None:
        hoy = f"<span style='color:{ROJO}; font-weight:900;'>${subtotal:,.2f}</span>"
        if not apilado:
            return hoy
        return (
            f"<div align='right' style='color:{GRIS_ANTES}; text-decoration:line-through; font-size:12px;'>"
            f"{importe_antes(linea)}</div><div align='right'>{hoy}</div>"
        )
    return f"<span style='color:{TEXTO}; font-weight:900;'>${subtotal:,.2f}</span>"


def importe_antes(linea: Mapping) -> str:
    """«$399.00»: lo que costaba el renglón sin la rebaja (vacío si no tiene)."""
    if linea.get(reb.LLAVE_ANTES) in (None, ""):
        return ""
    antes = (Decimal(str(linea[reb.LLAVE_ANTES])) * _cantidad(linea)).quantize(_CENT)
    return f"${antes:,.2f}"


def html_nota_precio(linea: Mapping, oferta) -> str:
    """El renglón chico arriba del importe en la barra: el de antes tachado,
    o «$185.00 c/u» cuando son varias piezas. Vacío si no hace falta."""
    if oferta is not None and importe_antes(linea):
        return f"<span style='color:{GRIS_ANTES}; text-decoration:line-through;'>{importe_antes(linea)}</span>"
    if _cantidad(linea) > 1:
        return f"<span style='color:{TENUE};'>${_precio(linea):,.2f} c/u</span>"
    return ""


def html_unitario(linea: Mapping, oferta) -> str:
    """El precio por pieza en la ventana; rebajado, en rojo (el de antes va
    tachado en el subtotal, como en Venta rápida)."""
    precio = _precio(linea)
    color = ROJO if oferta is not None else TEXTO
    return f"<span style='color:{color}; font-size:15px;'>${precio:,.2f}</span>"


# ─── Estilos ────────────────────────────────────────────────────────────

ESTILO_TARJETA = f"""
QFrame#satSidebarItemCard {{
    background: {FONDO_TARJETA}; border: 1px solid {BORDE}; border-radius: 12px;
}}
QFrame#satSidebarItemCard:hover {{ border-color: #c4956a; }}
QLabel {{ background: transparent; border: none; }}
QLabel#piezaNombre {{ color: {TEXTO}; font-size: 13px; font-weight: 800; }}
QLabel#piezaDetalle {{ color: {TENUE}; font-size: 11px; }}
QLabel#piezaCantidad {{ color: {TEXTO}; font-size: 14px; font-weight: 800; }}
QLabel#piezaChip {{
    background: {ROJO}; color: white; border-radius: 6px; padding: 1px 6px;
    font-size: 10px; font-weight: 900;
}}
"""

ESTILO_BOTON_CHICO = (
    "QPushButton {{ background: #ffffff; border: 1.5px solid {borde}; border-radius: 8px;"
    "  font-size: 18px; font-weight: 800; color: {color}; padding: 0; }}"
    "QPushButton:pressed {{ background: {press}; }}"
)
ESTILO_MAS_MENOS = ESTILO_BOTON_CHICO.format(borde=BORDE, color=TEXTO, press="#f1e6d6")
ESTILO_BOTE = ESTILO_BOTON_CHICO.format(borde="#e2b7ad", color=PELIGRO, press="#fde3dd")

ESTILO_PIE = f"""
QFrame#piezasPie {{ background: transparent; border: none; border-top: 1px solid {BORDE}; }}
QLabel#piezasPieEtiqueta {{ color: {TENUE}; font-size: 11px; font-weight: 800; letter-spacing: 0.6px; }}
QLabel#piezasPieTotal {{ color: {MARCA}; font-size: 22px; font-weight: 900; }}
QLabel#piezasAhorro {{
    color: #5b0f0a; background: #ffd84d; border-radius: 8px; padding: 4px 8px;
    font-size: 11px; font-weight: 900;
}}
QPushButton#piezasVerDetalle {{
    background: transparent; color: {MARCA}; border: none; border-radius: 8px;
    min-height: 34px; padding: 0 10px; font-size: 13px; font-weight: 800;
}}
QPushButton#piezasVerDetalle:hover {{ background: #f1e6d6; }}
QPushButton#piezasVerDetalle:disabled {{ color: #c9bcae; }}
"""


def estilo_ventana(primario: str) -> str:
    """La ventana de doble clic, con el botón principal del color de la temporada."""
    return f"""
QDialog {{ background: #f4ede2; }}
QLabel {{ color: {TEXTO}; background: transparent; }}
QLabel#piezasTitulo {{ font-size: 21px; font-weight: 900; color: {MARCA}; }}
QLabel#piezasConteo {{ font-size: 13px; font-weight: 700; color: {TENUE}; }}
QFrame#piezasTarjeta {{ background: {FONDO_TARJETA}; border: 1px solid {BORDE}; border-radius: 16px; }}
QTableWidget {{ background: transparent; border: none; font-size: 15px; color: {TEXTO}; }}
QTableWidget::item {{ padding: 6px 10px; border-bottom: 1px solid {BORDE_SUAVE}; }}
QTableWidget::item:selected {{ background: #f7efe6; color: {TEXTO}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent; color: {TENUE}; font-weight: 700; font-size: 11px;
    padding: 8px 10px; border: none; border-bottom: 1px solid #ece2d6;
}}
QLabel#piezasVacio {{ color: {TENUE}; font-size: 15px; }}
QLabel#piezasTotalEtiqueta {{ color: {TENUE}; font-size: 12px; font-weight: 800; letter-spacing: 0.6px; }}
QLabel#piezasTotal {{ color: {MARCA}; font-size: 30px; font-weight: 900; }}
QLabel#piezasAhorro {{
    color: #5b0f0a; background: #ffd84d; border-radius: 10px; padding: 6px 10px;
    font-size: 14px; font-weight: 900;
}}
QPushButton#piezasPrimario {{
    background: {primario}; color: #ffffff; border: none; border-radius: 14px;
    min-height: 54px; padding: 0 26px; font-size: 17px; font-weight: 800;
}}
QPushButton#piezasPrimario:pressed {{ background: #6f331d; }}
QPushButton#piezasSuave {{
    background: #ffffff; color: #73341c; border: 1.5px solid {BORDE}; border-radius: 14px;
    min-height: 54px; padding: 0 22px; font-size: 16px; font-weight: 700;
}}
QPushButton#piezasSuave:pressed {{ background: #f1e6d6; }}
QPushButton#piezasPeligro {{
    background: transparent; color: {PELIGRO}; border: none; min-height: 54px;
    padding: 0 10px; font-size: 15px; font-weight: 700;
}}
QPushButton#piezasPeligro:pressed {{ color: #7e2f1f; }}
QPushButton#piezasPeligro:disabled {{ color: #d8c9bb; }}
"""
