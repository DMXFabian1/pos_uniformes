"""«Refrescar» del kiosko en segundo plano, y que avise (2026-12-03).

Dany: «el botón refrescar congela la PC, y no dice mucho». Eligió «en segundo
plano y que avise»: el catálogo baja por el hilo de fondo del watchdog, los
botones dicen «Actualizando…» y al final «✓ Al día» o «Sin conexión».
"""

from __future__ import annotations

import os
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QPushButton

from pos_uniformes.ui.kiosko import refresco_a_mano
from pos_uniformes.ui.kiosko.refresco_a_mano import (
    TEXTO_LISTO,
    TEXTO_SIN_CONEXION,
    TEXTO_TRABAJANDO,
    BotonesRefrescar,
    texto_catalogo_al_dia,
)
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

VENTANA = "pos_uniformes.ui.kiosko.quote_satellite_window"


class TextoTests(unittest.TestCase):
    def test_dice_cuantas_prendas_y_a_que_hora(self) -> None:
        texto = texto_catalogo_al_dia(4812, datetime(2026, 12, 3, 12, 41))
        self.assertEqual(texto, "Catálogo al día: 4 812 prendas (12:41).")


class BotonesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _botones(self):
        a, b = QPushButton("Refrescar"), QPushButton("Refrescar")
        return a, b, BotonesRefrescar([a, b])

    def test_al_tocar_todos_dicen_actualizando(self) -> None:
        a, b, botones = self._botones()
        self.assertTrue(botones.empezar())
        for boton in (a, b):
            self.assertEqual(boton.text(), TEXTO_TRABAJANDO)
            self.assertFalse(boton.isEnabled())

    def test_segundo_toque_no_cuenta(self) -> None:
        _, _, botones = self._botones()
        self.assertTrue(botones.empezar())
        self.assertFalse(botones.empezar())

    def test_al_terminar_dice_el_resultado_y_luego_regresa(self) -> None:
        a, _, botones = self._botones()
        botones.empezar()
        botones.terminar(True)
        self.assertEqual(a.text(), TEXTO_LISTO)
        self.assertTrue(a.isEnabled())
        botones._regresar_textos()
        self.assertEqual(a.text(), "Refrescar")

    def test_sin_conexion_lo_dice(self) -> None:
        a, _, botones = self._botones()
        botones.empezar()
        botones.terminar(False)
        self.assertEqual(a.text(), TEXTO_SIN_CONEXION)

    def test_el_que_estaba_apagado_sigue_apagado(self) -> None:
        a, b, botones = self._botones()
        a.setEnabled(False)   # el de arriba, cuando arrancó sin conexión
        botones.empezar()
        botones.terminar(True)
        self.assertFalse(a.isEnabled())
        self.assertTrue(b.isEnabled())


class RefrescarEnElKioskoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _window(self) -> QuoteSatelliteWindow:
        w = QuoteSatelliteWindow(user_id=1)
        self.addCleanup(w.close)
        return w

    def test_los_tres_botones_no_llaman_a_refresh_all(self) -> None:
        w = self._window()
        for boton in (w.refresh_button, w.quote_refresh_button, w.catalog_refresh_button):
            w._botones_refrescar._trabajando = False
            with patch.object(w, "refresh_all") as viejo, patch.object(
                w, "_start_background_db_refresh"
            ) as fondo:
                boton.setEnabled(True)
                boton.click()
            viejo.assert_not_called()
            fondo.assert_called_once_with()

    def test_al_tocar_avisa_que_puede_seguir(self) -> None:
        w = self._window()
        with patch.object(w, "_start_background_db_refresh"):
            w.refresh_button.click()
        self.assertEqual(w.catalog_refresh_button.text(), TEXTO_TRABAJANDO)
        self.assertIn("seguir usando", w.status_label.text())

    def test_llega_el_catalogo_y_dice_al_dia(self) -> None:
        w = self._window()
        w.offline_mode = False
        with patch.object(w, "_start_background_db_refresh"):
            w.refresh_button.click()
        sesion = MagicMock()
        sesion.__enter__ = MagicMock(return_value=MagicMock())
        sesion.__exit__ = MagicMock(return_value=False)
        with patch(f"{VENTANA}.save_catalog_cache"), patch(
            f"{VENTANA}.get_session", return_value=sesion
        ), patch.object(w, "_refresh_client_combo") as clientes, patch.object(
            w, "_refresh_quotes"
        ) as presupuestos, patch.object(w, "_refresh_tariff_schools"), patch(
            "pos_uniformes.services.meilisearch_service.notify_catalog_changed"
        ) as meili:
            w._on_db_refresh_ready([{"sku": "SKU-1"}, {"sku": "SKU-2"}], None)
        clientes.assert_called_once()
        presupuestos.assert_called_once()
        meili.assert_called_once_with()
        self.assertEqual(w.refresh_button.text(), TEXTO_LISTO)
        self.assertIn("Catálogo al día: 2 prendas", w.status_label.text())

    def test_sin_conexion_no_sale_ventana_de_error(self) -> None:
        w = self._window()
        with patch.object(w, "_start_background_db_refresh"):
            w.refresh_button.click()
        with patch(f"{VENTANA}.QMessageBox") as ventana:
            w._on_db_refresh_ready(None, None)
        ventana.critical.assert_not_called()
        self.assertEqual(w.refresh_button.text(), TEXTO_SIN_CONEXION)
        self.assertEqual(w.status_label.text(), refresco_a_mano.TEXTO_ESTADO_SIN_CONEXION)
        self.assertFalse(w.offline_banner.isHidden())

    def test_el_watchdog_solo_no_toca_los_botones(self) -> None:
        w = self._window()
        w._on_db_refresh_ready(None, None)
        self.assertEqual(w.refresh_button.text(), "Refrescar")


if __name__ == "__main__":
    unittest.main()
