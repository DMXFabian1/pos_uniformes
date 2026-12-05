"""Tests de la vitrina del kiosko desde Telegram (Dany, 5 dic 2026).

Sin Qt ni Postgres: SQLite en memoria. Lo que se cuida es lo que hace a la
vitrina distinta de un aviso: no vence a las 12 h, puede empezar otro día,
nunca pide «Enterada», tiene su propia lista y su limpieza no toca los avisos.
"""

from __future__ import annotations

import io
import json
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from pos_uniformes.database.connection import Base
from pos_uniformes.services.avisos import anuncio_service as asvc
from pos_uniformes.services.telegram import telegram_avisos_service as av
from pos_uniformes.services.telegram import telegram_vitrina_service as vi

#: Sábado 5 dic 2026, 13:30 en la tienda (19:30 UTC).
AHORA = datetime(2026, 12, 5, 19, 30, tzinfo=timezone.utc)
HOY = date(2026, 12, 5)


def _png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (80, 60), (20, 120, 60)).save(buf, format="PNG")
    return buf.getvalue()


class LeerFechaTests(unittest.TestCase):
    def test_formatos_que_se_escriben_en_el_celular(self) -> None:
        for texto in ("24dic", "24 dic", "24-dic", "24 de diciembre", "24/12", "24/12/2026"):
            with self.subTest(texto=texto):
                self.assertEqual(vi.leer_fecha(texto, HOY), date(2026, 12, 24))

    def test_enero_dicho_en_diciembre_es_del_anio_que_entra(self) -> None:
        self.assertEqual(vi.leer_fecha("2ene", HOY), date(2027, 1, 2))

    def test_una_fecha_de_hace_poco_es_de_este_anio(self) -> None:
        # «hasta 1dic» el 5 de dic es un error de dedo, no el año que entra.
        self.assertEqual(vi.leer_fecha("1dic", HOY), date(2026, 12, 1))

    def test_hoy_y_manana(self) -> None:
        self.assertEqual(vi.leer_fecha("hoy", HOY), HOY)
        self.assertEqual(vi.leer_fecha("mañana", HOY), date(2026, 12, 6))

    def test_lo_que_no_es_fecha(self) -> None:
        for texto in ("agotar", "31feb", "24dicho", "5", "playeras"):
            with self.subTest(texto=texto):
                self.assertIsNone(vi.leer_fecha(texto, HOY))


class _BaseDB(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine)
        self.factory = sessionmaker(self.engine)

    def tearDown(self) -> None:
        self.session.close()

    def _uno(self):
        return self.session.query(asvc.Anuncio).one()


class MandarTests(_BaseDB):
    def test_sin_fecha_se_queda_hasta_que_se_quite(self) -> None:
        texto = vi.mandar(self.session, "Suéteres Navidad", ahora=AHORA)
        a = self._uno()
        self.assertEqual(a.tipo, asvc.TIPO_VITRINA)
        self.assertIsNone(a.expira_en)  # no las 12 h de un aviso
        self.assertIsNone(a.visible_desde)
        self.assertFalse(a.pide_acuse)
        self.assertEqual(a.prioridad, 0)
        self.assertEqual(a.titulo, "Suéteres Navidad")
        self.assertIn("Hasta que la quites", texto)

    def test_hasta_una_fecha_termina_al_acabar_ese_dia_en_la_tienda(self) -> None:
        vi.mandar(self.session, "hasta 24dic Suéteres", ahora=AHORA)
        a = self._uno()
        fin = asvc._aware(a.expira_en).astimezone(vi._zona())
        self.assertEqual((fin.date(), fin.hour, fin.minute), (date(2026, 12, 24), 23, 59))
        self.assertEqual(a.titulo, "Suéteres")

    def test_desde_otro_dia_queda_programada(self) -> None:
        texto = vi.mandar(self.session, "desde 2ene hasta 20ene Regreso a clases", ahora=AHORA)
        a = self._uno()
        inicio = asvc._aware(a.visible_desde).astimezone(vi._zona())
        self.assertEqual((inicio.date(), inicio.hour), (date(2027, 1, 2), 0))
        self.assertIn("PROGRAMADA", texto)
        # Hoy no sale en el kiosko; el 2 de enero sí.
        self.assertFalse(asvc.vigente(a, AHORA))
        self.assertTrue(asvc.vigente(a, datetime(2027, 1, 2, 12, tzinfo=timezone.utc)))
        self.assertFalse(asvc.vigente(a, datetime(2027, 1, 22, 12, tzinfo=timezone.utc)))

    def test_desde_hoy_sale_ya(self) -> None:
        vi.mandar(self.session, "desde hoy Mochilas", ahora=AHORA)
        self.assertIsNone(self._uno().visible_desde)

    def test_plazo_en_dias(self) -> None:
        vi.mandar(self.session, "7d Mochilas", ahora=AHORA)
        falta = asvc._aware(self._uno().expira_en) - AHORA
        self.assertAlmostEqual(falta.total_seconds(), 7 * 86400, delta=60)

    def test_segundos_en_pantalla_con_tope(self) -> None:
        vi.mandar(self.session, "10s Mochilas", ahora=AHORA)
        self.assertEqual(self._uno().duracion_seg, 10)
        texto = vi.mandar(self.session, "500s Otra", ahora=AHORA)
        self.assertIn("60 s", texto)

    def test_una_fecha_que_ya_paso_no_pone_nada(self) -> None:
        texto = vi.mandar(self.session, "hasta 1dic Suéteres", ahora=AHORA)
        self.assertIn("ya pasó", texto)
        self.assertEqual(self.session.query(asvc.Anuncio).count(), 0)

    def test_termina_antes_de_empezar_no_pone_nada(self) -> None:
        texto = vi.mandar(self.session, "desde 20ene hasta 2ene Al revés", ahora=AHORA)
        self.assertIn("antes de empezar", texto)
        self.assertEqual(self.session.query(asvc.Anuncio).count(), 0)

    def test_hasta_en_el_nombre_no_es_fecha(self) -> None:
        vi.mandar(self.session, "Hasta agotar existencias", ahora=AHORA)
        a = self._uno()
        self.assertIsNone(a.expira_en)
        self.assertEqual(a.titulo, "Hasta agotar existencias")

    def test_vacio_da_la_ayuda(self) -> None:
        self.assertIn("/vitrina", vi.mandar(self.session, "", ahora=AHORA))
        self.assertEqual(self.session.query(asvc.Anuncio).count(), 0)

    def test_con_foto_basta_la_fecha(self) -> None:
        with patch("pos_uniformes.services.telegram.telegram_service.bajar_archivo",
                   return_value=_png()):
            vi.mandar_foto(self.session, file_id="x", pie="hasta 24dic")
        a = self._uno()
        self.assertIsNotNone(a.imagen)
        self.assertIsNotNone(a.expira_en)
        self.assertIsNone(a.titulo)


