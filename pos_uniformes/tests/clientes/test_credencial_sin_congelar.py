"""La credencial del cliente nuevo no congela el kiosko (2026-12-01).

Daniel: «la PC principal está teniendo problemas para gestionar ventas y
añadir clientes en la misma operación». La credencial se dibuja con un
navegador escondido; eso ahora corre en otro hilo, con tope de tiempo, y si
el navegador no deja la imagen no se confunde con una credencial vieja.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.clientes import credencial_whatsapp_service as cws
from pos_uniformes.services.clientes import customer_card_service as ccs
from pos_uniformes.ui.dialogs import credencial_whatsapp_dialog as cwd
from pos_uniformes.ui.helpers import sin_congelar
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])


class CorrerSinCongelarTests(_Qt):
    def test_regresa_lo_del_trabajo(self) -> None:
        self.assertEqual(sin_congelar.correr_sin_congelar(None, "…", lambda: 42), 42)

    def test_levanta_el_mismo_error(self) -> None:
        def falla():
            raise ValueError("sin teléfono")

        with self.assertRaisesRegex(ValueError, "sin teléfono"):
            sin_congelar.correr_sin_congelar(None, "…", falla)

    def test_el_trabajo_corre_en_otro_hilo(self) -> None:
        hilos = []
        sin_congelar.correr_sin_congelar(None, "…", lambda: hilos.append(threading.current_thread()))
        self.assertIsNot(hilos[0], threading.main_thread())

    def test_la_pantalla_sigue_viva_mientras_espera(self) -> None:
        # El trabajo espera algo que SOLO pasa si la pantalla atiende sus
        # eventos mientras tanto (un QTimer del hilo de la pantalla). Si se
        # congelara, el trabajo se rendiría a los 10 s con False.
        from PyQt6.QtCore import QTimer

        senal = threading.Event()
        QTimer.singleShot(AVISO_MAS_UN_POCO_MS, senal.set)
        valor = sin_congelar.correr_sin_congelar(None, "Preparando…", lambda: senal.wait(10))
        self.assertTrue(valor)


AVISO_MAS_UN_POCO_MS = sin_congelar.AVISO_DESPUES_DE_MS + 100


class KioskoUsaElHiloTests(_Qt):
    def test_la_credencial_se_prepara_sin_congelar(self) -> None:
        w = QuickSaleWidget(SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True))
        envio = SimpleNamespace()
        hilos = []

        def preparar(*_a, **_k):
            hilos.append(threading.current_thread())
            return envio

        with patch.object(cws, "preparar", side_effect=preparar), \
                patch("pos_uniformes.database.connection.get_session", MagicMock()), \
                patch.object(cwd, "CredencialWhatsappDialog") as dialogo:
            w._ofrecer_credencial_whatsapp(11)
        self.assertIsNot(hilos[0], threading.main_thread())
        self.assertIs(dialogo.call_args.args[1], envio)


_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _navegador_falso(carpeta: Path, *, deja_imagen: bool, se_queda_abierto: bool, codigo: int = 0) -> str:
    """Un «Edge» de mentiras: escribe (o no) la captura y se queda (o no) abierto."""
    script = carpeta / "edge_falso.py"
    script.write_text(
        "import sys, time\n"
        "captura = next(a.split('=', 1)[1] for a in sys.argv if a.startswith('--screenshot='))\n"
        f"if {deja_imagen!r}:\n"
        f"    open(captura, 'wb').write({_PNG!r})\n"
        f"if {se_queda_abierto!r}:\n"
        "    time.sleep(120)\n"
        f"sys.exit({codigo})\n",
        encoding="utf-8",
    )
    lanzador = carpeta / "edge_falso.sh"
    lanzador.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    lanzador.chmod(0o755)
    return str(lanzador)


@unittest.skipIf(sys.platform.startswith("win"), "el Edge falso es un script de shell")
class NavegadorEscondidoTests(unittest.TestCase):
    def _payload(self) -> ccs.CustomerCardRenderInput:
        return ccs.CustomerCardRenderInput(
            "MAXIMODA", None, "Ana López", datetime(2026, 12, 1), "", "",
            ccs.COLOR_ESTANDAR_PRIMARIO, ccs.COLOR_ESTANDAR_SECUNDARIO, "", "CLI-000007",
        )

    def _dibujar(self, navegador: str, destino: Path) -> Path:
        with patch.object(ccs, "resolve_headless_browser_executable", return_value=navegador):
            return ccs.CustomerCardService._render_card_from_html(self._payload(), destino)

    def test_edge_que_se_queda_abierto_no_hace_esperar(self) -> None:
        # Lo que pasaba en la PC principal (2026-12-02): la imagen ya estaba,
        # pero Edge no se cerraba y el programa lo esperaba un minuto o más.
        carpeta = Path(tempfile.mkdtemp())
        destino = carpeta / "c.png"
        inicio = time.monotonic()
        self._dibujar(_navegador_falso(carpeta, deja_imagen=True, se_queda_abierto=True), destino)
        self.assertLess(time.monotonic() - inicio, 15)
        self.assertEqual(destino.read_bytes(), _PNG)

    def test_edge_que_se_cierra_solo(self) -> None:
        carpeta = Path(tempfile.mkdtemp())
        destino = carpeta / "c.png"
        self._dibujar(_navegador_falso(carpeta, deja_imagen=True, se_queda_abierto=False), destino)
        self.assertEqual(destino.read_bytes(), _PNG)

    def test_navegador_colgado_no_cuelga_al_kiosko(self) -> None:
        carpeta = Path(tempfile.mkdtemp())
        with patch.object(ccs, "TIEMPO_MAXIMO_NAVEGADOR_S", 1):
            with self.assertRaises(subprocess.TimeoutExpired):
                self._dibujar(_navegador_falso(carpeta, deja_imagen=False, se_queda_abierto=True), carpeta / "c.png")

    def test_sin_imagen_no_pasa_la_credencial_vieja_por_nueva(self) -> None:
        carpeta = Path(tempfile.mkdtemp())
        destino = carpeta / "c.png"
        destino.write_bytes(b"vieja")
        with self.assertRaises(FileNotFoundError):
            self._dibujar(_navegador_falso(carpeta, deja_imagen=False, se_queda_abierto=False), destino)

    def test_navegador_que_falla(self) -> None:
        carpeta = Path(tempfile.mkdtemp())
        with self.assertRaises(subprocess.CalledProcessError):
            self._dibujar(_navegador_falso(carpeta, deja_imagen=False, se_queda_abierto=False, codigo=3), carpeta / "c.png")

    def test_usa_su_propio_perfil(self) -> None:
        # Sin perfil propio, Edge le pasa la orden al Edge que ya está abierto.
        carpeta = Path(tempfile.mkdtemp())
        with patch.object(ccs.CustomerCardService, "_esperar_captura") as esperar:
            with patch.object(ccs, "resolve_headless_browser_executable", return_value="edge"), patch.object(ccs.shutil, "move"):
                ccs.CustomerCardService._render_card_from_html(self._payload(), carpeta / "c.png")
        comando = esperar.call_args.args[0]
        self.assertTrue(any(a.startswith("--user-data-dir=") for a in comando))

    def test_imagen_a_medio_escribir_no_cuenta(self) -> None:
        ruta = Path(tempfile.mkdtemp()) / "a.png"
        ruta.write_bytes(_PNG[:-12])
        self.assertFalse(ccs._png_completo(ruta))
        ruta.write_bytes(_PNG)
        self.assertTrue(ccs._png_completo(ruta))
        self.assertFalse(ccs._png_completo(ruta.with_name("no_existe.png")))


if __name__ == "__main__":
    unittest.main()
