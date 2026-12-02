"""«Abono»: primero se busca el apartado de la clienta (2026-12-01).

Antes el abono pedía un nombre libre y quedaba suelto. Ahora se escribe el
nombre (o se escanea el QR del ticket en la Venta rápida) y se elige su
apartado de la lista, con lo que debe a la vista. Si no aparece (un apartado
de antes de esta versión), «Abono sin apartado» abre el abono de siempre.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.ui.dialogs.apartado_dialog import estado_visible
from pos_uniformes.ui.dialogs.venta_folio_dialog import CAFE, CREMA, GRIS


def texto_renglon(r: k.ResumenApartado) -> str:
    estado, _fondo, _color = estado_visible(r)
    piezas = sum(p.cantidad for p in r.piezas)
    return f"{r.cliente}  ·  debe ${r.saldo:,.2f}  ·  {piezas} pz  ·  {estado}  ·  folio {r.folio}"


class ApartadoBuscarDialog(QDialog):
    """`elegido` queda con el apartado; `suelto` en True si pidió el abono de siempre."""

    def __init__(self, parent=None, *, buscar: Callable[[str], list[k.ResumenApartado]]) -> None:
        super().__init__(parent)
        self._buscar = buscar
        self.elegido: k.ResumenApartado | None = None
        self.suelto = False
        self._resultados: list[k.ResumenApartado] = []
        self.setWindowTitle("Abono a apartado")
        self.setMinimumSize(600, 520)
        self.setStyleSheet(
            f"QDialog {{ background: {CREMA}; }}"
            "QLabel { background: transparent; }"
            "QLineEdit { background: #ffffff; color: #2c2a27; border: 2px solid #ddd0c0; border-radius: 12px;"
            "  min-height: 48px; padding: 0 14px; font-size: 17px; }"
            "QListWidget { background: #fffdf9; border: 1px solid #e6dccd; border-radius: 14px; font-size: 16px; }"
            "QListWidget::item { padding: 12px 8px; border-bottom: 1px solid #efe6d8; color: #2c2a27; }"
            "QListWidget::item:selected { background: #f7e3d8; color: #73341c; }"
        )
        ly = QVBoxLayout(self)
        ly.setContentsMargins(22, 20, 22, 18)
        ly.setSpacing(12)
        titulo = QLabel("¿De quién es el apartado?")
        titulo.setStyleSheet(f"font-size: 20px; font-weight: 800; color: {CAFE};")
        ly.addWidget(titulo)
        ayuda = QLabel("Escribe su nombre o el folio del ticket (3F9A-12BC).")
        ayuda.setStyleSheet(f"font-size: 13px; color: {GRIS}; font-weight: 700;")
        ly.addWidget(ayuda)
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText("Nombre de la clienta...")
        ly.addWidget(self.buscador)
        self.lista = QListWidget()
        ly.addWidget(self.lista, 1)
        self.vacio = QLabel("")
        self.vacio.setStyleSheet(f"font-size: 14px; color: {GRIS};")
        ly.addWidget(self.vacio)

        botones = QHBoxLayout()
        cancelar = QPushButton("Cancelar")
        cancelar.setAutoDefault(False)
        cancelar.clicked.connect(self.reject)
        botones.addWidget(cancelar)
        self.btn_suelto = QPushButton("Abono sin apartado")
        self.btn_suelto.setAutoDefault(False)
        self.btn_suelto.clicked.connect(self._on_suelto)
        botones.addWidget(self.btn_suelto)
        botones.addStretch(1)
        self.btn_abrir = QPushButton("Ver apartado")
        self.btn_abrir.setAutoDefault(False)
        self.btn_abrir.setEnabled(False)
        self.btn_abrir.clicked.connect(self._on_abrir)
        botones.addWidget(self.btn_abrir)
        for b, estilo in (
            (cancelar, f"background: #f8f2e9; color: {CAFE}; border: 1.5px solid #ddd0c0;"),
            (self.btn_suelto, f"background: #ffffff; color: {CAFE}; border: 2px solid #ddd0c0;"),
            (self.btn_abrir, "background: #a84f2d; color: #ffffff; border: none;"),
        ):
            b.setStyleSheet(
                f"QPushButton {{ {estilo} border-radius: 14px; min-height: 52px; padding: 0 18px;"
                " font-size: 16px; font-weight: 800; } QPushButton:disabled { background: #e8dbc7; color: #a99a88; }"
            )
        ly.addLayout(botones)

        # Busca mientras escribe, sin pegarle a la base en cada tecla.
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(250)
        self._espera.timeout.connect(self.refrescar)
        self.buscador.textChanged.connect(lambda _t: self._espera.start())
        self.buscador.returnPressed.connect(self._on_abrir)
        self.lista.currentRowChanged.connect(lambda fila: self.btn_abrir.setEnabled(fila >= 0))
        self.lista.itemDoubleClicked.connect(lambda _i: self._on_abrir())
        self.refrescar()
        self.buscador.setFocus()

    def refrescar(self) -> None:
        texto = self.buscador.text().strip()
        try:
            self._resultados = list(self._buscar(texto))
        except Exception as exc:  # noqa: BLE001 — la búsqueda nunca tumba el kiosko
            self._resultados = []
            self.vacio.setText(f"No se pudo buscar: {exc}")
        else:
            self.vacio.setText("" if self._resultados else "No hay apartados abiertos con ese nombre.")
        self.lista.clear()
        for r in self._resultados:
            self.lista.addItem(QListWidgetItem(texto_renglon(r)))
        if self._resultados:
            self.lista.setCurrentRow(0)
        self.btn_abrir.setEnabled(bool(self._resultados))

    def _on_abrir(self) -> None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self._resultados):
            self.elegido = self._resultados[fila]
            self.accept()

    def _on_suelto(self) -> None:
        self.suelto = True
        self.accept()
