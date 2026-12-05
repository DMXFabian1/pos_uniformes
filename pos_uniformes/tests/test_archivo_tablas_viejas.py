"""Las 5 tablas en desuso se archivan, no se borran (Daniel, 2026-12-02).

`sesion_caja` y `movimiento_caja` (Caja antigua) y `importacion_catalogo`,
`importacion_catalogo_incidencia` y `producto_asset` (importación única del
Gestor viejo) pasan al esquema `archivo`. `importacion_catalogo_fila` se queda
porque el catálogo y el inventario leen su `producto_fallback`.
"""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

from pos_uniformes.database import models

RAIZ = Path(__file__).resolve().parents[1]
MIGRACION = RAIZ / "migrations" / "versions" / "d4a6c8e0f2b1_archivar_tablas_viejas.py"

ARCHIVADAS = {
    "sesion_caja",
    "movimiento_caja",
    "importacion_catalogo",
    "importacion_catalogo_incidencia",
    "producto_asset",
}


def _cargar_migracion():
    spec = importlib.util.spec_from_file_location("migracion_archivo", MIGRACION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _cuerpo(fuente: str, funcion: str) -> str:
    inicio = fuente.index(f"def {funcion}(")
    siguiente = fuente.find("\ndef ", inicio + 1)
    return fuente[inicio: siguiente if siguiente != -1 else len(fuente)]


class ModelosTests(unittest.TestCase):
    def test_el_programa_ya_no_conoce_las_tablas_archivadas(self) -> None:
        self.assertEqual(ARCHIVADAS & set(models.Base.metadata.tables), set())
        for clase in ("SesionCaja", "MovimientoCaja", "TipoMovimientoCaja", "ImportacionCatalogo",
                      "ImportacionCatalogoIncidencia", "ProductoAsset"):
            self.assertFalse(hasattr(models, clase), clase)

    def test_la_fila_de_importacion_sigue_y_sin_llave_a_la_archivada(self) -> None:
        tabla = models.Base.metadata.tables["importacion_catalogo_fila"]
        self.assertIn("producto_fallback", tabla.c)
        self.assertIn("importacion_id", tabla.c)
        self.assertEqual(tabla.c.importacion_id.foreign_keys, set())

    def test_ninguna_llave_apunta_a_una_tabla_archivada(self) -> None:
        for tabla in models.Base.metadata.tables.values():
            for fk in tabla.foreign_keys:
                self.assertNotIn(fk.target_fullname.split(".")[0], ARCHIVADAS, tabla.name)


class MigracionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.modulo = _cargar_migracion()
        self.fuente = MIGRACION.read_text(encoding="utf-8")

    def test_sigue_a_la_cabeza_anterior(self) -> None:
        self.assertEqual(self.modulo.revision, "d4a6c8e0f2b1")
        self.assertEqual(self.modulo.down_revision, "c9f1a3b5d7e2")

    def test_archiva_exactamente_las_cinco(self) -> None:
        self.assertEqual(set(self.modulo.TABLAS_ARCHIVADAS), ARCHIVADAS)
        self.assertNotIn("importacion_catalogo_fila", self.modulo.TABLAS_ARCHIVADAS)

    def test_el_upgrade_no_borra_datos(self) -> None:
        upgrade = _cuerpo(self.fuente, "upgrade").upper()
        for peligro in ("DROP TABLE", "DROP SCHEMA", "TRUNCATE", "DELETE FROM", "DROP_TABLE"):
            self.assertNotIn(peligro, upgrade)
        self.assertIn("SET SCHEMA", upgrade)

    def test_el_downgrade_regresa_todo_a_public(self) -> None:
        downgrade = _cuerpo(self.fuente, "downgrade")
        self.assertRegex(downgrade, re.compile(r"SET SCHEMA public"))
        self.assertIn("ADD CONSTRAINT", downgrade)
        self.assertIn("RESTRICT", downgrade)  # no se lleva nada más del esquema

    def test_no_parte_la_cadena(self) -> None:
        # Antes decía «es la única cabeza»; dejó de serlo con el Centro de
        # WhatsApp (e8c2a4f6b1d3, 2026-12-04). Lo que importa es que la cadena
        # no se parta: a lo más una migración la sigue, y ella sigue a c9f1a3b5d7e2.
        versiones = RAIZ / "migrations" / "versions"
        bajadas: list[str] = []
        for archivo in versiones.glob("*.py"):
            texto = archivo.read_text(encoding="utf-8")
            m = re.search(r"^down_revision[^=]*=\s*(.+)$", texto, re.M)
            if m:
                bajadas.extend(re.findall(r"[\"'](\w+)[\"']", m.group(1)))
        self.assertLessEqual(bajadas.count("d4a6c8e0f2b1"), 1)
        self.assertIn("c9f1a3b5d7e2", bajadas)


if __name__ == "__main__":
    unittest.main()
