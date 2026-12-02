"""E7: en el kiosko, las prendas en Oferta o Liquidación (Daniel, 2026-11-11).

Al agregar una prenda se busca si está rebajada: el renglón toma el precio
rebajado y la marca. Las reglas viven en `rebaja_service`; aquí se guarda la
lista de rebajas (se vuelve a leer cada pocos minutos) y se marcan renglones.

Sin conexión se usa la última lista leída; si nunca se leyó, precio normal.
"""

from __future__ import annotations

import logging
import time
from decimal import Decimal

from pos_uniformes.services import rebaja_service as reb

_logger = logging.getLogger(__name__)

#: Segundos que dura la lista de rebajas antes de volver a leerla.
VIGENCIA_LISTA = 120


class RebajaVentaMixin:
    """Se mezcla en QuickSaleView."""

    _rebajas: dict | None = None
    _rebajas_leidas_en: float = 0.0

    def _cargar_rebajas(self) -> dict:
        ahora = time.monotonic()
        if self._rebajas is not None and ahora - self._rebajas_leidas_en < VIGENCIA_LISTA:
            return self._rebajas
        try:
            from pos_uniformes.database.connection import get_session

            with get_session() as session:
                self._rebajas = reb.vigentes_por_sku(session)
        except Exception:  # noqa: BLE001
            _logger.warning("Sin conexión para las rebajas: se usa la última lista", exc_info=True)
            if self._rebajas is None:
                self._rebajas = {}
        self._rebajas_leidas_en = ahora
        return self._rebajas

    def _aplicar_rebaja(self, item: dict) -> None:
        """Si la prenda está en Oferta o Liquidación, el renglón lo dice."""
        rebaja = self._cargar_rebajas().get(str(item.get("sku") or "").upper())
        if rebaja is not None:
            reb.aplicar(item, rebaja)

    # ─── Promo 3pz con el pants rebajado (Daniel, 2026-11-12: «Sí, que no aplique») ───

    def _aviso_si_pants_rebajado(self, sku: str, existente: dict | None) -> str:
        """Vacío si la promo 3pz se puede ofrecer con este pants; si no, el
        aviso para la empleada. El renglón que ya está en el carrito manda;
        si es nuevo, la lista de rebajas.

        Que mande el renglón es a propósito: la pieza que se vuelve a escanear
        se suma a ese renglón con su precio, así que la promo sigue lo que el
        renglón dice y E7 queda consistente. (Si la lista se recargó y ese
        pants ya está en Oferta, la pieza nueva se cobra al precio del
        renglón: eso ya pasaba antes y no es de la promo 3pz.)"""
        from pos_uniformes.services.deportivo import sports_uniform_pricing_service as spp

        pants = existente
        if pants is None:
            pants = {"sku": sku}
            self._aplicar_rebaja(pants)
        return "" if spp.promo_3pz_aplica(pants) else spp.aviso_promo_3pz_no_aplica(pants)

    def _revisar_promo_3pz(self) -> list[str]:
        """Si un pants base de la promo quedó rebajado, su playera regresa a
        su precio normal (con su propia rebaja, si la tiene). Devuelve los
        avisos para la empleada."""
        from pos_uniformes.services.deportivo import sports_uniform_pricing_service as spp

        avisos, regresadas = spp.quitar_promo_3pz_de_pants_rebajados(getattr(self, "_items", []) or [])
        for playera in regresadas:
            if not reb.es_rebajado(playera):
                self._aplicar_rebaja(playera)
        return avisos

    def _hay_rebajados(self, items: list[dict]) -> bool:
        return any(reb.es_rebajado(it) for it in items)

    def _marca_rebaja_para_libreta(self, it: dict) -> dict:
        return reb.marca_para_libreta(it)

    def _importe_rebajado_carrito(self) -> Decimal:
        return reb.importe_rebajado(getattr(self, "_items", []) or [])

    # ─── El carrito: precio de antes tachado junto al de hoy (Daniel, 2026-12-01) ───

    def _pintar_renglon_rebajado(self, tabla, row: int, item: dict) -> bool:
        """Si el renglón va rebajado, pinta el nombre con su marca roja
        («LIQUIDACIÓN −50%») y el subtotal con el de antes tachado. Devuelve
        False si no va rebajado (la vista pinta lo de siempre). Solo pinta:
        el precio del renglón ya es el rebajado desde `_aplicar_rebaja`."""
        oferta = reb.oferta_de_renglon(item)
        if oferta is None:
            return False
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QLabel, QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget

        from pos_uniformes.ui.helpers.oferta_kiosko_widgets import GRIS_ANTES, ROJO

        cantidad = int(item.get("cantidad", 0) or 0)
        antes = Decimal(str(item[reb.LLAVE_ANTES])) * cantidad
        ahora = Decimal(str(item.get("precio", 0) or 0)) * cantidad

        # La celda de fondo queda sin texto (el dibujo va encima) pero guarda
        # el nombre completo en el tooltip, como siempre.
        fondo = QTableWidgetItem("")
        fondo.setToolTip(f"SKU: {item['sku']}\n{reb.texto_renglon(item)}\nNo lleva otros descuentos ni Monedero.")
        tabla.setItem(row, 0, fondo)
        nombre_w = QWidget()
        nombre_w.setToolTip(fondo.toolTip())
        ly = QVBoxLayout(nombre_w)
        ly.setContentsMargins(10, 0, 4, 0)
        ly.setSpacing(1)
        nombre = QLabel(str(item.get("nombre") or ""))
        nombre.setObjectName("carritoNombre")
        nombre.setFont(tabla.font())  # la misma letra que los demás renglones
        nombre.setStyleSheet("font-size: 16px; background: transparent;")
        # Que un nombre largo se corte en su celda y no empuje la tabla.
        nombre.setMinimumWidth(1)
        nombre.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        # Corta a propósito: la columna del nombre es angosta en pantallas chicas.
        marca = QLabel(f"★ {oferta.porcentaje}" if oferta.porcentaje else "★ " + oferta.titulo.strip("¡!"))
        marca.setObjectName("carritoMarcaRebaja")
        marca.setStyleSheet(
            f"background: {ROJO}; color: #ffffff; font-size: 11px; font-weight: 900;"
            " border-radius: 6px; padding: 1px 7px;"
        )
        ly.addStretch(1)
        ly.addWidget(nombre)
        ly.addWidget(marca, 0, Qt.AlignmentFlag.AlignLeft)
        ly.addStretch(1)
        tabla.setCellWidget(row, 0, nombre_w)

        tabla.setItem(row, 3, QTableWidgetItem(""))
        precio = QLabel(
            f"<div align='right'><span style='color:{GRIS_ANTES}; font-size:12px; text-decoration:line-through;'>"
            f"${antes:,.2f}</span><br><span style='color:{ROJO}; font-size:16px; font-weight:900;'>"
            f"${ahora:,.2f}</span></div>"
        )
        precio.setObjectName("carritoPrecioRebajado")
        precio.setTextFormat(Qt.TextFormat.RichText)
        precio.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        precio.setStyleSheet("background: transparent; padding-right: 10px;")
        tabla.setCellWidget(row, 3, precio)
        return True

    def _texto_ahorro_carrito(self) -> str:
        """«¡Ahorras $300 en liquidación!» bajo el total; vacío sin rebajas."""
        items = getattr(self, "_items", []) or []
        total = reb.ahorro_total(items)
        if total <= 0:
            return ""
        tipos = {str(it.get(reb.LLAVE) or "") for it in items if reb.es_rebajado(it)}
        donde = "en liquidación" if tipos == {reb.LIQUIDACION} else "en ofertas"
        return f"★ ¡Ahorras {reb.fmt_corto(total)} {donde}! ★"
