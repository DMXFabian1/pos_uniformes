"""Pestaña «Ligar venta» de Monederos de clientes (Oficina, solo ADMIN).

Dany (2026-12-04): una herramienta para ligar una venta ya cobrada a un
cliente y que le dé su Monedero. Caso de siempre: la empleada cobra y
después registra a la clienta, y la venta se queda sin ella.

Aquí solo se elige y se confirma; las reglas están en
services/fidelizacion/ligar_venta_service.py.
"""

from __future__ import annotations

import logging
from datetime import timezone
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.fidelizacion import ligar_venta_service as lig
from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.services.libreta.libreta_service import nombre_forma_de_pago

_logger = logging.getLogger(__name__)

MOTIVO_SUGERIDO = "Se registró después de cobrar"


def _item(texto: str, derecha: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(texto)
    if derecha:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return it


def _fecha(momento) -> str:
    if momento is None:
        return ""
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone().strftime("%d/%m %H:%M")


def _tabla(columnas: list[str], estirar: int) -> QTableWidget:
    """Tabla con la estética de clientes (`cliTabla`, ui/styles/clientes_styles.py)."""
    t = QTableWidget(0, len(columnas))
    t.setObjectName("cliTabla")
    t.setHorizontalHeaderLabels(columnas)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(estirar, QHeaderView.ResizeMode.Stretch)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(40)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    return t


def _seccion(texto: str) -> QLabel:
    etiqueta = QLabel(texto)
    etiqueta.setObjectName("cliSeccion")
    return etiqueta


class LigarVentaTab(QWidget):
    def __init__(self, parent, *, usuario_id: int) -> None:
        super().__init__(parent)
        self.usuario_id = int(usuario_id)
        self._ventas: list[tuple] = []
        self._clientes: list[tuple] = []
        self._cargado = False

        ly = QVBoxLayout(self)
        ly.setSpacing(10)
        explica = QLabel(
            f"Para una venta que se cobró sin cliente (de los últimos {lig.PLAZO_DIAS} días), "
            "por ejemplo cuando la clienta se registró después de pagar. Elige la venta y la "
            "clienta: antes de confirmar se ve cuánto Monedero gana. Gana con las mismas reglas "
            "del kiosko (Oferta y Liquidación no suman, mitad con tarjeta) y queda anotado quién "
            "la ligó y por qué."
        )
        explica.setWordWrap(True)
        explica.setObjectName("cliNota")
        ly.addWidget(explica)

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(14)
        izq = QVBoxLayout()
        izq.addWidget(_seccion("1. VENTA SIN CLIENTE"))
        self.tabla_ventas = _tabla(["Núm.", "Fecha", "Empleada", "Total", "Pago"], 2)
        self.tabla_ventas.itemSelectionChanged.connect(self._revisar)
        izq.addWidget(self.tabla_ventas, 1)
        actualizar = QPushButton("Actualizar")
        actualizar.setObjectName("toolbarGhostButton")
        actualizar.setAutoDefault(False)
        actualizar.clicked.connect(self.cargar)
        izq.addWidget(actualizar, alignment=Qt.AlignmentFlag.AlignLeft)
        cuerpo.addLayout(izq, 1)

        der = QVBoxLayout()
        der.addWidget(_seccion("2. CLIENTE · PRIMERO LOS MÁS NUEVOS"))
        fila = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setObjectName("cliBuscar")
        self.buscar.setPlaceholderText("Nombre, teléfono o código CLI-…")
        self.buscar.returnPressed.connect(self._buscar_clientes)
        fila.addWidget(self.buscar, 1)
        btn = QPushButton("Buscar")
        btn.setObjectName("toolbarSecondaryButton")
        btn.setAutoDefault(False)
        btn.clicked.connect(self._buscar_clientes)
        fila.addWidget(btn)
        der.addLayout(fila)
        self.tabla_clientes = _tabla(["Código", "Nombre", "Alta"], 1)
        self.tabla_clientes.itemSelectionChanged.connect(self._revisar)
        der.addWidget(self.tabla_clientes, 1)
        cuerpo.addLayout(der, 1)
        ly.addLayout(cuerpo, 1)

        pie = QHBoxLayout()
        self.detalle = QLabel("Elige una venta y un cliente.")
        self.detalle.setObjectName("cliNota")
        self.detalle.setWordWrap(True)
        self.detalle.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pie.addWidget(self.detalle, 1)
        self.btn_ligar = QPushButton("Ligar y dar Monedero…")
        self.btn_ligar.setObjectName("toolbarPrimaryButton")
        self.btn_ligar.setAutoDefault(False)
        self.btn_ligar.setEnabled(False)
        self.btn_ligar.clicked.connect(self._ligar)
        pie.addWidget(self.btn_ligar, 0, Qt.AlignmentFlag.AlignVCenter)
        ly.addLayout(pie)

    # ─── Lectura ─────────────────────────────────────────────────────────

    def _leer(self, consulta):
        try:
            with get_session() as session:
                return consulta(session)
        except mon.MonederoError as exc:
            self.detalle.setText(str(exc))
            return None
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Ligar venta: no se pudo leer")
            QMessageBox.critical(self, "Ligar venta", f"No se pudo leer la información.\n\n{exc}")
            return None

    def cargar_si_hace_falta(self) -> None:
        if not self._cargado:
            self.cargar()

    def cargar(self) -> None:
        """Ventas sin cliente y clientes recientes, desde la caja."""
        self._cargado = True

        def _consulta(session):
            ventas = [
                (v.id, v.created_at, v.employee_name or v.employee_code, Decimal(str(v.monto_total)),
                 nombre_forma_de_pago(v))
                for v in lig.ventas_sin_cliente(session)
            ]
            clientes = [(c.id, c.codigo_cliente, c.nombre, c.created_at) for c in lig.clientes_recientes(session)]
            return ventas, clientes

        datos = self._leer(_consulta)
        if datos is None:
            return
        self._ventas, clientes = datos
        self.tabla_ventas.setRowCount(len(self._ventas))
        for i, (vid, cuando, empleada, total, pago) in enumerate(self._ventas):
            self.tabla_ventas.setItem(i, 0, _item(f"#{vid}"))
            self.tabla_ventas.setItem(i, 1, _item(_fecha(cuando)))
            self.tabla_ventas.setItem(i, 2, _item(str(empleada)))
            self.tabla_ventas.setItem(i, 3, _item(f"${total:,.2f}", True))
            self.tabla_ventas.setItem(i, 4, _item(pago))
        self._pintar_clientes(clientes)
        self._revisar()

    def _buscar_clientes(self) -> None:
        texto = self.buscar.text().strip()
        if not texto:
            self.cargar()
            return

        def _consulta(session):
            return [(c.id, c.codigo_cliente, c.nombre, c.created_at) for c in mon.buscar_clientes(session, texto, 100)]

        clientes = self._leer(_consulta)
        if clientes is not None:
            self._pintar_clientes(clientes)

    def _pintar_clientes(self, clientes: list[tuple]) -> None:
        self._clientes = clientes
        self.tabla_clientes.setRowCount(len(clientes))
        for i, (_cid, codigo, nombre, alta) in enumerate(clientes):
            self.tabla_clientes.setItem(i, 0, _item(codigo))
            self.tabla_clientes.setItem(i, 1, _item(nombre))
            self.tabla_clientes.setItem(i, 2, _item(_fecha(alta)))

    def _elegidos(self) -> tuple[int, int] | None:
        fv, fc = self.tabla_ventas.currentRow(), self.tabla_clientes.currentRow()
        if not (0 <= fv < len(self._ventas)) or not (0 <= fc < len(self._clientes)):
            return None
        if not self.tabla_ventas.selectedItems() or not self.tabla_clientes.selectedItems():
            return None
        return self._ventas[fv][0], self._clientes[fc][0]

    def _revisar(self) -> None:
        self.btn_ligar.setEnabled(False)
        elegidos = self._elegidos()
        if elegidos is None:
            self.detalle.setText("Elige una venta y un cliente.")
            return
        venta_id, cliente_id = elegidos
        r = self._leer(lambda s: lig.revisar(s, venta_id=venta_id, cliente_id=cliente_id))
        if r is None:
            return
        self.detalle.setText(texto_revision(r))
        self.btn_ligar.setEnabled(True)

    # ─── Escritura ───────────────────────────────────────────────────────

    def _ligar(self) -> None:
        elegidos = self._elegidos()
        if elegidos is None:
            return
        venta_id, cliente_id = elegidos
        r = self._leer(lambda s: lig.revisar(s, venta_id=venta_id, cliente_id=cliente_id))
        if r is None:
            return
        motivo, ok = QInputDialog.getText(
            self, "Ligar venta", f"¿Por qué se liga la venta #{venta_id} a {r.cliente_nombre}?",
            text=MOTIVO_SUGERIDO,
        )
        if not ok:
            return
        gana = f"Gana ${r.cashback:,.2f} de Monedero." if not r.sin_monedero_por else "No gana Monedero."
        if QMessageBox.question(
            self, "Ligar venta",
            f"¿Ligar la venta #{venta_id} (${r.total:,.2f}) a {r.cliente_nombre}?\n{gana}\n\n"
            "Queda anotado en la venta y en la ficha del cliente.",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            with get_session() as session:
                try:
                    hecho = lig.ligar(
                        session, venta_id=venta_id, cliente_id=cliente_id,
                        usuario_id=self.usuario_id, motivo=motivo,
                    )
                    session.commit()
                except Exception:
                    session.rollback()
                    raise
        except (mon.MonederoError, PermissionError) as exc:
            QMessageBox.warning(self, "Ligar venta", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Ligar venta: no se pudo guardar")
            QMessageBox.critical(self, "Ligar venta", f"No se pudo guardar.\n\n{exc}")
            return
        QMessageBox.information(
            self, "Ligar venta",
            f"Venta #{hecho.venta_id} ligada a {hecho.cliente_nombre}.\n"
            f"Monedero abonado: ${hecho.cashback:,.2f}",
        )
        self.cargar()
        # 2026-12-04: su chat de WhatsApp con el aviso del Monedero ya escrito.
        from pos_uniformes.ui.helpers.libreta_ligar_clienta_helper import avisar_por_whatsapp

        whatsapp = avisar_por_whatsapp(
            self, cliente_id=hecho.cliente_id, abono=hecho.cashback, venta_id=hecho.venta_id,
            movimiento_id=hecho.movimiento_id, usuario_id=self.usuario_id,
        )
        if whatsapp:
            self.detalle.setText(whatsapp)


def texto_revision(r: lig.Revision) -> str:
    """Lo que se ve antes de confirmar (HTML corto)."""
    programa = r.programa or "sin programa"
    lineas = [f"<b>Venta #{r.venta_id}</b> (${r.total:,.2f}) → <b>{r.cliente_nombre}</b> · {programa}"]
    if r.sin_monedero_por:
        lineas.append(f"Se liga, pero <b>no gana Monedero</b>: {r.sin_monedero_por}.")
    else:
        lineas.append(f"Gana <b>${r.cashback:,.2f}</b> de Monedero (sobre ${r.base:,.2f}).")
    return "<br>".join(lineas)
