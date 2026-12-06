"""El despachador de impresión ya no pregunta a la base en el hilo de la
pantalla (revisión de la Venta rápida, 2026-12-06).

Antes el kiosko le preguntaba a la base cada 1.5 s con QTimer en el hilo de la
pantalla, y `drain()` procesaba toda la cola ahí mismo: con el Wi-Fi lento o
caído, la venta se trababa. Ahora las preguntas van en un hilo propio y la
impresión sigue en la pantalla, como siempre.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import EstadoTrabajo, TipoTrabajo
from pos_uniformes.services.trabajos import trabajos_service as svc
from pos_uniformes.services.trabajos.trabajo_dispatcher import TrabajoDispatcher


class DespachadorEnSegundoPlanoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from pos_uniformes.ui.helpers.despachador_en_segundo_plano import PuenteAPantalla

        carpeta = Path(tempfile.mkdtemp(prefix="despachador_fondo_"))
        self.addCleanup(shutil.rmtree, carpeta, True)
        # Archivo (no :memory:): el hilo de fondo abre su propia conexión.
        self.engine = create_engine(
            f"sqlite:///{carpeta / 'cola.db'}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.hilos_de_base: set[str] = set()
        self.hilos_de_impresion: list[threading.Thread] = []
        self.hilos_de_aviso: list[threading.Thread] = []
        self.impresos: list[str] = []
        self.puente = PuenteAPantalla()
        self.addCleanup(self.puente.deleteLater)

    def _sesion(self) -> Session:
        self.hilos_de_base.add(threading.current_thread().name)
        return Session(self.engine)

    def _imprimir(self, trabajo) -> None:
        self.hilos_de_impresion.append(threading.current_thread())
        self.impresos.append(svc.texto_de_ticket(trabajo))

    def _sembrar(self, texto: str) -> int:
        s = Session(self.engine)
        t = svc.enviar_ticket(s, texto)
        s.commit()
        tid = t.id
        s.close()
        return tid

    def _fondo(self, handler=None, *, probe=None, idle_ms: int = 50, **kw):
        from pos_uniformes.ui.helpers.despachador_en_segundo_plano import DespachadorEnSegundoPlano

        despachador = TrabajoDispatcher(
            self._sesion,
            {TipoTrabajo.TICKET: self.puente.envolver(handler or self._imprimir)},
            on_event=self.puente.avisar(lambda *a: self.hilos_de_aviso.append(threading.current_thread())),
            **kw,
        )
        fondo = DespachadorEnSegundoPlano(
            despachador, connectivity_probe=probe, idle_interval_ms=idle_ms,
            offline_interval_ms=60_000, puente=self.puente,
        )
        self.addCleanup(fondo.stop)
        return fondo

    def _esperar(self, condicion, segundos: float = 5.0) -> bool:
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            self.app.processEvents()
            if condicion():
                return True
            time.sleep(0.01)
        return False

    def _estado(self, tid: int) -> EstadoTrabajo:
        s = Session(self.engine)
        try:
            return svc.obtener(s, tid).estado
        finally:
            s.close()

    def test_la_base_en_su_hilo_y_la_impresion_en_la_pantalla(self) -> None:
        tid = self._sembrar("TICKET 1")
        self._fondo().start()
        self.assertTrue(self._esperar(lambda: self._estado(tid) == EstadoTrabajo.HECHO))
        self.assertEqual(self.impresos, ["TICKET 1"])
        self.assertEqual(self.hilos_de_impresion, [threading.main_thread()])
        self.assertTrue(self._esperar(lambda: self.hilos_de_aviso == [threading.main_thread()]))
        self.assertTrue(self.hilos_de_base)
        self.assertNotIn(threading.main_thread().name, self.hilos_de_base)

    def test_drain_no_trabaja_en_la_pantalla_y_despierta_al_hilo(self) -> None:
        fondo = self._fondo(idle_ms=60_000)
        fondo.start()
        time.sleep(0.2)                     # ya revisó (vacía) y duerme 60 s
        tid = self._sembrar("LLEGÓ")
        inicio = time.perf_counter()
        fondo.drain()                        # lo que hace el aviso NOTIFY
        self.assertLess(time.perf_counter() - inicio, 0.05)
        self.assertTrue(self._esperar(lambda: self._estado(tid) == EstadoTrabajo.HECHO, 3))

    def test_si_la_impresora_falla_se_anota_el_error(self) -> None:
        tid = self._sembrar("ROMPE")

        def _falla(trabajo):
            raise RuntimeError("impresora sin papel")

        self._fondo(_falla, max_intentos=1).start()
        self.assertTrue(self._esperar(lambda: self._estado(tid) == EstadoTrabajo.ERROR))
        s = Session(self.engine)
        self.assertEqual(svc.obtener(s, tid).error_msg, "impresora sin papel")
        s.close()

    def test_sin_base_no_abre_conexion(self) -> None:
        self._sembrar("ESPERA")
        self._fondo(probe=lambda: False).start()
        time.sleep(0.3)
        self.assertEqual(self.hilos_de_base, set())

    def test_varios_trabajos_seguidos(self) -> None:
        ids = [self._sembrar(f"T{i}") for i in range(3)]
        self._fondo(idle_ms=60_000).start()
        self.assertTrue(self._esperar(lambda: all(self._estado(t) == EstadoTrabajo.HECHO for t in ids)))
        self.assertEqual(self.impresos, ["T0", "T1", "T2"])

    def test_stop_para_el_hilo(self) -> None:
        fondo = self._fondo()
        fondo.start()
        self.assertTrue(fondo.is_running())
        fondo.stop()
        self.assertFalse(fondo.is_running())

    def test_desde_la_pantalla_el_puente_corre_directo(self) -> None:
        self.assertEqual(self.puente.correr_y_esperar(lambda x: x * 2, 21), 42)


if __name__ == "__main__":
    unittest.main()
