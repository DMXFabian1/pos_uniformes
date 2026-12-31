"""La foto del ticket del corte pedido por Telegram (Daniel, 2026-12-31)."""

from __future__ import annotations

import json
import subprocess
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pos_uniformes.services.cortes import corte_remoto_service as crs
from pos_uniformes.services.telegram import telegram_bot_service as bot
from pos_uniformes.services.telegram import telegram_corte_botones_service as cb
from pos_uniformes.services.telegram import telegram_foto_corte_service as foto
from pos_uniformes.services.telegram import telegram_service

HECHO = crs.ResultadoCorte(True, "🧾 CORTE HECHO", True, ticket="CORTE\nventa")
SIN_HACER = crs.ResultadoCorte(False, "Hoy ya hay un corte")


class ElTicketViajaConElMensajeTests(unittest.TestCase):
    def test_el_corte_escrito_trae_su_ticket(self) -> None:
        with patch.object(crs, "hacer_corte_y_avisar", return_value=HECHO), \
             patch.object(bot, "_retirar_propuesta_del_corte"):
            respuesta = bot.atender_texto("/corte 5000 tarjetas", session_factory=MagicMock())
        self.assertIsInstance(respuesta, crs.CorteHecho)
        self.assertEqual(respuesta.ticket, "CORTE\nventa")

    def test_el_corte_del_boton_trae_su_ticket(self) -> None:
        for dato in ("cc:ok", "cc:nota:deposito"):
            with self.subTest(dato=dato), patch.object(crs, "hacer_corte_y_avisar", return_value=HECHO):
                aviso, mensaje, _ = cb.atender(dato, session_factory=MagicMock(), quien="VEND-1")
            self.assertEqual((aviso, mensaje), ("Corte hecho", "🧾 CORTE HECHO"))
            self.assertEqual(mensaje.ticket, "CORTE\nventa")

    def test_un_corte_que_no_se_hizo_no_trae_ticket(self) -> None:
        with patch.object(crs, "hacer_corte_y_avisar", return_value=SIN_HACER):
            aviso, mensaje, _ = cb.atender("cc:ok", session_factory=MagicMock(), quien="VEND-1")
        self.assertEqual(aviso, "")
        self.assertIsNone(foto.mandar_aparte(mensaje, token="t", chat_id="1"))


class LaFotoVaDespuesDelAvisoTests(unittest.TestCase):
    def test_desde_un_boton(self) -> None:
        orden = MagicMock()
        toque = {"id": "q", "data": "cc:ok", "message": {
            "message_id": 900, "chat": {"id": 1}, "date": int(datetime.now().timestamp())}}
        mensaje = crs.CorteHecho("🧾 CORTE HECHO", "CORTE\nventa")
        with patch.object(bot, "atender_toque", return_value=("Corte hecho", mensaje, "")), \
             patch.object(telegram_service, "responder_toque"), \
             patch.object(bot, "_corte_hecho_en_un_mensaje", orden.aviso), \
             patch.object(foto, "mandar_aparte", orden.foto):
            bot._atender_toque(toque, session_factory=MagicMock(), token="t", chat_id="1")
        self.assertEqual([c[0] for c in orden.mock_calls], ["aviso", "foto"])
        self.assertEqual(orden.foto.call_args.args[0].ticket, "CORTE\nventa")

    def test_escribiendo_corte(self) -> None:
        orden = MagicMock()
        lote = {"result": [{"update_id": 5, "message": {
            "message_id": 7, "chat": {"id": 1}, "text": "/corte", "date": int(datetime.now().timestamp())}}]}
        mensaje = crs.CorteHecho("🧾 CORTE HECHO", "CORTE\nventa")
        with patch.object(telegram_service, "_llamar", return_value=lote), \
             patch.object(bot, "_leer_offset", return_value=None), patch.object(bot, "_guardar_offset"), \
             patch.object(bot, "asegurar_menu_fijado"), patch.object(bot, "registrar_comandos"), \
             patch.object(bot, "limpiar_si_toca"), patch.object(bot, "refrescar_menu_si_toca"), \
             patch("pos_uniformes.services.bot_conexion_service.anotar_ok", return_value=""), \
             patch("pos_uniformes.services.telegram.telegram_limpieza_service.anotar"), \
             patch.object(bot, "_es_viejo", return_value=False), \
             patch.object(bot, "responder", return_value=(mensaje, "")), \
             patch.object(telegram_service, "enviar_mensaje", orden.aviso), \
             patch.object(bot, "_mandar_corte_hecho", orden.aviso), \
             patch.object(bot, "_quitar_comando"), \
             patch.object(foto, "mandar_aparte", orden.foto):
            # El primer lote tras arrancar es rezago; el corte llega en el segundo.
            vueltas = iter([{"result": []}, lote])
            telegram_service._llamar.side_effect = lambda *a, **k: next(vueltas)
            with self.assertRaises(StopIteration):
                self._dos_vueltas()
        self.assertEqual([c[0] for c in orden.mock_calls], ["aviso", "foto"])

    @staticmethod
    def _dos_vueltas() -> None:
        def _sin_mas_vueltas(_segundos):
            raise StopIteration

        with patch.object(bot.time, "sleep", _sin_mas_vueltas):
            bot.escuchar(session_factory=MagicMock(), token="t", chat_id="1", alertas=False)

    def test_si_la_foto_truena_el_bot_ni_se_entera(self) -> None:
        with patch.object(foto, "mandar_aparte", side_effect=RuntimeError("sin hilos")):
            bot._mandar_foto_del_corte(crs.CorteHecho("x", "T"), token="t", chat_id="1")


