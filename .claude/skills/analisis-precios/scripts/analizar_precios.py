"""Revisa los precios de la caja y dice qué está fuera de lugar. SOLO LECTURA.

Lo usa la skill «analisis-precios» (guardada en la cuenta de Daniel; ver el
README de esta carpeta). No escribe en la base: se conecta con
`default_transaction_read_only=on`. Lo único que escribe, y solo con `--plan`,
son dos archivos en la carpeta que se le diga:

  plan_normalizar.json   el plan para `cambio-precios-catalogo/scripts/aplicar_precios.py`
                         (solo SUBE: regla de oro), que es quien escribe en la caja
                         con vista previa, OK de Daniel y bitácora en cambio_catalogo.
  respaldo_precios.csv   el precio actual de cada talla del plan, para deshacerlo.

Secciones (`--secciones`, por defecto todas):
  escalera   prendas de escuela cuyo precio no es el de las demás escuelas de su
             pieza y nivel (talla por talla). Si la pieza tiene dos escaleras
             parejas (Pants 2pz de secundaria), lo dice y no propone nada.
  tallas     prendas donde una talla más grande cuesta menos que una más chica.
  cinco_nueve precios que no terminan en 5 o 9 (y no son el de las demás escuelas).
  margen     tallas con costo capturado y margen menor al 40 % sobre el precio.
  raros      precios en $0, con centavos o de más de $5,000.
  rebajas    Oferta o Liquidación activas cuyo «antes» ya no es el precio normal,
             o que no rebajan nada.
  gestor     tallas cuyo precio en productos.db (Gestor) no es el de la caja.

Uso (desde la raíz del repo, con el Python del proyecto):
  "$PY" .claude/skills/analisis-precios/scripts/analizar_precios.py --env-file "<env de la caja>"
        [--secciones escalera,tallas] [--pieza "Playera"] [--nivel Primaria] [--escuela "UVEG"]
        [--top 30] [--plan <carpeta>]
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "alta-productos" / "scripts"))
import _comun  # noqa: E402  (conexión, --env-file, raíz del repo en sys.path)

SECCIONES = ("escalera", "tallas", "cinco_nueve", "margen", "raros", "rebajas", "gestor")
MARGEN_MINIMO = Decimal("0.40")
PRECIO_RARO = Decimal("5000")
PRODUCTOS_DB = _comun.RAIZ / "Gestor_de_Inventarios" / "data" / "productos.db"
#: Una segunda escalera con al menos este % de las prendas = «dos escaleras».
DOS_ESCALERAS = 0.30


@dataclass(frozen=True)
class Talla:
    variante_id: int
    sku: str
    talla: str
    color: str
    precio: Decimal
    costo: Decimal | None
    producto_id: int
    prenda: str
    escuela: str
    pieza: str
    nivel: str


def _texto(v) -> str:
    return str(v or "").strip()


def _sin_acentos(t: str) -> str:
    from pos_uniformes.utils.text_normalization import normalize_text_unicode

    return normalize_text_unicode(t).lower()


def _peso(p) -> str:
    p = Decimal(p)
    return f"${p:,.0f}" if p == p.to_integral_value() else f"${p:,.2f}"


def leer(session, args) -> list[Talla]:
    from sqlalchemy import select

    from pos_uniformes.database.models import Escuela, NivelEducativo, Producto, TipoPieza, Variante
    from pos_uniformes.services.catalogo.catalogo_valores_service import forma_oficial_talla

    stmt = (
        select(Variante.id, Variante.sku, Variante.talla, Variante.color, Variante.precio_venta,
               Variante.costo_referencia, Producto.id, Producto.nombre, Escuela.nombre,
               TipoPieza.nombre, NivelEducativo.nombre)
        .join(Producto, Producto.id == Variante.producto_id)
        .outerjoin(Escuela, Escuela.id == Producto.escuela_id)
        .outerjoin(TipoPieza, TipoPieza.id == Producto.tipo_pieza_id)
        .outerjoin(NivelEducativo, NivelEducativo.id == Producto.nivel_educativo_id)
        .where(Producto.activo.is_(True), Variante.activo.is_(True))
    )
    filas = []
    for vid, sku, talla, color, precio, costo, pid, nombre, esc, pieza, nivel in session.execute(stmt).all():
        filas.append(Talla(
            int(vid), _texto(sku), forma_oficial_talla(talla), _texto(color), Decimal(precio or 0),
            Decimal(costo) if costo is not None else None, int(pid), _texto(nombre),
            _texto(esc) or "(general)", _texto(pieza), _texto(nivel),
        ))
    if args.pieza:
        filas = [f for f in filas if _sin_acentos(f.pieza) == _sin_acentos(args.pieza)]
    if args.nivel:
        filas = [f for f in filas if _sin_acentos(f.nivel) == _sin_acentos(args.nivel)]
    return filas


def _filtro_escuela(filas: list[Talla], escuela: str | None) -> list[Talla]:
    if not escuela:
        return filas
    clave = _sin_acentos(escuela)
    return [f for f in filas if clave in _sin_acentos(f.escuela)]


# ── escalera ─────────────────────────────────────────────────────────────────
def escaleras(filas: list[Talla]):
    """Por (pieza, nivel) de escuela: la moda por talla y si hay dos escaleras.

    Cada prenda cuenta una vez por talla (si una talla tiene dos colores, con
    su precio más alto), igual que `precio_sugerido_service.precios_de_la_base`."""
    from pos_uniformes.services.precio_sugerido_service import moda

    por_prenda: dict[tuple[str, str], dict[int, dict[str, Decimal]]] = defaultdict(lambda: defaultdict(dict))
    for f in filas:
        if f.escuela == "(general)" or not f.pieza or f.precio <= 0:
            continue
        actual = por_prenda[(f.pieza, f.nivel)][f.producto_id].get(f.talla)
        if actual is None or f.precio > actual:
            por_prenda[(f.pieza, f.nivel)][f.producto_id][f.talla] = f.precio
    resultado = {}
    for clave, prendas in por_prenda.items():
        conteo: dict[str, Counter] = defaultdict(Counter)
        for tallas in prendas.values():
            for t, p in tallas.items():
                conteo[t][p] += 1
        modas = {t: moda(c) for t, c in conteo.items()}
        # Dos escaleras: la escalera completa (precio por talla) más común y la segunda.
        firmas = Counter(tuple(sorted(t.items())) for t in prendas.values())
        comunes = firmas.most_common(2)
        dos = (
            len(comunes) == 2 and len(prendas) >= 4
            and comunes[1][1] >= max(2, DOS_ESCALERAS * len(prendas))
        )
        resultado[clave] = {"modas": modas, "conteo": conteo, "prendas": len(prendas), "dos_escaleras": dos}
    return resultado


def seccion_escalera(filas, esc, args, plan: list[dict]) -> None:
    print("\n## Escalera: precios distintos a los de las demás escuelas")
    abajo: dict[tuple, list] = defaultdict(list)
    arriba: dict[tuple, list] = defaultdict(list)
    for f in _filtro_escuela(filas, args.escuela):
        info = esc.get((f.pieza, f.nivel))
        if not info or f.escuela == "(general)":
            continue
        m = info["modas"].get(f.talla)
        veces = info["conteo"][f.talla][m] if m is not None else 0
        if m is None or veces < 3 or f.precio == m:
            continue  # sin con quién comparar (menos de 3 prendas con ese precio)
        destino = abajo if f.precio < m else arriba
        destino[(f.escuela, f.prenda, f.pieza, f.nivel)].append((f, m))
    dos = sorted({k for k, v in esc.items() if v["dos_escaleras"]})
    if dos:
        print("⚠ Dos escaleras (no se normaliza sin preguntar): "
              + "; ".join(f"{p} {n or 'sin nivel'}" for p, n in dos))
    for titulo, grupo, sube in (("Más BARATAS que las demás (candidatas a subir)", abajo, True),
                                ("Más CARAS que las demás (¿excepción de la escuela?)", arriba, False)):
        print(f"\n### {titulo}: {len(grupo)} prendas")
        for i, ((escuela, prenda, pieza, nivel), tallas) in enumerate(sorted(grupo.items())):
            dos_esc = esc[(pieza, nivel)]["dos_escaleras"]
            if i < args.top:
                detalle = ", ".join(f"{f.talla} {_peso(f.precio)}→{_peso(m)}" for f, m in
                                    sorted(tallas, key=lambda x: _clave_talla(x[0].talla)))
                marca = " ⚠dos escaleras" if dos_esc else ""
                print(f"- {escuela} · {prenda} ({pieza}, {nivel}){marca}: {detalle}")
            if sube and not dos_esc:
                for f, m in tallas:
                    plan.append({"sku": f.sku, "precio": float(m), "_antes": float(f.precio),
                                 "_que": f"{escuela} · {prenda} · {f.talla} {f.color}"})
        if len(grupo) > args.top:
            print(f"  … y {len(grupo) - args.top} más (--top para ver más, --escuela/--pieza para filtrar)")


def _clave_talla(t):
    from pos_uniformes.services.talla_orden_service import clave_talla

    return clave_talla(t)


# ── tallas ───────────────────────────────────────────────────────────────────
def seccion_tallas(filas, args) -> None:
    print("\n## Tallas: una talla más grande cuesta menos que una más chica")
    por_prenda: dict[tuple, dict[str, Decimal]] = defaultdict(dict)
    for f in _filtro_escuela(filas, args.escuela):
        clave = (f.escuela, f.prenda, f.color)
        por_prenda[clave][f.talla] = max(f.precio, por_prenda[clave].get(f.talla, Decimal(0)))
    malas = []
    for clave, tallas in sorted(por_prenda.items()):
        orden = sorted(tallas.items(), key=lambda tp: _clave_talla(tp[0]))
        saltos = [(a, b) for a, b in zip(orden, orden[1:]) if b[1] < a[1]]
        if saltos:
            malas.append((clave, saltos))
    print(f"{len(malas)} prendas")
    for (escuela, prenda, color), saltos in malas[: args.top]:
        txt = ", ".join(f"{a[0]} {_peso(a[1])} > {b[0]} {_peso(b[1])}" for a, b in saltos)
        print(f"- {escuela} · {prenda} {color}: {txt}")
    if len(malas) > args.top:
        print(f"  … y {len(malas) - args.top} más")


# ── 5 o 9 ────────────────────────────────────────────────────────────────────
def seccion_cinco_nueve(filas, esc, args) -> None:
    from pos_uniformes.services.precio_sugerido_service import redondeo_5_9, termina_en_5_o_9

    print("\n## Precios que no terminan en 5 o 9 (solo sugerencia, hacia arriba)")
    raros = []
    for f in _filtro_escuela(filas, args.escuela):
        if f.precio <= 0 or termina_en_5_o_9(f.precio):
            continue
        info = esc.get((f.pieza, f.nivel))
        if info and info["modas"].get(f.talla) == f.precio:
            continue  # ya es el de las demás escuelas (corbata $70, camiseta $52)
        raros.append(f)
    agrupado: dict[tuple, list[Talla]] = defaultdict(list)
    for f in raros:
        agrupado[(f.escuela, f.prenda)].append(f)
    print(f"{len(raros)} tallas en {len(agrupado)} prendas")
    for (escuela, prenda), tallas in sorted(agrupado.items())[: args.top]:
        precios = sorted({f.precio for f in tallas})
        txt = ", ".join(f"{_peso(p)} (¿{_peso(redondeo_5_9(p))}?)" for p in precios)
        print(f"- {escuela} · {prenda}: {txt}")
    if len(agrupado) > args.top:
        print(f"  … y {len(agrupado) - args.top} más")


# ── margen ───────────────────────────────────────────────────────────────────
def seccion_margen(filas, args) -> None:
    print("\n## Margen menor al 40 % (solo tallas con costo capturado)")
    con_costo = [f for f in _filtro_escuela(filas, args.escuela) if f.costo and f.costo > 0 and f.precio > 0]
    total = len(_filtro_escuela(filas, args.escuela))
    print(f"Cobertura de costos: {len(con_costo)} de {total} tallas"
          + (" (muy baja: no sacar conclusiones de la tienda entera)" if total and len(con_costo) < 0.3 * total else ""))
    bajos = sorted(((f, (f.precio - f.costo) / f.precio) for f in con_costo
                    if (f.precio - f.costo) / f.precio < MARGEN_MINIMO), key=lambda x: x[1])
    for f, m in bajos[: args.top]:
        print(f"- {f.sku} {f.escuela} · {f.prenda} {f.talla}: precio {_peso(f.precio)}, costo {_peso(f.costo)}, "
              f"margen {m:.0%}")
    if len(bajos) > args.top:
        print(f"  … y {len(bajos) - args.top} más")


# ── raros ────────────────────────────────────────────────────────────────────
def seccion_raros(filas, args) -> None:
    print("\n## Precios raros ($0, con centavos o de más de $5,000)")
    raros = [f for f in _filtro_escuela(filas, args.escuela)
             if f.precio <= 0 or f.precio != f.precio.to_integral_value() or f.precio > PRECIO_RARO]
    print(f"{len(raros)} tallas")
    for f in raros[: args.top]:
        print(f"- {f.sku} {f.escuela} · {f.prenda} {f.talla} {f.color}: {_peso(f.precio)}")


# ── rebajas ──────────────────────────────────────────────────────────────────
def seccion_rebajas(session, filas, args) -> None:
    from sqlalchemy import select

    from pos_uniformes.database.models import RebajaProducto

    print("\n## Oferta y Liquidación activas que ya no cuadran")
    por_id = {f.variante_id: f for f in _filtro_escuela(filas, args.escuela)}
    malas = []
    for vid, tipo, precio, antes in session.execute(
        select(RebajaProducto.variante_id, RebajaProducto.tipo, RebajaProducto.precio, RebajaProducto.precio_antes)
        .where(RebajaProducto.activa.is_(True))
    ).all():
        f = por_id.get(int(vid))
        if f is None:
            continue
        if Decimal(precio) >= f.precio:
            malas.append((f, tipo, precio, antes, "no rebaja: su precio es igual o mayor al normal"))
        elif Decimal(antes) != f.precio:
            malas.append((f, tipo, precio, antes, f"el «antes» ({_peso(antes)}) ya no es el normal"))
    print(f"{len(malas)} tallas")
    for f, tipo, precio, antes, por_que in malas[: args.top]:
        print(f"- {f.sku} {f.escuela} · {f.prenda} {f.talla}: {tipo} {_peso(precio)}, normal {_peso(f.precio)} — {por_que}")


# ── gestor ───────────────────────────────────────────────────────────────────
def seccion_gestor(filas, args) -> None:
    print("\n## productos.db (Gestor) distinto a la caja (la caja manda)")
    if not PRODUCTOS_DB.is_file():
        print(f"No está {PRODUCTOS_DB}")
        return
    con = sqlite3.connect(f"file:{PRODUCTOS_DB}?mode=ro", uri=True)
    try:
        gestor = {str(s).strip(): p for s, p in con.execute("select sku, precio from productos")}
    finally:
        con.close()
    distintos = [(f, gestor[f.sku]) for f in _filtro_escuela(filas, args.escuela)
                 if f.sku in gestor and gestor[f.sku] is not None and Decimal(str(gestor[f.sku])) != f.precio]
    print(f"{len(distintos)} tallas (se igualan con `aplicar_precios.py --igualar-productos-db`)")
    for f, p in distintos[: args.top]:
        print(f"- {f.sku} {f.escuela} · {f.prenda} {f.talla}: caja {_peso(f.precio)}, productos.db {_peso(Decimal(str(p)))}")


# ── plan ─────────────────────────────────────────────────────────────────────
def escribir_plan(plan: list[dict], carpeta: str) -> None:
    destino = Path(carpeta).expanduser()
    if _comun.RAIZ in destino.resolve().parents or destino.resolve() == _comun.RAIZ:
        raise SystemExit("ERROR: --plan va en el scratchpad, no dentro del repo (es público).")
    destino.mkdir(parents=True, exist_ok=True)
    hoy = date.today().isoformat()
    cambios = [{"sku": r["sku"], "precio": r["precio"], "nota": r["_que"]} for r in plan]
    (destino / "plan_normalizar.json").write_text(json.dumps({
        "referencia": f"PRECIO-{hoy}",
        "motivo": "Normalizar a la escalera de las demás escuelas",
        "observacion": "Claude (skill analisis-precios): sube al precio que más se repite en su pieza, nivel y talla",
        "cambios": cambios,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    with (destino / "respaldo_precios.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["sku", "precio_antes", "precio_plan", "que"])
        for r in plan:
            w.writerow([r["sku"], r["_antes"], r["precio"], r["_que"]])
    print(f"\nPlan: {len(cambios)} tallas que SUBEN → {destino / 'plan_normalizar.json'}")
    print(f"Respaldo de los precios actuales → {destino / 'respaldo_precios.csv'}")
    print("Quitar del plan lo que Daniel no quiera, y pasarlo por aplicar_precios.py (vista previa primero).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _comun.agregar_argumentos_db(ap)
    ap.add_argument("--secciones", default=",".join(SECCIONES))
    ap.add_argument("--pieza", help="solo esta pieza (Playera, Pants 2pz…)")
    ap.add_argument("--nivel", help="solo este nivel (Primaria, Secundaria…)")
    ap.add_argument("--escuela", help="solo prendas de esta escuela (parte del nombre; se compara contra todas)")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--plan", help="carpeta (fuera del repo) donde escribir plan_normalizar.json y respaldo_precios.csv")
    args = ap.parse_args(argv)
    pedidas = [s.strip() for s in args.secciones.split(",") if s.strip()]
    malas = [s for s in pedidas if s not in SECCIONES]
    if malas:
        ap.error(f"secciones desconocidas: {', '.join(malas)} (valen: {', '.join(SECCIONES)})")
    if args.plan and "escalera" not in pedidas:
        ap.error("--plan necesita la sección escalera")

    from sqlalchemy.orm import Session

    engine = _comun.motor(args, solo_lectura=True)
    plan: list[dict] = []
    with Session(engine) as session:
        filas = leer(session, args)
        print(f"{len(filas)} tallas activas"
              + (f" · pieza {args.pieza}" if args.pieza else "") + (f" · nivel {args.nivel}" if args.nivel else "")
              + (f" · escuela «{args.escuela}»" if args.escuela else ""))
        esc = escaleras(filas)
        if "escalera" in pedidas:
            seccion_escalera(filas, esc, args, plan)
        if "tallas" in pedidas:
            seccion_tallas(filas, args)
        if "cinco_nueve" in pedidas:
            seccion_cinco_nueve(filas, esc, args)
        if "margen" in pedidas:
            seccion_margen(filas, args)
        if "raros" in pedidas:
            seccion_raros(filas, args)
        if "rebajas" in pedidas:
            seccion_rebajas(session, filas, args)
        if "gestor" in pedidas:
            seccion_gestor(filas, args)
    if args.plan:
        escribir_plan(plan, args.plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
