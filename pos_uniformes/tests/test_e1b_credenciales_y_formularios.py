"""E1-B (R1, R2): formulario de cliente y credenciales (T-B11, T-B13,
T-B22, T-B23, T-B24).

E1-C2 (C10): el bloqueo temporal de credenciales sin nivel se sustituye por
la credencial estándar; las pruebas de credencial se ajustaron a eso.
"""

from __future__ import annotations

import os
import unittest
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QDialog, QDoubleSpinBox, QWidget
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from pos_uniformes.database.models import Cliente, NivelLealtad, RolUsuario, TipoCliente, Usuario
from pos_uniformes.services.clientes import identidad_service as ids
from pos_uniformes.services.configuracion.settings_client_action_service import create_settings_client, update_settings_client
from pos_uniformes.ui.dialogs import settings_prompt_dialogs as prompts
from pos_uniformes.ui.pos.main_window import MainWindow
from pos_uniformes.utils.config import settings
from tests.base_por_trabajador import es_base_de_prueba_local

_CARD = "pos_uniformes.ui.pos.main_window_configuracion.CustomerCardService.render_for_client"
_ATTACH = "pos_uniformes.ui.pos.main_window_configuracion.CustomerCardService.render_and_attach"


def _cliente(nivel):
    return Cliente(id=5, codigo_cliente="CLI-000005", nombre="Ana", tipo_cliente=TipoCliente.GENERAL,
                   descuento_preferente=Decimal("0.00"), nivel_lealtad=nivel, telefono="6671234567", activo=True)


def _ctx_vacio():
    class _Ctx:
        def __enter__(self_inner):
            return SimpleNamespace()

        def __exit__(self_inner, *a):
            return False

    return _Ctx()


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])


class FormularioClienteTests(_Qt):
    """T-B11 y T-B13. 2026-11-12: «el nivel viejo retíralo» (Daniel). El
    formulario ya no captura «Desc. preferente» y siempre devuelve 0.00."""

    def _abrir(self, **kw):
        capturado = {}

        def ejecutar(dialog):
            capturado["spins"] = dialog.findChildren(QDoubleSpinBox)
            return int(QDialog.DialogCode.Accepted)

        with patch.object(prompts.QDialog, "exec", ejecutar):
            datos = prompts.prompt_client_data(QWidget(), title="t", helper_text="h", **kw)
        return capturado, datos

    def test_alta_sin_campo_de_descuento(self) -> None:
        for kw in ({}, {"descuento_bloqueado": True}):
            with self.subTest(**kw):
                cap, datos = self._abrir(**kw)
                self.assertEqual(cap["spins"], [])
                self.assertEqual(datos["descuento_preferente"], "0.00")

    def test_edicion_no_devuelve_el_descuento_actual(self) -> None:
        actuales = {"nombre": "Ana", "tipo_cliente": "PROFESOR", "descuento_preferente": "15.00", "telefono": "", "notas": ""}
        cap, datos = self._abrir(current_values=actuales)
        self.assertEqual(cap["spins"], [])
        self.assertEqual(datos["descuento_preferente"], "0.00")
        self.assertEqual(datos["tipo_cliente"], "PROFESOR")
        self.assertEqual(datos["nombre"], "Ana")


