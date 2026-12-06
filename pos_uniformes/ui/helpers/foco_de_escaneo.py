"""El cursor siempre regresa al campo de escribir en Venta rápida y Consultar.

Pedido de Dany (6 dic 2026): «siempre quiero que esté el focus para escribir
en venta rápida y kiosko también». Antes el cursor se quedaba donde cayera:
en el botón que se acababa de tocar (+, quitar, cobrar…), en el botón que
abrió un diálogo al cerrarlo, o en ningún lado si ese botón desaparecía. Lo
siguiente que leía el escáner se perdía.

Cómo funciona: escucha `QApplication.focusChanged`. Si, estando en una de
esas páginas, el cursor cae dentro de la ventana del kiosko en algo que no
sirve para escribir (un botón, una tabla, nada), lo regresa al campo que
toca. No se mete cuando:

- el cursor está en otra cosa donde se escribe (cantidad, un nombre…),
- hay un diálogo o un menú abierto (esos tienen sus propios campos),
- la ventana del kiosko no es la activa (otra app, otra ventana).
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)


def sirve_para_escribir(widget: QWidget | None) -> bool:
    """True si en ese widget se puede teclear (y por eso no hay que quitarle el cursor)."""
    if widget is None:
        return False
    if isinstance(widget, QLineEdit):
        return not widget.isReadOnly()
    if isinstance(widget, (QTextEdit, QPlainTextEdit)):
        return not widget.isReadOnly()
    if isinstance(widget, QAbstractSpinBox):
        return not widget.isReadOnly()
    if isinstance(widget, QComboBox):
        return widget.isEditable()
    return False


class FocoDeEscaneo(QObject):
    """Mantiene el cursor en el campo de escribir de la página activa.

    `ventana`: la ventana del kiosko.
    `destino`: función que devuelve qué hacer para enfocar, o None si la página
    activa no lleva foco fijo. Se consulta en cada cambio, así sirve para varias
    páginas (Consultar y Venta rápida) y para el gafete de Venta rápida.
    """

    def __init__(self, ventana: QWidget, destino: Callable[[], Callable[[], None] | None]) -> None:
        super().__init__(ventana)
        self._ventana = ventana
        self._destino = destino
        self._pendiente = False
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._al_cambiar_foco)

    def _hay_que_regresar(self) -> Callable[[], None] | None:
        if not self._ventana.isVisible() or not self._ventana.isActiveWindow():
            return None
        if QApplication.activeModalWidget() is not None:
            return None
        if QApplication.activePopupWidget() is not None:
            return None
        enfocar = self._destino()
        if enfocar is None:
            return None
        actual = QApplication.focusWidget()
        if actual is not None:
            if actual.window() is not self._ventana:
                return None
            if sirve_para_escribir(actual):
                return None
        return enfocar

    def _al_cambiar_foco(self, _antes: QWidget | None, _ahora: QWidget | None) -> None:
        if self._pendiente:
            return
        if self._hay_que_regresar() is None:
            return
        # Se espera al siguiente ciclo: el clic o el cierre del diálogo
        # terminan primero y luego se regresa el cursor.
        self._pendiente = True
        QTimer.singleShot(0, self._regresar)

    def _regresar(self) -> None:
        self._pendiente = False
        enfocar = self._hay_que_regresar()
        if enfocar is not None:
            enfocar()
