"""La limpieza de trabajos viejos no detiene la pantalla (16 dic 2026).

Revisión de optimización: a los 5 min de abrir el kiosko y luego cada 6 h se
borran los trabajos de impresión terminados hace más de 7 días. Antes la
pantalla esperaba a la base mientras tanto; ahora se hace en un hilo aparte.
"""

from __future__ import annotations

import os
import threading
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication


class LimpiezaEnOtroHiloTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_borra_en_un_hilo_aparte_y_no_truena(self) -> None:
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        win = QuoteSatelliteWindow(user_id=1, offline_mode=True)
        self.addCleanup(win.close)
        hecho = threading.Event()
        hilos: list[str] = []

        def limpiar(_session, dias):
            hilos.append(threading.current_thread().name)
            self.assertEqual(dias, 7)
            hecho.set()
            return 3

        with patch("pos_uniformes.services.trabajos.trabajos_service.limpiar_trabajos_viejos", side_effect=limpiar), \
                patch("pos_uniformes.database.connection.get_session") as sesion:
            sesion.return_value.__enter__.return_value = object()
            win._limpiar_trabajos_viejos()
            self.assertTrue(hecho.wait(3), "la limpieza nunca corrió")
        self.assertEqual(hilos, ["limpiar-trabajos"])
        self.assertNotEqual(hilos[0], threading.main_thread().name)


if __name__ == "__main__":
    unittest.main()
