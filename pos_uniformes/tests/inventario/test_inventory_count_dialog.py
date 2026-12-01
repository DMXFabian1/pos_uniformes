from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.inventario.inventory_count_service import InventoryCountRow, InventoryCountVariantView
from pos_uniformes.ui.dialogs.inventory_count_dialog import InventoryCountDialog


@contextmanager
def _fake_session_context():
    yield object()


class InventoryCountDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_scan_header_starts_ready_for_reading(self) -> None:
        dialog = InventoryCountDialog()

        self.assertEqual(dialog.scan_title_label.text(), "Escaneando...")
        self.assertEqual(dialog.scan_state_badge.text(), "Listo para leer")
        self.assertGreaterEqual(dialog.sku_input.minimumHeight(), 58)

    def test_lookup_sku_accumulates_count_when_dialog_starts_without_initial_rows(self) -> None:
        variant = InventoryCountVariantView(
            variante_id=11,
            sku="SKU000011",
            producto_nombre="Bata",
            talla="12",
            color="Blanca",
            escuela_nombre="General",
            stock_actual=9,
        )
        dialog = InventoryCountDialog()

        with (
            patch("pos_uniformes.ui.dialogs.inventory_count_dialog.get_session", _fake_session_context),
            patch(
                "pos_uniformes.ui.dialogs.inventory_count_dialog.load_inventory_count_variant_by_sku",
                return_value=variant,
            ),
        ):
            dialog.sku_input.setText("SKU000011")
            dialog._handle_lookup_sku()
            dialog.sku_input.setText("SKU000011")
            dialog._handle_lookup_sku()

        self.assertEqual(len(dialog._rows), 1)
        self.assertEqual(dialog._rows[0].stock_contado, 2)
        self.assertEqual(dialog.batch_table.rowCount(), 1)
        self.assertFalse(dialog.initial_context_label.isHidden())
        self.assertEqual(dialog.lookup_button.text(), "Sumar 1")
        self.assertEqual(dialog.scan_state_badge.text(), "SKU000011 sumado")

    def test_enter_on_scan_input_adds_reading_without_closing_dialog(self) -> None:
        variant = InventoryCountVariantView(
            variante_id=11,
            sku="SKU000011",
            producto_nombre="Bata",
            talla="12",
            color="Blanca",
            escuela_nombre="General",
            stock_actual=9,
        )
        dialog = InventoryCountDialog()
        dialog.show()
        self.addCleanup(dialog.close)  # cada prueba cierra lo que abre

        with (
            patch("pos_uniformes.ui.dialogs.inventory_count_dialog.get_session", _fake_session_context),
            patch(
                "pos_uniformes.ui.dialogs.inventory_count_dialog.load_inventory_count_variant_by_sku",
                return_value=variant,
            ),
        ):
            dialog.sku_input.setFocus()
            dialog.sku_input.setText("SKU000011")
            QTest.keyClick(dialog.sku_input, Qt.Key.Key_Return)
            QTest.qWait(20)

        self.assertEqual(dialog.result(), 0)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(len(dialog._rows), 1)
        self.assertEqual(dialog._rows[0].stock_contado, 1)
        self.assertEqual(dialog.batch_table.rowCount(), 1)

    def test_lookup_sku_accumulates_over_selected_base_rows(self) -> None:
        variant = InventoryCountVariantView(
            variante_id=11,
            sku="SKU000011",
            producto_nombre="Bata",
            talla="12",
            color="Blanca",
            escuela_nombre="General",
            stock_actual=9,
        )
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata",
                    stock_sistema=9,
                    stock_contado=0,
                    delta=-9,
                )
            ],
            initial_context_label="Filas seleccionadas (1)",
        )

        with (
            patch("pos_uniformes.ui.dialogs.inventory_count_dialog.get_session", _fake_session_context),
            patch(
                "pos_uniformes.ui.dialogs.inventory_count_dialog.load_inventory_count_variant_by_sku",
                return_value=variant,
            ),
        ):
            dialog.sku_input.setText("SKU000011")
            dialog._handle_lookup_sku()

        self.assertEqual(dialog._rows[0].stock_contado, 1)
        self.assertEqual(dialog._rows[0].delta, -8)
        self.assertFalse(dialog.initial_context_label.isHidden())

    def test_reference_is_generated_and_read_only(self) -> None:
        dialog = InventoryCountDialog()

        self.assertTrue(dialog.reference_input.isReadOnly())
        self.assertTrue(dialog.reference_input.text().startswith("CONTEO-"))

    def test_dialog_starts_without_batch_row_selected(self) -> None:
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata",
                    stock_sistema=9,
                    stock_contado=9,
                    delta=0,
                )
            ],
            initial_context_label="Filas seleccionadas (1)",
        )

        self.assertEqual(dialog.batch_table.currentRow(), -1)
        self.assertFalse(dialog.batch_table.selectionModel().hasSelection())

    def test_escape_clears_batch_table_selection(self) -> None:
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata",
                    stock_sistema=9,
                    stock_contado=9,
                    delta=0,
                )
            ],
            initial_context_label="Filas seleccionadas (1)",
        )
        dialog.show()
        self.addCleanup(dialog.close)  # cada prueba cierra lo que abre
        dialog.batch_table.selectRow(0)
        dialog.batch_table.setFocus()

        QTest.keyClick(dialog.batch_table, Qt.Key.Key_Escape)

        self.assertEqual(dialog.batch_table.currentRow(), -1)
        self.assertFalse(dialog.batch_table.selectionModel().hasSelection())

    def test_escape_from_batch_count_spin_returns_focus_to_sku_input(self) -> None:
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata",
                    stock_sistema=9,
                    stock_contado=9,
                    delta=0,
                )
            ],
            initial_context_label="Filas seleccionadas (1)",
        )
        dialog.show()
        self.addCleanup(dialog.close)  # cada prueba cierra lo que abre
        counted_spin = dialog.batch_table.cellWidget(0, 3)
        self.assertIsNotNone(counted_spin)
        counted_line_edit = counted_spin.lineEdit()
        self.assertIsNotNone(counted_line_edit)
        dialog.batch_table.selectRow(0)
        counted_line_edit.setFocus()

        QTest.keyClick(counted_line_edit, Qt.Key.Key_Escape)
        QTest.qWait(20)

        self.assertFalse(dialog.batch_table.selectionModel().hasSelection())
        self.assertEqual(dialog.batch_table.currentRow(), -1)
        # `hasFocus()` exige además que ESTA sea la ventana activa, y en la
        # suite completa puede quedar activa la ventana de otra prueba: el
        # test fallaba solo al correr todo junto. Lo que importa aquí es a
        # qué widget del diálogo volvió el foco.
        self.assertIs(dialog.focusWidget(), dialog.sku_input)

    def test_decrement_selected_row_count_subtracts_one_piece(self) -> None:
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata",
                    stock_sistema=9,
                    stock_contado=12,
                    delta=3,
                )
            ],
            initial_context_label="Filas seleccionadas (1)",
        )

        dialog.batch_table.selectRow(0)
        dialog._handle_decrement_selected_row_count()

        self.assertEqual(dialog._rows[0].stock_contado, 11)
        self.assertEqual(dialog._rows[0].delta, 2)

    def test_print_labels_button_uses_selected_row_when_available(self) -> None:
        printed_ids: list[list[int]] = []
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata Blanca",
                    stock_sistema=9,
                    stock_contado=10,
                    delta=1,
                ),
                InventoryCountRow(
                    variante_id=12,
                    sku="SKU000012",
                    producto_nombre="Bata Azul",
                    stock_sistema=4,
                    stock_contado=6,
                    delta=2,
                ),
            ],
            print_labels_callback=lambda variant_ids: printed_ids.append(list(variant_ids)),
        )

        dialog.batch_table.selectRow(1)
        dialog.print_labels_button.click()

        self.assertEqual(printed_ids, [[12]])

    def test_print_labels_button_uses_all_rows_when_nothing_is_selected(self) -> None:
        printed_ids: list[list[int]] = []
        dialog = InventoryCountDialog(
            initial_rows=[
                InventoryCountRow(
                    variante_id=11,
                    sku="SKU000011",
                    producto_nombre="Bata Blanca",
                    stock_sistema=9,
                    stock_contado=10,
                    delta=1,
                ),
                InventoryCountRow(
                    variante_id=12,
                    sku="SKU000012",
                    producto_nombre="Bata Azul",
                    stock_sistema=4,
                    stock_contado=6,
                    delta=2,
                ),
            ],
            print_labels_callback=lambda variant_ids: printed_ids.append(list(variant_ids)),
        )

        dialog._clear_batch_selection()
        dialog.print_labels_button.click()

        self.assertEqual(printed_ids, [[11, 12]])


if __name__ == "__main__":
    unittest.main()
