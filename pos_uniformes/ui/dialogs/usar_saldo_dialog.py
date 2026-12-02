"""¿Cuánto saldo del Monedero usar? (Daniel, 2026-12-02: «Todo / Mitad / Otro monto»).

Sale en el kiosko al tocar «Usar saldo», después de confirmar al titular
(los últimos 4 de su teléfono). Tres botones grandes, para usar con el dedo:

- **Todo**: lo más que se puede usar en esta compra (lo de siempre).
- **La mitad**: la mitad de eso, para el cliente que quiere guardar algo.
- **Otro monto**: abre el teclado numérico para escribir cuánto.

Los montos salen de `monedero_service.opciones_saldo` y
`revisar_monto_saldo` (puros y probados); aquí solo se pregunta.

Al cerrar: `eleccion` es None si se canceló; si no, `todo` (True si eligió
Todo: sigue al total si el carrito cambia) y `monto` (lo elegido).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.services.fidelizacion import monedero_service as mon

_ESTILO = (
    "QDialog { background: #fdf8f3; }"
    "QLabel { color: #3d2e22; background: transparent; }"
    "QLabel#saldoTitulo { font-size: 20px; font-weight: 800; color: #73341c; }"
    "QLabel#saldoDato { font-size: 15px; }"
    "QLabel#saldoAviso { font-size: 14px; font-weight: 700; color: #a3281b; }"
    "QLabel#saldoVista { font-size: 15px; font-weight: 700; color: #2f6b3a; }"
    "QPushButton#saldoOpcion { background: #ffffff; color: #73341c; border: 2px solid #a84f2d;"
    "  border-radius: 14px; min-height: 84px; font-size: 18px; font-weight: 800; }"
    "QPushButton#saldoOpcion:pressed { background: #f7e3d8; }"
    "QPushButton#saldoUsar { background: #87492c; color: #ffffff; border: none;"
    "  border-radius: 12px; min-height: 52px; font-size: 17px; font-weight: 800; }"
    "QPushButton#saldoUsar:disabled { background: #cbb3a3; }"
    "QPushButton#saldoCancelar { background: #ffffff; color: #3d2e22;"
    "  border: 1.5px solid #ddd0c0; border-radius: 12px; min-height: 52px; font-size: 17px; }"
    "QLineEdit { background: #ffffff; color: #73341c; border: 2px solid #a84f2d; border-radius: 12px;"
    "  min-height: 56px; padding: 0 14px; font-size: 26px; font-weight: 800; }"
)


@dataclass(frozen=True)
class EleccionSaldo:
    todo: bool
    monto: Decimal


def _dinero(valor: Decimal) -> str:
    return f"${valor:,.2f}"


class UsarSaldoDialog(QDialog):
    def __init__(self, parent: QWidget | None, *, nombre: str, total, disponible) -> None:
        super().__init__(parent)
        self._total = Decimal(str(total))
        self._disponible = Decimal(str(disponible))
        self.opciones = mon.opciones_saldo(self._total, self._disponible)
        self.eleccion: EleccionSaldo | None = None
        self._monto_otro: Decimal | None = None
        self.setWindowTitle("Usar saldo")
        self.setModal(True)
        self.setMinimumWidth(440)
        self.setStyleSheet(_ESTILO)

        ly = QVBoxLayout(self)
        ly.setContentsMargins(24, 20, 24, 20)
        ly.setSpacing(12)
        titulo = QLabel("👛 ¿Cuánto saldo usa?")
        titulo.setObjectName("saldoTitulo")
        ly.addWidget(titulo)
        dato = QLabel(f"{nombre or 'El cliente'} tiene {_dinero(self._disponible)} · la compra es de {_dinero(self._total)}")
        dato.setObjectName("saldoDato")
        dato.setWordWrap(True)
        ly.addWidget(dato)

        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.btn_todo = self._opcion(f"Todo\n{_dinero(self.opciones.todo)}")
        self.btn_todo.clicked.connect(lambda: self._elegir(True, self.opciones.todo))
        self.btn_mitad = self._opcion(f"La mitad\n{_dinero(self.opciones.mitad)}")
        self.btn_mitad.clicked.connect(lambda: self._elegir(False, self.opciones.mitad))
        self.btn_mitad.setVisible(self.opciones.mitad > 0)
        self.btn_otro = self._opcion("Otro\nmonto")
        self.btn_otro.clicked.connect(self._mostrar_otro)
        for b in (self.btn_todo, self.btn_mitad, self.btn_otro):
            fila.addWidget(b, 1)
        ly.addLayout(fila)

        # «Otro monto»: escondido hasta que lo tocan.
        self.panel_otro = QWidget()
        po = QVBoxLayout(self.panel_otro)
        po.setContentsMargins(0, 4, 0, 0)
        po.setSpacing(8)
        self.monto_input = QLineEdit()
        self.monto_input.setPlaceholderText("$0.00")
        self.monto_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.monto_input.textChanged.connect(self._revisar_otro)
        self.monto_input.returnPressed.connect(self._usar_otro)
        po.addWidget(self.monto_input)
        self.vista_label = QLabel("")
        self.vista_label.setObjectName("saldoVista")
        self.vista_label.setWordWrap(True)
        po.addWidget(self.vista_label)
        self.aviso_label = QLabel("")
        self.aviso_label.setObjectName("saldoAviso")
        self.aviso_label.setWordWrap(True)
        po.addWidget(self.aviso_label)
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        po.addLayout(QuickSaleWidget._teclado_numerico(self.monto_input))
        self.btn_usar_otro = QPushButton("Usar este monto")
        self.btn_usar_otro.setObjectName("saldoUsar")
        self.btn_usar_otro.setAutoDefault(False)
        self.btn_usar_otro.setEnabled(False)
        self.btn_usar_otro.clicked.connect(self._usar_otro)
        po.addWidget(self.btn_usar_otro)
        self.panel_otro.setVisible(False)
        ly.addWidget(self.panel_otro)

        self.btn_cancelar = QPushButton("Cancelar · no usar saldo")
        self.btn_cancelar.setObjectName("saldoCancelar")
        self.btn_cancelar.setAutoDefault(False)
        self.btn_cancelar.clicked.connect(self.reject)
        ly.addWidget(self.btn_cancelar)

    @staticmethod
    def _opcion(texto: str) -> QPushButton:
        b = QPushButton(texto)
        b.setObjectName("saldoOpcion")
        b.setAutoDefault(False)
        return b

    def _elegir(self, todo: bool, monto: Decimal) -> None:
        if monto <= 0:
            return
        self.eleccion = EleccionSaldo(todo=todo, monto=monto)
        self.accept()

    def _mostrar_otro(self) -> None:
        self.panel_otro.setVisible(True)
        self.monto_input.setFocus()
        self.adjustSize()

    def _revisar_otro(self, texto: str) -> None:
        texto = (texto or "").replace("$", "").replace(",", "").strip()
        self._monto_otro = None
        if not texto:
            self.vista_label.setText("")
            self.aviso_label.setText("")
            self.btn_usar_otro.setEnabled(False)
            return
        usado, por_que = mon.revisar_monto_saldo(self._total, self._disponible, texto)
        if usado is None:
            self.vista_label.setText("")
            self.aviso_label.setText(por_que or "")
            self.btn_usar_otro.setEnabled(False)
            return
        self._monto_otro = usado
        self.aviso_label.setText("")
        self.vista_label.setText(
            f"Usa {_dinero(usado)} de saldo · por cobrar {_dinero(self._total - usado)}"
        )
        self.btn_usar_otro.setEnabled(True)

    def _usar_otro(self) -> None:
        if self._monto_otro is None:
            return
        self._elegir(self._monto_otro >= self.opciones.todo, self._monto_otro)


def preguntar_saldo(parent: QWidget | None, *, nombre: str, total, disponible) -> EleccionSaldo | None:
    """Abre la ventanita y regresa lo elegido, o None si cancelaron.

    Sin pantalla (pruebas, revisiones de arranque) no se abre nada y se elige
    «Todo», lo mismo que hacía «Usar saldo» antes de esta ventanita: así una
    prueba que no la parchee no se cuelga."""
    from pos_uniformes.ui.helpers.pin_dueno_dialog import _hay_pantalla

    if not _hay_pantalla():
        todo = mon.opciones_saldo(total, disponible).todo
        return EleccionSaldo(todo=True, monto=todo) if todo > 0 else None
    dlg = UsarSaldoDialog(parent, nombre=nombre, total=total, disponible=disponible)
    try:
        dlg.exec()
        return dlg.eleccion
    finally:
        dlg.deleteLater()
