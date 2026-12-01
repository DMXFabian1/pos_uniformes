"""El motivo de temporada en la pantalla, no en el ticket.

Daniel (02/10): *"que la app tuviera motivos, nada exagerado, pero sí algo
sutil"*. Lo que se cuida aquí es sobre todo lo que NO debe pasar: que no se
pinte la ventana entera, que no salga todo el año, y que un adorno no pueda
impedir que el kiosko abra.
"""

from __future__ import annotations

import os
import unittest
from datetime import date
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.calendario import temporada_service as temp
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

_HALLOWEEN = next(t for t in temp.TEMPORADAS if t.nombre == "Halloween")


class LaMarcaDeTemporadaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_casi_todo_el_año_no_hay_nada(self) -> None:
        # Un adorno permanente deja de notarse, y entonces no adorna.
        with patch.object(temp, "actual", return_value=None):
            self.assertIsNone(QuoteSatelliteWindow._marca_de_temporada())

    def test_en_temporada_aparece(self) -> None:
        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            marca = QuoteSatelliteWindow._marca_de_temporada()
        self.assertIsNotNone(marca)

    def test_trae_el_emoji_y_el_saludo(self) -> None:
        from PyQt6.QtWidgets import QLabel

        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            marca = QuoteSatelliteWindow._marca_de_temporada()
        textos = [w.text() for w in marca.findChildren(QLabel)]
        self.assertTrue(any(_HALLOWEEN.emoji in t for t in textos), textos)
        self.assertTrue(any(_HALLOWEEN.saludo in t for t in textos), textos)

    def test_usa_el_color_de_la_temporada(self) -> None:
        from PyQt6.QtWidgets import QLabel

        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            marca = QuoteSatelliteWindow._marca_de_temporada()
        hojas = [w.styleSheet() for w in marca.findChildren(QLabel)]
        self.assertTrue(any(_HALLOWEEN.color in h for h in hojas), hojas)

    def test_si_el_servicio_truena_el_kiosko_abre_igual(self) -> None:
        # Un adorno no puede impedir que se venda.
        with patch.object(temp, "actual", side_effect=RuntimeError("boom")):
            self.assertIsNone(QuoteSatelliteWindow._marca_de_temporada())

    def test_la_barra_lo_lleva_al_pie(self) -> None:
        # Al pie: donde se ve siempre y no estorba nunca.
        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            w = QuoteSatelliteWindow(user_id=1)
            barra = w._build_sidebar()
        ultimo = barra.layout().itemAt(barra.layout().count() - 1).widget()
        from PyQt6.QtWidgets import QLabel

        textos = [x.text() for x in ultimo.findChildren(QLabel)]
        self.assertTrue(any(_HALLOWEEN.saludo in t for t in textos), textos)

    def test_sin_temporada_la_barra_queda_igual_que_siempre(self) -> None:
        # Ventanas distintas: llamar dos veces a _build_sidebar sobre la misma
        # reparenta los botones y Qt se lleva el layout de la primera.
        def cuantos(temporada) -> int:
            with patch.object(temp, "actual", return_value=temporada):
                self._viva = QuoteSatelliteWindow(user_id=1)   # referencia viva
                barra = self._viva._build_sidebar()
                return barra.layout().count()

        sin_temporada = cuantos(None)
        con_temporada = cuantos(_HALLOWEEN)
        self.assertEqual(con_temporada, sin_temporada + 1)


class ElHuecoDelProductoCambiaConLaTemporadaTests(unittest.TestCase):
    """La barra ya decía Halloween y el hueco de la «M» seguía con la
    catrina de Día de Muertos (Daniel, 2026-10-10): solo se pintaba al
    construir la página."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_el_dibujo_del_hueco_se_repinta_al_cambiar(self) -> None:
        muertos = next(t for t in temp.TEMPORADAS if t.nombre == "Día de Muertos")
        with patch.object(temp, "actual", return_value=muertos):
            w = QuoteSatelliteWindow(user_id=1)
            w.kiosk_visual_icon_label.releer_temporada()
            antes = w.kiosk_visual_icon_label.pixmap().toImage()
        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            w._repintar_si_cambio_la_temporada("Halloween")
        despues = w.kiosk_visual_icon_label.pixmap().toImage()
        self.assertNotEqual(antes, despues)
        w.close()

    def test_con_un_producto_puesto_no_se_toca(self) -> None:
        with patch.object(temp, "actual", return_value=_HALLOWEEN):
            w = QuoteSatelliteWindow(user_id=1)
        from PyQt6.QtGui import QPixmap

        producto = QPixmap(10, 10)
        producto.fill()
        w.kiosk_visual_icon_label.setPixmap(producto)
        w.lookup_snapshot = object()          # hay producto en pantalla
        w.kiosk_visual_icon_label.releer_temporada()
        self.assertEqual(w.kiosk_visual_icon_label.pixmap().size(), producto.size())
        w.close()


class NoSePintaLaVentanaEnteraTests(unittest.TestCase):
    """La pantalla es para vender; el adorno es un detalle, no un disfraz."""

    def test_el_motivo_se_PINTA_en_dos_lugares_y_no_mas(self) -> None:
        """La barra del kiosko y la tarjeta del gate. Nada más.

        Antes esto contaba cuántas veces se importaba `actual`, y se rompió
        al colgar del latido una LECTURA que no pinta nada: solo decide si
        hay que repintar (2026-10-09). Contar importaciones medía algo
        parecido pero no lo que importa; ahora se cuentan los lugares que
        de verdad ponen un adorno en pantalla.
        """
        from pathlib import Path

        raiz = Path(__file__).resolve().parents[1]
        ventana = (raiz / "ui" / "kiosko" / "quote_satellite_window.py").read_text(encoding="utf-8")
        venta = (raiz / "ui" / "views" / "quick_sale_view.py").read_text(encoding="utf-8")
        # Las piezas de pantalla del kiosko salieron a este archivo (2026-11-30).
        pantalla = (raiz / "ui" / "helpers" / "satelite_pantalla_helper.py").read_text(encoding="utf-8")
        # En la ventana: la barra del encabezado y el hueco del producto.
        self.assertEqual(ventana.count("TarjetaConTemporada()"), 1)
        self.assertEqual(pantalla.count("def _icono_de_temporada("), 1)
        self.assertEqual((ventana + pantalla).count("_icono_de_temporada("), 2)   # def + uso
        # En venta rápida: solo la tarjeta del gate.
        self.assertEqual(venta.count("temporada_service import actual"), 1)

    def test_la_lectura_del_latido_no_pinta_nada(self) -> None:
        """Lee para saber si cambió; quien pinta son los widgets."""
        from pathlib import Path

        ventana = (
            Path(__file__).resolve().parents[1] / "ui" / "kiosko" / "quote_satellite_window.py"
        ).read_text(encoding="utf-8")
        trozo = ventana[ventana.index("def _repintar_si_cambio_la_temporada"):][:700]
        self.assertIn("releer_temporada", trozo)
        self.assertNotIn("setStyleSheet", trozo)

    def test_en_venta_rapida_solo_esta_en_el_gate(self) -> None:
        # Mientras se vende, la pantalla es para vender.
        from pathlib import Path

        venta = (
            Path(__file__).resolve().parents[1] / "ui" / "views" / "quick_sale_view.py"
        ).read_text(encoding="utf-8")
        trozo = venta[venta.index("_temporada_de_hoy()"):]
        self.assertIn("gateEmoji", trozo[:1500])


if __name__ == "__main__":
    unittest.main()
