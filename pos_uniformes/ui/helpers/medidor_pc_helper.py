"""El Medidor MAXIMODA desde el menú de administración del kiosko (2026-12-16).

Daniel: «me gustaría que fuera algo de prueba, incluso podemos añadirlo al
menú de administrador». El botón NO mide dentro del kiosko: abre otro proceso
del mismo programa con `--medir` (ver `presupuestos_satelite_main._modo_medir`),
así la pantalla de venta nunca se traba mientras mide. Al terminar, ese
proceso abre su reporte en el Bloc de notas.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

TITULO = "Medir esta PC (prueba)"
AYUDA = (
    "Mide qué tan rápido corre el programa en <b>esta</b> PC: la máquina, el disco, "
    "la red hasta la PC principal y las lecturas de Venta rápida y membresía. "
    "<b>Solo lee</b>: no cambia nada en la caja. Corre aparte (la venta sigue "
    "funcionando) y tarda como un minuto; al final abre el reporte y deja una "
    "copia en la PC principal."
)


def comando_para_medir() -> list[str]:
    """El mismo programa con `--medir`: el .exe del kiosko, o el .py en desarrollo."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--medir"]
    principal = Path(__file__).resolve().parents[2] / "presupuestos_satelite_main.py"
    return [sys.executable, str(principal), "--medir"]


def lanzar_medicion() -> bool:
    """Arranca la medición en otro proceso. False si no se pudo."""
    try:
        opciones: dict = {"close_fds": True}
        if sys.platform == "win32":
            opciones["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            opciones["start_new_session"] = True
        subprocess.Popen(comando_para_medir(), **opciones)  # noqa: S603 — nuestro propio programa
        return True
    except Exception:  # noqa: BLE001 — el menú admin nunca truena por esto
        logger.warning("No se pudo abrir el Medidor MAXIMODA", exc_info=True)
        return False


def carpeta_de_reportes() -> Path:
    from pos_uniformes.utils.config import satellite_data_dir

    return Path(satellite_data_dir()) / "reportes" / "mediciones"


def ultimo_reporte(carpeta: Path | None = None) -> Path | None:
    carpeta = carpeta or carpeta_de_reportes()
    try:
        reportes = sorted(carpeta.glob("medicion_*.txt"), key=lambda p: p.stat().st_mtime)
    except OSError:
        logger.debug("No se pudo leer %s", carpeta, exc_info=True)
        return None
    return reportes[-1] if reportes else None


def abrir_archivo(ruta: Path) -> bool:
    try:
        if sys.platform == "win32":
            os.startfile(str(ruta))  # type: ignore[attr-defined]
        else:
            from PyQt6.QtCore import QUrl
            from PyQt6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
        return True
    except Exception:  # noqa: BLE001
        logger.debug("No se pudo abrir %s", ruta, exc_info=True)
        return False


def construir_caja(parent):
    """La caja «Medir esta PC (prueba)» para el menú de administración."""
    from PyQt6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

    caja = QGroupBox(f"🧪  {TITULO}")
    capa = QVBoxLayout(caja)
    ayuda = QLabel(AYUDA)
    ayuda.setWordWrap(True)
    capa.addWidget(ayuda)

    medir = QPushButton("⏱  Medir ahora")
    medir.setObjectName("primaryButton")
    ver = QPushButton("📄  Ver el último reporte")
    ver.setObjectName("secondaryButton")
    estado = QLabel("")
    estado.setWordWrap(True)

    def _medir() -> None:
        if lanzar_medicion():
            estado.setText("Midiendo en otra ventana… al terminar se abre el reporte.")
        else:
            QMessageBox.warning(parent, TITULO, "No se pudo abrir el medidor. Revisa kiosko.log.")

    def _ver() -> None:
        ruta = ultimo_reporte()
        if ruta is None:
            estado.setText("Todavía no hay reportes en esta PC. Usa «Medir ahora».")
        elif not abrir_archivo(ruta):
            estado.setText(f"El último reporte está en: {ruta}")

    medir.clicked.connect(_medir)
    ver.clicked.connect(_ver)
    fila = QHBoxLayout()
    fila.addWidget(medir)
    fila.addWidget(ver)
    fila.addStretch(1)
    capa.addLayout(fila)
    capa.addWidget(estado)
    caja.boton_medir = medir  # para las pruebas
    caja.boton_ver = ver
    caja.estado = estado
    return caja
