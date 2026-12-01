"""Refrescos que se aplazan hasta que alguien necesita los datos (2026-12-01).

El ↻ del POS principal (`MainWindow.refresh_all`) corre después de casi cada
acción. Lo que no se está viendo no tiene por qué rehacerse en ese momento:
se marca como pendiente y se rehace la primera vez que algo lo lee.

Uso:

    pendientes.marcar("catalogo")          # en el ↻, en vez de refrescar
    if pendientes.tomar("catalogo"):       # antes de leer los datos
        refrescar_catalogo()
    pendientes.quitar("catalogo")          # al refrescar por cualquier camino
"""

from __future__ import annotations


class RefrescosPendientes:
    def __init__(self) -> None:
        self._pendientes: set[str] = set()

    def marcar(self, nombre: str) -> None:
        self._pendientes.add(nombre)

    def quitar(self, nombre: str) -> None:
        self._pendientes.discard(nombre)

    def esta_pendiente(self, nombre: str) -> bool:
        return nombre in self._pendientes

    def tomar(self, nombre: str) -> bool:
        """True si estaba pendiente (y deja de estarlo)."""
        if nombre in self._pendientes:
            self._pendientes.discard(nombre)
            return True
        return False
