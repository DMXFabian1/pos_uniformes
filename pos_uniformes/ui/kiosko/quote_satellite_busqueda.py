"""La búsqueda del kiosko: el cuadro «Buscar», sus sugerencias, las tarjetas
por familia con sus tallas, la demanda no atendida y Meilisearch.

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(fase 4 del plan de arquitectura, sección 5), junto con `_MeilisearchWorker`
y `_MeilisearchProgressDialog`, que solo usa esta parte. `QuoteSatelliteWindow`
hereda de `BusquedaDelKioskoMixin`, así que se llaman igual que antes
(`self._run_guided_search()`, etc.) y usan el mismo estado
(`self._selected_search_btn`, `self._demanda_anotada`...). La ventana
re-exporta las dos clases de Meilisearch.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.ui.helpers.flow_layout import FlowLayout
from pos_uniformes.ui.kiosko.quote_satellite_guiado import _DoubleClickButton

# Mismo nombre que la ventana: estos métodos salieron de ahí (2026-11-30).
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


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


class BusquedaDelKioskoMixin:
    """Métodos de la búsqueda de `QuoteSatelliteWindow` (ver el docstring del módulo)."""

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
            logger.debug("Error ignorado en _update_search_suggestions", exc_info=True)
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
            from pos_uniformes.services.kiosko.satellite_identity_service import get_satellite_id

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
            logger.debug("Error ignorado en _anotar_demanda", exc_info=True)
            pass

    def _enter_search_mode(self) -> None:
        self._guided_steps_widget.setVisible(False)
        self._search_results_widget.setVisible(True)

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
