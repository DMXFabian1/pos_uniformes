"""El aviso del bot al poner el precio especial (Daniel, 2026-12-02).

«Para dar precio especial, quita mi código, solo manda una notificación con el
bot, no para dar permiso, solo que me avise.»
"""

from __future__ import annotations

import unittest
from datetime import datetime
from unittest.mock import patch

from pos_uniformes.services.telegram import telegram_formato as fmt
from pos_uniformes.services.telegram import telegram_precio_especial_service as svc

CUANDO = datetime(2026, 12, 2, 18, 10)


class AvisoTests(unittest.TestCase):
    def test_con_compradora(self) -> None:
        texto = svc.aviso_precio_especial(cobra="Fanny", compra="Cristal", con="20 %", cuando=CUANDO)
        primera = texto.splitlines()[0]
        self.assertTrue(fmt.es_encabezado(primera))
        self.assertIn("PRECIO ESPECIAL", primera)
        self.assertIn("18:10", primera)
        self.assertIn("Fanny lo puso en la venta rápida.", texto)
        self.assertIn("Compra: Cristal", texto)
        self.assertIn("Con: 20 %", texto)
        self.assertIn(svc.PIE, texto)

    def test_otra_persona_y_sin_sesion(self) -> None:
        texto = svc.aviso_precio_especial(cobra="", compra=None, con="10 %", cuando=CUANDO)
        self.assertIn("Alguien en el kiosko lo puso", texto)
        self.assertIn("Compra: otra persona (sin gafete)", texto)
        self.assertIn("Con: 10 %", texto)

    def test_es_informativo_sin_botones(self) -> None:
        with patch("pos_uniformes.services.telegram.telegram_service.enviar_mensaje") as enviar:
            svc._enviar("hola")
        enviar.assert_called_once_with("hola")

    def test_si_telegram_truena_no_truena(self) -> None:
        with patch("pos_uniformes.services.telegram.telegram_service.enviar_mensaje", side_effect=RuntimeError("sin red")):
            svc._enviar("hola")  # no lanza

    def test_en_segundo_plano_manda_en_otro_hilo(self) -> None:
        hilos = []
        with patch.object(svc.threading, "Thread") as hilo:
            hilo.return_value.start.side_effect = lambda: hilos.append(True)
            svc.avisar_en_segundo_plano("hola")
        self.assertEqual(hilo.call_args.kwargs["args"], ("hola",))
        self.assertTrue(hilo.call_args.kwargs["daemon"])
        self.assertEqual(hilos, [True])


if __name__ == "__main__":
    unittest.main()
