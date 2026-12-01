"""El kiosko está partido en mixins que comparten `self`: ningún nombre repetido.

`QuoteSatelliteWindow` hereda de varios mixins (Conteos, catálogo, búsqueda,
flujo guiado, presupuestos guardados, carrito, Libreta), cada uno en su archivo
de `ui/`. Si dos de ellos, o uno y la ventana, definen un método o atributo con
el mismo nombre, Python usa el primero que encuentra y el otro queda tapado
sin ningún aviso: el kiosko seguiría abriendo, pero haría otra cosa.

Esta prueba lee el código (sin importar Qt) y truena si eso pasa, diciendo el
nombre y los archivos. Se agregó el 2026-11-30.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

_UI = Path(__file__).resolve().parents[2] / "ui" / "kiosko"
_VENTANA = _UI / "quote_satellite_window.py"
_CLASE_VENTANA = "QuoteSatelliteWindow"


def _arbol(ruta: Path) -> ast.Module:
    return ast.parse(ruta.read_text(encoding="utf-8"), filename=str(ruta))


def _clase(arbol: ast.Module, nombre: str) -> ast.ClassDef:
    for nodo in arbol.body:
        if isinstance(nodo, ast.ClassDef) and nodo.name == nombre:
            return nodo
    raise AssertionError(f"no encontré la clase {nombre}")


def _nombres_definidos(clase: ast.ClassDef) -> set[str]:
    """Métodos y atributos de clase que define el cuerpo de la clase."""
    nombres: set[str] = set()
    for nodo in clase.body:
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nombres.add(nodo.name)
        elif isinstance(nodo, ast.Assign):
            for destino in nodo.targets:
                if isinstance(destino, ast.Name):
                    nombres.add(destino.id)
        elif isinstance(nodo, ast.AnnAssign) and isinstance(nodo.target, ast.Name):
            nombres.add(nodo.target.id)
    return {n for n in nombres if not (n.startswith("__") and n.endswith("__"))}


def _mixins_de_la_ventana() -> list[tuple[str, Path]]:
    """(clase, archivo) de cada mixin que hereda la ventana, en orden."""
    arbol = _arbol(_VENTANA)
    origen: dict[str, str] = {}
    for nodo in arbol.body:
        if isinstance(nodo, ast.ImportFrom) and nodo.module:
            for alias in nodo.names:
                origen[alias.asname or alias.name] = nodo.module
    mixins = []
    for base in _clase(arbol, _CLASE_VENTANA).bases:
        if isinstance(base, ast.Name) and base.id.endswith("Mixin"):
            modulo = origen[base.id]
            mixins.append((base.id, _UI / f"{modulo.rsplit('.', 1)[-1]}.py"))
    return mixins


class KioskoSinChoquesDeNombresTests(unittest.TestCase):
    def test_encuentra_todos_los_mixins(self) -> None:
        # Si la lista se vacía (otro nombre de clase, otro import), la prueba
        # de abajo pasaría sin revisar nada.
        mixins = _mixins_de_la_ventana()
        self.assertGreaterEqual(len(mixins), 7, mixins)
        for clase, archivo in mixins:
            self.assertTrue(archivo.is_file(), (clase, archivo))

    def test_ningun_nombre_se_define_en_dos_partes(self) -> None:
        dueños: dict[str, list[str]] = {}
        partes = [(_CLASE_VENTANA, _VENTANA), *_mixins_de_la_ventana()]
        for clase, archivo in partes:
            for nombre in _nombres_definidos(_clase(_arbol(archivo), clase)):
                dueños.setdefault(nombre, []).append(f"{archivo.name}:{clase}")
        repetidos = {n: d for n, d in sorted(dueños.items()) if len(d) > 1}
        self.assertEqual(
            repetidos,
            {},
            "Estos nombres están definidos en más de una parte del kiosko; "
            "la primera de la lista tapa a las demás sin avisar.",
        )


if __name__ == "__main__":
    unittest.main()
