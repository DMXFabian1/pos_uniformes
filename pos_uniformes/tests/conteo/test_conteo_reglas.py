"""Las reglas de los conteos viven en un solo lugar (`conteo_reglas`).

Paso 1 del camino B del rediseño de Conteos (2026-12-03): juntarlas sin
cambiar lo que hacen. Estas pruebas cuidan dos cosas:

- que los valores sigan siendo los que Daniel decidió, y
- que ningún módulo vuelva a escribir su propio número o su propia lista
  (los nombres de siempre deben ser **el mismo objeto** que el de las reglas,
  y en las pantallas no debe reaparecer un 7 suelto).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from pos_uniformes.services.inventario import conteo_reglas as reglas

RAIZ = Path(__file__).resolve().parents[2]


class ValoresTests(unittest.TestCase):
    def test_los_numeros_son_los_de_siempre(self) -> None:
        self.assertEqual(reglas.DIAS_VIGENCIA_DEFAULT, 90)
        self.assertEqual(reglas.DIAS_RECIEN_CONTADA, 14)
        self.assertEqual(reglas.DIAS_AVISO_YA_CONTADA, 7)
        self.assertEqual(reglas.DIAS_POR_VENCER, 7)
        self.assertEqual(reglas.DIAS_AVISO_VIEJO, 7)
        self.assertEqual(reglas.DIAS_BOTON_VIEJO, 14)
        self.assertEqual(reglas.DUENO_CODE, "VEND-1")
        self.assertEqual(reglas.ESCUELA_ID_BASICOS, 0)
        self.assertEqual(reglas.TIPOS_VIRTUALES, {"Pants 3pz", "Chamarra"})
        self.assertIn("ropa casual", reglas.CATEGORIAS_ROPA_NORMAL)
        self.assertNotIn("accesorio", reglas.CATEGORIAS_ROPA_NORMAL)  # plural, no singular

    def test_vence_el_mismo_dia_que_se_cumple_la_vigencia(self) -> None:
        self.assertTrue(reglas.requiere_conteo(None, 90))
        self.assertFalse(reglas.requiere_conteo(89, 90))
        self.assertTrue(reglas.requiere_conteo(90, 90))
        self.assertTrue(reglas.requiere_conteo(120, 90))

    def test_semaforo(self) -> None:
        self.assertEqual(reglas.semaforo(1, 0), reglas.ROJO)                       # en negativo
        self.assertEqual(reglas.semaforo(0, 5, nunca=5, tallas=5), reglas.ROJO)    # nunca contada
        self.assertEqual(reglas.semaforo(0, 3, nunca=3, tallas=5), reglas.AMBAR)   # a medias
        self.assertEqual(reglas.semaforo(0, 0, tallas=5), reglas.VERDE)


class UnSoloLugarTests(unittest.TestCase):
    """Los nombres de antes siguen existiendo, pero son los de las reglas."""

    def test_los_servicios_usan_las_reglas(self) -> None:
        from pos_uniformes.services.inventario import (
            conteo_jornada_service as jn,
            conteo_mapa_service as mapa,
            conteo_revision_vista_service as vista,
            conteo_service as cs,
        )

        self.assertIs(cs.DIAS_VIGENCIA_DEFAULT, reglas.DIAS_VIGENCIA_DEFAULT)
        self.assertIs(cs.ESCUELA_ID_BASICOS, reglas.ESCUELA_ID_BASICOS)
        self.assertIs(cs.NOMBRE_BASICOS, reglas.NOMBRE_BASICOS)
        self.assertIs(cs._TIPOS_VIRTUALES, reglas.TIPOS_VIRTUALES)
        self.assertIs(cs.CATEGORIAS_ROPA_NORMAL, reglas.CATEGORIAS_ROPA_NORMAL)
        self.assertIs(jn.DUENO_CODE, reglas.DUENO_CODE)
        self.assertIs(jn.DESCARTADA, reglas.DESCARTADA)
        self.assertIs(jn.DIAS_RECIEN_CONTADA, reglas.DIAS_RECIEN_CONTADA)
        self.assertIs(mapa.semaforo, reglas.semaforo)
        self.assertIs(mapa.AL_DIA, reglas.AL_DIA)
        self.assertIs(vista.DIAS_AVISO_VIEJO, reglas.DIAS_AVISO_VIEJO)
        self.assertIs(vista.DIAS_BOTON_VIEJO, reglas.DIAS_BOTON_VIEJO)

    def test_nadie_vuelve_a_definir_una_regla(self) -> None:
        """Ni `DIAS_... = 14` ni `DUENO_CODE = "VEND-1"` fuera de las reglas
        en los archivos de conteos (bodega tiene su propio DUENO_CODE y es otro dominio)."""
        archivos = [
            *RAIZ.glob("services/inventario/conteo_*.py"),
            *RAIZ.glob("ui/dialogs/conteo_*.py"),
            *RAIZ.glob("ui/helpers/conteo*.py"),
            RAIZ / "ui/kiosko/quote_satellite_conteos.py",
            RAIZ / "api/routers/conteos_movil.py",
        ]
        patron = re.compile(
            r"^(DIAS_VIGENCIA_DEFAULT|DIAS_RECIEN_CONTADA|DIAS_AVISO_VIEJO|DIAS_BOTON_VIEJO|"
            r"DIAS_POR_VENCER|DIAS_AVISO_YA_CONTADA|DUENO_CODE|ESCUELA_ID_BASICOS|"
            r"_?TIPOS_VIRTUALES|CATEGORIAS_ROPA_NORMAL)\s*=",
            re.MULTILINE,
        )
        for archivo in archivos:
            if archivo.name == "conteo_reglas.py":
                continue
            with self.subTest(archivo=archivo.name):
                self.assertIsNone(patron.search(archivo.read_text(encoding="utf-8")))

    def test_las_pantallas_no_traen_dias_sueltos(self) -> None:
        """Los «7 días» del calendario y del selector salen de las reglas."""
        sueltos = re.compile(r"dias(_para_vencer)?\s*(<|<=|>=|>)\s*\d+")
        for nombre in ("conteo_calendario_panel.py", "conteo_calendario_mes_panel.py", "conteo_jornada_dialogs.py"):
            with self.subTest(archivo=nombre):
                texto = (RAIZ / "ui/dialogs" / nombre).read_text(encoding="utf-8")
                self.assertEqual(sueltos.findall(texto), [])


if __name__ == "__main__":
    unittest.main()
