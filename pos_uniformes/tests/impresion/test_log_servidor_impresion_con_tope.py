"""El log del servidor de impresión tiene tope (16 dic 2026).

Revisión de optimización: `servidor_impresion.log` era un `FileHandler` sin
tope y crecía para siempre en la PC de las impresoras. Ahora rota como
`kiosko.log`: 1 MB por archivo y 5 respaldos.
"""

from __future__ import annotations

import logging
import tempfile
import unittest
from logging.handlers import RotatingFileHandler
from pathlib import Path
from unittest.mock import patch

from pos_uniformes.utils import log_servidor_impresion as lsi


class LogConTopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.base = Path(self.carpeta.name)

    def test_mismo_archivo_de_siempre(self) -> None:
        with patch("pos_uniformes.utils.config.satellite_data_dir", return_value=self.base):
            self.assertEqual(lsi.ruta_log(), self.base / "logs" / "servidor_impresion.log")

    def test_rota_a_1_mb_con_5_respaldos(self) -> None:
        h = lsi.manejador_rotativo(lsi.ruta_log(self.base))
        self.addCleanup(h.close)
        self.assertIsInstance(h, RotatingFileHandler)
        self.assertEqual(h.maxBytes, 1024 * 1024)
        self.assertEqual(h.backupCount, 5)
        self.assertTrue((self.base / "logs").is_dir())

    def test_no_pasa_del_tope(self) -> None:
        destino = lsi.ruta_log(self.base)
        h = lsi.manejador_rotativo(destino)
        h.maxBytes = 2_000          # chico, para no escribir megas en la prueba
        h.setFormatter(logging.Formatter("%(message)s"))
        log = logging.getLogger("prueba.servidor_impresion.tope")
        log.propagate = False
        log.addHandler(h)
        self.addCleanup(log.removeHandler, h)
        self.addCleanup(h.close)
        for i in range(500):
            log.warning("[despachador] trabajo %s -> impreso", i)
        archivos = sorted(p.name for p in destino.parent.iterdir())
        self.assertEqual(len(archivos), 6, archivos)   # el actual + 5 respaldos
        for p in destino.parent.iterdir():
            self.assertLessEqual(p.stat().st_size, 2_000)

    def test_los_dos_arranques_usan_el_archivo_con_tope(self) -> None:
        raiz = Path(__file__).resolve().parents[2]
        for archivo in ("presupuestos_satelite_main.py", "scripts/servidor_impresion.py"):
            fuente = (raiz / archivo).read_text(encoding="utf-8")
            self.assertIn("manejador_rotativo()", fuente, archivo)
            self.assertNotIn('"servidor_impresion.log"', fuente, archivo)


if __name__ == "__main__":
    unittest.main()