class MandarTests(unittest.TestCase):
    def _mandar(self, *, enviar=None, dibujar=None):
        with patch.object(foto, "dibujar", return_value=b"PNG", side_effect=dibujar), \
             patch.object(foto.time, "sleep"), \
             patch.object(telegram_service, "enviar_foto", side_effect=enviar) as enviar_foto, \
             patch.object(telegram_service, "enviar_mensaje") as avisar:
            salio = foto.mandar("CORTE", token="t", chat_id="1")
        return salio, enviar_foto, avisar

    def test_se_conserva_como_el_aviso_del_corte(self) -> None:
        salio, enviar_foto, avisar = self._mandar()
        self.assertTrue(salio)
        self.assertEqual(enviar_foto.call_args.args[0], b"PNG")
        self.assertTrue(enviar_foto.call_args.kwargs["conservar"])
        avisar.assert_not_called()

    def test_sin_linea_se_reintenta(self) -> None:
        salio, enviar_foto, avisar = self._mandar(enviar=[OSError("sin red"), 55])
        self.assertTrue(salio)
        self.assertEqual(enviar_foto.call_count, 2)
        avisar.assert_not_called()

    def test_si_lo_que_tardo_fue_la_respuesta_no_se_manda_dos_veces(self) -> None:
        with patch.object(telegram_service, "_ya_se_mando", return_value=True):
            salio, enviar_foto, avisar = self._mandar(enviar=OSError("tardó"))
        self.assertTrue(salio)
        self.assertEqual(enviar_foto.call_count, 1)
        avisar.assert_not_called()

    def test_si_telegram_dice_que_no_se_avisa_sin_insistir(self) -> None:
        salio, enviar_foto, avisar = self._mandar(enviar=RuntimeError("Telegram respondió: Bad Request"))
        self.assertFalse(salio)
        self.assertEqual(enviar_foto.call_count, 1)
        self.assertEqual(avisar.call_args.args[0], foto.NO_SE_PUDO)

    def test_si_el_dibujo_se_traba_se_avisa(self) -> None:
        salio, enviar_foto, avisar = self._mandar(dibujar=subprocess.TimeoutExpired("x", 60))
        self.assertFalse(salio)
        enviar_foto.assert_not_called()
        avisar.assert_called_once()

    def test_el_dibujo_que_falla_dice_por_que(self) -> None:
        with patch.object(foto.subprocess, "run",
                          return_value=SimpleNamespace(returncode=1, stderr="falta Qt".encode())):
            with self.assertRaisesRegex(RuntimeError, "falta Qt"):
                foto.dibujar("CORTE")


class EnviarFotoTests(unittest.TestCase):
    def test_sube_la_imagen_con_su_pie_y_la_apunta(self) -> None:
        with patch.object(telegram_service, "_pedir",
                          return_value=json.dumps({"ok": True, "result": {"message_id": 55}})) as pedir, \
             patch.object(telegram_service, "_anotar_para_barrer") as anotar:
            mid = telegram_service.enviar_foto(b"\x89PNG\r\n", pie="Ticket ñ", token="t", chat_id="1", conservar=True)
        self.assertEqual(mid, 55)
        url, cuerpo, _tope, _verificar, tipo = pedir.call_args.args
        self.assertTrue(url.endswith("/sendPhoto"))
        marca = tipo.partition("boundary=")[2].encode()
        partes = cuerpo.split(b"--" + marca)
        self.assertEqual(partes[-1], b"--\r\n")
        self.assertIn(b'name="chat_id"\r\n\r\n1\r\n', partes[1])
        self.assertIn('name="caption"\r\n\r\nTicket ñ\r\n'.encode(), partes[2])
        self.assertTrue(partes[3].endswith(b"\r\n\r\n\x89PNG\r\n\r\n"))
        self.assertTrue(anotar.call_args.kwargs["conservar"])


if __name__ == "__main__":
    unittest.main()
