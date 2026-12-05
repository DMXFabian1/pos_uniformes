"""La API sirve la PWA de las vendedoras compilada (pwa/dist) y el certificado."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pos_uniformes.api import pwa_vendedora


class EsRutaDeReactTests(unittest.TestCase):
    def test_pantallas_caen_a_index(self) -> None:
        for ruta in ("contar", "/catalogo/123", "ventas/"):
            self.assertTrue(pwa_vendedora.es_ruta_de_react(ruta), ruta)

    def test_api_y_archivos_no(self) -> None:
        for ruta in ("api/v1/nada", "/health", "assets/falta.js", "icons/x.png"):
            self.assertFalse(pwa_vendedora.es_ruta_de_react(ruta), ruta)


class MontarTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.dist = self.raiz / "dist"
        self.certs = self.raiz / "certs"
        self.app = FastAPI()

        @self.app.get("/api/v1/hola")
        def _hola() -> dict:
            return {"ok": True}

    def _cliente(self) -> TestClient:
        return TestClient(self.app)

    def test_sin_build_no_monta_nada(self) -> None:
        self.assertFalse(pwa_vendedora.montar(self.app, dist=self.dist, certs=self.certs))
        self.assertEqual(self._cliente().get("/contar").status_code, 404)

    def test_con_build_sirve_index_y_respeta_la_api(self) -> None:
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text("<html>vendedoras</html>", encoding="utf-8")
        (self.dist / "assets" / "app.js").write_text("ok", encoding="utf-8")
        self.assertTrue(pwa_vendedora.montar(self.app, dist=self.dist, certs=self.certs))
        c = self._cliente()
        raiz = c.get("/")
        self.assertIn("vendedoras", raiz.text)
        self.assertEqual(raiz.headers.get("cache-control"), "no-cache")
        self.assertIn("vendedoras", c.get("/contar").text)  # recargar una pantalla
        self.assertEqual(c.get("/assets/app.js").text, "ok")
        self.assertEqual(c.get("/assets/falta.js").status_code, 404)
        self.assertEqual(c.get("/api/v1/hola").json(), {"ok": True})
        self.assertEqual(c.get("/api/v1/no-existe").status_code, 404)

    def test_certificado(self) -> None:
        pwa_vendedora.montar(self.app, dist=self.dist, certs=self.certs)
        c = self._cliente()
        self.assertEqual(c.get("/certificado").status_code, 404)
        self.certs.mkdir()
        (self.certs / "rootCA.pem").write_text("-----BEGIN CERTIFICATE-----", encoding="utf-8")
        r = c.get("/certificado")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/x-x509-ca-cert")


if __name__ == "__main__":
    unittest.main()
