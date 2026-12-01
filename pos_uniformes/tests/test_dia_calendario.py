"""Detalle del día en el calendario del kiosko + consulta de pago con gafete."""

from __future__ import annotations

import os
import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from pos_uniformes.database.models import Empleada, EmpleadaEvento, EmpleadaHorario
from pos_uniformes.services.calendario import dia_calendario_service as svc
from pos_uniformes.services.nomina.calendario_empleadas_service import (
    DESCANSO,
    MODO_POR_DIA,
    PAGO,
    chips_calendario_mes,
    guardar_horario,
)
from pos_uniformes.services.nomina.nomina_service import DetallePago

HOY = date(2026, 9, 9)  # miércoles


def _factory():
    engine = create_engine("sqlite://")
    Empleada.__table__.create(engine)
    EmpleadaHorario.__table__.create(engine)
    EmpleadaEvento.__table__.create(engine)
    from pos_uniformes.database.models import AuditoriaAusencias, SolicitudDescanso

    SolicitudDescanso.__table__.create(engine)
    AuditoriaAusencias.__table__.create(engine)
    return sessionmaker(bind=engine)


def _seed(s):
    s.add_all([
        Empleada(codigo="VEND-1", nombre_completo="Daniel Fabian", activo=True),
        Empleada(codigo="ENC-1", nombre_completo="Encargado Prueba", activo=True),
        Empleada(codigo="VEND-2", nombre_completo="Fanny López", activo=True),
        Empleada(codigo="VEND-6", nombre_completo="Nayeli Ruiz", activo=True),
        Empleada(codigo="VEND-9", nombre_completo="Lupita Baja", activo=False),
    ])
    s.commit()
    guardar_horario(s, "VEND-2", descanso_weekday=1, ciclo_dias_pago=7, fecha_ultimo_pago=date(2026, 9, 4), actualizar_ultimo_pago=True)
    guardar_horario(s, "VEND-6", descanso_weekday=None, ciclo_dias_pago=7, modo_pago=MODO_POR_DIA, dias_trabajo=[5, 6], fecha_ultimo_pago=date(2026, 9, 6), actualizar_ultimo_pago=True)


def _detalle(code, total_base="1300.00", com=10, faltas=0, por_dia=False):
    return DetallePago(
        employee_code=code, desde=date(2026, 9, 5), hasta=HOY, comisiones=com,
        sueldo_base=Decimal(total_base), tarifa_comision=Decimal("2.00"), faltas=faltas,
        descuento_falta=Decimal("216.67"),
        dias_trabajados=2 if por_dia else None, tarifa_dia=Decimal("216.67") if por_dia else None,
    )


class ChipsPorDiaTests(unittest.TestCase):
    def test_naye_no_aparece_descansando_entre_semana(self) -> None:
        with _factory()() as s:
            _seed(s)
            chips = chips_calendario_mes(s, 2026, 9, HOY)
        # Fanny descansa los martes; Naye (por días) no ensucia ningún día con "descanso".
        self.assertIn((DESCANSO, "Fanny"), chips[date(2026, 9, 8)])
        for fecha, lista in chips.items():
            self.assertNotIn((DESCANSO, "Nayeli"), lista, fecha)
        # Pero su pago sí se proyecta (último día de su patrón: domingo 13).
        self.assertIn((PAGO, "Nayeli"), chips[date(2026, 9, 13)])


    def test_las_faltas_tambien_salen_en_el_calendario(self) -> None:
        """Daniel las quiso visibles (2026-09-09): el encargado apunta y todos ven."""
        from pos_uniformes.services.nomina.calendario_empleadas_service import FALTA, marcar_dia

        with _factory()() as s:
            _seed(s)
            marcar_dia(s, "VEND-2", date(2026, 9, 10), FALTA, nota="apuntada por ENC-1")
            s.commit()
            chips = chips_calendario_mes(s, 2026, 9, HOY)
        self.assertIn((FALTA, "Fanny"), chips[date(2026, 9, 10)])

    def test_una_falta_no_se_confunde_con_descanso(self) -> None:
        from pos_uniformes.services.nomina.calendario_empleadas_service import FALTA, marcar_dia

        with _factory()() as s:
            _seed(s)
            marcar_dia(s, "VEND-2", date(2026, 9, 10), FALTA)
            s.commit()
            chips = chips_calendario_mes(s, 2026, 9, HOY)
        del_dia = chips[date(2026, 9, 10)]
        self.assertNotIn((DESCANSO, "Fanny"), del_dia)


