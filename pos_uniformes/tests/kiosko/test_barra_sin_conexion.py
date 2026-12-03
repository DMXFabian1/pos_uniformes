"""Botón «Reconectar» en la barra amarilla de sin conexión (2026-12-03).

Dany: «cuando el kiosko principal pierde conexión sale una barra amarilla,
¿podemos poner un botón que diga Reconectar en esa misma barra?». El botón
lanza ya el mismo chequeo que el watchdog hace cada cinco minutos.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.kiosko.barra_sin_conexion import (
    AVISO_SIN_RESPUESTA,
    TEXTO_BOTON,
    TEXTO_BOTON_TRABAJANDO,
    BarraSinConexion,
)
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow


class BarraSolaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_conserva_lo_que_usaba_el_letrero_viejo(self) -> None:
        barra = BarraSinConexion()
        barra.setText("Sin conexión")
        self.assertEqual(barra.text(), "Sin conexión")
        self.assertEqual(barra.objectName(), "offlineBanner")

    def test_boton_oculto_hasta_que_se_pide(self) -> None:
        barra = BarraSinConexion()
        self.assertTrue(barra.boton_reconectar.isHidden())
        barra.mostrar_boton(True)
        self.assertFalse(barra.boton_reconectar.isHidden())

    def test_boton_grande_para_el_dedo(self) -> None:
        barra = BarraSinConexion()
        self.assertGreaterEqual(barra.boton_reconectar.minimumHeight(), 44)

    def test_tocar_avisa_una_sola_vez_mientras_trabaja(self) -> None:
        barra = BarraSinConexion()
        barra.mostrar_boton(True)
        pedidos = []
        barra.reconectar_pedido.connect(lambda: pedidos.append(1))
        barra.boton_reconectar.click()
        barra._al_tocar()   # un segundo toque mientras busca no cuenta
        self.assertEqual(len(pedidos), 1)
        self.assertEqual(barra.boton_reconectar.text(), TEXTO_BOTON_TRABAJANDO)
        self.assertFalse(barra.boton_reconectar.isEnabled())
        barra.listo()
        self.assertEqual(barra.boton_reconectar.text(), TEXTO_BOTON)
        self.assertTrue(barra.boton_reconectar.isEnabled())

    def test_aviso_sin_respuesta_no_se_repite(self) -> None:
        barra = BarraSinConexion()
        barra.setText("Sin conexión con la PC principal")
        barra.avisar_sin_respuesta()
        barra.avisar_sin_respuesta()
        self.assertEqual(barra.text().count(AVISO_SIN_RESPUESTA), 1)
        self.assertIn("Sin conexión", barra.text())


class BarraEnElKioskoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _window(self) -> QuoteSatelliteWindow:
        w = QuoteSatelliteWindow(user_id=1)
        self.addCleanup(w.close)
        return w

    def test_sin_conexion_muestra_el_boton(self) -> None:
        w = self._window()
        w._on_db_refresh_ready(None, None)
        self.assertFalse(w.offline_banner.isHidden())
        self.assertFalse(w.offline_banner.boton_reconectar.isHidden())
        # El texto de siempre no cambia.
        self.assertIn("seguir vendiendo", w.offline_banner.text())

    def test_con_conexion_no_hay_boton(self) -> None:
        w = self._window()
        w.offline_mode = False
        with patch("pos_uniformes.ui.kiosko.quote_satellite_window.save_catalog_cache"):
            w._on_db_refresh_ready([{"sku": "SKU-1"}], None)
        self.assertTrue(w.offline_banner.isHidden())
        self.assertTrue(w.offline_banner.boton_reconectar.isHidden())

    def test_tocar_reconectar_lanza_el_chequeo_de_fondo(self) -> None:
        w = self._window()
        w._on_db_refresh_ready(None, None)
        with patch.object(w, "_start_background_db_refresh") as chequeo:
            w.offline_banner.boton_reconectar.click()
        chequeo.assert_called_once_with()
        self.assertTrue(w.offline_banner.reconectando)

    def test_si_no_contesta_se_dice_y_el_boton_vuelve(self) -> None:
        w = self._window()
        w._on_db_refresh_ready(None, None)
        with patch.object(w, "_start_background_db_refresh"):
            w.offline_banner.boton_reconectar.click()
        w._on_db_refresh_ready(None, None)
        self.assertIn(AVISO_SIN_RESPUESTA, w.offline_banner.text())
        self.assertFalse(w.offline_banner.reconectando)
        self.assertFalse(w.offline_banner.boton_reconectar.isHidden())

    def test_si_vuelve_la_barra_se_va(self) -> None:
        w = self._window()
        w.offline_mode = False
        w._on_db_refresh_ready(None, None)
        with patch.object(w, "_start_background_db_refresh"):
            w.offline_banner.boton_reconectar.click()
        with patch("pos_uniformes.ui.kiosko.quote_satellite_window.save_catalog_cache"):
            w._on_db_refresh_ready([{"sku": "SKU-1"}], None)
        self.assertTrue(w.offline_banner.isHidden())
        self.assertIn("vuelta", w.status_label.text())

    def test_watchdog_solo_no_pone_el_aviso_de_intento_a_mano(self) -> None:
        w = self._window()
        w._on_db_refresh_ready(None, None)
        w._on_db_refresh_ready(None, None)
        self.assertNotIn(AVISO_SIN_RESPUESTA, w.offline_banner.text())


if __name__ == "__main__":
    unittest.main()
