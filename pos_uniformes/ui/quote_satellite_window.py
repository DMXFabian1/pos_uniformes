"""Ventana satelite para gestion dedicada de Presupuestos."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
import sys
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4
import webbrowser

from PyQt6.QtCore import QDate, QSize, QStringListModel, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QComboBox,
    QCompleter,
)
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import Cliente, Empleada, EstadoPresupuesto, RolUsuario, Usuario
from pos_uniformes.services.active_filter_service import build_active_filter_tokens
from pos_uniformes.services.catalog_local_cache_service import (
    catalog_cache_saved_at,
    format_cache_age_label,
    load_catalog_cache,
    save_catalog_cache,
)
from pos_uniformes.services.catalog_school_link_service import list_all_active_links
from pos_uniformes.services.school_links_cache_service import load_school_links_cache, save_school_links_cache
from pos_uniformes.ui.dialogs.school_product_link_dialog import prompt_school_product_link_admin
from pos_uniformes.services.satellite_favorites_service import load_favorites, seed_favorites_from_bundle, toggle_favorite
from pos_uniformes.services.catalog_snapshot_service import load_catalog_snapshot_rows
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de
from pos_uniformes.services.nombres_empleadas_service import nombres_por_codigo
from pos_uniformes.services.pin_dueno_service import refrescar_copia_local as refrescar_copia_pin_dueno
from pos_uniformes.services.client_service import ClientService
from pos_uniformes.services.presupuesto_service import PresupuestoService
from pos_uniformes.services.offline_quote_storage_service import (
    delete_offline_quote,
    get_offline_quote,
    list_offline_quotes,
    save_offline_quote,
)
from pos_uniformes.services.quote_client_creation_feedback_service import build_quote_client_created_feedback
from pos_uniformes.services.quote_action_service import cancel_quote, emit_quote
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget
from pos_uniformes.services.quote_detail_service import QuoteDetailSnapshot, load_quote_detail_snapshot
from pos_uniformes.services.quote_editor_service import QuoteSavePayload, load_quote_editor_snapshot, save_quote_from_editor
from pos_uniformes.services.quote_kiosk_lookup_service import QuoteKioskLookupSnapshot, load_quote_kiosk_lookup_snapshot
from pos_uniformes.services.quote_snapshot_service import build_quote_history_input_rows, load_quote_snapshot_rows
from pos_uniformes.services.quote_whatsapp_service import build_quote_whatsapp_view
from pos_uniformes.services.sale_selected_client_service import find_active_sale_client_by_code
from pos_uniformes.services.sale_cart_update_service import update_sale_cart_item_quantity
from pos_uniformes.ui.dialogs.printable_text_dialog import open_printable_text_dialog
from pos_uniformes.ui.helpers.date_field_helper import configure_friendly_date_edit
from pos_uniformes.ui.helpers.flow_layout import FlowLayout
from pos_uniformes.ui.helpers.active_filter_chip_helper import rebuild_active_filter_chips
from pos_uniformes.ui.helpers.catalog_pagination_helper import build_catalog_pagination_view
from pos_uniformes.ui.helpers.quote_cart_view_helper import build_quote_cart_view, normalize_cart_row_index
from pos_uniformes.ui.helpers.quote_detail_helper import (
    build_empty_quote_detail_view,
    build_error_quote_detail_view,
    build_quote_detail_view,
)
from pos_uniformes.ui.helpers.quote_feedback_helper import build_quote_guard_feedback
from pos_uniformes.ui.helpers.quote_catalog_browser_helper import (
    build_quote_catalog_browser,
    build_quote_catalog_school_options,
)
from pos_uniformes.ui.helpers.quote_scanned_client_helper import build_quote_scanned_client_ui_state
from pos_uniformes.ui.helpers.quote_sports_uniform_helper import (
    add_quote_scan_variants,
    build_quote_presupuesto_inputs,
)
from pos_uniformes.ui.helpers.quote_guided_catalog_helper import build_favorites_catalog_view, build_guided_catalog_view
from pos_uniformes.ui.helpers.quote_kiosk_lookup_helper import (
    build_empty_quote_kiosk_lookup_view,
    build_error_quote_kiosk_lookup_view,
    build_quote_kiosk_lookup_view,
    build_quote_kiosk_recent_scan_rows,
    push_quote_kiosk_recent_scan,
)
from pos_uniformes.ui.helpers.quote_satellite_filter_helper import (
    build_quote_satellite_action_state,
    build_quote_satellite_rows,
)
from pos_uniformes.ui.helpers.quote_summary_helper import build_quote_summary_view
from pos_uniformes.ui.helpers.quote_table_row_helper import build_quote_table_row_views
from pos_uniformes.ui.styles.satellite_styles import build_satellite_stylesheet
from pos_uniformes.ui.helpers.sale_sports_uniform_helper import restore_sports_uniform_playera_price_if_needed
from pos_uniformes.utils.app_metadata import satellite_build_label, satellite_display_name, satellite_windows_icon_path
from pos_uniformes.utils.date_format import local_day_window
from pos_uniformes.ui.dialogs.inventory_label_dialog import build_inventory_label_dialog
from pos_uniformes.services.inventory_label_service import (
    InventoryLabelContext,
    load_inventory_label_context,
    precio_por_defecto_de_fila,
    render_inventory_label,
    render_inventory_label_from_cache_row,
)
from pos_uniformes.ui.helpers.satelite_textos_helper import (  # noqa: F401  (movidos 2026-11-30)
    _FAV_PIECE_ORDER,
    _build_cart_ticket_text,
    _build_offline_whatsapp_message,
    _build_sale_ticket_text,
    _build_snapshot_ticket_text,
    _encabezado_del_negocio,
    _fav_piece_sort_key,
    _guided_display_color_label,
    _guided_segment_label,
    _normalize_whatsapp_phone,
    _quote_result_message,
)
from pos_uniformes.ui.helpers.satelite_pantalla_helper import (  # noqa: F401  (movidos 2026-11-30)
    _asset_path,
    _catalog_row_icon,
    _clear_layout,
    _configure_satellite_table,
    _icon_from_asset,
    _icono_de_temporada,
    _level_icon,
    _reload_satellite_table_widget,
    _scaled_asset_pixmap,
    _style_badge,
    _style_badge_label,
    _table_item,
)
from pos_uniformes.ui.quote_satellite_libreta import (  # noqa: F401  (movidos 2026-11-30)
    LibretaDelKioskoMixin,
    _TarjetaEmpleada,
    _ajustar_alto_lista,
    _vacaciones_en_obra,
)

logger = logging.getLogger(__name__)


def _fecha_iso(valor) -> datetime | None:
    """Lee un ISO guardado en disco. None si no se puede."""
    try:
        return datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None

#: Los colores del kiosko para el semáforo compartido. La **regla** de cuándo
#: algo está en rojo vive en `conteo_mapa_service.semaforo`; aquí solo se
#: traduce a la paleta de la Libreta, que es la que usa esta pantalla.
_COLOR_SEMAFORO = {"rojo": "#b91c1c", "ambar": "#b45309", "verde": "#8a8177"}

SATELLITE_SEARCH_DEBOUNCE_MS = 300
SATELLITE_CATALOG_PAGE_SIZE = 25
SATELLITE_QUOTE_VALIDITY_DAYS = 7

try:
    from PyQt6.QtWidgets import QScroller as _QScroller
    _SCROLLER_GESTURE = _QScroller.ScrollerGestureType.LeftMouseButtonGesture
    _TOUCH_SCROLL_AVAILABLE = True
except Exception:
    _TOUCH_SCROLL_AVAILABLE = False


class _MeilisearchWorker(QThread):
    """Ejecuta operaciones de Meilisearch en segundo plano."""

    progress: pyqtSignal = pyqtSignal(str)
    finished: pyqtSignal = pyqtSignal(bool, str)  # (ok, mensaje)

    def __init__(self, mode: str) -> None:
        super().__init__()
        self._mode = mode  # 'start' | 'sync'

    def run(self) -> None:
        try:
            from pos_uniformes.services import meilisearch_service

            if self._mode == "start":
                if meilisearch_service.is_available():
                    self.finished.emit(True, "Meilisearch ya está corriendo.")
                    return
                self.progress.emit("Iniciando Meilisearch...")
                status = meilisearch_service.ensure_installed(on_progress=self.progress.emit)
                self.finished.emit(meilisearch_service.is_available(), status)

            elif self._mode == "sync":
                if not meilisearch_service.is_available():
                    self.progress.emit("Iniciando Meilisearch...")
                    meilisearch_service.ensure_installed(on_progress=self.progress.emit)
                    if not meilisearch_service.is_available():
                        self.finished.emit(False, "No se pudo iniciar Meilisearch.")
                        return
                self.progress.emit("Configurando índice...")
                meilisearch_service.configure_index()
                self.progress.emit("Indexando catálogo...")
                from pos_uniformes.database.connection import get_session
                with get_session() as session:
                    count = meilisearch_service.index_from_db(session)
                self.finished.emit(True, f"Catálogo re-indexado: {count} presentaciones.")

        except Exception as exc:  # noqa: BLE001
            self.finished.emit(False, f"Error: {exc}")


class _MeilisearchProgressDialog(QDialog):
    """Diálogo con barra de progreso para operaciones de Meilisearch."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedWidth(400)
        self.setModal(True)
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowCloseButtonHint
        )

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(28, 28, 28, 22)

        self._icon_label = QLabel("⚙️")
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_label.setStyleSheet("font-size:32px;")
        layout.addWidget(self._icon_label)

        self._status_label = QLabel("Iniciando...")
        self._status_label.setWordWrap(True)
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setStyleSheet("font-size:13px; color:#2f2a24;")
        layout.addWidget(self._status_label)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)
        self._bar.setFixedHeight(8)
        self._bar.setTextVisible(False)
        self._bar.setStyleSheet(
            "QProgressBar{border-radius:4px;background:#f0ebe4;}"
            "QProgressBar::chunk{border-radius:4px;background:#7b2d14;}"
        )
        layout.addWidget(self._bar)

        self._close_btn = QPushButton("Cerrar")
        self._close_btn.setEnabled(False)
        self._close_btn.clicked.connect(self.accept)
        layout.addWidget(self._close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def update_status(self, msg: str) -> None:
        self._status_label.setText(msg)

    def finish(self, success: bool, msg: str) -> None:
        self._icon_label.setText("✅" if success else "❌")
        self._status_label.setText(msg)
        self._bar.setRange(0, 100)
        self._bar.setValue(100 if success else 0)
        self._close_btn.setEnabled(True)


class _DoubleClickButton(QPushButton):
    """QPushButton que emite una señal dedicada al hacer doble clic."""

    from PyQt6.QtCore import pyqtSignal as _pyqtSignal
    double_clicked = _pyqtSignal()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


class _DoubleClickFrame(QFrame):
    """QFrame que emite una señal dedicada al hacer doble clic."""

    from PyQt6.QtCore import pyqtSignal as _pyqtSignal
    double_clicked = _pyqtSignal()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
        try:
            super().mouseDoubleClickEvent(event)
        except RuntimeError:
            pass


@dataclass
class GuidedFlowState:
    """Estado de navegación de la página de presupuesto guiado."""

    mode: str = "school"
    level: str = ""
    school: str = ""
    gender: str = "TODOS"
    profile: str = "TODOS"
    bucket: str = "TODOS"
    piece: str = ""
    product_key: str = ""
    sku: str = ""

    def reset(self, mode_key: str) -> None:
        self.mode = {"basics": "basics", "ropa": "ropa"}.get(mode_key, "school")
        self.level = ""
        self.school = ""
        self.gender = "TODOS"
        self.profile = "TODOS"
        self.bucket = "BASICO" if self.mode == "basics" else "TODOS"
        self.piece = ""
        self.product_key = ""
        self.sku = ""


# Escuelas por página en el paso guiado "Elige escuela".
_GUIDED_SCHOOLS_PER_PAGE = 9
# Modelos por página en el paso guiado "Modelos sugeridos".
# 8 = 2 filas de 4 en la pantalla del kiosko (evita la 3ª fila que obliga a scroll).
_GUIDED_MODELS_PER_PAGE = 8


def _paginate(options: list, page: int, per_page: int) -> tuple[list, int, int]:
    """Devuelve (opciones_de_la_pagina, pagina_ajustada, total_paginas).

    `page` se acota a [0, total_paginas-1]. Con lista vacía -> ([], 0, 1).
    """
    total = len(options)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    return options[start : start + per_page], page, total_pages


class QuoteSatelliteWindow(LibretaDelKioskoMixin, QMainWindow):
    # Emite el resultado del watchdog de reconexión desde el hilo de fondo al
    # hilo de UI: (rows | None, school_links | None). None = DB no disponible.
    _db_refresh_ready = pyqtSignal(object, object)
    # Avisa (en hilo de UI) que el cache de anuncios se refrescó desde la DB.
    _anuncios_ready = pyqtSignal()
    # El latido leyó la temporada de la tienda (en su hilo); el repintado va
    # por aquí al hilo de la UI. Un QTimer.singleShot desde un hilo de Python
    # no sirve: Qt solo arma timers en hilos suyos, así que la otra pantalla
    # nunca se enteraba del cambio (2026-10-10).
    _temporada_leida = pyqtSignal(str)
    # El latido (cada minuto, en su hilo) sabe antes que el watchdog (cada 5
    # min) si la PC principal se apagó o volvió (2026-11-25).
    _latido_sin_base = pyqtSignal()
    _latido_con_base = pyqtSignal()
    _conteo_banner_ready = pyqtSignal(object)   # lista de escuelas vencidas, o None si no se pudo
    # Lo de la sección Conteos, ya leído en un hilo (dict) — ver _refresh_conteos_vista.
    _conteos_datos_listos = pyqtSignal(object)
    # Hay versión nueva publicada en la PC principal (payload: la versión).
    _update_disponible = pyqtSignal(str)
    # False hasta el primer _refresh_catalog_snapshot: el reindex de arranque
    # ya corre en background, solo los refresh posteriores notifican de nuevo.
    _catalog_snapshot_loaded_once = False

    def __init__(
        self,
        user_id: int | None,
        offline_mode: bool = False,
        offline_catalog_cache: list[dict] | None = None,
    ) -> None:
        super().__init__()
        self.user_id = user_id
        # Cómo booteó la ventana. Si booteó sin DB se queda así toda la sesión:
        # no hay `user_id` ni catálogo en vivo, y volver a "en línea" a media
        # tarde dejaría la ventana a medias. Se reinicia y ya.
        self._arranco_offline = bool(offline_mode)
        # Estado de conectividad cacheado (lo mantiene el watchdog off-thread).
        # Arranca según cómo booteó la ventana: si booteó offline, la DB no está.
        # El despachador lo consulta para NO abrir conexiones que congelan la UI.
        self._db_online = not offline_mode
        self.current_username = ""
        self.current_full_name = ""
        self.current_role = RolUsuario.CAJERO
        self.quote_editing_id: int | None = None
        self.quote_cart: list[dict[str, object]] = []
        self.quote_rows: list[dict[str, object]] = []
        self.selected_quote_state = ""
        self.selected_quote_phone = ""
        self._current_share_snapshot: QuoteDetailSnapshot | None = None
        self.offline_saved_quotes_table: QTableWidget | None = None
        self.offline_saved_box: QGroupBox | None = None
        self._offline_selected_quote: dict | None = None
        self.lookup_snapshot: QuoteKioskLookupSnapshot | None = None
        self.lookup_history: list[QuoteKioskLookupSnapshot] = []
        self.catalog_snapshot_rows: list[dict[str, object]] = []
        self._sku_index: dict[str, dict[str, object]] = {}
        self.catalog_browser_visible_skus: tuple[str, ...] = ()
        self.catalog_browser_page_index = 0
        self.current_page_key = "kiosk"
        self.catalog_browser_debounce_timer = QTimer(self)
        self.catalog_browser_debounce_timer.setSingleShot(True)
        self.catalog_browser_debounce_timer.setInterval(SATELLITE_SEARCH_DEBOUNCE_MS)
        self.catalog_browser_debounce_timer.timeout.connect(self._run_catalog_browser_refresh)
        self._quote_filter_debounce_timer = QTimer(self)
        self._quote_filter_debounce_timer.setSingleShot(True)
        self._quote_filter_debounce_timer.setInterval(SATELLITE_SEARCH_DEBOUNCE_MS)
        self._quote_filter_debounce_timer.timeout.connect(self._handle_quote_filters_changed)
        seed_favorites_from_bundle()
        self._favorites: set[str] = load_favorites()
        self._school_links: list[dict] = load_school_links_cache()

        self._build_widgets()
        self._apply_icons()
        self._apply_styles()
        self._build_ui()
        self._bind_events()

        # Conectar ANTES de cualquier refresh: el arranque cache-first lanza
        # _start_background_db_refresh dentro de refresh_all, y si el worker
        # termina antes de este connect (PC principal apagada: el probe falla
        # en ~1ms) la señal se perdería y _db_refresh_running quedaría
        # atorado en True — watchdog muerto hasta reiniciar.
        self._db_refresh_ready.connect(self._on_db_refresh_ready)
        self._conteo_banner_ready.connect(self._on_conteo_banner_ready)
        self._conteos_datos_listos.connect(self._on_conteos_datos_listos)
        self._update_disponible.connect(self._ofrecer_actualizacion)
        # Buscar actualizaciones en background poco después de arrancar
        # (también hay botón manual en el admin Ctrl+Shift+A).
        QTimer.singleShot(20_000, self._buscar_actualizacion_en_background)

        if self.offline_mode:
            self._init_offline(offline_catalog_cache or [])
        else:
            self._load_operator_context()
            self._reset_quote_form()
            self._apply_lookup_view(build_empty_quote_kiosk_lookup_view())
            self._apply_catalog_detail(None)
            self._apply_guided_detail(None)
            self._refresh_recent_lookup_table()
            self.refresh_all(catalog_from_cache=True)

        QTimer.singleShot(0, self.kiosk_scan_input.setFocus)

        # Watchdog de reconexión: el modo (online/offline) se fija al arrancar,
        # pero la PC principal puede encenderse/apagarse después. Este timer
        # revisa la DB en segundo plano y refresca el catálogo cuando está
        # disponible — así el orden de encendido deja de importar y el satélite
        # nunca se queda con precios viejos ni se cae si la PC se apaga.
        # (la señal _db_refresh_ready se conecta arriba, antes del refresh)
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setInterval(300_000)  # cada 5 min
        self._reconnect_timer.timeout.connect(self._start_background_db_refresh)
        self._reconnect_timer.start()
        # Primer chequeo pronto (60 s) para tomar la PC si encendió tarde.
        QTimer.singleShot(60_000, self._start_background_db_refresh)

        # Heartbeat de presencia: este satélite se registra y late cada 60 s para
        # que el punto de control (Mac / satélite-servidor / PWA) sepa que está
        # encendido y pueda dirigirle anuncios. Off-thread, best-effort.
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(60_000)
        self._heartbeat_timer.timeout.connect(self._enviar_heartbeat)
        self._heartbeat_timer.start()
        # Aviso de mensajes nuevos del buzón entre PCs (2026-10-15).
        try:
            from pos_uniformes.ui.helpers.buzon_aviso import BuzonAviso

            self._buzon_aviso = BuzonAviso(self)
        except Exception:  # noqa: BLE001 — un aviso nunca impide abrir el kiosko
            logger.exception("No se pudo poner el aviso del buzón")
        QTimer.singleShot(3_000, self._enviar_heartbeat)  # primer latido pronto

        # Despachador de trabajos: si esta PC imprime local (es el satélite
        # físico con las impresoras), drena la cola que le mandan el POS/kiosko.
        self._trabajo_dispatcher = None
        QTimer.singleShot(2_000, self._start_trabajo_dispatcher)

        # Banner de conteo pendiente: chequeo inicial + periódico (cada 10 min).
        QTimer.singleShot(4_000, self._refresh_conteo_banner)
        self._conteo_banner_timer = QTimer(self)
        self._conteo_banner_timer.setInterval(600_000)
        self._conteo_banner_timer.timeout.connect(self._refresh_conteo_banner)
        self._conteo_banner_timer.start()
        # Nota: NO se imprimen órdenes de conteo automáticamente. El banner solo
        # avisa qué escuelas están vencidas; la impresión es manual desde
        # "Imprimir orden de conteo" (el trabajador elige la escuela).

        # Cartelera de anuncios: overlay a pantalla completa con los anuncios que
        # se difunden a todos los satélites (cartelera al estar inactivo + aviso
        # inmediato). Se crea diferido para no bloquear el arranque de la ventana.
        self._anuncio_cartelera = None
        self._anuncio_listener = None
        self._anuncio_inmediato_pendiente = None
        self._anuncios_ready.connect(self._on_anuncios_ready)
        self._temporada_leida.connect(self._repintar_si_cambio_la_temporada)
        self._latido_sin_base.connect(self.marcar_sin_conexion)
        self._latido_con_base.connect(self._volvio_la_base)
        QTimer.singleShot(2_500, self._setup_anuncio_cartelera)

    def _start_trabajo_dispatcher(self) -> None:
        """Arranca el despachador solo si esta máquina está en modo LOCAL.

        En modo LOCAL esta PC tiene las impresoras: además de imprimir sus
        propios tickets, drena la cola de trabajos enviados por otras máquinas.
        En modo SATÉLITE (envía a otra PC) no despacha nada.
        """
        try:
            from pos_uniformes.services.print_routing_cache_service import (
                impresoras_de_esta_pc,
            )

            # Sin impresoras no hay nada que despachar. Antes esto miraba el
            # modo; ahora mira qué sabe imprimir esta PC, que es lo mismo
            # cuando tiene todas y lo correcto cuando tiene algunas.
            if not impresoras_de_esta_pc():
                return

            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.trabajo_dispatcher import TrabajoDispatcher
            from pos_uniformes.ui.helpers.trabajo_print_handlers import build_handlers

            from pos_uniformes.services.print_routing_cache_service import tipos_que_atiende
            from pos_uniformes.ui.helpers.servidor_impresion_runner import mi_identificador

            self._trabajo_dispatcher = TrabajoDispatcher(
                get_session,
                build_handlers(),
                # Qué atiende ESTA PC. None = todos, como siempre. Importa desde
                # que hay dos servidores: sin esto, el que tiene impresora de
                # tickets pero no las Brother reclamaría etiquetas y las dejaría
                # en ERROR (2026-10-07).
                tipos=tipos_que_atiende(),
                para=mi_identificador(),
                schedule=QTimer.singleShot,
                on_event=self._on_trabajo_event,
                # No abrir conexión (que bloquea el hilo de UI hasta el
                # connect_timeout) mientras el watchdog sepa que la DB está caída.
                connectivity_probe=lambda: self._db_online,
            )
            self._trabajo_dispatcher.start()
        except Exception:  # noqa: BLE001 — nunca impedir que la ventana funcione
            self._trabajo_dispatcher = None
            return

        # LISTEN/NOTIFY: despacha al instante cuando llega un trabajo. Si no se
        # puede (driver/conexión), el polling del despachador sigue de respaldo.
        try:
            from pos_uniformes.ui.helpers.trabajo_listener import TrabajoNotifyListener

            self._trabajo_listener = TrabajoNotifyListener(self)
            self._trabajo_listener.notificado.connect(self._trabajo_dispatcher.drain)
            self._trabajo_listener.start()
        except Exception:  # noqa: BLE001
            self._trabajo_listener = None

        # Limpieza periódica de trabajos terminados viejos.
        self._trabajo_cleanup_timer = QTimer(self)
        self._trabajo_cleanup_timer.setInterval(6 * 60 * 60 * 1000)  # cada 6h
        self._trabajo_cleanup_timer.timeout.connect(self._limpiar_trabajos_viejos)
        self._trabajo_cleanup_timer.start()
        QTimer.singleShot(300_000, self._limpiar_trabajos_viejos)  # una vez a los 5 min

        # Servidor de impresión sin impresora de tickets elegida: avisar. Si no,
        # los tickets van a la predeterminada de Windows y se marcan "impresos"
        # sin salir papel. Diferido para no bloquear el arranque de la ventana.
        QTimer.singleShot(1_500, self._advertir_impresora_tickets_sin_elegir)

    def _advertir_impresora_tickets_sin_elegir(self) -> None:
        """Avisa (una vez, al arrancar el servidor) si falta elegir impresora."""
        try:
            from pos_uniformes.services.ticket_print_settings_cache_service import (
                falta_impresora_tickets,
            )

            if not falta_impresora_tickets():
                return
        except Exception:  # noqa: BLE001
            return
        QMessageBox.warning(
            self,
            "Falta elegir la impresora de tickets",
            "Esta PC es el Servidor de impresión pero no tiene una impresora de "
            "tickets elegida.\n\nLos tickets saldrán por la impresora "
            "PREDETERMINADA de Windows (que puede no ser la térmica) y se marcarán "
            "como impresos aunque no salga papel.\n\n"
            "Ve a Ctrl+Shift+A → 🖨 Impresoras y elige la impresora térmica.",
        )

    def _limpiar_trabajos_viejos(self) -> None:
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services import trabajos_service as trabajos_svc

            with get_session() as session:
                n = trabajos_svc.limpiar_trabajos_viejos(session, dias=7)
                session.commit()
            if n:
                import logging

                logging.getLogger(__name__).info("Limpieza: %s trabajo(s) viejos borrados", n)
        except Exception:  # noqa: BLE001 — la limpieza nunca debe molestar
            pass

    def _on_trabajo_event(self, trabajo_id, estado, error) -> None:
        import logging

        msg = f"[despachador] trabajo {trabajo_id} -> {estado.value}"
        if error:
            logging.getLogger(__name__).warning("%s: %s", msg, error)
        else:
            logging.getLogger(__name__).info(msg)

        # Si el panel de la cola está abierto, refrescarlo en vivo.
        panel = getattr(self, "_dispatcher_panel", None)
        if panel is not None:
            try:
                panel.refresh()
            except Exception:  # noqa: BLE001
                pass

    def closeEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        # C1: operaciones cobradas sin anotar → preguntar antes de cerrar.
        # Cerrar no las borra (están en disco), pero se avisa.
        venta = getattr(self, "quick_sale_widget", None)
        if venta is not None:
            try:
                puede = venta.confirmar_cierre()
            except Exception:  # noqa: BLE001 — revisar nunca impide cerrar
                logging.getLogger(__name__).exception("No se pudo revisar lo pendiente al cerrar")
                puede = True
            if not puede:
                event.ignore()
                return
        for attr in ("_trabajo_listener", "_anuncio_listener"):
            listener = getattr(self, attr, None)
            if listener is not None:
                try:
                    listener.stop()
                    listener.wait(1000)
                except Exception:  # noqa: BLE001
                    pass
        for attr in ("_camera_wall_dialog", "_camera_playback_dialog"):
            camaras = getattr(self, attr, None)
            if camaras is not None:
                try:
                    camaras.close()
                except Exception:  # noqa: BLE001
                    pass
        super().closeEvent(event)

    @property
    def offline_mode(self) -> bool:
        """¿Estamos sin la PC principal AHORA MISMO?

        Antes era un valor fijo del arranque, y ahí estaba el problema que vio
        Daniel (01/10): si la PC principal se apagaba a media tarde, la ventana
        seguía creyéndose en línea. Las treinta decisiones que cuelgan de esto
        —el gafete, los tickets, los conteos, la libreta— tomaban el camino de
        la base y se quedaban esperando el timeout de cinco segundos *cada vez*.
        Eso es lo que se sentía como "empezó a fallar".

        Ahora sigue a la realidad: lo que ya sabía hacer sin conexión lo hace
        apenas se cae, sin reiniciar nada.
        """
        # Con getattr porque algunas pruebas arman la ventana sin __init__:
        # sin estado conocido se asume en línea, que es como arranca en la tienda.
        return getattr(self, "_arranco_offline", False) or not getattr(self, "_db_online", True)

    @offline_mode.setter
    def offline_mode(self, valor: bool) -> None:
        """Forzar el modo local a mano (lo usan las pruebas y el menú admin).

        Simétrico, igual que en el arranque: ponerlo en False quiere decir
        «estamos en línea», no solo «no booteó offline». Si no se repusiera
        `_db_online`, apagarlo nunca volvería a encenderlo.
        """
        self._arranco_offline = bool(valor)
        self._db_online = not bool(valor)

    @property
    def db_en_linea(self) -> bool:
        """Lo que el watchdog vio la última vez. Sin estado: se asume que sí."""
        return bool(getattr(self, "_db_online", True))

    def marcar_sin_conexion(self) -> None:
        """La PC principal no contestó: anotarlo YA, sin esperar al watchdog.

        El watchdog pasa cada cinco minutos. Sin esto, entre que se cae y que
        él se entera, cada operación vuelve a intentar la base y vuelve a
        esperar su timeout — una venta tras otra, con el cliente enfrente. El
        primero que choca con la pared le avisa a los demás.
        """
        if not self._db_online:
            return
        self._db_online = False
        try:
            self._set_db_connectivity_banner(online=False)
        except Exception:  # noqa: BLE001 — avisar nunca puede tumbar la venta
            pass

    def _volvio_la_base(self) -> None:
        """El latido volvió a ver la PC principal: el watchdog confirma, trae el
        catálogo y regresa al modo en línea (sin esperar sus cinco minutos)."""
        if not self.db_en_linea:
            self._start_background_db_refresh()

    def _start_background_db_refresh(self) -> None:
        """Lanza un hilo que revisa la DB y trae catálogo fresco si se puede."""
        if getattr(self, "_db_refresh_running", False):
            return
        self._db_refresh_running = True
        import threading

        def _worker() -> None:
            rows = None
            links = None
            anuncios_ok = False
            acuses_subidos: list = []
            try:
                from pos_uniformes.services.satellite_startup_service import probe_database_host
                if probe_database_host():
                    with get_session() as session:
                        rows = load_catalog_snapshot_rows(session)
                        # Las fotos de los modelos, al disco de este kiosko:
                        # solo las que falten (por hash), en este mismo hilo
                        # de fondo. La cuadrícula las lee de ahí (2026-10-20).
                        try:
                            from pos_uniformes.services import foto_local_cache_service as foto_cache

                            foto_cache.sincronizar(session, rows)
                        except Exception:  # noqa: BLE001 — sin fotos, el catálogo sigue
                            logger.debug("No se pudieron sincronizar las fotos", exc_info=True)
                        try:
                            nombres_por_codigo(session)   # y su copia local, para sin red
                        except Exception:  # noqa: BLE001
                            pass
                        # La copia local del PIN del dueño, para validarlo sin red.
                        refrescar_copia_pin_dueno(session)
                        try:
                            links = list_all_active_links(session)
                        except Exception:  # noqa: BLE001
                            links = None
                        # Baja los anuncios DIRIGIDOS a este satélite y los cachea
                        # localmente para que la cartelera funcione aun con el
                        # servidor apagado. De paso, late (presencia).
                        try:
                            from pos_uniformes.services.anuncio_service import filas_para_cache
                            from pos_uniformes.services.anuncio_local_cache_service import (
                                save_anuncios_cache,
                            )
                            from pos_uniformes.services.satellite_identity_service import (
                                get_satellite_id,
                                get_satellite_name,
                            )
                            from pos_uniformes.services.satelite_registry_service import registrar

                            mi_id = get_satellite_id()
                            registrar(session, mi_id, get_satellite_name())
                            session.commit()
                            # Primero los acuses que quedaron esperando: si se
                            # suben después del cache, el aviso ya acusado
                            # volvería a bajar y a salir en pantalla.
                            try:
                                from pos_uniformes.services import (
                                    acuse_local_queue_service as cola_acuses,
                                )

                                acuses_subidos = cola_acuses.drenar(session)
                            except Exception:  # noqa: BLE001
                                acuses_subidos = []
                            save_anuncios_cache(filas_para_cache(session, para=mi_id))
                            anuncios_ok = True
                        except Exception:  # noqa: BLE001
                            anuncios_ok = False
            except Exception:  # noqa: BLE001 — nunca tumbar por el watchdog
                rows = None
                links = None
            finally:
                # Resetear ANTES de emitir: si la emisión se perdiera por
                # cualquier razón, el watchdog no debe quedar atorado.
                self._db_refresh_running = False
                self._db_refresh_ready.emit(rows, links)
                if anuncios_ok:
                    self._anuncios_ready.emit()
                for subido in acuses_subidos:
                    self._avisar_acuse_atrasado(subido)

        threading.Thread(target=_worker, daemon=True, name="satellite-db-watchdog").start()

    def _on_db_refresh_ready(self, rows, links) -> None:
        """Slot en hilo de UI: aplica el catálogo fresco (o marca sin conexión)."""
        self._db_refresh_running = False
        if not rows:
            # DB no disponible ahora — seguimos con el cache, sin cerrar nada.
            self._db_online = False
            self._set_db_connectivity_banner(online=False)
            return
        self._db_online = True
        # El servidor volvió: drena de una lo que se haya acumulado en la cola.
        disp = getattr(self, "_trabajo_dispatcher", None)
        if disp is not None:
            QTimer.singleShot(0, disp.drain)
        self.catalog_snapshot_rows = rows
        self._rebuild_sku_index()
        try:
            save_catalog_cache(rows)
        except Exception:  # noqa: BLE001
            pass
        if links is not None:
            self._school_links = links
            try:
                save_school_links_cache(links)
            except Exception:  # noqa: BLE001
                pass
        # Repintar lo que muestra el catálogo: con el arranque cache-first,
        # este es el camino por el que llegan las filas frescas — sin esto,
        # el navegador y el combo de niveles se quedan con el cache de disco.
        self._rebuild_catalog_level_combo()
        self._refresh_catalog_browser()
        self._refresh_guided_browser()
        self._set_db_connectivity_banner(online=True)

    def _set_db_connectivity_banner(self, *, online: bool) -> None:
        """Actualiza el banner según la conectividad detectada en runtime."""
        if online:
            # Con conexión: ocultar el banner de modo local (si estaba).
            if not self.offline_mode:
                self.offline_banner.setVisible(False)
            else:
                self.offline_banner.setText(
                    "Catalogo actualizado desde la PC principal. "
                    "Reinicia para operar en linea completa."
                )
                self.offline_banner.setVisible(True)
        else:
            saved_at = catalog_cache_saved_at()
            age_text = format_cache_age_label(saved_at) if saved_at else "cache local"
            # Lo primero es decirle que NO cierre nada. Un banner que solo
            # informa de la falla invita a apagar y volver a abrir, que es lo
            # peor que puede hacerse con ventas a medias.
            self.offline_banner.setText(
                "Sin conexión con la PC principal — "
                "puedes seguir vendiendo, todo se guarda y se sube solo cuando vuelva. "
                f"(Catálogo {age_text}.)"
            )
            self.offline_banner.setVisible(True)

    def _init_offline(self, cache_rows: list[dict]) -> None:
        """Inicializa la ventana en modo local sin tocar la base de datos."""
        self.catalog_snapshot_rows = cache_rows
        self._rebuild_sku_index()
        self.operator_label.setText("Modo local")

        # Mostrar banner con antiguedad del cache
        saved_at = catalog_cache_saved_at()
        age_text = format_cache_age_label(saved_at) if saved_at else "cache local disponible"
        self.offline_banner.setText(
            f"Modo local \u2014 Catalogo {age_text}. "
            "Enciende la PC principal para datos en vivo."
        )
        self.offline_banner.setVisible(True)

        # Deshabilitar pestanas que requieren base de datos
        self.nav_search_button.setEnabled(True)
        self.nav_search_button.setToolTip("Presupuestos guardados localmente")
        self.nav_share_button.setEnabled(True)
        self.nav_share_button.setToolTip("Compartir presupuesto guardado localmente")
        self.refresh_button.setEnabled(False)
        self.refresh_button.setToolTip("Sin conexion con la PC principal")
        # Presupuesto: tab habilitado pero guardado a DB desactivado — emit local disponible
        self.nav_quote_button.setToolTip("Modo local — solo emision por WhatsApp")

        self._reset_quote_form()
        self._apply_lookup_view(build_empty_quote_kiosk_lookup_view())
        self._apply_catalog_detail(None)
        self._apply_guided_detail(None)
        self._refresh_recent_lookup_table()

        # Refrescar vistas que no necesitan DB
        self._refresh_catalog_snapshot_from_cache()
        self._refresh_catalog_browser()
        self._refresh_offline_saved_list()
        self._refresh_offline_quotes()
        self._refresh_guided_browser()
        self._refresh_tariff_schools()
        self._set_status("Modo local — catalogo guardado disponible.")

    def _build_widgets(self) -> None:
        self.operator_label = QLabel("Sin operador")
        self.version_label = QLabel(satellite_build_label())
        self.status_label = QLabel("Listo.")
        self.offline_banner = QLabel("")
        self.offline_banner.setObjectName("offlineBanner")
        self.offline_banner.setWordWrap(True)
        self.offline_banner.setVisible(False)
        self.quick_scan_input = QLineEdit()
        self.quick_scan_button = QPushButton("Escanear")
        self.refresh_button = QPushButton("Refrescar")
        self.exit_button = QPushButton("Salir")
        self.page_stack = QStackedWidget()
        self.page_stack.setFrameShape(QFrame.Shape.NoFrame)
        self.nav_button_group = QButtonGroup(self)
        self.nav_kiosk_button = QPushButton("Kiosko")
        self.nav_catalog_button = QPushButton("Catálogo")
        self.nav_guided_button = QPushButton("Presupuesto guiado")
        self.nav_quote_button = QPushButton("Presupuesto")
        self.nav_quicksale_button = QPushButton("Venta rápida")
        self.nav_share_button = QPushButton("Compartir")
        self.nav_search_button = QPushButton("Buscar")
        self.nav_tariff_button = QPushButton("Tarifarios")
        self.nav_libreta_button = QPushButton("Libreta")
        # "Calendario" solo muestra qué escuela toca contar. El trabajo de
        # conteo (imprimir hoja, capturar, seguir una jornada) vive en su
        # propia sección "Conteos".
        self.nav_calendario_button = QPushButton("Calendario")
        self.nav_conteos_button = QPushButton("Conteos")
        # "Cámaras" abre el visor del DVR en ventana aparte (no es una página
        # del stack): empleadas ven solo entradas, admin con PIN ve todas.
        self.nav_camaras_button = QPushButton("Cámaras")
        # Botón oculto (decisión de Daniel, 2026-09-10): su lugar en la barra lo
        # toma "Conteos". El visor sigue vivo y a la mano con Ctrl+Shift+C; para
        # restaurar el botón basta quitar esta línea.
        self.nav_camaras_button.setVisible(False)
        # "Tarifarios" oculto (decisión de Daniel, 2026-09-02): su lugar lo
        # toma "Libreta". La página y su código siguen vivos; para restaurarla
        # basta quitar esta línea.
        self.nav_tariff_button.setVisible(False)
        # Ocultos temporalmente (2026-07-05, decisión de Daniel): "Presupuesto"
        # y "Buscar" no se usan en piso por ahora — las páginas siguen vivas y
        # se retomarán después; para restaurarlas basta quitar estas 2 líneas.
        self.nav_quote_button.setVisible(False)
        self.nav_search_button.setVisible(False)
        # Sección "Catálogo" oculta (decisión de Daniel, 2026-07-11): no se usa
        # en piso. La página sigue viva; para restaurarla, quitar esta línea y la
        # del botón "Abrir catalogo" más abajo.
        self.nav_catalog_button.setVisible(False)
        self.sidebar_total_label = QLabel("$0.00")
        self.sidebar_summary_label = QLabel("Sin piezas en el presupuesto actual.")
        self.sidebar_items_count_label = QLabel("0 lineas | 0 pzas")
        self.sidebar_items_scroll = QScrollArea()
        self.sidebar_items_content = QWidget()
        self.sidebar_items_layout = QVBoxLayout()
        self.kiosk_open_quote_button = QPushButton("Ver presupuesto")
        # Navega a la página "Presupuesto" (oculta temporalmente) — se oculta junto.
        self.kiosk_open_quote_button.setVisible(False)
        self.kiosk_open_search_button = QPushButton("Abrir catalogo")
        # Atajo a la sección "Catálogo" (oculta) — se oculta junto.
        self.kiosk_open_search_button.setVisible(False)
        self.kiosk_budget_total_label = QLabel("$0.00")
        self.kiosk_budget_summary_label = QLabel("Sin piezas en el presupuesto actual.")
        self.catalog_school_combo = QComboBox()
        self.catalog_include_general_combo = QComboBox()
        self.catalog_search_input = QLineEdit()
        self.catalog_qty_spin = QSpinBox()
        self.catalog_refresh_button = QPushButton("Refrescar")
        self.catalog_add_button = QPushButton("Agregar al presupuesto")
        self.catalog_print_label_button = QPushButton("Imprimir etiqueta")
        self.catalog_status_label = QLabel("Sin catalogo cargado.")
        self.catalog_active_filters_wrap = QWidget()
        self.catalog_active_filters_flow_layout = None
        self.catalog_pagination_label = QLabel("0 de 0 | p. 1/1")
        self.catalog_previous_page_button = QPushButton("Anterior")
        self.catalog_next_page_button = QPushButton("Siguiente")
        self.catalog_table = QTableWidget()
        self.catalog_visual_icon_label = QLabel()
        self.catalog_detail_title_label = QLabel("Sin seleccion.")
        self.catalog_detail_meta_label = QLabel("")
        self.catalog_detail_notes_label = QLabel("")
        self.catalog_level_combo = QComboBox()
        self._gfs = GuidedFlowState()
        self.guided_status_label = QLabel("Empieza eligiendo una ruta.")
        self.guided_path_label = QLabel("Uniformes > sin nivel > sin escuela > Todos")
        self.guided_empty_label = QLabel("Selecciona una ruta para comenzar.")
        self.guided_qty_spin = QSpinBox()
        self.guided_add_button = QPushButton("Agregar al presupuesto")
        self.guided_print_label_button = QPushButton("Imprimir etiqueta")
        self.guided_favorites_button = QPushButton("♥ Favoritos")
        # Los controles de Meilisearch viven en el menú admin (Ctrl+Shift+A);
        # el header solo muestra un indicador pasivo ●/○. Los botones siguen
        # existiendo (sin agregarse a ningún layout) para no romper wiring.
        self.guided_reindex_button = QPushButton("↻ Sync")
        self.guided_meilisearch_btn = QPushButton("○ Meilisearch")
        self.guided_meili_indicator = QLabel("○")
        self.guided_reset_button = QPushButton("Limpiar pasos")
        self.guided_basics_button = QPushButton("Piezas generales")
        self.guided_visual_icon_label = QLabel()
        self.guided_detail_title_label = QLabel("Sin seleccion.")
        self.guided_detail_meta_label = QLabel("")
        self.guided_detail_notes_label = QLabel("")
        self.guided_mode_buttons: dict[str, QPushButton] = {}
        self.guided_level_buttons: dict[str, QPushButton] = {}
        self.guided_school_buttons: dict[str, QPushButton] = {}
        # Paginación del paso "Elige escuela".
        self._guided_school_all_options: list = []
        self._guided_school_option_keys: list | None = None
        self._guided_school_page: int = 0
        self.guided_gender_buttons: dict[str, QPushButton] = {}
        self.guided_profile_buttons: dict[str, QPushButton] = {}
        self.guided_bucket_buttons: dict[str, QPushButton] = {}
        self.guided_piece_buttons: dict[str, QPushButton] = {}
        self.guided_variant_buttons: dict[str, QPushButton] = {}
        self.guided_product_buttons: dict[str, QPushButton] = {}
        # Paginación del paso "Modelos sugeridos".
        self._guided_product_all_cards: list = []
        self._guided_product_key_set: frozenset | None = None
        self._guided_product_page: int = 0

        # Búsqueda rápida Meilisearch
        self.guided_search_input = QLineEdit()
        self.guided_search_input.setPlaceholderText("Buscar producto rapido…")
        self.guided_search_input.setClearButtonEnabled(True)
        self._guided_search_timer = QTimer()
        self._guided_search_timer.setSingleShot(True)
        self._guided_search_timer.setInterval(250)
        self._guided_search_timer.timeout.connect(self._run_guided_search)
        self.guided_search_input.textChanged.connect(self._on_guided_search_text_changed)
        self.guided_search_input.returnPressed.connect(self._run_guided_search)
        self._guided_search_input_submitted = False
        # Completer predictivo
        self._search_completer_model = QStringListModel()
        self._search_completer = QCompleter(self._search_completer_model, self)
        self._search_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._search_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._search_completer.setMaxVisibleItems(8)
        self._search_completer.activated.connect(self._on_search_suggestion_selected)
        self.guided_search_input.setCompleter(self._search_completer)
        self._suggest_timer = QTimer()
        self._suggest_timer.setSingleShot(True)
        self._suggest_timer.setInterval(150)
        self._suggest_timer.timeout.connect(self._update_search_suggestions)
        self._guided_steps_widget: QFrame | None = None
        self._guided_detail_widget: QFrame | None = None
        self._search_results_widget: QWidget | None = None
        self._search_results_layout: QVBoxLayout | None = None
        self._selected_search_btn: _DoubleClickButton | None = None

        self.kiosk_scan_input = QLineEdit()
        self.kiosk_qty_spin = QSpinBox()
        self.kiosk_lookup_button = QPushButton("Consultar")
        self.kiosk_add_button = QPushButton("Agregar al presupuesto")
        self.kiosk_lookup_sku_label = QLabel("")
        self.kiosk_lookup_product_label = QLabel("")
        self.kiosk_lookup_talla_label = QLabel("")
        self.kiosk_lookup_price_label = QLabel("$0.00")
        self.kiosk_lookup_status_label = QLabel("")
        self.kiosk_lookup_detail_label = QLabel("")
        self.kiosk_lookup_context_label = QLabel("")
        self.kiosk_lookup_notes_label = QLabel("")
        self.kiosk_visual_icon_label = QLabel()

        # Al cambiar de temporada, el dibujo del hueco cambia con ella (si no
        # hay producto puesto). Se vio el 10/10: la barra ya decía Halloween y
        # el hueco seguía con la catrina, porque solo se pintaba al construir.
        def _releer_hueco() -> None:
            if getattr(self, "lookup_snapshot", None) is None:
                self.kiosk_visual_icon_label.setPixmap(self._icono_del_hueco())

        self.kiosk_visual_icon_label.releer_temporada = _releer_hueco
        self.kiosk_recent_table = QTableWidget()

        self.quote_folio_input = QLabel()
        self.quote_client_combo = QComboBox()
        self.quote_create_client_button = QPushButton("Nuevo cliente")
        self.quote_school_scope_combo = QComboBox()
        self.quote_validity_input = QDateEdit()
        self.quote_note_input = QTextEdit()
        self.quote_draft_button = QPushButton("Guardar borrador")
        self.quote_emit_button = QPushButton("Emitir")
        self.quote_print_cart_button = QPushButton("Imprimir")
        self.quote_qty_down_button = QPushButton("-1")
        self.quote_qty_up_button = QPushButton("+1")
        self.quote_remove_button = QPushButton("Quitar linea")
        self.quote_clear_button = QPushButton("Vaciar")
        self.quote_cart_table = QTableWidget()
        self.quote_total_label = QLabel("$0.00")
        self.quote_summary_label = QLabel("Presupuesto vacio.")
        self.quote_school_summary_label = QLabel("Sin escuelas activas.")

        self.quote_search_input = QLineEdit()
        self.quote_state_combo = QComboBox()
        self.quote_refresh_button = QPushButton("Refrescar")
        self.quote_resume_button = QPushButton("Reanudar")
        self.quote_emit_selected_button = QPushButton("Emitir seleccionado")
        self.quote_action_hint_label = QLabel("")
        self.quote_open_share_button = QPushButton("Compartir")
        self.quote_whatsapp_button = QPushButton("Compartir por WhatsApp")
        self.quote_print_button = QPushButton("Imprimir")
        self.quote_cancel_button = QPushButton("Cancelar")
        self.quote_status_label = QLabel("Sin presupuestos cargados.")
        self.quote_table = QTableWidget()
        self.quote_customer_label = QLabel("Sin detalle.")
        self.quote_meta_label = QLabel("")
        self.quote_notes_label = QLabel("")
        self.quote_detail_table = QTableWidget()
        self.share_status_label = QLabel("Selecciona un presupuesto desde Buscar.")
        self.share_customer_label = QLabel("Sin detalle.")
        self.share_meta_label = QLabel("")
        self.share_notes_label = QLabel("")
        self.share_detail_table = QTableWidget()
        self.share_back_search_button = QPushButton("Ir a buscar")
        self.share_refresh_button = QPushButton("Recargar detalle")
        # — Tarifario widgets —
        self.tariff_school_combo = QComboBox()
        self.tariff_generate_button = QPushButton("Generar tarifario")
        self.tariff_print_button = QPushButton("Imprimir")
        self.tariff_preview = QTextEdit()
        self.tariff_preview.setReadOnly(True)
        self._current_tariff: dict | None = None

    def _apply_icons(self) -> None:
        nav_icons = {
            self.nav_kiosk_button: _icon_from_asset("kiosk_icons/kiosk_scan.svg"),
            self.nav_catalog_button: _icon_from_asset("kiosk_icons/catalog_grid.svg"),
            self.nav_guided_button: _icon_from_asset("kiosk_icons/quote_stack.svg"),
            self.nav_quote_button: _icon_from_asset("kiosk_icons/quote_stack.svg"),
            self.nav_quicksale_button: _icon_from_asset("kiosk_icons/kiosk_scan.svg"),
            self.nav_share_button: _icon_from_asset("kiosk_icons/share_send.svg"),
            self.nav_search_button: _icon_from_asset("kiosk_icons/search_quote.svg"),
            self.nav_tariff_button: _icon_from_asset("kiosk_icons/catalog_grid.svg"),
            self.nav_libreta_button: _icon_from_asset("kiosk_icons/quote_stack.svg"),
            self.nav_calendario_button: _icon_from_asset("kiosk_icons/calendar.svg"),
            self.nav_conteos_button: _icon_from_asset("kiosk_icons/conteo.svg"),
            self.nav_camaras_button: _icon_from_asset("kiosk_icons/search_quote.svg"),
        }
        for button, icon in nav_icons.items():
            button.setIcon(icon)
            button.setIconSize(QSize(20, 20))

        self.kiosk_lookup_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton))
        self.kiosk_lookup_button.setIconSize(QSize(18, 18))
        self.kiosk_add_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogApplyButton))
        self.kiosk_add_button.setIconSize(QSize(18, 18))
        self.catalog_add_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogApplyButton))
        self.catalog_add_button.setIconSize(QSize(18, 18))
        self.guided_add_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogApplyButton))
        self.guided_add_button.setIconSize(QSize(18, 18))
        self.quote_open_share_button.setIcon(_icon_from_asset("kiosk_icons/share_send.svg"))
        self.quote_open_share_button.setIconSize(QSize(18, 18))

    def _apply_styles(self) -> None:
        self.setStyleSheet(build_satellite_stylesheet(self._tema_de_hoy()))

    def _build_ui(self) -> None:
        self.setWindowTitle(f"{satellite_display_name()} | {satellite_build_label()}")
        self.resize(1560, 980)
        icon_path = satellite_windows_icon_path()
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))

        # La barra se adorna sola según la temporada (Daniel, 07/10). El motivo
        # va al fondo, detrás del título y del operador, que es lo que se lee.
        from pos_uniformes.ui.helpers.barra_de_temporada import TarjetaConTemporada

        header_card = TarjetaConTemporada()
        self.header_card = header_card
        header_card.setObjectName("satHeaderCard")
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(16, 12, 16, 12)
        header_layout.setSpacing(10)
        title_layout = QVBoxLayout()
        title_layout.setSpacing(2)
        title = QLabel(satellite_display_name())
        title.setObjectName("satTitle")
        self.operator_label.setObjectName("satMeta")
        self.version_label.setObjectName("satMeta")
        self.status_label.setObjectName("satStatus")
        title_layout.addWidget(title)
        title_layout.addWidget(self.version_label)
        title_layout.addWidget(self.operator_label)
        header_layout.addLayout(title_layout, 1)
        header_layout.addWidget(self.status_label, 1, Qt.AlignmentFlag.AlignRight)
        self.refresh_button.setObjectName("secondaryButton")
        self.exit_button.setObjectName("exitButton")
        header_layout.addWidget(self.refresh_button)
        header_layout.addWidget(self.exit_button)
        header_card.setLayout(header_layout)

        content = QWidget()
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(14)
        content_layout.addWidget(self._build_sidebar())
        content_layout.addWidget(self._build_page_stack(), 1)
        content.setLayout(content_layout)

        root = QWidget()
        root_layout = QVBoxLayout()
        root_layout.setContentsMargins(18, 18, 18, 18)
        root_layout.setSpacing(14)
        root_layout.addWidget(header_card)
        root_layout.addWidget(self.offline_banner)
        root_layout.addWidget(content, 1)
        root.setLayout(root_layout)
        self.setCentralWidget(root)
        self._set_page("kiosk")
        self._apply_touch_scrolling()

    def _apply_touch_scrolling(self) -> None:
        """Activa scroll por arrastre en todas las tablas y areas scrollables."""
        if not _TOUCH_SCROLL_AVAILABLE:
            return
        for widget in (
            self.catalog_table,
            self.kiosk_recent_table,
            self.quote_table,
            self.share_detail_table,
            self.quote_cart_table,
        ):
            _QScroller.grabGesture(widget.viewport(), _SCROLLER_GESTURE)
        page_scrolls = [
            self.page_stack.widget(i)
            for i in range(self.page_stack.count())
            if isinstance(self.page_stack.widget(i), QScrollArea)
        ]
        for scroll_area in [
            self.sidebar_items_scroll,
            self.guided_product_scroll,
            self.guided_page_scroll,
            self.guided_school_scroll,
            *page_scrolls,
        ]:
            _QScroller.grabGesture(scroll_area.viewport(), _SCROLLER_GESTURE)

    def _build_sidebar(self) -> QWidget:
        card = QFrame()
        card.setObjectName("satSidebarCard")
        card.setFixedWidth(278)
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 18, 16, 18)
        layout.setSpacing(8)

        for button in (
            self.nav_kiosk_button,
            self.nav_quicksale_button,
            self.nav_catalog_button,
            self.nav_guided_button,
            self.nav_quote_button,
            self.nav_search_button,
            self.nav_tariff_button,
            self.nav_libreta_button,
            self.nav_calendario_button,
            self.nav_conteos_button,
        ):
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            self.nav_button_group.addButton(button)
            layout.addWidget(button)
        # Cámaras: mismo estilo de nav pero sin ser checkable ni entrar al
        # grupo (abre un diálogo, no cambia de página).
        self.nav_camaras_button.setObjectName("navButton")
        layout.addWidget(self.nav_camaras_button)

        budget_card = QFrame()
        budget_card.setObjectName("satTotalsCard")
        budget_layout = QVBoxLayout()
        budget_layout.setContentsMargins(14, 14, 14, 14)
        budget_layout.setSpacing(6)
        budget_title = QLabel("Tu presupuesto")
        budget_title.setObjectName("satSidebarTitle")
        self.sidebar_total_label.setObjectName("satSidebarTotal")
        self.sidebar_summary_label.setObjectName("satSidebarSummary")
        self.sidebar_summary_label.setWordWrap(True)
        budget_layout.addWidget(budget_title)
        budget_layout.addWidget(self.sidebar_total_label)
        budget_layout.addWidget(self.sidebar_summary_label)
        # Cuadro de resumen RETIRADO (pedido de Daniel 2026-09-05): repetía
        # el total y robaba espacio a "Piezas agregadas" — las líneas/piezas
        # ya se ven en el contador de esa sección. setVisible(True) lo revive.
        self.sidebar_summary_label.setVisible(False)
        budget_card.setLayout(budget_layout)
        # Tarjeta "Tu presupuesto" RETIRADA completa (pedido de Daniel
        # 2026-09-05): todo el sidebar es para "Piezas agregadas".
        # setVisible(True) la revive.
        budget_card.setVisible(False)

        items_card = QFrame()
        items_card.setObjectName("satTotalsCard")
        items_layout = QVBoxLayout()
        items_layout.setContentsMargins(14, 14, 14, 14)
        items_layout.setSpacing(8)
        items_title = QLabel("Piezas agregadas")
        items_title.setObjectName("satSidebarTitle")
        self.sidebar_clear_button = QPushButton()
        self.sidebar_clear_button.setObjectName("satSidebarClearButton")
        self.sidebar_clear_button.setToolTip("Limpiar piezas agregadas")
        self.sidebar_clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_clear_button.setFixedSize(34, 34)
        self.sidebar_clear_button.setIcon(_icon_from_asset("kiosk_icons/trash.svg"))
        self.sidebar_clear_button.setIconSize(QSize(20, 20))
        self.sidebar_clear_button.setStyleSheet(
            "QPushButton { border: none; background: transparent; }"
            "QPushButton:hover { background: #fdecea; border-radius: 8px; }"
        )
        self.sidebar_clear_button.clicked.connect(self._handle_sidebar_clear_pieces)
        items_header = QHBoxLayout()
        items_header.setContentsMargins(0, 0, 0, 0)
        items_header.addWidget(items_title)
        items_header.addStretch(1)
        items_header.addWidget(self.sidebar_clear_button)
        self.sidebar_items_count_label.setObjectName("satSidebarSectionMeta")
        self.sidebar_items_scroll.setObjectName("satSidebarItemsScroll")
        self.sidebar_items_scroll.setWidgetResizable(True)
        self.sidebar_items_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.sidebar_items_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_items_scroll.viewport().setObjectName("satSidebarItemsViewport")
        self.sidebar_items_content.setObjectName("satSidebarItemsContent")
        self.sidebar_items_layout.setContentsMargins(0, 0, 0, 0)
        self.sidebar_items_layout.setSpacing(8)
        self.sidebar_items_content.setLayout(self.sidebar_items_layout)
        self.sidebar_items_scroll.setWidget(self.sidebar_items_content)
        self.sidebar_items_scroll.setMinimumHeight(180)
        items_layout.addLayout(items_header)
        items_layout.addWidget(self.sidebar_items_count_label)
        items_layout.addWidget(self.sidebar_items_scroll, 1)
        items_card.setLayout(items_layout)

        layout.addWidget(budget_card)
        layout.addWidget(items_card, 1)
        # El detalle de temporada vive AQUÍ y en ningún otro lado de la ventana:
        # al pie de la barra, debajo de todo, donde se ve siempre y no estorba
        # nunca. Daniel (02/10): "nada exagerado, pero sí algo sutil".
        marca = self._marca_de_temporada()
        if marca is not None:
            layout.addWidget(marca)
        card.setLayout(layout)
        return card

    @staticmethod
    def _marca_de_temporada() -> QWidget | None:
        """Una rayita de color y el saludo al pie de la barra. None casi todo el año.

        No se pinta la ventana entera de naranja en octubre: se pone una marca
        chica y se deja en paz lo que la empleada usa para trabajar. La mayor
        parte del año no hay nada —y eso es parte del diseño, porque un adorno
        permanente deja de notarse.
        """
        try:
            from pos_uniformes.services.temporada_service import actual

            t = actual()
        except Exception:  # noqa: BLE001 — un adorno no puede impedir que abra
            return None
        if t is None:
            return None

        caja = QWidget()
        ly = QVBoxLayout(caja)
        ly.setContentsMargins(0, 10, 0, 0)
        ly.setSpacing(6)

        raya = QFrame()
        raya.setFrameShape(QFrame.Shape.HLine)
        raya.setFixedHeight(3)
        raya.setStyleSheet(f"background: {t.color}; border: none;")
        ly.addWidget(raya)

        saludo = QLabel("")
        saludo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        saludo.setWordWrap(True)
        ly.addWidget(saludo)
        # El renglón secundario (opcional) va aquí y no en la tarjeta del
        # gate: ahí movería el campo de entrada; aquí el pie ya tiene su hueco.
        secundario = QLabel("")
        secundario.setAlignment(Qt.AlignmentFlag.AlignCenter)
        secundario.setWordWrap(True)
        secundario.setVisible(False)
        ly.addWidget(secundario)

        def vestir(t) -> None:
            raya.setStyleSheet(f"background: {t.color}; border: none;")
            saludo.setText(f"{t.emoji}  {t.saludo}")
            saludo.setStyleSheet(
                f"color: {t.color}; font-size: 12px; font-weight: 700;"
                " background: transparent;"
            )
            extra = getattr(t, "mensaje_secundario", "") or ""
            secundario.setText(extra)
            secundario.setStyleSheet("color: #8a8177; font-size: 11px; background: transparent;")
            secundario.setVisible(bool(extra))

        def releer() -> None:
            # Se vio el 10/10: el gate ya decía Día de Muertos y aquí seguía
            # «¡Feliz Halloween!». Si la temporada se apaga a media jornada,
            # la marca se queda con la última (la raya y el saludo son chicos);
            # sin temporada al arrancar no hay marca, y eso sigue igual.
            try:
                from pos_uniformes.services.temporada_service import actual as hoy

                nueva = hoy()
            except Exception:  # noqa: BLE001
                return
            if nueva is not None:
                vestir(nueva)

        vestir(t)
        caja.releer_temporada = releer
        return caja

    @staticmethod
    def _scrollable(widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget { border: none; background: transparent; }"
        )
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(widget)
        # setWidget() activa autoFillBackground y pinta la paleta del sistema
        # (oscura en Windows) en los huecos entre tarjetas.
        widget.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        # Pantalla táctil: arrastrar con el dedo scrollea la página (gesto
        # touch puro — el mouse y los clics no cambian).
        try:
            from PyQt6.QtWidgets import QScroller

            QScroller.grabGesture(
                scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture
            )
        except Exception:  # noqa: BLE001 — sin gesto, el scrollbar sigue ahí
            pass
        return scroll

    def _build_page_stack(self) -> QWidget:
        self.page_stack.addWidget(self._scrollable(self._build_kiosk_page()))
        self.quick_sale_widget = QuickSaleWidget(self)
        self.page_stack.addWidget(self._scrollable(self.quick_sale_widget))
        self.page_stack.addWidget(self._scrollable(self._build_catalog_page()))
        self.page_stack.addWidget(self._scrollable(self._build_guided_page()))
        self.page_stack.addWidget(self._scrollable(self._build_quote_page()))
        self.page_stack.addWidget(self._scrollable(self._build_share_page()))
        self.page_stack.addWidget(self._scrollable(self._build_tariff_page()))
        # "search" va al final del stack para no mover los indices existentes
        self.page_stack.addWidget(self._scrollable(self._build_search_page()))
        self.page_stack.addWidget(self._scrollable(self._build_calendario_page()))
        self.page_stack.addWidget(self._scrollable(self._build_libreta_page()))
        self.page_stack.addWidget(self._scrollable(self._build_conteos_page()))
        return self.page_stack


    # ── La barra de fecha del dueño (2026-11-05) ─────────────────────────


    # ── Préstamos (lo pide la empleada, lo aprueba Daniel) ───────────────


    # ── Días de descanso (lo pide la empleada, lo aprueba Daniel) ────────

    #: Motivos de descanso a un toque, con la misma idea que los del préstamo:
    #: el motivo es para que Daniel decida, no para que ella se explique.
    MOTIVOS_DESCANSO = (
        "Escuela",
        "Doctor",
        "Asunto familiar",
        "Trámite",
        "Descansar",
        "Otra cosa",
    )


    #: Motivos de préstamo a un toque. Amplios a propósito: el motivo es para
    #: que Daniel decida, no para que ella cuente su vida por pedir prestado de
    #: su propio sueldo. «Otra cosa» deja el renglón libre para escribirlo.
    MOTIVOS_PRESTAMO = (
        "Escuela",
        "Doctor",
        "Renta",
        "Despensa",
        "Un pago",
        "Otra cosa",
    )
    #: El chip que no llena nada: abre el teclado para escribirlo.
    MOTIVO_LIBRE = "Otra cosa"


    def _pintar_afluencia_libreta(self, filas: list) -> None:
        QuoteSatelliteWindow._pintar_afluencia_tabla(self, filas)
        sync = getattr(self, "_sync_libreta_pestanas", None)
        if sync is not None:
            sync()      # la pestaña sabe si hay algo que enseñar


    def resizeEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        super().resizeEvent(event)
        lista = getattr(self, "libreta_emp_list", None)
        if lista is not None and lista.isVisible() and lista.count():
            QTimer.singleShot(0, self._ajustar_alto_lista_emp)


    #: La compra a cuenta de una empleada: azul y en cursiva, para que no se
    #: lea como venta (el color del texto lo fija la hoja de estilo).
    _A_CUENTA_FONDO = "#d3e3f8"


    def _build_calendario_page(self) -> QWidget:
        """Página "Calendario": solo mirar, qué escuela toca contar y cuándo.

        Se le quitaron los botones de trabajo (2026-09-10): imprimir la hoja y
        capturar viven ahora en la sección "Conteos". Aquí no se hace nada, se
        ve — por eso no pide gafete.
        """
        from pos_uniformes.ui.dialogs.conteo_calendario_mes_panel import (
            ConteoCalendarioMesPanel,
        )

        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # Sin encabezado: el sidebar ya dice "Calendario" y el panel trae su
        # propio título con el mes. La página es el calendario y nada más.
        self.conteos_panel = ConteoCalendarioMesPanel(page, refresh_on_init=False)
        layout.addWidget(self.conteos_panel, 1)
        page.setLayout(layout)
        return page

    def _build_conteos_page(self) -> QWidget:
        """Página "Conteos": donde se trabaja.

        Entra con gafete (cada conteo lleva nombre) y usa las mismas piezas
        que la Libreta — gate, saludo, tarjetas de números, secciones — para
        que se sienta la misma app y no un módulo pegado.
        """
        from pos_uniformes.ui.views.quick_sale_view import _GATE_STYLE

        page = QWidget()
        page_layout = QVBoxLayout()
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page.setLayout(page_layout)

        # ── Gate: la misma pantalla que Libreta y Venta rápida ──────────
        from pos_uniformes.ui.helpers.pantalla_de_gafete import construir_gate

        gate = construir_gate(
            emoji="📋",
            titulo="Conteos",
            ayuda="Escanea tu gafete para contar",
            hoja=_GATE_STYLE,
            al_escanear=self._on_conteos_gate_scan,
        )
        self.conteos_gate = gate.raiz
        self.conteos_gate_input = gate.entrada
        self.conteos_gate_error = gate.error
        page_layout.addWidget(self.conteos_gate)

        # ── Zona de trabajo ─────────────────────────────────────────────
        self.conteos_work = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Encabezado: saludo grande + subtítulo, como la Libreta.
        header = QHBoxLayout()
        header.setSpacing(8)
        titulo_col = QVBoxLayout()
        titulo_col.setSpacing(0)
        self.conteos_titulo_label = QLabel("📋 Conteos")
        self.conteos_titulo_label.setObjectName("libretaSaludo")
        titulo_col.addWidget(self.conteos_titulo_label)
        self.conteos_quien_label = QLabel("")
        self.conteos_quien_label.setObjectName("libretaSubtitulo")
        titulo_col.addWidget(self.conteos_quien_label)
        header.addLayout(titulo_col)
        header.addStretch()
        actualizar_btn = QPushButton("Actualizar")
        actualizar_btn.setAutoDefault(False)
        actualizar_btn.clicked.connect(self._refresh_conteos_vista)
        header.addWidget(actualizar_btn)
        # El calendario de vigencias es cosa del dueño; a las chicas no les dice nada.
        # La ventana de auditoría: comparar con conteos anteriores, ver cómo
        # evoluciona y sacar pedidos sin tener que entrar a revisar (2026-09-22).
        self.conteos_historial_btn = QPushButton("📊 Historial")
        self.conteos_historial_btn.setAutoDefault(False)
        self.conteos_historial_btn.setToolTip(
            "Todos los conteos de cada escuela: compararlos, ver cómo evoluciona y decidir pedidos"
        )
        self.conteos_historial_btn.clicked.connect(self._open_conteo_historial)
        header.addWidget(self.conteos_historial_btn)
        self.conteos_calendario_btn = QPushButton("📅 Calendario")
        self.conteos_calendario_btn.setAutoDefault(False)
        self.conteos_calendario_btn.clicked.connect(lambda: self._set_page("calendario"))
        header.addWidget(self.conteos_calendario_btn)
        salir_btn = QPushButton("Salir")
        salir_btn.setAutoDefault(False)
        salir_btn.clicked.connect(self._conteos_logout)
        header.addWidget(salir_btn)
        layout.addLayout(header)

        # Tarjetas de números: la destacada dice qué toca.
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self._conteos_cards: dict[str, tuple[QFrame, QLabel, QLabel, QLabel]] = {}
        for index, (key, titulo) in enumerate(
            (("por_contar", "POR CONTAR"), ("por_revisar", "POR REVISAR"),
             ("a_medias", "A MEDIAS"), ("mias", "MÍAS"))
        ):
            card = QFrame()
            card.setObjectName("libretaCardDestacada" if index == 0 else "libretaCard")
            card_ly = QVBoxLayout()
            card_ly.setContentsMargins(16, 12, 16, 12)
            card_ly.setSpacing(2)
            t = QLabel(titulo)
            t.setObjectName("libretaCardTituloClaro" if index == 0 else "libretaCardTitulo")
            v = QLabel("—")
            v.setObjectName("libretaCardValorClaro" if index == 0 else "libretaCardValor")
            sub = QLabel("")
            sub.setObjectName("libretaCardSubClaro" if index == 0 else "libretaCardSub")
            sub.setWordWrap(True)
            card.setMinimumWidth(0)
            card_ly.addWidget(t)
            card_ly.addWidget(v)
            card_ly.addWidget(sub)
            card.setLayout(card_ly)
            cards_row.addWidget(card, 1)
            self._conteos_cards[key] = (card, t, v, sub)
        self._conteos_cards["por_revisar"][0].setVisible(False)
        self.conteos_cards_row = cards_row
        self.conteos_cards_widget = QWidget()
        self.conteos_cards_widget.setLayout(cards_row)
        layout.addWidget(self.conteos_cards_widget)

        # Barra de acciones con marco (como la de la Libreta): los tres
        # pasos, y los dos que se hacen aquí son botones.
        self.conteos_acciones_bar = QFrame()
        self.conteos_acciones_bar.setObjectName("libretaAccionesBar")
        acciones_ly = QHBoxLayout(self.conteos_acciones_bar)
        acciones_ly.setContentsMargins(12, 8, 12, 8)
        acciones_ly.setSpacing(8)
        orden_btn = QPushButton("🖨 Imprimir otra hoja")
        orden_btn.setAutoDefault(False)
        orden_btn.setToolTip("Para contar algo que no está en la lista de arriba")
        orden_btn.clicked.connect(lambda: self._conteos_imprimir_hoja())
        acciones_ly.addWidget(orden_btn)
        acciones_ly.addStretch()
        empezar_btn = QPushButton("＋ Ya conté — capturar lo que anoté")
        empezar_btn.setObjectName("primaryButton")
        empezar_btn.setAutoDefault(False)
        empezar_btn.clicked.connect(self._conteos_empezar)
        acciones_ly.addWidget(empezar_btn)
        layout.addWidget(self.conteos_acciones_bar)

        def _panel() -> tuple[QFrame, QVBoxLayout]:
            marco = QFrame()
            marco.setObjectName("libretaPanel")
            interior = QVBoxLayout(marco)
            interior.setContentsMargins(10, 10, 10, 10)
            interior.setSpacing(8)
            return marco, interior

        # Aviso en ámbar cuando no hay servidor (mismo tono que la Libreta).
        self.conteos_pendiente_label = QLabel("")
        self.conteos_pendiente_label.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.conteos_pendiente_label.setWordWrap(True)
        self.conteos_pendiente_label.setVisible(False)
        layout.addWidget(self.conteos_pendiente_label)

        # Lo que toca contar, con su botón de imprimir en el renglón: es lo
        # primero que necesita ver quien entra a contar (2026-09-22).
        self.conteos_toca_titulo = QLabel("TE TOCA CONTAR")
        self.conteos_toca_titulo.setObjectName("libretaSeccion")
        layout.addWidget(self.conteos_toca_titulo)
        self.conteos_toca_panel, self.conteos_toca_box = _panel()
        layout.addWidget(self.conteos_toca_panel)

        self.conteos_jornadas_titulo = QLabel("JORNADAS SIN TERMINAR  ·  toca Seguir para retomar la tuya")
        self.conteos_jornadas_titulo.setObjectName("libretaSeccion")
        layout.addWidget(self.conteos_jornadas_titulo)
        self.conteos_jornadas_panel, self.conteos_jornadas_box = _panel()
        layout.addWidget(self.conteos_jornadas_panel)

        self.conteos_revisar_titulo = QLabel("POR REVISAR  ·  terminadas, esperando que las apliques")
        self.conteos_revisar_titulo.setObjectName("libretaSeccion")
        self.conteos_revisar_titulo.setVisible(False)
        layout.addWidget(self.conteos_revisar_titulo)
        self.conteos_revisar_panel, self.conteos_revisar_box = _panel()
        self.conteos_revisar_panel.setVisible(False)
        layout.addWidget(self.conteos_revisar_panel)

        # Tablero: TODAS las escuelas y prendas básicas con su último conteo
        # (antes eran solo las 8 jornadas más recientes, y Daniel no veía las
        # demás — 2026-09-14).
        # Desde el 20/09 el tablero es el MAPA (Daniel: "una guía visual para ver
        # qué está contado y qué no… la sección Conteos"); la tabla de siempre
        # queda a un clic (ahí vive el doble clic al comparativo).
        titulo_fila = QHBoxLayout()
        self.conteos_mapa_titulo = QLabel("ESCUELAS Y BÁSICOS  ·  qué está contado y qué no")
        self.conteos_mapa_titulo.setObjectName("libretaSeccion")
        titulo_fila.addWidget(self.conteos_mapa_titulo, 1)
        # Para quien viene a contar, el panorama de la tienda va cerrado: lo abre
        # si tiene curiosidad, no le estorba mientras trabaja.
        self.conteos_mapa_abrir_btn = QPushButton("Ver cómo va la tienda")
        self.conteos_mapa_abrir_btn.setAutoDefault(False)
        self.conteos_mapa_abrir_btn.setCheckable(True)
        self.conteos_mapa_abrir_btn.toggled.connect(self._conteos_alternar_mapa)
        self.conteos_mapa_abrir_btn.setVisible(False)
        titulo_fila.addWidget(self.conteos_mapa_abrir_btn)
        self.conteos_ver_tabla_btn = QPushButton("Ver tabla")
        self.conteos_ver_tabla_btn.setAutoDefault(False)
        self.conteos_ver_tabla_btn.setCheckable(True)
        self.conteos_ver_tabla_btn.setToolTip("La lista de siempre: doble clic en una escuela abre el comparativo con su conteo anterior")
        self.conteos_ver_tabla_btn.toggled.connect(self._conteos_alternar_tabla)
        titulo_fila.addWidget(self.conteos_ver_tabla_btn)
        # El mapa de Leaflet con todas las escuelas del municipio y su anillo de
        # conteo, calculado al abrirlo (Daniel 10/10: «el mapa al satélite»).
        self.conteos_mapa_escuelas_btn = QPushButton("🏫 Mapa de escuelas")
        self.conteos_mapa_escuelas_btn.setAutoDefault(False)
        self.conteos_mapa_escuelas_btn.setToolTip("Abre en el navegador el mapa de las escuelas con cómo va su conteo ahora (necesita internet para el mapa) · Ctrl+Shift+M")
        self.conteos_mapa_escuelas_btn.clicked.connect(self._abrir_mapa_escuelas)
        titulo_fila.addWidget(self.conteos_mapa_escuelas_btn)
        layout.addLayout(titulo_fila)
        from pos_uniformes.ui.dialogs.conteo_mapa_dialog import ConteoMapaWidget

        # `auto=False`: se arma cuando la página se abre (_refresh_conteos_vista),
        # no al construir la ventana (WebEngine + consulta por Wi-Fi).
        self.conteos_mapa = ConteoMapaWidget(auto=False, scroll_propio=False)
        # El botón de una prenda del mapa saca su hoja en tira, sin preguntar
        # destino: es una sola y elegir estorba (2026-09-22).
        self.conteos_mapa.imprimir_prenda.connect(self._conteos_imprimir_prenda_del_mapa)
        layout.addWidget(self.conteos_mapa, 1)
        self.conteos_historial_table = QTableWidget(0, 6)
        self.conteos_historial_table.setObjectName("libretaTabla")
        self.conteos_historial_table.setHorizontalHeaderLabels(
            ["Escuela / prenda", "Último conteo", "Fecha", "Quién", "Tallas", "Estado"]
        )
        self.conteos_historial_table.verticalHeader().setVisible(False)
        self.conteos_historial_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.conteos_historial_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.conteos_historial_table.setShowGrid(False)
        self.conteos_historial_table.setAlternatingRowColors(True)
        self.conteos_historial_table.setMinimumHeight(180)
        # Doble clic en una escuela: el comparativo de su último conteo contra
        # el anterior (Daniel 2026-09-14: "una vez aplicado no puedo volver a verlo").
        self.conteos_historial_table.cellDoubleClicked.connect(self._conteos_comparar_fila)
        hh = self.conteos_historial_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.conteos_historial_table.setVisible(False)
        layout.addWidget(self.conteos_historial_table, 1)

        aviso = QLabel("Lo que se captura queda pendiente de revisión: no cambia el inventario solo.")
        aviso.setObjectName("libretaSubtitulo")
        layout.addWidget(aviso)

        self.conteos_layout = layout
        self.conteos_work.setLayout(layout)
        self.conteos_work.setVisible(False)
        page_layout.addWidget(self.conteos_work, 1)
        self._conteos_code: str | None = None
        self._conteos_nombre = ""
        return page

    def _build_kiosk_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_conteo_banner())
        layout.addWidget(self._build_kiosk_panel(), 1)
        page.setLayout(layout)
        return page

    def _build_conteo_banner(self) -> QWidget:
        """Aviso de conteo pendiente (oculto si no hay nada vencido)."""
        self.conteo_banner = QFrame()
        self.conteo_banner.setObjectName("conteoBanner")
        self.conteo_banner.setStyleSheet(
            "#conteoBanner { background: #fff3e0; border: 1px solid #e0a96d; border-radius: 10px; }"
            "#conteoBanner QLabel { color: #8a4b1a; font-weight: 700; background: transparent; border: none; }"
        )
        row = QHBoxLayout()
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(10)
        self.conteo_banner_label = QLabel("")
        row.addWidget(self.conteo_banner_label, 1)
        # Antes imprimía directo (ConteoOrdenDialog) sin gafete y sin dejar
        # huella: esa era una de las puertas por donde salían hojas repetidas.
        # Ahora lleva a Conteos, donde imprimir abre la jornada a tu nombre.
        banner_btn = QPushButton("Ir a Conteos")
        banner_btn.setObjectName("secondaryButton")
        banner_btn.clicked.connect(lambda: self._set_page("conteos"))
        row.addWidget(banner_btn)
        self.conteo_banner.setLayout(row)
        self.conteo_banner.setVisible(False)
        return self.conteo_banner

    def _refresh_conteo_banner(self) -> None:
        """Consulta escuelas con conteo vencido y muestra/oculta el banner.

        La consulta va en un hilo: corre cada 10 min y por Wi-Fi podía dejar
        la pantalla congelada hasta que Postgres contestara.
        """
        banner = getattr(self, "conteo_banner", None)
        if banner is None:
            return
        if self.offline_mode:
            banner.setVisible(False)
            return
        if getattr(self, "_conteo_banner_running", False):
            return
        self._conteo_banner_running = True
        import threading

        def _worker() -> None:
            vencidas = None
            try:
                from pos_uniformes.services.conteo_calendario_service import (
                    escuelas_con_conteo_vencido,
                )
                from pos_uniformes.services.satellite_startup_service import probe_database_host

                if probe_database_host():
                    with get_session() as session:
                        vencidas = escuelas_con_conteo_vencido(session)
            except Exception:  # noqa: BLE001 — sin conexión: no molestar
                vencidas = None
            finally:
                self._conteo_banner_running = False
                try:
                    self._conteo_banner_ready.emit(vencidas)
                except RuntimeError:
                    pass  # la ventana ya se cerró

        threading.Thread(target=_worker, daemon=True, name="conteo-banner").start()

    def _on_conteo_banner_ready(self, vencidas) -> None:
        banner = getattr(self, "conteo_banner", None)
        if banner is None:
            return
        n = len(vencidas or [])
        if n == 0:
            banner.setVisible(False)
            return
        if n == 1:
            texto = f"⚠  Conteo pendiente: {vencidas[0].escuela_nombre}"
        else:
            texto = f"⚠  Conteo pendiente en {n} escuelas"
        self.conteo_banner_label.setText(texto)
        banner.setVisible(True)

    def _refresh_conteos_pendiente(self) -> None:
        """Qué escuelas traen conteo vencido, en la página Conteos.

        Es la misma consulta del banner, dicha en voz alta: quien entra aquí
        viene a trabajar y lo primero que necesita saber es qué toca.
        """
        etiqueta = getattr(self, "conteos_pendiente_label", None)
        if etiqueta is None:
            return
        from pos_uniformes.services.satellite_startup_service import probe_database_host

        # Sonda corta antes de tocar SQLAlchemy: con el servidor apagado, una
        # conexión sin límite congela la pantalla (esto corre en el hilo de UI).
        if self.offline_mode or not probe_database_host(0.5):
            etiqueta.setText("Sin conexion con la PC principal: no se puede saber qué escuela toca.")
            etiqueta.setVisible(True)
            self._conteos_card("por_contar", "—", "sin conexión")
            return
        etiqueta.setVisible(False)
        try:
            from pos_uniformes.services.conteo_calendario_service import (
                escuelas_con_conteo_vencido,
            )

            with get_session() as session:
                vencidas = escuelas_con_conteo_vencido(session)
        except Exception:  # noqa: BLE001 — sin conexión: no molestar
            etiqueta.setText("")
            return

        nombres = ", ".join(v.escuela_nombre for v in vencidas[:2])
        if len(vencidas) > 2:
            nombres += f" y {len(vencidas) - 2} más"
        self._conteos_card(
            "por_contar", str(len(vencidas)),
            f"toca: {nombres}" if vencidas else "todo al día",
        )

    def _conteos_card(self, key: str, valor: str, sub: str = "") -> None:
        """Escribe una tarjeta de números de Conteos (si existe)."""
        cards = getattr(self, "_conteos_cards", None) or {}
        if key not in cards:
            return
        card, _t, v, s_ = cards[key]
        v.setText(valor)
        s_.setText(sub)
        s_.setVisible(bool(sub))

    def _conteos_es_dueno(self) -> bool:
        from pos_uniformes.services.conteo_jornada_service import DUENO_CODE

        return str(self._conteos_code or "") == DUENO_CODE

    def _conteos_destacar_card(self, key: str) -> None:
        """Cuál de las tarjetas va en color: la que dice qué hacer ahora.
        Para el dueño, lo que espera su revisión; para contar, lo que toca."""
        for nombre, (card, titulo, valor, sub) in getattr(self, "_conteos_cards", {}).items():
            on = nombre == key
            card.setObjectName("libretaCardDestacada" if on else "libretaCard")
            titulo.setObjectName("libretaCardTituloClaro" if on else "libretaCardTitulo")
            valor.setObjectName("libretaCardValorClaro" if on else "libretaCardValor")
            sub.setObjectName("libretaCardSubClaro" if on else "libretaCardSub")
            for w in (card, titulo, valor, sub):
                w.style().unpolish(w)
                w.style().polish(w)

    def _conteos_aplicar_rol(self) -> None:
        """La pantalla se acomoda a quién entró (2026-09-22, Daniel: "el diseño
        abruma"): quien viene a contar ve lo suyo; el dueño, el panorama.

        - Empleada: lo que le toca, con su botón de imprimir, y capturar. El
          mapa de toda la tienda queda cerrado detrás de un botón.
        - Dueño: las tarjetas de números (lo que espera su revisión primero),
          el calendario y el mapa abierto, como hasta ahora.
        """
        dueno = self._conteos_es_dueno()
        for nombre in ("conteos_cards_widget", "conteos_calendario_btn", "conteos_historial_btn"):
            w = getattr(self, nombre, None)
            if w is not None:
                w.setVisible(dueno)
        if dueno:
            # Lo que está frenado esperándolo va primero y en color; "mías" no
            # le dice nada al dueño.
            cards = getattr(self, "_conteos_cards", {})
            fila = getattr(self, "conteos_cards_row", None)
            if "mias" in cards:
                cards["mias"][0].setVisible(False)
            revisar = cards.get("por_revisar")
            if revisar is not None and fila is not None and fila.indexOf(revisar[0]) > 0:
                fila.removeWidget(revisar[0])
                fila.insertWidget(0, revisar[0], 1)
            self._conteos_destacar_card("por_revisar")
        else:
            self._conteos_destacar_card("por_contar")
        self._conteos_ordenar_secciones(dueno)
        # El mapa: abierto para el dueño; para la empleada, un botón que lo abre.
        boton = getattr(self, "conteos_mapa_abrir_btn", None)
        mapa = getattr(self, "conteos_mapa", None)
        tabla_btn = getattr(self, "conteos_ver_tabla_btn", None)
        titulo = getattr(self, "conteos_mapa_titulo", None)
        if boton is not None:
            boton.setVisible(not dueno)
            if not dueno and boton.isChecked():
                boton.setChecked(False)
        if titulo is not None:
            titulo.setText(
                "ESCUELAS Y BÁSICOS  ·  qué está contado y qué no" if dueno
                else "CÓMO VA LA TIENDA"
            )
        if tabla_btn is not None:
            tabla_btn.setVisible(dueno)
            if not dueno and tabla_btn.isChecked():
                tabla_btn.setChecked(False)
        if mapa is not None:
            mapa.setVisible(dueno)

    def _conteos_ordenar_secciones(self, dueno: bool) -> None:
        """Para el dueño, lo que espera su revisión va antes que la lista de lo
        que falta contar; para quien viene a contar, al revés."""
        layout = getattr(self, "conteos_layout", None)
        piezas = [
            getattr(self, n, None)
            for n in ("conteos_revisar_titulo", "conteos_revisar_panel",
                      "conteos_toca_titulo", "conteos_toca_panel")
        ]
        if layout is None or any(w is None for w in piezas):
            return
        revisar_t, revisar_p, toca_t, toca_p = piezas
        orden = [revisar_t, revisar_p, toca_t, toca_p] if dueno else [toca_t, toca_p, revisar_t, revisar_p]
        if [layout.indexOf(w) for w in orden] == sorted(layout.indexOf(w) for w in orden):
            return   # ya están en ese orden
        base = min(layout.indexOf(w) for w in orden)
        for w in orden:
            layout.removeWidget(w)
        for i, w in enumerate(orden):
            layout.insertWidget(base + i, w)

    def _open_conteo_historial(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_historial_dialog import abrir_historial_conteos

        if not self._conteos_es_dueno():
            return  # el historial es del dueño (el botón ya está oculto para las demás)
        if self.offline_mode:
            QMessageBox.information(
                self, "Sin conexión",
                "El historial se lee de la PC principal. Enciéndela e intenta de nuevo.",
            )
            return
        abrir_historial_conteos(self)

    def _conteos_alternar_mapa(self, abierto: bool) -> None:
        mapa = getattr(self, "conteos_mapa", None)
        boton = getattr(self, "conteos_mapa_abrir_btn", None)
        if mapa is None:
            return
        mapa.setVisible(abierto)
        if boton is not None:
            boton.setText("Ocultar" if abierto else "Ver cómo va la tienda")
        if abierto:
            mapa.recargar()

    def _conteos_pintar_toca(self, filas) -> None:
        """La lista de lo que toca contar: un renglón por escuela o tipo de
        básicos, con el botón que imprime SU hoja sin preguntar."""
        box = getattr(self, "conteos_toca_box", None)
        titulo = getattr(self, "conteos_toca_titulo", None)
        if box is None:
            return
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        dueno = self._conteos_es_dueno()
        if titulo is not None:
            titulo.setText(("LO QUE TOCA CONTAR" if dueno else "TE TOCA CONTAR") + (f"  ·  {len(filas)}" if filas else ""))
        if not filas:
            vacio = QLabel("Todo al día: nada vencido ni sin contar. 🎉")
            vacio.setObjectName("libretaPanelVacio")
            box.addWidget(vacio)
            return
        mostrar = filas[:5]
        for fila in mostrar:
            box.addWidget(self._conteos_fila_toca(fila))
        if len(filas) > len(mostrar):
            mas = QPushButton(f"▾ ver las otras {len(filas) - len(mostrar)}")
            mas.setObjectName("toolbarGhostButton")
            mas.setAutoDefault(False)
            mas.setStyleSheet("border: none; color: #a8481f; font-size: 13px; background: transparent;")
            mas.clicked.connect(lambda _c=False, f=filas: self._conteos_pintar_toca_todas(f))
            box.addWidget(mas)

    def _conteos_pintar_toca_todas(self, filas) -> None:
        box = getattr(self, "conteos_toca_box", None)
        if box is None:
            return
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for fila in filas:
            box.addWidget(self._conteos_fila_toca(fila))

    def _conteos_fila_toca(self, fila) -> QWidget:
        card = QFrame()
        card.setObjectName("libretaCard")
        card.setMinimumHeight(54)
        ly = QHBoxLayout(card)
        ly.setContentsMargins(16, 10, 12, 10)
        ly.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        nombre = QLabel(fila.titulo)
        nombre.setStyleSheet("font-size: 15px; font-weight: 800; color: #2c2a27; background: transparent; border: none;")
        col.addWidget(nombre)
        # El color lo dice el semáforo compartido (conteo_mapa_service.semaforo),
        # no este widget: hasta el 22/09 el kiosko tenía su propia regla y una
        # escuela con tallas en rojo — lo más urgente — salía en gris, mientras
        # que en el mapa salía en rojo. Dos semáforos que se contradecían.
        color = _COLOR_SEMAFORO.get(fila.salud, "#8a8177")
        if fila.ultimo.fecha is None:
            detalle = fila.motivo
        elif fila.empezado:
            # Se contó una parte: la hoja saldrá solo con lo que falta.
            detalle = f"{fila.motivo} · se contó {fila.ultimo.texto()}"
        else:
            detalle = f"{fila.motivo} · último: {fila.ultimo.texto()}"
        sub = QLabel(detalle)
        sub.setWordWrap(True)
        sub.setStyleSheet(f"font-size: 12px; color: {color}; background: transparent; border: none;")
        col.addWidget(sub)
        ly.addLayout(col, 1)
        boton = QPushButton("🖨 Imprimir hoja")
        boton.setAutoDefault(False)
        boton.clicked.connect(
            lambda _c=False, f=fila: self._conteos_imprimir_hoja(
                escuela_id=f.escuela_id, tipo_pieza=f.tipo_pieza, titulo=f.titulo,
                solo_lo_que_falta=f.empezado,
            )
        )
        ly.addWidget(boton)
        return card

    def _refresh_conteos_vista(self) -> None:
        """Lo pendiente, las jornadas abiertas y (dueño) lo que falta revisar.

        La lectura va en un hilo: por Wi-Fi son ~2 s y antes congelaba la
        pantalla completa (2026-09-22). Mientras llega, lo que ya estaba
        pintado se queda y el encabezado dice que está actualizando.
        """
        self._refresh_conteos_pendiente()
        if getattr(self, "_conteos_cargando", False):
            return
        code = str(self._conteos_code or "")
        self._conteos_cargando = True
        self._conteos_avisar_cargando(True)
        import threading

        def _worker() -> None:
            datos = {"code": code, "abiertas": [], "por_revisar": [], "recientes": [], "toca": [], "sin_conexion": False}
            try:
                from pos_uniformes.services.satellite_startup_service import probe_database_host

                if self.offline_mode or not probe_database_host(0.5):
                    datos["sin_conexion"] = True
                else:
                    from pos_uniformes.services import conteo_jornada_service as jn

                    with get_session() as session:
                        cache: dict = {}   # las tallas de cada escuela, una sola vez
                        jornadas_abiertas = jn.jornadas_abiertas(session)
                        pendientes = jn.jornadas_por_revisar(session) if code == jn.DUENO_CODE else []
                        # Todo en lote: antes eran ~150 idas a la base (99 solo
                        # para el avance de las 35 por revisar).
                        avances = jn.avances_en_lote(session, list(jornadas_abiertas) + list(pendientes), cache=cache)
                        datos["abiertas"] = [
                            (jn.ref(j), avances[int(j.id)], jn.puede_seguirla(j, code))
                            for j in jornadas_abiertas
                        ]
                        datos["por_revisar"] = [(jn.ref(j), avances[int(j.id)]) for j in pendientes]
                        datos["recientes"] = jn.tablero_conteos(session, cache=cache)
                        datos["toca"] = jn.lo_que_toca(session)
            except Exception:  # noqa: BLE001 — sin conexión: la página sigue
                logger.exception("Conteos: no se pudieron leer las jornadas")
                datos["sin_conexion"] = True
            finally:
                self._conteos_datos_listos.emit(datos)

        threading.Thread(target=_worker, daemon=True, name="conteos-vista").start()

    def _conteos_avisar_cargando(self, cargando: bool) -> None:
        etiqueta = getattr(self, "conteos_quien_label", None)
        if etiqueta is not None and cargando:
            etiqueta.setText("actualizando…")

    def _on_conteos_datos_listos(self, datos) -> None:
        """Ya llegó lo de la base (o no hubo conexión): se pinta."""
        self._conteos_cargando = False
        from pos_uniformes.ui.helpers.conteos_jornadas_helper import pintar_jornadas

        code = str(datos.get("code") or "")
        if code != str(self._conteos_code or ""):
            return   # cambió de persona mientras cargaba
        pintar_jornadas(
            self,
            abiertas=datos.get("abiertas") or [],
            por_revisar=datos.get("por_revisar") or [],
            recientes=datos.get("recientes") or [],
            code=code,
        )
        self._conteos_aplicar_rol()
        self._conteos_pintar_toca(datos.get("toca") or [])
        mapa = getattr(self, "conteos_mapa", None)
        if mapa is not None and mapa.isVisible():
            mapa.recargar()   # en hilo; no más de una vez por minuto

    def _conteos_imprimir_hoja(
        self, *, escuela_id=None, tipo_pieza: str = "", titulo: str = "", prenda: str = "",
        solo_lo_que_falta: bool = False, preguntar_destino: bool = True,
    ) -> None:
        """La hoja de conteo en papel carta (HP), para una escuela o prenda.

        Mismo orden y numeración que la pantalla de captura. La tira térmica
        de antes sigue en el admin (Ctrl+Shift+A → Conteos) como respaldo.
        Con `titulo` ya decidido (otra hoja de una jornada en proceso) no pregunta qué.

        `preguntar_destino=False` la manda derecho a la tira, sin el selector:
        es lo que pide el botón de **una** prenda en el mapa, donde elegir entre
        carta y tira para una sola hoja estorba más de lo que ayuda (Daniel,
        2026-09-22). Cuando son varias prendas se sigue preguntando.
        """
        from types import SimpleNamespace

        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoNuevaJornadaDialog

        # Imprimir cuenta como empezar a contar: queda a nombre de quien
        # imprime, y por eso hace falta el gafete (2026-09-18).
        if self._conteos_contado_por() is None:
            return
        if titulo:
            dlg = SimpleNamespace(escuela_id=escuela_id, tipo_pieza=tipo_pieza, titulo=titulo, prenda=prenda, abierta_elegida=lambda: None)
        else:
            dlg = ConteoNuevaJornadaDialog(self, titulo="Imprimir hoja de conteo", boton="Imprimir")
            if dlg.exec() != int(QDialog.DialogCode.Accepted):
                return
            abierta = dlg.abierta_elegida()
            if abierta is not None and not self._conteos_confirmar_otra_hoja(abierta):
                return
        from pos_uniformes.services.satellite_startup_service import probe_database_host

        if self.offline_mode or not probe_database_host(0.5):
            QMessageBox.warning(self, "Sin conexión", "La hoja se arma con el catálogo de la PC principal. Enciéndela e intenta de nuevo.")
            return

        # Quien imprime decide a dónde va: carta (HP) o tira (tickets). La
        # tira es el respaldo cuando la HP anda fallando (2026-09-11).
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoDestinoDialog

        if preguntar_destino:
            destino_dlg = ConteoDestinoDialog(self, titulo=dlg.titulo)
            if destino_dlg.exec() != int(QDialog.DialogCode.Accepted) or not destino_dlg.destino:
                return
            destino = destino_dlg.destino
        else:
            destino = ConteoDestinoDialog.TIRA
        if destino == ConteoDestinoDialog.TIRA:
            self._conteos_imprimir_tira(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))
            self._conteos_anotar_impresion(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))
            return
        try:
            from pos_uniformes.services.conteo_hoja_carta_service import (
                construir_hoja_html,
                grupos_para_hoja,
            )

            with get_session() as session:
                titulo, grupos = grupos_para_hoja(
                    session, escuela_id=dlg.escuela_id, tipo_pieza=dlg.tipo_pieza, prenda=getattr(dlg, "prenda", ""),
                    solo_lo_que_falta=solo_lo_que_falta,
                )
            if not grupos:
                QMessageBox.information(self, "Sin piezas", f"{titulo} no tiene piezas para contar.")
                return
            html = construir_hoja_html(grupos, titulo=titulo, quien=str(self._conteos_nombre or ""))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo armar la hoja", str(exc))
            return
        from pos_uniformes.ui.helpers.conteo_hoja_carta_print_helper import imprimir_hoja_carta

        if imprimir_hoja_carta(self, html, f"Hoja de conteo · {titulo}"):
            self._set_status(f"Hoja de {titulo} enviada a la impresora.")
            self._conteos_anotar_impresion(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))

    def _conteos_confirmar_otra_hoja(self, abierta) -> bool:
        """Esa escuela ya la está contando alguien (o ya imprimió su hoja):
        antes de gastar papel, que lo diga con todas sus letras."""
        cuando = abierta.iniciada_at.strftime("%H:%M") if abierta.iniciada_at else "hoy"
        hoja = abierta.hoja_texto
        caja = QMessageBox(self)
        caja.setIcon(QMessageBox.Icon.Warning)
        caja.setWindowTitle("Esa hoja ya se imprimió")
        caja.setText(
            f"{abierta.titulo} la está contando {abierta.quien} desde las {cuando}"
            + (f" ({hoja})." if hoja else ".")
        )
        caja.setInformativeText(
            "Si ya tienen esa hoja en la mano, no hace falta otra: cuando terminen, capturan en esa misma jornada.\n"
            "Imprime otra solo si se van a repartir las prendas."
        )
        otra = caja.addButton("Sí, imprimir otra hoja", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("No imprimir", QMessageBox.ButtonRole.RejectRole)
        caja.setDefaultButton(caja.buttons()[-1])
        caja.exec()
        return caja.clickedButton() is otra

    def _conteos_anotar_impresion(self, escuela_id, tipo_pieza: str, prenda: str = "") -> None:
        """La hoja salió: la jornada queda abierta a nombre de quien imprimió
        (o se anota una hoja más en la que ya estaba). Best-effort."""
        from pos_uniformes.services import conteo_jornada_service as jn

        try:
            with get_session() as session:
                jornada, ya_habia = jn.registrar_impresion(
                    session, escuela_id=escuela_id, tipo_pieza=tipo_pieza, prenda=prenda,
                    empleada_code=str(self._conteos_code or ""), empleada_nombre=str(self._conteos_nombre or ""),
                )
                session.commit()
                titulo, quien = jornada.titulo, jornada.empleada_nombre or jornada.empleada_code
        except Exception:  # noqa: BLE001 — la hoja ya salió; esto es la huella
            logger.exception("Conteos: no se pudo anotar la impresión de la hoja")
            return
        self._set_status(f"{titulo}: hoja impresa, queda en proceso a nombre de {quien}." if not ya_habia else f"{titulo}: otra hoja para la jornada de {quien}.")
        self._refresh_conteos_vista()

    def _conteos_imprimir_prenda_del_mapa(self, escuela_id, tipo_pieza: str, prenda: str) -> None:
        """El botón 🖨 de una prenda en «Cómo va la tienda».

        Sale su hoja y nada más, en tira. Pasa por el mismo camino que las
        demás, así que sigue pidiendo gafete y queda anotado a nombre de quien
        imprime; lo único que se salta es el selector de destino."""
        from pos_uniformes.services.conteo_jornada_service import nombre_corto_prenda

        corto = nombre_corto_prenda(prenda) if prenda else ""
        titulo = corto or (f"Básicos · {tipo_pieza}" if tipo_pieza else "Conteo")
        self._conteos_imprimir_hoja(
            escuela_id=escuela_id, tipo_pieza=tipo_pieza, titulo=titulo, prenda=prenda,
            solo_lo_que_falta=True, preguntar_destino=False,
        )

    def _conteos_imprimir_tira(self, escuela_id: int | None, tipo_pieza: str, prenda: str = "") -> None:
        """La hoja de siempre en la impresora de tickets: una tira por prenda.

        Mismo generador que el admin (`conteo_sheet_service`) y misma salida
        (`open_conteo_print_dialog`, que en un kiosko la encola al servidor).
        """
        from pos_uniformes.services.conteo_sheet_service import (
            build_conteo_sheets,
            build_conteo_sheets_basicos,
        )
        from pos_uniformes.ui.dialogs.conteo_print_dialog import open_conteo_print_dialog

        try:
            with get_session() as session:
                if escuela_id is None:
                    from pos_uniformes.services.conteo_jornada_service import nombre_corto_prenda

                    titulo = f"Básicos · {nombre_corto_prenda(prenda)}" if prenda else (f"Básicos · {tipo_pieza}" if tipo_pieza else "Básicos")
                    sheets = build_conteo_sheets_basicos(session, tipo_pieza=tipo_pieza or None, prenda=prenda or None)
                else:
                    from pos_uniformes.database.models import Escuela

                    escuela = session.get(Escuela, escuela_id)
                    titulo = escuela.nombre if escuela is not None else f"Escuela {escuela_id}"
                    sheets = build_conteo_sheets(session, escuela_id, titulo)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudieron armar las tiras", str(exc))
            return
        if not sheets:
            QMessageBox.information(self, "Sin piezas", f"{titulo} no tiene piezas para contar.")
            return
        open_conteo_print_dialog(self, f"Conteo — {titulo}", sheets)
        self._set_status(f"{len(sheets)} tiras de {titulo} enviadas a la impresora de tickets.")

    def _conteos_empezar(self) -> None:
        """Abre una jornada nueva y entra directo a capturar."""
        quien = self._conteos_contado_por()
        if quien is None:
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoNuevaJornadaDialog

        dlg = ConteoNuevaJornadaDialog(self)
        if dlg.exec() != int(QDialog.DialogCode.Accepted):
            return
        from pos_uniformes.services import conteo_jornada_service as jn

        try:
            with get_session() as session:
                jornada = jn.abrir_jornada(
                    session,
                    escuela_id=dlg.escuela_id,
                    tipo_pieza=dlg.tipo_pieza,
                    prenda=getattr(dlg, "prenda", ""),
                    empleada_code=str(self._conteos_code or ""),
                    empleada_nombre=str(self._conteos_nombre or ""),
                )
                session.commit()
                session.refresh(jornada)
                foto = jn.ref(jornada)
        except jn.JornadaEnProceso as en_proceso:
            # Ya la está contando alguien: no se abre otra, se sigue esa.
            self._conteos_ofrecer_seguir(jn.ref(en_proceso.jornada))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir la jornada", str(exc))
            return
        self._conteos_capturar(foto)

    def _conteos_ofrecer_seguir(self, foto) -> None:
        """Esa escuela ya tiene una jornada abierta: seguirla (capturar en la
        misma) o imprimir otra hoja para repartirse las prendas."""
        cuando = foto.iniciada_at.strftime("%H:%M") if foto.iniciada_at else "hoy"
        caja = QMessageBox(self)
        caja.setWindowTitle("Ya la están contando")
        caja.setText(f"{foto.titulo} la empezó {foto.quien} a las {cuando} y sigue a medias.")
        caja.setInformativeText("Captura en esa misma jornada; lo que anotes queda a tu nombre.")
        seguir = caja.addButton("Seguirla", QMessageBox.ButtonRole.AcceptRole)
        otra_hoja = caja.addButton("Imprimir otra hoja", QMessageBox.ButtonRole.ActionRole)
        caja.addButton(QMessageBox.StandardButton.Cancel)
        caja.setDefaultButton(seguir)
        caja.exec()
        pulsado = caja.clickedButton()
        if pulsado is seguir:
            self._conteos_capturar(foto)
        elif pulsado is otra_hoja:
            self._conteos_imprimir_hoja(escuela_id=foto.escuela_id, tipo_pieza=foto.tipo_pieza, titulo=foto.titulo, prenda=getattr(foto, "prenda", ""))

    def _conteos_capturar(self, foto) -> None:
        """Abre la captura amarrada a una jornada (nueva o retomada)."""
        quien = self._conteos_contado_por()
        if quien is None:
            return
        from pos_uniformes.ui.dialogs.conteo_subir_dialog import ConteoSubirDialog

        ConteoSubirDialog(
            self, contado_por=quien, jornada=foto, empleada_code=str(self._conteos_code or "")
        ).exec()
        self._refresh_conteo_banner()
        self._refresh_conteos_vista()

    def _conteos_comparar_fila(self, fila: int, _col: int = 0) -> None:
        """Abre el comparativo de la última jornada terminada de esa escuela."""
        item = self.conteos_historial_table.item(fila, 0)
        jornada_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if jornada_id is None:
            self._set_status("Esa escuela todavía no tiene un conteo terminado que comparar.")
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoComparativoDialog

        ConteoComparativoDialog(self, jornada_id=int(jornada_id)).exec()

    def _conteos_eliminar(self, foto) -> None:
        """Borra una jornada a medias (duplicada o abierta por error) con lo
        que llevara capturado. Nunca tocó el inventario, así que no se pierde
        nada aplicado."""
        from pos_uniformes.services import conteo_jornada_service as jn

        code = str(self._conteos_code or "")
        if not jn.puede_eliminarla(foto, code):
            self._set_status("Solo el dueño, o quien la abrió, puede eliminarla.")
            return
        r = QMessageBox.question(
            self, "Eliminar jornada",
            f"Se borra la jornada de {foto.titulo} ({foto.quien}, {jn.cuando(foto.iniciada_at)}) y lo que llevara capturado.\n\n¿Eliminar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            from pos_uniformes.database.models import ConteoJornada

            with get_session() as session:
                j = session.get(ConteoJornada, foto.id)
                n = jn.eliminar_jornada(session, j, empleada_code=code) if j is not None else 0
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se eliminó", str(exc))
            return
        self._set_status(f"Jornada de {foto.titulo} eliminada" + (f" ({n} tallas)." if n else "."))
        self._refresh_conteos_vista()

    def _conteos_reasignar(self, foto) -> None:
        """El dueño pasa una jornada a medias a otra empleada."""
        from PyQt6.QtWidgets import QInputDialog

        from pos_uniformes.services import conteo_jornada_service as jn

        if str(self._conteos_code or "") != jn.DUENO_CODE:
            self._set_status("Solo el dueño reasigna jornadas.")
            return
        try:
            from pos_uniformes.database.models import Empleada

            with get_session() as session:
                gente = [
                    (str(e.codigo).upper(), str(e.nombre_completo or ""))
                    for e in session.query(Empleada).filter(Empleada.activo.is_(True)).order_by(Empleada.nombre_completo).all()
                ]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Sin conexión", str(exc))
            return
        gente = [g for g in gente if g[0] != foto.empleada_code]
        if not gente:
            self._set_status("No hay otra empleada activa a quién pasársela.")
            return
        opciones = [f"{n} ({c})" if n else c for c, n in gente]
        elegido, ok = QInputDialog.getItem(
            self, "Reasignar jornada", f"¿A quién le pasas {foto.titulo}?", opciones, 0, False,
        )
        if not ok or not elegido:
            return
        a_code, a_nombre = gente[opciones.index(elegido)]
        try:
            from pos_uniformes.database.models import ConteoJornada

            with get_session() as session:
                j = session.get(ConteoJornada, foto.id)
                if j is not None:
                    jn.reasignar_jornada(session, j, a_code=a_code, a_nombre=a_nombre, por_code=jn.DUENO_CODE)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se reasignó", str(exc))
            return
        self._set_status(f"{foto.titulo} ahora es de {a_nombre or a_code}.")
        self._refresh_conteos_vista()

    def _conteos_revisar(self, foto) -> None:
        """El dueño revisa y corrige (o no usa) una jornada terminada.

        Con «Siguiente por revisar» (en el «✓ Listo» de la ventana) se abre la
        que sigue, para revisar en tanda sin volver a la tarjeta."""
        from pos_uniformes.services.conteo_jornada_service import DUENO_CODE

        if str(self._conteos_code or "") != DUENO_CODE:
            self._set_status("Solo el dueño revisa conteos.")
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoRevisionDialog

        vistas: set[int] = set()
        while foto is not None and int(foto.id) not in vistas:
            vistas.add(int(foto.id))
            dlg = ConteoRevisionDialog(self, jornada=foto, revisada_por=DUENO_CODE)
            dlg.exec()
            foto = getattr(dlg, "siguiente_jornada", None)
        self._refresh_conteo_banner()
        self._refresh_conteos_vista()

    def _open_conteo_orden(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_orden_dialog import ConteoOrdenDialog

        ConteoOrdenDialog(self).exec()
        self._refresh_conteo_banner()

    def _conteos_alternar_tabla(self, tabla: bool) -> None:
        self.conteos_historial_table.setVisible(tabla)
        self.conteos_mapa.setVisible(not tabla)
        self.conteos_ver_tabla_btn.setText("Ver mapa" if tabla else "Ver tabla")

    def _abrir_mapa_escuelas(self) -> None:
        from pos_uniformes.ui.helpers.abrir_consultas import abrir_mapa_escuelas

        abrir_mapa_escuelas(self)

    def _open_conteo_mapa(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_mapa_dialog import ConteoMapaDialog

        ConteoMapaDialog(self).exec()

    def _open_conteo_subir(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_subir_dialog import ConteoSubirDialog

        # Cada conteo queda a nombre de quien pasó el gafete. Sin gafete no
        # se abre: el diálogo escribe en `contado_por` y ese dato tiene que
        # servir para preguntarle a alguien.
        quien = self._conteos_contado_por()
        if quien is None:
            return
        ConteoSubirDialog(self, contado_por=quien).exec()
        self._refresh_conteo_banner()

    def _conteos_contado_por(self) -> str | None:
        """Quién está contando, tal como se guardará. None si no hay gafete."""
        code = getattr(self, "_conteos_code", None)
        if not code:
            self._set_status("Pasa tu gafete para contar.")
            return None
        nombre = getattr(self, "_conteos_nombre", "") or ""
        return f"{nombre} ({code})" if nombre else str(code)

    def _on_conteos_gate_scan(self) -> None:
        """Gafete en la página Conteos. Mismo criterio que la Libreta."""
        code = QuickSaleWidget._clean_scanned_code(self.conteos_gate_input.text())
        self.conteos_gate_input.clear()
        if not code:
            return
        if not self._gafete_libreta_valido(code):
            self.conteos_gate_error.setText(f"Gafete '{code}' no encontrado o inactivo.")
            self.conteos_gate_error.setVisible(True)
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)
            return
        from pos_uniformes.services.conteo_jornada_service import DUENO_CODE

        # El gafete del dueño ya no basta: además, su PIN (2026-11-19).
        if code == DUENO_CODE and not self._pedir_pin_dueno("Para abrir Conteos como dueño."):
            self.conteos_gate_error.setText("No se confirmó el PIN del dueño.")
            self.conteos_gate_error.setVisible(True)
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)
            return
        self.conteos_gate_error.setVisible(False)
        self._conteos_code = code
        self._conteos_nombre = self._nombre_de_gafete(code)

        if code == DUENO_CODE:
            self.conteos_titulo_label.setText("📋 Conteos de la tienda")
            self.conteos_quien_label.setText("")
        else:
            self.conteos_titulo_label.setText(f"Hola, {self._conteos_nombre or code} 👋")
            self.conteos_quien_label.setText("")
        self.conteos_gate.setVisible(False)
        self.conteos_work.setVisible(True)
        self._refresh_conteos_vista()

    def _nombre_de_gafete(self, code: str) -> str:
        """Nombre completo de la empleada. Cadena vacía si no se puede leer."""
        if getattr(self, "offline_mode", False):
            return ""
        try:
            from sqlalchemy import select as _select

            from pos_uniformes.database.models import Empleada

            with get_session() as session:
                emp = session.scalar(_select(Empleada).where(Empleada.codigo == code))
            return str(emp.nombre_completo) if emp is not None else ""
        except Exception:  # noqa: BLE001 — sin nombre se usa el código
            logger.exception("Conteos: no se pudo leer el nombre de '%s'", code)
            return ""

    def _conteos_logout(self) -> None:
        """Cierra la sesión de conteo: la página vuelve al gafete."""
        self._conteos_code = None
        self._conteos_nombre = ""
        self.conteos_work.setVisible(False)
        self.conteos_gate.setVisible(True)
        self.conteos_gate_error.setVisible(False)
        # El cursor solo se mueve si de verdad estás parado en Conteos: si no,
        # este foco diferido llega tarde y se lo quita a otra pantalla.
        if getattr(self, "current_page_key", None) == "conteos":
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)

    def _build_quote_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self._build_editor_panel(), 1)
        page.setLayout(layout)
        return page

    def _build_catalog_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        browser_box = QGroupBox("Catalogo para cotizar")
        browser_layout = QVBoxLayout()
        browser_layout.setSpacing(10)
        self.catalog_status_label.setObjectName("satStatus")
        self.catalog_pagination_label.setObjectName("satPager")
        self.catalog_search_input.setPlaceholderText("Buscar por SKU, producto, talla, color o tipo")
        self.catalog_search_input.setClearButtonEnabled(True)
        self.catalog_search_input.setMinimumWidth(520)
        self.catalog_refresh_button.setObjectName("ghostButton")
        self.catalog_add_button.setObjectName("primaryButton")
        self.catalog_add_button.setMinimumHeight(38)
        self.catalog_previous_page_button.setObjectName("ghostButton")
        self.catalog_next_page_button.setObjectName("ghostButton")
        self.catalog_level_combo.setObjectName("satFilterCombo")
        self.catalog_school_combo.setObjectName("satFilterCombo")
        self.catalog_include_general_combo.setObjectName("satFilterCombo")
        self.catalog_level_combo.addItem("Todos los niveles", "")
        self.catalog_include_general_combo.addItem("Escuela + extras generales", "include_general")
        self.catalog_include_general_combo.addItem("Solo escuela", "school_only")
        self.catalog_include_general_combo.addItem("Solo generales", "general_only")
        self.catalog_include_general_combo.setCurrentIndex(0)
        self.catalog_school_combo.addItem("Todas las escuelas", "")
        self.catalog_status_label.setVisible(False)
        self.catalog_active_filters_wrap.setVisible(False)
        self.catalog_active_filters_flow_layout = FlowLayout(
            self.catalog_active_filters_wrap,
            margin=0,
            h_spacing=6,
            v_spacing=6,
        )
        self.catalog_active_filters_wrap.setLayout(self.catalog_active_filters_flow_layout)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        filters.addWidget(self.catalog_level_combo, 2)
        filters.addWidget(self.catalog_school_combo, 3)
        filters.addWidget(self.catalog_include_general_combo, 3)

        self.catalog_print_label_button.setObjectName("ghostButton")

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        search_row.addWidget(self.catalog_search_input, 2)
        search_row.addStretch(1)
        search_row.addWidget(self.catalog_print_label_button)
        search_row.addWidget(self.catalog_add_button)
        search_row.addWidget(self.catalog_refresh_button)

        self.catalog_table.setColumnCount(8)
        self.catalog_table.setHorizontalHeaderLabels(
            ["SKU", "Nivel", "Escuela", "Producto", "Prenda", "Talla", "Color", "Precio"]
        )
        self.catalog_table.verticalHeader().setVisible(False)
        self.catalog_table.setAlternatingRowColors(True)
        self.catalog_table.setSelectionBehavior(self.catalog_table.SelectionBehavior.SelectRows)
        self.catalog_table.setMinimumHeight(360)
        _configure_satellite_table(
            self.catalog_table,
            stretch_columns=(3,),
            resize_columns=(0, 1, 2, 4, 5, 6, 7),
        )

        browser_layout.addLayout(filters)
        browser_layout.addLayout(search_row)
        browser_layout.addWidget(self.catalog_active_filters_wrap)
        pager_row = QHBoxLayout()
        pager_row.setSpacing(8)
        pager_row.addWidget(self.catalog_pagination_label)
        pager_row.addStretch()
        pager_row.addWidget(self.catalog_previous_page_button)
        pager_row.addWidget(self.catalog_next_page_button)
        browser_layout.addLayout(pager_row)
        browser_layout.addWidget(self.catalog_table, 1)
        browser_box.setLayout(browser_layout)

        detail_box = QGroupBox("Detalle del catalogo")
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        detail_header = QHBoxLayout()
        detail_header.setSpacing(12)
        self.catalog_visual_icon_label.setFixedSize(84, 84)
        detail_header.addWidget(self.catalog_visual_icon_label, 0, Qt.AlignmentFlag.AlignTop)
        detail_text_layout = QVBoxLayout()
        self.catalog_detail_title_label.setObjectName("satDetailTitle")
        self.catalog_detail_meta_label.setObjectName("satDetailMeta")
        self.catalog_detail_meta_label.setWordWrap(True)
        self.catalog_detail_notes_label.setObjectName("satDetailNotes")
        self.catalog_detail_notes_label.setWordWrap(True)
        detail_text_layout.addWidget(self.catalog_detail_title_label)
        detail_text_layout.addWidget(self.catalog_detail_meta_label)
        detail_header.addLayout(detail_text_layout, 1)
        detail_layout.addLayout(detail_header)
        detail_layout.addWidget(self.catalog_detail_notes_label)
        detail_box.setLayout(detail_layout)

        layout.addWidget(browser_box, 1)
        layout.addWidget(detail_box)
        page.setLayout(layout)
        return page

    def _build_search_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self._build_history_panel(), 1)
        page.setLayout(layout)
        return page

    def _build_guided_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("guidedPageRoot")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        page_layout = QVBoxLayout()
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        # Barra de búsqueda rápida (Meilisearch)
        search_bar_layout = QHBoxLayout()
        search_bar_layout.setContentsMargins(12, 8, 12, 4)
        self.guided_search_input.setMinimumHeight(44)
        self.guided_search_input.setObjectName("guidedSearchInput")
        search_bar_layout.addWidget(self.guided_search_input)
        page_layout.addLayout(search_bar_layout)

        scroll = QScrollArea()
        self.guided_page_scroll = scroll
        scroll.setObjectName("guidedPageScrollArea")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setObjectName("guidedPageViewport")

        self.guided_status_label.setObjectName("guidedStepHint")
        self.guided_path_label.setObjectName("guidedPath")

        content = QWidget()
        content.setObjectName("guidedPageSurface")
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        steps_card = self._build_guided_steps_card()
        detail_card = self._build_guided_detail_card()
        self._guided_steps_widget = steps_card
        self._guided_detail_widget = detail_card

        # Contenedor de resultados de búsqueda (dentro del mismo scroll)
        self._search_results_widget = QWidget()
        self._search_results_layout = QVBoxLayout()
        self._search_results_layout.setContentsMargins(0, 0, 0, 0)
        self._search_results_layout.setSpacing(8)
        self._search_results_widget.setLayout(self._search_results_layout)
        self._search_results_widget.setVisible(False)

        layout.addWidget(steps_card)
        layout.addWidget(self._search_results_widget)
        layout.addWidget(detail_card)
        layout.addSpacing(160)
        content.setLayout(layout)
        scroll.setWidget(content)

        page_layout.addWidget(scroll, 1)
        page.setLayout(page_layout)
        return page

    def _build_guided_steps_card(self) -> QFrame:
        """Construye el card de navegación por pasos (pasos 1–7 + footer)."""
        steps_box = QFrame()
        steps_box.setObjectName("guidedStepsCard")
        steps_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        steps_layout = QVBoxLayout()
        steps_layout.setContentsMargins(16, 14, 16, 14)
        steps_layout.setSpacing(12)
        _steps_header = QHBoxLayout()
        _steps_header.setSpacing(8)
        _steps_title = QLabel("Cotiza por pasos")
        _steps_title.setObjectName("guidedGroupBoxTitle")
        self.guided_favorites_button.setObjectName("chipButton")
        self.guided_favorites_button.setFixedHeight(32)
        self.guided_meili_indicator.setToolTip(
            "Estado de la búsqueda inteligente — se administra en Ctrl+Shift+A"
        )
        _steps_header.addWidget(_steps_title)
        _steps_header.addStretch()
        _steps_header.addWidget(self.guided_meili_indicator)
        _steps_header.addWidget(self.guided_favorites_button)
        steps_layout.addLayout(_steps_header)
        steps_layout.addWidget(self.guided_path_label)

        # Paso 1 — Ruta
        mode_title = QLabel("1. Elige una ruta")
        mode_title.setObjectName("guidedStepTitle")
        mode_title.setProperty("step", "1")
        mode_hint = QLabel("Uniformes por escuela o piezas generales.")
        mode_hint.setObjectName("guidedStepHint")
        mode_hint.setWordWrap(True)
        self.guided_mode_row = QHBoxLayout()
        self.guided_mode_row.setSpacing(8)
        steps_layout.addWidget(mode_title)
        steps_layout.addWidget(mode_hint)
        steps_layout.addLayout(self.guided_mode_row)
        # La puerta «Ropa» no va por pasos: fichas y cuadrícula con fotos,
        # como una tienda en línea (Daniel, 2026-10-20). Las secciones de
        # pasos se esconden cuando está activa; la ficha de abajo (tallas,
        # agregar) es la misma de siempre.
        from pos_uniformes.ui.helpers.ropa_grid_widget import RopaGridWidget

        self.guided_ropa_widget = RopaGridWidget()
        self.guided_ropa_widget.setVisible(False)
        self.guided_ropa_widget.genero_elegido.connect(self._handle_guided_gender_selected)
        self.guided_ropa_widget.seccion_elegida.connect(self._handle_guided_bucket_selected)
        self.guided_ropa_widget.prenda_elegida.connect(self._handle_guided_piece_selected)
        self.guided_ropa_widget.modelo_elegido.connect(self._handle_guided_product_selected)
        steps_layout.addWidget(self.guided_ropa_widget)

        # Paso 2 — Nivel
        self.guided_level_section = QWidget()
        level_layout = QVBoxLayout()
        level_layout.setContentsMargins(0, 0, 0, 0)
        level_layout.setSpacing(8)
        level_title = QLabel("2. Elige nivel")
        level_title.setObjectName("guidedStepTitle")
        level_title.setProperty("step", "2")
        level_hint = QLabel("Solo niveles disponibles.")
        level_hint.setObjectName("guidedStepHint")
        self.guided_level_grid = QGridLayout()
        self.guided_level_grid.setHorizontalSpacing(10)
        self.guided_level_grid.setVerticalSpacing(10)
        level_layout.addWidget(level_title)
        level_layout.addWidget(level_hint)
        level_layout.addLayout(self.guided_level_grid)
        self.guided_level_section.setLayout(level_layout)
        steps_layout.addWidget(self.guided_level_section)

        # Paso 3 — Escuela
        self.guided_school_section = QWidget()
        school_layout = QVBoxLayout()
        school_layout.setContentsMargins(0, 0, 0, 0)
        school_layout.setSpacing(8)
        school_title = QLabel("3. Elige escuela")
        school_title.setObjectName("guidedStepTitle")
        school_title.setProperty("step", "3")
        school_hint = QLabel("Escuelas del nivel elegido.")
        school_hint.setObjectName("guidedStepHint")
        school_hint.setWordWrap(True)
        school_scroll = QScrollArea()
        self.guided_school_scroll = school_scroll
        school_scroll.setWidgetResizable(True)
        school_scroll.setFrameShape(QFrame.Shape.NoFrame)
        school_scroll.setMinimumHeight(200)
        school_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        school_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        school_scroll.setObjectName("guidedScrollArea")
        school_scroll.viewport().setObjectName("guidedScrollViewport")
        self.guided_school_container = QWidget()
        self.guided_school_container.setObjectName("guidedGridSurface")
        self.guided_school_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.guided_school_grid = QGridLayout()
        self.guided_school_grid.setContentsMargins(0, 0, 0, 0)
        self.guided_school_grid.setHorizontalSpacing(10)
        self.guided_school_grid.setVerticalSpacing(10)
        self.guided_school_container.setLayout(self.guided_school_grid)
        school_scroll.setWidget(self.guided_school_container)
        school_layout.addWidget(school_title)
        school_layout.addWidget(school_hint)
        school_layout.addWidget(school_scroll, 1)

        # Paginación de escuelas: avanzar / regresar de página.
        self.guided_school_prev_button = QPushButton("◀ Anterior")
        self.guided_school_prev_button.setObjectName("secondaryButton")
        self.guided_school_prev_button.setMinimumHeight(44)
        self.guided_school_next_button = QPushButton("Siguiente ▶")
        self.guided_school_next_button.setObjectName("secondaryButton")
        self.guided_school_next_button.setMinimumHeight(44)
        self.guided_school_page_label = QLabel("Página 1 / 1")
        self.guided_school_page_label.setObjectName("guidedStepHint")
        self.guided_school_prev_button.clicked.connect(lambda: self._handle_guided_school_page(-1))
        self.guided_school_next_button.clicked.connect(lambda: self._handle_guided_school_page(1))
        self.guided_school_pager = QWidget()
        _school_pager_layout = QHBoxLayout()
        _school_pager_layout.setContentsMargins(0, 0, 0, 0)
        _school_pager_layout.setSpacing(8)
        _school_pager_layout.addWidget(self.guided_school_prev_button)
        _school_pager_layout.addStretch()
        _school_pager_layout.addWidget(self.guided_school_page_label)
        _school_pager_layout.addStretch()
        _school_pager_layout.addWidget(self.guided_school_next_button)
        self.guided_school_pager.setLayout(_school_pager_layout)
        self.guided_school_pager.setVisible(False)
        school_layout.addWidget(self.guided_school_pager)

        self.guided_school_section.setLayout(school_layout)
        steps_layout.addWidget(self.guided_school_section, 1)

        # Paso 4 — Tipo de uniforme
        self.guided_gender_section = QWidget()
        gender_section_layout = QVBoxLayout()
        gender_section_layout.setContentsMargins(0, 0, 0, 0)
        gender_section_layout.setSpacing(8)
        self.guided_gender_title_label = QLabel("4. Elige tipo de uniforme")
        self.guided_gender_title_label.setObjectName("guidedStepTitle")
        self.guided_gender_title_label.setProperty("step", "4")
        self.guided_gender_hint_label = QLabel("Elige la linea mas cercana a lo que buscan.")
        self.guided_gender_hint_label.setObjectName("guidedStepHint")
        self.guided_gender_hint_label.setWordWrap(True)
        self.guided_gender_row = QHBoxLayout()
        self.guided_gender_row.setSpacing(8)
        gender_section_layout.addWidget(self.guided_gender_title_label)
        gender_section_layout.addWidget(self.guided_gender_hint_label)
        gender_section_layout.addLayout(self.guided_gender_row)
        self.guided_gender_section.setLayout(gender_section_layout)
        steps_layout.addWidget(self.guided_gender_section)

        # Paso 5a — Perfil oficial
        self.guided_profile_section = QWidget()
        profile_section_layout = QVBoxLayout()
        profile_section_layout.setContentsMargins(0, 0, 0, 0)
        profile_section_layout.setSpacing(8)
        self.guided_profile_title_label = QLabel("5. Elige perfil oficial")
        self.guided_profile_title_label.setObjectName("guidedStepTitle")
        self.guided_profile_title_label.setProperty("step", "5")
        self.guided_profile_hint_label = QLabel("Usa este paso solo para separar niña, niño o compartido.")
        self.guided_profile_hint_label.setObjectName("guidedStepHint")
        self.guided_profile_hint_label.setWordWrap(True)
        self.guided_profile_row = QHBoxLayout()
        self.guided_profile_row.setSpacing(8)
        profile_section_layout.addWidget(self.guided_profile_title_label)
        profile_section_layout.addWidget(self.guided_profile_hint_label)
        profile_section_layout.addLayout(self.guided_profile_row)
        self.guided_profile_section.setLayout(profile_section_layout)
        steps_layout.addWidget(self.guided_profile_section)

        # Paso 5b — Grupo (básicos/extras)
        self.guided_bucket_section = QWidget()
        bucket_section_layout = QVBoxLayout()
        bucket_section_layout.setContentsMargins(0, 0, 0, 0)
        bucket_section_layout.setSpacing(8)
        self.guided_bucket_title_label = QLabel("5. Elige grupo")
        self.guided_bucket_title_label.setObjectName("guidedStepTitle")
        self.guided_bucket_title_label.setProperty("step", "5")
        self.guided_bucket_hint_label = QLabel("Separa basicos y extras para reducir la lista.")
        self.guided_bucket_hint_label.setObjectName("guidedStepHint")
        self.guided_bucket_hint_label.setWordWrap(True)
        self.guided_bucket_row = QHBoxLayout()
        self.guided_bucket_row.setSpacing(8)
        bucket_section_layout.addWidget(self.guided_bucket_title_label)
        bucket_section_layout.addWidget(self.guided_bucket_hint_label)
        bucket_section_layout.addLayout(self.guided_bucket_row)
        self.guided_bucket_section.setLayout(bucket_section_layout)
        steps_layout.addWidget(self.guided_bucket_section)

        # Paso 6 — Tipo de pieza
        self.guided_piece_section = QWidget()
        piece_section_layout = QVBoxLayout()
        piece_section_layout.setContentsMargins(0, 0, 0, 0)
        piece_section_layout.setSpacing(8)
        self.guided_piece_title_label = QLabel("6. Elige tipo de pieza")
        self.guided_piece_title_label.setObjectName("guidedStepTitle")
        self.guided_piece_title_label.setProperty("step", "6")
        self.guided_piece_hint_label = QLabel("Primero elige la familia de prenda que buscan.")
        self.guided_piece_hint_label.setObjectName("guidedStepHint")
        self.guided_piece_hint_label.setWordWrap(True)
        self.guided_piece_groups_layout = QVBoxLayout()
        self.guided_piece_groups_layout.setContentsMargins(0, 0, 0, 0)
        self.guided_piece_groups_layout.setSpacing(6)
        piece_section_layout.addWidget(self.guided_piece_title_label)
        piece_section_layout.addWidget(self.guided_piece_hint_label)
        piece_section_layout.addLayout(self.guided_piece_groups_layout)
        self.guided_piece_section.setLayout(piece_section_layout)
        steps_layout.addWidget(self.guided_piece_section)

        # Paso 7 — Modelos sugeridos
        self.guided_products_section = QWidget()
        products_section_layout = QVBoxLayout()
        products_section_layout.setContentsMargins(0, 0, 0, 0)
        products_section_layout.setSpacing(8)
        self.guided_products_title_label = QLabel("7. Modelos sugeridos")
        self.guided_products_title_label.setObjectName("guidedStepTitle")
        self.guided_products_title_label.setProperty("step", "7")
        self.guided_products_hint_label = QLabel("Toca una tarjeta para elegir el modelo.")
        self.guided_products_hint_label.setObjectName("guidedStepHint")
        self.guided_products_hint_label.setWordWrap(True)
        self.guided_empty_label.setObjectName("guidedPath")
        self.guided_product_scroll = QScrollArea()
        self.guided_product_scroll.setWidgetResizable(True)
        self.guided_product_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.guided_product_scroll.setMinimumHeight(180)
        self.guided_product_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.guided_product_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.guided_product_scroll.setObjectName("guidedScrollArea")
        self.guided_product_scroll.viewport().setObjectName("guidedScrollViewport")
        self.guided_product_container = QWidget()
        self.guided_product_container.setObjectName("guidedGridSurface")
        self.guided_product_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.guided_product_flow_layout = FlowLayout(margin=4, h_spacing=6, v_spacing=6)
        self.guided_product_container.setLayout(self.guided_product_flow_layout)
        self.guided_product_scroll.setWidget(self.guided_product_container)
        products_section_layout.addWidget(self.guided_products_title_label)
        products_section_layout.addWidget(self.guided_products_hint_label)
        # Se agrega el paginador de modelos al final (tras el scroll).
        products_section_layout.addWidget(self.guided_empty_label)
        products_section_layout.addWidget(self.guided_product_scroll, 1)

        # Paginación de modelos: avanzar / regresar de página.
        self.guided_product_prev_button = QPushButton("◀ Anterior")
        self.guided_product_prev_button.setObjectName("secondaryButton")
        self.guided_product_prev_button.setMinimumHeight(44)
        self.guided_product_next_button = QPushButton("Siguiente ▶")
        self.guided_product_next_button.setObjectName("secondaryButton")
        self.guided_product_next_button.setMinimumHeight(44)
        self.guided_product_page_label = QLabel("Página 1 / 1")
        self.guided_product_page_label.setObjectName("guidedStepHint")
        self.guided_product_prev_button.clicked.connect(lambda: self._handle_guided_product_page(-1))
        self.guided_product_next_button.clicked.connect(lambda: self._handle_guided_product_page(1))
        self.guided_product_pager = QWidget()
        _product_pager_layout = QHBoxLayout()
        _product_pager_layout.setContentsMargins(0, 0, 0, 0)
        _product_pager_layout.setSpacing(8)
        _product_pager_layout.addWidget(self.guided_product_prev_button)
        _product_pager_layout.addStretch()
        _product_pager_layout.addWidget(self.guided_product_page_label)
        _product_pager_layout.addStretch()
        _product_pager_layout.addWidget(self.guided_product_next_button)
        self.guided_product_pager.setLayout(_product_pager_layout)
        self.guided_product_pager.setVisible(False)
        products_section_layout.addWidget(self.guided_product_pager)

        self.guided_products_section.setLayout(products_section_layout)
        steps_layout.addWidget(self.guided_products_section, 1)

        # Footer removido (2026-07-11): "Limpiar pasos" y "Piezas generales" ya
        # no se usan — la ruta se elige en el paso 1 y la navegación de escuelas
        # ahora es por páginas (paso 3). Los botones siguen creados por si se
        # retoman, pero no se muestran.

        steps_box.setLayout(steps_layout)
        return steps_box

    def _build_guided_detail_card(self) -> QFrame:
        """Construye el card de producto seleccionado (ícono + variantes + acciones)."""
        detail_box = QFrame()
        detail_box.setObjectName("guidedStepsCard")
        detail_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        detail_layout = QVBoxLayout()
        detail_layout.setContentsMargins(12, 8, 12, 8)
        detail_layout.setSpacing(4)

        # Fila compacta: ícono + texto + acciones
        self._guided_detail_compact_row = QHBoxLayout()
        self._guided_detail_compact_row.setSpacing(8)
        self.guided_visual_icon_label.setFixedSize(48, 48)
        self._guided_detail_compact_row.addWidget(
            self.guided_visual_icon_label, 0, Qt.AlignmentFlag.AlignVCenter
        )
        self.guided_detail_title_label.setObjectName("satDetailTitle")
        self.guided_detail_meta_label.setObjectName("satDetailMeta")
        self.guided_detail_meta_label.setWordWrap(True)
        self.guided_detail_notes_label.setObjectName("satDetailNotes")
        self.guided_detail_notes_label.setWordWrap(True)
        detail_text_layout = QVBoxLayout()
        detail_text_layout.setSpacing(0)
        detail_text_layout.addWidget(self.guided_detail_title_label)
        detail_text_layout.addWidget(self.guided_detail_meta_label)
        self._guided_detail_compact_row.addLayout(detail_text_layout, 1)

        # Acciones en la misma fila
        self.guided_qty_spin.setRange(1, 100)
        self.guided_qty_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.guided_qty_spin.setValue(1)
        self.guided_add_button.setObjectName("primaryButton")
        self.guided_add_button.setMinimumHeight(34)
        self.guided_print_label_button.setObjectName("ghostButton")
        self._guided_detail_compact_row.addWidget(self.guided_print_label_button)
        self._guided_detail_compact_row.addWidget(self.guided_qty_spin)
        self._guided_detail_compact_row.addWidget(self.guided_add_button)

        detail_layout.addLayout(self._guided_detail_compact_row)
        detail_layout.addWidget(self.guided_detail_notes_label)

        # Variantes (sección expandida, se oculta durante búsqueda)
        self.guided_variant_section = QWidget()
        variant_section_layout = QVBoxLayout()
        variant_section_layout.setContentsMargins(0, 0, 0, 0)
        variant_section_layout.setSpacing(6)
        self.guided_variant_title_label = QLabel("Variantes disponibles")
        self.guided_variant_title_label.setObjectName("guidedStepHint")
        self.guided_variant_groups_layout = QVBoxLayout()
        self.guided_variant_groups_layout.setContentsMargins(0, 0, 0, 0)
        self.guided_variant_groups_layout.setSpacing(6)
        variant_section_layout.addWidget(self.guided_variant_title_label)
        variant_section_layout.addLayout(self.guided_variant_groups_layout)
        self.guided_variant_section.setLayout(variant_section_layout)
        self.guided_detail_scroll = self.guided_variant_section

        detail_layout.addWidget(self.guided_variant_section)
        detail_box.setLayout(detail_layout)
        return detail_box

    def _build_share_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        action_card = QGroupBox("Salida del presupuesto")
        action_layout = QVBoxLayout()
        action_layout.setSpacing(10)
        self.share_status_label.setObjectName("satStatus")
        self.share_back_search_button.setObjectName("ghostButton")
        self.share_refresh_button.setObjectName("secondaryButton")
        self.quote_whatsapp_button.setObjectName("secondaryButton")
        self.quote_print_button.setObjectName("primaryButton")
        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        button_row.addWidget(self.share_back_search_button)
        button_row.addWidget(self.share_refresh_button)
        button_row.addStretch()
        button_row.addWidget(self.quote_whatsapp_button)
        button_row.addWidget(self.quote_print_button)
        action_layout.addWidget(self.share_status_label)
        action_layout.addLayout(button_row)
        action_card.setLayout(action_layout)

        detail_card = QGroupBox("Detalle listo para salida")
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        self.share_customer_label.setObjectName("satDetailTitle")
        self.share_meta_label.setObjectName("satDetailMeta")
        self.share_meta_label.setWordWrap(True)
        self.share_notes_label.setObjectName("satDetailNotes")
        self.share_notes_label.setWordWrap(True)
        self.share_detail_table.setColumnCount(6)
        self.share_detail_table.setHorizontalHeaderLabels(["SKU", "Producto", "Talla", "Cantidad", "Precio", "Subtotal"])
        self.share_detail_table.verticalHeader().setVisible(False)
        self.share_detail_table.setAlternatingRowColors(True)
        self.share_detail_table.setSelectionBehavior(self.share_detail_table.SelectionBehavior.SelectRows)
        _configure_satellite_table(
            self.share_detail_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5),
        )
        detail_layout.addWidget(self.share_customer_label)
        detail_layout.addWidget(self.share_meta_label)
        detail_layout.addWidget(self.share_notes_label)
        detail_layout.addWidget(self.share_detail_table)
        detail_card.setLayout(detail_layout)

        layout.addWidget(action_card)
        layout.addWidget(detail_card, 1)
        page.setLayout(layout)
        return page

    def _build_tariff_page(self) -> QWidget:
        from PyQt6.QtGui import QFontDatabase
        from pos_uniformes.ui.helpers.ticket_print_layout_helper import TICKET_FONT_POINT_SIZE

        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # — Selector de escuela —
        selector_card = QGroupBox("Selecciona una escuela")
        selector_layout = QHBoxLayout()
        selector_layout.setSpacing(10)
        self.tariff_school_combo.setMinimumWidth(280)
        self.tariff_school_combo.setPlaceholderText("Elige escuela...")
        self.tariff_generate_button.setObjectName("primaryButton")
        self.tariff_print_button.setObjectName("secondaryButton")
        self.tariff_print_button.setEnabled(False)
        selector_layout.addWidget(self.tariff_school_combo, 1)
        selector_layout.addWidget(self.tariff_generate_button)
        selector_layout.addWidget(self.tariff_print_button)
        selector_card.setLayout(selector_layout)

        # — Vista previa —
        preview_card = QGroupBox("Vista previa del tarifario")
        preview_layout = QVBoxLayout()
        mono_family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
        self.tariff_preview.setStyleSheet(
            f'QTextEdit {{ font-family: "{mono_family}"; font-size: {TICKET_FONT_POINT_SIZE}pt;'
            f" font-weight: bold; }}"
        )
        self.tariff_preview.setPlaceholderText("Selecciona una escuela y presiona Generar.")
        preview_layout.addWidget(self.tariff_preview)
        preview_card.setLayout(preview_layout)

        layout.addWidget(selector_card)
        layout.addWidget(preview_card, 1)
        page.setLayout(layout)
        return page

    def _build_kiosk_panel(self) -> QWidget:
        root = QWidget()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # ======== COLUMNA IZQUIERDA ========
        left = QWidget()
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(14)

        # --- Tarjeta de escaneo ---
        self.kiosk_scan_input.setPlaceholderText("Escanea o captura el SKU aquí")
        self.kiosk_scan_input.setClearButtonEnabled(True)
        self.kiosk_scan_input.setObjectName("satScanInput")
        self.kiosk_scan_input.setMinimumHeight(46)
        self.kiosk_scan_input.setMinimumWidth(0)
        self.kiosk_lookup_button.setObjectName("secondaryButton")
        self.kiosk_add_button.setObjectName("addToCartButton")

        scan_field_label = QLabel("CÓDIGO DE PRODUCTO")
        scan_field_label.setObjectName("satKioskScanLabel")

        scan_input_row = QHBoxLayout()
        scan_input_row.setSpacing(10)
        scan_input_row.addWidget(self.kiosk_scan_input, 1)

        scan_action_row = QHBoxLayout()
        scan_action_row.setSpacing(10)
        scan_action_row.addWidget(self.kiosk_lookup_button)
        scan_action_row.addWidget(self.kiosk_add_button, 1)

        scan_card = QFrame()
        scan_card.setObjectName("satScanCard")
        scan_card_layout = QVBoxLayout()
        scan_card_layout.setContentsMargins(20, 16, 20, 16)
        scan_card_layout.setSpacing(12)
        scan_card_layout.addWidget(scan_field_label)
        scan_card_layout.addLayout(scan_input_row)
        scan_card_layout.addLayout(scan_action_row)
        scan_card.setLayout(scan_card_layout)

        # --- Tarjeta hero del producto ---
        self.kiosk_lookup_sku_label.setObjectName("satKioskSku")
        self.kiosk_lookup_product_label.setObjectName("satKioskProduct")
        self.kiosk_lookup_talla_label.setObjectName("satKioskTalla")
        self.kiosk_lookup_talla_label.setWordWrap(True)
        self.kiosk_lookup_price_label.setObjectName("satKioskPrice")
        self.kiosk_lookup_status_label.setObjectName("satKioskBadge")
        self.kiosk_lookup_detail_label.setObjectName("satKioskBody")
        self.kiosk_lookup_context_label.setObjectName("satKioskBody")
        self.kiosk_lookup_notes_label.setObjectName("satKioskBody")
        self.kiosk_visual_icon_label.setFixedSize(_HUECO_VISUAL, _HUECO_VISUAL)
        # Sin esto el dibujo se pega a la IZQUIERDA de su caja: una «M» de 112
        # en una caja de 148 deja 36 puntos de aire a la derecha, y se lee
        # como que está fuera de lugar (Daniel, 2026-10-09).
        self.kiosk_visual_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.kiosk_lookup_product_label.setWordWrap(True)
        self.kiosk_lookup_detail_label.setWordWrap(True)
        self.kiosk_lookup_context_label.setWordWrap(True)
        self.kiosk_lookup_notes_label.setWordWrap(True)

        hero_icon_text = QHBoxLayout()
        hero_icon_text.setSpacing(20)
        hero_icon_text.addWidget(self.kiosk_visual_icon_label, 0, Qt.AlignmentFlag.AlignTop)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(4)
        hero_text.addWidget(self.kiosk_lookup_sku_label)
        hero_text.addWidget(self.kiosk_lookup_product_label)
        hero_text.addWidget(self.kiosk_lookup_talla_label)
        hero_text.addSpacing(6)
        hero_text.addWidget(self.kiosk_lookup_price_label)
        hero_text.addWidget(self.kiosk_lookup_status_label, 0, Qt.AlignmentFlag.AlignLeft)
        hero_icon_text.addLayout(hero_text, 1)

        hero_divider = QFrame()
        hero_divider.setObjectName("satHeroDivider")
        hero_divider.setFrameShape(QFrame.Shape.HLine)

        hero_card = QFrame()
        hero_card.setObjectName("satProductHeroCard")
        hero_card_layout = QVBoxLayout()
        hero_card_layout.setContentsMargins(22, 20, 22, 20)
        hero_card_layout.setSpacing(12)
        hero_card_layout.addLayout(hero_icon_text)
        hero_card_layout.addWidget(hero_divider)
        hero_card_layout.addWidget(self.kiosk_lookup_detail_label)
        hero_card_layout.addWidget(self.kiosk_lookup_context_label)
        hero_card_layout.addWidget(self.kiosk_lookup_notes_label)
        hero_card_layout.addStretch()
        hero_card.setLayout(hero_card_layout)

        left_layout.addWidget(scan_card)
        left_layout.addWidget(hero_card, 1)
        left.setLayout(left_layout)

        # ======== COLUMNA DERECHA ========
        self.kiosk_open_quote_button.setObjectName("secondaryButton")
        self.kiosk_open_search_button.setObjectName("ghostButton")

        quick_nav_row = QHBoxLayout()
        quick_nav_row.setSpacing(8)
        quick_nav_row.addWidget(self.kiosk_open_quote_button, 1)
        quick_nav_row.addWidget(self.kiosk_open_search_button, 1)

        recent_title = QLabel("Escaneos recientes")
        recent_title.setObjectName("satDetailTitle")
        recent_hint = QLabel("Toca una fila para volver a cargarla.")
        recent_hint.setObjectName("satMeta")

        self.kiosk_recent_table.setColumnCount(5)
        self.kiosk_recent_table.setHorizontalHeaderLabels(
            ["SKU", "Producto", "Precio", "Escuela", "Detalle"]
        )
        self.kiosk_recent_table.verticalHeader().setVisible(False)
        self.kiosk_recent_table.setAlternatingRowColors(True)
        self.kiosk_recent_table.setSelectionBehavior(
            self.kiosk_recent_table.SelectionBehavior.SelectRows
        )
        self.kiosk_recent_table.setMinimumWidth(480)
        self.kiosk_recent_table.setMinimumHeight(520)
        _configure_satellite_table(
            self.kiosk_recent_table,
            stretch_columns=(1, 4),
            resize_columns=(0, 2, 3),
        )

        recent_card = QFrame()
        recent_card.setObjectName("satRecentCard")
        recent_card_layout = QVBoxLayout()
        recent_card_layout.setContentsMargins(16, 16, 16, 16)
        recent_card_layout.setSpacing(10)
        recent_card_layout.addWidget(recent_title)
        recent_card_layout.addWidget(recent_hint)
        recent_card_layout.addWidget(self.kiosk_recent_table, 1)
        recent_card.setLayout(recent_card_layout)

        right = QWidget()
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)
        right_layout.addLayout(quick_nav_row)
        right_layout.addWidget(recent_card, 1)
        right.setLayout(right_layout)

        layout.addWidget(left, 5)
        layout.addWidget(right, 3)
        root.setLayout(layout)
        return root

    def _make_form_label(self, text: str) -> QLabel:
        """Etiqueta de campo de formulario con estilo satFieldLabel."""
        label = QLabel(text)
        label.setObjectName("satFieldLabel")
        return label

    def _build_editor_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(12)
        layout.addWidget(self._build_editor_form_panel())
        layout.addWidget(self._build_editor_cart_panel(), 1)
        layout.addWidget(self._build_offline_saved_panel())
        panel.setLayout(layout)
        return panel

    def _build_editor_form_panel(self) -> QGroupBox:
        """Construye el panel de datos del presupuesto: escaneo, form y acciones."""
        editor_box = QGroupBox("Presupuesto actual")
        editor_layout = QVBoxLayout()
        editor_layout.setSpacing(10)

        configure_friendly_date_edit(
            self.quote_validity_input,
            minimum_date=QDate.currentDate(),
            initial_date=self._default_quote_validity_date(),
        )
        self.quote_note_input.setMaximumHeight(90)
        self.quote_note_input.setPlaceholderText("Observaciones adicionales")
        self.quote_draft_button.setObjectName("ghostButton")
        self.quote_emit_button.setObjectName("primaryButton")
        self.quote_print_cart_button.setObjectName("ghostButton")
        self.quote_qty_down_button.setObjectName("ghostButton")
        self.quote_qty_up_button.setObjectName("ghostButton")
        self.quote_remove_button.setObjectName("secondaryButton")
        self.quote_clear_button.setObjectName("ghostButton")
        self.quote_create_client_button.setObjectName("ghostButton")
        self.quote_folio_input.setObjectName("satFieldValue")
        self.quick_scan_input.setPlaceholderText("Escanea cliente o SKU")
        self.quick_scan_input.setClearButtonEnabled(True)
        self.quick_scan_input.setMinimumWidth(440)
        self.quick_scan_input.setMaximumWidth(520)
        self.quick_scan_input.setObjectName("satScanInput")
        self.quick_scan_input.setToolTip("Escanea codigo de cliente o SKU de producto. Empleada se integrara despues.")
        self.quick_scan_button.setObjectName("ghostButton")
        self.quick_scan_button.setText("OK")
        self.quote_client_combo.setEnabled(False)
        self.quote_client_combo.setToolTip("Cliente asignado por escaneo QR. No se puede cambiar manualmente.")

        scan_stack = QVBoxLayout()
        scan_stack.setSpacing(4)
        scan_stack.addWidget(self._make_form_label("Escaneo"))
        scan_row = QHBoxLayout()
        scan_row.setSpacing(6)
        scan_row.addWidget(self.quick_scan_input, 1)
        scan_row.addWidget(self.quick_scan_button)
        scan_row.addStretch(2)
        scan_stack.addLayout(scan_row)

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(8)
        form.addWidget(self._make_form_label("Folio"), 0, 0)
        form.addWidget(self.quote_folio_input, 0, 1, 1, 2)
        form.addWidget(self._make_form_label("Cliente (QR)"), 0, 3)
        form.addWidget(self.quote_client_combo, 0, 4, 1, 2)
        form.addWidget(self.quote_create_client_button, 0, 6)
        form.addWidget(self._make_form_label("Vigencia"), 1, 0)
        form.addWidget(self.quote_validity_input, 1, 1, 1, 2)
        form.addWidget(self._make_form_label("Observacion"), 2, 0)
        form.addWidget(self.quote_note_input, 2, 1, 1, 6)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(4, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.quote_draft_button)
        actions.addWidget(self.quote_emit_button)
        actions.addWidget(self.quote_print_cart_button)
        actions.addStretch()
        actions.addWidget(self.quote_qty_down_button)
        actions.addWidget(self.quote_qty_up_button)
        actions.addWidget(self.quote_remove_button)
        actions.addWidget(self.quote_clear_button)

        editor_layout.addLayout(scan_stack)
        editor_layout.addLayout(form)
        editor_layout.addLayout(actions)
        editor_box.setLayout(editor_layout)
        return editor_box

    def _build_editor_cart_panel(self) -> QGroupBox:
        """Construye el panel del carrito: tabla de líneas, totales y resumen."""
        cart_box = QGroupBox("Carrito")
        cart_layout = QVBoxLayout()
        cart_layout.setSpacing(10)

        self.quote_cart_table.setColumnCount(7)
        self.quote_cart_table.setHorizontalHeaderLabels(
            ["Cantidad", "Producto", "Talla", "Nivel", "Escuela", "Precio", "Subtotal"]
        )
        self.quote_cart_table.setObjectName("cashierCartTable")
        self.quote_cart_table.verticalHeader().setVisible(False)
        self.quote_cart_table.verticalHeader().setDefaultSectionSize(46)
        self.quote_cart_table.setAlternatingRowColors(True)
        self.quote_cart_table.setSelectionBehavior(self.quote_cart_table.SelectionBehavior.SelectRows)
        self.quote_cart_table.setMinimumHeight(320)
        _configure_satellite_table(
            self.quote_cart_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5, 6),
        )

        totals_card = QFrame()
        totals_card.setObjectName("satTotalsCard")
        totals_layout = QVBoxLayout()
        totals_layout.setContentsMargins(16, 14, 16, 14)
        totals_layout.setSpacing(4)
        totals_title = QLabel("Presupuesto estimado")
        totals_title.setObjectName("satMeta")
        self.quote_total_label.setObjectName("satTotal")
        totals_layout.addWidget(totals_title)
        totals_layout.addWidget(self.quote_total_label)
        totals_card.setLayout(totals_layout)

        self.quote_summary_label.setObjectName("satSummary")
        self.quote_school_summary_label.setObjectName("satDetailMeta")
        self.quote_school_summary_label.setWordWrap(True)

        cart_layout.addWidget(self.quote_cart_table)
        cart_layout.addWidget(totals_card, 0, Qt.AlignmentFlag.AlignRight)
        cart_layout.addWidget(self.quote_summary_label)
        cart_layout.addWidget(self.quote_school_summary_label)
        cart_box.setLayout(cart_layout)
        return cart_box

    def _build_offline_saved_panel(self) -> QGroupBox:
        box = QGroupBox("Guardados localmente (sin conexion)")
        box.setObjectName("infoCard")
        layout = QVBoxLayout()
        layout.setSpacing(8)

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Folio", "Cliente", "Total", "Acciones"])
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(table.SelectionBehavior.SelectRows)
        table.setEditTriggers(table.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setMinimumHeight(120)
        table.setMaximumHeight(220)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, header.ResizeMode.Stretch)
        header.setSectionResizeMode(2, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, header.ResizeMode.ResizeToContents)

        self.offline_saved_quotes_table = table
        self.offline_saved_box = box
        layout.addWidget(table)
        box.setLayout(layout)
        box.setVisible(False)
        return box

    def _refresh_offline_saved_list(self) -> None:
        if self.offline_saved_quotes_table is None or self.offline_saved_box is None:
            return
        quotes = list_offline_quotes()
        self.offline_saved_box.setVisible(bool(quotes))
        table = self.offline_saved_quotes_table
        table.setRowCount(len(quotes))
        for row_idx, q in enumerate(quotes):
            folio = str(q.get("folio", ""))
            table.setItem(row_idx, 0, _table_item(folio))
            table.setItem(row_idx, 1, _table_item(str(q.get("client_name", ""))))
            table.setItem(row_idx, 2, _table_item(f"${q.get('total', '0')}"))
            btn_widget = QWidget()
            btn_layout = QHBoxLayout()
            btn_layout.setContentsMargins(4, 2, 4, 2)
            btn_layout.setSpacing(4)
            print_btn = QPushButton("Imprimir")
            print_btn.setObjectName("ghostButton")
            del_btn = QPushButton("Eliminar")
            del_btn.setObjectName("dangerButton")
            print_btn.clicked.connect(lambda _checked, f=folio: self._handle_print_offline_quote(f))
            del_btn.clicked.connect(lambda _checked, f=folio: self._handle_delete_offline_quote(f))
            btn_layout.addWidget(print_btn)
            btn_layout.addWidget(del_btn)
            btn_widget.setLayout(btn_layout)
            table.setCellWidget(row_idx, 3, btn_widget)

    def _handle_print_offline_quote(self, folio: str) -> None:
        q = get_offline_quote(folio)
        if q is None:
            QMessageBox.warning(self, "No encontrado", f"El presupuesto {folio} no existe.")
            return
        from datetime import date
        try:
            validity_str = q.get("validity_date", "")
            validity_date = date.fromisoformat(validity_str) if validity_str else None
        except Exception:
            validity_date = None
        cart_view = build_quote_cart_view(q.get("cart", []))
        content = _build_cart_ticket_text(
            folio=folio,
            client_name=str(q.get("client_name", "Sin cliente")),
            cart=q.get("cart", []),
            total=cart_view.total,
            validity_date=validity_date,
            notes=str(q.get("notes", "")),
        )
        open_printable_text_dialog(self, f"Presupuesto {folio}", content)

    def _handle_delete_offline_quote(self, folio: str) -> None:
        reply = QMessageBox.question(
            self,
            "Eliminar presupuesto local",
            f"¿Eliminar el presupuesto {folio} del almacenamiento local?\nEsta accion no se puede deshacer.",
        )
        if reply == QMessageBox.StandardButton.Yes:
            delete_offline_quote(folio)
            self._refresh_offline_saved_list()

    def _refresh_offline_quotes(self) -> None:
        """Popula quote_table con los presupuestos guardados localmente."""
        from datetime import date as _date
        quotes = list_offline_quotes()
        self.quote_table.setRowCount(len(quotes))
        for row_index, q in enumerate(quotes):
            folio = str(q.get("folio", ""))
            client = str(q.get("client_name", ""))
            total = f"${q.get('total', '0')}"
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_label = _date.fromisoformat(validity_str).strftime("%d/%m/%Y") if validity_str else ""
            except Exception:
                validity_label = validity_str
            created_str = str(q.get("created_at", ""))[:10]
            values = [folio, client, "LOCAL", total, "", validity_label, created_str]
            for col, val in enumerate(values):
                self.quote_table.setItem(row_index, col, _table_item(val))
            item = self.quote_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, folio)
        self.quote_status_label.setText(
            f"{len(quotes)} presupuesto(s) guardado(s) localmente."
            if quotes else "Sin presupuestos locales aun."
        )
        self._offline_selected_quote = None
        self.selected_quote_state = ""
        self.selected_quote_phone = ""
        self._apply_quote_detail_view(build_empty_quote_detail_view())
        self._apply_share_detail_view(build_empty_quote_detail_view())
        self.share_status_label.setText("Selecciona un presupuesto local para compartirlo.")
        self._apply_action_state()

    def _build_history_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(12)

        history_box = QGroupBox("Presupuestos recientes")
        history_layout = QVBoxLayout()
        history_layout.setSpacing(10)
        self.quote_search_input.setPlaceholderText("Buscar por folio, cliente, telefono o SKU")
        self.quote_search_input.setClearButtonEnabled(True)
        self.quote_state_combo.addItem("Estado: todos", "")
        self.quote_state_combo.addItem("Emitidos", "EMITIDO")
        self.quote_state_combo.addItem("Vencidos", "VENCIDO")
        self.quote_state_combo.addItem("Borradores", "BORRADOR")
        self.quote_state_combo.addItem("Cancelados", "CANCELADO")
        self.quote_state_combo.addItem("Convertidos", "CONVERTIDO")
        self.quote_refresh_button.setObjectName("ghostButton")
        self.quote_resume_button.setObjectName("secondaryButton")
        self.quote_emit_selected_button.setObjectName("secondaryButton")
        self.quote_open_share_button.setObjectName("ghostButton")
        self.quote_cancel_button.setObjectName("dangerButton")
        self.quote_status_label.setObjectName("satStatus")

        filters = QHBoxLayout()
        filters.setSpacing(8)
        filters.addWidget(self.quote_search_input, 1)
        filters.addWidget(self.quote_state_combo)
        filters.addWidget(self.quote_refresh_button)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.quote_resume_button)
        actions.addWidget(self.quote_emit_selected_button)
        actions.addWidget(self.quote_open_share_button)
        actions.addStretch()
        actions.addWidget(self.quote_cancel_button)

        self.quote_table.setColumnCount(7)
        self.quote_table.setHorizontalHeaderLabels(
            ["Folio", "Cliente", "Estado", "Total", "Usuario", "Vigencia", "Fecha"]
        )
        self.quote_table.verticalHeader().setVisible(False)
        self.quote_table.setAlternatingRowColors(True)
        self.quote_table.setSelectionBehavior(self.quote_table.SelectionBehavior.SelectRows)
        self.quote_table.setMinimumHeight(320)
        _configure_satellite_table(
            self.quote_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5, 6),
        )

        self.quote_action_hint_label.setObjectName("quoteActionHint")
        history_layout.addWidget(self.quote_status_label)
        history_layout.addLayout(filters)
        history_layout.addLayout(actions)
        history_layout.addWidget(self.quote_action_hint_label)
        history_layout.addWidget(self.quote_table)
        history_box.setLayout(history_layout)

        detail_box = QGroupBox("Detalle seleccionado")
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        self.quote_customer_label.setObjectName("satDetailTitle")
        self.quote_meta_label.setObjectName("satDetailMeta")
        self.quote_meta_label.setWordWrap(True)
        self.quote_notes_label.setObjectName("satDetailNotes")
        self.quote_notes_label.setWordWrap(True)
        self.quote_detail_table.setColumnCount(6)
        self.quote_detail_table.setHorizontalHeaderLabels(["SKU", "Producto", "Talla", "Cantidad", "Precio", "Subtotal"])
        self.quote_detail_table.verticalHeader().setVisible(False)
        self.quote_detail_table.setAlternatingRowColors(True)
        self.quote_detail_table.setSelectionBehavior(self.quote_detail_table.SelectionBehavior.SelectRows)
        _configure_satellite_table(
            self.quote_detail_table,
            stretch_columns=(1,),
            resize_columns=(0, 2, 3, 4, 5),
        )
        detail_layout.addWidget(self.quote_customer_label)
        detail_layout.addWidget(self.quote_meta_label)
        detail_layout.addWidget(self.quote_notes_label)
        detail_layout.addWidget(self.quote_detail_table)
        detail_box.setLayout(detail_layout)

        layout.addWidget(history_box)
        layout.addWidget(detail_box, 1)
        panel.setLayout(layout)
        return panel

    def _bind_events(self) -> None:
        self.refresh_button.clicked.connect(self.refresh_all)
        self.exit_button.clicked.connect(self.close)
        self.nav_kiosk_button.clicked.connect(lambda: self._set_page("kiosk"))
        self.nav_catalog_button.clicked.connect(lambda: self._set_page("catalog"))
        self.nav_guided_button.clicked.connect(lambda: self._set_page("guided"))
        self.nav_quote_button.clicked.connect(lambda: self._set_page("quote"))
        self.nav_quicksale_button.clicked.connect(lambda: self._set_page("quicksale"))
        self.nav_share_button.clicked.connect(lambda: self._set_page("share"))
        self.nav_search_button.clicked.connect(lambda: self._set_page("search"))
        self.nav_tariff_button.clicked.connect(lambda: self._set_page("tariff"))
        self.nav_libreta_button.clicked.connect(lambda: self._set_page("libreta"))
        self.nav_calendario_button.clicked.connect(lambda: self._set_page("calendario"))
        self.nav_conteos_button.clicked.connect(lambda: self._set_page("conteos"))
        self.nav_camaras_button.clicked.connect(self._open_camera_wall)
        self.tariff_generate_button.clicked.connect(self._handle_generate_tariff)
        self.tariff_print_button.clicked.connect(self._handle_print_tariff)
        self.quick_scan_button.clicked.connect(self._handle_quick_scan)
        self.quick_scan_input.returnPressed.connect(self._handle_quick_scan)
        self.kiosk_open_quote_button.clicked.connect(lambda: self._set_page("quote"))
        self.kiosk_open_search_button.clicked.connect(lambda: self._set_page("catalog"))
        self.quote_refresh_button.clicked.connect(self.refresh_all)
        self.kiosk_lookup_button.clicked.connect(self._handle_lookup_scan)
        self.kiosk_scan_input.returnPressed.connect(self._handle_lookup_scan)
        self.kiosk_add_button.clicked.connect(self._handle_add_lookup_to_quote)
        self.kiosk_recent_table.itemSelectionChanged.connect(self._handle_recent_scan_selection)
        self.catalog_refresh_button.clicked.connect(self.refresh_all)
        self.catalog_search_input.textChanged.connect(lambda _: self._schedule_catalog_browser_refresh_reset_page())
        self.catalog_search_input.returnPressed.connect(self._handle_catalog_browser_filters_changed_reset_page)
        self.catalog_level_combo.currentIndexChanged.connect(self._handle_catalog_level_changed)
        self.catalog_school_combo.currentIndexChanged.connect(self._handle_catalog_browser_filters_changed_reset_page)
        self.catalog_include_general_combo.currentIndexChanged.connect(self._handle_catalog_browser_filters_changed_reset_page)
        self.catalog_table.itemSelectionChanged.connect(self._handle_catalog_selection)
        self.catalog_add_button.clicked.connect(self._handle_add_catalog_selection_to_quote)
        self.catalog_print_label_button.clicked.connect(self._print_label_for_selected_catalog_row)
        QShortcut(QKeySequence("Ctrl+P"), self.catalog_table).activated.connect(
            self._print_label_for_selected_catalog_row
        )
        _guided_ctrl_p = QShortcut(QKeySequence("Ctrl+P"), self.guided_page_scroll)
        _guided_ctrl_p.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        _guided_ctrl_p.activated.connect(self._print_label_for_guided_selection)
        _guided_ctrl_shift_l = QShortcut(QKeySequence("Ctrl+Shift+L"), self.guided_page_scroll)
        _guided_ctrl_shift_l.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        _guided_ctrl_shift_l.activated.connect(self._open_school_product_link_admin)
        # Ctrl+Shift+R: ver lo REAL (lo que de verdad se vendió, sin tus
        # ajustes). Lo normal es lo oficial, y no lleva ninguna marca.
        _real_shortcut = QShortcut(QKeySequence("Ctrl+Shift+R"), self)
        _real_shortcut.activated.connect(self._alternar_ver_real_libreta)
        # Ctrl+Shift+M mapa de escuelas · Ctrl+Shift+E tipos de escocés.
        from pos_uniformes.ui.helpers.abrir_consultas import instalar_atajos

        self._atajos_consultas = instalar_atajos(self)
        _esc_shortcut = QShortcut(QKeySequence("Escape"), self)
        _esc_shortcut.activated.connect(self._handle_escape_key)
        _kiosk_ctrl_s = QShortcut(QKeySequence("Ctrl+S"), self)
        _kiosk_ctrl_s.activated.connect(self._handle_quick_search)
        _admin_shortcut = QShortcut(QKeySequence("Ctrl+Shift+A"), self)
        _admin_shortcut.activated.connect(self._open_satellite_admin)
        _cola_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Q"), self)
        _cola_shortcut.activated.connect(self._open_dispatcher_panel)
        _pedidos_shortcut = QShortcut(QKeySequence("Ctrl+Shift+P"), self)
        _pedidos_shortcut.activated.connect(self._open_pedido_board)
        _camaras_shortcut = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        _camaras_shortcut.activated.connect(self._open_camera_wall)
        # Navegación de secciones con Ctrl+←/→. Se usa Ctrl (no flechas peladas)
        # porque el campo de escaneo y los buscadores tienen el foco casi siempre
        # y se quedarían con las flechas.
        _sec_next = QShortcut(QKeySequence("Ctrl+Right"), self)
        _sec_next.activated.connect(lambda: self._navegar_seccion(1))
        _sec_prev = QShortcut(QKeySequence("Ctrl+Left"), self)
        _sec_prev.activated.connect(lambda: self._navegar_seccion(-1))
        # Ctrl+K global via event filter (funciona en diálogos modales)
        from PyQt6.QtCore import QEvent, QObject as _QObj

        class _KioskKeyFilter(_QObj):
            def __init__(self, owner):
                super().__init__(owner)
                self._owner = owner

            def eventFilter(self, obj, event):
                tipo = event.type()
                # Actividad del usuario: reinicia la inactividad de la cartelera y
                # cierra el overlay si estaba puesto. Barato (solo press/teclas).
                if tipo in (
                    QEvent.Type.KeyPress,
                    QEvent.Type.MouseButtonPress,
                    QEvent.Type.TouchBegin,
                ):
                    # Un hook GLOBAL (corre en cada tecla/clic) jamás debe poder
                    # tumbar la app: cualquier fallo aquí se traga y se sigue.
                    try:
                        cartelera = getattr(self._owner, "_anuncio_cartelera", None)
                        if cartelera is not None:
                            cartelera.notar_actividad()
                    except Exception:  # noqa: BLE001
                        pass
                    # Y la del dueño: 5 min sin tocar cierran su sesión.
                    try:
                        cierre = getattr(self._owner, "_cierre_dueno", None)
                        if cierre is not None:
                            cierre.notar_actividad()
                    except Exception:  # noqa: BLE001
                        pass
                if tipo == QEvent.Type.KeyPress:
                    mods = event.modifiers()
                    key = event.key()
                    ctrl = mods & Qt.KeyboardModifier.ControlModifier or mods & Qt.KeyboardModifier.MetaModifier
                    if ctrl and key == Qt.Key.Key_K:
                        self._owner._open_quick_kiosk()
                        return True
                return False

        from pos_uniformes.ui.helpers.cierre_inactividad_dueno import CierreInactividadDueno

        self._cierre_dueno = CierreInactividadDueno(self)
        self._kiosk_filter = _KioskKeyFilter(self)
        QApplication.instance().installEventFilter(self._kiosk_filter)
        self.catalog_previous_page_button.clicked.connect(self._handle_catalog_browser_previous_page)
        self.catalog_next_page_button.clicked.connect(self._handle_catalog_browser_next_page)
        self.guided_add_button.clicked.connect(self._handle_add_guided_selection_to_quote)
        self.guided_print_label_button.clicked.connect(self._print_label_for_guided_selection)
        self.guided_favorites_button.clicked.connect(self._open_favorites_dialog)
        self.guided_reindex_button.clicked.connect(self._handle_reindex_meilisearch)
        self.guided_meilisearch_btn.clicked.connect(self._handle_start_meilisearch)
        self.guided_reset_button.clicked.connect(self._handle_guided_reset_steps)
        self.guided_basics_button.clicked.connect(self._handle_guided_go_to_basics)
        self.quote_remove_button.clicked.connect(self._handle_remove_quote_item)
        self.quote_qty_down_button.clicked.connect(self._handle_decrease_quote_item_quantity)
        self.quote_qty_up_button.clicked.connect(self._handle_increase_quote_item_quantity)
        self.quote_clear_button.clicked.connect(self._handle_clear_quote_cart)
        self.quote_draft_button.clicked.connect(self._handle_save_quote_draft)
        self.quote_emit_button.clicked.connect(self._handle_emit_quote)
        self.quote_print_cart_button.clicked.connect(self._handle_print_cart)
        self.quote_create_client_button.clicked.connect(self._handle_create_quote_client)
        self.quote_search_input.textChanged.connect(lambda: self._quote_filter_debounce_timer.start())
        self.quote_state_combo.currentIndexChanged.connect(self._handle_quote_filters_changed)
        self.quote_table.itemSelectionChanged.connect(self._handle_quote_selection)
        self.quote_cart_table.itemSelectionChanged.connect(self._apply_action_state)
        self.quote_resume_button.clicked.connect(self._handle_resume_quote)
        self.quote_emit_selected_button.clicked.connect(self._handle_emit_selected_quote)
        self.quote_open_share_button.clicked.connect(self._handle_open_share_page)
        self.quote_whatsapp_button.clicked.connect(self._handle_open_quote_whatsapp)
        self.quote_print_button.clicked.connect(self._handle_print_quote)
        self.quote_cancel_button.clicked.connect(self._handle_cancel_quote)
        self.share_back_search_button.clicked.connect(lambda: self._set_page("search"))
        self.share_refresh_button.clicked.connect(self._handle_refresh_selected_quote_detail)

    def _load_operator_context(self) -> None:
        try:
            with get_session() as session:
                nombres_por_codigo(session)
                refrescar_copia_pin_dueno(session)
                usuario = session.get(Usuario, self.user_id)
                if usuario is None:
                    raise ValueError("Usuario no encontrado.")
                if not usuario.activo:
                    raise PermissionError("El usuario no esta activo.")
                if usuario.rol not in {RolUsuario.ADMIN, RolUsuario.CAJERO}:
                    raise PermissionError("Este usuario no puede operar el satelite de presupuestos.")
                self.current_username = str(usuario.username)
                self.current_full_name = str(usuario.nombre_completo or usuario.username)
                self.current_role = usuario.rol
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Acceso no disponible", str(exc))
            raise
        self.operator_label.setText(
            f"{self.current_full_name}"
        )

    # ── Actualizaciones (buscar y aplicar vía el lanzador) ───────────────

    def _buscar_actualizacion_en_background(self) -> None:
        """Chequeo silencioso post-arranque; si hay versión nueva, la ofrece."""
        import threading

        def _worker() -> None:
            try:
                from pos_uniformes.services.satellite_startup_service import (
                    probe_database_host,
                )

                if not probe_database_host():
                    return
                from pos_uniformes.services.satellite_update_service import (
                    estado_actualizacion,
                )

                _local, remota, hay = estado_actualizacion()
                if hay and remota:
                    self._update_disponible.emit(remota)
            except Exception:  # noqa: BLE001
                logger.debug("Chequeo de actualización pospuesto", exc_info=True)

        threading.Thread(target=_worker, daemon=True, name="update-check").start()

    def buscar_actualizaciones_interactivo(self, parent=None) -> None:
        """Botón del admin: busca ahora y reporta el resultado con diálogos."""
        from pos_uniformes.services.satellite_startup_service import probe_database_host
        from pos_uniformes.services.satellite_update_service import estado_actualizacion

        parent = parent or self
        if not probe_database_host():
            QMessageBox.warning(
                parent, "Sin conexión",
                "No se alcanzó la PC principal. Revisa que esté encendida y en red.",
            )
            return
        local, remota, hay = estado_actualizacion()
        if remota is None:
            QMessageBox.warning(
                parent, "Carpeta de updates no disponible",
                "La PC principal responde pero no se pudo leer "
                "\\\\servidor\\pos_updates. Revisa el share o corre la build.",
            )
            return
        if not hay:
            QMessageBox.information(
                parent, "Al día", f"Ya tienes la versión más reciente ({local})."
            )
            return
        self._ofrecer_actualizacion(remota, parent=parent)

    def _ofrecer_actualizacion(self, remota: str, parent=None) -> None:
        from pos_uniformes.services.satelite_registry_service import version_legible
        from pos_uniformes.services.satellite_update_service import version_local

        # Actualizar cierra el programa: con una venta a medias no se ofrece
        # (2026-11-06). Si lo pidieron desde Administración, se dice por qué;
        # si fue el chequeo solo, se vuelve a ofrecer cuando el carrito esté vacío.
        if getattr(self, "quote_cart", None):
            if parent is not None:
                QMessageBox.information(
                    parent, "Hay una venta a medias",
                    "Hay una versión nueva, pero actualizar cierra el programa y hay prendas "
                    "en el carrito.\n\nTermina o vacía la venta y vuelve a buscar actualizaciones.",
                )
            else:
                self._posponer_actualizacion(remota)
            return

        parent = parent or self
        box = QMessageBox(parent)
        box.setWindowTitle("Actualización disponible")
        box.setText(
            "Hay una versión nueva del kiosko:\n\n"
            f"    Instalada:  {version_legible(version_local())}\n"
            f"    Disponible: {version_legible(remota)}\n\n"
            "Al actualizar, el programa se cierra unos segundos y se vuelve a "
            "abrir ya actualizado."
        )
        actualizar = box.addButton("Actualizar ahora", QMessageBox.ButtonRole.YesRole)
        box.addButton("Ahora no", QMessageBox.ButtonRole.NoRole)
        box.exec()
        if box.clickedButton() is actualizar:
            self._aplicar_actualizacion(parent)

    def _posponer_actualizacion(self, remota: str) -> None:
        """Vuelve a ofrecer la actualización en un minuto (cuando ya no haya venta)."""
        timer = getattr(self, "_update_reintento", None)
        if timer is None:
            # Hijo de la ventana: muere con ella (nada de singleShot suelto).
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(60_000)
            self._update_reintento = timer
        try:
            timer.timeout.disconnect()
        except TypeError:
            pass
        timer.timeout.connect(lambda: self._ofrecer_actualizacion(remota))
        timer.start()

    def _aplicar_actualizacion(self, parent=None) -> None:
        from pos_uniformes.services.satellite_update_service import lanzar_actualizador

        if not lanzar_actualizador():
            QMessageBox.warning(
                parent or self, "No se encontró el lanzador",
                "No se encontró lanzador_satelite.bat en este equipo.\n"
                "Cierra la app y ábrela con el acceso directo del lanzador "
                "para que se actualice.",
            )
            return
        # Cerrar el PROCESO completo, no solo la ventana: la cartelera u
        # otros widgets pueden mantener vivo el exe y entonces el lanzador
        # no puede copiar (archivos bloqueados) ni reabrir (candado de
        # instancia única) — se veía como "abre el cmd y no hace nada".
        self.close()
        QApplication.quit()

    def _set_page(self, page_key: str) -> None:
        # Al salir de la Libreta se cierra la sesión sola: la vista del dueño
        # (con dinero) no debe quedar abierta en el kiosko.
        if page_key != "libreta" and getattr(self, "_libreta_code", None):
            self._libreta_logout()
        page_index_map = {
            "kiosk": 0,
            "quicksale": 1,
            "catalog": 2,
            "guided": 3,
            "quote": 4,
            "share": 5,
            "tariff": 6,
            "search": 7,
            "calendario": 8,
            "libreta": 9,
            "conteos": 10,
        }
        button_map = {
            "kiosk": self.nav_kiosk_button,
            "quicksale": self.nav_quicksale_button,
            "catalog": self.nav_catalog_button,
            "guided": self.nav_guided_button,
            "quote": self.nav_quote_button,
            "share": self.nav_share_button,
            "tariff": self.nav_tariff_button,
            "search": self.nav_search_button,
            "calendario": self.nav_calendario_button,
            "libreta": self.nav_libreta_button,
            "conteos": self.nav_conteos_button,
        }
        page_title_map = {
            "kiosk": "Kiosko listo para escaneo rapido.",
            "quicksale": "Venta rapida — escanea productos y genera nota.",
            "catalog": "Catalogo simplificado para cotizar por escuela.",
            "guided": "Cotiza por pasos.",
            "quote": "Ajusta el presupuesto.",
            "share": "Compartir por WhatsApp o imprimir.",
            "tariff": "Tarifario de precios por escuela.",
            "search": "Busqueda y seguimiento de presupuestos.",
            "calendario": "Calendario de conteos por escuela.",
            "conteos": "Conteos — imprime la hoja, cuenta y captura.",
            "libreta": "Libreta de la tienda.",
        }
        self.current_page_key = page_key
        self.page_stack.setCurrentIndex(page_index_map[page_key])
        button_map[page_key].setChecked(True)
        self._set_status(page_title_map[page_key])
        if page_key == "calendario":
            self.conteos_panel.refresh()
        if page_key == "conteos":
            # Siempre se entra por el gafete, como la Libreta: salir de la
            # página cierra la sesión de quien estaba contando.
            self._conteos_logout()
        if page_key == "kiosk":
            QTimer.singleShot(0, self.kiosk_scan_input.setFocus)
        if page_key == "quicksale":
            self.quick_sale_widget.focus_input()
        if page_key == "libreta":
            # Igual que venta rápida: el cursor cae solo en el campo del
            # gafete al entrar (la página siempre abre en el gate, porque
            # salir de ella cierra la sesión).
            QTimer.singleShot(0, self.libreta_gate_input.setFocus)
        if page_key == "search" and self.offline_mode:
            self._refresh_offline_quotes()

    # Orden de las secciones tal como aparecen en el sidebar. Las ocultas
    # (Catálogo, Presupuesto, Buscar) se saltan solas al navegar.
    _SECCIONES_NAV = (
        "kiosk", "quicksale", "catalog", "guided", "quote", "search", "tariff",
        "libreta", "calendario", "conteos",
    )

    def _secciones_visibles(self) -> list[str]:
        """Secciones navegables, en orden del sidebar, sin las ocultas."""
        botones = {
            "kiosk": self.nav_kiosk_button,
            "quicksale": self.nav_quicksale_button,
            "catalog": self.nav_catalog_button,
            "guided": self.nav_guided_button,
            "quote": self.nav_quote_button,
            "search": self.nav_search_button,
            "tariff": self.nav_tariff_button,
            "libreta": self.nav_libreta_button,
            "calendario": self.nav_calendario_button,
            "conteos": self.nav_conteos_button,
        }
        return [k for k in self._SECCIONES_NAV if not botones[k].isHidden()]

    def _navegar_seccion(self, delta: int) -> None:
        """Ctrl+→ / Ctrl+← : sección siguiente / anterior. Se detiene en el extremo."""
        secciones = self._secciones_visibles()
        if not secciones:
            return
        actual = getattr(self, "current_page_key", None)
        try:
            i = secciones.index(actual)
        except ValueError:
            # Página que no está en el sidebar (p.ej. "share"): arranca del inicio.
            self._set_page(secciones[0])
            return
        destino = i + delta
        if 0 <= destino < len(secciones):
            self._set_page(secciones[destino])

    def refresh_all(self, *, catalog_from_cache: bool = False) -> None:
        if self.offline_mode:
            self._refresh_catalog_browser()
            self._refresh_guided_browser()
            self._refresh_quote_cart_table()
            self._refresh_recent_lookup_table()
            self._refresh_offline_quotes()
            self._refresh_tariff_schools()
            self._set_status("Vista refrescada (modo local).")
            return
        try:
            # Arranque: el catálogo se pinta desde el cache local (~35ms) en
            # vez de esperar la query de ~4,800 filas por red; el watchdog en
            # background trae el fresco sin congelar el splash.
            catalog_ready = catalog_from_cache and self._load_catalog_from_disk_cache()
            with get_session() as session:
                self._refresh_client_combo(session)
                if not catalog_ready:
                    self._refresh_catalog_snapshot(session)
                self._refresh_quotes(session)
                self._refresh_tariff_schools(session)
            self._refresh_catalog_browser()
            self._refresh_guided_browser()
            self._refresh_quote_cart_table()
            self._refresh_recent_lookup_table()
            if catalog_ready:
                self._start_background_db_refresh()
                self._set_status("Catalogo del cache local; actualizando en segundo plano...")
            else:
                self._set_status("Datos actualizados.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo actualizar", str(exc))

    def _load_catalog_from_disk_cache(self) -> bool:
        """Carga catalog_cache.json en memoria. True si el cache sirvió;
        False para caer a la query completa contra la base."""
        try:
            rows = load_catalog_cache()
        except Exception:  # noqa: BLE001
            return False
        if not rows:
            return False
        self.catalog_snapshot_rows = rows
        self._rebuild_sku_index()
        self._rebuild_catalog_level_combo()
        # El próximo _refresh_catalog_snapshot (refresh manual) sí debe
        # re-indexar Meilisearch en background: trae filas nuevas.
        self._catalog_snapshot_loaded_once = True
        self._update_meilisearch_status()
        QTimer.singleShot(10_000, self._update_meilisearch_status)
        return True

    def _rebuild_sku_index(self) -> None:
        """Reconstruye el indice por SKU para busquedas O(1) en el catalogo."""
        self._sku_index = {
            str(row.get("sku", "")).strip().upper(): row
            for row in self.catalog_snapshot_rows
            if row.get("sku")
        }

    def _find_row_by_sku(self, sku: str) -> dict[str, object] | None:
        """Busca una fila del catalogo por SKU en O(1)."""
        return self._sku_index.get(str(sku).strip().upper())

    def _refresh_catalog_snapshot(self, session) -> None:
        self.catalog_snapshot_rows = load_catalog_snapshot_rows(session)
        self._rebuild_sku_index()
        try:
            from pos_uniformes.services import foto_local_cache_service as foto_cache

            foto_cache.sincronizar(session, self.catalog_snapshot_rows)
        except Exception:  # noqa: BLE001
            logger.debug("No se pudieron sincronizar las fotos", exc_info=True)
        try:
            save_catalog_cache(self.catalog_snapshot_rows)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._school_links = list_all_active_links(session)
            save_school_links_cache(self._school_links)
        except Exception:  # noqa: BLE001
            pass
        self._rebuild_catalog_level_combo()
        # Antes aquí se indexaba Meilisearch SÍNCRONO en el hilo de UI (hasta
        # 40s con ~4,800 variantes). El arranque ya reindexa en background
        # (autostart_and_reindex en presupuestos_satelite_main); solo los
        # refresh posteriores re-indexan, y también en background.
        if self._catalog_snapshot_loaded_once:
            from pos_uniformes.services import meilisearch_service

            meilisearch_service.notify_catalog_changed()
        self._catalog_snapshot_loaded_once = True
        self._update_meilisearch_status()
        # El auto-arranque de Meilisearch corre en background al abrir la app;
        # re-checar el indicador cuando ya haya tenido tiempo de levantar.
        QTimer.singleShot(10_000, self._update_meilisearch_status)

    def _refresh_catalog_snapshot_from_cache(self) -> None:
        """Sincroniza el combo de niveles desde el cache local (sin DB)."""
        self._rebuild_catalog_level_combo()

    def _rebuild_catalog_level_combo(self) -> None:
        """Reconstruye el combo de niveles a partir de catalog_snapshot_rows."""
        selected_level = str(self.catalog_level_combo.currentData() or "")
        level_options = sorted(
            {
                str(row["nivel_educativo_nombre"]).strip()
                for row in self.catalog_snapshot_rows
                if str(row.get("nivel_educativo_nombre", "")).strip()
                and str(row["nivel_educativo_nombre"]).strip() != "Sin nivel"
            }
        )
        self.catalog_level_combo.blockSignals(True)
        self.catalog_level_combo.clear()
        self.catalog_level_combo.addItem("Todos los niveles", "")
        for level_name in level_options:
            self.catalog_level_combo.addItem(_level_icon(level_name), level_name, level_name)
        if selected_level:
            for index in range(self.catalog_level_combo.count()):
                if str(self.catalog_level_combo.itemData(index) or "") == selected_level:
                    self.catalog_level_combo.setCurrentIndex(index)
                    break
        self.catalog_level_combo.blockSignals(False)
        self._refresh_catalog_school_options(selected_level=selected_level)

    def _handle_catalog_level_changed(self) -> None:
        self._refresh_catalog_school_options(
            selected_level=str(self.catalog_level_combo.currentData() or ""),
        )
        self._handle_catalog_browser_filters_changed_reset_page()

    def _schedule_catalog_browser_refresh(self) -> None:
        self.catalog_browser_debounce_timer.start()

    def _schedule_catalog_browser_refresh_reset_page(self) -> None:
        self.catalog_browser_page_index = 0
        self._schedule_catalog_browser_refresh()

    def _run_catalog_browser_refresh(self) -> None:
        try:
            self._refresh_catalog_browser()
        except Exception:  # noqa: BLE001
            self._set_status("No se pudo aplicar la busqueda del catalogo.")

    def _handle_catalog_browser_filters_changed(self) -> None:
        if self.catalog_browser_debounce_timer.isActive():
            self.catalog_browser_debounce_timer.stop()
        self._run_catalog_browser_refresh()

    def _handle_catalog_browser_filters_changed_reset_page(self) -> None:
        self.catalog_browser_page_index = 0
        self._handle_catalog_browser_filters_changed()

    def _handle_catalog_browser_previous_page(self) -> None:
        if self.catalog_browser_page_index <= 0:
            return
        self.catalog_browser_page_index -= 1
        self._handle_catalog_browser_filters_changed()

    def _handle_catalog_browser_next_page(self) -> None:
        self.catalog_browser_page_index += 1
        self._handle_catalog_browser_filters_changed()

    def _refresh_catalog_school_options(self, *, selected_level: str) -> None:
        previous_school = str(self.catalog_school_combo.currentData() or "")
        school_options = build_quote_catalog_school_options(
            self.catalog_snapshot_rows,
            level_filter=selected_level,
        )
        self.catalog_school_combo.blockSignals(True)
        self.catalog_school_combo.clear()
        self.catalog_school_combo.addItem("Todas las escuelas", "")
        for school_name in school_options:
            self.catalog_school_combo.addItem(school_name, school_name)
        if previous_school and previous_school in school_options:
            for index in range(self.catalog_school_combo.count()):
                if str(self.catalog_school_combo.itemData(index) or "") == previous_school:
                    self.catalog_school_combo.setCurrentIndex(index)
                    break
        else:
            self.catalog_school_combo.setCurrentIndex(0)
        self.catalog_school_combo.blockSignals(False)

    def _refresh_catalog_browser(self) -> None:
        mode = str(self.catalog_include_general_combo.currentData() or "include_general")
        school_filter = str(self.catalog_school_combo.currentData() or "")
        include_general = mode == "include_general"
        effective_school_filter = school_filter
        if mode == "general_only":
            effective_school_filter = "General"
            include_general = False

        search_text = self.catalog_search_input.text().strip()
        source_rows = self.catalog_snapshot_rows
        used_meili = False

        # Meilisearch resuelve el texto (matchingStrategy=all: exige todas las
        # palabras con typos y sinónimos). El filtro local de texto solo corre
        # como fallback — si se re-aplicara, mataría la tolerancia a typos.
        if search_text:
            try:
                from pos_uniformes.services import meilisearch_service
                if meilisearch_service.is_available():
                    hits = meilisearch_service.search(search_text, limit=100)
                    if hits:
                        hit_skus = {str(h.get("sku", "")) for h in hits}
                        source_rows = [r for r in self.catalog_snapshot_rows if str(r.get("sku", "")) in hit_skus]
                        used_meili = True
            except Exception:
                pass  # fallback al filtro local

        rows, summary = build_quote_catalog_browser(
            snapshot_rows=source_rows,
            level_filter=str(self.catalog_level_combo.currentData() or ""),
            school_filter=effective_school_filter,
            include_general=include_general,
            search_text="" if used_meili else search_text,
        )
        pagination_view = build_catalog_pagination_view(
            list(rows),
            current_page_index=self.catalog_browser_page_index,
            page_size=SATELLITE_CATALOG_PAGE_SIZE,
        )
        self.catalog_browser_page_index = pagination_view.current_page_index
        self.catalog_browser_visible_skus = tuple(str(row.sku) for row in pagination_view.page_rows)
        _reload_satellite_table_widget(
            self.catalog_table,
            row_count=len(pagination_view.page_rows),
            populate_rows=lambda: self._populate_catalog_browser_rows(tuple(pagination_view.page_rows)),
        )
        self.catalog_status_label.setText(summary.status_label)
        self._refresh_catalog_active_filter_chips()
        self.catalog_pagination_label.setText(
            (
                f"Mostrando {pagination_view.start_row_number}-{pagination_view.end_row_number} de "
                f"{pagination_view.total_rows} | Pagina {pagination_view.current_page_index + 1} de {pagination_view.total_pages}"
            )
            if pagination_view.total_rows
            else "Mostrando 0 de 0 | Pagina 1 de 1"
        )
        self.catalog_previous_page_button.setEnabled(pagination_view.previous_enabled)
        self.catalog_next_page_button.setEnabled(pagination_view.next_enabled)

        if self.catalog_table.rowCount() > 0 and self.catalog_table.currentRow() < 0:
            self.catalog_table.selectRow(0)
        elif self.catalog_table.rowCount() == 0:
            self._apply_catalog_detail(None)
        self._apply_action_state()

    def _catalog_active_filter_tokens(self):
        route_value = self.catalog_include_general_combo.currentData()
        return build_active_filter_tokens(
            search_text=self.catalog_search_input.text(),
            multi_filters=(),
            combo_filters=(
                ("nivel", self.catalog_level_combo.currentData(), self.catalog_level_combo.currentText()),
                ("escuela", self.catalog_school_combo.currentData(), self.catalog_school_combo.currentText()),
                (
                    "ruta",
                    "" if route_value == "include_general" else route_value,
                    self.catalog_include_general_combo.currentText(),
                ),
            ),
        )

    def _refresh_catalog_active_filter_chips(self) -> None:
        rebuild_active_filter_chips(
            container=self.catalog_active_filters_wrap,
            layout=self.catalog_active_filters_flow_layout,
            tokens=self._catalog_active_filter_tokens(),
            on_remove=self._handle_remove_catalog_filter_token,
        )

    def _handle_remove_catalog_filter_token(self, token) -> None:
        if token.key == "texto":
            self.catalog_search_input.blockSignals(True)
            self.catalog_search_input.clear()
            self.catalog_search_input.blockSignals(False)
            self._handle_catalog_browser_filters_changed_reset_page()
            return
        combo_filters = {
            "nivel": self.catalog_level_combo,
            "escuela": self.catalog_school_combo,
            "ruta": self.catalog_include_general_combo,
        }
        combo = combo_filters.get(token.key)
        if combo is None:
            return
        combo.setCurrentIndex(0)

    def _populate_catalog_browser_rows(self, rows: tuple[QuoteCatalogBrowserRow, ...]) -> None:
        for row_index, row_view in enumerate(rows):
            for column_index, value in enumerate(row_view.values):
                self.catalog_table.setItem(row_index, column_index, _table_item(value))
            item = self.catalog_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, row_view.sku)

    def _handle_catalog_selection(self) -> None:
        sku = self._selected_catalog_sku()
        if not sku:
            self._apply_catalog_detail(None)
            self._apply_action_state()
            return
        selected_row = self._find_row_by_sku(sku)
        self._apply_catalog_detail(selected_row)
        self._apply_action_state()

    def _apply_catalog_detail(self, row: dict[str, object] | None) -> None:
        if row is None:
            self.catalog_visual_icon_label.setPixmap(_scaled_asset_pixmap("qr_icons/default.png", 72))
            self.catalog_detail_title_label.setText("Sin seleccion.")
            self.catalog_detail_meta_label.setText("Elige una variante del catalogo para verla mejor.")
            self.catalog_detail_notes_label.setText("")
            return
        self.catalog_visual_icon_label.setPixmap(_catalog_row_icon(row))
        product_name = str(row.get("producto_nombre_base") or row.get("producto_nombre") or "Producto")
        school_name = str(row.get("escuela_nombre") or "General")
        level_name = str(row.get("nivel_educativo_nombre") or "Sin nivel")
        garment_name = str(row.get("tipo_prenda_nombre") or "-")
        piece_name = str(row.get("tipo_pieza_nombre") or "-")
        size_label = str(row.get("talla") or "-")
        color_label = str(row.get("color") or "-")
        price_value = Decimal(str(row.get("precio_venta") or "0")).quantize(Decimal("0.01"))
        self.catalog_detail_title_label.setText(
            f"{row.get('sku', '')} | {product_name}"
        )
        self.catalog_detail_meta_label.setText(
            f"Nivel {level_name} | Escuela {school_name} | {garment_name} | {piece_name} | "
            f"Talla {size_label} | Color {color_label} | Precio ${price_value}"
        )
        self.catalog_detail_notes_label.setText(str(row.get("producto_descripcion") or "Sin descripcion adicional."))

    def _handle_add_catalog_selection_to_quote(self) -> None:
        sku = self._selected_catalog_sku()
        if not sku:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona una variante del catalogo para agregarla.")
            return
        self._add_quote_item_by_sku(sku, 1)

    def _handle_guided_mode_change(self, mode_key: str) -> None:
        self._reset_guided_route(mode_key=mode_key)

    def _reset_guided_route(self, *, mode_key: str) -> None:
        self._gfs.reset(mode_key)
        self.guided_qty_spin.setValue(1)
        self._refresh_guided_browser()

    def _handle_guided_reset_steps(self) -> None:
        self._reset_guided_route(mode_key="school")

    def _handle_guided_go_to_basics(self) -> None:
        self._reset_guided_route(mode_key="basics")

    def _handle_guided_level_selected(self, level_name: str) -> None:
        self._gfs.level = level_name
        self._gfs.school = ""
        self._gfs.profile = "TODOS"
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_school_selected(self, school_name: str) -> None:
        self._gfs.school = school_name
        self._gfs.profile = "TODOS"
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_gender_selected(self, gender_key: str) -> None:
        self._gfs.gender = gender_key
        self._gfs.profile = "TODOS"
        self._gfs.piece = ""
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_profile_selected(self, profile_key: str) -> None:
        self._gfs.profile = profile_key
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_bucket_selected(self, bucket_key: str) -> None:
        self._gfs.bucket = bucket_key
        self._gfs.piece = ""
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_piece_selected(self, piece_key: str) -> None:
        self._gfs.piece = piece_key
        self._gfs.product_key = ""
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_product_selected(self, product_key: str) -> None:
        self._gfs.product_key = product_key
        self._gfs.sku = ""
        self._refresh_guided_browser()

    def _handle_guided_variant_selected(self, sku: str) -> None:
        self._gfs.sku = sku
        row = self._find_row_by_sku(sku)
        self._apply_guided_detail(row)
        self._refresh_guided_product_checks()
        self._refresh_guided_variant_checks()
        self._apply_action_state()

    # ── Búsqueda rápida Meilisearch ─────────────────────────────────────

    def _update_meilisearch_status(self) -> None:
        try:
            from pos_uniformes.services import meilisearch_service
            running = meilisearch_service.is_available()
        except Exception:  # noqa: BLE001
            running = False
        try:
            if running:
                self.guided_meili_indicator.setText("●")
                self.guided_meili_indicator.setStyleSheet("color:#2e7d32; font-weight:bold; font-size:15px;")
                self.guided_meili_indicator.setToolTip("Búsqueda inteligente activa (typos y sinónimos)")
            else:
                self.guided_meili_indicator.setText("○")
                self.guided_meili_indicator.setStyleSheet("color:#9a8c7c; font-size:15px;")
                self.guided_meili_indicator.setToolTip(
                    "Búsqueda inteligente no disponible — se usa búsqueda local.\nAdministrar: Ctrl+Shift+A"
                )
        except RuntimeError:
            # El re-chequeo diferido (QTimer 10s) puede disparar con la
            # ventana ya destruida.
            pass

    def _handle_start_meilisearch(self) -> None:
        dlg = _MeilisearchProgressDialog("Iniciando Meilisearch", self)
        self._ms_worker = _MeilisearchWorker(mode="start")
        self._ms_worker.progress.connect(dlg.update_status)
        self._ms_worker.finished.connect(
            lambda ok, msg: (dlg.finish(ok, msg), self._update_meilisearch_status())
        )
        self._ms_worker.start()
        dlg.exec()

    def _handle_reindex_meilisearch(self) -> None:
        dlg = _MeilisearchProgressDialog("Sincronizando Meilisearch", self)
        self._ms_worker = _MeilisearchWorker(mode="sync")
        self._ms_worker.progress.connect(dlg.update_status)
        self._ms_worker.finished.connect(
            lambda ok, msg: (dlg.finish(ok, msg), self._update_meilisearch_status())
        )
        self._ms_worker.start()
        dlg.exec()

    def _on_guided_search_text_changed(self, text: str) -> None:
        if self._guided_search_input_submitted:
            self._guided_search_input_submitted = False
            return
        if self._search_results_widget is None:
            return
        if text.strip():
            self._suggest_timer.start()
            self._guided_search_timer.start()
        else:
            self._suggest_timer.stop()
            self._guided_search_timer.stop()
            self._exit_search_mode()

    def _update_search_suggestions(self) -> None:
        query = self.guided_search_input.text().strip()
        if not query:
            return
        try:
            from pos_uniformes.services import meilisearch_service
            hits = meilisearch_service.search(query, limit=20)
            seen: set[str] = set()
            suggestions: list[str] = []
            for hit in hits:
                name = hit.get("nombre_base", "")
                if name and name not in seen:
                    seen.add(name)
                    suggestions.append(name)
            self._search_completer_model.setStringList(suggestions)
            if suggestions:
                self._search_completer.complete()
        except Exception:  # noqa: BLE001
            pass

    def _on_search_suggestion_selected(self, text: str) -> None:
        self._guided_search_input_submitted = True
        self.guided_search_input.setText(text)
        self._suggest_timer.stop()
        self._guided_search_timer.stop()
        self._run_guided_search()

    def _run_guided_search(self) -> None:
        query = self.guided_search_input.text().strip()
        if not query:
            return
        self._demanda_anotada = set()

        try:
            from pos_uniformes.services import meilisearch_service
            families = meilisearch_service.search_as_families(query, limit=60)
        except Exception:
            families = []

        # Limpiar resultados anteriores
        self._selected_search_btn = None
        while self._search_results_layout.count():
            item = self._search_results_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not families:
            no_results = QLabel("Sin resultados.")
            no_results.setAlignment(Qt.AlignmentFlag.AlignCenter)
            no_results.setStyleSheet("color: #888; padding: 24px;")
            self._search_results_layout.addWidget(no_results)
            # Alguien pidió algo que el catálogo no tiene. Es demanda no
            # atendida y hasta hoy moría en esta etiqueta.
            self._anotar_demanda("busqueda_vacia", texto=query)
        else:
            for fam in families:
                card = self._build_search_family_card(fam)
                self._search_results_layout.addWidget(card)

        self._enter_search_mode()
        # Scroll al inicio de resultados
        if self.guided_page_scroll is not None:
            self.guided_page_scroll.verticalScrollBar().setValue(0)

    def _build_search_family_card(self, family: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("guidedStepsCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(8)

        nombre = family.get("nombre_base", "")
        tipo_pieza = family.get("tipo_pieza", "")
        precio_desde = family.get("precio_desde", 0)

        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)
        header = QLabel(nombre)
        header.setObjectName("guidedGroupBoxTitle")
        header.setWordWrap(True)
        header_layout.addWidget(header, 1)
        precio_label = QLabel(f"desde ${precio_desde:,.2f}")
        precio_label.setObjectName("guidedStepHint")
        precio_label.setStyleSheet("font-weight: 600; font-size: 13px;")
        header_layout.addWidget(precio_label, 0, Qt.AlignmentFlag.AlignRight)
        card_layout.addLayout(header_layout)

        meta = QLabel(tipo_pieza)
        meta.setObjectName("guidedStepHint")
        card_layout.addWidget(meta)

        variantes = family.get("variantes", [])
        # Tallas de menor a mayor dentro de cada grupo de precio (Meilisearch
        # las devuelve por relevancia, no por talla).
        from pos_uniformes.ui.helpers.quote_guided_catalog_helper import build_search_price_groups

        for precio, grupo in build_search_price_groups(variantes):
            price_header = QLabel(f"${precio:,.2f}")
            price_header.setStyleSheet(
                "font-size: 12px; font-weight: 600; color: #6B4226;"
                " padding: 4px 0 2px 0;"
            )
            card_layout.addWidget(price_header)

            flow = FlowLayout(margin=0, h_spacing=6, v_spacing=6)
            from pos_uniformes.ui.helpers.quote_guided_catalog_helper import (
                esta_agotada,
                estilo_talla,
                etiqueta_talla,
            )

            for v in grupo:
                sku = v.get("sku", "")
                agotada = esta_agotada(v)
                btn = _DoubleClickButton(etiqueta_talla(v, precio))
                btn.setFixedHeight(32)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolTip(
                    f"SKU: {sku}" + ("\nSin existencia. Tócala y queda anotada." if agotada else "")
                )
                btn.setProperty("searchVariantSku", sku)
                btn.setProperty("estiloBase", estilo_talla(v))
                btn.setStyleSheet(estilo_talla(v))
                btn.clicked.connect(
                    lambda checked, s=sku, b=btn, var=v, pr=precio: self._on_search_variant_select(
                        s, b, variante=var, precio=pr, producto=nombre
                    )
                )

                def _on_dbl(sku=sku, var=v, pr=precio, b=btn):
                    self._on_search_variant_select(
                        sku, b, variante=var, precio=pr, producto=nombre
                    )
                    self._add_quote_item_by_sku(sku, 1)
                btn.double_clicked.connect(_on_dbl)
                flow.addWidget(btn)
            flow_container = QWidget()
            flow_container.setLayout(flow)
            card_layout.addWidget(flow_container)
        card.setLayout(card_layout)
        return card

    def _anotar_demanda(self, tipo: str, **campos) -> None:
        """Deja una señal de demanda no atendida. Nunca estorba al mostrador.

        Va a una cola local (funciona sin red) y de ahí sube a la base. Ver
        `services/demanda_service.py`.
        """
        try:
            from pos_uniformes.services import demanda_service
            from pos_uniformes.services.satellite_identity_service import get_satellite_id

            empleada = ""
            if getattr(self, "quick_sale_widget", None) is not None:
                empleada = str(getattr(self.quick_sale_widget, "_employee_code", "") or "")
            demanda_service.anotar(
                tipo,
                employee_code=empleada or str(self._libreta_code or ""),
                origen=get_satellite_id(),
                **campos,
            )
        except Exception:  # noqa: BLE001 — una señal perdida no vale una venta
            pass

    def _enter_search_mode(self) -> None:
        self._guided_steps_widget.setVisible(False)
        self._search_results_widget.setVisible(True)

    def _handle_escape_key(self) -> None:
        """ESC: si hay busqueda activa la cierra, si no resetea el flujo guiado o limpia tarifario."""
        if self._search_results_widget is not None and self._search_results_widget.isVisible():
            self._exit_search_mode()
            return
        if self.current_page_key == "quicksale" and self.quick_sale_widget.is_session_active():
            self.quick_sale_widget.logout()
            return
        if self.current_page_key == "libreta" and getattr(self, "_libreta_code", None):
            # Privacidad rápida: Esc cierra la sesión de la Libreta (igual
            # que el cambio de página) y regresa al gate del gafete.
            self._libreta_logout()
            return
        if self.current_page_key == "tariff":
            self.tariff_school_combo.setCurrentIndex(-1)
            self.tariff_preview.clear()
            self._current_tariff = None
            self.tariff_print_button.setEnabled(False)
            return
        # Resetear flujo guiado completo
        if self._gfs.mode in ("basics", "ropa"):
            self._reset_guided_route(mode_key=self._gfs.mode)
        else:
            self._reset_guided_route(mode_key="school")

    def _exit_search_mode(self) -> None:
        self._search_results_widget.setVisible(False)
        self._guided_steps_widget.setVisible(True)
        self._selected_search_btn = None
        self.guided_search_input.clear()
        self._guided_search_input_submitted = False

    def _on_search_variant_select(
        self,
        sku: str,
        btn: _DoubleClickButton | None = None,
        *,
        variante: dict | None = None,
        precio: float = 0.0,
        producto: str = "",
    ) -> None:
        """Un click: resalta la talla y muestra el detalle.

        Si la talla está agotada, el toque queda anotado como demanda no
        atendida. La empleada no llena nada: la señal sale del gesto que ya
        hacía, y el botón le contesta "anotado" para que tenga qué decirle
        al cliente.
        """
        from pos_uniformes.ui.helpers.quote_guided_catalog_helper import (
            estilo_talla,
            estilo_talla_seleccionada,
            esta_agotada,
            etiqueta_talla,
        )

        # Devolver el botón anterior a su propio estilo (una talla agotada no
        # debe regresar pintada como disponible).
        anterior = self._selected_search_btn
        if anterior is not None:
            anterior.setStyleSheet(str(anterior.property("estiloBase") or ""))

        if btn is not None:
            btn.setStyleSheet(
                estilo_talla_seleccionada(variante) if variante else
                estilo_talla_seleccionada({"stock_actual": 1})
            )
            self._selected_search_btn = btn

        anotados = getattr(self, "_demanda_anotada", None)
        if anotados is None:
            anotados = self._demanda_anotada = set()
        if variante is not None and esta_agotada(variante) and sku not in anotados:
            anotados.add(sku)
            self._anotar_demanda(
                "talla_agotada",
                sku=sku,
                producto=producto,
                talla=str(variante.get("talla") or ""),
            )
            if btn is not None:
                btn.setText(etiqueta_talla(variante, precio, anotada=True))
                btn.setProperty("estiloBase", estilo_talla(variante, anotada=True))

        self._gfs.sku = sku
        row = self._find_row_by_sku(sku)
        self._apply_guided_detail(row)
        self._apply_action_state()

    def _refresh_guided_browser(self) -> None:
        view = build_guided_catalog_view(
            snapshot_rows=self.catalog_snapshot_rows,
            mode_key=self._gfs.mode,
            level_filter=self._gfs.level,
            school_filter=self._gfs.school,
            gender_filter=self._gfs.gender,
            profile_filter=self._gfs.profile,
            bucket_filter=self._gfs.bucket,
            piece_filter=self._gfs.piece,
            selected_product_key=self._gfs.product_key,
            selected_sku=self._gfs.sku,
            school_links=self._school_links or None,
        )
        if self._correct_guided_state(view):
            return
        self._apply_guided_view(view)

    def _correct_guided_state(self, view) -> bool:
        """Corrige selecciones obsoletas contra las opciones disponibles en un solo pase.

        Retorna True si corrigió algo y se debe re-invocar _refresh_guided_browser.
        No recursea — resetea todo el estado inválido de una vez.
        """
        corrected = False

        available_levels = {opt.key for opt in view.level_options}
        if self._gfs.mode == "school" and self._gfs.level and self._gfs.level not in available_levels:
            self._gfs.level = ""
            self._gfs.school = ""
            self._gfs.sku = ""
            corrected = True

        available_schools = {opt.key for opt in view.school_options}
        if self._gfs.mode == "school" and self._gfs.school and self._gfs.school not in available_schools:
            self._gfs.school = ""
            self._gfs.profile = "TODOS"
            self._gfs.sku = ""
            corrected = True

        available_profiles = {opt.key for opt in view.profile_options}
        if (
            self._gfs.mode == "school"
            and self._gfs.gender == "OFICIAL"
            and self._gfs.profile not in {"", "TODOS"}
            and self._gfs.profile not in available_profiles
        ):
            self._gfs.profile = "TODOS"
            self._gfs.product_key = ""
            self._gfs.sku = ""
            corrected = True

        available_buckets = {opt.key for opt in view.bucket_options}
        if self._gfs.mode in ("basics", "ropa") and self._gfs.bucket and self._gfs.bucket not in available_buckets:
            self._gfs.bucket = "BASICO" if "BASICO" in available_buckets else "TODOS"
            self._gfs.piece = ""
            self._gfs.product_key = ""
            self._gfs.sku = ""
            corrected = True

        available_pieces = {opt.key for opt in view.piece_options}
        if self._gfs.mode in ("basics", "ropa") and self._gfs.piece and self._gfs.piece not in available_pieces:
            self._gfs.piece = ""
            self._gfs.product_key = ""
            self._gfs.sku = ""
            corrected = True

        if corrected:
            self._refresh_guided_browser()
        return corrected

    def _apply_guided_view(self, view) -> None:
        """Aplica el view calculado a todos los widgets de la página guiada."""
        self._gfs.product_key = view.selected_product_key
        self._gfs.sku = view.selected_sku
        self.guided_status_label.setText(view.status_label)
        self.guided_path_label.setText(view.path_label)
        self.guided_empty_label.setText(view.empty_label or "Toca un producto para ver detalle.")

        self._rebuild_guided_mode_buttons()
        self._rebuild_guided_level_buttons(view.level_options)
        self._rebuild_guided_school_buttons(view.school_options)
        self._rebuild_guided_gender_buttons(view.gender_options)
        self._rebuild_guided_profile_buttons(view.profile_options)
        self._rebuild_guided_bucket_buttons(view.bucket_options)
        self._rebuild_guided_piece_buttons(view.piece_options)
        self._rebuild_guided_product_buttons(view.product_cards)
        self._rebuild_guided_variant_buttons(view.variant_options)

        self._apply_guided_section_visibility(view)
        self._apply_guided_product_section_labels(view)
        if self._gfs.mode == "ropa":
            self.guided_ropa_widget.aplicar(
                view, genero=self._gfs.gender, seccion=self._gfs.bucket, prenda=self._gfs.piece
            )

        if self._gfs.sku:
            row = self._find_row_by_sku(self._gfs.sku)
            self._apply_guided_detail(row)
        else:
            self._apply_guided_detail(None)
        self._refresh_guided_product_checks()
        self._refresh_guided_variant_checks()
        self._apply_action_state()

    def _apply_guided_section_visibility(self, view) -> None:
        """Muestra u oculta cada sección de pasos según el estado actual."""
        mode = self._gfs.mode
        show_level = mode == "school"
        show_school = mode == "school" and bool(self._gfs.level)
        es_ropa = mode == "ropa"
        # En Ropa las fichas y la cuadrícula hacen el trabajo de estos pasos.
        show_gender = (mode == "basics" or bool(self._gfs.school)) and not es_ropa
        show_profile = mode == "school" and self._gfs.gender == "OFICIAL" and bool(view.profile_options)
        show_bucket = mode == "basics" and bool(view.bucket_options)
        show_piece = mode == "basics" and bool(view.piece_options)
        show_products = (mode == "basics" and bool(self._gfs.piece)) or (mode == "school" and bool(self._gfs.school))
        self.guided_ropa_widget.setVisible(es_ropa)

        self.guided_level_section.setVisible(show_level)
        self.guided_school_section.setVisible(show_school)
        self.guided_gender_section.setVisible(show_gender)
        self.guided_profile_section.setVisible(show_profile)
        self.guided_bucket_section.setVisible(show_bucket)
        self.guided_piece_section.setVisible(show_piece)
        self.guided_products_section.setVisible(show_products)

        if mode == "school":
            self.guided_gender_title_label.setText("4. Elige linea")
            self.guided_gender_hint_label.setText("Primero separa deportivo de oficial.")
        elif mode == "ropa":
            self.guided_gender_title_label.setText("2. Para quien")
            self.guided_gender_hint_label.setText("Mujer, hombre, unisex o ninos. Todos si no importa.")
        else:
            self.guided_gender_title_label.setText("4. Elige tipo de uniforme")
            self.guided_gender_hint_label.setText("Elige la linea mas cercana a lo que buscan.")
        if mode == "ropa":
            self.guided_bucket_title_label.setText("3. Elige seccion")
            self.guided_bucket_hint_label.setText("Casual, temporada, interior... o todas.")
            self.guided_piece_title_label.setText("4. Elige la prenda")
            self.guided_piece_hint_label.setText("Lo que entro con codigo sale con su codigo hasta que se nombre.")
        else:
            self.guided_bucket_title_label.setText("5. Elige grupo")
            self.guided_bucket_hint_label.setText("Separa basicos y extras para reducir la lista.")
            self.guided_piece_title_label.setText("6. Elige tipo de pieza")
            self.guided_piece_hint_label.setText("Primero elige la familia de prenda que buscan.")

    def _apply_guided_product_section_labels(self, view) -> None:
        """Actualiza el título y hint de la sección de modelos según el paso activo."""
        mode = self._gfs.mode
        show_profile = mode == "school" and self._gfs.gender == "OFICIAL" and bool(view.profile_options)
        show_bucket = mode in ("basics", "ropa") and bool(view.bucket_options)
        show_piece = mode in ("basics", "ropa") and bool(view.piece_options)
        if mode == "ropa":
            self.guided_products_title_label.setText("5. Modelos")
            self.guided_products_hint_label.setText("Toca un modelo; luego la talla y el color.")
        elif show_piece:
            self.guided_products_title_label.setText("7. Modelos sugeridos")
            self.guided_products_hint_label.setText("Primero elige el tipo de pieza; luego toca un modelo.")
        elif show_bucket:
            self.guided_products_title_label.setText("6. Modelos sugeridos")
            self.guided_products_hint_label.setText("Elige Basicos, Extras o Todos; luego toca un modelo.")
        elif show_profile:
            self.guided_products_title_label.setText("6. Modelos sugeridos")
            self.guided_products_hint_label.setText("Primero elige el perfil oficial; luego toca un modelo.")
        else:
            self.guided_products_title_label.setText("5. Modelos sugeridos")
            self.guided_products_hint_label.setText("Primero toca un modelo; luego elige la variante que quieren.")

    def _rebuild_guided_mode_buttons(self) -> None:
        definitions = (
            ("school", "Uniformes por escuela\nNivel > Escuela > Genero"),
            ("basics", "Basicos y extras\nSolo piezas generales"),
            ("ropa", "Ropa\nCasual, temporada, interior"),
        )
        if not self.guided_mode_buttons:
            for key, label in definitions:
                button = self._build_guided_choice_button(label)
                button.clicked.connect(lambda checked=False, selected=key: self._handle_guided_mode_change(selected))
                self.guided_mode_row.addWidget(button)
                self.guided_mode_buttons[key] = button
        for key, button in self.guided_mode_buttons.items():
            button.setChecked(self._gfs.mode == key)

    def _rebuild_guided_level_buttons(self, options) -> None:
        self.guided_level_buttons = self._rebuild_guided_option_grid(
            layout=self.guided_level_grid,
            options=options,
            selected_key=self._gfs.level,
            click_handler=self._handle_guided_level_selected,
            icon_builder=lambda option: _level_icon(option.label),
        )

    def _rebuild_guided_school_buttons(self, options) -> None:
        options = list(options)
        keys = [getattr(o, "key", None) for o in options]
        # Al cambiar la lista de escuelas (p.ej. otro nivel), volver a la página 1.
        if keys != self._guided_school_option_keys:
            self._guided_school_page = 0
            self._guided_school_option_keys = keys
        self._guided_school_all_options = options
        self._render_guided_school_page()

    def _render_guided_school_page(self) -> None:
        """Dibuja solo la página actual de escuelas y actualiza el paginador."""
        page_options, page, total_pages = _paginate(
            self._guided_school_all_options, self._guided_school_page, _GUIDED_SCHOOLS_PER_PAGE
        )
        self._guided_school_page = page
        self.guided_school_buttons = self._rebuild_guided_option_grid(
            layout=self.guided_school_grid,
            options=page_options,
            selected_key=self._gfs.school,
            click_handler=self._handle_guided_school_selected,
        )
        self.guided_school_page_label.setText(f"Página {page + 1} / {total_pages}")
        self.guided_school_prev_button.setEnabled(page > 0)
        self.guided_school_next_button.setEnabled(page < total_pages - 1)
        # El paginador solo aparece si hay más de una página.
        self.guided_school_pager.setVisible(total_pages > 1)

    def _handle_guided_school_page(self, delta: int) -> None:
        self._guided_school_page += delta
        self._render_guided_school_page()

    def _rebuild_guided_hrow(self, layout: QHBoxLayout, options, selected_key: str, click_handler) -> dict:
        _clear_layout(layout)
        buttons: dict[str, QPushButton] = {}
        for option in options:
            button = self._build_guided_choice_button(option.label)
            button.setEnabled(option.enabled)
            button.setChecked(selected_key == option.key)
            button.clicked.connect(lambda checked=False, selected=option.key: click_handler(selected))
            layout.addWidget(button)
            buttons[option.key] = button
        layout.addStretch()
        return buttons

    def _rebuild_guided_gender_buttons(self, options) -> None:
        self.guided_gender_buttons = self._rebuild_guided_hrow(
            self.guided_gender_row, options, self._gfs.gender, self._handle_guided_gender_selected)

    def _rebuild_guided_profile_buttons(self, options) -> None:
        self.guided_profile_buttons = self._rebuild_guided_hrow(
            self.guided_profile_row, options, self._gfs.profile, self._handle_guided_profile_selected)

    def _rebuild_guided_bucket_buttons(self, options) -> None:
        self.guided_bucket_buttons = self._rebuild_guided_hrow(
            self.guided_bucket_row, options, self._gfs.bucket, self._handle_guided_bucket_selected)

    def _rebuild_guided_piece_buttons(self, options) -> None:
        _clear_layout(self.guided_piece_groups_layout)
        self.guided_piece_buttons = {}
        buttons_per_row = 3
        grouped_options: dict[str, list[object]] = {}
        for option in options:
            group_label = getattr(option, "group_label", "") or "Piezas"
            grouped_options.setdefault(group_label, []).append(option)

        for group_label, group_options in grouped_options.items():
            label = QLabel(group_label)
            label.setObjectName("guidedGroupLabel")
            self.guided_piece_groups_layout.addWidget(label)

            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(0)

            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(6)

            for index, option in enumerate(group_options):
                button = self._build_guided_choice_button(option.label)
                button.setProperty("compactChoice", True)
                button.setEnabled(option.enabled)
                button.setChecked(self._gfs.piece == option.key)
                button.setMinimumHeight(42)
                button.setMinimumWidth(170)
                button.setMaximumWidth(170)
                button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                button.style().unpolish(button)
                button.style().polish(button)
                button.clicked.connect(lambda checked=False, selected=option.key: self._handle_guided_piece_selected(selected))
                grid.addWidget(
                    button,
                    index // buttons_per_row,
                    index % buttons_per_row,
                    alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                )
                self.guided_piece_buttons[option.key] = button

            row_layout.addLayout(grid)
            row_layout.addStretch()
            self.guided_piece_groups_layout.addLayout(row_layout)

    def _rebuild_guided_product_buttons(self, product_cards) -> None:
        sorted_cards = sorted(product_cards, key=lambda c: (c.key not in self._favorites, 0))
        key_set = frozenset(getattr(c, "key", None) for c in sorted_cards)
        # Al cambiar el conjunto de modelos (otro filtro), volver a la página 1.
        # Marcar favorito reordena pero no cambia el conjunto -> conserva la página.
        if key_set != self._guided_product_key_set:
            self._guided_product_page = 0
            self._guided_product_key_set = key_set
        self._guided_product_all_cards = sorted_cards
        self._render_guided_product_page()

    def _render_guided_product_page(self) -> None:
        """Dibuja solo la página actual de modelos y actualiza el paginador."""
        page_cards, page, total_pages = _paginate(
            self._guided_product_all_cards, self._guided_product_page, _GUIDED_MODELS_PER_PAGE
        )
        self._guided_product_page = page
        _clear_layout(self.guided_product_flow_layout)
        self.guided_product_buttons = {}
        for card in page_cards:
            product_btn = self._build_guided_product_button(card)
            product_btn.setChecked(self._gfs.product_key == card.key)
            product_btn.clicked.connect(lambda checked=False, selected=card.key: self._handle_guided_product_selected(selected))
            # Corazón como overlay dentro del botón
            is_fav = card.key in self._favorites
            heart_btn = QPushButton("♥" if is_fav else "♡", product_btn)
            heart_btn.setObjectName("favoriteOverlayButton")
            heart_btn.setFixedSize(26, 26)
            heart_btn.setCheckable(True)
            heart_btn.setChecked(is_fav)
            heart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            heart_btn.setToolTip("Quitar de favoritos" if is_fav else "Agregar a favoritos")
            heart_btn.setStyleSheet(
                "QPushButton { background: transparent; border: none; font-size: 16px;"
                " color: #c4b9a8; padding: 0; }"
                "QPushButton:checked { color: #c45425; }"
                "QPushButton:hover { color: #a84f2d; }"
            )
            heart_btn.clicked.connect(lambda checked=False, key=card.key: self._handle_toggle_favorite(key))
            # Posicionar en esquina superior derecha
            heart_btn.move(product_btn.width() - 30, 4)

            def _make_resize_handler(hb, pb, orig):
                def _on_resize(event):
                    orig(event)
                    hb.move(pb.width() - 30, 4)
                return _on_resize

            product_btn.resizeEvent = _make_resize_handler(heart_btn, product_btn, product_btn.resizeEvent)
            self.guided_product_flow_layout.addWidget(product_btn)
            self.guided_product_buttons[card.key] = product_btn

        self.guided_product_page_label.setText(f"Página {page + 1} / {total_pages}")
        self.guided_product_prev_button.setEnabled(page > 0)
        self.guided_product_next_button.setEnabled(page < total_pages - 1)
        # El paginador solo aparece si hay más de una página.
        self.guided_product_pager.setVisible(total_pages > 1)

    def _handle_guided_product_page(self, delta: int) -> None:
        self._guided_product_page += delta
        self._render_guided_product_page()

    def _confirm_favorites_password(self, action: str) -> bool:
        """Agregar o quitar un favorito pide el PIN del dueño (Daniel, 2026-11-19:
        «un solo PIN»; antes era una contraseña fija en el código)."""
        return self._pedir_pin_dueno(f"Para {action}.")

    def _authorize_with_employee_qr(self) -> str | None:
        """Muestra diálogo de escaneo QR. Retorna nombre del empleado si autorizado, None si no."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Autorización requerida")
        dialog.setModal(True)
        dialog.setMinimumWidth(320)
        layout = QVBoxLayout()
        layout.setSpacing(12)
        lbl = QLabel("Escanea el QR del empleado autorizado para continuar.")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)
        code_input = QLineEdit()
        code_input.setPlaceholderText("Escanea el QR aquí")
        layout.addWidget(code_input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        code_input.returnPressed.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        QTimer.singleShot(0, code_input.setFocus)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        raw = code_input.text()
        scanned = "".join(c for c in raw if c.isprintable()).strip()
        # QR scanner sends HID keycodes; Spanish keyboard maps : → Ñ, - → '
        scanned = scanned.replace("Ñ", ":").replace("ñ", ":").replace("'", "-")
        scanned = scanned.upper()
        if scanned.startswith("EMP:"):
            scanned = scanned[4:]
        if not scanned:
            return None
        if self.offline_mode:
            if not scanned.startswith("VEND-"):
                QMessageBox.warning(
                    self, "No autorizado", "Formato esperado: VEND-1, VEND-2, etc."
                )
                return None
            return scanned
        try:
            with get_session() as session:
                emp = session.execute(
                    select(Empleada).where(
                        func.lower(Empleada.codigo) == scanned.lower(),
                        Empleada.activo.is_(True),
                    )
                ).scalar_one_or_none()
            if emp is None:
                QMessageBox.warning(self, "No autorizado", "QR no reconocido o empleado inactivo.")
                return None
            return emp.nombre_completo
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Error de autorización", str(exc))
            return None

    def _handle_toggle_favorite(self, product_key: str) -> None:
        self._favorites = set(load_favorites())
        if product_key in self._favorites:
            if not self._confirm_favorites_password("quitar este favorito"):
                self._refresh_guided_browser()
                return
        else:
            if not self._confirm_favorites_password("agregar este favorito"):
                self._refresh_guided_browser()
                return
        toggle_favorite(product_key)
        self._favorites = set(load_favorites())
        self._refresh_guided_browser()

    def _open_quick_kiosk(self) -> None:
        from pos_uniformes.ui.dialogs.quick_kiosk_dialog import QuickKioskDialog

        if not hasattr(self, "_quick_kiosk_dialog") or self._quick_kiosk_dialog is None:
            self._quick_kiosk_dialog = QuickKioskDialog(self)
        self._quick_kiosk_dialog.show()
        self._quick_kiosk_dialog.raise_()
        self._quick_kiosk_dialog.activateWindow()

    def _setup_anuncio_cartelera(self) -> None:
        """Crea el controlador de la cartelera y arranca el listener de anuncios.

        Nunca impide que la ventana funcione si algo falla (kiosko robusto).
        """
        try:
            from pos_uniformes.ui.helpers.anuncio_cartelera import AnuncioCartelera
            from pos_uniformes.services.anuncio_local_cache_service import load_anuncios_cache

            self._anuncio_cartelera = AnuncioCartelera(
                self, al_acusar=self._registrar_acuse_de_aviso
            )
            # Arranca con lo último cacheado (funciona aun sin conexión).
            self._anuncio_cartelera.set_anuncios(load_anuncios_cache())
            self._anuncio_cartelera.start()
        except Exception:  # noqa: BLE001
            self._anuncio_cartelera = None
            return

        # Si hay conexión, el watchdog ya refrescará; forzamos un primer refresco
        # pronto para no depender de su ciclo de 5 min al abrir.
        if not self.offline_mode:
            QTimer.singleShot(1_000, self._start_background_db_refresh)

        # Listener NOTIFY: refresca/avisa al instante cuando cambia un anuncio.
        try:
            from pos_uniformes.ui.helpers.anuncio_listener import AnuncioNotifyListener

            self._anuncio_listener = AnuncioNotifyListener(self)
            self._anuncio_listener.recibido.connect(self._on_anuncio_notify)
            self._anuncio_listener.start()
        except Exception:  # noqa: BLE001
            self._anuncio_listener = None

    def _quien_esta_atendiendo(self) -> str | None:
        """Nombre de la empleada con sesión en venta rápida, si hay alguna.

        Es quien firma el acuse del aviso. Si nadie está logueado el acuse se
        guarda igual (alguien tocó la pantalla) pero sin nombre: vale más un
        «alguien en Entrada lo vio» que nada.
        """
        try:
            vista = getattr(self, "quick_sale_widget", None)
            nombre = getattr(vista, "_employee_name", None) or getattr(
                vista, "_employee_code", None
            )
            return str(nombre).strip() or None if nombre else None
        except Exception:  # noqa: BLE001
            return None

    def _avisar_acuse_atrasado(self, subido: dict) -> None:
        """Le avisa a Daniel de un acuse que estuvo esperando a que volviera la PC.

        Se dice de cuándo fue: «lo vieron hace dos horas» y «acaban de verlo»
        no son la misma noticia, y la hora que vale es la del toque.
        """
        from pos_uniformes.services import telegram_avisos_service as av

        cuando = av.hace_cuanto(_fecha_iso(subido.get("visto_en")))
        texto = av.aviso_de_acuse(
            etiqueta=str(subido.get("etiqueta") or "(aviso)"),
            empleada=subido.get("empleada"),
            pantalla=subido.get("satelite_nombre"),
            faltan=int(subido.get("faltan") or 0),
            cerrado=bool(subido.get("cerrado")),
        )
        if cuando and cuando != "ahora":
            texto += f"\n\n(Lo tocaron {cuando}; la PC principal estaba apagada.)"
        try:
            from pos_uniformes.services.telegram_service import enviar_mensaje

            enviar_mensaje(texto)
        except Exception:  # noqa: BLE001 — el acuse ya quedó escrito
            logger.exception("No se pudo avisar el acuse atrasado")

    def _registrar_acuse_de_aviso(self, anuncio: dict) -> None:
        """Alguien tocó «Enterada»: lo escribe en la DB y le avisa a Daniel.

        Todo off-thread y best-effort: el aviso ya se cerró en la pantalla y la
        caja no puede quedarse esperando a la PC principal ni a Telegram.
        """
        import threading

        anuncio_id = anuncio.get("id")
        if not anuncio_id:
            return
        etiqueta = (anuncio.get("titulo") or anuncio.get("mensaje") or "(aviso)").strip()
        empleada = self._quien_esta_atendiendo()

        def _worker() -> None:
            try:
                from pos_uniformes.services.satellite_identity_service import (
                    get_satellite_id,
                    get_satellite_name,
                )

                mi_id = get_satellite_id()
                mi_nombre = get_satellite_name()
            except Exception:  # noqa: BLE001
                mi_id, mi_nombre = "", ""
            nuevo = False
            faltan = 0
            cerrado = False
            try:
                from pos_uniformes.services import anuncio_service as asvc

                with get_session() as session:
                    nuevo = not asvc.ya_visto_en(session, int(anuncio_id), mi_id)
                    asvc.marcar_visto(
                        session,
                        int(anuncio_id),
                        satelite=mi_id,
                        satelite_nombre=mi_nombre,
                        empleada=empleada,
                    )
                    # Si ya lo vieron en todas, el aviso terminó su trabajo.
                    cerrado, faltan = asvc.cerrar_si_ya_lo_vieron(session, int(anuncio_id))
                    session.commit()
            except Exception:  # noqa: BLE001 — sin DB se encola, no se pierde
                logger.exception("No se pudo guardar el acuse del aviso %s", anuncio_id)
                try:
                    from pos_uniformes.services import acuse_local_queue_service as cola

                    cola.encolar(
                        int(anuncio_id), satelite=mi_id, satelite_nombre=mi_nombre,
                        empleada=empleada, etiqueta=etiqueta,
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("Tampoco se pudo encolar el acuse")
                self.marcar_sin_conexion()
                return
            if not nuevo:
                return  # ya se había avisado desde esta pantalla
            try:
                from pos_uniformes.services import telegram_avisos_service as av
                from pos_uniformes.services.telegram_service import enviar_mensaje

                enviar_mensaje(
                    av.aviso_de_acuse(
                        etiqueta=etiqueta, empleada=empleada, pantalla=mi_nombre,
                        faltan=faltan, cerrado=cerrado,
                    )
                )
            except Exception:  # noqa: BLE001 — sin internet el acuse igual quedó escrito
                pass

        threading.Thread(target=_worker, daemon=True, name="anuncio-acuse").start()

    @staticmethod
    def _tema_de_hoy():
        """El tema de la temporada, o None (= Maximoda) si algo truena."""
        try:
            from pos_uniformes.services.temporada_service import tema_activo

            return tema_activo()
        except Exception:  # noqa: BLE001 — un adorno no puede impedir que abra
            return None

    def releer_temporada(self) -> None:
        """La ventana entera se viste del tema: el degradado del encabezado y
        los acentos del menú. Solo colores; nada se mueve de lugar.

        Lo llama el mismo recorrido que repinta la barra y el gate (menú de
        Temporada y latido), así que cambiar de temporada cambia TODO a la vez.
        """
        try:
            hoja = build_satellite_stylesheet(self._tema_de_hoy())
            # Solo si cambió: re-aplicar la misma hoja hace que Qt vuelva a
            # pulir todo y mueva un par de pixeles (medido el 10/10: el campo
            # del kiosko crecía 2 px). Si no cambió, no hay nada que vestir.
            if hoja != self.styleSheet():
                self.setStyleSheet(hoja)
        except Exception:  # noqa: BLE001 — la hoja de siempre sigue puesta
            pass

    def _repintar_si_cambio_la_temporada(self, nombre: str) -> None:
        """Repinta los adornos si la temporada cambió en otra pantalla.

        Corre en el hilo de la UI porque toca widgets; quien lee la base es
        el latido, que ya está fuera. Daniel, 2026-10-09: «si pongo una
        temporada en una quiero que se replique en las demás».
        """
        if nombre == getattr(self, "_temporada_vista", None):
            return
        self._temporada_vista = nombre
        for w in [self, *self.findChildren(QWidget)]:
            releer = getattr(w, "releer_temporada", None)
            if callable(releer):
                try:
                    releer()
                except Exception:  # noqa: BLE001 — un adorno no tumba nada
                    pass
        try:
            from pos_uniformes.services.temporada_service import anotar

            anotar("aplicada", temporada=nombre or "Maximoda")
        except Exception:  # noqa: BLE001 — anotar no vale un error
            pass

    def _enviar_heartbeat(self) -> None:
        """Registra/actualiza este satélite en la DB (off-thread, best-effort)."""
        import threading

        def _worker() -> None:
            try:
                from pos_uniformes.services.satellite_startup_service import probe_database_host

                if not probe_database_host():
                    # Se apagó la PC principal: al modo local sin esperar los
                    # cinco minutos del watchdog (2026-11-25). Con DOS latidos
                    # fallidos seguidos, no con uno: un latido que no alcanza
                    # a contestar con la red bien no debe sacar al kiosko de
                    # línea (2026-11-26, «pierde la conexión seguido»).
                    self._latidos_sin_base = int(getattr(self, "_latidos_sin_base", 0) or 0) + 1
                    if self._latidos_sin_base >= 2:
                        self._latido_sin_base.emit()
                    return
                self._latidos_sin_base = 0
                if not self.db_en_linea:
                    self._latido_con_base.emit()
                from pos_uniformes.services.satellite_identity_service import (
                    get_satellite_id,
                    get_satellite_name,
                )
                from pos_uniformes.services.satelite_registry_service import registrar

                with get_session() as session:
                    registrar(session, get_satellite_id(), get_satellite_name())
                    session.commit()

                # De paso, la temporada: ya estamos hablando con la base y
                # se cambia tres veces al año — no merece su propio reloj.
                # Se lee AQUÍ (fuera del hilo de la UI, que es donde se
                # puede tardar) y se repinta allá, que es donde se puede
                # tocar la pantalla. El cruce de hilos va por señal, como el
                # watchdog: es lo único que Qt entrega de un hilo al otro.
                from pos_uniformes.services.temporada_service import actual

                nombre = getattr(actual(), "nombre", "") or ""
                self._temporada_leida.emit(str(nombre))
            except Exception:  # noqa: BLE001 — presencia es best-effort
                pass

        threading.Thread(target=_worker, daemon=True, name="satellite-heartbeat").start()

    def _on_anuncio_notify(self, accion: str, anuncio_id: int) -> None:
        """Llega un NOTIFY del canal 'anuncio': recarga y, si aplica, avisa ya."""
        if accion == "inmediato" and anuncio_id:
            self._anuncio_inmediato_pendiente = anuncio_id
        self._start_background_db_refresh()

    def _on_anuncios_ready(self) -> None:
        """El cache de anuncios se refrescó: actualiza la cartelera (hilo de UI)."""
        cartelera = getattr(self, "_anuncio_cartelera", None)
        if cartelera is None:
            return
        from pos_uniformes.services.anuncio_local_cache_service import load_anuncios_cache

        anuncios = load_anuncios_cache()
        cartelera.set_anuncios(anuncios)
        pendiente = self._anuncio_inmediato_pendiente
        if pendiente:
            self._anuncio_inmediato_pendiente = None
            match = next((a for a in anuncios if a.get("id") == pendiente), None)
            if match:
                cartelera.mostrar_inmediato(match)

    def _open_satellite_admin(self) -> None:
        from pos_uniformes.ui.dialogs.satellite_admin_dialog import open_satellite_admin_dialog
        open_satellite_admin_dialog(self)

    def _open_camera_wall(self) -> None:
        """Visor de cámaras del DVR (Ctrl+Shift+C / botón Cámaras). No modal."""
        from pos_uniformes.ui.dialogs.camera_wall_dialog import CameraWallDialog

        dialog = getattr(self, "_camera_wall_dialog", None)
        if dialog is None:
            dialog = CameraWallDialog(self)
            self._camera_wall_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _open_dispatcher_panel(self) -> None:
        """Abre el panel de la cola del satélite (Ctrl+Shift+Q)."""
        from pos_uniformes.ui.dialogs.dispatcher_panel_dialog import DispatcherPanelDialog

        panel = getattr(self, "_dispatcher_panel", None)
        if panel is None:
            panel = DispatcherPanelDialog(self)
            panel.finished.connect(lambda _r: setattr(self, "_dispatcher_panel", None))
            self._dispatcher_panel = panel
            panel.show()
        else:
            panel.raise_()
            panel.activateWindow()

    def _open_pedido_board(self) -> None:
        """Abre el tablero de pedidos del satélite (Ctrl+Shift+P)."""
        from pos_uniformes.ui.dialogs.pedido_board_dialog import PedidoBoardDialog

        board = getattr(self, "_pedido_board", None)
        if board is None:
            board = PedidoBoardDialog(self)
            board.finished.connect(lambda _r: setattr(self, "_pedido_board", None))
            self._pedido_board = board
            board.show()
        else:
            board.raise_()
            board.activateWindow()

    def _open_school_product_link_admin(self) -> None:
        if self.offline_mode:
            QMessageBox.information(
                self,
                "No disponible",
                "La administración de ligas requiere conexión con la PC principal.",
            )
            return
        prompt_school_product_link_admin(
            self,
            on_links_changed=self._reload_school_links,
        )

    def _reload_school_links(self) -> None:
        try:
            with get_session() as session:
                self._school_links = list_all_active_links(session)
                save_school_links_cache(self._school_links)
        except Exception:  # noqa: BLE001
            pass
        self._refresh_guided_browser()

    def _open_favorites_dialog(self) -> None:
        """Abre un dialog con todas las piezas favoritas para agregar rápidamente al carrito."""
        self._favorites = set(load_favorites())
        if not self._favorites:
            QMessageBox.information(
                self,
                "Sin favoritos",
                "No hay favoritos guardados.\nToca ♥ en las piezas del flujo guiado para marcarlas.",
            )
            return

        _extra_css = """
QFrame#favDialogHeader {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #6f331d, stop:0.55 #a84f2d, stop:1 #c96a35);
}
QLabel#favDialogTitle {
    font-size: 22px;
    font-weight: 900;
    color: #f9f4ea;
}
QLabel#favDialogCount {
    font-size: 13px;
    font-weight: 700;
    color: #f6ddca;
    background: rgba(255,255,255,0.15);
    border-radius: 10px;
    padding: 3px 10px;
}
QWidget#favDialogLeft {
    background: #f4efe7;
}
QWidget#favDialogRight {
    background: #fbf8f2;
    border-left: 1px solid #dce5eb;
}
QLabel#favDialogGroupLabel {
    color: #87492c;
    font-size: 11px;
    font-weight: 900;
    letter-spacing: 0.8px;
    padding: 8px 0 2px 2px;
}
QLabel#favDialogProductName {
    font-size: 17px;
    font-weight: 800;
    color: #2f2a24;
}
QFrame#favDialogSep {
    background: #e3d8ca;
    max-height: 1px;
    border: none;
}
QLabel#favDialogPriceLabel {
    color: #87492c;
    font-size: 12px;
    font-weight: 800;
    padding: 4px 0 2px 0;
}
"""
        dialog = QDialog(self)
        dialog.setWindowTitle("Los favoritos de Maximoda")
        dialog.setModal(True)
        dialog.setMinimumWidth(1104)
        dialog.setMinimumHeight(759)
        dialog.setStyleSheet(build_satellite_stylesheet() + _extra_css)

        root = QVBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Header ────────────────────────────────────────────────────
        header_frame = QFrame()
        header_frame.setObjectName("favDialogHeader")
        header_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        h_row = QHBoxLayout()
        h_row.setContentsMargins(20, 14, 16, 14)
        h_row.setSpacing(12)
        title_lbl = QLabel("♥  Los favoritos de Maximoda")
        title_lbl.setObjectName("favDialogTitle")
        count_lbl = QLabel("")
        count_lbl.setObjectName("favDialogCount")
        close_btn = QPushButton("Cerrar")
        close_btn.setObjectName("ghostButton")
        close_btn.setFixedWidth(88)
        h_row.addWidget(title_lbl)
        h_row.addWidget(count_lbl)
        h_row.addStretch()
        h_row.addWidget(close_btn)
        header_frame.setLayout(h_row)
        root.addWidget(header_frame)

        # ── Body ──────────────────────────────────────────────────────
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        # Panel izquierdo — lista de piezas agrupadas
        left_panel = QWidget()
        left_panel.setObjectName("favDialogLeft")
        left_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        left_vbox = QVBoxLayout()
        left_vbox.setContentsMargins(14, 12, 10, 14)
        left_vbox.setSpacing(4)
        left_section_lbl = QLabel("PIEZAS GUARDADAS")
        left_section_lbl.setObjectName("satFieldLabel")
        left_vbox.addWidget(left_section_lbl)
        products_scroll = QScrollArea()
        products_scroll.setWidgetResizable(True)
        products_scroll.setFrameShape(QFrame.Shape.NoFrame)
        products_scroll.setObjectName("guidedScrollArea")
        products_scroll.viewport().setObjectName("guidedScrollViewport")
        left_vbox.addWidget(products_scroll, 1)
        left_panel.setLayout(left_vbox)
        body_row.addWidget(left_panel, 55)

        # Panel derecho — detalle + tallas + acciones
        right_panel = QWidget()
        right_panel.setObjectName("favDialogRight")
        right_panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        right_vbox = QVBoxLayout()
        right_vbox.setContentsMargins(16, 14, 16, 16)
        right_vbox.setSpacing(0)

        right_section_lbl = QLabel("PRODUCTO SELECCIONADO")
        right_section_lbl.setObjectName("satFieldLabel")
        right_vbox.addWidget(right_section_lbl)
        right_vbox.addSpacing(10)

        detail_icon_lbl = QLabel()
        detail_icon_lbl.setFixedSize(56, 56)
        detail_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail_icon_lbl.setPixmap(_scaled_asset_pixmap("qr_icons/default.png", 40))

        detail_name_lbl = QLabel("Selecciona una pieza")
        detail_name_lbl.setObjectName("favDialogProductName")
        detail_name_lbl.setWordWrap(True)
        detail_subtitle_lbl = QLabel("Toca una tarjeta de la izquierda.")
        detail_subtitle_lbl.setObjectName("guidedStepHint")
        detail_subtitle_lbl.setWordWrap(True)

        detail_hrow = QHBoxLayout()
        detail_hrow.setSpacing(12)
        detail_hrow.addWidget(detail_icon_lbl, 0, Qt.AlignmentFlag.AlignTop)
        detail_texts = QVBoxLayout()
        detail_texts.setSpacing(4)
        detail_texts.addWidget(detail_name_lbl)
        detail_texts.addWidget(detail_subtitle_lbl)
        detail_hrow.addLayout(detail_texts, 1)
        right_vbox.addLayout(detail_hrow)
        right_vbox.addSpacing(12)

        top_sep = QFrame()
        top_sep.setFrameShape(QFrame.Shape.HLine)
        top_sep.setObjectName("favDialogSep")
        right_vbox.addWidget(top_sep)
        right_vbox.addSpacing(10)

        variants_title_lbl = QLabel("ELIGE TALLA")
        variants_title_lbl.setObjectName("satFieldLabel")
        variants_title_lbl.setVisible(False)
        right_vbox.addWidget(variants_title_lbl)
        right_vbox.addSpacing(6)

        variants_container = QWidget()
        variants_vbox = QVBoxLayout()
        variants_vbox.setContentsMargins(0, 0, 0, 0)
        variants_vbox.setSpacing(4)
        variants_container.setLayout(variants_vbox)
        variants_container.setVisible(False)
        right_vbox.addWidget(variants_container)

        right_vbox.addStretch()

        footer_sep = QFrame()
        footer_sep.setFrameShape(QFrame.Shape.HLine)
        footer_sep.setObjectName("favDialogSep")
        right_vbox.addWidget(footer_sep)
        right_vbox.addSpacing(12)

        add_btn = QPushButton("Agregar al presupuesto")
        add_btn.setObjectName("primaryButton")
        add_btn.setEnabled(False)
        right_vbox.addWidget(add_btn)

        right_panel.setLayout(right_vbox)
        body_row.addWidget(right_panel, 45)

        root.addLayout(body_row, 1)
        dialog.setLayout(root)

        # ── Estado interno ─────────────────────────────────────────────
        _state: dict[str, str] = {"product_key": "", "sku": ""}
        _variant_buttons: dict[str, QPushButton] = {}
        _product_buttons: dict[str, QPushButton] = {}

        def _make_fav_card(card) -> QPushButton:
            lines = [card.title]
            if card.subtitle:
                lines.append(card.subtitle)
            btn = QPushButton("\n".join(lines))
            btn.setObjectName("guidedProductButton")
            btn.setCheckable(True)
            btn.setProperty("compactCard", True)
            btn.setMinimumHeight(72)
            btn.setFixedWidth(210)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            row = self._find_row_by_sku(card.sku)
            if row is not None:
                btn.setIcon(QIcon(_catalog_row_icon(row)))
                btn.setIconSize(QSize(26, 26))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            return btn

        def _rebuild_products() -> None:
            _product_buttons.clear()
            view = build_favorites_catalog_view(self.catalog_snapshot_rows, self._favorites)
            n = len(view.product_cards)
            count_lbl.setText(f"{n} pieza{'s' if n != 1 else ''}")

            new_container = QWidget()
            new_container.setObjectName("guidedGridSurface")
            new_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            new_vbox = QVBoxLayout()
            new_vbox.setContentsMargins(0, 4, 0, 16)
            new_vbox.setSpacing(0)

            # Agrupar por tipo de pieza (extraído del key: "pieza||nombre")
            groups: dict[str, list] = {}
            for card in view.product_cards:
                piece = card.key.split("||")[0].strip() if "||" in card.key else "Piezas"
                groups.setdefault(piece, []).append(card)

            for piece_label in sorted(groups, key=_fav_piece_sort_key):
                grp_lbl = QLabel(piece_label.upper())
                grp_lbl.setObjectName("favDialogGroupLabel")
                new_vbox.addWidget(grp_lbl)
                grp_container = QWidget()
                grp_flow = FlowLayout(margin=0, h_spacing=6, v_spacing=6)
                grp_container.setLayout(grp_flow)
                for card in groups[piece_label]:
                    pbtn = _make_fav_card(card)
                    pbtn.setChecked(card.key == _state["product_key"])
                    pbtn.clicked.connect(lambda checked=False, k=card.key: _select_product(k))
                    grp_flow.addWidget(pbtn)
                    _product_buttons[card.key] = pbtn
                new_vbox.addWidget(grp_container)
                new_vbox.addSpacing(2)

            new_vbox.addStretch()
            new_container.setLayout(new_vbox)
            products_scroll.setWidget(new_container)

        def _rebuild_variants(product_key: str) -> None:
            from decimal import Decimal as _D
            _clear_layout(variants_vbox)
            _variant_buttons.clear()

            # Filtrar directamente de snapshot para tener escuela_nombre disponible
            family_rows = [
                r for r in self.catalog_snapshot_rows
                if (
                    str(r.get("tipo_pieza_nombre") or "").strip()
                    + "||"
                    + str(r.get("producto_nombre_base") or r.get("producto_nombre") or "").strip()
                ) == product_key
                and r.get("activo", True)
            ]
            from pos_uniformes.ui.helpers.quote_guided_catalog_helper import favorites_variant_sort_key
            family_rows.sort(key=favorites_variant_sort_key)

            if not family_rows:
                variants_title_lbl.setVisible(False)
                variants_container.setVisible(False)
                return
            variants_title_lbl.setVisible(True)
            variants_container.setVisible(True)

            # Agrupar por escuela → precio
            escuelas_distintas = {str(rr.get("escuela_nombre") or "General") for rr in family_rows}
            multi_escuela = len(escuelas_distintas) > 1
            current_school: str | None = None
            current_price: str | None = None
            current_flow: FlowLayout | None = None
            for r in family_rows:
                school = str(r.get("escuela_nombre") or "General").strip()
                price = f"${_D(str(r.get('precio_venta') or '0')).quantize(_D('0.01'))}"
                talla = str(r.get("talla") or "").strip()
                sku = str(r.get("sku") or "")

                if multi_escuela and school != current_school:
                    current_school = school
                    current_price = None  # forzar nuevo encabezado de precio
                    school_lbl = QLabel(
                        "Precio general" if school == "General" else f"Precio {school}"
                    )
                    school_lbl.setObjectName("favDialogGroupLabel")
                    variants_vbox.addWidget(school_lbl)

                if price != current_price or current_flow is None:
                    current_price = price
                    price_grp_lbl = QLabel(price)
                    price_grp_lbl.setObjectName("favDialogPriceLabel")
                    variants_vbox.addWidget(price_grp_lbl)
                    grp_widget = QWidget()
                    current_flow = FlowLayout(margin=0, h_spacing=6, v_spacing=6)
                    grp_widget.setLayout(current_flow)
                    variants_vbox.addWidget(grp_widget)

                size_text = f"Talla {talla}" if talla else sku
                vbtn = QPushButton(size_text)
                vbtn.setObjectName("guidedChoiceButton")
                vbtn.setCheckable(True)
                vbtn.setProperty("compactChoice", True)
                vbtn.setMinimumHeight(44)
                vbtn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                vbtn.clicked.connect(lambda checked=False, s=sku: _select_sku(s))
                current_flow.addWidget(vbtn)
                _variant_buttons[sku] = vbtn

        def _select_product(key: str) -> None:
            _state["product_key"] = key
            _state["sku"] = ""
            add_btn.setEnabled(False)
            for k, b in _product_buttons.items():
                b.setChecked(k == key)
            view = build_favorites_catalog_view(
                self.catalog_snapshot_rows, self._favorites, selected_product_key=key
            )
            card_map = {c.key: c for c in view.product_cards}
            card = card_map.get(key)
            if card:
                detail_name_lbl.setText(card.title)
                detail_subtitle_lbl.setText(card.subtitle or "")
                row = self._find_row_by_sku(card.sku)
                if row is not None:
                    detail_icon_lbl.setPixmap(
                        _catalog_row_icon(row).scaled(
                            48, 48,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                else:
                    detail_icon_lbl.setPixmap(_scaled_asset_pixmap("qr_icons/default.png", 40))
            _rebuild_variants(key)

        def _select_sku(sku: str) -> None:
            _state["sku"] = sku
            add_btn.setEnabled(bool(sku))
            for s, b in _variant_buttons.items():
                b.setChecked(s == sku)

        def _add_to_cart() -> None:
            if not _state["sku"]:
                return
            self._add_quote_item_by_sku(_state["sku"], 1)
            _state["sku"] = ""
            add_btn.setEnabled(False)
            for b in _variant_buttons.values():
                b.setChecked(False)
            detail_subtitle_lbl.setText("✓ Agregado — elige otra talla o pieza.")

        def _do_print_label() -> None:
            sku = _state["sku"]
            if not sku:
                return
            selected_row = self._find_row_by_sku(sku)
            if selected_row is None:
                return
            self._open_label_dialog_for_row(selected_row)

        add_btn.clicked.connect(_add_to_cart)
        QShortcut(QKeySequence("Ctrl+P"), dialog).activated.connect(_do_print_label)
        close_btn.clicked.connect(dialog.accept)

        _rebuild_products()
        dialog.exec()
        self._refresh_guided_browser()

    def _rebuild_guided_variant_buttons(self, variant_options) -> None:
        _clear_layout(self.guided_variant_groups_layout)
        self.guided_variant_buttons = {}
        if not variant_options:
            self.guided_detail_scroll.setVisible(False)
            return
        self.guided_detail_scroll.setVisible(True)
        current_price = None
        current_flow = None
        for option in variant_options:
            price_label = getattr(option, "price_label", "") or str(option.label).split("·")[-1].strip()
            if price_label != current_price or current_flow is None:
                current_price = price_label
                current_flow = FlowLayout(margin=0, h_spacing=6, v_spacing=8)
                self.guided_variant_groups_layout.addLayout(current_flow)
            button = _DoubleClickButton(option.label)
            button.setObjectName("guidedChoiceButton")
            button.setCheckable(True)
            button.setMinimumHeight(60)
            button.setProperty("compactChoice", True)
            button.setMinimumHeight(42)
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            button.setChecked(self._gfs.sku == option.sku)
            button.clicked.connect(lambda checked=False, selected=option.sku: self._handle_guided_variant_selected(selected))
            def _on_variant_double_click(sku=option.sku):
                self._handle_guided_variant_selected(sku)
                self._handle_add_guided_selection_to_quote()
            button.double_clicked.connect(_on_variant_double_click)
            current_flow.addWidget(button)
            self.guided_variant_buttons[option.sku] = button

    def _rebuild_guided_option_grid(self, *, layout: QGridLayout, options, selected_key: str, click_handler, icon_builder=None):
        _clear_layout(layout)
        buttons: dict[str, QPushButton] = {}
        for index, option in enumerate(options):
            button = self._build_guided_choice_button(option.label)
            button.setEnabled(option.enabled)
            button.setChecked(selected_key == option.key)
            if icon_builder is not None:
                icon = icon_builder(option)
                if not icon.isNull():
                    button.setIcon(icon)
                    button.setIconSize(QSize(24, 24))
            button.clicked.connect(lambda checked=False, selected=option.key: click_handler(selected))
            layout.addWidget(button, index // 3, index % 3)
            buttons[option.key] = button
        return buttons

    def _build_guided_choice_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("guidedChoiceButton")
        button.setCheckable(True)
        button.setMinimumHeight(60)
        return button

    def _build_guided_product_button(self, card) -> QPushButton:
        button_lines = [card.title]
        if card.subtitle:
            button_lines.append(card.subtitle)
        button = QPushButton("\n".join(button_lines))
        button.setObjectName("guidedProductButton")
        button.setCheckable(True)
        compact_card = (self._gfs.mode in ("basics", "ropa") and bool(self._gfs.piece)) or (
            self._gfs.mode == "school" and bool(self._gfs.school)
        )
        button.setProperty("compactCard", compact_card)
        if compact_card:
            button.setMinimumHeight(68)
            button.setFixedWidth(252)
            button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        else:
            button.setMinimumHeight(94)
            button.setMinimumWidth(250)
        row = self._find_row_by_sku(card.sku)
        if row is not None:
            button.setIcon(QIcon(_catalog_row_icon(row)))
            button.setIconSize(QSize(24, 24) if compact_card else QSize(34, 34))
        button.style().unpolish(button)
        button.style().polish(button)
        return button

    def _refresh_guided_product_checks(self) -> None:
        for key, button in self.guided_product_buttons.items():
            button.setChecked(key == self._gfs.product_key)

    def _refresh_guided_variant_checks(self) -> None:
        for sku, button in self.guided_variant_buttons.items():
            button.setChecked(sku == self._gfs.sku)

    def _apply_guided_detail(self, row: dict[str, object] | None) -> None:
        if row is None:
            self.guided_visual_icon_label.setPixmap(_scaled_asset_pixmap("qr_icons/default.png", 48))
            self.guided_visual_icon_label.setFixedSize(48, 48)
            self.guided_detail_title_label.setText("Sin seleccion — toca un modelo para verlo aqui.")
            self.guided_detail_meta_label.setVisible(False)
            self.guided_detail_notes_label.setVisible(False)
            self.guided_detail_scroll.setVisible(False)
            return
        # Con foto del modelo, la ficha la enseña en grande (del disco del
        # kiosko, al instante); sin foto, el icono de siempre.
        foto = None
        try:
            from pos_uniformes.ui.helpers.ropa_grid_widget import pixmap_de_miniatura

            foto = pixmap_de_miniatura(str(row.get("foto_hash") or ""), 150, 200)
        except Exception:  # noqa: BLE001 — una foto jamás rompe la ficha
            foto = None
        if foto is not None:
            self.guided_visual_icon_label.setFixedSize(150, 200)
            self.guided_visual_icon_label.setPixmap(foto)
        else:
            self.guided_visual_icon_label.setFixedSize(72, 72)
            self.guided_visual_icon_label.setPixmap(_catalog_row_icon(row))
        self.guided_detail_meta_label.setVisible(True)
        self.guided_detail_notes_label.setVisible(False)
        self.guided_detail_scroll.setVisible(True)
        segmento = _guided_segment_label(row)
        color_label = _guided_display_color_label(row.get("color"))
        if self._gfs.mode == "ropa":
            # Ropa: ni nivel ni escuela ni «línea oficial»; lo que importa es
            # marca, sección y prenda (2026-10-20).
            detail_parts = [
                p for p in (
                    str(row.get("marca_nombre") or ""),
                    str(row.get("categoria_nombre") or ""),
                    "" if str(row.get("tipo_pieza_nombre") or "-") == "-" else str(row["tipo_pieza_nombre"]),
                    f"Talla {row['talla']}",
                ) if p
            ]
        else:
            detail_parts = [
                f"Nivel {row['nivel_educativo_nombre']}",
                f"Escuela {row['escuela_nombre']}",
                f"Linea {segmento}",
                f"{row['tipo_prenda_nombre']}",
                f"{row['tipo_pieza_nombre']}",
                f"Talla {row['talla']}",
            ]
        if color_label:
            detail_parts.append(f"Color {color_label}")
        detail_parts.append(f"Precio ${Decimal(str(row['precio_venta'])).quantize(Decimal('0.01'))}")
        title = str(row["producto_nombre_base"])
        if self._gfs.mode not in ("basics", "ropa"):
            title = f"{row['sku']} | {title}"
        self.guided_detail_title_label.setText(title)
        self.guided_detail_meta_label.setText(" | ".join(detail_parts))
        self.guided_detail_notes_label.setText(str(row.get("producto_descripcion") or "Sin descripcion adicional."))
        self.guided_detail_scroll.setVisible(bool(self.guided_variant_buttons))

    def _handle_add_guided_selection_to_quote(self) -> None:
        if not self._gfs.sku:
            QMessageBox.warning(self, "Sin seleccion", "Elige un producto guiado antes de agregarlo.")
            return
        self._add_quote_item_by_sku(self._gfs.sku, self.guided_qty_spin.value())
        self.guided_qty_spin.setValue(1)

    def _refresh_client_combo(self, session) -> None:
        selected_client_id = self._selected_client_id()
        self.quote_client_combo.blockSignals(True)
        self.quote_client_combo.clear()
        self.quote_client_combo.addItem("Sin cliente asignado", None)
        if selected_client_id is not None:
            client = session.get(Cliente, selected_client_id)
            if client is not None:
                self.quote_client_combo.addItem(
                    f"{client.codigo_cliente} · {client.nombre}",
                    {
                        "id": int(client.id),
                        "nombre": str(client.nombre),
                        "telefono": str(client.telefono or ""),
                    },
                )
                self.quote_client_combo.setCurrentIndex(self.quote_client_combo.count() - 1)
        self.quote_client_combo.blockSignals(False)

    def _handle_quick_scan(self) -> None:
        scan_code = self.quick_scan_input.text().strip().upper()
        if not scan_code:
            QMessageBox.warning(self, "Codigo faltante", "Escanea o captura un codigo de cliente o SKU.")
            return
        if self.offline_mode:
            # Sin conexion no hay lookup de clientes (get_session bloquearia
            # el connect_timeout completo); el escaneo se trata como SKU y la
            # ruta de SKU ya resuelve contra el catalogo local.
            self._add_quote_item_by_sku(scan_code, 1)
            self.quick_scan_input.clear()
            self.quick_scan_input.setFocus()
            return
        try:
            with get_session() as session:
                client = find_active_sale_client_by_code(session, scan_code)
                if client is not None:
                    self._apply_scanned_client_to_quote(client, scan_code)
                else:
                    self._add_quote_item_by_sku(scan_code, 1)
            self.quick_scan_input.clear()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Escaneo no disponible", str(exc))
        self.quick_scan_input.setFocus()

    def _apply_scanned_client_to_quote(self, client: Cliente, scanned_code: str) -> None:
        ui_state = build_quote_scanned_client_ui_state(
            current_client_id=self._selected_client_id(),
            current_client_label=self.quote_client_combo.currentText().strip() or "Cliente actual",
            scanned_client_id=client.id,
            scanned_client_code=client.codigo_cliente,
            scanned_client_name=client.nombre,
            has_quote_cart=bool(self.quote_cart),
        )
        if ui_state.action == "already_linked":
            if ui_state.immediate_message:
                self._set_status(ui_state.immediate_message)
            return

        if ui_state.action == "confirm_replace":
            confirmation = QMessageBox.question(
                self,
                "Cambiar cliente del presupuesto",
                ui_state.confirmation_message or "Deseas reemplazar el cliente asignado?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirmation != QMessageBox.StandardButton.Yes:
                if ui_state.rejected_message:
                    self._set_status(ui_state.rejected_message)
                return

        self._select_client_id(int(client.id))
        if ui_state.applied_message:
            self._set_status(ui_state.applied_message)

    def _handle_quick_search(self) -> None:
        """Ctrl+S: abre búsqueda rápida. En Venta Rápida agrega a la venta;
        en el resto, a consulta de kiosko o al presupuesto."""
        from pos_uniformes.ui.dialogs.quick_product_search_dialog import QuickProductSearchDialog

        if getattr(self, "current_page_key", None) == "quicksale":
            dialog = QuickProductSearchDialog(
                self, catalog_rows=self.catalog_snapshot_rows, kiosk_mode=False
            )
            # Para que la demanda anotada quede a nombre de quien atendió.
            dialog._employee_code = str(
                getattr(self.quick_sale_widget, "_employee_code", "") or ""
            )
            added_skus: list[str] = []

            def _add_and_track(sku: str, qty: int) -> None:
                if self.quick_sale_widget.add_sku(sku, qty):
                    added_skus.append(sku)

            dialog.sku_selected.connect(_add_and_track)
            dialog.exec()
            # Igual que en caja: ofrecer imprimir etiquetas de lo agregado.
            if added_skus:
                self._offer_label_print_for_added_skus(added_skus)
            self.quick_sale_widget.focus_input()
            return

        dialog = QuickProductSearchDialog(self, catalog_rows=self.catalog_snapshot_rows, kiosk_mode=True)

        def _on_kiosk(sku: str, qty: int) -> None:
            self._set_page("kiosk")
            self.kiosk_scan_input.setText(sku)
            self.kiosk_qty_spin.setValue(max(1, qty))
            self._handle_lookup_scan()

        def _on_add_to_quote(sku: str, qty: int) -> None:
            self._add_quote_item_by_sku(sku, qty)

        dialog.sku_to_kiosk.connect(_on_kiosk)
        dialog.sku_selected.connect(_on_add_to_quote)
        dialog.exec()

    def _offer_label_print_for_added_skus(self, skus: list[str]) -> None:
        """Confirmación con checkboxes (como caja) e impresión de etiquetas."""
        from pos_uniformes.ui.dialogs.label_print_confirmation_dialog import (
            build_label_entries,
            open_label_print_confirmation,
        )

        entries = build_label_entries(skus, self._find_row_by_sku)
        selected, mode = open_label_print_confirmation(self, entries)
        if selected:
            self._print_labels_for_skus(selected, mode)

    def _fila_con_multicolor(self, row: dict) -> dict:
        """La fila del catálogo + si su producto tiene varios colores (para que
        la etiqueta diga cuál: «Short Deportivo Rojo»)."""
        from pos_uniformes.services.nombre_con_color_service import multicolor_en_filas

        return {
            **row,
            "producto_multicolor": multicolor_en_filas(
                getattr(self, "catalog_snapshot_rows", None) or [], row.get("producto_id")
            ),
        }

    def _print_labels_for_skus(self, skus: list[str], mode: str = "standard") -> None:
        from pos_uniformes.services.inventory_label_service import (
            render_inventory_label_from_cache_row,
        )

        failed: list[str] = []
        for sku in skus:
            row = self._find_row_by_sku(sku)
            if row is None:
                failed.append(sku)
                continue
            try:
                result = render_inventory_label_from_cache_row(
                    self._fila_con_multicolor(row), mode=mode, requested_copies=1
                )
                # El tipo elegido decide la impresora: Normal/Split → rollo
                # continuo; Label (dk1221) → troquelada. paper_mode = mode.
                if not self._print_satellite_label(
                    result.image_path, title=f"Etiqueta {sku}", copies=1,
                    paper_mode=mode,
                ):
                    failed.append(sku)
            except Exception:  # noqa: BLE001 — una etiqueta fallida no aborta el resto
                logger.exception("Error imprimiendo etiqueta de %s", sku)
                failed.append(sku)
        if failed:
            QMessageBox.warning(
                self,
                "Etiquetas",
                "No se pudieron imprimir: " + ", ".join(failed),
            )

    def _handle_lookup_scan(self) -> None:
        raw = self.kiosk_scan_input.text()
        sku = raw.strip().upper()
        if not sku:
            QMessageBox.warning(self, "SKU faltante", "Escanea o captura un SKU para consultarlo.")
            return
        # El gafete de una empleada (QR EMP:VEND-N) no es un producto: en
        # esta pestaña se ignora sin buscarlo (pedido de Daniel 2026-09-05).
        from pos_uniformes.services.employee_identity_service import (
            EmployeeIdentityService,
        )

        if EmployeeIdentityService.looks_like_employee_qr(raw):
            self.kiosk_scan_input.clear()
            self._set_status("Gafete ignorado — aquí se escanean productos.")
            QTimer.singleShot(0, self.kiosk_scan_input.setFocus)
            return
        fell_back_to_cache = False
        try:
            if self.offline_mode:
                snapshot = self._kiosk_lookup_from_cache(sku)
            else:
                try:
                    with get_session() as session:
                        snapshot = load_quote_kiosk_lookup_snapshot(session, sku=sku)
                except SQLAlchemyError as db_exc:
                    # La conexión con la PC principal se cayó (LAN inestable /
                    # Postgres reiniciado). En vez del traceback feo, usamos el
                    # catálogo guardado localmente — igual que en modo offline.
                    logger.warning("Consulta online falló, usando catálogo local: %s", db_exc)
                    snapshot = self._kiosk_lookup_from_cache(sku)
                    fell_back_to_cache = True
            self.lookup_snapshot = snapshot
            self.lookup_history = push_quote_kiosk_recent_scan(self.lookup_history, snapshot)
            self._apply_lookup_view(build_quote_kiosk_lookup_view(snapshot))
            self._refresh_recent_lookup_table()
            if fell_back_to_cache:
                self._set_status(f"{snapshot.sku} — precio del catalogo guardado (sin conexion).")
            else:
                self._set_status(f"{snapshot.sku} — precio del catalogo guardado.")
        except Exception as exc:  # noqa: BLE001
            self.lookup_snapshot = None
            friendly = str(exc)
            if isinstance(exc, SQLAlchemyError):
                friendly = "Sin conexion con la PC principal. Intenta de nuevo en unos segundos."
            self._apply_lookup_view(build_error_quote_kiosk_lookup_view(friendly))
            QMessageBox.warning(self, "Consulta no disponible", friendly)
        # Limpiar el cajón SIEMPRE (éxito o error) para que el siguiente
        # escaneo no se apile con un código previo que no existía.
        self.kiosk_scan_input.clear()
        self._apply_action_state()
        self.kiosk_scan_input.setFocus()

    def _kiosk_lookup_from_cache(self, sku: str) -> "QuoteKioskLookupSnapshot":
        """Construye el snapshot del kiosko buscando en catalog_snapshot_rows (sin DB)."""
        from decimal import Decimal as _Decimal

        from pos_uniformes.services.nombre_con_color_service import multicolor_en_filas

        normalized = sku.strip().upper()
        row = self._find_row_by_sku(normalized)
        if row is None:
            raise ValueError(f"No existe una presentacion activa para el SKU '{normalized}' en el catalogo guardado.")
        if not row.get("producto_activo") or not row.get("variante_activo"):
            raise ValueError(f"El SKU '{normalized}' esta inactivo en el catalogo guardado.")

        school = str(row.get("escuela_nombre") or "General")
        return QuoteKioskLookupSnapshot(
            sku=normalized,
            product_name=str(row.get("producto_nombre_base") or row.get("producto_nombre") or ""),
            school_name=school,
            garment_type_name=str(row.get("tipo_prenda_nombre") or "Sin tipo de prenda"),
            piece_type_name=str(row.get("tipo_pieza_nombre") or "Sin tipo de pieza"),
            size_label=str(row.get("talla") or ""),
            color_label=str(row.get("color") or ""),
            price=_Decimal(str(row.get("precio_venta") or "0")).quantize(_Decimal("0.01")),
            stock_actual=int(row.get("stock_actual") or 0),
            location_label="",
            description_text=str(row.get("producto_descripcion") or ""),
            origin_label="Legacy" if row.get("origen_legacy") else "Catalogo actual",
            multicolor=multicolor_en_filas(self.catalog_snapshot_rows, row.get("producto_id")),
        )

    def _handle_add_lookup_to_quote(self) -> None:
        if self.lookup_snapshot is None:
            QMessageBox.warning(self, "Sin consulta", "Consulta primero un SKU para agregarlo al presupuesto.")
            self.kiosk_scan_input.setFocus()
            return
        self._add_quote_item_by_sku(self.lookup_snapshot.sku, 1)

    def _add_quote_item_by_sku(self, sku: str, quantity: int) -> None:
        feedback = build_quote_guard_feedback(
            "add_item",
            can_operate=self._can_build_cart(),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return

        normalized_sku = sku.strip().upper()
        if not normalized_sku:
            QMessageBox.warning(self, "Datos incompletos", "Captura un SKU antes de agregarlo.")
            return

        if self.offline_mode:
            self._add_quote_item_from_cache(normalized_sku, quantity)
            return

        try:
            with get_session() as session:
                variant = PresupuestoService.obtener_variante_por_sku(session, normalized_sku)
                if variant is None:
                    raise ValueError(f"El SKU '{normalized_sku}' no existe o esta inactivo.")
                result = add_quote_scan_variants(
                    self,
                    session,
                    quote_cart=self.quote_cart,
                    scanned_variant=variant,
                    quantity=quantity,
                    variant_loader=PresupuestoService.obtener_variante_por_sku,
                )
                if result is None:
                    self.kiosk_scan_input.setFocus()
                    return
        except SQLAlchemyError as db_exc:
            # Conexión caída: agregar desde el catálogo local en vez de fallar.
            logger.warning("Agregar online falló, usando catálogo local: %s", db_exc)
            self._add_quote_item_from_cache(normalized_sku, quantity)
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo agregar", str(exc))
            return

        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()
        self._set_status(result.feedback_message)

    def _add_quote_item_from_cache(self, normalized_sku: str, quantity: int) -> None:
        row = self._find_row_by_sku(normalized_sku)
        if row is None:
            QMessageBox.warning(self, "SKU no encontrado", f"'{normalized_sku}' no esta en el catalogo local.")
            return
        from pos_uniformes.services.nombre_con_color_service import multicolor_en_filas, nombre_con_color

        product_name = nombre_con_color(
            str(row.get("producto_nombre_base") or row.get("producto_nombre") or normalized_sku),
            row.get("color"),
            multicolor=multicolor_en_filas(self.catalog_snapshot_rows, row.get("producto_id")),
        )
        unit_price = Decimal(str(row.get("precio_venta") or "0"))
        existing = next((i for i in self.quote_cart if str(i.get("sku", "")) == normalized_sku), None)
        if existing:
            existing["cantidad"] = int(existing["cantidad"]) + quantity
        else:
            self.quote_cart.append({
                "sku": normalized_sku,
                "producto_nombre": product_name,
                "cantidad": quantity,
                "precio_unitario": unit_price,
                "talla": str(row.get("talla") or ""),
                "nivel_educativo_nombre": str(row.get("nivel_educativo_nombre") or ""),
                "escuela_nombre": str(row.get("escuela_nombre") or ""),
                "tipo_pieza_nombre": str(row.get("tipo_pieza_nombre") or ""),
            })
        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()
        self._set_status(f"Agregado: {product_name} ({normalized_sku})")

    def _handle_recent_scan_selection(self) -> None:
        selected_row = self.kiosk_recent_table.currentRow()
        if selected_row < 0 or selected_row >= len(self.lookup_history):
            return
        snapshot = self.lookup_history[selected_row]
        self.lookup_snapshot = snapshot
        self._apply_lookup_view(build_quote_kiosk_lookup_view(snapshot))
        self._apply_action_state()

    def _handle_remove_quote_item(self) -> None:
        selected_row = self.quote_cart_table.currentRow()
        feedback = build_quote_guard_feedback(
            "remove_item",
            has_selection=0 <= selected_row < len(self.quote_cart),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        self._remove_quote_item_at_index(selected_row)

    def _change_sidebar_item_quantity(self, row_index: int, delta: int) -> None:
        index = normalize_cart_row_index(row_index, len(self.quote_cart))
        if index is None:
            return
        item = self.quote_cart[index]
        new_qty = max(1, int(item.get("cantidad") or 1) + delta)
        if self.offline_mode:
            item["cantidad"] = new_qty
        else:
            try:
                with get_session() as session:
                    update_sale_cart_item_quantity(
                        session,
                        sale_cart=self.quote_cart,
                        row_index=index,
                        new_quantity=new_qty,
                        variant_loader=PresupuestoService.obtener_variante_por_sku,
                        stock_validator=lambda _v, _c: None,
                    )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Cantidad no actualizada", str(exc))
                return
        self._refresh_quote_cart_table()

    def _remove_quote_item_at_index(self, row_index: int) -> None:
        index = normalize_cart_row_index(row_index, len(self.quote_cart))
        if index is None:
            return
        removed_line_item = dict(self.quote_cart[index])
        self.quote_cart.pop(index)
        restore_message = restore_sports_uniform_playera_price_if_needed(
            self.quote_cart,
            removed_line_item=removed_line_item,
        )
        self._refresh_quote_cart_table()
        if self.quote_cart:
            self.quote_cart_table.selectRow(min(index, len(self.quote_cart) - 1))
        if restore_message:
            self._set_status(restore_message)

    def _change_selected_quote_item_quantity(self, delta: int) -> None:
        selected_row = self.quote_cart_table.currentRow()
        if selected_row < 0 or selected_row >= len(self.quote_cart):
            QMessageBox.warning(self, "Sin seleccion", "Selecciona una linea del presupuesto.")
            return

        selected_item = self.quote_cart[selected_row]
        current_quantity = int(selected_item.get("cantidad") or 1)
        new_quantity = current_quantity + int(delta)
        if new_quantity <= 0:
            QMessageBox.information(
                self,
                "Cantidad minima",
                "Usa 'Quitar linea' si quieres sacar por completo el articulo del presupuesto.",
            )
            return
        if self.offline_mode:
            selected_item["cantidad"] = new_quantity
        else:
            try:
                with get_session() as session:
                    update_sale_cart_item_quantity(
                        session,
                        sale_cart=self.quote_cart,
                        row_index=selected_row,
                        new_quantity=new_quantity,
                        variant_loader=PresupuestoService.obtener_variante_por_sku,
                        stock_validator=lambda _variante, _cantidad: None,
                    )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Cantidad no actualizada", str(exc))
                return
        self._refresh_quote_cart_table()
        self.quote_cart_table.selectRow(selected_row)

    def _handle_decrease_quote_item_quantity(self) -> None:
        self._change_selected_quote_item_quantity(-1)

    def _handle_increase_quote_item_quantity(self) -> None:
        self._change_selected_quote_item_quantity(1)

    def _handle_clear_quote_cart(self) -> None:
        self.quote_cart.clear()
        self._refresh_quote_cart_table()
        self._reset_quote_form()
        self._set_status("Armado limpiado.")

    def _handle_sidebar_clear_pieces(self) -> None:
        """Papelera de la barra 'Piezas agregadas': vacía el armado actual."""
        if not self.quote_cart:
            return  # nada que limpiar
        confirm = QMessageBox.question(
            self,
            "Limpiar piezas",
            "¿Quitar todas las piezas agregadas del presupuesto actual?",
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self._handle_clear_quote_cart()

    def _handle_save_quote_draft(self) -> None:
        if self.offline_mode:
            self._handle_offline_save_draft()
            return
        self._persist_quote(EstadoPresupuesto.BORRADOR)

    def _handle_offline_save_draft(self) -> None:
        if not self.quote_cart:
            QMessageBox.warning(self, "Presupuesto vacio", "Agrega al menos un producto al presupuesto.")
            return
        folio = self._generate_quote_folio()
        client_name = self.quote_client_combo.currentText().strip() or "Mostrador / sin cliente"
        notes = self.quote_note_input.toPlainText().strip()
        validity_date = self.quote_validity_input.date().toPyDate()
        cart_view = build_quote_cart_view(self.quote_cart)
        try:
            save_offline_quote(
                folio=folio,
                client_name=client_name,
                client_phone="",
                notes=notes,
                validity_date=validity_date,
                cart=self.quote_cart,
                total=cart_view.total,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al guardar", f"No se pudo guardar localmente:\n{exc}")
            return
        self.quote_cart.clear()
        self._refresh_quote_cart_table()
        self._refresh_offline_saved_list()
        self._set_status(f"Presupuesto {folio} guardado localmente.")
        QMessageBox.information(
            self,
            "Guardado localmente",
            f"Presupuesto {folio} guardado.\nAparece en la lista inferior. Puedes imprimirlo desde ahi.",
        )

    def _handle_emit_quote(self) -> None:
        if self.offline_mode:
            self._handle_offline_emit()
            return
        self._persist_quote(EstadoPresupuesto.EMITIDO)

    def _handle_offline_emit(self) -> None:
        """Emite el presupuesto en modo local: genera folio y abre WhatsApp sin guardar en DB."""
        if not self.quote_cart:
            QMessageBox.warning(self, "Presupuesto vacio", "Agrega al menos un producto al presupuesto.")
            return
        client_info = self._prompt_offline_client_info()
        if client_info is None:
            return
        folio = self._generate_quote_folio()
        client_name = client_info["nombre"] or "cliente"
        phone = client_info["telefono"]
        cart_view = build_quote_cart_view(self.quote_cart)
        message = _build_offline_whatsapp_message(
            folio=folio,
            client_name=client_name,
            cart=self.quote_cart,
            total=cart_view.total,
            validity_date=self.quote_validity_input.date().toPyDate(),
            notes=self.quote_note_input.toPlainText().strip(),
        )
        if phone:
            normalized = _normalize_whatsapp_phone(phone)
            if normalized:
                from urllib.parse import quote as _url_quote
                whatsapp_url = f"https://wa.me/{normalized}?text={_url_quote(message)}"
                if webbrowser.open(whatsapp_url):
                    self._set_status(f"Presupuesto {folio} enviado por WhatsApp (modo local).")
                    return
        # Fallback: show dialog with copyable message
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Presupuesto {folio} — modo local")
        dialog.setMinimumWidth(480)
        layout = QVBoxLayout()
        hint = QLabel("Copia el mensaje y envialo manualmente por WhatsApp.")
        hint.setWordWrap(True)
        text_area = QTextEdit()
        text_area.setPlainText(message)
        text_area.setReadOnly(True)
        text_area.setMinimumHeight(220)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy_btn = QPushButton("Copiar mensaje")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(message))
        buttons.addButton(copy_btn, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(hint)
        layout.addWidget(text_area)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        dialog.exec()
        self._set_status(f"Presupuesto {folio} generado en modo local.")

    def _prompt_offline_client_info(self) -> dict | None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Datos del cliente")
        layout = QVBoxLayout()
        intro = QLabel("Datos del cliente para el mensaje de WhatsApp (opcionales).")
        intro.setWordWrap(True)
        name_input = QLineEdit()
        name_input.setPlaceholderText("Nombre del cliente")
        phone_input = QLineEdit()
        phone_input.setPlaceholderText("Telefono (ej: 521234567890)")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(intro)
        layout.addWidget(name_input)
        layout.addWidget(phone_input)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        if dialog.exec() != int(QDialog.DialogCode.Accepted):
            return None
        return {"nombre": name_input.text().strip(), "telefono": phone_input.text().strip()}

    def _persist_quote(self, target_state: EstadoPresupuesto) -> None:
        feedback = build_quote_guard_feedback(
            "save_quote",
            can_operate=self._can_operate(),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        if not self.quote_cart:
            feedback = build_quote_guard_feedback("save_quote", has_items=bool(self.quote_cart))
            if feedback is not None:
                QMessageBox.warning(self, feedback.title, feedback.message)
                return
        try:
            with get_session() as session:
                result = save_quote_from_editor(
                    session,
                    user_id=self.user_id,
                    payload=self._build_quote_save_payload(target_state),
                )
                session.commit()
            self.quote_cart.clear()
            self._refresh_quote_cart_table()
            self._reset_quote_form()
            self._reveal_saved_quote(
                quote_id=result.quote_id,
                state_filter=str(getattr(target_state, "value", target_state)).strip().upper(),
            )
            title, message = _quote_result_message(result.action_key, result.folio)
            QMessageBox.information(self, title, message)
        except Exception as exc:  # noqa: BLE001
            title = "No se pudo emitir" if target_state == EstadoPresupuesto.EMITIDO else "No se pudo guardar"
            QMessageBox.critical(self, title, str(exc))

    def _build_quote_save_payload(self, target_state: EstadoPresupuesto) -> QuoteSavePayload:
        return QuoteSavePayload(
            quote_id=self.quote_editing_id,
            folio=self.quote_folio_input.text().strip() or self._generate_quote_folio(),
            customer_id=self._selected_client_id(),
            validity_at=local_day_window(self.quote_validity_input.date().toPyDate())[0],
            notes_text=self.quote_note_input.toPlainText().strip(),
            items=tuple(build_quote_presupuesto_inputs(self.quote_cart)),
            target_state=target_state,
        )

    def _handle_create_quote_client(self) -> None:
        feedback = build_quote_guard_feedback(
            "create_client",
            can_operate=self._can_operate(),
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        payload = self._prompt_quick_client_data()
        if payload is None:
            return
        try:
            with get_session() as session:
                user = session.get(Usuario, self.user_id)
                if user is None:
                    raise ValueError("Usuario no encontrado.")
                client = ClientService.create_client_quick(
                    session=session,
                    usuario=user,
                    nombre=payload["nombre"],
                    telefono=payload["telefono"],
                )
                session.flush()
                client_id = int(client.id)
                client_message = build_quote_client_created_feedback(
                    session,
                    client_name=str(client.nombre),
                    client_code=str(client.codigo_cliente),
                )
                session.commit()
            self.refresh_all()
            self._select_client_id(client_id)
            QMessageBox.information(self, "Cliente creado", client_message)
            self._set_status(f"Cliente {payload['nombre']} creado y asignado.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))

    def _prompt_quick_client_data(self) -> dict[str, str] | None:
        from PyQt6.QtGui import QRegularExpressionValidator
        from PyQt6.QtCore import QRegularExpression
        dialog = QDialog(self)
        dialog.setWindowTitle("Nuevo cliente rapido")
        dialog.setModal(True)
        dialog.setMinimumWidth(500)
        layout = QVBoxLayout()
        layout.setSpacing(12)
        intro = QLabel("Registra un cliente con nombre y telefono para vincularlo al presupuesto.")
        intro.setWordWrap(True)
        intro.setObjectName("subtleLine")
        name_label = QLabel("Nombre")
        name_input = QLineEdit()
        name_input.setPlaceholderText("Nombre completo del cliente")
        name_input.setMinimumHeight(36)
        phone_label = QLabel("Telefono")
        phone_input = QLineEdit()
        phone_input.setPlaceholderText("10 digitos")
        phone_input.setMinimumHeight(36)
        phone_input.setMaxLength(10)
        phone_input.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,10}")))
        error_label = QLabel("")
        error_label.setStyleSheet("color: #c0392b; font-size: 12px;")
        error_label.setVisible(False)
        preview_label = QLabel("")
        preview_label.setObjectName("subtleLine")
        preview_label.setVisible(False)

        def _update_preview() -> None:
            name = name_input.text().strip()
            phone = phone_input.text().strip()
            if name:
                parts = [f"<b>{name}</b>"]
                if phone:
                    parts.append(f" · Tel: {phone}")
                preview_label.setText("".join(parts))
                preview_label.setVisible(True)
            else:
                preview_label.setVisible(False)

        name_input.textChanged.connect(_update_preview)
        phone_input.textChanged.connect(_update_preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn is not None:
            ok_btn.setText("Crear cliente")
        if cancel_btn is not None:
            cancel_btn.setText("Cancelar")

        def _try_accept() -> None:
            name = name_input.text().strip()
            phone = phone_input.text().strip()
            if not name:
                error_label.setText("El nombre es obligatorio.")
                error_label.setVisible(True)
                name_input.setFocus()
                return
            if phone and len(phone) != 10:
                error_label.setText("El telefono debe tener exactamente 10 digitos.")
                error_label.setVisible(True)
                phone_input.setFocus()
                return
            error_label.setVisible(False)
            dialog.accept()

        buttons.accepted.connect(_try_accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(intro)
        layout.addWidget(name_label)
        layout.addWidget(name_input)
        layout.addWidget(phone_label)
        layout.addWidget(phone_input)
        layout.addWidget(error_label)
        layout.addWidget(preview_label)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        name_input.setFocus()
        if dialog.exec() != int(QDialog.DialogCode.Accepted):
            return None
        return {
            "nombre": name_input.text().strip(),
            "telefono": phone_input.text().strip(),
        }

    def _handle_quote_filters_changed(self) -> None:
        if self.offline_mode:
            # Los presupuestos locales no tienen estados que filtrar; solo se
            # re-pinta la lista local (sin tocar la DB, que bloquearia 5s).
            self._refresh_offline_quotes()
            return
        try:
            with get_session() as session:
                self._refresh_quotes(session)
            self._set_status("Filtros aplicados.")
        except SQLAlchemyError as exc:
            QMessageBox.critical(self, "No se pudo filtrar", str(exc))

    def _refresh_quotes(self, session, preferred_quote_id: int | None = None) -> None:
        selected_quote_id = preferred_quote_id if preferred_quote_id is not None else self._selected_quote_id()
        quote_snapshots = build_quote_history_input_rows(load_quote_snapshot_rows(session, limit=300))
        rows = build_quote_satellite_rows(
            quote_snapshots=quote_snapshots,
            search_text=self.quote_search_input.text(),
            state_filter=str(self.quote_state_combo.currentData() or ""),
        )
        summary_view = build_quote_summary_view(
            visible_count=len(rows),
            search_text=self.quote_search_input.text(),
            state_filter_value=self.quote_state_combo.currentData(),
            state_filter_text=self.quote_state_combo.currentText(),
        )
        self.quote_rows = rows

        row_views = build_quote_table_row_views(rows)
        self.quote_table.setRowCount(len(row_views))
        for row_index, row_view in enumerate(row_views):
            for column_index, value in enumerate(row_view.values):
                self.quote_table.setItem(row_index, column_index, _table_item(value))
            item = self.quote_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, row_view.quote_id)
            _style_badge(self.quote_table.item(row_index, 2), row_view.status_tone)
            _style_badge(self.quote_table.item(row_index, 3), row_view.total_tone)
        self.quote_status_label.setText(summary_view.status_label)

        restored = False
        if selected_quote_id is not None:
            self.quote_table.blockSignals(True)
            for row_index in range(self.quote_table.rowCount()):
                item = self.quote_table.item(row_index, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == selected_quote_id:
                    self.quote_table.setCurrentCell(row_index, 0)
                    self.quote_table.selectRow(row_index)
                    restored = True
                    break
            self.quote_table.blockSignals(False)
        if not restored and self.quote_table.rowCount() > 0:
            self.quote_table.selectRow(0)

        self._refresh_quote_detail(self._selected_quote_id())
        self._apply_action_state()

    def _reveal_saved_quote(self, *, quote_id: int, state_filter: str) -> None:
        self._set_quote_state_filter(state_filter)
        with get_session() as session:
            self._refresh_quotes(session, preferred_quote_id=quote_id)
        self._set_page("search")

    def _set_quote_state_filter(self, state_filter: str) -> None:
        normalized_filter = str(state_filter or "").strip().upper()
        self.quote_state_combo.blockSignals(True)
        try:
            target_index = 0
            for index in range(self.quote_state_combo.count()):
                item_value = str(self.quote_state_combo.itemData(index) or "").strip().upper()
                if item_value == normalized_filter:
                    target_index = index
                    break
            self.quote_state_combo.setCurrentIndex(target_index)
        finally:
            self.quote_state_combo.blockSignals(False)

    def _handle_quote_selection(self) -> None:
        if self.offline_mode:
            self._refresh_offline_quote_detail(self._selected_offline_folio())
        else:
            self._refresh_quote_detail(self._selected_quote_id())
        self._apply_action_state()

    def _handle_open_share_page(self) -> None:
        if self.offline_mode:
            if self._offline_selected_quote is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto antes de abrir Compartir.")
                return
        elif self._selected_quote_id() is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto antes de abrir Compartir.")
            return
        self._set_page("share")

    def _handle_refresh_selected_quote_detail(self) -> None:
        self._refresh_quote_detail(self._selected_quote_id())
        if self._selected_quote_id() is not None:
            self._set_status("Detalle actualizado para compartir.")

    def _refresh_offline_quote_detail(self, folio: str | None) -> None:
        from datetime import date as _date
        from decimal import Decimal as _Decimal
        if folio is None:
            self._offline_selected_quote = None
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._apply_quote_detail_view(build_empty_quote_detail_view())
            self._apply_share_detail_view(build_empty_quote_detail_view())
            self.share_status_label.setText("Selecciona un presupuesto local para compartirlo.")
            return
        q = get_offline_quote(folio)
        if q is None:
            self._offline_selected_quote = None
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._apply_quote_detail_view(build_error_quote_detail_view(f"No se encontro el presupuesto {folio}"))
            self._apply_share_detail_view(build_error_quote_detail_view(f"No se encontro el presupuesto {folio}"))
            self.share_status_label.setText(f"No se encontro el presupuesto {folio}.")
            return
        self._offline_selected_quote = q
        self.selected_quote_state = "EMITIDO"
        phone = str(q.get("client_phone", ""))
        self.selected_quote_phone = phone if phone.strip() else ""
        validity_str = str(q.get("validity_date", ""))
        try:
            validity_label = _date.fromisoformat(validity_str).strftime("%d/%m/%Y") if validity_str else "Sin vigencia"
        except Exception:
            validity_label = validity_str or "Sin vigencia"
        cart = q.get("cart", [])
        detail_rows = [
            {
                "sku": str(item.get("sku", "")),
                "description": str(item.get("producto_nombre") or item.get("sku", "")),
                "size_label": str(item.get("talla") or "-"),
                "quantity": int(item.get("cantidad", 1)),
                "unit_price": str(_Decimal(str(item.get("precio_unitario", "0"))).quantize(_Decimal("0.01"))),
                "subtotal": str((_Decimal(str(item.get("precio_unitario", "0"))) * int(item.get("cantidad", 1))).quantize(_Decimal("0.01"))),
                "tipo_pieza": str(item.get("tipo_pieza_nombre") or item.get("tipo_pieza", "")),
            }
            for item in cart
        ]
        detail_view = build_quote_detail_view(
            folio=folio,
            client_name=str(q.get("client_name", "Sin cliente")),
            status_label="LOCAL",
            phone_text=phone or "Sin telefono",
            total=str(q.get("total", "0")),
            validity_label=validity_label,
            user_label="local",
            notes_text=str(q.get("notes", "")),
            detail_rows=detail_rows,
        )
        self._apply_quote_detail_view(detail_view)
        self._apply_share_detail_view(detail_view)
        self.share_status_label.setText(f"Presupuesto local {folio} listo para imprimir o compartir.")

    def _refresh_quote_detail(self, quote_id: int | None) -> None:
        if quote_id is None:
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._current_share_snapshot = None
            self._apply_quote_detail_view(build_empty_quote_detail_view())
            self._apply_share_detail_view(build_empty_quote_detail_view())
            self.share_status_label.setText("Selecciona un presupuesto desde Buscar.")
            return
        try:
            with get_session() as session:
                quote_snapshot = load_quote_detail_snapshot(session, quote_id=quote_id)
            self._current_share_snapshot = quote_snapshot
            self.selected_quote_state = str(quote_snapshot.status_label)
            self.selected_quote_phone = (
                ""
                if str(quote_snapshot.phone_text).strip().lower() == "sin telefono"
                else str(quote_snapshot.phone_text)
            )
            detail_view = build_quote_detail_view(
                folio=quote_snapshot.folio,
                client_name=quote_snapshot.customer_label,
                status_label=quote_snapshot.status_label,
                phone_text=quote_snapshot.phone_text,
                total=quote_snapshot.total,
                validity_label=quote_snapshot.validity_label,
                user_label=quote_snapshot.user_label,
                notes_text=quote_snapshot.notes_text,
                detail_rows=[
                    {
                        "sku": detail.sku,
                        "description": detail.description,
                        "size_label": detail.size_label,
                        "quantity": detail.quantity,
                        "unit_price": detail.unit_price,
                        "subtotal": detail.subtotal,
                    }
                    for detail in quote_snapshot.detail_rows
                ],
            )
            self._apply_quote_detail_view(detail_view)
            self._apply_share_detail_view(detail_view)
            self.share_status_label.setText(
                f"Presupuesto {quote_snapshot.folio} listo para compartir por WhatsApp o imprimir."
            )
        except Exception as exc:  # noqa: BLE001
            self.selected_quote_state = ""
            self.selected_quote_phone = ""
            self._current_share_snapshot = None
            self._apply_quote_detail_view(build_error_quote_detail_view(str(exc)))
            self._apply_share_detail_view(build_error_quote_detail_view(str(exc)))
            self.share_status_label.setText("No se pudo cargar el detalle para compartir.")

    def _apply_quote_detail_view(self, detail_view) -> None:
        self.quote_customer_label.setText(detail_view.customer_label)
        self.quote_meta_label.setText(detail_view.meta_label)
        self.quote_notes_label.setText(detail_view.notes_label)
        self.quote_detail_table.setRowCount(len(detail_view.detail_rows))
        for row_index, detail in enumerate(detail_view.detail_rows):
            values = [
                detail.sku,
                detail.description,
                detail.size_label,
                detail.quantity,
                detail.unit_price,
                detail.subtotal,
            ]
            for column_index, value in enumerate(values):
                self.quote_detail_table.setItem(row_index, column_index, _table_item(value))
    def _apply_share_detail_view(self, detail_view) -> None:
        self.share_customer_label.setText(detail_view.customer_label)
        self.share_meta_label.setText(detail_view.meta_label)
        self.share_notes_label.setText(detail_view.notes_label)
        self.share_detail_table.setRowCount(len(detail_view.detail_rows))
        for row_index, detail in enumerate(detail_view.detail_rows):
            values = [
                detail.sku,
                detail.description,
                detail.size_label,
                detail.quantity,
                detail.unit_price,
                detail.subtotal,
            ]
            for column_index, value in enumerate(values):
                self.share_detail_table.setItem(row_index, column_index, _table_item(value))

    # ── Tarifario por escuela ──────────────────────────────────────

    def _refresh_tariff_schools(self, session=None) -> None:
        previous = self.tariff_school_combo.currentData()
        self.tariff_school_combo.blockSignals(True)
        self.tariff_school_combo.clear()

        if session is not None:
            from pos_uniformes.services.school_tariff_service import list_schools_for_tariff
            schools = list_schools_for_tariff(session)
            for s in schools:
                # userData = (escuela_id, nivel_id) para poder filtrar al generar
                self.tariff_school_combo.addItem(s["display_name"], (s["escuela_id"], s["nivel_id"]))
        else:
            # Modo offline: extraer escuelas del cache local
            seen: set[str] = set()
            schools_offline: list[str] = []
            for row in self.catalog_snapshot_rows:
                name = str(row.get("escuela_nombre") or "").strip()
                if name and name not in seen:
                    seen.add(name)
                    schools_offline.append(name)
            schools_offline.sort()
            for name in schools_offline:
                self.tariff_school_combo.addItem(name, name)

        if previous is not None:
            for i in range(self.tariff_school_combo.count()):
                if self.tariff_school_combo.itemData(i) == previous:
                    self.tariff_school_combo.setCurrentIndex(i)
                    break
        self.tariff_school_combo.blockSignals(False)

    def _handle_generate_tariff(self) -> None:
        from pos_uniformes.services.school_tariff_text_service import build_school_tariff_text

        escuela_data = self.tariff_school_combo.currentData()
        if escuela_data is None:
            self._set_status("Selecciona una escuela primero.")
            return
        try:
            if self.offline_mode:
                tariff = self._build_tariff_from_cache(str(self.tariff_school_combo.currentText()))
            else:
                from pos_uniformes.services.school_tariff_service import build_school_tariff
                escuela_id, nivel_id = escuela_data if isinstance(escuela_data, tuple) else (escuela_data, None)
                with get_session() as session:
                    tariff = build_school_tariff(session, escuela_id, nivel_id=nivel_id)
            from pos_uniformes.services.business_info_cache_service import (
                datos_del_negocio,
            )

            nombre, telefono, direccion = datos_del_negocio()
            text = build_school_tariff_text(
                tariff=tariff,
                business_name=nombre,
                business_phone=telefono,
                business_address=direccion,
            )
            self._current_tariff = tariff
            # Vista previa HTML moderna; plain text solo va a impresión
            try:
                from pos_uniformes.services.school_tariff_preview_service import build_school_tariff_html
                self.tariff_preview.setHtml(build_school_tariff_html(
                    tariff=tariff,
                    business_name=business_name,
                    business_phone=business_phone,
                ))
            except Exception:
                self.tariff_preview.setPlainText(text)
            self.tariff_print_button.setEnabled(True)
            n = len(tariff.get("productos", []))
            self._set_status(f"Tarifario generado: {tariff['escuela_nombre']} — {n} productos.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al generar tarifario", str(exc))

    def _build_tariff_from_cache(self, escuela_nombre: str) -> dict:
        """Construye tarifario desde catalog_snapshot_rows (modo offline)."""
        from decimal import Decimal
        from pos_uniformes.services.school_tariff_service import (
            _merge_same_price_products,
            _talla_sort_key,
            _tariff_product_sort_key,
        )

        rows = [
            r for r in self.catalog_snapshot_rows
            if str(r.get("escuela_nombre") or "").strip() == escuela_nombre
        ]

        # Agrupar por nombre_base (producto)
        import re
        products: dict[str, dict] = {}
        for r in rows:
            name = str(r.get("producto_nombre_base") or r.get("producto_nombre") or "")
            tipo_pieza = str(r.get("tipo_pieza_nombre") or "")
            # Limpiar nombre de escuela y "Ad hoc"
            cleaned = re.sub(re.escape(escuela_nombre), "", name, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r"\bAd\s+hoc\b", "", cleaned, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
            genero = str(r.get("producto_genero") or "").strip().upper()
            color = str(r.get("color") or "").strip()
            key = cleaned or name
            if key not in products:
                products[key] = {"tipo_pieza": tipo_pieza, "tallas": [], "genero": genero, "colores": set()}
            products[key]["tallas"].append({
                "talla": str(r.get("talla") or "U"),
                "precio": Decimal(str(r.get("precio_venta") or 0)),
            })
            if color:
                products[key]["colores"].add(color)

        result_products: list[dict] = []
        for nombre, data in products.items():
            # Deduplicar y ordenar tallas
            seen: set[str] = set()
            unique: list[dict] = []
            for t in data["tallas"]:
                if t["talla"] not in seen:
                    seen.add(t["talla"])
                    unique.append(t)
            unique.sort(key=lambda t: _talla_sort_key(t["talla"]))
            result_products.append({
                "nombre": nombre,
                "tipo_pieza": data["tipo_pieza"],
                "tallas": unique,
                "genero": data.get("genero", ""),
                "colores": sorted(data.get("colores", set())),
            })

        result_products.sort(key=lambda p: _tariff_product_sort_key(p.get("tipo_pieza", "")))
        merged = _merge_same_price_products(result_products)

        return {"escuela_nombre": escuela_nombre, "productos": merged}

    def _handle_print_tariff(self) -> None:
        if not self._current_tariff:
            self._set_status("Genera un tarifario primero.")
            return

        # ── Diálogo táctil de selección de género ───────────────────────
        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton,
        )
        from PyQt6.QtCore import Qt

        _SS_CARD = (
            "QFrame { background:#FFF8F5; border:2px solid #E2C9BE;"
            " border-radius:14px; }"
        )
        _SS_CARD_PRESSED = (
            "QFrame { background:#7B2D14; border:3px solid #C96030;"
            " border-radius:14px; }"
        )

        genero_result: list = [None]

        class _GenderCard(QFrame):
            def __init__(self_, icon_str, label_str, value):
                super().__init__()
                self_._value = value
                self_.setCursor(Qt.CursorShape.PointingHandCursor)
                self_.setFixedSize(148, 172)
                self_.setStyleSheet(_SS_CARD)
                vbox = QVBoxLayout(self_)
                vbox.setAlignment(Qt.AlignmentFlag.AlignCenter)
                vbox.setSpacing(6)
                vbox.setContentsMargins(8, 16, 8, 16)
                lbl_icon = QLabel(icon_str)
                lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_icon.setStyleSheet(
                    "font-size:52px; background:transparent; border:none;"
                )
                lbl_text = QLabel(label_str)
                lbl_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_text.setWordWrap(True)
                lbl_text.setStyleSheet(
                    "font-size:13px; font-weight:bold;"
                    " background:transparent; border:none; color:#4A1505;"
                )
                vbox.addWidget(lbl_icon)
                vbox.addWidget(lbl_text)

            def mousePressEvent(self_, _ev):
                self_.setStyleSheet(_SS_CARD_PRESSED)
                genero_result[0] = self_._value
                dlg.accept()

        dlg = QDialog(self)
        dlg.setWindowTitle("¿Para quién es el tarifario?")
        dlg.setFixedWidth(520)

        outer = QVBoxLayout(dlg)
        outer.setSpacing(20)
        outer.setContentsMargins(24, 24, 24, 20)

        ttl = QLabel("¿Para quién es el tarifario?")
        ttl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ttl.setStyleSheet(
            "font-size:17px; font-weight:bold; color:#4A1505; margin-bottom:4px;"
        )
        outer.addWidget(ttl)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)
        for icon_s, label_s, val in [
            ("👨‍👩‍👧‍👦", "Ambos\n(Niño y Niña)", None),
            ("👦", "Solo\nNiño", "NIÑO"),
            ("👧", "Solo\nNiña", "NIÑA"),
        ]:
            cards_row.addWidget(_GenderCard(icon_s, label_s, val))
        outer.addLayout(cards_row)

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setFlat(True)
        cancel_btn.setStyleSheet(
            "color:#A07060; font-size:12px; padding:6px 16px;"
        )
        cancel_btn.clicked.connect(dlg.reject)
        outer.addWidget(cancel_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        genero_filter: str | None = genero_result[0]

        # ── Regenerar texto con el filtro elegido ───────────────────────
        from pos_uniformes.services.business_info_cache_service import datos_del_negocio
        from pos_uniformes.services.school_tariff_text_service import build_school_tariff_text

        nombre, telefono, direccion = datos_del_negocio()
        content = build_school_tariff_text(
            tariff=self._current_tariff,
            business_name=nombre,
            business_phone=telefono,
            business_address=direccion,
            genero_filter=genero_filter,
        )
        from pos_uniformes.ui.dialogs.printable_text_dialog import open_printable_text_dialog
        open_printable_text_dialog(
            parent=self,
            title="Tarifario",
            content=content,
        )

    def _apply_action_state(self) -> None:
        selected_quote_line = 0 <= self.quote_cart_table.currentRow() < len(self.quote_cart)
        if self.offline_mode:
            has_offline = self._offline_selected_quote is not None
            has_phone = bool(_normalize_whatsapp_phone(self.selected_quote_phone))
            self.quote_resume_button.setEnabled(False)
            self.quote_emit_selected_button.setEnabled(False)
            _hint = "Presupuesto local — solo puedes imprimirlo o compartirlo." if has_offline else "Selecciona un presupuesto local para ver las acciones disponibles."
            self.quote_action_hint_label.setText(_hint)
            self.quote_action_hint_label.setVisible(True)
            self.quote_cancel_button.setEnabled(False)
            self.quote_open_share_button.setEnabled(has_offline)
            self.quote_whatsapp_button.setEnabled(has_offline and has_phone)
            self.quote_print_button.setEnabled(has_offline)
            self.share_refresh_button.setEnabled(False)
        else:
            action_state = build_quote_satellite_action_state(
                can_operate=self._can_operate(),
                has_selection=self._selected_quote_id() is not None,
                selected_state=self.selected_quote_state,
                has_phone=bool(_normalize_whatsapp_phone(self.selected_quote_phone)),
            )
            self.quote_resume_button.setEnabled(action_state.resume_enabled)
            self.quote_emit_selected_button.setEnabled(action_state.emit_enabled)
            _state = self.selected_quote_state.strip().upper()
            if self._selected_quote_id() is None:
                _hint = ""
            elif _state == "BORRADOR":
                _hint = "Borrador — puedes retomarlo o emitirlo directamente."
            elif _state == "EMITIDO":
                _hint = "Ya emitido — solo puedes cancelarlo o compartirlo."
            elif _state == "CANCELADO":
                _hint = "Cancelado — sin acciones disponibles."
            elif _state == "CONVERTIDO":
                _hint = "Convertido a venta — sin acciones disponibles."
            else:
                _hint = ""
            self.quote_action_hint_label.setText(_hint)
            self.quote_action_hint_label.setVisible(bool(_hint))
            self.quote_cancel_button.setEnabled(action_state.cancel_enabled)
            self.quote_open_share_button.setEnabled(action_state.share_enabled)
            self.quote_whatsapp_button.setEnabled(action_state.whatsapp_enabled)
            self.quote_print_button.setEnabled(action_state.print_enabled)
            self.share_refresh_button.setEnabled(self._selected_quote_id() is not None)
        self.kiosk_add_button.setEnabled(self.lookup_snapshot is not None and self._can_build_cart())
        self.catalog_add_button.setEnabled(bool(self._selected_catalog_sku()) and self._can_build_cart())
        self.catalog_print_label_button.setEnabled(bool(self._selected_catalog_sku()))
        self.guided_add_button.setEnabled(bool(self._gfs.sku) and self._can_build_cart())
        self.guided_print_label_button.setEnabled(bool(self._gfs.sku))
        self.quote_qty_down_button.setEnabled(selected_quote_line)
        self.quote_qty_up_button.setEnabled(selected_quote_line)
        self.quote_remove_button.setEnabled(selected_quote_line)
        self.quote_clear_button.setEnabled(bool(self.quote_cart))

    def _handle_resume_quote(self) -> None:
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un borrador para reanudarlo.")
            return
        if self.selected_quote_state.strip().upper() != "BORRADOR":
            QMessageBox.warning(self, "Solo borradores", "Solo se pueden reanudar presupuestos en borrador.")
            return
        if self.quote_cart and QMessageBox.question(
            self,
            "Reanudar borrador",
            "El armado actual se reemplazara por el borrador seleccionado. ¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            with get_session() as session:
                snapshot = load_quote_editor_snapshot(session, quote_id=quote_id)
            self._apply_editor_snapshot(snapshot)
            self._set_status(f"Borrador {snapshot.folio} cargado.")
            self._set_page("quote")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo reanudar", str(exc))

    def _apply_editor_snapshot(self, snapshot) -> None:
        self.quote_editing_id = int(snapshot.quote_id)
        self.quote_folio_input.setText(str(snapshot.folio))
        self.quote_note_input.setPlainText(str(snapshot.notes_text or ""))
        if snapshot.validity_at is not None:
            self.quote_validity_input.setDate(
                QDate(snapshot.validity_at.year, snapshot.validity_at.month, snapshot.validity_at.day)
            )
        else:
            self.quote_validity_input.setDate(self._default_quote_validity_date())
        self.quote_cart = [
            {
                "sku": line.sku,
                "producto_nombre": line.description,
                "talla": line.size_label,
                "escuela_nombre": line.school_name,
                "nivel_educativo_nombre": line.education_level_name,
                "cantidad": line.quantity,
                "precio_unitario": Decimal(line.unit_price),
            }
            for line in snapshot.detail_rows
        ]
        self._select_client_id(snapshot.customer_id)
        self._refresh_quote_cart_table()
        self.kiosk_scan_input.setFocus()

    def _handle_emit_selected_quote(self) -> None:
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un borrador para emitirlo.")
            return
        if self.selected_quote_state.strip().upper() != "BORRADOR":
            QMessageBox.warning(self, "Solo borradores", "Solo se pueden emitir presupuestos en borrador.")
            return
        try:
            with get_session() as session:
                emit_quote(session, quote_id=quote_id, user_id=self.user_id)
                session.commit()
            self.refresh_all()
            folio = self._selected_quote_folio() or str(quote_id)
            title, message = _quote_result_message("emit_quote", folio)
            QMessageBox.information(self, title, message)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo emitir", str(exc))

    def _handle_cancel_quote(self) -> None:
        quote_id = self._selected_quote_id()
        feedback = build_quote_guard_feedback("cancel_quote", has_selection=quote_id is not None)
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        assert quote_id is not None
        if QMessageBox.question(
            self,
            "Cancelar presupuesto",
            "El presupuesto seleccionado quedara marcado como cancelado. ¿Continuar?",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            with get_session() as session:
                cancel_quote(session, quote_id=quote_id, user_id=self.user_id)
                session.commit()
            self.refresh_all()
            title, message = _quote_result_message("cancel_quote", "")
            QMessageBox.information(self, title, message)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo cancelar", str(exc))

    def _handle_print_cart(self) -> None:
        if not self.quote_cart:
            QMessageBox.warning(self, "Presupuesto vacio", "Agrega al menos un producto al presupuesto.")
            return
        folio = self._generate_quote_folio()
        client_name = self.quote_client_combo.currentText().strip() or "Mostrador / sin cliente"
        notes = self.quote_note_input.toPlainText().strip()
        validity_date = self.quote_validity_input.date().toPyDate()
        cart_view = build_quote_cart_view(self.quote_cart)
        content = _build_cart_ticket_text(
            folio=folio,
            client_name=client_name,
            cart=self.quote_cart,
            total=cart_view.total,
            validity_date=validity_date,
            notes=notes,
        )
        open_printable_text_dialog(self, f"Presupuesto {folio}", content)

    def _handle_print_quote(self) -> None:
        if self.offline_mode:
            q = self._offline_selected_quote
            if q is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para imprimirlo.")
                return
            from datetime import date as _date
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_date = _date.fromisoformat(validity_str) if validity_str else None
            except Exception:
                validity_date = None
            cart_view = build_quote_cart_view(q.get("cart", []))
            content = _build_cart_ticket_text(
                folio=str(q.get("folio", "")),
                client_name=str(q.get("client_name", "Sin cliente")),
                cart=q.get("cart", []),
                total=cart_view.total,
                validity_date=validity_date,
                notes=str(q.get("notes", "")),
            )
            open_printable_text_dialog(self, f"Presupuesto {q.get('folio', '')}", content)
            return
        snapshot = self._current_share_snapshot
        if snapshot is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para imprimirlo.")
            return
        content = _build_snapshot_ticket_text(snapshot)
        open_printable_text_dialog(self, f"Presupuesto {snapshot.folio}", content)

    def _handle_open_quote_whatsapp(self) -> None:
        if self.offline_mode:
            q = self._offline_selected_quote
            if q is None:
                QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para compartirlo.")
                return
            phone = str(q.get("client_phone", ""))
            normalized_phone = _normalize_whatsapp_phone(phone)
            if not normalized_phone:
                QMessageBox.warning(self, "Telefono faltante", "El presupuesto seleccionado no tiene telefono valido.")
                return
            from datetime import date as _date
            validity_str = str(q.get("validity_date", ""))
            try:
                validity_date = _date.fromisoformat(validity_str) if validity_str else None
            except Exception:
                validity_date = None
            message = _build_offline_whatsapp_message(
                folio=str(q.get("folio", "")),
                client_name=str(q.get("client_name", "cliente")),
                cart=q.get("cart", []),
                total=q.get("total", "0"),
                validity_date=validity_date,
                notes=str(q.get("notes", "")),
            )
            whatsapp_url = f"https://wa.me/{normalized_phone}?text={quote(message)}"
            if not webbrowser.open(whatsapp_url):
                QMessageBox.warning(
                    self,
                    "No se pudo abrir WhatsApp",
                    "No se pudo abrir WhatsApp automaticamente. Verifica que tengas navegador disponible.",
                )
                return
            self._set_status(f"WhatsApp preparado para {q.get('client_name', 'cliente')}.")
            return
        quote_id = self._selected_quote_id()
        if quote_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un presupuesto para compartirlo.")
            return
        if not self.selected_quote_phone:
            QMessageBox.warning(self, "Telefono faltante", "El presupuesto seleccionado no tiene telefono.")
            return
        try:
            with get_session() as session:
                whatsapp_view = build_quote_whatsapp_view(session, quote_id=quote_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "WhatsApp no disponible", str(exc))
            return

        normalized_phone = _normalize_whatsapp_phone(whatsapp_view.phone_number)
        if not normalized_phone:
            QMessageBox.warning(self, "WhatsApp no disponible", "El telefono del presupuesto no es valido.")
            return
        whatsapp_url = f"https://wa.me/{normalized_phone}?text={quote(whatsapp_view.message)}"
        if not webbrowser.open(whatsapp_url):
            QMessageBox.warning(
                self,
                "No se pudo abrir WhatsApp",
                "No se pudo abrir WhatsApp automaticamente. Verifica que tengas navegador disponible.",
            )
            return
        self._set_status(f"WhatsApp preparado para {whatsapp_view.customer_label}.")

    def _refresh_quote_cart_table(self) -> None:
        overall_cart_view = build_quote_cart_view(self.quote_cart)
        cart_view = overall_cart_view
        self.quote_cart_table.setRowCount(len(cart_view.rows))
        for row_index, row in enumerate(cart_view.rows):
            for column_index, value in enumerate(row.values):
                self.quote_cart_table.setItem(row_index, column_index, _table_item(value))
        self.quote_total_label.setText(cart_view.summary.total_label)
        self.quote_summary_label.setText(cart_view.summary.summary_label)
        self.quote_school_summary_label.setText(overall_cart_view.summary.school_summary_label)
        self.sidebar_total_label.setText(overall_cart_view.summary.total_label)
        self.sidebar_summary_label.setText(
            f"{overall_cart_view.summary.summary_label}\n{overall_cart_view.summary.school_summary_label}"
        )
        self._refresh_sidebar_quote_items()
        self.kiosk_budget_total_label.setText(overall_cart_view.summary.total_label)
        self.kiosk_budget_summary_label.setText(
            f"{overall_cart_view.summary.summary_label}\n{overall_cart_view.summary.school_summary_label}"
        )
        self._apply_action_state()

    def _refresh_sidebar_quote_items(self) -> None:
        _clear_layout(self.sidebar_items_layout)
        line_count = len(self.quote_cart)
        piece_count = sum(max(int(item.get("cantidad") or 0), 0) for item in self.quote_cart)
        line_label = "linea" if line_count == 1 else "lineas"
        piece_label = "pza" if piece_count == 1 else "pzas"
        self.sidebar_items_count_label.setText(f"{line_count} {line_label} | {piece_count} {piece_label}")
        if not self.quote_cart:
            empty_label = QLabel("Aun no agregas piezas.\nAqui veras el armado listo para revisar.")
            empty_label.setObjectName("satSidebarItemEmpty")
            empty_label.setWordWrap(True)
            self.sidebar_items_layout.addWidget(empty_label)
            self.sidebar_items_layout.addStretch()
            return
        for row_index, line_item in enumerate(self.quote_cart):
            self.sidebar_items_layout.addWidget(self._build_sidebar_quote_item_card(row_index, line_item))
        self.sidebar_items_layout.addStretch()

    def _build_sidebar_quote_item_card(self, row_index: int, line_item: dict[str, object]) -> QFrame:
        card = _DoubleClickFrame()
        card.setObjectName("satSidebarItemCard")
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        quantity = max(int(line_item.get("cantidad") or 0), 0)
        unit_price = Decimal(str(line_item.get("precio_unitario") or "0")).quantize(Decimal("0.01"))
        subtotal = (unit_price * Decimal(quantity)).quantize(Decimal("0.01"))

        product_name = str(
            line_item.get("producto_nombre")
            or line_item.get("descripcion")
            or line_item.get("sku")
            or "Producto"
        )
        talla = str(line_item.get("talla") or "").strip()
        sku = str(line_item.get("sku") or "").strip()

        # Fila superior: nombre + quitar
        name_label = QLabel(product_name)
        name_label.setObjectName("satSidebarItemName")
        name_label.setWordWrap(True)
        remove_button = QPushButton("✕")
        remove_button.setObjectName("sidebarItemRemoveButton")
        remove_button.setFixedSize(26, 26)
        remove_button.clicked.connect(lambda checked=False, index=row_index: self._remove_quote_item_at_index(index))
        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(4)
        name_row.addWidget(name_label, 1)
        name_row.addWidget(remove_button, 0, Qt.AlignmentFlag.AlignTop)

        # Fila meta: talla + sku
        meta_parts = []
        if talla and talla != "-":
            meta_parts.append(f"Talla {talla}")
        if sku:
            meta_parts.append(sku)
        if meta_parts:
            meta_label = QLabel(" · ".join(meta_parts))
            meta_label.setObjectName("satSidebarItemMeta")

        # Precio en SU PROPIA fila: con "c/u" ensanchaba la tarjeta y
        # empujaba los botones ± fuera del sidebar (bug de 2 piezas).
        price_label = QLabel(
            f"${subtotal}" + (f"  (${unit_price} c/u)" if quantity > 1 else "")
        )
        price_label.setObjectName("satSidebarItemQty")
        price_label.setWordWrap(True)

        minus_btn = QPushButton("−")
        minus_btn.setObjectName("sidebarItemRemoveButton")
        minus_btn.setFixedSize(34, 34)
        minus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, -1))

        qty_label = QLabel(str(quantity))
        qty_label.setObjectName("satSidebarItemQty")
        qty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qty_label.setFixedWidth(28)

        plus_btn = QPushButton("+")
        plus_btn.setObjectName("sidebarItemRemoveButton")
        plus_btn.setFixedSize(34, 34)
        plus_btn.clicked.connect(lambda checked=False, index=row_index: self._change_sidebar_item_quantity(index, 1))

        qty_row = QHBoxLayout()
        qty_row.setContentsMargins(0, 0, 0, 0)
        qty_row.setSpacing(6)
        qty_row.addStretch()
        qty_row.addWidget(minus_btn)
        qty_row.addWidget(qty_label)
        qty_row.addWidget(plus_btn)

        layout.addLayout(name_row)
        if meta_parts:
            layout.addWidget(meta_label)
        layout.addWidget(price_label)
        layout.addLayout(qty_row)
        card.setLayout(layout)

        card.double_clicked.connect(self._show_cart_popup)
        return card

    def _show_cart_popup(self) -> None:
        """Popup "Piezas agregadas" — rediseño táctil (2026-09-06): tabla
        limpia (sin columna Color), cantidad con −/+ grandes, bote por
        renglón y solo las acciones útiles: Imprimir, WhatsApp, Limpiar y
        Cerrar. "Guardar borrador" y "Ticket de venta" se RETIRARON (Daniel
        no los usa; sus handlers siguen vivos por si se reviven)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Piezas agregadas")
        dlg.setMinimumWidth(820)
        dlg.setMinimumHeight(520)
        dlg.setStyleSheet(
            "QDialog { background: #f4ede2; }"
            "QLabel { color: #2c2a27; background: transparent; }"
            "QTableWidget { background: #fffdf8; border: 1px solid #ddd0c0;"
            "  border-radius: 12px; font-size: 16px; color: #2c2a27; }"
            "QTableWidget::item { padding: 6px 10px; border-bottom: 1px solid #f0e6db; }"
            "QTableWidget::item:selected { background: #f7e3d8; color: #2c2a27; }"
            "QHeaderView::section { background: #f4ede2; color: #73341c;"
            "  font-weight: 800; font-size: 13px; padding: 10px 10px; border: none;"
            "  border-bottom: 2px solid #ddd0c0; }"
        )
        dlg_layout = QVBoxLayout()
        dlg_layout.setContentsMargins(18, 16, 18, 16)
        dlg_layout.setSpacing(12)

        # --- Resumen superior ---
        summary_frame = QFrame()
        summary_frame.setStyleSheet(
            "QFrame { background: #fffdf8; border: 1px solid #ddd0c0; border-radius: 14px; }"
        )
        summary_layout = QHBoxLayout()
        summary_layout.setContentsMargins(16, 12, 16, 12)
        summary_layout.setSpacing(24)
        lines_label = QLabel()
        pieces_label = QLabel()
        for lbl in (lines_label, pieces_label):
            lbl.setStyleSheet("font-size: 15px; font-weight: 600; color: #5f594f; border: none;")
        summary_total_label = QLabel()
        summary_total_label.setStyleSheet(
            "font-size: 22px; font-weight: 800; color: #87492c; border: none;"
        )
        summary_layout.addWidget(lines_label)
        summary_layout.addWidget(pieces_label)
        summary_layout.addStretch()
        summary_layout.addWidget(summary_total_label)
        summary_frame.setLayout(summary_layout)

        # --- Tabla ---
        columns = ["Producto", "Talla", "SKU", "Cantidad", "Precio", "Subtotal", ""]
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(False)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 80), (2, 130), (3, 170), (4, 110), (5, 120), (6, 64)):
            table.setColumnWidth(col, width)
        # Fila = botones(40) + padding(6+6) + holgura (misma lección del carrito)
        _ALTO_FILA = 56

        _BTN_QTY = (
            "QPushButton { background: #ffffff; color: #2c2a27;"
            "  border: 1.5px solid #ddd0c0; border-radius: 10px;"
            "  font-size: 20px; font-weight: 800; }"
            "QPushButton:pressed { background: #f1e6d6; }"
        )
        _BTN_DEL = (
            "QPushButton { background: #ffffff; color: #a33b25;"
            "  border: 1.5px solid #e2b7ad; border-radius: 10px;"
            "  font-size: 18px; font-weight: 800; }"
            "QPushButton:pressed { background: #fde3dd; }"
        )

        def _refresh_table():
            table.setRowCount(0)
            total = Decimal("0")
            total_pieces = 0
            for original_idx, item in enumerate(self.quote_cart):
                qty = max(int(item.get("cantidad") or 0), 0)
                unit_price = Decimal(str(item.get("precio_unitario") or "0")).quantize(Decimal("0.01"))
                subtotal = (unit_price * Decimal(qty)).quantize(Decimal("0.01"))
                total += subtotal
                total_pieces += qty
                pname = str(
                    item.get("producto_nombre") or item.get("descripcion") or item.get("sku") or "Producto"
                )
                talla = str(item.get("talla") or "—").strip()
                sku = str(item.get("sku") or "—").strip()

                row = table.rowCount()
                table.insertRow(row)
                values = [pname, talla, sku, "", f"${unit_price:,.2f}", f"${subtotal:,.2f}"]
                for col_idx, value in enumerate(values):
                    cell = QTableWidgetItem(value)
                    align = Qt.AlignmentFlag.AlignVCenter | (
                        Qt.AlignmentFlag.AlignRight if col_idx >= 4
                        else Qt.AlignmentFlag.AlignCenter if col_idx == 1
                        else Qt.AlignmentFlag.AlignLeft
                    )
                    cell.setTextAlignment(align)
                    if col_idx == 5:
                        font = cell.font(); font.setBold(True); cell.setFont(font)
                    table.setItem(row, col_idx, cell)

                # Cantidad: − [n] + (tamaño dedo)
                qty_widget = QWidget()
                qty_hl = QHBoxLayout(qty_widget)
                qty_hl.setContentsMargins(0, 0, 0, 0)
                qty_hl.setSpacing(4)
                qty_hl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                minus_btn = QPushButton("−")
                plus_btn = QPushButton("+")
                for b in (minus_btn, plus_btn):
                    b.setFixedSize(44, 40)
                    b.setAutoDefault(False)
                    b.setStyleSheet(_BTN_QTY)
                qty_lbl = QLabel(str(qty))
                qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_lbl.setFixedWidth(34)
                qty_lbl.setStyleSheet("font-weight: 800; font-size: 18px; color: #2c2a27;")

                # clicked pasa checked como primer argumento posicional:
                # sin absorberlo, index recibiría False (== fila 0).
                def _on_minus(checked=False, index=original_idx):
                    self._change_sidebar_item_quantity(index, -1)
                    _refresh_table()

                def _on_plus(checked=False, index=original_idx):
                    self._change_sidebar_item_quantity(index, 1)
                    _refresh_table()

                minus_btn.clicked.connect(_on_minus)
                plus_btn.clicked.connect(_on_plus)
                qty_hl.addWidget(minus_btn)
                qty_hl.addWidget(qty_lbl)
                qty_hl.addWidget(plus_btn)
                table.setCellWidget(row, 3, qty_widget)

                # Eliminar línea
                remove_holder = QWidget()
                rh = QHBoxLayout(remove_holder)
                rh.setContentsMargins(0, 0, 0, 0)
                rh.setAlignment(Qt.AlignmentFlag.AlignCenter)
                remove_btn = QPushButton("")
                remove_btn.setFixedSize(44, 40)
                remove_btn.setAutoDefault(False)
                remove_btn.setStyleSheet(_BTN_DEL)
                remove_btn.setToolTip("Quitar esta pieza")
                try:
                    remove_btn.setIcon(_icon_from_asset("kiosk_icons/trash.svg"))
                    remove_btn.setIconSize(QSize(18, 18))
                except Exception:  # noqa: BLE001
                    remove_btn.setText("✕")

                def _on_remove(checked=False, index=original_idx):
                    self._remove_quote_item_at_index(index)
                    _refresh_table()

                remove_btn.clicked.connect(_on_remove)
                rh.addWidget(remove_btn)
                table.setCellWidget(row, 6, remove_holder)
                table.setRowHeight(row, _ALTO_FILA)

            n_lines = len(self.quote_cart)
            lines_label.setText(f"{n_lines} línea{'s' if n_lines != 1 else ''}")
            pieces_label.setText(f"{total_pieces} pieza{'s' if total_pieces != 1 else ''}")
            summary_total_label.setText(f"Total: ${total.quantize(Decimal('0.01')):,.2f}")
            if not self.quote_cart:
                lines_label.setText("Presupuesto vacío")
                pieces_label.setText("")
                summary_total_label.setText("$0.00")

        _refresh_table()

        # --- Acciones (solo las útiles) ---
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(10)
        _post_action = None

        def _close_and_run(action):
            nonlocal _post_action
            _post_action = action
            dlg.accept()

        _BTN_PRIMARIO = (
            "QPushButton { background: #a84f2d; color: #ffffff; border: none;"
            "  border-radius: 14px; min-height: 58px; padding: 0 26px;"
            "  font-size: 17px; font-weight: 800; }"
            "QPushButton:pressed { background: #8a4326; }"
        )
        _BTN_SUAVE = (
            "QPushButton { background: #f8f2e9; color: #73341c;"
            "  border: 1px solid #ddd0c0; border-radius: 14px; min-height: 58px;"
            "  padding: 0 22px; font-size: 16px; font-weight: 700; }"
            "QPushButton:pressed { background: #e8dbc7; }"
        )
        _BTN_PELIGRO = (
            "QPushButton { background: #ffffff; color: #a33b25;"
            "  border: 1.5px solid #e2b7ad; border-radius: 14px; min-height: 58px;"
            "  padding: 0 22px; font-size: 16px; font-weight: 700; }"
            "QPushButton:pressed { background: #fde3dd; }"
        )

        print_btn = QPushButton("🖨  Imprimir")
        print_btn.setStyleSheet(_BTN_PRIMARIO)
        print_btn.clicked.connect(lambda: _close_and_run(self._handle_print_cart))

        whatsapp_btn = QPushButton("WhatsApp")
        whatsapp_btn.setStyleSheet(_BTN_SUAVE)
        whatsapp_btn.clicked.connect(lambda: _close_and_run(self._handle_open_quote_whatsapp))

        clear_btn = QPushButton("Limpiar")
        clear_btn.setStyleSheet(_BTN_PELIGRO)

        def _handle_clear():
            confirm = QMessageBox.question(
                dlg,
                "Limpiar presupuesto",
                "¿Eliminar todas las piezas del presupuesto actual?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm == QMessageBox.StandardButton.Yes:
                self.quote_cart.clear()
                _refresh_table()
                self._refresh_quote_cart_table()

        clear_btn.clicked.connect(_handle_clear)

        close_btn = QPushButton("Cerrar")
        close_btn.setStyleSheet(_BTN_SUAVE)
        close_btn.clicked.connect(dlg.accept)
        for b in (print_btn, whatsapp_btn, clear_btn, close_btn):
            b.setAutoDefault(False)

        actions_layout.addWidget(print_btn, 2)
        actions_layout.addWidget(whatsapp_btn, 1)
        actions_layout.addWidget(clear_btn, 1)
        actions_layout.addStretch(1)
        actions_layout.addWidget(close_btn, 1)

        dlg_layout.addWidget(summary_frame)
        dlg_layout.addWidget(table, 1)
        dlg_layout.addLayout(actions_layout)
        dlg.setLayout(dlg_layout)
        dlg.exec()
        if _post_action is not None:
            _post_action()

    @staticmethod
    def _icono_del_hueco() -> QPixmap:
        """Sin producto, el hueco lo ocupa la temporada; si no hay, la «M»."""
        icono = _icono_de_temporada(_DIBUJO_VISUAL)
        if icono.isNull():
            icono = _scaled_asset_pixmap("qr_icons/default.png", _DIBUJO_VISUAL)
        return icono

    def _apply_lookup_view(self, lookup_view) -> None:
        lookup_row = None
        if self.lookup_snapshot is not None:
            lookup_row = self._find_row_by_sku(self.lookup_snapshot.sku)
        if lookup_row is not None:
            icono = _catalog_row_icon(lookup_row)
        else:
            icono = self._icono_del_hueco()
        self.kiosk_visual_icon_label.setPixmap(icono)
        self.kiosk_lookup_sku_label.setText(lookup_view.sku_label)
        self.kiosk_lookup_product_label.setText(lookup_view.product_label)
        self.kiosk_lookup_talla_label.setText(lookup_view.talla_label)
        self.kiosk_lookup_talla_label.setVisible(bool(lookup_view.talla_label))
        self.kiosk_lookup_price_label.setText(lookup_view.price_label)
        self.kiosk_lookup_status_label.setText(lookup_view.status_badge.text)
        _style_badge_label(self.kiosk_lookup_status_label, lookup_view.status_badge.tone)
        self.kiosk_lookup_detail_label.setText(lookup_view.detail_label)
        self.kiosk_lookup_context_label.setText(lookup_view.context_label)
        self.kiosk_lookup_notes_label.setText(lookup_view.notes_label)
        self.kiosk_lookup_notes_label.setVisible(bool(lookup_view.notes_label.strip()))

    def _refresh_recent_lookup_table(self) -> None:
        row_views = build_quote_kiosk_recent_scan_rows(self.lookup_history)
        self.kiosk_recent_table.setRowCount(len(row_views))
        for row_index, row_view in enumerate(row_views):
            for column_index, value in enumerate(row_view.values):
                self.kiosk_recent_table.setItem(row_index, column_index, _table_item(value))
            item = self.kiosk_recent_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, row_view.sku)
    def _reset_quote_form(self) -> None:
        self.quote_editing_id = None
        self.quote_client_combo.setCurrentIndex(0)
        self.quote_validity_input.setDate(self._default_quote_validity_date())
        self.quote_note_input.clear()
        self.quote_folio_input.setText(self._generate_quote_folio())

    def _default_quote_validity_date(self) -> QDate:
        return QDate.currentDate().addDays(SATELLITE_QUOTE_VALIDITY_DAYS)

    def _selected_client_id(self) -> int | None:
        selected = self.quote_client_combo.currentData()
        if isinstance(selected, dict) and selected.get("id"):
            return int(selected["id"])
        return None

    def _select_client_id(self, client_id: int | None) -> None:
        if client_id is None:
            self.quote_client_combo.setCurrentIndex(0)
            return
        for index in range(self.quote_client_combo.count()):
            item_data = self.quote_client_combo.itemData(index)
            if isinstance(item_data, dict) and int(item_data.get("id", 0)) == int(client_id):
                self.quote_client_combo.setCurrentIndex(index)
                return
        try:
            with get_session() as session:
                client = session.get(Cliente, int(client_id))
        except Exception:  # noqa: BLE001
            client = None
        if client is not None:
            self.quote_client_combo.addItem(
                f"{client.codigo_cliente} · {client.nombre}",
                {
                    "id": int(client.id),
                    "nombre": str(client.nombre),
                    "telefono": str(client.telefono or ""),
                },
            )
            self.quote_client_combo.setCurrentIndex(self.quote_client_combo.count() - 1)
            return
        self.quote_client_combo.setCurrentIndex(0)

    def _selected_quote_id(self) -> int | None:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return None
        item = self.quote_table.item(selected_row, 0)
        if item is None:
            return None
        quote_id = item.data(Qt.ItemDataRole.UserRole)
        if quote_id is None:
            return None
        try:
            return int(quote_id)
        except (ValueError, TypeError):
            return None

    def _selected_offline_folio(self) -> str | None:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return None
        item = self.quote_table.item(selected_row, 0)
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return str(data) if data is not None else None

    def _selected_catalog_sku(self) -> str:
        selected_row = self.catalog_table.currentRow()
        if selected_row < 0:
            return ""
        current_row_count = self.catalog_table.rowCount()
        if current_row_count == len(self.catalog_snapshot_rows) and selected_row < len(self.catalog_snapshot_rows):
            return str(self.catalog_snapshot_rows[selected_row].get("sku") or "").strip()
        if current_row_count == len(self.catalog_browser_visible_skus) and selected_row < len(self.catalog_browser_visible_skus):
            return self.catalog_browser_visible_skus[selected_row].strip()
        item = self.catalog_table.item(selected_row, 0)
        if item is None:
            if selected_row < len(self.catalog_snapshot_rows):
                return str(self.catalog_snapshot_rows[selected_row].get("sku") or "").strip()
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or item.text()).strip()

    def _selected_quote_folio(self) -> str:
        selected_row = self.quote_table.currentRow()
        if selected_row < 0:
            return ""
        item = self.quote_table.item(selected_row, 0)
        return item.text().strip() if item is not None else ""

    def _can_operate(self) -> bool:
        if self.offline_mode:
            return False
        return self.current_role in {RolUsuario.ADMIN, RolUsuario.CAJERO}

    def _can_build_cart(self) -> bool:
        """Permite agregar piezas al armado incluso en modo local (sin DB)."""
        if self.offline_mode:
            return True
        return self.current_role in {RolUsuario.ADMIN, RolUsuario.CAJERO}

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    # ------------------------------------------------------------------
    # Impresion de etiquetas desde catalogo
    # ------------------------------------------------------------------

    def _create_modal_dialog(
        self,
        title: str,
        helper_text: str | None = None,
        width: int = 460,
        *,
        expand_to_screen: bool = False,
    ) -> tuple[QDialog, object]:
        from PyQt6.QtWidgets import QApplication
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        if expand_to_screen:
            screen = self.screen() or QApplication.primaryScreen()
            if screen is not None:
                available = screen.availableGeometry()
                dialog.resize(
                    max(width, int(available.width() * 0.94)),
                    int(available.height() * 0.9),
                )
                dialog.setMinimumSize(
                    min(max(width, int(available.width() * 0.82)), available.width()),
                    min(int(available.height() * 0.72), available.height()),
                )
            else:
                dialog.setMinimumWidth(width)
        else:
            dialog.setMinimumWidth(width)
        layout = QVBoxLayout()
        layout.setSpacing(12)
        if helper_text:
            helper = QLabel(helper_text)
            helper.setWordWrap(True)
            helper.setObjectName("subtleLine")
            layout.addWidget(helper)
        dialog.setLayout(layout)
        return dialog, layout

    def _print_satellite_label(
        self,
        image_path: "Path",
        *,
        title: str,
        copies: int,
        parent: "QDialog | None" = None,
        paper_mode: str = "die_cut",
    ) -> bool:
        from pos_uniformes.ui.helpers.label_routing_helper import maybe_route_label_to_satellite
        if maybe_route_label_to_satellite(
            image_path,
            sku=title.replace("Etiqueta ", "", 1),
            copies=copies,
            paper_mode=paper_mode,
            parent=parent or self,
        ):
            return True

        image = QImage(str(image_path))
        if image.isNull():
            raise ValueError(f"No se pudo abrir la imagen de etiqueta:\n{image_path}")
        if sys.platform.startswith("win"):
            from pos_uniformes.ui.helpers.inventory_label_windows_print_helper import (
                print_inventory_label_via_windows,
            )
            # Prioridad 1: config local de impresoras de etiquetas por modo
            # (menú admin). Normal/Split/Continua → una impresora, Label → otra.
            from pos_uniformes.services.label_printer_settings_cache_service import (
                load_label_printer_settings,
                resolve_label_printer_for_mode,
            )
            normal_printer, label_printer = load_label_printer_settings()
            preferred_printer = resolve_label_printer_for_mode(
                paper_mode, normal_printer=normal_printer, label_printer=label_printer
            )
            # Prioridad 2 (sin config local): impresora preferida de la BD.
            if not preferred_printer and not self.offline_mode:
                try:
                    with get_session() as session:
                        from pos_uniformes.services.business_print_settings_service import load_business_print_settings_snapshot
                        preferred_printer = load_business_print_settings_snapshot(session).preferred_printer
                except Exception:
                    preferred_printer = ""
            resolution = print_inventory_label_via_windows(
                image_path,
                sku=title.replace("Etiqueta ", "", 1),
                copies=copies,
                preferred_printer_name=preferred_printer,
                paper_mode=paper_mode,
            )
            if resolution.fallback_used:
                QMessageBox.information(
                    parent or self,
                    "Impresora ajustada",
                    (
                        f'Se envió la etiqueta a "{resolution.printer_name}" '
                        "porque la impresora preferida no estaba disponible en esta PC."
                    ),
                )
            return True
        # Fallback para macOS / Linux (entorno de desarrollo)
        from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
        from PyQt6.QtCore import QMarginsF, QSizeF
        from PyQt6.QtGui import QPageLayout, QPageSize
        from pos_uniformes.ui.helpers.inventory_label_print_helper import build_inventory_label_print_layout
        from pos_uniformes.ui.helpers.qt_image_scale_helper import normalize_printable_image
        image = normalize_printable_image(image)
        print_layout = build_inventory_label_print_layout(image.width(), image.height())
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setFullPage(True)
        printer.setResolution(300)
        printer.setPageOrientation(
            QPageLayout.Orientation.Landscape
            if print_layout.orientation == "landscape"
            else QPageLayout.Orientation.Portrait
        )
        printer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0), QPageLayout.Unit.Millimeter)
        printer.setPageSize(
            QPageSize(
                QSizeF(print_layout.width_mm, print_layout.height_mm),
                QPageSize.Unit.Millimeter,
                "inventory-label",
            )
        )
        print_dialog = QPrintDialog(printer, parent or self)
        print_dialog.setWindowTitle(title)
        return print_dialog.exec() == QDialog.DialogCode.Accepted

    def _print_label_for_guided_selection(self) -> None:
        self._print_label_for_sku(self._gfs.sku)

    def _print_label_for_selected_catalog_row(self) -> None:
        self._print_label_for_sku(self._selected_catalog_sku())

    def _print_label_for_sku(self, sku: str) -> None:
        sku = (sku or "").strip()
        if not sku:
            return
        selected_row = self._find_row_by_sku(sku)
        if selected_row is None:
            return
        self._open_label_dialog_for_row(selected_row)

    def _open_label_dialog_for_row(self, selected_row: dict) -> None:
        if self.offline_mode:
            # Modo offline: renderizar desde cache, sin DB
            # Recopilar siblings del mismo producto para Anterior/Siguiente
            _product_name_off = str(selected_row.get("producto_nombre_base") or selected_row.get("producto_nombre") or "")
            _escuela_off = str(selected_row.get("escuela_nombre") or "")
            _nivel_off = str(selected_row.get("nivel_educativo_nombre") or "")
            offline_siblings = [
                r for r in self.catalog_snapshot_rows
                if str(r.get("producto_nombre_base") or r.get("producto_nombre") or "") == _product_name_off
                and str(r.get("escuela_nombre") or "") == _escuela_off
                and str(r.get("nivel_educativo_nombre") or "") == _nivel_off
            ] or [selected_row]
            _current_sku = str(selected_row["sku"])
            _off_index = next((i for i, r in enumerate(offline_siblings) if str(r["sku"]) == _current_sku), 0)

            def _make_offline_context(row: dict) -> "InventoryLabelContext":
                return InventoryLabelContext(
                    variant_id=0,
                    sku=str(row["sku"]),
                    product_name=str(row.get("producto_nombre_base") or row.get("producto_nombre") or ""),
                    talla=str(row.get("talla") or ""),
                    color=str(row.get("color") or ""),
                    precio_por_defecto=precio_por_defecto_de_fila(row),
                )

            offline_render_state: dict[str, object] = {"row": selected_row}

            def _render_label_offline(mode: str, requested_copies: int, show_price: bool | None = None) -> "object":
                return render_inventory_label_from_cache_row(
                    self._fila_con_multicolor(offline_render_state["row"]),
                    mode=mode, requested_copies=requested_copies, show_price=show_price,
                )

            def _load_context_offline(idx: int) -> "InventoryLabelContext":
                row = offline_siblings[idx] if 0 <= idx < len(offline_siblings) else selected_row
                offline_render_state["row"] = row
                return _make_offline_context(row)

            build_inventory_label_dialog(
                self,
                initial_context=_make_offline_context(selected_row),
                variant_ids=list(range(len(offline_siblings))),
                current_index=_off_index,
                load_context=_load_context_offline,
                render_label=_render_label_offline,
                print_label=lambda image_path, copies, sku_val, parent, mode: self._print_satellite_label(
                    image_path,
                    title=f"Etiqueta {sku_val}",
                    copies=copies,
                    parent=parent,
                    paper_mode=mode,
                ),
            )
            return

        # Modo online: cargar desde DB
        variant_id = int(selected_row["variante_id"])

        # Recopilar todas las variantes del mismo producto para habilitar Anterior/Siguiente
        product_name = str(selected_row.get("producto_nombre_base") or selected_row.get("producto_nombre") or "")
        escuela_nombre = str(selected_row.get("escuela_nombre") or "")
        nivel_nombre = str(selected_row.get("nivel_educativo_nombre") or "")
        sibling_rows = [
            r for r in self.catalog_snapshot_rows
            if str(r.get("producto_nombre_base") or r.get("producto_nombre") or "") == product_name
            and str(r.get("escuela_nombre") or "") == escuela_nombre
            and str(r.get("nivel_educativo_nombre") or "") == nivel_nombre
            and r.get("variante_id") is not None
        ]
        sibling_variant_ids = [int(r["variante_id"]) for r in sibling_rows]
        if variant_id not in sibling_variant_ids:
            sibling_variant_ids = [variant_id]
        current_index = sibling_variant_ids.index(variant_id)

        try:
            with get_session() as session:
                label_context = load_inventory_label_context(session, variant_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error al cargar etiqueta", str(exc))
            return

        render_state = {"variant_id": variant_id}

        def _render_label(mode: str, requested_copies: int, show_price: bool | None = None) -> "object":
            with get_session() as session:
                return render_inventory_label(
                    session,
                    render_state["variant_id"],
                    mode=mode,
                    requested_copies=requested_copies,
                    show_price=show_price,
                )

        def _load_context(vid: int) -> "InventoryLabelContext":
            with get_session() as session:
                ctx = load_inventory_label_context(session, vid)
            render_state["variant_id"] = ctx.variant_id
            return ctx

        build_inventory_label_dialog(
            self,
            initial_context=label_context,
            variant_ids=sibling_variant_ids,
            current_index=current_index,
            load_context=_load_context,
            render_label=_render_label,
            print_label=lambda image_path, copies, sku_val, parent, mode: self._print_satellite_label(
                image_path,
                title=f"Etiqueta {sku_val}",
                copies=copies,
                parent=parent,
                paper_mode=mode,
            ),
        )

    @staticmethod
    def _generate_quote_folio() -> str:
        return f"PRE-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:4].upper()}"


#: La caja del dibujo del producto, y qué tan grande se dibuja dentro. Van
#: juntos para que el producto, el adorno de temporada y la «M» ocupen lo
#: mismo: si cada uno trae su tamaño, al escanear la tarjeta da un brinco.
_HUECO_VISUAL = 148
_DIBUJO_VISUAL = 118
