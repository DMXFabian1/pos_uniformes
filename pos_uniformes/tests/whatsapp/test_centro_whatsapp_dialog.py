"""Ventana del Centro de WhatsApp (Oficina): el recorrido de una campaña y de
un aviso, con una base en memoria y sin abrir WhatsApp de verdad."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMessageBox
from sqlalchemy import select

from pos_uniformes.database.models import Cliente, WhatsappMensaje
from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw
from pos_uniformes.tests.whatsapp.test_centro_whatsapp import _Base
from pos_uniformes.ui.dialogs.centro_whatsapp_dialog import CentroWhatsappDialog

MEDIODIA = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)


class _SesionDePrueba:
    def __init__(self, session) -> None:
        self.s = session

    def __call__(self):
        return self

    def __enter__(self):
        return self.s

    def __exit__(self, *_exc):
        return False


class CentroWhatsappDialogTests(_Base):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        super().setUp()
        # La ventana usa la hora real; las compras y abonos de prueba se ponen
        # cerca de «ahora» y el horario se fija al mediodía.
        self.abiertos: list[str] = []
        p = patch.object(cw, "en_horario", return_value=True)
        p.start()
        self.addCleanup(p.stop)
        # Que ningún cuadro de diálogo espere un clic.
        for nombre in ("information", "warning", "critical"):
            q = patch.object(QMessageBox, nombre)
            q.start()
            self.addCleanup(q.stop)

    def _ventana(self) -> CentroWhatsappDialog:
        dlg = CentroWhatsappDialog(
            None, usuario_id=self.admin.id, abrir_sesion=_SesionDePrueba(self.s),
            abrir_chat=lambda url, _parent: self.abiertos.append(url) or True,
        )
        self.addCleanup(dlg.deleteLater)
        return dlg

    def _clienta_hoy(self, nombre, telefono):
        c = self._clienta(nombre, telefono, compro_hace_dias=None)
        from pos_uniformes.database.models import LibretaVenta
        import uuid
        from decimal import Decimal

        self.s.add(LibretaVenta(employee_code="VEND-2", employee_name="V", tipo="venta", monto_total=Decimal("1"),
                                monto_neto=Decimal("1"), operacion_uuid=str(uuid.uuid4()), detalle=[],
                                cliente_id=c.id, created_at=datetime.now(timezone.utc) - timedelta(days=3)))
        self.s.flush()
        return c

    def test_campana_de_principio_a_fin(self):
        self._clienta_hoy("Ana López", "4420000001")
        bety = self._clienta_hoy("Bety", "4420000002")
        dlg = self._ventana()
        dlg.tabs.setCurrentWidget(dlg._pestana_campanas)
        dlg.campana_nombre.setText("Regreso a clases")
        dlg.ver_audiencia()
        self.assertIn("<b>2</b> recibirán", dlg.campana_conteo.text())
        dlg.crear_campana()
        self.assertEqual(dlg.envio_siguiente.text().split(" (")[0], "Siguiente: Ana López")
        self.assertIn(cw.PIE_BAJA, dlg.envio_texto.toPlainText())
        # «Ya lo envié» solo después de abrir el chat.
        self.assertFalse(dlg.btn_promo_enviado.isEnabled())
        dlg.abrir_siguiente()
        self.assertEqual(len(self.abiertos), 1)
        self.assertIn("wa.me/524420000001", self.abiertos[0])
        self.assertTrue(dlg.btn_promo_enviado.isEnabled())
        dlg.marcar_siguiente(cw.ENVIADO)
        self.assertIn("Bety", dlg.envio_siguiente.text())
        # Bety pide BAJA.
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dlg.baja_siguiente()
        self.assertIsNotNone(self.s.get(Cliente, bety.id).whatsapp_baja_en)
        self.assertEqual(dlg.envio_siguiente.text(), "Nadie más por ahora.")
        estados = [m.estado for m in self.s.scalars(select(WhatsappMensaje).order_by(WhatsappMensaje.id))]
        self.assertEqual(estados, [cw.ENVIADO, cw.SALTADO])
        dlg.tabs.setCurrentWidget(dlg._pestana_bajas)
        self.assertEqual(dlg.tabla_bajas.rowCount(), 1)
        dlg.tabs.setCurrentWidget(dlg._pestana_historial)
        self.assertEqual(dlg.tabla_historial.rowCount(), 2)

    def test_aviso_de_monedero(self):
        gaby = self._clienta_hoy("Gabriela", "4420000026")
        mov = self._abono(gaby, "32.80", hace_dias=0)
        mov.created_at = datetime.now(timezone.utc) - timedelta(hours=1)
        self.s.flush()
        dlg = self._ventana()
        self.assertEqual(dlg.tabla_avisos.rowCount(), 1)
        dlg.tabla_avisos.selectRow(0)
        self.assertIn("$32.80", dlg.texto_aviso.toPlainText())
        self.assertFalse(dlg.btn_aviso_enviado.isEnabled())
        dlg._abrir_aviso()
        self.assertTrue(dlg.btn_aviso_enviado.isEnabled())
        dlg._marcar_aviso(cw.ENVIADO)
        self.assertEqual(dlg.tabla_avisos.rowCount(), 0)


if __name__ == "__main__":
    unittest.main()
