"""WhatsApp Web se precarga escondido al abrir el kiosko (2026-12-02).

Daniel: «tardó en abrir WhatsApp la primera vez». Un minuto después de
abrir, si la PC ya vinculó WhatsApp, se carga sin mostrarse.
Sin motor web: la ventana es falsa.
"""

from __future__ import annotations

import inspect
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.dialogs import visor_consulta_dialog as visor
from pos_uniformes.ui.helpers import abrir_consultas as ac


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.addCleanup(visor._ABIERTAS.pop, visor.VisorWhatsapp.clave, None)


class ProgramarTests(_Qt):
    def _correr(self, *, motor: bool, sesion: bool):
        disparos = []
        with patch.object(ac, "_hay_motor_web", return_value=motor), \
                patch("PyQt6.QtCore.QTimer.singleShot", side_effect=lambda _ms, f: disparos.append(f)), \
                patch.object(visor, "hay_sesion_de_whatsapp", return_value=sesion), \
                patch.object(visor, "precargar_whatsapp") as precargar:
            programado = ac.programar_precarga_whatsapp(MagicMock())
            for f in disparos:
                f()
        return programado, precargar

    def test_con_motor_y_whatsapp_vinculado_precarga(self) -> None:
        programado, precargar = self._correr(motor=True, sesion=True)
        self.assertTrue(programado)
        precargar.assert_called_once()

    def test_si_nunca_se_vinculo_no_gasta_memoria(self) -> None:
        programado, precargar = self._correr(motor=True, sesion=False)
        self.assertTrue(programado)
        precargar.assert_not_called()

    def test_sin_motor_web_no_hace_nada(self) -> None:
        programado, precargar = self._correr(motor=False, sesion=True)
        self.assertFalse(programado)
        precargar.assert_not_called()

    def test_si_falla_no_tumba_el_kiosko(self) -> None:
        disparos = []
        with patch.object(ac, "_hay_motor_web", return_value=True), \
                patch("PyQt6.QtCore.QTimer.singleShot", side_effect=lambda _ms, f: disparos.append(f)), \
                patch.object(visor, "hay_sesion_de_whatsapp", return_value=True), \
                patch.object(visor, "precargar_whatsapp", side_effect=RuntimeError("sin GPU")):
            ac.programar_precarga_whatsapp(MagicMock())
            disparos[0]()  # no levanta

    def test_espera_a_que_el_kiosko_termine_de_arrancar(self) -> None:
        esperas = []
        with patch.object(ac, "_hay_motor_web", return_value=True), \
                patch("PyQt6.QtCore.QTimer.singleShot", side_effect=lambda ms, _f: esperas.append(ms)):
            ac.programar_precarga_whatsapp(MagicMock())
        self.assertGreaterEqual(esperas[0], 30_000)


class PrecargarTests(_Qt):
    def test_carga_escondida_y_una_sola_vez(self) -> None:
        falso = MagicMock()
        with patch.object(visor, "VisorWhatsapp", return_value=falso) as clase:
            clase.clave = "whatsapp"
            primera = visor.precargar_whatsapp(None)
            segunda = visor.precargar_whatsapp(None)
        self.assertIs(primera, falso)
        self.assertIs(segunda, falso)
        clase.assert_called_once_with(visor.URL_WHATSAPP_WEB, None, precarga=True)
        falso.show.assert_not_called()

    def test_la_credencial_usa_la_ventana_precargada(self) -> None:
        falso = MagicMock()
        visor._ABIERTAS[visor.VisorWhatsapp.clave] = falso
        visor.mostrar_whatsapp("https://web.whatsapp.com/send?phone=526671234521&text=Hola")
        falso.abrir_chat.assert_called_once()

    def test_sesion_vinculada_segun_su_carpeta(self) -> None:
        base = Path(tempfile.mkdtemp())
        with patch("PyQt6.QtCore.QStandardPaths.writableLocation", return_value=str(base)):
            self.assertFalse(visor.hay_sesion_de_whatsapp())
            (base / "whatsapp_web").mkdir()
            self.assertFalse(visor.hay_sesion_de_whatsapp())
            (base / "whatsapp_web" / "Cookies").write_text("x")
            self.assertTrue(visor.hay_sesion_de_whatsapp())


class ElKioskoLaProgramaTests(unittest.TestCase):
    def test_despues_de_mostrar_la_ventana(self) -> None:
        from pos_uniformes import presupuestos_satelite_main as kiosko_main

        fuente = inspect.getsource(kiosko_main.main)
        self.assertLess(fuente.find("window.showFullScreen()"), fuente.find("programar_precarga_whatsapp(window)"))


if __name__ == "__main__":
    unittest.main()
