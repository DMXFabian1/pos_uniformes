"""Plazo del apartado: 1 mes siempre; en junio y julio, 1, 2 o 3 (2026-12-01)."""

from __future__ import annotations

import unittest
from datetime import date

from pos_uniformes.services.apartados import apartado_plazo_service as p


class PlazoApartadoTests(unittest.TestCase):
    def test_junio_y_julio_dejan_elegir(self):
        self.assertEqual(p.meses_disponibles(date(2027, 6, 1)), (1, 2, 3))
        self.assertEqual(p.meses_disponibles(date(2027, 7, 31)), (1, 2, 3))

    def test_el_resto_del_anio_es_un_mes(self):
        for mes in (1, 5, 8, 12):
            self.assertEqual(p.meses_disponibles(date(2027, mes, 15)), (1,))

    def test_cada_mes_son_30_dias(self):
        self.assertEqual([p.dias_de(m) for m in (1, 2, 3)], [30, 60, 90])
        self.assertEqual(p.dias_de(None), 30)
        self.assertEqual(p.dias_de(9), 90)

    def test_un_plazo_raro_de_la_cola_vale_30(self):
        self.assertEqual(p.normalizar_dias("60"), 60)
        self.assertEqual(p.normalizar_dias(45), 30)
        self.assertEqual(p.normalizar_dias(None), 30)
        self.assertEqual(p.vencimiento(date(2027, 6, 10), 90), date(2027, 9, 8))

    def test_etiquetas_y_renglon_del_ticket(self):
        self.assertEqual([p.etiqueta(m) for m in (1, 2)], ["1 mes", "2 meses"])
        self.assertIn("60 dias naturales", p.termino_ticket(60))


if __name__ == "__main__":
    unittest.main()
