"""Piezas de pantalla del kiosko: tablas, insignias, iconos y assets.

Sacadas tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30 (fase 4 del
plan de arquitectura). La ventana las sigue importando con los mismos nombres.
Único ajuste: `_asset_path` sube un nivel más porque el archivo está en
`ui/helpers/` y no en `ui/`; apunta a la misma carpeta `assets/`.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QPixmap
from PyQt6.QtWidgets import QHeaderView, QLabel, QTableWidget, QTableWidgetItem


def _table_item(value: object) -> QTableWidgetItem:
    if isinstance(value, Decimal):
        text = f"{value.quantize(Decimal('0.01'))}"
    else:
        text = str(value)
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
    item.setForeground(QBrush(QColor("#2f2a24")))
    return item


def _configure_satellite_table(
    table: QTableWidget,
    *,
    stretch_columns: tuple[int, ...],
    resize_columns: tuple[int, ...],
) -> None:
    table.setCornerButtonEnabled(False)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    table.verticalHeader().setDefaultSectionSize(38)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setMinimumSectionSize(56)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setStretchLastSection(False)
    for column_index in range(table.columnCount()):
        header.setSectionResizeMode(column_index, QHeaderView.ResizeMode.ResizeToContents)
    for column_index in stretch_columns:
        header.setSectionResizeMode(column_index, QHeaderView.ResizeMode.Stretch)
    for column_index in resize_columns:
        header.setSectionResizeMode(column_index, QHeaderView.ResizeMode.ResizeToContents)


def _reload_satellite_table_widget(
    table: QTableWidget,
    *,
    row_count: int,
    populate_rows,
) -> None:
    previous_updates_enabled = table.updatesEnabled()
    previous_signals_blocked = table.signalsBlocked()
    table.setUpdatesEnabled(False)
    table.blockSignals(True)
    try:
        table.clearContents()
        table.setRowCount(row_count)
        populate_rows()
    finally:
        table.blockSignals(previous_signals_blocked)
        table.setUpdatesEnabled(previous_updates_enabled)


def _style_badge(item: QTableWidgetItem | None, tone: str) -> None:
    if item is None:
        return
    palette = {
        "positive": QColor("#dbeedb"),
        "warning": QColor("#f7e8be"),
        "danger": QColor("#f4d8d4"),
        "muted": QColor("#ebe4da"),
    }
    item.setBackground(palette.get(tone, palette["muted"]))


def _style_badge_label(label: QLabel, tone: str) -> None:
    palette = {
        "positive": ("#dbeedb", "#1f4d26"),
        "warning": ("#f7e8be", "#7a5710"),
        "danger": ("#f4d8d4", "#7b241b"),
        "neutral": ("#ebe4da", "#5d4c3f"),
        "muted": ("#ebe4da", "#5d4c3f"),
    }
    background, foreground = palette.get(tone, palette["muted"])
    label.setStyleSheet(
        f"background: {background}; color: {foreground}; border-radius: 12px; padding: 8px 12px; font-weight: 800;"
    )


def _asset_path(relative_path: str) -> Path:
    # ui/helpers/ -> pos_uniformes/ (antes vivía en ui/ y era parents[1]).
    return Path(__file__).resolve().parents[2] / "assets" / relative_path


def _icon_from_asset(relative_path: str) -> QIcon:
    asset_path = _asset_path(relative_path)
    return QIcon(str(asset_path)) if asset_path.exists() else QIcon()


def _icono_de_temporada(size: int) -> QPixmap:
    """El dibujo de la temporada, para el hueco del producto. Vacío si no hay.

    Ese hueco enseña una «M» genérica mientras nadie escanea nada: es la
    superficie más grande de la pantalla y está esperando. En temporada lo
    ocupa la calabaza, y al escanear vuelve el producto — el adorno se quita
    solo cuando hay trabajo que hacer (Daniel, 2026-10-09).

    El PNG es el mismo que va al papel: un dibujo de tinta negra, sin medios
    tonos. En pantalla se tiñe del color de la temporada, porque negro puro
    sobre crema se ve como un error de carga y no como un adorno.
    """
    try:
        from PyQt6.QtGui import QBitmap, QColor, QImage

        from pos_uniformes.services.calendario.temporada_service import (
            ARCHIVOS,
            actual,
            imagen_para_marcador,
        )

        t = actual()
        if t is None:
            return QPixmap()
        ruta = imagen_para_marcador(ARCHIVOS.get(t.nombre, ""))
        if ruta is None:
            return QPixmap()
        imagen = QImage(str(ruta))
        if imagen.isNull():
            return QPixmap()
        # El dibujo es tinta negra sobre papel BLANCO, sin transparencia: si se
        # tiñe tal cual sale un rectángulo de color (pasó al escribir esto).
        # Se recorta con una máscara de 1 bit, que es justo lo que el dibujo
        # ya es — `setAlphaChannel` sobre un Grayscale8 no recorta nada.
        mono = imagen.convertToFormat(QImage.Format.Format_Mono)
        tenido = QPixmap(mono.size())
        tenido.fill(QColor(t.color))
        tenido.setMask(QBitmap.fromImage(mono))
        return tenido.scaled(
            size, size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    except Exception:  # noqa: BLE001 — sin adorno, la «M» de siempre
        return QPixmap()


def _scaled_asset_pixmap(relative_path: str, size: int) -> QPixmap:
    pixmap = QPixmap(str(_asset_path(relative_path)))
    if pixmap.isNull():
        return QPixmap()
    return pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _level_icon(level_name: str) -> QIcon:
    normalized = str(level_name).strip().lower()
    asset_name = {
        "preescolar": "kiosk_icons/level_pre.svg",
        "primaria": "kiosk_icons/level_prim.svg",
        "secundaria": "kiosk_icons/level_sec.svg",
        "bachillerato": "kiosk_icons/level_prepa.svg",
        "prepa": "kiosk_icons/level_prepa.svg",
        "preparatoria": "kiosk_icons/level_prepa.svg",
    }.get(normalized, "kiosk_icons/level_prim.svg")
    return _icon_from_asset(asset_name)


def _catalog_row_icon(row: dict[str, object]) -> QPixmap:
    product_name = str(row.get("producto_nombre_base") or "").lower()
    garment_type = str(row.get("tipo_prenda_nombre") or "").lower()
    piece_type = str(row.get("tipo_pieza_nombre") or "").lower()
    icon_candidates = (
        garment_type,
        piece_type,
        product_name,
    )
    icon_map = {
        "camisa": "qr_icons/camisa.png",
        "playera": "qr_icons/playera.png",
        "falda": "qr_icons/falda.png",
        "pantalon": "qr_icons/pantalon.png",
        "pants": "qr_icons/pants_suelto.png",
        "sueter": "qr_icons/sueter.png",
        "chaleco": "qr_icons/chaleco.png",
        "jumper": "qr_icons/jumper.png",
        "calceta": "qr_icons/calceta.png",
        "corbata": "qr_icons/corbata.png",
        "corbatin": "qr_icons/corbatin.png",
        "bata": "qr_icons/bata.png",
        "boina": "qr_icons/boina.png",
        "malla": "qr_icons/malla.png",
        "guante": "qr_icons/guante.png",
        "chamarra": "qr_icons/chamarra.png",
    }
    for candidate in icon_candidates:
        for token, asset_name in icon_map.items():
            if token in candidate:
                return _scaled_asset_pixmap(asset_name, 72)
    return _scaled_asset_pixmap("qr_icons/default.png", 72)


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child_layout = item.layout()
        if widget is not None:
            widget.deleteLater()
        elif child_layout is not None:
            _clear_layout(child_layout)
