"""Skill entradas-inventario: el primer conteo de una talla y «contado»: «hace N min».

Lecciones del 2026-11-29 (Chamarra Tipo Malboro y Yellowstone): unas chamarras que estaban
en un bulto de bodega y nunca se capturaron entraron con un conteo. La vista previa avisaba
«⚠ el conteo mueve +16 piezas; confírmalo», que en una talla dada de alta con 0 y sin un solo
movimiento es ruido: es su primera existencia. Y Daniel dijo cuántas había sin decir la hora.

Con una mini caja SQLite (tests/_ayuda_mini_caja.py). La consulta de tallas del script
(`_inventario.filas`) es de PostgreSQL, así que la talla se arma a mano y se prueban
`vista_previa`, `nunca_movida`, `parse_cuando` y la guarda de `main` directo.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude" / "skills" / "entradas-inventario" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import _inventario as inv  # noqa: E402
import aplicar_inventario as ap  # noqa: E402

from pos_uniformes.database.models import MovimientoInventario, TipoMovimientoInventario  # noqa: E402
from tests._ayuda_mini_caja import MiniCaja  # noqa: E402

AVISO_MUEVE = "el conteo mueve +16 piezas; confírmalo"


@pytest.fixture
def caja(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'mini_caja.db'}")
    mc = MiniCaja(engine)
    yield mc, engine
    mc.s.close()
    engine.dispose()


def _talla(mc: MiniCaja, indice: int = 0):
    return mc.productos[("Miguel Hidalgo", "Pants 2pz")].variantes[indice]


def _fila(v) -> dict:
    """Lo que `_inventario.filas` daría para la talla (sin cajas)."""
    return {"id": v.id, "sku": v.sku, "producto_id": v.producto_id, "producto": v.producto.nombre,
            "talla": v.talla, "color": v.color, "escuela": "", "stock_actual": int(v.stock_actual),
            "bodega": 0, "piso": 0}


def _plan(fila: dict, hay: int, contado: datetime, relativo: str | None = None, entra: int = 0) -> dict:
    entradas = ([{"tipo": "llegada", "n": 1, "referencia": "maquilador", "caja": None,
                  "items": [{"fila": fila, "cantidad": entra, "a_caja": 0, "costo": None}]}] if entra else [])
    return {"entradas": entradas, "recalcular": False,
            "conteo": {"contado": contado, "incluye_entradas": True, "omitidos": [], "relativo": relativo,
                       "items": [{"fila": fila, "hay": hay, "notas": "", "viejos": []}]}}


def _mover(mc: MiniCaja, v, tipo, cantidad: int, antes: int, cuando: datetime) -> None:
    mc.s.add(MovimientoInventario(variante_id=v.id, tipo_movimiento=tipo, cantidad=cantidad,
                                  stock_anterior=antes, stock_posterior=antes + cantidad,
                                  referencia="prueba", creado_por="VEND-1", created_at=cuando))
    mc.s.commit()


def _hace(minutos: int) -> datetime:
    return datetime.now(inv.ZONA) - timedelta(minutes=minutos)


# ── «primera existencia» ────────────────────────────────────────────────────

def test_talla_en_cero_sin_movimientos_es_primera_existencia_sin_alerta(caja, capsys):
    mc, engine = caja
    v = _talla(mc)
    with engine.connect() as c:
        assert ap.nunca_movida(c, v.id) is True
        avisos = ap.vista_previa(c, _plan(_fila(v), 16, _hace(120)))
    salida = capsys.readouterr().out
    assert f"· {v.sku}" in salida
    assert "primera existencia: esta talla nunca tuvo entrada ni conteo" in salida
    assert AVISO_MUEVE not in salida
    assert "⚠" not in salida
    assert avisos == []


def test_talla_con_historia_sigue_avisando(caja, capsys):
    mc, engine = caja
    v = _talla(mc)
    hace_dias = datetime.now(inv.ZONA) - timedelta(days=5)
    _mover(mc, v, TipoMovimientoInventario.ENTRADA_COMPRA, 5, 0, hace_dias)
    _mover(mc, v, TipoMovimientoInventario.SALIDA_VENTA, -5, 5, hace_dias + timedelta(hours=1))
    with engine.connect() as c:
        assert ap.nunca_movida(c, v.id) is False
        avisos = ap.vista_previa(c, _plan(_fila(v), 16, _hace(120)))
    salida = capsys.readouterr().out
    assert f"⚠ {v.sku}" in salida and AVISO_MUEVE in salida
    assert "primera existencia" not in salida
    assert any(AVISO_MUEVE in a for a in avisos)


def test_sin_movimientos_pero_con_existencia_sigue_avisando(caja, capsys):
    """La regla es «en 0 y sin movimientos»: una talla que dice 3 sin historia no es primera existencia."""
    mc, engine = caja
    v = _talla(mc, 1)
    v.stock_actual = 3
    mc.s.commit()
    with engine.connect() as c:
        avisos = ap.vista_previa(c, _plan(_fila(v), 19, _hace(120)))
    salida = capsys.readouterr().out
    assert AVISO_MUEVE in salida
    assert "primera existencia" not in salida
    assert len(avisos) == 1


def test_talla_nueva_con_entrada_en_el_plan_sigue_avisando_el_descuadre(caja, capsys):
    """Llegaron 30 y contó 16 después de acomodar: faltan 14. No es «primera existencia»: el plan le da entrada."""
    mc, engine = caja
    v = _talla(mc)
    with engine.connect() as c:
        avisos = ap.vista_previa(c, _plan(_fila(v), 16, _hace(120), entra=30))
    salida = capsys.readouterr().out
    assert "primera existencia" not in salida
    assert any("el conteo mueve -14 piezas; confírmalo" in a for a in avisos)


def test_talla_nueva_contada_en_cero_no_dice_primera_existencia(caja, capsys):
    """Contar 0 en una talla en 0 no le da existencia: ni línea informativa ni ⚠."""
    mc, engine = caja
    v = _talla(mc)
    with engine.connect() as c:
        avisos = ap.vista_previa(c, _plan(_fila(v), 0, _hace(120)))
    salida = capsys.readouterr().out
    assert "primera existencia" not in salida
    assert not any("el conteo mueve" in a for a in avisos)


# ── «contado»: «hace N min» ──────────────────────────────────────────────────

@pytest.mark.parametrize("texto, minutos", [("hace 2 min", 2), ("Hace 15 minutos", 15), ("hace 1 minuto", 1)])
def test_hace_n_min_da_la_hora_de_la_tienda_menos_n(texto, minutos):
    antes = datetime.now(inv.ZONA)
    momento = inv.parse_cuando(texto)
    despues = datetime.now(inv.ZONA)
    assert momento.tzinfo is not None and momento.utcoffset() == antes.utcoffset()
    assert momento.second == 0 and momento.microsecond == 0
    esperado_min = (antes - timedelta(minutes=minutos)).replace(second=0, microsecond=0)
    esperado_max = (despues - timedelta(minutes=minutos)).replace(second=0, microsecond=0)
    assert esperado_min <= momento <= esperado_max
    assert momento < despues


@pytest.mark.parametrize("valor", [None, "", "ahora", "AHORA", "hace 0 min", "hace dos min", "hace -3 min",
                                   "hace 5 horas", "hace 241 min", "hace 99999999999 min"])
def test_ahora_y_hace_mal_escrito_se_rechazan(valor):
    with pytest.raises(SystemExit, match="ERROR"):
        inv.parse_cuando(valor)


def test_hora_futura_se_rechaza():
    futuro = (datetime.now(inv.ZONA) + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")
    with pytest.raises(SystemExit, match="futuro"):
        inv.parse_cuando(futuro)


def test_hora_fija_sigue_funcionando():
    assert inv.parse_cuando("2026-11-19 18:30") == datetime(2026, 11, 19, 18, 30, tzinfo=inv.ZONA)
    assert inv.minutos_atras("2026-11-19 18:30") is None


def test_vista_previa_imprime_la_hora_que_quedo(caja, capsys):
    mc, engine = caja
    v = _talla(mc)
    momento = inv.parse_cuando("hace 2 min")
    with engine.connect() as c:
        ap.vista_previa(c, _plan(_fila(v), 12, momento, relativo="hace 2 min"))
    salida = capsys.readouterr().out
    assert f"«hace 2 min» quedó en {momento:%Y-%m-%d %H:%M}" in salida
    assert f'"contado": "{momento:%Y-%m-%d %H:%M}"' in salida


@pytest.mark.parametrize("modo", ["--aplicar", "--ensayo"])
def test_aplicar_con_hace_n_min_se_detiene_antes_de_conectarse(tmp_path, monkeypatch, modo):
    """Al aplicar minutos después, «hace 2 min» sería otra hora que la que vio Daniel."""
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"conteo": {"contado": "hace 2 min", "items": [{"sku": "SKU000001", "hay": 3}]}}),
                    encoding="utf-8")
    base = tmp_path / "no_debe_crearse.db"
    monkeypatch.setattr(sys, "argv", ["aplicar_inventario.py", str(plan), "--db-url", f"sqlite:///{base}", modo])
    with pytest.raises(SystemExit, match="solo sirve para la vista previa"):
        ap.main()
    assert not base.exists()
