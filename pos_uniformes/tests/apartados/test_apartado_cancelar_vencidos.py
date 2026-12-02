"""Entrega 3 (2026-12-02): apartados vencidos y cancelar regresando las piezas."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Categoria,
    EstadoApartado,
    Marca,
    MovimientoInventario,
    Producto,
    Variante,
)
from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.services.libreta import libreta_service as lib

UUID_A = "3f9a12bc-2222-4333-8444-555555555555"
UUID_B = "7c1d0e2f-2222-4333-8444-555555555555"
UUID_C = "9e8d7c6b-2222-4333-8444-555555555555"
HORA = datetime(2026, 11, 1, 17, 0, tzinfo=timezone.utc)
# Plazo de 30 días: los de HORA vencen el 1 de diciembre.
DESPUES = date(2026, 12, 5)
ANTES = date(2026, 11, 20)


class CancelarYVencidosTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.addCleanup(self.s.close)
        cat, marca = Categoria(nombre="Uniformes"), Marca(nombre="MAXIMODA")
        prod = Producto(nombre="Pants", nombre_base="Pants", categoria=cat, marca=marca)
        self.s.add_all([cat, marca, prod])
        self.s.flush()
        self.variante = Variante(producto=prod, sku="PNT-10", talla="10", color="Azul", precio_venta=D("300"), stock_actual=5)
        self.s.add(self.variante)
        self.s.flush()

    def _apartar(self, cliente, uuid, *, cantidad=1, anticipo=None, cuando=HORA):
        entry = lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="apartado",
            items=[{"sku": "PNT-10", "nombre": "Pants", "talla": "10", "precio": "300", "cantidad": cantidad}],
            monto_total=D(300 * cantidad), cliente=cliente, operacion_uuid=uuid, created_at=cuando,
        )
        if anticipo:
            lib.registrar_operacion(
                self.s, employee_code="VEND-3", employee_name="Cristal", tipo="abono", items=[],
                monto_total=D(anticipo), comisiones=0, cliente=f"{cliente} · anticipo",
                created_at=cuando + timedelta(minutes=1), apartado_uuid=uuid,
            )
        return entry

    def _stock(self) -> int:
        self.s.refresh(self.variante)
        return int(self.variante.stock_actual)

    # ── vencidos ────────────────────────────────────────────────────────
    def test_vencidos_solo_los_que_pasaron_su_fecha_y_deben(self):
        self._apartar("Ana Ruiz", UUID_A, anticipo="100")                       # vencido
        self._apartar("Beto Díaz", UUID_B, anticipo="300")                      # liquidado: no cuenta
        self._apartar("Caro Gil", UUID_C, cuando=datetime(2026, 11, 30, 17, tzinfo=timezone.utc))  # aún no vence
        vencidos = k.buscar_abiertos(self.s, solo_vencidos=True, hoy=DESPUES)
        self.assertEqual([r.cliente for r in vencidos], ["Ana Ruiz"])
        self.assertEqual(k.contar_vencidos(self.s, hoy=DESPUES), 1)
        self.assertEqual(k.contar_vencidos(self.s, hoy=ANTES), 0)
        # El buscador normal sigue enseñando los tres abiertos.
        self.assertEqual(len(k.buscar_abiertos(self.s)), 3)

    def test_vencidos_tambien_filtra_por_nombre(self):
        self._apartar("Ana Ruiz", UUID_A)
        self._apartar("Beto Díaz", UUID_B)
        self.assertEqual([r.cliente for r in k.buscar_abiertos(self.s, "beto", solo_vencidos=True, hoy=DESPUES)], ["Beto Díaz"])

    # ── cancelar ────────────────────────────────────────────────────────
    def test_cancelar_regresa_las_piezas_y_no_toca_el_dinero(self):
        self._apartar("Ana Ruiz", UUID_A, cantidad=2, anticipo="150")
        self.assertEqual(self._stock(), 3)
        r = k.por_folio(self.s, "3F9A-12BC")
        hecho = k.cancelar(self.s, r.id, employee_code="vend-4", employee_name="Lupita", hoy=DESPUES)
        self.assertEqual(hecho.estado, EstadoApartado.CANCELADO.value)
        self.assertEqual(hecho.abonado, D("150.00"))
        self.assertEqual(self._stock(), 5)
        refs = self.s.scalars(select(MovimientoInventario.referencia)).all()
        self.assertIn(f"libreta:{self._libreta_id(UUID_A)}:cancelada", refs)
        from pos_uniformes.database.models import Apartado

        nota = self.s.get(Apartado, r.id).observacion
        self.assertIn("Lupita", nota)
        self.assertIn("vencido", nota)
        self.assertIn("no se reembolsa", nota)

    def _libreta_id(self, uuid):
        from pos_uniformes.database.models import LibretaVenta

        return self.s.scalar(select(LibretaVenta.id).where(LibretaVenta.operacion_uuid == uuid))

    def test_cancelar_y_luego_borrar_de_la_libreta_no_regresa_dos_veces(self):
        entry = self._apartar("Ana Ruiz", UUID_A, cantidad=2)
        r = k.por_folio(self.s, "3F9A-12BC")
        k.cancelar(self.s, r.id, employee_code="VEND-4")
        self.assertEqual(self._stock(), 5)
        self.assertEqual(lib.devolver_stock(self.s, entry), 0)
        self.assertEqual(self._stock(), 5)

    def test_borrar_dos_veces_tampoco_regresa_doble(self):
        entry = lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="venta",
            items=[{"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1}],
            monto_total=D("300"), operacion_uuid=UUID_B,
        )
        self.assertEqual(self._stock(), 4)
        self.assertEqual(lib.devolver_stock(self.s, entry), 1)
        self.assertEqual(lib.devolver_stock(self.s, entry), 0)
        self.assertEqual(self._stock(), 5)

    def test_no_se_cancela_lo_entregado_ni_dos_veces(self):
        self._apartar("Ana Ruiz", UUID_A, anticipo="300")
        self._apartar("Beto Díaz", UUID_B)
        a = k.por_folio(self.s, "3F9A-12BC")
        b = k.por_folio(self.s, "7C1D-0E2F")
        k.entregar(self.s, a.id, employee_code="VEND-4")
        with self.assertRaisesRegex(k.ApartadoError, "entregó"):
            k.cancelar(self.s, a.id, employee_code="VEND-4")
        k.cancelar(self.s, b.id, employee_code="VEND-4")
        with self.assertRaisesRegex(k.ApartadoError, "ya estaba cancelado"):
            k.cancelar(self.s, b.id, employee_code="VEND-4")
        self.assertEqual(k.buscar_abiertos(self.s), [])

    def test_motivo_desconocido_no_se_acepta(self):
        entry = self._apartar("Ana Ruiz", UUID_A)
        with self.assertRaises(ValueError):
            lib.devolver_stock(self.s, entry, motivo="otro")


if __name__ == "__main__":
    unittest.main()
