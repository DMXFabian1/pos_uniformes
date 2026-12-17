"""Apartados en la Venta rápida: abonar y entregar (entrega 2, 2026-12-01).

- «Abono» busca primero el apartado de la clienta y abre su ventana, con lo
  que debe. Sin conexión, o si pide «Abono sin apartado», es el abono de
  siempre (`_on_abono_suelto`).
- Escanear el QR del ticket de apartado abre esa misma ventana.
- El abono viaja por la cola de la Libreta con `apartado_uuid`; entregar
  escribe directo en la base (necesita conexión) después de subir la cola,
  para que el último abono ya cuente.
- Entrega 3 (2026-12-02): el buscador tiene «Vencidos», y la ventana deja
  cancelar con el PIN del dueño. Cancelar regresa las piezas; el dinero no
  se reembolsa.

La lógica está en services/apartados/apartado_kiosko_service.py.
"""

from __future__ import annotations

import logging
from decimal import Decimal

_logger = logging.getLogger(__name__)


class ApartadoKioskoMixin:
    """Se mezcla en QuickSaleWidget. Usa de él: _employee_code/_employee_name,
    _en_linea, _on_abono_suelto, _registrar_abono, _reimprimir_venta,
    _buscar_venta_por_folio y _pedir_pin_dueno."""

    # ── abrir ───────────────────────────────────────────────────────────
    def _on_abono(self) -> None:
        from PyQt6.QtWidgets import QDialog, QMessageBox

        if not self._employee_code:
            QMessageBox.warning(self, "Sin autorizar", "Escanea primero tu QR de empleada.")
            return
        if not self._en_linea():
            # Sin red no se ve el saldo: el abono de siempre (sube después).
            self._on_abono_suelto()
            return
        from pos_uniformes.ui.dialogs.apartado_buscar_dialog import ApartadoBuscarDialog

        dialogo = ApartadoBuscarDialog(
            self, buscar=self._buscar_apartados, contar_vencidos=self._contar_apartados_vencidos
        )
        if dialogo.exec() != int(QDialog.DialogCode.Accepted):
            return
        if dialogo.suelto:
            self._on_abono_suelto()
        elif dialogo.elegido is not None:
            self._abrir_apartado(dialogo.elegido)

    def _buscar_apartados(self, texto: str, *, solo_vencidos: bool = False):
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.apartados import apartado_kiosko_service as k
        from pos_uniformes.services.ventas.folio_venta_service import es_folio

        with get_session() as session:
            if texto and es_folio(texto):
                r = k.por_folio(session, texto)
                return [r] if r is not None else []
            if solo_vencidos:
                return k.buscar_abiertos(session, texto, solo_vencidos=True, limite=200)
            return k.buscar_abiertos(session, texto)

    def _contar_apartados_vencidos(self) -> int:
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.apartados import apartado_kiosko_service as k

        with get_session() as session:
            return k.contar_vencidos(session)

    def _apartado_de_venta(self, venta):
        """El apartado formal de un renglón «apartado» de la Libreta, o None
        (los de antes de esta versión no tienen)."""
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.apartados import apartado_kiosko_service as k

        if str(getattr(venta, "tipo", "")) != "apartado":
            return None
        try:
            with get_session() as session:
                return k.por_libreta(session, int(venta.id))
        except Exception:  # noqa: BLE001 — sin la ficha se enseña la venta como antes
            _logger.exception("Apartado: no se pudo leer la ficha de la Libreta %s", getattr(venta, "id", None))
            return None

    def _abrir_apartado(self, resumen, *, venta=None) -> None:
        from pos_uniformes.ui.dialogs.apartado_dialog import ApartadoDialog

        reimprimir = None
        if venta is None and resumen.operacion_uuid:
            try:
                venta = self._buscar_venta_por_folio(resumen.folio)
            except Exception:  # noqa: BLE001
                _logger.debug("Apartado: sin la venta para reimprimir", exc_info=True)
        if venta is not None:
            reimprimir = lambda: self._reimprimir_venta(venta)  # noqa: E731
        dialogo = ApartadoDialog(
            resumen, self,
            abonar=lambda monto, tarjeta, transferencia=False: self._abonar_a_apartado(
                dialogo.resumen, monto, tarjeta, transferencia=transferencia,
            ),
            entregar=lambda: self._entregar_apartado(dialogo.resumen),
            reimprimir=reimprimir,
            cancelar=lambda: self._cancelar_apartado(dialogo.resumen, parent=dialogo),
        )
        dialogo.exec()

    # ── acciones ────────────────────────────────────────────────────────
    def _abonar_a_apartado(self, resumen, monto: Decimal, tarjeta: bool, *, transferencia: bool = False) -> str | None:
        """Encola el abono ligado a su apartado. None si quedó anotado."""
        anotado = self._registrar_abono(
            resumen.cliente, monto, pago_tarjeta=tarjeta,
            aviso="Abono registrado en su apartado", apartado_uuid=resumen.operacion_uuid,
            **({"pago_transferencia": True} if transferencia and not tarjeta else {}),
        )
        return None if anotado else "No se pudo guardar el abono; inténtalo de nuevo."

    def _entregar_apartado(self, resumen):
        """Lo marca entregado. Devuelve el resumen nuevo o el texto del problema."""
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.apartados import apartado_kiosko_service as k
        from pos_uniformes.services.libreta import libreta_local_queue_service as cola

        if not self._en_linea():
            return "Sin conexión: se puede entregar cuando vuelva la red."
        try:
            with get_session() as session:
                # El abono de hace un momento puede ir todavía en la cola.
                cola.drenar_pendientes(session)
                hecho = k.entregar(
                    session, resumen.id,
                    employee_code=str(self._employee_code or ""),
                    employee_name=str(self._employee_name or ""),
                )
                session.commit()
                return hecho
        except k.ApartadoError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Apartado: no se pudo entregar %s", resumen.id)
            return f"No se pudo entregar: {exc}"

    def _cancelar_apartado(self, resumen, *, parent=None):
        """Cancela con confirmación y PIN del dueño. None si se arrepintió;
        si no, el resumen nuevo o el texto del problema."""
        from PyQt6.QtWidgets import QMessageBox

        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.apartados import apartado_kiosko_service as k

        if not self._en_linea():
            return "Sin conexión: se puede cancelar cuando vuelva la red."
        piezas = sum(p.cantidad for p in resumen.piezas)
        respuesta = QMessageBox.question(
            parent or self,
            "Cancelar apartado",
            f"¿Cancelar el apartado de {resumen.cliente} (folio {resumen.folio})?\n\n"
            f"• Las {piezas} pieza(s) regresan al inventario.\n"
            f"• Lo abonado (${resumen.abonado:,.2f}) no se devuelve.\n\n"
            "Necesita el PIN del dueño.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return None
        if not self._pedir_pin_dueno("Para cancelar un apartado.", parent=parent):
            return None
        try:
            with get_session() as session:
                hecho = k.cancelar(
                    session, resumen.id,
                    employee_code=str(self._employee_code or ""),
                    employee_name=str(self._employee_name or ""),
                )
                session.commit()
                return hecho
        except k.ApartadoError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Apartado: no se pudo cancelar %s", resumen.id)
            return f"No se pudo cancelar: {exc}"