class EdicionDesdeMainWindowTests(_Qt):
    """T-B13: al editar, el formulario se bloquea solo si el cliente no tiene nivel."""

    # E1-C1 (C10): la edición abre la ficha nueva (identidad y tipo). Con o sin
    # nivel, el formulario ya no ofrece descuento: los niveles quedan congelados
    # (D5) y la edición no los toca. Antes, con nivel, el descuento era editable.

    def _editar(self, nivel):
        cliente = _cliente(nivel)
        falso = SimpleNamespace(current_role=RolUsuario.ADMIN, _selected_settings_client_id=lambda: 5)
        ficha = {"nombre": "Ana", "telefono": "6671234567", "tipo_clave": "", "notas": "", "activo": "1", "archivado": "0"}
        with patch("pos_uniformes.ui.pos.main_window_configuracion.get_session", return_value=_ctx_vacio()), patch(
            "pos_uniformes.ui.pos.main_window_configuracion.cargar_ficha", return_value=ficha
        ), patch("pos_uniformes.ui.pos.main_window_configuracion.tipos_para_combo", return_value=[("GENERAL", "General")]), patch(
            "pos_uniformes.ui.pos.main_window_configuracion.prompt_cliente_ficha", return_value=None
        ) as prompt:
            MainWindow._handle_update_client(falso)
        self.assertEqual(cliente.nivel_lealtad, nivel)
        return prompt.call_args.kwargs

    def test_sin_nivel_bloquea(self) -> None:
        kwargs = self._editar(None)
        self.assertNotIn("descuento_bloqueado", kwargs)
        self.assertNotIn("descuento_preferente", kwargs["current_values"])

    def test_con_nivel_no_cambia(self) -> None:
        kwargs = self._editar(NivelLealtad.BASICO)
        self.assertNotIn("descuento_bloqueado", kwargs)
        self.assertNotIn("descuento_preferente", kwargs["current_values"])


class CredencialesTests(_Qt):
    """T-B22 y T-B23, ajustadas en E1-C2: credencial estándar para todos."""

    def test_tb22_render_bloqueado_sin_nivel(self) -> None:
        # Antes: bloqueada con «Disponible en E1-C». Ahora: credencial estándar.
        cliente = _cliente(None)
        with patch(_CARD, return_value=Path("credencial.png")) as render, patch(_ATTACH) as adjuntar:
            ruta, error = MainWindow._render_client_card_safe(SimpleNamespace(), cliente)
        self.assertEqual(ruta, Path("credencial.png"))
        self.assertIsNone(error)
        render.assert_called_once_with(cliente)
        adjuntar.assert_not_called()
        self.assertIsNone(cliente.card_image_path)
        self.assertIsNone(cliente.nivel_lealtad)

    def test_tb22_con_nivel_se_genera_como_hoy(self) -> None:
        # Con nivel viejo se genera la MISMA credencial estándar (D5).
        with patch(_CARD, return_value=Path("credencial.png")) as render, patch(_ATTACH) as adjuntar:
            ruta, error = MainWindow._render_client_card_safe(SimpleNamespace(), _cliente(NivelLealtad.LEAL))
        self.assertEqual(ruta, Path("credencial.png"))
        self.assertIsNone(error)
        render.assert_called_once()
        adjuntar.assert_not_called()

    def test_tb23_whatsapp_de_credencial_bloqueado(self) -> None:
        # Antes: WhatsApp de credencial bloqueado sin nivel. Ahora se prepara
        # con la credencial estándar y el mensaje lleva el código, sin nivel.
        cliente = _cliente(None)
        falso = SimpleNamespace(
            _selected_settings_client_id=lambda: 5,
            _normalize_whatsapp_phone=lambda t: t,
            _get_whatsapp_templates=lambda: {"client_promotion": "", "client_greeting": "", "client_followup": "Hola"},
            _reveal_path=lambda p: None,
        )
        falso._prepare_client_qr_delivery = lambda c: MainWindow._prepare_client_qr_delivery(falso, c)
        falso._prepare_client_card_delivery = lambda c: MainWindow._prepare_client_card_delivery(falso, c)
        sesion = SimpleNamespace(get=lambda _m, _i: cliente, commit=lambda: None)

        class _Ctx:
            def __enter__(self_inner):
                return sesion

            def __exit__(self_inner, *a):
                return False

        with patch("pos_uniformes.ui.pos.main_window_configuracion.get_session", return_value=_Ctx()), patch(
            _CARD, return_value=Path("credencial.png")
        ) as render, patch("pos_uniformes.ui.pos.main_window_configuracion.QrGenerator.path_for_client", return_value=Path(__file__)), patch(
            "pos_uniformes.ui.pos.main_window_configuracion.prompt_client_whatsapp_data", return_value=("followup", "")
        ), patch("pos_uniformes.ui.pos.main_window_configuracion.QMessageBox.information"), patch(
            "pos_uniformes.ui.pos.main_window_configuracion.QMessageBox.warning"
        ) as aviso, patch("pos_uniformes.ui.pos.main_window_configuracion.webbrowser.open", return_value=True) as navegador:
            MainWindow._handle_open_client_whatsapp(falso)
        aviso.assert_not_called()
        render.assert_called_once_with(cliente)
        url = navegador.call_args.args[0]
        self.assertIn("CLI-000005", url)
        self.assertNotIn("Nivel", url)
        self.assertNotIn("Descuento", url)


