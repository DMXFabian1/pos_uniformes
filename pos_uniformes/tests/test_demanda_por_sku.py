"""Demanda no atendida por SKU para la ficha de Inventario (tanda 5)."""

from __future__ import annotations

import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

from sqlalchemy.exc import OperationalError, ProgrammingError

from pos_uniformes.services import demanda_service as dm


def _senal(tipo, sku=""):
    return SimpleNamespace(tipo=tipo, sku=sku, texto="", producto="", talla="", piezas=1, created_at=datetime(2026, 11, 1))


class PedidasPorSkuTests(unittest.TestCase):
    def test_solo_cuenta_tallas_agotadas_con_codigo(self) -> None:
        filas = [
            _senal(dm.TALLA_AGOTADA, "SKU1"),
            _senal(dm.TALLA_AGOTADA, "SKU1"),
            _senal(dm.TALLA_AGOTADA, "SKU2"),
            _senal(dm.TALLA_AGOTADA, ""),
            _senal(dm.BUSQUEDA_VACIA, "SKU1"),
            _senal(dm.CARRITO_VACIO, "SKU1"),
        ]
        self.assertEqual(dm.pedidas_por_sku(filas), {"SKU1": 2, "SKU2": 1})

    def test_texto(self) -> None:
        self.assertEqual(dm.texto_pedidas(0), "")
        self.assertEqual(dm.texto_pedidas(1), "La pidieron 1 vez en 30 días")
        self.assertEqual(dm.texto_pedidas(4), "La pidieron 4 veces en 30 días")


class CargarPedidasTests(unittest.TestCase):
    @staticmethod
    def _resultado(filas):
        r = Mock()
        r.all.return_value = filas
        return r

    def test_cuenta_por_sku_sin_las_que_se_vendieron_despues(self) -> None:
        toque = datetime(2026, 11, 12, 10, 0)
        tocadas = [
            SimpleNamespace(tipo=dm.TALLA_AGOTADA, sku="SKU1", created_at=toque),
            SimpleNamespace(tipo=dm.TALLA_AGOTADA, sku="SKU1", created_at=toque),
            SimpleNamespace(tipo=dm.TALLA_AGOTADA, sku="SKU9", created_at=toque),
        ]
        libreta = [SimpleNamespace(tipo="venta", created_at=datetime(2026, 11, 12, 10, 1),
                                   detalle=[{"sku": "SKU9", "cantidad": 1}])]
        session = Mock()
        session.execute.side_effect = [self._resultado(tocadas), self._resultado(libreta)]
        self.assertEqual(dm.cargar_pedidas_por_sku(session, ahora=datetime(2026, 11, 13)), {"SKU1": 2})
        sqls = [str(c[0][0]) for c in session.execute.call_args_list]
        self.assertIn("demanda_no_atendida", sqls[0])
        self.assertIn("libreta_venta", sqls[1])

    def test_sin_toques_no_lee_la_libreta(self) -> None:
        session = Mock()
        session.execute.return_value = self._resultado([])
        self.assertEqual(dm.cargar_pedidas_por_sku(session), {})
        self.assertEqual(session.execute.call_count, 1)

    def test_sin_la_tabla_no_truena(self) -> None:
        session = Mock()
        session.execute.side_effect = ProgrammingError("SELECT", {}, Exception('relation "demanda_no_atendida" does not exist'))
        self.assertEqual(dm.cargar_pedidas_por_sku(session), {})
        session.rollback.assert_called_once_with()

    def test_otro_error_sube_para_que_la_cache_lo_maneje(self) -> None:
        session = Mock()
        session.execute.side_effect = OperationalError("SELECT", {}, Exception("sin red"))
        with self.assertRaises(OperationalError):
            dm.cargar_pedidas_por_sku(session)


if __name__ == "__main__":
    unittest.main()
