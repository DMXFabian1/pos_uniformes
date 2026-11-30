"""Ningún `except Exception: pass` mudo en services/, api/, database/, utils/
ni en el kiosko (`ui/quote_satellite_*.py`).

Hasta 2026-11-30 había unos 140: si algo fallaba ahí, el programa seguía
(eso está bien y no cambia) pero no quedaba ni una línea para saber qué pasó.
Ahora cada uno deja `logger.debug(..., exc_info=True)`, que se ve en
`data/logs/pos.log` con `POS_UNIFORMES_LOG_NIVEL=DEBUG` (ver
utils/log_rotativo.py). En el kiosko se ven en `logs/kiosko.log` con la misma
variable (desde 2026-11-30).

Lee el código sin importarlo, así que corre con `--fast`.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
_CARPETAS = ("services", "api", "database", "utils")
# Del resto de ui/ solo el kiosko, por ahora.
_ARCHIVOS_UI = ("ui/quote_satellite_*.py",)

# El código que escribe los logs no puede loguear su propia falla.
EXCEPCIONES = {
    "utils/satellite_excepthook.py",
    "utils/kiosk_logging.py",
    "utils/log_rotativo.py",
}


def _es_mudo(handler: ast.ExceptHandler) -> bool:
    amplio = handler.type is None or (
        isinstance(handler.type, ast.Name) and handler.type.id in {"Exception", "BaseException"}
    )
    if not amplio or len(handler.body) != 1:
        return False
    unico = handler.body[0]
    if isinstance(unico, (ast.Pass, ast.Continue)):
        return True
    return isinstance(unico, ast.Return) and (unico.value is None or isinstance(unico.value, ast.Constant))


def _archivos():
    for carpeta in _CARPETAS:
        yield from sorted((_RAIZ / carpeta).rglob("*.py"))
    for patron in _ARCHIVOS_UI:
        yield from sorted(_RAIZ.glob(patron))


def _mudos() -> list[str]:
    encontrados = []
    for archivo in _archivos():
        rel = archivo.relative_to(_RAIZ).as_posix()
        if "__pycache__" in archivo.parts or rel in EXCEPCIONES:
            continue
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ExceptHandler) and _es_mudo(nodo):
                encontrados.append(f"{rel}:{nodo.lineno}")
    return encontrados


class ErroresConRastroTests(unittest.TestCase):
    def test_ningun_error_se_traga_sin_dejar_rastro(self) -> None:
        self.assertEqual(
            _mudos(), [],
            "Estos except se tragan el error sin dejar rastro. Agrega "
            "`logger.debug(\"...\", exc_info=True)` (o un warning si importa).",
        )

    def test_revisa_el_kiosko(self) -> None:
        kiosko = [a for a in _archivos() if a.name.startswith("quote_satellite_")]
        self.assertGreaterEqual(len(kiosko), 8, kiosko)

    def test_las_excepciones_existen(self) -> None:
        for rel in EXCEPCIONES:
            self.assertTrue((_RAIZ / rel).exists(), rel)


if __name__ == "__main__":
    unittest.main()
