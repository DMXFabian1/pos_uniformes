"""Medidor de trabas del kiosko (2026-12-06).

Revisión a fondo de la Venta rápida para Navidad (Daniel: «no puedo permitir
que se caiga o trabe»). Cuando el kiosko se trababa o se cerraba solo, en
`kiosko.log` no quedaba nada: no había forma de saber qué estaba haciendo la
pantalla en ese momento. Esto lo anota, sin cambiar nada de lo que se ve:

- **Trabas.** Un reloj en la pantalla late cada 250 ms; un hilo aparte revisa
  que siga latiendo. Si deja de latir más de `UMBRAL_S` segundos, el hilo
  copia en el log en qué parte del código estaba la pantalla (la pila), y
  cuando vuelve anota cuánto duró. Una ventana de aviso abierta NO cuenta: la
  pantalla sigue respondiendo mientras espera.
- **Cierres de golpe.** `faulthandler` escribe en `logs/kiosko_fallas.log`
  la pila de todos los hilos si el proceso muere por un error de Qt o de
  Windows (de esos que no pasan por el excepthook de Python).

Nunca lanza: si algo falla al instalarlo, el kiosko sigue igual.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger("medidor_de_trabas")

#: Segundos sin latir para anotarlo como traba.
UMBRAL_S = 2.0
#: Cada cuánto late el reloj de la pantalla.
LATIDO_MS = 250
#: Cada cuánto revisa el hilo vigilante.
REVISION_S = 0.5
#: Renglones de la pila que se copian al log (los más cercanos a la traba).
RENGLONES_DE_PILA = 25
#: Archivo para los cierres de golpe, junto a kiosko.log.
ARCHIVO_FALLAS = "kiosko_fallas.log"


def pila_del_hilo(hilo_id: int) -> str:
    """La pila actual de un hilo, como texto (vacío si ya no existe)."""
    marco = sys._current_frames().get(hilo_id)  # noqa: SLF001 — es la forma estándar
    if marco is None:
        return ""
    renglones = traceback.format_stack(marco)
    return "".join(renglones[-RENGLONES_DE_PILA:]).rstrip()


class Vigilante:
    """La lógica sin Qt ni hilos: se le dice cuándo latió y se le pregunta.

    `revisar(ahora)` devuelve el texto a anotar, o None. Una traba se anota
    UNA vez al pasar el umbral (con la pila) y otra al terminar (cuánto duró).
    """

    def __init__(self, *, umbral_s: float = UMBRAL_S, pila: Callable[[], str] | None = None,
                 reloj: Callable[[], float] = time.monotonic) -> None:
        self._umbral = umbral_s
        self._pila = pila or (lambda: "")
        self._reloj = reloj
        self._ultimo = reloj()
        self._trabada_desde: float | None = None
        self._lock = threading.Lock()

    def latio(self) -> str | None:
        """La pantalla respondió. Si venía de una traba, el texto de su fin."""
        ahora = self._reloj()
        with self._lock:
            antes, self._ultimo = self._ultimo, ahora
            desde, self._trabada_desde = self._trabada_desde, None
        if desde is None:
            return None
        return f"La pantalla volvió a responder tras {ahora - antes:.1f} s trabada."

    def revisar(self, ahora: float | None = None) -> str | None:
        ahora = self._reloj() if ahora is None else ahora
        with self._lock:
            quieta = ahora - self._ultimo
            if quieta < self._umbral or self._trabada_desde is not None:
                return None
            self._trabada_desde = ahora
        pila = self._pila() or "(sin pila)"
        return f"La pantalla lleva {quieta:.1f} s sin responder. Estaba en:\n{pila}"


class MedidorDeTrabas:
    """El reloj en la pantalla y el hilo que lo vigila."""

    def __init__(self, *, umbral_s: float = UMBRAL_S, latido_ms: int = LATIDO_MS,
                 revision_s: float = REVISION_S) -> None:
        from PyQt6.QtCore import QTimer

        hilo_pantalla = threading.current_thread().ident
        self.vigilante = Vigilante(umbral_s=umbral_s, pila=lambda: pila_del_hilo(hilo_pantalla))
        self._revision_s = revision_s
        self._parar = threading.Event()
        self._reloj = QTimer()
        self._reloj.setInterval(latido_ms)
        self._reloj.timeout.connect(self._latir)
        self._hilo = threading.Thread(target=self._vigilar, daemon=True, name="medidor-de-trabas")

    def iniciar(self) -> None:
        self.vigilante.latio()
        self._reloj.start()
        self._hilo.start()

    def detener(self) -> None:
        self._parar.set()
        self._reloj.stop()

    def _latir(self) -> None:
        texto = self.vigilante.latio()
        if texto:
            logger.warning(texto)

    def _vigilar(self) -> None:
        while not self._parar.wait(self._revision_s):
            try:
                texto = self.vigilante.revisar()
                if texto:
                    logger.warning(texto)
            except Exception:  # noqa: BLE001 — el medidor nunca tumba nada
                logger.debug("El medidor de trabas no pudo revisar", exc_info=True)


_archivo_fallas = None  # abierto todo el proceso: faulthandler escribe ahí al morir


def activar_registro_de_cierres(carpeta_logs: Path) -> Path | None:
    """`faulthandler` a `kiosko_fallas.log`. None si no se pudo."""
    global _archivo_fallas
    try:
        import faulthandler

        carpeta_logs.mkdir(parents=True, exist_ok=True)
        ruta = carpeta_logs / ARCHIVO_FALLAS
        _archivo_fallas = open(ruta, "a", encoding="utf-8")  # noqa: SIM115 — vive todo el proceso
        _archivo_fallas.write(f"\n=== Kiosko abierto {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        _archivo_fallas.flush()
        faulthandler.enable(file=_archivo_fallas, all_threads=True)
        return ruta
    except Exception:  # noqa: BLE001
        logger.debug("No se pudo activar el registro de cierres", exc_info=True)
        return None


def instalar(carpeta_logs: Path | None) -> MedidorDeTrabas | None:
    """Arranca el medidor y el registro de cierres. Llamar desde la pantalla,
    con la QApplication ya creada. Devuelve el medidor (hay que guardarlo)."""
    if carpeta_logs is not None:
        activar_registro_de_cierres(carpeta_logs)
    try:
        medidor = MedidorDeTrabas()
        medidor.iniciar()
        logger.info("Medidor de trabas activo (avisa a los %.0f s sin responder).", UMBRAL_S)
        return medidor
    except Exception:  # noqa: BLE001
        logger.warning("No se pudo arrancar el medidor de trabas", exc_info=True)
        return None
