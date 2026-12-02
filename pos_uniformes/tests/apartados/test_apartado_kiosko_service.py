"""Encontrar, abonar y entregar un apartado desde el kiosko (entrega 2, 2026-12-01)."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import Categoria, EstadoApartado, Marca, Producto, Variante
from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.services.libreta import libreta_service as lib

UUID_A = "3f9a12bc-2222-4333-8444-555555555555"
UUID_B = "7c1d0e2f-2222-4333-8444-555555555555"
HORA = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)


class ApartadoKioskoTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.addCleanup(self.s.close)
        cat, marca = Categoria(nombre="Uniformes"), Marca(nombre="MAXIMODA")
        prod = Producto(nombre="Pants", nombre_base="Pants", categoria=cat, marca=marca)
        self.s.add_all([cat, marca, prod])
        self.s.flush()
        self.s.add(Variante(producto=prod, sku="PNT-10", talla="10", color="Azul", precio_venta=D("300"), stock_actual=5))
        self.s.flush()

    def _apartar(self, cliente, uuid, total="300", anticipo=None):
        entry = lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="apartado",
            items=[{"sku": "PNT-10", "nombre": "Pants deportivo", "talla": "10", "precio": total, "cantidad": 1}],
            monto_total=D(total), cliente=cliente, operacion_uuid=uuid, created_at=HORA,
        )
        if anticipo:
            self._abonar(anticipo, uuid, cliente=f"{cliente} · anticipo")
        return entry

    def _abonar(self, monto, uuid, cliente="x", tarjeta=False):
        return lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="abono", items=[],
            monto_total=D(monto), comisiones=0, cliente=cliente, created_at=HORA + timedelta(minutes=1),
            apartado_uuid=uuid, pago_tarjeta=tarjeta,
        )

    def test_por_folio_qr_y_corto(self):
        self._apartar("María López", UUID_A, anticipo="100")
        from pos_uniformes.services.ventas.folio_venta_service import codigo_qr

        for raw in (codigo_qr(UUID_A), "3F9A-12BC"):
            r = k.por_folio(self.s, raw)
            self.assertIsNotNone(r, raw)
            self.assertEqual(r.folio, "3F9A-12BC")
            self.assertEqual((r.total, r.abonado, r.saldo), (D("300.00"), D("100.00"), D("200.00")))
            self.assertEqual(r.piezas[0].nombre, "Pants deportivo")
            self.assertTrue(r.abonos[0].anticipo)
            self.assertTrue(r.se_puede_abonar)
            self.assertFalse(r.se_puede_entregar)

    def test_el_folio_de_una_venta_no_es_apartado(self):
        lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="venta",
            items=[{"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1}],
            monto_total=D("300"), operacion_uuid=UUID_B,
        )
        self.assertIsNone(k.por_folio(self.s, "7C1D-0E2F"))

    def test_buscar_por_nombre_sin_acentos_y_solo_abiertos(self):
        self._apartar("María López", UUID_A)
        self._apartar("Mario Pérez", UUID_B, anticipo="300")
        self.assertEqual([r.cliente for r in k.buscar_abiertos(self.s, "maria lopez")], ["María López"])
        self.assertEqual(len(k.buscar_abiertos(self.s, "mari")), 2)
        b = k.por_folio(self.s, "7C1D-0E2F")
        k.entregar(self.s, b.id, employee_code="vend-4", employee_name="Ana")
        self.assertEqual([r.cliente for r in k.buscar_abiertos(self.s, "mari")], ["María López"])

    def test_validar_abono(self):
        self._apartar("Ana", UUID_A, anticipo="100")
        r = k.por_folio(self.s, "3F9A-12BC")
        self.assertIsNone(k.validar_abono(r, D("200")))
        self.assertIn("no puede pasar", k.validar_abono(r, D("200.01")))
        self.assertIn("monto válido", k.validar_abono(r, D("0")))

    def test_con_abono_pendiente_se_ve_al_momento(self):
        self._apartar("Ana", UUID_A, anticipo="100")
        r = k.con_abono_pendiente(k.por_folio(self.s, "3F9A-12BC"), D("200"), tarjeta=True)
        self.assertEqual((r.saldo, r.estado), (D("0.00"), EstadoApartado.LIQUIDADO.value))
        self.assertTrue(r.se_puede_entregar)
        self.assertEqual(r.abonos[-1].forma, "Tarjeta")

    def test_entregar_solo_sin_saldo(self):
        self._apartar("Ana", UUID_A, anticipo="100")
        r = k.por_folio(self.s, "3F9A-12BC")
        with self.assertRaisesRegex(k.ApartadoError, "Todavía debe"):
            k.entregar(self.s, r.id, employee_code="VEND-4")
        self._abonar("200", UUID_A)
        hecho = k.entregar(self.s, r.id, employee_code="vend-4", employee_name="Ana Ruiz")
        self.assertEqual(hecho.estado, EstadoApartado.ENTREGADO.value)
        self.assertEqual(hecho.entrego, "Ana Ruiz")
        self.assertFalse(hecho.abierto)
        with self.assertRaisesRegex(k.ApartadoError, "ya se entregó"):
            k.entregar(self.s, r.id, employee_code="VEND-4")

    def test_vencido_y_dias(self):
        self._apartar("Ana", UUID_A)
        r = k.por_folio(self.s, "3F9A-12BC")
        self.assertFalse(r.vencido(date(2026, 12, 20)))
        self.assertTrue(r.vencido(date(2027, 1, 5)))
        self.assertEqual(r.dias_para_vencer(date(2026, 12, 21)), 10)


if __name__ == "__main__":
    unittest.main()
