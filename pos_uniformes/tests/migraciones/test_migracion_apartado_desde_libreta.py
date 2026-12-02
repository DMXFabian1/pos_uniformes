"""Migración `b8e4f0a2c3d5` (apartado del kiosko con ficha formal, 2026-12-02).

En SQLite: el esquema de antes con lo mínimo que la migración toca. Sube,
revisa las columnas nuevas y que el usuario ya acepte vacío; baja y revisa
que solo se borraron las fichas que venían de la Libreta.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

_VERSIONES = Path(__file__).resolve().parents[2] / "migrations" / "versions"
REV = "b8e4f0a2c3d5"


def _modulo():
    ruta = next(_VERSIONES.glob(f"{REV}_*.py"))
    spec = importlib.util.spec_from_file_location("mig_apartado_desde_libreta", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MigracionSQLiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as conn:
            conn.execute(text("CREATE TABLE usuario (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE libreta_venta (id INTEGER PRIMARY KEY)"))
            conn.execute(text(
                "CREATE TABLE apartado (id INTEGER PRIMARY KEY, "
                "usuario_id INTEGER NOT NULL REFERENCES usuario(id), folio VARCHAR(40) NOT NULL)"))
            conn.execute(text(
                "CREATE TABLE apartado_abono (id INTEGER PRIMARY KEY, apartado_id INTEGER NOT NULL "
                "REFERENCES apartado(id) ON DELETE CASCADE, usuario_id INTEGER NOT NULL REFERENCES usuario(id), "
                "monto NUMERIC(12,2) NOT NULL)"))
            conn.execute(text("INSERT INTO usuario (id) VALUES (1)"))
            conn.execute(text("INSERT INTO libreta_venta (id) VALUES (10), (11)"))
            conn.execute(text("INSERT INTO apartado (id, usuario_id, folio) VALUES (1, 1, 'APT-001')"))
            conn.execute(text("INSERT INTO apartado_abono (id, apartado_id, usuario_id, monto) VALUES (1, 1, 1, 50)"))

    def _correr(self, accion: str) -> None:
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        mod = _modulo()
        with self.engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                getattr(mod, accion)()

    def _columnas(self, tabla: str) -> dict[str, dict]:
        return {c["name"]: c for c in inspect(self.engine).get_columns(tabla)}

    def test_upgrade_agrega_la_liga_y_downgrade_la_quita(self) -> None:
        self._correr("upgrade")
        for tabla in ("apartado", "apartado_abono"):
            cols = self._columnas(tabla)
            self.assertIn("libreta_venta_id", cols)
            self.assertTrue(cols["usuario_id"]["nullable"])
        with self.engine.begin() as conn:
            conn.execute(text("INSERT INTO apartado (id, usuario_id, folio, libreta_venta_id) VALUES (2, NULL, 'APTX', 10)"))
            conn.execute(text(
                "INSERT INTO apartado_abono (id, apartado_id, usuario_id, monto, libreta_venta_id) VALUES (2, 2, NULL, 20, 11)"))

        self._correr("downgrade")
        for tabla in ("apartado", "apartado_abono"):
            cols = self._columnas(tabla)
            self.assertNotIn("libreta_venta_id", cols)
            self.assertFalse(cols["usuario_id"]["nullable"])
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT folio FROM apartado")).scalars().all(), ["APT-001"])
            self.assertEqual(conn.execute(text("SELECT id FROM apartado_abono")).scalars().all(), [1])


if __name__ == "__main__":
    unittest.main()
