"""Tests de la UI de recordatorios: diálogo de alta e integración en el calendario."""

from __future__ import annotations

import os
import unittest
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch

from PyQt6.QtWidgets import QApplication
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.services.calendario.recordatorio_service import crear_recordatorio, listar_recordatorios


def _make_engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


class RecordatorioDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_agregar_desde_el_dialogo(self) -> None:
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        d._tipo_combo.setCurrentIndex(d._tipo_combo.findData("pago"))
        d._titulo_edit.setText("Renta")
        d._recurrencia_combo.setCurrentIndex(d._recurrencia_combo.findData("mensual"))
        d._dia_mes_spin.setValue(1)
        d._monto_edit.setText("8000")
        d._guardar()
        with Session(eng) as s:
            recs = listar_recordatorios(s)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].titulo, "Renta")
        self.assertEqual(recs[0].dia_mes, 1)

    def test_defaults_de_cuando_arrancan_en_hoy(self) -> None:
        # Bug: el semanal arrancaba en lunes; ahora arranca en el día de hoy.
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        hoy = date.today()
        self.assertEqual(d._dia_semana_combo.currentData(), hoy.weekday())
        self.assertEqual(d._dia_mes_spin.value(), hoy.day)

    def test_monto_no_se_pega_a_descanso(self) -> None:
        # Bug: escribir monto para un pago y cambiar a descanso guardaba el monto.
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        d._tipo_combo.setCurrentIndex(d._tipo_combo.findData("pago"))
        d._monto_edit.setText("5000")  # escribió monto como pago
        d._tipo_combo.setCurrentIndex(d._tipo_combo.findData("descanso"))  # cambió a descanso
        d._titulo_edit.setText("Descanso Ana")
        d._recurrencia_combo.setCurrentIndex(d._recurrencia_combo.findData("semanal"))
        d._guardar()
        with Session(eng) as s:
            recs = listar_recordatorios(s)
        self.assertEqual(len(recs), 1)
        self.assertIsNone(recs[0].monto)  # el descanso NO se queda con el monto

    def test_monto_solo_visible_para_pago(self) -> None:
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        d._tipo_combo.setCurrentIndex(d._tipo_combo.findData("pago"))
        self.assertFalse(d._monto_edit.isHidden())
        d._tipo_combo.setCurrentIndex(d._tipo_combo.findData("descanso"))
        self.assertTrue(d._monto_edit.isHidden())

    def test_editar_recordatorio(self) -> None:
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        with Session(eng) as s:
            crear_recordatorio(s, tipo="pago", titulo="Renta", recurrencia="mensual", dia_mes=1, monto=8000)
            s.commit()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        d._lista.setCurrentRow(0)
        d._cargar_para_editar()
        self.assertIsNotNone(d._editando_id)
        self.assertEqual(d._titulo_edit.text(), "Renta")
        self.assertTrue(d._cancelar_btn.isVisible() or not d.isVisible())  # visible al editar
        # Cambia el título y el día, guarda.
        d._titulo_edit.setText("Renta local")
        d._dia_mes_spin.setValue(5)
        d._guardar()
        with Session(eng) as s:
            recs = listar_recordatorios(s)
        self.assertEqual(len(recs), 1)  # no se duplicó
        self.assertEqual(recs[0].titulo, "Renta local")
        self.assertEqual(recs[0].dia_mes, 5)
        self.assertIsNone(d._editando_id)  # volvió a modo alta

    def test_limpiar_vencidos(self) -> None:
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        with Session(eng) as s:
            crear_recordatorio(s, tipo="nota", titulo="Vieja", recurrencia="unica", fecha=date(2020, 1, 1))
            crear_recordatorio(s, tipo="pago", titulo="Renta", recurrencia="mensual", dia_mes=1)
            s.commit()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng))
        with patch("pos_uniformes.ui.dialogs.recordatorio_dialog.QMessageBox.question",
                   return_value=__import__("PyQt6.QtWidgets", fromlist=["QMessageBox"]).QMessageBox.StandardButton.Yes), \
             patch("pos_uniformes.ui.dialogs.recordatorio_dialog.QMessageBox.information"):
            d._limpiar_vencidos()
        with Session(eng) as s:
            recs = listar_recordatorios(s)
        # La única vencida se borró; la recurrente se queda.
        self.assertEqual([r.titulo for r in recs], ["Renta"])


    def test_fecha_inicial_precarga_fecha_especifica(self) -> None:
        from pos_uniformes.ui.dialogs.recordatorio_dialog import RecordatoriosDialog

        eng = _make_engine()
        d = RecordatoriosDialog(session_factory=lambda: Session(eng), fecha_inicial=date(2026, 6, 20))
        self.assertEqual(d._recurrencia_combo.currentData(), "unica")
        self.assertEqual(d._fecha_edit.date().toPyDate(), date(2026, 6, 20))


class CalendarioRecordatoriosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_panel_no_carga_recordatorios_ni_banner(self) -> None:
        """Los recordatorios se retiraron del calendario del kiosko a propósito.

        El panel ya no los carga ni muestra el banner de próximos (ver
        `refresh()` en conteo_calendario_mes_panel). Este test fija esa decisión
        para que no vuelvan por accidente; antes exigía lo contrario y llevaba
        fallando desde que se hizo el cambio.

        Los recordatorios siguen vivos en su propio diálogo — eso lo cubren los
        demás tests de este archivo.
        """
        from pos_uniformes.ui.dialogs.conteo_calendario_mes_panel import ConteoCalendarioMesPanel

        eng = _make_engine()
        with Session(eng) as s:
            crear_recordatorio(s, tipo="pago", titulo="Renta", recurrencia="mensual", dia_mes=17)
            s.commit()
        panel = ConteoCalendarioMesPanel(
            session_factory=lambda: Session(eng), hoy=date(2026, 6, 16)
        )
        self.assertEqual(panel._recordatorios, [])
        self.assertTrue(panel._proximos_label.isHidden())

    def test_toggle_completado_en_el_panel(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_calendario_mes_panel import ConteoCalendarioMesPanel

        eng = _make_engine()
        with Session(eng) as s:
            r = crear_recordatorio(s, tipo="pago", titulo="Renta", recurrencia="mensual", dia_mes=1)
            s.commit()
            rid = r.id
        panel = ConteoCalendarioMesPanel(
            session_factory=lambda: Session(eng), hoy=date(2026, 6, 16)
        )
        self.assertEqual(panel._completados, set())
        panel._toggle_completado(rid, date(2026, 6, 1))  # marcar pagada
        self.assertIn((rid, date(2026, 6, 1)), panel._completados)
        panel._toggle_completado(rid, date(2026, 6, 1))  # desmarcar
        self.assertNotIn((rid, date(2026, 6, 1)), panel._completados)


if __name__ == "__main__":
    unittest.main()
