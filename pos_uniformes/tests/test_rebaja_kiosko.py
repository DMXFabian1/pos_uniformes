"""El kiosko enseña el precio de Oferta y Liquidación (Daniel, 2026-12-01).

«Que el kiosko muestre el precio de liquidación»: Consultar, las tarjetas de
Ropa y los botones de talla dicen «$149 · antes $249». Las reglas puras viven
en `rebaja_service` (anotar las filas del catálogo y leerlas al mostrar).
"""

from __future__ import annotations

import json
import unittest
from datetime import date
from decimal import Decimal

from pos_uniformes.services import rebaja_service as reb

HOY = date(2026, 12, 1)


def _fila(sku: str = "SKU005707", precio_venta: str = "249.00") -> dict:
    return {"sku": sku, "precio_venta": Decimal(precio_venta)}


def _vigente(tipo: str = reb.LIQUIDACION, precio: str = "149", antes: str = "249", hasta=None, sku="SKU005707"):
    return reb.RebajaVigente(sku=sku, tipo=tipo, precio=Decimal(precio), precio_antes=Decimal(antes), hasta=hasta)


class AnotarFilasTest(unittest.TestCase):
    def test_anota_solo_las_rebajadas_y_quita_lo_viejo(self) -> None:
        rebajada, normal = _fila(), _fila("SKU000001", "180")
        normal[reb.LLAVE_FILA] = {"tipo": "oferta", "precio": "99", "hasta": None}  # de una carga anterior
        n = reb.anotar_filas([rebajada, normal], {"SKU005707": _vigente()})
        self.assertEqual(n, 1)
        self.assertEqual(rebajada[reb.LLAVE_FILA], {"tipo": "liquidacion", "precio": "149", "hasta": None})
        self.assertNotIn(reb.LLAVE_FILA, normal)

    def test_el_sku_se_compara_en_mayusculas(self) -> None:
        fila = _fila("sku005707")
        self.assertEqual(reb.anotar_filas([fila], {"SKU005707": _vigente()}), 1)

    def test_lo_anotado_viaja_al_json_del_catalogo_guardado(self) -> None:
        fila = _fila()
        reb.anotar_filas([fila], {"SKU005707": _vigente(tipo=reb.OFERTA, hasta=date(2026, 12, 24))})
        vuelta = json.loads(json.dumps(fila[reb.LLAVE_FILA]))
        copia = {"sku": "SKU005707", "precio_venta": "249.00", reb.LLAVE_FILA: vuelta}
        self.assertEqual(reb.rebaja_de_fila(copia, hoy=HOY).hasta, date(2026, 12, 24))


class RebajaDeFilaTest(unittest.TestCase):
    def _anotada(self, **kw) -> dict:
        fila = _fila()
        reb.anotar_filas([fila], {"SKU005707": _vigente(**kw)})
        return fila

    def test_liquidacion_vigente(self) -> None:
        r = reb.rebaja_de_fila(self._anotada(), hoy=HOY)
        self.assertEqual((r.tipo, r.precio, r.precio_antes), ("liquidacion", Decimal("149"), Decimal("249.00")))

    def test_sin_anotar_no_hay_rebaja(self) -> None:
        self.assertIsNone(reb.rebaja_de_fila(_fila(), hoy=HOY))

    def test_oferta_guardada_que_ya_vencio_no_se_ensena(self) -> None:
        fila = self._anotada(tipo=reb.OFERTA, hasta=date(2026, 11, 30))
        self.assertIsNone(reb.rebaja_de_fila(fila, hoy=HOY))
        self.assertIsNotNone(reb.rebaja_de_fila(fila, hoy=date(2026, 11, 30)))  # su último día sí

    def test_si_el_precio_normal_bajo_gana_el_normal(self) -> None:
        fila = self._anotada()
        fila["precio_venta"] = Decimal("149")
        self.assertIsNone(reb.rebaja_de_fila(fila, hoy=HOY))

    def test_datos_raros_no_truenan(self) -> None:
        for datos in ("liquidacion", {"tipo": "remate", "precio": "1"}, {"tipo": "oferta", "precio": "x"},
                      {"tipo": "oferta", "precio": "10", "hasta": "ayer"}, {"tipo": "oferta", "precio": "0"}):
            fila = _fila()
            fila[reb.LLAVE_FILA] = datos
            self.assertIsNone(reb.rebaja_de_fila(fila, hoy=HOY), datos)


class TextosTest(unittest.TestCase):
    def test_precio_normal_igual_que_antes(self) -> None:
        self.assertEqual(reb.texto_precio_kiosko(_fila(), hoy=HOY), "$249.00")
        self.assertEqual(reb.texto_precio_kiosko({"sku": "X", "precio_venta": None}, hoy=HOY), "$0.00")

    def test_precio_rebajado_con_el_de_antes(self) -> None:
        fila = _fila()
        reb.anotar_filas([fila], {"SKU005707": _vigente()})
        self.assertEqual(reb.texto_precio_kiosko(fila, hoy=HOY), "$149 · antes $249")

    def test_aviso_de_consultar(self) -> None:
        self.assertEqual(reb.aviso_consulta_kiosko(_vigente()), "Liquidación · antes $249")
        self.assertEqual(reb.aviso_consulta_kiosko(_vigente(tipo=reb.OFERTA, antes="265.50")), "Oferta · antes $265.50")


if __name__ == "__main__":
    unittest.main()
