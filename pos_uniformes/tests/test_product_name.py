from __future__ import annotations

import unittest

from pos_uniformes.utils.product_name import sanitize_product_display_name


class ProductNameUtilsTests(unittest.TestCase):
    def test_sanitize_product_display_name_removes_legacy_duplicate_suffix(self) -> None:
        self.assertEqual(
            sanitize_product_display_name("Playera Deportiva | Patria | Deportivo | Playera #4"),
            "Playera Deportiva | Patria | Deportivo | Playera",
        )

    def test_sanitize_product_display_name_keeps_normal_names(self) -> None:
        self.assertEqual(
            sanitize_product_display_name("Playera Deportiva | Frida Kahlo | Deportivo | Playera"),
            "Playera Deportiva | Frida Kahlo | Deportivo | Playera",
        )


if __name__ == "__main__":
    unittest.main()
