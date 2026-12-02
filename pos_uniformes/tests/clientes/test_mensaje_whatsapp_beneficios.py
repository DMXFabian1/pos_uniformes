"""El mensaje de WhatsApp explica beneficios y reglas del Monedero (2026-12-02).

Daniel: «mejorar el mensaje … explicándole los términos y los beneficios, y
usando emojis para que no se sienta plano, quiero que el cliente se sienta
respetado». Los % salen de la configuración, nunca escritos a mano.
"""

from __future__ import annotations

import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import patch

from pos_uniformes.services.clientes import credencial_whatsapp_service as cws

CLUB = cws.Beneficios(D("5.00"), D("2.50"), False, "Maximoda Leal", D("10.00"), D("3000.00"))
MAYORISTA = cws.Beneficios(D("15.00"), D("7.50"), True)


class BienvenidaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.texto = cws.mensaje_bienvenida("Ana López", "CLI-000123", "Maximoda", "Maximoda Club", CLUB)

    def test_saluda_con_respeto_y_la_marca(self) -> None:
        self.assertTrue(self.texto.startswith("¡Hola, Ana! 👋"))
        self.assertIn("*MAXIMODA*", self.texto)
        self.assertIn("*CLI-000123*", self.texto)
        self.assertIn("Gracias por elegirnos, Ana", self.texto)

    def test_explica_los_beneficios_con_los_porcentajes_del_programa(self) -> None:
        self.assertIn("el *5%* a tu Monedero", self.texto)
        self.assertIn("se abona la mitad (2.5%)", self.texto)

    def test_invita_a_subir_a_leal(self) -> None:
        self.assertIn("*¡Sube de nivel!* Junta $3,000 en compras a precio normal en un año", self.texto)
        self.assertIn("*Maximoda Leal*: ¡tu Monedero se duplica al *10%*!", self.texto)

    def test_si_no_es_el_doble_no_dice_que_se_duplica(self) -> None:
        b = cws.Beneficios(D("5"), D("2.5"), False, "Maximoda Leal", D("8"), D("3000"))
        texto = cws.mensaje_bienvenida("Ana", "CLI-1", "Maximoda", "Maximoda Club", b)
        self.assertIn("tu Monedero sube al *8%*", texto)
        self.assertNotIn("duplica", texto)

    def test_reglas_claras(self) -> None:
        for regla in ("Oferta o Liquidación no suman", "dura 12 meses", "últimos 4 dígitos de tu teléfono"):
            self.assertIn(regla, self.texto)

    def test_descuento_solo_en_programas_que_lo_permiten(self) -> None:
        self.assertNotIn("descuento", self.texto)
        texto = cws.mensaje_bienvenida("Ana", "CLI-1", "Maximoda", "Maximoda Mayorista", MAYORISTA)
        self.assertIn("cambiar tu % por descuento directo", texto)
        self.assertNotIn("Sube de nivel", texto)

    def test_la_vigencia_es_la_del_monedero(self) -> None:
        from pos_uniformes.services.fidelizacion import monedero_service

        self.assertEqual(cws.MESES_VIGENCIA, monedero_service.MESES_VIGENCIA)


class ReenvioTests(unittest.TestCase):
    def test_dice_su_programa_de_hoy(self) -> None:
        texto = cws.mensaje_reenvio("Ana López", "CLI-000123", "Maximoda", "Maximoda Mayorista", MAYORISTA)
        self.assertIn("Te reenviamos tu credencial", texto)
        self.assertIn("*Maximoda Mayorista*: ganas el *15%*", texto)
        self.assertIn("(7.5% si pagas con tarjeta)", texto)
        self.assertIn("descuento directo", texto)


class PorcentajesTests(unittest.TestCase):
    def test_formato(self) -> None:
        self.assertEqual(cws._pct(D("5.00")), "5")
        self.assertEqual(cws._pct(D("2.50")), "2.5")
        self.assertEqual(cws._pct(D("6.50")), "6.5")
        self.assertEqual(cws._pct(D("13")), "13")
        self.assertEqual(cws._pesos(D("3000.00")), "$3,000")


class BeneficiosDeLaBaseTests(unittest.TestCase):
    def test_monedero_apagado_va_sin_beneficios(self) -> None:
        from pos_uniformes.services.fidelizacion import monedero_service

        with patch.object(monedero_service, "tasa_para_cliente", return_value=None):
            self.assertIsNone(cws._beneficios(SimpleNamespace(), 7))

    def test_si_algo_falla_el_mensaje_sale_sin_beneficios(self) -> None:
        from pos_uniformes.services.fidelizacion import monedero_service

        with patch.object(monedero_service, "tasa_para_cliente", side_effect=RuntimeError("sin base")):
            self.assertIsNone(cws._beneficios(SimpleNamespace(), 7))

    def test_mayorista_sin_subir(self) -> None:
        from pos_uniformes.services.fidelizacion import monedero_service

        programa = SimpleNamespace(clave="MAYORISTA", permite_descuento=True)
        with patch.object(monedero_service, "tasa_para_cliente", return_value=D("15")), \
                patch.object(monedero_service, "programa_en", return_value=programa), \
                patch.object(monedero_service, "tasa_segun_pago", return_value=D("7.5")):
            b = cws._beneficios(SimpleNamespace(), 7)
        self.assertEqual((b.tasa, b.tasa_tarjeta, b.permite_descuento, b.sube_a), (D("15"), D("7.5"), True, None))


if __name__ == "__main__":
    unittest.main()
