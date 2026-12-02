"""Entrega 3b (2026-12-02): proponer qué abonos sueltos son de cada apartado
de antes, y ligar solo los aprobados."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Apartado,
    ApartadoAbono,
    Categoria,
    EstadoApartado,
    LibretaVenta,
    Marca,
    MovimientoInventario,
    Producto,
    Variante,
)
from pos_uniformes.services.apartados import apartado_viejos_service as v

T0 = datetime(2026, 10, 1, 17, 0, tzinfo=timezone.utc)


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.addCleanup(self.s.close)
        cat, marca = Categoria(nombre="Uniformes"), Marca(nombre="MAXIMODA")
        prod = Producto(nombre="Pants", nombre_base="Pants", categoria=cat, marca=marca)
        self.s.add_all([cat, marca, prod])
        self.s.flush()
        self.s.add(Variante(producto=prod, sku="PNT-10", talla="10", color="Azul", precio_venta=D("300"), stock_actual=5))
        self.s.flush()

    def _renglon(self, tipo, cliente, monto, dias, **extra) -> int:
        """Un renglón como los de antes: directo en la Libreta, sin ficha."""
        e = LibretaVenta(
            employee_code="VEND-3", employee_name="Cristal", tipo=tipo, cliente=cliente,
            monto_total=D(monto), monto_neto=D(monto), created_at=T0 + timedelta(days=dias),
            piezas=1 if tipo == "apartado" else 0,
            detalle=[{"sku": "PNT-10", "nombre": "Pants", "talla": "10", "precio": monto, "cantidad": 1}] if tipo == "apartado" else [],
            **extra,
        )
        self.s.add(e)
        self.s.flush()
        return e.id


class ApartadosViejosTests(_Base):
    def test_reparte_por_nombre_sin_acentos_y_marca_lo_pagado(self):
        a = self._renglon("apartado", "María López", "300", 0)
        b = self._renglon("apartado", "Beto Díaz", "400", 1)
        self._renglon("abono", "Maria Lopez · anticipo", "100", 0)
        self._renglon("abono", "MARIA  LÓPEZ", "200", 10)
        self._renglon("abono", "beto díaz", "100", 12)
        propuestas, sueltos = v.proponer(self.s)
        por_id = {p.libreta_id: p for p in propuestas}
        self.assertEqual(sueltos, [])
        self.assertEqual((por_id[a].abonado, por_id[a].estado_propuesto), (D("300.00"), "ENTREGADO"))
        self.assertEqual((por_id[b].saldo, por_id[b].estado_propuesto), (D("300.00"), "ACTIVO"))
        self.assertFalse(por_id[a].revisar)

    def test_un_abono_de_antes_del_apartado_no_es_suyo(self):
        self._renglon("abono", "Ana Ruiz", "100", 0)
        self._renglon("apartado", "Ana Ruiz", "300", 5)
        propuestas, sueltos = v.proponer(self.s)
        self.assertEqual(propuestas[0].abonos, [])
        self.assertEqual(len(sueltos), 1)

    def test_nombre_parecido_se_marca_para_revisar(self):
        a = self._renglon("apartado", "Lupita Hernández", "300", 0)
        self._renglon("abono", "Lupita", "100", 3)
        propuestas, _ = v.proponer(self.s)
        p = propuestas[0]
        self.assertEqual(p.libreta_id, a)
        self.assertEqual(p.abonos[0].coincidencia, v.PARECIDO)
        self.assertTrue(p.revisar)

    def test_parecido_a_dos_se_queda_suelto_con_sus_posibles(self):
        a = self._renglon("apartado", "Lupita Hernández", "300", 0)
        b = self._renglon("apartado", "Lupita Gómez", "300", 1)
        self._renglon("abono", "Lupita", "100", 3)
        _, sueltos = v.proponer(self.s)
        self.assertEqual(sueltos[0].posibles, [a, b])

    def test_mismo_nombre_dos_veces_va_al_mas_viejo_y_lo_anota(self):
        a = self._renglon("apartado", "Ana Ruiz", "300", 0)
        b = self._renglon("apartado", "Ana Ruiz", "200", 2)
        self._renglon("abono", "Ana Ruiz", "100", 5)
        propuestas, _ = v.proponer(self.s)
        por_id = {p.libreta_id: p for p in propuestas}
        self.assertEqual(por_id[a].abonado, D("100.00"))
        self.assertEqual(por_id[b].abonado, D("0.00"))
        self.assertTrue(por_id[a].dudas)

    def test_cuando_el_primero_se_liquida_el_siguiente_abono_va_al_otro(self):
        a = self._renglon("apartado", "Ana Ruiz", "100", 0)
        b = self._renglon("apartado", "Ana Ruiz", "200", 1)
        self._renglon("abono", "Ana Ruiz", "100", 3)
        self._renglon("abono", "Ana Ruiz", "50", 4)
        por_id = {p.libreta_id: p for p in v.proponer(self.s)[0]}
        self.assertEqual((por_id[a].abonado, por_id[b].abonado), (D("100.00"), D("50.00")))

    def test_proponer_no_escribe(self):
        self._renglon("apartado", "Ana Ruiz", "300", 0)
        self._renglon("abono", "Ana Ruiz", "300", 1)
        v.proponer(self.s)
        self.assertEqual(self.s.scalar(select(func.count(Apartado.id))), 0)
        self.assertEqual(self.s.scalar(select(func.count(ApartadoAbono.id))), 0)

    def test_aplicar_solo_lo_aprobado_y_sin_mover_piezas(self):
        a = self._renglon("apartado", "María López", "300", 0)
        b = self._renglon("apartado", "Beto Díaz", "400", 1)
        self._renglon("abono", "María López · anticipo", "100", 0)
        self._renglon("abono", "María López", "200", 10)
        self._renglon("abono", "Beto Díaz", "100", 12)
        propuestas, _ = v.proponer(self.s)
        self.assertEqual(v.aplicar(self.s, propuestas, aprobados={a}), 1)
        apartado = self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == a))
        self.assertEqual(apartado.estado, EstadoApartado.ENTREGADO)
        self.assertEqual(apartado.total_abonado, D("300.00"))
        self.assertEqual(len(apartado.abonos), 2)
        self.assertEqual(sorted(str(x.referencia) for x in apartado.abonos), ["ANTICIPO", "None"])
        self.assertIn("revisado por Daniel", apartado.observacion)
        self.assertIsNone(self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == b)))
        self.assertEqual(self.s.scalar(select(func.count(MovimientoInventario.id))), 0)
        # Ya ligado, no se vuelve a proponer.
        restantes = [p.libreta_id for p in v.proponer(self.s)[0]]
        self.assertEqual(restantes, [b])

    def test_aplicar_uno_que_debe_queda_activo(self):
        b = self._renglon("apartado", "Beto Díaz", "400", 1)
        self._renglon("abono", "Beto Díaz", "100", 12)
        propuestas, _ = v.proponer(self.s)
        v.aplicar(self.s, propuestas, aprobados={b})
        apartado = self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == b))
        self.assertEqual((apartado.estado, apartado.saldo_pendiente), (EstadoApartado.ACTIVO, D("300.00")))

    def test_clave_nombre(self):
        self.assertEqual(v.clave_nombre("  María  López · anticipo"), "maria lopez")
        self.assertEqual(v.clave_nombre("José-Luis."), "jose luis")


if __name__ == "__main__":
    unittest.main()


class ReporteTests(_Base):
    """El .md y el .csv que revisa Daniel (scripts/apartados_viejos.py)."""

    def test_reporte(self):
        import tempfile
        from pathlib import Path

        from pos_uniformes.scripts import apartados_viejos as script

        a = self._renglon("apartado", "María López", "300", 0)
        self._renglon("apartado", "Lupita Hernández", "300", 1)
        self._renglon("abono", "María López", "300", 2)
        self._renglon("abono", "Lupita", "50", 3)
        self._renglon("abono", "Nadie Conocido", "80", 4)
        propuestas, sueltos = v.proponer(self.s)
        md = script._md(propuestas, sueltos)
        self.assertIn(f"L{a} · María López", md)
        self.assertIn("ENTREGADO", md)
        self.assertIn("### ⚠ L", md)  # Lupita: nombre parecido
        self.assertIn("Nadie Conocido", md)
        self.assertIn("Nada de esto se ha escrito", md)
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "x.csv"
            script._csv(ruta, propuestas, sueltos)
            renglones = ruta.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(renglones), 1 + 2 + 1)
        self.assertIn("SIN DUEÑO", renglones[-1])

    def test_aprobados_acepta_L_y_numeros(self):
        import tempfile
        from pathlib import Path

        from pos_uniformes.scripts import apartados_viejos as script

        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "a.txt"
            ruta.write_text("L12\n15, L20\n", encoding="utf-8")
            self.assertEqual(script._aprobados(str(ruta)), {12, 15, 20})

    def test_aplicar_sin_confirmo_es_ensayo(self):
        from pos_uniformes.scripts import apartados_viejos as script

        from unittest.mock import patch

        class _Alto(Exception):
            pass

        for argv, solo_lectura in (
            ([], True),
            (["--aplicar", "/dev/null"], True),
            (["--aplicar", "/dev/null", "--confirmo"], False),
        ):
            with patch.object(script, "_motor", side_effect=_Alto) as motor, self.assertRaises(_Alto):
                script.main(argv)
            self.assertEqual(motor.call_args.kwargs, {"solo_lectura": solo_lectura}, argv)


class SinMigracionTests(_Base):
    def test_sin_ligas_no_consulta_las_columnas_nuevas(self):
        self._renglon("apartado", "Ana Ruiz", "300", 0)
        self._renglon("abono", "Ana Ruiz", "100", 1)
        propuestas, _ = v.proponer(self.s, con_ligas=False)
        self.assertEqual(propuestas[0].abonado, D("100.00"))


class AManoTests(_Base):
    """«L50 es de L40»: un abono suelto que Daniel asigna a mano."""

    def test_asignar_a_mano_y_aplicar(self):
        a = self._renglon("apartado", "Rosa Elena Pérez Gil", "355", 0)
        self._renglon("abono", "Rosa Elena Pérez Gil · anticipo", "100", 0)
        suelto = self._renglon("abono", "Rosy", "255", 8)
        propuestas, sueltos = v.proponer(self.s)
        self.assertEqual([x.libreta_id for x in sueltos], [suelto])
        self.assertEqual(v.asignar_a_mano(propuestas, sueltos, {suelto: a}), [])
        self.assertEqual(sueltos, [])
        self.assertTrue(propuestas[0].pagado)
        v.aplicar(self.s, propuestas, aprobados={a})
        apartado = self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == a))
        self.assertEqual((apartado.estado, apartado.total_abonado), (EstadoApartado.ENTREGADO, D("355.00")))

    def test_a_mano_con_problemas(self):
        a = self._renglon("apartado", "Ana", "300", 5)
        antes = self._renglon("abono", "Zzz", "100", 1)
        propuestas, sueltos = v.proponer(self.s)
        problemas = v.asignar_a_mano(propuestas, sueltos, {antes: a, 999: a, antes + 1000: 777})
        self.assertEqual(len(problemas), 3)

    def test_leer_aprobados(self):
        import tempfile
        from pathlib import Path

        from pos_uniformes.scripts import apartados_viejos as script

        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "a.txt"
            ruta.write_text("L12, L15\nL50 -> L40  # la de Rosy\n", encoding="utf-8")
            self.assertEqual(script._leer_aprobados(str(ruta)), ({12, 15, 40}, {50: 40}))


class EntregadosDichosTests(_Base):
    """«Ya se liquidaron todos menos uno» (Daniel, 2026-12-02): se dan por
    entregados sin inventar el abono que falta."""

    def test_entregado_por_dicho_no_inventa_abonos(self):
        a = self._renglon("apartado", "Ana Ruiz", "600", 0)
        b = self._renglon("apartado", "Beto Díaz", "300", 1)
        self._renglon("abono", "Ana Ruiz · anticipo", "200", 0)
        self._renglon("abono", "Beto Díaz · anticipo", "100", 1)
        propuestas, _ = v.proponer(self.s)
        v.aplicar(self.s, propuestas, aprobados={a, b}, entregados={a})
        ana = self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == a))
        beto = self.s.scalar(select(Apartado).where(Apartado.libreta_venta_id == b))
        self.assertEqual(ana.estado, EstadoApartado.ENTREGADO)
        self.assertEqual(ana.total_abonado, D("200.00"))
        self.assertEqual(len(ana.abonos), 1)
        self.assertIn("$400.00 de ese pago no quedaron en la Libreta", ana.observacion)
        self.assertEqual(beto.estado, EstadoApartado.ACTIVO)

    def test_leer_entregados(self):
        import tempfile
        from pathlib import Path

        from pos_uniformes.scripts import apartados_viejos as script

        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "a.txt"
            ruta.write_text("L12 entregado\nL15\nL50 -> L40\n", encoding="utf-8")
            self.assertEqual(script._leer_entregados(str(ruta)), {12})
            self.assertEqual(script._leer_aprobados(str(ruta)), ({15, 40}, {50: 40}))
            self.assertEqual(script._aprobados(str(ruta)), {12, 15, 40})
