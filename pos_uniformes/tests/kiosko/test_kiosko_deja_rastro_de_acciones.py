"""Las acciones que cambian algo en el kiosko dejan una línea en el log.

Desde el 2026-11-30, guardar, emitir o cancelar un presupuesto, borrar uno
local, y abrir, eliminar o reasignar una jornada de conteo escriben
`logger.info(...)` con quién lo hizo (el usuario, la empleada que atiende o
el gafete de quien cuenta). Queda en `logs/kiosko.log` con el nivel normal,
así que después se puede saber quién hizo qué y a qué hora.

Lee el código sin importar Qt, así que corre con `--fast`.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

_UI = Path(__file__).resolve().parents[2] / "ui" / "kiosko"

ACCIONES = {
    "quote_satellite_window.py": ("_persist_quote",),
    "quote_satellite_presupuestos.py": (
        "_handle_emit_selected_quote",
        "_handle_cancel_quote",
        "_handle_delete_offline_quote",
    ),
    "quote_satellite_conteos.py": (
        "_conteos_contar_en_pantalla",   # «Contar ›» y «Ya conté» abren por aquí
        "_conteos_eliminar",
        "_conteos_reasignar",
    ),
}


def _metodos(archivo: str) -> dict[str, ast.FunctionDef]:
    arbol = ast.parse((_UI / archivo).read_text(encoding="utf-8"))
    return {
        n.name: n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef)
    }


def _anota_info(metodo: ast.FunctionDef) -> bool:
    for nodo in ast.walk(metodo):
        if (
            isinstance(nodo, ast.Call)
            and isinstance(nodo.func, ast.Attribute)
            and nodo.func.attr == "info"
            and isinstance(nodo.func.value, ast.Name)
            and nodo.func.value.id == "logger"
        ):
            return True
    return False


class KioskoDejaRastroDeAccionesTests(unittest.TestCase):
    def test_cada_accion_anota_en_el_log(self) -> None:
        sin_rastro = []
        for archivo, nombres in ACCIONES.items():
            metodos = _metodos(archivo)
            for nombre in nombres:
                self.assertIn(nombre, metodos, f"{archivo}: ya no existe {nombre}")
                if not _anota_info(metodos[nombre]):
                    sin_rastro.append(f"{archivo}:{nombre}")
        self.assertEqual(sin_rastro, [], "Estas acciones ya no dejan logger.info(...)")


if __name__ == "__main__":
    unittest.main()
