"""La normalización con caché del flujo guiado da lo mismo que la original (2026-12-01)."""

from __future__ import annotations

import unittest
from decimal import Decimal

from pos_uniformes.ui.helpers import quote_guided_catalog_helper as helper
from pos_uniformes.utils.text_normalization import normalize_text_unicode


class NormalizaConCacheTests(unittest.TestCase):
    VALORES = [None, "", 0, 1, 1.0, True, False, Decimal("1.50"), "  Niño ", "DEPORTIVO",
               "Educación Física", "Ｆｕｌｌ", "Pañalero", "camisá", "General"]

    def test_da_lo_mismo_que_sin_cache(self) -> None:
        for _ in range(2):  # la segunda vuelta sale de la caché
            for valor in self.VALORES:
                with self.subTest(valor=valor):
                    self.assertEqual(helper._normalize_text(valor), normalize_text_unicode(valor))

    def test_valores_que_se_parecen_no_se_confunden(self) -> None:
        self.assertEqual(helper._normalize_text(1), "1")
        self.assertEqual(helper._normalize_text(1.0), "1.0")
        self.assertEqual(helper._normalize_text(True), "true")

    def test_la_cache_tiene_tope(self) -> None:
        self.assertEqual(helper._normalize_cached.cache_info().maxsize, 8192)


if __name__ == "__main__":
    unittest.main()
