"""La Libreta de la empleada con menos consultas (16 dic 2026).

Revisión de optimización: al pintarse, la Libreta de una empleada hacía 29
consultas en el hilo de la pantalla del kiosko. Sus préstamos se leían tres
veces (pendientes, por cobrar y disponible) y los niveles de descuento dos.
Ahora una lectura sirve para las tres cosas y los niveles se leen una vez.
Lo que se ve es exactamente lo mismo: estas pruebas lo comparan con las
funciones de antes.
"""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import Empleada, PrestamoEmpleada
from pos_uniformes.services.nomina import incentivo_empleada_service as inc
from pos_uniformes.services.nomina import prestamos_service as pr


class _ConBase(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.s = Session(self.engine)
        self.s.add(Empleada(codigo="VEND-5", nombre_completo="Fanny Ortiz", activo=True))
        self.s.flush()
        self.consultas: list[str] = []
        event.listen(self.engine, "before_cursor_execute", self._anotar)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", self._anotar)

    def _anotar(self, _c, _cur, sql, *_a) -> None:
        self.consultas.append(sql)

    def _prestamo(self, monto: str, estado: str, code: str = "VEND-5") -> None:
        self.s.add(PrestamoEmpleada(
            employee_code=code, employee_name="Fanny Ortiz", monto=Decimal(monto),
            motivo=f"motivo {monto}", estado=estado,
        ))
        self.s.flush()


class EstadoParaLibretaTests(_ConBase):
    def _comparar(self, ganado: str) -> pr.EstadoParaLibreta:
        with patch.object(pr, "ganado_hasta_hoy", return_value=Decimal(ganado)):
            nuevo = pr.estado_para_libreta(self.s, "VEND-5")
            self.assertEqual(nuevo.pendientes, pr.pendientes_de(self.s, "VEND-5"))
            self.assertEqual(nuevo.por_cobrar, pr.total_por_cobrar(self.s, "VEND-5"))
            self.assertEqual(nuevo.disponible, pr.disponible_para(self.s, "VEND-5"))
        return nuevo

    def test_sin_prestamos(self) -> None:
        estado = self._comparar("1000")
        self.assertEqual(estado.pendientes, [])
        self.assertEqual(estado.por_cobrar, Decimal("0.00"))
        self.assertEqual(estado.disponible, Decimal("700.00"))

    def test_con_de_todo_da_lo_mismo_que_antes(self) -> None:
        self._prestamo("300", pr.PEDIDO)
        self._prestamo("150.50", pr.APROBADO)
        self._prestamo("100", pr.PEDIDO)
        self._prestamo("999", pr.RECHAZADO)     # no cuenta
        self._prestamo("888", pr.COBRADO)       # ya se descontó: no cuenta
        self._prestamo("777", pr.PEDIDO, code="VEND-9")   # de otra
        estado = self._comparar("1000")
        self.assertEqual([p.monto for p in estado.pendientes], [Decimal("300"), Decimal("100")])
        self.assertEqual(estado.por_cobrar, Decimal("150.50"))
        self.assertEqual(estado.disponible, Decimal("149.50"))   # 700 − 550.50

    def test_pasado_del_tope_queda_en_cero(self) -> None:
        self._prestamo("900", pr.APROBADO)
        self.assertEqual(self._comparar("1000").disponible, Decimal("0.00"))

    def test_lee_sus_prestamos_una_sola_vez(self) -> None:
        self._prestamo("300", pr.PEDIDO)
        with patch.object(pr, "ganado_hasta_hoy", return_value=Decimal("1000")):
            self.consultas.clear()
            pr.estado_para_libreta(self.s, "VEND-5")
        self.assertEqual(sum("prestamo_empleada" in c for c in self.consultas), 1)


class AvanceLeeLosNivelesUnaVezTests(_ConBase):
    def test_mismo_resultado_y_una_lectura_de_niveles(self) -> None:
        hoy = date(2026, 12, 16)
        self.consultas.clear()
        avance = inc.avance(self.s, "VEND-5", hoy=hoy)
        self.assertEqual(sum("nivel_descuento_empleada" in c for c in self.consultas), 1)
        este = inc.estado_compradora(self.s, "VEND-5", hoy=hoy)
        self.assertEqual(avance.pct_este_mes, este.porcentaje)
        self.assertEqual(avance.tope, este.tope)
        self.assertEqual(avance.usado, este.usado)

    def test_sin_lista_los_lee_como_siempre(self) -> None:
        hoy = date(2026, 12, 16)
        con = inc.estado_compradora(self.s, "VEND-5", hoy=hoy, lista=inc.niveles(self.s))
        sin = inc.estado_compradora(self.s, "VEND-5", hoy=hoy)
        self.assertEqual(con, sin)


if __name__ == "__main__":
    unittest.main()
