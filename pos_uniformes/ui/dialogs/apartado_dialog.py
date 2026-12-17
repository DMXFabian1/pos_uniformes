"""El apartado en el kiosko: cuánto debe, abonarle y entregarlo (2026-12-01).

Se abre al escanear el QR del ticket de apartado o al elegirlo en «Abono».
La cara es la de la venta encontrada por folio (VentaFolioDialog): el folio
grande, la clienta, lo apartado, y abajo el saldo que manda. El abono, la
entrega y la cancelación (entrega 3, con PIN del dueño) los hace quien abre
la ventana (callbacks); aquí solo se pinta.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from decimal import Decimal, InvalidOperation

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

from pos_uniformes.services.apartados import apartado_kiosko_service as k
from pos_uniformes.ui.dialogs.venta_folio_dialog import (
    BORDE,
    CAFE,
    CREMA,
    GRIS,
    TINTA,
    VINO,
    _etiqueta,
    _ficha,
    _tarjeta,
)

_logger = logging.getLogger(__name__)

VERDE = "#2f5d3a"
ROJO = "#a3261b"
_TOGGLE = (
    "QPushButton { background: #ffffff; color: #2c2a27; border: 2px solid #ddd0c0; border-radius: 14px;"
    "  min-height: 50px; font-size: 16px; font-weight: 700; }"
    "QPushButton:checked { background: #f7e3d8; color: #73341c; border: 3px solid #a84f2d; }"
)


def _fecha(momento) -> str:
    if momento is None:
        return ""
    try:
        local = momento.astimezone() if momento.tzinfo else momento
        return local.strftime("%d/%m/%Y")
    except Exception:  # noqa: BLE001
        _logger.debug("Apartado: fecha ilegible %r", momento, exc_info=True)
        return ""


def estado_visible(r: k.ResumenApartado) -> tuple[str, str, str]:
    """(texto, fondo, color) de la ficha de estado (se prueba sin pantalla)."""
    if r.estado == "ENTREGADO":
        return f"Entregado {_fecha(r.entregado)}".strip(), "#eef2ea", VERDE
    if r.estado == "CANCELADO":
        return "Cancelado", "#f6e1de", ROJO
    if r.saldo <= 0:
        return "Liquidado: listo para entregar", "#eef2ea", VERDE
    if r.vencido():
        return f"Venció el {_fecha(r.vence)}", "#f6e1de", ROJO
    dias = r.dias_para_vencer()
    if dias is not None and dias <= 7:
        return f"Vence en {dias} día{'s' if dias != 1 else ''}", "#fbefd5", "#8a5a00"
    return f"Vence el {_fecha(r.vence)}", "#efe4d4", CAFE


def _monto(texto: str) -> Decimal | None:
    limpio = str(texto or "").replace("$", "").replace(",", "").strip()
    try:
        return Decimal(limpio).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


class ApartadoDialog(QDialog):
    def __init__(
        self,
        resumen: k.ResumenApartado,
        parent=None,
        *,
        abonar: Callable[[Decimal, bool], str | None] | None = None,
        entregar: Callable[[], "k.ResumenApartado | str"] | None = None,
        reimprimir: Callable[[], None] | None = None,
        cancelar: Callable[[], "k.ResumenApartado | str | None"] | None = None,
    ) -> None:
        super().__init__(parent)
        self._cancelar = cancelar
        self._abonar = abonar
        self._entregar = entregar
        self._reimprimir = reimprimir
        self.resumen = resumen
        self.setWindowTitle(f"Apartado {resumen.folio}")
        self.setMinimumWidth(520)
        self.setStyleSheet(
            f"QDialog {{ background: {CREMA}; }}"
            "QLineEdit { background: #ffffff; color: #2c2a27; border: 2px solid #ddd0c0; border-radius: 12px;"
            "  min-height: 50px; padding: 0 14px; font-size: 20px; font-weight: 800; }"
        )
        self._ly = QVBoxLayout(self)
        self._ly.setContentsMargins(24, 22, 24, 20)
        self._ly.setSpacing(12)
        self._contenido = QWidget()
        self._contenido.setStyleSheet("background: transparent;")
        self._ly.addWidget(self._contenido)
        self._pintar()

    # ── pintura ─────────────────────────────────────────────────────────
    def _pintar(self) -> None:
        r = self.resumen
        viejo = self._contenido
        self._contenido = QWidget()
        self._contenido.setStyleSheet("background: transparent;")
        self._ly.replaceWidget(viejo, self._contenido)
        viejo.deleteLater()
        ly = QVBoxLayout(self._contenido)
        ly.setContentsMargins(0, 0, 0, 0)
        ly.setSpacing(12)

        ly.addWidget(_etiqueta("APARTADO", f"color: {GRIS}; font-size: 12px; font-weight: 800; letter-spacing: 2px;"))
        fila = QHBoxLayout()
        fila.addWidget(_etiqueta(f"Folio {r.folio}", f"color: {CAFE}; font-size: 28px; font-weight: 900;"))
        fila.addStretch(1)
        texto, fondo, color = estado_visible(r)
        self.ficha_estado = _ficha(texto, fondo, color)
        fila.addWidget(self.ficha_estado, 0, Qt.AlignmentFlag.AlignVCenter)
        ly.addLayout(fila)
        ly.addWidget(_etiqueta(f"👤 <b>{r.cliente}</b>  ·  apartó {r.empleada} el {_fecha(r.creado)}", f"color: {TINTA}; font-size: 15px;"))

        marco, art = _tarjeta()
        piezas = sum(p.cantidad for p in r.piezas)
        art.addWidget(_etiqueta(f"LO APARTADO · {piezas} pieza{'s' if piezas != 1 else ''}", f"color: {GRIS}; font-size: 12px; font-weight: 800;"))
        for p in r.piezas:
            talla = f" · T. {p.talla}" if p.talla else ""
            art.addWidget(_etiqueta(f"{p.nombre}{talla}  ×{p.cantidad}", f"color: {TINTA}; font-size: 15px; font-weight: 700;"))
        ly.addWidget(marco)

        marco, cuentas = _tarjeta()
        for nombre, valor, estilo in (
            ("Total", r.total, f"color: {TINTA}; font-size: 16px; font-weight: 700;"),
            ("Abonado", r.abonado, f"color: {VERDE}; font-size: 16px; font-weight: 700;"),
        ):
            renglon = QHBoxLayout()
            renglon.addWidget(_etiqueta(nombre, estilo))
            renglon.addStretch(1)
            renglon.addWidget(_etiqueta(f"${valor:,.2f}", estilo))
            cuentas.addLayout(renglon)
        renglon = QHBoxLayout()
        renglon.addWidget(_etiqueta("Debe", f"color: {TINTA}; font-size: 19px; font-weight: 900;"))
        renglon.addStretch(1)
        self.saldo = _etiqueta(f"${r.saldo:,.2f}", f"color: {CAFE if r.saldo > 0 else VERDE}; font-size: 28px; font-weight: 900;")
        renglon.addWidget(self.saldo)
        cuentas.addLayout(renglon)
        if r.abonos:
            cuentas.addWidget(_etiqueta("ABONOS", f"color: {GRIS}; font-size: 12px; font-weight: 800; border-top: 1px solid {BORDE}; padding-top: 6px;"))
            for a in r.abonos:
                que = "Anticipo" if a.anticipo else "Abono"
                forma = {"Tarjeta": " (tarjeta)", "Transferencia": " (transferencia)"}.get(a.forma, "")
                cuentas.addWidget(_etiqueta(f"{_fecha(a.fecha)}  {que}{forma}  ${a.monto:,.2f}", f"color: {TINTA}; font-size: 14px;"))
        ly.addWidget(marco)

        self.monto = None
        self.btn_abonar = None
        if r.se_puede_abonar and self._abonar is not None:
            ly.addWidget(_etiqueta("¿Cuánto abona hoy?", f"color: {GRIS}; font-size: 13px; font-weight: 800;"))
            self.monto = QLineEdit()
            self.monto.setPlaceholderText(f"$ hasta {r.saldo:,.2f}")
            ly.addWidget(self.monto)
            pago = QHBoxLayout()
            self.btn_efectivo = QPushButton("✓ 💵  Efectivo")
            self.btn_tarjeta = QPushButton("💳  Tarjeta")
            # 2026-12-17: tercer método.
            self.btn_transferencia = QPushButton("🏦  Transferencia")
            for b in (self.btn_efectivo, self.btn_tarjeta, self.btn_transferencia):
                b.setCheckable(True)
                b.setAutoDefault(False)
                b.setStyleSheet(_TOGGLE)
                pago.addWidget(b)
            self.btn_efectivo.setChecked(True)
            self.btn_efectivo.clicked.connect(lambda: self._set_forma("efectivo"))
            self.btn_tarjeta.clicked.connect(lambda: self._set_forma("tarjeta"))
            self.btn_transferencia.clicked.connect(lambda: self._set_forma("transferencia"))
            ly.addLayout(pago)

        self.error = _etiqueta("", f"color: {ROJO}; font-size: 14px; font-weight: 800;")
        self.error.setVisible(False)
        ly.addWidget(self.error)

        botones = QHBoxLayout()
        botones.setSpacing(12)
        cerrar = QPushButton("Cerrar")
        cerrar.setAutoDefault(False)
        cerrar.setStyleSheet(
            f"QPushButton {{ background: #f8f2e9; color: {CAFE}; border: 1.5px solid #ddd0c0; border-radius: 14px;"
            "  min-height: 52px; padding: 0 20px; font-size: 16px; font-weight: 800; }"
        )
        cerrar.clicked.connect(self.reject)
        botones.addWidget(cerrar)
        if self._reimprimir is not None:
            reimp = QPushButton("🖨  Ticket")
            reimp.setAutoDefault(False)
            reimp.setStyleSheet(
                f"QPushButton {{ background: #ffffff; color: {VINO}; border: 2px solid {VINO}; border-radius: 14px;"
                "  min-height: 52px; padding: 0 18px; font-size: 16px; font-weight: 800; }"
            )
            reimp.clicked.connect(self._reimprimir)
            botones.addWidget(reimp)
        if self.monto is not None:
            self.btn_abonar = QPushButton("💰  Registrar abono")
            self.btn_abonar.setAutoDefault(False)
            self.btn_abonar.setStyleSheet(
                "QPushButton { background: #a84f2d; color: #ffffff; border: none; border-radius: 14px;"
                "  min-height: 52px; padding: 0 20px; font-size: 16px; font-weight: 800; }"
            )
            self.btn_abonar.clicked.connect(self._on_abonar)
            botones.addWidget(self.btn_abonar, 1)
        self.btn_entregar = QPushButton("📦  Entregar")
        self.btn_entregar.setAutoDefault(False)
        self.btn_entregar.setStyleSheet(
            f"QPushButton {{ background: {VERDE}; color: #ffffff; border: none; border-radius: 14px;"
            "  min-height: 52px; padding: 0 20px; font-size: 16px; font-weight: 800; }"
        )
        self.btn_entregar.setVisible(r.se_puede_entregar and self._entregar is not None)
        self.btn_entregar.clicked.connect(self._on_entregar)
        botones.addWidget(self.btn_entregar, 1)
        ly.addLayout(botones)
        # Aparte y discreto, para no tocarlo por error al abonar.
        self.btn_cancelar = None
        if r.abierto and self._cancelar is not None:
            self.btn_cancelar = QPushButton("✕  Cancelar apartado (PIN del dueño)")
            self.btn_cancelar.setAutoDefault(False)
            self.btn_cancelar.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {ROJO}; border: 1.5px solid #e3b8b1; border-radius: 12px;"
                "  min-height: 40px; padding: 0 14px; font-size: 14px; font-weight: 700; }"
            )
            self.btn_cancelar.clicked.connect(self._on_cancelar)
            abajo = QHBoxLayout()
            abajo.addStretch(1)
            abajo.addWidget(self.btn_cancelar)
            ly.addLayout(abajo)
        if self.monto is not None:
            self.monto.setFocus()
            self.monto.returnPressed.connect(self._on_abonar)

    # ── acciones ────────────────────────────────────────────────────────
    def _set_tarjeta(self, tarjeta: bool) -> None:
        self._set_forma("tarjeta" if tarjeta else "efectivo")

    def _set_forma(self, forma: str) -> None:
        """Marca uno de los tres botones de pago (con ✓)."""
        for boton, nombre, texto in (
            (self.btn_efectivo, "efectivo", "💵  Efectivo"),
            (self.btn_tarjeta, "tarjeta", "💳  Tarjeta"),
            (self.btn_transferencia, "transferencia", "🏦  Transferencia"),
        ):
            boton.setChecked(forma == nombre)
            boton.setText(f"✓ {texto}" if forma == nombre else texto)

    def _avisar(self, texto: str) -> None:
        self.error.setText(texto)
        self.error.setVisible(True)

    def _on_abonar(self) -> None:
        monto = _monto(self.monto.text()) if self.monto is not None else None
        problema = k.validar_abono(self.resumen, monto) if monto is not None else "Captura un monto válido."
        if problema:
            self._avisar(problema)
            return
        tarjeta = self.btn_tarjeta.isChecked()
        transferencia = self.btn_transferencia.isChecked()
        # La transferencia va como tercer valor solo cuando aplica (2026-12-17).
        extra = (True,) if transferencia else ()
        error = self._abonar(monto, tarjeta, *extra) if self._abonar is not None else "No disponible."
        if error:
            self._avisar(error)
            return
        self.resumen = k.con_abono_pendiente(self.resumen, monto, tarjeta=tarjeta, transferencia=transferencia)
        self._pintar()

    def _on_cancelar(self) -> None:
        """None = se arrepintió (no pasa nada); texto = el problema."""
        resultado = self._cancelar() if self._cancelar is not None else "No disponible."
        if resultado is None:
            return
        if isinstance(resultado, str):
            self._avisar(resultado)
            return
        self.resumen = resultado
        self._pintar()

    def _on_entregar(self) -> None:
        resultado = self._entregar() if self._entregar is not None else "No disponible."
        if isinstance(resultado, str):
            self._avisar(resultado)
            return
        self.resumen = resultado
        self._pintar()
