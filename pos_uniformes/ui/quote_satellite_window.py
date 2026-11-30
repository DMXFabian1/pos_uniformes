"""Ventana satelite para gestion dedicada de Presupuestos.

Índice: qué archivo tiene cada parte del kiosko
-----------------------------------------------
`QuoteSatelliteWindow` (este archivo) arma la ventana y conecta las partes:
la barra lateral y las páginas, el arranque y la reconexión con la base, el
latido y los anuncios, la temporada, la consulta por SKU, las etiquetas y el
editor del presupuesto. Lo demás vive en mixins que la ventana hereda, cada uno
en su archivo de `ui/`:

- `quote_satellite_conteos.py`: Conteos (`ConteosDelKioskoMixin`).
- `quote_satellite_catalogo.py`: catálogo, filtros y paginación
  (`CatalogoDelKioskoMixin`).
- `quote_satellite_busqueda.py`: el cuadro «Buscar», sus tarjetas y
  Meilisearch (`BusquedaDelKioskoMixin`).
- `quote_satellite_guiado.py`: el flujo guiado por botones
  (`FlujoGuiadoMixin`).
- `quote_satellite_presupuestos.py`: los presupuestos guardados y el
  tarifario (`PresupuestosGuardadosMixin`).
- `quote_satellite_carrito.py`: el carrito (`CarritoDelKioskoMixin`).
- `quote_satellite_libreta.py`: la Libreta (`LibretaDelKioskoMixin`).

Todos comparten `self`: un método de un mixin puede llamar a otro de la
ventana o de otro mixin como si estuviera aquí. Por eso dos partes no deben
definir un método con el mismo nombre (el primero en la lista de la clase
taparía al otro). Para encontrar dónde está un método, buscar `def <nombre>`
en `ui/quote_satellite_*.py`.
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import InvalidOperation
import sys
from pathlib import Path
from uuid import uuid4
import webbrowser

from PyQt6.QtCore import QDate, QSize, QStringListModel, QTimer, Qt, pyqtSignal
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
from pos_uniformes.services.offline_quote_storage_service import save_offline_quote
from pos_uniformes.services.quote_client_creation_feedback_service import build_quote_client_created_feedback
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget
from pos_uniformes.services.quote_detail_service import QuoteDetailSnapshot
from pos_uniformes.services.quote_editor_service import QuoteSavePayload, save_quote_from_editor
from pos_uniformes.services.quote_kiosk_lookup_service import QuoteKioskLookupSnapshot, load_quote_kiosk_lookup_snapshot
from pos_uniformes.services.sale_selected_client_service import find_active_sale_client_by_code
from pos_uniformes.ui.helpers.date_field_helper import configure_friendly_date_edit
from pos_uniformes.ui.helpers.flow_layout import FlowLayout
from pos_uniformes.ui.helpers.quote_cart_view_helper import build_quote_cart_view
from pos_uniformes.ui.helpers.quote_feedback_helper import build_quote_guard_feedback
from pos_uniformes.ui.helpers.quote_scanned_client_helper import build_quote_scanned_client_ui_state
from pos_uniformes.ui.helpers.quote_sports_uniform_helper import build_quote_presupuesto_inputs
from pos_uniformes.ui.helpers.quote_guided_catalog_helper import build_favorites_catalog_view
from pos_uniformes.ui.helpers.quote_kiosk_lookup_helper import (
    build_empty_quote_kiosk_lookup_view,
    build_error_quote_kiosk_lookup_view,
    build_quote_kiosk_lookup_view,
    build_quote_kiosk_recent_scan_rows,
    push_quote_kiosk_recent_scan,
)
from pos_uniformes.ui.helpers.quote_satellite_filter_helper import build_quote_satellite_action_state
from pos_uniformes.ui.styles.satellite_styles import build_satellite_stylesheet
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
from pos_uniformes.ui.quote_satellite_carrito import (  # noqa: F401  (movidos 2026-11-30)
    CarritoDelKioskoMixin,
    _DoubleClickFrame,
)
from pos_uniformes.ui.quote_satellite_presupuestos import PresupuestosGuardadosMixin  # (movidos 2026-11-30)
from pos_uniformes.ui.quote_satellite_guiado import (  # noqa: F401  (movidos 2026-11-30)
    _GUIDED_MODELS_PER_PAGE,
    _GUIDED_SCHOOLS_PER_PAGE,
    FlujoGuiadoMixin,
    GuidedFlowState,
    _DoubleClickButton,
    _paginate,
)
from pos_uniformes.ui.quote_satellite_busqueda import (  # noqa: F401  (movidos 2026-11-30)
    BusquedaDelKioskoMixin,
    _MeilisearchProgressDialog,
    _MeilisearchWorker,
)
from pos_uniformes.ui.quote_satellite_catalogo import (  # noqa: F401  (movidos 2026-11-30)
    SATELLITE_CATALOG_PAGE_SIZE,
    CatalogoDelKioskoMixin,
)
from pos_uniformes.ui.quote_satellite_conteos import (  # noqa: F401  (movidos 2026-11-30)
    _COLOR_SEMAFORO,
    ConteosDelKioskoMixin,
)

logger = logging.getLogger(__name__)


def _fecha_iso(valor) -> datetime | None:
    """Lee un ISO guardado en disco. None si no se puede."""
    try:
        return datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None

SATELLITE_SEARCH_DEBOUNCE_MS = 300
SATELLITE_QUOTE_VALIDITY_DAYS = 7

try:
    from PyQt6.QtWidgets import QScroller as _QScroller
    _SCROLLER_GESTURE = _QScroller.ScrollerGestureType.LeftMouseButtonGesture
    _TOUCH_SCROLL_AVAILABLE = True
except Exception:
    _TOUCH_SCROLL_AVAILABLE = False


class QuoteSatelliteWindow(
    ConteosDelKioskoMixin,
    CatalogoDelKioskoMixin,
    BusquedaDelKioskoMixin,
    FlujoGuiadoMixin,
    PresupuestosGuardadosMixin,
    CarritoDelKioskoMixin,
    LibretaDelKioskoMixin,
    QMainWindow,
):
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
            logger.debug("Error ignorado en _advertir_impresora_tickets_sin_elegir", exc_info=True)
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
            logger.debug("Error ignorado en _limpiar_trabajos_viejos", exc_info=True)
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
                logger.debug("Error ignorado en _on_trabajo_event", exc_info=True)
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
                    logger.debug("Error ignorado en closeEvent", exc_info=True)
                    pass
        for attr in ("_camera_wall_dialog", "_camera_playback_dialog"):
            camaras = getattr(self, attr, None)
            if camaras is not None:
                try:
                    camaras.close()
                except Exception:  # noqa: BLE001
                    logger.debug("Error ignorado en closeEvent", exc_info=True)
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
            logger.debug("Error ignorado en marcar_sin_conexion", exc_info=True)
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
                            logger.debug("Error ignorado en _worker", exc_info=True)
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
            logger.debug("Error ignorado en _on_db_refresh_ready", exc_info=True)
            pass
        if links is not None:
            self._school_links = links
            try:
                save_school_links_cache(links)
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en _on_db_refresh_ready", exc_info=True)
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
            logger.debug("Error ignorado en _marca_de_temporada", exc_info=True)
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
                logger.debug("Error ignorado en releer", exc_info=True)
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
            logger.debug("Error ignorado en _scrollable", exc_info=True)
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

    def _build_kiosk_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_conteo_banner())
        layout.addWidget(self._build_kiosk_panel(), 1)
        page.setLayout(layout)
        return page

    def _build_quote_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self._build_editor_panel(), 1)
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
                        logger.debug("Error ignorado en eventFilter", exc_info=True)
                        pass
                    # Y la del dueño: 5 min sin tocar cierran su sesión.
                    try:
                        cierre = getattr(self._owner, "_cierre_dueno", None)
                        if cierre is not None:
                            cierre.notar_actividad()
                    except Exception:  # noqa: BLE001
                        logger.debug("Error ignorado en eventFilter", exc_info=True)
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
            logger.debug("Error ignorado en _load_catalog_from_disk_cache", exc_info=True)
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
            logger.debug("Error ignorado en _refresh_catalog_snapshot", exc_info=True)
            pass
        try:
            self._school_links = list_all_active_links(session)
            save_school_links_cache(self._school_links)
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _refresh_catalog_snapshot", exc_info=True)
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

    # ── Búsqueda rápida Meilisearch ─────────────────────────────────────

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
            logger.debug("Error ignorado en _quien_esta_atendiendo", exc_info=True)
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
                logger.debug("Error ignorado en _worker", exc_info=True)
                pass

        threading.Thread(target=_worker, daemon=True, name="anuncio-acuse").start()

    @staticmethod
    def _tema_de_hoy():
        """El tema de la temporada, o None (= Maximoda) si algo truena."""
        try:
            from pos_uniformes.services.temporada_service import tema_activo

            return tema_activo()
        except Exception:  # noqa: BLE001 — un adorno no puede impedir que abra
            logger.debug("Error ignorado en _tema_de_hoy", exc_info=True)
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
            logger.debug("Error ignorado en releer_temporada", exc_info=True)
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
                    logger.debug("Error ignorado en _repintar_si_cambio_la_temporada", exc_info=True)
                    pass
        try:
            from pos_uniformes.services.temporada_service import anotar

            anotar("aplicada", temporada=nombre or "Maximoda")
        except Exception:  # noqa: BLE001 — anotar no vale un error
            logger.debug("Error ignorado en _repintar_si_cambio_la_temporada", exc_info=True)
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
                logger.debug("Error ignorado en _worker", exc_info=True)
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
            logger.debug("Error ignorado en _reload_school_links", exc_info=True)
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

    def _handle_recent_scan_selection(self) -> None:
        selected_row = self.kiosk_recent_table.currentRow()
        if selected_row < 0 or selected_row >= len(self.lookup_history):
            return
        snapshot = self.lookup_history[selected_row]
        self.lookup_snapshot = snapshot
        self._apply_lookup_view(build_quote_kiosk_lookup_view(snapshot))
        self._apply_action_state()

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

    # ── Tarifario por escuela ──────────────────────────────────────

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
