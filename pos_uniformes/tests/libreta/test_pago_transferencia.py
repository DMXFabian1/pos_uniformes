"""Transferencia como tercer método de pago (Dany, 2026-12-17).

Hasta hoy la Libreta solo sabía «¿fue con tarjeta?»; lo demás era efectivo
en el cajón. La transferencia:

- no está en el cajón (el corte no la espera en el efectivo);
- no paga comisión de terminal (neto = lo cobrado);
- gana el Monedero completo, como el efectivo;
- sale aparte en el ticket del corte y suma a VENTA TOTAL.
"""

from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from pos_uniformes.services.cortes.corte_caja_service import resumir_periodo
from pos_uniformes.services.cortes.corte_ticket_texto_service import _bloque_cuenta, texto_estado_caja
from pos_uniformes.services.cortes.historial_cortes_service import totales_cortes
from pos_uniformes.services.libreta import libreta_service as lib

D = Decimal


def _fila(total, *, tipo="venta", tarjeta=False, transferencia=False, monedero="0", neto=None, piezas=1):
    return SimpleNamespace(
        id=None, tipo=tipo, monto_total=D(total), monto_monedero=D(monedero),
        monto_neto=D(neto) if neto is not None else D(total),
        pago_tarjeta=tarjeta, pago_transferencia=transferencia, piezas=piezas,
        descuento_empleada=False, operacion_grupo_id=None, employee_code="VEND-2",
    )


class PagosDeTest(unittest.TestCase):
    def test_transferencia_no_es_efectivo_ni_tarjeta(self):
        p = lib.pagos_de(_fila("500", transferencia=True))
        self.assertEqual((p.efectivo, p.tarjeta, p.transferencia, p.monedero), (D("0"), D("0"), D("500.00"), D("0.00")))

    def test_con_saldo_solo_el_resto_es_transferencia(self):
        p = lib.pagos_de(_fila("500", transferencia=True, monedero="120"))
        self.assertEqual((p.transferencia, p.monedero), (D("380.00"), D("120.00")))

    def test_filas_de_antes_siguen_igual(self):
        vieja = SimpleNamespace(monto_total=D("300"), monto_monedero=D("0"), pago_tarjeta=False)
        self.assertEqual(lib.pagos_de(vieja), lib.PagosOperacion(D("0.00"), D("0.00"), D("300.00")))
        self.assertEqual(lib.pagos_de(vieja).transferencia, D("0.00"))

    def test_sin_comision(self):
        self.assertEqual(lib.neto_de_cobro(D("500"), D("0"), False), D("500.00"))


class FormaDePagoTest(unittest.TestCase):
    def test_las_tres(self):
        self.assertEqual(lib.forma_de_pago(_fila("1")), "efectivo")
        self.assertEqual(lib.forma_de_pago(_fila("1", tarjeta=True)), "tarjeta")
        self.assertEqual(lib.forma_de_pago(_fila("1", transferencia=True)), "transferencia")

    def test_lee_las_anotaciones_de_la_cola(self):
        self.assertEqual(lib.forma_de_pago({"pago_transferencia": True}), "transferencia")
        self.assertEqual(lib.forma_de_pago({"pago_tarjeta": True}), "tarjeta")
        self.assertEqual(lib.forma_de_pago({}), "efectivo")

    def test_nombre(self):
        self.assertEqual(lib.nombre_forma_de_pago(_fila("1", transferencia=True)), "Transferencia")

    def test_no_puede_ser_las_dos(self):
        with self.assertRaises(ValueError):
            lib._validar_un_metodo(True, True)


class CorteTest(unittest.TestCase):
    def test_la_transferencia_no_entra_al_cajon(self):
        r = resumir_periodo([
            _fila("1000"),
            _fila("500", transferencia=True),
            _fila("200", transferencia=True),
            _fila("300", tarjeta=True, neto="286.50"),
        ])
        self.assertEqual(r.efectivo, D("1000.00"))
        self.assertEqual((r.transferencia, r.transferencia_ops), (D("700.00"), 2))
        self.assertEqual(r.tarjeta, D("300.00"))
        self.assertEqual(r.ventas, D("2000.00"))

    def test_abono_por_transferencia_tambien(self):
        r = resumir_periodo([_fila("250", tipo="abono", transferencia=True, piezas=0)])
        self.assertEqual((r.efectivo, r.transferencia, r.abonos), (D("0.00"), D("250.00"), D("250.00")))

    def test_texto_del_estado_la_nombra(self):
        resumen = resumir_periodo([_fila("400", transferencia=True)])
        from datetime import datetime

        estado = SimpleNamespace(
            resumen=resumen, reactivo=D("0"), entradas=D("0"), pagos=D("0"), retiros=D("0"),
            esperado=D("0"), desde=None, hasta=datetime(2026, 12, 17, 20, 0),
        )
        texto = texto_estado_caja(estado)
        self.assertIn("VENTA EN EFECTIVO: $0.00", texto)
        self.assertIn("Por transferencia $400.00 (no está en el cajón)", texto)


