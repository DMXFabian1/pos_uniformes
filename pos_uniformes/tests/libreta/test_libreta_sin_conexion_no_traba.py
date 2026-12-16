"""La Libreta no se congela si la PC principal está apagada (16 dic 2026).

Revisión de optimización: al pintar la Libreta de una empleada, el préstamo y
el descanso se leían de la base ANTES de preguntar si la PC principal estaba.
Con la PC apagada, cada lectura esperaba su conexión y la Libreta se quedaba
congelada unos 2.5 s cada vez que se abría (medido con un puerto que no
contesta). Ahora se pregunta primero; sin base, esos botones se esconden sin
intentar leer, igual que cuando la lectura fallaba.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

_PROBE = "pos_uniformes.services.kiosko.satellite_startup_service.probe_database_host"
_SESION = "pos_uniformes.ui.kiosko.quote_satellite_libreta.get_session"


class LibretaSinConexionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _ventana(self):
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        win = QuoteSatelliteWindow(user_id=1, offline_mode=True)
        self.addCleanup(win.close)
        win._libreta_code = "VEND-3"
        win._libreta_is_owner = False
        return win

    def test_sin_pc_principal_no_intenta_leer_prestamo_ni_descanso(self) -> None:
        win = self._ventana()
        # Como si ya los hubiera mostrado una pintada anterior con conexión.
        for nombre in ("libreta_prestamo_button", "libreta_descanso_button"):
            getattr(win, nombre).setVisible(True)
        sesion = MagicMock(side_effect=AssertionError("no debe abrir sesión sin la PC principal"))
        with patch(_PROBE, return_value=False), patch(_SESION, sesion):
            win._refresh_libreta_view()
        sesion.assert_not_called()
        self.assertTrue(win.libreta_prestamo_button.isHidden())
        self.assertTrue(win.libreta_prestamo_aviso.isHidden())
        self.assertTrue(win.libreta_descanso_button.isHidden())
        self.assertTrue(win.libreta_descanso_aviso.isHidden())
        # Y se pinta lo de esta terminal, como siempre sin conexión.
        self.assertFalse(win.libreta_status_label.isHidden())

    def test_con_pc_principal_los_lee_como_siempre(self) -> None:
        win = self._ventana()
        llamadas: list[tuple[str, bool]] = []
        win._libreta_prestamo_refrescar = lambda *, sin_base=False: llamadas.append(("prestamo", sin_base))
        win._libreta_descanso_refrescar = lambda *, sin_base=False: llamadas.append(("descanso", sin_base))
        with patch(_PROBE, return_value=True), patch(_SESION, side_effect=RuntimeError("sin base de prueba")):
            win._refresh_libreta_view()
        self.assertEqual(llamadas, [("prestamo", False), ("descanso", False)])

    def test_se_pregunta_una_sola_vez_por_pintada(self) -> None:
        win = self._ventana()
        with patch(_PROBE, return_value=False) as probe, patch(_SESION, MagicMock()):
            win._refresh_libreta_view()
        self.assertEqual(probe.call_count, 1)


if __name__ == "__main__":
    unittest.main()
