"""El motor con el QR de descuento de temporada (Daniel, 2026-11-16).

Solo ropa normal; ni rebajas ni promo 3pz; por línea gana el mayor entre
mayoreo, empleada y QR; las líneas con QR no abonan Monedero; el 15 % baja a
10 % bajo $600; vencido o sin conexión no aplica; el servidor recalcula igual.
La pieza que gana el QR no gasta el tope de empleada (Daniel, 2026-11-19).
"""

from __future__ import annotations

import dataclasses
import unittest
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from pos_uniformes.services import beneficios_carrito as bc
from pos_uniformes.services.beneficios import motivos as M
from pos_uniformes.services.beneficios.contrato import (
    ORIGEN_KIOSKO_SIN_CONEXION,
    ClienteCtx,
    CompradoraCtx,
    EntradaInvalida,
    EntradaVenta,
    LineaEntrada,
    Rebaja,
)
from pos_uniformes.services.beneficios.fotografia import _plano, fotografia
from pos_uniformes.services.beneficios.motor import FUENTE_QR, calcular
from pos_uniformes.services.beneficios_servidor import diferencias, entrada_desde_plano

D = Decimal
AHORA = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)
CLUB = ClienteCtx(id=7, programa_clave="club", tasa_monedero=D("5"), pct_mayoreo=None, activo=True)


def uid(n: int) -> str:
    return str(uuid.UUID(int=n, version=4))


def linea(n, precio, categoria="Ropa casual", cantidad=1, sku=None, **kw) -> LineaEntrada:
    return LineaEntrada(uid(n), sku or f"S{n}", cantidad, D(precio), categoria, **kw)


def venta(lineas, qr=None, **kw) -> EntradaVenta:
    return EntradaVenta(lineas=tuple(lineas), fecha_venta=kw.pop("fecha_venta", AHORA),
                        descuento_qr_pct=(D(qr) if qr is not None else None), **kw)


def por_sku(calculo):
    return {l.sku: l for l in calculo.lineas}


class SoloRopaNormalTests(unittest.TestCase):
    def test_solo_las_lineas_de_ropa_normal(self) -> None:
        c = calcular(venta([
            linea(1, "400", "Ropa casual"),
            linea(2, "180", "Oficial"),
            linea(3, "45", "Accesorio"),       # calcetas escolares: uniforme
            linea(4, "200", "Temporada"),
            linea(5, "150", ""),               # sin categoría cuenta como uniforme
        ], qr="10"))
        lineas = por_sku(c)
        self.assertEqual(lineas["S1"].descuento.importe, D("40.00"))
        self.assertEqual(lineas["S1"].descuento.fuente, FUENTE_QR)
        self.assertEqual(lineas["S4"].descuento.importe, D("20.00"))
        for sku in ("S2", "S3", "S5"):
            self.assertEqual(lineas[sku].descuento.importe, D("0.00"), sku)
            self.assertIsNone(lineas[sku].descuento.fuente, sku)
        self.assertEqual(c.descuento_qr.importe, D("60.00"))
        self.assertEqual(c.descuento_qr.pct, D("10"))
        self.assertEqual(c.descuento_qr.base_elegible, D("600.00"))
        self.assertIn(M.DESCUENTO_QR, lineas["S1"].motivos)

    def test_no_aplica_a_rebajas_ni_a_la_promo_3pz(self) -> None:
        c = calcular(venta([
            linea(1, "300", "Ropa casual", rebaja=Rebaja("oferta", D("200"))),
            linea(2, "300", "Deportivo casual", promo_3pz=True),
            linea(3, "100", "Deportivo casual", promo_3pz=True, playera_3pz=True),
            linea(4, "100", "Ropa interior"),
        ], qr="5"))
        lineas = por_sku(c)
        for sku in ("S1", "S2", "S3"):
            self.assertEqual(lineas[sku].descuento.importe, D("0.00"), sku)
        self.assertEqual(lineas["S4"].descuento.importe, D("5.00"))
        self.assertEqual(c.descuento_qr.base_elegible, D("100.00"))

    def test_sin_ropa_normal_no_descuenta_y_lo_dice(self) -> None:
        c = calcular(venta([linea(1, "180", "Oficial")], qr="10"))
        self.assertEqual(c.descuento_total, D("0.00"))
        self.assertEqual(c.descuento_qr.importe, D("0.00"))
        self.assertIn(M.QR_SIN_LINEAS_ELEGIBLES, c.motivos_ticket)

    def test_sin_qr_no_cambia_nada(self) -> None:
        e = venta([linea(1, "400"), linea(2, "180", "Oficial")])
        c = calcular(e)
        self.assertIsNone(c.descuento_qr)
        self.assertEqual(c.descuento_total, D("0.00"))
        self.assertEqual(c.lineas[0].descuento_qr, D("0.00"))

    def test_solo_5_10_o_15(self) -> None:
        for malo in ("7", "20", "0.5"):
            with self.assertRaises(EntradaInvalida, msg=malo):
                calcular(venta([linea(1, "400")], qr=malo))
        with self.assertRaises(EntradaInvalida):
            calcular(dataclasses.replace(venta([linea(1, "400")]), descuento_qr_pct=10.0))


