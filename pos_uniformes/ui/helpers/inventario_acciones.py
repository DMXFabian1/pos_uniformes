"""Manejadores de la pestaña Inventario que salieron de `main_window.py` (tanda 5).

`main_window.py` es el coordinador y solo conecta: sus métodos
`_handle_inventory_*` siguen existiendo (los llaman el menú «⋯», la barra de
lote y las pruebas por nombre) pero delegan aquí. El código se movió tal
cual, sin cambiar lo que hace; los diálogos `_prompt_inventory_*` siguen en
la ventana.

Tanda 5 (comportamiento nuevo, en su propio commit): «Precios en lote» avisa
en rojo si algún precio baja (`armar_aviso_bajas`) y pide confirmar.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING
from uuid import uuid4

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox, QPushButton, QWidget

from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import Proveedor, RolUsuario, Usuario, Variante
from pos_uniformes.services.catalogo.catalog_service import CatalogService
from pos_uniformes.services.compras.compra_service import CompraItemInput, CompraService
from pos_uniformes.services.inventario.inventario_service import AjusteMasivoFilaInput, InventarioService
from pos_uniformes.services.inventario.inventario_precio_lote_service import (
    BajaDePrecio,
    filas_con_precio_de_base,
    leer_precios_actuales,
    precios_que_bajan,
    renglones_bajas,
    titulo_bajas,
)

from pos_uniformes.ui.helpers.inventory_selection_helper import collect_inventory_row_variant_ids

if TYPE_CHECKING:
    from pos_uniformes.ui.pos.main_window import MainWindow

logger = logging.getLogger(__name__)


def corregir_existencia(window: "MainWindow") -> None:
    """«Corregir existencia» de una talla (antes `MainWindow._handle_inventory_adjustment`)."""
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede ajustar inventario.")
        return

    try:
        data = window._prompt_inventory_adjustment_data()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(window, "Datos incompletos", str(exc))
        return
    if data is None:
        return

    variante_id = data["variante_id"]
    if not variante_id:
        QMessageBox.warning(window, "Datos incompletos", "Selecciona una presentacion.")
        return

    signed_quantity = int(data["cantidad"])
    if signed_quantity == 0:
        QMessageBox.information(window, "Sin cambios", "El stock final coincide con el stock actual.")
        return
    reference = str(data["referencia"]).strip() or f"ADJ-{uuid4().hex[:8].upper()}"
    note = str(data["observacion"]).strip() or None
    target_stock = int(data.get("stock_final", 0))

    try:
        with get_session() as session:
            user = session.get(Usuario, window.user_id)
            variante = session.get(Variante, int(variante_id))
            if user is None or variante is None:
                raise ValueError("Usuario o presentacion no encontrada.")
            InventarioService.registrar_ajuste_manual(
                session=session,
                variante=variante,
                cantidad=signed_quantity,
                usuario=user,
                referencia=reference,
                observacion=note,
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(window, "Ajuste fallido", str(exc))
        return

    window.refresh_all()
    window._set_combo_value(window.inventory_variant_combo, variante_id)
    QMessageBox.information(
        window,
        "Inventario actualizado",
        f"Ajuste {reference} aplicado correctamente. Stock final: {target_stock}.",
    )


def corregir_existencias_en_lote(window: "MainWindow") -> None:
    """«Corregir existencias» en lote (antes `MainWindow._handle_inventory_bulk_adjustment`)."""
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede ajustar inventario en lote.")
        return

    try:
        data = window._prompt_inventory_bulk_adjustment_data()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(window, "Ajuste masivo no disponible", str(exc))
        return
    if data is None:
        return

    items = [
        AjusteMasivoFilaInput(variante_id=int(item["variante_id"]), valor_capturado=int(item["valor"]))
        for item in data.get("items", [])
    ]
    if not items:
        QMessageBox.warning(window, "Sin filas", "No hay filas para ajustar en el lote.")
        return

    reference = str(data["referencia"]).strip()
    motive = str(data["motivo"]).strip() or "Ajuste masivo desde interfaz POS."
    note = str(data["observacion"]).strip() or None

    try:
        with get_session() as session:
            user = session.get(Usuario, window.user_id)
            if user is None:
                raise ValueError("Usuario no encontrado.")
            lote, preview = InventarioService.aplicar_ajuste_masivo(
                session=session,
                usuario=user,
                tipo_fuente=str(data["tipo_fuente"]),
                tipo_ajuste=str(data["tipo_ajuste"]),
                referencia=reference,
                motivo=motive,
                observacion=note,
                filas_input=items,
            )
            session.commit()
            lote_id = int(lote.id)
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(window, "Ajuste masivo fallido", str(exc))
        return

    window.refresh_all()
    QMessageBox.information(
        window,
        "Ajuste masivo aplicado",
        (
            f"Lote {reference} aplicado correctamente.\n"
            f"ID lote: {lote_id}\n"
            f"Filas: {preview.total_filas}\n"
            f"Validas: {preview.filas_validas}\n"
            f"Unidades +: {preview.unidades_positivas}\n"
            f"Unidades -: {preview.unidades_negativas}"
        ),
    )


def cambiar_precios_en_lote(window: "MainWindow") -> None:
    """«Precios en lote» (antes `MainWindow._handle_inventory_bulk_price_update`)."""
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede actualizar precios en lote.")
        return

    try:
        data = window._prompt_inventory_bulk_price_data()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(window, "Precio masivo no disponible", str(exc))
        return
    if data is None:
        return

    items = [
        (int(item["variante_id"]), Decimal(str(item["precio_nuevo"])))
        for item in data.get("items", [])
        if str(item.get("estado", "")) != "ERROR"
    ]
    if not items:
        QMessageBox.warning(window, "Sin filas", "No hay filas validas para actualizar precio en el lote.")
        return

    # Tanda 5: si algún precio baja, aviso en rojo y Cancelar por defecto.
    # Se compara contra el precio de la base AHORA, no contra el snapshot de
    # la pestaña (puede tener horas y otra PC pudo subirlo mientras tanto).
    filas, cambiaron = filas_con_precio_de_base(
        window.inventory_filtered_rows, _precios_en_base([variante_id for variante_id, _ in items])
    )
    bajas = precios_que_bajan(items, filas)
    if bajas:
        cambiaron_y_bajan = sum(1 for baja in bajas if baja.variante_id in set(cambiaron))
        if not confirmar_bajas_de_precio(window, bajas, cambiaron=cambiaron_y_bajan):
            return

    reference = str(data["referencia"]).strip()
    motive = str(data["motivo"]).strip() or "Cambio masivo de precio desde interfaz POS."
    note = str(data["observacion"]).strip() or None

    try:
        with get_session() as session:
            user = session.get(Usuario, window.user_id)
            if user is None:
                raise ValueError("Usuario no encontrado.")
            resumen = CatalogService.aplicar_cambio_masivo_precio(
                session=session,
                usuario=user,
                referencia=reference,
                motivo=motive,
                observacion=note,
                precios_por_variante=items,
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(window, "Precio masivo fallido", str(exc))
        return

    window.refresh_all()
    QMessageBox.information(
        window,
        "Precio masivo aplicado",
        (
            f"Lote {reference} aplicado correctamente.\n"
            f"Filas: {resumen['total_filas']}\n"
            f"Actualizadas: {resumen['aplicadas']}\n"
            f"Suben: {resumen['suben']}\n"
            f"Bajan: {resumen['bajan']}\n"
            f"Sin cambios: {resumen['sin_cambios']}"
        ),
    )


def _precios_en_base(variante_ids: list[int]) -> dict[int, dict[str, object]]:
    """Precios de la base en una sesión corta; si no se puede leer, {} (se usa el snapshot)."""
    try:
        with get_session() as session:
            return leer_precios_actuales(session, variante_ids)
    except Exception:  # noqa: BLE001 — sin la lectura, se avisa con lo que hay en pantalla
        logger.warning("Precios en lote: no se pudo leer el precio actual de la base.", exc_info=True)
        return {}


def conteo_fisico_viejo(window: "MainWindow") -> None:
    """«Conteo físico» viejo, escondido desde la tanda 5 (antes `MainWindow._handle_inventory_count`)."""
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede realizar conteos fisicos.")
        return

    try:
        data = window._prompt_inventory_count_data()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(window, "Conteo no disponible", str(exc))
        return
    if data is None:
        return

    conteos = list(data.get("conteos", []))
    if not conteos:
        QMessageBox.information(window, "Sin diferencias", "No se detectaron diferencias entre sistema y conteo.")
        return

    reference = str(data["referencia"]).strip() or f"CONTEO-{uuid4().hex[:8].upper()}"
    note = str(data["observacion"]).strip() or "Conteo fisico desde interfaz POS."
    todos_variante_ids: list[int] = [int(v) for v in data.get("todos_variante_ids", [])]

    try:
        with get_session() as session:
            user = session.get(Usuario, window.user_id)
            if user is None:
                raise ValueError("Usuario no encontrado.")
            now = datetime.now(tz=timezone.utc)
            applied_ids: set[int] = set()
            for row in conteos:
                variante = session.get(Variante, int(row["variante_id"]))
                if variante is None:
                    raise ValueError("Presentacion no encontrada durante el conteo.")
                InventarioService.registrar_ajuste_manual(
                    session=session,
                    variante=variante,
                    cantidad=int(row["delta"]),
                    usuario=user,
                    referencia=reference,
                    observacion=(
                        f"{note} Stock sistema {row['stock_sistema']} -> contado {row['stock_contado']}."
                    ),
                )
                variante.ultimo_conteo_at = now
                applied_ids.add(int(row["variante_id"]))
            for variante_id in todos_variante_ids:
                if variante_id not in applied_ids:
                    v = session.get(Variante, variante_id)
                    if v is not None:
                        v.ultimo_conteo_at = now
            session.commit()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(window, "Conteo fallido", str(exc))
        return

    window.refresh_all()
    QMessageBox.information(
        window,
        "Conteo aplicado",
        f"Conteo {reference} aplicado correctamente. Filas ajustadas: {len(conteos)}.",
    )



def registrar_entrada(window: "MainWindow") -> None:
    """«Registrar entrada» de mercancía (antes `MainWindow._handle_purchase`)."""
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede registrar compras.")
        return
    try:
        data = window._prompt_purchase_data()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(window, "Datos incompletos", str(exc))
        return
    if data is None:
        return

    proveedor_id = data["proveedor_id"]
    variante_id = data["variante_id"]
    document = str(data["documento"]).strip() or f"COMP-{uuid4().hex[:8].upper()}"
    cost_text = str(data["costo"]).strip()
    if not proveedor_id or not variante_id:
        QMessageBox.warning(window, "Datos incompletos", "Selecciona proveedor y presentacion.")
        return
    if not cost_text:
        QMessageBox.warning(window, "Datos incompletos", "Captura el costo unitario.")
        return

    try:
        costo = Decimal(cost_text)
        if costo < 0:
            raise ValueError
    except (InvalidOperation, ValueError):
        QMessageBox.warning(window, "Costo invalido", "El costo unitario debe ser un numero positivo.")
        return

    try:
        with get_session() as session:
            proveedor = session.get(Proveedor, int(proveedor_id))
            usuario = session.get(Usuario, window.user_id)
            if proveedor is None or usuario is None:
                raise ValueError("Proveedor o usuario no encontrado.")
            compra = CompraService.crear_borrador(
                session=session,
                proveedor=proveedor,
                usuario=usuario,
                numero_documento=document,
                items=[
                    CompraItemInput(
                        variante_id=int(variante_id),
                        cantidad=int(data["cantidad"]),
                        costo_unitario=costo,
                    )
                ],
            )
            CompraService.confirmar_compra(session, compra)
            session.commit()
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(window, "Compra fallida", str(exc))
        return

    window.refresh_all()
    QMessageBox.information(window, "Compra registrada", f"Compra {document} confirmada correctamente.")


def imprimir_etiquetas_elegidas(window: "MainWindow") -> None:
    """Etiqueta de la talla elegida, o lote si son varias (antes `MainWindow._handle_inventory_print_label`)."""
    selected_variant_ids = window._selected_inventory_variant_ids()
    if len(selected_variant_ids) > 1:
        window._handle_inventory_print_label_batch(selected_variant_ids)
        return

    variante_id = (
        selected_variant_ids[0]
        if len(selected_variant_ids) == 1
        else window.inventory_variant_combo.currentData()
    )
    if not variante_id:
        QMessageBox.warning(
            window,
            "Sin presentacion",
            "Selecciona una presentacion para preparar la impresion de su etiqueta.",
        )
        return

    window._open_inventory_label_dialog_for_variant(int(variante_id))


def imprimir_etiquetas_filtradas(window: "MainWindow") -> None:
    """Etiquetas de todo lo filtrado (antes `MainWindow._handle_inventory_print_visible_labels`)."""
    visible_variant_ids = collect_inventory_row_variant_ids(window.inventory_filtered_rows)
    if not visible_variant_ids:
        QMessageBox.warning(
            window,
            "Sin resultados",
            "No hay presentaciones visibles en Inventario para preparar etiquetas.",
        )
        return
    if len(visible_variant_ids) == 1:
        window._open_inventory_label_dialog_for_variant(int(visible_variant_ids[0]))
        return
    window._handle_inventory_print_label_batch(visible_variant_ids)


# ── Aviso de precio que baja (tanda 5) ─────────────────────────────────────

ROJO = "#b3261e"
TEXTO_CONFIRMAR_BAJA = "Sí, bajar precios"


def armar_aviso_bajas(
    parent: QWidget | None, bajas: list[BajaDePrecio], *, cambiaron: int = 0
) -> tuple[QMessageBox, QPushButton]:
    """El aviso en rojo con la lista; Cancelar es el botón por defecto (y Esc)."""
    from html import escape

    caja = QMessageBox(parent)
    caja.setObjectName("invAvisoBaja")
    # Sin el triángulo del sistema: la norma del POS usa emojis como iconos.
    caja.setIcon(QMessageBox.Icon.NoIcon)
    caja.setWindowTitle("Hay precios que bajan")
    caja.setTextFormat(Qt.TextFormat.RichText)
    renglones = "<br>".join(escape(r) for r in renglones_bajas(bajas))
    caja.setText(
        f"<p style='color:{ROJO}; font-weight:800; font-size:15px'>🔻 {escape(titulo_bajas(len(bajas)))}</p>"
        f"<p style='color:{ROJO}; font-weight:600'>{renglones}</p>"
        f"{_nota_cambiaron(cambiaron)}"
        "<p>La regla de la tienda es no bajar precios salvo que el dueño lo marque.<br>"
        "¿Los bajas de todos modos?</p>"
    )
    bajar = caja.addButton(TEXTO_CONFIRMAR_BAJA, QMessageBox.ButtonRole.DestructiveRole)
    bajar.setObjectName("invBajarPrecios")
    cancelar = caja.addButton(QMessageBox.StandardButton.Cancel)
    cancelar.setText("Cancelar")
    cancelar.setObjectName("invCancelarBaja")
    # Cancelar se ve como la acción principal; bajar, como peligro (letra roja, sin relleno).
    caja.setStyleSheet(
        "QPushButton#invCancelarBaja { background: #6b1f3a; color: white; border: none; border-radius: 12px;"
        " min-height: 40px; padding: 0 22px; font-weight: 800; }"
        "QPushButton#invCancelarBaja:hover { background: #84284a; }"
        f"QPushButton#invBajarPrecios {{ background: transparent; color: {ROJO}; border: 1px solid #efc4ba;"
        " border-radius: 12px; min-height: 40px; padding: 0 18px; font-weight: 700; }"
        "QPushButton#invBajarPrecios:hover { background: #fef0ee; }"
    )
    caja.setDefaultButton(cancelar)
    caja.setEscapeButton(cancelar)
    return caja, bajar


def _nota_cambiaron(cambiaron: int) -> str:
    """Si el precio de la base no es el que se veía en la pestaña, decirlo."""
    if cambiaron <= 0:
        return ""
    if cambiaron == 1:
        texto = "1 de estos precios cambió desde que se cargó Inventario; se compara con el de ahora."
    else:
        texto = f"{cambiaron:,} de estos precios cambiaron desde que se cargó Inventario; se comparan con los de ahora."
    return f"<p style='color:{ROJO}'>{texto}</p>"


def confirmar_bajas_de_precio(parent: QWidget | None, bajas: list[BajaDePrecio], *, cambiaron: int = 0) -> bool:
    """True solo si eligieron «Sí, bajar precios»; cerrar o Cancelar no cambia nada."""
    caja, bajar = armar_aviso_bajas(parent, bajas, cambiaron=cambiaron)
    caja.exec()
    return caja.clickedButton() is bajar



# ── Conteos por jornada (tanda 5) ──────────────────────────────────────────


def abrir_conteos_por_jornada(window: "MainWindow") -> None:
    """«⋯ → Existencias → Conteos por jornada»: la ventana del dueño para los conteos.

    Decisión 3 de Daniel: el «Conteo físico» viejo del POS no dejaba rastro en
    las jornadas; ahora se abre el Historial de conteos (el mismo del kiosko):
    cada escuela con su último conteo, comparar contra el anterior, revisar y
    sacar el pedido. Contar se sigue haciendo por jornada en el kiosko. El
    diálogo viejo se queda escondido (`_handle_inventory_count`).
    """
    if window.current_role != RolUsuario.ADMIN:
        QMessageBox.warning(window, "Sin permisos", "Solo ADMIN puede ver los conteos por jornada.")
        return
    from pos_uniformes.ui.dialogs.conteo_historial_dialog import abrir_historial_conteos

    abrir_historial_conteos(window)
