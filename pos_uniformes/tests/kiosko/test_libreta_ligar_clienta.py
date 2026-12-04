"""«⭐ Ligar clienta» en la Libreta del kiosko (2026-12-04): el botón solo
aparece al dueño en ventas sin clienta, el «¿Quién compra?» sin alta y la
confirmación. Las reglas están probadas en tests/fidelizacion/test_ligar_venta.py."""

from __future__ import annotations

import os
import unittest
from decimal import Decimal
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.clientes.identidad_service import ClienteEncontrado
from pos_uniformes.services.fidelizacion import ligar_venta_service as lig
from pos_uniformes.ui.dialogs.cliente_rapido_dialog import ClienteRapidoDialog
from pos_uniformes.ui.helpers import libreta_ligar_clienta_helper as h


def _row(**kw):
    base = {"id": 2056, "tipo": "venta", "cliente_id": None}
    base.update(kw)
    return SimpleNamespace(**base)


class BotonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_solo_dueno_y_venta_sin_clienta(self):
        self.assertTrue(h.se_ofrece(_row(), es_dueno=True))
        self.assertFalse(h.se_ofrece(_row(), es_dueno=False))
        self.assertFalse(h.se_ofrece(_row(cliente_id=26), es_dueno=True))
        self.assertFalse(h.se_ofrece(_row(tipo="abono"), es_dueno=True))
        self.assertFalse(h.se_ofrece(None, es_dueno=True))

    def test_sin_sincronizar_se_ve_apagado(self):
        boton = h.crear_boton(None)
        h.actualizar_boton(boton, _row(id=None), es_dueno=True)
        self.assertFalse(boton.isHidden())
        self.assertFalse(boton.isEnabled())
        h.actualizar_boton(boton, _row(), es_dueno=False)
        self.assertTrue(boton.isHidden())

    def test_confirmacion_dice_cuanto_gana(self):
        r = lig.Revision(2056, 26, "Gabriela", Decimal("656"), "Maximoda Club", Decimal("5"),
                         Decimal("656"), Decimal("32.80"), None)
        pregunta, detalle = h.texto_confirmacion(r)
        self.assertIn("#2056", pregunta)
        self.assertIn("$32.80", detalle)
        sin = lig.Revision(2056, 26, "Gabriela", Decimal("656"), None, None, Decimal("656"), Decimal("0"),
                           "es una compra con descuento de empleada")
        self.assertIn("no gana Monedero", h.texto_confirmacion(sin)[1])


class QuienCompraSinAltaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_sin_alta_y_con_las_mas_nuevas(self):
        gaby = ClienteEncontrado(26, "CLI-000026", "Gabriela", "•••• 7799")
        dlg = ClienteRapidoDialog(None, buscar=lambda t: [], registrar=lambda *a: None,
                                  permitir_alta=False, titulo="¿De quién es esta venta?", sugeridos=[gaby])
        self.addCleanup(dlg.deleteLater)
        self.assertTrue(dlg.alta_tarjeta.isHidden())
        self.assertEqual(dlg.resultados.count(), 1)
        dlg._on_elegir()
        self.assertEqual(dlg.elegido.id, 26)

    def test_por_omision_sigue_igual(self):
        dlg = ClienteRapidoDialog(None, buscar=lambda t: [], registrar=lambda *a: None)
        self.addCleanup(dlg.deleteLater)
        self.assertFalse(dlg.alta_tarjeta.isHidden())
        self.assertEqual(dlg.resultados.count(), 0)


if __name__ == "__main__":
    unittest.main()
