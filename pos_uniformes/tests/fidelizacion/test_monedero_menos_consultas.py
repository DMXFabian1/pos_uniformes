"""Cobrar con saldo con menos idas a la caja (2026-12-06).

Daniel: «Consultas repetidas del Monedero […] hay que optimizar». Las reglas
y los montos NO cambian; solo se deja de leer lo mismo varias veces:

- `beneficios_de_cliente` lee el programa UNA vez y da lo mismo que
  `programa_en` + `tasa_para_cliente` + `descuento_disponible` por separado
  (antes: tres lecturas iguales del programa por cliente).
- `disponible_de_cliente` da el mismo saldo que `resumen_cliente(...).disponible`
  con 3 consultas en vez de 7 (el ticket solo usa el saldo).
"""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import Cliente, RolUsuario, Usuario
from pos_uniformes.services.fidelizacion import monedero_service as mon
from pos_uniformes.services.libreta import libreta_service as lib
from pos_uniformes.tests._programa_de_prueba import inscribir, programa_de_prueba

D = Decimal
UTC = timezone.utc


class _Db(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.admin = Usuario(username="admin", nombre_completo="Dueño", password_hash="x",
                             rol=RolUsuario.ADMIN, activo=True)
        self.s.add(self.admin)
        self.s.flush()
        cfg = mon.guardar_config(self.s, tasa="5", habilitado=True, usuario_id=self.admin.id)
        cfg.vigente_desde = datetime(2020, 1, 1, tzinfo=UTC)
        self.s.flush()
        self._consultas: list[str] = []
        event.listen(engine, "before_cursor_execute",
                     lambda _c, _cur, st, *_a: self._consultas.append(st))

    def _cliente(self, codigo: str, programa=None) -> Cliente:
        c = Cliente(codigo_cliente=codigo, nombre=codigo)
        self.s.add(c)
        self.s.flush()
        if programa is not None:
            inscribir(self.s, c.id, programa)
        return c

    def _lecturas_de_programa(self) -> int:
        return sum(1 for st in self._consultas if "FROM programa" in st)


class BeneficiosIgualesTests(_Db):
    def _comparar(self, cliente_id: int) -> mon.BeneficiosCliente:
        b = mon.beneficios_de_cliente(self.s, cliente_id)
        self.assertEqual(b.programa, mon.programa_en(self.s, cliente_id))
        self.assertEqual(b.tasa, mon.tasa_para_cliente(self.s, cliente_id))
        self.assertEqual(b.descuento, mon.descuento_disponible(self.s, cliente_id))
        return b

    def test_club_mayorista_sin_programa_y_cero(self):
        club = programa_de_prueba(self.s, "5", clave="CLUB")
        mayorista = programa_de_prueba(self.s, "15", clave="MAYORISTA")
        mayorista.permite_descuento = True
        cero = programa_de_prueba(self.s, "0", clave="CERO")
        casos = {
            "club": (self._cliente("C1", club), D("5.00"), None),
            "mayorista": (self._cliente("C2", mayorista), D("15.00"), D("15.00")),
            "sin programa": (self._cliente("C3"), None, None),
            "programa en 0 %": (self._cliente("C4", cero), None, None),
        }
        for nombre, (cliente, tasa, descuento) in casos.items():
            with self.subTest(nombre):
                b = self._comparar(cliente.id)
                self.assertEqual((b.tasa, b.descuento), (tasa, descuento))

    def test_monedero_apagado_no_da_tasa_pero_si_descuento(self):
        mayorista = programa_de_prueba(self.s, "15", clave="MAYORISTA")
        mayorista.permite_descuento = True
        cliente = self._cliente("C1", mayorista)
        cfg = mon.guardar_config(self.s, tasa="5", habilitado=False, usuario_id=self.admin.id)
        cfg.vigente_desde = datetime(2021, 1, 1, tzinfo=UTC)
        self.s.flush()
        b = self._comparar(cliente.id)
        self.assertIsNone(b.tasa)
        self.assertEqual(b.descuento, D("15.00"))

    def test_lee_el_programa_una_sola_vez(self):
        cliente = self._cliente("C1", programa_de_prueba(self.s, "5"))
        self._consultas.clear()
        mon.beneficios_de_cliente(self.s, cliente.id)
        self.assertEqual(self._lecturas_de_programa(), 1)


class ResumenYSaldoTests(_Db):
    def setUp(self) -> None:
        super().setUp()
        self.cliente = self._cliente("CLI-000027", programa_de_prueba(self.s, "5"))
        lib.registrar_operacion(self.s, employee_code="VEND-4", employee_name="Stayce", tipo="venta", items=[],
                                monto_total=D("856"), cliente_id=self.cliente.id, operacion_uuid=str(uuid.uuid4()))

    def test_resumen_lee_el_programa_una_vez_y_da_lo_mismo(self):
        self._consultas.clear()
        r = mon.resumen_cliente(self.s, self.cliente.id)
        self.assertEqual(self._lecturas_de_programa(), 1)
        self.assertEqual((r.disponible, r.tasa, r.descuento_disponible), (D("42.80"), D("5.00"), None))
        self.assertTrue(r.programa)

    def test_disponible_igual_que_el_resumen_con_menos_consultas(self):
        self._consultas.clear()
        resumen = mon.resumen_cliente(self.s, self.cliente.id).disponible
        con_resumen = len(self._consultas)
        self._consultas.clear()
        solo_saldo = mon.disponible_de_cliente(self.s, self.cliente.id)
        self.assertEqual(solo_saldo, resumen)
        self.assertEqual(solo_saldo, D("42.80"))
        self.assertLess(len(self._consultas), con_resumen)
        self.assertEqual(self._lecturas_de_programa(), 0)

    def test_sin_monedero_es_cero(self):
        otra = self._cliente("CLI-000099")
        self.assertEqual(mon.disponible_de_cliente(self.s, otra.id), D("0.00"))
        self.assertEqual(mon.resumen_cliente(self.s, otra.id).disponible, D("0"))


if __name__ == "__main__":
    unittest.main()
