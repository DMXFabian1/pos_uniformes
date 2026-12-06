"""La venta siguiente no espera a que suba la anterior (6 dic 2026).

Revisión a fondo de la Venta rápida para Navidad: «no puedo permitir que se
caiga o trabe». La subida de la Libreta a la base tenía puesto el candado del
archivo de pendientes todo el rato; anotar la venta siguiente (en el hilo de
la pantalla) esperaba a que terminara. Con una subida de 3 s, la venta de
atrás se trababa 2.8 s; con el Wi-Fi caído a media subida, hasta un minuto.

Ahora el candado del archivo solo se usa para leer y escribir, y un candado
aparte hace que haya una sola subida a la vez. Lo que se anota mientras se
sube se conserva; lo que no sube queda con su intento anotado.
"""

from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pos_uniformes.services.libreta import libreta_local_queue_service as cola


def _venta(uuid: str) -> dict:
    return {"operacion_uuid": uuid, "employee_code": "VEND-2", "tipo": "venta", "items": [], "monto_total": "100"}


class _SesionDePrueba:
    """Sesión falsa: `begin_nested` puede tardar (red lenta) o fallar."""

    def __init__(self, *, tarda: float = 0.0, falla_en: set[str] | None = None) -> None:
        self.tarda = tarda
        self.falla_en = falla_en or set()
        self.subiendo = threading.Event()
        self.actual: dict | None = None
        self.commits = 0

    @contextlib.contextmanager
    def begin_nested(self):
        self.subiendo.set()
        time.sleep(self.tarda)
        yield

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass


class SubidaSinTrabarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raiz = Path(tempfile.mkdtemp(prefix="subida_sin_trabar_"))
        (self.raiz / "data").mkdir()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        for p in (
            patch.object(cola, "satellite_data_dir", return_value=self.raiz),
            patch.object(cola, "_avisar_rescates", lambda s: None),
            patch.object(cola, "_conciliar_respaldos", lambda s: None),
            patch.object(cola, "_avisar_a_daniel", lambda s, v: None),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _subir_con(self, sesion: _SesionDePrueba):
        def _subir(session, entry):
            if entry.get("operacion_uuid") in sesion.falla_en:
                raise ValueError("la base rechazó esta venta")

        return patch.object(cola, "_subir", _subir), patch.object(cola, "_ya_esta_en_la_base", lambda s, e: False)

    def _uuids(self) -> list[str]:
        return [e["operacion_uuid"] for e in cola.pendientes()]

    def test_anotar_no_espera_a_la_subida(self):
        cola.encolar_operacion(_venta("a"))
        sesion = _SesionDePrueba(tarda=1.5)
        p1, p2 = self._subir_con(sesion)
        with p1, p2:
            hilo = threading.Thread(target=cola.drenar_pendientes, args=(sesion,))
            hilo.start()
            self.assertTrue(sesion.subiendo.wait(2))
            inicio = time.perf_counter()
            cola.encolar_operacion(_venta("b"))     # la venta siguiente
            espera = time.perf_counter() - inicio
            hilo.join()
        self.assertLess(espera, 0.5, f"anotar esperó {espera:.2f} s a la subida")
        # «a» subió y se quitó; «b» llegó durante la subida y se queda.
        self.assertEqual(self._uuids(), ["b"])

    def test_la_que_no_sube_se_queda_con_su_intento_y_en_su_lugar(self):
        for u in ("a", "b", "c"):
            cola.encolar_operacion(_venta(u))
        sesion = _SesionDePrueba(falla_en={"b"})
        p1, p2 = self._subir_con(sesion)
        with p1, p2:
            self.assertEqual(cola.drenar_pendientes(sesion), 2)
        quedan = cola.pendientes()
        self.assertEqual([e["operacion_uuid"] for e in quedan], ["b"])
        self.assertEqual(quedan[0]["intentos"], 1)
        self.assertIn("rechazó", quedan[0]["ultimo_error"])

    def test_lo_anotado_durante_la_subida_va_despues_de_la_fallida(self):
        cola.encolar_operacion(_venta("a"))
        sesion = _SesionDePrueba(tarda=0.5, falla_en={"a"})
        p1, p2 = self._subir_con(sesion)
        with p1, p2:
            hilo = threading.Thread(target=cola.drenar_pendientes, args=(sesion,))
            hilo.start()
            self.assertTrue(sesion.subiendo.wait(2))
            cola.encolar_operacion(_venta("nueva"))
            hilo.join()
        self.assertEqual(self._uuids(), ["a", "nueva"])
        self.assertEqual(cola.pendientes()[0]["intentos"], 1)

    def test_una_que_no_subio_nunca_se_pierde(self):
        """Si mientras se subía el archivo se apartó (dañado) y se empezó otro,
        la venta que no subió se vuelve a poner."""
        cola.encolar_operacion(_venta("a"))
        sesion = _SesionDePrueba(tarda=0.3, falla_en={"a"})
        p1, p2 = self._subir_con(sesion)
        with p1, p2:
            hilo = threading.Thread(target=cola.drenar_pendientes, args=(sesion,))
            hilo.start()
            self.assertTrue(sesion.subiendo.wait(2))
            cola._queue_path().write_text(json.dumps([_venta("otra")]), encoding="utf-8")
            hilo.join()
        self.assertEqual(self._uuids(), ["otra", "a"])

    def test_si_la_red_se_cae_la_cola_queda_intacta(self):
        for u in ("a", "b"):
            cola.encolar_operacion(_venta(u))
        sesion = _SesionDePrueba()

        def _subir(session, entry):
            raise OSError("sin red")

        with patch.object(cola, "_subir", _subir), patch.object(cola, "_ya_esta_en_la_base", lambda s, e: False), \
             patch.object(cola, "_es_de_red", lambda exc: True):
            with self.assertRaises(OSError):
                cola.drenar_pendientes(sesion)
        self.assertEqual(self._uuids(), ["a", "b"])
        self.assertEqual(sesion.commits, 0)

    def test_dos_subidas_a_la_par_no_suben_dos_veces(self):
        cola.encolar_operacion(_venta("a"))
        subidas: list[str] = []
        sesion = _SesionDePrueba(tarda=0.3)

        def _subir(session, entry):
            subidas.append(entry["operacion_uuid"])

        with patch.object(cola, "_subir", _subir), \
             patch.object(cola, "_ya_esta_en_la_base", lambda s, e: e["operacion_uuid"] in subidas):
            hilos = [threading.Thread(target=cola.drenar_pendientes, args=(sesion,)) for _ in range(2)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
        self.assertEqual(subidas, ["a"])
        self.assertEqual(self._uuids(), [])


class DespuesDeSubirTests(unittest.TestCase):
    def test_sin_uuid_se_reconocen_por_contenido_y_cuenta_repetidas(self):
        corte = {"fecha": "2026-12-06", "monto_final": "100"}
        # Dos cortes idénticos en el archivo; se leyó uno y subió: queda uno.
        self.assertEqual(cola._despues_de_subir([corte, dict(corte)], [corte], [None]), [corte])

    def test_cortes_que_llegan_durante_la_subida_se_quedan(self):
        viejo = {"fecha": "2026-12-05", "monto_final": "50"}
        nuevo = {"fecha": "2026-12-06", "monto_final": "80"}
        self.assertEqual(cola._despues_de_subir([viejo, nuevo], [viejo], [None]), [nuevo])


if __name__ == "__main__":
    unittest.main()
