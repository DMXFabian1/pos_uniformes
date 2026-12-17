"""El kiosko toma solo la versión publicada, sin preguntarle a la clienta.

Daniel (16 dic 2026): «me gustaría que ya no genere malestar» y «me gustaría
más que fuera por Telegram, así yo decido cuándo correrla». Él publica con
«/actualizar si»; el kiosko abierto revisa cada 2 min y se reinicia solo
cuando está libre, una sola vez por versión, y avisa por Telegram al quedar.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("POS_UNIFORMES_DB_HOST", "localhost")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services.kiosko import actualizacion_sola_service as sola
from pos_uniformes.services.kiosko.actualizacion_sola_service import EstadoKiosko

_QSW = "pos_uniformes.ui.kiosko.quote_satellite_window"
_LIBRE = EstadoKiosko(segundos_sin_tocar=600)


class CuandoEstaLibreTests(unittest.TestCase):
    def test_libre_y_quieto_puede_reiniciarse(self) -> None:
        self.assertIsNone(sola.motivo_para_esperar(_LIBRE))

    def test_cada_cosa_a_medias_lo_hace_esperar(self) -> None:
        casos = {
            "cobros_sin_anotar": 1,
            "piezas_en_venta_rapida": 2,
            "piezas_en_carrito": 1,
            "sesion_de_dueno": True,
            "ventana_encima": True,
        }
        for campo, valor in casos.items():
            with self.subTest(campo=campo):
                estado = EstadoKiosko(segundos_sin_tocar=600, **{campo: valor})
                self.assertIsNotNone(sola.motivo_para_esperar(estado))

    def test_si_lo_tocaron_hace_poco_espera(self) -> None:
        self.assertEqual(
            sola.motivo_para_esperar(EstadoKiosko(segundos_sin_tocar=119)), "lo están usando"
        )
        self.assertIsNone(sola.motivo_para_esperar(EstadoKiosko(segundos_sin_tocar=120)))

    def test_el_dinero_se_dice_primero(self) -> None:
        estado = EstadoKiosko(cobros_sin_anotar=1, piezas_en_carrito=3)
        self.assertIn("cobros", sola.motivo_para_esperar(estado))


class UnaVezPorVersionTests(unittest.TestCase):
    def test_versiones(self) -> None:
        self.assertTrue(sola.puede_intentar(remota="B", local="A", intento=""))
        self.assertFalse(sola.puede_intentar(remota="A", local="A", intento=""))
        self.assertFalse(sola.puede_intentar(remota="", local="A", intento=""))
        self.assertFalse(sola.puede_intentar(remota=None, local="A", intento=None))

    def test_ya_intentada_no_se_reintenta(self) -> None:
        self.assertFalse(sola.puede_intentar(remota="B", local="A", intento="B"))

    def test_una_version_nueva_si_se_intenta_aunque_la_anterior_fallara(self) -> None:
        self.assertTrue(sola.puede_intentar(remota="C", local="A", intento="B"))

    def test_volver_a_la_anterior_tambien_llega(self) -> None:
        # /volver si publica la versión de antes: el kiosko también la toma solo.
        self.assertTrue(sola.puede_intentar(remota="A", local="B", intento="B"))


class AvisoAlArrancarTests(unittest.TestCase):
    def test_tomo_la_version_que_intento(self) -> None:
        a = sola.aviso_al_arrancar(nombre="Kiosko Principal", local="B", intento="B", ultima="A")
        self.assertIn("Kiosko Principal ya está en la versión B", a.texto)
        self.assertEqual((a.intento, a.ultima), ("", "B"))

    def test_lo_abrieron_a_mano_con_version_nueva_tambien_avisa(self) -> None:
        a = sola.aviso_al_arrancar(nombre="Caja 2", local="B", intento="", ultima="A")
        self.assertIn("ya está", a.texto)

    def test_intento_y_no_pudo(self) -> None:
        a = sola.aviso_al_arrancar(nombre="Caja 2", local="A", intento="B", ultima="A")
        self.assertIn("⚠️", a.texto)
        self.assertIn("sigue en A", a.texto)
        self.assertEqual(a.intento, "B")  # se queda: no reintenta solo

    def test_misma_version_no_avisa(self) -> None:
        a = sola.aviso_al_arrancar(nombre="Caja 2", local="A", intento="", ultima="A")
        self.assertIsNone(a.texto)

    def test_la_primera_vez_no_avisa(self) -> None:
        a = sola.aviso_al_arrancar(nombre="Caja 2", local="A", intento="", ultima="")
        self.assertIsNone(a.texto)
        self.assertEqual(a.ultima, "A")

    def test_usa_la_version_legible(self) -> None:
        a = sola.aviso_al_arrancar(
            nombre="Caja 2", local="B", intento="", ultima="A", legible=lambda v: f"<{v}>"
        )
        self.assertIn("<B>", a.texto)


class MarcasTests(unittest.TestCase):
    def test_escribir_leer_y_borrar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "data"
            self.assertEqual(sola.leer_marca("x.txt", carpeta), "")
            sola.escribir_marca("x.txt", "2026.12.16+abc", carpeta)
            self.assertEqual(sola.leer_marca("x.txt", carpeta), "2026.12.16+abc")
            sola.escribir_marca("x.txt", "", carpeta)
            self.assertFalse((carpeta / "x.txt").exists())


class VentanaTests(unittest.TestCase):
    """La ventana junta el estado y actúa; nunca abre un diálogo por su cuenta."""

    @classmethod
    def setUpClass(cls) -> None:
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _fake(self, estado: EstadoKiosko) -> SimpleNamespace:
        return SimpleNamespace(
            _estado_para_actualizar=lambda: estado,
            _avisar_telegram_aparte=MagicMock(),
            close=MagicMock(),
        )

    def _tomar(self, fake, *, intento: str = "", lanza: bool = True):
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        escritas: list[tuple[str, str]] = []
        with patch.object(sola, "leer_marca", return_value=intento), \
             patch.object(sola, "escribir_marca", side_effect=lambda n, v, *_: escritas.append((n, v))), \
             patch("pos_uniformes.services.kiosko.satellite_update_service.version_local",
                   return_value="2026.12.11+aaa1111"), \
             patch("pos_uniformes.services.kiosko.satellite_update_service.lanzar_actualizador",
                   return_value=lanza) as lanzar, \
             patch(f"{_QSW}.QApplication") as qapp, \
             patch(f"{_QSW}.QMessageBox") as mb:
            QuoteSatelliteWindow._tomar_actualizacion_sola(fake, "2026.12.16+bbb2222")
        mb.assert_not_called()
        return lanzar, qapp, escritas

    def test_libre_se_reinicia_sin_preguntar(self) -> None:
        fake = self._fake(_LIBRE)
        lanzar, qapp, escritas = self._tomar(fake)
        lanzar.assert_called_once()
        fake.close.assert_called_once()
        qapp.quit.assert_called_once()
        self.assertEqual(escritas, [(sola.ARCHIVO_INTENTO, "2026.12.16+bbb2222")])

    def test_con_venta_a_medias_no_hace_nada(self) -> None:
        fake = self._fake(EstadoKiosko(segundos_sin_tocar=600, piezas_en_venta_rapida=1))
        lanzar, qapp, escritas = self._tomar(fake)
        lanzar.assert_not_called()
        fake.close.assert_not_called()
        self.assertEqual(escritas, [])

    def test_version_ya_intentada_no_reinicia(self) -> None:
        fake = self._fake(_LIBRE)
        lanzar, _qapp, _ = self._tomar(fake, intento="2026.12.16+bbb2222")
        lanzar.assert_not_called()
        fake.close.assert_not_called()

    def test_sin_lanzador_avisa_por_telegram_y_no_cierra(self) -> None:
        fake = self._fake(_LIBRE)
        _lanzar, qapp, _ = self._tomar(fake, lanza=False)
        fake.close.assert_not_called()
        qapp.quit.assert_not_called()
        fake._avisar_telegram_aparte.assert_called_once()

    def test_si_no_se_sabe_el_estado_espera(self) -> None:
        def _truena():
            raise RuntimeError("x")

        fake = self._fake(_LIBRE)
        fake._estado_para_actualizar = _truena
        lanzar, _qapp, _ = self._tomar(fake)
        lanzar.assert_not_called()

    def test_estado_lee_carrito_venta_y_quietud(self) -> None:
        import time

        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        venta = SimpleNamespace(piezas_en_venta=lambda: 2, claves_pendientes=lambda: {"op1"})
        fake = SimpleNamespace(
            quote_cart=[{"sku": "1"}],
            quick_sale_widget=venta,
            _cierre_dueno=SimpleNamespace(ultimo_toque=time.monotonic() - 300),
            _libreta_code=None,
            _libreta_is_owner=False,
        )
        estado = QuoteSatelliteWindow._estado_para_actualizar(fake)
        self.assertEqual(estado.piezas_en_carrito, 1)
        self.assertEqual(estado.piezas_en_venta_rapida, 2)
        self.assertEqual(estado.cobros_sin_anotar, 1)
        self.assertFalse(estado.sesion_de_dueno)
        self.assertGreaterEqual(estado.segundos_sin_tocar, 299)

    def test_sin_reloj_de_inactividad_se_cuenta_como_en_uso(self) -> None:
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        estado = QuoteSatelliteWindow._estado_para_actualizar(SimpleNamespace())
        self.assertEqual(sola.motivo_para_esperar(estado), "lo están usando")


if __name__ == "__main__":
    unittest.main()
