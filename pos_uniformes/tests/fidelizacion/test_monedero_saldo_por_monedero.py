"""Saldo y reporte del Monedero con varios clientes (2026-12-02).

Daniel, «vamos a lo seguro»: el saldo de una clienta suma solo lo aplicado a
SUS abonos (antes se sumaba el libro de toda la tienda en cada consulta) y el
reporte saca todos los créditos en una sola consulta. Las cuentas no cambian:
estas pruebas fijan que cada clienta ve lo suyo y que el reporte cuadra con la
suma de los saldos.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.tests.fidelizacion.test_monedero_service import T0, _Base

D = Decimal


class SaldoPorMonederoTest(_Base):
    def setUp(self) -> None:
        super().setUp()
        self._tasa("10")
        self._cashback("1000")                       # Ana: $100
        self._cashback("500", cliente=self.otro)     # Bea: $50
        # Ana paga $30 y Bea $20: cada una gasta de lo suyo.
        mon.canjear(self.s, libreta_venta=self._venta("30"), monto="30", momento=T0 + timedelta(minutes=1))
        mon.canjear(
            self.s, libreta_venta=self._venta("20", cliente=self.otro), monto="20", momento=T0 + timedelta(minutes=2)
        )

    def test_cada_clienta_ve_solo_lo_suyo(self):
        self.assertEqual(self._disponible(self.cliente), D("70.00"))
        self.assertEqual(self._disponible(self.otro), D("30.00"))

    def test_creditos_de_un_monedero_no_traen_los_de_otro(self):
        ana = mon.monedero_de_cliente(self.s, self.cliente.id)
        creditos = mon._creditos(self.s, ana.id)
        self.assertEqual({c.movimiento.monedero_id for c in creditos}, {ana.id})
        self.assertEqual([c.restante for c in creditos], [D("70.00")])

    def test_todos_los_creditos_en_una_consulta(self):
        todos = mon._creditos(self.s, None)
        self.assertEqual(sorted(c.restante for c in todos), [D("30.00"), D("70.00")])

    def test_reporte_cuadra_con_la_suma_de_saldos(self):
        r = mon.reporte(self.s, T0 - timedelta(days=1), T0 + timedelta(days=1), momento=T0 + timedelta(hours=1))
        self.assertEqual(r.saldo_vigente_total, self._disponible(self.cliente) + self._disponible(self.otro))
        self.assertEqual(r.clientes_con_monedero, 2)

    def test_reporte_proximo_a_vencer(self):
        # Todo vence a los 12 meses: a 20 días del vencimiento, todo es «próximo».
        cerca = mon.vencimiento_de(T0) - timedelta(days=20)
        r = mon.reporte(self.s, T0 - timedelta(days=1), T0 + timedelta(days=1), momento=cerca)
        self.assertEqual(r.proximo_a_vencer, D("100.00"))
        # Ya vencido no cuenta como vigente.
        r = mon.reporte(self.s, T0 - timedelta(days=1), T0 + timedelta(days=1), momento=mon.vencimiento_de(T0))
        self.assertEqual(r.saldo_vigente_total, D("0.00"))
