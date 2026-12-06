"""Compilar la PWA y crear sus certificados en la PC principal: lo puro."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from pos_uniformes.scripts import pwa_vendedora_tienda as t


class NecesitaCompilarTests(unittest.TestCase):
    def test_decision(self) -> None:
        self.assertTrue(t.necesita_compilar(huella="a", guardada="a", hay_dist=False))
        self.assertTrue(t.necesita_compilar(huella="b", guardada="a", hay_dist=True))
        self.assertFalse(t.necesita_compilar(huella="a", guardada="a", hay_dist=True))


class FaltaInstalarTests(unittest.TestCase):
    def test_solo_con_todo_y_la_marca_no_falta(self) -> None:
        self.assertFalse(t.falta_instalar(hay_certs=True, hay_dist=True, marcada=True))
        self.assertTrue(t.falta_instalar(hay_certs=True, hay_dist=True, marcada=False))
        self.assertTrue(t.falta_instalar(hay_certs=False, hay_dist=True, marcada=True))
        self.assertTrue(t.falta_instalar(hay_certs=True, hay_dist=False, marcada=True))


class HuellaTests(unittest.TestCase):
    def test_cambia_con_src_y_no_con_dist(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            (raiz / "src").mkdir()
            (raiz / "dist").mkdir()
            (raiz / "package.json").write_text("{}", encoding="utf-8")
            (raiz / "src" / "App.jsx").write_text("uno", encoding="utf-8")
            h1 = t.huella_pwa(raiz)
            (raiz / "dist" / "index.html").write_text("x", encoding="utf-8")
            self.assertEqual(h1, t.huella_pwa(raiz))
            (raiz / "src" / "App.jsx").write_text("dos", encoding="utf-8")
            self.assertNotEqual(h1, t.huella_pwa(raiz))


class NombresCertificadoTests(unittest.TestCase):
    def test_ips_extra_y_locales_sin_repetir(self) -> None:
        self.assertEqual(
            t.nombres_para_certificado(["192.168.0.10", "169.254.3.4", "100.80.1.2"], "192.168.0.10"),
            ["192.168.0.10", "100.80.1.2", "pos-principal", "localhost", "127.0.0.1"],
        )


if __name__ == "__main__":
    unittest.main()
