"""Estilos visuales de la ventana satélite de presupuestos."""

from __future__ import annotations

from pos_uniformes.ui.styles.interactive_hover_styles import (
    build_button_hover_styles,
    build_combo_popup_hover_styles,
)


def build_satellite_stylesheet(tema=None) -> str:
    """La hoja del kiosko, vestida con el tema de la temporada.

    `tema` es un `temporada_service.Tema`; sin él, Maximoda (la terracota de
    siempre, pixel por pixel). Lo que cambia de color es la **ambientación**:
    el degradado del encabezado, la pestaña y el botón de navegación
    marcados, el filo de la tarjeta del producto y las tarjetas destacadas de
    la Libreta. Lo que NO cambia es lo funcional: botones de acción, peligro,
    deshabilitados, campos. Un botón rojo que un día sale verde deja de
    decir «cuidado» (Daniel, 2026-10-10: misma interfaz, diferente
    ambientación).
    """
    combo_popup = build_combo_popup_hover_styles(
        popup_background="#fffdf8",
        popup_color="#1f1f1b",
        popup_border="#d8cfc3",
        selected_background="#f4d4bb",
        selected_color="#73341c",
        hover_background="#a9c1d6",
        hover_color="#0f2940",
        selected_hover_background="#98b4cd",
        selected_hover_color="#0b2237",
    )
    button_hover = "\n".join((
        build_button_hover_styles(
            selector="QPushButton#primaryButton",
            hover_background="#bb613c",
            hover_color="#f9f4ea",
        ),
        build_button_hover_styles(
            selector="QPushButton#secondaryButton",
            hover_background="#e6dccd",
            hover_color="#2c2a27",
            hover_border="#d6ccbe",
        ),
        build_button_hover_styles(
            selector="QPushButton#ghostButton",
            hover_background="#e6dccd",
            hover_color="#2c2a27",
            hover_border="#d6ccbe",
        ),
        build_button_hover_styles(
            selector="QPushButton#dangerButton",
            hover_background="#ecd1ca",
            hover_color="#7e2f1f",
            hover_border="#d9b4ab",
        ),
        build_button_hover_styles(
            selector="QPushButton#navButton",
            hover_background="#e6dccd",
            hover_color="#2c2a27",
            hover_border="#d6ccbe",
        ),
        build_button_hover_styles(
            selector="QPushButton#guidedChoiceButton",
            hover_background="#e6dccd",
            hover_color="#2c2a27",
            hover_border="#d6ccbe",
        ),
        build_button_hover_styles(
            selector="QPushButton#guidedProductButton",
            hover_background="#e6dccd",
            hover_color="#2c2a27",
            hover_border="#d6ccbe",
        ),
        build_button_hover_styles(
            selector="QPushButton#sidebarItemRemoveButton",
            hover_background="#ead8c9",
            hover_color="#73341c",
            hover_border="#d3bca8",
        ),
        build_button_hover_styles(
            selector="QPushButton#addToCartButton",
            hover_background="#c96a35",
            hover_color="#fff8f0",
        ),
    ))

    hoja = "\n".join([
        _BASE_STYLES,
        combo_popup,
        _COMPONENT_STYLES,
        button_hover,
    ])
    return _vestir_hoja(hoja, tema)


#: Los colores de fábrica que la temporada puede cambiar. Son los del
#: degradado terracota del encabezado y de los acentos de navegación.
_BARRA_OSCURO, _BARRA, _BARRA_CLARO = "#6f331d", "#a84f2d", "#c96a35"
_NAV_MARCADO, _NAV_MARCADO_BORDE = "#87492c", "#8a4326"


