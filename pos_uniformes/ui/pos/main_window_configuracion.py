"""La pestaña Configuración del POS principal: `ConfiguracionDelPOSMixin`.

`MainWindow` hereda este mixin: mismos métodos y mismo `self`. Aquí viven
usuarios, proveedores, clientes (ficha, QR, credencial, WhatsApp), empleadas
(detalle, ventas del día, ranking, PIN, gafete), datos del negocio y logo,
marketing, plantillas de WhatsApp y respaldos.

Salió de `ui/pos/main_window.py` el 2026-12-01, con el código idéntico (revisado
con el árbol de sintaxis). Una prueba que parchee algo para un método de aquí
(por ejemplo `get_session`) parchea `pos_uniformes.ui.pos.main_window_configuracion`.
"""

from __future__ import annotations

from datetime import (
    date,
    datetime,
)
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
import webbrowser
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QWidget,
)
from pos_uniformes.database.connection import (
    engine,
    get_session,
)
from pos_uniformes.database.models import (
    Cliente,
    Empleada,
    RolUsuario,
    Usuario,
)
from pos_uniformes.services.acceso.auth_service import AuthService
from pos_uniformes.services.respaldos.backup_service import (
    read_automatic_backup_status,
    backup_output_dir,
    format_size,
    list_backups,
)
from pos_uniformes.services.negocio.business_settings_service import (
    BusinessSettingsInput,
    BusinessSettingsService,
)
from pos_uniformes.services.configuracion.settings_business_action_service import (
    load_settings_business_form_snapshot,
    save_settings_business_payload,
)
from pos_uniformes.services.empleadas.employee_activity_service import (
    build_employee_activity_empty_snapshot,
    build_employee_activity_state,
    build_employee_activity_sort_key,
    load_employee_activity_snapshot,
    load_employee_activity_snapshots,
)
from pos_uniformes.services.empleadas.employee_sales_history_service import (
    list_employee_day_sale_rows,
    load_employee_sale_detail_snapshot,
)
from pos_uniformes.services.empleadas.employee_ranking_service import build_ranking_period_dates
from pos_uniformes.ui.helpers.settings_employee_ranking_helper import build_libreta_ranking_view
from pos_uniformes.services.empleadas.employee_identity_service import EmployeeIdentityService
from pos_uniformes.services.clientes.customer_card_service import (
    COLOR_ESTANDAR_PRIMARIO,
    COLOR_ESTANDAR_SECUNDARIO,
    CustomerCardRenderInput,
    CustomerCardService,
)
from pos_uniformes.services.empleadas.employee_card_service import EmployeeCardService
from pos_uniformes.services.configuracion.settings_backup_action_service import (
    create_settings_backup,
    open_settings_backup_folder,
    restore_settings_backup,
)
from pos_uniformes.services.configuracion.settings_client_action_service import generate_settings_client_qr
from pos_uniformes.services.configuracion.settings_cliente_admin_actions import (
    alternar_estado,
    cargar_ficha,
    crear_cliente,
    editar_cliente,
    tipos_para_combo,
)
from pos_uniformes.services.clientes.identidad_service import (
    CoincidenciasPorConfirmarError,
    TelefonoInvalidoError,
    mensaje_telefono_ya_registrado,
)
from pos_uniformes.ui.dialogs.cliente_admin_dialogs import (
    prompt_cliente_ficha,
    prompt_motivo,
)
from pos_uniformes.ui.dialogs.cliente_ficha_dialog import (
    construir_ficha_dialog,
    etiqueta_origen,
)
from pos_uniformes.services.clientes import admin_service
from pos_uniformes.services.clientes.ficha_service import cargar_ficha as cargar_ficha_cliente
from pos_uniformes.services.configuracion.settings_supplier_action_service import (
    create_settings_supplier,
    load_settings_supplier_prompt_snapshot,
    toggle_settings_supplier,
    update_settings_supplier,
)
from pos_uniformes.services.configuracion.settings_whatsapp_template_service import (
    build_default_settings_whatsapp_templates,
    build_settings_whatsapp_template_map,
    render_settings_whatsapp_template,
    resolve_settings_whatsapp_templates,
)
from pos_uniformes.services.configuracion.settings_user_action_service import (
    change_settings_user_password,
    change_settings_user_role,
    create_settings_user,
    load_settings_user_prompt_snapshot,
    toggle_settings_user,
    update_settings_user,
)
from pos_uniformes.services.configuracion.settings_employee_action_service import (
    create_settings_employee,
    generate_settings_employee_card,
    generate_settings_employee_qr,
    load_settings_employee_prompt_snapshot,
    set_settings_employee_pin,
    toggle_settings_employee,
    update_settings_employee,
)
from pos_uniformes.services.compras.supplier_service import SupplierService
from pos_uniformes.services.acceso.user_service import UserService
from pos_uniformes.ui.dialogs.settings_dialogs import (
    build_backup_settings_dialog,
    build_business_settings_dialog,
    build_clients_settings_dialog,
    build_employees_settings_dialog,
    build_marketing_settings_dialog,
    build_suppliers_settings_dialog,
    build_whatsapp_settings_dialog,
    build_users_settings_dialog,
)
from pos_uniformes.ui.dialogs.settings_prompt_dialogs import (
    prompt_employee_data,
    prompt_employee_pin,
    prompt_client_whatsapp_data,
    prompt_create_user_data,
    prompt_edit_user_data,
    prompt_password_change,
    prompt_role_change,
    prompt_supplier_data,
)
from pos_uniformes.ui.helpers.settings_backup_helper import (
    build_settings_backup_error_view,
    build_settings_backup_view,
)
from pos_uniformes.ui.helpers.settings_backup_feedback_helper import (
    build_settings_backup_guard_feedback,
    build_settings_backup_restore_confirmation,
    build_settings_backup_result_feedback,
)
from pos_uniformes.ui.helpers.settings_business_feedback_helper import (
    build_settings_business_guard_feedback,
    build_settings_business_result_feedback,
)
from pos_uniformes.ui.helpers.settings_backup_selection_helper import resolve_selected_settings_backup_path
from pos_uniformes.ui.helpers.settings_crm_feedback_helper import (
    build_settings_client_guard_feedback,
    build_settings_client_result_feedback,
    build_settings_employee_guard_feedback,
    build_settings_employee_result_feedback,
    build_settings_supplier_guard_feedback,
    build_settings_supplier_result_feedback,
)
from pos_uniformes.ui.helpers.settings_crm_selection_helper import (
    resolve_selected_settings_client_id,
    resolve_selected_settings_employee_id,
    resolve_selected_settings_supplier_id,
)
from pos_uniformes.ui.helpers.settings_clients_helper import (
    CLIENTES_ADMIN_COLUMNAS,
    COLUMNA_CREDENCIAL,
    COLUMNA_ESTADO,
    COLUMNA_QR,
    build_clientes_admin_view,
    build_settings_clients_error_view,
)
from pos_uniformes.ui.helpers.settings_employees_helper import (
    build_settings_employees_error_view,
    build_settings_employees_view,
)
from pos_uniformes.ui.helpers.settings_suppliers_helper import (
    build_settings_suppliers_error_view,
    build_settings_suppliers_view,
)
from pos_uniformes.ui.helpers.settings_users_helper import (
    build_settings_users_error_view,
    build_settings_users_view,
)
from pos_uniformes.ui.helpers.settings_user_feedback_helper import (
    build_settings_user_guard_feedback,
    build_settings_user_result_feedback,
)
from pos_uniformes.ui.helpers.settings_user_selection_helper import resolve_selected_settings_user_id
from pos_uniformes.ui.helpers.settings_whatsapp_preview_helper import build_settings_whatsapp_preview_text
from pos_uniformes.ui.helpers.tabla_lote_helper import (
    set_table_badge_style as _set_table_badge_style,
    table_item as _table_item,
)
from pos_uniformes.ui.views.settings_view import build_settings_tab
from pos_uniformes.utils.date_format import (
    format_display_date,
    format_display_datetime,
)
from pos_uniformes.utils.qr_generator import QrGenerator


