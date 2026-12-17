"""Monedero con tarjeta (Daniel, 2026-12-01).

1. «La mitad del % de su programa»: lo cobrado con tarjeta gana la mitad del
   % (Club 5 % → 2.5 %), sobre la base ya sin la comisión de la terminal
   (regla B). Rige desde `DESDE_MITAD_CON_TARJETA`: las ventas de antes se
   quedan con la tasa con la que ganaron.
2. «Cambiar forma de pago» en la Libreta corrige también el cashback que ya
   se abonó (antes solo recalculaba el neto). Nada se edita: se agrega un
   cashback por la diferencia o una reversa parcial, y nunca se deja el saldo
   negativo. Lo abonado antes del cambio no se toca.

El caso real: Graciela, 30-nov, $1,484 con tarjeta → base $1,417.50.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.services.libreta import libreta_service as lib
from pos_uniformes.tests.fidelizacion.test_monedero_service import T0, _Base

D = Decimal
DIC = datetime(2026, 12, 5, 17, 0, tzinfo=timezone.utc)  # ya rige la mitad


class _Tarjeta(_Base):
    def setUp(self) -> None:
        super().setUp()
        self._tasa("5", desde=datetime(2020, 1, 1, tzinfo=timezone.utc))

    def _venta_pago(self, total, *, tarjeta, cuando=DIC, **kw):
        v = self._venta(total, cuando=cuando, **kw)
        v.pago_tarjeta = tarjeta
        self.s.flush()
        mov = mon.acreditar_cashback(self.s, libreta_venta=v, momento=cuando)
        return v, mov

    def _cambiar(self, v, tarjeta):
        _entry, reajuste = lib.cambiar_pago_tarjeta_y_monedero(self.s, v.id, tarjeta)
        return reajuste


class MitadConTarjetaTest(_Tarjeta):
    def test_club_con_tarjeta_gana_la_mitad(self):
        _v, mov = self._venta_pago("1484", tarjeta=True)
        self.assertEqual((mov.base_calculo, mov.tasa_snapshot, mov.monto), (D("1417.50"), D("2.50"), D("35.43")))
        self.assertIn("2.50%", mov.motivo)
        self.assertIn("(pago con tarjeta)", mov.motivo)

    def test_en_efectivo_no_cambia(self):
        _v, mov = self._venta_pago("1484", tarjeta=False)
        self.assertEqual((mov.base_calculo, mov.tasa_snapshot, mov.monto), (D("1484.00"), D("5.00"), D("74.20")))

    def test_venta_de_antes_del_cambio_se_queda_como_estaba(self):
        """Lo que le tocó a Graciela el 30-nov: 5 % sin comisión = $70.87."""
        _v, mov = self._venta_pago("1484", tarjeta=True, cuando=T0)
        self.assertEqual((mov.tasa_snapshot, mov.monto), (D("5.00"), D("70.87")))


class CorregirFormaDePagoTest(_Tarjeta):
    def test_de_efectivo_a_tarjeta_le_quita_la_diferencia(self):
        v, _ = self._venta_pago("1484", tarjeta=False)  # $74.20
        r = self._cambiar(v, True)
        self.assertEqual((r.antes, r.despues, r.diferencia, r.no_quitado), (D("74.20"), D("35.43"), D("-38.77"), D("0.00")))
        self.assertEqual(r.movimiento.tipo, mon.REVERSA_CASHBACK)
        self.assertEqual(r.movimiento.libreta_venta_id, v.id)
        self.assertEqual(self._disponible(momento=DIC), D("35.43"))
        self.assertEqual(mon.cashback_vigente_de_venta(self.s, v.id), D("35.43"))
        self.assertEqual(v.monto_neto, lib.neto_de_cobro(D("1484"), D("0"), True))

    def test_y_de_regreso_a_efectivo_se_lo_devuelve(self):
        v, original = self._venta_pago("1484", tarjeta=False)
        self._cambiar(v, True)
        r = self._cambiar(v, False)
        self.assertEqual((r.antes, r.despues, r.diferencia), (D("35.43"), D("74.20"), D("38.77")))
        self.assertEqual(r.movimiento.tipo, mon.CASHBACK)
        self.assertEqual(r.movimiento.movimiento_relacionado_id, original.id)
        self.assertEqual(r.movimiento.expira_at, original.expira_at)  # mismo vencimiento
        self.assertEqual(self._disponible(momento=DIC), D("74.20"))

    def test_lo_abonado_antes_del_cambio_se_respeta(self):
        """Daniel (2026-12-01): «la compra que generó ayer más monedero hay que
        respetarla». Una venta de antes del cambio conserva su abono aunque
        se le cambie la forma de pago (solo cambia el neto, como antes)."""
        v, mov = self._venta_pago("1484", tarjeta=True, cuando=T0)  # $70.87, como Graciela
        self.assertIsNone(self._cambiar(v, False))
        self.assertIsNone(self._cambiar(v, True))
        self.assertEqual(mon.cashback_vigente_de_venta(self.s, v.id), mov.monto)
        self.assertEqual(self._disponible(), D("70.87"))
        self.assertEqual(v.monto_neto, lib.neto_de_cobro(D("1484"), D("0"), True))

    def test_anular_despues_de_corregir_revierte_todo(self):
        v, _ = self._venta_pago("1484", tarjeta=False)
        self._cambiar(v, True)
        self._cambiar(v, False)
        mon.anular_operacion(self.s, v, usuario_id=self.admin.id, motivo="devolución", momento=DIC)
        self.assertEqual(self._disponible(momento=DIC), D("0.00"))

    def test_si_ya_lo_gasto_solo_quita_lo_que_queda(self):
        v, _ = self._venta_pago("1484", tarjeta=False)  # $74.20
        mon.canjear(self.s, libreta_venta=self._venta("70", monedero="70", cuando=DIC), monto="70", momento=DIC)
        r = self._cambiar(v, True)
        self.assertEqual((r.diferencia, r.no_quitado), (D("-4.20"), D("34.57")))
        self.assertEqual(self._disponible(momento=DIC), D("0.00"))  # nunca negativo
        texto = mon.texto_reajuste_pago(r)
        self.assertIn("-$4.20", texto)
        self.assertIn("$34.57", texto)

    def test_sin_cambio_de_bandera_no_mueve_el_monedero(self):
        v, _ = self._venta_pago("1484", tarjeta=True)
        self.assertIsNone(self._cambiar(v, True))
        self.assertEqual(self._disponible(momento=DIC), D("35.43"))

    def test_venta_anulada_no_se_reajusta(self):
        v, _ = self._venta_pago("1484", tarjeta=False)
        mon.anular_operacion(self.s, v, usuario_id=self.admin.id, motivo="devolución", momento=DIC)
        self.assertIsNone(self._cambiar(v, True))
        self.assertEqual(self._disponible(momento=DIC), D("0.00"))

    def test_textos(self):
        self.assertEqual(mon.texto_reajuste_pago(None), "")
        r = mon.ReajustePago(D("74.20"), D("35.43"), None)
        self.assertEqual(mon.texto_reajuste_pago(r), "Monedero de la clienta: -$38.77 (queda en $35.43).")
        r = mon.ReajustePago(D("35.43"), D("74.20"), None)
        self.assertEqual(mon.texto_reajuste_pago(r), "Monedero de la clienta: +$38.77 (queda en $74.20).")


class PagoConCambiosTest(_Tarjeta):
    """Hueco 6 (2026-12-02): una venta con cambios de prenda ya no cambia de
    forma de pago; el reajuste contaría otra vez el Monedero de lo devuelto."""

    def _cambio_de(self, v):
        c = self._venta("0", tipo="cambio", cuando=DIC)
        c.calculo = {"cambio": {"venta_id": v.id}}
        self.s.flush()
        return c

    def test_venta_con_cambios_no_cambia_de_pago(self):
        v, _mov = self._venta_pago("1000", tarjeta=False)
        self._cambio_de(v)
        antes = (v.pago_tarjeta, v.monto_neto, self._disponible(momento=DIC))
        with self.assertRaises(lib.PagoNoCambiable):
            self._cambiar(v, True)
        self.assertEqual((v.pago_tarjeta, v.monto_neto, self._disponible(momento=DIC)), antes)

    def test_dejarla_igual_no_truena(self):
        v, _mov = self._venta_pago("1000", tarjeta=False)
        self._cambio_de(v)
        self.assertIsNone(self._cambiar(v, False))

    def test_venta_sin_cambios_si_cambia(self):
        v, _mov = self._venta_pago("1000", tarjeta=False)
        self.assertIsNotNone(self._cambiar(v, True))
        self.assertTrue(v.pago_tarjeta)


class TransferenciaTest(_Tarjeta):
    """Transferencia (Dany, 2026-12-17): no paga comisión, así que gana el
    Monedero completo, como el efectivo."""

    def _a(self, v, forma):
        _entry, reajuste = lib.cambiar_forma_pago_y_monedero(self.s, v.id, forma)
        return reajuste

    def test_por_transferencia_gana_completo(self):
        v = self._venta("1484", cuando=DIC)
        v.pago_transferencia = True
        self.s.flush()
        mov = mon.acreditar_cashback(self.s, libreta_venta=v, momento=DIC)
        self.assertEqual((mov.base_calculo, mov.tasa_snapshot, mov.monto), (D("1484.00"), D("5.00"), D("74.20")))

    def test_de_efectivo_a_transferencia_no_mueve_el_monedero(self):
        v, _ = self._venta_pago("1484", tarjeta=False)
        self.assertIsNone(self._a(v, "transferencia"))
        self.assertTrue(v.pago_transferencia)
        self.assertFalse(v.pago_tarjeta)
        self.assertEqual(v.monto_neto, D("1484.00"))
        self.assertEqual(self._disponible(momento=DIC), D("74.20"))

    def test_de_tarjeta_a_transferencia_le_devuelve_la_mitad(self):
        v, _ = self._venta_pago("1484", tarjeta=True)  # $35.43
        r = self._a(v, "transferencia")
        self.assertEqual((r.antes, r.despues), (D("35.43"), D("74.20")))
        self.assertIn("pago con transferencia", r.movimiento.motivo)
        self.assertEqual((v.pago_tarjeta, v.pago_transferencia, v.monto_neto), (False, True, D("1484.00")))

    def test_de_transferencia_a_tarjeta_apaga_la_transferencia(self):
        v, _ = self._venta_pago("1484", tarjeta=False)
        self._a(v, "transferencia")
        self._a(v, "tarjeta")
        self.assertEqual((v.pago_tarjeta, v.pago_transferencia), (True, False))
        self.assertEqual(self._disponible(momento=DIC), D("35.43"))

    def test_forma_desconocida(self):
        v, _ = self._venta_pago("100", tarjeta=False)
        with self.assertRaises(ValueError):
            self._a(v, "cheque")

    def test_la_base_no_deja_las_dos(self):
        from sqlalchemy.exc import IntegrityError

        v, _ = self._venta_pago("100", tarjeta=True)
        v.pago_transferencia = True
        with self.assertRaises(IntegrityError):
            self.s.flush()
        self.s.rollback()