def _vestir_hoja(hoja: str, tema) -> str:
    """Cambia SOLO los colores de ambientación por los del tema.

    Se hace por reemplazo de los tonos de fábrica y no con una plantilla
    porque la hoja es un bloque de 800 líneas con llaves por todos lados: una
    f-string la volvería ilegible. El precio es que `#a84f2d` aparece también
    en un par de botones de acento (agregar al carrito, precio del kiosko), y
    esos acompañan al encabezado a propósito: son el mismo color de marca.
    Los botones funcionales usan otros tonos (#87492c, #b65246…) y no se tocan,
    salvo el de navegación marcado, que es señalización del menú, no acción.
    """
    if tema is None:
        return hoja
    barra = getattr(tema, "color_barra", "") or _BARRA
    claro = getattr(tema, "color_barra_claro", "") or _BARRA_CLARO
    oscuro = getattr(tema, "color_barra_oscuro", "") or _BARRA_OSCURO
    if (barra, claro, oscuro) == (_BARRA, _BARRA_CLARO, _BARRA_OSCURO):
        return hoja
    hoja = hoja.replace(_BARRA_OSCURO, oscuro).replace(_BARRA_CLARO, claro)
    hoja = hoja.replace(_BARRA, barra)
    hoja = hoja.replace(
        f"QPushButton#navButton:checked {{\n    background: {_NAV_MARCADO};",
        f"QPushButton#navButton:checked {{\n    background: {barra};",
    )
    return hoja.replace(f"border-color: {_NAV_MARCADO_BORDE};", f"border-color: {oscuro};")


