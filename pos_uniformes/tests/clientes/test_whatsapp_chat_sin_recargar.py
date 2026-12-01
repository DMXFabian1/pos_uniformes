"""WhatsApp dentro del kiosko: cambia de chat sin recargar y pega la
credencial sola, sin pegarla nunca en el chat de otro (2026-12-01).

Sin motor web: la página es falsa (funciones).
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.clientes import credencial_whatsapp_service as cws
from pos_uniformes.ui.helpers import whatsapp_chat_helper as wch

RAIZ = Path(__file__).resolve().parents[2]
MENSAJE = cws.mensaje_bienvenida("Ana López", "CLI-000007", "Maximoda", "Maximoda Club")
URL = cws.enlace_web("526671234521", MENSAJE)


class _PaginaFalsa:
    """Lo que la caja de texto del chat tiene en cada momento."""

    def __init__(self) -> None:
        self.caja: str | None = None
        self.enfocada = True
        self.scripts: list[str] = []
        self.cargas: list[str] = []
        self.pegadas = 0

    def correr_js(self, js: str, al_terminar) -> None:
        self.scripts.append(js)
        if "innerText" in js:
            al_terminar(self.caja)
        elif "focus()" in js:
            al_terminar(self.enfocada)
        else:
            al_terminar(True)

    def cargar(self, url: str) -> None:
        self.cargas.append(url)

    def pegar(self) -> None:
        self.pegadas += 1


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def armar(self, *, imagen=True):
        self.pagina = _PaginaFalsa()
        self.avisos = []
        self.llevar = wch.LlevarAlChat(
            correr_js=self.pagina.correr_js,
            cargar=self.pagina.cargar,
            pegar=self.pagina.pegar,
            hay_imagen=lambda: imagen,
            al_pegar=lambda: self.avisos.append("pegada"),
        )
        self.addCleanup(self.llevar.detener)
        return self.pagina

    def revisar(self, veces: int = 1) -> None:
        for _ in range(veces):
            self.llevar._revisar()


class TextoDelChatTests(unittest.TestCase):
    def test_el_mensaje_sale_del_enlace(self) -> None:
        self.assertEqual(wch.texto_del_enlace(URL), MENSAJE)

    def test_mismo_mensaje_aunque_cambien_los_saltos_de_linea(self) -> None:
        self.assertTrue(wch.es_el_chat_de_este_mensaje(MENSAJE.replace("\n\n", "\n"), MENSAJE))

    def test_el_mensaje_de_otro_cliente_no_cuenta(self) -> None:
        otro = cws.mensaje_bienvenida("Ana López", "CLI-000008", "Maximoda", "Maximoda Club")
        self.assertFalse(wch.es_el_chat_de_este_mensaje(otro, MENSAJE))

    def test_caja_vacia_o_sin_chat_no_cuenta(self) -> None:
        self.assertFalse(wch.es_el_chat_de_este_mensaje("", MENSAJE))
        self.assertFalse(wch.es_el_chat_de_este_mensaje(None, MENSAJE))
        self.assertFalse(wch.es_el_chat_de_este_mensaje("", ""))

    def test_el_enlace_va_escapado(self) -> None:
        js = wch.js_abrir_enlace("https://web.whatsapp.com/send?text=');alert(1)//")
        self.assertIn('"https://web.whatsapp.com/send?text=\');alert(1)//"', js)


class LlevarAlChatTests(_Base):
    def test_la_primera_vez_carga_whatsapp(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=False)
        self.assertEqual(pagina.cargas, [URL])

    def test_ya_cargado_cambia_de_chat_sin_recargar(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=True)
        self.assertEqual(pagina.cargas, [])
        self.assertIn("a.click()", pagina.scripts[0])

    def test_pega_cuando_el_chat_tiene_el_mensaje_de_este_cliente(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=True)
        self.revisar(2)
        self.assertEqual(pagina.pegadas, 0)
        pagina.caja = MENSAJE
        self.revisar()
        self.assertEqual(pagina.pegadas, 1)
        self.assertEqual(self.avisos, ["pegada"])
        self.assertFalse(self.llevar.esperando)
        self.revisar(3)
        self.assertEqual(pagina.pegadas, 1, "una sola vez")

    def test_nunca_pega_en_el_chat_de_otro_cliente(self) -> None:
        pagina = self.armar()
        pagina.caja = cws.mensaje_bienvenida("Luis", "CLI-000009", "Maximoda")
        self.llevar.ir(URL, ya_cargada=True)
        self.revisar(10)
        self.assertEqual(pagina.pegadas, 0)

    def test_sin_imagen_copiada_no_pega(self) -> None:
        pagina = self.armar(imagen=False)
        pagina.caja = MENSAJE
        self.llevar.ir(URL, ya_cargada=True)
        self.revisar()
        self.assertEqual(pagina.pegadas, 0)

    def test_si_no_hay_donde_escribir_no_pega(self) -> None:
        pagina = self.armar()
        pagina.caja = MENSAJE
        pagina.enfocada = False
        self.llevar.ir(URL, ya_cargada=True)
        self.revisar()
        self.assertEqual(pagina.pegadas, 0)

    def test_si_el_enlace_no_hace_nada_recarga_como_antes(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=True)
        self.revisar(wch.RECARGA_SI_NO_CAMBIA_MS // wch.REVISAR_CADA_MS)
        self.assertEqual(pagina.cargas, [URL])
        self.revisar(5)
        self.assertEqual(pagina.cargas, [URL], "una sola recarga")

    def test_si_el_enlace_navego_no_recarga_otra_vez(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=True)
        self.llevar.empezo_a_cargar()
        self.revisar(wch.RECARGA_SI_NO_CAMBIA_MS // wch.REVISAR_CADA_MS + 2)
        self.assertEqual(pagina.cargas, [])

    def test_se_rinde_y_queda_como_antes(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=False)
        self.revisar(wch.ESPERA_MAXIMA_MS // wch.REVISAR_CADA_MS + 1)
        self.assertFalse(self.llevar.esperando)
        pagina.caja = MENSAJE
        self.revisar()
        self.assertEqual(pagina.pegadas, 0)

    def test_otro_cliente_a_media_espera_manda_el_nuevo(self) -> None:
        pagina = self.armar()
        self.llevar.ir(URL, ya_cargada=True)
        otro_mensaje = cws.mensaje_bienvenida("Luis", "CLI-000009", "Maximoda")
        self.llevar.ir(cws.enlace_web("526670001122", otro_mensaje), ya_cargada=True)
        pagina.caja = MENSAJE  # el chat de Ana ya no es el que se espera
        self.revisar()
        self.assertEqual(pagina.pegadas, 0)
        pagina.caja = otro_mensaje
        self.revisar()
        self.assertEqual(pagina.pegadas, 1)


class NavegacionTests(unittest.TestCase):
    def _permitida(self, esquema, host, principal=True):
        from pos_uniformes.ui.dialogs.visor_consulta_dialog import navegacion_permitida

        afuera = []
        ok = navegacion_permitida(esquema, host, principal, abrir_afuera=lambda: afuera.append(host))
        return ok, afuera

    def test_whatsapp_web_si(self) -> None:
        self.assertEqual(self._permitida("https", "web.whatsapp.com"), (True, []))

    def test_nunca_la_app_de_escritorio(self) -> None:
        self.assertEqual(self._permitida("whatsapp", ""), (False, []))

    def test_otro_sitio_al_navegador(self) -> None:
        self.assertEqual(self._permitida("https", "maximoda.mx"), (False, ["maximoda.mx"]))

    def test_dominio_parecido_no_es_whatsapp(self) -> None:
        self.assertEqual(self._permitida("https", "web.whatsapp.com.malo.mx"), (False, ["web.whatsapp.com.malo.mx"]))


class ElKioskoLoTraeTests(unittest.TestCase):
    def test_el_spec_del_kiosko_incluye_el_motor_web(self) -> None:
        texto = (RAIZ / "packaging" / "windows" / "presupuestos_satelite_windows.spec").read_text(encoding="utf-8")
        for modulo in ("PyQt6.QtWebEngineWidgets", "PyQt6.QtWebEngineCore", "pos_uniformes.ui.helpers.whatsapp_chat_helper"):
            self.assertIn(f'"{modulo}"', texto)


if __name__ == "__main__":
    unittest.main()
