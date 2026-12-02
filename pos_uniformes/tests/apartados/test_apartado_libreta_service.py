"""El apartado del kiosko con su ficha formal (2026-12-02).

Se anota por la Libreta (como el kiosko) en una base SQLite en memoria y se
revisa que el apartado formal nazca con su saldo, que el anticipo y los
abonos ligados lo bajen, que un abono sin liga se quede suelto como antes,
que las piezas no se descuenten dos veces y que borrar de la Libreta cierre
la ficha.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Apartado,
    ApartadoAbono,
    Categoria,
    EstadoApartado,
    Marca,
    MovimientoInventario,
    Producto,
    Variante,
)
from pos_uniformes.services.apartados import apartado_libreta_service as svc
from pos_uniformes.services.libreta import libreta_service as lib

UUID_APARTADO = "11111111-2222-4333-8444-555555555555"
HORA = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)


class ApartadoDesdeLibretaTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.addCleanup(self.s.close)
        cat = Categoria(nombre="Uniformes")
        marca = Marca(nombre="MAXIMODA")
        prod = Producto(nombre="Pants", nombre_base="Pants", categoria=cat, marca=marca)
        self.s.add_all([cat, marca, prod])
        self.s.flush()
        self.pants = Variante(producto=prod, sku="PNT-10", talla="10", color="Azul", precio_venta=D("300"), stock_actual=5)
        self.playera = Variante(producto=prod, sku="PLY-10", talla="10", color="Blanco", precio_venta=D("200"), stock_actual=5)
        self.s.add_all([self.pants, self.playera])
        self.s.flush()

    # ─── ayudantes ─────────────────────────────────────────────────────
    def _apartar(self, *, cliente="Maria Lopez", uuid=UUID_APARTADO, hora=HORA, items=None, plazo_dias=None):
        return lib.registrar_operacion(
            self.s, employee_code="vend-3", employee_name="Cristal", tipo="apartado",
            items=items or [
                {"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1},
                {"sku": "PLY-10", "nombre": "Playera", "precio": "200", "cantidad": 2},
            ],
            monto_total=D("700"), cliente=cliente, operacion_uuid=uuid, created_at=hora,
            plazo_dias=plazo_dias,
        )

    def _abonar(self, monto, *, cliente="Maria", apartado_uuid=None, hora=HORA, tarjeta=False):
        return lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="abono", items=[],
            monto_total=D(monto), comisiones=0, cliente=cliente, created_at=hora,
            pago_tarjeta=tarjeta, apartado_uuid=apartado_uuid,
        )

    def _ficha(self) -> Apartado:
        return self.s.scalar(select(Apartado))

    # ─── pruebas ───────────────────────────────────────────────────────
    def test_apartar_crea_la_ficha_con_saldo_y_vencimiento(self):
        entry = self._apartar()
        ap = self._ficha()
        self.assertEqual(ap.libreta_venta_id, entry.id)
        self.assertEqual(ap.folio, "APT11111111222243338444555555555555")
        self.assertEqual(ap.cliente_nombre, "Maria Lopez")
        self.assertEqual(ap.estado, EstadoApartado.ACTIVO)
        self.assertEqual(ap.total, D("700.00"))
        self.assertEqual(ap.saldo_pendiente, D("700.00"))
        self.assertEqual(ap.seller_employee_code, "VEND-3")
        self.assertIsNone(ap.usuario_id)
        vence = ap.fecha_compromiso if ap.fecha_compromiso.tzinfo else ap.fecha_compromiso.replace(tzinfo=timezone.utc)
        self.assertEqual(vence, HORA + timedelta(days=30))
        self.assertEqual(sorted((d.variante.sku, d.cantidad) for d in ap.detalles), [("PLY-10", 2), ("PNT-10", 1)])

    def test_plazo_elegido_en_temporada_mueve_el_vencimiento(self):
        self._apartar(plazo_dias=90)
        ap = self._ficha()
        vence = ap.fecha_compromiso if ap.fecha_compromiso.tzinfo else ap.fecha_compromiso.replace(tzinfo=timezone.utc)
        self.assertEqual(vence, HORA + timedelta(days=90))

    def test_la_cola_lleva_el_plazo_hasta_la_ficha(self):
        from pos_uniformes.services.libreta import libreta_local_queue_service as cola

        cola.registrar_entrada(self.s, {
            "employee_code": "VEND-3", "employee_name": "Cristal", "tipo": "apartado", "cliente": "Ana",
            "items": [{"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1}],
            "monto_total": "300", "operacion_uuid": UUID_APARTADO, "created_at": HORA.isoformat(),
            "plazo_dias": 60,
        })
        cola.registrar_entrada(self.s, {
            "employee_code": "VEND-3", "employee_name": "Cristal", "tipo": "abono", "cliente": "Ana · anticipo",
            "items": [], "monto_total": "100", "comisiones": 0, "created_at": HORA.isoformat(),
            "operacion_uuid": "99999999-2222-4333-8444-555555555555", "apartado_uuid": UUID_APARTADO,
        })
        ap = self._ficha()
        vence = ap.fecha_compromiso if ap.fecha_compromiso.tzinfo else ap.fecha_compromiso.replace(tzinfo=timezone.utc)
        self.assertEqual(vence, HORA + timedelta(days=60))
        self.assertEqual(ap.saldo_pendiente, D("200.00"))

    def test_las_piezas_se_descuentan_una_sola_vez(self):
        self._apartar()
        self.s.refresh(self.pants)
        self.s.refresh(self.playera)
        self.assertEqual(self.pants.stock_actual, 4)
        self.assertEqual(self.playera.stock_actual, 3)
        self.assertEqual(self.s.scalar(select(func.count(MovimientoInventario.id))), 2)

    def test_la_misma_talla_dos_veces_se_suma(self):
        self._apartar(items=[
            {"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1},
            {"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1},
        ])
        (detalle,) = self._ficha().detalles
        self.assertEqual((detalle.cantidad, detalle.subtotal_linea), (2, D("600.00")))

    def test_anticipo_y_abonos_ligados_bajan_el_saldo_hasta_liquidar(self):
        self._apartar()
        self._abonar("200", cliente="Maria Lopez · anticipo", apartado_uuid=UUID_APARTADO)
        ap = self._ficha()
        self.assertEqual(ap.saldo_pendiente, D("500.00"))
        self.assertEqual(ap.abonos[0].referencia, "ANTICIPO")

        self._abonar("300", apartado_uuid=UUID_APARTADO, hora=HORA + timedelta(days=5), tarjeta=True)
        self.assertEqual(ap.saldo_pendiente, D("200.00"))
        self.assertEqual(ap.estado, EstadoApartado.ACTIVO)
        tarjeta = self.s.scalar(select(ApartadoAbono).where(ApartadoAbono.metodo_pago == "Tarjeta"))
        self.assertEqual(tarjeta.monto_efectivo, D("0.00"))

        self._abonar("200", apartado_uuid=UUID_APARTADO, hora=HORA + timedelta(days=9))
        self.assertEqual(ap.saldo_pendiente, D("0.00"))
        self.assertEqual(ap.estado, EstadoApartado.LIQUIDADO)
        self.assertIsNotNone(ap.liquidado_at)

    def test_abono_sin_liga_se_queda_suelto_como_antes(self):
        self._apartar()
        entry = self._abonar("100", cliente="Maria")
        self.assertIsNotNone(entry.id)
        self.assertEqual(self.s.scalar(select(func.count(ApartadoAbono.id))), 0)
        self.assertEqual(self._ficha().saldo_pendiente, D("700.00"))

    def test_anticipo_sin_liga_de_la_cola_vieja_se_reconoce(self):
        self._apartar()
        self._abonar("200", cliente="Maria Lopez · anticipo", hora=HORA + timedelta(seconds=3))
        self.assertEqual(self._ficha().saldo_pendiente, D("500.00"))

    def test_anticipo_sin_liga_de_otro_dia_no_se_adivina(self):
        self._apartar()
        self._abonar("200", cliente="Maria Lopez · anticipo", hora=HORA + timedelta(hours=3))
        self.assertEqual(self._ficha().saldo_pendiente, D("700.00"))

    def test_es_idempotente(self):
        entry = self._apartar()
        abono = self._abonar("200", apartado_uuid=UUID_APARTADO)
        svc.crear_desde_libreta(self.s, entry)
        svc.abonar_desde_libreta(self.s, abono, apartado_uuid=UUID_APARTADO)
        self.assertEqual(self.s.scalar(select(func.count(Apartado.id))), 1)
        self.assertEqual(self.s.scalar(select(func.count(ApartadoAbono.id))), 1)
        self.assertEqual(self._ficha().saldo_pendiente, D("500.00"))

    def test_si_la_ficha_falla_la_libreta_se_anota_igual(self):
        from unittest.mock import patch

        with patch.object(svc, "crear_desde_libreta", side_effect=RuntimeError("falla")):
            entry = self._apartar()
        self.assertIsNotNone(entry.id)
        self.assertIsNone(self._ficha())

    def test_borrar_el_abono_de_la_libreta_regresa_el_saldo(self):
        self._apartar()
        abono = self._abonar("200", apartado_uuid=UUID_APARTADO)
        lib.eliminar_operacion(self.s, abono.id)
        self.s.flush()
        ap = self._ficha()
        self.assertEqual(ap.saldo_pendiente, D("700.00"))
        self.assertTrue(self.s.scalar(select(ApartadoAbono)).anulado)

    def test_borrar_el_apartado_de_la_libreta_cancela_la_ficha_y_regresa_piezas(self):
        entry = self._apartar()
        lib.eliminar_operacion(self.s, entry.id)
        self.s.flush()
        ap = self._ficha()
        self.assertEqual(ap.estado, EstadoApartado.CANCELADO)
        self.s.refresh(self.pants)
        self.assertEqual(self.pants.stock_actual, 5)

    def test_venta_normal_no_crea_ficha(self):
        lib.registrar_operacion(
            self.s, employee_code="VEND-3", employee_name="Cristal", tipo="venta",
            items=[{"sku": "PNT-10", "nombre": "Pants", "precio": "300", "cantidad": 1}],
            monto_total=D("300"),
        )
        self.assertIsNone(self._ficha())


if __name__ == "__main__":
    unittest.main()
