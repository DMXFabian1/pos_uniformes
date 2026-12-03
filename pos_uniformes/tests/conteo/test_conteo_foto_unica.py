"""Paso 2 del rediseño de Conteos (2026-12-03): leer los datos una sola vez.

- `conteo_mapa_service.todo` arma las tres capas con una sola lectura y da
  exactamente lo mismo que pedir escuela por escuela y tipo por tipo.
- Las consultas de `todo` no crecen con el número de escuelas.
- La sección Conteos pinta «lo vencido» con lo que trajo su hilo, y el mapa
  recibe los datos ya leídos (`poner_datos`) en lugar de volver a la base.
"""

from __future__ import annotations

import inspect
import sys
import unittest

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from pos_uniformes.database.connection import Base
from pos_uniformes.services.inventario import conteo_mapa_service as m
from pos_uniformes.tests.conteo.test_conteo_jornada_service import _seed, _seed_basicos


def _base(escuelas: int) -> tuple[Session, list]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    s = Session(engine)
    creadas = [_seed(s, f"Escuela {i}", stock=2) for i in range(escuelas)]
    _seed_basicos(s, creadas[0], "Pantalón")
    _seed_basicos(s, creadas[0], "Playera")
    s.commit()
    return s, creadas


def _consultas(session: Session, funcion) -> int:
    n = 0

    def contar(*_a, **_k) -> None:
        nonlocal n
        n += 1

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", contar)
    try:
        funcion()
    finally:
        event.remove(engine, "before_cursor_execute", contar)
    return n


class TodoDeUnJalonTests(unittest.TestCase):
    def test_da_lo_mismo_que_pedir_capa_por_capa(self) -> None:
        s, _ = _base(3)
        nuevo = m.todo(s)
        r = m.resumen(s)
        viejo = {
            **r,
            "detalles": {
                **{f"e{e['escuela_id']}": m.escuela(s, e["escuela_id"]) for e in r["escuelas"]},
                **{f"b{b['tipo_pieza']}": m.basicos(s, b["tipo_pieza"]) for b in r["basicos"]},
            },
        }
        self.assertEqual(nuevo, viejo)
        self.assertEqual(set(nuevo["detalles"]), {*(f"e{e['escuela_id']}" for e in r["escuelas"]), "bPantalón", "bPlayera"})

    def test_las_consultas_no_crecen_con_las_escuelas(self) -> None:
        chica, _ = _base(2)
        grande, _ = _base(8)
        n_chica = _consultas(chica, lambda: m.todo(chica))
        n_grande = _consultas(grande, lambda: m.todo(grande))
        self.assertEqual(n_chica, n_grande)


class SeccionConteosUsaLaMismaLecturaTests(unittest.TestCase):
    def setUp(self) -> None:
        from PyQt6.QtWidgets import QApplication

        self.app = QApplication.instance() or QApplication(sys.argv)

    def test_el_refresco_ya_no_consulta_en_el_hilo_de_la_pantalla(self) -> None:
        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        fuente = inspect.getsource(QuoteSatelliteWindow._refresh_conteos_vista)
        self.assertNotIn("self._refresh_conteos_pendiente()", fuente)
        self.assertIn("escuelas_con_conteo_vencido(session)", fuente)   # va en el hilo
        self.assertIn("lo_que_toca(session, mapa=resumen)", fuente)     # una lectura para los dos

    def _ventana(self):
        from PyQt6.QtWidgets import QLabel

        from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow

        v = type("V", (), {})()
        v.conteos_pendiente_label = QLabel()
        v.tarjetas = {}
        v._conteos_card = lambda clave, valor, sub="": v.tarjetas.__setitem__(clave, (valor, sub))
        v._conteos_pintar_pendiente = QuoteSatelliteWindow._conteos_pintar_pendiente.__get__(v)
        return v

    def test_pinta_lo_vencido_que_trajo_el_hilo(self) -> None:
        from types import SimpleNamespace

        v = self._ventana()
        vencidas = [SimpleNamespace(escuela_nombre=n) for n in ("Uno", "Dos", "Tres")]
        v._conteos_pintar_pendiente(vencidas)
        self.assertEqual(v.tarjetas["por_contar"], ("3", "toca: Uno, Dos y 1 más"))
        self.assertTrue(v.conteos_pendiente_label.isHidden())
        v._conteos_pintar_pendiente([])
        self.assertEqual(v.tarjetas["por_contar"], ("0", "todo al día"))

    def test_sin_red_lo_dice_y_si_fallo_la_lectura_no_toca_la_tarjeta(self) -> None:
        v = self._ventana()
        v._conteos_pintar_pendiente(None, sin_conexion=True)
        self.assertEqual(v.tarjetas["por_contar"], ("—", "sin conexión"))
        self.assertIn("Sin conexion", v.conteos_pendiente_label.text())
        v.tarjetas.clear()
        v._conteos_pintar_pendiente(None)
        self.assertEqual(v.tarjetas, {})

    def test_el_mapa_recibe_lo_leido_sin_volver_a_la_base(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_mapa_dialog import ConteoMapaWidget
        from pos_uniformes.ui.helpers.conteo_mapa_widgets import CapaMapa

        s, _ = _base(2)
        datos = m.todo(s)
        veces = []
        w = ConteoMapaWidget(None, generar=lambda: veces.append(1) or datos, auto=False)
        w.poner_datos(datos)
        self.assertEqual(veces, [])                       # no armó nada por su lado
        self.assertIsInstance(w._capa_widget, CapaMapa)
        self.assertIn("Toca una escuela", w.estado.text())
        self.assertFalse(w.recargar())                    # cuenta como recién armado
        w.close()


if __name__ == "__main__":
    unittest.main()
