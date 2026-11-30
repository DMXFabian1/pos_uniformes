#!/usr/bin/env python3
"""QR y etiquetas de uno o varios SKU, con el mismo generador del POS. Solo lectura.

Para «me pasas el QR?»: genera el QR (QrGenerator.generate_for_variant; el QR
lleva SOLO el SKU) y las etiquetas (LabelGenerator.render_for_variant) en la
carpeta de --salida, nunca en pos_uniformes/generated/ del repo: las carpetas
de los generadores (qr_generator.QR_OUTPUT_DIR y label_generator.LABELS_OUTPUT_DIR)
se desvían a --salida antes de generar y se regresan al terminar.

Uso (desde la raíz del repo):
    python .claude/skills/alta-productos/scripts/etiquetas.py SKU005642 [SKU005643 ...] \\
        --salida /ruta/del/scratchpad/etiquetas [--modos standard dk1221] [--env-file … | --db-url …]

Modos: standard (Label 29 × 90 mm), dk1221 (cuadrada 23 mm), split (tira de 4),
continuous (rollo). Por defecto standard y dk1221. Un uniforme no lleva precio
en la etiqueta (regla del POS): para eso está el QR.

Queda:  <salida>/qr/SKU.png  y  <salida>/<modo>/SKU_<modo>.png
Un SKU que no existe se dice y se sigue con los demás; el código de salida es 1
si faltó alguno.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from pathlib import Path

import _comun

MODOS = ("standard", "dk1221", "split", "continuous")


@contextmanager
def carpetas_desviadas(salida: Path):
    """Los generadores del POS escriben en `salida` mientras dure el bloque."""
    from pos_uniformes.utils import label_generator, qr_generator

    antes = (qr_generator.QR_OUTPUT_DIR, label_generator.LABELS_OUTPUT_DIR)
    qr_generator.QR_OUTPUT_DIR = salida / "qr"
    label_generator.LABELS_OUTPUT_DIR = salida
    try:
        yield
    finally:
        qr_generator.QR_OUTPUT_DIR, label_generator.LABELS_OUTPUT_DIR = antes


def _dentro(ruta: Path, carpeta: Path) -> bool:
    try:
        ruta.resolve().relative_to(carpeta.resolve())
        return True
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skus", nargs="+", help="SKU de las tallas (SKU005642 …)")
    ap.add_argument("--salida", type=Path, required=True,
                    help="carpeta donde quedan los PNG (una del scratchpad, fuera del repo)")
    ap.add_argument("--modos", nargs="+", choices=MODOS, default=["standard", "dk1221"],
                    help="formatos de etiqueta (por defecto: standard dk1221)")
    _comun.agregar_argumentos_db(ap)
    args = ap.parse_args(argv)

    salida = args.salida.expanduser().resolve()
    if _dentro(salida, _comun.RAIZ):
        print(f"ERROR: --salida «{salida}» está dentro del repo. Usa una carpeta del scratchpad.")
        return 2
    salida.mkdir(parents=True, exist_ok=True)

    engine = _comun.motor(args, solo_lectura=True)

    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from pos_uniformes.database.models import Variante
    from pos_uniformes.utils.inventory_label_content_helper import resolve_inventory_label_profile
    from pos_uniformes.utils.label_generator import LabelGenerator
    from pos_uniformes.utils.qr_generator import QrGenerator

    faltan: list[str] = []
    fuera: list[Path] = []
    skus = list(dict.fromkeys(s.strip().upper() for s in args.skus if s.strip()))
    with Session(engine) as session, carpetas_desviadas(salida):
        for sku in skus:
            v = session.scalar(select(Variante).where(Variante.sku == sku))
            if v is None:
                print(f"\n{sku}: NO EXISTE en la base. Se sigue con los demás.")
                faltan.append(sku)
                continue
            prod = v.producto
            uniforme = resolve_inventory_label_profile(v).family == "uniforme"
            baja = "" if v.activo and prod.activo else "  ⚠ dada de baja"
            print(f"\n{v.sku} · {prod.nombre} · talla {v.talla} · {v.color} · ${v.precio_venta:,.0f}{baja}")
            if uniforme:
                print("  (uniforme: la etiqueta no lleva precio; el QR lleva solo el SKU)")
            rutas = [QrGenerator.generate_for_variant(v)]
            print(f"  QR:            {rutas[0]}")
            for modo in args.modos:
                resultado = LabelGenerator.render_for_variant(v, mode=modo)
                rutas.append(resultado.image_path)
                print(f"  {modo + ':':<14} {resultado.image_path}")
            fuera += [r for r in rutas if not _dentro(Path(r), salida)]
        session.rollback()  # solo lectura: nada que guardar

    if fuera:
        print("\nERROR: algo quedó fuera de --salida:\n  " + "\n  ".join(str(r) for r in fuera))
        return 2
    if faltan:
        print(f"\nNo existen: {', '.join(faltan)}. Revisa el SKU (buscar_hermanos.py o el POS).")
        return 1
    print(f"\nListo: {len(skus)} SKU en {salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
