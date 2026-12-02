"""Textos y cuentas del recuadro «Piezas agregadas» del kiosko (2026-12-02).

Dany: «el recuadro de piezas agregadas y la ventana que se abre cuando le doy
doble clic siento que están desfasadas en cuanto al diseño, y que deberían
funcionar un poco mejor». El rediseño solo cambia cómo se ve: el total es la
suma de siempre y el precio de cada renglón no se toca.
"""

from __future__ import annotations

import unittest
from decimal import Decimal as D

from pos_uniformes.services import rebaja_service as reb
from pos_uniformes.ui.helpers import piezas_agregadas_helper as piezas

ACOLCHADA = reb.RebajaVigente("SKU005705", reb.LIQUIDACION, D("199"), D("399"), None)


def _linea(sku="SKU001", nombre="Pants Deportivo", talla="10", cantidad=1, precio="265"):
    return {"sku": sku, "producto_nombre": nombre, "talla": talla, "cantidad": cantidad,
            "precio_unitario": D(precio)}


def _rebajada(cantidad=1):
    linea = _linea("SKU005705", "Chamarra Acolchada", "Surtida", cantidad, "399")
    fila = {"sku": "SKU005705", "precio_venta": D("399"), "talla": "Surtida", "color": "Negro",
            "producto_nombre_base": "Chamarra Acolchada", "producto_genero": "Unisex", "producto_id": 1}
    reb.anotar_filas([fila], {"SKU005705": ACOLCHADA})
    reb.rebajar_lineas_presupuesto([linea], {"SKU005705": fila}.get)
    return linea


class ConteoTest(unittest.TestCase):
    def test_singular_y_plural_con_acentos(self) -> None:
        self.assertEqual(piezas.texto_conteo(1, 1), "1 línea · 1 pieza")
        self.assertEqual(piezas.texto_conteo(3, 5), "3 líneas · 5 piezas")

    def test_vacio(self) -> None:
        self.assertEqual(piezas.texto_conteo(0, 0), "Sin piezas todavía")


class ResumenTest(unittest.TestCase):
    def test_total_es_la_suma_de_siempre(self) -> None:
        r = piezas.resumir([_linea(cantidad=2, precio="185"), _linea(precio="265")])
        self.assertEqual((r.lineas, r.piezas, r.total), (2, 3, D("635.00")))
        self.assertEqual(r.texto_total, "$635.00")
        self.assertEqual(r.texto_ahorro, "")

    def test_con_liquidacion_dice_cuanto_se_ahorra(self) -> None:
        r = piezas.resumir([_rebajada(cantidad=2), _linea()])
        self.assertEqual(r.total, D("663.00"))  # 2×199 + 265: lo que ya cotizaba
        self.assertEqual(r.ahorro, D("400.00"))
        self.assertEqual(r.texto_ahorro, "★ ¡Ahorras $400 en liquidación! ★")

    def test_carrito_vacio(self) -> None:
        r = piezas.resumir([])
        self.assertEqual((r.lineas, r.piezas, r.texto_total), (0, 0, "$0.00"))

    def test_renglon_raro_no_truena(self) -> None:
        r = piezas.resumir([{"cantidad": "x", "precio_unitario": None}])
        self.assertEqual((r.piezas, r.total), (0, D("0.00")))


class TextosDelRenglonTest(unittest.TestCase):
    def test_detalle_con_y_sin_sku(self) -> None:
        linea = _linea(sku="SKU001234", talla="8")
        self.assertEqual(piezas.detalle_de(linea, con_sku=True), "Talla 8 · SKU001234")
        self.assertEqual(piezas.detalle_de(linea, con_sku=False), "Talla 8")
        self.assertEqual(piezas.detalle_de(_linea(talla="-"), con_sku=False), "")

    def test_nota_de_precio(self) -> None:
        self.assertEqual(piezas.html_nota_precio(_linea(), None), "")
        self.assertIn("$185.00 c/u", piezas.html_nota_precio(_linea(cantidad=2, precio="185"), None))
        rebajada = _rebajada(cantidad=2)
        oferta = reb.oferta_de_linea_presupuesto(rebajada)
        nota = piezas.html_nota_precio(rebajada, oferta)
        self.assertIn("line-through", nota)
        self.assertIn("$798.00", nota)  # lo de antes de las dos piezas

    def test_importe_rebajado_en_rojo(self) -> None:
        rebajada = _rebajada()
        oferta = reb.oferta_de_linea_presupuesto(rebajada)
        self.assertIn(piezas.ROJO, piezas.html_precio(rebajada, oferta))
        apilado = piezas.html_precio(rebajada, oferta, apilado=True)
        self.assertIn("$399.00", apilado)
        self.assertIn("$199.00", apilado)
        self.assertNotIn(piezas.ROJO, piezas.html_precio(_linea(), None))


if __name__ == "__main__":
    unittest.main()
