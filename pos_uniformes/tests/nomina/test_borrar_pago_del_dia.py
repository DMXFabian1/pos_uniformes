"""Borrar un pago desde el calendario de la Libreta (Nayeli, 2026-12-09).

Nayeli descansó el fin de semana y el calendario la mostraba pagada; desde el
calendario no había forma de quitar ese pago."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import EmpleadaEvento, EmpleadaHorario, EmpleadaPago
from pos_uniformes.services.nomina import nomina_service as nom
from pos_uniformes.services.nomina.calendario_empleadas_service import DESCANSO, PAGO, cargar_horario

ANTERIOR, SABADO = date(2026, 11, 29), date(2026, 12, 6)
TZ = timezone(timedelta(hours=-6))


class BorrarPagoDelDiaTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.s.add(EmpleadaHorario(employee_code="VEND-5", descanso_weekday=6, fecha_ultimo_pago=SABADO))
        for fecha, desde in ((ANTERIOR, date(2026, 11, 22)), (SABADO, date(2026, 11, 30))):
            self.s.add(EmpleadaPago(
                employee_code="VEND-5", employee_name="Nayeli", fecha=fecha, desde=desde, hasta=fecha,
                total=Decimal("1300.00"), comisiones=0, creado_por="ENC-1",
                created_at=datetime(fecha.year, fecha.month, fecha.day, 20, 0, tzinfo=TZ),
            ))
            self.s.add(EmpleadaEvento(employee_code="VEND-5", fecha=fecha, tipo=PAGO))
        self.s.flush()

    def _pagos(self) -> list[date]:
        return sorted(p.fecha for p in self.s.query(EmpleadaPago).filter_by(employee_code="VEND-5"))

    def _marcas(self) -> list[date]:
        return sorted(e.fecha for e in self.s.query(EmpleadaEvento).filter_by(employee_code="VEND-5", tipo=PAGO))

    def test_borra_el_pago_la_marca_y_regresa_el_ciclo(self) -> None:
        r = nom.borrar_pago_del_dia(self.s, "vend-5", SABADO, creado_por="VEND-1")
        self.assertEqual((r["total"], r["solo_marca"]), (Decimal("1300.00"), False))
        self.assertEqual(self._pagos(), [ANTERIOR])
        self.assertEqual(self._marcas(), [ANTERIOR])
        # El ciclo vuelve al día antes del periodo que cubría el pago borrado.
        self.assertEqual(self.s.get(EmpleadaHorario, "VEND-5").fecha_ultimo_pago, date(2026, 11, 29))
        self.assertNotIn(SABADO, cargar_horario(self.s, "VEND-5").pagos)

    def test_tambien_si_encima_se_marco_descanso(self) -> None:
        self.s.add(EmpleadaEvento(employee_code="VEND-5", fecha=SABADO, tipo=DESCANSO))
        self.s.flush()
        nom.borrar_pago_del_dia(self.s, "VEND-5", SABADO, creado_por="VEND-1")
        self.assertEqual(self._pagos(), [ANTERIOR])
        horario = cargar_horario(self.s, "VEND-5")
        self.assertEqual(horario.eventos.get(SABADO), DESCANSO)   # el descanso se queda

    def test_solo_la_marca_sin_pago_guardado(self) -> None:
        self.s.query(EmpleadaPago).filter_by(fecha=SABADO).delete()
        self.s.flush()
        r = nom.borrar_pago_del_dia(self.s, "VEND-5", SABADO, creado_por="VEND-1")
        self.assertTrue(r["solo_marca"])
        self.assertEqual(self._marcas(), [ANTERIOR])
        self.assertEqual(self.s.get(EmpleadaHorario, "VEND-5").fecha_ultimo_pago, ANTERIOR)

    def test_solo_daniel(self) -> None:
        with self.assertRaises(PermissionError):
            nom.borrar_pago_del_dia(self.s, "VEND-5", SABADO, creado_por="ENC-1")
        self.assertEqual(self._pagos(), [ANTERIOR, SABADO])

    def test_dia_sin_pago(self) -> None:
        with self.assertRaises(ValueError):
            nom.borrar_pago_del_dia(self.s, "VEND-5", date(2026, 12, 3), creado_por="VEND-1")


if __name__ == "__main__":
    unittest.main()
