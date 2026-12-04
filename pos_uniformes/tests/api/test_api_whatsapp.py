"""Centro de WhatsApp por la API (para Arasaka, 2026-12-04).

Solo el dueño (VEND-1); las mismas reglas que la ventana de la Oficina; lo
que escribe se firma con el ADMIN y solo conectado a la tienda.
"""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pos_uniformes.api.dependencies import get_current_employee, get_db
from pos_uniformes.api.main import app
from pos_uniformes.database.connection import Base
from pos_uniformes.database.models import (
    Cliente,
    Empleada,
    LibretaVenta,
    Monedero,
    MonederoMovimiento,
    RolUsuario,
    Usuario,
    WhatsappMensaje,
)
from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw

URL = "/api/v1/whatsapp"


class ApiWhatsappTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.s = sessionmaker(bind=engine)()
        self.s.add_all([
            Empleada(codigo="VEND-1", nombre_completo="Daniel Fabian", activo=True),
            Empleada(codigo="VEND-4", nombre_completo="Stayce", activo=True),
            Usuario(username="admin", nombre_completo="Admin", password_hash="x", rol=RolUsuario.ADMIN, activo=True),
        ])
        self.s.flush()
        ahora = datetime.now(timezone.utc)
        self.clientas = []
        for i, nombre in enumerate(["Ana López", "Bety Ruiz"]):
            c = Cliente(codigo_cliente=f"CLI-{i:06d}", nombre=nombre, telefono=f"44200000{i:02d}")
            self.s.add(c)
            self.s.flush()
            self.s.add(LibretaVenta(employee_code="VEND-4", employee_name="S", tipo="venta", monto_total=Decimal(1),
                                    monto_neto=Decimal(1), operacion_uuid=str(uuid.uuid4()), detalle=[],
                                    cliente_id=c.id, created_at=ahora - timedelta(days=5)))
            self.clientas.append(c)
        m = Monedero(cliente_id=self.clientas[0].id, estado="activo")
        self.s.add(m)
        self.s.flush()
        self.s.add(MonederoMovimiento(monedero_id=m.id, tipo="cashback", monto=Decimal("32.80"),
                                      idempotency_key=str(uuid.uuid4()), expira_at=ahora + timedelta(days=365),
                                      created_at=ahora - timedelta(hours=2)))
        self.s.commit()
        app.dependency_overrides[get_db] = lambda: self.s
        self.client = TestClient(app)
        for p in (patch("pos_uniformes.api.routers.movil._modo_servidor", return_value="tienda"),
                  patch.object(cw, "en_horario", return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        self._como("VEND-1")

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.s.close()

    def _como(self, codigo: str) -> None:
        emp = self.s.query(Empleada).filter(Empleada.codigo == codigo).one()
        app.dependency_overrides[get_current_employee] = lambda: (emp, None)

    def test_una_empleada_no_entra(self) -> None:
        self._como("VEND-4")
        self.assertEqual(self.client.get(f"{URL}/resumen").status_code, 403)
        self.assertEqual(self.client.get(f"{URL}/avisos").status_code, 403)

    def test_resumen_y_reglas(self) -> None:
        d = self.client.get(f"{URL}/resumen").json()
        self.assertEqual(d["avisos_por_mandar"], 1)
        self.assertEqual(d["reglas"]["dias_entre_promos"], 14)
        self.assertEqual(d["reglas"]["max_promos_30_dias"], 2)

    def test_aviso_de_monedero_con_enlace_y_marcarlo(self) -> None:
        avisos = self.client.get(f"{URL}/avisos").json()["avisos"]
        self.assertEqual(len(avisos), 1)
        a = avisos[0]
        self.assertIn("$32.80", a["texto"])
        self.assertTrue(a["url"].startswith("https://wa.me/524420000000?text="))
        self.assertEqual(a["telefono_final"], "0000")
        r = self.client.post(f"{URL}/avisos/marcar", json={"clave": a["clave"], "estado": "enviado"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get(f"{URL}/avisos").json()["avisos"], [])
        r = self.client.post(f"{URL}/avisos/marcar", json={"clave": a["clave"], "estado": "enviado"})
        self.assertEqual(r.status_code, 404)

    def test_campana_completa_con_las_mismas_reglas(self) -> None:
        aud = self.client.post(f"{URL}/audiencia", json={"texto": "Hola {cliente}"}).json()
        self.assertEqual(aud["recibiran"], 2)
        self.assertTrue(aud["ejemplo"]["texto"].endswith(cw.PIE_BAJA))
        cid = self.client.post(f"{URL}/campanas", json={"nombre": "Regreso", "texto": "Hola {cliente}"}).json()["id"]
        d = self.client.get(f"{URL}/campanas/{cid}").json()
        self.assertEqual(d["faltan"], 2)
        primera = d["siguiente"]
        self.assertIsNone(d["puede_enviar"])
        self.assertIn("wa.me", primera["url"])
        r = self.client.post(f"{URL}/campanas/{cid}/marcar", json={"cliente_id": primera["cliente_id"], "estado": "enviado"})
        self.assertEqual(r.status_code, 200, r.text)
        segunda = self.client.get(f"{URL}/campanas/{cid}").json()["siguiente"]
        r = self.client.post(f"{URL}/campanas/{cid}/marcar", json={"cliente_id": segunda["cliente_id"], "estado": "baja"})
        self.assertEqual(r.status_code, 200, r.text)
        d = self.client.get(f"{URL}/campanas/{cid}").json()
        self.assertEqual((d["hechas"], d["faltan"], d["siguiente"]), (2, 0, None))
        self.assertEqual([b["cliente_id"] for b in self.client.get(f"{URL}/bajas").json()["bajas"]],
                         [segunda["cliente_id"]])
        # Otra campaña hoy: la primera descansa (14 días) y la segunda está de baja.
        otra = self.client.post(f"{URL}/campanas", json={"nombre": "Otra", "texto": "Hola"}).json()["id"]
        self.assertEqual(self.client.get(f"{URL}/campanas/{otra}").json()["faltan"], 0)
        estados = [m.estado for m in self.s.scalars(select(WhatsappMensaje).order_by(WhatsappMensaje.id))]
        self.assertEqual(estados, ["enviado", "saltado"])
        self.assertEqual(len(self.client.get(f"{URL}/historial").json()["historial"]), 2)

    def test_quitar_baja_pide_motivo(self) -> None:
        cid = self.clientas[1].id
        self.assertEqual(self.client.post(f"{URL}/bajas", json={"cliente_id": cid}).status_code, 200)
        self.assertEqual(self.client.post(f"{URL}/bajas/{cid}/quitar", json={"motivo": ""}).status_code, 422)
        r = self.client.post(f"{URL}/bajas/{cid}/quitar", json={"motivo": "Ella lo pidió"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"{URL}/bajas").json()["bajas"], [])

    def test_la_lista_de_gafetes_trae_el_codigo_para_encontrar_al_dueno(self) -> None:
        lista = self.client.get("/api/v1/auth/employees").json()
        self.assertIn("VEND-1", [e["codigo"] for e in lista])

    def test_en_la_copia_de_la_casa_solo_se_consulta(self) -> None:
        with patch("pos_uniformes.api.routers.movil._modo_servidor", return_value="casa"):
            self.assertEqual(self.client.get(f"{URL}/avisos").status_code, 200)
            r = self.client.post(f"{URL}/campanas", json={"nombre": "x", "texto": "y"})
            self.assertEqual(r.status_code, 409)


if __name__ == "__main__":
    unittest.main()
