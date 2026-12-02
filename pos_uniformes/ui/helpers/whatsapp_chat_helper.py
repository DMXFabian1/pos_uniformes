"""WhatsApp Web dentro del programa: cambiar de chat sin recargar y pegar la
credencial sola (2026-12-01).

Daniel: «se abre y cierra WhatsApp … y el paso de tener que pegar la
credencial». Antes, cada credencial recargaba WhatsApp Web completo (en la
PC de la tienda son muchos segundos) y la empleada pegaba con Ctrl+V.

`LlevarAlChat` hace, para cada credencial:

1. Si WhatsApp ya está cargado, abre el chat con un enlace dentro de la
   página, como cuando se toca un enlace de WhatsApp en un mensaje. Si
   WhatsApp no lo atiende, el enlace navega igual que antes (recarga), y si
   ni eso pasa en `RECARGA_SI_NO_CAMBIA_MS`, se recarga con la dirección de
   siempre. Nunca se queda a medias.
2. Espera a que la caja de texto del chat tenga EXACTAMENTE el mensaje de
   este cliente (así nunca pega en el chat de otro) y entonces pega la
   imagen que el diálogo ya copió. La empleada revisa y da Enviar.
3. Si en `ESPERA_MAXIMA_MS` no se pudo, no hace nada más: queda como antes
   (ella pega con Ctrl+V).

No manda nada solo: Enviar siempre lo da la empleada.
Sin Qt WebEngine aquí: la página llega como funciones, para probarlo sin
motor web.
"""

from __future__ import annotations

import json
import logging
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from PyQt6.QtCore import QObject, QTimer

logger = logging.getLogger(__name__)

REVISAR_CADA_MS = 500
RECARGA_SI_NO_CAMBIA_MS = 8_000
ESPERA_MAXIMA_MS = 60_000

#: La caja de texto del chat abierto (abajo, en el pie del chat).
_JS_TEXTO_DEL_CHAT = (
    "(function(){var c=document.querySelector('footer div[contenteditable=\"true\"]');"
    "return c ? (c.innerText || '') : null;})()"
)
_JS_ENFOCAR = (
    "(function(){var c=document.querySelector('footer div[contenteditable=\"true\"]');"
    "if(!c){return false;} c.focus(); return true;})()"
)


def js_abrir_enlace(url: str) -> str:
    """Un clic en un enlace dentro de la página (no recarga si WhatsApp lo atiende)."""
    return (
        "(function(u){var a=document.createElement('a');a.href=u;a.style.display='none';"
        "document.body.appendChild(a);a.click();a.remove();return true;})(" + json.dumps(url) + ")"
    )


def texto_del_enlace(url: str) -> str:
    return parse_qs(urlsplit(url).query).get("text", [""])[0]


def _compacto(texto: str) -> str:
    """Solo letras y números: WhatsApp dibuja los emojis como imágenes y las
    *negritas* con formato, así que en la caja no salen igual que en el texto."""
    return "".join(ch for ch in (texto or "") if ch.isalnum())


def es_el_chat_de_este_mensaje(texto_en_la_caja: str | None, mensaje: str) -> bool:
    """La caja tiene el mensaje de ESTE cliente (sin importar saltos de línea)."""
    if texto_en_la_caja is None or not _compacto(mensaje):
        return False
    return _compacto(texto_en_la_caja) == _compacto(mensaje)


class LlevarAlChat(QObject):
    """Lleva la ventana de WhatsApp al chat de `url` y pega la credencial.

    - `correr_js(script, al_terminar)`: corre JavaScript en la página.
    - `cargar(url)`: carga la dirección (recarga WhatsApp).
    - `pegar()`: pega lo del portapapeles donde está el cursor.
    - `hay_imagen()`: si el portapapeles trae la credencial.
    - `al_pegar()`: se avisa cuando ya quedó pegada.
    """

    def __init__(
        self,
        *,
        correr_js: Callable[[str, Callable], None],
        cargar: Callable[[str], None],
        pegar: Callable[[], None],
        hay_imagen: Callable[[], bool],
        al_pegar: Callable[[], None] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._correr_js = correr_js
        self._cargar = cargar
        self._pegar = pegar
        self._hay_imagen = hay_imagen
        self._al_pegar = al_pegar
        self._url = ""
        self._mensaje = ""
        self._transcurrido = 0
        self._navego = False
        self._recargado = False
        self._turno = 0
        self._reloj = QTimer(self)
        self._reloj.setInterval(REVISAR_CADA_MS)
        self._reloj.timeout.connect(self._revisar)

    @property
    def esperando(self) -> bool:
        return self._reloj.isActive()

    def ir(self, url: str, *, ya_cargada: bool) -> None:
        """Abre el chat de `url`; si `ya_cargada`, sin recargar WhatsApp."""
        self._turno += 1
        self._url = url
        self._mensaje = texto_del_enlace(url)
        self._transcurrido = 0
        self._navego = False
        self._recargado = not ya_cargada
        if ya_cargada:
            self._correr_js(js_abrir_enlace(url), lambda _r: None)
        else:
            self._cargar(url)
        self._reloj.start()

    def empezo_a_cargar(self) -> None:
        """La página empezó a navegar (el enlace no se quedó adentro)."""
        self._navego = True

    def detener(self) -> None:
        self._reloj.stop()

    def _revisar(self) -> None:
        self._transcurrido += REVISAR_CADA_MS
        if self._transcurrido > ESPERA_MAXIMA_MS:
            logger.info("WhatsApp: el chat no quedó listo a tiempo; la credencial se pega a mano")
            self._reloj.stop()
            return
        if not self._recargado and not self._navego and self._transcurrido >= RECARGA_SI_NO_CAMBIA_MS:
            # El enlace no abrió el chat ni navegó: como antes, con la dirección.
            self._recargado = True
            self._cargar(self._url)
            return
        turno = self._turno
        self._correr_js(_JS_TEXTO_DEL_CHAT, lambda texto: self._con_texto(turno, texto))

    def _con_texto(self, turno: int, texto) -> None:
        if turno != self._turno or not self._reloj.isActive():
            return  # respuesta de un chat anterior
        if not es_el_chat_de_este_mensaje(texto if isinstance(texto, str) else None, self._mensaje):
            return
        self._reloj.stop()
        if not self._hay_imagen():
            return
        self._correr_js(_JS_ENFOCAR, lambda enfocado: self._pegar_si(turno, enfocado))

    def _pegar_si(self, turno: int, enfocado) -> None:
        if turno != self._turno or not enfocado:
            return
        self._pegar()
        logger.info("WhatsApp: credencial pegada en el chat")
        if self._al_pegar is not None:
            self._al_pegar()
