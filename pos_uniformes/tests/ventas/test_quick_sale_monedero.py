"""Venta rápida con monedero: QR del cliente, usar saldo y cashback.

Lo que no debe pasar: canjear sin conexión, canjear con un cliente que solo
se buscó por nombre, perder el carrito si el canje falla, o que la siguiente
venta herede al cliente.
"""

from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from sqlalchemy.exc import OperationalError

from pos_uniformes.ui.helpers import quick_sale_monedero_helper as helper
from pos_uniformes.ui.helpers.ticket_print_layout_helper import tk_row
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

_MOD = "pos_uniformes.ui.views.quick_sale_view"
D = Decimal


def _items():
    return [{"sku": "SKU1", "nombre": "Pants", "talla": "6", "color": "", "precio": D("450.00"), "cantidad": 1}]


def _cliente(**kw):
    base = {
        "id": 7, "codigo": "CLI-000007", "nombre": "Ana", "por_qr": True, "en_linea": True,
        "tiene_monedero": True, "estado": "activo", "disponible": D("37.42"), "tasa": D("5"),
        "proximo_vencimiento": None, "monto_proximo_vencimiento": D("0"),
    }
    base.update(kw)
    return base


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _widget(self, online=True):
        sat = SimpleNamespace(offline_mode=not online, _kiosk_lookup_from_cache=None, _db_online=online)
        w = QuickSaleWidget(sat)
        w._employee_code = "VEND-2"
        w._employee_name = "Fanny"
        w._items = _items()
        return w


class EscaneoTest(_Base):
    def test_qr_de_cliente_no_se_agrega_como_producto(self):
        w = self._widget()
        w._scan_input.setText("cli'000007")   # teclado español: - llega como '
        with patch.object(w, "_identificar_cliente") as ident, patch.object(w, "add_sku") as add:
            w._on_scan_and_add()
        ident.assert_called_once_with("CLI-000007", por_qr=True)
        add.assert_not_called()

    def test_sin_conexion_guarda_el_codigo_y_no_deja_usar_saldo(self):
        w = self._widget(online=False)
        w._identificar_cliente("CLI-000007", por_qr=True)
        self.assertEqual(w._cliente["codigo"], "CLI-000007")
        self.assertFalse(w._cliente["en_linea"])
        self.assertFalse(w._btn_usar_saldo.isEnabled())
        self.assertEqual(w._canje_actual(D("450")), D("0.00"))

    def test_la_cola_lleva_identidad_y_cliente(self):
        w = self._widget(online=False)
        w._identificar_cliente("CLI-000007", por_qr=True)
        with patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc, \
             patch.object(w, "_drenar_libreta_en_background"):
            w._registrar_y_vaciar("venta")
        entry = enc.call_args.args[0]
        self.assertEqual(entry["cliente_codigo"], "CLI-000007")
        self.assertIsNone(entry["cliente_id"])
        self.assertEqual(len(entry["operacion_uuid"]), 36)
        self.assertIsNone(w._cliente)   # la siguiente venta no lo hereda


