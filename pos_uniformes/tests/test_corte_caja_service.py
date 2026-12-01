"""Caja con reactivo y corte por periodo: sumas puras y cierre."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from pos_uniformes.services.cortes import corte_caja_service as caja
from pos_uniformes.services.cortes.corte_caja_service import EstadoCaja, ParametrosCaja, ResumenPeriodo, diferencia, resumir_periodo


def _op(tipo, monto, tarjeta=False, piezas=1):
    return SimpleNamespace(tipo=tipo, monto_total=Decimal(monto), pago_tarjeta=tarjeta, piezas=piezas)


class ResumirPeriodoTests(unittest.TestCase):
    def test_efectivo_solo_ventas_y_abonos_sin_tarjeta(self) -> None:
        r = resumir_periodo([
            _op("venta", "500"),
            _op("venta", "300", tarjeta=True),
            _op("abono", "200"),
            _op("abono", "100", tarjeta=True),
            _op("apartado", "900", piezas=3),
        ])
        # Los abonos no son operación ni piezas (Daniel, 2026-11-12: «no
        # cuentan como operación»), aunque la fila traiga piezas; el dinero
        # de abajo no cambia.
        self.assertEqual(r.operaciones, 3)
        self.assertEqual(r.piezas, 5)
        self.assertEqual(r.ventas, Decimal("800.00"))
        self.assertEqual(r.abonos, Decimal("300.00"))
        self.assertEqual(r.apartados, Decimal("900.00"))
        self.assertEqual(r.tarjeta, Decimal("400.00"))
        self.assertEqual(r.efectivo, Decimal("700.00"))

    def test_vacio(self) -> None:
        r = resumir_periodo([])
        self.assertEqual(r.efectivo, Decimal("0.00"))
        self.assertEqual(r.operaciones, 0)


class SinComprasACuentaToleranteTests(unittest.TestCase):
    """La guarda común de Analítica y el Resumen (2026-11-19): una base sin
    `prestamo_empleada.libreta_venta_id` no los tumba; el aviso del log dice
    quién llamó. El corte sigue usando `sin_compras_a_cuenta`, que sí falla."""

    def _base_sin_la_columna(self):
        # En PostgreSQL, una columna que no existe es ProgrammingError
        # (SQLite daría OperationalError), así que se simula la base.
        from sqlalchemy.exc import ProgrammingError

        sesion = MagicMock()
        sesion.execute.side_effect = ProgrammingError(
            "SELECT prestamo_empleada.libreta_venta_id …", {},
            Exception("column prestamo_empleada.libreta_venta_id does not exist"))
        sesion.scalars.side_effect = sesion.execute.side_effect
        return sesion

    def test_sin_la_columna_devuelve_las_filas_y_avisa_con_el_nombre(self) -> None:
        for quien in ("Resumen", "Analítica"):
            with self.subTest(quien=quien):
                sesion = self._base_sin_la_columna()
                filas = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
                with self.assertLogs(caja.logger, level="WARNING") as log:
                    salida = caja.sin_compras_a_cuenta_tolerante(sesion, filas, quien=quien)
                self.assertIs(salida, filas)
                sesion.rollback.assert_called_once()
                self.assertEqual(len(log.records), 1)
                self.assertTrue(log.records[0].getMessage().startswith(f"{quien}: sin prestamo_empleada.libreta_venta_id"))

    def test_el_corte_si_falla_sin_la_columna(self) -> None:
        from sqlalchemy.exc import ProgrammingError

        with self.assertRaises(ProgrammingError):
            caja.sin_compras_a_cuenta(self._base_sin_la_columna(), [SimpleNamespace(id=1)])

    def test_otro_error_sube(self) -> None:
        from sqlalchemy.exc import OperationalError

        sesion = MagicMock()
        with patch.object(caja, "sin_compras_a_cuenta", side_effect=OperationalError("x", {}, Exception("caída"))):
            with self.assertRaises(OperationalError):
                caja.sin_compras_a_cuenta_tolerante(sesion, [SimpleNamespace(id=1)], quien="Resumen")
        sesion.rollback.assert_not_called()

    def test_con_la_columna_quita_las_compras_a_cuenta(self) -> None:
        # Base real (SQLite en memoria) con prestamo_empleada.libreta_venta_id:
        # la venta ligada a una compra a cuenta sale; la otra se queda, y no
        # hay rollback ni aviso.
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from sqlalchemy.pool import StaticPool

        from pos_uniformes.database.connection import Base
        from pos_uniformes.database.models import LibretaVenta, PrestamoEmpleada
        from pos_uniformes.services.nomina import prestamos_service as pr

        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        sesion = Session(engine)
        self.addCleanup(sesion.close)

        def venta(monto: str, **extra) -> LibretaVenta:
            fila = LibretaVenta(
                employee_code="VEND-4", employee_name="Fanny", tipo="venta", piezas=1,
                monto_total=Decimal(monto), monto_neto=Decimal(monto), detalle=[],
                created_at=datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc), **extra,
            )
            sesion.add(fila)
            sesion.commit()
            return fila

        normal = venta("300")
        a_cuenta = venta("500", descuento_empleada=True)
        sesion.add(PrestamoEmpleada(
            employee_code="VEND-4", employee_name="Fanny", monto=Decimal("500"), motivo="Compra a cuenta",
            estado=pr.APROBADO, tipo=pr.TIPO_COMPRA, libreta_venta_id=a_cuenta.id,
        ))
        sesion.commit()
        with self.assertNoLogs(caja.logger, level="WARNING"):
            salida = caja.sin_compras_a_cuenta_tolerante(sesion, [normal, a_cuenta], quien="Resumen")
        self.assertEqual([f.id for f in salida], [normal.id])


class EstadoCajaTests(unittest.TestCase):
    def test_esperado_suma_reactivo_y_resta_pagos(self) -> None:
        estado = EstadoCaja(
            desde=None,
            hasta=datetime(2026, 9, 8, 20, tzinfo=timezone.utc),
            reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(3, 5, Decimal("2000"), Decimal("500"), Decimal("0"), Decimal("300"), Decimal("2200.00")),
            pagos=Decimal("1350.00"),
            otros_retiros=Decimal("100.00"),
        )
        self.assertEqual(estado.esperado, Decimal("11910.00"))

    def test_diferencia(self) -> None:
        self.assertEqual(diferencia(Decimal("11900"), Decimal("11910")), Decimal("-10.00"))
        self.assertEqual(diferencia(Decimal("11920"), Decimal("11910")), Decimal("10.00"))


class OcultarTarjetaRecordadoTests(unittest.TestCase):
    """La casilla del corte llega como la dejó el dueño (2026-09-10)."""

    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from pos_uniformes.database.models import CajaParametros

        engine = create_engine("sqlite://")
        CajaParametros.__table__.create(engine)
        self.session = sessionmaker(bind=engine)()

    def test_arranca_apagada_y_se_recuerda(self) -> None:
        self.assertFalse(caja.cargar_parametros(self.session).ocultar_tarjeta)
        caja.recordar_ocultar_tarjeta(self.session, True)
        self.assertTrue(caja.cargar_parametros(self.session).ocultar_tarjeta)
        caja.recordar_ocultar_tarjeta(self.session, False)
        self.assertFalse(caja.cargar_parametros(self.session).ocultar_tarjeta)

    def test_no_pisa_el_reactivo(self) -> None:
        caja.guardar_parametros(self.session, reactivo_actual=Decimal("11160"))
        caja.recordar_ocultar_tarjeta(self.session, True)
        p = caja.cargar_parametros(self.session)
        self.assertEqual(p.reactivo_actual, Decimal("11160.00"))
        self.assertTrue(p.ocultar_tarjeta)

    def test_sin_la_columna_no_truena(self) -> None:
        from unittest.mock import MagicMock

        rota = MagicMock()
        rota.get.side_effect = RuntimeError("no such column")
        caja.recordar_ocultar_tarjeta(rota, True)  # no lanza


class CerrarCorteTests(unittest.TestCase):
    def _estado(self, reactivo="11160.00", efectivo="2200.00", pagos="1350.00"):
        return EstadoCaja(
            desde=datetime(2026, 9, 7, 20, tzinfo=timezone.utc),
            hasta=datetime(2026, 9, 8, 20, tzinfo=timezone.utc),
            reactivo=Decimal(reactivo),
            resumen=ResumenPeriodo(3, 5, Decimal("2000"), Decimal("500"), Decimal("0"), Decimal("300"), Decimal(efectivo)),
            pagos=Decimal(pagos),
        )

    def test_guarda_corte_por_periodo_y_deja_reactivo(self) -> None:
        session = MagicMock()
        guardados = {}

        def _guardar(_s, **campos):
            guardados.update(campos)
            return ParametrosCaja(reactivo_actual=campos["reactivo_actual"])

        with patch.object(caja, "estado_caja", return_value=self._estado()), patch.object(
            caja, "guardar_parametros", side_effect=_guardar
        ):
            corte = caja.cerrar_corte(
                session,
                contado=Decimal("12000.00"),
                creado_por="enc-1",
                reactivo_final=Decimal("11160.00"),
                nota="todo bien",
                ahora=datetime(2026, 9, 8, 20, tzinfo=timezone.utc),
            )
        self.assertIs(session.add.call_args_list[0].args[0], corte)  # después encola la alerta
        self.assertEqual(corte.monto_final, Decimal("12000.00"))
        self.assertEqual(corte.monto_esperado, Decimal("12010.00"))  # 11160 + 2200 - 1350
        self.assertEqual(corte.retiros_pagos, Decimal("1350.00"))
        self.assertEqual(corte.reactivo_inicial, Decimal("11160.00"))
        self.assertEqual(corte.reactivo_final, Decimal("11160.00"))
        self.assertEqual(corte.creado_por, "ENC-1")
        self.assertEqual(corte.operaciones, 3)
        self.assertIsNotNone(corte.desde)
        self.assertEqual(guardados, {"reactivo_actual": Decimal("11160.00")})

    def test_dueno_guarda_el_real_aparte_de_su_cifra(self) -> None:
        session = MagicMock()
        with patch.object(caja, "estado_caja", return_value=self._estado()), patch.object(
            caja, "guardar_parametros", side_effect=lambda s, **k: None
        ), patch.object(caja, "_avisar_corte"):
            corte = caja.cerrar_corte(
                session, contado=Decimal("11500.00"), creado_por="VEND-1",
                reactivo_final=Decimal("11160.00"), ahora=datetime(2026, 9, 8, 20, tzinfo=timezone.utc),
            )
        self.assertEqual(corte.monto_final, Decimal("11500.00"))
        self.assertEqual(corte.monto_esperado, Decimal("12010.00"))  # el real, solo para Daniel

    def test_reactivo_por_defecto_es_el_mismo_fondo(self) -> None:
        session = MagicMock()
        with patch.object(caja, "estado_caja", return_value=self._estado()), patch.object(
            caja, "guardar_parametros", return_value=ParametrosCaja()
        ):
            corte = caja.cerrar_corte(session, contado=Decimal("12010"), creado_por="VEND-1")
        self.assertEqual(corte.reactivo_final, Decimal("11160.00"))

    def test_reactivo_mayor_al_contado_no_se_permite(self) -> None:
        with patch.object(caja, "estado_caja", return_value=self._estado()):
            with self.assertRaises(ValueError):
                caja.cerrar_corte(MagicMock(), contado=Decimal("100"), creado_por="VEND-1", reactivo_final=Decimal("500"))

    def test_etiqueta_periodo(self) -> None:
        d = datetime(2026, 9, 7, 20, 30)
        h = datetime(2026, 9, 8, 21, 0)
        self.assertEqual(caja._etiqueta_periodo(d, h), "07/09 20:30 → 08/09 21:00")
        self.assertEqual(caja._etiqueta_periodo(None, h), "hasta 08/09 21:00")


if __name__ == "__main__":
    unittest.main()


class CorteAutomaticoTests(unittest.TestCase):
    def test_registra_pagos_de_hoy_y_cierra_con_el_esperado(self) -> None:
        from datetime import date as _date

        session = MagicMock()
        aviso = SimpleNamespace(employee_code="VEND-2", employee_name="Evelyn")
        pago = SimpleNamespace(total=Decimal("1191.33"))
        estado = EstadoCaja(
            desde=datetime(2026, 9, 8, 20, tzinfo=timezone.utc),
            hasta=datetime(2026, 9, 9, 20, tzinfo=timezone.utc),
            reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(19, 27, Decimal("6660"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("6660.00")),
            pagos=Decimal("1191.33"),
        )
        with patch.object(caja, "pagos_que_tocan_hoy", return_value=[aviso]), patch(
            "pos_uniformes.services.nomina.nomina_service.registrar_pago_con_monto", return_value=pago
        ) as reg, patch.object(caja, "estado_caja", return_value=estado), patch.object(
            caja, "cerrar_corte", return_value="CORTE"
        ) as cerrar:
            auto = caja.cerrar_corte_automatico(session, creado_por="ENC-1", ahora=estado.hasta)
        reg.assert_called_once()
        self.assertEqual(reg.call_args.args[1], "VEND-2")
        self.assertEqual(reg.call_args.kwargs["creado_por"], "ENC-1")
        # El pago se fecha a la hora del corte: queda dentro del periodo (bug del bot 2026-09-09).
        self.assertEqual(reg.call_args.kwargs["momento"], estado.hasta)
        self.assertEqual(cerrar.call_args.kwargs["contado"], Decimal("16628.67"))  # 11160 + 6660 − 1191.33
        self.assertEqual(cerrar.call_args.kwargs["reactivo_final"], Decimal("11160.00"))
        self.assertEqual(auto.corte, "CORTE")
        self.assertEqual(auto.pagos, [pago])

    def test_retirar_fija_lo_que_sale_del_cajon(self) -> None:
        """/corte 5000 desde el celular: sale esa cifra y el fondo se queda."""
        session = MagicMock()
        estado = EstadoCaja(
            desde=None, hasta=datetime(2026, 9, 9, 20, tzinfo=timezone.utc), reactivo=Decimal("1000.00"),
            resumen=ResumenPeriodo(11, 23, Decimal("7480"), Decimal("1200"), Decimal("0"), Decimal("0"), Decimal("7480.00")),
            pagos=Decimal("0.00"),
        )
        with patch.object(caja, "pagos_que_tocan_hoy", return_value=[]), patch.object(
            caja, "estado_caja", return_value=estado
        ), patch.object(caja, "cerrar_corte", return_value="CORTE") as cerrar:
            caja.cerrar_corte_automatico(
                session, creado_por="VEND-1", ahora=estado.hasta, retirar=Decimal("5000"),
            )
        # EN CAJA = fondo + lo que se retira → se retira exactamente 5000.
        self.assertEqual(cerrar.call_args.kwargs["contado"], Decimal("6000.00"))
        self.assertEqual(cerrar.call_args.kwargs["reactivo_final"], Decimal("1000.00"))

    def test_pagos_que_tocan_hoy_filtra(self) -> None:
        from datetime import date as _date

        hoy = _date(2026, 9, 9)
        avisos = [
            SimpleNamespace(employee_code="A", dias_para_pago=0),
            SimpleNamespace(employee_code="B", dias_para_pago=-3),
            SimpleNamespace(employee_code="C", dias_para_pago=2),
            SimpleNamespace(employee_code="D", dias_para_pago=None),
            SimpleNamespace(employee_code="E", dias_para_pago=0),  # ya cobró hoy
        ]
        horarios = {c: SimpleNamespace(fecha_ultimo_pago=(hoy if c == "E" else None)) for c in "ABCDE"}
        with patch("pos_uniformes.services.nomina.nomina_service.avisos_de_pago", return_value=avisos), patch(
            "pos_uniformes.services.nomina.calendario_empleadas_service.cargar_horario",
            side_effect=lambda _s, code: horarios[code],
        ):
            pendientes = caja.pagos_que_tocan_hoy(MagicMock(), hoy)
        self.assertEqual([a.employee_code for a in pendientes], ["A", "B"])

    def test_si_los_pagos_superan_la_venta_el_fondo_baja(self) -> None:
        session = MagicMock()
        estado = EstadoCaja(
            desde=None, hasta=datetime(2026, 9, 9, 20, tzinfo=timezone.utc), reactivo=Decimal("11160.00"),
            resumen=ResumenPeriodo(2, 2, Decimal("500"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("500.00")),
            pagos=Decimal("1304.00"),
        )
        with patch.object(caja, "pagos_que_tocan_hoy", return_value=[]), patch.object(
            caja, "estado_caja", return_value=estado
        ), patch.object(caja, "cerrar_corte", return_value="CORTE") as cerrar:
            caja.cerrar_corte_automatico(session, creado_por="ENC-1", ahora=estado.hasta)
        self.assertEqual(cerrar.call_args.kwargs["contado"], Decimal("10356.00"))
        self.assertEqual(cerrar.call_args.kwargs["reactivo_final"], Decimal("10356.00"))