class ConfiguracionDelPOSMixin:
    """Métodos de `MainWindow` que viven aquí (ver el docstring del módulo)."""

    def _build_settings_tab(self) -> QWidget:
        return build_settings_tab(self)

    def _refresh_settings_backups(self) -> None:
        backup_dir = backup_output_dir()
        automatic_status = None
        try:
            automatic = read_automatic_backup_status(backup_dir)
        except Exception as exc:  # noqa: BLE001
            automatic = None
            automatic_status = {
                "last_run_at": None,
                "last_success_at": None,
                "backup_name": None,
                "retention_days": None,
                "last_error": f"Estado automatico invalido: {exc}",
            }
        else:
            if automatic is not None:
                automatic_status = {
                    "last_run_at": automatic.last_run_at,
                    "last_success_at": automatic.last_success_at,
                    "backup_name": automatic.last_backup_path.name if automatic.last_backup_path else None,
                    "retention_days": automatic.retention_days,
                    "last_error": automatic.last_error,
                }
        try:
            backups = list_backups(backup_dir)
        except Exception as exc:  # noqa: BLE001
            backup_view = build_settings_backup_error_view(
                backup_dir=str(backup_dir),
                error_message=str(exc),
                automatic_status=automatic_status,
            )
            self.settings_backup_location_label.setText(backup_view.location_label)
            self.settings_backup_status_label.setText(backup_view.status_label)
            self.settings_backup_automatic_status_label.setText(backup_view.automatic_status_label)
            self.settings_backup_automatic_detail_label.setText(backup_view.automatic_detail_label)
            self.settings_backup_table.setRowCount(len(backup_view.rows))
            return

        backup_view = build_settings_backup_view(
            backup_dir=str(backup_dir),
            backups=[
                {
                    "path_value": str(backup.path),
                    "name": backup.path.name,
                    "format_label": "Dump" if backup.dump_format == "custom" else "SQL",
                    "modified_label": format_display_datetime(backup.modified_at),
                    "size_label": format_size(backup.size_bytes),
                    "restorable_label": "Si" if backup.dump_format == "custom" else "No",
                }
                for backup in backups
            ],
            automatic_status=automatic_status,
        )
        self.settings_backup_location_label.setText(backup_view.location_label)
        self.settings_backup_automatic_status_label.setText(backup_view.automatic_status_label)
        self.settings_backup_automatic_detail_label.setText(backup_view.automatic_detail_label)
        self.settings_backup_table.setRowCount(len(backup_view.rows))
        for row_index, backup_row in enumerate(backup_view.rows):
            for column_index, value in enumerate(backup_row.values):
                item = _table_item(value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, backup_row.path_value)
                self.settings_backup_table.setItem(row_index, column_index, item)
        self.settings_backup_table.resizeColumnsToContents()
        self.settings_backup_status_label.setText(backup_view.status_label)

    def _open_users_settings_dialog(self) -> None:
        if self.settings_users_dialog is None:
            self.settings_users_dialog = build_users_settings_dialog(self)

        self._refresh_settings_users()
        self.settings_users_dialog.show()
        self.settings_users_dialog.raise_()
        self.settings_users_dialog.activateWindow()

    def _open_suppliers_settings_dialog(self) -> None:
        if self.settings_suppliers_dialog is None:
            self.settings_suppliers_dialog = build_suppliers_settings_dialog(self)

        self._refresh_settings_suppliers()
        self.settings_suppliers_dialog.show()
        self.settings_suppliers_dialog.raise_()
        self.settings_suppliers_dialog.activateWindow()

    def _open_clients_settings_dialog(self) -> None:
        if self.settings_clients_dialog is None:
            self.settings_clients_dialog = build_clients_settings_dialog(self)

        self._refresh_settings_clients()
        self.settings_clients_dialog.show()
        self.settings_clients_dialog.raise_()
        self.settings_clients_dialog.activateWindow()

    def _open_employees_settings_dialog(self) -> None:
        if self.settings_employees_dialog is None:
            self.settings_employees_dialog = build_employees_settings_dialog(self)

        self.settings_employee_amounts_visible = False
        self._refresh_settings_employees()
        self.settings_employees_dialog.show()
        self.settings_employees_dialog.raise_()
        self.settings_employees_dialog.activateWindow()

    def _open_business_settings_dialog(self) -> None:
        if self.settings_business_dialog is None:
            self.settings_business_dialog = build_business_settings_dialog(self)

        self._refresh_business_settings_form()
        self.settings_business_dialog.show()
        self.settings_business_dialog.raise_()
        self.settings_business_dialog.activateWindow()

    def _open_marketing_settings_dialog(self) -> None:
        if self.settings_marketing_dialog is None:
            self.settings_marketing_dialog = build_marketing_settings_dialog(self)

        self._refresh_business_settings_form()
        self.settings_marketing_dialog.show()
        self.settings_marketing_dialog.raise_()
        self.settings_marketing_dialog.activateWindow()

    def _open_whatsapp_settings_dialog(self) -> None:
        if self.settings_whatsapp_dialog is None:
            self.settings_whatsapp_dialog = build_whatsapp_settings_dialog(self)

        self._refresh_business_settings_form()
        self.settings_whatsapp_dialog.show()
        self.settings_whatsapp_dialog.raise_()
        self.settings_whatsapp_dialog.activateWindow()

    def _open_backup_settings_dialog(self) -> None:
        if self.settings_backup_dialog is None:
            self.settings_backup_dialog = build_backup_settings_dialog(self)

        self._refresh_settings_backups()
        self.settings_backup_dialog.show()
        self.settings_backup_dialog.raise_()
        self.settings_backup_dialog.activateWindow()

    def _open_monederos_settings_dialog(self) -> None:
        from pos_uniformes.ui.dialogs.monederos_dialog import open_monederos_dialog

        open_monederos_dialog(self, usuario_id=self.user_id)

    def _open_centro_whatsapp_dialog(self) -> None:
        from pos_uniformes.ui.dialogs.centro_whatsapp_dialog import open_centro_whatsapp_dialog

        open_centro_whatsapp_dialog(self, usuario_id=self.user_id)

    def _open_meilisearch_settings_dialog(self) -> None:
        from pos_uniformes.ui.dialogs.meilisearch_settings_dialog import open_meilisearch_settings_dialog
        open_meilisearch_settings_dialog(self)

    def _refresh_business_settings_form(self) -> None:
        try:
            with get_session() as session:
                defaults = build_default_settings_whatsapp_templates()
                snapshot = load_settings_business_form_snapshot(
                    session,
                    default_templates=defaults,
                )
                self.settings_business_name_input.setText(snapshot.business_name)
                self.settings_business_logo_input.setText(snapshot.logo_path)
                self._refresh_business_logo_preview(snapshot.logo_path)
                self.settings_marketing_review_days_spin.setValue(snapshot.loyalty_review_window_days)
                self.settings_marketing_leal_spend_spin.setValue(snapshot.leal_spend_threshold)
                self.settings_business_phone_input.setText(snapshot.phone)
                self.settings_business_address_input.setPlainText(snapshot.address)
                self.settings_business_footer_input.setPlainText(snapshot.footer)
                self.settings_business_transfer_bank_input.setText(snapshot.transfer_bank)
                self.settings_business_transfer_beneficiary_input.setText(snapshot.transfer_beneficiary)
                self.settings_business_transfer_clabe_input.setText(snapshot.transfer_clabe)
                self.settings_business_transfer_instructions_input.setPlainText(snapshot.transfer_instructions)
                self.settings_business_promo_code_input.clear()
                self.settings_business_promo_code_input.setPlaceholderText(
                    "Deja vacio para conservar el codigo actual"
                )
                self.settings_whatsapp_layaway_reminder_input.setPlainText(snapshot.whatsapp_layaway_reminder)
                self.settings_whatsapp_layaway_liquidated_input.setPlainText(snapshot.whatsapp_layaway_liquidated)
                self.settings_whatsapp_client_promotion_input.setPlainText(snapshot.whatsapp_client_promotion)
                self.settings_whatsapp_client_followup_input.setPlainText(snapshot.whatsapp_client_followup)
                self.settings_whatsapp_client_greeting_input.setPlainText(snapshot.whatsapp_client_greeting)
                printer_index = self.settings_business_printer_combo.findData(snapshot.preferred_printer)
                self.settings_business_printer_combo.setCurrentIndex(printer_index if printer_index >= 0 else 0)
                ticket_printer_index = self.settings_business_ticket_printer_combo.findData(snapshot.ticket_printer)
                self.settings_business_ticket_printer_combo.setCurrentIndex(ticket_printer_index if ticket_printer_index >= 0 else 0)
                self.settings_business_copies_spin.setValue(snapshot.ticket_copies)
                self.settings_business_status_label.setText("Configuración cargada correctamente.")
                self.settings_marketing_status_label.setText("Reglas de marketing cargadas correctamente.")
                self.settings_whatsapp_status_label.setText("Plantillas cargadas correctamente.")
                self._refresh_marketing_summary(session)
                self._refresh_whatsapp_preview()
        except Exception as exc:  # noqa: BLE001
            self.settings_business_status_label.setText(f"No se pudo cargar la configuracion: {exc}")
            self.settings_marketing_status_label.setText(f"No se pudieron cargar las reglas: {exc}")
            self.settings_whatsapp_status_label.setText(f"No se pudieron cargar las plantillas: {exc}")
            self._refresh_business_logo_preview("")
            self.settings_marketing_summary_label.setText("Sin resumen disponible.")

    def _build_business_settings_payload(self) -> BusinessSettingsInput:
        return BusinessSettingsInput(
            nombre_negocio=self.settings_business_name_input.text(),
            logo_path=self.settings_business_logo_input.text(),
            loyalty_review_window_days=self.settings_marketing_review_days_spin.value(),
            leal_spend_threshold=Decimal(str(self.settings_marketing_leal_spend_spin.value())).quantize(Decimal("0.01")),
            telefono=self.settings_business_phone_input.text(),
            direccion=self.settings_business_address_input.toPlainText(),
            pie_ticket=self.settings_business_footer_input.toPlainText(),
            transferencia_banco=self.settings_business_transfer_bank_input.text(),
            transferencia_beneficiario=self.settings_business_transfer_beneficiary_input.text(),
            transferencia_clabe=self.settings_business_transfer_clabe_input.text(),
            transferencia_instrucciones=self.settings_business_transfer_instructions_input.toPlainText(),
            promo_authorization_code=self.settings_business_promo_code_input.text(),
            whatsapp_apartado_recordatorio=self.settings_whatsapp_layaway_reminder_input.toPlainText(),
            whatsapp_apartado_liquidado=self.settings_whatsapp_layaway_liquidated_input.toPlainText(),
            whatsapp_cliente_promocion=self.settings_whatsapp_client_promotion_input.toPlainText(),
            whatsapp_cliente_seguimiento=self.settings_whatsapp_client_followup_input.toPlainText(),
            whatsapp_cliente_saludo=self.settings_whatsapp_client_greeting_input.toPlainText(),
            impresora_preferida=str(self.settings_business_printer_combo.currentData() or ""),
            impresora_tickets=str(self.settings_business_ticket_printer_combo.currentData() or ""),
            copias_ticket=self.settings_business_copies_spin.value(),
        )

    def _save_business_settings(self, success_message: str) -> bool:
        feedback = build_settings_business_guard_feedback(
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return False
        try:
            with get_session() as session:
                save_settings_business_payload(
                    session,
                    admin_user_id=self.user_id,
                    payload=self._build_business_settings_payload(),
                )
                session.commit()
                self._refresh_marketing_summary(session)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return False

        self.settings_business_status_label.setText(success_message)
        self.settings_marketing_status_label.setText(success_message)
        self.settings_whatsapp_status_label.setText(success_message)
        self.settings_business_promo_code_input.clear()
        result_feedback = build_settings_business_result_feedback(success_message)
        QMessageBox.information(self, result_feedback.title, result_feedback.message)
        return True

    def _handle_save_business_settings(self) -> None:
        self._save_business_settings("Los datos del negocio se actualizaron correctamente.")

    def _handle_save_marketing_settings(self) -> None:
        self._save_business_settings("Las reglas de marketing y promociones se actualizaron correctamente.")

    def _handle_select_business_logo(self) -> None:
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Seleccionar logo",
            str(Path.home()),
            "Imagenes (*.png *.jpg *.jpeg *.webp *.bmp)",
        )
        if not file_path:
            return
        try:
            managed_logo = CustomerCardService.install_logo_asset(file_path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Logo no disponible", str(exc))
            return
        self.settings_business_logo_input.setText(str(managed_logo))
        self._refresh_business_logo_preview(str(managed_logo))
        self.settings_business_status_label.setText("Logo listo para guardarse en la configuración.")

    def _handle_clear_business_logo(self) -> None:
        self.settings_business_logo_input.clear()
        self._refresh_business_logo_preview("")
        self.settings_business_status_label.setText("Logo limpiado. Guarda para aplicar el cambio.")

    def _refresh_business_logo_preview(self, raw_path: str) -> None:
        path_text = (raw_path or "").strip()
        self.settings_business_logo_preview_label.clear()
        if not path_text:
            self.settings_business_logo_preview_label.setText("Sin logo")
            return
        pixmap = QPixmap(path_text)
        if pixmap.isNull():
            self.settings_business_logo_preview_label.setText("Preview no disponible")
            return
        scaled = pixmap.scaled(
            self.settings_business_logo_preview_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.settings_business_logo_preview_label.setPixmap(scaled)

    def _handle_preview_business_card(self) -> None:
        logo_path = self.settings_business_logo_input.text().strip() or None
        business_name = self.settings_business_name_input.text().strip() or "POS Uniformes"
        sample_qr = CustomerCardService.preview_dir() / "sample-qr.png"
        if not sample_qr.exists():
            QMessageBox.warning(self, "Demo no disponible", f"No se encontro el QR demo:\n{sample_qr}")
            return
        payload = CustomerCardRenderInput(
            business_name=business_name,
            logo_path=logo_path,
            full_name="Daniel Fabian",
            customer_since=datetime.now(),
            loyalty_level="",
            level_label="",
            primary_color=COLOR_ESTANDAR_PRIMARIO,
            secondary_color=COLOR_ESTANDAR_SECUNDARIO,
            qr_path=str(sample_qr),
            client_code="CLI-000123",
        )
        output_path = CustomerCardService.demo_output_path()
        try:
            rendered_path = CustomerCardService.render_card(payload, output_path)
            self._open_path(rendered_path)
            self.settings_business_status_label.setText(f"Demo actualizada en {rendered_path.name}.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo generar la demo", str(exc))

    def _handle_save_whatsapp_settings(self) -> None:
        self._save_business_settings("Las plantillas de WhatsApp se actualizaron correctamente.")

    def _refresh_settings_users(self, session=None) -> None:
        try:
            if session is not None:
                users = UserService.list_users(session)
            else:
                with get_session() as s:
                    users = UserService.list_users(s)
        except Exception as exc:  # noqa: BLE001
            users_view = build_settings_users_error_view(str(exc))
            self.settings_users_status_label.setText(users_view.status_label)
            self.settings_users_table.setRowCount(len(users_view.rows))
            return

        users_view = build_settings_users_view(
            [
                {
                    "id": int(user.id),
                    "username": user.username,
                    "full_name": user.nombre_completo,
                    "role": user.rol.value,
                    "active_label": "ACTIVO" if user.activo else "INACTIVO",
                    "updated_label": format_display_datetime(user.updated_at),
                }
                for user in users
            ]
        )
        self.settings_users_table.setRowCount(len(users_view.rows))
        for row_index, user_row in enumerate(users_view.rows):
            for column_index, value in enumerate(user_row.values):
                item = _table_item(value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, user_row.user_id)
                self.settings_users_table.setItem(row_index, column_index, item)
        self.settings_users_table.resizeColumnsToContents()
        self.settings_users_status_label.setText(users_view.status_label)

    def _refresh_settings_suppliers(self, *, session=None) -> None:
        # session keyword-only: conectar este método directo a textChanged
        # metía el TEXTO tecleado como session y caía a la vista de error.
        search_text = self.settings_suppliers_search_input.text().strip()
        try:
            if session is not None:
                suppliers = SupplierService.list_suppliers(session, search_text)
            else:
                with get_session() as s:
                    suppliers = SupplierService.list_suppliers(s, search_text)
        except Exception as exc:  # noqa: BLE001
            suppliers_view = build_settings_suppliers_error_view(str(exc))
            self.settings_suppliers_status_label.setText(suppliers_view.status_label)
            self.settings_suppliers_table.setRowCount(len(suppliers_view.rows))
            return
        suppliers_view = build_settings_suppliers_view(
            [
                {
                    "id": int(supplier.id),
                    "name": supplier.nombre,
                    "phone": supplier.telefono or "",
                    "email": supplier.email or "",
                    "address": supplier.direccion or "",
                    "active": bool(supplier.activo),
                    "active_label": "ACTIVO" if supplier.activo else "INACTIVO",
                    "updated_label": format_display_datetime(supplier.updated_at),
                }
                for supplier in suppliers
            ]
        )
        self.settings_suppliers_table.setRowCount(len(suppliers_view.rows))
        for row_index, supplier_row in enumerate(suppliers_view.rows):
            for column_index, value in enumerate(supplier_row.values):
                item = _table_item(value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, supplier_row.supplier_id)
                if column_index == 4:
                    _set_table_badge_style(item, supplier_row.status_tone)
                self.settings_suppliers_table.setItem(row_index, column_index, item)
        self.settings_suppliers_table.resizeColumnsToContents()
        self.settings_suppliers_status_label.setText(suppliers_view.status_label)

    def _refresh_settings_clients(self, *, session=None) -> None:
        """E1-C3: lista del ADMIN con filtros de estado, tipo y origen.

        Sin columnas de Nivel ni Desc. (D5)."""
        search_text = self.settings_clients_search_input.text().strip()
        estado = self.settings_clients_estado_combo.currentData() or admin_service.ESTADO_ACTIVOS
        tipo_clave = self.settings_clients_tipo_combo.currentData() or None
        origen = self.settings_clients_origen_combo.currentData() or None
        programa_combo = getattr(self, "settings_clients_programa_combo", None)  # E4-D
        programa = (programa_combo.currentData() if programa_combo is not None else None) or None

        def _cargar(s):
            if self.settings_clients_tipo_combo.count() <= 1:
                for clave, nombre in tipos_para_combo(s):
                    self.settings_clients_tipo_combo.addItem(nombre, clave)
            return admin_service.listar_para_admin(
                s, self.user_id, texto=search_text, estado=estado, tipo_clave=tipo_clave, origen=origen,
                programa=programa,
            )

        try:
            if session is not None:
                filas = _cargar(session)
            else:
                with get_session() as s:
                    filas = _cargar(s)
        except Exception as exc:  # noqa: BLE001
            clients_view = build_settings_clients_error_view(str(exc))
            self.settings_clients_status_label.setText(clients_view.status_label)
            self.settings_clients_table.setRowCount(len(clients_view.rows))
            return
        clients_view = build_clientes_admin_view(
            [
                {
                    "id": fila.id,
                    "code": fila.codigo,
                    "name": fila.nombre,
                    "tipo": fila.tipo,
                    "phone": fila.telefono,
                    "origen": etiqueta_origen(fila.origen),
                    "alta": format_display_datetime(fila.alta),
                    "qr_label": "Listo" if QrGenerator.exists_for_client(SimpleNamespace(codigo_cliente=fila.codigo)) else "Pendiente",
                    "card_label": (
                        "Lista" if CustomerCardService.exists_for_client(SimpleNamespace(codigo_cliente=fila.codigo)) else "Pendiente"
                    ),
                    "status_label": "ARCHIVADO" if fila.archivado else ("ACTIVO" if fila.activo else "INACTIVO"),
                    "notes": fila.notas,
                    "programa": fila.programa,
                }
                for fila in filas
            ],
            estado_label=self.settings_clients_estado_combo.currentText(),
        )
        tabla_clientes = self.settings_clients_table
        encabezados_actuales = [
            (tabla_clientes.horizontalHeaderItem(i).text() if tabla_clientes.horizontalHeaderItem(i) else "")
            for i in range(tabla_clientes.columnCount())
        ]
        if encabezados_actuales != list(CLIENTES_ADMIN_COLUMNAS):  # E4-D: también si cambian los textos
            self.settings_clients_table.setColumnCount(len(CLIENTES_ADMIN_COLUMNAS))
            self.settings_clients_table.setHorizontalHeaderLabels(list(CLIENTES_ADMIN_COLUMNAS))
        self.settings_clients_table.setRowCount(len(clients_view.rows))
        for row_index, client_row in enumerate(clients_view.rows):
            for column_index, value in enumerate(client_row.values):
                item = _table_item(value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole + 1, client_row.client_code)
                if column_index == 1:
                    item.setData(Qt.ItemDataRole.UserRole, client_row.client_id)
                if column_index == COLUMNA_QR:
                    _set_table_badge_style(item, client_row.qr_tone)
                if column_index == COLUMNA_CREDENCIAL:
                    _set_table_badge_style(item, client_row.card_tone)
                if column_index == COLUMNA_ESTADO:
                    _set_table_badge_style(item, client_row.status_tone)
                self.settings_clients_table.setItem(row_index, column_index, item)
        self.settings_clients_table.resizeColumnsToContents()  # Programa y Notas se estiran solas (settings_dialogs)
        self.settings_clients_status_label.setText(clients_view.status_label)

    def _handle_view_client_ficha(self) -> None:
        """E1-C3: ficha de solo lectura del cliente seleccionado."""
        client_id = self._selected_settings_client_id()
        if self.current_role != RolUsuario.ADMIN:
            QMessageBox.warning(self, "Sin permiso", "Solo ADMIN puede ver la ficha del cliente.")
            return
        if client_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un cliente en la tabla.")
            return
        try:
            with get_session() as session:
                ficha = cargar_ficha_cliente(session, cliente_id=client_id, usuario_id=self.user_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir la ficha", str(exc))
            return
        from pos_uniformes.ui.dialogs.cliente_fidelizacion_panel import FidelizacionPanel

        panel = FidelizacionPanel(get_session, cliente_id=client_id, usuario_id=self.user_id)  # E4-D
        construir_ficha_dialog(self, ficha, panel_fidelizacion=panel).exec()
        if panel.hubo_cambios:
            self._refresh_settings_clients()

    def _refresh_settings_employees(self) -> None:
        search_text = self.settings_employees_search_input.text().strip()
        activity_filter = self.settings_employees_activity_filter_combo.currentText().strip()
        selected_employee_id = self._selected_settings_employee_id()
        try:
            with get_session() as session:
                employees = EmployeeIdentityService.list_employees(session, search_text)
                # Batch: una sola query de ventas para todas (antes era un
                # N+1 por empleada que congelaba la pestaña al teclear).
                try:
                    employee_activity_snapshots = dict(
                        load_employee_activity_snapshots(session, employees)
                    )
                except Exception:  # noqa: BLE001
                    employee_activity_snapshots = {}
                employee_activity_states: dict[int, tuple[str, str]] = {}
                for employee in employees:
                    activity_snapshot = employee_activity_snapshots.get(int(employee.id))
                    if activity_snapshot is None:
                        activity_snapshot = build_employee_activity_empty_snapshot()
                        employee_activity_snapshots[int(employee.id)] = activity_snapshot
                    activity_state = build_employee_activity_state(activity_snapshot)
                    employee_activity_states[int(employee.id)] = (activity_state.label, activity_state.tone)
            self._employee_activity_snapshots_cache = employee_activity_snapshots
        except Exception as exc:  # noqa: BLE001
            employees_view = build_settings_employees_error_view(str(exc))
            self.settings_employees_status_label.setText(employees_view.status_label)
            self.settings_employees_table.setRowCount(len(employees_view.rows))
            self._refresh_settings_employee_detail()
            return
        sorted_employees = sorted(
            employees,
            key=lambda employee: build_employee_activity_sort_key(employee_activity_snapshots[int(employee.id)]),
        )
        filtered_employees = [
            employee
            for employee in sorted_employees
            if not activity_filter
            or activity_filter == "Todas"
            or employee_activity_states[int(employee.id)][0] == activity_filter
        ]
        employees_view = build_settings_employees_view(
            [
                {
                    "id": int(employee.id),
                    "code": employee.codigo,
                    "name": employee.nombre_completo,
                    "display_name": EmployeeIdentityService.build_visible_employee_name(employee.nombre_completo),
                    "activity_label": employee_activity_states[int(employee.id)][0],
                    "activity_tone": employee_activity_states[int(employee.id)][1],
                    "pin_label": "Listo" if EmployeeIdentityService.has_pin(employee) else "Pendiente",
                    "qr_label": "Listo" if QrGenerator.exists_for_employee(employee) else "Pendiente",
                    "card_label": "Lista" if EmployeeCardService.exists_for_employee(employee) else "Pendiente",
                    "active": bool(employee.activo),
                    "active_label": "ACTIVA" if employee.activo else "INACTIVA",
                    "updated_label": format_display_datetime(employee.updated_at),
                }
                for employee in filtered_employees
            ]
        )
        self.settings_employees_table.blockSignals(True)
        self.settings_employees_table.setRowCount(len(employees_view.rows))
        for row_index, employee_row in enumerate(employees_view.rows):
            for column_index, value in enumerate(employee_row.values):
                item = _table_item(value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, employee_row.employee_id)
                if column_index == 3:
                    _set_table_badge_style(item, employee_row.activity_tone)
                if column_index == 4:
                    _set_table_badge_style(item, employee_row.pin_tone)
                if column_index == 5:
                    _set_table_badge_style(item, employee_row.qr_tone)
                if column_index == 6:
                    _set_table_badge_style(item, employee_row.card_tone)
                if column_index == 7:
                    _set_table_badge_style(item, employee_row.status_tone)
                self.settings_employees_table.setItem(row_index, column_index, item)
        self.settings_employees_table.resizeColumnsToContents()
        restored_row = -1
        if selected_employee_id is not None:
            for row_index in range(self.settings_employees_table.rowCount()):
                item = self.settings_employees_table.item(row_index, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == selected_employee_id:
                    restored_row = row_index
                    break
        if restored_row >= 0:
            self.settings_employees_table.setCurrentCell(restored_row, 0)
        elif self.settings_employees_table.rowCount() > 0:
            self.settings_employees_table.clearSelection()
            self.settings_employees_table.setCurrentItem(None)
        self.settings_employees_table.blockSignals(False)
        if activity_filter and activity_filter != "Todas":
            self.settings_employees_status_label.setText(
                f"{employees_view.status_label} | filtro: {activity_filter}"
            )
        else:
            self.settings_employees_status_label.setText(employees_view.status_label)
        self._refresh_settings_employee_detail()

    def _refresh_settings_employee_detail(self) -> None:
        employee_id = self._selected_settings_employee_id()
        summary_days = self._selected_settings_employee_summary_days()
        if employee_id is None:
            snapshot = build_employee_activity_empty_snapshot()
            self._apply_settings_employee_detail_snapshot(snapshot, has_selection=False)
            return
        cache = getattr(self, "_employee_activity_snapshots_cache", {})
        if summary_days == 1 and employee_id in cache:
            self._apply_settings_employee_detail_snapshot(cache[employee_id], has_selection=True)
            return
        try:
            with get_session() as session:
                snapshot = load_employee_activity_snapshot(session, employee_id=employee_id, summary_days=summary_days)
        except Exception as exc:  # noqa: BLE001
            self.settings_employee_detail_name_label.setText("Detalle no disponible.")
            self.settings_employee_detail_meta_label.setText(str(exc))
            self.settings_employee_detail_assets_label.setText("No se pudo cargar el resumen de la empleada.")
            self.settings_employee_detail_today_label.setText(f"{self.settings_employee_period_combo.currentText() or 'Hoy'}: -")
            self.settings_employee_detail_last_sale_label.setText("Ultima venta: -")
            self.settings_employee_activity_status_label.setText("Actividad no disponible.")
            self.settings_employee_activity_table.setRowCount(0)
            self._refresh_settings_employee_amount_visibility()
            return
        self._apply_settings_employee_detail_snapshot(snapshot, has_selection=True)

    def _selected_settings_employee_summary_days(self) -> int:
        raw_value = self.settings_employee_period_combo.currentText().strip().lower()
        if raw_value == "7 dias":
            return 7
        if raw_value == "30 dias":
            return 30
        return 1

    def _apply_settings_employee_detail_snapshot(self, snapshot, *, has_selection: bool) -> None:
        if not has_selection:
            self.settings_employee_detail_name_label.setText("Selecciona una empleada.")
            self.settings_employee_detail_meta_label.setText(
                "Aqui veras el nombre visible, codigo y estado de la seleccion."
            )
            self.settings_employee_detail_assets_label.setText("PIN, QR y credencial apareceran aqui.")
            self.settings_employee_detail_today_label.setText(f"{self.settings_employee_period_combo.currentText() or 'Hoy'}: -")
            self.settings_employee_detail_last_sale_label.setText("Ultima venta: -")
            self.settings_employee_activity_status_label.setText(
                "Selecciona una empleada para revisar sus ultimos 7 dias."
            )
        else:
            self.settings_employee_detail_name_label.setText(snapshot.visible_name or snapshot.full_name or "Sin nombre")
            self.settings_employee_detail_meta_label.setText(
                f"Codigo: {snapshot.employee_code} | Estado: {snapshot.active_label}"
            )
            self.settings_employee_detail_assets_label.setText(
                f"PIN: {snapshot.pin_label} | QR: {snapshot.qr_label} | Credencial: {snapshot.card_label}"
            )
            today_text = f"{snapshot.period_label}: {snapshot.period_pieces} piezas | {snapshot.period_tickets} tickets"
            if self.settings_employee_amounts_visible:
                today_text = f"{today_text} | ${snapshot.period_amount:,.2f}"
            self.settings_employee_detail_today_label.setText(today_text)
            if snapshot.last_sale_at is None:
                self.settings_employee_detail_last_sale_label.setText("Ultima venta: Sin ventas en la Libreta.")
            else:
                self.settings_employee_detail_last_sale_label.setText(
                    f"Ultima venta: {format_display_datetime(snapshot.last_sale_at)}"
                )
            self.settings_employee_activity_status_label.setText(
                "Ultimos 7 dias de lo que vendio en la Libreta (ventas y apartados; monto: solo ventas)."
            )

        self.settings_employee_activity_table.setRowCount(len(snapshot.day_rows) if has_selection else 0)
        if has_selection:
            for row_index, day_row in enumerate(snapshot.day_rows):
                values = (
                    day_row.day_label,
                    str(day_row.pieces),
                    str(day_row.tickets),
                    f"${day_row.amount:,.2f}",
                )
                for column_index, value in enumerate(values):
                    item = _table_item(value)
                    if column_index == 0:
                        item.setData(Qt.ItemDataRole.UserRole, day_row.day)
                    self.settings_employee_activity_table.setItem(row_index, column_index, item)
            self.settings_employee_activity_table.resizeColumnsToContents()
        self._refresh_settings_employee_amount_visibility()

    def _handle_toggle_settings_employee_amounts(self) -> None:
        if not self.settings_employee_amounts_visible:
            if not self._prompt_settings_employee_amount_access():
                return
            self.settings_employee_amounts_visible = True
        else:
            self.settings_employee_amounts_visible = False
        self._refresh_settings_employee_detail()

    def _refresh_settings_employee_amount_visibility(self) -> None:
        self.settings_employee_toggle_amounts_button.setText(
            "Ocultar monto" if self.settings_employee_amounts_visible else "Mostrar monto"
        )
        self.settings_employee_activity_table.setColumnHidden(3, not self.settings_employee_amounts_visible)

    def _selected_settings_employee_activity_day(self) -> date | None:
        selected_row = self.settings_employee_activity_table.currentRow()
        item = self.settings_employee_activity_table.item(selected_row, 0)
        raw_day = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(raw_day, date):
            return None
        return raw_day

    def _selected_settings_employee_day_sale_id(self) -> int | None:
        selected_row = self.settings_employee_day_sales_table.currentRow()
        item = self.settings_employee_day_sales_table.item(selected_row, 0)
        raw_sale_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if raw_sale_id is None:
            return None
        return int(raw_sale_id)

    def _open_settings_employee_day_sales_dialog(self) -> None:
        employee_id = self._selected_settings_employee_id()
        target_day = self._selected_settings_employee_activity_day()
        if employee_id is None or target_day is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un dia del historial para ver sus tickets.")
            return
        try:
            with get_session() as session:
                employee = session.get(Empleada, employee_id)
                if employee is None:
                    raise ValueError("No se encontro la empleada seleccionada.")
                rows = list_employee_day_sale_rows(session, employee_code=str(employee.codigo), target_day=target_day)
                visible_name = EmployeeIdentityService.build_visible_employee_name(str(employee.nombre_completo))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudieron cargar tickets", str(exc))
            return

        if self.settings_employee_day_sales_dialog is None:
            from pos_uniformes.ui.dialogs.settings_dialogs import build_employee_day_sales_dialog

            self.settings_employee_day_sales_dialog = build_employee_day_sales_dialog(self)

        self.settings_employee_day_sales_dialog.setWindowTitle(
            f"{visible_name or 'Empleada'} · {format_display_date(target_day)}"
        )
        self.settings_employee_day_sales_status_label.setText(
            f"Operaciones de la Libreta del dia: {len(rows)}"
            if rows
            else "No vendio nada en la Libreta ese dia."
        )
        self.settings_employee_day_sales_table.setRowCount(len(rows))
        for row_index, row_view in enumerate(rows):
            for column_index, value in enumerate(row_view.values):
                display_value = f"${Decimal(value):,.2f}" if column_index == 4 else value
                item = _table_item(display_value)
                if column_index == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row_view.sale_id)
                self.settings_employee_day_sales_table.setItem(row_index, column_index, item)
        if rows:
            self.settings_employee_day_sales_table.setCurrentCell(0, 0)
        else:
            self.settings_employee_day_sales_table.clearSelection()
            self.settings_employee_day_sales_table.setCurrentItem(None)
        self.settings_employee_day_sales_table.resizeColumnsToContents()
        self._refresh_settings_employee_day_sale_actions()
        self.settings_employee_day_sales_dialog.show()
        self.settings_employee_day_sales_dialog.raise_()
        self.settings_employee_day_sales_dialog.activateWindow()

    def _refresh_settings_employee_day_sale_actions(self) -> None:
        self.settings_employee_view_ticket_button.setEnabled(self._selected_settings_employee_day_sale_id() is not None)

    def _open_employee_ranking_dialog(self) -> None:
        if self.settings_employee_ranking_dialog is None:
            from pos_uniformes.ui.dialogs.settings_dialogs import build_employee_ranking_dialog

            self.settings_employee_ranking_dialog = build_employee_ranking_dialog(self)
        self._refresh_employee_ranking()
        self.settings_employee_ranking_dialog.show()
        self.settings_employee_ranking_dialog.raise_()
        self.settings_employee_ranking_dialog.activateWindow()

    def _refresh_employee_ranking(self) -> None:
        from datetime import timedelta

        period = self.settings_employee_ranking_period_combo.currentText().strip() or "Hoy"
        start_date, end_date = build_ranking_period_dates(period)
        period_label = {
            "Hoy": "hoy",
            "7 dias": "ultimos 7 dias",
            "Este mes": "este mes",
        }.get(period, period.lower())
        # Fuente: la Libreta (kioskos). El POS formal ya no registra ventas, así
        # que su ranking (`load_employee_ranking`) dejó de recibir datos.
        from pos_uniformes.services.libreta import ranking_libreta_service

        try:
            with get_session() as session:
                ranking_rows = ranking_libreta_service.cargar(session, start_date, end_date)
        except Exception as exc:  # noqa: BLE001
            self.settings_employee_ranking_status_label.setText(f"No se pudo cargar el ranking: {exc}")
            self.settings_employee_ranking_table.setRowCount(0)
            self.settings_employee_ranking_abonos_table.setRowCount(0)
            return
        view = build_libreta_ranking_view(
            ranking_rows,
            period_label=period_label,
            amounts_visible=self.settings_employee_ranking_amounts_visible,
        )
        self.settings_employee_ranking_status_label.setText(view.status_label)
        self.settings_employee_ranking_table.setRowCount(len(view.rows))
        for row_index, row in enumerate(view.rows):
            for col_index, value in enumerate(row.values):
                item = _table_item(value)
                if col_index in {0, 2, 3, 4, 6}:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col_index in {5, 7}:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if row.is_top:
                    item.setForeground(self.palette().highlight())
                self.settings_employee_ranking_table.setItem(row_index, col_index, item)
        abonos = self.settings_employee_ranking_abonos_table
        abonos.setRowCount(len(view.abonos_rows))
        for row_index, values in enumerate(view.abonos_rows):
            for col_index, value in enumerate(values):
                item = _table_item(value)
                if col_index == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col_index == 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                abonos.setItem(row_index, col_index, item)
        if view.rows:
            self.settings_employee_ranking_table.setCurrentCell(0, 0)
        else:
            self.settings_employee_ranking_table.clearSelection()

    def _handle_toggle_employee_ranking_amounts(self) -> None:
        self.settings_employee_ranking_amounts_visible = not self.settings_employee_ranking_amounts_visible
        self.settings_employee_ranking_toggle_amounts_button.setText(
            "Ocultar monto" if self.settings_employee_ranking_amounts_visible else "Mostrar monto"
        )
        self._refresh_employee_ranking()

    def _handle_view_settings_employee_day_sale_ticket(self) -> None:
        sale_id = self._selected_settings_employee_day_sale_id()
        if sale_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un ticket del listado para abrirlo.")
            return
        try:
            with get_session() as session:
                snapshot = load_employee_sale_detail_snapshot(session, sale_id=sale_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ticket no disponible", str(exc))
            return

        if self.settings_employee_sale_detail_dialog is None:
            from pos_uniformes.ui.dialogs.settings_dialogs import build_employee_sale_detail_dialog

            self.settings_employee_sale_detail_dialog = build_employee_sale_detail_dialog(self)

        self.settings_employee_sale_detail_dialog.setWindowTitle(
            f"{snapshot.folio or 'Ticket'} · {snapshot.time_label}"
        )
        self.settings_employee_sale_detail_status_label.setText(
            f"Cliente: {snapshot.client_name} | Piezas: {snapshot.pieces} | Total: ${snapshot.total:,.2f}"
        )
        self.settings_employee_sale_detail_table.setRowCount(len(snapshot.rows))
        for row_index, row_view in enumerate(snapshot.rows):
            for column_index, value in enumerate(row_view.values):
                display_value = f"${Decimal(value):,.2f}" if column_index in {3, 4} else value
                item = _table_item(display_value)
                self.settings_employee_sale_detail_table.setItem(row_index, column_index, item)
        self.settings_employee_sale_detail_table.resizeColumnsToContents()
        self.settings_employee_sale_detail_dialog.show()
        self.settings_employee_sale_detail_dialog.raise_()
        self.settings_employee_sale_detail_dialog.activateWindow()

    def _prompt_settings_employee_amount_access(self) -> bool:
        password, accepted = QInputDialog.getText(
            self,
            "Mostrar montos",
            "Captura tu contrasena para ver montos en Empleadas.",
            QLineEdit.EchoMode.Password,
        )
        if not accepted:
            return False
        try:
            with get_session() as session:
                user = session.get(Usuario, self.user_id)
                if user is None or not user.activo:
                    raise ValueError("No se pudo validar tu usuario actual.")
                if not AuthService.verify_password(password, str(user.password_hash)):
                    raise ValueError("La contrasena no coincide.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Acceso denegado", str(exc))
            return False
        return True

    def _selected_settings_user_id(self) -> int | None:
        selected_row = self.settings_users_table.currentRow()
        item = self.settings_users_table.item(selected_row, 0)
        raw_user_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return resolve_selected_settings_user_id(
            current_row=selected_row,
            raw_user_id=raw_user_id,
        )

    def _selected_settings_supplier_id(self) -> int | None:
        selected_row = self.settings_suppliers_table.currentRow()
        item = self.settings_suppliers_table.item(selected_row, 0)
        raw_supplier_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return resolve_selected_settings_supplier_id(
            current_row=selected_row,
            raw_supplier_id=raw_supplier_id,
        )

    def _selected_settings_client_id(self) -> int | None:
        selected_row = self.settings_clients_table.currentRow()
        item = self.settings_clients_table.item(selected_row, 1)
        raw_client_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return resolve_selected_settings_client_id(
            current_row=selected_row,
            raw_client_id=raw_client_id,
        )

    def _selected_settings_employee_id(self) -> int | None:
        selected_row = self.settings_employees_table.currentRow()
        item = self.settings_employees_table.item(selected_row, 0)
        raw_employee_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return resolve_selected_settings_employee_id(
            current_row=selected_row,
            raw_employee_id=raw_employee_id,
        )

    def _handle_create_user(self) -> None:
        feedback = build_settings_user_guard_feedback(
            "create_user",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=False,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        data = prompt_create_user_data(self)
        if data is None:
            return
        try:
            with get_session() as session:
                result = create_settings_user(
                    session,
                    admin_user_id=self.user_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))
            return

        self._refresh_settings_users()
        result_feedback = build_settings_user_result_feedback(
            "create_user",
            username=result.username,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_toggle_user(self) -> None:
        user_id = self._selected_settings_user_id()
        feedback = build_settings_user_guard_feedback(
            "toggle_user",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=user_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                result = toggle_settings_user(
                    session,
                    admin_user_id=self.user_id,
                    user_id=user_id,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Operacion fallida", str(exc))
            return

        self._refresh_settings_users()
        result_feedback = build_settings_user_result_feedback(
            "toggle_user",
            username=result.username,
            status_text=result.status_text,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_change_user_role(self) -> None:
        user_id = self._selected_settings_user_id()
        feedback = build_settings_user_guard_feedback(
            "change_user_role",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=user_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                prompt_snapshot = load_settings_user_prompt_snapshot(session, user_id=user_id)
                new_role = prompt_role_change(self, prompt_snapshot.current_role)
                if new_role is None:
                    return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return

        try:
            with get_session() as session:
                result = change_settings_user_role(
                    session,
                    admin_user_id=self.user_id,
                    user_id=user_id,
                    new_role=new_role,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo cambiar rol", str(exc))
            return

        self._refresh_settings_users()
        result_feedback = build_settings_user_result_feedback(
            "change_user_role",
            username=result.username,
            role_label=result.role_label,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_change_user_password(self) -> None:
        user_id = self._selected_settings_user_id()
        feedback = build_settings_user_guard_feedback(
            "change_user_password",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=user_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            new_password = prompt_password_change(self)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Contrasena invalida", str(exc))
            return
        if new_password is None:
            return

        try:
            with get_session() as session:
                result = change_settings_user_password(
                    session,
                    admin_user_id=self.user_id,
                    user_id=user_id,
                    new_password=new_password,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo cambiar contrasena", str(exc))
            return

        result_feedback = build_settings_user_result_feedback(
            "change_user_password",
            username=result.username,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_edit_user(self) -> None:
        user_id = self._selected_settings_user_id()
        feedback = build_settings_user_guard_feedback(
            "edit_user",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=user_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                prompt_snapshot = load_settings_user_prompt_snapshot(session, user_id=user_id)
                data = prompt_edit_user_data(
                    self,
                    username=prompt_snapshot.username,
                    nombre_completo=prompt_snapshot.full_name,
                    current_role=prompt_snapshot.current_role,
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return
        if data is None:
            return

        try:
            with get_session() as session:
                result = update_settings_user(
                    session,
                    admin_user_id=self.user_id,
                    user_id=user_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo actualizar", str(exc))
            return

        self._refresh_settings_users()
        result_feedback = build_settings_user_result_feedback(
            "edit_user",
            username=result.username,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_create_supplier(self) -> None:
        feedback = build_settings_supplier_guard_feedback(
            "create_supplier",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=False,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        data = prompt_supplier_data(
            self,
            title="Crear proveedor",
            helper_text="Captura los datos base del proveedor para usarlo despues en compras.",
        )
        if data is None:
            return
        try:
            with get_session() as session:
                result = create_settings_supplier(
                    session,
                    admin_user_id=self.user_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_supplier_result_feedback(
            "create_supplier",
            supplier_name=result.supplier_name,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_update_supplier(self) -> None:
        supplier_id = self._selected_settings_supplier_id()
        feedback = build_settings_supplier_guard_feedback(
            "update_supplier",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=supplier_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                prompt_snapshot = load_settings_supplier_prompt_snapshot(session, supplier_id=supplier_id)
                data = prompt_supplier_data(
                    self,
                    title="Editar proveedor",
                    helper_text="Actualiza contacto, correo o direccion del proveedor.",
                    current_values={
                        "nombre": prompt_snapshot.name,
                        "telefono": prompt_snapshot.phone,
                        "email": prompt_snapshot.email,
                        "direccion": prompt_snapshot.address,
                    },
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return
        if data is None:
            return

        try:
            with get_session() as session:
                result = update_settings_supplier(
                    session,
                    admin_user_id=self.user_id,
                    supplier_id=supplier_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo actualizar", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_supplier_result_feedback(
            "update_supplier",
            supplier_name=result.supplier_name,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_toggle_supplier(self) -> None:
        supplier_id = self._selected_settings_supplier_id()
        feedback = build_settings_supplier_guard_feedback(
            "toggle_supplier",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=supplier_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                result = toggle_settings_supplier(
                    session,
                    admin_user_id=self.user_id,
                    supplier_id=supplier_id,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Operacion fallida", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_supplier_result_feedback(
            "toggle_supplier",
            supplier_name=result.supplier_name,
            status_text=result.status_text,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_create_client(self) -> None:
        feedback = build_settings_client_guard_feedback(
            "create_client",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=False,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                tipos = tipos_para_combo(session)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return
        # E1-C1: la ficha pide identidad y tipo; no hay nivel ni descuento (D5).
        data = prompt_cliente_ficha(
            self,
            title="Crear cliente",
            helper_text="Captura nombre, telefono y tipo del cliente.",
            tipos=tipos,
        )
        if data is None:
            return
        try:
            with get_session() as session:
                result = crear_cliente(
                    session,
                    admin_user_id=self.user_id,
                    datos=data,
                    render_card=self._render_client_card_safe,
                )
                session.commit()
        except CoincidenciasPorConfirmarError as exc:
            QMessageBox.warning(self, "Teléfono ya registrado", mensaje_telefono_ya_registrado(exc.coincidencias))
            return
        except TelefonoInvalidoError as exc:
            QMessageBox.warning(self, "Teléfono inválido", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_client_result_feedback(
            "create_client",
            client_name=result.client_name,
            asset_path=str(result.card_path) if result.card_path is not None else None,
            asset_error=result.card_error,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_update_client(self) -> None:
        client_id = self._selected_settings_client_id()
        feedback = build_settings_client_guard_feedback(
            "update_client",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=client_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                actuales = cargar_ficha(session, client_id=client_id)
                tipos = tipos_para_combo(session)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return
        if actuales.get("archivado") == "1":
            QMessageBox.warning(self, "Ficha archivada", "La ficha esta archivada y no se puede editar.")
            return
        # E1-C1: editar nunca toca nivel, descuento ni programas (C1).
        data = prompt_cliente_ficha(
            self,
            title="Editar cliente",
            helper_text="Actualiza nombre, telefono, tipo o notas del cliente.",
            tipos=tipos,
            current_values=actuales,
        )
        if data is None:
            return

        try:
            with get_session() as session:
                result = editar_cliente(
                    session,
                    admin_user_id=self.user_id,
                    client_id=client_id,
                    datos=data,
                )
                session.commit()
        except CoincidenciasPorConfirmarError as exc:
            QMessageBox.warning(self, "Teléfono ya registrado", mensaje_telefono_ya_registrado(exc.coincidencias))
            return
        except TelefonoInvalidoError as exc:
            QMessageBox.warning(self, "Teléfono inválido", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo actualizar", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_client_result_feedback(
            "update_client",
            client_name=result.client_name,
            asset_path=None,
            asset_error=None,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_toggle_client(self) -> None:
        client_id = self._selected_settings_client_id()
        feedback = build_settings_client_guard_feedback(
            "toggle_client",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=client_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        # E1-C1: activar o desactivar pide un motivo y deja evento.
        motivo = prompt_motivo(
            self,
            title="Cambiar estado del cliente",
            helper_text="Escribe por que se activa o desactiva esta ficha. Queda en su historial.",
        )
        if motivo is None:
            return
        try:
            with get_session() as session:
                result = alternar_estado(
                    session,
                    admin_user_id=self.user_id,
                    client_id=client_id,
                    motivo=motivo,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Operacion fallida", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_client_result_feedback(
            "toggle_client",
            client_name=result.client_name,
            status_text=result.status_text,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_generate_client_qr(self) -> None:
        client_id = self._selected_settings_client_id()
        feedback = build_settings_client_guard_feedback(
            "generate_client_qr",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=client_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with self._busy_scope(
                "Clientes: generando QR del cliente...",
                status_label=self.settings_clients_status_label,
            ), get_session() as session:
                result = generate_settings_client_qr(session, client_id=client_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "QR fallido", str(exc))
            return

        self._refresh_settings_clients()
        result_feedback = build_settings_client_result_feedback(
            "generate_client_qr",
            client_name=result.client_name,
            client_code=result.client_code,
            asset_path=str(result.card_path) if result.card_path is not None else "",
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_open_client_whatsapp(self) -> None:
        client_id = self._selected_settings_client_id()
        if client_id is None:
            QMessageBox.warning(self, "Sin seleccion", "Selecciona un cliente en la tabla.")
            return
        try:
            with get_session() as session:
                client = session.get(Cliente, client_id)
                if client is None:
                    raise ValueError("No se encontro el cliente seleccionado.")
                normalized_phone, asset_path, delivery_note = self._prepare_client_card_delivery(client)
                payload = prompt_client_whatsapp_data(self, client.nombre)
                if payload is None:
                    return
                message_type, extra_message = payload
                templates = self._get_whatsapp_templates()
                base_message = {
                    "promotion": templates["client_promotion"],
                    "greeting": templates["client_greeting"],
                    "followup": templates["client_followup"],
                }.get(message_type, templates["client_followup"])
                base_message = render_settings_whatsapp_template(
                    base_message,
                    {"cliente": client.nombre, "codigo_cliente": client.codigo_cliente},
                )
                full_message = f"{base_message}\n\n{delivery_note}"
                if extra_message:
                    full_message = f"{full_message}\n\n{extra_message}"
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "WhatsApp no disponible", str(exc))
            return

        whatsapp_url = f"https://wa.me/{normalized_phone}?text={quote(full_message)}"
        if not webbrowser.open(whatsapp_url):
            QMessageBox.warning(
                self,
                "No se pudo abrir WhatsApp",
                "No se pudo abrir WhatsApp automaticamente. Verifica que tengas navegador disponible.",
            )
            return
        self._reveal_path(asset_path)
        QMessageBox.information(
            self,
            "WhatsApp preparado",
            (
                f"Se abrio WhatsApp para {client.nombre}.\n"
                f"La credencial del cliente ya esta lista para adjuntarla:\n{asset_path}"
            ),
        )

    def _handle_create_employee(self) -> None:
        feedback = build_settings_employee_guard_feedback(
            "create_employee",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=False,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        data = prompt_employee_data(
            self,
            title="Crear empleada",
            helper_text="Captura el nombre completo del equipo comercial. El codigo EMP se genera automaticamente.",
            generated_code="Se genera automaticamente",
        )
        if data is None:
            return
        try:
            with get_session() as session:
                result = create_settings_employee(
                    session,
                    admin_user_id=self.user_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo crear", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_employee_result_feedback(
            "create_employee",
            employee_name=result.employee_name,
            employee_code=result.employee_code,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_update_employee(self) -> None:
        employee_id = self._selected_settings_employee_id()
        feedback = build_settings_employee_guard_feedback(
            "update_employee",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=employee_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                prompt_snapshot = load_settings_employee_prompt_snapshot(session, employee_id=employee_id)
                data = prompt_employee_data(
                    self,
                    title="Editar empleada",
                    helper_text="Actualiza el nombre visible del equipo comercial. El codigo se mantiene fijo.",
                    current_values={
                        "codigo": prompt_snapshot.code,
                        "nombre_completo": prompt_snapshot.full_name,
                    },
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir", str(exc))
            return
        if data is None:
            return

        try:
            with get_session() as session:
                result = update_settings_employee(
                    session,
                    admin_user_id=self.user_id,
                    employee_id=employee_id,
                    payload=data,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo actualizar", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_employee_result_feedback(
            "update_employee",
            employee_name=result.employee_name,
            employee_code=result.employee_code,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_toggle_employee(self) -> None:
        employee_id = self._selected_settings_employee_id()
        feedback = build_settings_employee_guard_feedback(
            "toggle_employee",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=employee_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                result = toggle_settings_employee(
                    session,
                    admin_user_id=self.user_id,
                    employee_id=employee_id,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Operacion fallida", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_employee_result_feedback(
            "toggle_employee",
            employee_name=result.employee_name,
            employee_code=result.employee_code,
            status_text=result.status_text,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_set_employee_pin(self) -> None:
        employee_id = self._selected_settings_employee_id()
        feedback = build_settings_employee_guard_feedback(
            "set_employee_pin",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=employee_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with get_session() as session:
                prompt_snapshot = load_settings_employee_prompt_snapshot(session, employee_id=employee_id)
                pin = prompt_employee_pin(self, employee_name=prompt_snapshot.full_name)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "PIN invalido", str(exc))
            return
        if pin is None:
            return

        try:
            with get_session() as session:
                result = set_settings_employee_pin(
                    session,
                    admin_user_id=self.user_id,
                    employee_id=employee_id,
                    pin=pin,
                )
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo guardar PIN", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_employee_result_feedback(
            "set_employee_pin",
            employee_name=result.employee_name,
            employee_code=result.employee_code,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_generate_employee_qr(self) -> None:
        employee_id = self._selected_settings_employee_id()
        feedback = build_settings_employee_guard_feedback(
            "generate_employee_qr",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=employee_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with self._busy_scope(
                "Empleadas: generando QR...",
                status_label=self.settings_employees_status_label,
            ), get_session() as session:
                result = generate_settings_employee_qr(session, employee_id=employee_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "QR fallido", str(exc))
            return

        self._refresh_settings_employees()
        result_feedback = build_settings_employee_result_feedback(
            "generate_employee_qr",
            employee_name=result.employee_name,
            employee_code=result.employee_code,
            asset_path=str(result.asset_path) if result.asset_path is not None else "",
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _handle_generate_employee_card(self) -> None:
        employee_id = self._selected_settings_employee_id()
        feedback = build_settings_employee_guard_feedback(
            "generate_employee_card",
            is_admin=self.current_role == RolUsuario.ADMIN,
            has_selection=employee_id is not None,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        try:
            with self._busy_scope(
                "Empleadas: generando credencial...",
                status_label=self.settings_employees_status_label,
            ), get_session() as session:
                result = generate_settings_employee_card(session, employee_id=employee_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Credencial fallida", str(exc))
            return

        self._refresh_settings_employees()
        if result.asset_path is not None:
            self._reveal_path(result.asset_path)
        self.settings_employees_status_label.setText(
            f"Credencial de staff '{result.employee_code}' generada."
        )

    def _prepare_client_qr_delivery(self, client: Cliente) -> tuple[str, Path, str]:
        if not (client.telefono or "").strip():
            raise ValueError("El cliente no tiene telefono registrado.")
        normalized_phone = self._normalize_whatsapp_phone(client.telefono or "")
        if len(normalized_phone) < 10:
            raise ValueError("El telefono del cliente no parece valido para WhatsApp.")
        qr_path = QrGenerator.path_for_client(client)
        if not qr_path.exists():
            qr_path = QrGenerator.generate_for_client(client)
        # E1-C2: sin tipo ni descuento; el mensaje solo lleva el codigo.
        qr_note = (
            f"Codigo de cliente: {client.codigo_cliente}\n"
            "Te comparto tu QR de cliente en la imagen adjunta."
        )
        return normalized_phone, qr_path, qr_note

    def _prepare_client_card_delivery(self, client: Cliente) -> tuple[str, Path, str]:
        normalized_phone, _qr_path, _qr_note = self._prepare_client_qr_delivery(client)
        # E1-C2: credencial estandar para todos, con o sin nivel viejo. Se
        # regenera para no reutilizar un PNG desactualizado (plantilla o logo).
        # `render_for_client` no escribe en la ficha (`card_image_path`).
        card_path = CustomerCardService.render_for_client(client)
        card_note = (
            f"Codigo de cliente: {client.codigo_cliente}\n"
            "Te comparto tu credencial de cliente en la imagen adjunta."
        )
        return normalized_phone, card_path, card_note

    def _render_client_card_safe(self, client: Cliente) -> tuple[Path | None, str | None]:
        try:
            # E1-C2: credencial estandar, sin nivel; no escribe en la ficha.
            card_path = CustomerCardService.render_for_client(client)
            return card_path, None
        except Exception as exc:  # noqa: BLE001
            return None, str(exc)

    def _selected_backup_path(self) -> Path | None:
        selected_row = self.settings_backup_table.currentRow()
        item = self.settings_backup_table.item(selected_row, 0)
        raw_path = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return resolve_selected_settings_backup_path(
            current_row=selected_row,
            raw_path=raw_path,
        )

    def _handle_create_backup(self) -> None:
        feedback = build_settings_backup_guard_feedback(
            "create_backup",
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return
        dump_format = str(self.settings_backup_format_combo.currentData() or "plain")
        try:
            result = create_settings_backup(
                dump_format=dump_format,
                retention_days=7,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Respaldo fallido", str(exc))
            return

        self._refresh_settings_backups()
        result_feedback = build_settings_backup_result_feedback(
            "create_backup",
            backup_name=result.backup_file.name,
            deleted_count=len(result.deleted_files),
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    def _run_quick_backup_flow(self, *, allow_continue_on_error: bool = False) -> bool:
        feedback = build_settings_backup_guard_feedback(
            "create_backup",
            is_admin=self.current_role == RolUsuario.ADMIN,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return False
        try:
            result = create_settings_backup(
                dump_format="custom",
                retention_days=14,
            )
        except Exception as exc:  # noqa: BLE001
            if not allow_continue_on_error:
                QMessageBox.critical(self, "Respaldo fallido", str(exc))
                return False
            continue_after_error = QMessageBox.question(
                self,
                "Respaldo fallido",
                f"No se pudo generar el respaldo antes de salir.\n\n{exc}\n\nQuieres continuar de todos modos?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return continue_after_error == QMessageBox.StandardButton.Yes

        self._refresh_settings_backups()
        result_feedback = build_settings_backup_result_feedback(
            "create_backup",
            backup_name=result.backup_file.name,
            deleted_count=len(result.deleted_files),
        )
        QMessageBox.information(self, "Respaldo rapido listo", result_feedback.message)
        return True

    def _handle_quick_backup(self) -> None:
        self._run_quick_backup_flow()

    def _handle_open_backup_folder(self) -> None:
        try:
            open_settings_backup_folder()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "No se pudo abrir", str(exc))

    def _handle_restore_backup(self) -> None:
        backup_path = self._selected_backup_path()
        feedback = build_settings_backup_guard_feedback(
            "restore_backup",
            is_admin=self.current_role == RolUsuario.ADMIN,
            backup_path=backup_path,
        )
        if feedback is not None:
            QMessageBox.warning(self, feedback.title, feedback.message)
            return

        assert backup_path is not None
        confirmation_view = build_settings_backup_restore_confirmation(backup_path.name)
        confirmation = QMessageBox.question(
            self,
            confirmation_view.title,
            confirmation_view.message,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            restore_settings_backup(
                backup_path,
                dispose_database=engine.dispose,
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Restauracion fallida", str(exc))
            return

        self.refresh_all()
        result_feedback = build_settings_backup_result_feedback(
            "restore_backup",
            backup_name=backup_path.name,
        )
        QMessageBox.information(self, result_feedback.title, result_feedback.message)

    @staticmethod
    def _normalize_whatsapp_phone(phone: str) -> str:
        digits = "".join(character for character in phone if character.isdigit())
        if digits.startswith("521") and len(digits) == 13:
            return f"52{digits[3:]}"
        if len(digits) == 10:
            return f"52{digits}"
        return digits

    def _get_whatsapp_templates(self) -> dict[str, str]:
        defaults = build_default_settings_whatsapp_templates()
        try:
            with get_session() as session:
                config = BusinessSettingsService.get_or_create(session)
                return resolve_settings_whatsapp_templates(
                    config,
                    default_templates=defaults,
                )
        except Exception:
            return defaults

    def _refresh_whatsapp_preview(self) -> None:
        template_key = str(self.settings_whatsapp_preview_combo.currentData() or "layaway_reminder")
        template_map = build_settings_whatsapp_template_map(
            layaway_reminder=self.settings_whatsapp_layaway_reminder_input.toPlainText(),
            layaway_liquidated=self.settings_whatsapp_layaway_liquidated_input.toPlainText(),
            client_promotion=self.settings_whatsapp_client_promotion_input.toPlainText(),
            client_followup=self.settings_whatsapp_client_followup_input.toPlainText(),
            client_greeting=self.settings_whatsapp_client_greeting_input.toPlainText(),
        )
        self.settings_whatsapp_preview_output.setPlainText(
            build_settings_whatsapp_preview_text(
                template_key=template_key,
                template_map=template_map,
                default_templates=build_default_settings_whatsapp_templates(),
            )
        )

    def _handle_reset_whatsapp_templates(self) -> None:
        defaults = build_default_settings_whatsapp_templates()
        self.settings_whatsapp_layaway_reminder_input.setPlainText(defaults["layaway_reminder"])
        self.settings_whatsapp_layaway_liquidated_input.setPlainText(defaults["layaway_liquidated"])
        self.settings_whatsapp_client_promotion_input.setPlainText(defaults["client_promotion"])
        self.settings_whatsapp_client_followup_input.setPlainText(defaults["client_followup"])
        self.settings_whatsapp_client_greeting_input.setPlainText(defaults["client_greeting"])
        self._refresh_whatsapp_preview()
        self.settings_whatsapp_status_label.setText("Se cargaron plantillas sugeridas. Guarda para aplicarlas.")
