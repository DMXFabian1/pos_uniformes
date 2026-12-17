"""Medidor MAXIMODA: ¿qué tan rápido corre el programa en ESTA PC?

Daniel (2026-12-16): las pruebas en la Mac casi nunca fallan porque la Mac
tiene mucho más procesador y mejor disco que las PCs de la tienda. Esto mide
en la PC de verdad: la máquina, el disco, la red hasta la caja y las lecturas
de Venta rápida y de membresía. SOLO LEE (la base se abre de solo lectura).

Uso:
    # En la PC principal (o en la Mac, para tener la referencia):
    python -m pos_uniformes.scripts.medir_pc
    python -m pos_uniformes.scripts.medir_pc --sin-base       # sin tocar la caja
    python -m pos_uniformes.scripts.medir_pc --comparar mac.json tienda.json

    # En un kiosko (no tiene Python): el mismo programa del kiosko
    PresupuestosSatelite-<versión>.exe --medir

El reporte queda en `pos_uniformes/reportes/mediciones/` (.txt para leer,
.json para comparar). Lo que dejaron los kioskos en la carpeta compartida
`C:\\pos_updates\\mediciones` se junta ahí mismo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

CARPETA_REPORTES = Path(__file__).resolve().parents[1] / "reportes" / "mediciones"
#: Donde los kioskos dejan su medición (la carpeta compartida de la principal).
COMPARTIDA_LOCAL = Path(r"C:\pos_updates") / "mediciones"


def modo_de_esta_pc(plataforma: str = sys.platform) -> str:
    """Cómo se titula el reporte: la Mac es la referencia, Windows es la tienda."""
    if plataforma == "darwin":
        return "Mac (referencia)"
    if plataforma == "win32":
        return "PC principal"
    return f"Otra PC ({plataforma})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Medidor MAXIMODA (solo lectura)")
    parser.add_argument("--sin-base", action="store_true", help="no medir la caja")
    parser.add_argument("--salida", type=Path, default=CARPETA_REPORTES)
    parser.add_argument("--comparar", nargs=2, metavar=("REFERENCIA", "OTRA"), type=Path,
                        help="comparar dos reportes .json")
    args = parser.parse_args(argv)

    from pos_uniformes.services.diagnostico import medidor_pc_runner as runner
    from pos_uniformes.services.diagnostico import medidor_pc_service as svc

    if args.comparar:
        a, b = (json.loads(p.read_text(encoding="utf-8")) for p in args.comparar)
        print(svc.comparar(a, b))
        return 0

    print("Medidor MAXIMODA: solo lee, no cambia nada. Tarda como un minuto.\n")
    datos = runner.medir_todo(
        args.salida / "_prueba_disco", modo=modo_de_esta_pc(),
        avance=lambda t: print(f"  … {t}", flush=True), con_base=not args.sin_base,
    )
    txt, _js = runner.guardar_reporte(datos, args.salida)
    traidos = runner.juntar_de_kioskos(COMPARTIDA_LOCAL, args.salida)
    print()
    print(txt.read_text(encoding="utf-8"))
    print(f"Reporte guardado en: {txt}")
    if traidos:
        print(f"También se juntaron {len(traidos)} archivos de los kioskos:")
        for t in traidos:
            print(f"  {t.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
