"""El cursor regresa solo al campo de escribir en Consultar y Venta rápida.

Pedido de Dany (6 dic 2026): el foco para escribir tiene que estar siempre ahí;
antes se quedaba en el último botón tocado y el escáner se perdía.
"""

from __future__ import annotations

import unittest

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtWidgets import (  # noqa: E402
    QApplication,
    QDialog,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.ui.helpers.foco_de_escaneo import (  # noqa: E402
    FocoDeEscaneo,
    sirve_para_escribir,
)

_APP = QApplication.instance() or QApplication([])


def _ciclo() -> None:
    for _ in range(3):
        QApplication.processEvents()


class FocoDeEscaneoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ventana = QWidget()
        lay = QVBoxLayout(self.ventana)
        self.escaneo = QLineEdit()
        self.otro_texto = QLineEdit()
        self.cantidad = QSpinBox()
        self.boton = QPushButton("Quitar")
        for w in (self.escaneo, self.otro_texto, self.cantidad, self.boton):
            lay.addWidget(w)
        self.pagina = "quicksale"
        self.foco = FocoDeEscaneo(
            self.ventana,
            lambda: self.escaneo.setFocus if self.pagina in ("quicksale", "kiosk") else None,
        )
        self.ventana.show()
        self.ventana.activateWindow()
        _ciclo()
        if not self.ventana.isActiveWindow():
            self.skipTest("la plataforma de prueba no activa ventanas")
        self.escaneo.setFocus()
        _ciclo()

    def tearDown(self) -> None:
        self.ventana.close()
        self.ventana.deleteLater()
        _ciclo()

    def test_tocar_un_boton_regresa_el_cursor_al_escaneo(self) -> None:
        self.boton.setFocus()
        _ciclo()
        self.assertIs(QApplication.focusWidget(), self.escaneo)

    def test_en_la_pagina_de_consultar_tambien(self) -> None:
        self.pagina = "kiosk"
        self.boton.setFocus()
        _ciclo()
        self.assertIs(QApplication.focusWidget(), self.escaneo)

    def test_no_le_quita_el_cursor_a_otro_campo_de_texto(self) -> None:
        self.otro_texto.setFocus()
        _ciclo()
        self.assertIs(QApplication.focusWidget(), self.otro_texto)
        self.cantidad.setFocus()
        _ciclo()
        self.assertIs(QApplication.focusWidget(), self.cantidad)

    def test_en_otras_paginas_no_se_mete(self) -> None:
        self.pagina = "libreta"
        self.boton.setFocus()
        _ciclo()
        self.assertIs(QApplication.focusWidget(), self.boton)

    def test_con_un_dialogo_abierto_no_se_mete(self) -> None:
        dlg = QDialog(self.ventana)
        campo = QLineEdit(dlg)
        boton = QPushButton("Aceptar", dlg)
        QVBoxLayout(dlg).addWidget(campo)
        dlg.layout().addWidget(boton)
        dlg.setModal(True)
        dlg.show()
        dlg.activateWindow()
        _ciclo()
        boton.setFocus()
        _ciclo()
        self.assertIsNot(QApplication.focusWidget(), self.escaneo)
        dlg.close()
        dlg.deleteLater()
        _ciclo()


class SirveParaEscribirTests(unittest.TestCase):
    def test_tipos(self) -> None:
        solo_lectura = QLineEdit()
        solo_lectura.setReadOnly(True)
        self.assertTrue(sirve_para_escribir(QLineEdit()))
        self.assertTrue(sirve_para_escribir(QSpinBox()))
        self.assertFalse(sirve_para_escribir(solo_lectura))
        self.assertFalse(sirve_para_escribir(QPushButton()))
        self.assertFalse(sirve_para_escribir(None))


if __name__ == "__main__":
    unittest.main()
