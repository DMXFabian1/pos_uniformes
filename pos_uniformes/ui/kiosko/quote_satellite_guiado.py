"""El flujo guiado del kiosko: elegir nivel, escuela, género, prenda, modelo
y talla con botones, hasta agregar la pieza al presupuesto.

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(fase 4 del plan de arquitectura, sección 4), junto con lo que solo usa este
flujo a nivel de módulo (`GuidedFlowState`, `_paginate`, cuántas escuelas y
modelos van por página) y `_DoubleClickButton`, que también usa la búsqueda.
`QuoteSatelliteWindow` hereda de `FlujoGuiadoMixin`, así que se llaman igual
que antes (`self._refresh_guided_browser()`, etc.) y usan el mismo estado
(`self._gfs`, `self.guided_*`...). La ventana re-exporta estos nombres.

Para las pruebas: lo que aquí se usa de `QMessageBox` y de los helpers se
parcha en ESTE módulo (`pos_uniformes.ui.kiosko.quote_satellite_guiado`), no en la
ventana.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.ui.helpers.flow_layout import FlowLayout
from pos_uniformes.ui.helpers.quote_guided_catalog_helper import build_guided_catalog_view
from pos_uniformes.ui.helpers.satelite_pantalla_helper import (
    _catalog_row_icon,
    _clear_layout,
    _level_icon,
    _scaled_asset_pixmap,
)
from pos_uniformes.ui.helpers.satelite_textos_helper import (
    _guided_display_color_label,
    _guided_segment_label,
)


class _DoubleClickButton(QPushButton):
    """QPushButton que emite una señal dedicada al hacer doble clic."""

    from PyQt6.QtCore import pyqtSignal as _pyqtSignal
    double_clicked = _pyqtSignal()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)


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

    def elegir(self, paso: str, valor: str) -> None:
        """Guarda lo que se tocó en un paso y borra lo que dependía de él.

        Qué se borra con cada paso vive en `_AL_ELEGIR`, en un solo lugar
        (antes estaba repetido en cada botón). No es una cadena lineal: el
        nivel no borra el género, y el género no borra la escuela.
        """
        borra = _AL_ELEGIR[paso]
        setattr(self, paso, valor)
        for campo in borra:
            setattr(self, campo, _VACIO.get(campo, ""))


# Al elegir un paso del flujo guiado, qué otros pasos se borran (2026-12-01;
# es exactamente lo que hacía cada botón por su cuenta).
_AL_ELEGIR: dict[str, tuple[str, ...]] = {
    "level": ("school", "profile", "product_key", "sku"),
    "school": ("profile", "product_key", "sku"),
    "gender": ("profile", "piece", "product_key", "sku"),
    "profile": ("product_key", "sku"),
    "bucket": ("piece", "product_key", "sku"),
    "piece": ("product_key", "sku"),
    "product_key": ("sku",),
}
# Valor de «sin elegir» de cada campo que no es la cadena vacía.
_VACIO = {"profile": "TODOS"}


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


class FlujoGuiadoMixin:
    """Métodos del flujo guiado de `QuoteSatelliteWindow` (ver el docstring del módulo)."""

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

        self._build_guided_route_step(steps_layout)
        self._build_guided_level_step(steps_layout)
        self._build_guided_school_step(steps_layout)
        self._build_guided_gender_step(steps_layout)
        self._build_guided_profile_step(steps_layout)
        self._build_guided_bucket_step(steps_layout)
        self._build_guided_piece_step(steps_layout)
        self._build_guided_products_step(steps_layout)

        # Footer removido (2026-07-11): "Limpiar pasos" y "Piezas generales" ya
        # no se usan — la ruta se elige en el paso 1 y la navegación de escuelas
        # ahora es por páginas (paso 3). Los botones siguen creados por si se
        # retoman, pero no se muestran.

        steps_box.setLayout(steps_layout)
        return steps_box

    def _build_guided_route_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 1: la ruta (escuela, básicos o ropa) y la cuadrícula de Ropa. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_level_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 2: el nivel. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_school_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 3: la escuela, con su paginador. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_gender_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 4: el tipo de uniforme. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_profile_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 5a: el perfil oficial. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_bucket_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 5b: el grupo (básicos o extras). Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_piece_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 6: el tipo de pieza. Parte de `_build_guided_steps_card` (2026-12-01)."""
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

    def _build_guided_products_step(self, steps_layout: QVBoxLayout) -> None:
        """Paso 7: los modelos sugeridos, con su paginador. Parte de `_build_guided_steps_card` (2026-12-01)."""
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
        self._gfs.elegir("level", level_name)
        self._refresh_guided_browser()

    def _handle_guided_school_selected(self, school_name: str) -> None:
        self._gfs.elegir("school", school_name)
        self._refresh_guided_browser()

    def _handle_guided_gender_selected(self, gender_key: str) -> None:
        self._gfs.elegir("gender", gender_key)
        self._refresh_guided_browser()

    def _handle_guided_profile_selected(self, profile_key: str) -> None:
        self._gfs.elegir("profile", profile_key)
        self._refresh_guided_browser()

    def _handle_guided_bucket_selected(self, bucket_key: str) -> None:
        self._gfs.elegir("bucket", bucket_key)
        self._refresh_guided_browser()

    def _handle_guided_piece_selected(self, piece_key: str) -> None:
        self._gfs.elegir("piece", piece_key)
        self._refresh_guided_browser()

    def _handle_guided_product_selected(self, product_key: str) -> None:
        self._gfs.elegir("product_key", product_key)
        self._refresh_guided_browser()

    def _handle_guided_variant_selected(self, sku: str) -> None:
        self._gfs.sku = sku
        row = self._find_row_by_sku(sku)
        self._apply_guided_detail(row)
        self._refresh_guided_product_checks()
        self._refresh_guided_variant_checks()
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
        opciones = tuple(options)
        vigentes = self._guided_botones_vigentes(layout, opciones)
        if vigentes is not None:
            for key, button in vigentes.items():
                button.setChecked(selected_key == key)
            return vigentes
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
        self._guided_recuerda_botones(layout, opciones, buttons)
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
        opciones = tuple(options)
        vigentes = self._guided_botones_vigentes(self.guided_piece_groups_layout, opciones)
        if vigentes is not None:
            for key, button in vigentes.items():
                button.setChecked(self._gfs.piece == key)
            return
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
        self._guided_recuerda_botones(self.guided_piece_groups_layout, opciones, self.guided_piece_buttons)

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

    def _guided_botones_vigentes(self, layout, opciones) -> dict | None:
        """Si `layout` ya muestra exactamente estas opciones, regresa sus botones.

        Así un toque que solo cambia la selección no destruye y vuelve a crear
        los mismos botones: basta con marcar el elegido. Cuenta en la PC de la
        tienda, que es lenta (2026-12-01)."""
        firmas = self.__dict__.setdefault("_guided_firmas", {})
        anterior = firmas.get(id(layout))
        if anterior is not None and anterior[0] == opciones:
            return anterior[1]
        return None

    def _guided_recuerda_botones(self, layout, opciones, botones: dict) -> None:
        self.__dict__.setdefault("_guided_firmas", {})[id(layout)] = (opciones, botones)

    def _rebuild_guided_option_grid(self, *, layout: QGridLayout, options, selected_key: str, click_handler, icon_builder=None):
        opciones = tuple(options)
        vigentes = self._guided_botones_vigentes(layout, opciones)
        if vigentes is not None:
            for key, button in vigentes.items():
                button.setChecked(selected_key == key)
            return vigentes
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
        self._guided_recuerda_botones(layout, opciones, buttons)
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
