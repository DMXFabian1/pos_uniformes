"""El botón del corte que decide si el pago con tarjeta sale en el ticket (Daniel, 2026-12-25)."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from PyQt6.QtWidgets import QDialog
from sqlalchemy import select

from pos_uniformes.database.models import CajaParametros, LibretaVenta
from pos_uniformes.tests.cortes.test_corte_pagos_de_hoy import _CorteBase


class BotonTarjetaTests(_CorteBase):
    def setUp(self) -> None:
        super().setUp()
        self.s.add(LibretaVenta(
            employee_code="VEND-5", tipo="venta", piezas=1, monto_total=Decimal("705.00"), monto_neto=Decimal("673.27"),
            pago_tarjeta=True, comisiones=1, detalle=[], created_at=datetime.now() - timedelta(hours=1),
        ))
        self.s.commit()

    def _corte(self, *, tocar: bool = False, creado_por: str = "VEND-1", guardar: bool = True):
        """Hace el corte y devuelve (texto del botón, si se ve, ticket impreso)."""
        from pos_uniformes.ui.dialogs.corte_caja_dialog import hacer_corte_caja

        visto: dict = {}
        tickets: list[str] = []

        def _exec(dlg):
            if tocar:
                dlg.tarjeta_sale.click()
            visto["texto"] = dlg.tarjeta_sale.text()
            visto["a_la_vista"] = not dlg.tarjeta_sale.isHidden()
            visto["plegado"] = dlg.mas_opciones.isAncestorOf(dlg.tarjeta_sale)
            return QDialog.DialogCode.Accepted if guardar else QDialog.DialogCode.Rejected

        with (
            patch("pos_uniformes.ui.dialogs.corte_caja_dialog.QDialog.exec", _exec),
            patch("pos_uniformes.ui.dialogs.corte_caja_dialog.QMessageBox.information"),
            patch(
                "pos_uniformes.ui.helpers.ticket_routing_helper.route_tickets",
                lambda _p, _t, textos, **_k: tickets.extend(textos),
            ),
        ):
            hacer_corte_caja(None, creado_por=creado_por)
        return visto, (tickets[0] if tickets else "")

    def _tarjeta_privada(self) -> bool:
        return self.s.scalars(select(LibretaVenta).where(LibretaVenta.pago_tarjeta.is_(True))).one().privado

    def _ocultar_guardado(self, valor: bool) -> None:
        self.s.get(CajaParametros, 1).ocultar_tarjeta = valor
        self.s.commit()

    def test_encendido_sale_en_el_ticket_y_esta_a_la_vista(self) -> None:
        visto, ticket = self._corte()
        self.assertIn("SÍ sale", visto["texto"])
        self.assertTrue(visto["a_la_vista"])
        self.assertFalse(visto["plegado"])   # ya no vive en «Más opciones»
        self.assertIn("Tarjeta, llega (1):", ticket)
        self.assertIn("$673.27", ticket)
        self.assertFalse(self._tarjeta_privada())

    def test_tocarlo_lo_quita_del_ticket_y_se_recuerda(self) -> None:
        visto, ticket = self._corte(tocar=True)
        self.assertIn("NO sale", visto["texto"])
        self.assertNotIn("Tarjeta", ticket)
        self.assertTrue(self._tarjeta_privada())
        self.assertTrue(self.s.get(CajaParametros, 1).ocultar_tarjeta)

    def test_si_estaba_oculta_un_toque_la_regresa_al_ticket(self) -> None:
        self._ocultar_guardado(True)
        visto, ticket = self._corte(tocar=True)
        self.assertIn("SÍ sale", visto["texto"])
        self.assertIn("Tarjeta, llega (1):", ticket)
        self.assertFalse(self.s.get(CajaParametros, 1).ocultar_tarjeta)

    def test_cancelar_no_cambia_nada(self) -> None:
        self._corte(tocar=True, guardar=False)
        self.assertFalse(self.s.get(CajaParametros, 1).ocultar_tarjeta)
        self.assertFalse(self._tarjeta_privada())

    def test_solo_lo_ve_daniel(self) -> None:
        visto, _ticket = self._corte(creado_por="ENC-1", guardar=False)
        self.assertFalse(visto["a_la_vista"])
