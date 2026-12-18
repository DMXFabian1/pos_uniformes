"""Escanear el QR de un ticket abre esa venta (Daniel, 2026-11-12).

«El QR era para identificar ventas, así si necesito hacer un cambio o
rastrear una venta.» En la caja de escaneo de Venta rápida, el QR del ticket
(o el folio corto tecleado, `3F9A-12BC`) muestra la venta: cuándo, quién la
hizo, el cliente, lo que se llevó y cómo pagó, con un botón para reimprimir
el ticket. No cambia nada de la venta.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

_logger = logging.getLogger(__name__)

#: Lo que se copia de la venta para mostrarla fuera de la sesión de la base.
_CAMPOS = (
    "id", "tipo", "detalle", "cliente", "employee_name", "employee_code", "descuento_empleada",
    "created_at", "monto_total", "monto_monedero", "pago_tarjeta", "pago_transferencia", "descuento_programa",
    "calculo", "operacion_uuid", "piezas",
)


class FolioVentaMixin:
    """Se mezcla en QuickSaleWidget. Usa de él: _en_linea, build_reprint_ticket,
    _lookup_sku, _aplicar_rebaja, _buscar/_registrar_cliente_identidad,
    _load_business_info, _build_items_block, _OWNER_CODE, _clean_scanned_code
    y _pedir_pin_dueno."""

    def _es_folio_venta(self, raw: str) -> bool:
        from pos_uniformes.services.ventas.folio_venta_service import es_folio

        return es_folio(raw)

    def _buscar_venta_por_folio(self, raw: str):
        """La venta como datos sueltos (fuera de la sesión), o None."""
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.ventas.folio_venta_service import buscar_venta

        with get_session() as session:
            v = buscar_venta(session, raw)
            if v is None:
                return None
            return SimpleNamespace(**{c: getattr(v, c, None) for c in _CAMPOS})

    def _abrir_venta_por_folio(self, raw: str) -> None:
        from PyQt6.QtWidgets import QMessageBox

        if not self._en_linea():
            QMessageBox.information(self, "Folio de venta", "Sin conexión: la venta se puede buscar cuando vuelva la red.")
            return
        try:
            venta = self._buscar_venta_por_folio(raw)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Folio: no se pudo buscar la venta")
            QMessageBox.warning(self, "Folio de venta", f"No se pudo buscar la venta.\n\n{exc}")
            return
        if venta is None:
            QMessageBox.information(
                self, "Folio de venta",
                "No encontré esa venta. Si se hizo hace un momento sin conexión, "
                "todavía no sube: inténtalo en un rato.",
            )
            return
        # El QR de un ticket de apartado abre el apartado: saldo, abonar y
        # entregar (2026-12-01). Los de antes de esa versión, como venta.
        apartado = self._apartado_de_venta(venta)
        if apartado is not None:
            self._abrir_apartado(apartado, venta=venta)
            return
        from pos_uniformes.ui.dialogs.venta_folio_dialog import VentaFolioDialog

        VentaFolioDialog(
            venta, self,
            al_reimprimir=lambda: self._reimprimir_venta(venta),
            al_cambiar=lambda: self._hacer_cambio(venta),
        ).exec()

    def _reimprimir_venta(self, v) -> None:
        from PyQt6.QtWidgets import QMessageBox

        texto = self.build_reprint_ticket(
            tipo=str(v.tipo),
            detalle=list(v.detalle or []),
            cliente=v.cliente,
            employee_name=str(v.employee_name or v.employee_code or ""),
            descuento_empleada=bool(v.descuento_empleada),
            created_at=v.created_at,
            monto_total=v.monto_total,
            monto_monedero=v.monto_monedero,
            pago_tarjeta=bool(v.pago_tarjeta),
            pago_transferencia=bool(getattr(v, "pago_transferencia", False)),
            descuento_programa=v.descuento_programa,
            calculo=v.calculo,
            operacion_uuid=v.operacion_uuid,
        )
        if not texto:
            QMessageBox.information(self, "Sin ticket", "Los abonos no generan ticket para reimprimir.")
            return
        from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

        route_tickets(self, "Reimpresión de ticket", [texto])

    # ─── Cambio de prenda (Daniel, 2026-11-12) ───────────────────────────

    def _producto_para_cambio(self, sku: str) -> dict:
        """La prenda escaneada como renglón del carrito (con su rebaja, si va)."""
        snap = self._lookup_sku(sku)
        item = {
            "sku": snap.sku,
            "nombre": getattr(snap, "sale_name", None) or snap.product_name,
            "talla": snap.size_label,
            "color": getattr(snap, "color_label", None),
            "precio": snap.price,
            "cantidad": 1,
        }
        self._aplicar_rebaja(item)
        item.pop("cantidad", None)
        # Promo 3pz (E7, 2026-11-12: «Sí, que no aplique»): si es un Pants 2pz
        # deportivo rebajado y regresa el pants de la promo, la playera que se
        # queda se cobra a precio normal (cambio_service.cargo_promo_3pz).
        if self._es_pants_2pz_deportivo(snap.sku):
            from pos_uniformes.services.cambio_service import LLAVE_PANTS_3PZ

            item[LLAVE_PANTS_3PZ] = True
        return item

    def _es_pants_2pz_deportivo(self, sku: str) -> bool:
        from pos_uniformes.ui.helpers.quick_sale_sports_uniform_helper import adapt_cache_row
        from pos_uniformes.ui.helpers.sale_sports_uniform_helper import is_deportivo_two_piece_variant

        try:
            adaptado = adapt_cache_row(self._find_satellite_row(sku))
            return adaptado is not None and bool(is_deportivo_two_piece_variant(adaptado))
        except Exception:  # noqa: BLE001 — sin el catálogo en memoria, se trata como prenda normal
            _logger.debug("Cambio: no se pudo saber si %s es Pants 2pz deportivo", sku, exc_info=True)
            return False

    def _elegir_cliente_para_cambio(self, padre):
        from PyQt6.QtWidgets import QDialog

        from pos_uniformes.ui.dialogs.cliente_rapido_dialog import ClienteRapidoDialog

        dialogo = ClienteRapidoDialog(padre, buscar=self._buscar_clientes_identidad, registrar=self._registrar_cliente_identidad)
        if dialogo.exec() != int(QDialog.DialogCode.Accepted) or dialogo.elegido is None:
            return None
        return int(dialogo.elegido.id), str(dialogo.elegido.nombre)

    def _hacer_cambio(self, venta) -> None:
        from PyQt6.QtWidgets import QMessageBox

        from pos_uniformes.database.connection import get_session
        from pos_uniformes.database.models import LibretaVenta
        from pos_uniformes.services import cambio_service as cs
        from pos_uniformes.ui.dialogs.cambio_dialog import CambioDialog
        from pos_uniformes.ui.dialogs.venta_folio_dialog import datos_de_venta
        from pos_uniformes.ui.helpers.sin_congelar import correr_sin_congelar

        if not self._en_linea():
            QMessageBox.information(self, "Cambio", "Sin conexión: el cambio se puede hacer cuando vuelva la red.")
            return
        # 2026-12-18 (Daniel: «cambio de prenda sin trabas»): leer y guardar
        # van en otro hilo; la pantalla sigue viva y, si tarda, sale «Un momento».
        def _leer():
            from pos_uniformes.services.fidelizacion import monedero_service as mon

            with get_session() as session:
                v = session.get(LibretaVenta, int(venta.id))
                renglones = cs.renglones_vendidos(session, v)
                abono, ya = cs.contexto_cashback(session, v)
                dias = cs.dias_desde(v)
                cliente = (int(v.cliente_id), str(v.cliente or "")) if v.cliente_id else None
                estados: dict[int, str | None] = {}
                if cliente is not None:
                    monedero = mon.monedero_de_cliente(session, cliente[0])
                    estados[cliente[0]] = monedero.estado if monedero is not None else None
                return renglones, abono, ya, dias, cliente, estados

        try:
            renglones, abono, ya, dias, cliente, estados = correr_sin_congelar(self, "Leyendo la venta…", _leer)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Cambio: no se pudo leer la venta %s", getattr(venta, "id", None))
            QMessageBox.warning(self, "Cambio", f"No se pudo leer la venta.\n\n{exc}")
            return
        if not any(r.disponibles for r in renglones):
            QMessageBox.information(self, "Cambio", "De esta venta ya no queda nada por cambiar.")
            return

        hecho: dict = {}

        def _guardar(datos: dict):
            with get_session() as session:
                r = cs.registrar_cambio(
                    session, venta_id=int(venta.id), regresa=datos["regresa"], lleva=datos["lleva"],
                    employee_code=str(self._employee_code or ""), employee_name=str(self._employee_name or ""),
                    cliente_id=datos["cliente_id"], pago_tarjeta=datos["pago_tarjeta"],
                    pago_transferencia=bool(datos.get("pago_transferencia")),
                    autorizo_dueno=datos["autorizo_dueno"], origen=self._origen_satelite(),
                )
                session.commit()
                saldo = None
                if r.cambio.cliente_id and r.cuenta.a_favor > 0:
                    from pos_uniformes.services.fidelizacion import monedero_service as mon

                    saldo = mon.resumen_cliente(session, int(r.cambio.cliente_id)).disponible
                return r, saldo

        def registrar(datos: dict) -> str | None:
            try:
                r, saldo = correr_sin_congelar(dialogo, "Guardando el cambio…", lambda: _guardar(datos))
            except cs.CambioError as exc:
                return str(exc)
            except Exception as exc:  # noqa: BLE001
                _logger.exception("Cambio: no se pudo registrar")
                return f"No se pudo registrar el cambio.\n\n{exc}"
            # El cambio ya quedó: el ticket se arma en la pantalla y, si
            # fallara, no se debe ofrecer repetir el cambio.
            try:
                hecho["texto"] = self._build_cambio_text(r, saldo)
            except Exception:  # noqa: BLE001
                _logger.exception("Cambio %s: quedó registrado pero no se armó el ticket", r.cambio.id)
            return None

        dialogo = CambioDialog(
            self,
            datos_venta=datos_de_venta(venta),
            renglones=renglones,
            abono=abono,
            ya_quitado=ya,
            dias=dias,
            cliente=cliente,
            buscar_producto=self._producto_para_cambio,
            elegir_cliente=lambda: self._elegir_cliente_para_cambio(dialogo),
            es_dueno=lambda codigo: self._dueno_autoriza_cambio(dialogo, codigo),
            registrar=registrar,
            estado_monedero=lambda cliente_id: (
                estados[cliente_id] if cliente_id in estados
                else correr_sin_congelar(dialogo, "Revisando el Monedero…",
                                         lambda: self._estado_monedero_para_cambio(cliente_id))
            ),
        )
        dialogo.exec()
        if hecho.get("texto"):
            from pos_uniformes.ui.helpers.ticket_routing_helper import route_tickets

            route_tickets(self, "Ticket de cambio", [hecho["texto"]])

    def _estado_monedero_para_cambio(self, cliente_id: int) -> str | None:
        """El estado del Monedero de quien recibiría el saldo a favor de un
        cambio, o None si aún no tiene (2026-12-02, hueco 7)."""
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.fidelizacion import monedero_service as mon

        with get_session() as session:
            monedero = mon.monedero_de_cliente(session, int(cliente_id))
            return monedero.estado if monedero is not None else None

    def _dueno_autoriza_cambio(self, dialogo, codigo) -> bool:
        """Cambio fuera de plazo, de Liquidación o con saldo a favor que pide
        al dueño (2026-12-02): el gafete del dueño Y su PIN.
        El gafete se limpia igual que en la pantalla de gafete (EMP:, Ñ → :)."""
        if self._clean_scanned_code(str(codigo or "")) != self._OWNER_CODE:
            return False
        return self._pedir_pin_dueno(
            "Para autorizar el cambio (plazo, Liquidación o saldo a favor).", parent=dialogo,
        )

    def _build_cambio_text(self, r, saldo=None) -> str:
        """El ticket del cambio: qué regresó, qué se llevó y cómo quedó."""
        from datetime import datetime
        from decimal import Decimal

        from pos_uniformes.services.ventas.sale_ticket_text_service import encabezado_de_ticket
        from pos_uniformes.ui.helpers.ticket_print_layout_helper import (
            TICKET_CHAR_WIDTH as _TW,
        )
        from pos_uniformes.ui.helpers.ticket_print_layout_helper import (
            tk_bot,
            tk_center,
            tk_field,
            tk_fmt,
            tk_mid,
            tk_row,
            tk_top,
        )

        def renglones(lista):
            return [
                {**it, "nombre": it["nombre"].split(": ", 1)[-1], "precio": Decimal(str(it["precio"])),
                 "cantidad": int(it["cantidad"])}
                for it in lista
            ]

        biz_name, biz_phone, biz_addr = self._load_business_info()
        c = r.cuenta
        lines: list[str] = list(encabezado_de_ticket(biz_name, biz_addr, biz_phone))
        lines.append("Ticket de cambio".center(_TW))
        lines.append(tk_top())
        tk_field("Fecha:", datetime.now().strftime("%d/%m/%Y %H:%M"), lines)
        tk_field("Atendió:", str(self._employee_name or self._employee_code or ""), lines)
        tk_field("Venta:", f"Folio {r.folio_venta}", lines)
        if r.cambio.cliente:
            tk_field("Cliente:", str(r.cambio.cliente), lines)
        lines.append(tk_mid())
        lines.append(tk_center("REGRESA"))
        lines.append(tk_mid())
        self._build_items_block(lines, renglones(r.regresa))
        if r.lleva:
            lines.append(tk_mid())
            lines.append(tk_center("SE LLEVA"))
            lines.append(tk_mid())
            self._build_items_block(lines, renglones(r.lleva))
        lines.append(tk_mid())
        lines.append(tk_row("Regresa:", f"${tk_fmt(c.valor_regresa)}"))
        if c.cashback_quitado > 0:
            lines.append(tk_row("Monedero ganado:", f"-${tk_fmt(c.cashback_quitado)}"))
        lines.append(tk_row("Se lleva:", f"${tk_fmt(c.valor_lleva)}"))
        cargo_3pz = getattr(c, "cargo_promo_3pz", None) or Decimal("0")
        if cargo_3pz > 0:
            lines.append(tk_row("Playera sin promo 3pz:", f"${tk_fmt(cargo_3pz)}"))
        lines.append(tk_mid())
        sin_abonar = ((getattr(r.cambio, "calculo", None) or {}).get("cambio") or {}).get("a_favor_sin_abonar")
        if c.a_pagar > 0:
            from pos_uniformes.services.libreta.libreta_service import forma_de_pago

            forma = forma_de_pago(r.cambio)
            lines.append(tk_row(f"PAGA ({forma}):", f"${tk_fmt(c.a_pagar)}"))
        elif c.a_favor > 0 and sin_abonar:
            # 2026-12-18: sin cliente, cerró parejo (hasta $50, o con el dueño).
            lines.append(tk_row("A favor (sin abonar):", f"${tk_fmt(c.a_favor)}"))
            lines.append(tk_center("Queda parejo"))
        elif c.a_favor > 0:
            lines.append(tk_row("A FAVOR EN MONEDERO:", f"${tk_fmt(c.a_favor)}"))
            # Lo a favor entra al Monedero como abono nuevo y vence a los 12
            # meses de hoy. Va justo bajo el monto para que «este saldo» sea
            # ese, no el saldo total (Daniel, 2026-11-12: «sí, aplica las tres»).
            from pos_uniformes.ui.helpers.quick_sale_monedero_helper import lineas_vigencia_cambio

            lines.extend(lineas_vigencia_cambio())
            if saldo is not None:
                lines.append(tk_row("Saldo del Monedero:", f"${tk_fmt(saldo)}"))
        else:
            lines.append(tk_center("Queda parejo"))
        lines.append(tk_bot())
        lines.append("")
        lines.append("Gracias por su preferencia".center(_TW))
        return "\n".join(lines)
