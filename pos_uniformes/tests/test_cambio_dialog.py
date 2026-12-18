"""La pantalla del cambio y su ticket (Daniel, 2026-11-12).

La ventana arma el cambio y enseña la cuenta; el kiosko lo registra (Libreta,
stock y Monedero) e imprime el ticket del cambio.
"""

from __future__ import annotations

import os
import unittest
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pos_uniformes.services import cambio_service as cs
from pos_uniformes.tests.test_cambio_service import _Base

D = Decimal


def _renglones():
    return [
        cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("450"), False),
        cs.RenglonVendido(1, "S2", "Playera", "10", 2, 1, D("200"), False),
    ]


def _datos():
    return {"folio": "7F1F-0599", "cuando": "12/11/2026 · 12:00", "atendio": "Fanny"}


class _Qt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])


class CambioDialogTests(_Qt):
    def _dialogo(self, **kw):
        from pos_uniformes.ui.dialogs.cambio_dialog import CambioDialog

        args = dict(
            datos_venta=_datos(), renglones=_renglones(), abono=D("0"), ya_quitado=D("0"), dias=3,
            cliente=None, buscar_producto=lambda sku: {"sku": sku, "nombre": "Pants", "talla": "10", "precio": D("450")},
            elegir_cliente=lambda: (7, "Ana"), es_dueno=lambda c: c == "VEND-1", registrar=lambda d: None,
        )
        args.update(kw)
        return CambioDialog(**args)

    def test_pants_de_la_promo_por_uno_en_oferta_cobra_la_playera(self):
        """E7 y la promo 3pz (2026-11-12: «Sí, que no aplique»)."""
        renglones = [
            cs.RenglonVendido(0, "P2", "Pants 2pz Deportivo", "8", 1, 0, D("250"), False, rol_3pz="base"),
            cs.RenglonVendido(1, "PLY", "Playera (promo 3pz)", "8", 1, 0, D("100"), False, rol_3pz="playera",
                              precio_normal=D("180")),
        ]
        dlg = self._dialogo(renglones=renglones)
        dlg._mover(0, +1)
        dlg.agregar({"sku": "P2-10", "nombre": "Pants 2pz Deportivo", "talla": "10", "precio": D("175"),
                     "rebaja": "oferta", "precio_normal": D("250"), cs.LLAVE_PANTS_3PZ: True})
        self.assertEqual(dlg.calcular().cargo_promo_3pz, D("80.00"))
        self.assertTrue(dlg.resultado.text().startswith("Paga"))
        self.assertIn("la playera se cobra a precio normal", dlg.nota.text())

    def test_sin_regresar_nada_no_se_puede(self):
        dlg = self._dialogo()
        self.assertFalse(dlg.btn_hacer.isEnabled())
        self.assertEqual(dlg.resultado.text(), "Elige qué regresa")

    def test_no_regresa_mas_de_lo_que_queda(self):
        dlg = self._dialogo()
        for _ in range(3):
            dlg._mover(1, +1)
        self.assertEqual(dlg.regresa, {1: 1})   # vendió 2, ya cambió 1
        dlg._mover(1, -1)
        self.assertEqual(dlg.regresa, {})

    def test_misma_prenda_otra_talla_queda_parejo(self):
        dlg = self._dialogo()
        dlg._mover(0, +1)
        dlg.escaner.setText("S9")
        dlg._escanear()
        self.assertEqual(dlg.resultado.text(), "Queda parejo")
        self.assertTrue(dlg.btn_hacer.isEnabled())

    def test_paga_la_diferencia_con_tarjeta(self):
        recibido = []
        dlg = self._dialogo(registrar=lambda d: recibido.append(d))
        dlg._mover(1, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("450")})
        self.assertEqual(dlg.resultado.text(), "Paga $250.00")
        self.assertFalse(dlg.btn_tarjeta.isHidden())
        dlg.btn_tarjeta.click()
        dlg.btn_hacer.click()
        self.assertEqual(recibido[0]["regresa"], {1: 1})
        self.assertTrue(recibido[0]["pago_tarjeta"])
        self.assertEqual(recibido[0]["lleva"][0]["cantidad"], 1)

    def test_sin_cliente_y_un_peso_a_favor_se_puede_hacer(self):
        """2026-12-18 (Daniel): con $1 a favor y la venta sin cliente, el botón
        se quedaba gris y ni su gafete lo desbloqueaba. Hasta $50 cierra parejo."""
        recibido = []
        dlg = self._dialogo(registrar=lambda d: recibido.append(d),
                            renglones=[cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("250"), False)])
        dlg._mover(0, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("249")})
        self.assertEqual(dlg.resultado.text(), "A favor $1.00 · queda parejo")
        self.assertTrue(dlg.btn_hacer.isEnabled())
        self.assertFalse(dlg.btn_cliente.isHidden())                 # se puede elegir cliente si quieren
        self.assertIn("se cierra parejo", dlg.nota.text())
        dlg.btn_hacer.click()
        self.assertEqual((recibido[0]["cliente_id"], recibido[0]["autorizo_dueno"]), (None, False))

    def test_sin_cliente_y_mas_de_50_pide_cliente_o_dueno(self):
        recibido = []
        dlg = self._dialogo(registrar=lambda d: recibido.append(d),
                            renglones=[cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("250"), False)])
        dlg._mover(0, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("190")})
        self.assertEqual(dlg.resultado.text(), "A favor $60.00 → Monedero")
        self.assertFalse(dlg.btn_hacer.isEnabled())
        self.assertFalse(dlg.aviso_plazo.isHidden())
        self.assertIn("la venta no tiene cliente", dlg.texto_plazo.text())
        dlg.gafete.setText("VEND-1")
        dlg._autorizar()
        self.assertEqual(dlg.resultado.text(), "A favor $60.00 · queda parejo")
        self.assertTrue(dlg.btn_hacer.isEnabled())
        dlg.btn_hacer.click()
        self.assertTrue(recibido[0]["autorizo_dueno"])

    def test_paga_la_diferencia_con_transferencia(self):
        recibido = []
        dlg = self._dialogo(registrar=lambda d: recibido.append(d))
        dlg._mover(1, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("450")})
        self.assertFalse(dlg.btn_transferencia.isHidden())
        dlg.btn_transferencia.click()
        self.assertTrue(dlg.btn_transferencia.isChecked())
        self.assertFalse(dlg.btn_efectivo.isChecked())
        dlg.btn_hacer.click()
        self.assertEqual((recibido[0]["pago_tarjeta"], recibido[0]["pago_transferencia"]), (False, True))
        dlg.btn_tarjeta.click()                                      # cambia de idea: una sola forma
        self.assertFalse(dlg.btn_transferencia.isChecked())
        self.assertTrue(dlg.tarjeta)

    def test_a_favor_pide_cliente_y_quita_el_monedero_ganado(self):
        dlg = self._dialogo(abono=D("45"), renglones=[cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("450"), False)])
        dlg._mover(0, +1)
        self.assertEqual(dlg.resultado.text(), "A favor $405.00 → Monedero")
        self.assertFalse(dlg.btn_hacer.isEnabled())
        self.assertFalse(dlg.btn_cliente.isHidden())
        dlg.btn_cliente.click()
        self.assertIn("Ana", dlg.ficha_cliente.text())
        # 2026-12-02: $405 pasa del tope de $300 → también hace falta el dueño.
        self.assertFalse(dlg.btn_hacer.isEnabled())
        dlg.gafete.setText("VEND-1")
        dlg._autorizar()
        self.assertTrue(dlg.btn_hacer.isEnabled())

    def test_saldo_a_favor_de_mas_de_300_pide_al_dueno(self):
        """2026-12-02 (Daniel: «te doy libertad»): regresar sin llevarse nada."""
        recibido = []
        dlg = self._dialogo(cliente=(7, "Ana"), registrar=lambda d: recibido.append(d),
                            renglones=[cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("450"), False)])
        dlg._mover(0, +1)
        self.assertEqual(dlg.resultado.text(), "A favor $450.00 → Monedero")
        self.assertFalse(dlg.aviso_plazo.isHidden())
        self.assertIn("Quedan $450.00 a favor.", dlg.texto_plazo.text())
        self.assertFalse(dlg.btn_hacer.isEnabled())
        dlg.gafete.setText("VEND-1")
        dlg._autorizar()
        self.assertIn("autorizó el saldo a favor", dlg.texto_plazo.text())
        dlg.btn_hacer.click()
        self.assertTrue(recibido[0]["autorizo_dueno"])

    def test_saldo_a_favor_a_monedero_bloqueado_pide_al_dueno(self):
        """Hueco 7 (2026-12-02): avisa en pantalla y pide el gafete del dueño."""
        consultas = []
        dlg = self._dialogo(cliente=(7, "Ana"),
                            estado_monedero=lambda cid: consultas.append(cid) or "bloqueado")
        dlg._mover(1, +1)                       # $200 a favor, mismo cliente
        self.assertFalse(dlg.aviso_plazo.isHidden())
        self.assertIn("está bloqueado", dlg.texto_plazo.text())
        self.assertFalse(dlg.btn_hacer.isEnabled())
        self.assertEqual(set(consultas), {7})   # se consulta una vez por cliente
        self.assertEqual(len(consultas), 1)

    def test_si_no_se_puede_consultar_el_monedero_no_estorba(self):
        def truena(_cid):
            raise ConnectionError("sin red")
        dlg = self._dialogo(cliente=(7, "Ana"), estado_monedero=truena)
        dlg._mover(1, +1)
        self.assertTrue(dlg.btn_hacer.isEnabled())   # el servicio lo revisa al registrar

    def test_saldo_a_favor_chico_al_mismo_cliente_no_pide_al_dueno(self):
        dlg = self._dialogo(cliente=(7, "Ana"))
        dlg._mover(1, +1)                       # regresa una playera de $200
        self.assertEqual(dlg.resultado.text(), "A favor $200.00 → Monedero")
        self.assertTrue(dlg.aviso_plazo.isHidden())
        self.assertTrue(dlg.btn_hacer.isEnabled())

    def test_fuera_de_plazo_solo_con_el_gafete_del_dueno(self):
        dlg = self._dialogo(dias=20)
        dlg._mover(0, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("450")})
        self.assertFalse(dlg.aviso_plazo.isHidden())
        self.assertFalse(dlg.btn_hacer.isEnabled())
        with patch("pos_uniformes.ui.dialogs.cambio_dialog.QMessageBox.warning") as aviso:
            dlg.gafete.setText("VEND-2")
            dlg._autorizar()
        aviso.assert_called_once()
        dlg.gafete.setText("VEND-1")
        dlg._autorizar()
        self.assertTrue(dlg.btn_hacer.isEnabled())

    def test_liquidacion_sin_cambio_salvo_el_dueno(self):
        """2026-11-12 (Daniel: «solucionemos estos»)."""
        recibido = []
        renglones = [
            cs.RenglonVendido(0, "S1", "Pants", "8", 1, 0, D("200"), True, liquidacion=True),
            cs.RenglonVendido(1, "S2", "Playera", "10", 1, 0, D("200"), True),   # Oferta
        ]
        dlg = self._dialogo(renglones=renglones, registrar=lambda d: recibido.append(d))
        self.assertFalse(dlg.aviso_plazo.isHidden())
        self.assertIn("Liquidación", dlg.texto_plazo.text())
        self.assertFalse(dlg._botones[0][1].isEnabled())
        self.assertTrue(dlg._botones[1][1].isEnabled())
        dlg._mover(0, +1)
        self.assertEqual(dlg.regresa, {})
        dlg._mover(1, +1)                       # la de Oferta sí
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("200")})
        self.assertTrue(dlg.btn_hacer.isEnabled())
        dlg.gafete.setText("VEND-1")
        dlg._autorizar()
        self.assertTrue(dlg._botones[0][1].isEnabled())
        dlg._mover(0, +1)
        self.assertEqual(dlg.regresa, {1: 1, 0: 1})
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("200")})
        dlg.btn_hacer.click()
        self.assertTrue(recibido[0]["autorizo_dueno"])

    def test_si_falla_al_registrar_se_avisa_y_no_cierra(self):
        dlg = self._dialogo(registrar=lambda d: "No hay stock")
        dlg._mover(0, +1)
        dlg.agregar({"sku": "S9", "nombre": "Pants", "talla": "10", "precio": D("450")})
        with patch("pos_uniformes.ui.dialogs.cambio_dialog.QMessageBox.warning") as aviso:
            dlg._hacer()
        aviso.assert_called_once()
        self.assertEqual(dlg.result(), 0)


