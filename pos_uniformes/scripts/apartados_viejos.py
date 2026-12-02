"""Los apartados de antes y sus abonos sueltos: propuesta para revisar (2026-12-02).

Sin --aplicar SOLO LEE (la conexión va en modo solo lectura) y escribe la
propuesta en dos archivos para que Daniel la revise:

    <salida>/apartados_viejos.md   (para leer)
    <salida>/apartados_viejos.csv  (un renglón por abono, para filtrar)

Con --aplicar <aprobados> SIN --confirmo es un ensayo: lee (solo lectura)
y enseña qué quedaría, sin escribir. Con --confirmo liga en la base SOLO
los apartados aprobados («L123», uno o varios por renglón) y los abonos
sueltos asignados a mano («L50 -> L40»). Nunca --confirmo contra la
caja sin el sí de Daniel.

Uso (desde la raíz del repo):
    python -m pos_uniformes.scripts.apartados_viejos --env-file <env> --salida <carpeta>
    python -m pos_uniformes.scripts.apartados_viejos --env-file <env> --aplicar aprobados.txt --confirmo

La lógica está en services/apartados/apartado_viejos_service.py.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", message=".*noload.*")


def _cargar_env(ruta: str | None) -> None:
    if not ruta:
        return
    archivo = Path(ruta).expanduser()
    if not archivo.is_file():
        raise SystemExit(f"ERROR: no existe el env «{archivo}».")
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ[clave.strip()] = valor.strip().strip('"').strip("'")


def _motor(*, solo_lectura: bool):
    from sqlalchemy import create_engine, make_url

    from pos_uniformes.utils.config import Settings

    url = Settings.from_env().database_url
    args = {"connect_timeout": 5}
    if solo_lectura:
        args["options"] = "-c default_transaction_read_only=on"
    print(f"Base: {make_url(url).host}/{make_url(url).database}" + ("  (solo lectura)" if solo_lectura else "  (ESCRITURA)"))
    return create_engine(url, connect_args=args)


def _fecha(m) -> str:
    return m.astimezone().strftime("%d/%m/%Y")


def _md(propuestas, sueltos) -> str:
    pagados = [p for p in propuestas if p.pagado]
    deben = [p for p in propuestas if not p.pagado]
    revisar = [p for p in propuestas if p.revisar]
    folio_de = {p.libreta_id: f"L{p.libreta_id}" for p in propuestas}
    out = [
        "# Apartados de antes: propuesta para revisar",
        "",
        f"- Apartados sin ficha: **{len(propuestas)}**. Pagados completos (se dan por entregados): **{len(pagados)}**. "
        f"Todavía deben (quedan abiertos): **{len(deben)}**.",
        f"- Para revisar con cuidado (nombre parecido o duda): **{len(revisar)}**, marcados con ⚠.",
        f"- Abonos que no encontraron dueño: **{len(sueltos)}** (al final).",
        "- Nada de esto se ha escrito. Para aprobar, dígame cuáles «L…» sí (o «todos menos…»).",
        "",
    ]
    for titulo, grupo in (("Todavía deben", deben), ("Pagados completos", pagados)):
        out += [f"## {titulo} ({len(grupo)})", ""]
        for p in grupo:
            marca = "⚠ " if p.revisar else ""
            out.append(
                f"### {marca}L{p.libreta_id} · {p.cliente} · {_fecha(p.fecha)} · {p.empleada}"
            )
            out.append(
                f"Total ${p.total:,.2f} · abonado ${p.abonado:,.2f} · debe ${p.saldo:,.2f} · "
                f"queda **{'ENTREGADO' if p.pagado else 'ABIERTO, venció ' + _fecha(p.vence)}**"
            )
            out.append("")
            if p.abonos:
                out.append("| Abono | Fecha | Monto | Como se anotó | Nombre |")
                out.append("|---|---|---:|---|---|")
                for a in p.abonos:
                    out.append(
                        f"| L{a.libreta_id} | {_fecha(a.fecha)} | ${a.monto:,.2f} | {a.cliente} | {a.coincidencia} |"
                    )
            else:
                out.append("_Sin abonos encontrados._")
            for duda in p.dudas:
                out.append(f"- ⚠ {duda}")
            out.append("")
    out += [f"## Abonos sin dueño ({len(sueltos)})", ""]
    if sueltos:
        out.append("| Abono | Fecha | Monto | Como se anotó | Empleada | Posibles |")
        out.append("|---|---|---:|---|---|---|")
        for a in sueltos:
            posibles = ", ".join(folio_de.get(i, f"L{i}") for i in a.posibles) or "ninguno"
            out.append(f"| L{a.libreta_id} | {_fecha(a.fecha)} | ${a.monto:,.2f} | {a.cliente} | {a.empleada} | {posibles} |")
    return "\n".join(out) + "\n"


def _csv(ruta: Path, propuestas, sueltos) -> None:
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["apartado", "fecha_apartado", "cliente", "total", "abonado", "debe", "propuesta", "revisar",
                    "abono", "fecha_abono", "monto_abono", "como_se_anoto", "nombre"])
        for p in propuestas:
            base = [f"L{p.libreta_id}", _fecha(p.fecha), p.cliente, p.total, p.abonado, p.saldo,
                    "ENTREGADO" if p.pagado else "ABIERTO", "sí" if p.revisar else ""]
            for a in p.abonos or [None]:
                if a is None:
                    w.writerow(base + ["", "", "", "", ""])
                else:
                    w.writerow(base + [f"L{a.libreta_id}", _fecha(a.fecha), a.monto, a.cliente, a.coincidencia])
        for a in sueltos:
            w.writerow(["", "", "", "", "", "", "SIN DUEÑO", "", f"L{a.libreta_id}", _fecha(a.fecha), a.monto, a.cliente, ""])


_A_MANO = re.compile(r"L?(\d+)\s*(?:->|=>|=|es de)\s*L?(\d+)", re.IGNORECASE)


def _leer_aprobados(ruta: str) -> tuple[set[int], dict[int, int]]:
    """Cada renglón: un apartado aprobado («L1032») o un abono suelto que
    Daniel asignó a mano («L50 -> L40», que también aprueba L40)."""
    aprobados: set[int] = set()
    a_mano: dict[int, int] = {}
    for linea in Path(ruta).expanduser().read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0]
        if _ENTREGADO.search(linea):
            continue
        par = _A_MANO.search(linea)
        if par:
            a_mano[int(par.group(1))] = int(par.group(2))
            aprobados.add(int(par.group(2)))
            continue
        aprobados |= {int(n) for n in re.findall(r"L?(\d+)", linea)}
    return aprobados, a_mano


_ENTREGADO = re.compile(r"\bentregad[oa]\b", re.IGNORECASE)


def _leer_entregados(ruta: str) -> set[int]:
    """Renglones «L148 entregado»: Daniel dice que ya se liquidó y se llevó,
    aunque el pago no esté en la Libreta (también lo aprueba)."""
    entregados: set[int] = set()
    for linea in Path(ruta).expanduser().read_text(encoding="utf-8").splitlines():
        linea = linea.split("#", 1)[0]
        if _ENTREGADO.search(linea):
            entregados |= {int(n) for n in re.findall(r"L?(\d+)", linea)}
    return entregados


def _aprobados(ruta: str) -> set[int]:
    return _leer_aprobados(ruta)[0] | _leer_entregados(ruta)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env-file", help="pos_uniformes.env a cargar (p. ej. el de la caja)")
    ap.add_argument("--salida", default=".", help="carpeta para el .md y el .csv")
    ap.add_argument("--aplicar", metavar="APROBADOS", help="archivo con los «L123» aprobados por Daniel")
    ap.add_argument("--confirmo", action="store_true", help="con --aplicar: escribe de verdad (si no, es ensayo)")
    args = ap.parse_args(argv)
    _cargar_env(args.env_file)

    from sqlalchemy.orm import Session

    from pos_uniformes.services.apartados import apartado_viejos_service as v

    escribe = bool(args.aplicar and args.confirmo)
    engine = _motor(solo_lectura=not escribe)
    from sqlalchemy import inspect

    con_ligas = "libreta_venta_id" in {c["name"] for c in inspect(engine).get_columns("apartado")}
    if not con_ligas:
        if escribe:
            print("ERROR: la base no tiene la migración b8e4f0a2c3d5 (apartado.libreta_venta_id). Primero esa.")
            return 2
        print("Aviso: la base aún no tiene la migración b8e4f0a2c3d5; se toman todos los apartados como sin ficha.")
    with Session(engine) as session:
        propuestas, sueltos = v.proponer(session, con_ligas=con_ligas)
        if not args.aplicar:
            salida = Path(args.salida).expanduser()
            salida.mkdir(parents=True, exist_ok=True)
            (salida / "apartados_viejos.md").write_text(_md(propuestas, sueltos), encoding="utf-8")
            _csv(salida / "apartados_viejos.csv", propuestas, sueltos)
            pagados = sum(1 for p in propuestas if p.pagado)
            print(f"{len(propuestas)} apartados sin ficha ({pagados} pagados, {len(propuestas) - pagados} deben), "
                  f"{sum(1 for p in propuestas if p.revisar)} para revisar, {len(sueltos)} abonos sin dueño.")
            print(f"Propuesta en {salida / 'apartados_viejos.md'} y .csv. No se escribió nada en la base.")
            return 0
        aprobados, a_mano = _leer_aprobados(args.aplicar)
        entregados = _leer_entregados(args.aplicar)
        aprobados |= entregados
        for problema in v.asignar_a_mano(propuestas, sueltos, a_mano):
            print(f"ERROR: {problema}")
            return 2
        conocidos = {p.libreta_id for p in propuestas}
        faltan = sorted(aprobados - conocidos)
        if faltan:
            print("Aviso: estos no están en la propuesta (ya ligados o no son apartados): "
                  + ", ".join(f"L{n}" for n in faltan))
        if not escribe:
            print("ENSAYO (no se escribe nada). Con --confirmo quedaría así:")
            for p in propuestas:
                if p.libreta_id not in aprobados:
                    continue
                abonos = ", ".join(f"L{a.libreta_id} ${a.monto:,.2f}" for a in p.abonos) or "sin abonos"
                if p.pagado:
                    estado = "ENTREGADO"
                elif p.libreta_id in entregados:
                    estado = f"ENTREGADO (dicho por Daniel; ${p.saldo:,.2f} no está en la Libreta)"
                else:
                    estado = f"ABIERTO, debe ${p.saldo:,.2f}"
                print(f"  L{p.libreta_id} {p.cliente}: {abonos} -> {estado}")
            fuera = [p.libreta_id for p in propuestas if p.libreta_id not in aprobados]
            if fuera:
                print("  Se quedan sin ligar: " + ", ".join(f"L{n}" for n in fuera))
            return 0
        hechos = v.aplicar(session, propuestas, aprobados=aprobados, entregados=entregados)
        session.commit()
        print(f"Listo: {hechos} apartados con su ficha y sus abonos ligados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
