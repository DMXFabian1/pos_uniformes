"""«Abono»: primero se busca el apartado de la clienta (2026-12-01).

Antes el abono pedía un nombre libre y quedaba suelto. Ahora se escribe el
nombre (o se escanea el QR del ticket en la Venta rápida) y se elige su
apartado de la lista, con lo que debe a la vista. Si no aparece (un apartado
de antes de esta versión), «Abono sin apartado» abre el abono de siempre.

Entrega 3 (2026-12-02): «Vencidos» enseña solo los que ya pasaron su fecha y
todavía deben, del más atrasado al más reciente, para llamarles o cancelarlos.
"""

from __future__ import annotations

import logging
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

_logger = logging.getLogger(__name__)


def texto_renglon(r: k.ResumenApartado) -> str:
    estado, _fondo, _color = estado_visible(r)
    piezas = sum(p.cantidad for p in r.piezas)
    return f"{r.cliente}  ·  debe ${r.saldo:,.2f}  ·  {piezas} pz  ·  {estado}  ·  folio {r.folio}"


class ApartadoBuscarDialog(QDialog):
    """`elegido` queda con el apartado; `suelto` en True si pidió el abono de siempre."""

    def __init__(
        self,
        parent=None,
        *,
        buscar: Callable[..., list[k.ResumenApartado]],
        contar_vencidos: Callable[[], int] | None = None,
    ) -> None:
        super().__init__(parent)
        self._buscar = buscar
        self._contar_vencidos = contar_vencidos
        self.solo_vencidos = False
        self.elegido: k.ResumenApartado | None = None
        self.suelto = False
        self._resultados: list[k.ResumenApartado] = []
        self.setWindowTitle("Apartados")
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
        filtro = QHBoxLayout()
        self.btn_todos = QPushButton("Abiertos")
        self.btn_vencidos = QPushButton("⚠ Vencidos")
        for b in (self.btn_todos, self.btn_vencidos):
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setStyleSheet(
                "QPushButton { background: #ffffff; color: #2c2a27; border: 2px solid #ddd0c0; border-radius: 12px;"
                "  min-height: 40px; padding: 0 16px; font-size: 15px; font-weight: 700; }"
                "QPushButton:checked { background: #f7e3d8; color: #73341c; border: 3px solid #a84f2d; }"
            )
        self.btn_todos.setChecked(True)
        self.btn_todos.clicked.connect(lambda: self._set_vencidos(False))
        self.btn_vencidos.clicked.connect(lambda: self._set_vencidos(True))
        filtro.addWidget(titulo)
        filtro.addStretch(1)
        filtro.addWidget(self.btn_todos)
        filtro.addWidget(self.btn_vencidos)
        ly.addLayout(filtro)
        self._pintar_cuenta_vencidos()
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
            if self.solo_vencidos:
                self._resultados = list(self._buscar(texto, solo_vencidos=True))
            else:
                self._resultados = list(self._buscar(texto))
        except Exception as exc:  # noqa: BLE001 — la búsqueda nunca tumba el kiosko
            self._resultados = []
            self.vacio.setText(f"No se pudo buscar: {exc}")
        else:
            if self._resultados:
                self.vacio.setText("")
            elif self.solo_vencidos:
                self.vacio.setText("No hay apartados vencidos" + (" con ese nombre." if texto else "."))
            else:
                self.vacio.setText("No hay apartados abiertos con ese nombre.")
        self.lista.clear()
        for r in self._resultados:
            self.lista.addItem(QListWidgetItem(texto_renglon(r)))
        if self._resultados:
            self.lista.setCurrentRow(0)
        self.btn_abrir.setEnabled(bool(self._resultados))

    def _set_vencidos(self, vencidos: bool) -> None:
        self.solo_vencidos = vencidos
        self.btn_todos.setChecked(not vencidos)
        self.btn_vencidos.setChecked(vencidos)
        self.refrescar()

    def _pintar_cuenta_vencidos(self) -> None:
        if self._contar_vencidos is None:
            return
        try:
            cuantos = int(self._contar_vencidos())
        except Exception:  # noqa: BLE001 — el número es de adorno
            _logger.debug("Apartados: no se pudo contar los vencidos", exc_info=True)
            return
        self.btn_vencidos.setText(f"⚠ Vencidos ({cuantos})" if cuantos else "⚠ Vencidos")

    def _on_abrir(self) -> None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self._resultados):
            self.elegido = self._resultados[fila]
            self.accept()

    def _on_suelto(self) -> None:
        self.suelto = True
        self.accept()
