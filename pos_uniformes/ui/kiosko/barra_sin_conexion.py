"""Barra amarilla de «Sin conexión» del kiosko, con botón «Reconectar».

Antes (hasta 2026-12-02) la barra era solo un letrero: cuando la PC principal
se caía, el kiosko esperaba al watchdog (cada 5 min) para volver a intentar.
Dany pidió (2026-12-03) un botón dentro de la misma barra para reintentar al
momento, pensado para el dedo: grande y a la derecha del texto.

La barra no sabe de la base: solo pinta y avisa. Al tocar «Reconectar» emite
`reconectar_pedido`, y la ventana lanza el mismo chequeo de fondo que usa el
watchdog (`_start_background_db_refresh`). Cuando llega la respuesta, la
ventana vuelve a poner el texto y el botón regresa a la normalidad.

Conserva lo que el resto del kiosko ya usaba de la barra vieja (un QLabel):
`setText`, `text`, `setVisible`, `isHidden` y el objectName `offlineBanner`.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

TEXTO_BOTON = "Reconectar"
TEXTO_BOTON_TRABAJANDO = "Reconectando…"
AVISO_SIN_RESPUESTA = (
    "Intenté reconectar y la PC principal no contestó: revisa que esté encendida."
)
# Si la respuesta nunca llega (no debería), el botón se libera solo.
ESPERA_MAXIMA_MS = 45_000


class BarraSinConexion(QFrame):
    """Letrero amarillo + botón «Reconectar» (oculto cuando no hace falta)."""

    reconectar_pedido = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("offlineBanner")

        self._texto = QLabel("")
        self._texto.setObjectName("offlineBannerText")
        self._texto.setWordWrap(True)

        self.boton_reconectar = QPushButton(TEXTO_BOTON)
        self.boton_reconectar.setObjectName("reconnectButton")
        self.boton_reconectar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.boton_reconectar.setMinimumHeight(44)   # táctil
        self.boton_reconectar.setMinimumWidth(150)
        self.boton_reconectar.clicked.connect(self._al_tocar)
        self.boton_reconectar.setVisible(False)

        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_MAXIMA_MS)
        self._espera.timeout.connect(self.listo)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 8, 6)
        layout.setSpacing(12)
        layout.addWidget(self._texto, 1)
        layout.addWidget(self.boton_reconectar, 0, Qt.AlignmentFlag.AlignVCenter)

    # --- Lo que la barra vieja (QLabel) ya ofrecía -------------------------
    def setText(self, texto: str) -> None:  # noqa: N802 — mismo nombre que QLabel
        self._texto.setText(texto)

    def text(self) -> str:
        return self._texto.text()

    # --- El botón ---------------------------------------------------------
    def mostrar_boton(self, visible: bool) -> None:
        """Con conexión no tiene sentido ofrecer reconectar."""
        self.boton_reconectar.setVisible(bool(visible))
        if not visible:
            self.listo()

    @property
    def reconectando(self) -> bool:
        return not self.boton_reconectar.isEnabled()

    def listo(self) -> None:
        """Regresa el botón a «Reconectar», listo para otro intento."""
        self._espera.stop()
        self.boton_reconectar.setEnabled(True)
        self.boton_reconectar.setText(TEXTO_BOTON)

    def avisar_sin_respuesta(self) -> None:
        """Tras un intento a mano que falló: se dice, sin quitar lo demás."""
        actual = self.text()
        if AVISO_SIN_RESPUESTA not in actual:
            self.setText(f"{actual}\n{AVISO_SIN_RESPUESTA}" if actual else AVISO_SIN_RESPUESTA)

    def _al_tocar(self) -> None:
        if self.reconectando:
            return
        self.boton_reconectar.setEnabled(False)
        self.boton_reconectar.setText(TEXTO_BOTON_TRABAJANDO)
        self._espera.start()
        self.reconectar_pedido.emit()
