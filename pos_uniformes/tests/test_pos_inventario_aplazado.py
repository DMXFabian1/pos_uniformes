"""El ↻ del POS deja pendiente Inventario si no está a la vista (2026-12-01).

Sus listas de ~5,000 tallas, su ficha y su tabla se rehacen al abrir la
pestaña, o antes si algo refresca su tabla directo (Bodega, Panel Uniformes).
Si Inventario está a la vista, el ↻ lo rehace como siempre y en el mismo orden.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.pos.main_window import MainWindow


def _ir_a(window: MainWindow, nombre: str) -> None:
    for i in range(window.tabs.count()):
        if window.tabs.tabText(i).strip() == nombre:
            window.tabs.setCurrentIndex(i)
            return
    raise AssertionError(nombre)


class InventarioAplazadoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = MainWindow(user_id=1)
        self.addCleanup(self.window.deleteLater)

    def _espias(self):
        w = self.window
        orden = Mock()
        parches = [
            patch.object(w, "_refresh_inventory_variant_combos", side_effect=lambda *a, **k: orden("listas")),
            patch.object(w, "_refresh_inventory_selection_panel", side_effect=lambda *a, **k: orden("ficha")),
        ]
        original_tabla = w._refresh_inventory_table

        def tabla(*a, **k):
            orden("tabla")
            return original_tabla(*a, **k)

        parches.append(patch.object(w, "_refresh_inventory_table", side_effect=tabla))
        for p in parches:
            p.start()
            self.addCleanup(p.stop)
        return orden

    def _llamadas(self, orden: Mock) -> list[str]:
        return [c.args[0] for c in orden.call_args_list]

    def test_al_abrir_el_pos_inventario_queda_pendiente(self) -> None:
        self.assertNotEqual(self.window.tabs.tabText(self.window.tabs.currentIndex()).strip(), "Inventario")
        self.assertTrue(self.window._pendientes.esta_pendiente("inventario"))

    def test_en_resumen_el_refresco_no_rehace_inventario(self) -> None:
        _ir_a(self.window, "Resumen")
        orden = self._espias()
        self.window.refresh_all()
        self.assertEqual(self._llamadas(orden), [])
        self.assertTrue(self.window._pendientes.esta_pendiente("inventario"))

    def test_en_inventario_el_refresco_lo_rehace_en_el_orden_de_siempre(self) -> None:
        _ir_a(self.window, "Inventario")
        orden = self._espias()
        self.window.refresh_all()
        self.assertEqual(self._llamadas(orden), ["listas", "ficha", "tabla"])
        self.assertFalse(self.window._pendientes.esta_pendiente("inventario"))

    def test_abrir_inventario_rehace_lo_pendiente_una_vez(self) -> None:
        _ir_a(self.window, "Resumen")
        self.window.refresh_all()
        orden = self._espias()
        _ir_a(self.window, "Inventario")
        self.assertEqual(self._llamadas(orden), ["tabla", "listas", "ficha"])
        self.assertFalse(self.window._pendientes.esta_pendiente("inventario"))
        _ir_a(self.window, "Resumen")
        _ir_a(self.window, "Inventario")
        self.assertEqual(self._llamadas(orden), ["tabla", "listas", "ficha"])

    def test_refrescar_la_tabla_directo_rehace_antes_sus_listas(self) -> None:
        _ir_a(self.window, "Resumen")
        self.window.refresh_all()
        orden = self._espias()
        self.window._refresh_inventory_table()  # como Bodega o Panel Uniformes
        self.assertEqual(self._llamadas(orden), ["tabla", "listas", "ficha"])
        self.window._refresh_inventory_table()
        self.assertEqual(self._llamadas(orden), ["tabla", "listas", "ficha", "tabla"])

    def test_las_listas_de_tallas_salen_igual_que_antes(self) -> None:
        w = self.window
        _ir_a(w, "Inventario")
        w.refresh_all()
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.database.models import Variante
        from sqlalchemy import func, select

        with get_session() as s:
            total = s.scalar(select(func.count()).select_from(Variante))
            activas = s.scalar(select(func.count()).select_from(Variante).where(Variante.activo.is_(True)))
        self.assertEqual(w.inventory_variant_combo.count(), total)
        self.assertEqual(w.purchase_variant_combo.count(), activas)

    def test_si_falla_al_abrir_inventario_no_truena(self) -> None:
        _ir_a(self.window, "Resumen")
        self.window.refresh_all()
        with patch.object(self.window, "_load_inventory_snapshot_rows", side_effect=RuntimeError("sin base")):
            _ir_a(self.window, "Inventario")
        self.assertIn("inventario", self.window.status_label.text())


if __name__ == "__main__":
    unittest.main()
