"""«⭐ Ligar clienta» en MOVIMIENTOS de la Libreta del kiosko (2026-12-04).
Solo con el gafete del dueño (VEND-1), como «Cambiar pago» y «Reasignar».

Dany: «me gustaría tener acceso desde mi Libreta, que es algo que uso más».
Es la misma herramienta que la pestaña «Ligar venta» de la Oficina: la venta
se cobró sin clienta (casi siempre porque se registró después de pagar) y
aquí se le liga para que gane su Monedero. Las reglas viven en
`services/fidelizacion/ligar_venta_service.py`; aquí solo el botón, elegir a
la clienta (el mismo «¿Quién compra?» de la Venta rápida, sin el alta) y la
confirmación con «Cancelar» por defecto.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from PyQt6.QtWidgets import QDialog, QMessageBox, QPushButton

from pos_uniformes.services.fidelizacion import ligar_venta_service as lig
from pos_uniformes.services.fidelizacion import monedero_service as mon

logger = logging.getLogger(__name__)

TEXTO_BOTON = "⭐ Ligar clienta"
MOTIVO = "Ligada desde la Libreta del kiosko (se registró después de cobrar)"
PASO_WHATSAPP = "Revisa el mensaje del Monedero y da Enviar"


def crear_boton(ventana) -> QPushButton:
    boton = QPushButton(TEXTO_BOTON)
    boton.setObjectName("libretaAccion")
    boton.setAutoDefault(False)
    boton.setMinimumHeight(42)
    boton.setToolTip("La venta se cobró sin clienta: ligarla para que gane su Monedero.")
    boton.setVisible(False)
    boton.clicked.connect(lambda _checked=False: al_tocar(ventana))
    return boton


def se_ofrece(row, *, es_dueno: bool) -> bool:
    """Solo el dueño, solo en ventas que aún no tienen clienta."""
    if row is None or not es_dueno:
        return False
    return str(getattr(row, "tipo", None) or "venta") == "venta" and getattr(row, "cliente_id", None) is None


def actualizar_boton(boton: QPushButton | None, row, *, es_dueno: bool) -> None:
    if boton is None:
        return
    boton.setVisible(se_ofrece(row, es_dueno=es_dueno))
    # Sin id (aún en la cola sin red) se ve, pero apagado.
    boton.setEnabled(getattr(row, "id", None) is not None)


def texto_confirmacion(r: lig.Revision) -> tuple[str, str]:
    """(pregunta, detalle) antes de ligar."""
    pregunta = f"¿Ligar la venta #{r.venta_id} (${r.total:,.2f}) a {r.cliente_nombre}?"
    if r.sin_monedero_por:
        detalle = f"Se liga, pero no gana Monedero: {r.sin_monedero_por}."
    else:
        detalle = f"Gana ${r.cashback:,.2f} de Monedero" + (f" ({r.programa})." if r.programa else ".")
    return pregunta, detalle + "\nQueda anotado en la venta y en la ficha de la clienta."


def avisar_por_whatsapp(
    ventana, *, cliente_id: int, abono, venta_id: int, movimiento_id: int | None = None, usuario_id: int | None = None
) -> str:
    """Abre el chat de la clienta con el aviso de su Monedero ya escrito
    (Dany eligió «WhatsApp del kiosko, un toque», 2026-12-04): él da Enviar.
    Devuelve una frase para el aviso final ("" si no hubo qué abrir).

    Antes de abrir se limpia el portapapeles: la ventana de WhatsApp pega
    sola la imagen que encuentre ahí (es para la credencial) y no debe pegar
    una credencial vieja en este chat.

    Si el chat se abrió, se anota en el Centro de WhatsApp (firma
    `usuario_id`, o el primer ADMIN si se ligó desde la Libreta)."""
    from PyQt6.QtWidgets import QApplication

    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.fidelizacion import aviso_monedero_ligado as aviso
    from pos_uniformes.ui.helpers.abrir_consultas import abrir_whatsapp_web

    try:
        with get_session() as session:
            listo = aviso.preparar(session, cliente_id=int(cliente_id), abono=abono, venta_id=int(venta_id))
    except Exception:  # noqa: BLE001 — el aviso es extra: la venta ya quedó ligada
        logger.exception("Ligar clienta: no se pudo preparar el WhatsApp de la clienta %s", cliente_id)
        return "No se pudo preparar el WhatsApp; avísale tú."
    if listo is None:
        return "No tiene un teléfono de 10 dígitos para WhatsApp." if Decimal(str(abono or 0)) > 0 else ""
    QApplication.clipboard().clear()
    if not abrir_whatsapp_web(listo.url_web, ventana, paso=PASO_WHATSAPP):
        return "No se pudo abrir WhatsApp; avísale tú."
    try:
        with get_session() as session:
            if aviso.anotar_en_centro(session, listo, movimiento_id=movimiento_id, usuario_id=usuario_id) is not None:
                session.commit()
    except Exception:  # noqa: BLE001 — anotarlo es extra: el chat ya se abrió
        logger.exception("Ligar clienta: no se pudo anotar el aviso en el Centro de WhatsApp (mov %s)", movimiento_id)
    return "Se abrió su WhatsApp con el mensaje: revisa y da Enviar."


def _fila_elegida(ventana):
    rows = list(getattr(ventana, "_libreta_rows_pintadas", []) or [])
    idx = ventana.libreta_table.currentRow()
    return rows[idx] if 0 <= idx < len(rows) else None


def _elegir_clienta(ventana):
    """El «¿Quién compra?» de siempre, sin registrar y con las más nuevas arriba."""
    from pos_uniformes.database.connection import get_session
    from pos_uniformes.services.clientes import identidad_service
    from pos_uniformes.ui.dialogs.cliente_rapido_dialog import ClienteRapidoDialog

    with get_session() as session:
        sugeridos = [identidad_service._a_encontrado(c) for c in lig.clientes_recientes(session, limite=8)]

    def buscar(texto):
        with get_session() as session:
            return identidad_service.buscar_clientes(session, texto)

    def registrar(*_a):  # no se ofrece (permitir_alta=False)
        raise ValueError("Para registrar a una clienta nueva usa la Venta rápida.")

    dialogo = ClienteRapidoDialog(
        ventana,
        buscar=buscar,
        registrar=registrar,
        permitir_alta=False,
        titulo="¿De quién es esta venta?",
        subtitulo="Elige a la clienta. Si se acaba de registrar, está hasta arriba.",
        sugeridos=sugeridos,
    )
    if dialogo.exec() != int(QDialog.DialogCode.Accepted) or dialogo.elegido is None:
        return None
    return dialogo.elegido


def _confirmar(ventana, pregunta: str, detalle: str) -> bool:
    caja = QMessageBox(ventana)
    caja.setIcon(QMessageBox.Icon.Question)
    caja.setWindowTitle("Ligar clienta")
    caja.setText(pregunta)
    caja.setInformativeText(detalle)
    si = caja.addButton("Ligar", QMessageBox.ButtonRole.AcceptRole)
    cancelar = caja.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    caja.setDefaultButton(cancelar)
    caja.setEscapeButton(cancelar)
    caja.exec()
    return caja.clickedButton() is si


def al_tocar(ventana) -> None:
    from pos_uniformes.database.connection import get_session

    if not getattr(ventana, "_libreta_is_owner", False):
        return
    row = _fila_elegida(ventana)
    if row is None:
        QMessageBox.information(ventana, "Sin selección", "Elige en MOVIMIENTOS la venta que quieres ligar.")
        return
    if getattr(row, "id", None) is None:
        QMessageBox.information(
            ventana, "Aún sin sincronizar",
            "Esa venta todavía no sube al servidor; presiona Actualizar en un momento e inténtalo de nuevo.",
        )
        return
    actor = str(getattr(ventana, "_libreta_code", None) or "")
    try:
        clienta = _elegir_clienta(ventana)
        if clienta is None:
            return
        with get_session() as session:
            revision = lig.revisar(session, venta_id=int(row.id), cliente_id=int(clienta.id))
        pregunta, detalle = texto_confirmacion(revision)
        if not _confirmar(ventana, pregunta, detalle):
            return
        with get_session() as session:
            hecho = lig.ligar_por_dueno(
                session, venta_id=int(row.id), cliente_id=int(clienta.id), actor=actor, motivo=MOTIVO
            )
            session.commit()
    except (mon.MonederoError, PermissionError) as exc:
        QMessageBox.information(ventana, "No se pudo", str(exc))
        return
    except Exception as exc:  # noqa: BLE001 — se le dice al dueño, no se cae el kiosko
        logger.exception("Libreta: no se pudo ligar la venta %s", getattr(row, "id", None))
        QMessageBox.warning(ventana, "No se pudo", str(exc))
        return
    mensaje = f"Venta #{hecho.venta_id} ligada a {hecho.cliente_nombre}"
    mensaje += f": ganó ${hecho.cashback:,.2f} de Monedero." if hecho.cashback > 0 else "."
    set_status = getattr(ventana, "_set_status", None)
    if set_status is not None:
        set_status(mensaje)
    refrescar = getattr(ventana, "_refresh_libreta_view", None)
    if refrescar is not None:
        refrescar()
    QMessageBox.information(ventana, "Ligar clienta", mensaje)
    # Después del aviso, para que la ventana de WhatsApp quede al frente.
    whatsapp = avisar_por_whatsapp(
        ventana, cliente_id=hecho.cliente_id, abono=hecho.cashback, venta_id=hecho.venta_id,
        movimiento_id=hecho.movimiento_id,
    )
    if whatsapp and set_status is not None:
        set_status(f"{mensaje} {whatsapp}")
