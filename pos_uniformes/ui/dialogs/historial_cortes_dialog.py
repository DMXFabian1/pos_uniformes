"""Historial de cortes (solo dueño): Libreta → 🧾 Cortes.

Filtro por mes; cada corte con periodo, quién lo hizo, en caja, reactivo
que quedó, lo que se retiró, pagos y si sobró/faltó (eso solo en pantalla,
nunca en papel). Al seleccionar uno se ve el ticket tal cual y se puede
reimprimir en el formato original (dueño o encargado) o en el otro.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.services.cortes.historial_cortes_service import (
    FORMATO_ENCARGADO,
    diferencia_corte,
    es_del_dueno,
    es_legacy,
    totales_cortes,
    venta_oficial,
    venta_real,
)

from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de
from pos_uniformes.services.nombres_empleadas_service import nombres_por_codigo
logger = logging.getLogger(__name__)

_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
# Mismo orden y mismas palabras que el ticket: reactivo · venta · pagos ·
# gastos · SACAR DE LA VENTA. Lo real y el ajuste van escondidos.
COLUMNAS = ("Fecha", "Hora", "Periodo", "Por", "Reactivo", "Venta", "Venta real", "Pagos", "Gastos", "Ajuste", "Nota")
# "En caja" es la cifra OFICIAL (la que se presenta y se audita). Lo REAL —
# lo que de verdad se vendió — y el ajuste van escondidos: Ctrl+Shift+R los asoma.
COLUMNAS_OCULTAS = (6, 9)
ATAJO_MODO_REAL = "Ctrl+Shift+R"


def _item(texto: str, centrado: bool = True, negrita: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem(texto)
    if centrado:
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    if negrita:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    return it


def _hora(corte) -> str:
    momento = corte.hasta or corte.created_at
    if momento is None:
        return ""
    if getattr(momento, "tzinfo", None):
        momento = momento.astimezone()
    return momento.strftime("%H:%M")


def texto_diferencia(corte) -> str:
    """Corte del dueño: 'ajuste ±$' (lo oficial contra lo real). Del encargado: sobró/faltó."""
    d = diferencia_corte(corte)
    if d is None:
        return "—"
    if d == 0:
        return "sin ajuste" if es_del_dueno(corte) else "cuadró ✅"
    if es_del_dueno(corte):
        return f"ajuste {'+' if d > 0 else '−'}${abs(d):,.2f}"
    return f"sobró ${d:,.2f}" if d > 0 else f"faltó ${-d:,.2f}"


def texto_real(corte) -> str:
    """La venta real (sin ajustes). '—' en los cortes viejos."""
    real = venta_real(corte)
    return "—" if real is None else f"${real:,.2f}"


def filas_tabla(cortes: list) -> list[tuple[str, ...]]:
    """Filas de texto para la tabla (puro, testeable)."""
    filas = []
    for c in cortes:
        filas.append((
            c.fecha.strftime("%d/%m/%Y"),
            _hora(c),
            str(c.periodo_label or ""),
            _nombre_de(c.creado_por),
            "—" if es_legacy(c) else f"${Decimal(c.reactivo_inicial or 0):,.2f}",
            f"${venta_oficial(c):,.2f}",
            texto_real(c),
            f"${Decimal(c.retiros_pagos or 0):,.2f}",
            f"${Decimal(c.otros_retiros or 0):,.2f}",
            texto_diferencia(c),
            str(c.nota or ""),
        ))
    return filas


def venta_congruente(corte, datos) -> Decimal:
    """La venta que cuadra con la cifra OFICIAL: si el dueño ajustó, la
    derivada (cifra − reactivo + pagos + gastos); si no, la vendida."""
    from pos_uniformes.ui.dialogs.corte_caja_dialog import _con_ajuste

    if not _con_ajuste(corte):
        return Decimal(datos.venta_efectivo or 0)
    pagos = Decimal(getattr(corte, "retiros_pagos", 0) or 0)
    gastos = Decimal(getattr(corte, "otros_retiros", 0) or 0)
    return (Decimal(corte.monto_final) - Decimal(corte.reactivo_inicial or 0) + pagos + gastos).quantize(Decimal("0.01"))


def texto_ticket_reimpresion(corte, datos, formato: str) -> str:
    """Ticket del corte reconstruido, marcado como reimpresión. Congruente
    con lo que se imprimió: nunca la venta real si hubo ajuste."""
    from pos_uniformes.ui.dialogs.corte_caja_dialog import texto_ticket_corte, texto_ticket_corte_encargado

    if formato == FORMATO_ENCARGADO:
        return texto_ticket_corte_encargado(
            corte, venta_congruente(corte, datos), datos.pagos, datos.por_empleada, retiros=datos.retiros, reimpresion=True,
            tarjeta=getattr(datos, "tarjeta", None), tarjeta_ops=getattr(datos, "tarjeta_ops", None),
            transferencia=getattr(datos, "transferencia", None), transferencia_ops=getattr(datos, "transferencia_ops", None),
        )
    return texto_ticket_corte(
        corte, datos.por_empleada, pagos=datos.pagos, venta_efectivo=datos.venta_efectivo, retiros=datos.retiros, reimpresion=True,
        tarjeta=getattr(datos, "tarjeta", None), tarjeta_ops=getattr(datos, "tarjeta_ops", None),
        transferencia=getattr(datos, "transferencia", None), transferencia_ops=getattr(datos, "transferencia_ops", None),
    )


class HistorialCortesDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, *, hoy: date | None = None, creado_por: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Cortes anteriores")
        self._hoy = hoy or date.today()
        self._creado_por = str(creado_por or "").strip().upper()
        self._cortes: list = []
        self._datos_cache: dict[tuple[int, bool], object] = {}
        self.resize(1260, 720)
        # Rediseño 2026-11-06 (Daniel: «estética e impresión»): el mes como en
        # la Libreta (◀ ▶), las cifras del mes en tarjetas, la tabla a la
        # izquierda y el corte elegido a la derecha con su ticket y sus
        # acciones en rejilla. Mismos widgets y nombres: las pruebas los usan.
        from pos_uniformes.ui.dialogs.corte_caja_dialog import _ESTILO_CORTE

        self.setObjectName("corteDialog")
        self.setStyleSheet(_ESTILO_CORTE + """
