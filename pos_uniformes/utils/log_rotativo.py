"""Log persistente del POS principal (fase 3 del plan de arquitectura, 2026-11-30).

El POS de Windows se empaqueta con `console=False` y, hasta hoy, nadie le ponía
un handler a la raíz de `logging`: cada `logger.warning(...)` o
`logger.error(...)` de los servicios se iba al vacío. El excepthook
(`data/pos_errors.log`) solo atrapa lo que truena sin manejar.

Esto agrega a la raíz un archivo rotativo:

    <carpeta del programa>/data/logs/pos.log   (1 MB × 5 respaldos)

- Nivel por defecto INFO. Con `POS_UNIFORMES_LOG_NIVEL=DEBUG` también quedan
  los errores que el programa ignora a propósito (`logger.debug(...,
  exc_info=True)` en los `except` de `services/`), para diagnosticar.
- Si hay consola, los avisos (WARNING o más) se siguen viendo ahí igual que
  antes: sin handlers, Python los mandaba a stderr con el mensaje pelón.
- Si el archivo no se puede abrir, el POS arranca igual.
- Llamarlo varias veces no duplica nada.

El kiosko tiene el suyo (`utils/kiosk_logging.py`); el bot, el suyo en
`scripts/telegram_bot.py`.
"""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FILENAME = "pos.log"
MAX_BYTES = 1024 * 1024
BACKUPS = 5
VARIABLE_NIVEL = "POS_UNIFORMES_LOG_NIVEL"
_MARCA = "_pos_uniformes_log_pos"
_MARCA_CONSOLA = "_pos_uniformes_log_pos_consola"

# Bibliotecas que a nivel INFO escriben una línea por petición o por consulta
# (SQLAlchemy registraría cada SQL si su logger hereda INFO de la raíz).
_RUIDOSAS = ("httpx", "httpcore", "urllib3", "sqlalchemy")


def nivel_configurado(valor: str | None = None) -> int:
    """Nivel pedido en la variable de entorno; INFO si no hay o no se entiende."""
    texto = (os.getenv(VARIABLE_NIVEL, "") if valor is None else valor).strip().upper()
    nivel = logging.getLevelName(texto) if texto else logging.INFO
    return nivel if isinstance(nivel, int) else logging.INFO


def configurar_log_pos(destino: Path, *, nivel: int | None = None) -> Path | None:
    """Instala (una sola vez) el log rotativo del POS. Devuelve la ruta, o None
    si no se pudo abrir el archivo (el POS sigue funcionando igual)."""
    raiz = logging.getLogger()
    for h in raiz.handlers:
        if getattr(h, _MARCA, False):
            return Path(h.baseFilename)
    if nivel is None:
        nivel = nivel_configurado()

    # Lo que antes salía a la consola sigue saliendo igual.
    if sys.stderr is not None and not any(getattr(h, _MARCA_CONSOLA, False) for h in raiz.handlers):
        consola = logging.StreamHandler(sys.stderr)
        consola.setLevel(logging.WARNING)
        consola.setFormatter(logging.Formatter("%(message)s"))
        setattr(consola, _MARCA_CONSOLA, True)
        raiz.addHandler(consola)

    try:
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(destino, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    except Exception:  # noqa: BLE001 — sin log, el POS igual arranca
        return None
    handler.setLevel(nivel)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(process)d] %(name)s: %(message)s")
    )
    setattr(handler, _MARCA, True)
    raiz.addHandler(handler)
    if raiz.level == logging.NOTSET or raiz.level > nivel:
        raiz.setLevel(nivel)
    for nombre in _RUIDOSAS:
        ruidosa = logging.getLogger(nombre)
        if ruidosa.level == logging.NOTSET:
            ruidosa.setLevel(logging.WARNING)
    raiz.info("Log del POS activo en %s (nivel %s)", destino, logging.getLevelName(nivel))
    return destino
