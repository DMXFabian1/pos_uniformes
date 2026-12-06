"""Columna «Monto» de la Libreta con saldo del Monedero (2026-12-06).

Daniel: «no me aparece la resta del dinero que se usó en monedero, me marca
la venta completa». El cajón ya restaba el saldo; la columna lo dice ahora.
"""

from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from pos_uniformes.services.libreta.libreta_presentacion_service import texto_monto_libreta

D = Decimal


def _fila(total, monedero="0", tarjeta=False, tipo="venta"):
    return SimpleNamespace(tipo=tipo, monto_total=D(total), monto_monedero=D(monedero), pago_tarjeta=tarjeta)


class MontoConSaldoTests(unittest.TestCase):
    def test_venta_sin_saldo_igual_que_antes(self):
        self.assertEqual(texto_monto_libreta(_fila("856")), ("$856.00", ""))

    def test_el_caso_de_juana_dice_la_resta(self):
        texto, ayuda = texto_monto_libreta(_fila("694", "42.50"))
        self.assertEqual(texto, "$694.00 · −$42.50 saldo")
        self.assertEqual(ayuda, "Monedero $42.50 · en efectivo $651.50")

    def test_con_tarjeta_lo_dice(self):
        _texto, ayuda = texto_monto_libreta(_fila("694", "42.50", tarjeta=True))
        self.assertEqual(ayuda, "Monedero $42.50 · con tarjeta $651.50")

    def test_todo_con_saldo(self):
        texto, ayuda = texto_monto_libreta(_fila("99", "99"))
        self.assertEqual(texto, "$99.00 · −$99.00 saldo")
        self.assertEqual(ayuda, "Monedero $99.00")

    def test_abonos_y_apartados_sin_cambio(self):
        self.assertEqual(texto_monto_libreta(_fila("300", tipo="abono")), ("$300.00", ""))

    def test_fila_sin_campo_de_monedero(self):
        fila = SimpleNamespace(tipo="venta", monto_total=D("150"), pago_tarjeta=False)
        self.assertEqual(texto_monto_libreta(fila), ("$150.00", ""))


if __name__ == "__main__":
    unittest.main()
