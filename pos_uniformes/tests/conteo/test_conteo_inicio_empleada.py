"""Paso 3 del rediseño de Conteos (2026-12-03): el inicio de la empleada.

- «Contar ›» pregunta **una vez** si va en papel o aquí en la pantalla
  (Daniel: «que elijan cada vez») y cada respuesta va a su camino de siempre.
- A la empleada le sale primero lo suyo a medias y luego lo que le toca; en
  la barra, un solo botón para «Contar otra cosa».
- El dueño sigue viendo su pantalla como hasta ahora.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from pos_uniformes.ui.dialogs.conteo_como_dialog import ALTO_BOTON, ConteoComoDialog
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

_APP = QApplication.instance() or QApplication([])


def _metodos(v, *nombres) -> None:
    for nombre in nombres:
        setattr(type(v), nombre, getattr(QuoteSatelliteWindow, nombre))


class PreguntaComoTests(unittest.TestCase):
    def test_cada_boton_deja_su_respuesta(self) -> None:
        for boton, esperado in (("papel_btn", "carta"), ("pantalla_btn", "pantalla"), ("tira_btn", "tira")):
            with self.subTest(boton=boton):
                dlg = ConteoComoDialog(None, titulo="Práxedis")
                getattr(dlg, boton).click()
                self.assertEqual(dlg.como, esperado)
                self.assertEqual(dlg.result(), int(ConteoComoDialog.DialogCode.Accepted))
                self.assertEqual(dlg.en_papel, esperado != "pantalla")
                dlg.deleteLater()

    def test_los_de_papel_son_los_mismos_que_la_impresora(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoDestinoDialog

        self.assertEqual(ConteoComoDialog.PAPEL, ConteoDestinoDialog.CARTA)
        self.assertEqual(ConteoComoDialog.TIRA, ConteoDestinoDialog.TIRA)

    def test_botones_grandes_para_el_dedo(self) -> None:
        dlg = ConteoComoDialog(None)
        self.assertGreaterEqual(ALTO_BOTON, 72)
        self.assertGreaterEqual(dlg.papel_btn.minimumHeight(), ALTO_BOTON)
        self.assertGreaterEqual(dlg.pantalla_btn.minimumHeight(), ALTO_BOTON)
        dlg.deleteLater()


class ContarTests(unittest.TestCase):
    def _ventana(self, code: str = "VEND-4"):
        v = type("V", (), {})()
        v._conteos_code = code
        v._conteos_nombre = "Stayce"
        v._set_status = lambda *_a: None
        v.llamadas = []
        v._conteos_contar_en_pantalla = lambda *a: v.llamadas.append(("pantalla", a))
        v._conteos_imprimir_hoja = lambda **k: v.llamadas.append(("papel", k))
        v._conteos_ofrecer_seguir = lambda foto: v.llamadas.append(("seguir", foto))
        v._conteos_capturar = lambda foto: v.llamadas.append(("capturar", foto))
        _metodos(v, "_conteos_contado_por", "_conteos_contar", "_conteos_contar_otra_cosa")
        return v

    def _contar(self, v, respuesta: str) -> None:
        with patch("pos_uniformes.ui.dialogs.conteo_como_dialog.preguntar_como", return_value=respuesta):
            v._conteos_contar(escuela_id=5, tipo_pieza="", titulo="Práxedis", solo_lo_que_falta=True)

    def test_en_la_pantalla_abre_y_captura(self) -> None:
        v = self._ventana()
        self._contar(v, "pantalla")
        self.assertEqual(v.llamadas, [("pantalla", (5, "", ""))])

    def test_en_papel_imprime_sin_volver_a_preguntar_la_impresora(self) -> None:
        for respuesta in ("carta", "tira"):
            with self.subTest(respuesta=respuesta):
                v = self._ventana()
                self._contar(v, respuesta)
                self.assertEqual(len(v.llamadas), 1)
                tipo, k = v.llamadas[0]
                self.assertEqual(tipo, "papel")
                self.assertEqual(k["destino"], respuesta)
                self.assertTrue(k["solo_lo_que_falta"])   # lo empezado: solo lo que falta
                self.assertEqual((k["escuela_id"], k["titulo"]), (5, "Práxedis"))

    def test_cancelar_o_sin_gafete_no_hace_nada(self) -> None:
        v = self._ventana()
        self._contar(v, "")
        self.assertEqual(v.llamadas, [])
        sin = self._ventana(code="")
        with patch("pos_uniformes.ui.dialogs.conteo_como_dialog.preguntar_como") as preguntar:
            sin._conteos_contar(escuela_id=5, titulo="Práxedis")
        preguntar.assert_not_called()
        self.assertEqual(sin.llamadas, [])

    def _otra_cosa(self, v, *, abierta, aceptar=True):
        class Selector:
            def __init__(self, *_a, **_k) -> None:
                self.escuela_id, self.tipo_pieza, self.prenda, self.titulo = None, "Pantalón", "", "Básicos · Pantalón"

            def exec(self) -> int:
                from PyQt6.QtWidgets import QDialog

                return int(QDialog.DialogCode.Accepted if aceptar else QDialog.DialogCode.Rejected)

            def abierta_elegida(self):
                return abierta

        with patch("pos_uniformes.ui.dialogs.conteo_jornada_dialogs.ConteoNuevaJornadaDialog", Selector), \
             patch("pos_uniformes.ui.dialogs.conteo_como_dialog.preguntar_como", return_value="pantalla"):
            v._conteos_contar_otra_cosa()

    def test_otra_cosa_elige_y_pregunta_lo_mismo(self) -> None:
        v = self._ventana()
        self._otra_cosa(v, abierta=None)
        self.assertEqual(v.llamadas, [("pantalla", (None, "Pantalón", ""))])

    def test_otra_cosa_que_ya_cuenta_alguien_ofrece_seguirla(self) -> None:
        v = self._ventana()
        foto = SimpleNamespace(titulo="Básicos · Pantalón")
        self._otra_cosa(v, abierta=foto)
        self.assertEqual(v.llamadas, [("seguir", foto)])
        v2 = self._ventana()
        self._otra_cosa(v2, abierta=None, aceptar=False)
        self.assertEqual(v2.llamadas, [])


class EnPantallaTests(unittest.TestCase):
    def _ventana(self):
        v = type("V", (), {})()
        v._conteos_code = "VEND-4"
        v._conteos_nombre = "Stayce"
        v._set_status = lambda *_a: None
        v.llamadas = []
        v._conteos_ofrecer_seguir = lambda foto: v.llamadas.append(("seguir", foto))
        v._conteos_capturar = lambda foto: v.llamadas.append(("capturar", foto))
        _metodos(v, "_conteos_contado_por", "_conteos_contar_en_pantalla")
        return v

    def test_abre_la_jornada_a_su_nombre_y_captura(self) -> None:
        from contextlib import nullcontext

        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        v = self._ventana()
        sesion = SimpleNamespace(commit=lambda: None, refresh=lambda _j: None)
        with patch("pos_uniformes.ui.kiosko.quote_satellite_conteos.get_session", lambda: nullcontext(sesion)), \
             patch.object(jn, "abrir_jornada", return_value="jornada") as abrir, \
             patch.object(jn, "ref", return_value=SimpleNamespace(id=7, titulo="Práxedis")):
            v._conteos_contar_en_pantalla(5, "", "")
        self.assertEqual(abrir.call_args.kwargs["empleada_code"], "VEND-4")
        self.assertEqual(abrir.call_args.kwargs["escuela_id"], 5)
        self.assertEqual(v.llamadas[0][0], "capturar")

    def test_si_ya_la_cuenta_alguien_ofrece_seguirla(self) -> None:
        from contextlib import nullcontext

        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        v = self._ventana()
        otra = SimpleNamespace(titulo="Práxedis", empleada_nombre="Fanny", empleada_code="VEND-5")
        with patch("pos_uniformes.ui.kiosko.quote_satellite_conteos.get_session", lambda: nullcontext(object())), \
             patch.object(jn, "abrir_jornada", side_effect=jn.JornadaEnProceso(otra)), \
             patch.object(jn, "ref", return_value="foto-de-fanny"):
            v._conteos_contar_en_pantalla(5)
        self.assertEqual(v.llamadas, [("seguir", "foto-de-fanny")])


class ImprimirConDestinoTests(unittest.TestCase):
    def test_con_destino_no_abre_el_selector_de_impresora(self) -> None:
        v = type("V", (), {})()
        v._conteos_code = "VEND-4"
        v._conteos_nombre = "Stayce"
        v.offline_mode = False
        v._set_status = lambda *_a: None
        v.llamadas = []
        v._conteos_imprimir_tira = lambda *a: v.llamadas.append(("tira", a))
        v._conteos_anotar_impresion = lambda *a: v.llamadas.append(("anotar", a))
        _metodos(v, "_conteos_contado_por", "_conteos_imprimir_hoja")

        class SinPreguntar:
            CARTA, TIRA = "carta", "tira"

            def __init__(self, *_a, **_k) -> None:
                raise AssertionError("no debía preguntar la impresora")

        with patch("pos_uniformes.ui.dialogs.conteo_jornada_dialogs.ConteoDestinoDialog", SinPreguntar), \
             patch("pos_uniformes.services.kiosko.satellite_startup_service.probe_database_host", return_value=True):
            v._conteos_imprimir_hoja(escuela_id=5, titulo="Práxedis", destino="tira")
        self.assertEqual([t for t, _a in v.llamadas], ["tira", "anotar"])


class FilaTocaTests(unittest.TestCase):
    def test_el_renglon_trae_contar(self) -> None:
        v = type("V", (), {})()
        v.llamadas = []
        v._conteos_contar = lambda **k: v.llamadas.append(k)
        _metodos(v, "_conteos_fila_toca")
        fila = SimpleNamespace(
            titulo="Práxedis", salud="ambar", motivo="faltan 12 tallas", empezado=True,
            ultimo=SimpleNamespace(fecha=None, texto=lambda: ""), escuela_id=5, tipo_pieza="",
        )
        card = v._conteos_fila_toca(fila)
        botones = card.findChildren(QPushButton)
        self.assertEqual([b.text() for b in botones], ["Contar ›"])
        self.assertGreaterEqual(botones[0].minimumHeight(), 44)
        botones[0].click()
        self.assertEqual(v.llamadas, [dict(escuela_id=5, tipo_pieza="", titulo="Práxedis", solo_lo_que_falta=True)])
        card.deleteLater()


class PantallaSegunQuienEntraTests(unittest.TestCase):
    def _ventana(self, code: str):
        raiz_w = QWidget()
        raiz = QVBoxLayout(raiz_w)
        v = type("V", (), {})()
        v._raiz = raiz_w
        v._conteos_code = code
        v.conteos_layout = raiz
        for nombre in ("conteos_toca_titulo", "conteos_toca_panel", "conteos_jornadas_titulo",
                       "conteos_jornadas_panel", "conteos_revisar_titulo", "conteos_revisar_panel"):
            w = QLabel(nombre) if nombre.endswith("titulo") else QFrame()
            raiz.addWidget(w)
            setattr(v, nombre, w)
        for nombre in ("conteos_acciones_bar", "conteos_otra_fila"):
            setattr(v, nombre, QPushButton(nombre, raiz_w))
        _metodos(v, "_conteos_es_dueno", "_conteos_aplicar_rol", "_conteos_destacar_card", "_conteos_ordenar_secciones")
        return v

    def _orden(self, v, *nombres) -> list[int]:
        return [v.conteos_layout.indexOf(getattr(v, n)) for n in nombres]

    def test_la_empleada_ve_primero_lo_suyo_a_medias_y_un_solo_boton(self) -> None:
        v = self._ventana("VEND-4")
        v._raiz.show()
        v._conteos_aplicar_rol()
        medias, toca, revisar = self._orden(v, "conteos_jornadas_titulo", "conteos_toca_titulo", "conteos_revisar_titulo")
        self.assertLess(medias, toca)
        self.assertLess(toca, revisar)
        self.assertTrue(v.conteos_otra_fila.isVisible())        # un solo botón, bajo su lista
        self.assertFalse(v.conteos_acciones_bar.isVisible())    # sin la barra de dos botones
        self.assertIn("LO QUE VA A MEDIAS", v.conteos_jornadas_titulo.text())
        v._raiz.deleteLater()

    def test_el_dueno_queda_como_estaba(self) -> None:
        from pos_uniformes.services.inventario.conteo_reglas import DUENO_CODE

        v = self._ventana(DUENO_CODE)
        v._raiz.show()
        v._conteos_aplicar_rol()
        revisar, toca, medias = self._orden(v, "conteos_revisar_titulo", "conteos_toca_titulo", "conteos_jornadas_titulo")
        self.assertLess(revisar, toca)
        self.assertLess(toca, medias)
        self.assertFalse(v.conteos_otra_fila.isVisible())
        self.assertTrue(v.conteos_acciones_bar.isVisible())     # sus dos botones de siempre
        self.assertIn("JORNADAS SIN TERMINAR", v.conteos_jornadas_titulo.text())
        v._raiz.deleteLater()

    def test_cambiar_de_persona_reacomoda(self) -> None:
        from pos_uniformes.services.inventario.conteo_reglas import DUENO_CODE

        v = self._ventana(DUENO_CODE)
        v._conteos_aplicar_rol()
        v._conteos_code = "VEND-4"
        v._conteos_aplicar_rol()
        medias, toca = self._orden(v, "conteos_jornadas_titulo", "conteos_toca_titulo")
        self.assertLess(medias, toca)
        v._raiz.deleteLater()


class LoSuyoPrimeroTests(unittest.TestCase):
    def test_la_empleada_ve_su_jornada_antes_que_las_ajenas(self) -> None:
        from datetime import datetime

        from pos_uniformes.services.inventario import conteo_jornada_service as jn
        from pos_uniformes.ui.helpers import conteos_jornadas_helper as tarjetas

        def foto(i, code, nombre):
            return jn.JornadaRef(id=i, titulo=f"Escuela {i}", escuela_id=i, tipo_pieza="", empleada_code=code,
                                 empleada_nombre=nombre, total_tallas=10, iniciada_at=datetime.now(), terminada_at=None)

        avance = jn.Avance(tallas_hechas=1, tallas_total=10, prendas_hechas=1, prendas_total=3)
        padre = QWidget()
        w = SimpleNamespace(
            conteos_jornadas_box=QVBoxLayout(), conteos_revisar_box=QVBoxLayout(),
            conteos_revisar_titulo=QLabel(padre), conteos_quien_label=QLabel(padre),
            conteos_jornadas_titulo=QLabel(padre), conteos_jornadas_panel=QLabel(padre),
            _conteos_capturar=lambda f: None, _conteos_revisar=lambda f: None,
        )
        abiertas = [(foto(1, "VEND-5", "Fanny"), avance, False), (foto(2, "VEND-4", "Stayce"), avance, True)]
        titulos = lambda: [  # noqa: E731
            w.conteos_jornadas_box.itemAt(i).widget().findChildren(QLabel)[0].text()
            for i in range(w.conteos_jornadas_box.count())
        ]
        tarjetas.pintar_jornadas(w, abiertas=abiertas, por_revisar=[], code="VEND-4")
        self.assertEqual(titulos(), ["Escuela 2", "Escuela 1"])
        tarjetas.pintar_jornadas(w, abiertas=abiertas, por_revisar=[], code="VEND-1")
        _APP.processEvents()
        self.assertEqual(titulos()[-2:], ["Escuela 1", "Escuela 2"])   # el dueño, en el orden de siempre
        padre.deleteLater()


if __name__ == "__main__":
    unittest.main()