class GanaElMayorTests(unittest.TestCase):
    def _mayorista(self, pct):
        return dict(cliente=ClienteCtx(id=9, programa_clave="mayorista", tasa_monedero=D("15"),
                                       pct_mayoreo=D(pct), activo=True),
                    modalidad_mayorista="descuento")

    def test_mayoreo_mayor_gana(self) -> None:
        c = calcular(venta([linea(1, "1000")], qr="10", **self._mayorista("15")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.pct, l.descuento.fuente), (D("15"), "mayoreo"))
        self.assertEqual(l.descuento.importe, D("150.00"))   # no se suman
        self.assertIn(M.GANA_MAYOREO, l.motivos)
        self.assertEqual(c.descuento_qr.importe, D("0.00"))

    def test_qr_mayor_gana_al_mayoreo(self) -> None:
        c = calcular(venta([linea(1, "1000"), linea(2, "200", "Oficial")], qr="15", **self._mayorista("10")))
        lineas = por_sku(c)
        self.assertEqual(lineas["S1"].descuento.fuente, FUENTE_QR)
        self.assertEqual(lineas["S1"].descuento.importe, D("150.00"))
        self.assertIn(M.GANA_QR, lineas["S1"].motivos)
        # El uniforme sigue con su mayoreo.
        self.assertEqual(lineas["S2"].descuento.fuente, "mayoreo")
        self.assertEqual(lineas["S2"].descuento.importe, D("20.00"))

    def test_empate_gana_el_mayoreo(self) -> None:
        c = calcular(venta([linea(1, "1000")], qr="10", **self._mayorista("10")))
        self.assertEqual(c.lineas[0].descuento.fuente, "mayoreo")

    def test_qr_gana_al_5_de_empleada(self) -> None:
        compradora = CompradoraCtx(codigo="VEND-2", pct_nivel=None, restante_tope=None)
        c = calcular(venta([linea(1, "400"), linea(2, "180", "Oficial")], qr="10",
                           descuento_empleada=True, compradora=compradora))
        lineas = por_sku(c)
        self.assertEqual((lineas["S1"].descuento.fuente, lineas["S1"].descuento.importe), (FUENTE_QR, D("40.00")))
        self.assertEqual((lineas["S2"].descuento.fuente, lineas["S2"].descuento.importe), ("empleada", D("9.00")))

    def test_otra_persona_contra_qr(self) -> None:
        c = calcular(venta([linea(1, "400")], qr="5", descuento_empleada=True))
        # 5 contra 5: empate, se queda la empleada (el QR solo gana si es mayor).
        self.assertEqual(c.lineas[0].descuento.fuente, "otra_persona")
        self.assertEqual(c.lineas[0].descuento.importe, D("20.00"))

    def test_nivel_de_empleada_mayor_gana_al_qr(self) -> None:
        compradora = CompradoraCtx(codigo="VEND-2", pct_nivel=D("20"), restante_tope=D("5000"))
        c = calcular(venta([linea(1, "1000")], qr="15", descuento_empleada=True, compradora=compradora))
        l = c.lineas[0]
        self.assertEqual((l.descuento.pct, l.descuento.fuente), (D("20"), "empleada"))
        self.assertIn(M.GANA_EMPLEADA, l.motivos)
        self.assertEqual(c.descuento_qr.importe, D("0.00"))