class SeparadaDeLosAvisosTests(_BaseDB):
    def setUp(self) -> None:
        super().setUp()
        av.mandar(self.session, "Junta a las 6")
        vi.mandar(self.session, "Suéteres Navidad")

    def test_avisos_no_enlista_la_vitrina(self) -> None:
        texto = av.resumen(self.session)
        self.assertIn("Junta a las 6", texto)
        self.assertNotIn("Suéteres", texto)

    def test_la_vitrina_no_enlista_los_avisos(self) -> None:
        texto = vi.resumen(self.session)
        self.assertIn("Suéteres", texto)
        self.assertNotIn("Junta", texto)

    def test_quitar_todos_los_avisos_no_vacia_la_vitrina(self) -> None:
        av.atender(f"{av.PREFIJO}todos", session_factory=lambda: self.session)
        self.assertEqual(
            [a.titulo for a in asvc.listar_activos(self.session)], ["Suéteres Navidad"]
        )

    def test_un_boton_de_vitrina_no_toca_un_aviso(self) -> None:
        aviso = asvc.listar_activos(self.session, tipo=asvc.TIPO_AVISO)[0]
        corto, _, _ = vi.atender(f"{vi.PREFIJO}quitar:{aviso.id}",
                                 session_factory=lambda: self.session)
        self.assertEqual(corto, "Esa imagen ya no existe")
        self.assertTrue(self.session.get(asvc.Anuncio, aviso.id).activo)

    def test_al_kiosko_le_llega_el_tipo(self) -> None:
        filas = asvc.filas_para_cache(self.session)
        self.assertEqual(sorted(f["tipo"] for f in filas), ["aviso", "vitrina"])


class AlKioskoSoloLaImagenTests(_BaseDB):
    def test_el_nombre_de_una_imagen_no_se_le_ensena_a_la_clienta(self) -> None:
        with patch("pos_uniformes.services.telegram.telegram_service.bajar_archivo",
                   return_value=_png()):
            vi.mandar_foto(self.session, file_id="x", pie="Suéteres Navidad")
        fila = asvc.filas_para_cache(self.session)[0]
        self.assertIsNone(fila["titulo"])
        self.assertIsNone(fila["mensaje"])
        self.assertIsNotNone(fila["imagen_bytes"])

    def test_sin_foto_el_texto_si_sale(self) -> None:
        vi.mandar(self.session, "Mochilas 2x1")
        self.assertEqual(asvc.filas_para_cache(self.session)[0]["titulo"], "Mochilas 2x1")


