"""La PWA de las vendedoras (React, `pwa/`) servida por la misma API.

En la tienda ya no hace falta Vite ni ninguna terminal: la actualización de la
PC principal compila `pwa/` (queda en `pwa/dist/`) y la API la entrega en la
raíz `/`. La Libreta de siempre sigue en `/app`.

- Si `pwa/dist/index.html` no existe (Mac de desarrollo sin `npm run build`),
  no se monta nada y todo queda como antes.
- Las rutas de React (`/contar`, `/catalogo`...) caen a `index.html` para que
  recargar la página no dé 404. Lo que empieza con `api/` nunca cae ahí.
- `/certificado` entrega el certificado raíz de la tienda (mkcert) para
  instalarlo UNA vez en cada iPhone; con él, `https://IP:8443` abre sin el
  aviso de «conexión no privada» y la cámara funciona.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

#: Siempre se piden de nuevo: si no, el iPhone se queda con la versión vieja.
_SIN_CACHE = {"index.html", "sw.js", "manifest.webmanifest", "registerSW.js"}
_PREFIJOS_API = ("api/", "health")


def dir_dist() -> Path:
    """`pwa/dist` en la raíz del repo (o lo que diga POS_PWA_DIST)."""
    env = os.environ.get("POS_PWA_DIST", "").strip()
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "pwa" / "dist"


def dir_certs() -> Path:
    """Donde la actualización deja los certificados HTTPS (fuera del repo)."""
    env = os.environ.get("POS_PWA_CERTS", "").strip()
    if env:
        return Path(env)
    from pos_uniformes.utils.config import runtime_base_dir

    return runtime_base_dir() / "data" / "certs_pwa"


def es_ruta_de_react(ruta: str) -> bool:
    """¿Un 404 en esta ruta debe devolver index.html? (puro, testeable).

    Sí para rutas de pantalla (`contar`, `catalogo/123`); no para la API ni
    para archivos (`assets/x.js`): un archivo que falta debe dar 404 de verdad.
    """
    ruta = ruta.lstrip("/")
    if ruta.startswith(_PREFIJOS_API):
        return False
    ultimo = ruta.rsplit("/", 1)[-1]
    return "." not in ultimo


class _EstaticosReact(StaticFiles):
    async def get_response(self, path, scope):  # type: ignore[override]
        try:
            resp = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or not es_ruta_de_react(path):
                raise
            resp = await super().get_response("index.html", scope)
        nombre = path.rsplit("/", 1)[-1] or "index.html"
        if nombre in _SIN_CACHE or resp.media_type == "text/html":
            resp.headers["Cache-Control"] = "no-cache"
        return resp


def montar(app: FastAPI, *, dist: Path | None = None, certs: Path | None = None) -> bool:
    """Monta la PWA en `/` y `/certificado`. Devuelve si había build que servir.

    Va al FINAL de main.py: un Mount en `/` atrapa todo lo que no atrapó antes
    una ruta de la API.
    """
    dist = dist or dir_dist()
    certs = certs or dir_certs()

    @app.get("/certificado", include_in_schema=False)
    def _certificado() -> FileResponse:
        raiz = certs / "rootCA.pem"
        if not raiz.exists():
            raise HTTPException(status_code=404, detail="Esta PC todavía no tiene certificado de la tienda.")
        # Con este tipo, Safari ofrece «descargar perfil» en vez de mostrar texto.
        return FileResponse(raiz, media_type="application/x-x509-ca-cert",
                            filename="certificado-tienda.pem")

    if not (dist / "index.html").exists():
        return False
    app.mount("/", _EstaticosReact(directory=str(dist), html=True), name="pwa_vendedora")
    return True
