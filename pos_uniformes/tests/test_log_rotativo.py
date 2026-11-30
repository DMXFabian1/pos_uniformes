"""El log persistente del POS principal (utils/log_rotativo.py)."""

from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pos_uniformes.utils import log_rotativo


class LogRotativoTests(unittest.TestCase):
    def setUp(self) -> None:
        raiz = logging.getLogger()
        self._handlers = list(raiz.handlers)
        self._nivel = raiz.level
        self._ruidosas = {n: logging.getLogger(n).level for n in log_rotativo._RUIDOSAS}
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._restaurar)

    def _restaurar(self) -> None:
        raiz = logging.getLogger()
        for h in list(raiz.handlers):
            if h not in self._handlers:
                raiz.removeHandler(h)
                h.close()
        raiz.setLevel(self._nivel)
        for nombre, nivel in self._ruidosas.items():
            logging.getLogger(nombre).setLevel(nivel)
        self._tmp.cleanup()

    def _destino(self) -> Path:
        return Path(self._tmp.name) / "logs" / "pos.log"

    def test_escribe_los_avisos_de_los_servicios_en_el_archivo(self) -> None:
        destino = log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO)
        self.assertEqual(destino, self._destino())
        logging.getLogger("pos_uniformes.services.algo").warning("no salió la alerta %s", 7)
        for h in logging.getLogger().handlers:
            h.flush()
        texto = self._destino().read_text(encoding="utf-8")
        self.assertIn("no salió la alerta 7", texto)
        self.assertIn("pos_uniformes.services.algo", texto)

    def test_el_debug_solo_queda_si_se_pide(self) -> None:
        log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO)
        logging.getLogger("pos_uniformes.services.algo").debug("error ignorado")
        for h in logging.getLogger().handlers:
            h.flush()
        self.assertNotIn("error ignorado", self._destino().read_text(encoding="utf-8"))

    def test_llamarlo_dos_veces_no_duplica(self) -> None:
        log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO)
        antes = len(logging.getLogger().handlers)
        otra = log_rotativo.configurar_log_pos(Path(self._tmp.name) / "otro.log", nivel=logging.INFO)
        self.assertEqual(otra, self._destino())
        self.assertEqual(len(logging.getLogger().handlers), antes)

    def test_sin_archivo_el_pos_arranca_igual(self) -> None:
        with patch.object(log_rotativo, "RotatingFileHandler", side_effect=PermissionError):
            self.assertIsNone(log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO))

    def test_sqlalchemy_no_escribe_cada_consulta(self) -> None:
        log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO)
        self.assertFalse(logging.getLogger("sqlalchemy.engine").isEnabledFor(logging.INFO))

    def test_la_consola_sigue_viendo_los_avisos(self) -> None:
        if sys.stderr is None:
            self.skipTest("sin consola")
        log_rotativo.configurar_log_pos(self._destino(), nivel=logging.INFO)
        consolas = [h for h in logging.getLogger().handlers
                    if getattr(h, log_rotativo._MARCA_CONSOLA, False)]
        self.assertEqual(len(consolas), 1)
        self.assertEqual(consolas[0].level, logging.WARNING)

    def test_nivel_por_variable_de_entorno(self) -> None:
        self.assertEqual(log_rotativo.nivel_configurado("debug"), logging.DEBUG)
        self.assertEqual(log_rotativo.nivel_configurado(""), logging.INFO)
        self.assertEqual(log_rotativo.nivel_configurado("quién sabe"), logging.INFO)


if __name__ == "__main__":
    unittest.main()
