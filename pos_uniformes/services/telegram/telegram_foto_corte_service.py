"""La foto del ticket del corte, al celular.

Daniel (2026-12-31): «¿podrías hacer que cuando pido un corte por medio de
telegram me envíe una foto del ticket que se imprime?».

El mensaje «Corte hecho» sale primero y como siempre; la foto llega después, en
otro mensaje. Es el MISMO texto que se mandó a la impresora, con el mismo dibujo
del papel, así que trae lo que trae el papel (y no trae lo privado).

La foto es un extra y nunca estorba al corte, que para entonces ya se guardó:

- se arma en un hilo, para que el bot siga contestando mientras tanto;
- el dibujo usa Qt y va en su propio proceso (`scripts/ticket_a_png.py`), con
  tope de tiempo: aquí no se carga Qt (ver `tests/test_capas_sin_ui.py`);
- si no se pudo, se dice en una línea, para que no se quede esperándola.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

#: La PC de la tienda es lenta y Qt tarda en cargar; más que esto es que se trabó.
SEGUNDOS_TOPE_DIBUJO = 60.0
#: Cuántas veces se intenta mandar si no hay línea, y cuánto se espera entre una y otra.
INTENTOS_ENVIO = 3
SEGUNDOS_ENTRE_INTENTOS = 5.0

PIE_DE_FOTO = "🧾 Ticket del corte"
NO_SE_PUDO = "⚠️ No pude mandar la foto del ticket. El corte sí quedó guardado."


def dibujar(ticket: str) -> bytes:
    """El ticket como PNG. Lanza si no se pudo dibujar."""
    from pos_uniformes.utils.config import python_sin_consola, runtime_base_dir

    extra: dict = {}
    if sys.platform.startswith("win"):
        extra["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with tempfile.TemporaryDirectory(prefix="corte_", ignore_cleanup_errors=True) as carpeta:
        entrada, salida = Path(carpeta) / "ticket.txt", Path(carpeta) / "ticket.png"
        entrada.write_text(ticket, encoding="utf-8")
        hecho = subprocess.run(
            [python_sin_consola(), "-m", "pos_uniformes.scripts.ticket_a_png", str(entrada), str(salida)],
            cwd=str(runtime_base_dir().parent),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=SEGUNDOS_TOPE_DIBUJO, **extra,
        )
        if hecho.returncode != 0 or not salida.exists():
            detalle = (hecho.stderr or b"").decode("utf-8", errors="replace").strip()[-500:]
            raise RuntimeError(f"No se dibujó el ticket (código {hecho.returncode}): {detalle}")
        return salida.read_bytes()


def mandar(ticket: str, *, token: str, chat_id: str) -> bool:
    """Dibuja el ticket y lo manda. True si salió. Nunca lanza."""
    from pos_uniformes.services.telegram import telegram_service

    try:
        _enviar_con_reintento(dibujar(ticket), token=token, chat_id=chat_id)
        return True
    except Exception:  # noqa: BLE001 — el corte ya está hecho y avisado
        logger.exception("No se pudo mandar la foto del corte")
    try:
        telegram_service.enviar_mensaje(NO_SE_PUDO, token=token, chat_id=chat_id)
    except Exception:  # noqa: BLE001 — sin línea tampoco sale el aviso
        logger.warning("Tampoco se pudo avisar que faltó la foto del corte")
    return False


def _enviar_con_reintento(png: bytes, *, token: str, chat_id: str) -> None:
    from pos_uniformes.services.telegram import telegram_service

    for intento in range(1, INTENTOS_ENVIO + 1):
        try:
            telegram_service.enviar_foto(png, pie=PIE_DE_FOTO, token=token, chat_id=chat_id, conservar=True)
            return
        except Exception as exc:  # noqa: BLE001
            if telegram_service._ya_se_mando(exc):
                return      # salió y lo que tardó fue la respuesta: no se repite
            if telegram_service.es_respuesta_de_telegram(exc) or intento == INTENTOS_ENVIO:
                raise       # Telegram dijo que no, o ya se intentó bastante
            logger.warning("La foto del corte no salió (intento %s): %s", intento, exc)
            time.sleep(SEGUNDOS_ENTRE_INTENTOS)


def mandar_aparte(mensaje: str, *, token: str, chat_id: str) -> threading.Thread | None:
    """Manda la foto del ticket que trae `mensaje` (un `CorteHecho`) sin frenar
    al bot. None si el mensaje no trae ticket: no hay papel que enseñar."""
    ticket = getattr(mensaje, "ticket", "")
    if not ticket:
        return None
    hilo = threading.Thread(
        target=mandar, args=(ticket,), kwargs={"token": token, "chat_id": chat_id},
        name="foto-corte-telegram", daemon=True,
    )
    hilo.start()
    return hilo
