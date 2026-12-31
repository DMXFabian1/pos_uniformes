"""El ticket del corte dibujado en su propio proceso, para la foto de Telegram."""

from __future__ import annotations

import unittest

from PyQt6.QtGui import QImage

from pos_uniformes.services.telegram import telegram_foto_corte_service as foto
from pos_uniformes.ui.helpers.ticket_imagen_helper import ANCHO_PAPEL


class TicketAPngTests(unittest.TestCase):
    def test_sale_un_png_del_ancho_del_papel(self) -> None:
        png = foto.dibujar("CORTE\n┌────────────┐\n│ Año: $7,480 │\n└────────────┘")
        imagen = QImage.fromData(png, "PNG")
        self.assertFalse(imagen.isNull())
        self.assertEqual(imagen.width(), ANCHO_PAPEL)


if __name__ == "__main__":
    unittest.main()
