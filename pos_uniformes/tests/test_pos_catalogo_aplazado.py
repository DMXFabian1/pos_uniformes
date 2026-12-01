"""El ↻ del POS deja pendiente el catálogo oculto y lo rehace al leerlo (2026-12-01).

El catálogo es una pestaña oculta desde que se mudó al kiosko, pero acciones de
Inventario (ficha, editar, activar, borrar…) leen sus datos. El ↻ ya no lo rehace;
lo marca pendiente y se rehace, una sola vez, justo antes de que algo lo lea.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QTableWidgetItem

from pos_uniformes.ui.pos import main_window as mw
from pos_uniformes.ui.helpers.refresco_pendiente import RefrescosPendientes
from pos_uniformes.ui.pos.main_window import MainWindow


class RefrescosPendientesTests(unittest.TestCase):
    def test_marcar_tomar_y_quitar(self) -> None:
        p = RefrescosPendientes()
        self.assertFalse(p.esta_pendiente("catalogo"))
        p.marcar("catalogo")
        self.assertTrue(p.esta_pendiente("catalogo"))
        self.assertTrue(p.tomar("catalogo"))
        self.assertFalse(p.tomar("catalogo"))
        p.marcar("catalogo")
        p.quitar("catalogo")
        self.assertFalse(p.esta_pendiente("catalogo"))


class CatalogoAplazadoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = MainWindow(user_id=1)
        self.addCleanup(self.window.deleteLater)

    def _selecciona_en_inventario(self, variante_id: int) -> None:
        w = self.window
        w.inventory_table.setRowCount(1)
        w.inventory_table.setColumnCount(1)
        item = QTableWidgetItem("SKU")
        item.setData(0x0100, variante_id)
        w.inventory_table.setItem(0, 0, item)
        w.inventory_table.setCurrentCell(0, 0)

    def test_el_refresco_no_rehace_el_catalogo_oculto(self) -> None:
        self.assertIn("Catálogo", mw.PESTANAS_MUDADAS_AL_KIOSKO)
        with patch.object(self.window, "_refresh_catalog") as refrescar:
            self.window.refresh_all()
        refrescar.assert_not_called()
        self.assertTrue(self.window._pendientes.esta_pendiente("catalogo"))

    def test_si_el_catalogo_se_ve_se_rehace_como_antes(self) -> None:
        with patch.object(mw, "PESTANAS_MUDADAS_AL_KIOSKO", ()), \
                patch.object(self.window, "_refresh_catalog") as refrescar:
            self.window.refresh_all()
        refrescar.assert_called_once()

    def test_leer_la_fila_rehace_el_catalogo_una_sola_vez(self) -> None:
        w = self.window
        w.refresh_all()
        self._selecciona_en_inventario(999_999)
        original = w._refresh_catalog
        with patch.object(w, "_refresh_catalog", side_effect=original) as refrescar:
            w._selected_catalog_row()
            w._selected_catalog_row()
        refrescar.assert_called_once()
        self.assertFalse(w._pendientes.esta_pendiente("catalogo"))

    def test_cada_lector_rehace_el_catalogo_pendiente(self) -> None:
        w = self.window
        lectores = {
            "_selected_catalog_row": lambda: w._selected_catalog_row(),
            "_select_catalog_variant": lambda: w._select_catalog_variant(999_999),
            "_restore_catalog_selection_after_mutation": lambda: w._restore_catalog_selection_after_mutation(999_999),
            "_handle_catalog_selection": lambda: w._handle_catalog_selection(),
        }
        for nombre, leer in lectores.items():
            with self.subTest(lector=nombre):
                w._pendientes.marcar("catalogo")
                # Como el de verdad: al refrescar deja de estar pendiente.
                with patch.object(
                    w, "_refresh_catalog", side_effect=lambda *a, **k: w._pendientes.quitar("catalogo")
                ) as refrescar:
                    leer()
                refrescar.assert_called_once()

    def test_la_ficha_de_inventario_rehace_el_catalogo_si_hay_talla_elegida(self) -> None:
        w = self.window
        w._pendientes.marcar("catalogo")
        with patch.object(w.inventory_variant_combo, "currentData", return_value=999_999), \
                patch.object(w, "_refresh_catalog") as refrescar:
            w._refresh_inventory_overview()
        refrescar.assert_called_once()

    def test_la_ficha_sin_talla_elegida_no_carga_el_catalogo(self) -> None:
        w = self.window
        w._pendientes.marcar("catalogo")
        with patch.object(w.inventory_variant_combo, "currentData", return_value=None), \
                patch.object(w, "_refresh_catalog") as refrescar:
            w._refresh_inventory_overview()
        refrescar.assert_not_called()

    def test_si_falla_al_rehacerlo_no_truena_y_sigue_pendiente(self) -> None:
        w = self.window
        w._pendientes.marcar("catalogo")
        w.catalog_filtered_rows = [{"variante_id": 1}]
        with patch.object(w, "_load_catalog_snapshot_rows", side_effect=RuntimeError("sin base")):
            w._asegura_catalogo()
        self.assertEqual(w.catalog_filtered_rows, [{"variante_id": 1}])
        self.assertIn("catálogo", w.status_label.text())
        self.assertTrue(w._pendientes.esta_pendiente("catalogo"))


if __name__ == "__main__":
    unittest.main()
