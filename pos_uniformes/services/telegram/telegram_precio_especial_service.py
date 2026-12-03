"""Aviso al dueño cuando alguien pone el precio especial en la venta del kiosko.

Daniel (2026-12-02): «para dar precio especial, quita mi código, solo manda
una notificación con el bot, no para dar permiso, solo que me avise».

Antes, «🔒 Precio especial» en la Venta rápida del kiosko pedía el PIN del
dueño (2026-11-19). Ahora se pone sin PIN y el bot de Telegram le manda a
Daniel un aviso **informativo**: quién lo puso, quién compra y con cuánto. No
lleva botones ni espera respuesta; el precio especial ya quedó puesto.

Los demás lugares que piden el PIN del dueño (Usar saldo sin teléfono,
cancelar un apartado, la Libreta y Conteos como dueño…) no cambian.

    texto = aviso_precio_especial(cobra="Fanny", compra="Cristal", con="20 %", cuando=ahora)
    avisar_en_segundo_plano(texto)   # nunca truena ni detiene la caja

Por qué en segundo plano y sin reintentos: la caja no puede quedarse
esperando a la red. En el kiosko (.exe) `enviar_mensaje` deja el mensaje en la
cola de alertas de la base y el bot de la PC principal lo manda; sin conexión
con la base el aviso se pierde y solo queda en el log. Eso es aceptable porque
el aviso es informativo, no un permiso.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime

from pos_uniformes.services.telegram.telegram_formato import mensaje

logger = logging.getLogger(__name__)

EMOJI = "🏷"
TITULO = "Precio especial"
PIE = "Solo es aviso: ya quedó puesto, no hay que autorizar nada."


def aviso_precio_especial(*, cobra: str | None, compra: str | None, con: str, cuando: datetime) -> str:
    """El texto del aviso, en el formato común del bot.

    `cobra`: quien tiene la sesión en la caja. `compra`: el nombre de la
    empleada que escaneó su gafete, o None si fue «Otra persona» (o no hubo
    conexión para saber quién). `con`: el porcentaje ya formateado («10 %»).
    """
    quien_cobra = (cobra or "").strip() or "Alguien en el kiosko"
    quien_compra = (compra or "").strip()
    detalle = [f"Compra: {quien_compra}" if quien_compra else "Compra: otra persona (sin gafete)",
               f"Con: {con.strip()}"]
    return mensaje(
        EMOJI, TITULO, cuando=cuando, hora=True,
        principal=f"{quien_cobra} lo puso en la venta rápida.",
        detalle=detalle, pie=PIE,
    )


def _enviar(texto: str) -> None:
    try:
        from pos_uniformes.services.telegram.telegram_service import enviar_mensaje

        enviar_mensaje(texto)
    except Exception:  # noqa: BLE001 — informativo: si no sale, la venta sigue igual
        logger.warning("Precio especial: no se pudo mandar el aviso por Telegram", exc_info=True)


def avisar_en_segundo_plano(texto: str) -> None:
    """Manda el aviso en un hilo aparte. Nunca truena ni bloquea la caja."""
    try:
        threading.Thread(target=_enviar, args=(texto,), name="aviso-precio-especial", daemon=True).start()
    except Exception:  # noqa: BLE001
        logger.warning("Precio especial: no se pudo arrancar el aviso", exc_info=True)
