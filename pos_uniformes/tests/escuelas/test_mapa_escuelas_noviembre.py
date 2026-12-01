"""El mapa de escuelas, al día (2026-11-07).

Daniel: «hagamos cambios en mapa» → «sí, hazlo completo». Los anillos se
quedaban con el día en que se generó el mapa (22/09): ahora el Panel escribe
`estados_pos.js` cada vez que se regenera y el mapa lo lee."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from pos_uniformes.services.escuelas import escuela_estado_service as svc

MAPAS = Path(__file__).resolve().parents[3] / "mapas_escuelas"


class _Ultimo:
    def texto(self):
        return "hace 3 días (Fanny)"


class _Est:
    nombre = "Benito Juárez"
    titular = "al día · 4 tallas agotadas"
    en_rojo, faltan_de_contar, tallas, pct_al_dia, agotadas = 0, 0, 40, 100, 4
    piezas_en_tienda, vendido_piezas, pedido, faltas_sentidas = 120, 9, [1, 2], []
    ultimo_conteo = _Ultimo()
    salud = "verde"


class EstadosParaElMapaTests(unittest.TestCase):
    def test_para_mapa_trae_lo_que_pinta_el_mapa(self) -> None:
        d = svc.para_mapa(_Est())
        self.assertEqual(d["salud"], "verde")
        self.assertEqual(d["pedido"], 2)
        self.assertEqual(d["ultimo"], "hace 3 días (Fanny)")
        self.assertEqual(set(d), {"titular", "en_rojo", "faltan", "tallas", "pct_al_dia", "agotadas",
                                  "piezas", "vendido", "pedido", "faltas", "ultimo", "salud"})

    def test_escribe_estados_pos_js_con_su_fecha(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "estados_pos.js"
            n = svc.escribir_estados_para_mapa({7: _Est()}, ruta, ahora=datetime(2026, 11, 7, 10, 0))
            self.assertEqual(n, 1)
            texto = ruta.read_text(encoding="utf-8")
            self.assertTrue(texto.rstrip().endswith(";"))
            datos = json.loads(texto.split("window.ESTADOS_POS = ", 1)[1].rstrip().rstrip(";"))
            self.assertTrue(datos["generado"].startswith("2026-11-07T10:00:00"))
            self.assertEqual(datos["escuelas"]["Benito Juárez"]["salud"], "verde")


class PlantillaDelMapaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plantilla = (MAPAS / "plantilla_mapa.html").read_text(encoding="utf-8")
        self.mapa = (MAPAS / "mapa_escuelas_san_felipe.html").read_text(encoding="utf-8")

    def test_lee_el_estado_fresco_y_dice_de_cuando_es(self) -> None:
        for html in (self.plantilla, self.mapa):
            self.assertIn('<script src="estados_pos.js"></script>', html)
            self.assertIn("window.ESTADOS_POS", html)
            self.assertIn("Conteos actualizados", html)
            self.assertIn("sin actualizar", html)

    def test_burbujas_con_el_color_de_la_peor(self) -> None:
        self.assertIn("getAllChildMarkers", self.plantilla)
        self.assertIn("salud: comparteEstado(e) ? \"\" : saludDe(e)", self.plantilla)

    def test_leyenda_filtro_y_paleta(self) -> None:
        self.assertIn("CÓMO SE LEE", self.plantilla)
        self.assertIn('id="semaforo"', self.plantilla)
        self.assertIn("F.salud && saludDe(e) !== F.salud", self.plantilla)
        self.assertNotIn("#6b543c", self.plantilla)
        self.assertIn('Pre: "#8a6bbf"', self.plantilla)

    def test_la_barra_ordenada(self) -> None:
        """La barra (2026-11-07): niveles en tarjetas que filtran, semáforo con su
        número (cada registro del POS cuenta una vez), filtros raros guardados."""
        self.assertIn('id="niveles"', self.plantilla)
        self.assertIn('"pos:" + e.pos', self.plantilla)
        self.assertIn('<details class="mas" id="masFiltros">', self.plantilla)
        self.assertNotIn('id="selSalud"', self.plantilla)
        self.assertNotIn('id="chipsNivel"', self.plantilla)
        # el estado en la lista: borde de su color y una línea, no un segundo punto
        self.assertIn("d.style.borderLeftColor = SALUD[salud]", self.plantilla)
        cuerpo = self.plantilla.split("<script>", 1)[0]
        self.assertLess(cuerpo.index('id="niveles"'), cuerpo.index('id="semaforo"'))
        self.assertLess(cuerpo.index('id="semaforo"'), cuerpo.index('id="masFiltros"'))

    def test_el_mapa_generado_es_la_plantilla_con_datos(self) -> None:
        self.assertIn("const ESCUELAS = [", self.mapa)
        self.assertNotIn("/*__DATOS__*/", self.mapa)
        # y está al día con la plantilla: lo de antes y después de los datos, igual
        antes, despues = self.plantilla.split("/*__DATOS__*/")
        self.assertTrue(self.mapa.startswith(antes))
        self.assertTrue(self.mapa.endswith(despues))

    def test_estados_pos_js_no_va_en_git(self) -> None:
        gitignore = (MAPAS.parent / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("mapas_escuelas/estados_pos.js", gitignore)


class MosaicosQueSiCarganTests(unittest.TestCase):
    """En el kiosko el mapa salía lleno de «403 Access blocked»: openstreetmap.org
    bloquea a quien pide sin Referer, y un archivo local no lo manda. CARTO
    contesta 200 con «API KEY REQUIRED» dibujado (2026-11-07)."""

    def test_esri_primero_y_sin_carto(self) -> None:
        for nombre in ("plantilla_mapa.html", "mapa_escuelas_san_felipe.html"):
            html = (MAPAS / nombre).read_text(encoding="utf-8")
            lista = html[html.index("const MOSAICOS = ["):]
            primero = lista[lista.index('"') + 1:]
            self.assertTrue(primero.startswith("https://server.arcgisonline.com/"), nombre)
            self.assertNotIn("cartocdn", html, nombre)
            self.assertIn('on("tileerror"', html, nombre)     # si uno falla, el siguiente


class ElPanelLoEscribeTests(unittest.TestCase):
    def test_el_generador_del_panel_escribe_el_estado_del_mapa(self) -> None:
        fuente = (Path(__file__).resolve().parents[2] / "scripts" / "generar_panel_uniformes.py").read_text(encoding="utf-8")
        self.assertIn("escribir_estados_para_mapa(estados, carpeta_mapa / \"estados_pos.js\")", fuente)


if __name__ == "__main__":
    unittest.main()
