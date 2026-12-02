"""Revisión diaria del libro del Monedero (2026-12-02).

Daniel, «vamos a lo seguro»: una vez al día se comprueba que el libro
cuadre; si no, aviso por Telegram. Solo lee. Aquí se daña el libro a
propósito (en SQLite, sin los triggers de la caja) para ver que lo detecta,
y que con el libro sano no dice nada.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

from pos_uniformes.database.models import MonederoAplicacion
from pos_uniformes.services import alertas_service as al
from pos_uniformes.services.fidelizacion import monedero_revision_service as rev
from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.tests.fidelizacion.test_monedero_service import T0, _Base

D = Decimal


class RevisarLibroTest(_Base):
    def setUp(self) -> None:
        super().setUp()
        self._tasa("10")
        _v, self.abono_ana = self._cashback("1000")                 # Ana: $100
        _v, self.abono_bea = self._cashback("500", cliente=self.otro)  # Bea: $50
        self.canje = mon.canjear(
            self.s, libreta_venta=self._venta("30"), monto="30", momento=T0 + timedelta(minutes=1)
        )
        mon.ajustar(self.s, cliente_id=self.otro.id, monto="-5", motivo="x", usuario_id=self.admin.id, momento=T0)
        mon.procesar_vencimientos(self.s, mon.vencimiento_de(T0) + timedelta(days=1))

    def test_libro_sano_no_tiene_descuadres(self):
        self.assertEqual(rev.revisar_libro(self.s), [])
        self.assertEqual(rev.texto_aviso([]), "")

    def test_cargo_que_consumio_de_mas_y_abono_sobregirado(self):
        # Alguien edita a mano la aplicación del canje de $30 a $130: el canje
        # consume de más y el abono de Ana (de $100) queda sobregirado.
        from sqlalchemy import select

        aplic = self.s.scalars(select(MonederoAplicacion).where(MonederoAplicacion.debito_id == self.canje.id)).one()
        aplic.monto = D("130")
        self.s.flush()
        tipos = sorted(d.tipo for d in rev.revisar_libro(self.s))
        self.assertEqual(tipos, ["abono", "cargo"])

    def test_aplicacion_cruzada_entre_monederos(self):
        # El canje de Ana toma $1 del abono de Bea (además consume de más).
        self.s.add(MonederoAplicacion(debito_id=self.canje.id, credito_id=self.abono_bea.id, monto=D("1")))
        self.s.flush()
        tipos = {d.tipo for d in rev.revisar_libro(self.s)}
        self.assertIn("aplicacion", tipos)

    def test_texto_del_aviso_es_corto(self):
        ds = [rev.Descuadre("cargo", i, 1, f"detalle {i}") for i in range(8)]
        texto = rev.texto_aviso(ds)
        self.assertIn("8 descuadres en 1 monedero.", texto)
        self.assertIn("… y 3 más.", texto)
        self.assertEqual(texto.count("• Movimiento"), rev.EJEMPLOS)


class AvisoDiarioTest(unittest.TestCase):
    def setUp(self) -> None:
        al._ultima_revision_libro = None
        self.addCleanup(setattr, al, "_ultima_revision_libro", None)
        self.s = MagicMock()
        self.enviar = MagicMock()

    def _vuelta(self, hoy, descuadres):
        with patch.object(rev, "revisar_libro", return_value=descuadres) as rl, \
             patch.object(al, "encolar", return_value=True) as enc, \
             patch.object(al, "enviar_pendientes", return_value=1):
            al._revision_libro_monedero(self.s, self.enviar, hoy=hoy)
        return rl, enc

    def test_avisa_si_no_cuadra(self):
        _rl, enc = self._vuelta(date(2026, 12, 3), [rev.Descuadre("cargo", 7, 1, "x")])
        self.assertIn("1 descuadre en 1 monedero", enc.call_args.args[1])

    def test_libro_sano_no_avisa(self):
        _rl, enc = self._vuelta(date(2026, 12, 3), [])
        enc.assert_not_called()

    def test_una_vez_al_dia(self):
        self._vuelta(date(2026, 12, 3), [])
        rl, _ = self._vuelta(date(2026, 12, 3), [])
        rl.assert_not_called()
        rl, _ = self._vuelta(date(2026, 12, 4), [])
        rl.assert_called_once()

    def test_si_falla_no_tumba_la_vuelta(self):
        with patch.object(rev, "revisar_libro", side_effect=RuntimeError("x")):
            self.assertEqual(al._revision_libro_monedero(self.s, self.enviar, hoy=date(2026, 12, 3)), 0)
        self.s.rollback.assert_called_once()
