"""La franja «Programa» del kiosko se entera sola cuando Daniel aprueba o
rechaza una propuesta (2026-11-10: «ya aprobé y no hubo cambios inmediatos»).

Sin base: la lectura del programa es falsa.
"""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.ui.helpers import quick_sale_programa_helper as ph
from pos_uniformes.ui.helpers.quick_sale_programa_helper import _Leido, aviso_de_respuesta
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

ESPERANDO = _Leido(7, "Maximoda Club", "CLUB", "Maximoda Profesional")
APROBADO = _Leido(7, "Maximoda Profesional", "PROFESIONAL", None)
RECHAZADO = _Leido(7, "Maximoda Club", "CLUB", None)


class AvisoTests(unittest.TestCase):
    def test_aprobado(self) -> None:
        self.assertEqual(aviso_de_respuesta("Ana", ESPERANDO, APROBADO), "✅ Aprobado: Ana ya es miembro de Maximoda Profesional")

    def test_no_aprobado(self) -> None:
        self.assertIn("no se aprobó", aviso_de_respuesta("Ana", ESPERANDO, RECHAZADO))

    def test_sigue_esperando_no_dice_nada(self) -> None:
        self.assertIsNone(aviso_de_respuesta("Ana", ESPERANDO, ESPERANDO))
        self.assertIsNone(aviso_de_respuesta("Ana", RECHAZADO, RECHAZADO))

    def test_sin_porcentajes(self) -> None:
        for despues in (APROBADO, RECHAZADO):
            self.assertNotIn("%", aviso_de_respuesta("Ana", ESPERANDO, despues))


class FranjaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _kiosko(self, lecturas):
        w = QuickSaleWidget(SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True))
        self.addCleanup(w.deleteLater)
        w._employee_code = "VEND-2"
        w._cliente = {"id": 7, "codigo": "CLI-000007", "nombre": "Ana López", "en_linea": True}
        cola = list(lecturas)
        self.hilos_de_lectura: list[str] = []

        def consultar(_cliente_id):
            # 2026-12-16: la revisión cada 15 s lee en un hilo aparte; aquí se
            # anota en cuál, para comprobar que no es el de la pantalla.
            import threading

            self.hilos_de_lectura.append(threading.current_thread().name)
            valor = cola.pop(0) if len(cola) > 1 else cola[0]
            if isinstance(valor, Exception):
                raise valor
            return valor

        parche = patch.object(ph, "_consultar_programa", side_effect=consultar)
        parche.start()
        self.addCleanup(parche.stop)
        w._flash_scan_hint = MagicMock()
        return w

    def _esperar_respuesta(self, w, segundos: float = 3.0) -> None:
        """La lectura de la revisión vuelve a la pantalla por su cuenta."""
        import time

        hilo = getattr(w, "_programa_hilo", None)
        self.assertIsNotNone(hilo, "no se lanzó la lectura")
        hilo.join(segundos)
        self.assertFalse(hilo.is_alive(), "la lectura nunca terminó")
        tope = time.monotonic() + segundos
        while time.monotonic() < tope:
            self.app.processEvents()
            if getattr(w, "_programa_leido", None) is not self._antes_de_revisar:
                break
            time.sleep(0.01)
        self.app.processEvents()

    def _revisar(self, w) -> None:
        self._antes_de_revisar = w._programa_leido
        w._revisar_propuesta()
        self._esperar_respuesta(w)

    def test_mientras_espera_vigila_y_al_aprobar_cambia_solo(self) -> None:
        w = self._kiosko([ESPERANDO, APROBADO])
        w._pintar_programa_bar()
        self.assertIn("esperando aprobación", w._programa_label.text())
        self.assertTrue(w._programa_timer.isActive())
        self.assertEqual(w._programa_timer.interval(), ph.REVISAR_PROPUESTA_MS)

        self._antes_de_revisar = w._programa_leido
        w._programa_timer.timeout.emit()
        self._esperar_respuesta(w)
        self.assertEqual(w._programa_label.text(), "★ Miembro Maximoda Profesional")
        w._flash_scan_hint.assert_called_once_with("✅ Aprobado: Ana López ya es miembro de Maximoda Profesional")
        self.assertFalse(w._programa_timer.isActive(), "ya no hay nada que esperar")

    def test_la_revision_no_lee_en_el_hilo_de_la_pantalla(self) -> None:
        w = self._kiosko([ESPERANDO, ESPERANDO])
        w._pintar_programa_bar()
        self._revisar(w)
        self.assertEqual(self.hilos_de_lectura[-1], "programa-propuesta")
        self.assertIn("esperando aprobación", w._programa_label.text())
        self.assertTrue(w._programa_timer.isActive(), "sigue esperando respuesta")

    def test_no_se_apilan_lecturas(self) -> None:
        w = self._kiosko([ESPERANDO, ESPERANDO])
        w._pintar_programa_bar()
        antes = len(self.hilos_de_lectura)
        w._programa_hilo = MagicMock(is_alive=MagicMock(return_value=True))   # la anterior no ha vuelto
        w._revisar_propuesta()
        self.assertEqual(len(self.hilos_de_lectura), antes)

    def test_sin_conexion_ni_lo_intenta(self) -> None:
        w = self._kiosko([ESPERANDO, APROBADO])
        w._pintar_programa_bar()
        antes = len(self.hilos_de_lectura)
        w._en_linea = lambda: False
        w._revisar_propuesta()
        self.assertEqual(len(self.hilos_de_lectura), antes)
        self.assertIsNone(getattr(w, "_programa_hilo", None))

    def test_si_cambian_de_cliente_mientras_lee_no_se_pinta(self) -> None:
        w = self._kiosko([ESPERANDO, APROBADO])
        w._pintar_programa_bar()
        antes = w._programa_leido
        w._cliente = {"id": 8, "codigo": "CLI-000008", "nombre": "Otra", "en_linea": True}
        w._propuesta_revisada(antes, APROBADO, None)   # llega tarde la del cliente 7
        w._flash_scan_hint.assert_not_called()
        self.assertIs(w._programa_leido, antes)

    def test_una_respuesta_vieja_no_pisa_una_mas_nueva(self) -> None:
        w = self._kiosko([ESPERANDO])
        w._pintar_programa_bar()
        vieja = w._programa_leido
        w._programa_leido = _Leido(7, "Maximoda Profesional", "PROFESIONAL", None)   # ya se releyó
        w._propuesta_revisada(vieja, ESPERANDO, None)
        self.assertEqual(w._programa_leido.activa_clave, "PROFESIONAL")
        w._flash_scan_hint.assert_not_called()

    def test_si_falla_pinta_sin_conexion_sin_volver_a_leer_en_la_pantalla(self) -> None:
        w = self._kiosko([ESPERANDO, OSError("se cayó el Wi-Fi"), APROBADO])
        w._avisar_sin_conexion = MagicMock()
        w._pintar_programa_bar()
        with patch(
            "pos_uniformes.ui.helpers.quick_sale_monedero_helper._es_error_de_red", return_value=True
        ):
            self._revisar(w)
        w._avisar_sin_conexion.assert_called_once()
        w._flash_scan_hint.assert_not_called()
        # Solo la lectura del hilo: la pantalla no volvió a preguntar.
        self.assertEqual(self.hilos_de_lectura[-1], "programa-propuesta")
        self.assertEqual(len(self.hilos_de_lectura), 2)
        self.assertIsNone(w._programa_leido)
        self.assertFalse(w._programa_timer.isActive())

    def test_con_la_base_lenta_la_pantalla_no_espera(self) -> None:
        """Lo que pidió Dany: la Venta rápida no se traba aunque la base tarde."""
        import threading
        import time

        w = self._kiosko([ESPERANDO])
        w._pintar_programa_bar()
        suelta = threading.Event()
        ph._consultar_programa.side_effect = lambda _cid: (suelta.wait(5), ESPERANDO)[1]
        inicio = time.perf_counter()
        w._revisar_propuesta()
        w._revisar_propuesta()          # la siguiente vuelta no lanza otra
        tardo = time.perf_counter() - inicio
        self.assertLess(tardo, 0.2, f"la pantalla esperó {tardo:.2f} s")
        self.assertTrue(w._programa_hilo.is_alive())
        suelta.set()
        w._programa_hilo.join(3)

    def test_un_error_al_pintar_no_tumba_la_venta(self) -> None:
        w = self._kiosko([ESPERANDO])
        w._pintar_programa_bar()
        antes = w._programa_leido
        w._flash_scan_hint = MagicMock(side_effect=RuntimeError("algo raro"))
        with self.assertLogs("pos_uniformes.ui.helpers.quick_sale_programa_helper", "ERROR"):
            w._propuesta_revisada(antes, APROBADO, None)   # no levanta

    def test_sin_propuesta_no_vigila(self) -> None:
        w = self._kiosko([RECHAZADO])
        w._pintar_programa_bar()
        self.assertFalse(w._programa_timer.isActive())

    def test_si_quitan_al_cliente_deja_de_vigilar(self) -> None:
        w = self._kiosko([ESPERANDO])
        w._pintar_programa_bar()
        w._cliente = None
        w._pintar_programa_bar()
        self.assertFalse(w._programa_timer.isActive())

    def test_si_cambian_de_cliente_no_avisa_del_anterior(self) -> None:
        w = self._kiosko([ESPERANDO, APROBADO])
        w._pintar_programa_bar()
        w._cliente = {"id": 8, "codigo": "CLI-000008", "nombre": "Otra", "en_linea": True}
        with patch.object(w, "_leer_programa") as leer:
            w._revisar_propuesta()
        leer.assert_not_called()
        w._flash_scan_hint.assert_not_called()
        self.assertFalse(w._programa_timer.isActive())


if __name__ == "__main__":
    unittest.main()
