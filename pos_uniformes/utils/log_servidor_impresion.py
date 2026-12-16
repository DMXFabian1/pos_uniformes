"""Log del servidor de impresión, con tope (revisión de optimización, 2026-12-16).

El servidor de impresión (el `.exe` del kiosko con `--servidor-impresion`, o
`scripts/servidor_impresion.py`) anota cada trabajo que imprime en

    <datos del satélite>/logs/servidor_impresion.log   (1 MB × 5 respaldos)

Antes era un `FileHandler` sin tope: el archivo crecía para siempre en la PC
de las impresoras. Ahora rota igual que `kiosko.log` (`utils/kiosk_logging.py`)
y `pos.log` (`utils/log_rotativo.py`): al llegar a 1 MB se guarda como
`servidor_impresion.log.1` y se empieza otro; se conservan 5.
"""

from __future__ import annotations

from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FILENAME = "servidor_impresion.log"
MAX_BYTES = 1024 * 1024
BACKUPS = 5


def ruta_log(base: Path | None = None) -> Path:
    if base is None:
        from pos_uniformes.utils.config import satellite_data_dir

        base = satellite_data_dir()
    return Path(base) / "logs" / LOG_FILENAME


def manejador_rotativo(destino: Path | None = None) -> RotatingFileHandler:
    """El archivo del log, ya con su tope. Crea la carpeta si falta."""
    destino = Path(destino) if destino is not None else ruta_log()
    destino.parent.mkdir(parents=True, exist_ok=True)
    return RotatingFileHandler(destino, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