_BASE_STYLES = """
QMainWindow {
    background: #f3efe8;
    color: #1f1c19;
    font-family: "Avenir Next", "Helvetica Neue", sans-serif;
    font-size: 14px;
}
QPushButton#exitButton {
    background: transparent;
    color: rgba(255, 255, 255, 0.55);
    border: 1px solid rgba(255, 255, 255, 0.25);
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12px;
}
QPushButton#exitButton:hover {
    background: rgba(255, 255, 255, 0.12);
    color: rgba(255, 255, 255, 0.85);
    border-color: rgba(255, 255, 255, 0.45);
}
QFrame#offlineBanner {
    background: #f5c842;
    border-radius: 8px;
}
QLabel#offlineBannerText {
    background: transparent;
    color: #3d2600;
    font-size: 13px;
    font-weight: 600;
    padding: 2px 0;
}
QPushButton#reconnectButton {
    background: #3d2600;
    color: #fff7dc;
    border: none;
    border-radius: 10px;
    padding: 8px 18px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#reconnectButton:pressed {
    background: #5c3b06;
}
QPushButton#reconnectButton:disabled {
    background: #8a6a2c;
    color: #f3e4b8;
}
QGroupBox {
    border: 1px solid #ddd0c0;
    border-radius: 16px;
    margin-top: 10px;
    padding-top: 6px;
    background: #fbf8f2;
    font-weight: 700;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #87492c;
}
/* Colores base explícitos: sin esto, en modo oscuro del sistema (macOS o
   Windows) los textos heredan blanco sobre las tarjetas crema y se pierden. */
QDialog {
    background: #f4ede2;
}
QLabel {
    color: #2c2a27;
    background: transparent;
}
QCheckBox, QRadioButton {
    color: #2c2a27;
}
QTabWidget::pane {
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    background: #f4ede2;
}
QTabBar::tab {
    background: #f8f2e9;
    color: #73341c;
    font-weight: 700;
    padding: 8px 18px;
    border: 1px solid #ddd0c0;
    border-bottom: none;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: #a84f2d;
    color: #f9f4ea;
}
QFrame#guidedStepsCard {
    border: 1px solid #ddd0c0;
    border-radius: 20px;
    background: #fdfaf6;
}
QFrame#satHeaderCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #6f331d, stop:0.55 #a84f2d, stop:1 #c96a35);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 18px;
}
QFrame#satTotalsCard {
    background: #fbf8f2;
    border: 1px solid #ddd0c0;
    border-radius: 18px;
}
QFrame#satSidebarCard {
    background: #fbf8f2;
    border: 1px solid #ddd0c0;
    border-radius: 22px;
}
QFrame#satSidebarItemCard {
    background: #f8f2e9;
    border: 1px solid #e3d8ca;
    border-radius: 16px;
}
QLabel#satTitle {
    font-size: 20px;
    font-weight: 800;
    color: #f9f4ea;
}
QLabel#satMeta {
    color: #f6ddca;
    font-size: 12px;
}
QLabel#satFieldLabel {
    color: #7a6d60;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.4px;
    text-transform: uppercase;
}
QLabel#satPager {
    background: #f5f8fa;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    padding: 5px 9px;
    color: #5f6870;
    font-size: 13px;
    font-weight: 800;
}
QLabel#quoteActionHint {
    color: #7a6f64;
    font-size: 12px;
    padding: 2px 0px;
}
/* Nota sobre fondo CLARO (diálogos). `satStatus` es su gemelo para la barra
   oscura del kiosko y su color crema se vuelve invisible aquí: el 2026-10-07
   el resumen de impresoras salió en blanco sobre blanco y solo se vio el
   emoji, porque los emoji se pintan a color y no con el color del texto. */
QLabel#satNota {
    background: rgba(44, 42, 39, 0.05);
    border: 1px solid rgba(44, 42, 39, 0.12);
    border-radius: 14px;
    padding: 8px 12px;
    color: #2c2a27;
    font-weight: 700;
}
QLabel#satStatus {
    background: rgba(249, 244, 234, 0.09);
    border: 1px solid rgba(249, 244, 234, 0.14);
    border-radius: 14px;
    padding: 8px 12px;
    color: #f9f4ea;
    font-weight: 700;
}
QLabel#satTotal {
    font-size: 28px;
    font-weight: 900;
    color: #87492c;
}
QLabel#satSummary {
    color: #304d60;
    background: #f2ece3;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    padding: 10px 12px;
}
QLabel#satSidebarTitle {
    font-size: 15px;
    font-weight: 900;
    color: #87492c;
}
QLabel#satSidebarTotal {
    font-size: 28px;
    font-weight: 900;
    color: #87492c;
}
QLabel#satSidebarSummary {
    color: #66717b;
    background: #f1ebe2;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    padding: 10px 12px;
}
QLabel#satSidebarSectionMeta {
    color: #7a6d60;
    font-size: 12px;
    font-weight: 700;
}
QLabel#satSidebarItemQty {
    background: #e6dccd;
    color: #654e3d;
    border-radius: 10px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 900;
}
QLabel#satSidebarItemName {
    color: #2f2a24;
    font-size: 13px;
    font-weight: 800;
}
QLabel#satSidebarItemMeta {
    color: #6f665d;
    font-size: 12px;
}
QLabel#satSidebarItemEmpty {
    color: #6f665d;
    background: #f3ece3;
    border: 1px dashed #dacdbf;
    border-radius: 14px;
    padding: 12px;
}
QScrollArea#satSidebarItemsScroll,
QWidget#satSidebarItemsViewport,
QWidget#satSidebarItemsContent {
    background: transparent;
    border: none;
}
/* ── Kiosko ─────────────────────────────────────────────────── */
QFrame#satScanCard {
    background: #fffdf8;
    border: 1px solid #d5c9b9;
    border-radius: 18px;
}
QLabel#satKioskScanLabel {
    color: #9a8478;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
}
QFrame#satProductHeroCard {
    background: #fdfaf4;
    border-top: 4px solid #a84f2d;
    border-left: 1px solid #dfcbb5;
    border-right: 1px solid #dfcbb5;
    border-bottom: 1px solid #dfcbb5;
    border-radius: 20px;
}
QFrame#satHeroDivider {
    background: #e8ddd0;
    border: none;
    max-height: 1px;
    min-height: 1px;
}
QFrame#satRecentCard {
    background: #fbf8f2;
    border: 1px solid #ddd0c0;
    border-radius: 18px;
}
QPushButton#addToCartButton {
    background: #a84f2d;
    color: #f9f4ea;
    font-size: 13px;
    font-weight: 900;
    padding: 8px 16px;
    border-radius: 12px;
    min-height: 36px;
}
QPushButton#addToCartButton:disabled {
    background: #d8c9b8;
    color: #9e8e7e;
}
QLabel#satKioskSku {
    font-size: 12px;
    font-weight: 700;
    color: #9a8478;
    letter-spacing: 0.5px;
}
QLabel#satKioskProduct {
    font-size: 30px;
    font-weight: 900;
    color: #2f2a24;
}
QLabel#satKioskTalla {
    font-size: 18px;
    font-weight: 600;
    color: #7a6f64;
}
QLabel#satKioskPrice {
    font-size: 64px;
    font-weight: 900;
    color: #a84f2d;
}
QLabel#satKioskBadge {
    color: #2f2a24;
    background: #e8dfd3;
    border-radius: 12px;
    padding: 8px 14px;
    font-weight: 800;
    font-size: 13px;
}
QLabel#satKioskBody {
    color: #5e574f;
    background: rgba(255, 255, 255, 0.55);
    border: 1px solid #ddd0be;
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 13px;
}
QLabel#satDetailTitle {
    font-size: 16px;
    font-weight: 800;
    color: #2f2a24;
}
QLabel#satFieldValue {
    color: #5e574f;
    font-size: 15px;
    font-weight: 700;
    padding: 6px 0;
}
QLabel#satDetailMeta {
    color: #66717b;
    background: #f1ebe2;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    padding: 10px 12px;
}
QLabel#satDetailNotes {
    color: #5e574f;
    background: #efe5d8;
    border-radius: 12px;
    padding: 10px 12px;
}
QLabel#guidedStepTitle {
    font-size: 14px;
    font-weight: 900;
    color: #3d5c7a;
    background: #eaf2f8;
    border-radius: 10px;
    padding: 7px 14px;
    margin-top: 6px;
}
QLabel#guidedStepTitle[step="1"] { color: #1a5c80; background: #ddf0fa; }
QLabel#guidedStepTitle[step="2"] { color: #27703f; background: #daf2e5; }
QLabel#guidedStepTitle[step="3"] { color: #5a4010; background: #f5edda; }
QLabel#guidedStepTitle[step="4"] { color: #4e1a78; background: #ecddf8; }
QLabel#guidedStepTitle[step="5"] { color: #1a6060; background: #d5f0f0; }
QLabel#guidedStepTitle[step="6"] { color: #701a48; background: #f8d8ec; }
QLabel#guidedStepTitle[step="7"] { color: #216821; background: #d8f0d8; }
QLabel#guidedStepHint {
    color: #7a6d60;
    font-size: 13px;
    padding: 2px 4px;
    margin: 0px;
}
QLabel#guidedGroupLabel {
    color: #5c5048;
    font-size: 12px;
    font-weight: 900;
    padding: 0px;
    margin: 0px;
}
QLabel#guidedPath {
    color: #87492c;
    background: #f0e5d8;
    border: 1px solid #ddd0c0;
    border-radius: 999px;
    padding: 4px 14px;
    font-weight: 700;
    font-size: 12px;
}
QLabel#guidedGroupBoxTitle {
    color: #87492c;
    font-weight: 900;
    font-size: 15px;
    padding: 0px;
    margin: 0px;
}
"""