class ResumenDiaTests(unittest.TestCase):
    def test_el_detalle_del_dia_lista_las_faltas(self) -> None:
        from pos_uniformes.services.nomina.calendario_empleadas_service import FALTA, marcar_dia

        with _factory()() as s:
            _seed(s)
            marcar_dia(s, "VEND-2", date(2026, 9, 10), FALTA)
            s.commit()
            r = svc.resumen_dia(s, date(2026, 9, 10), HOY)
        self.assertEqual(r.faltas, ["Fanny"])
        self.assertEqual(r.descansan, [])
        self.assertFalse(r.vacio)  # un día con solo faltas ya no está vacío

    def test_resumen_del_dia(self) -> None:
        conteo = SimpleNamespace(escuela_nombre="Primaria Juárez", vencida=True)
        with _factory()() as s, patch(
            "pos_uniformes.services.inventario.conteo_calendario_service.obtener_calendario_conteo", return_value=[conteo]
        ), patch(
            "pos_uniformes.services.inventario.conteo_calendario_service.agrupar_calendario_por_dia", return_value={8: [conteo]}
        ):
            _seed(s)
            r = svc.resumen_dia(s, date(2026, 9, 8), HOY)
        self.assertEqual(r.descansan, ["Fanny"])
        self.assertEqual([c.escuela_nombre for c in r.conteos], ["Primaria Juárez"])
        self.assertFalse(r.vacio)
        self.assertEqual(svc.fecha_en_palabras(date(2026, 9, 8)), "Martes 8 de septiembre de 2026")


class VistaDePagosTests(unittest.TestCase):
    def setUp(self) -> None:
        self.factory = _factory()
        self._p = patch.object(
            svc, "_pago_vista",
            side_effect=lambda s, e, hoy: svc.PagoVista(str(e.codigo), e.nombre_completo, _detalle(e.codigo), date(2026, 9, 11), True),
        )
        self._p.start()

    def tearDown(self) -> None:
        self._p.stop()

    def test_empleada_ve_solo_el_suyo(self) -> None:
        with self.factory() as s:
            _seed(s)
            v = svc.vista_de_pagos(s, "EMPÑVEND-2", HOY)  # teclado español: Ñ = :
        self.assertFalse(v.todas)
        self.assertEqual(v.quien, "Fanny")
        self.assertEqual([p.employee_code for p in v.pagos], ["VEND-2"])

    def test_dueno_y_encargado_ven_todas_sin_ellos(self) -> None:
        with self.factory() as s:
            _seed(s)
            for gafete in ("EMP:VEND-1", "ENC-1"):
                v = svc.vista_de_pagos(s, gafete, HOY)
                self.assertTrue(v.todas)
                self.assertEqual(sorted(p.employee_code for p in v.pagos), ["VEND-2", "VEND-6"])

    def test_codigos_invalidos(self) -> None:
        with self.factory() as s:
            _seed(s)
            self.assertIsNone(svc.vista_de_pagos(s, "SKU004838", HOY))
            self.assertIsNone(svc.vista_de_pagos(s, "EMP:VEND-9", HOY))  # de baja
            self.assertIsNone(svc.vista_de_pagos(s, "   ", HOY))


