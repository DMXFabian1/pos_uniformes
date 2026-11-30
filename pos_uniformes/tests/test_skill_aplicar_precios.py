"""El script de la skill cambio-precios-catalogo (`aplicar_precios.py`, 2026-11-29).

Contra una mini caja en un archivo SQLite y una productos.db temporal: nunca la caja
ni el productos.db del repo.
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pos_uniformes.database.models import CambioCatalogo, Variante
from tests._ayuda_mini_caja import MiniCaja

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / ".claude" / "skills" / "cambio-precios-catalogo" / "scripts" / "aplicar_precios.py"
PRODUCTOS_DB_REAL = RAIZ / "Gestor_de_Inventarios" / "data" / "productos.db"


def _cargar():
    spec = importlib.util.spec_from_file_location("skill_aplicar_precios", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


precios = _cargar()


@pytest.fixture
def entorno(tmp_path):
    ruta = tmp_path / "caja.db"
    engine = create_engine(f"sqlite:///{ruta}")
    caja = MiniCaja(engine)
    # Una talla con costo para el margen: Pants Suelto Miguel Hidalgo, talla 4 ($245).
    suelto = caja.s.scalars(select(Variante).where(
        Variante.producto_id == caja.productos[("Miguel Hidalgo", "Pants Suelto")].id,
        Variante.talla == "4")).one()
    suelto.costo_referencia = Decimal("180")
    caja.s.commit()
    tallas = {
        (v.producto.nombre, v.talla): v.sku
        for v in caja.s.scalars(select(Variante)).all()
    }
    caja.s.close()
    engine.dispose()

    pdb = tmp_path / "productos.db"
    con = sqlite3.connect(pdb)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("create table productos (sku text primary key, nombre text, precio real, last_modified timestamp)")
    sku_2pz_4 = tallas[("Pants 2pz Deportivo Miguel Hidalgo", "4")]
    con.execute("insert into productos values (?, 'Pants 2pz', 485, '2026-01-01 00:00:00')", (sku_2pz_4,))
    con.commit()
    con.close()

    url = f"sqlite:///{ruta}"
    return {"url": url, "pdb": pdb, "tmp": tmp_path, "tallas": tallas, "suelto": suelto.sku,
            "sku_2pz_4": sku_2pz_4}


def plan(entorno, nombre="plan.json", **datos) -> str:
    datos.setdefault("referencia", "PRECIO-2026-11-29")
    datos.setdefault("motivo", "prueba de la skill")
    ruta = entorno["tmp"] / nombre
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return str(ruta)


def correr(entorno, ruta_plan, *extra):
    return precios.main([ruta_plan, "--db-url", entorno["url"], "--productos-db", str(entorno["pdb"]), *extra])


def precio_en_caja(entorno, sku) -> Decimal:
    engine = create_engine(entorno["url"])
    with Session(engine) as s:
        valor = s.scalar(select(Variante.precio_venta).where(Variante.sku == sku))
    engine.dispose()
    return Decimal(valor)


def bitacora(entorno) -> list[CambioCatalogo]:
    engine = create_engine(entorno["url"])
    with Session(engine) as s:
        filas = s.scalars(select(CambioCatalogo).order_by(CambioCatalogo.id)).all()
        s.expunge_all()
    engine.dispose()
    return filas


def precio_en_pdb(entorno, sku):
    con = sqlite3.connect(entorno["pdb"])
    try:
        return con.execute("select precio, last_modified from productos where sku=?", (sku,)).fetchone()
    finally:
        con.close()


def test_nunca_usa_el_productos_db_del_repo(entorno):
    assert entorno["pdb"].resolve() != PRODUCTOS_DB_REAL.resolve()


def test_vista_previa_no_escribe(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    assert correr(entorno, plan(entorno, cambios=[{"sku": sku, "precio": 499}])) == 0
    salida = capsys.readouterr().out
    assert "VISTA PREVIA" in salida
    assert "$485" in salida and "$499" in salida
    assert "1 suben · 0 bajan · 0 sin cambio" in salida
    assert precio_en_caja(entorno, sku) == Decimal("485")
    assert bitacora(entorno) == []
    assert precio_en_pdb(entorno, sku)[0] == 485


def test_baja_sin_autorizacion_es_error_y_no_cambia_nada(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 450}])
    with pytest.raises(SystemExit, match="regla de oro"):
        correr(entorno, ruta, "--aplicar")
    assert precio_en_caja(entorno, sku) == Decimal("485")
    assert bitacora(entorno) == []


def test_baja_con_autorizacion_aplica_y_deja_la_cita(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    ruta = plan(entorno, observacion="pedido de Daniel",
                cambios=[{"sku": sku, "precio": 450, "bajar_autorizado": "Sí, a $450"}])
    assert correr(entorno, ruta, "--aplicar") == 0
    assert precio_en_caja(entorno, sku) == Decimal("450")
    filas = bitacora(entorno)
    assert len(filas) == 1
    assert filas[0].campo == "precio_venta"
    assert "«Sí, a $450»" in filas[0].observacion
    assert "PRECIO-2026-11-29" in filas[0].observacion
    assert "Claude (skill cambio-precios-catalogo)" in filas[0].observacion
    salida = capsys.readouterr().out
    assert "0 suben · 1 bajan" in salida
    # Sin --igualar-productos-db, productos.db no se toca (solo se avisa).
    assert precio_en_pdb(entorno, sku)[0] == 485
    assert "--igualar-productos-db" in salida


def test_sube_normal_por_sku_y_por_variante_id(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    otro = entorno["tallas"][("Pants 2pz Deportivo Miguel Hidalgo", "6")]
    engine = create_engine(entorno["url"])
    with Session(engine) as s:
        vid = s.scalar(select(Variante.id).where(Variante.sku == otro))
    engine.dispose()
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 499}, {"variante_id": vid, "precio": "499.50"}])
    assert correr(entorno, ruta, "--aplicar") == 0
    assert precio_en_caja(entorno, sku) == Decimal("499")
    assert precio_en_caja(entorno, otro) == Decimal("499.50")
    filas = bitacora(entorno)
    assert len(filas) == 2
    assert all("Bajar autorizado" not in (f.observacion or "") for f in filas)
    assert "2 suben · 0 bajan" in capsys.readouterr().out


def test_sin_cambios_no_escribe(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    assert correr(entorno, plan(entorno, cambios=[{"sku": sku, "precio": 485}]), "--aplicar") == 0
    assert "no se escribió nada" in capsys.readouterr().out
    assert bitacora(entorno) == []


def test_aplica_solo_los_que_cambian(entorno):
    sku = entorno["sku_2pz_4"]
    otro = entorno["tallas"][("Pants 2pz Deportivo Miguel Hidalgo", "6")]
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 485}, {"sku": otro, "precio": 495}])
    assert correr(entorno, ruta, "--aplicar") == 0
    assert len(bitacora(entorno)) == 1
    assert precio_en_caja(entorno, otro) == Decimal("495")


@pytest.mark.parametrize(
    "cambios, mensaje",
    [
        ([{"sku": "SKU999999", "precio": 100}], "no existe"),
        ([{"sku": "SKU000001", "precio": -5}], "negativo"),
        ([{"sku": "SKU000001", "precio": "caro"}], "no es un número"),
        ([{"sku": "SKU000001", "precio": 0}], r"\$0"),
        ([{"sku": "SKU000001", "precio": 499}, {"sku": "sku000001", "precio": 505}], "ya viene"),
        ([{"sku": "SKU000001", "precio": 499, "talla": "4"}], "desconocida"),
        ([{"sku": "SKU000001"}], "falta «precio»"),
        ([{"sku": "SKU000001", "precio": 1e30}], "tope"),
        ([{"sku": "SKU000001", "precio": "99999999999"}], "tope"),
        ([{"sku": "SKU000001", "precio": 20000.01}], "tope"),
        ([{"sku": "SKU000001", "precio": "499.999"}], "2 decimales"),
    ],
)
def test_errores_antes_de_escribir(entorno, cambios, mensaje):
    antes = precio_en_caja(entorno, "SKU000001")
    with pytest.raises(SystemExit, match=mensaje):
        correr(entorno, plan(entorno, cambios=cambios), "--aplicar")
    assert precio_en_caja(entorno, "SKU000001") == antes
    assert bitacora(entorno) == []


def test_un_error_en_un_renglon_no_aplica_los_demas(entorno):
    sku = entorno["sku_2pz_4"]
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 499}, {"sku": "SKU999999", "precio": 100}])
    with pytest.raises(SystemExit):
        correr(entorno, ruta, "--aplicar")
    assert precio_en_caja(entorno, sku) == Decimal("485")


def test_plan_con_clave_desconocida_o_sin_referencia(entorno):
    with pytest.raises(SystemExit, match="desconocida"):
        correr(entorno, plan(entorno, precio_nuevo=1, cambios=[{"sku": "SKU000001", "precio": 499}]))
    with pytest.raises(SystemExit, match="referencia"):
        correr(entorno, plan(entorno, referencia="", cambios=[{"sku": "SKU000001", "precio": 499}]))
    with pytest.raises(SystemExit, match="vacío"):
        correr(entorno, plan(entorno, cambios=[{"sku": "SKU000001", "precio": 499, "bajar_autorizado": " "}]))
    # En el plan ya no vale: una cita autoriza solo su renglón.
    with pytest.raises(SystemExit, match="CADA renglón"):
        correr(entorno, plan(entorno, bajar_autorizado="Sí", cambios=[{"sku": "SKU000001", "precio": 499}]))


def test_igualar_productos_db_actualiza_la_copia(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 505}, {"sku": entorno["suelto"], "precio": 255}])
    assert correr(entorno, ruta, "--aplicar", "--igualar-productos-db") == 0
    precio, modificado = precio_en_pdb(entorno, sku)
    assert precio == 505
    assert modificado != "2026-01-01 00:00:00"
    salida = capsys.readouterr().out
    assert f"productos.db {entorno['suelto']}: no está" in salida
    assert "1 SKU igualado" in salida
    # Sin -wal pendiente: el checkpoint lo vació.
    wal = Path(str(entorno["pdb"]) + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0


def test_igualar_sin_aplicar_es_error(entorno):
    with pytest.raises(SystemExit, match="--aplicar"):
        correr(entorno, plan(entorno, cambios=[{"sku": "SKU000001", "precio": 499}]), "--igualar-productos-db")


def test_avisa_margen_bajo(entorno, capsys):
    # Costo 180: a $255 el margen es 29 % (< 40 %).
    correr(entorno, plan(entorno, cambios=[{"sku": entorno["suelto"], "precio": 255}]))
    salida = capsys.readouterr().out
    assert "margen 29 %" in salida
    assert "⚠" in salida


def test_usuario_que_no_es_admin_no_firma(entorno):
    sku = entorno["sku_2pz_4"]
    with pytest.raises(SystemExit, match="ADMIN"):
        correr(entorno, plan(entorno, cambios=[{"sku": sku, "precio": 499}]), "--aplicar", "--usuario", "caja")
    assert precio_en_caja(entorno, sku) == Decimal("485")


def test_la_cita_autoriza_solo_su_renglon(entorno, capsys):
    # Un plan mixto: baja una talla con su cita y sube otra.
    sku = entorno["sku_2pz_4"]
    otro = entorno["tallas"][("Pants 2pz Deportivo Miguel Hidalgo", "6")]
    tercero = entorno["tallas"][("Pants 2pz Deportivo Miguel Hidalgo", "8")]
    antes_tercero = precio_en_caja(entorno, tercero)
    # Otra talla que baja sin su propia cita frena todo el plan.
    ruta = plan(entorno, cambios=[
        {"sku": sku, "precio": 450, "bajar_autorizado": "Sí, a $450"},
        {"sku": tercero, "precio": str(antes_tercero - 10)},
    ])
    with pytest.raises(SystemExit, match=f"regla de oro.*{tercero}"):
        correr(entorno, ruta, "--aplicar")
    assert precio_en_caja(entorno, sku) == Decimal("485")
    assert bitacora(entorno) == []

    ruta = plan(entorno, nombre="mixto.json", cambios=[
        {"sku": sku, "precio": 450, "bajar_autorizado": "Sí, a $450"},
        {"sku": otro, "precio": 999},
    ])
    capsys.readouterr()
    assert correr(entorno, ruta, "--aplicar") == 0
    assert "1 suben · 1 bajan" in capsys.readouterr().out
    obs = [f.observacion or "" for f in bitacora(entorno)]
    assert len(obs) == 2
    assert sum("«Sí, a $450»" in o for o in obs) == 1
    # La que sube no lleva la cita.
    engine = create_engine(entorno["url"])
    with Session(engine) as s:
        vid_otro = s.scalar(select(Variante.id).where(Variante.sku == otro))
        obs_otro = s.scalar(select(CambioCatalogo.observacion).where(CambioCatalogo.entidad_id == vid_otro))
    engine.dispose()
    assert "Bajar autorizado" not in obs_otro


def test_cita_en_renglon_que_no_baja_se_avisa(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    correr(entorno, plan(entorno, cambios=[{"sku": sku, "precio": 499, "bajar_autorizado": "Sí"}]))
    assert "no baja; la cita no se usa" in capsys.readouterr().out


def test_avisa_subida_de_mas_del_doble(entorno, capsys):
    sku = entorno["sku_2pz_4"]
    correr(entorno, plan(entorno, cambios=[{"sku": sku, "precio": 4850}]))
    assert "más del doble" in capsys.readouterr().out


def test_vista_previa_sin_cambios_no_sugiere_aplicar(entorno, capsys):
    otro = entorno["tallas"][("Pants 2pz Deportivo Miguel Hidalgo", "6")]
    precio = precio_en_caja(entorno, otro)
    correr(entorno, plan(entorno, cambios=[{"sku": otro, "precio": str(precio)}]))
    salida = capsys.readouterr().out
    assert "no hay nada que aplicar" in salida
    assert "--aplicar" not in salida.split("no hay nada que aplicar")[1]


def test_vista_previa_sin_cambios_pero_productos_db_distinto(entorno, capsys):
    # La caja manda: si productos.db está más ALTO, igualar lo baja allá.
    sku = entorno["sku_2pz_4"]
    con = sqlite3.connect(entorno["pdb"])
    con.execute("update productos set precio=999 where sku=?", (sku,))
    con.commit()
    con.close()
    ruta = plan(entorno, cambios=[{"sku": sku, "precio": 485}])
    correr(entorno, ruta)
    assert "la caja no se toca" in capsys.readouterr().out
    assert correr(entorno, ruta, "--aplicar", "--igualar-productos-db") == 0
    assert precio_en_pdb(entorno, sku)[0] == 485
    assert bitacora(entorno) == []
