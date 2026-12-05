"""Cargar las imágenes de temporada en la vitrina del kiosko (cada año).

Sin --confirmo SOLO LEE (la conexión va en modo solo lectura) y enseña qué
pondría. Con --confirmo escribe en la base. Contra la caja, nunca sin el «ok»
de Daniel.

    python -m pos_uniformes.scripts.vitrina_temporadas --env-file <env> \\
        --carpeta <carpeta de imágenes> --calendario <carpeta>/calendario.txt
    ... --confirmo

El formato del calendario está en `services/avisos/vitrina_temporadas_service.py`.
"""

from __future__ import annotations

import argparse
import os
import warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)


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
    print(f"Base: {make_url(url).host}/{make_url(url).database}"
          + ("  (solo lectura)" if solo_lectura else "  (ESCRITURA)"))
    return create_engine(url, connect_args=args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--env-file")
    ap.add_argument("--carpeta", required=True)
    ap.add_argument("--calendario", required=True)
    ap.add_argument("--confirmo", action="store_true", help="escribe de verdad (si no, es ensayo)")
    args = ap.parse_args()
    _cargar_env(args.env_file)

    from sqlalchemy.orm import Session

    from pos_uniformes.services.avisos import vitrina_temporadas_service as vt
    from pos_uniformes.services.telegram.telegram_vitrina_service import fecha_corta

    hoy = datetime.now().date()
    texto = Path(args.calendario).expanduser().read_text(encoding="utf-8")
    temporadas = vt.leer_calendario(texto, Path(args.carpeta).expanduser(), hoy)
    with Session(_motor(solo_lectura=not args.confirmo)) as session:
        vt.planear(session, temporadas)
        for t in temporadas:
            estado = t.problema or ("ya está, se salta" if t.ya_esta else "se pone")
            cuando = ("para los huecos" if t.relleno
                      else f"{fecha_corta(t.inicio):>7} – {fecha_corta(t.fin):<7}")
            print(f"  {t.nombre:<28} {cuando:<17}  {estado}")
        if not args.confirmo:
            print("ENSAYO: no se escribió nada. Con --confirmo se ponen las marcadas «se pone».")
            return
        creadas = vt.aplicar(session, temporadas)
        session.commit()
        print(f"Listo: {len(creadas)} imágenes en la vitrina, cada año.")


if __name__ == "__main__":
    main()
