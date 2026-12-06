"""Buscar y aplicar actualizaciones del satélite desde la PC principal.

Un exe no puede sobreescribirse mientras corre, así que "aplicar" =
cerrar la app y relanzarla a través del lanzador (lanzador_satelite.bat),
que copia la versión nueva desde \\\\<servidor>\\pos_updates y la abre.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_SHARE_NAME = "pos_updates"
_BUNDLE_DIR = "PresupuestosSatelite"
_LAUNCHER = "lanzador_satelite.bat"


def _share_dir() -> Path | None:
    from pos_uniformes.utils.config import server_db_host

    host = server_db_host()
    if not host:
        return None
    return Path(rf"\\{host}\{_SHARE_NAME}")


def _version_txt_instalada() -> str | None:
    """VERSION.txt que el lanzador copia junto al exe (lleva versión+commit).

    Es la misma cadena que se publica en el share: si coinciden, no hay nada
    nuevo. Sin este archivo (dev, o bundle sin lanzador) se usa VERSION.
    """
    import sys

    if not getattr(sys, "frozen", False):
        return None
    try:
        texto = (Path(sys.executable).resolve().parent / "VERSION.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return texto or None


def version_local() -> str:
    from pos_uniformes.utils.app_metadata import app_version

    return _version_txt_instalada() or str(app_version()).strip()


def version_remota() -> str | None:
    """VERSION.txt publicado por la build en la PC principal (o None si el
    share no está disponible)."""
    share = _share_dir()
    if share is None:
        return None
    try:
        version_file = share / _BUNDLE_DIR / "VERSION.txt"
        if version_file.exists():
            return version_file.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None
    return None


def estado_actualizacion() -> tuple[str, str | None, bool]:
    """(version_local, version_remota, hay_actualizacion)."""
    local = version_local()
    remota = version_remota()
    return local, remota, bool(remota) and remota != local


def _directorio_para_el_lanzador(bat: Path) -> str:
    """Carpeta desde la que se abre la ventana del lanzador.

    Nunca la carpeta de la app: la ventana cmd heredaba el directorio del exe
    (`...\\PresupuestosSatelite\\app`) y Windows no deja renombrar una carpeta
    mientras un proceso está parado en ella. El lanzador traía y revisaba todo
    y al final fallaba con «algo tiene abierta la carpeta del kiosko»
    (Kiosko Principal, 2026-12-06). cmd no acepta rutas de red como
    directorio, así que con el lanzador del share se usa la carpeta de Windows.
    """
    if str(bat).startswith(("\\\\", "//")):
        return os.environ.get("SystemRoot") or "C:\\Windows"
    return str(bat.parent)


def lanzar_actualizador() -> bool:
    """Abre el lanzador (que actualizará y reabrirá la app). El caller debe
    cerrar la app inmediatamente después para soltar los archivos."""
    candidatos = [Path(r"C:\PresupuestosSatelite") / _LAUNCHER]
    localappdata = os.environ.get("LOCALAPPDATA")
    if localappdata:
        candidatos.append(Path(localappdata) / "PresupuestosSatelite" / _LAUNCHER)
    share = _share_dir()
    if share is not None:
        candidatos.append(share / _LAUNCHER)
    for bat in candidatos:
        try:
            if bat.exists():
                subprocess.Popen(
                    ["cmd", "/c", "start", "", str(bat)],
                    cwd=_directorio_para_el_lanzador(bat),
                    close_fds=True,
                )
                return True
        except OSError:
            continue
    return False
