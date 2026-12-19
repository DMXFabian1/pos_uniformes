"""La Libreta del kiosko: ventas del día, equipo, pagos, préstamos, descansos.

Los métodos de la Libreta salieron tal cual de `ui/kiosko/quote_satellite_window.py`
el 2026-11-30 (fase 4 del plan de arquitectura). `QuoteSatelliteWindow`
hereda de `LibretaDelKioskoMixin`, así que se llaman igual que antes
(`self._refresh_libreta_view()`, etc.) y usan el mismo estado (`self._libreta_*`).

Para las pruebas: lo que aquí se usa de `get_session` y `QMessageBox` se parcha
en ESTE módulo (`pos_uniformes.ui.kiosko.quote_satellite_libreta`), no en la ventana.
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal, InvalidOperation

from PyQt6.QtCore import QDate, QTimer, Qt, pyqtSignal

from PyQt6.QtWidgets import (
    QButtonGroup,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

# Mismo nombre de logger que la ventana, para que el log no cambie.
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


#: Qué le pasa al dinero con cada forma, en una línea (ventana de cambiar pago).
_NOTA_FORMA = {
    "efectivo": "Entra al cajón · sin comisión",
    "tarjeta": "Terminal cobra 4.5%",
    "transferencia": "No entra al cajón · sin comisión",
}
_EMOJI_FORMA = {"efectivo": "💵", "tarjeta": "💳", "transferencia": "📲"}

_HOJA_CAMBIAR_PAGO = """
QDialog#cambiarPago { background: #f6f0e6; }
QLabel#cpTitulo { font-size: 20px; font-weight: 700; color: #2c2a27; }
QLabel#cpFicha { font-size: 14px; color: #7a6f63; }
QLabel#cpAyuda { font-size: 13px; color: #7a6f63; }
QPushButton[class="cpOpcion"] {
    background: #fffaf3; border: 2px solid #e2d6c6; border-radius: 14px;
}
QPushButton[class="cpOpcion"]:hover { border-color: #6b1f3a; background: #fbf1f4; }
QPushButton[class="cpOpcion"]:pressed { background: #f1e3e8; }
QPushButton[class="cpOpcion"]:disabled { background: #efe6d8; border: 2px dashed #cbbba6; }
QLabel[class="cpEmoji"] { font-size: 30px; background: transparent; }
QLabel[class="cpNombre"] { font-size: 18px; font-weight: 700; color: #6b1f3a; background: transparent; }
QLabel[class="cpNeto"] { font-size: 15px; font-weight: 600; color: #2c2a27; background: transparent; }
QLabel[class="cpNota"] { font-size: 12px; color: #7a6f63; background: transparent; }
QLabel[class="cpActual"] { font-size: 12px; font-weight: 700; color: #ffffff;
    background: #7a6f63; border-radius: 8px; padding: 2px 8px; }
QPushButton#cpCancelar {
    background: transparent; border: 1px solid #cbbba6; border-radius: 10px;
    color: #6b1f3a; font-size: 14px; font-weight: 600; padding: 8px 22px;
}
QPushButton#cpCancelar:hover { background: #efe6d8; }
"""


def _ficha_del_registro(row) -> str:
    """«Stayce Chavarria · venta · cobrado $158.00» (lo que haya)."""
    if row is None:
        return ""
    partes = []
    cliente = str(getattr(row, "cliente", "") or "").strip()
    if cliente:
        partes.append(cliente)
    tipo = str(getattr(row, "tipo", "") or "").strip()
    if tipo:
        partes.append(tipo.capitalize())
    try:
        total = Decimal(str(getattr(row, "monto_total", 0) or 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        total = None
    if total is not None and total > 0:
        partes.append(f"cobrado ${total:,.2f}")
    return " · ".join(partes)


def _neto_si_fuera(row, forma: str) -> Decimal | None:
    """Lo que quedaría de neto con esa forma, o None si no se puede saber."""
    if row is None:
        return None
    from pos_uniformes.services.libreta.libreta_service import FORMA_TARJETA, neto_de_cobro

    try:
        total = Decimal(str(getattr(row, "monto_total", 0) or 0))
        if total <= 0:
            return None
        return neto_de_cobro(total, getattr(row, "monto_monedero", 0) or 0, forma == FORMA_TARJETA)
    except Exception:  # noqa: BLE001 — la ventana se abre aunque no sepa el neto
        logger.debug("Error ignorado en _neto_si_fuera", exc_info=True)
        return None


class VentanaCambiarPago(QDialog):
    """Ventana para corregir la forma de pago de un registro de la Libreta.

    2026-12-19, Dany con la captura del QMessageBox («¿podemos mejorar esta
    vista?»). El aviso viejo ponía Transferencia | Cancelar | Tarjeta en un
    mismo renglón, con Cancelar en medio y Tarjeta pintada como si fuera la
    respuesta recomendada; no decía de quién era el registro ni cuánto
    quedaría de neto. Ahora:

    - Arriba, de quién es y cuánto se cobró.
    - Las tres formas como botones grandes (táctil), en el mismo orden
      siempre; la actual se ve marcada «Así está» y no se puede tocar.
    - Cada opción dice el neto que quedaría y qué pasa con el dinero.
    - Cancelar aparte, abajo; Esc también cancela.

    Tocar una opción la elige de una vez: es la misma única pregunta de
    antes, solo que más clara. Las reglas de dinero no cambian."""

    def __init__(self, parent, actual: str, row=None) -> None:
        super().__init__(parent)
        from pos_uniformes.services.libreta.libreta_service import FORMAS_DE_PAGO, NOMBRE_FORMA

        self.elegida: str | None = None
        self.botones: dict[str, QPushButton] = {}
        self.setObjectName("cambiarPago")
        self.setWindowTitle("Cambiar forma de pago")
        self.setModal(True)
        self.setStyleSheet(_HOJA_CAMBIAR_PAGO)

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(28, 24, 28, 20)
        raiz.setSpacing(10)

        titulo = QLabel(f"Este registro está como {NOMBRE_FORMA[actual].upper()}")
        titulo.setObjectName("cpTitulo")
        raiz.addWidget(titulo)
        ficha = _ficha_del_registro(row)
        if ficha:
            etiqueta = QLabel(ficha)
            etiqueta.setObjectName("cpFicha")
            etiqueta.setWordWrap(True)
            raiz.addWidget(etiqueta)
        raiz.addSpacing(8)

        fila = QHBoxLayout()
        fila.setSpacing(14)
        for forma in FORMAS_DE_PAGO:
            fila.addWidget(self._opcion(forma, NOMBRE_FORMA[forma], forma == actual, row))
        raiz.addLayout(fila)

        ayuda = QLabel(
            "Toca la forma correcta. El neto se recalcula solo y, si hay clienta, "
            "también su Monedero."
        )
        ayuda.setObjectName("cpAyuda")
        ayuda.setWordWrap(True)
        raiz.addSpacing(4)
        raiz.addWidget(ayuda)

        abajo = QHBoxLayout()
        abajo.addStretch(1)
        self.boton_cancelar = QPushButton("Cancelar")
        self.boton_cancelar.setObjectName("cpCancelar")
        self.boton_cancelar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.boton_cancelar.setAutoDefault(False)
        self.boton_cancelar.clicked.connect(self.reject)
        abajo.addWidget(self.boton_cancelar)
        raiz.addLayout(abajo)

    def _opcion(self, forma: str, nombre: str, es_actual: bool, row) -> QPushButton:
        boton = QPushButton()
        boton.setProperty("class", "cpOpcion")
        boton.setMinimumSize(200, 150)
        boton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        boton.setCursor(Qt.CursorShape.PointingHandCursor)
        boton.setAutoDefault(False)
        boton.setAccessibleName(nombre)
        caja = QVBoxLayout(boton)
        caja.setContentsMargins(12, 12, 12, 12)
        caja.setSpacing(4)

        def _etiqueta(texto: str, clase: str) -> QLabel:
            lab = QLabel(texto)
            lab.setProperty("class", clase)
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setWordWrap(True)
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            caja.addWidget(lab, 0, Qt.AlignmentFlag.AlignHCenter)
            return lab

        _etiqueta(_EMOJI_FORMA.get(forma, ""), "cpEmoji")
        _etiqueta(nombre, "cpNombre")
        if es_actual:
            _etiqueta("Así está", "cpActual")
            boton.setEnabled(False)
        else:
            neto = _neto_si_fuera(row, forma)
            if neto is not None:
                _etiqueta(f"Neto ${neto:,.2f}", "cpNeto")
            boton.clicked.connect(lambda _=False, f=forma: self._elegir(f))
        _etiqueta(_NOTA_FORMA.get(forma, ""), "cpNota")
        self.botones[forma] = boton
        return boton

    def _elegir(self, forma: str) -> None:
        self.elegida = forma
        self.accept()


def preguntar_forma_de_pago_nueva(parent, actual: str, row=None) -> str | None:
    """Abre `VentanaCambiarPago` (2026-12-19; antes era un QMessageBox).
    Devuelve «efectivo», «tarjeta» o «transferencia», o None si se cancela.
    `row` (el registro de la Libreta) es opcional: con él la ventana dice de
    quién es, cuánto se cobró y el neto de cada opción."""
    ventana = VentanaCambiarPago(parent, actual, row)
    ventana.exec()
    return ventana.elegida


def _vacaciones_en_obra() -> bool:
    """Vacaciones no se estrena todavía (Daniel, 2026-10-13); ver
    `vacaciones_service.EN_CONSTRUCCION`."""
    try:
        from pos_uniformes.services.nomina import vacaciones_service as vs

        return bool(vs.EN_CONSTRUCCION)
    except Exception:  # noqa: BLE001 — sin el módulo, no se ofrece
        logger.debug("Error ignorado en _vacaciones_en_obra", exc_info=True)
        return True


def _ajustar_alto_lista(lista) -> None:
    """Alto exacto al contenido de una QListWidget, contando renglones envueltos."""
    lista.doItemsLayout()
    alto = 2 * lista.frameWidth() + 12
    for i in range(lista.count()):
        alto += max(lista.visualItemRect(lista.item(i)).height(), lista.sizeHintForRow(i))
    lista.setFixedHeight(max(alto, 120))


class _TarjetaEmpleada(QFrame):
    """Tarjeta de una empleada en la columna Equipo de la Libreta: se toca entera."""

    clicked = pyqtSignal()

    def mousePressEvent(self, ev) -> None:  # noqa: N802 (API de Qt)
        self.clicked.emit()
        super().mousePressEvent(ev)


class LibretaDelKioskoMixin:
    """Métodos de la Libreta de `QuoteSatelliteWindow` (ver arriba)."""

    def _build_libreta_page(self) -> QWidget:
        """Página "Libreta" — registro digital de ventas por empleada.

        Gate por gafete: cada empleada ve SUS operaciones (piezas, sin
        montos); el gafete del dueño abre la vista completa con montos.
        Reemplaza a Tarifarios en el sidebar (esa página sigue viva, oculta).
        """
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # Sin banner de título: el sidebar ya dice "Libreta" y la franja
        # solo quitaba espacio vertical (pedido de Daniel 2026-09-04).

        # ── Gate: escanear gafete ────────────────────────────────────────
        # La MISMA pantalla que Venta rápida y Conteos, no una copia: antes
        # estaba calcada a mano y cada adorno había que ponerlo tres veces.
        from pos_uniformes.ui.helpers.pantalla_de_gafete import construir_gate
        from pos_uniformes.ui.views.quick_sale_view import _GATE_STYLE

        gate = construir_gate(
            emoji="📒",
            titulo="Libreta",
            ayuda="Escanea tu gafete para abrir tu libreta",
            hoja=_GATE_STYLE,
            al_escanear=self._on_libreta_gate_scan,
        )
        self.libreta_gate = gate.raiz
        self.libreta_gate_input = gate.entrada
        self.libreta_gate_error = gate.error
        layout.addWidget(self.libreta_gate)

        # ── Vista (empleada o dueño) ─────────────────────────────────────
        self.libreta_view = QWidget()
        view_ly = QVBoxLayout()
        view_ly.setContentsMargins(0, 0, 0, 0)
        view_ly.setSpacing(8)

        header = QHBoxLayout()
        self._libreta_header_ly = header
        titulo_col = QVBoxLayout()
        titulo_col.setSpacing(0)
        self.libreta_titular_label = QLabel("")
        self.libreta_titular_label.setObjectName("libretaSaludo")
        titulo_col.addWidget(self.libreta_titular_label)
        # Subtítulo bajo el saludo: "Llevas N piezas..." (empleada) o
        # "N operaciones hoy" (dueño). Antes flotaba solo a media página.
        self.libreta_resumen_label = QLabel("")
        self.libreta_resumen_label.setObjectName("libretaSubtitulo")
        titulo_col.addWidget(self.libreta_resumen_label)
        header.addLayout(titulo_col)
        header.addStretch()
        self.libreta_hoy_button = QPushButton("Hoy")
        self.libreta_semana_button = QPushButton("Semana")
        self.libreta_sem_pasada_button = QPushButton("Sem. pasada")
        # "Mi ciclo"/"Su ciclo": desde el último pago — el respaldo del
        # banner de comisiones (la semana calendario ya no coincide con el
        # ciclo de nadie, cada quien cobra en su día).
        self.libreta_ciclo_button = QPushButton("Mi ciclo")
        self._libreta_periodo_buttons = {
            "hoy": self.libreta_hoy_button,
            "semana": self.libreta_semana_button,
            "semana_pasada": self.libreta_sem_pasada_button,
            "ciclo": self.libreta_ciclo_button,
        }
        for periodo_key, button in self._libreta_periodo_buttons.items():
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked=False, k=periodo_key: self._set_libreta_periodo(k)
            )
            header.addWidget(button)
        # Menos métricas (pedido de Daniel 2026-09-04): quedan Hoy y Ciclo.
        # Semana/Sem. pasada eran de cuando el pago iba por semana calendario;
        # el ciclo las sustituye. Código vivo: setVisible(True) las revive.
        self.libreta_semana_button.setVisible(False)
        self.libreta_sem_pasada_button.setVisible(False)
        self.libreta_hoy_button.setChecked(True)
        self.libreta_refresh_button = QPushButton("Actualizar")
        self.libreta_refresh_button.setAutoDefault(False)
        self.libreta_refresh_button.clicked.connect(self._refresh_libreta_view)
        header.addWidget(self.libreta_refresh_button)
        self.libreta_calendario_button = QPushButton("📅 Calendario")
        self.libreta_calendario_button.setAutoDefault(False)
        self.libreta_calendario_button.clicked.connect(self._abrir_calendario_libreta)
        header.addWidget(self.libreta_calendario_button)
        self.libreta_salir_button = QPushButton("Salir")
        self.libreta_salir_button.setAutoDefault(False)
        self.libreta_salir_button.clicked.connect(self._libreta_logout)
        header.addWidget(self.libreta_salir_button)
        view_ly.addLayout(header)

        # Tarjetas de métricas: números grandes y amigables, sin tecnicismos.
        # La primera (destacada) cambia según quién mira: comisiones para la
        # empleada, EN CAJA para el dueño.
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self._libreta_cards: list[tuple[QFrame, QLabel, QLabel, QLabel]] = []
        for index in range(4):
            card = QFrame()
            card.setObjectName("libretaCardDestacada" if index == 0 else "libretaCard")
            card_ly = QVBoxLayout()
            card_ly.setContentsMargins(16, 12, 16, 12)
            card_ly.setSpacing(2)
            titulo_card = QLabel("")
            titulo_card.setObjectName(
                "libretaCardTituloClaro" if index == 0 else "libretaCardTitulo"
            )
            valor_card = QLabel("—")
            valor_card.setObjectName(
                "libretaCardValorClaro" if index == 0 else "libretaCardValor"
            )
            sub_card = QLabel("")
            sub_card.setObjectName(
                "libretaCardSubClaro" if index == 0 else "libretaCardSub"
            )
            sub_card.setWordWrap(True)  # sin esto la tarjeta exigía todo el ancho
            sub_card.setVisible(False)
            card.setMinimumWidth(0)
            card_ly.addWidget(titulo_card)
            card_ly.addWidget(valor_card)
            card_ly.addWidget(sub_card)
            card.setLayout(card_ly)
            cards_row.addWidget(card, 1)
            self._libreta_cards.append((card, titulo_card, valor_card, sub_card))
        view_ly.addLayout(cards_row)

        # Banner del ciclo de pago (empleada): comisiones acumuladas desde su
        # último pago + cuándo le toca el siguiente. Se llena al refrescar.
        # Rediseño 2026-09-09: tarjeta compacta con tres datos (comisiones
        # del ciclo · próximo pago · siguiente descanso) en vez de una franja
        # naranja que se estiraba con el espacio sobrante.
        self.libreta_ciclo_banner = QFrame()
        self.libreta_ciclo_banner.setObjectName("libretaCicloCard")
        self.libreta_ciclo_banner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        ciclo_ly = QHBoxLayout()
        ciclo_ly.setContentsMargins(18, 12, 18, 12)
        ciclo_ly.setSpacing(18)
        self._libreta_ciclo_tiles: list[tuple[QWidget, QLabel, QLabel]] = []
        for i in range(3):
            tile = QWidget()
            tile_ly = QVBoxLayout(tile)
            tile_ly.setContentsMargins(0, 0, 0, 0)
            tile_ly.setSpacing(0)
            valor = QLabel("")
            valor.setObjectName("cicloValor")
            caption = QLabel("")
            caption.setObjectName("cicloCaption")
            caption.setWordWrap(True)
            tile_ly.addWidget(valor)
            tile_ly.addWidget(caption)
            if i:
                sep = QFrame()
                sep.setObjectName("cicloSep")
                sep.setFixedWidth(1)
                ciclo_ly.addWidget(sep)
            ciclo_ly.addWidget(tile, 1)
            self._libreta_ciclo_tiles.append((tile, valor, caption))
        self.libreta_ciclo_banner.setLayout(ciclo_ly)
        self.libreta_ciclo_banner.setVisible(False)
        view_ly.addWidget(self.libreta_ciclo_banner)

        # Pedir un préstamo: va debajo de «Mi ciclo» porque es ahí donde ella
        # ve su pago, y de ahí se le va a descontar (Daniel, 2026-10-01).
        self.libreta_prestamo_button = QPushButton("💵  Pedir un préstamo")
        self.libreta_prestamo_button.setAutoDefault(False)
        self.libreta_prestamo_button.setVisible(False)
        self.libreta_prestamo_button.clicked.connect(self._libreta_pedir_prestamo)
        view_ly.addWidget(self.libreta_prestamo_button)
        self.libreta_prestamo_aviso = QLabel("")
        self.libreta_prestamo_aviso.setWordWrap(True)
        self.libreta_prestamo_aviso.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.libreta_prestamo_aviso.setVisible(False)
        view_ly.addWidget(self.libreta_prestamo_aviso)

        # Pedir un día de descanso: mismo lugar y mismo gesto que el préstamo,
        # porque es la misma clase de cosa — se pide y Daniel contesta desde el
        # celular (Daniel, 2026-10-05).
        self.libreta_descanso_button = QPushButton("🛌  Pedir un día de descanso")
        self.libreta_descanso_button.setAutoDefault(False)
        self.libreta_descanso_button.setVisible(False)
        self.libreta_descanso_button.clicked.connect(self._libreta_pedir_descanso)
        view_ly.addWidget(self.libreta_descanso_button)
        self.libreta_descanso_aviso = QLabel("")
        self.libreta_descanso_aviso.setWordWrap(True)
        self.libreta_descanso_aviso.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.libreta_descanso_aviso.setVisible(False)
        view_ly.addWidget(self.libreta_descanso_aviso)
        # La respuesta de Daniel (o que se venció) se le dice a ELLA aquí, y
        # se queda hasta que la lee: antes el botón solo reaparecía, sin decir
        # si fue un sí, un no o nadie contestó (auditoría 2026-10-12).
        self.libreta_descanso_respuesta = QLabel("")
        self.libreta_descanso_respuesta.setWordWrap(True)
        self.libreta_descanso_respuesta.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #2c2a27;"
            "background: #fbf3e4; border: 1px solid #e3c99a; border-radius: 8px; padding: 6px 10px;"
        )
        self.libreta_descanso_respuesta.setVisible(False)
        view_ly.addWidget(self.libreta_descanso_respuesta)
        # Vacaciones: módulo aparte de los descansos (no gasta sus cambios).
        self.libreta_vacaciones_button = QPushButton("🏖️  Mis vacaciones")
        self.libreta_vacaciones_button.setAutoDefault(False)
        self.libreta_vacaciones_button.setVisible(False)
        self.libreta_vacaciones_button.clicked.connect(self._libreta_abrir_vacaciones)
        view_ly.addWidget(self.libreta_vacaciones_button)
        self.libreta_descanso_visto_button = QPushButton("Entendido")
        self.libreta_descanso_visto_button.setAutoDefault(False)
        self.libreta_descanso_visto_button.setVisible(False)
        self.libreta_descanso_visto_button.clicked.connect(self._libreta_descanso_visto)
        view_ly.addWidget(self.libreta_descanso_visto_button)

        # Barra del dueño (rediseño 2026-11-05). Daniel: «¿cómo puedo ver días
        # anteriores?» — había que abrir "Más opciones", poner dos fechas y
        # tocar "Ver rango". Ahora la fecha es lo primero de la ventana:
        # ◀ día ▶, Hoy / Semana / Mes / Su ciclo y, para lo raro, elegir fechas.
        # A la derecha lo de caja: el corte como botón principal y lo demás
        # (retiro, cortes, pagos, equipo, caja y nómina, meta) en un menú.
        self.libreta_owner_bar = QWidget()
        owner_bar_ly = QVBoxLayout()
        owner_bar_ly.setContentsMargins(0, 0, 0, 0)
        owner_bar_ly.setSpacing(6)
        self.libreta_fecha_bar = QFrame()
        self.libreta_fecha_bar.setObjectName("libretaFechaBar")
        owner_row = QHBoxLayout(self.libreta_fecha_bar)
        owner_row.setContentsMargins(10, 8, 10, 8)
        owner_row.setSpacing(6)
        self._libreta_fecha_ly = owner_row
        self.libreta_dia_prev = QPushButton("◀")
        self.libreta_dia_prev.setToolTip("Antes")
        self.libreta_dia_prev.clicked.connect(lambda: self._libreta_mover_fecha(-1))
        self.libreta_dia_next = QPushButton("▶")
        self.libreta_dia_next.setToolTip("Después")
        self.libreta_dia_next.clicked.connect(lambda: self._libreta_mover_fecha(1))
        self.libreta_dia_label = QPushButton("Hoy")
        self.libreta_dia_label.setObjectName("libretaFechaTitulo")
        self.libreta_dia_label.setToolTip("Toca para elegir un día en el calendario")
        self.libreta_dia_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.libreta_dia_label.clicked.connect(self._libreta_elegir_dia)
        for flecha in (self.libreta_dia_prev, self.libreta_dia_next):
            flecha.setObjectName("libretaFechaFlecha")
            flecha.setFixedSize(44, 44)
        for boton_fecha in (self.libreta_dia_prev, self.libreta_dia_label, self.libreta_dia_next):
            boton_fecha.setAutoDefault(False)
            owner_row.addWidget(boton_fecha)
        owner_row.addSpacing(8)
        # Aquí se acomodan Hoy / Semana / Su ciclo cuando entra el dueño
        # (`_acomodar_periodos_libreta`); la empleada los sigue viendo arriba.
        self._libreta_fecha_periodos_en = owner_row.count()
        self.libreta_mes_button = QPushButton("Mes")
        self.libreta_mes_button.setCheckable(True)
        self.libreta_mes_button.setAutoDefault(False)
        self.libreta_mes_button.clicked.connect(self._libreta_ver_mes)
        owner_row.addWidget(self.libreta_mes_button)
        self.libreta_opciones_button = QPushButton("📆 Elegir fechas")
        self.libreta_opciones_button.setCheckable(True)
        self.libreta_opciones_button.setAutoDefault(False)
        self.libreta_opciones_button.toggled.connect(
            lambda on: self.libreta_opciones_panel.setVisible(on)
        )
        owner_row.addWidget(self.libreta_opciones_button)
        owner_row.addStretch()

        # Gestión del negocio: los mismos botones de siempre siguen vivos
        # (escondidos) y el menú «Caja» los dispara.
        self.libreta_retiro_button = QPushButton("💸 Retiro")
        self.libreta_retiro_button.clicked.connect(self._apuntar_retiro_libreta)
        self.libreta_cortes_button = QPushButton("🧾 Cortes")
        self.libreta_cortes_button.clicked.connect(self._abrir_historial_cortes)
        self.libreta_pagos_button = QPushButton("💵 Pagos")
        self.libreta_pagos_button.clicked.connect(self._abrir_historial_pagos)
        self.libreta_equipo_button = QPushButton("👥 Equipo")
        self.libreta_equipo_button.clicked.connect(self._abrir_equipo)
        self.libreta_caja_button = QPushButton("⚙ Caja y nómina")
        self.libreta_caja_button.clicked.connect(self._editar_caja_nomina)
        from PyQt6.QtWidgets import QMenu

        self.libreta_caja_menu = QMenu(self.libreta_owner_bar)
        self.libreta_caja_menu.setObjectName("libretaCajaMenu")
        for texto_menu, boton_viejo in (
            ("💸  Apuntar un retiro", self.libreta_retiro_button),
            ("🧾  Cortes anteriores", self.libreta_cortes_button),
            ("💵  Pagos a empleadas", self.libreta_pagos_button),
            ("👥  Equipo", self.libreta_equipo_button),
            ("⚙  Caja y nómina", self.libreta_caja_button),
        ):
            boton_viejo.setParent(self.libreta_owner_bar)
            boton_viejo.setVisible(False)
            self.libreta_caja_menu.addAction(texto_menu).triggered.connect(
                lambda _c=False, b=boton_viejo: b.click()
            )
        self.libreta_caja_menu.addAction("💼  Mi pago").triggered.connect(lambda _c=False: self._abrir_mi_pago())
        self.libreta_caja_menu.addSeparator()
        self.libreta_caja_menu.addAction("🎯  Meta semanal…").triggered.connect(
            lambda _c=False: self._libreta_pedir_meta()
        )
        self.libreta_caja_menu.addAction("🏷  Descuento de empleadas…").triggered.connect(
            lambda _c=False: self._libreta_descuento_empleadas()
        )
        self.libreta_caja_menu_button = QPushButton("💼 Caja  ▾")
        self.libreta_caja_menu_button.setObjectName("libretaCajaBoton")
        self.libreta_caja_menu_button.setAutoDefault(False)
        self.libreta_caja_menu_button.setMinimumHeight(44)
        self.libreta_caja_menu_button.setMenu(self.libreta_caja_menu)
        self.libreta_caja_menu_button.setVisible(False)
        self.libreta_print_button = QPushButton("🧾 Imprimir corte")
        self.libreta_print_button.setObjectName("primaryButton")
        self.libreta_print_button.setAutoDefault(False)
        self.libreta_print_button.setMinimumHeight(44)
        self.libreta_print_button.clicked.connect(self._imprimir_corte_libreta)
        self.libreta_print_button.setVisible(False)
        # Los dos van en la cabecera, junto a Actualizar (solo se enseñan al
        # dueño): con ellos en la barra de fecha la página no cabía a lo ancho.
        header.insertWidget(2, self.libreta_print_button)
        header.insertWidget(3, self.libreta_caja_menu_button)
        header.insertSpacing(4, 14)       # lo de caja | lo de la ventana
        owner_bar_ly.addWidget(self.libreta_fecha_bar)

        self.libreta_opciones_panel = QFrame()
        self.libreta_opciones_panel.setObjectName("libretaCard")
        opciones_ly = QHBoxLayout()
        opciones_ly.setContentsMargins(14, 10, 14, 10)
        opciones_ly.setSpacing(8)
        # Rango libre de fechas (calendario): "cuántas comisiones hizo Ana
        # del día X al día Y" — se combina con el filtro por empleada.
        opciones_ly.addWidget(QLabel("Ver del:"))
        self.libreta_rango_desde = QDateEdit(QDate.currentDate().addDays(-7))
        self.libreta_rango_hasta = QDateEdit(QDate.currentDate())
        for date_edit in (self.libreta_rango_desde, self.libreta_rango_hasta):
            date_edit.setCalendarPopup(True)
            date_edit.setDisplayFormat("dd/MM/yyyy")
        opciones_ly.addWidget(self.libreta_rango_desde)
        opciones_ly.addWidget(QLabel("al:"))
        opciones_ly.addWidget(self.libreta_rango_hasta)
        self.libreta_rango_button = QPushButton("Ver esas fechas")
        self.libreta_rango_button.setCheckable(True)
        self.libreta_rango_button.setAutoDefault(False)
        self.libreta_rango_button.clicked.connect(
            lambda: self._set_libreta_periodo("rango")
        )
        opciones_ly.addWidget(self.libreta_rango_button)
        opciones_ly.addStretch()
        # La meta ya no vive aquí (va en el menú Caja); el campo sigue siendo
        # donde se guarda el valor.
        self.libreta_meta_spin = QSpinBox(self.libreta_owner_bar)
        self.libreta_meta_spin.setRange(0, 9999)
        self.libreta_meta_spin.setSpecialValueText("Sin meta")
        self.libreta_meta_spin.setVisible(False)
        self.libreta_meta_save_button = QPushButton("Guardar meta", self.libreta_owner_bar)
        self.libreta_meta_save_button.setAutoDefault(False)
        self.libreta_meta_save_button.clicked.connect(self._guardar_meta_libreta)
        self.libreta_meta_save_button.setVisible(False)
        self.libreta_opciones_panel.setLayout(opciones_ly)
        self.libreta_opciones_panel.setVisible(False)
        owner_bar_ly.addWidget(self.libreta_opciones_panel)
        self.libreta_owner_bar.setLayout(owner_bar_ly)
        # Justo debajo del saludo, antes de las tarjetas: la fecha manda.
        view_ly.insertWidget(1, self.libreta_owner_bar)

        # Tarjeta de la meta semanal de la empleada, con barra de progreso
        self.libreta_meta_bar = QFrame()
        self.libreta_meta_bar.setObjectName("libretaMetaCard")
        meta_bar_ly = QHBoxLayout()
        meta_bar_ly.setContentsMargins(16, 12, 16, 12)
        meta_bar_ly.setSpacing(12)
        self.libreta_meta_label = QLabel("")
        self.libreta_meta_label.setStyleSheet("font-size: 14px; font-weight: 700;")
        meta_bar_ly.addWidget(self.libreta_meta_label)
        self.libreta_meta_progress = QProgressBar()
        self.libreta_meta_progress.setObjectName("libretaMetaProgress")
        self.libreta_meta_progress.setTextVisible(True)
        meta_bar_ly.addWidget(self.libreta_meta_progress, 1)
        self.libreta_meta_bar.setLayout(meta_bar_ly)
        view_ly.addWidget(self.libreta_meta_bar)

        # E6: con qué % compra ella este mes, cuánto se ha ahorrado y cuánto le
        # falta para el siguiente nivel (tarjeta desde 2026-11-12).
        from pos_uniformes.ui.widgets.nivel_empleada_tarjeta import NivelEmpleadaTarjeta

        self.libreta_nivel_tarjeta = NivelEmpleadaTarjeta()
        view_ly.addWidget(self.libreta_nivel_tarjeta)

        self.libreta_status_label = QLabel("")
        self.libreta_status_label.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.libreta_status_label.setVisible(False)
        view_ly.addWidget(self.libreta_status_label)

        # Registros locales que aún no suben al servidor
        self.libreta_pendientes_label = QLabel("")
        self.libreta_pendientes_label.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.libreta_pendientes_label.setVisible(False)
        view_ly.addWidget(self.libreta_pendientes_label)

        # Lista amigable de la empleada: sus movimientos en lenguaje simple,
        # sin columnas técnicas ni dinero.
        self.libreta_emp_list = QListWidget()
        self.libreta_emp_list.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.libreta_emp_list.setObjectName("libretaLista")
        # Renglones largos (19 piezas) se envuelven en vez de cortarse.
        self.libreta_emp_list.setWordWrap(True)
        self.libreta_emp_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.libreta_emp_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.libreta_emp_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.libreta_emp_list.itemDoubleClicked.connect(
            lambda item: self._mostrar_detalle_libreta(self.libreta_emp_list.row(item))
        )
        view_ly.addWidget(self.libreta_emp_list)

        # ── Panel del dueño: corte por día, ranking de empleadas y detalle ──
        # Dos columnas (rediseño 2026-11-05): a la izquierda lo que se lee
        # —los movimientos, que antes quedaban al fondo—; a la derecha lo que
        # se hace con ellos y el equipo.
        self.libreta_owner_panel = QWidget()
        owner_panel_ly = QHBoxLayout()
        owner_panel_ly.setContentsMargins(0, 0, 0, 0)
        owner_panel_ly.setSpacing(14)
        col_izq = QVBoxLayout()
        col_izq.setSpacing(8)
        # Pestañas: Movimientos · Por día · Afluencia. Cada cosa con su lugar
        # fijo — la afluencia quedaba al fondo de la página y solo aparecía
        # si había datos («¿dónde queda afluencia?», Daniel 2026-11-05).
        pestanas_ly = QHBoxLayout()
        pestanas_ly.setSpacing(0)
        self._libreta_pestanas: dict[str, tuple[QPushButton, QWidget]] = {}
        self._libreta_pestana = "movimientos"
        paginas: dict[str, QVBoxLayout] = {}
        for clave, texto in (("movimientos", "🧾  Movimientos"), ("dia", "📅  Por día"), ("afluencia", "🚶  Afluencia")):
            chip = QPushButton(texto)
            chip.setObjectName("libretaPestana")
            chip.setCheckable(True)
            chip.setAutoDefault(False)
            chip.setMinimumHeight(42)
            chip.clicked.connect(lambda _c=False, k=clave: self._libreta_ver_pestana(k))
            pestanas_ly.addWidget(chip)
            pagina = QWidget()
            pagina_ly = QVBoxLayout(pagina)
            pagina_ly.setContentsMargins(0, 0, 0, 0)
            pagina_ly.setSpacing(8)
            paginas[clave] = pagina_ly
            self._libreta_pestanas[clave] = (chip, pagina)
        pestanas_ly.addStretch()
        col_izq.addLayout(pestanas_ly)
        for _chip, pagina in self._libreta_pestanas.values():
            col_izq.addWidget(pagina)
        col_izq.addStretch(1)
        dia_ly, mov_col_ly, afl_ly = paginas["dia"], paginas["movimientos"], paginas["afluencia"]
        self._libreta_pestanas["dia"][0].setToolTip("El resumen de cada día, cuando ves varios")
        self.libreta_afluencia_vacio = QLabel(
            "Las cámaras no contaron a nadie en estas fechas (o el contador no está corriendo)."
        )
        self.libreta_afluencia_vacio.setObjectName("libretaMovVacio")
        self.libreta_afluencia_vacio.setWordWrap(True)
        afl_ly.addWidget(self.libreta_afluencia_vacio)
        self.libreta_col_der = QWidget()
        self.libreta_col_der.setFixedWidth(330)
        col_der = QVBoxLayout(self.libreta_col_der)
        col_der.setContentsMargins(0, 0, 0, 0)
        col_der.setSpacing(8)
        owner_panel_ly.addLayout(col_izq, 1)
        owner_panel_ly.addWidget(self.libreta_col_der, 0, Qt.AlignmentFlag.AlignTop)

        # Secciones plegables (2026-09-09): cada encabezado es un botón que
        # abre/cierra su cuerpo. Menos saturación: lo que no se está viendo
        # se pliega a un renglón.
        self._libreta_secciones: dict[str, dict] = {}

        def _seccion(texto: str, key: str | None = None, abierta: bool = True) -> QPushButton:
            boton = QPushButton(texto)
            boton.setObjectName("libretaSeccion")
            boton.setCheckable(True)
            boton.setChecked(abierta)
            boton.setAutoDefault(False)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if key is not None:
                self._libreta_secciones[key] = {"header": boton, "cuerpo": [], "titulo": texto}
                boton.toggled.connect(lambda _on, k=key: self._aplicar_seccion_libreta(k))
            return boton

        # Desglose por día: solo tiene sentido en periodos de varios días
        # (ciclo, rango). En "Hoy" repetiría las tarjetas → se oculta.
        self.libreta_daily_seccion = _seccion("POR DÍA", "dia")
        dia_ly.addWidget(self.libreta_daily_seccion)
        self.libreta_daily_table = QTableWidget(0, 6)
        self.libreta_daily_table.setObjectName("libretaTabla")
        self.libreta_daily_table.setHorizontalHeaderLabels(
            ["Día", "En el cajón $", "Vendido $", "Neto $", "Abonos $", "Operaciones"]
        )
        self.libreta_daily_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.libreta_daily_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.libreta_daily_table.verticalHeader().setVisible(False)
        self.libreta_daily_table.setAlternatingRowColors(True)
        # Crece con sus días y scrollea la página (sin scroll interno).
        self.libreta_daily_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.libreta_daily_table.verticalHeader().setDefaultSectionSize(36)
        dia_ly.addWidget(self.libreta_daily_table)
        self._libreta_secciones["dia"]["cuerpo"] = [self.libreta_daily_table]

        # Afluencia: lo que contaron las cámaras (afluencia/contador_afluencia.py)
        # contra las ventas de la misma hora. Oculto si no hay datos (el
        # contador no corre o la tabla aún no existe en esta base).
        self.libreta_afluencia_seccion = _seccion("AFLUENCIA  ·  quién entra vs quién compra, por hora", "afluencia")
        afl_ly.addWidget(self.libreta_afluencia_seccion)
        self.libreta_afluencia_table = QTableWidget(0, 5)
        self.libreta_afluencia_table.setObjectName("libretaTabla")
        self.libreta_afluencia_table.setHorizontalHeaderLabels(
            ["Hora", "Entran", "Pasan por fuera", "Ventas", "Conversión"]
        )
        self.libreta_afluencia_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.libreta_afluencia_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.libreta_afluencia_table.verticalHeader().setVisible(False)
        self.libreta_afluencia_table.setAlternatingRowColors(True)
        self.libreta_afluencia_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.libreta_afluencia_table.verticalHeader().setDefaultSectionSize(36)
        afl_ly.addWidget(self.libreta_afluencia_table)
        self._libreta_secciones["afluencia"]["cuerpo"] = [self.libreta_afluencia_table]
        self.libreta_afluencia_seccion.setVisible(False)
        self.libreta_afluencia_table.setVisible(False)

        # Pendientes de hoy (solo dueño): pagos que tocan, posibles faltas,
        # descansos y horarios sin configurar, con botón de un toque.
        self.libreta_pendientes_seccion = _seccion("PENDIENTES DE HOY", "pendientes")
        col_der.addWidget(self.libreta_pendientes_seccion)
        self.libreta_pendientes_box = QWidget()
        self.libreta_pendientes_ly = QVBoxLayout()
        self.libreta_pendientes_ly.setContentsMargins(0, 0, 0, 0)
        self.libreta_pendientes_ly.setSpacing(4)
        self.libreta_pendientes_box.setLayout(self.libreta_pendientes_ly)
        col_der.addWidget(self.libreta_pendientes_box)
        self._libreta_secciones["pendientes"]["cuerpo"] = [self.libreta_pendientes_box]
        self.libreta_pendientes_seccion.setVisible(False)
        self.libreta_pendientes_box.setVisible(False)

        self.libreta_equipo_seccion = _seccion("EQUIPO", "equipo")
        col_der.addWidget(self.libreta_equipo_seccion)
        self.libreta_ranking_list = QListWidget()
        self.libreta_ranking_list.setObjectName("libretaLista")
        self.libreta_ranking_list.setMaximumHeight(260)
        self.libreta_ranking_list.setWordWrap(True)
        self.libreta_ranking_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.libreta_ranking_list.itemClicked.connect(self._on_libreta_ranking_click)
        # La lista de renglones se cambió por una tarjeta por empleada
        # (2026-11-05: «la sección de equipo no me convence, y su ciclo
        # tampoco»). La lista sigue viva, escondida, con los mismos datos.
        self.libreta_ranking_list.setVisible(False)
        self.libreta_ranking_list.setParent(self.libreta_col_der)
        self.libreta_equipo_box = QWidget()
        self.libreta_equipo_ly = QVBoxLayout(self.libreta_equipo_box)
        self.libreta_equipo_ly.setContentsMargins(0, 0, 0, 0)
        self.libreta_equipo_ly.setSpacing(6)
        self._libreta_equipo_cards: dict[str, QFrame] = {}
        col_der.addWidget(self.libreta_equipo_box)
        self._libreta_secciones["equipo"]["cuerpo"] = [self.libreta_equipo_box]

        self.libreta_mov_seccion = _seccion("MOVIMIENTOS", "movimientos")
        mov_col_ly.addWidget(self.libreta_mov_seccion)
        self.libreta_mov_cuerpo = QWidget()
        mov_ly = QVBoxLayout(self.libreta_mov_cuerpo)
        mov_ly.setContentsMargins(0, 0, 0, 0)
        mov_ly.setSpacing(8)
        self._libreta_secciones["movimientos"]["cuerpo"] = [self.libreta_mov_cuerpo]
        self._libreta_secciones["movimientos"]["sin_encabezado"] = True
        self.libreta_mov_seccion.setVisible(False)
        # Filtros rápidos por tipo (para cuadrar tarjeta vs voucher, etc.)
        filtros_ly = QHBoxLayout()
        filtros_ly.setSpacing(6)
        self._libreta_tipo_buttons: dict[str, QPushButton] = {}
        for filtro_key, filtro_label in (
            ("todo", "Todo"),
            ("venta", "Ventas"),
            ("apartado", "Apartados"),
            ("abono", "Abonos"),
            ("tarjeta", "💳 Tarjeta"),
        ):
            filtro_btn = QPushButton(filtro_label)
            filtro_btn.setCheckable(True)
            filtro_btn.setAutoDefault(False)
            filtro_btn.clicked.connect(
                lambda _checked=False, k=filtro_key: self._set_libreta_tipo_filtro(k)
            )
            self._libreta_tipo_buttons[filtro_key] = filtro_btn
            filtros_ly.addWidget(filtro_btn)
        self._libreta_tipo_buttons["todo"].setChecked(True)
        self.libreta_filtro_emp_label = QLabel("")
        self.libreta_filtro_emp_label.setStyleSheet(
            "font-size: 12px; font-weight: 700; color: #73341c;"
        )
        self.libreta_filtro_emp_label.setVisible(False)
        filtros_ly.addWidget(self.libreta_filtro_emp_label)
        filtros_ly.addStretch()
        mov_ly.addLayout(filtros_ly)
        # Correcciones sobre UN movimiento (se elige en la tabla). Solo
        # dueño: reimprimir NO registra otra venta; cambiar pago recalcula
        # el neto; borrar deja el registro fuera del corte. La barra solo
        # aparece cuando hay un movimiento seleccionado (2026-09-09).
        self.libreta_acciones_bar = QFrame()
        self.libreta_acciones_bar.setObjectName("libretaAccionesBar")
        acciones_ly = QVBoxLayout(self.libreta_acciones_bar)
        acciones_ly.setContentsMargins(14, 12, 14, 12)
        acciones_ly.setSpacing(6)
        acciones_label = QLabel("MOVIMIENTO ELEGIDO")
        acciones_label.setStyleSheet(
            "font-size: 11px; font-weight: 800; letter-spacing: 2px; color: #73341c; background: transparent;"
        )
        acciones_ly.addWidget(acciones_label)
        # Qué movimiento es, dicho en un renglón: así no hay duda de a cuál
        # se le va a cambiar el pago o cuál se va a borrar.
        self.libreta_mov_detalle = QLabel("")
        self.libreta_mov_detalle.setWordWrap(True)
        self.libreta_mov_detalle.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #2c2a27; background: transparent; padding-bottom: 4px;"
        )
        acciones_ly.addWidget(self.libreta_mov_detalle)
        self.libreta_reprint_button = QPushButton("🖨 Reimprimir ticket")
        self.libreta_reprint_button.clicked.connect(self._reimprimir_ticket_libreta)
        self.libreta_pago_button = QPushButton("💳 Cambiar pago")
        self.libreta_pago_button.clicked.connect(self._cambiar_pago_libreta)
        # Reasignar: la venta quedó con el gafete de otra (una puso su
        # código y la otra la hizo) — mueve el registro y sus comisiones.
        self.libreta_reasignar_button = QPushButton("👤 Reasignar")
        self.libreta_reasignar_button.clicked.connect(self._reasignar_libreta)
        # Privado: ese cobro con tarjeta deja de existir para el encargado
        # (su ticket, su pantalla y su celular) — dinero, piezas y comisiones.
        self.libreta_privado_button = QPushButton("🔒 Ocultar del corte")
        self.libreta_privado_button.clicked.connect(self._alternar_privado_libreta)
        self.libreta_delete_button = QPushButton("🗑 Borrar")
        self.libreta_delete_button.clicked.connect(self._borrar_registro_libreta)
        # Ver momento: grabación del DVR a la hora del movimiento (cámara
        # CAJA por defecto). No guarda nada; el DVR sirve el clip por RTSP.
        self.libreta_momento_button = QPushButton("📹 Ver momento")
        self.libreta_momento_button.clicked.connect(lambda: self._ver_momento_libreta())
        self.libreta_reprint_button.setText("🖨 Reimprimir")
        acciones_grid = QGridLayout()
        acciones_grid.setSpacing(6)
        for n, accion_btn in enumerate((
            self.libreta_reprint_button,
            self.libreta_pago_button,
            self.libreta_reasignar_button,
            self.libreta_momento_button,
        )):
            accion_btn.setObjectName("libretaAccion")
            accion_btn.setAutoDefault(False)
            accion_btn.setMinimumHeight(42)
            acciones_grid.addWidget(accion_btn, n // 2, n % 2)
        self.libreta_privado_button.setObjectName("libretaAccion")
        self.libreta_privado_button.setAutoDefault(False)
        self.libreta_privado_button.setMinimumHeight(42)
        acciones_grid.addWidget(self.libreta_privado_button, 2, 0, 1, 2)
        # Unir con la anterior (2026-11-13): la misma clienta se llevó otra
        # cosa después del ticket; las dos ventas cuentan como 1 operación.
        from pos_uniformes.ui.helpers import libreta_unir_helper

        self.libreta_unir_button = libreta_unir_helper.crear_boton(self)
        acciones_grid.addWidget(self.libreta_unir_button, 3, 0, 1, 2)
        # Ligar clienta (2026-12-04): la venta se cobró sin ella (se registró
        # después de pagar) y así gana su Monedero. Solo el dueño.
        from pos_uniformes.ui.helpers import libreta_ligar_clienta_helper

        self.libreta_ligar_button = libreta_ligar_clienta_helper.crear_boton(self)
        acciones_grid.addWidget(self.libreta_ligar_button, 4, 0, 1, 2)
        # Borrar va aparte y en otro tono: es lo único que no tiene vuelta.
        self.libreta_delete_button.setText("🗑 Borrar este movimiento")
        self.libreta_delete_button.setObjectName("libretaAccionBorrar")
        self.libreta_delete_button.setAutoDefault(False)
        self.libreta_delete_button.setMinimumHeight(36)
        acciones_grid.addWidget(self.libreta_delete_button, 5, 0, 1, 2)
        acciones_ly.addLayout(acciones_grid)
        self.libreta_acciones_bar.setVisible(False)
        # Sin nada elegido, la columna dice para qué sirve en vez de quedar vacía.
        self.libreta_mov_vacio = QLabel(
            "Toca un movimiento de la lista para reimprimir su ticket, cambiar el pago o corregirlo."
        )
        self.libreta_mov_vacio.setObjectName("libretaMovVacio")
        self.libreta_mov_vacio.setWordWrap(True)
        col_der.insertWidget(0, self.libreta_mov_vacio)
        col_der.insertWidget(1, self.libreta_acciones_bar)
        self.libreta_table = QTableWidget(0, 7)
        self.libreta_table.setObjectName("libretaTabla")
        self.libreta_table.setHorizontalHeaderLabels(
            ["Fecha", "Hora", "Tipo", "Piezas", "Comisiones", "Prendas", "Monto"]
        )
        self.libreta_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        # Desde que la tabla comparte renglón con la columna derecha, repartir
        # parejo cortaba «Venta — Stayce» y las prendas: lo corto mide lo que
        # su texto y el espacio es para lo que se lee.
        for col_corta in (0, 1, 3, 4, 6):
            self.libreta_table.horizontalHeader().setSectionResizeMode(
                col_corta, QHeaderView.ResizeMode.ResizeToContents
            )
        self.libreta_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # En táctil, tabla-con-scroll-dentro-de-página-con-scroll es una
        # trampa: la tabla crece con sus filas y la página entera scrollea.
        self.libreta_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.libreta_table.verticalHeader().setVisible(False)
        self.libreta_table.setAlternatingRowColors(True)
        self.libreta_table.setShowGrid(False)
        self.libreta_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.libreta_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.libreta_table.cellDoubleClicked.connect(
            lambda fila, _col: self._mostrar_detalle_libreta(fila)
        )
        self.libreta_table.itemSelectionChanged.connect(self._on_libreta_seleccion)
        mov_ly.addWidget(self.libreta_table, 1)
        # Paginación de movimientos: 25 por página (días grandes no hacen
        # la página kilométrica). Botones tamaño dedo.
        self.libreta_pag_prev = QPushButton("◀  Anteriores")
        self.libreta_pag_next = QPushButton("Siguientes  ▶")
        self.libreta_pag_label = QLabel("")
        self.libreta_pag_label.setStyleSheet("font-weight: 700; color: #5f594f;")
        for btn in (self.libreta_pag_prev, self.libreta_pag_next):
            btn.setAutoDefault(False)
            btn.setMinimumHeight(44)
        self.libreta_pag_prev.clicked.connect(lambda: self._cambiar_pagina_libreta(-1))
        self.libreta_pag_next.clicked.connect(lambda: self._cambiar_pagina_libreta(1))
        self.libreta_pag_bar = QWidget()
        pag_ly = QHBoxLayout()
        pag_ly.setContentsMargins(0, 4, 0, 0)
        pag_ly.setSpacing(10)
        pag_ly.addWidget(self.libreta_pag_prev)
        pag_ly.addStretch()
        pag_ly.addWidget(self.libreta_pag_label)
        pag_ly.addStretch()
        pag_ly.addWidget(self.libreta_pag_next)
        self.libreta_pag_bar.setLayout(pag_ly)
        self.libreta_pag_bar.setVisible(False)
        mov_ly.addWidget(self.libreta_pag_bar)
        mov_col_ly.addWidget(self.libreta_mov_cuerpo, 1)
        col_der.addStretch(1)

        self.libreta_owner_panel.setLayout(owner_panel_ly)
        for key in self._libreta_secciones:
            self._aplicar_seccion_libreta(key)  # flechas ▾/▸ y cuerpos según estado
        view_ly.addWidget(self.libreta_owner_panel, 1)
        # Lo de la empleada, agrupado en dos columnas (2026-11-12).
        from pos_uniformes.ui.helpers.libreta_empleada_grupos import agrupar

        agrupar(self, view_ly)
        # El sobrante va abajo: sin esto los labels/tarjetas se estiraban
        # para llenar la página (la franja naranja gigante de la empleada).
        view_ly.addStretch(1)

        self.libreta_view.setLayout(view_ly)
        self.libreta_view.setVisible(False)
        layout.addWidget(self.libreta_view, 1)

        self._libreta_code: str | None = None
        # Momento del último corte: «Hoy» de la Libreta empieza ahí, no a
        # medianoche (2026-10-15). Se recuerda para cuando no hay conexión.
        self._libreta_inicio_corte = None
        self._libreta_is_owner = False
        # Periodo: "hoy" | "semana" | "semana_pasada" | "rango"
        self._libreta_periodo = "hoy"
        self._libreta_tipo_filtro = "todo"
        self._libreta_emp_filtro: str | None = None
        self._libreta_ajuste = Decimal("0.00")   # lo que el dueño cambió en sus cortes
        self._libreta_ver_real = False           # Ctrl+Shift+R: asomarse a lo real
        self._libreta_ranking_codes: list[str] = []
        # Últimos agregados pintados (para el ticket de corte)
        self._libreta_last_cortes: list = []
        self._libreta_last_por_empleada: list = []

        page.setLayout(layout)
        return page

    def _on_libreta_gate_scan(self) -> None:
        code = QuickSaleWidget._clean_scanned_code(self.libreta_gate_input.text())
        self.libreta_gate_input.clear()
        if not code:
            return
        from pos_uniformes.services.nomina.calendario_empleadas_service import ENCARGADO_CODE

        if code == ENCARGADO_CODE:
            # Gafete del encargado: directo al calendario en su modo (marca
            # faltas/descansos, sin dinero) — la Libreta no se abre.
            self._abrir_calendario_encargado()
            return
        # Validar el gafete (mismo criterio que el gate de venta rápida):
        # un código inventado NO abre la Libreta. Offline o con la DB caída
        # se exige al menos el formato VEND-N para no dejar fuera al equipo.
        if not self._gafete_libreta_valido(code):
            self.libreta_gate_error.setText(
                f"Gafete '{code}' no encontrado o inactivo."
            )
            self.libreta_gate_error.setVisible(True)
            QTimer.singleShot(0, self.libreta_gate_input.setFocus)
            return
        es_dueno = code == QuickSaleWidget._OWNER_CODE
        # El gafete del dueño ya no basta: además, su PIN (2026-11-19).
        if es_dueno and not self._pedir_pin_dueno("Para abrir la Libreta como dueño."):
            self.libreta_gate_error.setText("No se confirmó el PIN del dueño.")
            self.libreta_gate_error.setVisible(True)
            QTimer.singleShot(0, self.libreta_gate_input.setFocus)
            return
        self._libreta_code = code
        self._libreta_is_owner = es_dueno
        self._libreta_periodo = "hoy"
        self._libreta_tipo_filtro = "todo"
        self._libreta_emp_filtro = None
        self._libreta_pagina = 0
        self._sync_libreta_filtros()
        self.libreta_gate_error.setVisible(False)
        self.libreta_gate.setVisible(False)
        self.libreta_view.setVisible(True)
        # La columna de dinero, el corte diario, el resumen por empleada y
        # los controles de corte/meta son solo del dueño; la barra de
        # progreso de meta es de la empleada.
        self.libreta_owner_panel.setVisible(self._libreta_is_owner)
        self.libreta_owner_bar.setVisible(self._libreta_is_owner)
        self.libreta_meta_bar.setVisible(False)  # se muestra al refrescar si hay meta
        # La empleada ve su lista amigable; el panel técnico es del dueño.
        self.libreta_emp_list.setVisible(not self._libreta_is_owner)
        self.libreta_table.setColumnHidden(6, not self._libreta_is_owner)
        if self._libreta_is_owner:
            from pos_uniformes.services.libreta.libreta_meta_service import load_meta_semanal

            self.libreta_meta_spin.setValue(load_meta_semanal())
        self.libreta_titular_label.setText(
            "📒 Libreta de la tienda"
            if self._libreta_is_owner
            else f"Hola, {code} 👋"
        )
        self.libreta_ciclo_button.setText(
            "Su ciclo" if self._libreta_is_owner else "Mi ciclo"
        )
        self._refresh_libreta_view()

    def _pedir_pin_dueno(self, motivo: str) -> bool:
        """El PIN del dueño (diálogo del kiosko). Las pruebas lo parchean aquí."""
        from pos_uniformes.ui.helpers import pin_dueno_dialog

        return pin_dueno_dialog.pedir_pin_dueno(self, en_linea=not self.offline_mode, motivo=motivo)

    def _gafete_libreta_valido(self, code: str) -> bool:
        if getattr(self, "offline_mode", False):
            return code.startswith("VEND-")
        try:
            from sqlalchemy import select as _select

            from pos_uniformes.database.models import Empleada

            with get_session() as session:
                emp = session.scalar(
                    _select(Empleada).where(
                        Empleada.codigo == code, Empleada.activo.is_(True)
                    )
                )
            return emp is not None
        except Exception:  # noqa: BLE001 — DB caída ≠ gafete falso
            logger.exception("Libreta: error de DB validando gafete '%s'", code)
            return code.startswith("VEND-")

    def _libreta_logout(self) -> None:
        self._libreta_code = None
        self._libreta_is_owner = False
        self.libreta_view.setVisible(False)
        self.libreta_gate.setVisible(True)
        QTimer.singleShot(0, self.libreta_gate_input.setFocus)

    def _texto_ciclo_libreta(self, session) -> str | None:
        """Banner de la empleada: comisiones desde su último pago + resumen
        de su próximo pago/descanso. None si aún no tiene ciclo iniciado."""
        try:
            from pos_uniformes.services.nomina.calendario_empleadas_service import (
                cargar_horario,
                comisiones_desde_ultimo_pago,
                resumen_empleada,
            )

            horario = cargar_horario(session, self._libreta_code)
            if horario.fecha_ultimo_pago is None and horario.descanso_weekday is None:
                return None  # sin ciclo configurado: no ensuciar la vista
            comisiones = comisiones_desde_ultimo_pago(
                session, self._libreta_code, horario
            )
            from datetime import date as _date

            partes = [f"⭐ Comisiones desde tu último pago: {comisiones}"]
            resumen = resumen_empleada(horario, _date.today())
            if resumen and "Sin horario" not in resumen:
                partes.append(resumen)
            return "   ·   ".join(partes)
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: fallo el banner del ciclo")
            return None

    def _datos_ciclo_libreta(self, session) -> dict | None:
        """Datos del ciclo de la empleada para la tarjeta (None = sin ciclo)."""
        try:
            from datetime import date as _date

            from pos_uniformes.services.nomina.calendario_empleadas_service import (
                cargar_horario,
                comisiones_desde_ultimo_pago,
                dias_para_pago,
                fecha_proximo_pago,
                proximo_descanso,
            )

            horario = cargar_horario(session, self._libreta_code)
            # Con último pago O patrón configurado ya hay qué mostrar (igual
            # que la franja de antes: Stayce tiene pago pero no descanso).
            if horario.fecha_ultimo_pago is None and not getattr(horario, "configurado", False):
                return None
            hoy = _date.today()
            return {
                "comisiones": comisiones_desde_ultimo_pago(session, self._libreta_code, horario),
                "proximo_pago": fecha_proximo_pago(horario, hoy),
                "faltan": dias_para_pago(horario, hoy),
                "descanso": None if horario.por_dia else proximo_descanso(horario, hoy),
                "hoy": hoy,
            }
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: fallo la tarjeta del ciclo")
            return None

    @staticmethod
    def _tiles_ciclo(datos: dict) -> list[tuple[str, str]]:
        """(valor, leyenda) por tile — el mismo texto que ve en el celular."""
        from pos_uniformes.services.libreta.libreta_presentacion_service import tiles_ciclo

        return tiles_ciclo(datos)

    def _pintar_ciclo_libreta(self, datos: dict) -> None:
        tiles = self._tiles_ciclo(datos)
        for i, (tile, valor, caption) in enumerate(self._libreta_ciclo_tiles):
            if i < len(tiles):
                valor.setText(tiles[i][0])
                caption.setText(tiles[i][1])
                tile.setVisible(True)
            else:
                tile.setVisible(False)
        # Separadores: solo entre tiles visibles.
        seps = self.libreta_ciclo_banner.findChildren(QFrame, "cicloSep")
        for i, sep in enumerate(seps):
            sep.setVisible(i + 1 < len(tiles))

    def _abrir_calendario_encargado(self) -> None:
        # Modo ultra-simple para el encargado: tres preguntas con botones grandes
        # (¿quién? → ¿qué pasó? → ¿cuándo?), sin combos ni configuración.
        from pos_uniformes.ui.dialogs.calendario_empleadas_dialog import (
            CalendarioEncargadoDialog,
        )

        dialog = CalendarioEncargadoDialog(self)
        dialog.exec()
        QTimer.singleShot(0, self.libreta_gate_input.setFocus)

    def _abrir_calendario_libreta(self) -> None:
        """Calendario de descansos/faltas/pagos; la empleada ve el suyo y el
        dueño gestiona el de todas."""
        if not self._libreta_code:
            return
        from pos_uniformes.ui.dialogs.calendario_empleadas_dialog import (
            CalendarioEmpleadasDialog,
        )

        dialog = CalendarioEmpleadasDialog(
            self,
            employee_code=self._libreta_code,
            employee_name=self._libreta_code,
            is_owner=self._libreta_is_owner,
        )
        dialog.exec()

    def _set_libreta_periodo(self, periodo: str) -> None:
        self._libreta_pagina = 0
        if (
            periodo == "ciclo"
            and self._libreta_is_owner
            and not self._libreta_emp_filtro
        ):
            # El ciclo es POR empleada: el dueño primero elige a quién.
            QMessageBox.information(
                self,
                "Elige empleada",
                "Primero elige a la empleada (clic en su nombre en el ranking)\n"
                "y luego 'Su ciclo' te muestra lo que va desde su último pago.",
            )
            self._sync_libreta_filtros()  # el botón no se queda prendido
            return
        self._libreta_periodo = periodo
        self._sync_libreta_filtros()
        self._refresh_libreta_view()

    def _set_libreta_tipo_filtro(self, filtro: str) -> None:
        self._libreta_pagina = 0
        self._libreta_tipo_filtro = filtro
        self._sync_libreta_filtros()
        self._refresh_libreta_view()

    def _pintar_equipo_libreta(self, por_empleada: list) -> None:
        """Una tarjeta por empleada: su nombre, sus comisiones en grande y lo
        que hizo. Tocarla deja solo sus movimientos; la elegida se abre y
        ofrece «Ver su ciclo» (lo que lleva desde su último pago) ahí mismo.

        Antes era una lista de renglones largos y «Su ciclo» era un botón de
        la barra que regañaba si no se había elegido a nadie."""
        ly = self.libreta_equipo_ly
        while ly.count():
            w = ly.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._libreta_equipo_cards = {}
        # Cómo se llama cada quien, tal como viene en sus movimientos: el
        # letrero del filtro y el título del ciclo lo dicen con nombre.
        self._libreta_nombres_equipo = {
            **getattr(self, "_libreta_nombres_equipo", {}),
            **{r.employee_code: _nombre_de(r.employee_name or r.employee_code, corto=True) for r in por_empleada},
        }
        if not por_empleada:
            vacio = QLabel("Nadie ha vendido en estas fechas.")
            vacio.setObjectName("libretaMovVacio")
            vacio.setWordWrap(True)
            ly.addWidget(vacio)
            return
        maximo = max((r.comisiones for r in por_empleada), default=0)
        for r in por_empleada:
            elegida = r.employee_code == self._libreta_emp_filtro
            card = _TarjetaEmpleada()
            card.setObjectName("libretaEmpCard")
            card.setProperty("elegida", "true" if elegida else "false")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setToolTip("Toca para quitar el filtro" if elegida else "Toca para ver solo sus movimientos")
            card.clicked.connect(lambda c=r.employee_code: self._libreta_elegir_empleada(c))
            v = QVBoxLayout(card)
            v.setContentsMargins(14, 10, 14, 10)
            v.setSpacing(4)
            fila = QHBoxLayout()
            fila.setSpacing(8)
            textos = QVBoxLayout()
            textos.setSpacing(0)
            nombre = QLabel(_nombre_de(r.employee_name or r.employee_code, corto=True))
            nombre.setObjectName("libretaEmpNombre")
            sub = QLabel(
                f"{r.operaciones} operaci{'ón' if r.operaciones == 1 else 'ones'} · "
                f"{r.piezas} pieza{'' if r.piezas == 1 else 's'} · ${r.monto_total:,.0f}"
            )
            sub.setObjectName("libretaEmpSub")
            textos.addWidget(nombre)
            textos.addWidget(sub)
            fila.addLayout(textos, 1)
            numero = QLabel(str(r.comisiones))
            numero.setObjectName("libretaEmpNumero")
            numero.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            numero.setToolTip("Comisiones en estas fechas")
            fila.addWidget(numero)
            v.addLayout(fila)
            # Barrita: cuánto lleva frente a la que más lleva.
            barra = QProgressBar()
            barra.setObjectName("libretaEmpBarra")
            barra.setTextVisible(False)
            barra.setFixedHeight(5)
            barra.setRange(0, max(maximo, 1))
            barra.setValue(r.comisiones)
            v.addWidget(barra)
            if elegida:
                en_ciclo = self._libreta_periodo == "ciclo"
                acciones = QHBoxLayout()
                acciones.setSpacing(6)
                ciclo = QPushButton("✓ Viendo su ciclo" if en_ciclo else "🗓 Ver su ciclo")
                ciclo.setObjectName("libretaEmpCiclo")
                ciclo.setCheckable(True)
                ciclo.setChecked(en_ciclo)
                ciclo.setAutoDefault(False)
                ciclo.setToolTip("Lo que lleva desde su último pago: lo que se le va a pagar")
                ciclo.clicked.connect(lambda _c=False: self._libreta_alternar_ciclo())
                quitar = QPushButton("✕ Ver a todas")
                quitar.setObjectName("libretaEmpQuitar")
                quitar.setAutoDefault(False)
                quitar.clicked.connect(lambda _c=False, c=r.employee_code: self._libreta_elegir_empleada(c))
                acciones.addWidget(ciclo, 1)
                acciones.addWidget(quitar)
                v.addLayout(acciones)
                card.boton_ciclo = ciclo
            for hijo in (nombre, sub, numero, barra):
                hijo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            ly.addWidget(card)
            self._libreta_equipo_cards[r.employee_code] = card

    def _libreta_nombre_de_equipo(self, code: str | None) -> str:
        if not code:
            return ""
        return getattr(self, "_libreta_nombres_equipo", {}).get(code) or _nombre_de(code, corto=True)

    def _libreta_alternar_ciclo(self) -> None:
        """«Ver su ciclo» en la tarjeta de la empleada elegida; otra vez = volver a hoy."""
        self._set_libreta_periodo("hoy" if self._libreta_periodo == "ciclo" else "ciclo")

    def _libreta_elegir_empleada(self, code: str) -> None:
        """Tocar la tarjeta de una empleada = ver solo lo suyo; otra vez = todas."""
        self._libreta_emp_filtro = None if self._libreta_emp_filtro == code else code
        self._libreta_pagina = 0
        if self._libreta_emp_filtro is None and self._libreta_periodo == "ciclo":
            self._libreta_periodo = "hoy"  # el ciclo era DE esa empleada
        self._sync_libreta_filtros()
        self._refresh_libreta_view()

    def _on_libreta_ranking_click(self, item) -> None:
        """Clic en una empleada del ranking = filtrar sus movimientos;
        clic en la misma otra vez = quitar el filtro."""
        idx = self.libreta_ranking_list.row(item)
        if idx < 0 or idx >= len(self._libreta_ranking_codes):
            return
        code = self._libreta_ranking_codes[idx]
        self._libreta_emp_filtro = None if self._libreta_emp_filtro == code else code
        self._libreta_pagina = 0
        if self._libreta_emp_filtro is None and self._libreta_periodo == "ciclo":
            self._libreta_periodo = "hoy"  # el ciclo era DE esa empleada
        self._sync_libreta_filtros()
        self._refresh_libreta_view()

    def _sync_libreta_filtros(self) -> None:
        """Refleja periodo/filtros en los botones y etiquetas."""
        self._acomodar_periodos_libreta()
        for key, button in self._libreta_periodo_buttons.items():
            button.setChecked(key == self._libreta_periodo)
        self.libreta_rango_button.setChecked(self._libreta_periodo == "rango")
        if self._libreta_periodo == "rango" and (
            self.libreta_rango_desde.date() != self.libreta_rango_hasta.date()
            and not self._libreta_es_mes()
        ):
            # Un rango a mano: que se vea de dónde sale. Un solo día o el mes
            # se entienden con la barra de fecha y no abren nada.
            self.libreta_opciones_button.setChecked(True)
        self._pintar_fecha_libreta()
        for key, button in self._libreta_tipo_buttons.items():
            button.setChecked(key == self._libreta_tipo_filtro)
        if self._libreta_emp_filtro:
            self.libreta_filtro_emp_label.setText(
                f"Solo lo de {self._libreta_nombre_de_equipo(self._libreta_emp_filtro)}"
            )
            self.libreta_filtro_emp_label.setVisible(True)
        else:
            self.libreta_filtro_emp_label.setVisible(False)

    def _acomodar_periodos_libreta(self) -> None:
        """Hoy / Semana / Ciclo van en la barra de fecha para el dueño y en la
        cabecera para la empleada (que no tiene barra): un solo juego de
        botones, cambiado de lugar según quién entró."""
        es_dueno = bool(getattr(self, "_libreta_is_owner", False))
        destino = "barra" if es_dueno else "cabecera"
        # Lo de caja solo existe para el dueño.
        self.libreta_caja_menu_button.setVisible(es_dueno)
        self.libreta_print_button.setVisible(es_dueno)
        self.libreta_semana_button.setVisible(es_dueno)
        # El ciclo es de UNA empleada: para el dueño vive en la tarjeta de la
        # que elija (columna Equipo), no como botón suelto de la barra. Para
        # ella sigue siendo su botón «Mi ciclo».
        self.libreta_ciclo_button.setVisible(not es_dueno)
        if getattr(self, "_libreta_periodos_en", "cabecera") == destino:
            return
        self._libreta_periodos_en = destino
        botones = [self._libreta_periodo_buttons[k] for k in ("hoy", "semana", "semana_pasada")]
        for b in botones:
            self._libreta_header_ly.removeWidget(b)
            self._libreta_fecha_ly.removeWidget(b)
        if destino == "barra":
            for n, b in enumerate(botones):
                self._libreta_fecha_ly.insertWidget(self._libreta_fecha_periodos_en + n, b)
        else:
            en = self._libreta_header_ly.indexOf(self.libreta_ciclo_button)
            for n, b in enumerate(botones):
                self._libreta_header_ly.insertWidget(en + n, b)   # justo antes de «Mi ciclo»

    def _libreta_fechas_mostradas(self):
        """(desde, hasta) en días de calendario de lo que se ve, o None en «ciclo»."""
        from datetime import timedelta as _td

        hoy = datetime.now().date()
        periodo = self._libreta_periodo
        if periodo == "hoy":
            return hoy, hoy
        if periodo == "rango":
            desde = self.libreta_rango_desde.date().toPyDate()
            hasta = self.libreta_rango_hasta.date().toPyDate()
            return (desde, hasta) if desde <= hasta else (hasta, desde)
        if periodo in ("semana", "semana_pasada"):
            lunes = hoy - _td(days=hoy.weekday() + (7 if periodo == "semana_pasada" else 0))
            return lunes, lunes + _td(days=6)
        return None

    def _libreta_es_mes(self) -> bool:
        """¿El rango elegido es un mes de calendario (entero, o lo que va del actual)?"""
        import calendar as _cal

        if self._libreta_periodo != "rango":
            return False
        desde = self.libreta_rango_desde.date().toPyDate()
        hasta = self.libreta_rango_hasta.date().toPyDate()
        if desde.day != 1 or (desde.year, desde.month) != (hasta.year, hasta.month):
            return False
        ultimo = _cal.monthrange(desde.year, desde.month)[1]
        return hasta.day == ultimo or hasta == datetime.now().date()

    def _libreta_ver_fechas(self, desde, hasta, *, es_mes: bool = False) -> None:
        """Enseña esos días. Si es solo hoy, vuelve a «Hoy» (que arranca en el
        último corte, no a medianoche), salvo que se pida el mes: el día 1 el
        mes que va también es solo hoy, y debe seguir siendo «Mes» para que
        las flechas vayan de mes en mes (2026-12-01)."""
        hoy = datetime.now().date()
        if desde == hasta == hoy and not es_mes:
            self._set_libreta_periodo("hoy")
            return
        self.libreta_rango_desde.setDate(QDate(desde.year, desde.month, desde.day))
        self.libreta_rango_hasta.setDate(QDate(hasta.year, hasta.month, hasta.day))
        self._set_libreta_periodo("rango")

    def _libreta_ver_mes(self) -> None:
        hoy = datetime.now().date()
        self._libreta_ver_fechas(hoy.replace(day=1), hoy, es_mes=True)

    def _libreta_mover_fecha(self, sentido: int) -> None:
        """◀ ▶: un día si se ve un día; la semana o el mes entero si se ve eso."""
        import calendar as _cal
        from datetime import timedelta as _td

        fechas = self._libreta_fechas_mostradas()
        if fechas is None:
            return
        desde, hasta = fechas
        hoy = datetime.now().date()
        es_mes = self._libreta_es_mes()
        if es_mes:
            mes = desde.month - 1 + sentido
            anio, mes = desde.year + mes // 12, mes % 12 + 1
            desde = desde.replace(year=anio, month=mes, day=1)
            hasta = desde.replace(day=_cal.monthrange(anio, mes)[1])
        else:
            paso = _td(days=((hasta - desde).days + 1) * sentido)
            desde, hasta = desde + paso, hasta + paso
        if desde > hoy:
            return          # el futuro no tiene ventas
        if es_mes:
            self._libreta_ver_fechas(desde, min(hasta, hoy), es_mes=True)
        else:
            self._libreta_ver_fechas(desde, hasta)

    def _libreta_texto_fecha(self) -> str:
        from datetime import timedelta as _td

        dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
        meses = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
        meses_largo = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                       "septiembre", "octubre", "noviembre", "diciembre")
        fechas = self._libreta_fechas_mostradas()
        if fechas is None:
            return f"El ciclo de {self._libreta_nombre_de_equipo(self._libreta_emp_filtro) or 'la empleada'}"
        desde, hasta = fechas
        hoy = datetime.now().date()
        if self._libreta_es_mes():
            # Antes que «un solo día»: el día 1, el mes que va es un solo día.
            return f"{meses_largo[desde.month - 1].capitalize()} {desde.year}"
        if desde == hasta:
            corto = f"{dias[desde.weekday()]} {desde.day} de {meses[desde.month - 1]}"
            if desde == hoy:
                return f"Hoy · {corto}"
            if desde == hoy - _td(days=1):
                return f"Ayer · {corto}"
            return f"{dias[desde.weekday()].capitalize()} {desde.day} de {meses_largo[desde.month - 1]}"
        if desde.month == hasta.month:
            return f"Del {desde.day} al {hasta.day} de {meses[hasta.month - 1]}"
        return f"Del {desde.day} de {meses[desde.month - 1]} al {hasta.day} de {meses[hasta.month - 1]}"

    def _pintar_fecha_libreta(self) -> None:
        """El título de la barra de fecha y qué flechas sirven ahora."""
        titulo = getattr(self, "libreta_dia_label", None)
        if titulo is None:
            return
        titulo.setText(self._libreta_texto_fecha())
        fechas = self._libreta_fechas_mostradas()
        hoy = datetime.now().date()
        self.libreta_dia_prev.setEnabled(fechas is not None)
        self.libreta_dia_next.setEnabled(fechas is not None and fechas[1] < hoy)
        es_mes = self._libreta_es_mes()
        self.libreta_mes_button.setChecked(es_mes)
        # Viendo un solo día, la columna Fecha repetiría lo que dice el título.
        # El mes la conserva aunque el día 1 tenga un solo día.
        self.libreta_table.setColumnHidden(
            0, fechas is not None and fechas[0] == fechas[1] and not es_mes
        )

    def _libreta_elegir_dia(self) -> None:
        """Tocar la fecha abre un calendario: el día que se toque es el que se ve."""
        from PyQt6.QtWidgets import QCalendarWidget

        fechas = self._libreta_fechas_mostradas()
        hoy = datetime.now().date()
        inicial = fechas[1] if fechas else hoy
        dlg = QDialog(self)
        dlg.setWindowTitle("¿Qué día quieres ver?")
        dlg.setStyleSheet("QDialog { background: #f4ede2; }")
        ly = QVBoxLayout(dlg)
        ly.setContentsMargins(16, 14, 16, 14)
        cal = QCalendarWidget()
        cal.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        cal.setMaximumDate(QDate(hoy.year, hoy.month, hoy.day))
        cal.setSelectedDate(QDate(min(inicial, hoy).year, min(inicial, hoy).month, min(inicial, hoy).day))
        cal.setMinimumSize(420, 340)
        cal.setStyleSheet(
            "QCalendarWidget QAbstractItemView { font-size: 16px; }"
            "QCalendarWidget QWidget { background: #ffffff; color: #2c2a27; }"
        )
        ly.addWidget(cal)
        elegido = {}

        def _tomar(qd: QDate) -> None:
            elegido["dia"] = qd.toPyDate()
            dlg.accept()

        cal.clicked.connect(_tomar)
        self._libreta_dia_dialog = dlg          # para las pruebas
        self._libreta_dia_calendario = cal
        if dlg.exec() == QDialog.DialogCode.Accepted and "dia" in elegido:
            self._libreta_ver_fechas(elegido["dia"], elegido["dia"])

    def _datos_nivel_libreta(self, session):
        """E6: su avance de descuento (AvanceEmpleada); sin el dato, None."""
        try:
            from pos_uniformes.services.nomina import incentivo_empleada_service as inc

            return inc.avance(session, self._libreta_code)
        except Exception:  # noqa: BLE001
            logger.warning("Libreta: no se pudo leer el nivel de descuento", exc_info=True)
            session.rollback()
            return None

    def _libreta_descuento_empleadas(self) -> None:
        """E6: el dueño ajusta niveles y tope (menú Caja)."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.descuento_empleadas_dialog import abrir_descuento_empleadas

        if abrir_descuento_empleadas(self):
            self._set_status("Niveles de descuento de empleadas guardados.")

    def _libreta_pedir_meta(self) -> None:
        """La meta semanal, desde el menú Caja (antes vivía en «Más opciones»)."""
        if not self._libreta_is_owner:
            return
        from PyQt6.QtWidgets import QInputDialog

        valor, ok = QInputDialog.getInt(
            self, "Meta semanal", "Comisiones por semana para cada empleada (0 = sin meta):",
            int(self.libreta_meta_spin.value()), 0, 9999,
        )
        if not ok:
            return
        self.libreta_meta_spin.setValue(valor)
        self._guardar_meta_libreta()

    def _libreta_ventana_actual(self):
        """(desde, hasta) según el periodo elegido."""
        from pos_uniformes.services.libreta.libreta_service import (
            ventana_rango,
            ventana_semana,
            ventana_semana_anterior,
        )

        if self._libreta_periodo == "ciclo":
            return self._ventana_ciclo_actual()
        if self._libreta_periodo == "semana_pasada":
            return ventana_semana_anterior()
        if self._libreta_periodo == "rango":
            return ventana_rango(
                self.libreta_rango_desde.date().toPyDate(),
                self.libreta_rango_hasta.date().toPyDate(),
            )
        # "hoy" y "semana" comparten ventana de semana (hoy se filtra en
        # memoria; la meta semanal necesita la semana completa).
        return ventana_semana()

    def _libreta_ventana_mostrada(self):
        """El rango que de verdad se está viendo.

        Ojo: "hoy" consulta la SEMANA y filtra en memoria, así que para todo
        lo que dependa del periodo mostrado (los ajustes del corte, por
        ejemplo) hay que usar este rango y no el de la consulta."""
        if self._libreta_periodo == "hoy":
            from datetime import datetime as _dt, time as _t, timedelta as _td

            if getattr(self, "_libreta_inicio_corte", None) is not None:
                # Justo DESPUÉS del corte: el ajuste de ese corte es del
                # periodo que cerró, no del que se está viendo.
                return self._libreta_inicio_corte + _td(microseconds=1), _dt.now().astimezone() + _td(days=1)
            inicio = _dt.combine(_dt.now().date(), _t.min).astimezone()
            return inicio, inicio + _td(days=1)
        return self._libreta_ventana_actual()

    def _ventana_ciclo_actual(self):
        """Ventana "desde el último pago" de la empleada en contexto:
        la propia en modo empleada; la filtrada en el ranking, para el dueño."""
        from pos_uniformes.services.libreta.libreta_service import ventana_ciclo, ventana_semana

        code = (
            self._libreta_emp_filtro if self._libreta_is_owner else self._libreta_code
        )
        if not code:
            return ventana_semana()
        try:
            from pos_uniformes.services.nomina.calendario_empleadas_service import (
                cargar_horario,
            )

            with get_session() as session:
                horario = cargar_horario(session, code)
            return ventana_ciclo(horario.fecha_ultimo_pago)
        except Exception:  # noqa: BLE001 — sin conexión: mejor semana que nada
            logger.exception("Libreta: no se pudo cargar el ciclo de %s", code)
            return ventana_semana()

    def _libreta_periodo_texto(self) -> str:
        if self._libreta_periodo == "ciclo":
            return (
                f"desde el último pago de {self._libreta_emp_filtro}"
                if self._libreta_is_owner
                else "desde tu último pago"
            )
        if self._libreta_periodo == "semana":
            return "esta semana"
        if self._libreta_periodo == "semana_pasada":
            return "la semana pasada"
        if self._libreta_periodo == "rango":
            desde = self.libreta_rango_desde.date().toPyDate().strftime("%d/%m")
            hasta = self.libreta_rango_hasta.date().toPyDate().strftime("%d/%m")
            return f"del {desde} al {hasta}"
        from pos_uniformes.services.libreta.libreta_service import etiqueta_desde_el_corte

        return etiqueta_desde_el_corte(getattr(self, "_libreta_inicio_corte", None))

    def _refresh_libreta_view(self) -> None:
        if not self._libreta_code:
            return
        from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

        # 2026-12-16 (revisión de optimización): primero se pregunta si la PC
        # principal está; antes se leían el préstamo y el descanso sin saberlo
        # y, con la PC apagada, cada uno esperaba su conexión: la Libreta se
        # quedaba congelada unos 2.5 s cada vez que se abría. Sin base, los
        # botones se esconden igual que cuando esa lectura fallaba.
        en_linea = probe_database_host(0.5)
        # El botón de préstamo es parte de lo que ella ve: se refresca al
        # pintar la Libreta, no al validar el gafete.
        self._libreta_prestamo_refrescar(sin_base=not en_linea)
        self._libreta_descanso_refrescar(sin_base=not en_linea)
        from pos_uniformes.services.libreta import libreta_local_queue_service as libreta_cola
        from pos_uniformes.services.libreta.libreta_service import (
            desde_el_corte,
            filtrar_operaciones,
            listar_operaciones,
        )
        # La ventana depende del periodo; "hoy" y "semana" comparten la de la
        # semana (hoy se filtra en memoria; la meta la necesita completa).
        desde, hasta = self._libreta_ventana_actual()
        employee_filter = None if self._libreta_is_owner else self._libreta_code

        week_rows: list = []
        self._libreta_a_cuenta = {}   # se vuelve a leer en cada pintada
        fuente_db = False
        ciclo_texto: str | None = None
        nivel_avance = None
        afluencia_filas: list = []
        pendientes: list = []
        if en_linea:
            try:
                with get_session() as session:
                    # Fold: lo pendiente local se sube antes de consultar.
                    try:
                        libreta_cola.drenar_pendientes(session)
                    except Exception:  # noqa: BLE001
                        session.rollback()
                    try:
                        libreta_cola.drenar_cortes(session)
                    except Exception:  # noqa: BLE001
                        session.rollback()
                    try:
                        from pos_uniformes.services import demanda_service

                        demanda_service.drenar(session)
                    except Exception:  # noqa: BLE001
                        session.rollback()
                    consulta_desde = desde
                    if self._libreta_periodo == "hoy":
                        try:
                            from pos_uniformes.services.cortes.corte_caja_service import inicio_periodo

                            from pos_uniformes.services.libreta.libreta_service import hora_local

                            self._libreta_inicio_corte = hora_local(inicio_periodo(session))
                        except Exception:  # noqa: BLE001 — sin el dato, el día de calendario
                            session.rollback()
                        # Un corte del domingo deja ventas en la semana pasada:
                        # la consulta tiene que alcanzarlas.
                        if getattr(self, "_libreta_inicio_corte", None) is not None and self._libreta_inicio_corte < desde:
                            consulta_desde = self._libreta_inicio_corte
                    week_rows = listar_operaciones(
                        session, desde=consulta_desde, hasta=hasta, employee_code=employee_filter
                    )
                    if not self._libreta_is_owner:
                        ciclo_texto = self._datos_ciclo_libreta(session)
                        nivel_avance = self._datos_nivel_libreta(session)
                    else:
                        afluencia_filas = self._cargar_afluencia_libreta(session, desde, hasta)
                        pendientes = self._cargar_pendientes_libreta(session)
                        # Lo que el dueño cambió en sus cortes manda también
                        # aquí, pero solo lo del periodo QUE SE VE.
                        from pos_uniformes.services.cortes.corte_caja_service import ajustes_en_rango

                        self._libreta_ajuste = ajustes_en_rango(session, *self._libreta_ventana_mostrada())
                        self._libreta_a_cuenta = self._compras_a_cuenta_libreta(session, week_rows)
                fuente_db = True
            except Exception:  # noqa: BLE001
                logger.exception("Libreta: fallo la consulta a la base")
        self.libreta_ciclo_banner.setVisible(bool(ciclo_texto))
        if ciclo_texto:
            self._pintar_ciclo_libreta(ciclo_texto)
        self.libreta_nivel_tarjeta.mostrar(nivel_avance)

        if not fuente_db:
            week_rows = self._libreta_rows_locales(desde, hasta, employee_filter)
        self.libreta_status_label.setVisible(not fuente_db)
        self.libreta_status_label.setText(
            "Sin conexion con la PC principal: mostrando solo lo registrado en esta terminal."
        )

        pendientes = len(libreta_cola.pendientes())
        atoradas = len(libreta_cola.atoradas())
        rescatados = libreta_cola.archivos_rescatados()
        self.libreta_pendientes_label.setVisible(pendientes > 0 or bool(rescatados))
        texto_pendientes = f"{pendientes} registro(s) de esta terminal aun sin subir al servidor."
        if rescatados:
            # Un archivo de pendientes dañado se aparta (no se borra): mientras
            # siga ahí, se dice. Lo quita Daniel cuando lo revise.
            texto_pendientes += (
                f" ⚠️ {len(rescatados)} archivo(s) de pendientes dañado(s) apartado(s) "
                f"({', '.join(rescatados)}). Avísale a Daniel; no lo borres."
            )
        if atoradas:
            # Ya no se calla: una venta que no sube tras varios intentos se dice
            # aquí y a Daniel le llega por Telegram (2026-10-15).
            texto_pendientes += (
                f" ⚠️ {atoradas} no se ha(n) podido subir después de varios intentos; "
                "ya se le avisó a Daniel. Siguen guardadas aquí."
            )
        self.libreta_pendientes_label.setText(texto_pendientes)

        # La meta semanal solo aplica viendo la semana en curso.
        if self._libreta_periodo in ("hoy", "semana"):
            # Solo esta semana: la consulta de «Hoy» pudo traer lo de antes del
            # lunes (un corte del domingo), y eso no cuenta para la meta.
            self._actualizar_meta_libreta([
                r for r in week_rows if r.created_at is None or r.created_at.astimezone() >= desde
            ])
        else:
            self.libreta_meta_bar.setVisible(False)

        rows = (
            desde_el_corte(week_rows, getattr(self, "_libreta_inicio_corte", None))
            if self._libreta_periodo == "hoy"
            else week_rows
        )

        # Filtros del dueño: tipo/tarjeta afectan todo; el ranking se pinta
        # SIN el filtro de empleada (funciona como selector).
        ranking_rows = rows
        if self._libreta_is_owner:
            ranking_rows = filtrar_operaciones(
                rows,
                tipo=(
                    self._libreta_tipo_filtro
                    if self._libreta_tipo_filtro in ("venta", "apartado", "abono")
                    else None
                ),
                solo_tarjeta=self._libreta_tipo_filtro == "tarjeta",
            )
            rows = filtrar_operaciones(
                ranking_rows, employee_code=self._libreta_emp_filtro
            )
        self._pintar_libreta(rows, ranking_rows=ranking_rows)
        self._pintar_afluencia_libreta(afluencia_filas)
        self._pintar_pendientes_libreta(pendientes)

    @staticmethod
    def _cargar_pendientes_libreta(session) -> list:
        try:
            from pos_uniformes.services.pendientes_service import pendientes_del_dia

            return pendientes_del_dia(session)
        except Exception:  # noqa: BLE001
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en _cargar_pendientes_libreta", exc_info=True)
                pass
            return []

    def _pintar_pendientes_libreta(self, pendientes: list) -> None:
        """Una fila por pendiente con su botón de acción. Oculto si no hay nada."""
        from pos_uniformes.services.pendientes_service import (
            DESCANSO_HOY,
            PAGO_ATRASADO,
            PAGO_HOY,
            POSIBLE_FALTA,
            SIN_HORARIO,
        )

        while self.libreta_pendientes_ly.count():
            item = self.libreta_pendientes_ly.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not getattr(self, "_libreta_is_owner", False):
            pendientes = []
        visible = bool(pendientes)
        if getattr(self, "_libreta_secciones", None):
            self._seccion_libreta("pendientes", visible=visible)
        else:
            self.libreta_pendientes_seccion.setVisible(visible)
            self.libreta_pendientes_box.setVisible(visible)
        if not visible:
            return
        iconos = {PAGO_ATRASADO: "❗", PAGO_HOY: "💵", POSIBLE_FALTA: "❓", SIN_HORARIO: "⚙️", DESCANSO_HOY: "🛌"}
        for p in pendientes:
            fila = QWidget()
            fila_ly = QHBoxLayout()
            fila_ly.setContentsMargins(0, 0, 0, 0)
            fila_ly.setSpacing(8)
            texto = QLabel(f"{iconos.get(p.tipo, '•')} {p.texto}")
            texto.setWordWrap(True)
            texto.setObjectName("libretaPendiente")
            fila_ly.addWidget(texto, 1)
            if p.tipo in (PAGO_HOY, PAGO_ATRASADO):
                btn = QPushButton("💵 Ya le pagué")
                btn.clicked.connect(lambda _c=False, code=p.employee_code, nombre=p.employee_name: self._pagar_pendiente(code, nombre))
                fila_ly.addWidget(btn)
            elif p.tipo == POSIBLE_FALTA:
                btn_falta = QPushButton("🚫 Faltó")
                btn_falta.clicked.connect(lambda _c=False, code=p.employee_code: self._marcar_pendiente(code, "falta"))
                fila_ly.addWidget(btn_falta)
                btn_desc = QPushButton("🛌 Descansó")
                btn_desc.clicked.connect(lambda _c=False, code=p.employee_code: self._marcar_pendiente(code, "descanso"))
                fila_ly.addWidget(btn_desc)
            elif p.tipo == SIN_HORARIO:
                btn = QPushButton("📅 Configurar")
                btn.clicked.connect(lambda _c=False, code=p.employee_code, nombre=p.employee_name: self._configurar_pendiente(code, nombre))
                fila_ly.addWidget(btn)
            for b in fila.findChildren(QPushButton):
                b.setObjectName("secondaryButton")
                b.setAutoDefault(False)
            fila.setLayout(fila_ly)
            self.libreta_pendientes_ly.addWidget(fila)

    def _pagar_pendiente(self, code: str, nombre: str) -> None:
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.corte_caja_dialog import confirmar_pago

        pago = confirmar_pago(self, employee_code=code, employee_name=nombre, creado_por=str(self._libreta_code or ""))
        if pago is not None:
            self._set_status(f"Pago registrado a {nombre.split()[0]}: ${Decimal(pago.total):,.2f}")
            self._refresh_libreta_view()

    def _marcar_pendiente(self, code: str, tipo: str) -> None:
        from datetime import date as _date

        from pos_uniformes.services.nomina.calendario_empleadas_service import marcar_dia

        try:
            with get_session() as session:
                marcar_dia(
                    session, code, _date.today(), tipo,
                    nota=f"apuntado por {self._libreta_code or ''} desde Pendientes",
                    actor=self._libreta_code or "", origen="kiosko",
                )
        except Exception:  # noqa: BLE001
            logger.exception("Pendientes: no se pudo marcar %s", tipo)
            self._set_status("No se pudo guardar. Inténtalo otra vez.")
            return
        self._set_status(("Falta" if tipo == "falta" else "Descanso") + " apuntado para hoy.")
        self._refresh_libreta_view()

    def _configurar_pendiente(self, code: str, nombre: str) -> None:
        from pos_uniformes.ui.dialogs.calendario_empleadas_dialog import CalendarioEmpleadasDialog

        CalendarioEmpleadasDialog(self, employee_code=code, employee_name=nombre, is_owner=True).exec()
        self._refresh_libreta_view()

    @staticmethod
    def _cargar_afluencia_libreta(session, desde, hasta) -> list:
        """Filas afluencia-vs-ventas del periodo; [] si la tabla no existe o falla."""
        try:
            from pos_uniformes.services.camaras.afluencia_service import resumen_afluencia

            return resumen_afluencia(session, desde=desde, hasta=hasta)
        except Exception:  # noqa: BLE001
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en _cargar_afluencia_libreta", exc_info=True)
                pass
            return []

    def _aplicar_seccion_libreta(self, key: str) -> None:
        """Cuerpo visible = encabezado visible y sección abierta."""
        sec = getattr(self, "_libreta_secciones", {}).get(key)
        if not sec:
            return
        header = sec["header"]
        abierta = header.isChecked()
        flecha = "▾" if abierta else "▸"
        header.setText(f"{flecha}  {sec['titulo']}")
        visible = (sec.get("sin_encabezado") or not header.isHidden()) and abierta
        for w in sec["cuerpo"]:
            w.setVisible(visible)
        self._sync_libreta_pestanas()

    def _libreta_ver_pestana(self, clave: str) -> None:
        self._libreta_pestana = clave
        self._sync_libreta_pestanas()

    def _sync_libreta_pestanas(self) -> None:
        """Qué pestaña se ve, y cuáles tienen algo que enseñar ahora."""
        pestanas = getattr(self, "_libreta_pestanas", None)
        if not pestanas or not hasattr(self, "libreta_afluencia_seccion"):
            return
        hay_dia = not self.libreta_daily_seccion.isHidden()
        hay_afluencia = not self.libreta_afluencia_seccion.isHidden()
        pestanas["dia"][0].setEnabled(hay_dia)
        vacio = getattr(self, "libreta_afluencia_vacio", None)
        if vacio is not None:
            vacio.setVisible(not hay_afluencia)
        if self._libreta_pestana == "dia" and not hay_dia:
            self._libreta_pestana = "movimientos"     # «Por día» no existe viendo un solo día
        for clave, (chip, pagina) in pestanas.items():
            chip.setChecked(clave == self._libreta_pestana)
            pagina.setVisible(clave == self._libreta_pestana)

    def _seccion_libreta(self, key: str, *, visible: bool, titulo: str | None = None, abierta: bool | None = None) -> None:
        """Muestra/oculta una sección plegable (y opcionalmente la abre/cierra o retitula)."""
        sec = getattr(self, "_libreta_secciones", {}).get(key)
        if not sec:
            return
        if titulo is not None:
            sec["titulo"] = titulo
        header = sec["header"]
        header.setVisible(visible)
        if abierta is not None and header.isChecked() != abierta:
            header.setChecked(abierta)  # dispara _aplicar_seccion_libreta
        else:
            self._aplicar_seccion_libreta(key)

    def _libreta_prestamo_refrescar(self, *, sin_base: bool = False) -> None:
        """El botón solo para quien entró con su gafete, y con su estado.

        Si ya pidió uno, no se le ofrece otra vez: se le dice en qué va.
        `sin_base`: ya se sabe que la PC principal no está; se esconde sin
        intentar leer (como cuando la lectura falla)."""
        boton = getattr(self, "libreta_prestamo_button", None)
        aviso = getattr(self, "libreta_prestamo_aviso", None)
        if boton is None or aviso is None:
            return
        code = self._libreta_code
        es_dueno = str(code or "").upper() == "VEND-1"
        if not code or es_dueno or sin_base:
            boton.setVisible(False)
            aviso.setVisible(False)
            return
        try:
            from pos_uniformes.services.nomina import prestamos_service as pr

            from pos_uniformes.services.nomina import compra_a_cuenta_service as cac

            with get_session() as session:
                # Una sola lectura de sus préstamos para las tres cosas
                # (2026-12-16; antes eran tres consultas a la misma tabla).
                estado = pr.estado_para_libreta(session, code)
                # La compra a cuenta se reconoce por columna (2026-11-12).
                pendientes = [
                    (float(p.monto), str(p.motivo), cac.es_compra(p)) for p in estado.pendientes
                ]
                por_cobrar = estado.por_cobrar
                disponible = estado.disponible
                no_autorizadas = [float(p.monto) for p in cac.rechazadas_recientes(session, code)]
        except Exception:  # noqa: BLE001 — sin servidor, mejor no ofrecerlo
            logger.exception("Libreta: no se pudo leer el préstamo")
            boton.setVisible(False)
            aviso.setVisible(False)
            return

        # Puede tener varios (2026-10-26): se le dice en qué van y, si todavía
        # le cabe otro en el 70% de lo ganado, el botón se queda.
        partes = []
        for monto_p, motivo_p, es_compra_p in pendientes:
            if es_compra_p:
                # Compras a cuenta de su pago (2026-11-12): las autoriza Daniel.
                partes.append(f"🛍️ Tu compra a cuenta de ${monto_p:,.2f} espera que Daniel la autorice.")
            else:
                partes.append(f"💵 Pediste ${monto_p:,.2f} para «{motivo_p}». Daniel todavía no responde.")
        for monto_n in no_autorizadas:
            partes.append(f"❌ Daniel no autorizó tu compra a cuenta de ${monto_n:,.2f}: págala en caja.")
        if por_cobrar:
            partes.append(
                f"💵 Se te descontarán ${float(por_cobrar):,.2f} de tu pago (préstamos y compras a cuenta)."
            )
        aviso.setText("\n".join(partes))
        aviso.setVisible(bool(partes))
        boton.setVisible(disponible > 0 or not partes)

    def _libreta_pedir_prestamo(self) -> None:
        from pos_uniformes.services.nomina import prestamos_service as pr

        try:
            with get_session() as session:
                tope = pr.tope_para(session, self._libreta_code)
                disponible = pr.disponible_para(session, self._libreta_code)
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo calcular el tope del préstamo")
            QMessageBox.warning(
                self, "Sin conexión",
                "No se pudo consultar cuánto puedes pedir. Enciende la PC principal "
                "e intenta de nuevo.",
            )
            return
        if tope <= 0:
            QMessageBox.information(
                self, "Préstamo",
                "Todavía no llevas nada ganado en este ciclo, así que no hay de dónde "
                "descontarlo. Inténtalo más adelante.",
            )
            return
        if disponible <= 0:
            QMessageBox.information(
                self, "Préstamo",
                f"Con lo que ya tienes pedido o por descontar llegas al tope de hoy (${tope:,.2f}, "
                "el 70% de lo que llevas ganado). Cuando te paguen vuelve a subir.",
            )
            return

        datos = self._ask_prestamo(disponible)
        if datos is None:
            return

        try:
            with get_session() as session:
                prestamo = pr.pedir(
                    session,
                    employee_code=self._libreta_code,
                    nombre=_nombre_de(self._libreta_code),
                    monto=datos["monto"],
                    motivo=datos["motivo"],
                )
                session.commit()
                self._avisar_prestamo(session, prestamo)
        except pr.NoSePuede as exc:
            QMessageBox.information(self, "Préstamo", str(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo pedir el préstamo")
            QMessageBox.warning(
                self, "Sin conexión",
                "No se pudo mandar la solicitud. Enciende la PC principal e intenta de nuevo.",
            )
            return
        QMessageBox.information(
            self, "Listo",
            "Tu solicitud ya le llegó a Daniel.\n\nÉl la aprueba o la rechaza desde su celular.",
        )
        self._libreta_prestamo_refrescar()

    @staticmethod
    def _avisar_prestamo(session, prestamo) -> None:
        """Le llega a Daniel al instante; si no se puede, no se pierde: queda
        en la cola de alertas."""
        from pos_uniformes.services.telegram import telegram_prestamos_service as prs

        texto = prs.aviso_de_solicitud(prestamo, session=session)
        try:
            from pos_uniformes.services.telegram.telegram_service import enviar_mensaje

            # Con sus botones: se decide desde el aviso mismo, sin tener que
            # acordarse de /prestamos ni volver a buscar de quién era.
            enviar_mensaje(texto, botones=prs.botones_de(prestamo))
        except Exception:  # noqa: BLE001
            try:
                from pos_uniformes.services.alertas_service import encolar

                # La cola manda texto pelón (no lleva botones), así que ahí sí
                # se dice cómo contestar: es el camino de cuando no hubo señal.
                encolar(session, texto + "\n\nPara responder: /prestamos")
                session.commit()
            except Exception:  # noqa: BLE001
                logger.exception("Préstamo: no se pudo avisar")

    def _libreta_descanso_refrescar(self, *, sin_base: bool = False) -> None:
        """El botón solo para quien entró con su gafete, y con su estado.

        `sin_base`: ya se sabe que la PC principal no está; se esconde sin
        intentar leer (como cuando la lectura falla)."""
        boton = getattr(self, "libreta_descanso_button", None)
        aviso = getattr(self, "libreta_descanso_aviso", None)
        if boton is None or aviso is None:
            return
        code = self._libreta_code
        vac = getattr(self, "libreta_vacaciones_button", None)
        if not code or str(code).upper() == "VEND-1":
            boton.setVisible(False)
            aviso.setVisible(False)
            if vac is not None:
                # Daniel: el panel de vacaciones del equipo (solo él, 2026-10-12).
                # Mientras el módulo esté en construcción, ni él lo ve (2026-10-13).
                vac.setText("🏖️  Vacaciones del equipo")
                vac.setVisible(str(code or "").upper() == "VEND-1" and not _vacaciones_en_obra())
            return
        if sin_base:
            if vac is not None:
                vac.setVisible(False)
            boton.setVisible(False)
            aviso.setVisible(False)
            return
        if vac is not None:
            self._libreta_vacaciones_refrescar(vac, code)
        try:
            from pos_uniformes.services.nomina import descansos_service as ds

            with get_session() as session:
                pendiente = ds.pendiente_de(session, code)
                respuestas = [
                    (r.id, ds.texto_de_respuesta(r, code))
                    for r in ds.respuestas_sin_ver(session, code)
                ]
        except Exception:  # noqa: BLE001 — sin servidor, mejor no ofrecerlo
            logger.exception("Libreta: no se pudo leer la solicitud de descanso")
            boton.setVisible(False)
            aviso.setVisible(False)
            return

        self._libreta_descanso_respuestas = [rid for rid, _t in respuestas]
        # E4-C: lo que el dueño decidió de los clientes que ella propuso a un
        # programa sale en el mismo recuadro (su propia sesión: si falla, no
        # esconde lo de los descansos).
        from pos_uniformes.ui.helpers import libreta_programas_aviso

        programas = libreta_programas_aviso.respuestas(get_session, code)
        self._libreta_programa_respuestas = [mid for mid, _t in programas]
        respuestas = respuestas + programas
        etiqueta = getattr(self, "libreta_descanso_respuesta", None)
        visto = getattr(self, "libreta_descanso_visto_button", None)
        if etiqueta is not None and visto is not None:
            etiqueta.setText("\n\n".join(t for _rid, t in respuestas))
            etiqueta.setVisible(bool(respuestas))
            visto.setVisible(bool(respuestas))

        if pendiente is not None:
            boton.setVisible(False)
            aviso.setText(
                f"🛌 Pediste el {pendiente.fecha:%d/%m} para «{pendiente.motivo}». "
                "Daniel todavía no responde; si el día llega sin respuesta, se cierra sola."
            )
            aviso.setVisible(True)
            return
        boton.setVisible(True)
        aviso.setVisible(False)

    def _libreta_vacaciones_refrescar(self, boton, code) -> None:
        """El botón dice si hay una respuesta nueva de Daniel."""
        if _vacaciones_en_obra():
            boton.setVisible(False)
            return
        try:
            from pos_uniformes.services.nomina import vacaciones_service as vs

            with get_session() as session:
                abierto = vs.expediente(session, code).autoservicio
                nuevas = len(vs.respuestas_sin_ver(session, code)) if abierto else 0
        except Exception:  # noqa: BLE001 — sin servidor, no se ofrece
            boton.setVisible(False)
            return
        if not abierto:
            # Hasta que Daniel se lo abra, ella no ve nada de vacaciones.
            boton.setVisible(False)
            return
        boton.setText("🏖️  Mis vacaciones" + (f"  · {nuevas} respuesta nueva" if nuevas == 1 else
                                               f"  · {nuevas} respuestas nuevas" if nuevas else ""))
        boton.setVisible(True)

    def _libreta_abrir_vacaciones(self) -> None:
        if str(self._libreta_code or "").upper() == "VEND-1":
            from pos_uniformes.ui.dialogs.vacaciones_equipo_dialog import VacacionesEquipoDialog

            VacacionesEquipoDialog(self, session_factory=get_session, quien="VEND-1").exec()
            return
        from pos_uniformes.ui.dialogs.vacaciones_dialog import VacacionesDialog

        dlg = VacacionesDialog(
            self, employee_code=self._libreta_code, nombre=_nombre_de(self._libreta_code),
            session_factory=get_session,
        )
        dlg.exec()
        self._libreta_descanso_refrescar()

    def _libreta_descanso_visto(self) -> None:
        """Ya leyó las respuestas: no se le vuelven a enseñar."""
        from pos_uniformes.services.nomina import descansos_service as ds

        code = self._libreta_code
        try:
            with get_session() as session:
                for rid in getattr(self, "_libreta_descanso_respuestas", []):
                    ds.marcar_vista(session, rid, code)
                session.commit()
        except Exception:  # noqa: BLE001 — se le vuelve a enseñar la próxima vez
            logger.exception("Libreta: no se pudo marcar la respuesta como vista")
        from pos_uniformes.ui.helpers import libreta_programas_aviso

        libreta_programas_aviso.marcar_vistas(get_session, getattr(self, "_libreta_programa_respuestas", []), code)
        self._libreta_descanso_refrescar()

    def _libreta_pedir_descanso(self) -> None:
        from pos_uniformes.services.nomina import descansos_service as ds

        datos = self._ask_descanso()
        if datos is None:
            return
        try:
            with get_session() as session:
                solicitud = ds.pedir(
                    session,
                    employee_code=self._libreta_code,
                    nombre=_nombre_de(self._libreta_code),
                    fecha=datos["fecha"],
                    motivo=datos["motivo"],
                    origen="kiosko",
                )
                session.commit()
                self._avisar_descanso(session, solicitud)
        except ds.NoSePuede as exc:
            QMessageBox.information(self, "Descanso", str(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo pedir el descanso")
            QMessageBox.warning(
                self, "Sin conexión",
                "No se pudo mandar la solicitud. Enciende la PC principal e intenta de nuevo.",
            )
            return
        QMessageBox.information(
            self, "Listo",
            "Tu solicitud ya le llegó a Daniel.\n\nÉl la aprueba o la rechaza desde su celular.",
        )
        self._libreta_descanso_refrescar()

    @staticmethod
    def _avisar_descanso(session, solicitud) -> None:
        """Le llega a Daniel al instante con el panorama del día; si no se
        puede, no se pierde: queda en la cola de alertas."""
        from pos_uniformes.services.telegram import telegram_descansos_service as dsc

        dsc.avisar_a_daniel(session, solicitud)

    def _ask_descanso(self) -> dict | None:
        """Qué día y para qué. El calendario se ve completo: ella escoge
        tocando, no escribiendo una fecha."""
        from datetime import date as _date, timedelta as _td

        from PyQt6.QtCore import QDate
        from PyQt6.QtWidgets import QCalendarWidget

        from pos_uniformes.services.nomina import descansos_service as ds

        hoy = _date.today()
        dlg = QDialog(self)
        dlg.setWindowTitle("Pedir un día de descanso")
        dlg.setMinimumWidth(480)
        dlg.setStyleSheet(
            "QDialog { background: #f4ede2; }"
            "QLabel { color: #2c2a27; background: transparent; }"
            "QLineEdit { background: #ffffff; color: #2c2a27;"
            "  border: 2px solid #ddd0c0; border-radius: 12px;"
            "  min-height: 50px; padding: 0 14px; font-size: 18px; }"
        )
        ly = QVBoxLayout(dlg)
        ly.setContentsMargins(22, 20, 22, 18)
        ly.setSpacing(10)

        titulo = QLabel("Pedir un día de descanso")
        titulo.setStyleSheet("font-size: 19px; font-weight: 800; color: #73341c;")
        ly.addWidget(titulo)
        pista = QLabel(
            f"Escoge el día en el calendario (con {ds.ANTICIPACION_DIAS} días de anticipación). "
            "Daniel lo aprueba desde su celular.\n"
            "Si te lo da, tu descanso de esa semana se mueve a ese día."
        )
        pista.setWordWrap(True)
        pista.setStyleSheet("font-size: 12px; color: #8a8177;")
        ly.addWidget(pista)

        calendario = QCalendarWidget()
        calendario.setGridVisible(True)
        primero = hoy + _td(days=ds.ANTICIPACION_DIAS)
        calendario.setMinimumDate(QDate(primero.year, primero.month, primero.day))
        tope = hoy + _td(days=ds.DIAS_MAXIMO_ADELANTE)
        calendario.setMaximumDate(QDate(tope.year, tope.month, tope.day))
        calendario.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader
        )
        calendario.setStyleSheet(
            "QCalendarWidget QAbstractItemView { font-size: 16px; }"
            "QCalendarWidget QWidget { background: #ffffff; color: #2c2a27; }"
        )
        ly.addWidget(calendario)

        _CHIP = (
            "QPushButton { background: #ffffff; color: #2c2a27;"
            "  border: 1.5px solid #ddd0c0; border-radius: 10px;"
            "  min-height: 42px; padding: 0 8px; font-size: 15px; font-weight: 700; }"
            "QPushButton:checked { background: #f7e3d8; color: #73341c;"
            "  border: 2px solid #a84f2d; }"
            "QPushButton:pressed { background: #f1e6d6; }"
        )

        ly.addWidget(QLabel("¿Para qué?"))
        motivo_input = QLineEdit()
        motivo_input.setPlaceholderText("Toca una opción o escríbelo")
        ly.addWidget(motivo_input)

        grupo_motivo = QButtonGroup(dlg)
        grupo_motivo.setExclusive(True)
        rejilla = QGridLayout()
        rejilla.setSpacing(6)
        for i, motivo_rapido in enumerate(self.MOTIVOS_DESCANSO):
            chip = QPushButton(motivo_rapido)
            chip.setCheckable(True)
            chip.setAutoDefault(False)
            chip.setStyleSheet(_CHIP)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if motivo_rapido == self.MOTIVO_LIBRE:
                chip.clicked.connect(
                    lambda _c=False: (motivo_input.clear(), motivo_input.setFocus())
                )
            else:
                chip.clicked.connect(
                    lambda _c=False, t=motivo_rapido: motivo_input.setText(t)
                )
            grupo_motivo.addButton(chip)
            rejilla.addWidget(chip, i // 3, i % 3)
        ly.addLayout(rejilla)

        def _soltar_marca(_texto: str) -> None:
            if any(b.text() == motivo_input.text() for b in grupo_motivo.buttons()):
                return
            marcado = grupo_motivo.checkedButton()
            if marcado is not None:
                grupo_motivo.setExclusive(False)
                marcado.setChecked(False)
                grupo_motivo.setExclusive(True)

        motivo_input.textEdited.connect(_soltar_marca)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Pedirlo")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Mejor no")
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        ly.addWidget(botones)

        while True:
            if dlg.exec() != int(QDialog.DialogCode.Accepted):
                return None
            motivo = motivo_input.text().strip()
            if not motivo:
                QMessageBox.information(
                    dlg, "Falta el motivo",
                    "Toca una opción o escribe para qué lo necesitas.",
                )
                continue
            elegido = calendario.selectedDate().toPyDate()
            return {"fecha": elegido, "motivo": motivo}

    def _ask_prestamo(self, tope: Decimal) -> dict | None:
        """Formulario táctil: cuánto y para qué, con teclado en pantalla.

        `tope` es lo más que puede pedir hoy (el 70% de lo que lleva ganado):
        se le dice de frente y las cantidades que no caben no se le ofrecen."""
        from pos_uniformes.services.nomina import prestamos_service as pr

        dlg = QDialog(self)
        dlg.setWindowTitle("Pedir un préstamo")
        dlg.setMinimumWidth(480)
        dlg.setStyleSheet(
            "QDialog { background: #f4ede2; }"
            "QLabel { color: #2c2a27; background: transparent; }"
            "QLineEdit { background: #ffffff; color: #2c2a27;"
            "  border: 2px solid #ddd0c0; border-radius: 12px;"
            "  min-height: 50px; padding: 0 14px; font-size: 18px; }"
        )
        ly = QVBoxLayout(dlg)
        ly.setContentsMargins(22, 20, 22, 18)
        ly.setSpacing(10)

        titulo = QLabel("Pedir un préstamo")
        titulo.setStyleSheet("font-size: 19px; font-weight: 800; color: #73341c;")
        ly.addWidget(titulo)
        pista = QLabel(
            f"Puedes pedir hasta ${tope:,.2f} (el 70% de lo que llevas ganado, menos lo que ya tengas pedido o por descontar).\n"
            "Daniel lo aprueba desde su celular y se te descuenta completo de tu siguiente pago."
        )
        pista.setWordWrap(True)
        pista.setStyleSheet("font-size: 12px; color: #8a8177;")
        ly.addWidget(pista)

        ly.addWidget(QLabel("¿Cuánto?"))
        monto_input = QLineEdit()
        monto_input.setPlaceholderText("0")
        ly.addWidget(monto_input)

        # Las cantidades y los motivos son el mismo gesto: se ven igual.
        _CHIP = (
            "QPushButton { background: #ffffff; color: #2c2a27;"
            "  border: 1.5px solid #ddd0c0; border-radius: 10px;"
            "  min-height: 42px; padding: 0 8px; font-size: 15px; font-weight: 700; }"
            "QPushButton:checked { background: #f7e3d8; color: #73341c;"
            "  border: 2px solid #a84f2d; }"
            "QPushButton:pressed { background: #f1e6d6; }"
        )

        # Cantidades de siempre, para no teclear.
        chips = QHBoxLayout()
        chips.setSpacing(6)
        cabe = [c for c in (200, 500, 1000, 1500, 2000) if Decimal(c) <= tope]
        for cantidad in cabe:
            chip = QPushButton(f"${cantidad:,}")
            chip.setAutoDefault(False)
            chip.setStyleSheet(_CHIP)
            chip.clicked.connect(lambda _c=False, n=cantidad: monto_input.setText(str(n)))
            chips.addWidget(chip)
        # Su tope exacto, siempre: si no cabe ninguna de las de siempre, es la
        # única que puede tocar.
        todo = QPushButton(f"${tope:,.0f}")
        todo.setAutoDefault(False)
        todo.setStyleSheet(_CHIP)
        todo.clicked.connect(lambda: monto_input.setText(f"{tope:.0f}"))
        chips.addWidget(todo)
        ly.addLayout(chips)

        ly.addWidget(QLabel("¿Para qué?"))
        motivo_input = QLineEdit()
        motivo_input.setPlaceholderText("Toca una opción o escríbelo")
        ly.addWidget(motivo_input)

        # Motivos de un toque (Daniel, 02/10: "me dicen que no quieren escribir
        # para qué"). Van en dos renglones de tres, marcables, con el mismo
        # gesto que ya conocen de los gastos y de los ajustes del corte.
        #
        # El motivo se sigue pidiendo porque Daniel lo necesita para decidir —
        # no es lo mismo la escuela que un imprevisto— pero pedirlo no tenía por
        # qué costar un teclado en pantalla. Son a propósito amplios: nadie
        # tiene que contar su vida para pedir prestado de su propio sueldo.
        grupo_motivo = QButtonGroup(dlg)
        grupo_motivo.setExclusive(True)
        rejilla = QGridLayout()
        rejilla.setSpacing(6)
        for i, motivo_rapido in enumerate(self.MOTIVOS_PRESTAMO):
            chip = QPushButton(motivo_rapido)
            chip.setCheckable(True)
            chip.setAutoDefault(False)
            chip.setStyleSheet(_CHIP)
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if motivo_rapido == self.MOTIVO_LIBRE:
                # «Otra cosa» no es un motivo: abre el renglón para escribirlo.
                # Si lo llenara, a Daniel le llegaría «Otra cosa» y tendría que
                # preguntar igual — que es justo lo que se quiere evitar.
                chip.clicked.connect(
                    lambda _c=False: (motivo_input.clear(), motivo_input.setFocus())
                )
            else:
                chip.clicked.connect(
                    lambda _c=False, t=motivo_rapido: motivo_input.setText(t)
                )
            grupo_motivo.addButton(chip)
            rejilla.addWidget(chip, i // 3, i % 3)
        ly.addLayout(rejilla)

        # Escribir a mano suelta la marca: si no, se vería un chip encendido
        # que ya no es lo que dice el renglón.
        def _soltar_marca(_texto: str) -> None:
            if any(b.text() == motivo_input.text() for b in grupo_motivo.buttons()):
                return
            marcado = grupo_motivo.checkedButton()
            if marcado is not None:
                grupo_motivo.setExclusive(False)
                marcado.setChecked(False)
                grupo_motivo.setExclusive(True)

        motivo_input.textEdited.connect(_soltar_marca)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Pedirlo")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Mejor no")
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        ly.addWidget(botones)

        while True:
            if dlg.exec() != int(QDialog.DialogCode.Accepted):
                return None
            crudo = monto_input.text().strip().replace("$", "").replace(",", "")
            try:
                monto = Decimal(crudo)
            except (InvalidOperation, ValueError):
                QMessageBox.information(dlg, "Préstamo", "Escribe cuánto necesitas.")
                continue
            motivo = motivo_input.text().strip()
            if monto <= 0:
                QMessageBox.information(dlg, "Préstamo", "El préstamo tiene que ser mayor a cero.")
                continue
            if monto > tope:
                QMessageBox.information(
                    dlg, "Préstamo",
                    f"Lo más que puedes pedir hoy son ${tope:,.2f} — el 70% de lo que "
                    "llevas ganado. Si necesitas más, háblalo con Daniel.",
                )
                continue
            if not motivo or motivo.lower() == self.MOTIVO_LIBRE.lower():
                QMessageBox.information(
                    dlg, "Préstamo", "Toca para qué es, o escríbelo."
                )
                continue
            return {"monto": monto, "motivo": motivo}

    def _on_libreta_seleccion(self) -> None:
        """La barra de correcciones solo aparece con un movimiento elegido."""
        bar = getattr(self, "libreta_acciones_bar", None)
        if bar is None:
            return
        tabla = self.libreta_table
        hay = bool(tabla.selectionModel() and tabla.selectionModel().hasSelection())
        bar.setVisible(hay)
        vacio = getattr(self, "libreta_mov_vacio", None)
        if vacio is not None:
            vacio.setVisible(not hay)
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = tabla.currentRow()
        row = rows[idx] if hay and 0 <= idx < len(rows) else None
        from pos_uniformes.ui.helpers.libreta_unir_helper import actualizar_boton, texto_detalle

        detalle = getattr(self, "libreta_mov_detalle", None)
        if detalle is not None:
            texto = self._libreta_resumen_de(row) if row is not None else ""
            # Unida con otra venta (2026-11-13): con cuál, en palabras.
            unida = texto_detalle(row, getattr(self, "_libreta_rows_completas", None) or rows)
            detalle.setText(f"{texto}\n{unida}" if unida else texto)

        actualizar_boton(
            getattr(self, "libreta_unir_button", None), row,
            es_dueno=bool(getattr(self, "_libreta_is_owner", False)),
            rows=getattr(self, "_libreta_rows_completas", None),
        )
        from pos_uniformes.ui.helpers.libreta_ligar_clienta_helper import actualizar_boton as actualizar_ligar

        actualizar_ligar(
            getattr(self, "libreta_ligar_button", None), row,
            es_dueno=bool(getattr(self, "_libreta_is_owner", False)),
        )
        boton = getattr(self, "libreta_privado_button", None)
        if boton is None:
            return
        oculto = bool(getattr(row, "privado", False)) if row is not None else False
        boton.setText("👁 Incluir en el corte" if oculto else "🔒 Ocultar del corte")
        # Solo tiene sentido en cobros con tarjeta (el efectivo descuadraría).
        boton.setEnabled(row is None or oculto or bool(getattr(row, "pago_tarjeta", False)))

    @staticmethod
    def _libreta_resumen_de(row) -> str:
        """«14:32 · Venta de Stayce · 3 piezas · $657.00 con tarjeta»"""
        partes = []
        creado = getattr(row, "created_at", None)
        if creado is not None:
            local = creado.astimezone() if creado.tzinfo else creado
            partes.append(local.strftime("%d/%m %H:%M"))
        quien = _nombre_de(getattr(row, "employee_name", "") or getattr(row, "employee_code", "") or "", corto=True)
        tipo = str(getattr(row, "tipo", "") or "movimiento").capitalize()
        partes.append(f"{tipo} de {quien}" if quien else tipo)
        piezas = int(getattr(row, "piezas", 0) or 0)
        if piezas:
            partes.append(f"{piezas} pieza{'s' if piezas != 1 else ''}")
        monto = getattr(row, "monto_total", None)
        if monto is not None:
            from pos_uniformes.services.libreta.libreta_service import FORMA_EFECTIVO, forma_de_pago

            forma = forma_de_pago(row)
            texto = f"${Decimal(monto):,.2f}" + (f" con {forma}" if forma != FORMA_EFECTIVO else "")
            monedero = Decimal(str(getattr(row, "monto_monedero", 0) or 0))
            if monedero > 0:
                texto += f" (${monedero:,.2f} con monedero)"
            partes.append(texto)
        return " · ".join(partes)

    def _pintar_afluencia_tabla(self, filas: list) -> None:
        """Tabla por hora: entran, pasan por fuera, ventas y conversión. Oculta sin datos."""
        from pos_uniformes.services.camaras.afluencia_service import totales

        if not getattr(self, "_libreta_is_owner", False):
            filas = []
        if getattr(self, "_libreta_periodo", "hoy") == "hoy":
            hoy = datetime.now().date()
            filas = [f for f in filas if f.hora.date() == hoy]
        # Horas sin nadie y sin ventas no aportan nada.
        filas = [f for f in filas if f.entradas or f.pasan or f.ventas]
        visible = bool(filas)
        sin_camaras = visible and not any(f.entradas or f.pasan for f in filas)
        if sin_camaras:
            # Solo hay ventas (el contador no corre): un renglón plegado en
            # vez de una tabla de ceros.
            ventas = sum(f.ventas for f in filas)
            titulo = f"AFLUENCIA  ·  sin datos de cámaras · {ventas} venta(s)"
        else:
            titulo = "AFLUENCIA  ·  quién entra vs quién compra, por hora"
        if getattr(self, "_libreta_secciones", None):
            self._seccion_libreta("afluencia", visible=visible, titulo=titulo, abierta=(False if sin_camaras else None))
        else:  # fakes de tests / sin secciones plegables
            self.libreta_afluencia_seccion.setText(titulo)
            self.libreta_afluencia_seccion.setVisible(visible)
            self.libreta_afluencia_table.setVisible(visible and not sin_camaras)
        if not visible:
            self.libreta_afluencia_table.setRowCount(0)
            return
        varios_dias = len({f.hora.date() for f in filas}) > 1
        total = totales(filas)
        self.libreta_afluencia_table.setRowCount(len(filas) + 1)

        def _conv(valor) -> str:
            return "—" if valor is None else f"{valor:.0f}%"

        for i, fila in enumerate(filas):
            hora_txt = fila.hora.strftime("%d/%m %H:00") if varios_dias else fila.hora.strftime("%H:00")
            for j, texto in enumerate(
                (hora_txt, str(fila.entradas), str(fila.pasan), str(fila.ventas), _conv(fila.conversion))
            ):
                item = QTableWidgetItem(texto)
                if j:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.libreta_afluencia_table.setItem(i, j, item)
        ultima = len(filas)
        for j, texto in enumerate(
            ("Total", str(total.entradas), str(total.pasan), str(total.ventas), _conv(total.conversion))
        ):
            item = QTableWidgetItem(texto)
            fuente = item.font()
            fuente.setBold(True)
            item.setFont(fuente)
            if j:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.libreta_afluencia_table.setItem(ultima, j, item)
        self.libreta_afluencia_table.resizeRowsToContents()
        alto = self.libreta_afluencia_table.horizontalHeader().height() + 4
        for r in range(self.libreta_afluencia_table.rowCount()):
            alto += self.libreta_afluencia_table.rowHeight(r)
        self.libreta_afluencia_table.setFixedHeight(alto)

    def _actualizar_meta_libreta(self, week_rows: list) -> None:
        """Barra de progreso de la empleada contra la meta semanal."""
        if self._libreta_is_owner:
            return
        from pos_uniformes.services.libreta.libreta_meta_service import load_meta_semanal

        meta = load_meta_semanal()
        if meta <= 0:
            self.libreta_meta_bar.setVisible(False)
            return
        comisiones_semana = sum(int(getattr(r, "comisiones", 0) or 0) for r in week_rows)
        self.libreta_meta_progress.setRange(0, meta)
        self.libreta_meta_progress.setValue(min(comisiones_semana, meta))
        self.libreta_meta_progress.setFormat(f"{comisiones_semana} / {meta}")
        if comisiones_semana >= meta:
            self.libreta_meta_label.setText("¡Meta de la semana cumplida! 🎉")
        else:
            faltan = meta - comisiones_semana
            self.libreta_meta_label.setText(f"🎯 Meta de la semana — te faltan {faltan}")
        self.libreta_meta_bar.setVisible(True)

    def _guardar_meta_libreta(self) -> None:
        if not self._libreta_is_owner:
            return
        from pos_uniformes.services.libreta.libreta_meta_service import save_meta_semanal

        save_meta_semanal(int(self.libreta_meta_spin.value()))
        self._set_status("Meta semanal de la Libreta guardada.")

    def _mostrar_detalle_libreta(self, idx: int) -> None:
        """Doble clic en una operación: todas sus líneas completas.

        Con precios solo en la vista del dueño (privacidad de empleadas)."""
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        if idx < 0 or idx >= len(rows):
            return
        row = rows[idx]
        from pos_uniformes.services.libreta.libreta_service import lineas_detalle

        con_precios = bool(self._libreta_is_owner)
        local_dt = (
            row.created_at.astimezone() if row.created_at.tzinfo else row.created_at
        )
        dlg = QDialog(self)
        dlg.setWindowTitle("Detalle de la operación")
        dlg.setMinimumWidth(520)
        ly = QVBoxLayout()
        ly.setContentsMargins(20, 16, 20, 16)
        ly.setSpacing(10)

        encabezado = (
            f"{str(row.tipo).capitalize()} · {local_dt.strftime('%d/%m/%Y %H:%M')}"
        )
        nombre = _nombre_de(row.employee_name or row.employee_code)
        encabezado += f" · {nombre}"
        if getattr(row, "pago_tarjeta", False):
            encabezado += " · 💳 tarjeta"
        elif getattr(row, "pago_transferencia", False):
            encabezado += " · 🏦 transferencia"
        if Decimal(str(getattr(row, "monto_monedero", 0) or 0)) > 0:
            encabezado += " · 👛 monedero"
        titulo = QLabel(encabezado)
        titulo.setStyleSheet("font-size: 14px; font-weight: 700;")
        ly.addWidget(titulo)

        cliente = getattr(row, "cliente", None)
        if cliente:
            ly.addWidget(QLabel(f"Cliente: {cliente}"))

        filas = lineas_detalle(list(row.detalle or []), con_precios=con_precios)
        if filas:
            headers = ["Producto", "Talla", "Cant."] + (
                ["Precio", "Subtotal"] if con_precios else []
            )
            tabla = QTableWidget(len(filas), len(headers))
            tabla.setObjectName("libretaTabla")
            tabla.setHorizontalHeaderLabels(headers)
            tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            tabla.verticalHeader().setVisible(False)
            for i, fila in enumerate(filas):
                for j, valor in enumerate(fila):
                    tabla.setItem(i, j, QTableWidgetItem(valor))
            ly.addWidget(tabla, 1)

        resumen = f"{int(row.piezas or 0)} pieza(s) · {int(getattr(row, 'comisiones', 0) or 0)} comision(es)"
        if con_precios:
            resumen += f" · Total: ${Decimal(str(row.monto_total or 0)):,.2f}"
            neto = Decimal(str(getattr(row, "monto_neto", None) or row.monto_total or 0))
            monedero = Decimal(str(getattr(row, "monto_monedero", 0) or 0))
            if monedero > 0:
                resumen += f" · Monedero: ${monedero:,.2f}"
            if getattr(row, "pago_tarjeta", False) or monedero > 0:
                resumen += f" · Neto: ${neto:,.2f}"
        pie = QLabel(resumen)
        pie.setStyleSheet("font-size: 13px; font-weight: 700; color: #73341c;")
        ly.addWidget(pie)

        botones = QHBoxLayout()
        # Ver momento también para la empleada: ve la grabación de su venta
        # en las cámaras de entrada (las demás piden PIN dentro del visor).
        momento_btn = QPushButton("📹 Ver momento")
        momento_btn.setObjectName("secondaryButton")
        momento_btn.setAutoDefault(False)
        momento_btn.clicked.connect(lambda: self._ver_momento_libreta(row))
        botones.addWidget(momento_btn)
        # Reimprimir desde aquí (Daniel 2026-09-14): copia del ticket, no
        # registra nada. Los abonos no tienen ticket.
        if str(row.tipo) != "abono":
            reimprimir_btn = QPushButton("🖨 Reimprimir ticket")
            reimprimir_btn.setObjectName("secondaryButton")
            reimprimir_btn.setAutoDefault(False)
            reimprimir_btn.clicked.connect(lambda: self._reimprimir_row_libreta(row))
            botones.addWidget(reimprimir_btn)
        botones.addStretch()
        cerrar = QPushButton("Cerrar")
        cerrar.setAutoDefault(False)
        cerrar.clicked.connect(dlg.accept)
        botones.addWidget(cerrar)
        ly.addLayout(botones)
        dlg.setLayout(ly)
        dlg.exec()

    @staticmethod
    def _momento_local_libreta(row) -> datetime:
        """Fecha/hora del movimiento en hora local naive, que es la que espera el DVR."""
        created = row.created_at
        if created.tzinfo is not None:
            created = created.astimezone().replace(tzinfo=None)
        return created

    def _ver_momento_libreta(self, row=None) -> None:
        """Abre la grabación del DVR alrededor de un movimiento de la Libreta.

        Sin `row` usa el movimiento seleccionado en la tabla del dueño. El
        dueño (gafete VEND-1) entra directo en modo admin (todas las cámaras);
        la empleada ve solo las de entrada, como en el visor en vivo.
        """
        if row is None:
            rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
            idx = self.libreta_table.currentRow()
            if idx < 0 or idx >= len(rows):
                self._set_status("Selecciona un movimiento en la tabla para ver su momento.")
                return
            row = rows[idx]
        from pos_uniformes.ui.dialogs.camera_playback_dialog import CameraPlaybackDialog

        momento = self._momento_local_libreta(row)
        nombre = _nombre_de(row.employee_name or row.employee_code)
        titulo = f"{str(row.tipo).capitalize()} · {nombre}".strip(" ·")
        dialog = CameraPlaybackDialog(
            momento,
            self,
            titulo=titulo,
            admin=bool(getattr(self, "_libreta_is_owner", False)),
        )
        # Referencia viva para que el reproductor no muera al salir del método.
        anterior = getattr(self, "_camera_playback_dialog", None)
        if anterior is not None:
            try:
                anterior.close()
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en _ver_momento_libreta", exc_info=True)
                pass
        self._camera_playback_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _cambiar_pago_libreta(self) -> None:
        """Cambia la forma de pago del registro seleccionado (solo dueño):
        efectivo, tarjeta o transferencia (2026-12-17), y recalcula el neto.
        Para cuando la empleada olvidó marcarlo."""
        if not self._libreta_is_owner:
            return
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = self.libreta_table.currentRow()
        if idx < 0 or idx >= len(rows):
            QMessageBox.information(
                self, "Sin selección",
                "Selecciona en MOVIMIENTOS el registro cuyo pago quieres corregir.",
            )
            return
        row = rows[idx]
        entry_id = getattr(row, "id", None)
        if entry_id is None:
            QMessageBox.information(
                self, "Aún sin sincronizar",
                "Ese registro todavía no sube al servidor; presiona "
                "Actualizar en un momento e inténtalo de nuevo.",
            )
            return
        from pos_uniformes.services.libreta.libreta_service import NOMBRE_FORMA, forma_de_pago

        nueva = preguntar_forma_de_pago_nueva(self, forma_de_pago(row), row)
        if nueva is None:
            return
        nuevo_modo = NOMBRE_FORMA[nueva].upper()
        from pos_uniformes.services.fidelizacion.monedero_service import texto_reajuste_pago
        from pos_uniformes.services.libreta.libreta_service import PagoNoCambiable, cambiar_forma_pago_y_monedero

        try:
            with get_session() as session:
                _entry, reajuste = cambiar_forma_pago_y_monedero(session, int(entry_id), nueva)
                aviso = texto_reajuste_pago(reajuste)
                no_quitado = reajuste.no_quitado if reajuste is not None else 0
        except PagoNoCambiable as exc:
            QMessageBox.information(self, "Cambiar forma de pago", str(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo cambiar la forma de pago")
            QMessageBox.warning(self, "Sin conexión", "No se pudo guardar. Intenta de nuevo.")
            return
        # 2026-12-01: el Monedero de la venta se corrige junto con el pago.
        self._set_status(f"Pago cambiado a {nuevo_modo}." + (f" {aviso}" if aviso else ""))
        if no_quitado > 0:
            QMessageBox.information(self, "Monedero", aviso)
        self._refresh_libreta_view()

    def _alternar_privado_libreta(self) -> None:
        """Oculta (o vuelve a mostrar) al encargado el movimiento seleccionado.

        Solo cobros con TARJETA: el efectivo está en el cajón y esconderlo
        descuadraría el corte."""
        if not self._libreta_is_owner:
            return
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = self.libreta_table.currentRow()
        if idx < 0 or idx >= len(rows):
            QMessageBox.information(
                self, "Sin selección",
                "Selecciona en MOVIMIENTOS el registro que quieres ocultar.",
            )
            return
        row = rows[idx]
        entry_id = getattr(row, "id", None)
        if entry_id is None:
            QMessageBox.information(
                self, "Aún sin sincronizar",
                "Ese registro todavía no sube al servidor; presiona "
                "Actualizar en un momento e inténtalo de nuevo.",
            )
            return
        ya_privado = bool(getattr(row, "privado", False))
        comisiones = int(getattr(row, "comisiones", 0) or 0)
        if ya_privado:
            pregunta = "Este movimiento está oculto del corte.\n¿Volver a incluirlo?"
        else:
            pregunta = (
                "El dinero de este cobro deja de aparecer en el corte: ni en el "
                "ticket, ni en la pantalla del encargado, ni en el celular.\n\n"
                + (
                    f"Sus {comisiones} comisión(es) sí siguen contando para el "
                    "pago de la empleada.\n\n"
                    if comisiones
                    else ""
                )
                + "¿Ocultarlo?"
            )
        if QMessageBox.question(
            self, "Movimiento privado", pregunta,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        from pos_uniformes.services.libreta.libreta_service import SoloElDueno, marcar_privado

        try:
            with get_session() as session:
                marcar_privado(
                    session, int(entry_id), privado=not ya_privado,
                    creado_por=self._libreta_code or "",
                )
        except ValueError as exc:
            QMessageBox.information(self, "Solo con tarjeta", str(exc))
            return
        except SoloElDueno as exc:
            QMessageBox.warning(self, "Movimiento privado", str(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo cambiar el movimiento privado")
            QMessageBox.warning(self, "Sin conexión", "No se pudo guardar. Intenta de nuevo.")
            return
        self._set_status(
            "Movimiento visible otra vez." if ya_privado else "Movimiento oculto para el encargado."
        )
        self._refresh_libreta_view()

    def _reasignar_libreta(self) -> None:
        """Mueve el registro seleccionado a otra empleada (solo dueño).
        Caso real: una puso su gafete y otra hizo la venta — las comisiones
        deben irse con quien vendió. Montos, piezas y hora no cambian."""
        if not self._libreta_is_owner:
            return
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = self.libreta_table.currentRow()
        if idx < 0 or idx >= len(rows):
            QMessageBox.information(
                self, "Sin selección",
                "Selecciona en MOVIMIENTOS el registro que quieres reasignar.",
            )
            return
        row = rows[idx]
        entry_id = getattr(row, "id", None)
        if entry_id is None:
            QMessageBox.information(
                self, "Aún sin sincronizar",
                "Ese registro todavía no sube al servidor; presiona "
                "Actualizar en un momento e inténtalo de nuevo.",
            )
            return
        actual_code = str(row.employee_code or "")
        eleccion = self._elegir_empleada_libreta(actual_code)
        if not eleccion:
            return
        nuevo_code, nuevo_nombre = eleccion
        from pos_uniformes.services.libreta.libreta_service import ReasignacionNoPermitida, reasignar_empleada

        try:
            with get_session() as session:
                reasignar_empleada(
                    session, int(entry_id), nuevo_code, nuevo_nombre,
                    actor=str(getattr(self, "_libreta_code", "") or ""),
                )
        except (ReasignacionNoPermitida, PermissionError) as exc:
            # Regla de negocio, no falla de red: se dice tal cual y no se toca nada.
            QMessageBox.warning(self, "No se puede reasignar", str(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo reasignar el registro")
            QMessageBox.warning(self, "Sin conexión", "No se pudo guardar. Intenta de nuevo.")
            return
        comisiones = int(getattr(row, "comisiones", 0) or 0)
        self._set_status(
            f"Registro reasignado a {nuevo_nombre} ({comisiones} comisiones)."
        )
        self._refresh_libreta_view()

    def _elegir_empleada_libreta(self, actual_code: str) -> tuple[str, str] | None:
        """Diálogo táctil: ¿a quién le corresponde? Un botón grande por
        empleada activa (menos la actual). Devuelve (código, nombre)."""
        from pos_uniformes.database.models import Empleada

        try:
            with get_session() as session:
                empleadas = [
                    (str(e.codigo).upper(), str(e.nombre_completo or e.codigo))
                    for e in session.query(Empleada)
                    .filter(Empleada.activo.is_(True))
                    .order_by(Empleada.codigo)
                ]
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudo cargar la lista de empleadas")
            QMessageBox.warning(self, "Sin conexión", "No se pudo abrir. Intenta de nuevo.")
            return None
        opciones = [
            (code, nombre)
            for code, nombre in empleadas
            if code != actual_code.upper() and not code.startswith("ENC-")
        ]
        if not opciones:
            QMessageBox.information(self, "Sin empleadas", "No hay otra empleada activa.")
            return None

        dlg = QDialog(self)
        dlg.setWindowTitle("Reasignar movimiento")
        dlg.setMinimumWidth(420)
        dlg.setStyleSheet("QDialog { background: #fbf6ef; }")
        ly = QVBoxLayout()
        ly.setContentsMargins(24, 20, 24, 20)
        ly.setSpacing(10)
        titulo = QLabel("¿A quién le corresponde esta venta?")
        titulo.setStyleSheet("font-size: 18px; font-weight: 800; color: #2c2a27;")
        ly.addWidget(titulo)
        sub = QLabel(
            f"Ahora está a nombre de {actual_code}. Las comisiones se van con quien elijas."
        )
        sub.setWordWrap(True)
        sub.setStyleSheet("font-size: 13px; color: #8a8177;")
        ly.addWidget(sub)
        elegido: dict = {}
        _BTN = (
            "QPushButton { background: #ffffff; color: #2c2a27; text-align: left;"
            "  border: 2px solid #ddd0c0; border-radius: 14px; padding: 0 18px;"
            "  min-height: 56px; font-size: 17px; font-weight: 700; }"
            "QPushButton:pressed { background: #f7e3d8; border-color: #a84f2d; }"
        )
        for code, nombre in opciones:
            btn = QPushButton(f"👤  {nombre}    ·  {code}")
            btn.setAutoDefault(False)
            btn.setStyleSheet(_BTN)

            def _pick(_=False, c=code, n=nombre) -> None:
                elegido["code"], elegido["nombre"] = c, n
                dlg.accept()

            btn.clicked.connect(_pick)
            ly.addWidget(btn)
        cancelar = QPushButton("Cancelar")
        cancelar.setAutoDefault(False)
        cancelar.setStyleSheet(
            "QPushButton { background: #f8f2e9; color: #73341c;"
            "  border: 1px solid #ddd0c0; border-radius: 14px;"
            "  min-height: 52px; font-size: 15px; font-weight: 700; }"
        )
        cancelar.clicked.connect(dlg.reject)
        ly.addSpacing(6)
        ly.addWidget(cancelar)
        dlg.setLayout(ly)
        if dlg.exec() != QDialog.DialogCode.Accepted or "code" not in elegido:
            return None
        return elegido["code"], elegido["nombre"]

    def _reimprimir_ticket_libreta(self) -> None:
        """Reimprime el ticket del registro seleccionado en MOVIMIENTOS
        (solo dueño). Es una copia del ticket original — con la fecha de
        entonces y la leyenda REIMPRESION — y NO registra nada en la Libreta."""
        if not self._libreta_is_owner:
            return
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = self.libreta_table.currentRow()
        if idx < 0 or idx >= len(rows):
            QMessageBox.information(
                self, "Sin selección",
                "Selecciona en MOVIMIENTOS el ticket que quieres reimprimir.",
            )
            return
        self._reimprimir_row_libreta(rows[idx])

    def _reimprimir_row_libreta(self, row) -> bool:
        """Reimprime el ticket de una operación (copia con la fecha de
        entonces y la leyenda REIMPRESION). NO registra nada. Lo usan el
        botón de MOVIMIENTOS (dueño) y el detalle de la operación (todas:
        el cliente que perdió su ticket lo pide en el mostrador)."""
        texto = self.quick_sale_widget.build_reprint_ticket(
            tipo=str(row.tipo),
            detalle=list(row.detalle or []),
            cliente=getattr(row, "cliente", None),
            employee_name=_nombre_de(row.employee_name or row.employee_code),
            descuento_empleada=bool(getattr(row, "descuento_empleada", False)),
            created_at=row.created_at,
            # Lo pagado con saldo y el resto, como quedó guardado.
            monto_total=getattr(row, "monto_total", None),
            monto_monedero=getattr(row, "monto_monedero", None),
            pago_tarjeta=bool(getattr(row, "pago_tarjeta", False)),
            **({"pago_transferencia": True} if getattr(row, "pago_transferencia", False) else {}),
            descuento_programa=getattr(row, "descuento_programa", None),
            # M2: con fotografía, los importes que se cobraron.
            calculo=getattr(row, "calculo", None),
            # El mismo folio (QR) que traía el ticket original.
            operacion_uuid=getattr(row, "operacion_uuid", None),
        )
        if not texto:
            QMessageBox.information(
                self, "Sin ticket", "Los abonos no generan ticket para reimprimir."
            )
            return False
        from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

        # Sin on_printed: reimprimir jamás vuelve a registrar la venta.
        route_tickets(self, "Reimpresión de ticket", [texto])
        return True

    def _borrar_registro_libreta(self) -> None:
        """Borra el registro seleccionado en MOVIMIENTOS (solo dueño).

        Para corregir cuando se imprimió por error o la venta no se
        concretó; con confirmación y refresco inmediato del corte."""
        if not self._libreta_is_owner:
            return
        rows = list(getattr(self, "_libreta_rows_pintadas", []) or [])
        idx = self.libreta_table.currentRow()
        if idx < 0 or idx >= len(rows):
            QMessageBox.information(
                self, "Sin selección",
                "Selecciona en MOVIMIENTOS el registro que quieres borrar.",
            )
            return
        row = rows[idx]
        entry_id = getattr(row, "id", None)
        if entry_id is None:
            QMessageBox.information(
                self, "Aún sin sincronizar",
                "Ese registro todavía no sube al servidor; presiona "
                "Actualizar en un momento e inténtalo de nuevo.",
            )
            return
        local_dt = (
            row.created_at.astimezone() if row.created_at.tzinfo else row.created_at
        )
        detalle = (
            f"{local_dt.strftime('%d/%m %H:%M')} · {str(row.tipo).capitalize()} · "
            f"{_nombre_de(row.employee_name or row.employee_code)} · "
            f"${Decimal(str(row.monto_total or 0)):,.2f}"
        )
        confirmacion = QMessageBox.question(
            self,
            "Borrar registro",
            f"¿Borrar este registro de la Libreta?\n\n{detalle}\n\n"
            "Esto no se puede deshacer.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmacion != QMessageBox.StandardButton.Yes:
            return
        from pos_uniformes.services.libreta.libreta_service import borrar_desde_libreta

        try:
            with get_session() as session:
                # Si movió el Monedero, se anula aquí mismo (Daniel, 2026-11-12).
                existia, anulacion = borrar_desde_libreta(
                    session, int(entry_id), actor=str(getattr(self, "_libreta_code", None) or "")
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo borrar", str(exc))
            return
        if anulacion is not None and (anulacion.cashback_revertido or anulacion.saldo_devuelto):
            QMessageBox.information(
                self, "Monedero",
                "La venta se borró y se corrigió el Monedero del cliente.\n\n"
                f"Abono quitado: ${anulacion.cashback_revertido:,.2f}\n"
                f"Saldo devuelto al cliente: ${anulacion.saldo_devuelto:,.2f}",
            )
        self._set_status(
            "Registro borrado de la Libreta." if existia else "El registro ya no existía."
        )
        self._refresh_libreta_view()

    def _imprimir_corte_libreta(self) -> None:
        """Corte de caja por periodo (solo dueño): reactivo + efectivo − pagos."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.corte_caja_dialog import hacer_corte_caja

        corte = hacer_corte_caja(self, creado_por=str(self._libreta_code or ""))
        if corte is not None:
            self._set_status(f"Corte guardado: ${Decimal(corte.monto_final):,.2f} en caja.")
            self._refresh_libreta_view()

    def _apuntar_retiro_libreta(self) -> None:
        """Saqué dinero del cajón (proveedor, renta...). Solo dueño."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.corte_caja_dialog import apuntar_retiro

        retiro = apuntar_retiro(self, creado_por=str(self._libreta_code or ""))
        if retiro is not None:
            self._set_status(f"Retiro apuntado: ${Decimal(retiro.monto):,.2f} para {retiro.motivo}.")

    def _abrir_equipo(self) -> None:
        """Baja por temporada / reactivar empleadas (solo dueño)."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.equipo_dialog import EquipoDialog

        EquipoDialog(self).exec()
        self._refresh_libreta_view()

    def _abrir_mi_pago(self) -> None:
        """La cuenta del pago del dueño (solo VEND-1; no toca el cajón)."""
        from pos_uniformes.ui.dialogs.mi_pago_dialog import abrir_mi_pago

        if self._libreta_is_owner:
            abrir_mi_pago(self, self._libreta_code)

    def _abrir_historial_pagos(self) -> None:
        """Historial de pagos a empleadas con desglose y totales (solo dueño)."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.historial_pagos_dialog import HistorialPagosDialog

        HistorialPagosDialog(self, creado_por=str(self._libreta_code or "")).exec()
        self._refresh_libreta_view()

    def _alternar_ver_real_libreta(self) -> None:
        """Ctrl+Shift+R (solo dueño): asomarse a lo REAL, lo que de verdad se
        vendió (sin sus ajustes). Lo normal son las cifras oficiales."""
        if not getattr(self, "_libreta_is_owner", False):
            return
        self._libreta_ver_real = not getattr(self, "_libreta_ver_real", False)
        rows, ranking = getattr(self, "_libreta_last_pintura", (None, None))
        if rows is not None:
            self._pintar_libreta(rows, ranking_rows=ranking)
        self._set_status(
            "Viendo lo real: lo que se vendió sin tus ajustes." if self._libreta_ver_real
            else "Viendo las cifras oficiales."
        )

    def _abrir_historial_cortes(self) -> None:
        """Cortes anteriores con reimpresión (solo dueño)."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.historial_cortes_dialog import HistorialCortesDialog

        HistorialCortesDialog(self, creado_por=str(self._libreta_code or "")).exec()
        self._refresh_libreta_view()  # por si borró un corte: el periodo abierto cambia

    def _editar_caja_nomina(self) -> None:
        """Fondo de caja y reglas de pago (solo dueño)."""
        if not self._libreta_is_owner:
            return
        from pos_uniformes.ui.dialogs.corte_caja_dialog import editar_parametros_caja

        if editar_parametros_caja(self):
            self._set_status("Caja y nómina actualizadas.")

    @staticmethod
    def _libreta_rows_locales(desde, hasta, employee_filter):
        """Fallback offline: las operaciones pendientes de ESTA terminal."""
        from datetime import datetime as _dt
        from decimal import Decimal as _Dec
        from types import SimpleNamespace

        from pos_uniformes.services.libreta import libreta_local_queue_service as libreta_cola

        rows = []
        for entry in libreta_cola.pendientes():
            try:
                created = _dt.fromisoformat(str(entry.get("created_at", "")))
            except (TypeError, ValueError):
                continue
            code = str(entry.get("employee_code", "")).upper()
            if employee_filter and code != str(employee_filter).upper():
                continue
            if not (desde <= created <= hasta):
                continue
            items = list(entry.get("items", []))
            from pos_uniformes.services.libreta.libreta_service import comisiones_de_operacion

            monto = _Dec(str(entry.get("monto_total", "0")))
            comisiones = entry.get("comisiones")
            rows.append(
                SimpleNamespace(
                    created_at=created,
                    employee_code=code,
                    employee_name=str(entry.get("employee_name", "")),
                    tipo=str(entry.get("tipo", "venta")),
                    cliente=entry.get("cliente"),
                    piezas=sum(int(it.get("cantidad", 0) or 0) for it in items),
                    comisiones=comisiones_de_operacion(
                        items, comisiones, bool(entry.get("descuento_empleada", False))
                    ),
                    monto_total=monto,
                    monto_neto=_Dec(str(entry.get("monto_neto") or monto)),
                    pago_tarjeta=bool(entry.get("pago_tarjeta", False)),
                    pago_transferencia=bool(entry.get("pago_transferencia", False)),
                    # Para que la regla única de «operación» la reconozca
                    # también sin red (2026-11-12).
                    descuento_empleada=bool(entry.get("descuento_empleada", False)),
                    detalle=items,
                )
            )
        rows.sort(key=lambda r: r.created_at, reverse=True)
        return rows

    def _llenar_libreta_cards(self, valores: list[tuple]) -> None:
        """Rellena las 4 tarjetas; cada valor es (titulo, valor[, subtitulo])."""
        for (card, titulo, valor, sub), datos in zip(self._libreta_cards, valores):
            titulo.setText(str(datos[0]))
            valor.setText(str(datos[1]))
            texto_sub = str(datos[2]) if len(datos) > 2 and datos[2] else ""
            sub.setText(texto_sub)
            sub.setVisible(bool(texto_sub))

    def _llenar_libreta_lista(self, rows: list) -> None:
        """Movimientos de la empleada en lenguaje simple, sin dinero."""
        from pos_uniformes.services.libreta.libreta_presentacion_service import texto_movimiento

        self.libreta_emp_list.clear()
        if not rows:
            item = QListWidgetItem("Aquí van a aparecer tus ventas del día. 🌱")
            self.libreta_emp_list.addItem(item)
            return
        con_dia = self._libreta_periodo != "hoy"
        for row in rows:
            self.libreta_emp_list.addItem(
                QListWidgetItem(texto_movimiento(row, con_dia=con_dia))
            )
        # Igual que la tabla del dueño: la lista crece y scrollea la página.
        _ajustar_alto_lista(self.libreta_emp_list)

    def _ajustar_alto_lista_emp(self) -> None:
        _ajustar_alto_lista(self.libreta_emp_list)

    def _pintar_libreta(self, rows: list, ranking_rows: list | None = None) -> None:
        self._libreta_last_pintura = (list(rows), ranking_rows)
        from pos_uniformes.services.libreta.libreta_service import (
            describir_detalle,
            pagos_de,
            resumir_por_dia,
            resumir_por_empleada,
        )

        # Alineadas con las filas de la tabla MOVIMIENTOS (para poder borrar).
        self._libreta_rows_pintadas = list(rows)

        from pos_uniformes.services.libreta.libreta_service import (
            mensaje_libreta_empleada,
            texto_operaciones,
            totales_libreta,
        )

        # Los totales salen de la regla única de la Libreta (2026-11-12): la
        # compra de una empleada con precio especial no es operación, piezas,
        # venta ni apartado; el dinero no cuenta las compras a cuenta.
        totales = totales_libreta(rows, getattr(self, "_libreta_a_cuenta", {}) or {})
        total_ops = totales.operaciones
        total_piezas = totales.piezas
        total_comisiones = totales.comisiones
        ventas_count = totales.ventas
        apartados_count = totales.apartados
        periodo = self._libreta_periodo_texto()
        filas_dinero = totales.filas_dinero
        cortes = resumir_por_dia(filas_dinero) if self._libreta_is_owner else []
        self._libreta_last_cortes = cortes

        if self._libreta_is_owner:
            total_monto = sum(Decimal(str(r.monto_total or 0)) for r in filas_dinero)
            total_en_caja = sum((c.monto_en_caja for c in cortes), Decimal("0.00"))
            total_neto = sum((c.monto_neto_ventas for c in cortes), Decimal("0.00"))
            total_abonos = sum((c.monto_abonos for c in cortes), Decimal("0.00"))
            # Con monedero, por la terminal pasó solo el resto (no el total), y
            # lo pagado con saldo no es efectivo ni tarjeta.
            ventas_rows = [r for r in filas_dinero if str(r.tipo) == "venta"]
            total_tarjeta = sum((pagos_de(r).tarjeta for r in ventas_rows), Decimal("0.00"))
            total_efectivo = sum((pagos_de(r).efectivo for r in ventas_rows), Decimal("0.00"))
            # Principio de Daniel (2026-09-06): la Libreta habla de dinero
            # REAL, sin falsas expectativas. Nada de "vendido en total" (el
            # valor de un apartado no es dinero recibido). Solo:
            #   · lo que hay en el cajón (la cifra del corte),
            #   · lo que llega por la terminal (tarjeta, ya neto del 4.5%),
            #   · los abonos (parte del cajón, se muestran para explicarlo),
            #   · las comisiones del equipo.
            # El neto de ventas es efectivo + tarjeta ya neta (el monedero no
            # suma): quitando el efectivo queda lo que deja la terminal.
            neto_tarjeta = total_neto - total_efectivo
            # Si el dueño ajustó un corte del periodo, su cifra es la que vale
            # aquí también (Ctrl+Shift+R muestra la real).
            # Lo OFICIAL (lo que se presenta y se audita) lleva los ajustes del
            # dueño y no se anuncia: el pie es el de siempre. Ctrl+Shift+R
            # enseña lo REAL, lo que de verdad se vendió.
            ajuste = Decimal(str(getattr(self, "_libreta_ajuste", 0) or 0))
            ver_real = bool(getattr(self, "_libreta_ver_real", False))
            if ajuste and not ver_real:
                total_en_caja = total_en_caja + ajuste
            pie_cajon = (
                f"REAL · lo que se vendió, sin tus ajustes ({-ajuste:+,.0f})"
                if (ajuste and ver_real)
                else "ventas + abonos en efectivo · es la cifra del corte"
            )
            self._llenar_libreta_cards(
                [
                    (
                        "EN EL CAJÓN (EFECTIVO)",
                        f"${total_en_caja:,.0f}",
                        pie_cajon,
                    ),
                    (
                        # Lo que LLEGA en grande; lo cobrado en chico (Daniel 2026-09-14).
                        "CON TARJETA (LLEGA)",
                        f"${neto_tarjeta:,.0f}",
                        (
                            f"cobrado ${total_tarjeta:,.0f} · neto tras 4.5% de la terminal"
                            if total_tarjeta
                            else "sin cobros con tarjeta"
                        ),
                    ),
                    (
                        "ABONOS",
                        f"${total_abonos:,.0f}",
                        "dinero de apartados que sí entró al cajón",
                    ),
                    (
                        "COMISIONES",
                        str(total_comisiones),
                        f"{ventas_count} ventas · {total_piezas} piezas",
                    ),
                ]
            )
            # Los abonos se nombran aparte: no son operación (Daniel,
            # 2026-11-12) y sin esto el filtro «Abonos» decía «0 operación(es)».
            self.libreta_resumen_label.setText(
                f"{texto_operaciones(total_ops, totales.abonos)} {periodo}"
            )
        else:
            # Saludo con el nombre real en cuanto lo conocemos por sus filas.
            for row in rows:
                if getattr(row, "employee_name", ""):
                    nombre_pila = str(row.employee_name).split()[0].capitalize()
                    self.libreta_titular_label.setText(f"Hola, {nombre_pila} 👋")
                    break
            self._llenar_libreta_cards(
                [
                    ("COMISIONES", str(total_comisiones)),
                    ("PIEZAS VENDIDAS", str(total_piezas)),
                    ("VENTAS", str(ventas_count)),
                    ("APARTADOS", str(apartados_count)),
                ]
            )
            # La que solo cobró abonos sí tiene movimientos (2026-11-12).
            self.libreta_resumen_label.setText(mensaje_libreta_empleada(totales, periodo))

        if self._libreta_is_owner:
            # En "Hoy" el desglose por día es una sola fila que repite las
            # tarjetas: se oculta para no saturar. Aparece en ciclo y rango.
            mostrar_dias = self._libreta_periodo != "hoy"
            if getattr(self, "_libreta_secciones", None):
                self._seccion_libreta("dia", visible=mostrar_dias)
            else:
                self.libreta_daily_seccion.setVisible(mostrar_dias)
                self.libreta_daily_table.setVisible(mostrar_dias)
            self.libreta_daily_table.setRowCount(len(cortes))
            for i, corte in enumerate(cortes):
                self.libreta_daily_table.setItem(i, 0, QTableWidgetItem(corte.dia_label))
                self.libreta_daily_table.setItem(
                    i, 1, QTableWidgetItem(f"${corte.monto_en_caja:,.2f}")
                )
                self.libreta_daily_table.setItem(
                    i, 2, QTableWidgetItem(f"${corte.monto_ventas:,.2f}")
                )
                self.libreta_daily_table.setItem(
                    i, 3, QTableWidgetItem(f"${corte.monto_neto_ventas:,.2f}")
                )
                self.libreta_daily_table.setItem(
                    i, 4, QTableWidgetItem(f"${corte.monto_abonos:,.2f}")
                )
                self.libreta_daily_table.setItem(i, 5, QTableWidgetItem(str(corte.operaciones)))
            self._ajustar_alto_tabla_libreta(self.libreta_daily_table)

        if self._libreta_is_owner:
            # El ranking se pinta sin el filtro de empleada: es el selector.
            por_empleada = resumir_por_empleada(
                rows if ranking_rows is None else ranking_rows
            )
            self._libreta_last_por_empleada = resumir_por_empleada(rows)
            self._libreta_ranking_codes = [r.employee_code for r in por_empleada]
            self.libreta_ranking_list.clear()
            medallas = ("🥇", "🥈", "🥉")
            if not por_empleada:
                self.libreta_ranking_list.addItem(
                    QListWidgetItem("Sin movimientos de empleadas en el periodo.")
                )
            for i, r in enumerate(por_empleada):
                nombre = _nombre_de(r.employee_name or r.employee_code)
                lugar = medallas[i] if i < len(medallas) else f" {i + 1}."
                marca = " ◀" if r.employee_code == self._libreta_emp_filtro else ""
                self.libreta_ranking_list.addItem(
                    QListWidgetItem(
                        f"{lugar}  {nombre} — {r.comisiones} comisiones · "
                        f"${r.monto_total:,.0f} vendidos · {r.operaciones} operaciones{marca}"
                    )
                )
            pintar_equipo = getattr(self, "_pintar_equipo_libreta", None)
            if pintar_equipo is not None and hasattr(self, "libreta_equipo_ly"):
                pintar_equipo(por_empleada)

        if not self._libreta_is_owner:
            self._llenar_libreta_lista(rows)
            return

        # ── Paginación: 25 movimientos por página ──
        _POR_PAGINA = 25
        self._libreta_rows_completas = list(rows)
        total_paginas = max(1, -(-len(rows) // _POR_PAGINA))
        self._libreta_pagina = min(
            max(getattr(self, "_libreta_pagina", 0), 0), total_paginas - 1
        )
        inicio = self._libreta_pagina * _POR_PAGINA
        rows = rows[inicio : inicio + _POR_PAGINA]
        # Realineadas con la tabla visible (borrar/detalle van por índice).
        self._libreta_rows_pintadas = list(rows)
        self.libreta_pag_bar.setVisible(total_paginas > 1)
        self.libreta_pag_label.setText(
            f"Página {self._libreta_pagina + 1} de {total_paginas}"
            f"  ·  {len(self._libreta_rows_completas)} movimientos"
        )
        self.libreta_pag_prev.setEnabled(self._libreta_pagina > 0)
        self.libreta_pag_next.setEnabled(self._libreta_pagina < total_paginas - 1)

        self.libreta_table.setRowCount(len(rows))
        # Ventas unidas en una operación (2026-11-13): «🔗 con 12:00 · …».
        from pos_uniformes.services.libreta.libreta_unir_service import horas_de_las_otras
        from pos_uniformes.ui.helpers import libreta_unir_helper
        from pos_uniformes.services.libreta.libreta_presentacion_service import texto_monto_libreta

        horas_unidas = horas_de_las_otras(self._libreta_rows_completas)
        for i, row in enumerate(rows):
            local_dt = (
                row.created_at.astimezone()
                if row.created_at.tzinfo is not None
                else row.created_at
            )
            tipo_txt = str(row.tipo).capitalize()
            if getattr(row, "pago_tarjeta", False):
                tipo_txt += " (tarjeta)"
            elif getattr(row, "pago_transferencia", False):
                tipo_txt += " (transferencia)"
            if getattr(row, "privado", False):
                tipo_txt = f"🔒 {tipo_txt}"  # este dinero no sale del corte
            a_cuenta = getattr(self, "_libreta_a_cuenta", {}).get(getattr(row, "id", None))
            if a_cuenta:
                from pos_uniformes.services.nomina.compra_a_cuenta_service import etiqueta_libreta

                tipo_txt = etiqueta_libreta(a_cuenta)   # no es dinero que entró
            if self._libreta_is_owner:
                nombre = _nombre_de(row.employee_name or row.employee_code)
                tipo_txt = f"{tipo_txt} — {nombre}"
            tipo_txt = libreta_unir_helper.marcar_tipo(tipo_txt, row, horas_unidas)
            if str(row.tipo) == "abono":
                prendas_txt = f"Abono — {getattr(row, 'cliente', None) or 'cliente'}"
            else:
                prendas_txt = describir_detalle(list(row.detalle or []))
            self.libreta_table.setItem(i, 0, QTableWidgetItem(local_dt.strftime("%d/%m")))
            self.libreta_table.setItem(i, 1, QTableWidgetItem(local_dt.strftime("%H:%M")))
            self.libreta_table.setItem(i, 2, QTableWidgetItem(tipo_txt))
            self.libreta_table.setItem(i, 3, QTableWidgetItem(str(row.piezas)))
            self.libreta_table.setItem(
                i, 4, QTableWidgetItem(str(getattr(row, "comisiones", 0) or 0))
            )
            self.libreta_table.setItem(i, 5, QTableWidgetItem(prendas_txt))
            # Con saldo del Monedero dice cuánto fue con saldo (2026-12-06).
            monto_txt, monto_ayuda = texto_monto_libreta(row)
            monto_item = QTableWidgetItem(monto_txt)
            if monto_ayuda:
                monto_item.setToolTip(monto_ayuda)
            self.libreta_table.setItem(i, 6, monto_item)
            if a_cuenta:
                self._pintar_fila_a_cuenta(i)
            libreta_unir_helper.pintar_fila(self.libreta_table, i, row)
        self._ajustar_alto_tabla_libreta()

    def _pintar_fila_a_cuenta(self, fila: int) -> None:
        from PyQt6.QtGui import QBrush, QColor

        fondo = QBrush(QColor(self._A_CUENTA_FONDO))
        for col in range(self.libreta_table.columnCount()):
            item = self.libreta_table.item(fila, col)
            if item is None:
                continue
            item.setBackground(fondo)
            letra = item.font()
            letra.setItalic(True)
            item.setFont(letra)
            item.setToolTip("Compra de la empleada a cuenta de su pago: este dinero no entró al cajón.")

    def _compras_a_cuenta_libreta(self, session, filas) -> dict:
        """Qué ventas de las que se ven son compras a cuenta (nunca tumba la Libreta)."""
        from pos_uniformes.services.nomina import compra_a_cuenta_service as cac

        try:
            with session.begin_nested():
                return cac.estados_en_libreta(session, filas)
        except Exception:  # noqa: BLE001
            logger.exception("Libreta: no se pudieron marcar las compras a cuenta")
            return {}

    def _cambiar_pagina_libreta(self, delta: int) -> None:
        self._libreta_pagina = max(0, getattr(self, "_libreta_pagina", 0) + delta)
        rows, ranking = getattr(self, "_libreta_last_pintura", (None, None))
        if rows is not None:
            self._pintar_libreta(rows, ranking_rows=ranking)

    def _ajustar_alto_tabla_libreta(self, tabla=None) -> None:
        """Alto exacto al contenido para que scrollee la PÁGINA, no la tabla."""
        tabla = tabla if tabla is not None else self.libreta_table
        alto = tabla.horizontalHeader().height() + 2 * tabla.frameWidth()
        for fila in range(tabla.rowCount()):
            alto += tabla.rowHeight(fila)
        tabla.setFixedHeight(max(alto + 6, 120))