class LineasPagoTests(unittest.TestCase):
    def test_semana_con_falta(self) -> None:
        p = svc.PagoVista("VEND-2", "Fanny López", _detalle("VEND-2", com=45, faltas=1), date(2026, 9, 11), True)
        lineas = svc.lineas_pago(p, HOY)
        self.assertEqual(lineas[0], "Sueldo: $1,300.00")
        self.assertEqual(lineas[1], "45 comisiones × $2.00 = $90.00")
        self.assertEqual(lineas[2], "1 falta(s): −$216.67")
        self.assertEqual(lineas[3], "TOTAL HOY: $1,173.33")
        self.assertEqual(lineas[4], "Te toca cobrar el viernes 11 de septiembre.")

    def test_el_prestamo_sale_en_cuanto_llevas(self) -> None:
        from dataclasses import replace

        det = replace(_detalle("VEND-4", com=83), prestamos=Decimal("30.00"))
        p = svc.PagoVista("VEND-4", "Stayce", det, date(2026, 9, 11), True)
        lineas = svc.lineas_pago(p, HOY)
        self.assertIn("Préstamo: −$30.00", lineas)
        self.assertIn("TOTAL HOY: $1,436.00", lineas)
        self.assertFalse(any("siguen quedando" in l for l in lineas))
        grande = replace(_detalle("VEND-4", com=0), prestamos=Decimal("2000.00"))
        lineas = svc.lineas_pago(svc.PagoVista("VEND-4", "Stayce", grande, date(2026, 9, 11), True), HOY)
        self.assertIn("Préstamo: −$1,300.00", lineas)
        self.assertIn("Del préstamo te siguen quedando $700.00.", lineas)

    def test_por_dia_y_atrasado(self) -> None:
        p = svc.PagoVista("VEND-6", "Nayeli", _detalle("VEND-6", "433.34", com=3, por_dia=True), date(2026, 9, 6), False)
        lineas = svc.lineas_pago(p, HOY)
        self.assertIn("Sin horario configurado", lineas[0])
        self.assertEqual(lineas[1], "2 día(s) × $216.67 = $433.34")
        self.assertIn("(atrasado)", lineas[-1])


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _dlg(self):
        from pos_uniformes.ui.dialogs.dia_calendario_dialog import DiaCalendarioDialog

        resumen = svc.ResumenDia(date(2026, 9, 8), descansan=["Fanny"], pagos=[], conteos=[SimpleNamespace(escuela_nombre="Juárez", vencida=False)])
        with patch.object(DiaCalendarioDialog, "_cargar_resumen", return_value=resumen):
            return DiaCalendarioDialog(None, date(2026, 9, 8), hoy=HOY)

    def test_tarjetas_y_pago_propio(self) -> None:
        from PyQt6.QtWidgets import QLabel

        dlg = self._dlg()
        textos = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertIn("Fanny", textos)
        self.assertIn("Juárez", textos)
        self.assertFalse(dlg.pago_box.isVisible())
        vista = svc.VistaPagos(False, "Fanny", [svc.PagoVista("VEND-2", "Fanny López", _detalle("VEND-2", com=45), date(2026, 9, 11), True)])
        with patch.object(dlg, "_consultar_pagos", return_value=vista):
            dlg.scan_input.setText("EMP:VEND-2")
            dlg.scan_input.returnPressed.emit()
        self.assertTrue(dlg.pago_box.isVisibleTo(dlg))
        textos = [w.text() for w in dlg.pago_box.findChildren(QLabel)]
        self.assertIn("TOTAL HOY", textos)
        self.assertIn("$1,390.00", textos)
        self.assertEqual(dlg.scan_input.text(), "")
        self.assertTrue(dlg._timer_ocultar.isActive())
        dlg.ocultar_pago()
        self.assertFalse(dlg.pago_box.isVisibleTo(dlg))

    def test_todas_en_tabla_y_codigo_invalido(self) -> None:
        from PyQt6.QtWidgets import QTableWidget

        dlg = self._dlg()
        vista = svc.VistaPagos(True, "Daniel", [
            svc.PagoVista("VEND-2", "Fanny López", _detalle("VEND-2"), date(2026, 9, 11), True),
            svc.PagoVista("VEND-6", "Nayeli Ruiz", _detalle("VEND-6", "433.34", por_dia=True), HOY, True),
        ])
        with patch.object(dlg, "_consultar_pagos", return_value=vista), \
                patch.object(dlg, "_pedir_pin_dueno", return_value=True):
            dlg.scan_input.setText("EMP:VEND-1")
            dlg.scan_input.returnPressed.emit()
        tabla = dlg.pago_box.findChildren(QTableWidget)[0]
        self.assertEqual(tabla.rowCount(), 2)
        self.assertEqual(tabla.item(0, 0).text(), "Fanny")
        self.assertEqual(tabla.item(1, 1).text(), "2 d × $216.67")
        self.assertEqual(tabla.item(1, 5).text(), "hoy")
        with patch.object(dlg, "_consultar_pagos", return_value=None):
            dlg.scan_input.setText("SKU1")
            dlg.scan_input.returnPressed.emit()
        self.assertTrue(dlg.error_label.isVisibleTo(dlg))
        self.assertIn("no es un gafete", dlg.error_label.text())


class PanelClickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_clic_en_dia_abre_detalle(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_calendario_mes_panel import ConteoCalendarioMesPanel

        panel = ConteoCalendarioMesPanel(None, session_factory=lambda: None, hoy=HOY, refresh_on_init=False)
        panel._render()
        abiertos = []
        with patch("pos_uniformes.ui.dialogs.dia_calendario_dialog.DiaCalendarioDialog") as Dlg:
            Dlg.return_value.exec.side_effect = lambda: abiertos.append(Dlg.call_args.args[1])
            panel._agregar_recordatorio_en(date(2026, 9, 8))
        self.assertEqual(abiertos, [date(2026, 9, 8)])


class OtrosMesesTests(unittest.TestCase):
    """Daniel, 2026-11-05: «no puedo ver los detalles de pasado, ni los del futuro».

    El calendario del kiosko cargaba lo de las empleadas solo para el mes en que
    se abría; al pasar de mes se quedaba vacío. Y de los pagos solo pintaba el
    próximo, así que un mes futuro no traía ninguno."""

    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_un_mes_futuro_trae_sus_dias_de_pago(self) -> None:
        with _factory()() as s:
            _seed(s)
            octubre = chips_calendario_mes(s, 2026, 10, HOY)
        # Fanny cobra cada 7 días desde el viernes 4 de sep: todos los viernes de octubre.
        viernes = [d for d, chips in sorted(octubre.items()) if (PAGO, "Fanny") in chips]
        self.assertEqual(viernes, [date(2026, 10, d) for d in (2, 9, 16, 23, 30)])

    def test_una_empleada_de_baja_no_sale_cobrando_cada_semana(self) -> None:
        with _factory()() as s:
            _seed(s)
            guardar_horario(s, "VEND-9", descanso_weekday=2, ciclo_dias_pago=7, fecha_ultimo_pago=date(2026, 6, 1), actualizar_ultimo_pago=True)
            octubre = chips_calendario_mes(s, 2026, 10, HOY)
        self.assertFalse([d for d, chips in octubre.items() if (PAGO, "VEND-9") in chips])

    def test_los_pagos_proyectados_no_ensucian_el_pasado(self) -> None:
        with _factory()() as s:
            _seed(s)
            septiembre = chips_calendario_mes(s, 2026, 9, HOY)
        pagos = [d for d, chips in sorted(septiembre.items()) if (PAGO, "Fanny") in chips]
        self.assertEqual(pagos, [date(2026, 9, d) for d in (11, 18, 25)])   # nada antes de hoy (miércoles 9)

    def test_al_cambiar_de_mes_se_cargan_las_empleadas_de_ese_mes(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_calendario_mes_panel import ConteoCalendarioMesPanel

        fabrica = _factory()
        with fabrica() as s:
            _seed(s)
        panel = ConteoCalendarioMesPanel(None, session_factory=fabrica, hoy=HOY, refresh_on_init=False)
        panel._emp_chips, panel._estados, panel._recordatorios, panel._completados = {}, [], [], set()
        panel._cambiar_mes(+1)
        self.assertIn((DESCANSO, "Fanny"), panel._emp_chips.get(date(2026, 10, 6), []))   # martes
        panel._cambiar_mes(-2)
        self.assertIn((DESCANSO, "Fanny"), panel._emp_chips.get(date(2026, 8, 4), []))
        self.assertTrue(all(d.month == 8 for d in panel._emp_chips))

    def test_con_gafete_se_ve_lo_de_ese_dia(self) -> None:
        from PyQt6.QtWidgets import QLabel

        from pos_uniformes.ui.dialogs.dia_calendario_dialog import DiaCalendarioDialog

        resumen = svc.ResumenDia(date(2026, 9, 2))
        with patch.object(DiaCalendarioDialog, "_cargar_resumen", return_value=resumen):
            dlg = DiaCalendarioDialog(None, date(2026, 9, 2), session_factory=lambda: SimpleNamespace(close=lambda: None), hoy=HOY)
        vista = svc.VistaPagos(False, "Fanny", [svc.PagoVista("VEND-2", "Fanny López", _detalle("VEND-2"), date(2026, 9, 11), True)])
        with patch.object(svc, "vista_de_pagos", return_value=vista), patch(
            "pos_uniformes.services.nomina.nomina_service.detalle_del_dia",
            return_value=["⭐ 12 comisiones en 5 ventas", "Entró en el pago del viernes 4 de sep ($1,324.00)"],
        ) as detalle:
            dlg.scan_input.setText("EMP:VEND-2")
            dlg.scan_input.returnPressed.emit()
        detalle.assert_called_once()
        self.assertEqual(detalle.call_args.args[1:], ("VEND-2", date(2026, 9, 2), HOY))
        textos = "\n".join(w.text() for w in dlg.pago_box.findChildren(QLabel))
        self.assertIn("El miércoles 2 de septiembre", textos)
        self.assertIn("12 comisiones en 5 ventas", textos)
        self.assertIn("TOTAL HOY", textos)     # lo de hoy sigue saliendo
        dlg._timer_ocultar.stop()


class ReciboPagoTests(unittest.TestCase):
    """El pago como recibo (Daniel, 2026-11-12: «se corta el texto del pago
    y no dice si pidió préstamos»)."""

    def _pago(self, **kw):
        from dataclasses import replace

        d = replace(_detalle("VEND-2", com=45, por_dia=True), **kw)
        return svc.PagoVista("VEND-2", "Fanny López", d, date(2026, 9, 11), True)

    def test_conceptos_con_su_monto_y_el_total(self) -> None:
        r = svc.recibo_pago(self._pago(faltas=1), HOY)
        self.assertEqual(r.filas[0], ("2 días × $216.67", "$1,300.00"))
        self.assertEqual(r.filas[1], ("⭐ 45 comisiones × $2.00", "$90.00"))
        self.assertEqual(r.filas[2], ("❌ 1 falta", "−$216.67"))
        self.assertEqual(r.total, "$1,173.33")
        self.assertIn("📅 Te toca cobrar el viernes 11 de septiembre.", r.notas)

    def test_el_prestamo_se_ve(self) -> None:
        r = svc.recibo_pago(self._pago(prestamos=Decimal("500.00")), HOY)
        self.assertIn(("🏦 Préstamos y compras a cuenta", "−$500.00"), r.filas)
        self.assertEqual(r.total, "$890.00")

    def test_el_prestamo_que_no_alcanza(self) -> None:
        r = svc.recibo_pago(self._pago(prestamos=Decimal("2000.00")), HOY)
        self.assertIn(("🏦 Préstamos y compras a cuenta", "−$1,390.00"), r.filas)
        self.assertEqual(r.total, "$0.00")
        self.assertIn("🏦 No alcanzó: te siguen quedando $610.00 por descontar.", r.notas)


if __name__ == "__main__":
    unittest.main()
