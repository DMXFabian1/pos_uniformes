"""Medidor MAXIMODA en el menú de administración del kiosko (2026-12-16).

Daniel: «me gustaría que fuera algo de prueba, incluso podemos añadirlo al
menú de administrador». El botón abre OTRO proceso con `--medir`: la venta
nunca se traba mientras mide.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.helpers import medidor_pc_helper as h


class ComandoTests(unittest.TestCase):
    def test_en_el_exe_es_el_mismo_programa_con_medir(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", r"C:\\app\\PresupuestosSatelite-1.exe"):
            self.assertEqual(h.comando_para_medir(), [r"C:\\app\\PresupuestosSatelite-1.exe", "--medir"])

    def test_en_desarrollo_es_el_py_del_kiosko(self):
        comando = h.comando_para_medir()
        self.assertEqual(comando[0], sys.executable)
        self.assertTrue(comando[1].endswith("presupuestos_satelite_main.py"))
        self.assertTrue(Path(comando[1]).is_file())
        self.assertEqual(comando[2], "--medir")

    def test_lanzar_no_espera_al_proceso(self):
        with mock.patch("subprocess.Popen") as popen:
            self.assertTrue(h.lanzar_medicion())
        popen.assert_called_once()
        popen.return_value.wait.assert_not_called()

    def test_si_no_se_puede_lanzar_no_truena(self):
        with mock.patch("subprocess.Popen", side_effect=OSError("sin permiso")):
            self.assertFalse(h.lanzar_medicion())


class UltimoReporteTests(unittest.TestCase):
    def test_el_mas_reciente(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        viejo = tmp / "medicion_K1_2026-12-01_1000.txt"
        nuevo = tmp / "medicion_K1_2026-12-16_1800.txt"
        viejo.write_text("v", encoding="utf-8")
        nuevo.write_text("n", encoding="utf-8")
        os.utime(viejo, (time.time() - 100, time.time() - 100))
        (tmp / "medicion_K1_2026-12-16_1800.json").write_text("{}", encoding="utf-8")
        self.assertEqual(h.ultimo_reporte(tmp), nuevo)

    def test_sin_carpeta(self):
        self.assertIsNone(h.ultimo_reporte(Path(tempfile.gettempdir()) / "no_existe_medidor"))


class CajaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_medir_ahora_lanza_aparte_y_avisa(self):
        caja = h.construir_caja(None)
        self.addCleanup(caja.deleteLater)
        with mock.patch.object(h, "lanzar_medicion", return_value=True) as lanzar:
            caja.boton_medir.click()
        lanzar.assert_called_once()
        self.assertIn("otra ventana", caja.estado.text())

    def test_ver_sin_reportes_lo_dice(self):
        caja = h.construir_caja(None)
        self.addCleanup(caja.deleteLater)
        with mock.patch.object(h, "ultimo_reporte", return_value=None):
            caja.boton_ver.click()
        self.assertIn("Todavía no hay reportes", caja.estado.text())


if __name__ == "__main__":
    unittest.main()