_COMPONENT_STYLES = """
QLineEdit#satScanInput {
    font-size: 15px;
    font-weight: 700;
    padding: 8px 10px;
    min-height: 0px;
}
/* Colores EXPLÍCITOS también aquí: en modo oscuro del sistema los botones
   sin estilo propio (periodos de la Libreta, Yes/No de los QMessageBox,
   etc.) heredaban letra blanca sobre fondo claro y se perdían. */
QPushButton {
    border-radius: 12px;
    padding: 9px 14px;
    font-weight: 800;
    background: #f8f2e9;
    color: #73341c;
    border: 1px solid #ddd0c0;
}
QPushButton:hover {
    background: #f1e6d6;
    border-color: #cdbda8;
}
QPushButton:pressed {
    background: #e8dbc7;
}
QPushButton:checked {
    background: #a84f2d;
    color: #f9f4ea;
    border-color: #8a4326;
}
/* Los avisos del sistema (QMessageBox) como parte del programa (2026-11-06):
   fondo crema, letra legible y botones del tamaño de los demás. */
QMessageBox {
    background: #f4ede2;
}
/* Sin min-width en QLabel: el ícono también es QLabel y medía 320 px
   (2026-11-07). El resto lo pone ui/helpers/avisos_bonitos.py. */
QMessageBox QLabel {
    color: #2c2a27;
}
QMessageBox QPushButton {
    min-width: 120px;
    min-height: 40px;
    font-size: 14px;
}
QPushButton:disabled {
    background: #efe9de;
    color: #b3a794;
    border-color: #e2d8c9;
}
QPushButton#chipButton {
    background: #eef3f7;
    color: #465866;
    border: 1px solid #d7e1e8;
    border-radius: 999px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#chipButton:hover {
    background: #dfeaf2;
    border-color: #c5d7e4;
    color: #314c60;
}
QPushButton#chipButton[active="true"] {
    background: #a84f2d;
    color: #f9f4ea;
    border-color: #8a4326;
}
QPushButton#primaryButton {
    background: #87492c;
    color: #f9f4ea;
}
QPushButton#secondaryButton {
    background: #efe4d5;
    color: #2f2a24;
}
QPushButton#ghostButton {
    background: #f8f1e7;
    color: #6d6155;
}
QPushButton#dangerButton {
    background: #b65246;
    color: #fbf8f2;
}
QPushButton#navButton {
    background: #f8f1e7;
    color: #6d6155;
    text-align: left;
    padding: 14px 16px;
    font-size: 15px;
}
QPushButton#sidebarItemRemoveButton {
    background: #efe4d5;
    color: #6c4d3a;
    border: 1px solid #dbcbb8;
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 800;
}
QPushButton#navButton:checked {
    background: #87492c;
    color: #f9f4ea;
}
QPushButton#guidedChoiceButton,
QPushButton#guidedProductButton {
    background: #fffaf5;
    color: #2f2a24;
    border: 1.5px solid #ddd0c0;
    text-align: left;
    padding: 12px 16px;
    font-size: 14px;
}
QPushButton#guidedChoiceButton[compactChoice="true"] {
    padding: 8px 12px;
    font-size: 13px;
}
QPushButton#guidedProductButton[compactCard="true"] {
    padding: 8px 12px;
    font-size: 13px;
}
QPushButton#guidedChoiceButton:checked,
QPushButton#guidedProductButton:checked {
    background: #7b2d14;
    color: #fbf8f2;
    border: 1.5px solid #7b2d14;
}
QPushButton#favoriteButton {
    background: transparent;
    color: #c0a090;
    border: none;
    border-radius: 8px;
    padding: 2px 4px;
    font-size: 16px;
    font-weight: 400;
}
QPushButton#favoriteButton:checked {
    color: #c0392b;
}
QPushButton#favoriteButton:hover {
    background: #f5e8e0;
    color: #a84f2d;
}
QPushButton:disabled {
    background: #e8dfd3;
    color: #a39a90;
}
QLineEdit, QTextEdit, QDateEdit, QComboBox, QSpinBox {
    background: #fffaf2;
    border: 1px solid #d5c9b9;
    border-radius: 12px;
    padding: 8px 10px;
    color: #1f1c19;
}
QLineEdit:hover, QTextEdit:hover, QDateEdit:hover, QComboBox:hover, QSpinBox:hover {
    background: #f9efe7;
    border: 1px solid #dfb496;
}
QComboBox#satFilterCombo {
    font-weight: 700;
    color: #2f2a24;
    padding-left: 14px;
}
QComboBox#satFilterCombo:hover {
    background: #e2cfbd;
    color: #1f1b17;
    border: 1px solid #c69367;
}
QLineEdit:focus, QTextEdit:focus, QDateEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 2px solid #c76b39;
}
QComboBox QAbstractItemView {
    border-radius: 10px;
}
QTableWidget {
    background: #fffaf2;
    alternate-background-color: #f5eee5;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    gridline-color: #ddd0c0;
    color: #2f2a24;
    selection-background-color: #dfb48f;
    selection-color: #1f1c19;
}
QTableWidget::item {
    color: #2f2a24;
}
QTableWidget::item:selected {
    color: #1f1c19;
}
QHeaderView::section {
    background: #efe4d5;
    color: #304d60;
    border: none;
    border-bottom: 1px solid #ddd0c0;
    padding: 8px;
    font-weight: 800;
}
QHeaderView {
    background: #efe4d5;
}
QTableCornerButton::section {
    background: #efe4d5;
    border: none;
    border-bottom: 1px solid #ddd0c0;
    border-right: 1px solid #ddd0c0;
}
QScrollArea#guidedScrollArea,
QWidget#guidedScrollViewport {
    background: #fdfaf6;
    border: none;
    border-radius: 16px;
}
QWidget#guidedGridSurface {
    background: #fdfaf6;
}
QScrollArea#guidedPageScrollArea,
QWidget#guidedPageViewport,
QWidget#guidedPageSurface,
QWidget#guidedPageRoot {
    background: #f4efe7;
    border: none;
}
QLineEdit#guidedSearchInput {
    font-size: 15px;
    font-weight: 600;
    padding: 10px 16px;
    min-height: 44px;
    border-radius: 14px;
    border: 1.5px solid #d5c9b9;
    background: #fffdf8;
}
QLineEdit#guidedSearchInput:focus {
    border: 2px solid #c76b39;
    background: #fffaf4;
}

/* ── Libreta ─────────────────────────────────────────────── */
QLabel#libretaSaludo {
    font-size: 22px;
    font-weight: 800;
    color: #2c2a27;
}
QFrame#libretaCard {
    background: #fbf8f2;
    border: 1px solid #ddd0c0;
    border-radius: 18px;
}
QFrame#libretaCardDestacada {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #6f331d, stop:0.55 #a84f2d, stop:1 #c96a35);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 18px;
}
QLabel#libretaCardTitulo {
    font-size: 11px;
    font-weight: 800;
    color: #8a8177;
    letter-spacing: 1px;
}
QLabel#libretaCardTituloClaro {
    font-size: 11px;
    font-weight: 800;
    color: #f6ddca;
    letter-spacing: 1px;
}
QLabel#libretaCardValor {
    font-size: 32px;
    font-weight: 900;
    color: #2c2a27;
}
QLabel#libretaCardValorClaro {
    font-size: 32px;
    font-weight: 900;
    color: #f9f4ea;
}
QLabel#libretaSubtitulo {
    font-size: 13px;
    font-weight: 600;
    color: #8a7358;
}
QFrame#libretaCicloCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #fff7ee, stop:1 #fbf0e2);
    border: 1.5px solid #e8c9ad;
    border-radius: 16px;
}
QFrame#cicloSep {
    background: #e8c9ad;
    border: none;
}
QLabel#cicloValor {
    font-size: 22px;
    font-weight: 900;
    color: #73341c;
    background: transparent;
}
QLabel#cicloCaption {
    font-size: 12px;
    font-weight: 700;
    color: #a0876f;
    background: transparent;
}
QListWidget#libretaLista {
    background: #fffdf8;
    border: 1px solid #ddd0c0;
    border-radius: 14px;
    font-size: 14px;
    color: #2c2a27;
    padding: 6px;
}
QListWidget#libretaLista::item {
    padding: 10px 12px;
    border-bottom: 1px solid #efe5d8;
}
QListWidget#libretaLista::item:hover {
    background: #fbf3e8;
    border-radius: 8px;
}
QListWidget#libretaLista::item:selected {
    background: #f4d4bb;
    color: #73341c;
    border-radius: 8px;
}
QFrame#libretaMetaCard {
    background: #fbf8f2;
    border: 1px solid #ddd0c0;
    border-radius: 18px;
}
QProgressBar#libretaMetaProgress {
    min-height: 24px;
    border-radius: 12px;
    background: #efe5d8;
    font-weight: 800;
    color: #2c2a27;
    text-align: center;
}
QProgressBar#libretaMetaProgress::chunk {
    border-radius: 12px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #a84f2d, stop:1 #c96a35);
}

QLabel#libretaCardSub {
    font-size: 11px;
    font-weight: 600;
    color: #8a8177;
}
QLabel#libretaCardSubClaro {
    font-size: 11px;
    font-weight: 600;
    color: #f6ddca;
}
QLabel#libretaSeccion, QPushButton#libretaSeccion {
    font-size: 12px;
    font-weight: 800;
    color: #8a8177;
    letter-spacing: 2px;
    margin-top: 6px;
    text-align: left;
    background: transparent;
    border: none;
    padding: 6px 4px;
}
QPushButton#libretaSeccion:hover {
    color: #73341c;
}
QPushButton#libretaSeccion:checked {
    color: #73341c;
}
QPushButton#libretaPestana {
    background: transparent;
    color: #8a8177;
    border: none;
    border-bottom: 3px solid #e8dbc7;
    border-radius: 0;
    font-size: 15px;
    font-weight: 800;
    padding: 6px 20px;
}
QPushButton#libretaPestana:hover { color: #73341c; }
QPushButton#libretaPestana:checked { color: #73341c; border-bottom: 3px solid #a84f2d; }
QPushButton#libretaPestana:disabled { color: #cfc4b5; }
QPushButton#libretaCajaBoton {
    background: #fffdf8;
    color: #73341c;
    border: 1.5px solid #c9a583;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 800;
    padding: 0 18px;
    min-height: 44px;
}
QPushButton#libretaCajaBoton:hover, QPushButton#libretaCajaBoton:pressed { background: #f7e3d8; }
QPushButton#libretaCajaBoton::menu-indicator { image: none; width: 0; }
QPushButton#libretaAccion {
    background: #fffdf8;
    color: #2c2a27;
    border: 1px solid #ddd0c0;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 700;
    padding: 0 8px;
}
QPushButton#libretaAccion:hover, QPushButton#libretaAccion:pressed { background: #f7e3d8; border-color: #c9a583; }
QPushButton#libretaAccion:disabled { color: #b9afa2; background: #f6f1e8; }
QPushButton#libretaAccionBorrar {
    background: transparent;
    color: #a33b25;
    border: none;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#libretaAccionBorrar:hover { text-decoration: underline; }
QFrame#libretaEmpCard {
    background: #fffdf8;
    border: 1px solid #e3d5c2;
    border-radius: 14px;
}
QFrame#libretaEmpCard:hover { border-color: #c9a583; }
QFrame#libretaEmpCard[elegida="true"] {
    background: #fbf0e6;
    border: 2px solid #a84f2d;
}
QLabel#libretaEmpNombre { font-size: 16px; font-weight: 800; color: #2c2a27; background: transparent; }
QLabel#libretaEmpSub { font-size: 12px; color: #8a8177; background: transparent; }
QLabel#libretaEmpNumero { font-size: 28px; font-weight: 900; color: #73341c; background: transparent; }
QProgressBar#libretaEmpBarra { background: #efe6d8; border: none; border-radius: 2px; }
QProgressBar#libretaEmpBarra::chunk { background: #c76b39; border-radius: 2px; }
QPushButton#libretaEmpCiclo {
    background: #a84f2d;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 800;
    min-height: 38px;
    padding: 0 10px;
}
QPushButton#libretaEmpCiclo:checked { background: #73341c; }
QPushButton#libretaEmpQuitar {
    background: transparent;
    color: #73341c;
    border: 1px solid #ddd0c0;
    border-radius: 10px;
    font-size: 12px;
    font-weight: 700;
    min-height: 38px;
    padding: 0 10px;
}
QFrame#libretaFechaBar {
    background: #fffdf8;
    border: 1px solid #e3d5c2;
    border-radius: 14px;
}
QPushButton#libretaFechaFlecha {
    background: #f4ede2;
    color: #73341c;
    border: 1px solid #ddd0c0;
    border-radius: 12px;
    font-size: 16px;
    font-weight: 800;
    padding: 0;
}
QPushButton#libretaFechaFlecha:pressed { background: #e8dbc7; }
QPushButton#libretaFechaFlecha:disabled { color: #cfc4b5; background: #f8f4ee; }
QPushButton#libretaFechaTitulo {
    background: transparent;
    border: none;
    color: #2c2a27;
    font-size: 19px;
    font-weight: 800;
    min-width: 215px;
    padding: 4px 8px;
}
QPushButton#libretaFechaTitulo:hover { color: #a84f2d; }
QLabel#libretaMovVacio {
    color: #8a8177;
    font-size: 13px;
    background: #fbf7f0;
    border: 1px dashed #ddd0c0;
    border-radius: 12px;
    padding: 14px;
}
QMenu#libretaCajaMenu {
    background: #fffdf8;
    border: 1px solid #ddd0c0;
    border-radius: 10px;
    padding: 6px;
}
QMenu#libretaCajaMenu::item {
    padding: 12px 22px;
    font-size: 15px;
    font-weight: 600;
    color: #2c2a27;
    border-radius: 8px;
}
QMenu#libretaCajaMenu::item:selected { background: #f7e3d8; color: #73341c; }
QMenu#libretaCajaMenu::separator { height: 1px; background: #e8dbc7; margin: 6px 10px; }
QFrame#libretaAccionesBar {
    background: #fbf3e8;
    border: 1px solid #e8c9ad;
    border-radius: 12px;
}
/* Caja blanca para contenido armado con widgets (tarjetas, filas): la
   misma piel que libretaLista, que solo aplica a QListWidget. */
QFrame#libretaPanel {
    background: #fffdf8;
    border: 1px solid #ddd0c0;
    border-radius: 14px;
}
QLabel#libretaPanelVacio {
    font-size: 14px;
    color: #8a8177;
    padding: 12px 6px;
    background: transparent;
}
QTableWidget#libretaTabla {
    background: #fffdf8;
    border: 1px solid #ddd0c0;
    border-radius: 14px;
    gridline-color: #efe5d8;
    font-size: 13px;
    color: #2c2a27;
    selection-background-color: #f4d4bb;
    selection-color: #73341c;
}
QTableWidget#libretaTabla QHeaderView::section {
    background: #f8f2e9;
    color: #73341c;
    font-weight: 800;
    font-size: 12px;
    border: none;
    border-bottom: 1px solid #ddd0c0;
    padding: 8px 6px;
}
"""
