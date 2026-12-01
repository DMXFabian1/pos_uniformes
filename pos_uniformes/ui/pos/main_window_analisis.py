"""La pestaña Análisis del POS principal: `AnalisisDelPOSMixin`.

`MainWindow` hereda este mixin: mismos métodos y mismo `self`. Aquí viven el
tablero de análisis, su periodo (rápido o elegido) y la exportación a archivos.

Salió de `ui/pos/main_window.py` el 2026-12-01, con el código idéntico (revisado
con el árbol de sintaxis). Una prueba que parchee algo para un método de aquí
(por ejemplo `QMessageBox`) parchea `pos_uniformes.ui.pos.main_window_analisis`.
"""

from __future__ import annotations

import csv
import json
from datetime import (
    date,
    datetime,
)
from decimal import Decimal
from pathlib import Path
from PyQt6.QtWidgets import (
    QMessageBox,
    QWidget,
)
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import (
    Compra,
    EstadoCompra,
    MovimientoInventario,
    Variante,
)
from pos_uniformes.services.libreta import exportacion_libreta_service
from pos_uniformes.ui.helpers.analytics_export_helper import (
    build_analytics_layaway_export_rows,
    build_analytics_summary_export_rows,
    build_table_export_rows,
)
from pos_uniformes.ui.helpers.analytics_period_helper import (
    is_manual_analytics_period,
    resolve_analytics_period_bounds,
)
from pos_uniformes.ui.views.analytics_view import build_analytics_tab
from pos_uniformes.utils.product_name import sanitize_product_display_name
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de


