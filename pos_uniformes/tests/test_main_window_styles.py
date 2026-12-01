from __future__ import annotations

import unittest

from pos_uniformes.ui.styles.main_window_control_styles import (
    build_main_window_control_styles,
)
from pos_uniformes.ui.styles.main_window_hero_cashier_styles import (
    build_main_window_hero_cashier_styles,
)
from pos_uniformes.ui.styles.main_window_inventory_analytics_styles import (
    build_main_window_inventory_analytics_styles,
)
from pos_uniformes.ui.styles.main_window_styles import build_main_window_stylesheet


class MainWindowStylesTests(unittest.TestCase):
    def test_builds_main_window_stylesheet(self) -> None:
        stylesheet = build_main_window_stylesheet()

        self.assertIn("QMainWindow, QWidget", stylesheet)
        self.assertIn("#cashierFeedbackLabel[tone=\"warning\"]", stylesheet)
        self.assertNotIn("#quoteFormLabel", stylesheet)
        self.assertNotIn("#quoteDetailCard", stylesheet)
        self.assertIn("QPushButton#toolbarAccentButton", stylesheet)
        self.assertIn("#qrPreview", stylesheet)
        self.assertIn("#kpiCard[tone=\"warning\"]", stylesheet)

    def test_builds_control_style_section(self) -> None:
        stylesheet = build_main_window_control_styles()

        self.assertIn("QPushButton#inventoryActionButton", stylesheet)
        self.assertIn("QLineEdit, QComboBox, QSpinBox, QTextEdit", stylesheet)
        self.assertIn("#dataTable", stylesheet)
        self.assertIn("QComboBox QAbstractItemView::item:hover", stylesheet)
        self.assertIn("QMenu::item:selected", stylesheet)
        self.assertIn("QToolButton#secondaryButton", stylesheet)

    def test_builds_hero_cashier_style_section(self) -> None:
        stylesheet = build_main_window_hero_cashier_styles()

        self.assertIn("#heroPanel", stylesheet)
        self.assertIn("#cashierFeedbackLabel[tone=\"danger\"]", stylesheet)
        self.assertIn("#cashierTotalValue", stylesheet)
        self.assertIn("#cashierCartTable", stylesheet)

    def test_builds_inventory_analytics_style_section(self) -> None:
        stylesheet = build_main_window_inventory_analytics_styles()

        self.assertIn("#inventoryStatusBadge[tone=\"warning\"]", stylesheet)
        self.assertIn("#inventoryCounterChip", stylesheet)
        self.assertIn("#analyticsFlagCard[tone=\"positive\"]", stylesheet)


class TemaDeTemporadaTests(unittest.TestCase):
    """El POS se viste de la temporada como el kiosko: solo el encabezado y
    la pestaña marcada; los botones de acción no cambian (2026-12-01)."""

    def _tema(self):
        from pos_uniformes.services.calendario.temporada_service import Tema

        return Tema(
            nombre="Prueba", saludo="", emoji="", color="#2e7d5b",
            color_barra="#7a1a1e", color_barra_claro="#b3262c",
            color_barra_oscuro="#4f1013",
        )

    def test_sin_tema_quedan_los_colores_de_fabrica(self) -> None:
        hoja = build_main_window_stylesheet()
        self.assertIn("stop:0 #6b1f3a, stop:0.6 #a84f2d, stop:1 #c96a35", hoja)
        self.assertEqual(hoja, build_main_window_stylesheet(None))

    def test_con_tema_cambian_el_encabezado_y_la_pestana(self) -> None:
        hoja = build_main_window_stylesheet(self._tema())
        self.assertIn("stop:0 #4f1013, stop:0.6 #7a1a1e, stop:1 #b3262c", hoja)
        self.assertNotIn("stop:0 #6b1f3a", hoja)
        self.assertIn(
            "QTabBar::tab:selected {\n                background: #7a1a1e;", hoja
        )

    def test_con_tema_no_cambia_nada_mas(self) -> None:
        fabrica = build_main_window_stylesheet()
        vestida = build_main_window_stylesheet(self._tema())
        # Fuera del encabezado y la pestaña, la hoja es la misma renglón por renglón.
        distintos = [
            (a, b) for a, b in zip(fabrica.splitlines(), vestida.splitlines()) if a != b
        ]
        self.assertEqual(len(fabrica.splitlines()), len(vestida.splitlines()))
        self.assertEqual(len(distintos), 2, distintos)

    def test_tema_de_hoy_no_truena_si_falla_la_temporada(self) -> None:
        from unittest import mock

        from pos_uniformes.ui.styles.main_window_styles import tema_de_hoy

        with mock.patch(
            "pos_uniformes.services.calendario.temporada_service.tema_activo",
            side_effect=RuntimeError("sin red"),
        ):
            self.assertIsNone(tema_de_hoy())


if __name__ == "__main__":
    unittest.main()
