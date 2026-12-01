"""La credencial del cliente nuevo no congela el kiosko (2026-12-01).

Daniel: «la PC principal está teniendo problemas para gestionar ventas y
añadir clientes en la misma operación». La credencial se dibuja con un
navegador escondido; eso ahora corre en otro hilo, con tope de tiempo, y si
el navegador no deja la imagen no se confunde con una credencial vieja.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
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


class NavegadorEscondidoTests(unittest.TestCase):
    def _payload(self) -> ccs.CustomerCardRenderInput:
        return ccs.CustomerCardRenderInput(
            "MAXIMODA", None, "Ana López", datetime(2026, 12, 1), "", "",
            ccs.COLOR_ESTANDAR_PRIMARIO, ccs.COLOR_ESTANDAR_SECUNDARIO, "", "CLI-000007",
        )

    def test_espera_al_navegador_con_tope_de_tiempo(self) -> None:
        destino = Path(tempfile.mkdtemp()) / "c.png"

        def navegador(comando, **kw):
            self.assertEqual(kw.get("timeout"), ccs.TIEMPO_MAXIMO_NAVEGADOR_S)
            captura = next(a for a in comando if a.startswith("--screenshot="))
            Path(captura.split("=", 1)[1]).write_bytes(b"png")
            return SimpleNamespace(returncode=0)

        with patch.object(ccs, "resolve_headless_browser_executable", return_value="edge"), \
                patch.object(ccs.subprocess, "run", side_effect=navegador):
            ccs.CustomerCardService._render_card_from_html(self._payload(), destino)
        self.assertEqual(destino.read_bytes(), b"png")

    def test_navegador_colgado_no_cuelga_al_kiosko(self) -> None:
        destino = Path(tempfile.mkdtemp()) / "c.png"
        colgado = subprocess.TimeoutExpired(["edge"], ccs.TIEMPO_MAXIMO_NAVEGADOR_S)
        with patch.object(ccs, "resolve_headless_browser_executable", return_value="edge"), \
                patch.object(ccs.subprocess, "run", side_effect=colgado):
            with self.assertRaises(subprocess.TimeoutExpired):
                ccs.CustomerCardService._render_card_from_html(self._payload(), destino)

    def test_sin_imagen_no_pasa_la_credencial_vieja_por_nueva(self) -> None:
        destino = Path(tempfile.mkdtemp()) / "c.png"
        destino.write_bytes(b"vieja")
        with patch.object(ccs, "resolve_headless_browser_executable", return_value="edge"), \
                patch.object(ccs.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            with self.assertRaises(FileNotFoundError):
                ccs.CustomerCardService._render_card_from_html(self._payload(), destino)


if __name__ == "__main__":
    unittest.main()
