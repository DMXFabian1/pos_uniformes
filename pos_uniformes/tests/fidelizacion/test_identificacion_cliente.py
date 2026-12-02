"""Cómo se identificó al cliente de la venta (2026-12-02, hueco 4 del Monedero).

Daniel, «vamos a lo seguro»: solo se GUARDA si el cliente se identificó con
su QR o por búsqueda; ninguna regla cambia. Se prueba que se guarda bien por
las tres vías (cola, venta con saldo, valor raro), la migración y el conteo
por empleada.
"""

from __future__ import annotations

import importlib.util
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import Cliente, LibretaVenta
from pos_uniformes.services.fidelizacion import identificacion_cliente_service as ident
from pos_uniformes.services.libreta import libreta_local_queue_service as cola
from pos_uniformes.services.libreta.libreta_service import normalizar_cliente_por

UTC = timezone.utc
T0 = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)


class NormalizarTest(unittest.TestCase):
    def test_valores(self):
        self.assertEqual(normalizar_cliente_por("qr", 1), "qr")
        self.assertEqual(normalizar_cliente_por(" Busqueda ", 1), "busqueda")
        self.assertIsNone(normalizar_cliente_por("otro", 1))   # no se inventa
        self.assertIsNone(normalizar_cliente_por(None, 1))
        self.assertIsNone(normalizar_cliente_por("qr", None))  # sin cliente, nada


class ColaTest(unittest.TestCase):
    def test_lo_que_mando_el_kiosko(self):
        self.assertEqual(cola._cliente_por_de({"cliente_id": 3, "cliente_por": "busqueda"}), "busqueda")

    def test_entrada_vieja_con_solo_el_codigo_fue_por_qr(self):
        self.assertEqual(cola._cliente_por_de({"cliente_codigo": "CLI-000007"}), "qr")

    def test_entrada_vieja_con_id_no_se_sabe(self):
        self.assertIsNone(cola._cliente_por_de({"cliente_id": 3, "cliente_codigo": "CLI-000003"}))


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.ana = Cliente(codigo_cliente="CLI-000001", nombre="Ana")
        self.bea = Cliente(codigo_cliente="CLI-000002", nombre="Bea")
        self.s.add_all([self.ana, self.bea])
        self.s.flush()

    def _venta(self, empleada, cliente, por, cuando=T0):
        v = LibretaVenta(
            employee_code=empleada, employee_name=empleada, tipo="venta",
            monto_total=Decimal("100"), monto_neto=Decimal("100"), monto_monedero=Decimal("0"),
            cliente_id=cliente.id if cliente else None, cliente_por=por,
            operacion_uuid=str(uuid.uuid4()), created_at=cuando, detalle=[],
        )
        self.s.add(v)
        self.s.flush()
        return v


class PorEmpleadaTest(_Base):
    def test_cuenta_por_empleada_y_ordena_por_busqueda(self):
        self._venta("VEND-1", self.ana, "qr")
        self._venta("VEND-1", self.bea, "qr")
        self._venta("VEND-2", self.ana, "busqueda")
        self._venta("VEND-2", self.ana, "busqueda")
        self._venta("VEND-2", self.ana, None)                       # venta de antes
        self._venta("VEND-2", None, None)                           # sin cliente: no cuenta
        self._venta("VEND-1", self.ana, "qr", T0 - timedelta(days=9))  # fuera del rango
        filas = ident.por_empleada(self.s, T0 - timedelta(days=1), T0 + timedelta(days=1))
        self.assertEqual([f.employee_code for f in filas], ["VEND-2", "VEND-1"])
        v2, v1 = filas
        self.assertEqual((v2.por_qr, v2.por_busqueda, v2.sin_dato, v2.clientes_distintos), (0, 2, 1, 1))
        self.assertEqual((v1.por_qr, v1.por_busqueda, v1.total, v1.clientes_distintos), (2, 0, 2, 2))


class RegistrarOperacionTest(_Base):
    def test_se_guarda_al_anotar_la_venta(self):
        from pos_uniformes.services.libreta.libreta_service import registrar_operacion

        v = registrar_operacion(
            self.s, employee_code="VEND-1", employee_name="Fanny", tipo="apartado", items=[],
            monto_total=Decimal("100"), cliente_id=self.ana.id, cliente_por="busqueda",
            acreditar_cashback=False,
        )
        self.assertEqual(v.cliente_por, "busqueda")


class MigracionTest(unittest.TestCase):
    def test_upgrade_y_downgrade(self):
        ruta = next((Path(__file__).resolve().parents[2] / "migrations" / "versions").glob("c9f1a3b5d7e2_*.py"))
        spec = importlib.util.spec_from_file_location("mig_cliente_por", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE libreta_venta (id INTEGER PRIMARY KEY)"))
            conn.execute(text("INSERT INTO libreta_venta (id) VALUES (1)"))

        def correr(accion):
            from alembic.migration import MigrationContext
            from alembic.operations import Operations

            with engine.begin() as conn:
                with Operations.context(MigrationContext.configure(conn)):
                    getattr(mod, accion)()

        correr("upgrade")
        cols = {c["name"]: c for c in inspect(engine).get_columns("libreta_venta")}
        self.assertTrue(cols["cliente_por"]["nullable"])
        with engine.connect() as conn:
            self.assertIsNone(conn.execute(text("SELECT cliente_por FROM libreta_venta")).scalar())
        correr("downgrade")
        self.assertNotIn("cliente_por", {c["name"] for c in inspect(engine).get_columns("libreta_venta")})
