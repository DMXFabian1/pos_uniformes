"""La oferta que emociona (Daniel, 2026-12-01).

«Mostrar el precio de liquidación en el carrito, y que en el kiosko se vea más
llamativo, como si hubiera encontrado una gran oferta.»

- Reglas puras de los textos: «¡LIQUIDACIÓN!», «−50%», «¡Te ahorras $200!».
- Consultar: franja que late, precio de antes tachado, precio en rojo. Sin
  rebaja todo vuelve a como estaba y el reloj del latido se apaga.
- Tarjetas de Ropa: cinta sobre la foto y precio de antes tachado.
- Carrito de Venta rápida: precio de antes tachado y «¡Ahorras $X!» bajo el
  total. Lo que se cobra no cambia.
- Presupuesto: Daniel eligió «Sí, cotizar a precio de liquidación». La pieza
  entra con el precio rebajado (el mismo que se cobra) y el de antes tachado;
  la playera de la promo 3pz, con su propia regla de precio, no se toca.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal as D
from types import SimpleNamespace

from pos_uniformes.services import rebaja_service as reb

ACOLCHADA = reb.RebajaVigente("SKU005705", reb.LIQUIDACION, D("199"), D("399"), None)


def _fila(sku="SKU005705", normal="399.00", rebaja: reb.RebajaVigente | None = ACOLCHADA) -> dict:
    fila = {"sku": sku, "precio_venta": D(normal), "talla": "Surtida", "color": "Negro",
            "producto_nombre_base": "Chamarra Acolchada", "producto_genero": "Unisex", "producto_id": 1}
    if rebaja is not None:
        reb.anotar_filas([fila], {sku: rebaja})
    return fila


class TextosTest(unittest.TestCase):
    def test_letrero_de_liquidacion(self) -> None:
        o = reb.oferta_en_pantalla(ACOLCHADA)
        self.assertEqual((o.titulo, o.ahora, o.antes, o.ahorro, o.porcentaje),
                         ("¡LIQUIDACIÓN!", "$199", "$399", "¡Te ahorras $200!", "−50%"))

    def test_letrero_de_oferta_con_centavos(self) -> None:
        o = reb.oferta_en_pantalla(reb.RebajaVigente("X", reb.OFERTA, D("175.50"), D("250"), None))
        self.assertEqual((o.titulo, o.ahora, o.ahorro, o.porcentaje),
                         ("¡OFERTA!", "$175.50", "¡Te ahorras $74.50!", "−29%"))

    def test_el_porcentaje_nunca_promete_de_mas(self) -> None:
        # 219 → 99 es 54.79 %: se dice 54, no 55.
        self.assertEqual(reb.porcentaje_rebaja(D("99"), D("219")), 54)
        self.assertEqual(reb.porcentaje_rebaja(D("249"), D("249")), 0)
        self.assertEqual(reb.porcentaje_rebaja(D("1"), D("0")), 0)
        # Menos del 1 %: sin pastilla de porcentaje.
        self.assertEqual(reb.oferta_en_pantalla(reb.RebajaVigente("X", reb.OFERTA, D("399"), D("400"), None)).porcentaje, "")

    def test_de_la_fila_del_catalogo(self) -> None:
        self.assertEqual(reb.oferta_de_fila(_fila()).ahora, "$199")
        self.assertIsNone(reb.oferta_de_fila(_fila(rebaja=None)))
        vencida = reb.RebajaVigente("SKU005705", reb.OFERTA, D("199"), D("399"), date.today() - timedelta(days=1))
        self.assertIsNone(reb.oferta_de_fila(_fila(rebaja=vencida)))
        # El precio normal bajó por debajo del rebajado: gana el normal, sin letrero.
        self.assertIsNone(reb.oferta_de_fila(_fila(normal="150.00")))

    def test_del_renglon_del_carrito(self) -> None:
        item = reb.aplicar({"sku": "SKU005705", "cantidad": 2}, ACOLCHADA)
        self.assertEqual(reb.oferta_de_renglon(item).porcentaje, "−50%")
        self.assertIsNone(reb.oferta_de_renglon({"sku": "P", "precio": D("265"), "cantidad": 1}))
        sin_antes = {"sku": "P", "precio": D("99"), "cantidad": 1, reb.LLAVE: reb.OFERTA}
        self.assertIsNone(reb.oferta_de_renglon(sin_antes))


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])


class LetreroTest(_Qt):
    def test_late_solo_mientras_se_ve(self) -> None:
        from pos_uniformes.ui.helpers.oferta_kiosko_widgets import LetreroOferta

        letrero = LetreroOferta()
        self.addCleanup(letrero.deleteLater)
        self.addCleanup(letrero.latido.stop)
        self.assertFalse(letrero.isVisibleTo(None) and letrero.isVisible())
        letrero.show()
        letrero.mostrar(reb.oferta_en_pantalla(ACOLCHADA))
        self.assertEqual(letrero.titulo.text(), "★  ¡LIQUIDACIÓN!  ★")
        self.assertEqual(letrero.pct.text(), "−50%")
        self.assertTrue(letrero.latido.isActive())
        estilo = letrero.styleSheet()
        letrero._latir()
        self.assertNotEqual(letrero.styleSheet(), estilo)
        letrero.mostrar(None)
        self.assertFalse(letrero.isVisible())
        self.assertFalse(letrero.latido.isActive())


class TarjetaDeRopaTest(_Qt):
    def _tarjeta(self, fila):
        from PyQt6.QtWidgets import QLabel

        from pos_uniformes.ui.helpers import quote_guided_catalog_helper as guiado
        from pos_uniformes.ui.helpers.ropa_grid_widget import _Tarjeta

        card = guiado._to_grouped_product_card("k", [fila], fila, mode_key="ropa")
        tarjeta = _Tarjeta(card, elegida=False)
        self.addCleanup(tarjeta.deleteLater)
        return card, {lbl.objectName(): lbl for lbl in tarjeta.findChildren(QLabel)}

    def test_rebajada_lleva_cinta_tachado_y_ahorro(self) -> None:
        card, labels = self._tarjeta(_fila())
        self.assertEqual(card.oferta, reb.oferta_en_pantalla(ACOLCHADA))
        self.assertEqual(labels["ropaCinta"].text(), "¡LIQUIDACIÓN! −50%")
        self.assertIn("line-through", labels["ropaPrecio"].text())
        self.assertIn("$399", labels["ropaPrecio"].text())
        self.assertIn("$199", labels["ropaPrecio"].text())
        self.assertEqual(labels["ropaAhorro"].text(), "¡Te ahorras $200!")

    def test_sin_rebaja_queda_como_siempre(self) -> None:
        card, labels = self._tarjeta(_fila(rebaja=None))
        self.assertIsNone(card.oferta)
        self.assertEqual(labels["ropaPrecio"].text(), "$399.00")
        self.assertNotIn("ropaCinta", labels)
        self.assertNotIn("ropaAhorro", labels)


class CarritoVentaRapidaTest(_Qt):
    def _kiosko(self):
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        w = QuickSaleWidget(SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True))
        self.addCleanup(w.deleteLater)
        w._employee_code = "VEND-1"
        w._employee_name = "Daniel"
        return w

    def _renglon(self, sku, nombre, precio, cantidad, rebaja=None):
        item = {"sku": sku, "nombre": nombre, "talla": "Surtida", "cantidad": cantidad, "precio": D(precio)}
        return reb.aplicar(item, rebaja) if rebaja else item

    def test_tachado_y_ahorro_sin_cambiar_el_total(self) -> None:
        from PyQt6.QtWidgets import QLabel

        w = self._kiosko()
        rompe = reb.RebajaVigente("SKU005706", reb.LIQUIDACION, D("99"), D("219"), None)
        w._items = [
            self._renglon("SKU005705", "Chamarra Acolchada", "399", 1, ACOLCHADA),
            self._renglon("SKU005706", "Chamarra Rompevientos", "219", 2, rompe),
            self._renglon("SKU005709", "Pants Deportivo", "265", 1),
        ]
        antes = w._compute_totals()
        w._refresh_items_table()
        w._refresh_totals()
        self.assertEqual(w._compute_totals(), antes)
        self.assertEqual(antes[2], D("199") + D("198") + D("265"))

        precio = w._items_table.cellWidget(1, 3)
        self.assertIsInstance(precio, QLabel)
        self.assertIn("$438.00", precio.text())   # 2 × $219, tachado
        self.assertIn("$198.00", precio.text())   # 2 × $99
        self.assertIn("line-through", precio.text())
        marca = w._items_table.cellWidget(0, 0).findChild(QLabel, "carritoMarcaRebaja")
        self.assertEqual(marca.text(), "★ −50%")
        nombre = w._items_table.cellWidget(0, 0).findChild(QLabel, "carritoNombre")
        self.assertEqual(nombre.text(), "Chamarra Acolchada")
        # El pants va como siempre: texto en la celda, sin dibujo encima.
        self.assertIsNone(w._items_table.cellWidget(2, 0))
        self.assertEqual(w._items_table.item(2, 3).text(), "$265.00")
        self.assertEqual(w._total_ahorro.text(), "★ ¡Ahorras $440 en liquidación! ★")
        self.assertFalse(w._total_ahorro.isHidden())

    def test_al_quitar_la_rebajada_se_va_el_dibujo(self) -> None:
        w = self._kiosko()
        w._items = [self._renglon("SKU005705", "Chamarra Acolchada", "399", 1, ACOLCHADA)]
        w._refresh_items_table()
        w._refresh_totals()
        w._items = [self._renglon("SKU005709", "Pants Deportivo", "265", 1)]
        w._refresh_items_table()
        w._refresh_totals()
        self.assertIsNone(w._items_table.cellWidget(0, 0))
        self.assertIsNone(w._items_table.cellWidget(0, 3))
        self.assertEqual(w._items_table.item(0, 0).text(), "Pants Deportivo")
        self.assertTrue(w._total_ahorro.isHidden())

    def test_oferta_y_liquidacion_juntas_dicen_en_ofertas(self) -> None:
        w = self._kiosko()
        oferta = reb.RebajaVigente("P", reb.OFERTA, D("175"), D("250"), None)
        w._items = [self._renglon("SKU005705", "Chamarra", "399", 1, ACOLCHADA),
                    self._renglon("P", "Pants", "250", 1, oferta)]
        self.assertEqual(w._texto_ahorro_carrito(), "★ ¡Ahorras $275 en ofertas! ★")


class PresupuestoTest(unittest.TestCase):
    def _filas(self):
        filas = {"SKU005705": _fila(), "SKU005709": _fila("SKU005709", "265.00", rebaja=None)}
        return filas.get

    def test_la_pieza_rebajada_entra_al_precio_de_liquidacion(self) -> None:
        lineas = [
            {"sku": "SKU005705", "cantidad": 2, "precio_unitario": D("399")},
            {"sku": "SKU005709", "cantidad": 1, "precio_unitario": D("265")},
        ]
        self.assertEqual(reb.rebajar_lineas_presupuesto(lineas, self._filas()), 1)
        self.assertEqual((lineas[0]["precio_unitario"], lineas[0][reb.LLAVE], lineas[0][reb.LLAVE_ANTES]),
                         (D("199"), reb.LIQUIDACION, D("399.00")))
        self.assertEqual(lineas[1], {"sku": "SKU005709", "cantidad": 1, "precio_unitario": D("265")})
        self.assertEqual(reb.oferta_de_linea_presupuesto(lineas[0]).ahorro, "¡Te ahorras $200!")
        self.assertIsNone(reb.oferta_de_linea_presupuesto(lineas[1]))
        # Dos veces da lo mismo (se llama en cada pieza que se agrega).
        reb.rebajar_lineas_presupuesto(lineas, self._filas())
        self.assertEqual(lineas[0]["precio_unitario"], D("199"))

    def test_la_regla_de_precio_propia_no_se_toca(self) -> None:
        playera = {"sku": "SKU005705", "cantidad": 1, "precio_unitario": D("100"),
                   "pricing_rule_key": "conjunto_3pz_playera", "pricing_rule_label": "Conjunto 3pz"}
        self.assertEqual(reb.rebajar_lineas_presupuesto([playera], self._filas()), 0)
        self.assertEqual(playera["precio_unitario"], D("100"))

    def test_sin_fila_o_con_oferta_vencida_queda_igual(self) -> None:
        vencida = reb.RebajaVigente("SKU005705", reb.OFERTA, D("199"), D("399"), date.today() - timedelta(days=1))
        linea = {"sku": "SKU005705", "cantidad": 1, "precio_unitario": D("399")}
        self.assertEqual(reb.rebajar_lineas_presupuesto([linea], lambda _sku: None), 0)
        self.assertEqual(reb.rebajar_lineas_presupuesto([linea], lambda _sku: _fila(rebaja=vencida)), 0)
        self.assertEqual(linea["precio_unitario"], D("399"))


class PresupuestoEnPantallaTest(_Qt):
    def test_tarjeta_del_presupuesto_con_tachado(self) -> None:
        from PyQt6.QtWidgets import QLabel

        from pos_uniformes.ui.kiosko.quote_satellite_carrito import CarritoDelKioskoMixin

        linea = {"sku": "SKU005705", "producto_nombre": "Chamarra Acolchada", "talla": "Surtida",
                 "cantidad": 1, "precio_unitario": D("399")}
        reb.rebajar_lineas_presupuesto([linea], {"SKU005705": _fila()}.get)
        dueno = SimpleNamespace(_remove_quote_item_at_index=lambda i: None,
                                _change_sidebar_item_quantity=lambda i, d: None,
                                _show_cart_popup=lambda: None)
        tarjeta = CarritoDelKioskoMixin._build_sidebar_quote_item_card(dueno, 0, linea)
        self.addCleanup(tarjeta.deleteLater)
        textos = " ".join(l.text() for l in tarjeta.findChildren(QLabel))
        self.assertIn("line-through", textos)
        self.assertIn("$399.00", textos)
        self.assertIn("$199.00", textos)
        # Rediseño del recuadro (2026-12-02): la cinta corta «★ −50%» como en
        # Venta rápida; el letrero completo va en su globito.
        self.assertIn("★ −50%", textos)
        globitos = " ".join(l.toolTip() for l in tarjeta.findChildren(QLabel))
        self.assertIn("¡LIQUIDACIÓN! −50%", globitos)


if __name__ == "__main__":
    unittest.main()
