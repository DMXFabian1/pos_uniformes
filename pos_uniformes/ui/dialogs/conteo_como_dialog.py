"""«¿Cómo vas a contar?»: en papel o aquí en la pantalla.

Paso 3 del rediseño de Conteos (camino B, 2026-12-03). Daniel decidió que
en enero las chicas **elijan cada vez**: el botón «Contar ›» pregunta una
sola vez y ya. Antes había dos caminos separados («Imprimir hoja» y «Ya
conté — capturar lo que anoté») y había que saber cuál tocar.

Pensado para el dedo: dos botones grandes y uno chico.

- **En papel**: sale la hoja carta (la HP), como siempre.
- **Aquí en la pantalla**: se abre la jornada y entra directo a capturar.
- **Tira de tickets**: el respaldo de siempre cuando la HP falla; va chico
  porque casi no se usa, y así la pregunta sigue siendo una sola.

El diálogo solo pregunta; quien lo abre hace lo demás. Los valores de papel
son los mismos que `ConteoDestinoDialog` (carta / tira), para pasarlos tal
cual a la impresión sin volver a preguntar a qué impresora.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import _ESTILO, ConteoDestinoDialog

#: Alto mínimo de los botones grandes: cómodos con el dedo en el kiosko.
ALTO_BOTON = 88


class ConteoComoDialog(QDialog):
    """Pregunta una vez cómo se va a contar y deja la respuesta en `como`."""

    PAPEL = ConteoDestinoDialog.CARTA      # "carta"
    TIRA = ConteoDestinoDialog.TIRA        # "tira"
    PANTALLA = "pantalla"

    def __init__(self, parent: QWidget | None = None, *, titulo: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("¿Cómo vas a contar?")
        self.setStyleSheet(_ESTILO)
        self.como: str = ""

        layout = QVBoxLayout()
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        if titulo:
            encabezado = QLabel(titulo)
            encabezado.setStyleSheet("font-size: 14px; font-weight: 700; color: #8a7a68;")
            layout.addWidget(encabezado)
        pregunta = QLabel("¿Cómo vas a contar?")
        pregunta.setStyleSheet("font-size: 20px; font-weight: 800;")
        layout.addWidget(pregunta)

        fila = QHBoxLayout()
        fila.setSpacing(12)
        self.papel_btn = QPushButton("🖨  En papel\nsale la hoja para anotar")
        self.papel_btn.setMinimumSize(240, ALTO_BOTON)
        self.papel_btn.setAutoDefault(False)
        self.papel_btn.clicked.connect(lambda: self._elegir(self.PAPEL))
        fila.addWidget(self.papel_btn)
        self.pantalla_btn = QPushButton("✋  Aquí en la pantalla\ncuento y voy escribiendo")
        self.pantalla_btn.setObjectName("primaryButton")
        self.pantalla_btn.setMinimumSize(240, ALTO_BOTON)
        self.pantalla_btn.setAutoDefault(False)
        self.pantalla_btn.clicked.connect(lambda: self._elegir(self.PANTALLA))
        fila.addWidget(self.pantalla_btn)
        layout.addLayout(fila)

        abajo = QHBoxLayout()
        self.tira_btn = QPushButton("🧾 En tira de tickets (si la HP falla)")
        self.tira_btn.setAutoDefault(False)
        self.tira_btn.setStyleSheet("QPushButton { padding: 6px 12px; font-size: 12px; }")
        self.tira_btn.clicked.connect(lambda: self._elegir(self.TIRA))
        abajo.addWidget(self.tira_btn)
        abajo.addStretch()
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        botones.rejected.connect(self.reject)
        abajo.addWidget(botones)
        layout.addLayout(abajo)
        self.setLayout(layout)

    def _elegir(self, como: str) -> None:
        self.como = como
        self.accept()

    @property
    def en_papel(self) -> bool:
        return self.como in (self.PAPEL, self.TIRA)


def preguntar_como(parent: QWidget | None, *, titulo: str = "") -> str:
    """Abre la pregunta y devuelve `"carta"`, `"tira"`, `"pantalla"` o `""`
    si se canceló."""
    dlg = ConteoComoDialog(parent, titulo=titulo)
    if dlg.exec() != int(QDialog.DialogCode.Accepted):
        return ""
    return dlg.como