class TopeDeEmpleadaConQrTests(unittest.TestCase):
    """Daniel, 2026-11-19: «¿La pieza de empleada con QR debe gastar su tope
    mensual?» → «No, que no cuente». El mayoreo sigue con A3."""

    @staticmethod
    def _empleada(nivel="10", restante="5000"):
        return {"descuento_empleada": True,
                "compradora": CompradoraCtx(codigo="VEND-2", pct_nivel=D(nivel), restante_tope=D(restante))}

    def test_pieza_de_ropa_normal_con_qr_mayor_que_el_nivel_no_gasta_tope(self) -> None:
        c = calcular(venta([linea(1, "1000")], qr="15", **self._empleada("10")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.pct, l.descuento.fuente, l.descuento.importe), (D("15"), FUENTE_QR, D("150.00")))
        self.assertIn(M.QR_NO_GASTA_TOPE, l.motivos)
        self.assertNotIn(M.TOPE_MES_AGOTADO, l.motivos)
        self.assertNotIn(M.EMPLEADA_NIVEL, l.motivos)
        self.assertEqual((l.consumo_tope, l.piezas_con_nivel), (D("0.00"), 0))
        self.assertEqual(c.consumo_tope_total, D("0.00"))
        self.assertFalse(hasattr(M, "TOPE_CONSUMIDO_CON_QR"))

    def test_pieza_qr_cara_y_uniforme_el_tope_entero_queda_para_el_uniforme(self) -> None:
        # Tope de $1,000. Hasta el 16/11 la sudadera de $1,000 (gana el QR) iba
        # primero por precio y se comía el tope entero: el uniforme quedaba al
        # 5 %. Ahora la sudadera no gasta y los $1,000 quedan para el uniforme.
        c = calcular(venta([linea(1, "1000"), linea(2, "500", "Oficial", cantidad=2)], qr="15",
                           **self._empleada("10", "1000")))
        lineas = por_sku(c)
        sud, uni = lineas["S1"], lineas["S2"]
        self.assertEqual((sud.descuento.fuente, sud.consumo_tope), (FUENTE_QR, D("0.00")))
        self.assertIn(M.QR_NO_GASTA_TOPE, sud.motivos)
        # Las dos piezas del uniforme caben con el 10 % (tope de uniforme).
        self.assertEqual((uni.piezas_con_nivel, uni.piezas_al_base, uni.consumo_tope), (2, 0, D("1000.00")))
        self.assertEqual(uni.descuento.importe, D("100.00"))
        self.assertIn(M.EMPLEADA_NIVEL, uni.motivos)
        self.assertNotIn(M.TOPE_MES_AGOTADO, uni.motivos)
        self.assertEqual(c.consumo_tope_total, D("1000.00"))
        # La Libreta anota la sudadera con el 15 % que se cobró, marcada con
        # `qr_sin_tope`: no suma al tope usado.
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        items = [{"sku": "S1", "nombre": "Sudadera", "talla": "M", "precio": "1000", "cantidad": 1,
                  bc.LLAVE_UID: uid(1)},
                 {"sku": "S2", "nombre": "Pants", "talla": "10", "precio": "500", "cantidad": 2,
                  bc.LLAVE_UID: uid(2)}]
        renglones = bc.detalle_por_renglon(items, c)
        self.assertEqual([(r["sku"], r["cantidad"], D(str(r["desc_empleada_pct"])), bool(r.get(inc.LLAVE_QR_SIN_TOPE)))
                          for r in renglones],
                         [("S1", 1, D("15"), True), ("S2", 2, D("10"), False)])
        self.assertEqual(inc.importe_con_nivel(renglones), c.consumo_tope_total)

    def test_el_tope_que_deja_el_qr_respeta_el_orden_por_precio(self) -> None:
        # $700 de tope: QR $1,000 (no gasta), luego pants $600 (cabe), luego
        # playera $200 (ya no cabe: quedan $100).
        c = calcular(venta([linea(1, "1000"), linea(2, "200", "Oficial"), linea(3, "600", "Oficial")], qr="15",
                           **self._empleada("10", "700")))
        lineas = por_sku(c)
        self.assertEqual(lineas["S1"].consumo_tope, D("0.00"))
        self.assertEqual((lineas["S3"].piezas_con_nivel, lineas["S3"].consumo_tope), (1, D("600.00")))
        self.assertEqual((lineas["S2"].piezas_al_base, lineas["S2"].consumo_tope), (1, D("0.00")))
        self.assertIn(M.TOPE_MES_AGOTADO, lineas["S2"].motivos)

    def test_qr_igual_al_nivel_cobra_lo_mismo_y_no_gasta_tope(self) -> None:
        # 10 contra 10: con el nivel o con el QR la pieza paga lo mismo, así que
        # no gasta el tope (revisión 19/11): sin tope la gana el QR, al mismo %.
        c = calcular(venta([linea(1, "1000")], qr="10", **self._empleada("10")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.pct, l.descuento.fuente, l.descuento.importe), (D("10"), FUENTE_QR, D("100.00")))
        self.assertEqual((l.consumo_tope, l.piezas_con_nivel), (D("0.00"), 0))
        self.assertIn(M.QR_NO_GASTA_TOPE, l.motivos)
        self.assertNotIn(M.EMPLEADA_NIVEL, l.motivos)
        self.assertNotIn(M.TOPE_MES_AGOTADO, l.motivos)
        sin_qr = calcular(venta([linea(1, "1000")], **self._empleada("10")))
        self.assertEqual(c.total, sin_qr.total)                  # cobra lo mismo
        self.assertEqual(sin_qr.consumo_tope_total, D("1000.00"))  # sin QR sí gasta
        self.assertEqual(c.consumo_tope_total, D("0.00"))

    def test_empate_qr_nivel_no_hace_pagar_mas_a_la_de_nivel_mayor(self) -> None:
        # Hallazgo de la revisión (19/11): tope de $600, QR 15 %, sudadera $600
        # y pants oficial $500. Con nivel 15 (empate) la sudadera se comía el
        # tope y el pants quedaba al 5 % ($985); con nivel 10 pagaba $960.
        carrito = [linea(1, "600"), linea(2, "500", "Oficial")]
        n15 = calcular(venta(carrito, qr="15", **self._empleada("15", "600")))
        n10 = calcular(venta(carrito, qr="15", **self._empleada("10", "600")))
        for c in (n15, n10):
            lineas = por_sku(c)
            self.assertEqual((lineas["S1"].descuento.fuente, lineas["S1"].consumo_tope), (FUENTE_QR, D("0.00")))
            self.assertEqual((lineas["S2"].piezas_con_nivel, lineas["S2"].descuento.pct), (1, D("10")))
            self.assertEqual((c.total, c.consumo_tope_total), (D("960.00"), D("500.00")))
        self.assertLessEqual(n15.total, n10.total)

    def test_triple_empate_con_mayoreo_sigue_a3(self) -> None:
        # Mayoreo 10, nivel 10, QR 10: gana el mayoreo (empate) y, con A3, la
        # pieza que cabe sí gasta el tope.
        mayorista = ClienteCtx(id=9, programa_clave="mayorista", tasa_monedero=None, pct_mayoreo=D("10"), activo=True)
        c = calcular(venta([linea(1, "1000")], qr="10", cliente=mayorista, modalidad_mayorista="descuento",
                           **self._empleada("10", "5000")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.fuente, l.consumo_tope), ("mayoreo", D("1000.00")))
        self.assertIn(M.TOPE_CONSUMIDO_CON_MAYOREO, l.motivos)
        self.assertNotIn(M.QR_NO_GASTA_TOPE, l.motivos)

    def test_sin_tope_que_alcance_el_qr_sigue_ganando_y_no_dice_agotado(self) -> None:
        c = calcular(venta([linea(1, "1000")], qr="15", **self._empleada("10", "0")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.fuente, l.descuento.importe, l.consumo_tope), (FUENTE_QR, D("150.00"), D("0.00")))
        self.assertNotIn(M.TOPE_MES_AGOTADO, l.motivos)

    def test_el_mayoreo_sigue_gastando_tope_a3(self) -> None:
        mayorista = ClienteCtx(id=9, programa_clave="mayorista", tasa_monedero=None, pct_mayoreo=D("15"), activo=True)
        c = calcular(venta([linea(1, "200")], qr="10", cliente=mayorista, modalidad_mayorista="descuento",
                           **self._empleada("10", "300")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.fuente, l.descuento.importe), ("mayoreo", D("30.00")))
        self.assertEqual(l.consumo_tope, D("200.00"))
        self.assertIn(M.TOPE_CONSUMIDO_CON_MAYOREO, l.motivos)
        self.assertNotIn(M.QR_NO_GASTA_TOPE, l.motivos)

    def test_qr_que_le_gana_al_mayoreo_y_al_nivel_no_gasta_tope(self) -> None:
        mayorista = ClienteCtx(id=9, programa_clave="mayorista", tasa_monedero=None, pct_mayoreo=D("10"), activo=True)
        c = calcular(venta([linea(1, "1000")], qr="15", cliente=mayorista, modalidad_mayorista="descuento",
                           **self._empleada("10", "5000")))
        l = c.lineas[0]
        self.assertEqual((l.descuento.fuente, l.consumo_tope), (FUENTE_QR, D("0.00")))
        self.assertIn(M.QR_NO_GASTA_TOPE, l.motivos)
        self.assertNotIn(M.TOPE_CONSUMIDO_CON_MAYOREO, l.motivos)

    def test_el_servidor_acepta_y_su_consumo_coincide_con_el_del_kiosko(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        from pos_uniformes.services import beneficios_servidor as srv
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        e = venta([linea(1, "1000"), linea(2, "500", "Oficial", cantidad=2)], qr="15",
                  **self._empleada("10", "1000"))
        kiosko = calcular(e)
        foto = fotografia(e, kiosko)
        self.assertEqual(foto["version_reglas"], "2026-12-01")
        estado = inc.EstadoCompradora(codigo="VEND-2", nombre="", porcentaje=D("10"), tope=D("1000"), usado=D("0"))
        sesion = SimpleNamespace(scalar=lambda _c: date(2026, 11, 20))
        with patch.object(inc, "estado_compradora", return_value=estado):
            nueva, dif = srv.recalcular(sesion, foto)
        self.assertEqual(dif, {})
        self.assertEqual(nueva["servidor"]["diferencias"], {})
        self.assertEqual(nueva["servidor"]["calculo"]["consumo_tope_total"], str(kiosko.consumo_tope_total))
        self.assertEqual(kiosko.consumo_tope_total, D("1000.00"))


class LibretaConQrDeEmpleadaTests(unittest.TestCase):
    """Revisión del 19/11: el renglón con QR de una venta de empleada se anota
    con el % que se cobró (no con el base) y con `qr_sin_tope`, para que el
    cambio de prenda y lo ahorrado cuadren sin que gaste el tope."""

    @staticmethod
    def _empleada(nivel="10", restante="5000"):
        return {"descuento_empleada": True,
                "compradora": CompradoraCtx(codigo="VEND-2", pct_nivel=D(nivel), restante_tope=D(restante))}

    @staticmethod
    def _items(*filas):
        return [{"sku": f"S{n}", "nombre": f"Pieza {n}", "talla": "M", "precio": precio, "cantidad": cantidad,
                 bc.LLAVE_UID: uid(n)} for n, precio, cantidad in filas]

    def test_cambio_y_ahorro_cuadran_con_lo_cobrado(self) -> None:
        from types import SimpleNamespace

        from pos_uniformes.services import cambio_service as cs
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        c = calcular(venta([linea(1, "1000"), linea(2, "1000", "Oficial")], qr="15", **self._empleada("10")))
        self.assertEqual(c.total, D("1750.00"))
        renglones = bc.detalle_por_renglon(self._items((1, "1000", 1), (2, "1000", 1)), c)
        self.assertEqual([(r["sku"], D(str(r["desc_empleada_pct"])), bool(r.get(inc.LLAVE_QR_SIN_TOPE)))
                          for r in renglones], [("S1", D("15"), True), ("S2", D("10"), False)])
        # El tope usado: solo el uniforme.
        self.assertEqual(inc.importe_con_nivel(renglones), D("1000.00"))
        self.assertEqual(inc.importe_con_nivel(renglones), c.consumo_tope_total)
        # Lo ahorrado: $150 del QR + $100 del nivel.
        self.assertEqual(inc.ahorro_de(renglones), D("250.00"))
        # El cambio: cada pieza vale lo que se pagó por ella.
        venta_guardada = SimpleNamespace(detalle=[{**r, "precio": str(r["precio"])} for r in renglones],
                                         monto_total=c.total, descuento_programa=None)
        valores = [v.quantize(D("0.01")) for v in cs.valores_por_pieza(venta_guardada)]
        self.assertEqual(valores, [D("850.00"), D("900.00")])

    def test_qr_y_tope_parcial_parte_el_renglon(self) -> None:
        # Nivel 15 y QR 10 (gana el nivel), tope para una pieza de dos: la que
        # cabe va al 15 % y gasta tope; la otra se cobra con el QR (10 %, le
        # gana al base) y no gasta.
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        c = calcular(venta([linea(1, "500", cantidad=2)], qr="10", **self._empleada("15", "500")))
        l = c.lineas[0]
        self.assertEqual((l.piezas_con_nivel, l.consumo_tope), (1, D("500.00")))
        self.assertEqual(l.descuento.importe, D("125.00"))   # 75 + 50
        renglones = bc.detalle_por_renglon(self._items((1, "500", 2)), c)
        self.assertEqual([(r["cantidad"], D(str(r["desc_empleada_pct"])), bool(r.get(inc.LLAVE_QR_SIN_TOPE)))
                          for r in renglones], [(1, D("15"), False), (1, D("10"), True)])
        self.assertEqual(inc.importe_con_nivel(renglones), c.consumo_tope_total)
        self.assertEqual(inc.ahorro_de(renglones), D("125.00"))

    def test_sin_qr_las_piezas_fuera_del_tope_siguen_con_el_base(self) -> None:
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        c = calcular(venta([linea(1, "500", cantidad=2)], **self._empleada("15", "500")))
        renglones = bc.detalle_por_renglon(self._items((1, "500", 2)), c)
        self.assertEqual([(r["cantidad"], D(str(r["desc_empleada_pct"]))) for r in renglones],
                         [(1, D("15")), (1, D("5"))])
        self.assertTrue(all(inc.LLAVE_QR_SIN_TOPE not in r for r in renglones))

    def test_la_marca_vieja_del_carrito_no_se_arrastra(self) -> None:
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        c = calcular(venta([linea(1, "1000", "Oficial")], **self._empleada("10")))
        items = [{**self._items((1, "1000", 1))[0], inc.LLAVE_QR_SIN_TOPE: True}]
        renglon = bc.detalle_por_renglon(items, c)[0]
        self.assertNotIn(inc.LLAVE_QR_SIN_TOPE, renglon)
        self.assertEqual(inc.importe_con_nivel([renglon]), D("1000.00"))

    def test_la_llave_es_la_misma_en_carrito_e_incentivo(self) -> None:
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc

        self.assertEqual(bc.LLAVE_QR_SIN_TOPE, inc.LLAVE_QR_SIN_TOPE)

    def test_el_kiosko_pasa_la_marca_a_la_libreta(self) -> None:
        from pos_uniformes.services.nomina import incentivo_empleada_service as inc
        from pos_uniformes.ui.helpers.quick_sale_compradora_helper import CompradoraEmpleadaMixin

        w = CompradoraEmpleadaMixin()
        w._discount_active = True
        self.assertEqual(w._marca_pct_empleada({inc.LLAVE_PCT: D("15"), inc.LLAVE_QR_SIN_TOPE: True}),
                         {inc.LLAVE_PCT: "15", inc.LLAVE_QR_SIN_TOPE: True})
        self.assertEqual(w._marca_pct_empleada({inc.LLAVE_PCT: D("10")}), {inc.LLAVE_PCT: "10"})


class MonederoTests(unittest.TestCase):
    def test_las_lineas_con_qr_no_abonan(self) -> None:
        c = calcular(venta([linea(1, "400"), linea(2, "200", "Oficial")], qr="10", cliente=CLUB))
        lineas = por_sku(c)
        self.assertEqual(lineas["S1"].base_monedero, D("0.00"))
        self.assertIn(M.QR_SIN_MONEDERO, lineas["S1"].motivos)
        self.assertEqual(lineas["S2"].base_monedero, D("200.00"))
        self.assertEqual(c.monedero.base, D("200.00"))
        self.assertEqual(c.monedero.abono, D("10.00"))

    def test_sin_qr_la_misma_venta_si_abona_todo(self) -> None:
        c = calcular(venta([linea(1, "400"), linea(2, "200", "Oficial")], cliente=CLUB))
        self.assertEqual(c.monedero.base, D("600.00"))

    def test_qr_que_no_aplico_no_quita_monedero(self) -> None:
        c = calcular(venta([linea(1, "400")], qr="10", cliente=CLUB,
                           fecha_venta=datetime(2027, 2, 1, 18, tzinfo=timezone.utc)))
        self.assertEqual(c.monedero.base, D("400.00"))


class MinimoDel15Tests(unittest.TestCase):
    def test_con_600_aplica_15(self) -> None:
        c = calcular(venta([linea(1, "300", cantidad=2)], qr="15"))
        self.assertEqual(c.descuento_qr.pct, D("15"))
        self.assertEqual(c.descuento_total, D("90.00"))
        self.assertIsNone(c.descuento_qr.motivo)

    def test_bajo_600_baja_a_10_con_motivo(self) -> None:
        # $599 de ropa normal; el uniforme no cuenta para el mínimo.
        c = calcular(venta([linea(1, "599"), linea(2, "500", "Oficial")], qr="15"))
        self.assertEqual(c.descuento_qr.pct_pedido, D("15"))
        self.assertEqual(c.descuento_qr.pct, D("10"))
        self.assertEqual(c.descuento_qr.motivo, M.QR_15_A_10)
        self.assertIn(M.QR_15_A_10, c.motivos_ticket)
        self.assertEqual(c.descuento_total, D("59.90"))

    def test_la_rebaja_no_cuenta_para_el_minimo(self) -> None:
        c = calcular(venta([linea(1, "500"), linea(2, "300", rebaja=Rebaja("liquidacion", D("150")))], qr="15"))
        self.assertEqual(c.descuento_qr.base_elegible, D("500.00"))
        self.assertEqual(c.descuento_qr.pct, D("10"))


class VencidoYSinConexionTests(unittest.TestCase):
    def test_el_6_de_enero_aun_aplica(self) -> None:
        local = datetime(2027, 1, 6, 23, 0).astimezone()
        c = calcular(venta([linea(1, "400")], qr="10", fecha_venta=local))
        self.assertEqual(c.descuento_total, D("40.00"))

    def test_vencido_no_aplica_aunque_venga_en_la_entrada(self) -> None:
        local = datetime(2027, 1, 7, 0, 5).astimezone()
        c = calcular(venta([linea(1, "400")], qr="10", fecha_venta=local))
        self.assertEqual(c.descuento_total, D("0.00"))
        self.assertEqual(c.descuento_qr.pct, D("0"))
        self.assertIn(M.QR_VENCIDO, c.motivos_ticket)

    def test_sin_conexion_no_aplica(self) -> None:
        c = calcular(venta([linea(1, "400")], qr="10", origen_calculo=ORIGEN_KIOSKO_SIN_CONEXION))
        self.assertEqual(c.descuento_total, D("0.00"))
        self.assertIn(M.QR_SIN_CONEXION, c.motivos_ticket)


class ServidorTests(unittest.TestCase):
    def _foto(self, **kw):
        e = venta([linea(1, "400"), linea(2, "350", "Temporada"), linea(3, "180", "Oficial")], cliente=CLUB, **kw)
        return fotografia(e, calcular(e))

    def test_el_servidor_recalcula_igual(self) -> None:
        for pct in ("5", "10", "15"):
            foto = self._foto(qr=pct)
            entrada = entrada_desde_plano(foto["entrada"])
            self.assertEqual(entrada.descuento_qr_pct, D(pct))
            otra = calcular(entrada)
            self.assertEqual(diferencias(foto["calculo"], otra), {}, pct)
            self.assertEqual(_plano(otra), foto["calculo"])

    def test_fotografia_de_antes_sin_el_campo(self) -> None:
        foto = self._foto()
        del foto["entrada"]["descuento_qr_pct"]
        for campo in ("qr_categorias", "qr_minimo_15", "qr_vence"):
            del foto["entrada"]["reglas"][campo]
        entrada = entrada_desde_plano(foto["entrada"])
        self.assertIsNone(entrada.descuento_qr_pct)
        self.assertEqual(diferencias(foto["calculo"], calcular(entrada)), {})

    def test_un_kiosko_no_alarga_el_vencimiento(self) -> None:
        foto = self._foto(qr="10")
        foto["entrada"]["reglas"]["qr_vence"] = "2030-01-01"
        foto["entrada"]["fecha_venta"] = datetime(2027, 3, 1, 18, tzinfo=timezone.utc).isoformat()
        c = calcular(entrada_desde_plano(foto["entrada"]))
        self.assertEqual(c.descuento_qr.pct, D("0"))

    def test_el_servidor_usa_su_fecha_no_la_del_kiosko(self) -> None:
        """Revisión 2026-11-16: un kiosko con el reloj atrasado no alarga el
        descuento; el recálculo usa la fecha de la base."""
        from types import SimpleNamespace

        from pos_uniformes.services import beneficios_servidor as srv

        e = venta([linea(1, "400"), linea(3, "180", "Oficial")], qr="10")   # el kiosko cree que es 20/nov
        foto = fotografia(e, calcular(e))
        pasado = SimpleNamespace(scalar=lambda _c: date(2027, 1, 7))
        self.assertIsNone(srv.refrescar(pasado, entrada_desde_plano(foto["entrada"])).descuento_qr_pct)
        nueva, dif = srv.recalcular(pasado, foto)
        self.assertEqual(dif["total"], ("540.00", "580.00"))
        # Dentro de la temporada (o sin poder leer la fecha) el QR se queda.
        vigente = SimpleNamespace(scalar=lambda _c: date(2026, 11, 20))
        self.assertEqual(srv.recalcular(vigente, foto)[1], {})

        def _falla(_c):
            raise RuntimeError("sin base")

        self.assertEqual(srv.recalcular(SimpleNamespace(scalar=_falla), foto)[1], {})

    def test_desde_el_carrito(self) -> None:
        items = [{"sku": "SC1", "nombre": "Sudadera", "talla": "M", "precio": D("400"), "cantidad": 1,
                  "categoria": "Ropa casual"}]
        e = bc.entrada_desde_carrito(items, fecha_venta=AHORA, descuento_qr_pct="10")
        self.assertEqual(e.descuento_qr_pct, D("10"))
        self.assertEqual(calcular(e).descuento_total, D("40.00"))
        self.assertIsNone(bc.entrada_desde_carrito(items, fecha_venta=AHORA).descuento_qr_pct)


if __name__ == "__main__":
    unittest.main()
