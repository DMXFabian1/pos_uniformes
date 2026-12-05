"""La vitrina en el kiosko: imagen a pantalla completa y 10 min sin tocar.

Dany, 5 dic 2026: «podemos hacer que abarquen más espacio de la pantalla, y que
activen cada 10 minutos sin tocar el kiosko». Antes ya había pedido quitar la
franja «Toca la pantalla para empezar» porque tapaba su botón de la imagen.

Qt headless (offscreen).
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QWidget

from pos_uniformes.services.avisos import anuncio_local_cache_service as cache
from pos_uniformes.ui import anuncio_overlay as ov
from pos_uniformes.ui.helpers import anuncio_cartelera as cartelera

_app = QApplication.instance() or QApplication([])


class InactividadTests(unittest.TestCase):
    def test_entra_a_los_diez_minutos(self) -> None:
        self.assertEqual(cartelera._INACTIVIDAD_DEFAULT_SEG, 600)


class CacheGuardaElTipoTests(unittest.TestCase):
    def test_el_tipo_llega_al_kiosko(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            cache, "_dir", return_value=Path(tmp)
        ):
            cache.save_anuncios_cache(
                [
                    {"id": 1, "titulo": "Navidad", "tipo": "vitrina"},
                    {"id": 2, "titulo": "Recado"},
                ]
            )
            tipos = {a["id"]: a["tipo"] for a in cache.load_anuncios_cache()}
        self.assertEqual(tipos, {1: "vitrina", 2: "aviso"})


class ImagenDeVitrinaTests(unittest.TestCase):
    def test_solo_vitrina_con_imagen_y_sin_acuse(self) -> None:
        self.assertTrue(ov.es_imagen_de_vitrina({"tipo": "vitrina", "imagen_path": "x.png"}))
        self.assertFalse(ov.es_imagen_de_vitrina({"tipo": "vitrina", "imagen_path": None}))
        self.assertFalse(ov.es_imagen_de_vitrina({"tipo": "aviso", "imagen_path": "x.png"}))
        self.assertFalse(ov.es_imagen_de_vitrina({"imagen_path": "x.png"}))
        self.assertFalse(
            ov.es_imagen_de_vitrina({"tipo": "vitrina", "imagen_path": "x.png", "pide_acuse": True})
        )


class OverlayVitrinaTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # Como las de Maximoda Club: apaisada, 1671×941.
        self.foto = f"{self._tmp.name}/navidad.png"
        imagen = QImage(1671, 941, QImage.Format.Format_RGB32)
        imagen.fill(QColor("#b0122b"))
        imagen.save(self.foto)

        self.parent = QWidget()
        self.parent.resize(1920, 1080)
        self.overlay = ov.AnuncioOverlay(self.parent)
        self.overlay.setGeometry(self.parent.rect())

    def tearDown(self) -> None:
        self.parent.close()

    def _vitrina(self, **extra) -> dict:
        anuncio = {"id": 61, "titulo": None, "mensaje": None, "imagen_path": self.foto,
                   "duracion_seg": 8, "pide_acuse": False, "tipo": "vitrina"}
        anuncio.update(extra)
        return anuncio

    def test_la_imagen_llena_el_ancho(self) -> None:
        self.overlay.render_anuncio(self._vitrina())
        self.assertTrue(self.overlay.es_vitrina)
        pixmap = self.overlay._image_label.pixmap()
        # Antes: 92 % del ancho y menos del 86 % del alto. Ahora de orilla a
        # orilla: la de 1671×941 en 1920×1080 llena el alto y casi todo el ancho.
        self.assertEqual(pixmap.height(), 1080)
        self.assertGreaterEqual(pixmap.width(), 1910)

    def test_sin_margenes(self) -> None:
        self.overlay.render_anuncio(self._vitrina())
        m = self.overlay._layout.contentsMargins()
        self.assertEqual((m.left(), m.top(), m.right(), m.bottom()), (0, 0, 0, 0))

    def test_sin_renglon_de_abajo_ni_pie(self) -> None:
        self.overlay.render_anuncio(self._vitrina(titulo="Navidad"))
        self.assertFalse(self.overlay._hint_label.isVisibleTo(self.overlay))
        self.assertFalse(self.overlay._message_label.isVisibleTo(self.overlay))

    def test_un_aviso_despues_recupera_su_marco(self) -> None:
        self.overlay.render_anuncio(self._vitrina())
        self.overlay.render_anuncio(
            {"id": 3, "titulo": "Recado", "mensaje": "hola", "imagen_path": None}
        )
        self.assertFalse(self.overlay.es_vitrina)
        self.assertTrue(self.overlay._hint_label.isVisibleTo(self.overlay))
        self.assertEqual(self.overlay._layout.contentsMargins().left(), ov._MARGENES[0])

    def test_una_foto_de_aviso_sigue_igual(self) -> None:
        self.overlay.render_anuncio(self._vitrina(tipo="aviso", titulo="Así va el aparador"))
        self.assertFalse(self.overlay.es_vitrina)
        self.assertLess(self.overlay._image_label.pixmap().width(), 1920 * 0.93)
        self.assertTrue(self.overlay._message_label.isVisibleTo(self.overlay))


if __name__ == "__main__":
    unittest.main()
