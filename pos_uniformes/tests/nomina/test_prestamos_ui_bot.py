"""Pedir el préstamo en la Libreta y aprobarlo desde el celular.

La parte que se ve. Lo que se cuida: que el botón no se le ofrezca a quien no
debe, que aprobar mueva el dinero una sola vez, y que la solicitud no se
pierda si el celular no tiene señal en ese momento.
"""

from __future__ import annotations

import json
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import CajaRetiro, Empleada, PrestamoEmpleada
from pos_uniformes.services.nomina import prestamos_service as pr
from pos_uniformes.services.telegram import telegram_prestamos_service as prs

_VENTANA = Path(__file__).resolve().parents[2] / "ui" / "kiosko" / "quote_satellite_window.py"
# La Libreta del kiosko vive aparte desde 2026-11-30 (`LibretaDelKioskoMixin`):
# el código de la ventana es la suma de los dos archivos.
_LIBRETA = _VENTANA.with_name("quote_satellite_libreta.py")


def _fuente_ventana() -> str:
    return _VENTANA.read_text(encoding="utf-8") + "\n" + _LIBRETA.read_text(encoding="utf-8")


class _Sesion:
    def __init__(self, s): self.s = s
    def __call__(self): return self
    def __enter__(self): return self.s
    def __exit__(self, *a): return False


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.s.add(Empleada(codigo="VEND-5", nombre_completo="Fanny Ortiz", activo=True))
        self.s.flush()
        # Aquí se prueban el aviso y los botones, no el tope del 70%: ese
        # tiene sus propios tests en test_prestamos_service.
        margen = patch.object(pr, "ganado_hasta_hoy", return_value=Decimal("10000"))
        margen.start()
        self.addCleanup(margen.stop)

    def _pedir(self, monto="1500", motivo="para la renta"):
        p = pr.pedir(self.s, employee_code="VEND-5", nombre="Fanny Ortiz", monto=monto, motivo=motivo)
        self.s.flush()
        return p


class ElAvisoTest(_Base):
    def test_dice_quien_cuanto_y_para_que(self):
        texto = prs.aviso_de_solicitud(self._pedir())
        self.assertIn("Fanny Ortiz", texto)
        self.assertIn("$1,500.00", texto)
        self.assertIn("para la renta", texto)

    def test_trae_con_que_decidir(self):
        # Daniel (02/10): "no es muy claro el mensaje". Decidir un préstamo es
        # comparar el monto con lo que lleva ganado y lo que ya debe; sin esas
        # cifras hay que ir a buscarlas a otro lado, con el teléfono en la mano.
        texto = prs.aviso_de_solicitud(self._pedir(), session=self.s)
        self.assertIn("Lleva ganado", texto)
        self.assertIn("Puede pedir hasta", texto)
        self.assertIn("Le quedarían", texto)

    def test_dice_lo_que_pasa_si_lo_aprueba(self):
        texto = prs.aviso_de_solicitud(self._pedir(), session=self.s)
        self.assertIn("sale del cajón", texto)
        self.assertIn("siguiente pago", texto)

    def test_sin_deudas_no_habla_de_deudas(self):
        # Decir "Ya debe: $0.00" sería ruido que invita a dudar de la cifra.
        texto = prs.aviso_de_solicitud(self._pedir(), session=self.s)
        self.assertNotIn("Ya debe", texto)

    def test_con_otro_prestamo_encima_lo_dice(self):
        # Puede haber varios (2026-10-26): Daniel decide viendo lo que ya tiene.
        primero = self._pedir(monto="1000", motivo="renta")
        pr.aprobar(self.s, primero.id, quien="VEND-1")
        segundo = self._pedir(monto="500", motivo="escuela")
        texto = prs.aviso_de_solicitud(segundo, session=self.s)
        self.assertIn("Ya debe o tiene pedido: $1,000.00 (aparte de este)", texto)
        self.assertIn("Le quedarían: $8,500.00", texto)          # 10000 − 500 − 1000

    def test_sin_sesion_el_aviso_sale_igual(self):
        # El adorno no puede impedir que el recado llegue.
        texto = prs.aviso_de_solicitud(self._pedir())
        self.assertIn("Fanny Ortiz", texto)
        self.assertNotIn("Lleva ganado", texto)

    def test_si_las_cifras_truenan_el_aviso_sigue_saliendo(self):
        p = self._pedir()
        with patch.object(pr, "ganado_hasta_hoy", side_effect=RuntimeError("sin DB")):
            texto = prs.aviso_de_solicitud(p, session=self.s)
        self.assertIn("Fanny Ortiz", texto)
        self.assertNotIn("Lleva ganado", texto)


