"""Las pantallas del kiosko con el precio de liquidación (Daniel, 2026-12-01).

Consultar enseña el precio rebajado con «¡Te ahorras $100!» (antes decía
«Liquidación · antes $249»; ver test_rebaja_kiosko_llamativa); las
tarjetas de Ropa y los botones de talla dicen «$149 · antes $249». Sin rebaja,
todo queda como estaba. Las reglas están probadas en `test_rebaja_kiosko`.
"""

from __future__ import annotations

import unittest
from decimal import Decimal

from pos_uniformes.services import rebaja_service as reb
from pos_uniformes.services.kiosko.quote_kiosk_lookup_service import QuoteKioskLookupSnapshot
from pos_uniformes.ui.helpers import quote_guided_catalog_helper as guiado
from pos_uniformes.ui.helpers.quote_kiosk_lookup_helper import (
    build_quote_kiosk_lookup_view,
    con_rebaja_de_la_fila,
)


def _fila(rebajada: bool) -> dict:
    fila = {
        "sku": "SKU005707",
        "precio_venta": Decimal("249.00"),
        "talla": "Surtida",
        "color": "Surtido",
        "producto_nombre_base": "Chamarra Liquidación $149",
        "producto_genero": "Unisex",
        "producto_id": 1,
    }
    if rebajada:
        reb.anotar_filas([fila], {"SKU005707": reb.RebajaVigente(
            sku="SKU005707", tipo=reb.LIQUIDACION, precio=Decimal("149"), precio_antes=Decimal("249"), hasta=None)})
    return fila


def _vista():
    snap = QuoteKioskLookupSnapshot(
        sku="SKU005707", product_name="Chamarra Liquidación $149", school_name="General",
        garment_type_name="Temporada", piece_type_name="Sin tipo de pieza", size_label="Surtida",
        color_label="Surtido", price=Decimal("249.00"), stock_actual=20, location_label="",
        description_text="", origin_label="Catalogo actual", multicolor=False,
    )
    return build_quote_kiosk_lookup_view(snap)


class ConsultarTest(unittest.TestCase):
    def test_rebajada_ensena_el_precio_de_liquidacion(self) -> None:
        vista = con_rebaja_de_la_fila(_vista(), _fila(True))
        self.assertEqual(vista.price_label, "$149.00")
        # 2026-12-01: la pastilla dice cuánto se ahorra; la franja dice «¡LIQUIDACIÓN!».
        self.assertEqual((vista.status_badge.text, vista.status_badge.tone), ("¡Te ahorras $100!", "oferta"))
        self.assertEqual((vista.oferta.titulo, vista.oferta.antes, vista.oferta.porcentaje),
                         ("¡LIQUIDACIÓN!", "$249", "−40%"))
        self.assertEqual(vista.product_label, _vista().product_label)

    def test_sin_rebaja_o_sin_fila_queda_igual(self) -> None:
        self.assertEqual(con_rebaja_de_la_fila(_vista(), _fila(False)), _vista())
        self.assertEqual(con_rebaja_de_la_fila(_vista(), None), _vista())
        self.assertEqual(_vista().price_label, "$249.00")


class TarjetasTest(unittest.TestCase):
    def test_tarjeta_de_ropa(self) -> None:
        self.assertEqual(guiado._to_grouped_product_card("k", [_fila(True)], _fila(True), mode_key="ropa").price_label,
                         "$149 · antes $249")
        self.assertEqual(guiado._to_grouped_product_card("k", [_fila(False)], _fila(False), mode_key="ropa").price_label,
                         "$249.00")

    def test_boton_de_talla(self) -> None:
        self.assertEqual(guiado._to_variant_option(_fila(True)).label, "Talla Surtida · $149 · antes $249")
        self.assertEqual(guiado._to_variant_option(_fila(False)).label, "Talla Surtida · $249.00")

    def test_tarjeta_por_talla(self) -> None:
        self.assertEqual(guiado._to_product_card(_fila(True)).price_label, "$149 · antes $249")
        self.assertEqual(guiado._to_product_card(_fila(False)).price_label, "$249.00")


if __name__ == "__main__":
    unittest.main()