QDialog#corteDialog QLabel#cortesTitulo { font-size: 20px; font-weight: 800; }
QDialog#corteDialog QLabel#cortesSub { color: #8a8177; font-size: 13px; }
QComboBox#cortesMes { background: #ffffff; border: 1px solid #d9cdb8; border-radius: 10px; padding: 6px 12px;
                      font-size: 15px; font-weight: 700; color: #2c2a27; min-width: 190px; }
QPlainTextEdit#cortesTicket { background: #ffffff; border: 1px solid #e6dccb; border-radius: 10px; padding: 8px; color: #2c2a27; }
""")

        self.mes_combo = QComboBox()
        self.mes_combo.setObjectName("cortesMes")
        y, m = self._hoy.year, self._hoy.month
        for _ in range(12):
            self.mes_combo.addItem(f"{_MESES[m - 1].capitalize()} {y}", (y, m))
            m -= 1
            if m == 0:
                m, y = 12, y - 1
        self.mes_combo.currentIndexChanged.connect(lambda _i: self.recargar())
        self.mes_prev = QPushButton("◀")
        self.mes_prev.setObjectName("libretaFechaFlecha")
        self.mes_prev.setToolTip("Mes anterior")
        self.mes_prev.clicked.connect(lambda: self._mover_mes(1))
        self.mes_next = QPushButton("▶")
        self.mes_next.setObjectName("libretaFechaFlecha")
        self.mes_next.setToolTip("Mes siguiente")
        self.mes_next.clicked.connect(lambda: self._mover_mes(-1))
        self.refresh_button = QPushButton("↻  Actualizar")
        self.refresh_button.setObjectName("libretaAccion")
        self.refresh_button.clicked.connect(self.recargar)

        cabecera = QHBoxLayout()
        cabecera.setSpacing(10)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        titulo = QLabel("Cortes")
        titulo.setObjectName("cortesTitulo")
        sub = QLabel("Cada corte con su ticket. Elige uno para reimprimirlo o corregirlo.")
        sub.setObjectName("cortesSub")
        textos.addWidget(titulo)
        textos.addWidget(sub)
        cabecera.addLayout(textos, 1)
        cabecera.addWidget(self.mes_prev)
        cabecera.addWidget(self.mes_combo)
        cabecera.addWidget(self.mes_next)
        cabecera.addWidget(self.refresh_button)

        # Las cifras del mes, en tarjetas; el renglón de texto queda debajo
        # (dice lo mismo en una línea, y es lo que leen las pruebas).
        self.cifras = QHBoxLayout()
        self.cifras.setSpacing(10)
        self._cifras_widgets: list[QWidget] = []
        self.totales_label = QLabel("")
        self.totales_label.setWordWrap(True)
        self.totales_label.setObjectName("corteAviso")

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setObjectName("libretaTabla")
        self.tabla.setHorizontalHeaderLabels(list(COLUMNAS))
        # Las cifras y el periodo se leen completos; solo la Nota se estira
        # (con lo real asomado, el periodo se aplastaba a «…»).
        encabezado = self.tabla.horizontalHeader()
        encabezado.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        encabezado.setSectionResizeMode(len(COLUMNAS) - 1, QHeaderView.ResizeMode.Stretch)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.itemSelectionChanged.connect(self._mostrar_seleccionado)
        self._modo_real = False
        for col in COLUMNAS_OCULTAS:
            self.tabla.setColumnHidden(col, True)
        QShortcut(QKeySequence(ATAJO_MODO_REAL), self, activated=self.alternar_modo_real)

        self.previa = QPlainTextEdit()
        self.previa.setObjectName("cortesTicket")
        self.previa.setReadOnly(True)
        fuente = QFont("Courier New")
        fuente.setStyleHint(QFont.StyleHint.Monospace)
        fuente.setPointSize(11)
        self.previa.setFont(fuente)
        self.previa.setPlaceholderText("Elige un corte de la lista para ver su ticket.")
        self.previa.setMinimumWidth(360)

        # Por defecto el ticket simple (el de siempre); la casilla saca el completo.
        self.formato_check = QCheckBox("Ticket completo (con operaciones por empleada)")
        self.formato_check.toggled.connect(lambda _v: self._mostrar_seleccionado())
        self.reprint_button = QPushButton("🖨  Reimprimir corte")
        self.reprint_button.setObjectName("cortePrimario")
        self.reprint_button.setEnabled(False)
        self.reprint_button.clicked.connect(self.reimprimir)

        # Borrar: solo Daniel (VEND-1). Un corte doble o equivocado se quita
        # y el periodo se recompone (ver historial_cortes_service.borrar_corte).
        # Ajustar: cambiar la venta que se reporta de un corte ya hecho.
        self.ajustar_button = QPushButton("✏️ Ajustar la venta")
        self.ajustar_button.setObjectName("libretaAccion")
        self.ajustar_button.setEnabled(False)
        self.ajustar_button.clicked.connect(self.ajustar)

        # Quitar el ajuste: la cifra oficial vuelve a ser la real (pruebas).
        self.sin_ajuste_button = QPushButton("↩ Quitar el ajuste")
        self.sin_ajuste_button.setObjectName("libretaAccion")
        self.sin_ajuste_button.setEnabled(False)
        self.sin_ajuste_button.clicked.connect(self.quitar_ajuste)
        self._pintar_botones_de_ajuste()

        self.delete_button = QPushButton("🗑 Borrar corte")
        self.delete_button.setObjectName("libretaAccionBorrar")
        self.delete_button.setEnabled(False)
        self.delete_button.setVisible(self._creado_por == "VEND-1")
        self.delete_button.clicked.connect(self.borrar)

        card = QFrame()
        card.setObjectName("corteCard")
        derecha = QVBoxLayout(card)
        derecha.setContentsMargins(16, 12, 16, 14)
        derecha.setSpacing(8)
        t = QLabel("CORTE ELEGIDO")
        t.setObjectName("corteCardTitulo")
        derecha.addWidget(t)
        derecha.addWidget(self.previa, 1)
        derecha.addWidget(self.formato_check)
        derecha.addWidget(self.reprint_button)
        acciones = QGridLayout()
        acciones.setHorizontalSpacing(8)
        acciones.addWidget(self.ajustar_button, 0, 0)
        acciones.addWidget(self.sin_ajuste_button, 0, 1)
        derecha.addLayout(acciones)
        derecha.addWidget(self.delete_button, 0, Qt.AlignmentFlag.AlignLeft)

        centro = QHBoxLayout()
        centro.setSpacing(12)
        centro.addWidget(self.tabla, 3)
        centro.addWidget(card, 2)

        cerrar = QPushButton("Cerrar")
        cerrar.setObjectName("corteCancelar")
        cerrar.clicked.connect(self.accept)
        pie = QHBoxLayout()
        pie.addStretch()
        pie.addWidget(cerrar)

        ly = QVBoxLayout()
        ly.setContentsMargins(20, 16, 20, 16)
        ly.setSpacing(10)
        ly.addLayout(cabecera)
        ly.addLayout(self.cifras)
        ly.addWidget(self.totales_label)
        ly.addLayout(centro, 1)
        ly.addLayout(pie)
        self.setLayout(ly)
        self.recargar()

    def _mover_mes(self, paso: int) -> None:
        """El combo va del mes actual hacia atrás: +1 es el mes anterior."""
        i = self.mes_combo.currentIndex() + paso
        if 0 <= i < self.mes_combo.count():
            self.mes_combo.setCurrentIndex(i)

    def _pintar_cifras(self, t=None) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import _cifra

        for w in self._cifras_widgets:
            self.cifras.removeWidget(w)
            w.deleteLater()
        self._cifras_widgets = []
        if t is None:
            return
        efectivo = t.venta_real if self._modo_real else t.venta      # lo real solo con Ctrl+Shift+R
        for titulo, valor, pie, acento in (
            ("Cortes del mes", str(t.cortes), "", False),
            (
                "Vendido",
                f"${(efectivo + t.tarjeta + t.transferencia):,.2f}",
                f"efectivo ${efectivo:,.2f} + tarjeta ${t.tarjeta:,.2f}"
                + (f" + transferencia ${t.transferencia:,.2f}" if t.transferencia else ""),
                True,
            ),
            ("Pagos a empleadas", f"${t.pagos:,.2f}", "", False),
            ("Gastos", f"${t.otros_retiros:,.2f}", "", False),
        ):
            w = _cifra(titulo, valor, pie, acento=acento)
            self.cifras.addWidget(w, 1)
            self._cifras_widgets.append(w)

    # ----------------------------------------------------------------- datos
    def _rango(self) -> tuple[date, date]:
        from pos_uniformes.services.nomina.nomina_service import rango_mes

        y, m = self.mes_combo.currentData()
        return rango_mes(y, m)

    def recargar(self) -> None:
        from pos_uniformes.services.cortes.historial_cortes_service import listar_cortes_mes

        desde, hasta = self._rango()
        self._datos_cache.clear()
        try:
            from pos_uniformes.database.connection import get_session

            with get_session() as session:
                nombres_por_codigo(session)
                cortes = listar_cortes_mes(session, desde, hasta)
                from pos_uniformes.services.cortes.historial_cortes_service import fuera_del_cajon_del_mes

                self._tarjeta_mes, self._transferencia_mes = fuera_del_cajon_del_mes(session, desde, hasta)
                for c in cortes:
                    session.expunge(c)
        except Exception:  # noqa: BLE001
            logger.exception("Historial de cortes: fallo la consulta")
            cortes = []
            self.totales_label.setText("Sin conexión con la PC principal.")
        self.pintar(cortes)

    def pintar(self, cortes: list) -> None:
        self._cortes = list(cortes)
        self.previa.clear()
        self.reprint_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.sin_ajuste_button.setEnabled(False)
        self.ajustar_button.setEnabled(False)
        filas = filas_tabla(self._cortes)
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            for j, texto in enumerate(fila):
                self.tabla.setItem(i, j, _item(texto, centrado=j not in (2, 10), negrita=(j == 5)))
        self._pintar_cifras(None)
        if self._cortes:
            t = totales_cortes(
                self._cortes,
                tarjeta=getattr(self, "_tarjeta_mes", 0),
                transferencia=getattr(self, "_transferencia_mes", 0),
            )
            self._pintar_cifras(t)
            if self._modo_real:
                # Ctrl+Shift+R: «Vendido» = lo que de verdad se vendió (efectivo
                # real + tarjeta) y lo entregado con su ajuste, aparte (2026-10-01).
                texto = (
                    f"{t.cortes} corte(s) en el mes · Vendido: ${t.vendido:,.2f}"
                    f"  (efectivo ${t.venta_real:,.2f} + tarjeta ${t.tarjeta:,.2f}"
                    + (f" + transferencia ${t.transferencia:,.2f}" if t.transferencia else "")
                    + ")"
                )
                if t.ajustes:
                    texto += f" · Entregado: ${t.venta:,.2f} (ajustado ${t.ajustes:,.2f})"
            else:
                # A la vista, solo la cifra oficial: el ajuste no se asoma ni en
                # el renglón ni en las tarjetas (Daniel, 2026-11-07).
                texto = (
                    f"{t.cortes} corte(s) en el mes · Vendido: ${(t.venta + t.tarjeta):,.2f}"
                    f"  (efectivo ${t.venta:,.2f} + tarjeta ${t.tarjeta:,.2f})"
                )
            texto += f" · Pagos a empleadas: ${t.pagos:,.2f} · Gastos: ${t.otros_retiros:,.2f}"
            self.totales_label.setText(texto)
        elif not self.totales_label.text().startswith("Sin conexión"):
            self.totales_label.setText("No hay cortes en este mes.")

    def alternar_modo_real(self) -> None:
        """Ctrl+Shift+R: asoma lo real (lo vendido sin ajustes), el ajuste y
        los botones de ajustar. Sin la combinación, nada de eso se ve."""
        self._modo_real = not self._modo_real
        for col in COLUMNAS_OCULTAS:
            self.tabla.setColumnHidden(col, not self._modo_real)
        self.setWindowTitle("Cortes anteriores" + ("  ·  con lo real" if self._modo_real else ""))
        self._pintar_botones_de_ajuste()
        fila = self.tabla.currentRow()
        self.pintar(self._cortes)
        if 0 <= fila < self.tabla.rowCount():
            self.tabla.selectRow(fila)

    def _pintar_botones_de_ajuste(self) -> None:
        es_dueno = self._creado_por == "VEND-1"
        self.ajustar_button.setVisible(es_dueno and self._modo_real)
        self.sin_ajuste_button.setVisible(es_dueno and self._modo_real)

    def corte_seleccionado(self):
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._cortes):
            return None
        return self._cortes[fila]

    def _datos(self, corte):
        # El ticket del encargado se queda en la tienda: sin los movimientos
        # privados. La cache va por formato porque el papel cambia.
        para_encargado = self._formato() == FORMATO_ENCARGADO
        clave = (corte.id, para_encargado)
        if clave in self._datos_cache:
            return self._datos_cache[clave]
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.cortes.historial_cortes_service import datos_para_reimprimir

        with get_session() as session:
            datos = datos_para_reimprimir(session, corte, para_encargado=para_encargado)
            for p in datos.pagos:
                session.expunge(p)
            for r in datos.retiros:
                session.expunge(r)
        self._datos_cache[clave] = datos
        return datos

    def _formato(self) -> str:
        return "dueno" if self.formato_check.isChecked() else FORMATO_ENCARGADO

    def _mostrar_seleccionado(self) -> None:
        corte = self.corte_seleccionado()
        if corte is None:
            self.previa.clear()
            self.reprint_button.setEnabled(False)
            self.delete_button.setEnabled(False)
            self.sin_ajuste_button.setEnabled(False)
            self.ajustar_button.setEnabled(False)
            return
        self.delete_button.setEnabled(True)
        dif = diferencia_corte(corte)
        self.sin_ajuste_button.setEnabled(bool(dif) and es_del_dueno(corte))
        self.ajustar_button.setEnabled(es_del_dueno(corte) and not es_legacy(corte))
        if self.sender() is self.tabla:
            # Al cambiar de corte se vuelve al formato de siempre: el simple.
            self.formato_check.blockSignals(True)
            self.formato_check.setChecked(False)
            self.formato_check.blockSignals(False)
        try:
            texto = texto_ticket_reimpresion(corte, self._datos(corte), self._formato())
        except Exception:  # noqa: BLE001
            logger.exception("Historial de cortes: no se pudo armar el ticket")
            self.previa.setPlainText("No se pudo leer el detalle del corte. Revisa la conexión.")
            self.reprint_button.setEnabled(False)
            return
        self.previa.setPlainText(texto)
        self.reprint_button.setEnabled(True)

    def ajustar(self) -> None:
        """Cambia la venta que se reporta de un corte ya hecho."""
        from PyQt6.QtWidgets import QDialogButtonBox, QDoubleSpinBox, QFormLayout, QMessageBox

        corte = self.corte_seleccionado()
        if corte is None or self._creado_por != "VEND-1" or es_legacy(corte):
            return
        real = venta_real(corte) or venta_oficial(corte)
        dlg = QDialog(self)
        dlg.setWindowTitle("Ajustar la venta")
        ly = QVBoxLayout(dlg)
        ly.setContentsMargins(20, 18, 20, 16)
        cab = QLabel(
            f"Corte del {corte.fecha:%d/%m/%Y} a las {_hora(corte)}\n"
            f"Venta real: ${real:,.2f}   ·   reactivo ${Decimal(corte.reactivo_inicial or 0):,.2f}"
        )
        cab.setWordWrap(True)
        ly.addWidget(cab)
        form = QFormLayout()
        spin = QDoubleSpinBox()
        spin.setRange(0.0, 9_999_999.0)
        spin.setDecimals(2)
        spin.setPrefix("$ ")
        spin.setValue(float(venta_oficial(corte)))
        spin.setStyleSheet("font-size: 20px; font-weight: 800; padding: 6px;")
        form.addRow("¿Cuánto se reporta?", spin)
        ly.addLayout(form)
        detalle = QLabel("")
        detalle.setStyleSheet("font-weight: 700; color: #73341c;")
        ly.addWidget(detalle)

        # El porqué del ajuste. Sin esto, el dinero que sale por aquí queda sin
        # explicación: en septiembre fueron $16,349 sin una sola palabra
        # (Daniel, 2026-10-01).
        nota_label = QLabel("¿Por qué?")
        ly.addWidget(nota_label)
        nota_input = QLineEdit()
        nota_input.setPlaceholderText("Ej. depósito al banco, pago a proveedor, me lo llevé…")
        ly.addWidget(nota_input)
        motivos = QHBoxLayout()
        for texto in ("Depósito al banco", "Proveedor", "Me lo llevé", "Gasto personal"):
            chip = QPushButton(texto)
            chip.setAutoDefault(False)
            chip.clicked.connect(lambda _c=False, t=texto: nota_input.setText(t))
            motivos.addWidget(chip)
        ly.addLayout(motivos)

        def _refrescar() -> None:
            v = Decimal(str(spin.value())).quantize(Decimal("0.01"))
            fuera = (real - v).quantize(Decimal("0.01"))
            entrega = (v - Decimal(corte.retiros_pagos or 0) - Decimal(corte.otros_retiros or 0)).quantize(Decimal("0.01"))
            detalle.setText(
                f"Se entrega ${entrega:,.2f}." + (f"   Sin reportar: ${fuera:,.2f}." if fuera else "   Sin ajuste.")
            )
            # Sin ajuste no hay nada que explicar.
            for w in (nota_label, nota_input):
                w.setVisible(bool(fuera))
            for i in range(motivos.count()):
                w = motivos.itemAt(i).widget()
                if w is not None:
                    w.setVisible(bool(fuera))

        spin.valueChanged.connect(lambda _v: _refrescar())
        _refrescar()
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        ly.addWidget(botones)
        while True:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            fuera = (real - Decimal(str(spin.value())).quantize(Decimal("0.01"))).quantize(Decimal("0.01"))
            if fuera and not nota_input.text().strip():
                QMessageBox.information(
                    self, "Falta el porqué",
                    "Escribe por qué se ajusta: sin eso, ese dinero queda sin explicación.",
                )
                continue
            break
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.cortes.historial_cortes_service import ajustar_corte

            with get_session() as session:
                r = ajustar_corte(
                    session, corte.id, venta=Decimal(str(spin.value())),
                    creado_por=self._creado_por, nota=nota_input.text(),
                )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Historial de cortes: no se pudo ajustar")
            QMessageBox.warning(self, "No se pudo", str(exc) or "Inténtalo otra vez.")
            return
        self.recargar()
        fuera = r.get("sin_reportar") or Decimal("0")
        self.totales_label.setText(
            f"Corte ajustado: se reporta ${r['venta']:,.2f}"
            + (f" · fuera ${fuera:,.2f}" if fuera else " · sin ajuste")
            + (f" · {r['nota']}" if r.get("nota") else "")
        )

    def quitar_ajuste(self) -> None:
        from PyQt6.QtWidgets import QMessageBox

        corte = self.corte_seleccionado()
        if corte is None or self._creado_por != "VEND-1":
            return
        real = Decimal(corte.monto_esperado or 0)
        texto = (
            f"El corte del {corte.fecha:%d/%m/%Y} a las {_hora(corte)} dice ${Decimal(corte.monto_final):,.2f} "
            f"y lo real fue ${real:,.2f}.\n\n¿Dejar la cifra en ${real:,.2f}? Así las dos quedan iguales."
        )
        if QMessageBox.question(self, "Quitar el ajuste", texto) != QMessageBox.StandardButton.Yes:
            return
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.cortes.historial_cortes_service import quitar_ajuste

            with get_session() as session:
                r = quitar_ajuste(session, corte.id, creado_por=self._creado_por)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Historial de cortes: no se pudo quitar el ajuste")
            QMessageBox.warning(self, "No se pudo", str(exc) or "Inténtalo otra vez.")
            return
        self.recargar()
        self.totales_label.setText(
            f"Ajuste quitado: el corte queda en ${r['monto_final']:,.2f}." if r.get("cambio")
            else "Ese corte no tenía ajuste."
        )

    def borrar(self) -> None:
        from PyQt6.QtWidgets import QMessageBox

        corte = self.corte_seleccionado()
        if corte is None or self._creado_por != "VEND-1":
            return
        texto = (
            f"¿Borrar el corte del {corte.fecha:%d/%m/%Y} a las {_hora(corte)} "
            f"({_nombre_de(corte.creado_por)}, en caja ${Decimal(corte.monto_final):,.2f})?\n\n"
            "Lo vendido en ese tramo pasa al siguiente corte (o al que está abierto). "
            "Si era el último, el reactivo regresa al que tenía antes. No se puede deshacer."
        )
        if QMessageBox.question(self, "Borrar corte", texto) != QMessageBox.StandardButton.Yes:
            return
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.cortes.historial_cortes_service import borrar_corte

            with get_session() as session:
                resumen = borrar_corte(session, corte.id, creado_por=self._creado_por)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Historial de cortes: no se pudo borrar")
            QMessageBox.warning(self, "No se borró", str(exc) or "Inténtalo otra vez.")
            return
        aviso = "Corte borrado."
        if resumen.get("reactivo_restaurado") is not None:
            aviso += f" Reactivo de vuelta en ${resumen['reactivo_restaurado']:,.2f}."
        self.totales_label.setText(aviso)
        self.recargar()

    def reimprimir(self) -> None:
        corte = self.corte_seleccionado()
        texto = self.previa.toPlainText()
        if corte is None or not texto.strip():
            return
        try:
            from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

            from pos_uniformes.database.models import TipoTrabajo

            route_tickets(self, "Corte de caja (reimpresión)", [texto], tipo=TipoTrabajo.CORTE)
        except Exception:  # noqa: BLE001
            logger.exception("Historial de cortes: falló la reimpresión")