class LosBotonesDelAvisoTest(_Base):
    """Se decide desde el aviso mismo, sin acordarse de ningún comando."""

    def test_el_aviso_trae_aprobar_y_rechazar(self):
        p = self._pedir()
        botones = json.loads(prs.botones_de(p))
        datos = [b["callback_data"] for fila in botones["inline_keyboard"] for b in fila]
        self.assertIn(f"pr:ok:{p.id}", datos)
        self.assertIn(f"pr:no:{p.id}", datos)

    def test_el_boton_dice_a_quien_se_le_presta(self):
        # Con varios avisos en el chat, "Aprobar" a secas no dice de cuál.
        botones = json.loads(prs.botones_de(self._pedir()))
        etiquetas = [b["text"] for fila in botones["inline_keyboard"] for b in fila]
        self.assertTrue(any("Fanny" in e for e in etiquetas))

    def test_los_botones_son_de_ESA_solicitud(self):
        # Con dos avisos en el chat, el de una no puede aprobar el de la otra.
        self.s.add(Empleada(codigo="VEND-3", nombre_completo="Evelyn Ortiz", activo=True))
        self.s.flush()
        uno = self._pedir(monto="100")
        otro = pr.pedir(
            self.s, employee_code="VEND-3", nombre="Evelyn Ortiz",
            monto="200", motivo="otra",
        )
        self.s.flush()
        datos = [
            b["callback_data"]
            for fila in json.loads(prs.botones_de(uno))["inline_keyboard"]
            for b in fila
        ]
        self.assertIn(f"pr:ok:{uno.id}", datos)
        self.assertNotIn(f"pr:ok:{otro.id}", datos)

    def test_tocar_el_boton_del_aviso_aprueba(self):
        p = self._pedir()
        aviso, texto, _ = prs.atender(
            f"pr:ok:{p.id}", session_factory=_Sesion(self.s), quien="VEND-1"
        )
        self.assertEqual(aviso, "Aprobado")
        self.assertEqual(self.s.get(PrestamoEmpleada, p.id).estado, pr.APROBADO)

    def test_la_ventana_manda_el_aviso_con_sus_botones(self):
        # El enganche: sin esto el mensaje llega pelón y hay que ir a /prestamos.
        codigo = _fuente_ventana()
        self.assertIn("botones=prs.botones_de(prestamo)", codigo)
        self.assertIn("aviso_de_solicitud(prestamo, session=session)", codigo)

    def test_por_la_cola_si_se_dice_como_responder(self):
        # La cola de alertas manda texto pelón: ahí los botones no viajan.
        codigo = _fuente_ventana()
        self.assertIn("Para responder: /prestamos", codigo)


class LaPantallaDelCelularTest(_Base):
    def _botones(self, botones):
        return [b["text"] for f in json.loads(botones)["inline_keyboard"] for b in f]

    def test_sin_nada_pendiente_lo_dice(self):
        texto, botones = prs.texto_y_botones(self.s)
        self.assertIn("No hay préstamos esperando", texto)
        self.assertEqual(self._botones(botones), ["‹ Menú"])

    def test_cada_solicitud_trae_su_boton_de_aprobar_y_de_rechazar(self):
        self._pedir()
        texto, botones = prs.texto_y_botones(self.s)
        self.assertIn("Fanny Ortiz — $1,500.00", texto)
        etiquetas = self._botones(botones)
        self.assertIn("✅ Fanny Ortiz $1,500", etiquetas)
        self.assertIn("✖️ No", etiquetas)
        self.assertIn("💵 PRÉSTAMOS · si los apruebas, sale dinero del cajón", texto)

    def test_aprobar_saca_el_dinero_del_cajon_una_sola_vez(self):
        p = self._pedir()
        aviso, texto, _b = prs.atender(f"pr:ok:{p.id}", session_factory=_Sesion(self.s), quien="VEND-1")
        self.assertEqual(aviso, "Aprobado")
        self.assertIn("retiro del cajón", texto)
        self.assertEqual(len(self.s.scalars(select(CajaRetiro)).all()), 1)

        # El mismo botón otra vez (dedo doble): no vuelve a sacar dinero.
        aviso2, _t, _b = prs.atender(f"pr:ok:{p.id}", session_factory=_Sesion(self.s), quien="VEND-1")
        self.assertIn("aprobado", aviso2)
        self.assertEqual(len(self.s.scalars(select(CajaRetiro)).all()), 1)

    def test_rechazar_no_saca_dinero(self):
        p = self._pedir()
        aviso, texto, _b = prs.atender(f"pr:no:{p.id}", session_factory=_Sesion(self.s), quien="VEND-1")
        self.assertEqual(aviso, "Rechazado")
        self.assertEqual(self.s.scalars(select(CajaRetiro)).all(), [])

    def test_un_boton_inventado_no_truena(self):
        aviso, texto, botones = prs.atender("pr:loquesea", session_factory=_Sesion(self.s), quien="VEND-1")
        self.assertIn("No conozco", aviso)

    def test_el_bot_distingue_sus_botones(self):
        self.assertTrue(prs.es_de_prestamos("pr:ok:1"))
        self.assertFalse(prs.es_de_prestamos("m:pagos"))


