"""Correr un trabajo lento sin congelar la pantalla (2026-12-01).

Daniel: «la PC principal está teniendo problemas para gestionar ventas y
añadir clientes en la misma operación». La credencial del cliente nuevo se
genera abriendo un navegador escondido, y eso tomaba varios segundos en el
hilo de la pantalla: el kiosko se quedaba sin responder.

`correr_sin_congelar` hace el trabajo en otro hilo y, mientras tanto, la
pantalla sigue pintándose y enseña un aviso de espera que no deja tocar
nada más (igual que antes, cuando el kiosko esperaba, pero sin congelarse).
Devuelve lo mismo que el trabajo, o levanta la misma excepción.

El trabajo NO debe tocar widgets de Qt: solo datos (base, archivos, procesos).
"""

from __future__ import annotations

import threading
from typing import Callable, TypeVar

from PyQt6.QtCore import QEventLoop, Qt, QTimer
from PyQt6.QtWidgets import QProgressDialog, QWidget

T = TypeVar("T")

#: Cada cuánto se revisa si el trabajo ya terminó.
INTERVALO_MS = 40
#: Si el trabajo acaba antes, ni se ve el aviso (no parpadea).
AVISO_DESPUES_DE_MS = 350


def correr_sin_congelar(parent: QWidget | None, texto: str, trabajo: Callable[[], T]) -> T:
    resultado: dict = {}

    def _hilo() -> None:
        try:
            resultado["valor"] = trabajo()
        except BaseException as exc:  # noqa: BLE001 — se vuelve a levantar en la pantalla
            resultado["error"] = exc

    hilo = threading.Thread(target=_hilo, daemon=True, name="sin-congelar")
    hilo.start()
    hilo.join(AVISO_DESPUES_DE_MS / 1000)
    if hilo.is_alive():
        aviso = QProgressDialog(texto, None, 0, 0, parent)
        aviso.setWindowTitle("Un momento")
        aviso.setWindowModality(Qt.WindowModality.ApplicationModal)
        aviso.setMinimumDuration(0)
        aviso.setCancelButton(None)
        aviso.setAutoClose(False)
        aviso.setAutoReset(False)
        aviso.show()
        espera = QEventLoop()
        revisar = QTimer()
        revisar.setInterval(INTERVALO_MS)
        revisar.timeout.connect(lambda: None if hilo.is_alive() else espera.quit())
        revisar.start()
        if hilo.is_alive():
            espera.exec()
        revisar.stop()
        aviso.close()
        aviso.deleteLater()
        hilo.join()
    if "error" in resultado:
        raise resultado["error"]
    return resultado.get("valor")