class AnalisisDelPOSMixin:
    """Métodos de `MainWindow` que viven aquí (ver el docstring del módulo)."""

    def _build_analytics_tab(self) -> QWidget:
        return build_analytics_tab(self)

    def _analytics_period_bounds(self) -> tuple[datetime, datetime]:
        return resolve_analytics_period_bounds(
            self.analytics_period_combo.currentData(),
            today=date.today(),
            manual_from=self.analytics_from_input.date().toPyDate(),
            manual_to=self.analytics_to_input.date().toPyDate(),
        )

    def _apply_analytics_quick_period(self, period_key: str) -> None:
        for index in range(self.analytics_period_combo.count()):
            if self.analytics_period_combo.itemData(index) == period_key:
                self.analytics_period_combo.setCurrentIndex(index)
                return

    def _handle_analytics_period_changed(self) -> None:
        is_manual = is_manual_analytics_period(self.analytics_period_combo.currentData())
        self.analytics_from_input.setEnabled(is_manual)
        self.analytics_to_input.setEnabled(is_manual)
        try:
            with get_session() as session:
                self._refresh_analytics(session)
        except SQLAlchemyError:
            self.status_label.setText("Estado: no se pudo refrescar la analítica.")

    def _refresh_analytics(self, session) -> None:
        """La pestaña Analítica, toda desde la Libreta (2026-11-07). La de antes
        leía la tabla `venta` del POS (8 registros de abril)."""
        from pos_uniformes.ui.helpers.analytics_tablero import refrescar

        if getattr(self, "_ana_estado", None) is None:
            return
        refrescar(self, session)

    @staticmethod
    def _analytics_export_dir() -> Path:
        output_dir = Path(__file__).resolve().parents[2] / "exports" / "analytics"
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    @staticmethod
    def _serialize_export_value(value: object) -> object:
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return value

    def _handle_export_analytics(self) -> None:
        period_start, period_end = self._analytics_period_bounds()
        selected_client_id = self.analytics_client_combo.currentData()
        try:
            with get_session() as session:
                # 06 y 07 desde la Libreta (2026-11-12): la tabla `venta` es de
                # la Caja antigua y ya no crece. Ver exportacion_libreta_service.
                sales_rows, detail_rows = exportacion_libreta_service.cargar(
                    session, period_start, period_end, cliente_id=selected_client_id
                )

                top_products_rows = build_table_export_rows(
                    self.top_products_table,
                    (
                        ("sku", 0),
                        ("producto", 1),
                        ("unidades_vendidas", 2),
                        ("ingreso", 3),
                    ),
                )
                top_clients_rows = build_table_export_rows(
                    self.analytics_clients_table,
                    (
                        ("cliente", 0),
                        ("codigo_cliente", 1),
                        ("ventas", 2),
                        ("monto", 3),
                    ),
                )
                payment_rows = build_table_export_rows(
                    self.analytics_payment_table,
                    (
                        ("metodo", 0),
                        ("ventas", 1),
                        ("monto", 2),
                    ),
                )
                stock_rows = build_table_export_rows(
                    self.analytics_stock_table,
                    (
                        ("sku", 0),
                        ("producto", 1),
                        ("stock", 2),
                        ("apartado", 3),
                        ("estado", 4),
                    ),
                )
                movement_rows = [
                    {
                        "fecha": movimiento.created_at,
                        "sku": movimiento.variante.sku if movimiento.variante is not None else None,
                        "producto": (
                            sanitize_product_display_name(movimiento.variante.producto.nombre)
                            if movimiento.variante is not None and movimiento.variante.producto is not None
                            else None
                        ),
                        "tipo": movimiento.tipo_movimiento.value,
                        "cantidad": movimiento.cantidad,
                        "stock_anterior": movimiento.stock_anterior,
                        "stock_posterior": movimiento.stock_posterior,
                        "referencia": movimiento.referencia,
                        "creado_por": _nombre_de(movimiento.creado_por),
                        "observacion": movimiento.observacion,
                    }
                    for movimiento in session.scalars(
                        select(MovimientoInventario)
                        .join(MovimientoInventario.variante)
                        .join(Variante.producto)
                        .where(
                            MovimientoInventario.created_at >= period_start,
                            MovimientoInventario.created_at < period_end,
                        )
                        .order_by(MovimientoInventario.created_at.asc())
                    )
                ]
                purchase_rows: list[dict[str, object]] = []
                purchase_detail_rows: list[dict[str, object]] = []
                for compra in session.scalars(
                    select(Compra)
                    .where(
                        Compra.estado == EstadoCompra.CONFIRMADA,
                        Compra.confirmada_at.is_not(None),
                        Compra.confirmada_at >= period_start,
                        Compra.confirmada_at < period_end,
                    )
                    .order_by(Compra.confirmada_at.asc())
                ):
                    purchase_rows.append(
                        {
                            "compra_id": compra.id,
                            "documento": compra.numero_documento,
                            "proveedor": compra.proveedor.nombre if compra.proveedor is not None else None,
                            "usuario": compra.usuario.username if compra.usuario is not None else None,
                            "estado": compra.estado.value,
                            "subtotal": compra.subtotal,
                            "total": compra.total,
                            "observacion": compra.observacion,
                            "confirmada_at": compra.confirmada_at,
                        }
                    )
                    for detalle in compra.detalles:
                        purchase_detail_rows.append(
                            {
                                "compra_id": compra.id,
                                "documento": compra.numero_documento,
                                "proveedor": compra.proveedor.nombre if compra.proveedor is not None else None,
                                "sku": detalle.variante.sku if detalle.variante is not None else None,
                                "producto": (
                                    sanitize_product_display_name(detalle.variante.producto.nombre)
                                    if detalle.variante is not None and detalle.variante.producto is not None
                                    else None
                                ),
                                "cantidad": detalle.cantidad,
                                "costo_unitario": detalle.costo_unitario,
                                "subtotal_linea": detalle.subtotal_linea,
                            }
                        )
                layaway_rows = build_analytics_layaway_export_rows(
                    active_text=self.analytics_layaway_active_label.text(),
                    pending_balance_text=self.analytics_layaway_balance_label.text(),
                    overdue_text=self.analytics_layaway_overdue_label.text(),
                    delivered_text=self.analytics_layaway_delivered_label.text(),
                )
                summary_rows = build_analytics_summary_export_rows(
                    period_label=self.analytics_period_combo.currentText(),
                    client_label="todos"
                    if selected_client_id in {None, ""}
                    else self.analytics_client_combo.currentText(),
                    total_sales=self.analytics_sales_value.text(),
                    total_tickets=self.analytics_tickets_value.text(),
                    average_ticket=self.analytics_average_value.text(),
                    total_units=self.analytics_units_value.text(),
                )

                export_sets = [
                    ("00_resumen_general", summary_rows),
                    ("01_metodos_pago", payment_rows),
                    ("02_apartados_resumen", layaway_rows),
                    ("03_top_productos", top_products_rows),
                    ("04_top_clientes", top_clients_rows),
                    ("05_stock_critico", stock_rows),
                    ("06_ventas", sales_rows),
                    ("07_detalle_ventas", detail_rows),
                    ("08_movimientos", movement_rows),
                    ("09_compras", purchase_rows),
                    ("10_detalle_compras", purchase_detail_rows),
                ]

                export_dir = self._analytics_export_dir() / datetime.now().strftime("%Y%m%d_%H%M%S")
                export_dir.mkdir(parents=True, exist_ok=True)
                for name, rows in export_sets:
                    json_path = export_dir / f"{name}.json"
                    json_path.write_text(
                        json.dumps(
                            [
                                {key: self._serialize_export_value(value) for key, value in row.items()}
                                for row in rows
                            ],
                            ensure_ascii=False,
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    csv_path = export_dir / f"{name}.csv"
                    with csv_path.open("w", newline="", encoding="utf-8") as fh:
                        if rows:
                            fieldnames = list(rows[0].keys())
                            writer = csv.DictWriter(fh, fieldnames=fieldnames)
                            writer.writeheader()
                            for row in rows:
                                writer.writerow({key: self._serialize_export_value(value) for key, value in row.items()})
                        else:
                            fh.write("")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Exportacion no generada", str(exc))
            return

        self.analytics_export_status_label.setText(f"Exportacion generada en {export_dir}.")
        QMessageBox.information(self, "Exportacion lista", f"Se generaron archivos CSV y JSON en:\n{export_dir}")