class AccionesDeConfiguracionTests(_Qt):
    """T-B24: crear y editar en Configuración no generan credencial sin nivel."""

    def setUp(self) -> None:
        url = make_url(settings.database_url)
        if not es_base_de_prueba_local(url):
            self.skipTest("Solo corre contra la base local de prueba.")
        self.engine = create_engine(url)
        self.addCleanup(self.engine.dispose)
        self.conn = self.engine.connect()
        self.addCleanup(self.conn.close)
        self.tx = self.conn.begin()
        self.addCleanup(self.tx.rollback)
        self.s = Session(bind=self.conn, join_transaction_mode="create_savepoint")
        self.addCleanup(self.s.close)
        admin = Usuario(username=f"e1b_admin_{uuid.uuid4().hex[:6]}", nombre_completo="Admin E1-B", password_hash="x",
                        rol=RolUsuario.ADMIN, activo=True)
        self.s.add(admin)
        self.s.flush()
        self.admin_id = admin.id
        self.render = lambda c: MainWindow._render_client_card_safe(SimpleNamespace(), c)

    def test_crear_y_editar(self) -> None:
        payload = {"nombre": "Cliente E1-B", "tipo_cliente": "GENERAL", "descuento_preferente": "0.00",
                   "telefono": "9988776655", "notas": ""}
        with patch(_CARD) as card:
            creado = create_settings_client(self.s, admin_user_id=self.admin_id, payload=payload, render_card=self.render)
            cliente = self.s.query(Cliente).filter_by(codigo_cliente=creado.client_code).one()
            editado = update_settings_client(self.s, admin_user_id=self.admin_id, client_id=cliente.id,
                                             payload={**payload, "nombre": "Cliente E1-B editado", "descuento_preferente": "10.00"},
                                             render_card=self.render)
        # E1-C2 (C10): estas funciones viejas siguen intactas; con el render de
        # la pantalla ahora generan la credencial estándar (aquí simulada).
        self.assertEqual(card.call_count, 2)
        self.assertIsNotNone(creado.card_path)
        self.assertIsNone(creado.card_error)
        self.assertIsNone(editado.card_error)
        self.s.refresh(cliente)
        self.assertIsNone(cliente.nivel_lealtad)
        self.assertEqual(Decimal(cliente.descuento_preferente), Decimal("0.00"))
        self.assertEqual(cliente.origen_alta, ids.ORIGEN_POS_ADMIN)

    def test_tipo_clave_del_formulario_llega_a_tipo_cliente_id(self) -> None:
        """2026-11-12: el `tipo_clave` del combo nuevo se guarda en el tipo que manda."""
        from pos_uniformes.database.models import ClienteTipo
        from pos_uniformes.services.configuracion.settings_client_action_service import load_settings_client_prompt_snapshot

        payload = {"nombre": "Cliente tipo", "tipo_cliente": "PROFESOR", "tipo_clave": "DOCENTE",
                   "descuento_preferente": "0.00", "telefono": "9988776644", "notas": ""}
        creado = create_settings_client(self.s, admin_user_id=self.admin_id, payload=payload)
        cliente = self.s.query(Cliente).filter_by(codigo_cliente=creado.client_code).one()
        self.assertEqual(load_settings_client_prompt_snapshot(self.s, client_id=cliente.id).tipo_clave, "DOCENTE")
        update_settings_client(self.s, admin_user_id=self.admin_id, client_id=cliente.id,
                               payload={**payload, "tipo_cliente": "MAYORISTA", "tipo_clave": "INSTITUCION"})
        self.s.flush()
        self.s.refresh(cliente)
        self.assertEqual(self.s.get(ClienteTipo, cliente.tipo_cliente_id).clave, "INSTITUCION")


if __name__ == "__main__":
    unittest.main()
