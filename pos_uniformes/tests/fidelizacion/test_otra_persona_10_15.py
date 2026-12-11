"""«¿Quién compra?» → «Otra persona» con 5, 10 o 15 % (Daniel, 2026-12-02).

«Aquí añadimos otros dos botones, uno del 10 y 15.» Quien no es empleada
compra con un % parejo y sin tope; el kiosko lo manda en las reglas de la
venta (`ReglasCtx.pct_otra_persona`) y el servidor recalcula con el mismo.
"""

from __future__ import annotations

import dataclasses
import unittest
import uuid
from types import SimpleNamespace
from datetime import datetime, timezone
from decimal import Decimal

from pos_uniformes.services import beneficios_carrito as bc
from pos_uniformes.services.beneficios import motivos as M
from pos_uniformes.services.beneficios.contrato import (
    PCT_OTRA_PERSONA_OPCIONES,
    ClienteCtx,
    CompradoraCtx,
    EntradaInvalida,
    ReglasCtx,
)
from pos_uniformes.services.beneficios.fotografia import _plano, fotografia
from pos_uniformes.services.beneficios.motor import calcular
from pos_uniformes.services.beneficios_servidor import diferencias, entrada_desde_plano

D = Decimal
FECHA = datetime(2026, 12, 2, 18, 0, tzinfo=timezone.utc)


def _items():
    return [
        {"sku": "C1", "nombre": "Chamarra", "talla": "M", "precio": D("400"), "cantidad": 1,
         "categoria": "Ropa casual", "linea_uid": str(uuid.UUID(int=1))},
        {"sku": "S1", "nombre": "Sudadera", "talla": "12", "precio": D("600"), "cantidad": 1,
         "categoria": "Básico", "linea_uid": str(uuid.UUID(int=2))},
    ]


def _entrada(pct=None):
    return bc.entrada_desde_carrito(_items(), fecha_venta=FECHA, descuento_empleada=True, pct_otra_persona=pct)


class OtraPersonaTests(unittest.TestCase):
    def test_las_opciones(self) -> None:
        self.assertEqual(PCT_OTRA_PERSONA_OPCIONES, (D("5"), D("10"), D("15")))
        self.assertEqual(ReglasCtx().pct_otra_persona, D("5"))

    def test_sin_decirlo_es_el_5_de_siempre(self) -> None:
        e = _entrada()
        self.assertEqual(e.reglas, ReglasCtx())
        self.assertEqual(calcular(e).descuento_total, D("50.00"))

    def test_10_y_15_parejos_sin_tope(self) -> None:
        for pct, desc in ((D("10"), D("100.00")), (D("15"), D("150.00"))):
            with self.subTest(pct=pct):
                e = _entrada(pct)
                self.assertIsNone(e.compradora)
                self.assertEqual(e.reglas.pct_otra_persona, pct)
                c = calcular(e)
                self.assertEqual(c.descuento_total, desc)
                self.assertEqual(c.consumo_tope_total, D("0.00"))
                # Lo que va a la Libreta lleva el % que se cobró.
                renglones = bc.detalle_por_renglon(_items(), c, pct_base=pct)
                self.assertEqual([r["desc_empleada_pct"] for r in renglones], [pct, pct])

    def test_solo_5_10_o_15(self) -> None:
        e = dataclasses.replace(_entrada(), reglas=ReglasCtx(pct_otra_persona=D("12")))
        with self.assertRaises(EntradaInvalida):
            calcular(e)

    def test_el_servidor_recalcula_con_el_mismo(self) -> None:
        e = _entrada(D("15"))
        foto = fotografia(e, calcular(e))
        de_vuelta = entrada_desde_plano(foto["entrada"])
        self.assertEqual(de_vuelta.reglas.pct_otra_persona, D("15"))
        self.assertEqual(diferencias(foto["calculo"], calcular(de_vuelta)), {})
        self.assertEqual(_plano(calcular(de_vuelta)), foto["calculo"])


class DescuentoAClientaTests(unittest.TestCase):
    """2026-12-11 (Daniel): «solo era un descuento que autoricé». «Otra persona»
    elegida a propósito es un descuento a una clienta, no compra de empleada:
    gana Monedero y Leal como cualquier venta."""

    CLIENTA = ClienteCtx(id=7, programa_clave="CLUB", tasa_monedero=D("5"), pct_mayoreo=None)

    def _entrada(self, *, otra_persona: bool, pct=D("10")):
        e = bc.entrada_desde_carrito(
            _items(), fecha_venta=FECHA, descuento_empleada=True, pct_otra_persona=pct, otra_persona=otra_persona,
        )
        return dataclasses.replace(e, cliente=self.CLIENTA)

    def test_gana_monedero_y_leal_con_el_precio_ya_rebajado(self) -> None:
        c = calcular(self._entrada(otra_persona=True))
        self.assertEqual(c.descuento_total, D("100.00"))
        self.assertIsNotNone(c.monedero)
        self.assertEqual(c.monedero.base, D("900.00"))
        self.assertEqual(c.monedero.abono, D("45.00"))
        self.assertEqual(c.base_leal_total, D("900.00"))
        self.assertNotIn(M.EMPLEADA_SIN_MONEDERO, c.motivos_ticket)
        self.assertNotIn(M.EMPLEADA_SIN_LEAL, c.motivos_ticket)

    def test_sin_elegirla_sigue_siendo_compra_de_empleada(self) -> None:
        c = calcular(self._entrada(otra_persona=False))
        self.assertIsNone(c.monedero)
        self.assertEqual(c.base_leal_total, D("0.00"))
        self.assertIn(M.EMPLEADA_SIN_MONEDERO, c.motivos_ticket)

    def test_con_compradora_o_sin_precio_especial_no_aplica(self) -> None:
        ana = CompradoraCtx(codigo="VEND-3", pct_nivel=None, restante_tope=None)
        e = bc.entrada_desde_carrito(_items(), fecha_venta=FECHA, descuento_empleada=True, otra_persona=True,
                                     compradora=SimpleNamespace(codigo="VEND-3", porcentaje=D("5"),
                                                                tiene_nivel=False, restante=None))
        self.assertFalse(e.otra_persona)
        e = bc.entrada_desde_carrito(_items(), fecha_venta=FECHA, otra_persona=True)
        self.assertFalse(e.otra_persona)
        for mala in (
            dataclasses.replace(self._entrada(otra_persona=True), compradora=ana),
            dataclasses.replace(self._entrada(otra_persona=True), descuento_empleada=False),
        ):
            with self.assertRaises(EntradaInvalida):
                calcular(mala)

    def test_el_servidor_recalcula_igual(self) -> None:
        e = self._entrada(otra_persona=True)
        foto = fotografia(e, calcular(e))
        de_vuelta = entrada_desde_plano(foto["entrada"])
        self.assertTrue(de_vuelta.otra_persona)
        self.assertEqual(diferencias(foto["calculo"], calcular(de_vuelta)), {})
        # Fotografías de antes no traen la marca: compra de empleada.
        sin = dict(foto["entrada"])
        sin.pop("otra_persona")
        self.assertFalse(entrada_desde_plano(sin).otra_persona)


if __name__ == "__main__":
    unittest.main()
