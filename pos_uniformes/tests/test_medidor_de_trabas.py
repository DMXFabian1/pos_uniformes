"""Medidor de trabas del kiosko (revisión de la Venta rápida, 2026-12-06).

Si la pantalla deja de responder más de 2 s, `kiosko.log` dice en qué parte
del código estaba y cuánto duró; si el proceso muere de golpe, la pila queda
en `kiosko_fallas.log`. No cambia nada de lo que se ve.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.utils import medidor_de_trabas as mt


class _Reloj:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class VigilanteTests(unittest.TestCase):
    def test_avisa_una_vez_con_la_pila_y_luego_cuanto_duro(self) -> None:
        reloj = _Reloj()
        v = mt.Vigilante(umbral_s=2.0, pila=lambda: "en cobrar()", reloj=reloj)
        reloj.t = 101.5
        self.assertIsNone(v.revisar())                 # todavía no llega al umbral
        reloj.t = 102.5
        texto = v.revisar()
        self.assertIn("2.5 s sin responder", texto)
        self.assertIn("en cobrar()", texto)
        reloj.t = 104.0
        self.assertIsNone(v.revisar())                 # la misma traba no se repite
        reloj.t = 105.0
        self.assertIn("tras 5.0 s trabada", v.latio())
        self.assertIsNone(v.latio())                   # ya respondía

    def test_latiendo_no_avisa(self) -> None:
        reloj = _Reloj()
        v = mt.Vigilante(umbral_s=2.0, reloj=reloj)
        for _ in range(20):
            reloj.t += 0.25
            self.assertIsNone(v.latio())
            self.assertIsNone(v.revisar())


class MedidorConQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_una_traba_de_verdad_queda_en_el_log_con_su_lugar(self) -> None:
        medidor = mt.MedidorDeTrabas(umbral_s=0.3, latido_ms=20, revision_s=0.05)
        self.addCleanup(medidor.detener)
        medidor.iniciar()
        self.app.processEvents()

        def una_consulta_que_tarda() -> None:
            time.sleep(0.8)                            # la pantalla no procesa nada

        with self.assertLogs("medidor_de_trabas", level=logging.WARNING) as log:
            una_consulta_que_tarda()
            fin = time.monotonic() + 1
            while time.monotonic() < fin:
                self.app.processEvents()
                time.sleep(0.01)
        texto = "\n".join(log.output)
        self.assertIn("sin responder", texto)
        self.assertIn("una_consulta_que_tarda", texto)
        self.assertIn("volvió a responder", texto)


class CierresDeGolpeTests(unittest.TestCase):
    def test_deja_el_archivo_listo(self) -> None:
        import faulthandler

        carpeta = Path(tempfile.mkdtemp(prefix="fallas_"))
        self.addCleanup(shutil.rmtree, carpeta, True)
        estaba = faulthandler.is_enabled()
        ruta = mt.activar_registro_de_cierres(carpeta / "logs")
        try:
            self.assertEqual(ruta, carpeta / "logs" / mt.ARCHIVO_FALLAS)
            self.assertTrue(faulthandler.is_enabled())
            self.assertIn("Kiosko abierto", ruta.read_text(encoding="utf-8"))
        finally:
            faulthandler.disable()
            if estaba:
                faulthandler.enable()
            if mt._archivo_fallas is not None:
                mt._archivo_fallas.close()
                mt._archivo_fallas = None


if __name__ == "__main__":
    unittest.main()
