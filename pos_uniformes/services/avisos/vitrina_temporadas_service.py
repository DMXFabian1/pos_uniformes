"""Cargar de una vez las imágenes de temporada de la vitrina del kiosko.

Dany, 5 dic 2026, mandó 13 imágenes de Maximoda Club (San Valentín, Día de
Muertos, Buen Fin…): «me gustaría que estas estén en cada mes». Subirlas una
por una por Telegram es posible (`/vitrina cada año del 1feb al 14feb …`),
pero son 13: este servicio las carga desde una carpeta y un calendario.

El calendario es un archivo de texto, una línea por imagen:

    13_San_Valentin.png | 1feb  | 14feb | San Valentín
    11_Ano_Nuevo.png    | 26dic | 3ene  | Año Nuevo

Las fechas se escriben igual que en Telegram. Todas quedan «cada año».
La imagen para los huecos lleva `relleno` en lugar de las fechas:

    00_Siempre_Contigo.png | relleno | | Siempre contigo
`planear` solo lee; `aplicar` escribe (no hace commit: lo decide el script).
Una imagen que ya está en la vitrina con el mismo nombre se salta, para que
correrlo dos veces no la duplique.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

from sqlalchemy import select

from pos_uniformes.database.models import Anuncio
from pos_uniformes.services.avisos import anuncio_service as asvc


@dataclass
class Temporada:
    archivo: Path
    nombre: str
    inicio: date
    fin: date
    problema: str = ""
    ya_esta: bool = False
    relleno: bool = False


def leer_calendario(texto: str, carpeta: Path, hoy: date) -> list[Temporada]:
    """Las líneas del calendario. Lo que no se entiende queda con `problema`."""
    from pos_uniformes.services.telegram.telegram_vitrina_service import leer_fecha

    temporadas: list[Temporada] = []
    for n, linea in enumerate(texto.splitlines(), start=1):
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        partes = [p.strip() for p in linea.split("|")]
        if len(partes) != 4:
            temporadas.append(Temporada(Path("?"), linea, hoy, hoy,
                                        problema=f"línea {n}: van 4 partes separadas por |"))
            continue
        archivo, del_, al, nombre = partes
        if del_.lower() == "relleno":
            t = Temporada(carpeta / archivo, nombre, hoy, hoy, relleno=True)
            if not t.archivo.is_file():
                t.problema = f"no existe {t.archivo.name}"
            temporadas.append(t)
            continue
        inicio, fin = leer_fecha(del_, hoy), leer_fecha(al, hoy)
        t = Temporada(carpeta / archivo, nombre, inicio or hoy, fin or hoy)
        if inicio is None or fin is None:
            t.problema = f"línea {n}: no entiendo la fecha «{del_ if inicio is None else al}»"
        elif not t.archivo.is_file():
            t.problema = f"no existe {t.archivo.name}"
        temporadas.append(t)
    return temporadas


def planear(session, temporadas: list[Temporada]) -> list[Temporada]:
    """Marca las que ya están en la vitrina (mismo nombre, activa)."""
    ya = set(
        session.scalars(
            select(Anuncio.titulo).where(
                Anuncio.activo.is_(True),
                Anuncio.tipo == asvc.TIPO_VITRINA,
            )
        ).all()
    )
    for t in temporadas:
        t.ya_esta = t.nombre in ya
    return temporadas


def _fechas(t: Temporada) -> tuple[datetime, datetime]:
    zona = asvc._zona_tienda()
    inicio = datetime.combine(t.inicio, time(0, 0), tzinfo=zona)
    fin = t.fin.replace(year=t.inicio.year)
    if (fin.month, fin.day) < (t.inicio.month, t.inicio.day):
        fin = fin.replace(year=t.inicio.year + 1)
    return inicio, datetime.combine(fin, time(23, 59, 59), tzinfo=zona)


def aplicar(session, temporadas: list[Temporada], *, quien: str = "script") -> list[Anuncio]:
    """Crea las que faltan. Reduce cada imagen como cualquier foto de anuncio.
    No hace commit."""
    from pos_uniformes.services.avisos.anuncio_image_service import preparar_imagen

    creadas: list[Anuncio] = []
    for t in temporadas:
        if t.problema or t.ya_esta:
            continue
        datos, mime = preparar_imagen(t.archivo.read_bytes())
        inicio, fin = (None, None) if t.relleno else _fechas(t)
        creadas.append(asvc.crear_anuncio(
            session,
            titulo=t.nombre,
            imagen=datos,
            imagen_mime=mime,
            tipo=asvc.TIPO_VITRINA,
            cada_anio=not t.relleno,
            relleno=t.relleno,
            visible_desde=inicio,
            expira_en=fin,
            creado_por=quien,
        ))
    return creadas
