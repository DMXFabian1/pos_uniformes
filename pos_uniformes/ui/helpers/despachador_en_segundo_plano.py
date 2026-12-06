"""El despachador de impresión, sin trabar la pantalla del kiosko (2026-12-06).

Revisión a fondo de la Venta rápida para Navidad (Daniel: «no puedo permitir
que se caiga o trabe»). El kiosko tiene las impresoras, así que también
imprime lo que le mandan las otras PCs (`TrabajoDispatcher`). Ese despachador
corría con `QTimer.singleShot` en el hilo de la pantalla: cada 1.5 s abría
sesión y le preguntaba a la base si había trabajo. Con el Wi-Fi lento cada
pregunta trababa un poco la venta, y si la red se caía justo en ese momento la
pantalla se quedaba congelada hasta que los keepalives soltaban (~1 min).
Además `drain()` (al llegar un aviso de trabajo nuevo) procesaba toda la cola
de un jalón en el hilo de la pantalla.

Ahora:

- Las preguntas a la base (reclamar, marcar hecho o error, soltar reclamos
  vencidos) corren en un hilo propio.
- La impresión de cada trabajo se sigue haciendo EN EL HILO DE LA PANTALLA,
  exactamente como antes: los handlers usan Qt (impresora, imágenes, la pausa
  entre hojas de conteo) y no se mueven de hilo. El hilo de fondo la pide con
  una señal y espera a que termine.
- `drain()` ya no trabaja: solo despierta al hilo para que revise de una vez.

Los tiempos son los mismos de siempre: 1.5 s con la cola vacía, seguido si
hay trabajo, 30 s si la base no contesta.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal

from pos_uniformes.services.trabajos.trabajo_dispatcher import (
    DEFAULT_IDLE_INTERVAL_MS,
    DEFAULT_OFFLINE_INTERVAL_MS,
    TrabajoDispatcher,
)

logger = logging.getLogger(__name__)


class _Encargo:
    """Una función que el hilo de fondo le pide a la pantalla, y su respuesta."""

    def __init__(self, fn: Callable, args: tuple) -> None:
        self.fn = fn
        self.args = args
        self.listo = threading.Event()
        self.resultado = None
        self.error: BaseException | None = None

    def correr(self) -> None:
        try:
            self.resultado = self.fn(*self.args)
        except BaseException as exc:  # noqa: BLE001 — se le devuelve tal cual al hilo de fondo
            self.error = exc
        finally:
            self.listo.set()


class PuenteAPantalla(QObject):
    """Corre funciones en el hilo de la pantalla a pedido de otro hilo.

    Se crea en el hilo de la pantalla. `envolver(fn)` devuelve una función que,
    llamada desde otro hilo, hace que `fn` corra en la pantalla y espera su
    resultado (o su error). Llamada desde la pantalla misma, corre directo."""

    _pedido = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pedido.connect(self._atender, Qt.ConnectionType.QueuedConnection)
        self._cerrado = threading.Event()

    def _atender(self, encargo: _Encargo) -> None:
        encargo.correr()

    def cerrar(self) -> None:
        """La ventana se va: lo que se esté esperando se suelta con error."""
        self._cerrado.set()

    def _en_pantalla(self) -> bool:
        return QThread.currentThread() is self.thread()

    def correr_y_esperar(self, fn: Callable, *args):
        if self._en_pantalla():
            return fn(*args)
        encargo = _Encargo(fn, args)
        self._pedido.emit(encargo)
        # Sin tope: una impresión larga (hojas de conteo) tarda lo que tarda.
        # Solo se suelta si la ventana se cierra.
        while not encargo.listo.wait(0.5):
            if self._cerrado.is_set():
                raise RuntimeError("El kiosko se cerró antes de imprimir este trabajo.")
        if encargo.error is not None:
            raise encargo.error
        return encargo.resultado

    def envolver(self, fn: Callable) -> Callable:
        def _envuelta(*args):
            return self.correr_y_esperar(fn, *args)

        _envuelta.__name__ = getattr(fn, "__name__", "envuelta")
        return _envuelta

    def avisar(self, fn: Callable) -> Callable:
        """Como `envolver`, pero sin esperar: para avisos (`on_event`)."""

        def _aviso(*args):
            if self._en_pantalla():
                fn(*args)
                return
            if not self._cerrado.is_set():
                self._pedido.emit(_Encargo(fn, args))

        return _aviso


class DespachadorEnSegundoPlano:
    """Mueve el ciclo de `TrabajoDispatcher` a un hilo propio.

    Tiene `drain()`, `start()`, `stop()` e `is_running()` como el despachador,
    para que el kiosko lo use igual."""

    def __init__(
        self,
        despachador: TrabajoDispatcher,
        *,
        connectivity_probe: Callable[[], bool] | None = None,
        idle_interval_ms: int = DEFAULT_IDLE_INTERVAL_MS,
        offline_interval_ms: int = DEFAULT_OFFLINE_INTERVAL_MS,
        puente: PuenteAPantalla | None = None,
    ) -> None:
        self._despachador = despachador
        self._probe = connectivity_probe
        self._idle_s = idle_interval_ms / 1000
        self._offline_s = offline_interval_ms / 1000
        self._puente = puente
        self._despertar = threading.Event()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None

    def start(self) -> None:
        if self._hilo is not None and self._hilo.is_alive():
            return
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name="despachador-impresion")
        self._hilo.start()

    def stop(self) -> None:
        self._parar.set()
        self._despertar.set()
        if self._puente is not None:
            self._puente.cerrar()

    def is_running(self) -> bool:
        return self._hilo is not None and self._hilo.is_alive() and not self._parar.is_set()

    def drain(self, *_args) -> None:
        """Que revise la cola ya (llegó un trabajo, o volvió la base). No espera."""
        self._despertar.set()

    def _una_vuelta(self) -> float:
        """Revisa la cola una vez. Devuelve cuántos segundos esperar."""
        if self._probe is not None:
            try:
                en_linea = bool(self._probe())
            except Exception:  # noqa: BLE001
                en_linea = False
            if not en_linea:
                return self._offline_s
        try:
            resultado = self._despachador.poll_once()
        except Exception:  # noqa: BLE001 — nunca tumbar el hilo
            logger.warning("Despachador: falló una vuelta; se reintenta", exc_info=True)
            return self._offline_s
        if self._despachador.ultimo_poll_sin_base:
            return self._offline_s
        return 0.0 if resultado is not None else self._idle_s

    def _bucle(self) -> None:
        while not self._parar.is_set():
            # Se limpia ANTES de revisar: un aviso que llega mientras se
            # revisa hace que la espera de abajo regrese al instante.
            self._despertar.clear()
            espera = self._una_vuelta()
            if espera > 0:
                self._despertar.wait(espera)