class ListaYBotonesTests(_BaseDB):
    def setUp(self) -> None:
        super().setUp()
        vi.mandar(self.session, "Suéteres", ahora=AHORA)
        vi.mandar(self.session, "hasta 24dic Pijamas", ahora=AHORA)
        vi.mandar(self.session, "desde 2ene Regreso a clases", ahora=AHORA)
        self.ids = {a.titulo: a.id for a in self.session.query(asvc.Anuncio).all()}

    def _boton(self, dato: str, ahora=AHORA):
        return vi.atender(dato, session_factory=lambda: self.session, ahora=ahora)

    def test_por_estado(self) -> None:
        montones = asvc.vitrina_por_estado(self.session, ahora=AHORA)
        self.assertEqual([a.titulo for a in montones["al_aire"]], ["Suéteres", "Pijamas"])
        self.assertEqual([a.titulo for a in montones["programadas"]], ["Regreso a clases"])
        despues = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        self.assertEqual(
            [a.titulo for a in asvc.vitrina_por_estado(self.session, ahora=despues)["vencidas"]],
            ["Pijamas"],
        )

    def test_la_lista_trae_un_boton_por_imagen(self) -> None:
        texto, botones = vi.texto_y_botones(self.session, ahora=AHORA)
        self.assertIn("Al aire (2)", texto)
        self.assertIn("Programadas (1)", texto)
        datos = [b["callback_data"] for fila in json.loads(botones)["inline_keyboard"] for b in fila]
        self.assertIn(f"{vi.PREFIJO}ver:{self.ids['Pijamas']}", datos)

    def test_mas_siete_dias(self) -> None:
        corto, _, _ = self._boton(f"{vi.PREFIJO}mas:{self.ids['Pijamas']}:7")
        self.assertEqual(corto, "Hasta el 31 dic")

    def test_sin_fecha_de_fin(self) -> None:
        self._boton(f"{vi.PREFIJO}sinfin:{self.ids['Pijamas']}")
        self.assertIsNone(self.session.get(asvc.Anuncio, self.ids["Pijamas"]).expira_en)

    def test_que_salga_ya(self) -> None:
        self._boton(f"{vi.PREFIJO}ya:{self.ids['Regreso a clases']}")
        a = self.session.get(asvc.Anuncio, self.ids["Regreso a clases"])
        self.assertIsNone(a.visible_desde)

    def test_quitarla(self) -> None:
        corto, texto, _ = self._boton(f"{vi.PREFIJO}quitar:{self.ids['Suéteres']}")
        self.assertEqual(corto, "Quitada")
        self.assertNotIn("«Suéteres»", texto)

    def test_quitar_las_vencidas(self) -> None:
        despues = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        corto, _, _ = self._boton(f"{vi.PREFIJO}limpiar", ahora=despues)
        self.assertEqual(corto, "Se quitó 1")
        self.assertFalse(self.session.get(asvc.Anuncio, self.ids["Pijamas"]).activo)
        self.assertTrue(self.session.get(asvc.Anuncio, self.ids["Suéteres"]).activo)


class BotTests(_BaseDB):
    def test_vitrina_y_cartel_son_lo_mismo(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        bot.atender_texto("/vitrina Mochilas", session_factory=self.factory)
        bot.atender_texto("/cartel Lapiceras", session_factory=self.factory)
        with self.factory() as session:
            tipos = {a.tipo for a in session.query(asvc.Anuncio).all()}
        self.assertEqual(tipos, {asvc.TIPO_VITRINA})

    def test_vitrina_a_secas_es_la_lista_con_botones(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        bot.atender_texto("/vitrina Mochilas", session_factory=self.factory)
        texto, botones = bot.responder("/vitrina", session_factory=self.factory)
        self.assertIn("VITRINA", texto)
        self.assertIn(vi.PREFIJO, botones)

    def test_vitrina_con_texto_no_es_la_lista(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        texto, _ = bot.responder("/vitrina Mochilas", session_factory=self.factory)
        self.assertIn("PUESTA EN LA VITRINA", texto)

    def test_foto_con_pie_vitrina(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        msg = {"photo": [{"file_id": "g", "file_size": 9000}],
               "caption": "/vitrina hasta 24dic Suéteres"}
        with patch("pos_uniformes.services.telegram.telegram_service.bajar_archivo",
                   return_value=_png()):
            bot.atender_foto(msg, session_factory=self.factory)
        with self.factory() as session:
            a = session.query(asvc.Anuncio).one()
            self.assertEqual(a.tipo, asvc.TIPO_VITRINA)
            self.assertIsNotNone(a.imagen)
            self.assertIsNotNone(a.expira_en)

    def test_foto_sin_pie_sigue_siendo_aviso(self) -> None:
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        msg = {"photo": [{"file_id": "g", "file_size": 9000}]}
        with patch("pos_uniformes.services.telegram.telegram_service.bajar_archivo",
                   return_value=_png()):
            bot.atender_foto(msg, session_factory=self.factory)
        with self.factory() as session:
            a = session.query(asvc.Anuncio).one()
            self.assertEqual(a.tipo, asvc.TIPO_AVISO)
            self.assertTrue(a.pide_acuse)

    def test_el_menu_tiene_vitrina(self) -> None:
        from pos_uniformes.services.telegram import telegram_menu_service as menu

        _, texto, botones = menu.atender("m:vitrina", session_factory=self.factory)
        self.assertIn("VITRINA", texto)


if __name__ == "__main__":
    unittest.main()
