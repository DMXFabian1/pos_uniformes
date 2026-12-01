"""Piezas de pantalla del kiosko movidas a ui/helpers/satelite_pantalla_helper.py."""

from __future__ import annotations

import unittest
from pathlib import Path

from pos_uniformes.ui.helpers import satelite_pantalla_helper as pantalla
from pos_uniformes.ui.kiosko import quote_satellite_window as ventana

_RAIZ = Path(__file__).resolve().parents[1]


class AssetsDelKioskoTests(unittest.TestCase):
    def test_los_assets_siguen_en_la_misma_carpeta(self) -> None:
        # Al pasar de ui/ a ui/helpers/ el archivo sube un nivel más.
        self.assertEqual(pantalla._asset_path("x.png"), _RAIZ / "assets" / "x.png")
        self.assertTrue(pantalla._asset_path("").is_dir())

    def test_la_ventana_usa_las_mismas_funciones(self) -> None:
        for nombre in ("_asset_path", "_icon_from_asset", "_scaled_asset_pixmap", "_table_item", "_clear_layout"):
            with self.subTest(nombre=nombre):
                self.assertIs(getattr(ventana, nombre), getattr(pantalla, nombre))


if __name__ == "__main__":
    unittest.main()
