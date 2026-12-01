"""Stylesheet principal de la ventana."""

from __future__ import annotations

import logging

from pos_uniformes.ui.styles.main_window_control_styles import (
    build_main_window_control_styles,
)
from pos_uniformes.ui.styles.main_window_hero_cashier_styles import (
    build_main_window_hero_cashier_styles,
)
from pos_uniformes.ui.styles.main_window_inventory_analytics_styles import (
    build_main_window_inventory_analytics_styles,
)

logger = logging.getLogger(__name__)


def build_main_window_stylesheet(tema=None) -> str:
    """La hoja del POS. Con `tema` (un `temporada_service.Tema`), el
    encabezado y la pestaña marcada se visten de la temporada, igual que el
    kiosko; sin él, los colores de fábrica.
    """
    hoja = "\n".join(
        [
            _build_main_window_shell_styles(),
            build_main_window_hero_cashier_styles(),
            build_main_window_inventory_analytics_styles(),
            build_main_window_control_styles(),
        ]
    )
    return _vestir_hoja(hoja, tema)


def tema_de_hoy():
    """El tema de la temporada, o None (colores de fábrica) si algo truena.

    Es el mismo que viste el kiosko (`quote_satellite_window._tema_de_hoy`),
    para que el POS y el kiosko se vean de la misma familia el mismo día.
    """
    try:
        from pos_uniformes.services.calendario.temporada_service import tema_activo

        return tema_activo()
    except Exception:  # noqa: BLE001 — un adorno no puede impedir que abra
        logger.debug("Error ignorado en tema_de_hoy", exc_info=True)
        return None


#: Lo que la temporada puede cambiar, como en el kiosko: el degradado del
#: encabezado y la pestaña marcada (señalización, no acción). Los botones de
#: acción, peligro y campos conservan su color: un botón que un día sale
#: verde deja de decir lo mismo (Daniel, 2026-10-10).
_DEGRADADO_FABRICA = "stop:0 #6b1f3a, stop:0.6 #a84f2d, stop:1 #c96a35"
_PESTANA_FABRICA = "QTabBar::tab:selected {\n                background: #6b1f3a;"


def _vestir_hoja(hoja: str, tema) -> str:
    if tema is None:
        return hoja
    barra = getattr(tema, "color_barra", "") or ""
    claro = getattr(tema, "color_barra_claro", "") or ""
    oscuro = getattr(tema, "color_barra_oscuro", "") or ""
    if not (barra and claro and oscuro):
        return hoja
    hoja = hoja.replace(
        _DEGRADADO_FABRICA,
        f"stop:0 {oscuro}, stop:0.6 {barra}, stop:1 {claro}",
    )
    return hoja.replace(
        _PESTANA_FABRICA,
        f"QTabBar::tab:selected {{\n                background: {barra};",
    )


