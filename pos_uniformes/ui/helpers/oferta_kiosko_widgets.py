"""El «gran hallazgo»: cómo se ve una prenda en Oferta o Liquidación en el kiosko.

Daniel (2026-12-01): *«quiero que la gente se emocione al verlo, como si
hubiera encontrado una gran oferta, ahora está muy discreto»*.

Solo pinta: los textos salen de `rebaja_service.oferta_en_pantalla` y nada de
aquí cambia lo que se cobra. Sin rebaja, todo queda oculto y la pantalla es la
de siempre.

- `LetreroOferta`: la franja roja «★ ¡LIQUIDACIÓN! ★ −50%». Late (cambia de
  tono) mientras se ve; el reloj se detiene solo al ocultarse.
- `estilo_precio_antes` / `estilo_ahorro`: el precio de antes tachado y la
  pastilla amarilla «¡Te ahorras $200!».
- `html_precio_tarjeta`: «$̶3̶9̶9̶ $199» en rico para tarjetas y carrito.

Sin emojis a propósito: en Windows el kiosko los pinta en blanco y negro.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

ROJO = "#d7261e"
ROJO_OSCURO = "#a3150f"
NARANJA = "#f0661a"
AMARILLO = "#ffd84d"
TINTA = "#5b0f0a"
GRIS_ANTES = "#8a8177"

#: Cada cuánto late el letrero (ms). Lento: llama la atención sin marear.
LATIDO_MS = 650

_FONDOS = (
    f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ROJO_OSCURO}, stop:1 {ROJO})",
    f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ROJO}, stop:1 {NARANJA})",
)


def _estilo_letrero(fase: int) -> str:
    return (
        f"QFrame#letreroOferta {{ background: {_FONDOS[fase % 2]}; border-radius: 14px; }}"
        "QLabel#letreroTitulo { color: #ffffff; font-size: 26px; font-weight: 900; letter-spacing: 1px;"
        " background: transparent; }"
        f"QLabel#letreroPct {{ background: {AMARILLO}; color: {TINTA}; font-size: 22px; font-weight: 900;"
        " border-radius: 12px; padding: 2px 12px; }"
    )


class LetreroOferta(QFrame):
    """La franja que grita la oferta. Oculta mientras no haya rebaja."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("letreroOferta")
        self._fase = 0
        ly = QHBoxLayout(self)
        ly.setContentsMargins(18, 10, 12, 10)
        ly.setSpacing(12)
        self.titulo = QLabel("")
        self.titulo.setObjectName("letreroTitulo")
        self.pct = QLabel("")
        self.pct.setObjectName("letreroPct")
        self.pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ly.addWidget(self.titulo, 1)
        ly.addWidget(self.pct, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setStyleSheet(_estilo_letrero(0))
        # Hijo del letrero: si el letrero se destruye, el reloj se va con él.
        self.latido = QTimer(self)
        self.latido.setInterval(LATIDO_MS)
        self.latido.timeout.connect(self._latir)
        self.setVisible(False)

    def mostrar(self, oferta) -> None:
        """Con `oferta` (OfertaEnPantalla) se prende y late; con None se apaga."""
        if oferta is None:
            self.latido.stop()
            self.setVisible(False)
            return
        self.titulo.setText(f"★  {oferta.titulo}  ★")
        self.pct.setText(oferta.porcentaje)
        self.pct.setVisible(bool(oferta.porcentaje))
        self.setVisible(True)

    def _latir(self) -> None:
        self._fase += 1
        self.setStyleSheet(_estilo_letrero(self._fase))

    def showEvent(self, event) -> None:  # noqa: N802 — nombre de Qt
        super().showEvent(event)
        self.latido.start()

    def hideEvent(self, event) -> None:  # noqa: N802 — nombre de Qt
        self.latido.stop()
        super().hideEvent(event)


def estilo_precio_antes(tamano: int = 30) -> str:
    return (
        f"QLabel {{ color: {GRIS_ANTES}; font-size: {tamano}px; font-weight: 700;"
        " text-decoration: line-through; background: transparent; }"
    )


def estilo_precio_oferta() -> str:
    return f"color: {ROJO};"


def estilo_ahorro(tamano: int = 20) -> str:
    return (
        f"QLabel {{ background: {AMARILLO}; color: {TINTA}; font-size: {tamano}px; font-weight: 900;"
        " border-radius: 12px; padding: 6px 14px; }"
    )


def html_precio_tarjeta(oferta, *, tamano_ahora: int = 17, tamano_antes: int = 13) -> str:
    """«$399 (tachado) $199 (rojo)» en una línea de texto rico."""
    return (
        f"<span style='color:{GRIS_ANTES}; font-size:{tamano_antes}px; text-decoration:line-through;'>"
        f"{oferta.antes}</span>&nbsp;&nbsp;"
        f"<span style='color:{ROJO}; font-size:{tamano_ahora}px; font-weight:900;'>{oferta.ahora}</span>"
    )


def estilo_cinta() -> str:
    """La cinta que cruza la esquina de la foto en las tarjetas de Ropa."""
    return (
        f"QLabel {{ background: {ROJO}; color: #ffffff; font-size: 12px; font-weight: 900;"
        " letter-spacing: 1px; border-radius: 8px; padding: 4px 10px; }"
    )