class ElBotonDeLaLibretaTest(unittest.TestCase):
    """Se revisa el guion: armar la ventana entera pide base y gafete."""

    def setUp(self) -> None:
        self.fuente = _fuente_ventana()

    def test_el_dueño_no_se_pide_prestamos_a_si_mismo(self):
        self.assertIn('es_dueno = str(code or "").upper() == "VEND-1"', self.fuente)

    def test_sin_gafete_no_se_ofrece(self):
        self.assertIn("if not code or es_dueno or sin_base:", self.fuente)

    def test_si_ya_pidio_uno_no_se_le_ofrece_otro(self):
        self.assertIn("pendiente_de(session, code)", self.fuente)
        self.assertIn("Daniel todavía no responde", self.fuente)

    def test_si_le_van_a_descontar_se_lo_dice(self):
        self.assertIn("Se te descontarán", self.fuente)

    def test_el_formulario_trae_cantidades_de_un_toque(self):
        self.assertIn("(200, 500, 1000, 1500, 2000)", self.fuente)

    def test_no_le_ofrece_cantidades_que_no_caben_en_su_tope(self):
        self.assertIn("if Decimal(c) <= tope", self.fuente)

    def test_le_dice_de_frente_cuanto_puede_pedir(self):
        self.assertIn("Puedes pedir hasta", self.fuente)
        self.assertIn("el 70% de lo que llevas ganado", self.fuente)

    def test_recien_pagada_ni_siquiera_abre_el_formulario(self):
        # Sin nada ganado no hay de dónde descontarlo: se le dice y ya.
        self.assertIn("if tope <= 0:", self.fuente)
        self.assertIn("no llevas nada ganado", self.fuente)

    def test_si_el_celular_falla_la_solicitud_no_se_pierde(self):
        # Queda en la cola de alertas en vez de perderse.
        self.assertIn("from pos_uniformes.services.alertas_service import encolar", self.fuente)

    def test_el_boton_se_refresca_al_pintar_la_libreta(self):
        # Va donde se pinta, no en el control del gafete: ahí es parte de lo
        # que ella ve, y así se actualiza también al refrescar.
        import re

        cuerpo = re.search(
            r"def _refresh_libreta_view.*?\n    def ", self.fuente, re.S
        ).group(0)
        self.assertIn("self._libreta_prestamo_refrescar(sin_base=not en_linea)", cuerpo)


if __name__ == "__main__":
    unittest.main()


class ChipsDelMotivoTests(unittest.TestCase):
    """«Me dicen que no quieren escribir para qué» (Daniel, 02/10).

    El motivo se sigue pidiendo —Daniel lo necesita para decidir, no es lo
    mismo la escuela que un imprevisto— pero pedirlo no tenía por qué costar un
    teclado en pantalla con un cliente esperando.
    """

    def setUp(self) -> None:
        self.codigo = _fuente_ventana()
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        self.ventana = QuoteSatelliteWindow

    def test_hay_motivos_de_un_toque(self) -> None:
        self.assertGreaterEqual(len(self.ventana.MOTIVOS_PRESTAMO), 4)

    def test_caben_en_renglones_de_tres(self) -> None:
        # La rejilla es de tres columnas: una lista que no cuadra deja huecos.
        self.assertEqual(len(self.ventana.MOTIVOS_PRESTAMO) % 3, 0)

    def test_son_amplios_y_no_indiscretos(self) -> None:
        # Nadie tiene que contar su vida para pedir prestado de su propio sueldo.
        for motivo in self.ventana.MOTIVOS_PRESTAMO:
            self.assertLessEqual(len(motivo), 12, motivo)

    def test_otra_cosa_esta_entre_ellos(self) -> None:
        self.assertIn(self.ventana.MOTIVO_LIBRE, self.ventana.MOTIVOS_PRESTAMO)

    def test_otra_cosa_abre_el_renglon_en_vez_de_llenarlo(self) -> None:
        # Si lo llenara, a Daniel le llegaría «Otra cosa» y tendría que
        # preguntar igual — justo lo que se quiere evitar.
        self.assertIn("motivo_input.clear(), motivo_input.setFocus()", self.codigo)

    def test_otra_cosa_no_se_acepta_como_motivo(self) -> None:
        self.assertIn('motivo.lower() == self.MOTIVO_LIBRE.lower()', self.codigo)

    def test_escribir_a_mano_suelta_la_marca(self) -> None:
        # Un chip encendido que ya no dice lo que dice el renglón miente.
        self.assertIn("motivo_input.textEdited.connect(_soltar_marca)", self.codigo)

    def test_el_motivo_sigue_siendo_obligatorio(self) -> None:
        # Los chips lo hacen barato, no opcional: sin motivo no se autoriza.
        self.assertIn("Toca para qué es, o escríbelo.", self.codigo)

    def test_el_servicio_tambien_lo_exige(self) -> None:
        # El candado de verdad no está en la pantalla.
        with self.assertRaises(pr.NoSePuede):
            engine = create_engine("sqlite:///:memory:")
            Base.metadata.create_all(engine)
            s = Session(engine)
            with patch.object(pr, "ganado_hasta_hoy", return_value=Decimal("5000")):
                pr.pedir(s, employee_code="VEND-5", nombre="Fanny", monto="100", motivo="  ")
