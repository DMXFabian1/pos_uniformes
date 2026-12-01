"""El hueco del producto se adorna en temporada.

Daniel (2026-10-09): «mejoremos esta vista para que vaya adhoc con el tema de
halloween». Esa pantalla se usa todo el día, así que el adorno va donde NO
estorba: el hueco que enseña una «M» genérica mientras nadie escanea nada. Al
escanear vuelve el producto — el adorno se quita solo cuando hay trabajo.
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

from pos_uniformes.services.calendario import temporada_service as temp


class ElHuecoDelProductoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _icono(self, size=124):
        from pos_uniformes.ui.kiosko.quote_satellite_window import _icono_de_temporada

        return _icono_de_temporada(size)

    def _como_imagen(self, px):
        return px.toImage().convertToFormat(QImage.Format.Format_ARGB32)

    def test_fuera_de_temporada_no_hay_adorno(self) -> None:
        """Casi todo el año se queda la «M» de siempre."""
        temp.guardar_ajuste(temp.APAGADA)
        self.assertTrue(self._icono().isNull())

    def test_en_temporada_sale_el_dibujo(self) -> None:
        temp.guardar_ajuste(temp.FIJA, "halloween")
        px = self._icono()
        self.assertFalse(px.isNull())
        self.assertLessEqual(max(px.width(), px.height()), 124)

    def test_el_papel_queda_transparente(self) -> None:
        """El PNG es tinta negra sobre papel BLANCO, sin transparencia.

        Teñirlo tal cual daba un rectángulo de color macizo — pasó al
        escribir esto, y así se veía en la tarjeta.
        """
        temp.guardar_ajuste(temp.FIJA, "halloween")
        img = self._como_imagen(self._icono())
        for x, y in ((0, 0), (img.width() - 1, 0), (0, img.height() - 1)):
            with self.subTest(esquina=(x, y)):
                self.assertEqual(img.pixelColor(x, y).alpha(), 0)

    def test_la_tinta_toma_el_color_de_la_temporada(self) -> None:
        from PyQt6.QtGui import QColor

        for archivo in ("halloween", "navidad"):
            with self.subTest(temporada=archivo):
                temp.guardar_ajuste(temp.FIJA, archivo)
                esperado = QColor(temp.temporada_de_archivo(archivo).color)
                img = self._como_imagen(self._icono())
                opacos = [
                    img.pixelColor(x, y)
                    for y in range(0, img.height(), 3)
                    for x in range(0, img.width(), 3)
                    if img.pixelColor(x, y).alpha() > 200
                ]
                self.assertTrue(opacos, "no quedó nada de tinta")
                c = opacos[len(opacos) // 2]
                # Con margen: al escalar suavizado, el borde de un trazo se
                # mezcla con el fondo y un canal puede moverse un punto. Lo
                # que se prueba es que sea ESE color, no otro.
                for canal, (a, b) in enumerate(
                    zip((c.red(), c.green(), c.blue()),
                        (esperado.red(), esperado.green(), esperado.blue()))
                ):
                    self.assertLessEqual(abs(a - b), 4, f"canal {canal}: {a} vs {b}")

    def test_no_sale_un_rectangulo_macizo(self) -> None:
        """Lo que se vio en pantalla cuando el teñido estaba mal.

        El que de verdad caza el error es el de las esquinas transparentes;
        éste cuida el caso de un dibujo que llene las esquinas."""
        temp.guardar_ajuste(temp.FIJA, "halloween")
        img = self._como_imagen(self._icono())
        total = sum(1 for y in range(img.height()) for x in range(img.width()))
        pintados = sum(
            1 for y in range(img.height()) for x in range(img.width())
            if img.pixelColor(x, y).alpha() > 128
        )
        # Un rectángulo macizo es TODO opaco. El margen deja pasar una
        # silueta rellena —la calabaza de Daniel ocupa el 59% de su caja—
        # sin dejar pasar el error, que da 100%.
        self.assertLess(pintados / total, 0.9)

    def test_una_temporada_sin_dibujo_no_truena(self) -> None:
        from unittest.mock import patch

        temp.guardar_ajuste(temp.FIJA, "halloween")
        with patch.object(temp, "imagen_para_marcador", return_value=None):
            self.assertTrue(self._icono().isNull())


class LaPantallaLoUsaTests(unittest.TestCase):
    def test_el_hueco_prefiere_el_producto_sobre_el_adorno(self) -> None:
        """Con un producto escaneado manda el producto: el adorno es relleno."""
        from pathlib import Path

        ui = Path(__file__).resolve().parents[1] / "ui" / "kiosko"
        codigo = (ui / "quote_satellite_window.py").read_text(encoding="utf-8")
        # La consulta por SKU salió de la ventana a su archivo el 2026-11-30.
        consulta = (ui / "quote_satellite_consulta.py").read_text(encoding="utf-8")
        trozo = consulta[consulta.index("def _apply_lookup_view"):][:900]
        self.assertIn("_catalog_row_icon(lookup_row)", trozo)
        self.assertIn("_icono_del_hueco()", trozo)
        # El relleno vive en su propia función (desde el 10/10 también la
        # usa el repintado al cambiar de temporada): la temporada, y si no
        # hay, la «M» de siempre.
        hueco = codigo[codigo.index("def _icono_del_hueco"):][:500]
        self.assertIn("_icono_de_temporada", hueco)
        self.assertIn('_scaled_asset_pixmap("qr_icons/default.png"', hueco)


if __name__ == "__main__":
    unittest.main()


class ElDibujoVaCentradoEnSuCajaTests(unittest.TestCase):
    """«esa M se ve fuera de lugar, siento que no está centrada» (09/10).

    No era la «M»: dentro de su archivo está centrada (3 puntos de margen a
    cada lado). Era la etiqueta, que sin `setAlignment` pega el dibujo a la
    IZQUIERDA — 112 en una caja de 148 deja 36 puntos de aire a la derecha.
    """

    def test_la_etiqueta_centra_lo_que_le_pongan(self) -> None:
        from pathlib import Path

        codigo = Path(__file__).resolve().parents[1].joinpath(
            "ui/kiosko/quote_satellite_window.py"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "self.kiosk_visual_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)",
            codigo,
        )

    def test_el_adorno_y_la_M_miden_lo_mismo(self) -> None:
        """Con tamaños distintos, la tarjeta da un brinco al escanear."""
        from pos_uniformes.ui.kiosko import quote_satellite_window as q

        temp.guardar_ajuste(temp.APAGADA)
        m = q._scaled_asset_pixmap("qr_icons/default.png", q._DIBUJO_VISUAL)
        temp.guardar_ajuste(temp.FIJA, "halloween")
        adorno = q._icono_de_temporada(q._DIBUJO_VISUAL)
        self.assertEqual(max(m.width(), m.height()), q._DIBUJO_VISUAL)
        self.assertEqual(max(adorno.width(), adorno.height()), q._DIBUJO_VISUAL)

    def test_el_dibujo_cabe_en_su_caja(self) -> None:
        from pos_uniformes.ui.kiosko import quote_satellite_window as q

        self.assertLess(q._DIBUJO_VISUAL, q._HUECO_VISUAL)


class ElDibujoDeDanielListoParaElPapelTests(unittest.TestCase):
    """Daniel manda los dibujos grandes y con transparencia; la térmica quiere
    blanco y negro puro y del tamaño exacto con que va a imprimir.

    Se prepara UNA vez (`scripts/preparar_dibujo_temporada.py`) y no al
    imprimir: encoger un dibujo de un bit en el último momento es lo que
    apolilló el logo el 07/10.
    """

    def _carpeta(self):
        from pathlib import Path

        return Path(__file__).resolve().parents[1] / "assets" / "temporadas"

    def _originales(self):
        return sorted((self._carpeta() / "originales").glob("*.png"))

    def test_hay_originales_guardados(self) -> None:
        """Sin ellos no se puede volver a preparar si cambia el tamaño."""
        self.assertTrue(self._originales())

    def test_cada_uno_sale_de_su_original(self) -> None:
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import preparar

        for original in self._originales():
            with self.subTest(dibujo=original.name):
                esperado = preparar(original)
                actual = Image.open(self._carpeta() / original.name)
                self.assertEqual(actual.size, esperado.size)
                self.assertEqual(actual.convert("L").tobytes(),
                                 esperado.convert("L").tobytes())

    def test_todos_quedan_en_dos_tonos(self) -> None:
        """La térmica no tiene medios tonos: un gris sale como suciedad."""
        from PIL import Image

        for p in self._carpeta().glob("*.png"):
            with self.subTest(dibujo=p.name):
                self.assertEqual(Image.open(p).mode, "1")

    def test_cabe_en_el_papel_sin_que_nadie_lo_encoja(self) -> None:
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import ANCHO_MAXIMO

        for p in self._carpeta().glob("*.png"):
            with self.subTest(dibujo=p.name):
                self.assertLessEqual(Image.open(p).width, ANCHO_MAXIMO)

    def test_no_se_come_media_cuenta(self) -> None:
        """Un dibujo alto es papel que se paga en cada venta.

        El tope no es el de siempre (190): uno con mucho detalle fino puede
        crecer hasta `ALTO_MAXIMO` para que los trazos aguanten la térmica.
        Lo que no puede es crecer sin límite."""
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import ALTO_MAXIMO

        for p in self._carpeta().glob("*.png"):
            with self.subTest(dibujo=p.name):
                self.assertLessEqual(Image.open(p).height, ALTO_MAXIMO)

    def test_la_transparencia_se_aplana_sobre_blanco(self) -> None:
        """Los manda negros sobre transparente: sin aplanar, el papel sale
        todo negro (o todo blanco, según quién lo lea)."""
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import preparar

        for original in self._originales():
            with self.subTest(dibujo=original.name):
                datos = preparar(original).convert("L").tobytes()
                tinta = sum(1 for v in datos if v < 128)
                self.assertGreater(tinta, 0, "no quedó nada de dibujo")
                self.assertLess(tinta / len(datos), 0.9, "salió un bloque negro")

    def test_se_le_quita_el_aire_de_los_bordes(self) -> None:
        """Los márgenes del archivo son renglones en blanco que nadie pidió."""
        from PIL import Image

        for original in self._originales():
            with self.subTest(dibujo=original.name):
                im = Image.open(self._carpeta() / original.name).convert("L")
                caja = im.point(lambda v: 255 if v < 128 else 0).getbbox()
                self.assertEqual(caja, (0, 0, im.width, im.height))


class LosTrazosAguantanLaTermicaTests(unittest.TestCase):
    """Una línea de 1 punto a 203 dpi se la come la impresora.

    Le pasó a las serifas del logo el 07/10. Los dibujos de Daniel tienen
    trazo de 7 puntos; esto es para que no entre uno más fino sin que nadie
    lo note hasta ver el papel.
    """

    def test_ningun_dibujo_es_casi_todo_pelo(self) -> None:
        from collections import Counter
        from pathlib import Path

        from PIL import Image

        carpeta = Path(__file__).resolve().parents[1] / "assets" / "temporadas"
        for p in sorted(carpeta.glob("*.png")):
            with self.subTest(dibujo=p.name):
                im = Image.open(p).convert("L")
                px = im.load()
                rachas = Counter()
                for y in range(im.height):
                    largo = 0
                    for x in range(im.width):
                        if px[x, y] < 128:
                            largo += 1
                        elif largo:
                            rachas[largo] += 1
                            largo = 0
                    if largo:
                        rachas[largo] += 1
                total = sum(rachas.values())
                self.assertTrue(total, "el dibujo está vacío")
                finas = sum(c for largo, c in rachas.items() if largo <= 2)
                self.assertLess(finas / total, 0.25, "demasiada línea de 1-2 puntos")


class CrecerAntesQueEngordarTests(unittest.TestCase):
    """«Día de las Madres» quedó con trazo de 2 puntos al bajarlo a 190.

    Engordarlo lo arreglaba en el número y lo arruinaba en el papel: los
    brazos y las manos se cerraban en una mancha (se vio en pantalla el
    09/10). Un dibujo con detalle fino no necesita más tinta, necesita más
    espacio.
    """

    def _carpeta(self):
        from pathlib import Path

        return Path(__file__).resolve().parents[1] / "assets" / "temporadas"

    def test_el_que_tiene_detalle_fino_crece(self) -> None:
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import ALTO

        alto = Image.open(self._carpeta() / "dia_de_las_madres.png").height
        self.assertGreater(alto, ALTO)

    def test_los_demas_se_quedan_del_tamaño_de_siempre(self) -> None:
        """Crecer cuesta papel: solo el que lo necesita."""
        from PIL import Image

        from pos_uniformes.scripts.preparar_dibujo_temporada import ALTO

        for nombre in ("halloween", "navidad", "san_valentin", "anio_nuevo"):
            with self.subTest(dibujo=nombre):
                self.assertEqual(
                    Image.open(self._carpeta() / f"{nombre}.png").height, ALTO
                )

    def test_crecer_no_es_infinito(self) -> None:
        from pos_uniformes.scripts.preparar_dibujo_temporada import ALTO, ALTO_MAXIMO

        self.assertGreater(ALTO_MAXIMO, ALTO)
        self.assertLessEqual(ALTO_MAXIMO / 203 * 2.54, 4.5)   # cm de papel

    def test_engordar_queda_de_ultimo_recurso(self) -> None:
        """Si se engordara siempre, el de las Madres saldría como mancha."""
        from pathlib import Path

        codigo = Path(__file__).resolve().parents[1].joinpath(
            "scripts/preparar_dibujo_temporada.py"
        ).read_text(encoding="utf-8")
        trozo = codigo[codigo.index("def preparar("):codigo.index("def _a_dos_tonos")]
        self.assertIn("while _proporcion_de_pelo", trozo)
        self.assertLess(trozo.index("while _proporcion_de_pelo"),
                        trozo.index("_engordar_si_hace_falta"))
