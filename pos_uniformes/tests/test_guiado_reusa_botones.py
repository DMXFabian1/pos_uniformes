"""El flujo guiado reusa los botones de un paso cuando sus opciones no cambian (2026-12-01).

Un toque que solo cambia la selección ya no destruye y vuelve a crear los
mismos botones: solo marca el elegido. Si cambian las opciones, sí se rehacen.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow
from tests.kiosko.test_quote_guided_catalog_helper import _row


def _opcion(key: str, enabled: bool = True, group_label: str = "") -> SimpleNamespace:
    return SimpleNamespace(key=key, label=key, enabled=enabled, group_label=group_label)


class ReusaBotonesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = QuoteSatelliteWindow(user_id=1, offline_mode=True)
        self.addCleanup(self.window.deleteLater)

    def test_cuadricula_reusa_y_solo_marca_el_elegido(self) -> None:
        w = self.window
        opciones = (_opcion("Primaria"), _opcion("Secundaria"))
        primeros = w._rebuild_guided_option_grid(
            layout=w.guided_level_grid, options=opciones, selected_key="Primaria", click_handler=lambda _k: None)
        segundos = w._rebuild_guided_option_grid(
            layout=w.guided_level_grid, options=list(opciones), selected_key="Secundaria", click_handler=lambda _k: None)
        self.assertIs(primeros["Primaria"], segundos["Primaria"])
        self.assertFalse(segundos["Primaria"].isChecked())
        self.assertTrue(segundos["Secundaria"].isChecked())
        self.assertEqual(w.guided_level_grid.count(), 2)

    def test_cuadricula_se_rehace_si_cambian_las_opciones(self) -> None:
        w = self.window
        primeros = w._rebuild_guided_option_grid(
            layout=w.guided_level_grid, options=(_opcion("Primaria"),), selected_key="", click_handler=lambda _k: None)
        segundos = w._rebuild_guided_option_grid(
            layout=w.guided_level_grid, options=(_opcion("Primaria", enabled=False),), selected_key="",
            click_handler=lambda _k: None)
        self.assertIsNot(primeros["Primaria"], segundos["Primaria"])
        self.assertFalse(segundos["Primaria"].isEnabled())

    def test_fila_reusa_y_solo_marca_el_elegido(self) -> None:
        w = self.window
        opciones = (_opcion("DEPORTIVO"), _opcion("OFICIAL"))
        primeros = w._rebuild_guided_hrow(w.guided_gender_row, opciones, "DEPORTIVO", lambda _k: None)
        cuantos = w.guided_gender_row.count()
        segundos = w._rebuild_guided_hrow(w.guided_gender_row, opciones, "OFICIAL", lambda _k: None)
        self.assertIs(primeros["OFICIAL"], segundos["OFICIAL"])
        self.assertTrue(segundos["OFICIAL"].isChecked())
        self.assertFalse(segundos["DEPORTIVO"].isChecked())
        self.assertEqual(w.guided_gender_row.count(), cuantos)

    def test_piezas_reusan_y_solo_marcan_la_elegida(self) -> None:
        w = self.window
        opciones = [_opcion("Camisa", group_label="Prendas"), _opcion("Calceta", group_label="Accesorios")]
        w._gfs.piece = "Camisa"
        w._rebuild_guided_piece_buttons(opciones)
        camisa = w.guided_piece_buttons["Camisa"]
        w._gfs.piece = "Calceta"
        w._rebuild_guided_piece_buttons(list(opciones))
        self.assertIs(w.guided_piece_buttons["Camisa"], camisa)
        self.assertFalse(camisa.isChecked())
        self.assertTrue(w.guided_piece_buttons["Calceta"].isChecked())
        self.assertEqual(w.guided_piece_groups_layout.count(), 4)

    def test_en_el_flujo_real_cambiar_de_escuela_marca_bien(self) -> None:
        w = self.window
        w.catalog_snapshot_rows = [
            _row(f"S{i}", "Primaria", f"Escuela {i % 3}", "Niño", producto=f"Prenda {i}") for i in range(12)
        ]
        w._rebuild_sku_index()
        w._handle_guided_mode_change("school")
        w._handle_guided_level_selected("Primaria")
        nivel = w.guided_level_buttons["Primaria"]
        w._handle_guided_school_selected("Escuela 0")
        escuela_1 = w.guided_school_buttons["Escuela 1"]
        w._handle_guided_school_selected("Escuela 1")
        self.assertIs(w.guided_level_buttons["Primaria"], nivel)
        self.assertIs(w.guided_school_buttons["Escuela 1"], escuela_1)
        marcadas = [k for k, b in w.guided_school_buttons.items() if b.isChecked()]
        self.assertEqual(marcadas, ["Escuela 1"])
        self.assertTrue(nivel.isChecked())


if __name__ == "__main__":
    unittest.main()
