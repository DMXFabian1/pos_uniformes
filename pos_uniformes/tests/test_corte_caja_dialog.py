"""Corte de caja: ticket y texto de estado (funciones puras del diálogo)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services.cortes.corte_caja_service import EstadoCaja, ResumenPeriodo
from pos_uniformes.ui.dialogs.corte_caja_dialog import texto_estado_caja, texto_previa_corte_encargado, texto_ticket_corte, texto_ticket_corte_encargado


def _corte(**extra):
    base = dict(
        periodo_label="07/09 20:30 → 08/09 21:00",
        creado_por="ENC-1",
        operaciones=12,
        reactivo_inicial=Decimal("11160.00"),
        retiros_pagos=Decimal("1390.00"),
        otros_retiros=Decimal("0.00"),
        monto_final=Decimal("13000.00"),
        reactivo_final=Decimal("11160.00"),
        nota="",
    )
    base.update(extra)
    return SimpleNamespace(**base)


class TicketCorteTests(unittest.TestCase):
    def test_ticket_trae_fondo_pagos_y_retiro(self) -> None:
        texto = texto_ticket_corte(_corte(), [SimpleNamespace(employee_name="Ana", employee_code="VEND-2", operaciones=7, comisiones=30)])
        self.assertIn("CORTE DE CAJA", texto)
        self.assertIn("Reactivo en caja:", texto)
        self.assertIn("$11,160.00", texto)       # reactivo, primera línea
        self.assertIn("-$1,390.00", texto)       # pagos como resta
        self.assertIn("SACAR DE LA VENTA:", texto)
        self.assertIn("$1,840.00", texto)        # 13000 - 11160
        self.assertIn("Ana", texto)
        self.assertIn("30 com.", texto)
        self.assertNotIn("esperado", texto.lower())  # nunca imprime esperado/diferencia
        for viejo in ("EN CAJA", "Se retira", "Se queda"):
            self.assertNotIn(viejo, texto)  # formato simple (Daniel 2026-09-09)

    def test_con_ajuste_no_delata_la_suma(self) -> None:
        # Cifra del dueño ≠ real: fuera VENTA, reactivo inicial y pagos (la suma delataría el ajuste).
        from datetime import datetime as _dt

        corte = _corte(creado_por="VEND-1", monto_final=Decimal("19311.00"), monto_esperado=Decimal("20311.00"), retiros_pagos=Decimal("1590.00"), hasta=_dt(2026, 9, 9, 14, 22), desde=_dt(2026, 9, 8, 18, 15))
        pago = SimpleNamespace(employee_name="Fanny Ortiz", employee_code="VEND-7", total=Decimal("1590.00"), sueldo_base=Decimal("1300.00"), comisiones=145, tarifa_comision=Decimal("2.00"), monto_comisiones=Decimal("290.00"), faltas=0, descuento_faltas=Decimal("0"), dias_trabajados=None)
        texto = texto_ticket_corte(corte, pagos=[pago], venta_efectivo=Decimal("10741.00"))
        # La venta impresa es la que cuadra con su cifra: 19311 − 11160 + 1590 = 9,741 (no la real 10,741).
        self.assertIn("$9,741.00", texto)
        self.assertIn("SACAR DE LA VENTA:", texto)
        self.assertIn("$8,151.00", texto)  # 19311 − 11160
        self.assertIn("PAGAR A FANNY:", texto)
        for delator in ("10,741", "20,311", "19,311", "esperado", "EN CAJA"):
            self.assertNotIn(delator, texto)
        # Sin ajuste: venta real.
        completo = texto_ticket_corte(_corte(creado_por="VEND-1", monto_final=Decimal("20311.00"), monto_esperado=Decimal("20311.00"), retiros_pagos=Decimal("1590.00"), hasta=_dt(2026, 9, 9, 14, 22), desde=_dt(2026, 9, 8, 18, 15)), venta_efectivo=Decimal("10741.00"))
        self.assertIn("$10,741.00", completo)
        self.assertIn("Reactivo en caja:", completo)

    def test_tarjeta_informativa_en_ticket_del_dueno(self) -> None:
        # Lo que LLEGA por la terminal manda (Daniel 2026-09-14); lo cobrado va en chico.
        texto = texto_ticket_corte(_corte(), venta_efectivo=Decimal("10741.00"), tarjeta=Decimal("705.00"), tarjeta_ops=2, tarjeta_neto=Decimal("673.50"))
        self.assertIn("Venta en efectivo:", texto)
        self.assertIn("Tarjeta, llega (2):", texto)
        self.assertIn("$673.50", texto)
        self.assertNotIn("cobrado", texto)   # Daniel: sin esa leyenda en el papel
        self.assertIn("VENTA TOTAL:", texto)
        self.assertIn("$11,414.50", texto)   # efectivo + lo que llega
        self.assertNotIn("Tarjeta", texto_ticket_corte(_corte(), venta_efectivo=Decimal("1"), tarjeta=Decimal("0")))
        # Sin el neto exacto, lo calcula con la comisión de la terminal.
        aprox = texto_ticket_corte(_corte(), venta_efectivo=Decimal("10741.00"), tarjeta=Decimal("705.00"), tarjeta_ops=2)
        self.assertIn("Tarjeta, llega (2):", aprox)
        self.assertNotIn("$705.00 │", aprox)   # el bruto ya no va en la columna grande

    def test_ocultar_tarjeta_deja_el_resto_del_ticket_igual(self) -> None:
        """La casilla del dueño solo quita esa línea del papel."""
        con = texto_ticket_corte(_corte(), venta_efectivo=Decimal("10741.00"), tarjeta=Decimal("705.00"), tarjeta_ops=2)
        sin = texto_ticket_corte(_corte(), venta_efectivo=Decimal("10741.00"), tarjeta=None, tarjeta_ops=None)
        self.assertNotIn("Tarjeta", sin)
        self.assertNotIn("705", sin)
        self.assertIn("Venta en efectivo:", sin)
        # Lo único que cambia son las líneas de tarjeta (llega · VENTA TOTAL · nota).
        quitadas = [l for l in con.splitlines() if l not in sin.splitlines()]
        self.assertEqual(len(quitadas), 3)
        self.assertIn("Tarjeta, llega", quitadas[0])
        self.assertIn("VENTA TOTAL", quitadas[1])

    def test_sin_pagos_no_imprime_la_linea(self) -> None:
        texto = texto_ticket_corte(_corte(retiros_pagos=Decimal("0.00")))
        self.assertNotIn("Pago a", texto)


class ContadoDesdeVentaTests(unittest.TestCase):
    """El corte del dueño pregunta por la VENTA; el cajón se calcula (2026-09-10)."""

    def _estado(self, pagos="1390.00", retiros="0.00"):
        return EstadoCaja(
            desde=datetime(2026, 9, 9, 18, 10), hasta=datetime(2026, 9, 10, 12, 24),
            reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(10, 19, Decimal("3547"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("3547.00")),
            pagos=Decimal(pagos), retiros=Decimal(retiros),
        )

    def test_venta_registrada_da_el_esperado(self) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import contado_desde_venta

        estado = self._estado(pagos="0.00")
        self.assertEqual(contado_desde_venta(estado, Decimal("3547"), Decimal("0")), estado.esperado)
        self.assertEqual(contado_desde_venta(estado, Decimal("3547"), Decimal("0")), Decimal("14707.00"))

    def test_declarar_menos_venta_deja_menos_en_el_cajon(self) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import contado_desde_venta

        estado = self._estado(pagos="0.00")
        self.assertEqual(contado_desde_venta(estado, Decimal("547"), Decimal("0")), Decimal("11707.00"))

    def test_resta_pagos_retiros_y_otros(self) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import contado_desde_venta

        estado = self._estado(pagos="1390.00", retiros="500.00")
        self.assertEqual(contado_desde_venta(estado, Decimal("3547"), Decimal("200")), Decimal("12617.00"))

    def test_nunca_negativo(self) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import contado_desde_venta

        estado = self._estado(pagos="20000.00")
        self.assertEqual(contado_desde_venta(estado, Decimal("0"), Decimal("0")), Decimal("0.00"))


class TicketLegacyTests(unittest.TestCase):
    def test_sin_reactivo_no_imprime_esos_renglones(self) -> None:
        texto = texto_ticket_corte(_corte(reactivo_inicial=Decimal("0"), reactivo_final=Decimal("0"), retiros_pagos=Decimal("0"), monto_final=Decimal("22300.00")))
        self.assertIn("$22,300.00", texto)
        self.assertIn("Total del dia:", texto)
        self.assertNotIn("Reactivo", texto)
        self.assertNotIn("SACAR", texto)


class TextoEstadoTests(unittest.TestCase):
    def test_texto_estado(self) -> None:
        estado = EstadoCaja(
            desde=datetime(2026, 9, 7, 20, 30),
            hasta=datetime(2026, 9, 8, 21, 0),
            reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(12, 20, Decimal("3000"), Decimal("500"), Decimal("0"), Decimal("700.00"), Decimal("2800.00")),
            pagos=Decimal("1390.00"),
        )
        texto = texto_estado_caja(estado)
        self.assertIn("del 07/09 20:30 al 08/09 21:00", texto)
        self.assertIn("$11,160.00", texto)
        self.assertIn("$2,800.00", texto)
        self.assertIn("tarjeta", texto.lower())
        self.assertIn("-$1,390.00", texto)
        self.assertIn("VENTA EN EFECTIVO: $2,800.00", texto)
        self.assertIn("En el cajón debe haber: $12,570.00", texto)


if __name__ == "__main__":
    unittest.main()


class TicketPagarHoyTests(unittest.TestCase):
    def test_seccion_pagar_hoy_y_venta(self) -> None:
        pagos = [
            SimpleNamespace(employee_name="Evelyn Ramírez", employee_code="VEND-2", total=Decimal("1191.33"), comisiones=54, faltas=1,
                            sueldo_base=Decimal("1300.00"), tarifa_comision=Decimal("2.00"), monto_comisiones=Decimal("108.00"), descuento_faltas=Decimal("216.67")),
            SimpleNamespace(employee_name="Cristal", employee_code="VEND-3", total=Decimal("1320.00"), comisiones=10, faltas=0,
                            sueldo_base=Decimal("1300.00"), tarifa_comision=Decimal("2.00"), monto_comisiones=Decimal("20.00"), descuento_faltas=Decimal("0.00")),
        ]
        texto = texto_ticket_corte(_corte(retiros_pagos=Decimal("2511.33")), pagos=pagos, venta_efectivo=Decimal("6660.00"))
        self.assertIn("Venta en efectivo:", texto)
        self.assertIn("$6,660.00", texto)
        self.assertIn("PAGOS A EMPLEADAS", texto)
        self.assertIn("PAGAR A EVELYN:", texto)
        self.assertIn("$1,191.33", texto)
        self.assertIn("54 comisiones x $2:", texto)
        self.assertIn("1 falta(s):", texto)
        self.assertIn("-$216.67", texto)
        self.assertIn("TOTAL PAGOS:", texto)
        self.assertNotIn("Prestamo:", texto)                 # sin préstamo, sin línea
        self.assertIn("$2,511.33", texto)

    def test_el_prestamo_descontado_sale_en_el_ticket(self) -> None:
        """Stayce, 2026-10-18: 1300 + 166 − 30 = 1436; el −30 no se imprimía."""
        pagos = [SimpleNamespace(employee_name="Stayce Chavarria", employee_code="VEND-4", total=Decimal("1436.00"), comisiones=83, faltas=0,
                                 sueldo_base=Decimal("1300.00"), tarifa_comision=Decimal("2.00"), monto_comisiones=Decimal("166.00"),
                                 descuento_faltas=Decimal("0.00"), descuento_prestamos=Decimal("30.00"))]
        texto = texto_ticket_corte(_corte(retiros_pagos=Decimal("1436.00")), pagos=pagos, venta_efectivo=Decimal("6660.00"))
        self.assertIn("Prestamo:", texto)
        self.assertIn("-$30.00", texto)

    def test_previa_encargado(self) -> None:
        estado = EstadoCaja(
            desde=None, hasta=datetime(2026, 9, 9, 20, 20), reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(19, 27, Decimal("6660"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("6660.00")),
            pagos=Decimal("0.00"),
        )
        avisos = [SimpleNamespace(employee_name="Evelyn Ramírez", total_estimado=Decimal("1191.33"))]
        texto = texto_previa_corte_encargado(estado, avisos)
        self.assertEqual(texto.split("\n")[0], "VENTA: $6,660.00")
        self.assertIn("Evelyn  $1,191.33", texto)
        self.assertIn("SE RETIRA: $5,468.67", texto)
        self.assertIn("Se queda de fondo: $11,160.00", texto)


class TicketEncargadoTests(unittest.TestCase):
    def test_solo_vendido_pagar_y_sacar(self) -> None:
        corte = _corte(monto_final=Decimal("16628.67"), retiros_pagos=Decimal("1191.33"))
        pagos = [SimpleNamespace(
            employee_name="Evelyn Ramírez", employee_code="VEND-2", total=Decimal("1191.33"),
            sueldo_base=Decimal("1300.00"), comisiones=54, tarifa_comision=Decimal("2.00"),
            monto_comisiones=Decimal("108.00"), faltas=1, descuento_faltas=Decimal("216.67"),
        )]
        texto = texto_ticket_corte_encargado(corte, Decimal("6660.00"), pagos)
        self.assertIn("Sueldo:", texto)
        self.assertIn("$1,300.00", texto)
        self.assertIn("54 comisiones x $2:", texto)
        self.assertIn("+$108.00", texto)
        self.assertIn("1 falta(s):", texto)
        self.assertIn("-$216.67", texto)
        self.assertIn("Venta en efectivo:", texto)
        self.assertIn("$6,660.00", texto)
        self.assertIn("PAGAR A EVELYN:", texto)
        self.assertIn("$1,191.33", texto)
        # La cuenta se ve: venta − pago = sacar
        self.assertIn("Pago a Evelyn:", texto)
        self.assertIn("-$1,191.33", texto)
        self.assertIn("SACAR DE LA VENTA:", texto)
        self.assertIn("$5,468.67", texto)
        self.assertIn("El reactivo de la caja se queda igual.", texto)
        self.assertNotIn("tarjeta", texto)  # sin tarjeta no se menciona
        self.assertIn("Reactivo en caja:", texto)  # primera línea (Daniel 2026-09-09)
        for prohibido in ("EN CAJA", "Fondo inicial", "Operaciones", "Se retira"):
            self.assertNotIn(prohibido, texto)

    def test_ya_pagado_en_el_periodo_se_ve_y_se_resta(self) -> None:
        # Caso real 2026-09-09: Fanny cobró a las 14:22 y el corte de las 14:45 decía
        # "no se paga a nadie" pero restaba $1,590 en silencio.
        from datetime import datetime as _dt

        corte = _corte(monto_final=Decimal("20596.00"), retiros_pagos=Decimal("1590"))
        fanny = SimpleNamespace(employee_name="Fanny Ortiz", employee_code="VEND-7", total=Decimal("1590.00"), sueldo_base=Decimal("1300.00"),
                                comisiones=145, tarifa_comision=Decimal("2.00"), monto_comisiones=Decimal("290.00"), faltas=0,
                                descuento_faltas=Decimal("0"), dias_trabajados=None, created_at=_dt(2026, 9, 9, 14, 22))
        texto = texto_ticket_corte_encargado(corte, Decimal("11026.00"), [], ya_pagados=[fanny])
        self.assertNotIn("Hoy no se paga a nadie.", texto)
        self.assertIn("YA PAGADO A FANNY:", texto)
        self.assertIn("(se le pago a las 14:22)", texto)
        self.assertIn("Pago a Fanny:", texto)
        self.assertIn("-$1,590.00", texto)
        self.assertIn("$9,436.00", texto)

    def test_con_tarjeta_va_aparte(self) -> None:
        corte = _corte(monto_final=Decimal("21901.00"), retiros_pagos=Decimal("0"))
        texto = texto_ticket_corte_encargado(corte, Decimal("10741.00"), [], tarjeta=Decimal("705.00"), tarjeta_ops=2)
        self.assertIn("Venta en efectivo:", texto)
        self.assertIn("$10,741.00", texto)
        self.assertIn("Tarjeta, llega (2):", texto)
        self.assertNotIn("cobrado", texto)
        self.assertIn("no esta en el cajon", texto)
        self.assertIn("Hoy no se paga a nadie.", texto)
        self.assertIn("SACAR DE LA VENTA:", texto)
        self.assertIn("VENTA TOTAL:", texto)
        self.assertIn("$11,414.50", texto)  # efectivo + lo que llega (705 − 4.5% redondeado)

    def test_sin_pagos_y_fondo_que_baja(self) -> None:
        corte = _corte(monto_final=Decimal("10356.00"), reactivo_final=Decimal("10356.00"))
        texto = texto_ticket_corte_encargado(corte, Decimal("500.00"), [])
        self.assertIn("Hoy no se paga a nadie.", texto)
        self.assertIn("SACAR DE LA VENTA:", texto)
        self.assertIn("$0.00", texto)
        self.assertIn("Se tomo del reactivo.", texto)
        self.assertIn("Reactivo que queda:", texto)


class NadaSeCortaEnElTicketTests(unittest.TestCase):
    """2026-11-07, Daniel: «le presté 300 a Katherine, sale préstamo entre
    paréntesis el nombre y no se alcanza a ver completo». El motivo del retiro
    se recortaba a 14 letras para que cupiera el importe."""

    def _ticket(self, retiros):
        from decimal import Decimal
        from types import SimpleNamespace

        from pos_uniformes.ui.dialogs.corte_caja_dialog import texto_ticket_corte_encargado

        corte = SimpleNamespace(monto_final=Decimal("13000"), reactivo_final=Decimal("10360"), reactivo_inicial=Decimal("10360"),
                                periodo_label="hoy", created_at=None, nota="", creado_por="VEND-1")
        return texto_ticket_corte_encargado(corte, Decimal("3889"), [], [], retiros=retiros)

    def test_el_prestamo_sale_con_el_nombre_completo(self) -> None:
        from decimal import Decimal
        from types import SimpleNamespace

        texto = self._ticket([SimpleNamespace(motivo="Préstamo a Katherine Posada", monto=Decimal("300"))])
        self.assertIn("Gasto (Préstamo a Katherine", texto)       # se parte, no se recorta
        self.assertIn("Posada):", texto)
        self.assertNotIn("Préstamo a Kat)", texto)
        self.assertIn("-$300.00", texto)
        # Y ningún renglón se pasa del ancho del papel.
        for linea in texto.splitlines():
            self.assertLessEqual(len(linea), 38, linea)

    def test_un_motivo_corto_sigue_en_un_solo_renglon(self) -> None:
        from decimal import Decimal
        from types import SimpleNamespace

        texto = self._ticket([SimpleNamespace(motivo="Renta", monto=Decimal("1500"))])
        self.assertIn("│ Gasto (Renta):          -$1,500.00 │", texto)

    def test_el_importe_queda_a_la_derecha_aunque_la_etiqueta_se_parta(self) -> None:
        from pos_uniformes.ui.dialogs.corte_caja_dialog import _fila_que_cabe

        lines: list[str] = []
        _fila_que_cabe(lines, "Gasto (Préstamo a María Fernanda Gutiérrez):", "-$300.00")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].rstrip(" │").endswith("-$300.00"))
        self.assertTrue(all(len(l) == 38 for l in lines), lines)


class ElCorteEnPapelTests(unittest.TestCase):
    """2026-11-07, Daniel: SACAR DE LA VENTA en grande, «Venta en efectivo» una
    sola vez, y la nota del corte en el ticket simple."""

    def _ticket(self, *, nota="", tarjeta=None, pagos=()):
        from decimal import Decimal
        from types import SimpleNamespace

        from pos_uniformes.ui.dialogs.corte_caja_dialog import texto_ticket_corte_encargado

        corte = SimpleNamespace(monto_final=Decimal("13000"), reactivo_final=Decimal("10360"), reactivo_inicial=Decimal("10360"),
                                periodo_label="hoy", created_at=None, nota=nota, creado_por="VEND-1")
        return texto_ticket_corte_encargado(corte, Decimal("3889"), list(pagos), [], tarjeta=tarjeta, tarjeta_ops=1 if tarjeta else None)

    def test_venta_en_efectivo_una_sola_vez_sin_tarjeta(self) -> None:
        from decimal import Decimal
        from types import SimpleNamespace

        pago = SimpleNamespace(employee_name="Fanny Ortiz", total=Decimal("995.33"), dias_trabajados=None, sueldo_base=Decimal("1300"),
                               comisiones=0, tarifa_comision=Decimal("2"), monto_comisiones=Decimal("0"), faltas=0, descuento_faltas=Decimal("0"))
        texto = self._ticket(pagos=[pago])
        self.assertEqual(texto.count("Venta en efectivo:"), 1)
        self.assertIn("Pago a Fanny:", texto)

    def test_con_tarjeta_si_se_repite_para_arrancar_la_resta(self) -> None:
        from decimal import Decimal
        from types import SimpleNamespace

        pago = SimpleNamespace(employee_name="Fanny Ortiz", total=Decimal("995.33"), dias_trabajados=None, sueldo_base=Decimal("1300"),
                               comisiones=0, tarifa_comision=Decimal("2"), monto_comisiones=Decimal("0"), faltas=0, descuento_faltas=Decimal("0"))
        texto = self._ticket(pagos=[pago], tarjeta=Decimal("1200"))
        self.assertEqual(texto.count("Venta en efectivo:"), 2)
        self.assertIn("VENTA TOTAL:", texto)

    def test_la_nota_sale_en_el_ticket_simple(self) -> None:
        texto = self._ticket(nota="Depósito al banco de 2,000")
        self.assertIn("Nota: Depósito al banco de 2,000", texto)
        self.assertNotIn("Nota:", self._ticket())

    def test_sacar_de_la_venta_se_dibuja_en_grande(self) -> None:
        from pos_uniformes.ui.helpers.ticket_imagen_helper import _es_total

        self.assertTrue(_es_total("│ SACAR DE LA VENTA:       $2,995.33 │"))
        self.assertTrue(_es_total("│ TOTAL A PAGAR:           $1,200.00 │"))
        self.assertFalse(_es_total("│ Venta en efectivo:       $3,889.00 │"))
