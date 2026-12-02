"""El recuadro «Piezas agregadas» y su ventana, ya rediseñados (2026-12-02).

Lo que se vigila es que funcione mejor sin cambiar lo que cotiza:
- el pie del recuadro dice el total y lo ahorrado en liquidación;
- «Ver todo» abre la misma ventana que el doble clic (y no se puede con el
  presupuesto vacío);
- el bote de cada pieza sigue siendo `sidebarItemRemoveButton`; los −/+ ya
  no comparten ese nombre;
- la ventana pinta cada renglón, el total y lo ahorrado, y sus −/+/bote
  cambian el presupuesto como antes.
"""

from __future__ import annotations

import os
import unittest
from decimal import Decimal as D
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog, QFrame, QLabel, QPushButton

from pos_uniformes.services import rebaja_service as reb
from pos_uniformes.ui.helpers import piezas_agregadas_helper as piezas
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

ACOLCHADA = reb.RebajaVigente("SKU005705", reb.LIQUIDACION, D("199"), D("399"), None)


def _carrito():
    rebajada = {"sku": "SKU005705", "producto_nombre": "Chamarra Acolchada", "talla": "Surtida",
                "cantidad": 1, "precio_unitario": D("399")}
    fila = {"sku": "SKU005705", "precio_venta": D("399"), "talla": "Surtida", "color": "Negro",
            "producto_nombre_base": "Chamarra Acolchada", "producto_genero": "Unisex", "producto_id": 1}
    reb.anotar_filas([fila], {"SKU005705": ACOLCHADA})
    reb.rebajar_lineas_presupuesto([rebajada], {"SKU005705": fila}.get)
    return [
        rebajada,
        {"sku": "SKU001234", "producto_nombre": "Playera Polo Blanca", "talla": "8",
         "cantidad": 2, "precio_unitario": D("185")},
    ]


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _ventana(self, carrito=None) -> QuoteSatelliteWindow:
        window = QuoteSatelliteWindow(user_id=1)
        window.offline_mode = True  # el −/+ no consulta existencias
        window.quote_cart = _carrito() if carrito is None else carrito
        window._refresh_quote_cart_table()
        return window


class RecuadroTest(_Base):
    def test_pie_con_total_y_ahorro(self) -> None:
        window = self._ventana()
        self.assertEqual(window.sidebar_items_count_label.text(), "2 líneas · 3 piezas")
        self.assertEqual(window.sidebar_pieces_total_label.text(), "$569.00")
        self.assertEqual(window.sidebar_pieces_savings_label.text(), "★ ¡Ahorras $200 en liquidación! ★")
        self.assertFalse(window.sidebar_pieces_savings_label.isHidden())
        self.assertTrue(window.sidebar_pieces_detail_button.isEnabled())

    def test_vacio_sin_ahorro_ni_ver_todo(self) -> None:
        window = self._ventana(carrito=[])
        self.assertEqual(window.sidebar_pieces_total_label.text(), "$0.00")
        self.assertTrue(window.sidebar_pieces_savings_label.isHidden())
        self.assertFalse(window.sidebar_pieces_detail_button.isEnabled())

    def test_ver_todo_abre_la_ventana_del_doble_clic(self) -> None:
        window = self._ventana()
        with patch.object(QuoteSatelliteWindow, "_show_cart_popup") as abrir:
            window.sidebar_pieces_detail_button.click()
        abrir.assert_called_once()

    def test_bote_y_mas_menos_con_nombres_propios(self) -> None:
        window = self._ventana()
        tarjeta = window.sidebar_items_content.findChildren(QFrame, "satSidebarItemCard")[0]
        self.assertEqual(len(tarjeta.findChildren(QPushButton, "sidebarItemRemoveButton")), 1)
        self.assertEqual(len(tarjeta.findChildren(QPushButton, "sidebarItemQtyButton")), 2)

    def test_mas_suma_una_pieza(self) -> None:
        window = self._ventana()
        tarjeta = window.sidebar_items_content.findChildren(QFrame, "satSidebarItemCard")[1]
        mas = [b for b in tarjeta.findChildren(QPushButton, "sidebarItemQtyButton") if b.text() == "+"][0]
        mas.click()
        self.assertEqual(window.quote_cart[1]["cantidad"], 3)
        self.assertEqual(window.sidebar_pieces_total_label.text(), "$754.00")

    def test_botones_de_tamano_dedo(self) -> None:
        # Dany (2026-12-02): «que sea fácil de mover con la pantalla táctil».
        window = self._ventana()
        tarjeta = window.sidebar_items_content.findChildren(QFrame, "satSidebarItemCard")[0]
        for boton in tarjeta.findChildren(QPushButton):
            self.assertGreaterEqual(min(boton.width(), boton.height()), 36, boton.objectName())

    def test_colores_iguales_a_la_oferta_llamativa(self) -> None:
        from pos_uniformes.ui.helpers import oferta_kiosko_widgets as ow

        self.assertEqual((piezas.ROJO, piezas.GRIS_ANTES), (ow.ROJO, ow.GRIS_ANTES))


class VentanaDobleClicTest(_Base):
    def _abrir(self, window, accion=None):
        """Abre la ventana sin bloquear; `accion(dlg)` corre mientras está abierta."""
        vistos = []

        def _exec(dlg):
            vistos.append(dlg)
            if accion is not None:
                accion(dlg)
            return 0

        with patch.object(QDialog, "exec", _exec):
            window._show_cart_popup()
        self.addCleanup(vistos[0].deleteLater)
        return vistos[0]

    @staticmethod
    def _textos(dlg) -> str:
        return " ".join(l.text() for l in dlg.findChildren(QLabel))

    def test_pinta_renglones_total_y_ahorro(self) -> None:
        dlg = self._abrir(self._ventana())
        textos = self._textos(dlg)
        for esperado in ("Chamarra Acolchada", "Talla 8 · SKU001234", "2 líneas · 3 piezas",
                         "$569.00", "¡Ahorras $200 en liquidación!", "line-through", "$399.00"):
            self.assertIn(esperado, textos)

    def test_bote_quita_la_linea_y_repinta(self) -> None:
        window = self._ventana()
        lineas = []

        def _quitar_la_primera(dlg):
            from PyQt6.QtWidgets import QTableWidget

            tabla = dlg.findChild(QTableWidget)
            tabla.cellWidget(0, 4).findChild(QPushButton).click()
            lineas.append(tabla.rowCount())

        dlg = self._abrir(window, _quitar_la_primera)
        self.assertEqual([l["sku"] for l in window.quote_cart], ["SKU001234"])
        self.assertEqual(lineas, [1])
        self.assertIn("$370.00", self._textos(dlg))

    def test_la_lista_se_arrastra_con_el_dedo_y_botones_grandes(self) -> None:
        from PyQt6.QtWidgets import QScroller, QTableWidget

        dlg = self._abrir(self._ventana())
        tabla = dlg.findChild(QTableWidget)
        self.assertTrue(QScroller.hasScroller(tabla.viewport()))
        for col in (1, 4):
            for boton in tabla.cellWidget(0, col).findChildren(QPushButton):
                self.assertGreaterEqual(min(boton.width(), boton.height()), 44)

    def test_vacia_muestra_aviso_y_apaga_acciones(self) -> None:
        dlg = self._abrir(self._ventana(carrito=[]))
        self.assertIn("El presupuesto está vacío.", self._textos(dlg))
        imprimir = [b for b in dlg.findChildren(QPushButton) if "Imprimir" in b.text()][0]
        self.assertFalse(imprimir.isEnabled())


if __name__ == "__main__":
    unittest.main()
