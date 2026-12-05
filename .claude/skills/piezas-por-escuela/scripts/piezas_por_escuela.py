"""Qué piezas tiene cada escuela, cuántas hay y cómo se mueven. SOLO LECTURA.

Lo usa la skill «piezas-por-escuela» (guardada en la cuenta de Daniel; ver el
README de esta carpeta). Se conecta con `default_transaction_read_only=on` y
no escribe nada. No hace cuentas propias: junta lo que ya saben los servicios
del POS, así que las cifras cuadran con sus pantallas.

  escuela_piezas_service.catalogo_por_escuela   prendas, tallas, precio y existencia
                                                 (propias + generales de su uniforme)
  hermanos_service.comparar_escuela              «ya tiene / le falta» contra su nivel
  hermanos_service.escuelas_sin_pieza            qué escuelas no tienen una pieza
  escuela_estado_service.estado_de               conteo, vendido, pedido y lo que
                                                 pidieron y no había (últimos N días)

Tres formas:
  (sin opciones)            todas las escuelas en una tabla: tipos de pieza, prendas,
                            tallas, piezas en existencia, agotadas y en negativo.
  --escuela "UVEG"          la ficha de una escuela, pieza por pieza, con lo que le
                            falta, lo vendido y lo que pidieron y no había.
  --pieza Chaleco --nivel Primaria   qué escuelas del nivel no tienen esa pieza.

Uso (desde la raíz del repo, con el Python del proyecto):
  "$PY" .claude/skills/piezas-por-escuela/scripts/piezas_por_escuela.py --env-file "<env de la caja>"
        [--escuela TEXTO] [--nivel N] [--pieza P] [--dias 30] [--tallas] [--top 60]
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "alta-productos" / "scripts"))
import _comun  # noqa: E402  (conexión, --env-file, raíz del repo en sys.path)


def _norm(t: object) -> str:
    from pos_uniformes.utils.text_normalization import normalize_text_unicode

    return normalize_text_unicode(str(t or "")).lower().strip()


def _peso(p) -> str:
    return f"${Decimal(p or 0):,.0f}"


def _filas(session) -> list[dict]:
    from pos_uniformes.services.escuelas.escuela_piezas_service import CATALOGO_COLUMNAS, catalogo_por_escuela

    from sqlalchemy import select

    from pos_uniformes.database.models import ConjuntoComponente

    conjuntos = set(session.scalars(select(ConjuntoComponente.conjunto_id)).all())
    filas = [dict(zip(CATALOGO_COLUMNAS, f)) for f in catalogo_por_escuela(session)]
    for f in filas:
        # Pants 3pz y Chamarra con receta: su existencia sale de sus piezas, no se cuenta.
        f["conjunto"] = f["producto_id"] in conjuntos
    # Tallas dadas de baja no cuentan; una prenda sin tallas sí sale (se nota que no tiene).
    return [f for f in filas if f["variante_id"] is None or f["v_activo"]]


def _resumen(filas: list[dict]) -> dict:
    r = {"piezas": set(), "prendas": set(), "tallas": 0, "existencia": 0, "agotadas": 0, "negativas": 0,
         "valor": Decimal(0), "sin_tallas": set()}
    for f in filas:
        r["piezas"].add(f["tipo_pieza"])
        r["prendas"].add(f["producto_id"])
        if f["variante_id"] is None:
            r["sin_tallas"].add(f["nombre_base"])
            continue
        r["tallas"] += 1
        if f["conjunto"]:
            continue
        stock = int(f["stock_actual"] or 0)
        r["existencia"] += max(0, stock)
        r["agotadas"] += stock == 0
        r["negativas"] += stock < 0
        r["valor"] += max(0, stock) * Decimal(f["precio_venta"] or 0)
    return r


def _escuela_id(session, texto: str) -> tuple[int, str]:
    from sqlalchemy import select

    from pos_uniformes.database.models import Escuela

    todas = session.execute(select(Escuela.id, Escuela.nombre).where(Escuela.activo.is_(True))).all()
    clave = _norm(texto)
    exacta = [e for e in todas if _norm(e[1]) == clave]
    parecidas = exacta or [e for e in todas if clave in _norm(e[1])]
    if len(parecidas) == 1:
        return int(parecidas[0][0]), str(parecidas[0][1])
    if not parecidas:
        raise SystemExit(f"No hay escuela activa que se llame como «{texto}».")
    nombres = "; ".join(sorted(str(e[1]) for e in parecidas))
    raise SystemExit(f"«{texto}» coincide con varias escuelas: {nombres}. Escribir el nombre completo.")


# ── todas ────────────────────────────────────────────────────────────────────
def todas(session, args) -> None:
    filas = _filas(session)
    if args.nivel:
        filas = [f for f in filas if _norm(f["nivel"]) == _norm(args.nivel)]
    grupos: dict[tuple, list] = defaultdict(list)
    for f in filas:
        grupos[(f["escuela"], f["nivel"])].append(f)
    print(f"\n## Piezas por escuela{' · ' + args.nivel if args.nivel else ''}: {len(grupos)} escuela-nivel")
    print("Existencia = piezas en tienda+bodega (las negativas cuentan como 0). Prendas generales del uniforme incluidas;\n"
          "Pants 3pz y Chamarra con receta no cuentan en existencia ni agotadas (se arman de sus piezas).")
    print("| Escuela | Nivel | Tipos de pieza | Prendas | Tallas | Existencia | Agotadas | En negativo | Valor a precio |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    orden = sorted(grupos.items(), key=lambda kv: (-_resumen(kv[1])["agotadas"], kv[0]))
    for (escuela, nivel), fs in orden[: args.top]:
        r = _resumen(fs)
        print(f"| {escuela} | {nivel} | {len(r['piezas'])} | {len(r['prendas'])} | {r['tallas']} | "
              f"{r['existencia']} | {r['agotadas']} | {r['negativas']} | {_peso(r['valor'])} |")
    if len(orden) > args.top:
        print(f"… y {len(orden) - args.top} más (--top)")
    t = _resumen(filas)
    print(f"\nTotal (una prenda general cuenta en cada escuela que la usa): {t['tallas']} tallas, "
          f"{t['agotadas']} agotadas, {t['negativas']} en negativo.")


# ── una escuela ──────────────────────────────────────────────────────────────
def ficha(session, args) -> None:
    from pos_uniformes.services import hermanos_service
    from pos_uniformes.services.escuelas import escuela_estado_service

    eid, nombre = _escuela_id(session, args.escuela)
    filas = [f for f in _filas(session) if f["escuela_id"] == eid]
    niveles = sorted({f["nivel"] for f in filas})
    if args.nivel:
        filas = [f for f in filas if _norm(f["nivel"]) == _norm(args.nivel)]
    print(f"\n# {nombre} ({', '.join(niveles) or 'sin prendas'})")
    r = _resumen(filas)
    print(f"{len(r['piezas'])} tipos de pieza · {len(r['prendas'])} prendas · {r['tallas']} tallas · "
          f"{r['existencia']} piezas en existencia ({_peso(r['valor'])} a precio de venta) · "
          f"{r['agotadas']} tallas agotadas · {r['negativas']} en negativo")

    por_pieza: dict[tuple, list] = defaultdict(list)
    for f in filas:
        por_pieza[(f["nivel"], f["tipo_pieza"], f["nombre_base"], f["producto_escuela_id"] is None)].append(f)
    print("\n## Pieza por pieza")
    print("| Nivel | Pieza | Prenda | Tallas | Existencia | Agotadas | Negativas | Precios |")
    print("|---|---|---|---:|---:|---:|---:|---|")
    for (nivel, pieza, prenda, general), fs in sorted(por_pieza.items(), key=lambda kv: tuple(map(_norm, kv[0][:3]))):
        rr = _resumen(fs)
        precios = sorted({Decimal(f["precio_venta"]) for f in fs if f["precio_venta"] is not None})
        rango = (_peso(precios[0]) if len(precios) == 1 else f"{_peso(precios[0])}–{_peso(precios[-1])}") if precios else "—"
        marca = (" (general)" if general else "") + (" (se arma de sus piezas)" if fs[0]["conjunto"] else "")
        print(f"| {nivel} | {pieza} | {prenda}{marca} | {rr['tallas']} | {rr['existencia']} | {rr['agotadas']} | "
              f"{rr['negativas']} | {rango} |")
        if args.tallas:
            for f in fs:
                if f["variante_id"] is not None:
                    print(f"|  |  | · {f['talla']} {f['color']} {f['sku']} |  | {f['stock_actual']} |  |  | "
                          f"{_peso(f['precio_venta'])} |")
    if r["sin_tallas"]:
        print(f"⚠ Prendas sin ninguna talla: {', '.join(sorted(r['sin_tallas']))}")

    for nivel in ([args.nivel] if args.nivel else niveles):
        try:
            comp = hermanos_service.comparar_escuela(session, eid, nivel)
        except ValueError as exc:
            print(f"\n(No se pudo comparar {nivel}: {exc})")
            continue
        print(f"\n## Contra las demás escuelas de {comp.nivel} ({comp.escuelas_del_nivel})")
        if comp.le_falta:
            print("Le falta: " + "; ".join(f"{p.tipo_pieza} ({p.texto})" for p in comp.le_falta))
        else:
            print("No le falta ninguna pieza que tengan las demás.")
        raras = [p for p in comp.ya_tiene if comp.escuelas_del_nivel and p.escuelas_con_ella * 4 < comp.escuelas_del_nivel]
        if raras:
            print("Tiene y casi nadie más: " + "; ".join(f"{p.tipo_pieza} ({p.texto})" for p in raras))

    try:
        est = escuela_estado_service.estado_de(session, eid, dias=args.dias)
    except Exception as exc:  # noqa: BLE001  (base vieja: se dice y se sigue)
        print(f"\n(No se pudo leer conteo y ventas: {exc.__class__.__name__}: {exc})")
        return
    print(f"\n## Últimos {args.dias} días")
    print(f"- Vendido: {est.vendido_piezas} piezas.")
    print(f"- Conteo: {est.titular} (semáforo {est.salud}; {est.pct_al_dia} % de las tallas al día).")
    if est.pedido:
        print("- Pedido decidido: " + "; ".join(f"{p.prenda} {p.talla} ×{p.cuantas}" for p in est.pedido[:15]))
    if est.faltas_sentidas:
        print("- Pidieron y no había: " + "; ".join(
            f"{f.prenda} {f.talla} ({f.veces} veces)" for f in est.faltas_sentidas[:15]))


# ── escuelas sin una pieza ───────────────────────────────────────────────────
def sin_pieza(session, args) -> None:
    from pos_uniformes.services import hermanos_service

    r = hermanos_service.escuelas_sin_pieza(session, args.pieza, args.nivel)
    print(f"\n## {r.tipo_pieza}: {r.texto} (de {r.escuelas_del_nivel})")
    for e in r.escuelas[: args.top]:
        print(f"- {e.escuela}")
    if len(r.escuelas) > args.top:
        print(f"… y {len(r.escuelas) - args.top} más")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _comun.agregar_argumentos_db(ap)
    ap.add_argument("--escuela", help="ficha de esta escuela (nombre o parte)")
    ap.add_argument("--nivel", help="solo este nivel (Primaria, Secundaria…)")
    ap.add_argument("--pieza", help="con --nivel: qué escuelas no tienen esta pieza")
    ap.add_argument("--dias", type=int, default=30, help="ventana de vendido y faltas (ficha)")
    ap.add_argument("--tallas", action="store_true", help="en la ficha, cada talla con SKU, existencia y precio")
    ap.add_argument("--top", type=int, default=60)
    args = ap.parse_args(argv)
    if args.pieza and not args.nivel:
        ap.error("--pieza necesita --nivel")

    from sqlalchemy.orm import Session

    engine = _comun.motor(args, solo_lectura=True)
    with Session(engine) as session:
        if args.pieza:
            sin_pieza(session, args)
        elif args.escuela:
            ficha(session, args)
        else:
            todas(session, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
