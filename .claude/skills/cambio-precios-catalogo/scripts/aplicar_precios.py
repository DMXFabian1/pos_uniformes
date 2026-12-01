"""Cambio de precio de tallas sueltas (por SKU) en la caja, con la bitácora del POS.

Dos modos:
  (nada)       VISTA PREVIA en solo lectura: antes → después, costo y margen, y cómo está
               cada SKU en productos.db. No escribe nada. Es la que se le enseña a Daniel.
  --aplicar    Todo en UNA transacción con `CatalogService.aplicar_cambio_masivo_precio`
               (deja un renglón por talla en `cambio_catalogo`). Firma el primer usuario
               ADMIN activo (o el de --usuario). Si algo falla, no se guarda nada.

Regla de oro: nunca bajar precios. Cada renglón que BAJA necesita su propio
"bajar_autorizado" con la cita textual de Daniel («Sí, a $79»). La cita queda en la
observación de la bitácora SOLO de esa talla (las que suben no la llevan).

Plan (JSON):
{
  "referencia": "PRECIO-2026-11-24",          # obligatoria, con fecha
  "motivo": "Malla Efecto Piel a $79",        # obligatorio, legible
  "observacion": "opcional",
  "cambios": [
    {"sku": "SKU005642", "precio": 79,
     "bajar_autorizado": "Sí, a $79"},        # solo en el renglón que baja: lo que dijo Daniel
    {"variante_id": 1234, "precio": 289}      # también por id de la talla
  ],
  "nota": "texto libre, no se usa (también vale en cada renglón)"
}
Una clave que no se conoce es ERROR. SKU inexistente, precio no numérico, negativo, en 0,
de más de $20,000 (error de dedo) o la misma talla dos veces → ERROR antes de
escribir nada.

productos.db (`Gestor_de_Inventarios/data/productos.db`): la vista previa dice si cada SKU
está ahí y con qué precio. Solo con `--aplicar --igualar-productos-db` se iguala al precio
de la caja (UPDATE + `PRAGMA wal_checkpoint(TRUNCATE)`), DESPUÉS de guardar en la caja.

Uso (desde la raíz del repo):
  "$PY" .claude/skills/cambio-precios-catalogo/scripts/aplicar_precios.py plan.json \\
        [--env-file … | --db-url …] [--aplicar] [--igualar-productos-db] [--usuario admin]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "alta-productos" / "scripts"))
import _comun  # noqa: E402  (pone la raíz del repo en sys.path)

ORIGEN = "Claude (skill cambio-precios-catalogo)"
PRODUCTOS_DB = _comun.RAIZ / "Gestor_de_Inventarios" / "data" / "productos.db"
MARGEN_MINIMO = Decimal("0.40")
CLAVES_PLAN = {"referencia", "motivo", "observacion", "cambios", "nota"}
CLAVES_RENGLON = {"sku", "variante_id", "precio", "bajar_autorizado", "nota"}
CENTAVO = Decimal("0.01")
#: Tope de cordura: ninguna prenda de la tienda vale tanto (la más cara anda en cientos).
#: Un precio así es un error de dedo y, ya guardado, corregirlo pediría bajar_autorizado.
PRECIO_MAXIMO = Decimal("20000")
#: Si el precio nuevo es más del doble del actual, la vista previa lo marca.
SUBIDA_SOSPECHOSA = 2


def falla(msg: str):
    raise SystemExit(f"ERROR: {msg}")


def dinero(valor) -> str:
    if valor is None:
        return "—"
    valor = Decimal(valor).quantize(CENTAVO)
    return f"${valor:,.0f}" if valor == valor.to_integral_value() else f"${valor:,.2f}"


# ── El plan ────────────────────────────────────────────────────────────────

def leer_precio(valor, donde: str) -> Decimal:
    if isinstance(valor, bool) or valor is None:
        falla(f"{donde}: precio inválido {valor!r}.")
    try:
        precio = Decimal(str(valor).strip().lstrip("$").replace(",", ""))
    except InvalidOperation:
        falla(f"{donde}: el precio {valor!r} no es un número.")
    if not precio.is_finite():
        falla(f"{donde}: el precio {valor!r} no es un número.")
    if precio < 0:
        falla(f"{donde}: el precio no puede ser negativo ({valor!r}).")
    if precio == 0:
        falla(f"{donde}: un precio en $0 regala la prenda; si de verdad es eso, hazlo desde el POS.")
    if precio > PRECIO_MAXIMO:
        falla(f"{donde}: ${precio:,.2f} pasa del tope de {dinero(PRECIO_MAXIMO)}; parece error de dedo. "
              "Si de verdad vale eso, hazlo desde el POS.")
    if precio != precio.quantize(CENTAVO):
        falla(f"{donde}: el precio {valor!r} tiene más de 2 decimales.")
    return precio.quantize(CENTAVO)


def validar_plan(plan) -> dict:
    if not isinstance(plan, dict):
        falla("el plan debe ser un objeto JSON.")
    if "bajar_autorizado" in plan:
        falla("«bajar_autorizado» va en CADA renglón que baja, no en el plan: una cita de Daniel "
              "autoriza solo la talla de la que habló.")
    sobran = set(plan) - CLAVES_PLAN
    if sobran:
        falla(f"clave(s) desconocida(s) en el plan: {', '.join(sorted(sobran))}. "
              f"Se aceptan: {', '.join(sorted(CLAVES_PLAN))}.")
    p = {}
    for clave in ("referencia", "motivo"):
        valor = plan.get(clave)
        if not isinstance(valor, str) or not valor.strip():
            falla(f"«{clave}» es obligatoria (texto).")
        p[clave] = valor.strip()
    valor = plan.get("observacion")
    if valor is not None and not isinstance(valor, str):
        falla("«observacion» debe ser texto.")
    p["observacion"] = (valor or "").strip()
    cambios = plan.get("cambios")
    if not isinstance(cambios, list) or not cambios:
        falla("«cambios» debe ser una lista con al menos un renglón.")
    p["cambios"] = []
    for i, r in enumerate(cambios, 1):
        donde = f"renglón {i}"
        if not isinstance(r, dict):
            falla(f"{donde}: debe ser un objeto.")
        sobran = set(r) - CLAVES_RENGLON
        if sobran:
            falla(f"{donde}: clave(s) desconocida(s): {', '.join(sorted(sobran))}. "
                  f"Se aceptan: {', '.join(sorted(CLAVES_RENGLON))}.")
        sku = r.get("sku")
        vid = r.get("variante_id")
        if sku is None and vid is None:
            falla(f"{donde}: falta «sku» o «variante_id».")
        if sku is not None and (not isinstance(sku, str) or not sku.strip()):
            falla(f"{donde}: «sku» debe ser texto.")
        if vid is not None and (isinstance(vid, bool) or not isinstance(vid, int)):
            falla(f"{donde}: «variante_id» debe ser un número entero.")
        if "precio" not in r:
            falla(f"{donde}: falta «precio».")
        nombre = sku.strip().upper() if sku else f"variante_id {vid}"
        cita = r.get("bajar_autorizado")
        if cita is not None and (not isinstance(cita, str) or not cita.strip()):
            falla(f"{donde} ({nombre}): «bajar_autorizado» vacío: pon la cita textual de Daniel "
                  "o quita la clave.")
        p["cambios"].append({
            "n": i,
            "sku": sku.strip().upper() if sku else None,
            "variante_id": vid,
            "precio": leer_precio(r["precio"], f"{donde} ({nombre})"),
            "bajar_autorizado": cita.strip() if cita else "",
        })
    return p


def resolver(session, p: dict, *, bloquear: bool = False) -> list[dict]:
    """Cada renglón a UNA talla de la caja. Lee lo último (populate_existing)."""
    from sqlalchemy import func, select

    from pos_uniformes.database.models import Variante

    filas = []
    vistas: dict[int, int] = {}
    for c in p["cambios"]:
        q = select(Variante)
        if c["sku"]:
            q = q.where(func.upper(Variante.sku) == c["sku"])
        if c["variante_id"] is not None:
            q = q.where(Variante.id == c["variante_id"])
        if bloquear:
            q = q.with_for_update()
        v = session.scalars(q.execution_options(populate_existing=True)).first()
        if v is None:
            if c["sku"] and c["variante_id"] is not None:
                falla(f"renglón {c['n']}: el SKU {c['sku']} no es la variante_id {c['variante_id']} "
                      "(o no existe).")
            falla(f"renglón {c['n']}: no existe {'el SKU ' + c['sku'] if c['sku'] else 'la variante_id ' + str(c['variante_id'])} en la caja.")
        if v.id in vistas:
            falla(f"renglón {c['n']}: {v.sku} ya viene en el renglón {vistas[v.id]}; deja uno solo.")
        vistas[v.id] = c["n"]
        antes = Decimal(v.precio_venta).quantize(CENTAVO)
        costo = Decimal(v.costo_referencia).quantize(CENTAVO) if v.costo_referencia is not None else None
        filas.append({
            "n": c["n"], "id": v.id, "sku": v.sku,
            "prenda": v.producto.nombre if v.producto else "?",
            "talla": v.talla, "color": v.color,
            "activo": bool(v.activo) and bool(getattr(v.producto, "activo", True)),
            "antes": antes, "despues": c["precio"], "costo": costo,
            "bajar_autorizado": c["bajar_autorizado"],
        })
    return filas


def margen(precio: Decimal, costo: Decimal | None) -> Decimal | None:
    if costo is None or precio <= 0:
        return None
    return (precio - costo) / precio


# ── productos.db ───────────────────────────────────────────────────────────

def leer_productos_db(ruta: Path, skus: list[str]) -> dict[str, Decimal] | None:
    """{sku: precio} de los que están en productos.db; None si no hay archivo."""
    if not ruta.is_file():
        return None
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    try:
        marcas = ",".join("?" * len(skus))
        filas = con.execute(f"select upper(sku), precio from productos where upper(sku) in ({marcas})",
                            [s.upper() for s in skus]).fetchall()
    finally:
        con.close()
    return {sku: Decimal(str(precio or 0)).quantize(CENTAVO) for sku, precio in filas}


def igualar_productos_db(ruta: Path, precios: dict[str, Decimal]) -> int:
    con = sqlite3.connect(str(ruta))
    try:
        n = 0
        with con:
            for sku, precio in precios.items():
                n += con.execute(
                    "UPDATE productos SET precio=?, last_modified=CURRENT_TIMESTAMP WHERE upper(sku)=?",
                    (float(precio), sku.upper()),
                ).rowcount
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return n


# ── Vista previa ───────────────────────────────────────────────────────────

def mostrar(filas: list[dict], pdb: dict[str, Decimal] | None, ruta_pdb: Path, *, titulo: str) -> dict:
    print(f"\n{titulo}")
    print("| SKU | prenda | talla | antes | después | costo | margen | productos.db |")
    print("|---|---|---|---|---|---|---|---|")
    avisos = []
    cuenta = {"suben": 0, "bajan": 0, "igual": 0}
    for f in filas:
        if f["despues"] > f["antes"]:
            cuenta["suben"] += 1
            flecha = "↑"
        elif f["despues"] < f["antes"]:
            cuenta["bajan"] += 1
            flecha = "↓"
        else:
            cuenta["igual"] += 1
            flecha = "="
        m = margen(f["despues"], f["costo"])
        txt_m = "—" if m is None else f"{m * 100:.0f} %"
        if m is not None and m < MARGEN_MINIMO:
            txt_m += " ⚠"
            avisos.append(f"{f['sku']}: margen {m * 100:.0f} % a {dinero(f['despues'])} "
                          f"(costo {dinero(f['costo'])}); el mínimo es {MARGEN_MINIMO * 100:.0f} % sobre precio.")
        if pdb is None:
            txt_p = "sin archivo"
        elif f["sku"].upper() in pdb:
            txt_p = dinero(pdb[f["sku"].upper()])
        else:
            txt_p = "no está"
        if not f["activo"]:
            avisos.append(f"{f['sku']}: la talla o el producto está INACTIVO en la caja.")
        if f["antes"] > 0 and f["despues"] > f["antes"] * SUBIDA_SOSPECHOSA:
            avisos.append(f"{f['sku']}: sube de {dinero(f['antes'])} a {dinero(f['despues'])}, más del doble; "
                          "revisa que no sea error de dedo.")
        if f["bajar_autorizado"] and f["despues"] >= f["antes"]:
            avisos.append(f"{f['sku']}: trae «bajar_autorizado» pero no baja; la cita no se usa.")
        prenda = f["prenda"] + ("" if f["color"] in (None, "", "Sin color") else f" ({f['color']})")
        print(f"| {f['sku']} | {prenda} | {f['talla']} | {dinero(f['antes'])} | "
              f"{dinero(f['despues'])} {flecha} | {dinero(f['costo'])} | {txt_m} | {txt_p} |")
    print(f"\nResumen: {cuenta['suben']} suben · {cuenta['bajan']} bajan · {cuenta['igual']} sin cambio.")
    if pdb is None:
        print(f"productos.db: no encontré {ruta_pdb}; no hay nada que igualar.")
    else:
        faltan = [f["sku"] for f in filas if f["sku"].upper() not in pdb]
        if faltan:
            print(f"productos.db: no están {', '.join(faltan)} (las prendas generales nuevas suelen no "
                  "estar); para esos no hay nada que igualar.")
        distintos = [f["sku"] for f in filas
                     if f["sku"].upper() in pdb and pdb[f["sku"].upper()] != f["despues"]]
        cuenta["pdb_distintos"] = len(distintos)
        if distintos:
            print(f"productos.db: {len(distintos)} SKU quedarían distintos a la caja; "
                  "se igualan con --aplicar --igualar-productos-db.")
    cuenta.setdefault("pdb_distintos", 0)
    for a in avisos:
        print(f"⚠ {a}")
    return cuenta


def revisar_regla_de_oro(filas: list[dict]) -> None:
    sin_cita = [f for f in filas if f["despues"] < f["antes"] and not f["bajar_autorizado"]]
    if sin_cita:
        lista = ", ".join(f"{f['sku']} {dinero(f['antes'])}→{dinero(f['despues'])}" for f in sin_cita)
        falla(f"regla de oro: nunca bajar precios. Bajan sin autorización {len(sin_cita)}: {lista}. "
              "Solo si Daniel lo pidió explícitamente: agrega a CADA uno de esos renglones "
              "\"bajar_autorizado\": \"<lo que dijo, tal cual>\". No se aplicó nada.")


def observacion_bitacora(p: dict, cita: str = "") -> str:
    partes = [ORIGEN]
    if p["observacion"]:
        partes.append(p["observacion"])
    if cita:
        partes.append(f"Bajar autorizado por Daniel: «{cita}»")
    return " · ".join(partes)


def grupos_por_observacion(p: dict, cambian: list[dict]) -> list[tuple[str, list[dict]]]:
    """Las que suben van juntas sin cita; cada cita de baja va con sus tallas y nada más."""
    grupos: dict[str, list[dict]] = {}
    for f in cambian:
        cita = f["bajar_autorizado"] if f["despues"] < f["antes"] else ""
        grupos.setdefault(cita, []).append(f)
    return [(observacion_bitacora(p, cita), fs) for cita, fs in grupos.items()]


# ── main ───────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    _comun.agregar_argumentos_db(ap)
    ap.add_argument("--aplicar", action="store_true", help="guardar en la caja (una transacción)")
    ap.add_argument("--igualar-productos-db", action="store_true",
                    help="con --aplicar: igualar productos.db al precio de la caja")
    ap.add_argument("--productos-db", default=str(PRODUCTOS_DB), help="ruta de productos.db (pruebas)")
    ap.add_argument("--usuario", help="username del ADMIN que firma (por defecto, el primer ADMIN activo)")
    args = ap.parse_args(argv)
    if args.igualar_productos_db and not args.aplicar:
        falla("--igualar-productos-db va con --aplicar (la vista previa no escribe nada).")

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        falla(f"no pude leer el plan: {exc}")
    p = validar_plan(plan)
    ruta_pdb = Path(args.productos_db).expanduser()

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from pos_uniformes.database.models import RolUsuario, Usuario
    from pos_uniformes.services.catalogo.catalog_service import CatalogService

    # 1) Vista previa: siempre, en solo lectura.
    lector = _comun.motor(args, solo_lectura=True)
    with Session(lector) as s:
        filas = resolver(s, p)
        s.rollback()
    lector.dispose()
    pdb = leer_productos_db(ruta_pdb, [f["sku"] for f in filas])
    cuenta = mostrar(filas, pdb, ruta_pdb, titulo=f"{p['referencia']} — {p['motivo']}")
    revisar_regla_de_oro(filas)
    for f in filas:
        if f["despues"] < f["antes"]:
            print(f"Bajar {f['sku']} autorizado por Daniel: «{f['bajar_autorizado']}» "
                  "(va en la bitácora de esa talla).")
    if not args.aplicar:
        if cuenta["suben"] + cuenta["bajan"] == 0:
            print("\nVISTA PREVIA: todas las tallas ya tienen ese precio en la caja; no hay nada que aplicar.")
            if cuenta["pdb_distintos"]:
                print("Solo falta igualar productos.db: --aplicar --igualar-productos-db "
                      "(la caja no se toca).")
            return 0
        print("\nVISTA PREVIA: no se cambió nada. Con el OK de Daniel: el mismo comando con --aplicar"
              + (" --igualar-productos-db." if cuenta["pdb_distintos"] else "."))
        return 0

    # 2) Aplicar: se vuelve a leer y validar dentro de la transacción.
    print("\n── APLICANDO ──")
    engine = _comun.motor(args)
    cambian: list[dict] = []
    with Session(engine) as session:
        try:
            filas = resolver(session, p, bloquear=True)
            revisar_regla_de_oro(filas)
            cambian = [f for f in filas if f["despues"] != f["antes"]]
            if cambian:
                q = select(Usuario).where(Usuario.rol == RolUsuario.ADMIN, Usuario.activo.is_(True))
                if args.usuario:
                    q = q.where(Usuario.username == args.usuario)
                admin = session.scalar(q.order_by(Usuario.id).limit(1))
                if admin is None:
                    falla(f"no hay usuario ADMIN activo{' «' + args.usuario + '»' if args.usuario else ''} "
                          "para firmar el cambio.")
                res = {"aplicadas": 0, "suben": 0, "bajan": 0}
                for observacion, grupo in grupos_por_observacion(p, cambian):
                    parcial = CatalogService.aplicar_cambio_masivo_precio(
                        session, admin,
                        referencia=p["referencia"], motivo=p["motivo"],
                        observacion=observacion,
                        precios_por_variante=[(f["id"], f["despues"]) for f in grupo],
                    )
                    for k in res:
                        res[k] += parcial[k]
                session.commit()
                print(f"\n✓ Guardado en la caja (firma {admin.username}): {res['aplicadas']} talla(s) · "
                      f"{res['suben']} suben · {res['bajan']} bajan · {len(filas) - len(cambian)} sin cambio.")
            else:
                session.rollback()
                print("\nTodas las tallas ya tienen ese precio en la caja: no se escribió nada.")
        except BaseException:
            session.rollback()
            print("\n✗ Falló: no se guardó nada en la caja.")
            raise
        filas = resolver(session, p)
        session.rollback()
    for f in filas:
        print(f"  {f['sku']} {f['prenda']} {f['talla']}: queda en {dinero(f['antes'])}")

    # 3) productos.db, ya con la caja guardada.
    pdb = leer_productos_db(ruta_pdb, [f["sku"] for f in filas])
    if pdb is None:
        print(f"productos.db: no encontré {ruta_pdb}; nada que igualar.")
        return 0
    distintos = {f["sku"]: f["antes"] for f in filas
                 if f["sku"].upper() in pdb and pdb[f["sku"].upper()] != f["antes"]}
    for f in filas:
        estado = ("no está" if f["sku"].upper() not in pdb
                  else f"{dinero(pdb[f['sku'].upper()])}" + (" (distinto)" if f["sku"] in distintos else " (igual)"))
        print(f"  productos.db {f['sku']}: {estado}")
    if not distintos:
        print("productos.db: nada que igualar.")
    elif args.igualar_productos_db:
        n = igualar_productos_db(ruta_pdb, distintos)
        print(f"✓ productos.db: {n} SKU igualado(s) a la caja (y wal_checkpoint).")
    else:
        print(f"productos.db: {len(distintos)} SKU distinto(s); se igualan con --igualar-productos-db.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
