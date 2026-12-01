"""Qué se borra al tocar cada paso del presupuesto guiado.

Hasta 2026-12-01 cada botón borraba a mano los pasos que dependían de él.
Ahora lo hace `GuidedFlowState.elegir` con una sola tabla. Estas pruebas
fijan, paso por paso, exactamente lo que hacía cada botón antes, para que
la tabla no cambie el comportamiento sin que se note.
"""

from __future__ import annotations

import unittest
from dataclasses import asdict

from pos_uniformes.ui.kiosko.quote_satellite_guiado import GuidedFlowState


def _lleno() -> GuidedFlowState:
    """Un estado con todos los pasos elegidos (valores distintos al vacío)."""
    return GuidedFlowState(
        mode="school", level="Primaria", school="Colegio", gender="OFICIAL",
        profile="DEPORTIVO", bucket="BASICO", piece="Camisa",
        product_key="P-1", sku="SKU-1",
    )


# Lo que hacía cada botón antes (copiado de los handlers viejos).
def _viejo(estado: GuidedFlowState, paso: str, valor: str) -> None:
    if paso == "level":
        estado.level = valor
        estado.school = ""
        estado.profile = "TODOS"
        estado.product_key = ""
        estado.sku = ""
    elif paso == "school":
        estado.school = valor
        estado.profile = "TODOS"
        estado.product_key = ""
        estado.sku = ""
    elif paso == "gender":
        estado.gender = valor
        estado.profile = "TODOS"
        estado.piece = ""
        estado.product_key = ""
        estado.sku = ""
    elif paso == "profile":
        estado.profile = valor
        estado.product_key = ""
        estado.sku = ""
    elif paso == "bucket":
        estado.bucket = valor
        estado.piece = ""
        estado.product_key = ""
        estado.sku = ""
    elif paso == "piece":
        estado.piece = valor
        estado.product_key = ""
        estado.sku = ""
    elif paso == "product_key":
        estado.product_key = valor
        estado.sku = ""
    else:  # pragma: no cover
        raise AssertionError(paso)


PASOS = ("level", "school", "gender", "profile", "bucket", "piece", "product_key")


class ElegirBorraLoMismoQueAntesTests(unittest.TestCase):
    def test_cada_paso_borra_exactamente_lo_mismo(self) -> None:
        for paso in PASOS:
            with self.subTest(paso=paso):
                antes, ahora = _lleno(), _lleno()
                _viejo(antes, paso, "NUEVO")
                ahora.elegir(paso, "NUEVO")
                self.assertEqual(asdict(ahora), asdict(antes))

    def test_el_nivel_no_borra_genero_seccion_ni_prenda(self) -> None:
        estado = _lleno()
        estado.elegir("level", "Secundaria")
        self.assertEqual((estado.gender, estado.bucket, estado.piece), ("OFICIAL", "BASICO", "Camisa"))

    def test_el_genero_no_borra_la_escuela(self) -> None:
        estado = _lleno()
        estado.elegir("gender", "NIÑA")
        self.assertEqual(estado.school, "Colegio")

    def test_un_paso_desconocido_truena(self) -> None:
        with self.assertRaises(KeyError):
            _lleno().elegir("color", "Rojo")


if __name__ == "__main__":
    unittest.main()
