"""Los botones de la propuesta del corte.

Daniel (2026-10-04): *"¿cómo harías más sencilla esta interacción?"*. El bot
tiene 31 comandos y ese mismo día se le agregó uno con cuatro palabras que hay
que recordar. Esta propuesta llega todas las tardes y contestarla es lo que más
se hace con el bot: que traiga sus botones es lo que más veces al día ahorra
escribir.
"""

from __future__ import annotations

import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from pos_uniformes.services.telegram import telegram_corte_botones_service as cb


def _datos(botones: str) -> list[str]:
    return [b["callback_data"] for fila in json.loads(botones)["inline_keyboard"] for b in fila]


def _etiquetas(botones: str) -> list[str]:
    return [b["text"] for fila in json.loads(botones)["inline_keyboard"] for b in fila]


class LaPropuestaTests(unittest.TestCase):
    def test_lo_normal_es_un_solo_toque(self) -> None:
        datos = _datos(cb.botones_de_propuesta(Decimal("2820"), Decimal("1000")))
        self.assertIn("cc:ok:2820.00", datos)   # lleva la cifra que dice (2026-11-07)

    def test_estan_las_cuatro_salidas(self) -> None:
        datos = _datos(cb.botones_de_propuesta(Decimal("2820"), Decimal("1000")))
        for esperado in ("cc:ok:2820.00", "cc:bajar", "cc:fondo", "cc:cajon", "cc:no"):
            self.assertIn(esperado, datos, esperado)

    def test_el_texto_ya_no_dicta_comandos(self) -> None:
        # Antes la propuesta terminaba con cuatro renglones de instrucciones.
        from pos_uniformes.services.cortes import corte_remoto_service as crs
        from pathlib import Path

        codigo = Path(crs.__file__).read_text(encoding="utf-8")
        trozo = codigo[codigo.index("def texto_propuesta_corte"):codigo.index("def propuesta_de_corte")]
        self.assertNotIn("Toca /corte para hacerlo", trozo)


class LasCantidadesTests(unittest.TestCase):
    def test_la_calculada_va_primero(self) -> None:
        # Casi siempre es la que se usa.
        _, botones = cb.pantalla_cantidades("retirar", Decimal("2820"), Decimal("2820"))
        self.assertEqual(
            _etiquetas(botones)[0], "✅ Hacer el corte sacando $2,820  (lo calculado)"
        )

    def test_solo_se_ofrecen_las_que_caben(self) -> None:
        # Ofrecer $5,000 cuando hay $2,820 es ofrecer un error.
        _, botones = cb.pantalla_cantidades("retirar", Decimal("2820"), Decimal("2820"))
        etiquetas = " ".join(_etiquetas(botones))
        self.assertIn("$2,000", etiquetas)
        self.assertNotIn("$5,000", etiquetas)
        self.assertNotIn("$3,000", etiquetas)

    def test_cada_cantidad_hace_el_corte_con_ella(self) -> None:
        _, botones = cb.pantalla_cantidades("retirar", Decimal("2820"), Decimal("2820"))
        self.assertIn("cc:ret:2820", _datos(botones))

    def test_el_fondo_usa_su_propio_prefijo(self) -> None:
        _, botones = cb.pantalla_cantidades("fondo", Decimal("1000"), Decimal("3000"))
        self.assertIn("cc:fnd:1000", _datos(botones))

    def test_se_puede_volver(self) -> None:
        _, botones = cb.pantalla_cantidades("retirar", Decimal("2820"), Decimal("2820"))
        self.assertIn("cc:volver", _datos(botones))

    def test_dice_como_juntar_las_dos_cosas(self) -> None:
        # Sin estado entre toques, el caso raro sigue siendo por texto.
        texto, _ = cb.pantalla_cantidades("retirar", Decimal("2820"), Decimal("2820"))
        self.assertIn("/corte 5000 fondo 2000", texto)