def _build_main_window_shell_styles() -> str:
    return """
            QMainWindow, QWidget {
                background: #f3efe8;
                color: #1f1f1b;
                font-family: "Avenir Next", "Helvetica Neue", sans-serif;
                font-size: 14px;
            }
            /* Las etiquetas toman el fondo de su tarjeta, como en el kiosko:
               sin esto, cada texto dibujaba un recuadro gris (2026-12-01). */
            QLabel {
                background: transparent;
            }
            QTabWidget::pane {
                border: 1px solid #ddd4c8;
                border-radius: 18px;
                background: #faf9f5;
                top: -1px;
                padding: 10px;
            }
            QTabBar::tab {
                background: transparent;
                color: #6d665e;
                padding: 10px 16px;
                margin-right: 6px;
                border-radius: 12px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background: #6b1f3a;
                color: #f7f1e8;
            }
            /* Los avisos del sistema como parte del programa (2026-11-06). */
            QMessageBox { background: #f3efe8; }
            /* Sin min-width en QLabel: el ícono también es QLabel y medía 320 px
               (2026-11-07). El resto lo pone ui/helpers/avisos_bonitos.py. */
            QMessageBox QLabel { color: #1f1f1b; }
            QMessageBox QPushButton { min-width: 120px; min-height: 36px; }
            QTabBar::tab:hover:!selected {
                background: #f0ebe4;
                color: #4a3728;
            }
            #statusLine, #subtleLine, #analyticsLine {
                background: #f5f0ea;
                border: 1px solid #d8cfc3;
                border-radius: 12px;
                padding: 6px 10px;
            }
            #catalogSpotlightCard, #catalogFiltersCard, #catalogStatusStrip {
                background: #fdfcf9;
                border: 1px solid #ddd4c8;
                border-radius: 16px;
                padding: 10px 12px;
            }
            #catalogSpotlightCard {
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 1, y2: 1,
                    stop: 0 #fdfcf9,
                    stop: 1 #f5ede5
                );
                border: 1px solid #ddd4c8;
            }
            #catalogStatusStrip {
                background: #faf6f2;
            }
            #catalogSectionTitle {
                background: transparent;
                border: none;
                padding: 0;
                color: #5a3224;
                font-size: 14px;
                font-weight: 800;
            }
            #catalogSectionHint {
                background: transparent;
                border: none;
                padding: 0;
                color: #786d62;
                font-size: 11px;
                line-height: 1.35em;
            }
            #catalogSectionCaption {
                background: transparent;
                border: none;
                padding: 0;
                color: #8a4b2f;
                font-size: 11px;
                font-weight: 800;
                text-transform: uppercase;
                letter-spacing: 0.08em;
            }
            #catalogSelectionLine {
                background: rgba(245, 240, 234, 0.9);
                border: 1px solid #ddd4c8;
                border-radius: 14px;
                padding: 6px 10px;
                color: #4a3728;
                font-weight: 700;
            }
            #catalogSummaryLine {
                background: #f0ebe4;
                border: 1px solid #c9b5a5;
                border-radius: 14px;
                padding: 6px 10px;
                color: #4a3020;
                font-weight: 800;
            }
            #catalogPagerLine, #catalogSupportLine {
                background: #f5f0ea;
                border: 1px solid #d8cfc3;
                border-radius: 12px;
                padding: 5px 9px;
            }
            #catalogPagerLine {
                color: #5f504a;
                font-weight: 700;
            }
            #catalogSupportLine {
                color: #6a5a50;
            }
            #templatePreviewLabel {
                background: transparent;
                border: none;
                padding: 0;
                color: #4a433d;
                font-size: 12px;
                line-height: 1.35em;
            }
            #liveNameCaption {
                background: transparent;
                border: none;
                padding: 0;
                color: #7e3a22;
                font-size: 11px;
                font-weight: 800;
                text-transform: uppercase;
                letter-spacing: 0.08em;
            }
            #liveNameValue {
                background: transparent;
                border: none;
                padding: 0;
                color: #4a362c;
                font-size: 22px;
                font-weight: 900;
                line-height: 1.15em;
            }
            #liveNameHint {
                background: transparent;
                border: none;
                padding: 0;
                color: #7a7067;
                font-size: 12px;
                font-weight: 600;
            }
            #chipButton {
                background: #f0ebe4;
                color: #514030;
                border: 1px solid #d8c9b8;
                border-radius: 999px;
                padding: 6px 10px;
                font-size: 12px;
                font-weight: 700;
            }
            #chipButton:hover {
                background: #e8dfd8;
                border-color: #c9b5a5;
                color: #4a3020;
            }
            #chipButton[active="true"] {
                background: #a84f2d;
                color: #f9f4ea;
                border-color: #8a4326;
            }
            #stepButton {
                background: #f0ebe4;
                color: #514030;
                border: 1px solid #d8c9b8;
                border-radius: 999px;
                padding: 7px 12px;
                font-size: 12px;
                font-weight: 800;
            }
            #stepButton[active="true"] {
                background: #a84f2d;
                color: #f7f1e8;
                border-color: #8a4326;
            }
            #stepButton:hover {
                background: #e8dfd8;
                color: #4a3020;
                border-color: #c9b5a5;
            }
            #analyticsLine {
                background: #f0ebe4;
                color: #514030;
            }
            #readOnlyField {
                background: #f5f0ea;
                color: #5a4a3f;
                border: 1px solid #d8cfc3;
                border-radius: 12px;
                padding: 9px 12px;
                font-weight: 700;
            }
            #settingsLaunchCard {
                background: #fdfaf6;
                border: 1px solid #ddd0c0;
                border-radius: 18px;
            }
            /* Los módulos de Configuración como los botones del menú del
               kiosko: crema, letra terracota, el color fuerte al pasar. */
            QPushButton#settingsLaunchButton {
                background: #fffaf5;
                color: #73341c;
                border: 1px solid #ddd0c0;
                border-radius: 14px;
                padding: 14px 16px;
                text-align: left;
                font-size: 15px;
                font-weight: 800;
            }
            QPushButton#settingsLaunchButton:hover {
                background: #f4d4bb;
                color: #73341c;
                border-color: #d3bca8;
            }
            /* Tarjetas con título como las del kiosko (2026-12-01). */
            QGroupBox, #infoCard {
                background: #fbf8f2;
                border: 1px solid #ddd0c0;
                border-radius: 16px;
                margin-top: 12px;
                padding-top: 12px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 16px;
                padding: 0 6px;
                color: #87492c;
            }
            #kpiCard {
                background: #fdfaf6;
                border: 1px solid #ddd0c0;
                border-radius: 20px;
            }
            #kpiCard[tone="positive"] {
                background: #eef8f2;
                border: 1px solid #c9dfd2;
            }
            #kpiCard[tone="warning"] {
                background: #fff9ec;
                border: 1px solid #ead7a8;
            }
            #kpiCard[tone="danger"] {
                background: #fff4f1;
                border: 1px solid #e3c0b8;
            }
            #kpiCard[tone="neutral"], #kpiCard[tone="muted"] {
                background: #fdfaf6;
                border: 1px solid #ddd0c0;
            }
            #kpiTitle {
                color: #7a6d60;
                font-size: 12px;
                text-transform: uppercase;
                letter-spacing: 0.06em;
                font-weight: 700;
            }
            #kpiValue {
                color: #7b2d14;
                font-size: 30px;
                font-weight: 800;
            }
            #kpiSubtitle {
                color: #8a7a6a;
                font-size: 12px;
            }
            #kpiSubtitle[tone="positive"] {
                color: #245241;
            }
            #kpiSubtitle[tone="warning"] {
                color: #8a5a00;
            }
            #kpiSubtitle[tone="danger"] {
                color: #9a2f22;
            }
            """
