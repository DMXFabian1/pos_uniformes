"""El catálogo de cada 5 minutos ya no traba la venta (2026-12-06).

Revisión a fondo de la Venta rápida para Navidad. Cada 5 min el watchdog trae
el catálogo y la pantalla lo aplicaba: guardaba ~13 MB en disco, rehacía el
índice y repintaba el catálogo y el guiado, aunque nada hubiera cambiado y
aunque la empleada estuviera cobrando (~250 ms en la nube; 1–2 s en la PC de
la tienda). Ahora el disco va en el hilo de fondo, un catálogo igual no se
rehace, y el catálogo y el guiado se repintan solo a la vista o al entrar.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

_MOD = "pos_uniformes.ui.kiosko.quote_satellite_window"


class CatalogoSinTrabarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _ventana(self) -> QuoteSatelliteWindow:
        w = QuoteSatelliteWindow(user_id=1)
        w.offline_mode = False
        self.addCleanup(w.deleteLater)
        w.catalog_snapshot_rows = [{"sku": "SKU-1", "precio_venta": "100"}]
        w._rebuild_sku_index()
        w._catalogo_por_repintar = False
        return w

    def test_el_hilo_de_fondo_guarda_en_disco(self) -> None:
        w = self._ventana()
        nuevas = [{"sku": "SKU-1", "precio_venta": "120"}]
        links = [{"escuela": "X"}]
        with patch(f"{_MOD}.save_catalog_cache") as cat, patch(f"{_MOD}.save_school_links_cache") as esc:
            devuelto = w._catalogo_en_segundo_plano(nuevas, links)
        self.assertIs(devuelto, nuevas)
        cat.assert_called_once_with(nuevas)
        esc.assert_called_once_with(links)

    def test_catalogo_igual_no_se_rehace(self) -> None:
        w = self._ventana()
        actuales = w.catalog_snapshot_rows
        iguales = [dict(r) for r in actuales]
        with patch(f"{_MOD}.save_catalog_cache") as cat:
            devuelto = w._catalogo_en_segundo_plano(iguales, None)
        self.assertIs(devuelto, actuales)       # la MISMA lista: nada que rehacer
        cat.assert_not_called()
        with patch.object(w, "_rebuild_sku_index") as indice, \
             patch.object(w, "_refresh_catalog_browser") as catalogo:
            w._on_db_refresh_ready(devuelto, None)
        indice.assert_not_called()
        catalogo.assert_not_called()
        self.assertTrue(w._db_online)
        self.assertTrue(w.offline_banner.isHidden())

    def test_en_venta_rapida_no_se_repinta_el_catalogo_hasta_entrar(self) -> None:
        w = self._ventana()
        w._set_page("quicksale")
        nuevas = [{"sku": "SKU-2", "precio_venta": "90"}]
        with patch.object(w, "_refresh_catalog_browser") as catalogo, \
             patch.object(w, "_refresh_guided_browser") as guiado:
            w._on_db_refresh_ready(nuevas, None)
            catalogo.assert_not_called()
            guiado.assert_not_called()
            # El índice sí está al día: escanear encuentra la prenda nueva.
            self.assertIsNotNone(w._find_row_by_sku("SKU-2"))
            w._set_page("guided")
            catalogo.assert_called_once()
            guiado.assert_called_once()
            w._set_page("catalog")              # ya estaba al día: no se repite
            catalogo.assert_called_once()

    def test_en_la_pagina_del_catalogo_se_repinta_de_una(self) -> None:
        w = self._ventana()
        w._set_page("catalog")
        with patch.object(w, "_refresh_catalog_browser") as catalogo, \
             patch.object(w, "_refresh_guided_browser") as guiado:
            w._on_db_refresh_ready([{"sku": "SKU-3", "precio_venta": "80"}], None)
        catalogo.assert_called_once()
        guiado.assert_called_once()


if __name__ == "__main__":
    unittest.main()