class TocarLosBotonesTests(unittest.TestCase):
    def setUp(self) -> None:
        from contextlib import contextmanager
        from unittest.mock import MagicMock

        @contextmanager
        def _sesion():
            yield MagicMock()

        self.factory = _sesion

    def test_hacer_el_corte(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("listo")
            aviso, texto, _ = cb.atender("cc:ok", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(aviso, "Corte hecho")
        self.assertIsNone(hacer.call_args.kwargs["retirar"])
        self.assertIsNone(hacer.call_args.kwargs["fondo"])

    def test_retirar_una_cantidad(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("listo")
            cb.atender("cc:ret:5000", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(hacer.call_args.kwargs["retirar"], Decimal("5000.00"))

    def test_dejar_otro_fondo(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("listo")
            cb.atender("cc:fnd:2000", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(hacer.call_args.kwargs["fondo"], Decimal("2000.00"))

    def test_hoy_no(self) -> None:
        from pos_uniformes.services.cortes import corte_propuesta_service as prop

        with patch.object(prop, "cancelar", return_value=True):
            aviso, texto, _ = cb.atender("cc:no", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(aviso, "Hoy no")
        self.assertIn("no se hace el corte", texto)

    def test_un_boton_mal_formado_no_revienta(self) -> None:
        aviso, _, _ = cb.atender("cc:ret:muchos", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(aviso, "No conozco ese botón")

    def test_es_de_corte(self) -> None:
        self.assertTrue(cb.es_de_corte("cc:ok"))
        self.assertFalse(cb.es_de_corte("co:ver:1"))
        self.assertFalse(cb.es_de_corte("cj:pago:1"))

    def test_el_bot_enruta_estos_botones(self) -> None:
        from pathlib import Path

        from pos_uniformes.services.telegram import telegram_bot_service as bot

        codigo = Path(bot.__file__).read_text(encoding="utf-8")
        self.assertIn("cb.es_de_corte(dato)", codigo)


class MagicMockResultado:
    ticket = ""

    def __init__(self, mensaje: str) -> None:
        self.mensaje = mensaje
        self.hecho = True


if __name__ == "__main__":
    unittest.main()


class CadaBotonDiceLoQueVaAPasarTests(unittest.TestCase):
    """«esas opciones son poco claras» (Daniel, 07/10).

    «Retirar otra cantidad» y «Cambiar el fondo» suenan a ajustar un dato y
    volver, y en realidad llevan a una pantalla donde cualquier cifra cierra
    el corte de una. La advertencia existía, pero escrita `**hace el corte**`
    — y como el bot manda sin formato, salía con los asteriscos a la vista.
    """

    def test_el_boton_principal_dice_cuanto_saca(self) -> None:
        """Es la cifra de la decisión; tenerla en el botón evita releer."""
        etiquetas = _etiquetas(cb.botones_de_propuesta(Decimal("7098"), Decimal("500")))
        self.assertIn("✅ Hacer el corte y sacar $7,098", etiquetas)

    def test_los_que_abren_otra_pantalla_terminan_en_puntos(self) -> None:
        etiquetas = _etiquetas(cb.botones_de_propuesta(Decimal("7098"), Decimal("500")))
        self.assertIn("✂️ Bajarle a la venta…", etiquetas)
        self.assertIn("🪙 Dejar otro fondo…", etiquetas)

    def test_el_del_cajon_dice_que_se_va_a_hacer(self) -> None:
        """Era «Algo no salió del cajón»: una negación, sin decir qué pasa."""
        etiquetas = _etiquetas(cb.botones_de_propuesta(Decimal("7098"), Decimal("500")))
        self.assertIn("➖ Apuntar algo que ya salió del cajón", etiquetas)

    def test_cada_cantidad_avisa_que_hace_el_corte(self) -> None:
        for que, verbo in (("retirar", "sacando"), ("fondo", "dejando")):
            with self.subTest(pantalla=que):
                _, botones = cb.pantalla_cantidades(que, Decimal("2000"), Decimal("5000"))
                etiquetas = [e for e in _etiquetas(botones) if "Volver" not in e]
                self.assertTrue(etiquetas)
                for e in etiquetas:
                    self.assertIn("Hacer el corte", e)
                    self.assertIn(verbo, e)

    def test_ningun_mensaje_lleva_formato_que_el_bot_no_manda(self) -> None:
        """El bot manda sin parse_mode: los asteriscos salen tal cual.

        Pasó con la única advertencia del flujo, que se leía como basura."""
        textos = [
            cb.pantalla_cantidades("retirar", Decimal("2000"), Decimal("5000"))[0],
            cb.pantalla_cantidades("fondo", Decimal("500"), Decimal("5000"))[0],
        ]
        for t in textos:
            self.assertNotIn("**", t)
            self.assertNotIn("__", t)


class LaPropuestaDiceQueVaAPasarTests(unittest.TestCase):
    """El mensaje enumeraba lo que HAY y escondía lo que PASARÍA.

    «Se retiraría: $7,098.00 · queda de fondo $500.00» iba como un renglón
    más de la lista, con las dos cifras pegadas por un punto. Y que el corte
    IMPRIME el ticket en la tienda no se decía en ninguna parte, siendo lo que
    lo vuelve un hecho y no un número (Daniel, 07/10).
    """

    def _texto(self, efectivo="8420.00", pagos="0.00", entradas="0.00"):
        from types import SimpleNamespace

        from pos_uniformes.services.cortes import corte_remoto_service as crs

        resumen = SimpleNamespace(
            efectivo=Decimal(efectivo), operaciones=31, tarjeta=Decimal("1368.00")
        )
        estado = SimpleNamespace(
            resumen=resumen, pagos=Decimal(pagos), total_retiros=Decimal("0.00"),
            reactivo=Decimal("500.00"), esperado=Decimal("8920.00"), desde=None,
            entradas=Decimal(entradas),
        )
        with patch(
            "pos_uniformes.services.cortes.corte_caja_service.estado_caja", return_value=estado
        ), patch(
            "pos_uniformes.services.cortes.corte_caja_service.pagos_que_tocan_hoy", return_value=[]
        ):
            return crs.texto_propuesta_corte(object())

    def test_nunca_dice_sacas_negativo(self) -> None:
        """Decía «sacas $-1,200» (auditoría 2026-11-07)."""
        texto = self._texto(efectivo="300.00", pagos="1500.00")
        self.assertNotIn("$-", texto)
        self.assertIn("no sacas nada: los pagos son más que la venta", texto)
        self.assertIn("se toman $1,200.00 del fondo y aun así faltan $700.00", texto)
        texto = self._texto(efectivo="1300.00", pagos="1500.00")
        self.assertIn("se toman $200.00 del fondo y se quedan $300.00 para mañana", texto)

    def test_el_fondo_de_papa_cuenta_en_lo_que_sacas(self) -> None:
        texto = self._texto(efectivo="1500.00", pagos="1250.00", entradas="1750.00")
        self.assertIn("Entró sin ser venta (fondo de papá…): +$1,750.00", texto)
        self.assertIn("sacas $2,000.00", texto)

    def test_separa_lo_que_hay_de_lo_que_pasaria(self) -> None:
        self.assertIn("Si lo hago ahora:", self._texto())

    def test_dice_cuanto_sacas_y_cuanto_queda(self) -> None:
        self.assertIn("sacas $8,420.00 y se quedan $500.00 para mañana", self._texto())

    def test_avisa_que_se_imprime_en_la_tienda(self) -> None:
        """Es lo que no se puede deshacer desde el celular."""
        self.assertIn("se imprime el ticket en la tienda", self._texto())

    def test_la_tarjeta_se_explica(self) -> None:
        self.assertIn("no entra al cajón", self._texto())


class BajarleALaVentaTests(unittest.TestCase):
    """«si esos botones me sirvieran para restar esa cantidad» (Daniel, 07/10).

    Es la misma palanca preguntada por el otro lado: lo que se le baja a la
    venta es lo que deja de salir del cajón. Él sabe cuánto quiere bajar —lo
    de tarjeta, un depósito—, no cuánto retiro queda; y así se llama después
    en la lista de cortes: «lo bajaste tú $1,200».
    """

    def setUp(self) -> None:
        self.factory = lambda: _SesionBoba()

    def test_el_boton_de_la_propuesta_habla_de_bajar(self) -> None:
        etiquetas = _etiquetas(cb.botones_de_propuesta(Decimal("7098"), Decimal("500")))
        self.assertIn("✂️ Bajarle a la venta…", etiquetas)
        self.assertNotIn("💵 Sacar otra cantidad…", etiquetas)

    def test_lo_de_tarjeta_va_primero(self) -> None:
        """Es lo que más se baja: no entró al cajón."""
        _, botones = cb.pantalla_bajar(Decimal("7098"), Decimal("1368"))
        etiquetas = _etiquetas(botones)
        self.assertEqual(etiquetas[0], "✅ Nada, el corte tal cual")
        self.assertEqual(etiquetas[1], "Bajar $1,368  (lo de tarjeta)")

    def test_la_tarjeta_con_centavos_baja_lo_que_dice(self) -> None:
        """«Bajar $706» bajaba $705: la etiqueta redondeaba y el dato truncaba
        (auditoría 2026-11-07)."""
        _, botones = cb.pantalla_bajar(Decimal("7098"), Decimal("705.60"))
        self.assertIn("Bajar $705.60  (lo de tarjeta)", _etiquetas(botones))
        self.assertIn("cc:baja:705.60", botones)

    def test_sin_tarjeta_no_se_inventa_el_renglon(self) -> None:
        etiquetas = _etiquetas(cb.pantalla_bajar(Decimal("2820"), Decimal("0"))[1])
        self.assertNotIn("tarjeta", " ".join(etiquetas))

    def test_no_se_ofrece_bajar_mas_de_lo_que_hay(self) -> None:
        """Bajar más que el retiro dejaría la venta del papel por debajo de lo
        que ya salió del cajón."""
        etiquetas = " ".join(_etiquetas(cb.pantalla_bajar(Decimal("1200"), Decimal("0"))[1]))
        self.assertIn("$1,000", etiquetas)
        self.assertNotIn("$2,000", etiquetas)

    def test_la_tarjeta_no_se_repite_si_cae_en_una_redonda(self) -> None:
        etiquetas = _etiquetas(cb.pantalla_bajar(Decimal("7098"), Decimal("2000"))[1])
        self.assertEqual(len([e for e in etiquetas if "$2,000" in e]), 1)

    def test_una_tarjeta_mas_grande_que_el_retiro_no_se_ofrece(self) -> None:
        etiquetas = " ".join(_etiquetas(cb.pantalla_bajar(Decimal("800"), Decimal("1368"))[1]))
        self.assertNotIn("$1,368", etiquetas)

    def test_bajar_es_retirar_menos_esa_cantidad(self) -> None:
        """La cuenta que une las dos formas de verlo."""
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer, patch.object(
            crs, "cifras_de_propuesta",
            return_value=(Decimal("7098.00"), Decimal("500.00")),
        ):
            hacer.return_value = MagicMockResultado("listo")
            cb.atender("cc:baja:1368", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(hacer.call_args.kwargs["retirar"], Decimal("5730.00"))

    def test_bajar_mas_que_todo_no_deja_un_retiro_negativo(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer, patch.object(
            crs, "cifras_de_propuesta",
            return_value=(Decimal("500.00"), Decimal("500.00")),
        ):
            hacer.return_value = MagicMockResultado("listo")
            cb.atender("cc:baja:5000", session_factory=self.factory, quien="VEND-1")
        self.assertEqual(hacer.call_args.kwargs["retirar"], Decimal("0.00"))

    def test_los_botones_viejos_del_chat_siguen_sirviendo(self) -> None:
        """Los mensajes de ayer se quedan en el chat con sus botones.

        Tocar «Sacar otra cantidad» de anoche no puede contestar «no conozco
        ese botón»: lleva a la pantalla nueva.
        """
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(
            crs, "cifras_de_propuesta",
            return_value=(Decimal("7098.00"), Decimal("500.00")),
        ), patch.object(crs, "tarjeta_del_periodo", return_value=Decimal("1368.00")):
            aviso, texto, botones = cb.atender(
                "cc:retirar", session_factory=self.factory, quien="VEND-1"
            )
        self.assertNotEqual(aviso, "No conozco ese botón")
        self.assertIn("¿CUÁNTO LE BAJO A LA VENTA?", texto)   # encabezado (2026-11-20)

    def test_la_pantalla_avisa_que_no_sale_en_el_ticket(self) -> None:
        texto, _ = cb.pantalla_bajar(Decimal("7098"), Decimal("1368"))
        self.assertIn("no aparece en el ticket de la tienda", texto)
        self.assertNotIn("**", texto)


class _SesionBoba:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def commit(self):
        pass


class UnDedazoNoDebeHacerUnCorteTests(unittest.TestCase):
    """`/corte abc` cerraba el periodo e imprimía el ticket.

    `/corte` toma cualquier palabra suelta como nota —decisión del 2026-10-04,
    para no pedir una palabra clave más— y eso convierte un dedazo en un corte.
    Pasó de verdad el 2026-10-08, probando: quedó el corte #117 con nota «abc»
    y salió papel en la tienda. Un corte no se deshace fácil.
    """

    def setUp(self) -> None:
        self.factory = lambda: _SesionBoba()

    def _responder(self, entrada):
        from pos_uniformes.services.cortes import corte_remoto_service as crs
        from pos_uniformes.services.telegram import telegram_bot_service as bot

        with patch.object(crs, "cifras_de_propuesta",
                          return_value=(Decimal("460.00"), Decimal("10760.00"))), \
             patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("corte hecho")
            texto, botones = bot.responder(entrada, session_factory=self.factory)
        return texto, botones, hacer

    def test_una_palabra_suelta_pregunta_en_vez_de_cortar(self) -> None:
        texto, botones, hacer = self._responder("/corte abc")
        hacer.assert_not_called()
        self.assertIn("¿Hago el corte con la nota «abc»?", texto)
        self.assertIn("cc:nota:abc", _datos(botones))

    def test_el_dedazo_no_cancela_el_corte_del_dia(self) -> None:
        """«🚫 No, fue un dedazo» mandaba el mismo dato que «Hoy no» y
        cancelaba el corte de todo el día (auditoría 2026-11-07)."""
        _, botones, _ = self._responder("/corte abc")
        self.assertIn("cc:nada", _datos(botones))
        self.assertNotIn("cc:no", _datos(botones))
        with patch("pos_uniformes.services.cortes.corte_propuesta_service.cancelar") as cancelar:
            aviso, texto, botones = cb.atender("cc:nada", session_factory=self.factory, quien="VEND-1")
        cancelar.assert_not_called()
        self.assertIn("no hice nada", texto)
        self.assertIn("sigue en pie", texto)
        self.assertEqual(botones, "")

    def test_avisa_lo_que_va_a_pasar_si_dice_que_sí(self) -> None:
        texto, _, _ = self._responder("/corte abc")
        self.assertIn("$460", texto)
        self.assertIn("se imprime el ticket en la tienda", texto)

    def test_con_una_cifra_no_estorba(self) -> None:
        """La intención está clara: se hace y ya, como siempre."""
        _, _, hacer = self._responder("/corte 5000")
        hacer.assert_called_once()

    def test_con_nota_Y_cifra_tampoco(self) -> None:
        _, _, hacer = self._responder("/corte 5000 deposité al banco")
        hacer.assert_called_once()

    def test_con_sintarjeta_tampoco(self) -> None:
        _, _, hacer = self._responder("/corte sintarjeta")
        hacer.assert_called_once()

    def test_sin_argumento_tampoco(self) -> None:
        _, _, hacer = self._responder("/corte")
        hacer.assert_called_once()

    def test_una_frase_larga_tambien_se_pregunta(self) -> None:
        """No cabe en el botón: antes se dejaba pasar y el corte se hacía sin
        preguntar. Ahora la nota espera en disco y el botón lleva una clave
        (2026-10-10)."""
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        larga = "deposité todo al banco porque mañana no voy a estar en la tienda"
        self.assertFalse(cb.cabe_en_un_boton(larga))
        texto, botones, hacer = self._responder(f"/corte {larga}")
        hacer.assert_not_called()
        self.assertIn(f"«{larga}»", texto)
        dato = next(d for d in _datos(botones) if d.startswith("cc:nota:"))
        self.assertTrue(dato.startswith("cc:nota:#"))
        self.assertLessEqual(len(dato.encode("utf-8")), 64)
        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("listo")
            aviso, _, _ = cb.atender(dato, session_factory=self.factory, quien="VEND-1")
        self.assertEqual(aviso, "Corte hecho")
        self.assertEqual(hacer.call_args.kwargs["nota"], larga)

    def test_una_clave_vencida_o_inventada_no_hace_el_corte(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            aviso, texto, _ = cb.atender("cc:nota:#nadie", session_factory=self.factory, quien="VEND-1")
        hacer.assert_not_called()
        self.assertIn("venció", texto)

    def test_al_confirmar_se_hace_con_esa_nota(self) -> None:
        from pos_uniformes.services.cortes import corte_remoto_service as crs

        with patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMockResultado("listo")
            aviso, _, _ = cb.atender(
                "cc:nota:depósito", session_factory=self.factory, quien="VEND-1"
            )
        self.assertEqual(aviso, "Corte hecho")
        self.assertEqual(hacer.call_args.kwargs["nota"], "depósito")

    def test_el_dedazo_tiene_su_propio_boton(self) -> None:
        # Antes reusaba «cc:no» (Hoy no) y cancelaba el corte del día.
        self.assertIn("cc:nada", _datos(self._responder("/corte abc")[1]))


class DesdeElCajonSeVuelveTests(unittest.TestCase):
    def test_el_cajon_trae_boton_de_regreso(self) -> None:
        """«vuelve con /corte» obligaba a escribir (2026-10-10)."""
        import json
        from contextlib import contextmanager
        from unittest.mock import MagicMock, patch

        from pos_uniformes.services.telegram import telegram_cajon_service as cj

        @contextmanager
        def factory():
            yield MagicMock()

        with patch.object(cj, "texto_y_botones", return_value=("CAJON", json.dumps({"inline_keyboard": [[{"text": "x", "callback_data": "cj:1"}]]}))):
            _, texto, botones = cb.atender("cc:cajon", session_factory=factory, quien="VEND-1")
        self.assertIn("cc:volver", _datos(botones))
        self.assertIn("Volver a la propuesta", texto)


class BotonesQueYaNoValenTests(unittest.TestCase):
    """Auditoría 2026-11-07: los botones de dinero seguían vivos hasta que la
    limpieza borraba el mensaje, y actuaban con las cifras del momento."""

    def test_un_boton_de_dinero_de_otro_dia_ya_no_hace_nada(self) -> None:
        from datetime import datetime, timedelta, timezone

        from pos_uniformes.services.telegram import telegram_bot_service as bot

        tz = timezone(timedelta(hours=-6))
        ahora = datetime(2026, 11, 7, 8, 30, tzinfo=tz)
        anoche = datetime(2026, 11, 6, 17, 30, tzinfo=tz).timestamp()
        hoy = datetime(2026, 11, 7, 8, 0, tzinfo=tz).timestamp()
        for dato in ("cc:no", "cc:ok:3200.00", "cj:pago:12", "pr:si:4", "co:aj:9", "m:pagarok:VEND-6:1412.00"):
            with self.subTest(dato=dato):
                texto = bot.boton_vencido(dato, anoche, ahora)
                self.assertIsNotNone(texto)
                self.assertIn("es del 06/11", texto)
                self.assertIsNone(bot.boton_vencido(dato, hoy, ahora))
        # Lo que no mueve dinero (el menú, ver los avisos) sigue funcionando.
        self.assertIsNone(bot.boton_vencido("m:raiz", anoche, ahora))
        self.assertIsNone(bot.boton_vencido("m:pagar:VEND-6", anoche, ahora))

    def test_el_corte_se_hace_solo_con_la_cifra_del_boton(self) -> None:
        from unittest.mock import MagicMock

        from pos_uniformes.services.cortes import corte_remoto_service as crs

        botones = cb.botones_de_propuesta(Decimal("3200"), Decimal("1000"))
        self.assertIn("cc:ok:3200.00", _datos(botones))

        class _F:
            def __call__(self):
                return self

            def __enter__(self):
                return MagicMock()

            def __exit__(self, *a):
                return False

        with patch.object(crs, "cifras_de_propuesta", return_value=(Decimal("4100.00"), Decimal("1000"))), \
             patch.object(crs, "hacer_corte_y_avisar") as hacer:
            aviso, texto, botones = cb.atender("cc:ok:3200.00", session_factory=_F(), quien="VEND-1")
        hacer.assert_not_called()
        self.assertIn("ahora saldrían $4,100", texto)
        self.assertIn("cc:ok:4100.00", _datos(botones))

        with patch.object(crs, "cifras_de_propuesta", return_value=(Decimal("3200.40"), Decimal("1000"))), \
             patch.object(crs, "hacer_corte_y_avisar") as hacer:
            hacer.return_value = MagicMock(hecho=True, mensaje="corte hecho")
            cb.atender("cc:ok:3200.00", session_factory=_F(), quien="VEND-1")
        hacer.assert_called_once()