class VentaFolioConCambioTests(_Qt):
    def test_el_boton_solo_en_ventas(self):
        from datetime import datetime, timezone

        from pos_uniformes.ui.dialogs.venta_folio_dialog import VentaFolioDialog

        venta = SimpleNamespace(
            id=1, tipo="venta", operacion_uuid=None, created_at=datetime(2026, 11, 12, tzinfo=timezone.utc),
            employee_name="Fanny", employee_code="VEND-2", cliente=None, descuento_empleada=False,
            monto_total=D("450"), monto_monedero=None, pago_tarjeta=False, detalle=[],
        )
        llamado = []
        dlg = VentaFolioDialog(venta, al_cambiar=lambda: llamado.append(True))
        self.assertFalse(dlg.btn_cambiar.isHidden())
        dlg.btn_cambiar.click()
        self.assertEqual(llamado, [True])
        venta.tipo = "apartado"
        apartado = VentaFolioDialog(venta, al_cambiar=lambda: None)
        self.assertTrue(apartado.btn_cambiar.isHidden())


class CambioDesdeElKioskoTests(_Base):
    """De punta a punta: la ventana, el registro en la base y el ticket."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _kiosko(self):
        from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

        w = QuickSaleWidget(SimpleNamespace(offline_mode=False, _kiosk_lookup_from_cache=None, _db_online=True))
        w._employee_code = "VEND-3"
        w._employee_name = "Lupita"
        return w

    def test_cambio_con_saldo_a_favor_imprime_su_ticket(self):
        from pos_uniformes.ui.dialogs.cambio_dialog import CambioDialog

        venta = self._venta([self._linea(self.v[0], "450")], "450", cliente=True)
        sesion = self.s

        @contextmanager
        def get_session():
            yield sesion

        nueva = self._linea(self.v[1], "200")
        nueva.pop("cantidad")

        def usar(dlg):
            dlg._mover(0, +1)
            dlg.agregar(nueva)
            dlg._hacer()
            return 1

        w = self._kiosko()
        avisos = []

        def sin_congelar(_padre, texto, trabajo):
            # SQLite en memoria no se comparte entre hilos: aquí corre igual.
            avisos.append(texto)
            return trabajo()

        with patch("pos_uniformes.database.connection.get_session", get_session), \
             patch("pos_uniformes.ui.helpers.sin_congelar.correr_sin_congelar", sin_congelar), \
             patch.object(w, "_en_linea", return_value=True), \
             patch.object(w, "_load_business_info", return_value=("Maximoda", "", "")), \
             patch.object(CambioDialog, "exec", usar), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as imprimir:
            w._hacer_cambio(venta)
        # 2026-12-18: leer y guardar el cambio no traban la pantalla.
        self.assertEqual(avisos, ["Leyendo la venta…", "Guardando el cambio…"])
        imprimir.assert_called_once()
        ticket = imprimir.call_args.args[2][0]
        self.assertIn("Ticket de cambio", ticket)
        self.assertIn("REGRESA", ticket)
        self.assertIn("SE LLEVA", ticket)
        self.assertIn("A FAVOR EN MONEDERO", ticket)
        self.assertIn("$205.00", ticket)
        self.assertIn("$250.00", ticket)        # saldo: 45 + 205
        self.assertEqual(self._stock(self.v[0]), 3)
        self.assertEqual(self._stock(self.v[1]), 2)
        self.assertEqual(self._saldo(), D("250.00"))

    def _ticket_de(self, venta, regresa, lleva, forma=None):
        from pos_uniformes.ui.dialogs.cambio_dialog import CambioDialog

        sesion = self.s

        @contextmanager
        def get_session():
            yield sesion

        def usar(dlg):
            dlg._mover(*regresa)
            dlg.agregar(lleva)
            if forma == "transferencia":
                dlg.btn_transferencia.click()
            dlg._hacer()
            return 1

        w = self._kiosko()
        with patch("pos_uniformes.database.connection.get_session", get_session), \
             patch("pos_uniformes.ui.helpers.sin_congelar.correr_sin_congelar", lambda _p, _t, f: f()), \
             patch.object(w, "_en_linea", return_value=True), \
             patch.object(w, "_load_business_info", return_value=("Maximoda", "", "")), \
             patch.object(CambioDialog, "exec", usar), \
             patch("pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets") as imprimir:
            w._hacer_cambio(venta)
        imprimir.assert_called_once()
        return imprimir.call_args.args[2][0]

    def test_sin_cliente_un_peso_a_favor_imprime_parejo(self):
        """2026-12-18: el caso de Daniel, de punta a punta."""
        venta = self._venta([self._linea(self.v[0], "450")], "450")
        nueva = self._linea(self.v[1], "449")
        nueva.pop("cantidad")
        ticket = self._ticket_de(venta, (0, +1), nueva)
        self.assertIn("A favor (sin abonar):", ticket)
        self.assertIn("Queda parejo", ticket)
        self.assertNotIn("A FAVOR EN MONEDERO", ticket)

    def test_diferencia_por_transferencia_en_el_ticket(self):
        venta = self._venta([self._linea(self.v[0], "200")], "200")
        nueva = self._linea(self.v[1], "450")
        nueva.pop("cantidad")
        ticket = self._ticket_de(venta, (0, +1), nueva, forma="transferencia")
        self.assertIn("PAGA (transferencia):", ticket)


if __name__ == "__main__":
    unittest.main()