class CanjeTest(_Base):
    def test_ajusta_el_saldo_al_redondeo(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        self.assertEqual(w._canje_actual(D("450")), D("37.00"))
        self.assertEqual(w._cashback_estimado(D("450"), D("37")), D("20.65"))

    def test_buscado_por_nombre_no_canjea(self):
        w = self._widget()
        w._cliente = _cliente(por_qr=False)
        w._usar_saldo = True
        self.assertEqual(w._canje_actual(D("450")), D("0.00"))

    def test_bloqueado_no_canjea(self):
        w = self._widget()
        w._cliente = _cliente(estado="bloqueado")
        w._usar_saldo = True
        self.assertEqual(w._canje_actual(D("450")), D("0.00"))

    def _session_ctx(self, session):
        @contextmanager
        def _cm():
            yield session
        return _cm

    def test_venta_con_saldo_se_confirma_antes_de_imprimir(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        session = MagicMock()
        cashback = SimpleNamespace(monto=D("20.65"))
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
             patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(session)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   return_value=(SimpleNamespace(monto_monedero=D("37.00")), MagicMock(), cashback)) as reg, \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente",
                   return_value=SimpleNamespace(disponible=D("21.07"))), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.disponible_de_cliente",
                   return_value=D("21.07")), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route, \
             patch(f"{_MOD}.route_tickets") as route_cola, \
             patch.object(w, "_registrar_en_libreta") as cola:
            w._on_ticket_venta()
        self.assertEqual(reg.call_args.kwargs["monto_monedero"], D("37.00"))
        self.assertEqual(reg.call_args.kwargs["cliente_id"], 7)
        session.commit.assert_called_once()
        cola.assert_not_called()          # no pasa por la cola offline
        route_cola.assert_not_called()
        ticket = route.call_args.args[2][0]
        self.assertIn("Pagado con monedero", ticket)
        self.assertIn("413.00", ticket)
        self.assertIn("Acumulado en esta compra", ticket)
        self.assertIn(tk_row("Saldo en monedero:", "$21.07"), ticket)
        self.assertIn(tk_row("Cliente:", "Ana"), ticket)
        self.assertEqual(w._items, [])
        self.assertIsNone(w._cliente)

    def test_empleada_con_saldo_sin_copia(self):
        """Daniel, 2026-11-12: «no necesito la copia del ticket». Aunque la
        venta con saldo pida copia, una compra de empleada imprime solo el
        ticket de venta."""
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        w._discount_active = True
        session = MagicMock()
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(session)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   return_value=(SimpleNamespace(monto_monedero=D("37.00")), MagicMock(), None)), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente",
                   return_value=SimpleNamespace(disponible=D("0"))), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.disponible_de_cliente",
                   return_value=D("0")), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route:
            w._cobrar_con_monedero(False, True)
        tickets = route.call_args.args[2]
        self.assertEqual(len(tickets), 1)
        self.assertNotIn("COPIA", tickets[0])

    def _cobrar_con_motor(self, calculo_y_entrada):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        session = MagicMock()
        with patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch.object(w, "_calculo_y_entrada", calculo_y_entrada), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(session)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero") as reg, \
             patch.object(helper.QMessageBox, "warning") as aviso, \
             patch(f"{_MOD}.route_tickets") as route:
            w._on_ticket_venta()
        return w, reg, aviso, route

    def test_si_el_motor_falla_no_se_cobra_con_saldo_sin_revisar(self):
        """Revisión de deuda, 2026-11-12: sin el cálculo no hay fotografía, el
        servidor no revisaba (T3) y el saldo se cobraba a ciegas."""
        def falla(**kw):
            raise RuntimeError("motor caído")

        w, reg, aviso, route = self._cobrar_con_motor(falla)
        reg.assert_not_called()
        route.assert_not_called()
        self.assertEqual(aviso.call_args.args[2], helper.MENSAJE_SALDO_SIN_REVISAR)
        self.assertEqual(len(w._items), 1)

    def test_si_el_motor_no_coincide_con_la_pantalla_tampoco(self):
        otro = SimpleNamespace(total=D("1.00"), saldo_usado=D("0"))
        w, reg, aviso, route = self._cobrar_con_motor(lambda **kw: (None, otro))
        reg.assert_not_called()
        self.assertEqual(aviso.call_args.args[2], helper.MENSAJE_SALDO_SIN_REVISAR)

    def test_si_se_cae_la_red_no_se_registra_y_el_carrito_queda(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        session = MagicMock()
        with patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(session)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   side_effect=OperationalError("x", {}, Exception("down"))), \
             patch.object(helper.QMessageBox, "warning") as aviso, \
             patch(f"{_MOD}.route_tickets") as route:
            w._on_ticket_venta()
        route.assert_not_called()
        session.rollback.assert_called_once()
        self.assertIn("conectada al servidor", aviso.call_args.args[2])
        self.assertEqual(len(w._items), 1)
        self.assertIsNotNone(w._cliente)

    def test_kiosko_sin_conexion_ni_lo_intenta(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        w.satellite._db_online = False
        with patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero") as reg, \
             patch.object(helper.QMessageBox, "warning"):
            w._on_ticket_venta()
        reg.assert_not_called()
        self.assertEqual(len(w._items), 1)


class ConfirmacionInciertaTest(_Base):
    """WALLET-001: si la red se cae mientras se confirma, la base pudo haber
    guardado. Reintentar NO debe descontar el saldo otra vez."""

    def _session_ctx(self, session):
        @contextmanager
        def _cm():
            yield session
        return _cm

    def _cobrar(self, w, session, **reg_kw):
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
             patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(session)), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero", **reg_kw) as reg, \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente",
                   return_value=SimpleNamespace(disponible=D("0.42"))), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.disponible_de_cliente",
                   return_value=D("0.42")), \
             patch.object(helper.QMessageBox, "warning") as aviso, \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route:
            w._on_ticket_venta()
        return reg, aviso, route

    def _venta_ok(self):
        return (SimpleNamespace(monto_monedero=D("37.00")), MagicMock(), SimpleNamespace(monto=D("20.65")))

    def test_corte_al_confirmar_avisa_y_el_reintento_usa_la_misma_identidad(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        caida = MagicMock()
        caida.commit.side_effect = OperationalError("commit", {}, Exception("down"))
        reg1, aviso, route = self._cobrar(w, caida, return_value=self._venta_ok())
        route.assert_not_called()
        self.assertIn("puede que SÍ haya quedado registrada", aviso.call_args.args[2])
        self.assertEqual(len(w._items), 1)           # el carrito queda para reintentar
        op1 = reg1.call_args.kwargs["operacion_uuid"]

        # Vuelve la red y se cobra otra vez, mismo carrito.
        reg2, _aviso, route2 = self._cobrar(w, MagicMock(), return_value=self._venta_ok())
        self.assertEqual(reg2.call_args.kwargs["operacion_uuid"], op1)
        route2.assert_called_once()
        self.assertEqual(w._items, [])

    def test_la_siguiente_venta_igual_es_otra_operacion(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        reg1, _a, _r = self._cobrar(w, MagicMock(), return_value=self._venta_ok())
        w._items = _items()
        w._cliente = _cliente()
        w._usar_saldo = True
        reg2, _a, _r = self._cobrar(w, MagicMock(), return_value=self._venta_ok())
        self.assertNotEqual(reg1.call_args.kwargs["operacion_uuid"], reg2.call_args.kwargs["operacion_uuid"])

    def test_cambiar_el_carrito_es_otra_operacion(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        caida = MagicMock()
        caida.commit.side_effect = OperationalError("commit", {}, Exception("down"))
        reg1, _a, _r = self._cobrar(w, caida, return_value=self._venta_ok())
        w._items.append({"sku": "SKU2", "nombre": "Playera", "talla": "8", "color": "",
                         "precio": D("150.00"), "cantidad": 1})
        reg2, _a, _r = self._cobrar(w, MagicMock(), return_value=self._venta_ok())
        self.assertNotEqual(reg1.call_args.kwargs["operacion_uuid"], reg2.call_args.kwargs["operacion_uuid"])

    def test_si_falla_leer_el_saldo_la_venta_igual_se_imprime(self):
        w = self._widget()
        w._cliente = _cliente()
        w._usar_saldo = True
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")), \
             patch.object(w, "_ask_venta_options", return_value=(False, False, False)), \
             patch("pos_uniformes.database.connection.get_session", self._session_ctx(MagicMock())), \
             patch("pos_uniformes.services.libreta.libreta_service.registrar_venta_con_monedero",
                   return_value=self._venta_ok()), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.resumen_cliente",
                   side_effect=OperationalError("saldo", {}, Exception("down"))), \
             patch("pos_uniformes.services.fidelizacion.monedero_service.disponible_de_cliente",
                   side_effect=OperationalError("saldo", {}, Exception("down"))), \
             patch.object(helper.QMessageBox, "warning") as aviso, \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as route:
            w._on_ticket_venta()
        aviso.assert_not_called()
        route.assert_called_once()
        ticket = route.call_args.args[2][0]
        self.assertIn("Pagado con monedero", ticket)
        self.assertNotIn("Saldo en monedero", ticket)
        self.assertEqual(w._items, [])

    def test_el_ticket_dice_lo_que_cobro_la_base(self):
        """En un reintento la base devuelve el canje del primer intento."""
        w = self._widget()
        w._cliente = _cliente(disponible=D("50.00"))
        w._usar_saldo = True
        reg, _a, route = self._cobrar(
            w, MagicMock(),
            return_value=(SimpleNamespace(monto_monedero=D("37.00")), MagicMock(), None),
        )
        ticket = route.call_args.args[2][0]
        self.assertIn("-$37.00", ticket)
        self.assertIn("$413.00", ticket)


class TicketSinCanjeTest(_Base):
    """Daniel, 2026-11-11: el ticket dice cuánto acumuló y cómo queda el saldo."""

    def test_acumulado_y_saldo(self):
        w = self._widget()
        w._cliente = _cliente()                       # 5 %, saldo 37.42
        info = w._monedero_para_ticket(D("450"), False)
        self.assertEqual(info["cashback"], D("22.50"))
        self.assertEqual(info["saldo"], D("59.92"))
        texto = "\n".join(helper.lineas_ticket_monedero(info, tk_row))
        self.assertIn(tk_row("Acumulado en esta compra:", "$22.50"), texto)
        self.assertIn(tk_row("Saldo en monedero:", "$59.92"), texto)

    def test_nombre_y_nivel(self):
        w = self._widget()
        w._cliente = _cliente(programa="Maximoda Club")
        texto = "\n".join(helper.lineas_ticket_monedero(w._monedero_para_ticket(D("450"), False), tk_row))
        lineas = texto.split("\n")
        self.assertEqual(lineas[0], tk_row("Cliente:", "Ana"))
        self.assertEqual(lineas[1], tk_row("Nivel:", "Maximoda Club"))

    def test_nombre_largo_cabe(self):
        w = self._widget()
        w._cliente = _cliente(nombre="María Guadalupe Hernández Rodríguez", programa="Maximoda Profesional")
        lineas = helper.lineas_ticket_monedero(w._monedero_para_ticket(D("450"), False), tk_row)
        self.assertEqual(len(lineas[0]), 38)
        self.assertIn("María Guadalupe Hernández", lineas[0])

    def test_sin_programa_no_hay_renglon_de_nivel(self):
        w = self._widget()
        w._cliente = _cliente()
        texto = "\n".join(helper.lineas_ticket_monedero(w._monedero_para_ticket(D("450"), False), tk_row))
        self.assertIn("Cliente:", texto)
        self.assertNotIn("Nivel:", texto)

    def test_sin_conexion_solo_lo_acumulado(self):
        w = self._widget()
        w._cliente = _cliente(en_linea=False, disponible=D("0"))
        info = w._monedero_para_ticket(D("450"), False)
        self.assertIsNone(info["saldo"])
        self.assertNotIn("cliente", info)   # solo se sabe el código

    def test_sin_monedero_nada(self):
        w = self._widget()
        w._cliente = _cliente(tiene_monedero=False, tasa=None)
        self.assertIsNone(w._monedero_para_ticket(D("450"), False))

    def test_con_descuento_de_empleada_no_suma(self):
        """D1 (Daniel, 2026-11-11): con descuento de empleada no hay Monedero."""
        w = self._widget()
        w._cliente = _cliente()
        w._discount_active = True
        self.assertEqual(w._cashback_estimado(D("450"), D("0")), D("0.00"))
        info = w._monedero_para_ticket(D("450"), False)
        self.assertEqual(info["cashback"], D("0.00"))
        self.assertEqual(info["saldo"], D("37.42"))       # el saldo se sigue viendo
        w._pintar_cliente_bar()
        self.assertIn("no suma Monedero", w._cliente_label.text())
        self.assertNotIn("Gana", w._cliente_label.text())

    def test_sin_cliente_nada(self):
        w = self._widget()
        w._cliente = None
        self.assertIsNone(w._monedero_para_ticket(D("450"), False))


class TicketVigenciaMonederoTest(_Base):
    """Daniel, 2026-11-12 («solucionemos estos»): el ticket dice que el
    Monedero vence 12 meses después de cada compra."""

    def _ticket(self, w, **kw):
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            return w._build_venta_text(**kw)

    def test_el_texto_sale_de_la_regla(self):
        from pos_uniformes.services.fidelizacion import monedero_service as mon

        self.assertEqual(mon.MESES_VIGENCIA, 12)
        self.assertEqual(mon.texto_vigencia_ticket(), "Tu Monedero vence 12 meses después de cada compra")
        self.assertIn("6 meses", mon.texto_vigencia_ticket(6))

    def test_cabe_en_el_ancho_del_ticket(self):
        lineas = helper.lineas_vigencia_monedero()
        self.assertEqual(len(lineas), 2)
        for linea in lineas:
            self.assertEqual(len(linea), 38)
            linea.encode("cp850")   # la térmica imprime en CP850
        self.assertIn("Tu Monedero vence 12 meses", lineas[0])
        self.assertIn("después de cada compra", lineas[1])

    def test_sale_con_monedero_del_cliente(self):
        w = self._widget()
        w._cliente = _cliente()
        ticket = self._ticket(w, monedero=w._monedero_para_ticket(D("450"), False))
        for linea in helper.lineas_vigencia_monedero():
            self.assertIn(linea, ticket)
        # Va dentro del recuadro del Monedero, después del saldo.
        renglones = ticket.split("\n")
        i_saldo = next(i for i, r in enumerate(renglones) if "Saldo en monedero:" in r)
        self.assertEqual(renglones[i_saldo + 1], helper.lineas_vigencia_monedero()[0])

    def test_sale_si_uso_saldo(self):
        texto = "\n".join(helper.lineas_ticket_monedero(
            {"canje": D("37"), "por_cobrar": D("413"), "metodo": "Efectivo"}, tk_row, con_vigencia=True,
        ))
        self.assertIn("Tu Monedero vence", texto)

    def test_no_sale_sin_cliente(self):
        w = self._widget()
        w._cliente = None
        ticket = self._ticket(w, monedero=w._monedero_para_ticket(D("450"), False))
        self.assertNotIn("Monedero vence", ticket)

    def test_no_sale_si_el_recuadro_no_muestra_monedero(self):
        texto = "\n".join(helper.lineas_ticket_monedero({"cliente": "Ana"}, tk_row, con_vigencia=True))
        self.assertNotIn("Monedero vence", texto)

    def test_no_sale_con_saldo_cero_sin_ganar_ni_usar(self):
        # Todo en Liquidación: no gana, no usa y su saldo es $0 (2026-11-12).
        texto = "\n".join(helper.lineas_ticket_monedero(
            {"cliente": "Ana", "saldo": D("0")}, tk_row, con_vigencia=True,
        ))
        self.assertIn("Saldo en monedero:", texto)
        self.assertNotIn("Monedero vence", texto)

    def test_sale_con_saldo_aunque_hoy_no_gane(self):
        texto = "\n".join(helper.lineas_ticket_monedero(
            {"cliente": "Ana", "saldo": D("37.42")}, tk_row, con_vigencia=True,
        ))
        self.assertIn("Monedero vence", texto)

    def _cambio(self, w, *, a_pagar="0", a_favor="0", saldo=None):
        r = SimpleNamespace(
            folio_venta="V-1", regresa=[{"sku": "S1", "nombre": "Pants", "talla": "6", "precio": "450", "cantidad": 1}],
            lleva=[],
            cambio=SimpleNamespace(cliente="Ana" if saldo is not None else None, pago_tarjeta=False),
            cuenta=SimpleNamespace(valor_regresa=D("450"), valor_lleva=D("0"), cashback_quitado=D("0"),
                                   a_pagar=D(a_pagar), a_favor=D(a_favor)),
        )
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            return w._build_cambio_text(r, saldo)

    def test_cambio_con_saldo_a_favor_la_lleva(self):
        w = self._widget()
        ticket = self._cambio(w, a_favor="100", saldo=D("137.42"))
        self.assertIn("A FAVOR EN MONEDERO", ticket)
        renglones = ticket.split("\n")
        # «Este saldo vence en 12 meses», justo bajo lo a favor; no la leyenda
        # de la venta («después de cada compra»): en un cambio no hubo compra.
        i_favor = next(i for i, r in enumerate(renglones) if "A FAVOR EN MONEDERO" in r)
        self.assertEqual(renglones[i_favor + 1], helper.lineas_vigencia_cambio()[0])
        self.assertIn("Este saldo vence en 12 meses", renglones[i_favor + 1])
        self.assertIn("Saldo del Monedero:", renglones[i_favor + 2])
        self.assertNotIn("después de cada compra", ticket)

    def test_cambio_parejo_o_que_paga_no(self):
        w = self._widget()
        self.assertNotIn("vence", self._cambio(w))
        self.assertNotIn("vence", self._cambio(w, a_pagar="50"))

    def test_no_sale_en_compra_de_empleada(self):
        w = self._widget()
        w._cliente = _cliente()
        w._discount_active = True
        ticket = self._ticket(w, monedero=w._monedero_para_ticket(D("450"), False))
        self.assertIn("Saldo en monedero:", ticket)
        self.assertNotIn("Monedero vence", ticket)

    def test_no_sale_en_la_copia_de_la_tienda(self):
        w = self._widget()
        w._cliente = _cliente()
        ticket = self._ticket(w, store_copy=True, monedero=w._monedero_para_ticket(D("450"), False))
        self.assertNotIn("Monedero vence", ticket)

    def test_reimpresion_con_saldo_usado_la_lleva(self):
        from datetime import datetime

        w = self._widget()
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            ticket = w.build_reprint_ticket(
                tipo="venta",
                detalle=[{"sku": "SKU1", "nombre": "Pants", "talla": "6", "precio": "450", "cantidad": 1}],
                cliente=None, employee_name="Fanny", descuento_empleada=False,
                created_at=datetime(2026, 11, 12, 10, 0), monto_total=D("450"), monto_monedero=D("37"),
            )
        self.assertIn("Pagado con monedero", ticket)
        self.assertIn("Monedero vence", ticket)

    def test_reimpresion_sin_monedero_no(self):
        from datetime import datetime

        w = self._widget()
        with patch.object(w, "_load_business_info", return_value=("MAXIMODA", "", "")):
            ticket = w.build_reprint_ticket(
                tipo="venta",
                detalle=[{"sku": "SKU1", "nombre": "Pants", "talla": "6", "precio": "450", "cantidad": 1}],
                cliente=None, employee_name="Fanny", descuento_empleada=False,
                created_at=datetime(2026, 11, 12, 10, 0), monto_total=D("450"),
            )
        self.assertNotIn("Monedero vence", ticket)


class VentasIgualesSeguidasTest(_Base):
    """WALLET-003: dos ventas iguales seguidas son dos ventas."""

    def test_dos_ventas_iguales_se_anotan_las_dos(self):
        w = self._widget(online=False)
        with patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc, \
             patch.object(w, "_drenar_libreta_en_background"):
            w._registrar_y_vaciar("venta")
            w._items = _items()
            w._registrar_y_vaciar("venta")
        self.assertEqual(enc.call_count, 2)
        uuids = {c.args[0]["operacion_uuid"] for c in enc.call_args_list}
        self.assertEqual(len(uuids), 2)

    def test_carrito_vacio_no_se_anota(self):
        w = self._widget(online=False)
        w._items = []
        with patch("pos_uniformes.services.libreta.libreta_local_queue_service.encolar_operacion") as enc, \
             patch.object(w, "_drenar_libreta_en_background"):
            w._registrar_en_libreta("venta")
        enc.assert_not_called()


class TicketTest(unittest.TestCase):
    def test_lineas_del_monedero(self):
        lineas = helper.lineas_ticket_monedero(
            {"canje": D("37"), "por_cobrar": D("413"), "metodo": "Efectivo", "cashback": D("20.65"), "saldo": D("21.07")},
            tk_row,
        )
        texto = "\n".join(lineas)
        for esperado in ("Pagado con monedero", "-$37.00", "Efectivo:", "$413.00", "Acumulado en esta compra", "$20.65", "$21.07"):
            self.assertIn(esperado, texto)

    def test_por_la_cola_sin_saldo_conocido(self):
        texto = "\n".join(helper.lineas_ticket_monedero({"cashback": D("5"), "cashback_pendiente": True}, tk_row))
        self.assertIn(tk_row("Acumulado en esta compra:", "$5.00"), texto)
        self.assertNotIn("Saldo", texto)

    def test_sin_cashback_no_hay_renglon_de_acumulado(self):
        texto = "\n".join(helper.lineas_ticket_monedero({"cashback": D("0"), "saldo": D("12")}, tk_row))
        self.assertNotIn("Acumulado", texto)
        self.assertIn(tk_row("Saldo en monedero:", "$12.00"), texto)



class ElMotorQueNoRespondeSeAvisaTests(unittest.TestCase):
    """Revisión de deuda, 2026-11-12: si el motor no podía calcular, se cobraba
    con el cálculo de respaldo y solo quedaba en el log."""

    def test_si_calcula_no_hay_aviso(self):
        from pos_uniformes.ui.helpers.quick_sale_motor_helper import texto_si_el_motor_no_responde

        self.assertIsNone(texto_si_el_motor_no_responde(lambda: object()))

    def test_un_carrito_rechazado_dice_el_motivo(self):
        from pos_uniformes.services.beneficios.contrato import EntradaInvalida
        from pos_uniformes.ui.helpers.quick_sale_motor_helper import texto_si_el_motor_no_responde

        def rechaza():
            raise EntradaInvalida("SKU con categorías incompatibles")

        texto = texto_si_el_motor_no_responde(rechaza)
        self.assertIn("cálculo de antes", texto)
        self.assertIn("Motivo: SKU con categorías incompatibles", texto)

    def test_un_error_cualquiera_tambien_avisa(self):
        from pos_uniformes.ui.helpers.quick_sale_motor_helper import texto_si_el_motor_no_responde

        def truena():
            raise RuntimeError("x")

        self.assertIn("avísale a Daniel", texto_si_el_motor_no_responde(truena))

    def test_con_qr_dice_que_el_qr_no_esta_en_el_total(self):
        # 2026-11-19: el cálculo de respaldo no aplica el QR de temporada.
        from decimal import Decimal

        from pos_uniformes.ui.helpers.quick_sale_motor_helper import texto_si_el_motor_no_responde

        def truena():
            raise RuntimeError("x")

        texto = texto_si_el_motor_no_responde(truena, pct_qr=Decimal("10"))
        self.assertIn("avísale a Daniel", texto)
        self.assertIn("QR (10 %) NO está en este total", texto)
        self.assertIsNone(texto_si_el_motor_no_responde(lambda: object(), pct_qr=Decimal("10")))

    def test_con_qr_y_carrito_rechazado_no_sugiere_esperar(self):
        # Revisión 2026-11-19: EntradaInvalida es determinista; esperar no lo arregla.
        from decimal import Decimal

        from pos_uniformes.services.beneficios.contrato import EntradaInvalida
        from pos_uniformes.ui.helpers.quick_sale_motor_helper import texto_si_el_motor_no_responde

        def rechaza():
            raise EntradaInvalida("linea_uid repetido")

        texto = texto_si_el_motor_no_responde(rechaza, pct_qr=Decimal("10"))
        self.assertIn("Motivo: linea_uid repetido", texto)
        self.assertIn("QR (10 %) NO está en este total", texto)
        self.assertNotIn("espera a que vuelvan", texto)

        def truena():
            raise RuntimeError("x")

        self.assertIn("espera a que vuelvan", texto_si_el_motor_no_responde(truena, pct_qr=Decimal("10")))


class MayoristaQueEligioMayoreoSinLineasTest(_Base):
    """2026-11-12, Daniel, a «Mayorista que eligió mayoreo y ninguna prenda
    calificó: ¿gana Monedero o no?»: «no». El ticket y el «Gana» dicen $0, la
    venta se anota sin descuento_programa (no se cobró) y el abono del
    servidor también da $0 (monedero_service, por la fotografía)."""

    def test_ticket_y_gana_dicen_que_no_suma(self):
        from pos_uniformes.services.beneficios_carrito import descuento_programa_a_guardar

        w = self._widget()
        w._cliente = _cliente(tasa=D("15"), descuento_disponible=D("15"))
        w._usar_descuento_programa = True
        self.assertEqual(w._cashback_estimado(D("450"), D("0")), D("0.00"))
        self.assertEqual(w._datos_cliente_para_cola("venta", D("450"))["cashback_estimado"], "0.00")
        w._pintar_cliente_bar()
        self.assertIn("no suma Monedero", w._cliente_label.text())
        self.assertNotIn("Gana", w._cliente_label.text())
        # No se cobró descuento: la venta no lleva descuento_programa.
        self.assertIsNone(descuento_programa_a_guardar(D("15"), SimpleNamespace(descuento_aplicado=False)))


if __name__ == "__main__":
    unittest.main()
