"""La consulta por SKU del kiosko: escanear o capturar un código, buscarlo en
la base (o en el catálogo guardado si no hay conexión), mostrar su precio y
existencia, y la tabla de los últimos escaneos.

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(mejora 3 de legibilidad: terminar de partir la ventana).
`QuoteSatelliteWindow` hereda de `ConsultaSkuDelKioskoMixin`, así que se
llaman igual que antes (`self._handle_lookup_scan()`, etc.) y usan el mismo
estado (`self.lookup_snapshot`, `self.lookup_history`). Las pruebas que
parchean `get_session` para estos métodos deben parchear este módulo.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QMessageBox
from sqlalchemy.exc import SQLAlchemyError

from pos_uniformes.database.connection import get_session
from pos_uniformes.services.kiosko.quote_kiosk_lookup_service import QuoteKioskLookupSnapshot, load_quote_kiosk_lookup_snapshot
from pos_uniformes.ui.helpers.quote_kiosk_lookup_helper import (
    build_error_quote_kiosk_lookup_view,
    con_rebaja_de_la_fila,
    build_quote_kiosk_lookup_view,
    build_quote_kiosk_recent_scan_rows,
    push_quote_kiosk_recent_scan,
)
from pos_uniformes.ui.helpers.satelite_pantalla_helper import (
    _catalog_row_icon,
    _style_badge_label,
    _table_item,
)

# Mismo nombre que la ventana: estos métodos salieron de ahí (2026-11-30).
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


class ConsultaSkuDelKioskoMixin:
    """Métodos de `QuoteSatelliteWindow` que viven aquí (ver el docstring del módulo)."""

    def _handle_lookup_scan(self) -> None:
        raw = self.kiosk_scan_input.text()
        sku = raw.strip().upper()
        if not sku:
            QMessageBox.warning(self, "SKU faltante", "Escanea o captura un SKU para consultarlo.")
            return
        # El gafete de una empleada (QR EMP:VEND-N) no es un producto: en
        # esta pestaña se ignora sin buscarlo (pedido de Daniel 2026-09-05).
        from pos_uniformes.services.empleadas.employee_identity_service import (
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

    def _apply_lookup_view(self, lookup_view) -> None:
        lookup_row = None
        if self.lookup_snapshot is not None:
            lookup_row = self._find_row_by_sku(self.lookup_snapshot.sku)
        if lookup_row is not None:
            icono = _catalog_row_icon(lookup_row)
            lookup_view = con_rebaja_de_la_fila(lookup_view, lookup_row)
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
        self._pintar_oferta_consulta(getattr(lookup_view, "oferta", None))
        self.kiosk_lookup_detail_label.setText(lookup_view.detail_label)
        self.kiosk_lookup_context_label.setText(lookup_view.context_label)
        self.kiosk_lookup_notes_label.setText(lookup_view.notes_label)
        self.kiosk_lookup_notes_label.setVisible(bool(lookup_view.notes_label.strip()))

    def _precio_rebajado_en_recientes(self, row_index: int, sku: str) -> None:
        """En «Escaneos recientes», la prenda rebajada dice su precio de hoy
        («$199 · antes $399»), no el normal (2026-12-01). Solo pinta."""
        from pos_uniformes.services.rebaja_service import rebaja_de_fila, texto_precio_kiosko

        fila = self._find_row_by_sku(sku) if sku else None
        if fila is None or rebaja_de_fila(fila) is None:
            return
        celda = self.kiosk_recent_table.item(row_index, 2)
        if celda is not None:
            celda.setText(texto_precio_kiosko(fila))

    def _pintar_oferta_consulta(self, oferta) -> None:
        """Prenda rebajada: franja que late, precio de antes tachado, precio de
        hoy en rojo y «¡Te ahorras $200!» en amarillo (Daniel, 2026-12-01).
        Sin rebaja, todo vuelve a como estaba. Solo pinta."""
        from pos_uniformes.ui.helpers.oferta_kiosko_widgets import (
            ROJO,
            estilo_ahorro,
            estilo_precio_oferta,
        )

        letrero = getattr(self, "kiosk_oferta_letrero", None)
        if letrero is None:
            return
        letrero.mostrar(oferta)
        antes = self.kiosk_lookup_antes_label
        tarjeta = getattr(self, "kiosk_hero_card", None)
        if oferta is None:
            antes.setVisible(False)
            self.kiosk_lookup_price_label.setStyleSheet("")
            if tarjeta is not None:
                tarjeta.setStyleSheet("")
            return
        antes.setText(f"Antes {oferta.antes}")
        antes.setVisible(True)
        self.kiosk_lookup_price_label.setStyleSheet(estilo_precio_oferta())
        self.kiosk_lookup_status_label.setStyleSheet(estilo_ahorro())
        if tarjeta is not None:
            tarjeta.setStyleSheet(f"QFrame#satProductHeroCard {{ border: 3px solid {ROJO}; }}")

    def _refresh_recent_lookup_table(self) -> None:
        row_views = build_quote_kiosk_recent_scan_rows(self.lookup_history)
        self.kiosk_recent_table.setRowCount(len(row_views))
        for row_index, row_view in enumerate(row_views):
            for column_index, value in enumerate(row_view.values):
                self.kiosk_recent_table.setItem(row_index, column_index, _table_item(value))
            item = self.kiosk_recent_table.item(row_index, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole, row_view.sku)
            self._precio_rebajado_en_recientes(row_index, row_view.sku)