def _cuenta(**kw) -> str:
    lines: list[str] = []
    corte = SimpleNamespace(reactivo_inicial=D("0"), reactivo_final=D("0"))
    base = dict(corte=corte, venta=D("1000"), tarjeta=None, tarjeta_ops=None, pagos_restar=[], retiros=[], sacar=D("0"))
    base.update(kw)
    _bloque_cuenta(lines, **base)
    return "\n".join(lines)


class TicketCorteTest(unittest.TestCase):
    def test_sin_transferencia_queda_igual(self):
        self.assertEqual(_cuenta(), _cuenta(transferencia=D("0"), transferencia_ops=0))
        self.assertNotIn("Transferencia", _cuenta(tarjeta=D("300"), tarjeta_ops=1, tarjeta_neto=D("286.50")))

    def test_solo_transferencia(self):
        texto = _cuenta(transferencia=D("700"), transferencia_ops=2)
        self.assertIn("Transferencia (2):", texto)
        self.assertIn("$700.00", texto)
        self.assertIn("VENTA TOTAL:", texto)
        self.assertIn("$1,700.00", texto)
        self.assertIn("transferencia no esta en el", texto)

    def test_tarjeta_y_transferencia_suman_al_total(self):
        texto = _cuenta(tarjeta=D("300"), tarjeta_ops=1, tarjeta_neto=D("286.50"), transferencia=D("700"), transferencia_ops=2)
        self.assertIn("Tarjeta, llega (1):", texto)
        self.assertIn("Transferencia (2):", texto)
        self.assertIn("$1,986.50", texto)  # 1000 + 286.50 + 700
        self.assertIn("tarjeta y transferencia no", texto)

    def test_renglones_caben_en_el_papel(self):
        from pos_uniformes.services.ventas.ticket_texto import TICKET_CHAR_WIDTH

        texto = _cuenta(tarjeta=D("300"), tarjeta_ops=1, transferencia=D("123456.78"), transferencia_ops=12)
        for renglon in texto.splitlines():
            self.assertLessEqual(len(renglon), TICKET_CHAR_WIDTH, renglon)


class HistorialTest(unittest.TestCase):
    def test_vendido_suma_la_transferencia(self):
        sin = totales_cortes([], tarjeta=D("300"))
        con = totales_cortes([], tarjeta=D("300"), transferencia=D("700"))
        self.assertEqual(sin.vendido, D("300.00"))
        self.assertEqual(con.vendido, D("1000.00"))


if __name__ == "__main__":
    unittest.main()


class SubirDeLaColaTest(unittest.TestCase):
    """La anotación local con la llave nueva llega a la base."""

    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session

        from pos_uniformes.database.connection import Base

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.s = Session(engine)
        self.addCleanup(self.s.close)
        self.addCleanup(self.s.rollback)

    def _subir(self, **extra):
        from pos_uniformes.services.libreta.libreta_local_queue_service import _subir

        entrada = {
            "employee_code": "VEND-2", "employee_name": "Ana", "tipo": "venta", "items": [],
            "monto_total": "350.00", "monto_neto": "350.00", "pago_tarjeta": False,
            "origen": "prueba", "created_at": "2026-12-17T12:00:00-06:00", **extra,
        }
        return _subir(self.s, entrada)

    def test_transferencia(self):
        fila = self._subir(pago_transferencia=True)
        self.assertTrue(fila.pago_transferencia)
        self.assertEqual(lib.forma_de_pago(fila), "transferencia")

    def test_anotacion_de_antes_es_efectivo(self):
        fila = self._subir()
        self.assertFalse(fila.pago_transferencia)
        self.assertEqual(lib.forma_de_pago(fila), "efectivo")


class CifrasQueSumanLoQueEntroTest(unittest.TestCase):
    """«Cobrado» / «Entró» cuentan la transferencia completa."""

    def _filas(self):
        from datetime import datetime

        filas = [_fila("1000"), _fila("500", transferencia=True), _fila("300", tarjeta=True, neto="286.50")]
        for f in filas:
            f.created_at = datetime(2026, 12, 17, 12, 0)
            f.privado = False
            f.detalle = []
        return filas

    def test_resumen_pos(self):
        from pos_uniformes.services.resumen_pos_service import cifras_periodo

        self.assertEqual(cifras_periodo(self._filas()).cobrado, D("1786.50"))

    def test_tablero(self):
        from pos_uniformes.services.analitica.analitica_tablero_service import cifras

        c = cifras(self._filas())
        self.assertEqual((c.cobrado, c.transferencia), (D("1786.50"), D("500.00")))

    def test_entro_de_telegram(self):
        from pos_uniformes.services.resumen_diario_service import DatosResumen, entro_real

        d = DatosResumen(fecha=None, efectivo=D("1000"), tarjeta=D("300"), transferencia=D("500"))
        self.assertEqual(entro_real(d), D("1800"))
