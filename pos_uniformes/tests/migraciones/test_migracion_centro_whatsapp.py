"""Migración `e8c2a4f6b1d3` (Centro de WhatsApp, 2026-12-04).

En SQLite (siempre corre): se arma `cliente` y `usuario` como estaban, se
corre `upgrade()` y se revisa que las clientas queden «sí reciben» (baja
vacía) y que existan las tablas nuevas, vacías; `downgrade()` las quita sin
tocar a las clientas. No se aplica en ninguna base real.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from pos_uniformes.database import models

_VERSIONES = Path(__file__).resolve().parents[2] / "migrations" / "versions"
REV = "e8c2a4f6b1d3"
COLUMNAS = {"whatsapp_baja_en", "whatsapp_baja_motivo"}
TABLAS = {"whatsapp_campana", "whatsapp_mensaje"}


def _modulo():
    ruta = next(_VERSIONES.glob(f"{REV}_*.py"))
    spec = importlib.util.spec_from_file_location("mig_centro_whatsapp", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MigracionCentroWhatsappTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as conn:
            conn.execute(text("CREATE TABLE usuario (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE cliente (id INTEGER PRIMARY KEY, nombre VARCHAR(150))"))
            for i in (1, 2):
                conn.execute(text("INSERT INTO cliente (id, nombre) VALUES (:i, 'Clienta')"), {"i": i})

    def _correr(self, accion: str) -> None:
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        mod = _modulo()
        with self.engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                getattr(mod, accion)()

    def test_revision_sigue_a_la_cabeza_anterior(self) -> None:
        self.assertEqual(_modulo().down_revision, "d4a6c8e0f2b1")

    def test_upgrade_agrega_vacio_y_downgrade_quita(self) -> None:
        self._correr("upgrade")
        insp = inspect(self.engine)
        self.assertTrue(COLUMNAS <= {c["name"] for c in insp.get_columns("cliente")})
        self.assertTrue(TABLAS <= set(insp.get_table_names()))
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text(
                "SELECT count(*) FROM cliente WHERE whatsapp_baja_en IS NULL")).scalar_one(), 2)
            self.assertEqual(conn.execute(text("SELECT count(*) FROM whatsapp_mensaje")).scalar_one(), 0)
        self._correr("downgrade")
        insp = inspect(self.engine)
        self.assertFalse(COLUMNAS & {c["name"] for c in insp.get_columns("cliente")})
        self.assertFalse(TABLAS & set(insp.get_table_names()))
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT count(*) FROM cliente")).scalar_one(), 2)

    def test_columnas_iguales_al_modelo(self) -> None:
        self._correr("upgrade")
        insp = inspect(self.engine)
        for tabla in TABLAS:
            en_base = {c["name"] for c in insp.get_columns(tabla)}
            en_modelo = set(models.Base.metadata.tables[tabla].columns.keys())
            self.assertEqual(en_base, en_modelo, tabla)


if __name__ == "__main__":
    unittest.main()
