"""Portada animada en arte ASCII para la ventana de actualización.

    python scripts/portada_animada.py [--segundos 5]

La corren `abrir_pos.bat` (solo cuando hay algo que actualizar) y
`actualizar_pc_principal.bat`, antes de empezar. Es **solo estética**: no toca
git, la base ni los kioskos, y pase lo que pase sale con código 0 para que el
.bat siga igual que siempre. (Dany, 2026-12-01: «quiero algo así», un árbol de
Navidad en 3D hecho de letras que gira; luego, «que se vea más rollo hacker».)

- El resto del año, neón cyberpunk: lluvia de caracteres cian y magenta, piso de rejilla que
  corre hacia el horizonte, MAXIMODA que se descifra con glitch y colores
  desfasados, cinta amarilla y unas líneas que se teclean solas.
- En Navidad (1 al 25 de diciembre), en su lugar, el árbol a
  colores como en el video: se arma solo (ramas, guirnalda, esferas, luces y
  estrella), gira con luz de un lado, sobre un disco de nieve y bajo estrellas.
  Luego, un letrero navideño: MAXIMODA de bastón de dulce que cae letra por
  letra, guirnalda de luces, moño de FELIZ NAVIDAD y nieve. (Dany: «haz dos».)
- En Halloween (20 al 31 de octubre), un homenaje a «El extraño mundo de Jack»:
  un espantapájaros con cabeza de calabaza gira en su poste cada vez más rápido
  y se incendia, frente a la luna llena y un cerro en espiral, con murciélagos
  y tumbas. Luego, MAXIMODA que se enciende a tirones y escurre, con rayo,
  araña y calabazas. Dibujos propios, sin personajes de la película.
- En Día de Muertos (1 y 2 de noviembre), un campo de cempasúchil hasta el
  horizonte que florece de enfrente hacia atrás mientras la cámara avanza por un
  camino de velas que lleva a la puerta del Mictlán, con lluvia de pétalos y
  papel picado; luego MAXIMODA que se llena de flor, calaveritas y la
  cinta de DÍA DE MUERTOS. (Dany: «muchos pétalos y flores de cempasúchil».)
- En Regreso a clases (15 de julio al 10 de septiembre), un pizarrón donde se
  escribe MAXIMODA con gis, cuentas y dibujitos, aviones de papel y el camión
  escolar que pasa; luego una hoja de cuaderno donde un lápiz escribe MAXIMODA,
  con regla, dibujitos y la cinta de REGRESO A CLASES.
- En Año nuevo (26 de diciembre al 6 de enero), una ciudad de noche: cuenta
  regresiva 3, 2, 1 con números enormes, un estallido y las chispas que vuelan a
  formar MAXIMODA en dorado entre fuegos artificiales; luego el año nuevo
  gigante, dos copas que brindan, confeti y serpentinas. (Dany: «año nuevo
  lucete, quiero algo vistoso».)
- En Independencia (11 al 17 de septiembre), la campana de Palacio que repica,
  fuegos tricolor, ¡VIVA MÉXICO! y MAXIMODA tricolor; luego papel picado.
- En San Valentín (10 al 14 de febrero), un corazón que se arma de chispas, late
  y revienta en corazoncitos; luego la flecha de Cupido y MAXIMODA en rosa.
- En el Día de las Madres (5 al 10 de mayo), un jardín donde crecen y se abren
  rosas, con mariposas y pétalos; luego una tarjeta crema con guirnaldas.
  (Dany: «haz las que nos faltan».)
- Las fechas son las de las temporadas del POS (`services/calendario/temporada_service.py`),
  y la temporada forzada para probar (`probar_temporada.bat`) también cambia la
  portada. `POS_PORTADA=navidad|anio_nuevo|halloween|muertos|clases|independencia|
  san_valentin|madres|normal` la fuerza para verla.
- Con `--mientras LOG -- comando...` (lo usa `abrir_pos.bat` en el paso de
  build) corre el comando con su texto a LOG y, mientras trabaja, la portada
  da vueltas con el paso actual abajo. Si sale mal, enseña el final del LOG.
  Una tecla cambia al texto en vivo. El comando corre igual con o sin portada
  y su código de salida es el que se devuelve. (Dany: «es donde quería que se
  viera el arte ascii».)
- Una tecla la salta. Si la salida no es una consola (por ejemplo, cuando va al
  log), o con `POS_SIN_ANIMACION=1`, no hace nada.

Lo que arma cada cuadro (`cuadro_*`) es puro y se prueba en la Mac; solo
`animar()` escribe en la consola.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable

Color = tuple[int, int, int]
Celda = tuple[str, Color]
Cuadro = list[list[Celda]]

VACIO: Celda = (" ", (0, 0, 0))
LETRAS = "MAXIMODA"                 # el nombre de la tienda
FPS = 25

# Paleta del árbol (a color, como en el video)
VERDE_OSCURO: Color = (4, 40, 18)
VERDE_CLARO: Color = (50, 235, 95)
VERDE_LIMA: Color = (175, 255, 70)
ESCARCHA: Color = (225, 240, 225)
ORO: Color = (255, 190, 25)
ROJO: Color = (255, 25, 50)
PLATA: Color = (190, 215, 255)
SUELO: Color = (150, 160, 190)
ESTRELLAS: Color = (200, 210, 235)
TEXTO_HUD: Color = (125, 130, 145)
TIEMPO_HUD: Color = (235, 90, 110)
LUZ_CALIDA: Color = (255, 220, 120)
LUCES: tuple[Color, ...] = (LUZ_CALIDA, (255, 50, 60), (60, 170, 255), LUZ_CALIDA, (255, 80, 220), (90, 255, 120), (255, 200, 30))

# El árbol se arma solo, como en el video: primero las ramas de abajo hacia
# arriba, luego la guirnalda, las esferas, las luces y al final la estrella.
ARMADO = {"aguja": (0.0, 1.7), "guirnalda": (1.3, 2.1), "esfera": (1.7, 2.4), "luz": (2.1, 2.9), "estrella": (2.9, 3.0)}
DESTELLO = 0.18         # lo que brilla un punto al aparecer


# ───────────────────────────────────────────────────────────── qué toca hoy

NAVIDAD, HALLOWEEN, MUERTOS, CLASES, NORMAL = "navidad", "halloween", "muertos", "clases", "normal"
ANIO_NUEVO = "anio_nuevo"
INDEPENDENCIA, SAN_VALENTIN, MADRES = "independencia", "san_valentin", "madres"

#: Temporadas del POS (services/calendario/temporada_service.py) que tienen portada propia.
_PORTADA_DE_TEMPORADA = {"Navidad": NAVIDAD, "Año nuevo y Reyes": ANIO_NUEVO, "Halloween": HALLOWEEN, "Día de Muertos": MUERTOS,
                         "Regreso a clases": CLASES, "Independencia": INDEPENDENCIA, "San Valentín": SAN_VALENTIN,
                         "Día de las Madres": MADRES}


def es_temporada_navidena(hoy: date) -> bool:
    return hoy.month == 12 or (hoy.month == 1 and hoy.day <= 6)


def es_halloween(hoy: date) -> bool:
    return hoy.month == 10 and hoy.day >= 20


def es_dia_de_muertos(hoy: date) -> bool:
    return hoy.month == 11 and hoy.day <= 2


def _por_fecha(hoy: date) -> str:
    """Respaldo si no se puede leer el calendario del POS."""
    if es_temporada_navidena(hoy):
        return NAVIDAD if hoy.month == 12 and hoy.day <= 25 else ANIO_NUEVO
    if (7, 15) <= (hoy.month, hoy.day) <= (9, 10):
        return CLASES
    if (9, 11) <= (hoy.month, hoy.day) <= (9, 17):
        return INDEPENDENCIA
    if (2, 10) <= (hoy.month, hoy.day) <= (2, 14):
        return SAN_VALENTIN
    if (5, 5) <= (hoy.month, hoy.day) <= (5, 10):
        return MADRES
    return HALLOWEEN if es_halloween(hoy) else MUERTOS if es_dia_de_muertos(hoy) else NORMAL


def portada_de(hoy: date) -> str:
    """Qué portada toca, con el mismo calendario que los adornos del POS.

    1. `POS_PORTADA=navidad|anio_nuevo|halloween|muertos|clases|independencia|san_valentin|madres|normal`,
       para verla cuando sea.
    2. La temporada forzada del POS (`scripts/probar_temporada.bat`), que vence sola.
    3. Las fechas del POS (`TEMPORADAS`). Aquí no se consulta la base: es una
       actualización y no debe esperar a nadie.
    Si algo de eso falla, las fechas de siempre.
    """
    pedida = os.environ.get("POS_PORTADA", "").strip().lower()
    if pedida in (NAVIDAD, ANIO_NUEVO, HALLOWEEN, MUERTOS, CLASES, INDEPENDENCIA, SAN_VALENTIN, MADRES, NORMAL):
        return pedida
    try:
        raiz = str(Path(__file__).resolve().parents[2])
        if raiz not in sys.path:
            sys.path.append(raiz)
        from pos_uniformes.services.calendario import temporada_service as ts

        forzada = ts.forzada()
        if forzada is not None:
            return _PORTADA_DE_TEMPORADA.get(forzada.nombre, NORMAL)
        hoy_ = [t for t in ts.TEMPORADAS if t.incluye(hoy)]
        if not hoy_:
            return NORMAL
        return _PORTADA_DE_TEMPORADA.get(max(hoy_, key=lambda t: t.prioridad).nombre, NORMAL)
    except Exception:  # noqa: BLE001 — sin el POS, por fecha
        return _por_fecha(hoy)


# ───────────────────────────────────────────────────────────── el árbol

@dataclass(frozen=True)
class Punto:
    x: float
    y: float          # 0 abajo, 1 arriba
    z: float
    letra: str
    color: Color
    tipo: str         # aguja | guirnalda | esfera | luz | estrella
    aparece: float = 0.0    # segundo en que aparece
    nx: float = 0.0         # hacia dónde mira (para la luz)
    ny: float = 0.0
    nz: float = 0.0


def _normal(x: float, z: float, inclinacion: float = 0.45) -> tuple[float, float, float]:
    r = math.hypot(x, z) or 1.0
    nx, nz = x / r, z / r
    n = math.sqrt(1 + inclinacion * inclinacion)
    return nx / n, inclinacion / n, nz / n


def armar_arbol(semilla: int = 7) -> list[Punto]:
    """Nube de puntos de un árbol con ramas en niveles, guirnalda, esferas y luces."""
    rnd = random.Random(semilla)
    puntos: list[Punto] = []
    niveles = 7

    def radio(h: float) -> float:
        # Cono con «faldas»: cada nivel se abre hacia abajo y se cierra arriba.
        base = 0.95 * (1.0 - h) ** 1.05
        nivel = (h * niveles) % 1.0
        return base * (0.6 + 0.4 * (1.0 - nivel) ** 1.4)

    def cuando(tipo: str, avance: float) -> float:
        a, b = ARMADO[tipo]
        return a + (b - a) * min(1.0, max(0.0, avance))

    for i in range(6500):
        h = rnd.random() ** 1.25 * 0.94
        r = radio(h) * (1.0 - 0.4 * rnd.random() ** 2)   # casi todo en la superficie, que es lo que se ve
        a = rnd.random() * math.tau
        caida = (r / max(radio(h), 1e-6)) * 0.035          # las puntas cuelgan un poco
        x, z = r * math.cos(a), r * math.sin(a)
        color = ESCARCHA if rnd.random() < 0.03 else VERDE_CLARO
        puntos.append(Punto(x, h - caida, z, LETRAS[i % len(LETRAS)], color, "aguja",
                            cuando("aguja", h + rnd.uniform(-0.12, 0.12)), *_normal(x, z)))

    for i in range(320):                                  # guirnalda en espiral
        s = i / 320
        h = 0.04 + s * 0.84
        a = s * math.tau * 5.5
        r = radio(h) * 1.03
        x, z = r * math.cos(a), r * math.sin(a)
        puntos.append(Punto(x, h - 0.03, z, "~", ORO, "guirnalda", cuando("guirnalda", s), *_normal(x, z)))

    for k in range(46):                                   # esferas
        h = rnd.uniform(0.05, 0.85)
        a = rnd.random() * math.tau
        r = radio(h) * 1.04
        x, z = r * math.cos(a), r * math.sin(a)
        color = (ROJO, ORO, PLATA, ROJO, ORO, (40, 120, 255))[k % 6]
        puntos.append(Punto(x, h - 0.035, z, "@", color, "esfera", cuando("esfera", rnd.random()), *_normal(x, z, 0.2)))

    for i in range(170):                                  # luces
        h = rnd.uniform(0.03, 0.9)
        a = rnd.random() * math.tau
        r = radio(h) * 1.02
        x, z = r * math.cos(a), r * math.sin(a)
        puntos.append(Punto(x, h - 0.035, z, "*", LUCES[i % len(LUCES)], "luz", cuando("luz", i / 170), *_normal(x, z)))

    puntos.append(Punto(0.0, 0.96, 0.0, "*", ORO, "estrella", ARMADO["estrella"][0]))
    return puntos


class Lienzo(list):
    """Las filas de celdas, más el color de fondo de algunas celdas (los resplandores)."""

    fondo: dict[tuple[int, int], Color]


def _nuevo(ancho: int, alto: int) -> Cuadro:
    c = Lienzo([VACIO for _ in range(ancho)] for _ in range(alto))
    c.fondo = {}
    return c


def _poner(c: Cuadro, x: int, y: int, celda: Celda) -> None:
    if 0 <= y < len(c) and 0 <= x < len(c[0]):
        c[y][x] = celda


def _texto(c: Cuadro, x: int, y: int, texto: str, color: Color) -> None:
    for i, ch in enumerate(texto):
        _poner(c, x + i, y, (ch, color))


def _escala(color: Color, f: float) -> Color:
    return tuple(max(0, min(255, int(v * f))) for v in color)  # type: ignore[return-value]


def _mezcla(a: Color, b: Color, f: float) -> Color:
    f = min(1.0, max(0.0, f))
    return (int(a[0] + (b[0] - a[0]) * f), int(a[1] + (b[1] - a[1]) * f), int(a[2] + (b[2] - a[2]) * f))


def _cielo(c: Cuadro, t: float) -> None:
    """Estrellas que titilan y unos copos que caen despacio."""
    alto, ancho = len(c), len(c[0])
    for k in range(ancho * alto // 28):
        h = _hash(k, 41)
        x, y = h % ancho, (h >> 8) % alto
        b = 0.35 + 0.35 * math.sin(t * (1 + h % 3) + (h >> 16) % 7)
        _poner(c, x, y, ("." if b < 0.6 else "+", _escala(ESTRELLAS, b)))
    for k in range(ancho // 3):
        h = _hash(k, 77)
        y = int((h % alto) + t * (1.2 + (h >> 4) % 3)) % alto
        x = int((h >> 9) % ancho + math.sin(t + k) * 1.2) % ancho
        _poner(c, x, y, ("*" if h % 4 == 0 else ".", _escala(ESTRELLAS, 0.55 + (h % 40) / 100)))


# Luz que viene de arriba a la izquierda y un poco de frente (en la vista).
_LX, _LY, _LZ = -0.55, 0.55, 0.63
_RAMPA = " .,:;+*"
INCLINACION = 0.2       # la cámara mira un poco desde arriba (radianes)
PERSPECTIVA = 0.16      # cuánto crece lo que está cerca


def _halo(c: Cuadro, cx: int, cy: int, rx: float, ry: float, color: Color, fuerza: float) -> None:
    """Tiñe el fondo alrededor de un punto: el resplandor."""
    for y in range(int(cy - ry), int(cy + ry) + 1):
        for x in range(int(cx - rx), int(cx + rx) + 1):
            d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            if d < 1 and 0 <= y < len(c) and 0 <= x < len(c[0]):
                f = (1 - d) ** 3 * fuerza
                previo = c.fondo.get((x, y), (0, 0, 0))
                c.fondo[(x, y)] = tuple(min(255, int(p + v * f)) for p, v in zip(previo, color))  # type: ignore[assignment]


# Palabras que flotan alrededor del árbol y giran con él (idea del árbol de
# Año Nuevo que mandó Dany: SaadRimeh/NEW-YEAR-TREE; el código es nuestro).
ETIQUETAS: tuple[tuple[str, float, float], ...] = (
    ("MAXIMODA", 0.78, 0.3), ("uniformes", 0.62, 2.4), ("feliz navidad", 0.46, 4.4),
    ("{siguiente}", 0.32, 1.3), ("{ tienda }", 0.18, 3.5), ("ventas++", 0.55, 5.6),
)
COLORES_FUEGOS: tuple[Color, ...] = ((255, 70, 90), (90, 200, 255), (255, 210, 60), (180, 110, 255), (90, 255, 150))


def _fuegos(c: Cuadro, t: float, colores: tuple[Color, ...] = COLORES_FUEGOS) -> None:
    """Fuegos artificiales: un cohete sube con su estela y revienta en chispas que caen."""
    alto, ancho = len(c), len(c[0])
    for n in range(4):
        h = _hash(n, 2027)
        periodo = 3.2 + (h % 10) / 10
        salida = 1.0 + n * 0.9 + (h >> 4) % 10 / 10       # cuándo sale el primero
        if t < salida:
            continue
        fase = (t - salida) % periodo
        ronda = int((t - salida) / periodo)
        h = _hash(n, ronda, 7)
        lado = -1 if n % 2 == 0 else 1
        x0 = ancho // 2 + lado * (ancho // 5 + h % max(1, ancho // 6))
        cima = 2 + (h >> 6) % max(1, alto // 4)
        color = colores[(h >> 3) % len(colores)]
        subida = 0.8
        if fase < subida:                                 # el cohete
            y = int(alto - 5 - (alto - 5 - cima) * fase / subida)
            for k in range(4):
                _poner(c, x0, y + k, ("|" if k == 0 else ".", _escala((255, 230, 170), 1 - k / 4)))
            continue
        e = fase - subida                                 # la explosión
        if e > 1.6:
            continue
        vida = 1 - e / 1.6
        for k in range(28):
            a = k / 28 * math.tau
            v = 9 + (_hash(n, ronda, k) % 5)
            px = x0 + math.cos(a) * v * e * 2.0
            py = cima + math.sin(a) * v * e * 0.9 + 4 * e * e   # cae con la gravedad
            ch = "*" if vida > 0.6 else "+" if vida > 0.3 else "."
            _poner(c, int(px), int(py), (ch, _escala(_mezcla(color, (255, 255, 240), max(0.0, vida - 0.75) * 3), 0.35 + 0.65 * vida)))
        if e < 0.12:                                      # el destello del estallido
            _poner(c, x0, cima, ("@", (255, 255, 240)))


def _cuenta_regresiva(ahora: datetime) -> str:
    falta = datetime(ahora.year + 1, 1, 1) - ahora
    horas, resto = divmod(falta.seconds, 3600)
    return f"faltan {falta.days}d {horas:02d}h {resto // 60:02d}m para {ahora.year + 1}"


def cuadro_arbol(t: float, ancho: int, alto: int, puntos: list[Punto], ahora: datetime | None = None) -> Cuadro:
    c = _nuevo(ancho, alto)
    _cielo(c, t)
    _fuegos(c, t)

    alto_arbol = alto - 7
    cx = ancho // 2
    arriba = 3
    esc_y = alto_arbol * 0.74
    esc_x = esc_y * 1.3                                   # las celdas son el doble de altas que anchas
    giro = 2.4 + t * 0.6
    cs, sn = math.cos(giro), math.sin(giro)
    ci, si = math.cos(INCLINACION), math.sin(INCLINACION)

    def proyectar(x: float, y: float, z: float) -> tuple[int, int, float]:
        """Mundo → pantalla, con la cámara un poco arriba y perspectiva."""
        xr = x * cs + z * sn
        zr = -x * sn + z * cs                             # z > 0: hacia quien mira
        k = 1 / (1 - PERSPECTIVA * zr)
        abajo = (0.5 - y) * ci + zr * si
        return int(round(cx + xr * esc_x * k)), int(round(arriba + esc_y * (0.5 + abajo * k))), zr

    # Suelo nevado: un disco que gira con el árbol, con la sombra del árbol encima.
    for i in range(1400):
        h = _hash(i, 13)
        r = 1.12 * math.sqrt((h % 1000) / 1000)
        a = ((h >> 10) % 3600) / 3600 * math.tau
        sx, sy, z = proyectar(r * math.cos(a), -0.03, r * math.sin(a))
        if not (0 <= sy < alto - 4 and 0 <= sx < ancho):
            continue
        luz = (0.45 + 0.55 * (z + 1.12) / 2.24) * (1 - 0.5 * (r / 1.12) ** 3)
        if r < 0.75:
            luz *= 0.35 + 0.65 * (r / 0.75) ** 2          # la sombra del árbol
        c[sy][sx] = ("." if luz < 0.45 else ":" if luz < 0.75 else "*", _escala(SUELO, 0.2 + 0.8 * luz))

    zbuf = [[-9.0] * ancho for _ in range(alto)]
    brillo_luz: list[tuple[int, int, Color]] = []
    luces_on = letras = 0
    for p in puntos:
        if t < p.aparece or p.tipo == "estrella":
            continue
        sx, sy, z = proyectar(p.x, p.y, p.z)
        adorno = 0.0 if p.tipo == "aguja" else 0.25     # los adornos van encima de las ramas
        if not (0 <= sy < alto and 0 <= sx < ancho) or z + adorno <= zbuf[sy][sx]:
            continue
        nx = p.nx * cs + p.nz * sn
        nz = -p.nx * sn + p.nz * cs
        difusa = max(0.0, nx * _LX + p.ny * _LY + nz * _LZ)
        brillo = max(0.0, difusa - 0.82) * 5              # el reflejo fuerte, del lado de la luz
        fondo = 0.35 + 0.65 * (z + 1) / 2                 # lo de atrás, mucho más oscuro
        nuevo = max(0.0, 1 - (t - p.aparece) / DESTELLO)  # al aparecer, un destello
        letra, color = p.letra, p.color

        if p.tipo == "aguja":
            luz = (0.22 + 0.78 * difusa) * fondo
            if p.color == ESCARCHA:
                base = _escala(ESCARCHA, 0.4 + 0.6 * luz)
            else:
                tono = (_hash(int(p.x * 997), int(p.z * 991)) % 100) / 100
                claro = _mezcla(VERDE_CLARO, VERDE_LIMA, tono * 0.6)
                base = _mezcla(VERDE_OSCURO, claro, luz)
            color = _mezcla(_mezcla(base, (230, 255, 200), brillo * 0.5), ESCARCHA, nuevo)
            letra = p.letra if luz > 0.42 else _RAMPA[max(1, min(len(_RAMPA) - 1, int(luz * 2.4 * len(_RAMPA))))]
            letras += 1
        elif p.tipo == "guirnalda":
            luz = 0.3 + 0.7 * difusa * fondo + 0.15
            color = _mezcla(_mezcla(_escala(ORO, luz), (255, 250, 210), brillo), (255, 255, 230), nuevo)
            letra = "~" if z > -0.2 else "-"
        elif p.tipo == "esfera":
            luz = 0.3 + 0.7 * difusa * fondo
            color = _mezcla(_escala(p.color, luz), (255, 255, 255), max(nuevo, brillo))
            letra = "@" if z > 0.1 else "o" if z > -0.4 else "."
        elif p.tipo == "luz":
            fase = math.sin(t * 5 + p.x * 40 + p.z * 30)
            if fase < -0.35:
                continue                                  # apagada en este instante
            luces_on += 1
            color = _escala(p.color, (0.7 + 0.3 * fase) * (0.5 + 0.5 * fondo))
            letra = "*" if fase > 0.4 else "o"
            if z > -0.3 and fase > 0.4:
                brillo_luz.append((sx, sy, p.color if fase > 0.4 else color))
        zbuf[sy][sx] = z + adorno
        c[sy][sx] = (letra, color)

    # Cada luz encendida tiñe su alrededor y su fondo: el brillo del video.
    for sx, sy, color in brillo_luz:
        c.fondo[(sx, sy)] = _escala(color, 0.22)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            x, y = sx + dx, sy + dy
            if 0 <= y < alto and 0 <= x < ancho and c[y][x][0] != " ":
                ch, actual = c[y][x]
                c[y][x] = (ch, _mezcla(actual, color, 0.4))

    if t >= ARMADO["estrella"][0]:
        _estrella(c, t - ARMADO["estrella"][0], *proyectar(0.0, 0.985, 0.0)[:2])

    # Las palabras que flotan: solo se leen cuando pasan por delante.
    if t > ARMADO["luz"][0]:
        anio = (ahora or datetime.now()).year
        for texto, y, a in ETIQUETAS:
            texto = texto.replace("{siguiente}", str(anio + 1))
            r = 1.05 * 0.95 * (1 - y) + 0.12
            sx, sy, z = proyectar(r * math.cos(a), y, r * math.sin(a))
            if z > 0.15:
                _texto(c, sx - len(texto) // 2, sy, texto, _escala((255, 255, 255), 0.55 + 0.45 * z))

    # Panel de arriba, como en el de Año Nuevo.
    _texto(c, 1, 0, "// MAXIMODA_NAVIDAD", (120, 230, 140))
    if ahora is not None:
        _texto(c, 1, 1, _cuenta_regresiva(ahora), TEXTO_HUD)

    # HUD como en el video.
    grados = math.degrees(giro) % 360
    _texto(c, ancho - 11, 0, f"t {t:05.2f}s", TIEMPO_HUD)
    base = alto - 4
    _texto(c, 1, base, f"maximoda  -  uniformes  -  {(ahora or datetime.now()).year}", TEXTO_HUD)
    _texto(c, 1, base + 1, f"rotacion {grados:6.1f}    luces {luces_on:3d}", TEXTO_HUD)
    _texto(c, 1, base + 2, f"letras {letras:,}", TEXTO_HUD)
    _texto(c, 1, base + 3, "py arbol_maximoda.py", TEXTO_HUD)
    fps = f"corriendo  -  {FPS} fps"
    _texto(c, ancho - len(fps) - 1, base + 3, fps, TEXTO_HUD)
    return c


def _estrella(c: Cuadro, t: float, cx: int, cy: int) -> None:
    """La estrella de la punta: resplandor que late, rayos que giran y chispas."""
    entrada = min(1.0, t / 0.4)                           # se enciende con un golpe de luz
    latido = 0.8 + 0.2 * math.sin(t * 6)
    golpe = max(0.0, 1 - t / 0.5) * 0.8
    # Resplandor: anillos de polvo dorado que laten (con letras, no con bloques de fondo).
    for anillo in range(1, 4):
        rx, ry = (2.5 + anillo * 2.2) * (1 + golpe), (1 + anillo * 0.9) * (1 + golpe)
        for k in range(int(rx * 3)):
            a = k / int(rx * 3) * math.tau + t * (0.6 if anillo % 2 else -0.6)
            x, y = int(round(cx + math.cos(a) * rx)), int(round(cy + math.sin(a) * ry))
            if 0 <= y < len(c) and 0 <= x < len(c[0]) and c[y][x][0] in " .+*":
                f = (1 - anillo / 4) * latido * entrada * (0.6 + 0.4 * math.sin(t * 5 + k))
                c[y][x] = (".:"[anillo % 2] if f < 0.5 else "*", _escala((255, 200, 70), 0.3 + 0.7 * f))
    _halo(c, cx, cy, 2.5, 1.2, (150, 110, 20), (latido + golpe) * entrada)

    largo = (3 + 1.5 * math.sin(t * 3) + 3 * golpe) * entrada
    for k in range(8):
        a = k * math.tau / 8 + t * 0.8
        dx, dy = math.cos(a), math.sin(a) * 0.5           # las celdas son altas: rayos achatados
        ch = "-" if abs(dy) < 0.15 else "|" if abs(dx) < 0.3 else "/" if dx * dy < 0 else "\\"
        for paso in range(1, int(largo * (1.4 if k % 2 == 0 else 0.9)) + 1):
            f = (1 - paso / (largo * 1.5 + 1)) * latido
            _poner(c, int(round(cx + dx * paso * 2)), int(round(cy + dy * paso * 2)),
                   (ch, _mezcla((255, 170, 30), (255, 255, 220), f)))

    for k in range(10):                                   # chispas alrededor
        h = _hash(k, int(t * 8))
        if h % 3:
            continue
        a = (h % 360) / 360 * math.tau
        d = 3 + (h >> 9) % 6
        _poner(c, int(cx + math.cos(a) * d * 2), int(cy + math.sin(a) * d), ("+" if h % 2 else "*", (255, 240, 170)))

    for dx, ch in ((-1, "<"), (0, "*"), (1, ">")):
        _poner(c, cx + dx, cy, (ch, (255, 255, 235)))
    c.fondo[(cx, cy)] = (200, 150, 40)


# ───────────────────────────────────────────────────────────── el resto del año

# Letra de bloques con sombra (la de los banners de terminal). En la consola
# de Windows estos caracteres existen en las páginas de códigos 437 y 850.
_SOMBRA = {
    "M": ["███╗   ███╗", "████╗ ████║", "██╔████╔██║", "██║╚██╔╝██║", "██║ ╚═╝ ██║", "╚═╝     ╚═╝"],
    "A": [" █████╗ ", "██╔══██╗", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"],
    "X": ["██╗  ██╗", "╚██╗██╔╝", " ╚███╔╝ ", " ██╔██╗ ", "██╔╝ ██╗", "╚═╝  ╚═╝"],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "O": [" ██████╗ ", "██╔═══██╗", "██║   ██║", "██║   ██║", "╚██████╔╝", " ╚═════╝ "],
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
}


def filas_letrero() -> list[str]:
    return ["".join(_SOMBRA[ch][i] for ch in LETRAS) for i in range(6)]


_GRANDE = {
    "A": ["    _    ", "   / \\   ", "  / _ \\  ", " / ___ \\ ", "/_/   \\_\\"],
    "X": ["__  __", "\\ \\/ /", " \\  / ", " /  \\ ", "/_/\\_\\"],
    "D": [" ____  ", "|  _ \\ ", "| | | |", "| |_| |", "|____/ "],
    "U": [" _   _ ", "| | | |", "| | | |", "| |_| |", " \\___/ "],
    "N": [" _   _ ", "| \\ | |", "|  \\| |", "| |\\  |", "|_| \\_|"],
    "I": [" ___ ", "|_ _|", " | | ", " | | ", "|___|"],
    "F": [" _____ ", "|  ___|", "| |_   ", "|  _|  ", "|_|    "],
    "O": ["  ___  ", " / _ \\ ", "| | | |", "| |_| |", " \\___/ "],
    "R": [" ____  ", "|  _ \\ ", "| |_) |", "|  _ < ", "|_| \\_\\"],
    "M": [" __  __ ", "|  \\/  |", "| |\\/| |", "| |  | |", "|_|  |_|"],
    "E": [" _____ ", "| ____|", "|  _|  ", "| |___ ", "|_____|"],
    "S": [" ____  ", "/ ___| ", "\\___ \\ ", " ___) |", "|____/ "],
}


# ───────────────────────────────────────────────────────────── rollo hacker

GLIFOS = "01<>/\\|{}[]$#%&*+=?!ABCDEF0123456789ZXKQ"

# Cuándo pasa cada cosa (segundos desde que empieza su parte).
T_DESCIFRAR = 1.2       # antes, solo lluvia
T_TECLEAR = 3.0         # MAXIMODA ya descifrada; empiezan las líneas
T_ARBOL = 6.5           # en temporada, lo que dura el árbol antes del letrero


def _hash(*n: int) -> int:
    h = 2166136261
    for v in n:
        h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    return h


def _glifo(*n: int) -> str:
    return GLIFOS[_hash(*n) % len(GLIFOS)]


def _limpiar(c: Cuadro, x0: int, y0: int, x1: int, y1: int) -> None:
    for y in range(max(0, y0), min(len(c), y1)):
        for x in range(max(0, x0), min(len(c[0]), x1)):
            c[y][x] = VACIO


def lineas_terminal(hoy: date) -> list[str]:
    return [
        "root@maximoda:~# ./actualizar_pos --tienda",
        "[+] MAXIMODA // sistema de punto de venta",
        f"[+] fecha {hoy:%d/%m/%Y}",
        "[+] cargando actualizador ................ OK",
        "[>] ACCESO CONCEDIDO",
    ]


# Neón cyberpunk (Dany: «dale más toque cyberpunk» al letrero).
CIAN: Color = (0, 240, 255)
MAGENTA: Color = (255, 40, 200)
AMARILLO: Color = (252, 238, 10)
MORADO: Color = (110, 30, 160)
BLANCO_NEON: Color = (235, 245, 255)


def _lluvia_neon(c: Cuadro, t: float, fuerza: float) -> None:
    """La lluvia de caracteres, en columnas cian y magenta."""
    alto, ancho = len(c), len(c[0])
    for x in range(ancho):
        h = _hash(x, 99)
        if h % 4 == 0:
            continue
        tono = CIAN if h % 3 else MAGENTA
        v = 6 + h % 12
        largo = 5 + (h >> 5) % 14
        cabeza = int((h % 97) + t * v) % (alto + largo)
        for k in range(largo):
            y = cabeza - k
            if 0 <= y < alto:
                f = (1 - k / largo) * fuerza * (0.75 if y % 2 else 1.0)   # líneas de escaneo
                color = BLANCO_NEON if k == 0 and fuerza >= 1 else _escala(tono, 0.12 + 0.88 * f)
                c[y][x] = (_glifo(x, y, int(t * 12) + k), color)


def _piso_neon(c: Cuadro, t: float) -> None:
    """Piso de rejilla que corre hacia quien mira, con el horizonte en magenta."""
    alto, ancho = len(c), len(c[0])
    horizonte = int(alto * 0.74)
    cx = ancho / 2
    for y in range(horizonte + 1, alto):
        prof = (y - horizonte) / (alto - horizonte)       # 0 en el horizonte, 1 al frente
        for x in range(ancho):
            c[y][x] = VACIO                               # bajo el horizonte no llueve
            dx = (x - cx) / (prof * ancho * 0.13 + 0.8)
            if abs(dx - round(dx)) < 0.06 * (1 + prof):
                ch = "|" if abs(x - cx) < 2 else "/" if x < cx else "\\"
                c[y][x] = (ch, _escala(CIAN, 0.2 + 0.5 * prof))
    for k in range(6):                                    # las líneas que se acercan
        d = ((k + t * 1.2) % 6) / 6
        y = horizonte + 1 + int(d * d * (alto - horizonte - 1))
        if horizonte < y < alto:
            _texto(c, 0, y, "-" * ancho, _escala(MAGENTA, 0.25 + 0.6 * d))
    _texto(c, 0, horizonte, "_" * ancho, _escala(MAGENTA, 0.9))


def _marco(c: Cuadro, x0: int, y0: int, x1: int, y1: int, t: float) -> None:
    """Esquinas de HUD alrededor del letrero, con etiquetas."""
    largo = 5
    for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        for k in range(largo):
            _poner(c, x + dx * k, y, ("=", CIAN))
        for k in range(1, 3):
            _poner(c, x, y + dy * k, ("|", CIAN))
        _poner(c, x, y, ("+", BLANCO_NEON))
    _texto(c, x0 + 7, y0, "[ NET://MAXIMODA.POS ]", MAGENTA)
    estado = "SYS.OK" if int(t * 2) % 2 else "SYS.OK_"
    _texto(c, x1 - 6 - len(estado), y1, estado, AMARILLO)
    _texto(c, x0 + 7, y1, f"0x{_hash(int(t * 4)) & 0xFFFF:04X}  //  SECTOR 7", _escala(CIAN, 0.7))


def cuadro_hacker(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """Lluvia de neón → MAXIMODA se descifra con glitch → líneas que se teclean."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    _lluvia_neon(c, t, fuerza=1.0 if t < T_DESCIFRAR else 0.35)
    if t < T_DESCIFRAR:
        return c
    _piso_neon(c, t)

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(3, alto // 2 - 9)
    lineas = lineas_terminal(hoy)
    _limpiar(c, x0 - 4, y0 - 2, x0 + w + 4, y0 + 10 + len(lineas))
    _marco(c, x0 - 4, y0 - 2, x0 + w + 3, y0 + 9 + len(lineas), t)

    avance = min(1.0, (t - T_DESCIFRAR) / (T_TECLEAR - T_DESCIFRAR - 0.3))
    golpe = _hash(int(t * 12), 3) % 11 == 0               # de vez en cuando, glitch fuerte
    parpadeo = _hash(int(t * 15), 5) % 17 == 0            # el neón «tiembla»
    for j, fila in enumerate(filas):
        corte = (_hash(int(t * 12), j) % 7 - 3) if golpe and j in (1, 2, 4) else 0
        degradado = _mezcla(CIAN, MAGENTA, j / (len(filas) - 2))   # la última fila es solo sombra
        for i, ch in enumerate(fila):
            if ch == " ":
                continue
            umbral = (_hash(i, j, 7) % 1000) / 1000
            x, y = x0 + i + corte, y0 + j
            if umbral >= avance:
                _poner(c, x, y, (_glifo(i, j, int(t * 20)), _escala(MAGENTA if (i + j) % 2 else CIAN, 0.55)))
                continue
            if ch == "█":
                color = _escala(degradado, 0.55 if parpadeo else 1.0)
                if golpe and corte:
                    color = AMARILLO
                # Aberración de color: copias corridas en cian y magenta, como pantalla rota.
                if golpe or avance < 1:
                    for desfase, tinte in ((-1, CIAN), (1, MAGENTA)):
                        if 0 <= x + desfase < ancho and c[y][x + desfase][0] == " ":
                            c[y][x + desfase] = ("▓", _escala(tinte, 0.5))
            else:
                color = MORADO                            # la sombra de las letras
            _poner(c, x, y, (ch, color))

    sub = " S I S T E M A   D E   P U N T O   D E   V E N T A "
    if avance >= 1:
        sx = (ancho - len(sub)) // 2
        for k, ch in enumerate(sub):                      # cinta amarilla con letras negras
            _poner(c, sx + k, y0 + 7, (ch, (10, 10, 10)))
            c.fondo[(sx + k, y0 + 7)] = AMARILLO

    if t >= T_TECLEAR:
        letras = int((t - T_TECLEAR) * 80)                # 80 letras por segundo
        y = y0 + 9
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            if linea.startswith("[>]"):
                _texto(c, x0, y, visible, (10, 10, 10))
                for k in range(len(visible)):
                    c.fondo[(x0 + k, y)] = MAGENTA
            elif linea.startswith("root"):
                _texto(c, x0, y, visible, CIAN)
            else:
                _texto(c, x0, y, visible[:3], MAGENTA)
                _texto(c, x0 + 3, y, visible[3:], BLANCO_NEON)
            if letras < len(linea) or linea is lineas[-1]:
                if int(t * 3) % 2 == 0:                   # cursor que parpadea
                    _poner(c, x0 + len(visible), y, ("█", AMARILLO))
            letras -= len(linea)
            y += 1
    return c


def cuadro_letrero_navidad(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero de diciembre: MAXIMODA de bastón de dulce que cae con nieve, luces y moño."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    _cielo(c, t + T_ARBOL)
    for y in range(alto - 3, alto):                       # montones de nieve
        for x in range(ancho):
            onda = math.sin(x * 0.23) + math.sin(x * 0.07 + 1)
            if y - (alto - 3) >= 1 - onda * 0.6:
                c[y][x] = ("▓" if y == alto - 1 else "▒", _escala((225, 235, 255), 0.55 + 0.15 * (y - alto + 3)))

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(5, alto // 2 - 8)
    lineas = lineas_terminal(hoy)

    # Guirnalda de luces que cuelga arriba del letrero.
    for x in range(x0 - 4, x0 + w + 4):
        tramo = ((x - x0 + 4) % 18) / 18                  # cuelga en «columpios» de 18
        y = y0 - 4 + int(round(math.sin(math.pi * tramo) * 2))
        _poner(c, x, y, ("-" if 0.2 < tramo < 0.8 else "~", (70, 140, 70)))
        if (x - x0) % 3 == 0:
            n = (x - x0) // 3
            encendida = (n + int(t * 4)) % 3 != 0
            color = LUCES[n % len(LUCES)]
            _poner(c, x, y + 1, ("o" if encendida else ".", color if encendida else _escala(color, 0.35)))
            if encendida:
                c.fondo[(x, y + 1)] = _escala(color, 0.25)

    # Cada letra cae desde arriba, una tras otra, y rebota un poco.
    inicio = 0
    for k, letra in enumerate(LETRAS):
        ancho_letra = len(_SOMBRA[letra][0])
        tk = t - k * 0.12
        if tk <= 0:
            inicio += ancho_letra
            continue
        caida = max(0.0, 1 - tk / 0.45)
        rebote = abs(math.sin(min(tk, 0.9) * 9)) * max(0.0, 1 - tk / 0.9) * 1.5 if tk > 0.45 else 0
        dy = -int(round(caida * caida * (y0 + 6) + rebote))
        for j in range(6):
            for i, ch in enumerate(_SOMBRA[letra][j]):
                if ch == " ":
                    continue
                x, y = x0 + inicio + i, y0 + j + dy
                if ch == "█":
                    raya = ((inicio + i) // 2 + j) % 3 == 0   # bastón de dulce: rayas blancas
                    color = (250, 250, 250) if raya else (235, 25, 45)
                else:
                    color = (255, 195, 40)                # la sombra, dorada
                _poner(c, x, y, (ch, color))
                if j == 0 and ch == "█":                  # nieve encima de cada letra
                    _poner(c, x, y - 1, ("▄", (240, 248, 255)))
        inicio += ancho_letra

    if t > 1.4:                                           # el moño rojo con letras blancas
        moño = " ~  F E L I Z   N A V I D A D  ~ "
        sx = (ancho - len(moño)) // 2
        for k, ch in enumerate(moño):
            _poner(c, sx + k, y0 + 7, (ch, (255, 255, 255)))
            c.fondo[(sx + k, y0 + 7)] = (190, 20, 40)
        _poner(c, sx - 1, y0 + 7, ("<", (190, 20, 40)))
        _poner(c, sx + len(moño), y0 + 7, (">", (190, 20, 40)))

    if t > 1.8:
        letras = int((t - 1.8) * 80)
        y = y0 + 9
        _limpiar(c, x0 - 1, y, x0 + w, y + len(lineas))
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            if linea.startswith("[>]"):
                _texto(c, x0, y, visible, (255, 255, 255))
                for k in range(len(visible)):
                    c.fondo[(x0 + k, y)] = (20, 120, 50)
            elif linea.startswith("root"):
                _texto(c, x0, y, visible, (255, 210, 90))
            else:
                _texto(c, x0, y, visible[:3], (60, 210, 100))
                _texto(c, x0 + 3, y, visible[3:], (245, 240, 230))
            if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
                _poner(c, x0 + len(visible), y, ("█", (235, 25, 45)))
            letras -= len(linea)
            y += 1
    return c


# ───────────────────────────────────────────────────────────── Halloween

# Homenaje a «El extraño mundo de Jack» (Dany: «muchas referencias… la escena
# del rey calabaza girando mientras se incendia»). Todo es dibujo nuestro: un
# espantapájaros con cabeza de calabaza que gira en su poste y se prende, el
# cerro en espiral frente a la luna llena, murciélagos, tumbas y rayas de
# traje. Ningún personaje ni dibujo de la película (el repo es público).
NARANJA: Color = (255, 130, 20)
NARANJA_OSCURO: Color = (95, 32, 4)
MORADO_NOCHE: Color = (70, 30, 105)
LUNA: Color = (252, 206, 92)
VERDE_TALLO: Color = (110, 140, 40)
T_FUEGO = 2.0           # cuando se prende el espantapájaros
T_LLAMAS = 2.4          # lo que tarda el fuego en subir hasta la cabeza

_CABEZA_Y, _CABEZA_RX, _CABEZA_RY = 0.70, 0.19, 0.155


def armar_espantapajaros(semilla: int = 31) -> list[Punto]:
    """Nube de puntos del cuerpo: poste, brazos con mangas, túnica rasgada a
    rayas, paja y un moño de murciélago. La cabeza se dibuja aparte."""
    rnd = random.Random(semilla)
    pts: list[Punto] = []
    for i in range(160):                                  # el poste
        y = i / 160 * 0.56
        a = rnd.random() * math.tau
        pts.append(Punto(0.016 * math.cos(a), y, 0.016 * math.sin(a), "|", (115, 72, 36), "palo", 0, math.cos(a), 0, math.sin(a)))
    for i in range(200):                                  # el travesaño de los brazos
        x = -0.47 + 0.94 * i / 200
        a = rnd.random() * math.tau
        pts.append(Punto(x, 0.5 + 0.012 * math.sin(a), 0.012 * math.cos(a), "=", (115, 72, 36), "palo", 0, 0, math.sin(a), math.cos(a)))
    for i in range(700):                                  # mangas rotas
        x = rnd.uniform(-0.38, 0.38)
        if abs(x) < 0.07:
            continue
        a = rnd.random() * math.tau
        r = 0.05 + 0.012 * rnd.random()
        pts.append(Punto(x, 0.5 + r * math.sin(a), r * math.cos(a), rnd.choice("()/\\"), (0, 0, 0), "trapo", 0, 0, math.sin(a), math.cos(a)))
    for i in range(3600):                                 # la túnica: se abre hacia abajo y acaba en jirones
        a = rnd.random() * math.tau
        jiron = 0.11 + 0.10 * (_hash(int(a * 9), 5) % 100) / 100
        y = rnd.uniform(jiron, 0.54)
        r = 0.065 + (0.54 - y) * 0.42
        x, z = r * math.cos(a), r * math.sin(a)
        letra = rnd.choice("/\\)(") if y < jiron + 0.04 else "|"
        pts.append(Punto(x, y, z, letra, (0, 0, 0), "trapo", 0, *_normal(x, z, 0.25)))
    for i in range(160):                                  # paja en las manos y abajo
        lado = 1 if i % 2 else -1
        x = lado * rnd.uniform(0.37, 0.5)
        y = 0.5 + rnd.uniform(-0.05, 0.05) - (abs(x) - 0.37) * rnd.uniform(-0.6, 0.6)
        pts.append(Punto(x, y, rnd.uniform(-0.04, 0.04), rnd.choice("'\",/\\`"), (225, 190, 80), "paja", 0, lado, 0, 0))
    for i, ch in enumerate("^v^"):                        # el moño de murciélago
        pts.append(Punto(-0.03 + i * 0.03, 0.555, 0.085, ch, (235, 235, 240), "moño", 0, 0, 0, 1))
    return pts


def _cielo_noche(c: Cuadro, t: float) -> None:
    alto, ancho = len(c), len(c[0])
    for k in range(ancho * alto // 34):
        h = _hash(k, 1031)
        x, y = h % ancho, (h >> 8) % max(1, alto - 6)
        b = 0.3 + 0.3 * math.sin(t * (1 + h % 3) + (h >> 16) % 7)
        _poner(c, x, y, ("." if b < 0.5 else "+", _mezcla((120, 90, 160), (230, 220, 255), b)))


def _luna(c: Cuadro, cx: int, cy: int, r: float) -> None:
    """Luna llena con cráteres, pintada de fondo (lo de enfrente queda en silueta)."""
    for y in range(int(cy - r) - 2, int(cy + r) + 3):
        for x in range(int(cx - 2 * r) - 4, int(cx + 2 * r) + 5):
            d = math.hypot((x - cx) / 2, y - cy) / r
            if not (0 <= y < len(c) and 0 <= x < len(c[0])):
                continue
            if d <= 1:
                crater = _hash(x // 3, y // 2, 9) % 7 == 0
                tono = _escala(LUNA, 1 - 0.12 * d ** 4 - (0.05 if crater else 0))
                c.fondo[(x, y)] = tono
                c[y][x] = VACIO
            elif d < 1.3 and (x, y) in c.fondo:
                c.fondo[(x, y)] = _mezcla(c.fondo[(x, y)], LUNA, 0.35 * (1.3 - d) / 0.3)   # resplandor


def _cielo_morado(c: Cuadro) -> None:
    """Cielo que va de casi negro arriba a morado en el horizonte."""
    alto, ancho = len(c), len(c[0])
    for y in range(alto):
        color = _mezcla((14, 8, 26), (78, 36, 100), (y / max(1, alto - 1)) ** 1.4)
        for x in range(ancho):
            c.fondo[(x, y)] = color


def _cerro_lejano(c: Cuadro, x0: int, x1: int, alto_cerro: float) -> None:
    """Lomas de atrás, más claras, para que se lea la profundidad."""
    alto = len(c)
    for x in range(max(0, x0), min(len(c[0]), x1)):
        u = (x - x0) / max(1, x1 - x0)
        tope = alto - 4 - alto_cerro * math.sin(math.pi * u) ** 0.8 - math.sin(x * 0.21) * 0.6
        for y in range(max(0, int(tope)), alto):
            c[y][x] = ("█", (52, 34, 84) if y > tope + 0.5 else (70, 48, 108))


def _cerro_espiral(c: Cuadro, sx: float, sy: float, radio: float) -> None:
    """El cerro como en la película: una ola que sube desde la derecha, pasa
    frente a la luna y remata en una espiral que se enrosca hacia adentro.
    (sx, sy) es el centro de la espiral y `radio` su vuelta de afuera, en filas."""
    alto, ancho = len(c), len(c[0])
    cresta = sy - radio

    vueltas = 1.35

    def color(x: float, y: float, tope: float) -> Color:
        veta = 0.5 + 0.5 * math.sin((y - tope) * 1.3 + x * 0.11)       # vetas como pinceladas
        return _mezcla((30, 22, 62), (46, 36, 90), veta)

    def vuelta(a: float) -> tuple[float, float]:
        """Radio y medio grueso de la lengua a un ángulo (0 arriba, luego izquierda, abajo, derecha…)."""
        avance = a / (math.tau * vueltas)
        return radio * (1 - 0.85 * avance), max(0.5, radio * (0.25 - 0.17 * avance))

    r0, g0 = vuelta(0.0)
    cresta = sy - r0 - g0

    def frente(y: float) -> float:
        # La cara de la ola: casi vertical junto a la espiral y luego se abre al pie.
        return sx + 2 * vuelta(1.5 * math.pi)[0] - max(0.0, y - (sy + 0.5 * radio)) * 2.4

    for x in range(max(0, int(sx - 12 * radio)), ancho):
        tope = cresta - (x - sx) / max(1.0, ancho - sx) * radio * 1.1 if x >= sx else float(alto)
        for y in range(0, alto):
            lengua = sx <= x < frente(y) and tope <= y <= tope + 2 * g0   # la cresta sigue hasta la espiral
            if (x >= frente(y) or lengua) and (y >= tope or x < sx):
                orilla = y == int(tope) and x >= sx
                c[y][x] = ("▄" if orilla and tope - int(tope) > 0.5 else "█",
                           (78, 62, 130) if orilla else color(x, y, tope))

    # La lengua de arriba se enrosca en espiral, cada vez más delgada.
    for y in range(int(sy - radio - 3), int(sy + radio + 3)):
        for x in range(int(sx - 2 * radio - 6), int(sx + 2 * radio + 7)):
            if not (0 <= y < alto and 0 <= x < ancho):
                continue
            X, Y = -(x - sx) / 2, -(y - sy)
            rho = math.hypot(X, Y)
            a0 = math.atan2(X, Y) % math.tau
            for k in range(2):
                a = a0 + k * math.tau
                if a > math.tau * vueltas:
                    break
                r, g = vuelta(a)
                if abs(rho - r) <= g:
                    luna = rho - r > g * 0.35 and a < math.pi
                    c[y][x] = ("█", (78, 62, 130) if luna else color(x, y, sy - radio))
                    break

    # Tumbas chuecas sobre la ladera y un caminito de piedras.
    for k in range(9):
        y = int(sy + radio * 0.8 + k * (alto - sy - radio) / 9)
        x = int(frente(y) + 4 + (_hash(k, 77) % 9) + k * 1.5)
        if 0 <= y < alto - 4:
            _texto(c, x, y, "n" if k % 3 else "+", (150, 140, 190))
    for k in range(14):
        y = int(sy + radio + k * 0.8)
        x = int(frente(y) + 2 + math.sin(k * 0.9) * 3)
        if 0 <= y < alto - 4:
            _texto(c, x, y, "o" if k % 2 else ".", (95, 85, 135))


def _murcielagos(c: Cuadro, t: float, mx: int, my: int) -> None:
    alto, ancho = len(c), len(c[0])
    for k in range(7):
        u = (t * 0.16 + k * 0.143) % 1                   # salen de la luna y cruzan
        x = int(mx - u * (ancho * 0.95) + math.sin(t * 2 + k) * 3)
        y = int(my - 3 + math.sin(u * math.tau * 1.5 + k) * 3 - u * 4 + (k % 3))
        ala = "/^v^\\" if int(t * 9 + k) % 2 else "-^v^-"
        for i, ch in enumerate(ala):
            xx = x + i - 2
            if 0 <= y < alto and 0 <= xx < ancho:
                sobre_luna = sum(c.fondo.get((xx, y), (0, 0, 0))) > 380
                _poner(c, xx, y, (ch, (25, 10, 35) if sobre_luna else (150, 100, 185)))


_LAPIDA = (" ___ ", "/   \\", "|RIP|", "|___|")
_CRUZ = (" | ", "-+-", " | ", " | ")


def _panteon(c: Cuadro, t: float) -> None:
    """Suelo, tumbas a la izquierda y neblina que corre."""
    alto, ancho = len(c), len(c[0])
    piso = alto - 4
    for x in range(ancho):
        if c[piso][x][0] == " ":
            _poner(c, x, piso, ("_,._"[_hash(x, 3) % 4], (70, 55, 80)))
    for n, (x0, arte) in enumerate(((2, _LAPIDA), (9, _CRUZ), (14, _LAPIDA))):
        for j, fila in enumerate(arte):
            for i, ch in enumerate(fila):
                if ch != " ":
                    _poner(c, x0 + i, piso - len(arte) + 1 + j, (ch, (150, 145, 170) if ch != "R" and ch != "I" and ch != "P" else (200, 190, 210)))
    for y in range(piso + 1, alto):
        for x in range(ancho):
            v = math.sin(x * 0.18 - t * 1.6 + y) + math.sin(x * 0.07 + t * 0.9)
            if v > 0.6:
                _poner(c, x, y, ("~" if v > 1.1 else "-", _escala((150, 130, 175), 0.35 + 0.25 * (v - 0.6))))


def _faltan_para_navidad(hoy: date) -> str:
    navidad = date(hoy.year, 12, 25)
    if navidad < hoy:
        navidad = date(hoy.year + 1, 12, 25)
    return f"faltan {(navidad - hoy).days} dias para navidad"


def _color_llama(vida: float) -> tuple[str, Color]:
    """Del centro blanco-amarillo al humo: cómo se ve una lengua de fuego según su edad."""
    if vida < 0.2:
        return "#", (255, 240, 170)
    if vida < 0.4:
        return "*", (255, 195, 40)
    if vida < 0.6:
        return "+", (255, 115, 10)
    if vida < 0.8:
        return ":", (200, 40, 10)
    return ".", (90, 70, 85)


def cuadro_rey_calabaza(t: float, ancho: int, alto: int, cuerpo: list[Punto], hoy: date | None = None) -> Cuadro:
    """El espantapájaros con cabeza de calabaza gira en su poste y se incendia."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    _cielo_morado(c)
    _cielo_noche(c, t)
    mx, my, mr = int(ancho * 0.64), int(alto * 0.38), max(5.0, alto * 0.3)
    _cerro_lejano(c, -5, int(ancho * 0.55), alto * 0.16)
    _luna(c, mx, my, mr)
    _murcielagos(c, t, mx, my)
    _cerro_espiral(c, mx - 1.0 * mr, my + 0.62 * mr, mr * 0.58)
    _panteon(c, t)

    piso = alto - 4
    cx = int(ancho * 0.25)
    esc_y = (alto - 7) / 0.95
    esc_x = esc_y * 1.9
    giro = 0.6 + 1.1 * t + 0.32 * t * t                  # cada vez más rápido
    cs, sn = math.cos(giro), math.sin(giro)
    inc = 0.12
    fuego = min(1.0, max(0.0, (t - T_FUEGO) / T_LLAMAS))  # qué tanto ha subido
    altura_fuego = -0.05 + fuego * 1.0 if t >= T_FUEGO else -1.0

    def proyectar(x: float, y: float, z: float) -> tuple[int, int, float]:
        xr = x * cs + z * sn
        zr = -x * sn + z * cs
        return int(round(cx + xr * esc_x)), int(round(piso - (y * math.cos(inc) - zr * math.sin(inc)) * esc_y)), zr

    # La leña de abajo: lo primero que agarra fuego.
    for i in range(-5, 6):
        _poner(c, cx + i, piso, ("/\\"[(i + 5) % 2], (120, 75, 40)))
        _poner(c, cx + i // 2, piso - 1, ("/\\"[(i + 5) % 2], (120, 75, 40)))

    zbuf: dict[tuple[int, int], float] = {}
    ardiendo: list[tuple[int, int]] = []
    lx, ly, lz = 0.6, 0.45, 0.66                          # la luz de la luna, de la derecha
    for p in cuerpo:
        sx, sy, z = proyectar(p.x, p.y, p.z)
        if not (0 <= sy < alto and 0 <= sx < ancho) or z <= zbuf.get((sx, sy), -9.0):
            continue
        nx = p.nx * cs + p.nz * sn
        nz = -p.nx * sn + p.nz * cs
        luz = 0.25 + 0.75 * max(0.0, nx * lx + p.ny * ly + nz * lz)
        if p.tipo == "trapo":
            raya = int(math.atan2(p.z, p.x) / math.tau * 12 + 12) % 2   # traje a rayas
            base = (225, 220, 230) if raya else (70, 45, 95)
            color = _escala(base, 0.35 + 0.65 * luz)
        elif p.tipo == "moño":
            color = p.color if z > 0 else _escala(p.color, 0.3)
        else:
            color = _escala(p.color, 0.4 + 0.6 * luz)
        if p.y < altura_fuego:                            # lo que ya arde: brasa que parpadea
            f = 0.5 + 0.5 * math.sin(t * 17 + p.x * 50 + p.y * 70)
            color = _mezcla(_mezcla((60, 10, 0), (255, 110, 10), f), color, 0.15)
            ardiendo.append((sx, sy))
        zbuf[(sx, sy)] = z
        c[sy][sx] = (p.letra, color)

    # La cabeza: calabaza con gajos, tallo y cara calada que brilla por dentro.
    hx, hy = proyectar(0, _CABEZA_Y, 0)[:2]
    ry, rx = _CABEZA_RY * esc_y, _CABEZA_RX * esc_x
    quemada = max(0.0, (altura_fuego - (_CABEZA_Y - _CABEZA_RY)) / (2 * _CABEZA_RY))
    vela = 0.75 + 0.25 * math.sin(t * 11) * math.sin(t * 7.3)
    rampa = ".:-=+*#%@"
    for y in range(int(hy - ry) - 1, int(hy + ry) + 2):
        for x in range(int(hx - rx) - 1, int(hx + rx) + 2):
            u, v = (x - hx) / rx, (hy - y) / ry
            d = u * u + v * v
            if d > 1 or not (0 <= y < alto and 0 <= x < ancho):
                continue
            w = math.sqrt(1 - d)
            xo, zo = u * cs - w * sn, u * sn + w * cs     # el punto, en el marco de la calabaza
            phi = math.atan2(xo, zo)                      # 0: de frente
            a, b = phi / (math.pi / 2), v
            surco = abs(math.sin(5 * phi))                # 10 gajos
            luz = (0.15 + 0.85 * max(0.0, u * 0.6 + v * 0.42 + w * 0.68)) * (0.45 + 0.55 * surco ** 0.6)
            calado = False
            if abs(a) < 1:
                for ex in (-0.4, 0.4):                    # ojos de triángulo
                    if 0.1 < b < 0.5 and abs(a - ex) < 0.22 * (0.5 - b) / 0.4:
                        calado = True
                if -0.02 < b < 0.12 and abs(a) < 0.1 * (0.12 - b) / 0.14:
                    calado = True                         # la nariz
                arriba_boca = -0.22 - 0.25 * a * a - (0.12 if abs(abs(a) - 0.25) < 0.08 else 0)
                abajo_boca = -0.58 + 0.3 * a * a + (0.12 if abs(a) < 0.08 else 0)
                if abs(a) < 0.72 and abajo_boca < b < arriba_boca:
                    calado = True                         # la sonrisa con dientes
            if calado:
                brillo = min(1.0, vela + quemada)
                color = _mezcla((255, 140, 0), (255, 250, 200), brillo * 0.8)
                c[y][x] = ("█", color)
                c.fondo[(x, y)] = (140, 60, 0)
                continue
            color = _mezcla(NARANJA_OSCURO, NARANJA, luz)
            if quemada > 0:
                f = 0.5 + 0.5 * math.sin(t * 15 + x * 1.7 + y * 2.3)
                color = _mezcla(color, _mezcla((90, 15, 0), (255, 200, 60), f), min(0.8, quemada))
            letra = rampa[min(len(rampa) - 1, int(luz * len(rampa)))]
            if surco < 0.28 and w > 0.25:
                letra = ")" if u > 0 else "("                 # la raya entre gajo y gajo
            c[y][x] = (letra, color)
    for k, ch in enumerate(("(", "|", ")")):              # el tallo
        _poner(c, int(hx + math.sin(giro) * 2) - 1 + k, int(hy - ry) - 1, (ch, VERDE_TALLO))
    _poner(c, int(hx + math.sin(giro) * 2) + 1, int(hy - ry) - 2, ("~", VERDE_TALLO))
    cabeza: list[tuple[int, int]] = []
    if quemada > 0:                                       # la cabeza también echa llamas
        for k in range(30):
            a = k / 30 * math.tau
            if math.sin(a) > 0.3 or quemada > 0.4:        # primero por abajo, luego toda
                cabeza.append((int(hx + math.cos(a) * rx * 0.9), int(hy + math.sin(a) * ry * 0.9)))

    # Las llamas: cada lengua nace donde algo arde, sube, se enfría y se vuelve humo.
    if t >= T_FUEGO:
        ardiendo.extend((cx + i, piso - 1) for i in range(-5, 6))
        for k in range(int(120 + 420 * fuego)):
            h = _hash(k, 666)
            periodo = 0.45 + (h % 50) / 100
            edad = (t + (h >> 6) % 1000 / 1000 * periodo) % periodo
            ronda = int((t + (h >> 6) % 1000 / 1000 * periodo) / periodo)
            de = cabeza if cabeza and k % 5 < 2 else ardiendo
            ex, ey = de[_hash(k, ronda) % len(de)]
            vida = edad / periodo
            subida = edad * (11 + h % 9) * esc_y / 36
            x = int(round(ex + math.sin(t * 6 + ey * 0.5) * vida * 2.5 + (h % 3 - 1) * (1 - vida)))
            y = int(round(ey - subida))
            if not (0 <= y < alto and 0 <= x < ancho):
                continue
            ch, color = _color_llama(vida)
            c[y][x] = (ch, color)
            if vida < 0.2:
                c.fondo[(x, y)] = _escala((90, 25, 0), 1 - vida / 0.2)
        for k in range(14):                               # chispas que vuelan alto
            h = _hash(k, int(t * 3), 99)
            e = (t * 3) % 1
            ex, ey = ardiendo[h % len(ardiendo)]
            _poner(c, int(ex + ((h >> 5) % 9 - 4) * e * 3), int(ey - e * alto * 0.4), ("'" if h % 2 else ".", (255, 200, 90)))

    # Letreros que flotan, como en el árbol.
    for n, texto in enumerate(("dulce o truco", "rey calabaza", "buuu!", "pueblo de halloween", "noche de brujas")):
        h = _hash(n, 13)
        y = int(alto - 6 - ((t * 1.3 + h % 17) % (alto - 8)))
        x = (h >> 5) % max(1, ancho - len(texto))
        if c[y][x][0] == " " and sum(c.fondo.get((x, y), (0, 0, 0))) < 250:
            _texto(c, x, y, texto, _escala((190, 140, 235), 0.45))

    _texto(c, 1, 0, "// MAXIMODA_HALLOWEEN", NARANJA)
    _texto(c, 1, 1, _faltan_para_navidad(hoy), TEXTO_HUD)
    _texto(c, 1, 2, f"giro {math.degrees(giro) % 360:5.1f}   fuego {int(fuego * 100):3d}%", TEXTO_HUD)
    _texto(c, 1, alto - 1, "py rey_calabaza.py", TEXTO_HUD)
    fps = f"corriendo  -  {FPS} fps"
    _texto(c, ancho - len(fps) - 1, alto - 1, fps, TEXTO_HUD)
    return c


def cuadro_letrero_halloween(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero de Halloween: rayo, MAXIMODA que se enciende a tirones y escurre,
    murciélagos, araña, calabazas encendidas y la cinta de FELIZ HALLOWEEN."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    _cielo_noche(c, t)
    _cielo_morado(c)
    holgura = ancho - len(filas_letrero()[0])
    if holgura >= 60:                                     # ventana ancha: luna y cerro a un lado
        mr = max(4.0, alto * 0.2)
        mx, my = ancho - int(holgura / 4), int(alto * 0.62)
        _luna(c, mx, my, mr)
        _cerro_espiral(c, mx - 1.0 * mr, my + 0.62 * mr, mr * 0.58)
    else:
        mx, my = ancho - 12, 5
        _luna(c, mx, my, 3.5)
    _murcielagos(c, t + 3, mx, my + 2)

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(5, alto // 2 - 9)
    lineas = lineas_terminal(hoy)

    if 0.08 < t < 0.2 or 0.32 < t < 0.38:                 # el rayo
        for y in range(alto):
            for x in range(ancho):
                c.fondo[(x, y)] = (95, 70, 135)
        x = ancho // 5
        for y in range(0, y0 + 4):
            x += (-1, 1)[_hash(y, 4) % 2]
            _poner(c, x, y, ("/" if _hash(y, 4) % 2 == 0 else "\\", (255, 255, 255)))

    for x in range(x0, x0 + w):                           # rayas de traje arriba
        raya = ((x + int(t * 12)) // 2) % 2
        _poner(c, x, y0 - 2, ("▀", (230, 228, 235) if raya else (40, 30, 55)))

    inicio = 0
    for k, letra in enumerate(LETRAS):                    # se encienden a tirones, como foco viejo
        ancho_letra = len(_SOMBRA[letra][0])
        prende = 0.25 + k * 0.09
        parpadea = t < prende + 0.6 and _hash(k, int(t * 22)) % 3 == 0
        if t >= prende and not parpadea:
            for j in range(6):
                for i, ch in enumerate(_SOMBRA[letra][j]):
                    if ch == " ":
                        continue
                    color = _mezcla((255, 170, 30), (210, 45, 10), j / 4) if ch == "█" else (150, 70, 210)
                    _poner(c, x0 + inicio + i, y0 + j, (ch, color))
                    col = inicio + i
                    if j == 4 and ch == "█" and _hash(col, 21) % 4 == 0:   # escurre como cera
                        largo = min(2 + _hash(col, 8) % 3, max(0.0, (t - prende - 0.5) * 3))
                        for d in range(1, int(largo) + 1):
                            _poner(c, x0 + col, y0 + j + d, ("█" if d < int(largo) else "▀", (200, 50, 10)))
        inicio += ancho_letra

    # La araña que baja de su hilo junto al letrero.
    ax = max(1, x0 - 4)
    ay = 1 + int((1 - math.cos(t * 1.8)) * (y0 - 1) / 2)
    for y in range(0, ay):
        _poner(c, ax, y, ("|", (120, 120, 130)))
    _texto(c, ax - 3, ay, "/\\oo/\\", (200, 200, 210))

    if t > 1.4:                                           # la cinta
        cinta = " ~^v^~  F E L I Z   H A L L O W E E N  ~^v^~ "
        sx = (ancho - len(cinta)) // 2
        for k, ch in enumerate(cinta):
            _poner(c, sx + k, y0 + 8, (ch, (255, 150, 30)))
            c.fondo[(sx + k, y0 + 8)] = (60, 15, 90)

    for n in range(max(1, ancho // 14)):                  # calabazas en el suelo
        x = 3 + n * 14 + _hash(n, 2) % 4
        y = alto - 2
        if x + 5 >= ancho:
            break
        if c[y][x + 2][0] == "█":                         # ahí está el cerro
            continue
        vela = 0.7 + 0.3 * math.sin(t * 9 + n * 2)
        _texto(c, x, y - 1, " _)_ ", VERDE_TALLO)
        for i, ch in enumerate("(^w^)"):
            if ch in "()":
                _poner(c, x + i, y, (ch, NARANJA))
            else:
                _poner(c, x + i, y, (ch, _mezcla((255, 120, 0), (255, 240, 150), vela)))
                c.fondo[(x + i, y)] = _escala((150, 60, 0), vela)
    for k in range(4):                                    # y un copo perdido: la Navidad ya viene
        h = _hash(k, 1225)
        _poner(c, (h % ancho + int(math.sin(t + k) * 2)) % ancho, int(t * 2.5 + h % alto) % (alto - 3), ("*", (235, 240, 255)))

    if t > 1.8:
        letras = int((t - 1.8) * 80)
        y = y0 + 10
        _limpiar(c, x0 - 1, y, x0 + w, y + len(lineas))
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            if linea.startswith("[>]"):
                _texto(c, x0, y, visible, (255, 255, 255))
                for k in range(len(visible)):
                    c.fondo[(x0 + k, y)] = (190, 75, 0)
            elif linea.startswith("root"):
                _texto(c, x0, y, visible, NARANJA)
            else:
                _texto(c, x0, y, visible[:3], (170, 90, 230))
                _texto(c, x0 + 3, y, visible[3:], (235, 228, 240))
            if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
                _poner(c, x0 + len(visible), y, ("█", NARANJA))
            letras -= len(linea)
            y += 1
    return c


# ───────────────────────────────────────────────────────────── Día de Muertos

# Dany: «quiero que haya muchos pétalos y flores de cempasúchil». Una flor de
# cempasúchil en 3D que se abre y gira, flores más chicas alrededor, lluvia de
# pétalos que se van amontonando, papel picado que ondea y velas.
CEMPA_CENTRO: Color = (215, 70, 0)
CEMPA_ORILLA: Color = (255, 200, 30)
ROSA_MEXICANO: Color = (235, 30, 130)
PAPEL_PICADO: tuple[Color, ...] = ((235, 30, 130), (255, 140, 0), (40, 170, 230), (120, 200, 60), (150, 60, 200), (255, 210, 40))
PETALOS = "`',.~o*"
T_FLOR = 1.8            # lo que tarda la flor grande en abrirse


def _papel_picado(c: Cuadro, t: float, y0: int = 0, colores: tuple[Color, ...] | None = None) -> None:
    """Banderitas de papel picado colgadas de un hilo; ondean y tienen calados."""
    ancho = len(c[0])
    calados = (("#.#.#..#.#.#", "##.#.##.#.##", "#.#..##..#.#"),   # florecitas
               ("#..######..#", "#.#.#..#.#.#", "##..#..#..##"),   # calaverita
               ("##.##..##.##", "#.#.#.#.#.#.", ".#.#.#.#.#.#"))   # picos
    _texto(c, 0, y0, "~" * ancho, (190, 180, 170))
    for n in range(ancho // 14 + 1):
        x0 = 1 + n * 14
        paleta = colores or PAPEL_PICADO
        color = paleta[n % len(paleta)]
        dy = int(round(math.sin(t * 2.2 + n * 0.9) * 0.6 + 0.4))
        patron = calados[n % len(calados)]
        for j, fila in enumerate(patron):
            for i, ch in enumerate(fila):
                x, y = x0 + i, y0 + 1 + j + dy
                if 0 <= y < len(c) and 0 <= x < ancho:
                    if ch == "#":
                        c.fondo[(x, y)] = color
                        c[y][x] = VACIO
                    else:
                        c[y][x] = (".", _escala(color, 0.5))
        for i in range(12):                                  # orilla en picos
            _poner(c, x0 + i, y0 + 4 + dy, ("v" if i % 2 else "V", color))


def _lluvia_petalos(c: Cuadro, t: float, cuantos: int, viento: float = 1.0, hasta: int | None = None) -> None:
    """Pétalos que caen dando vueltas, con un remolino de viento."""
    alto, ancho = hasta or len(c), len(c[0])
    for k in range(cuantos):
        h = _hash(k, 1102)
        velocidad = 2.5 + (h % 40) / 10
        y = ((h >> 8) % (alto * 10) / 10 + t * velocidad) % (alto + 2) - 1
        x = ((h >> 4) % ancho + math.sin(t * 1.4 + k * 0.7) * 3 * viento + t * 4 * viento) % ancho
        giro = int(t * 6 + k) % len(PETALOS)
        tono = _mezcla(CEMPA_CENTRO, CEMPA_ORILLA, (h % 100) / 100)
        if h % 11 == 0:
            tono = ROSA_MEXICANO                               # unos de terciopelo
        _poner(c, int(x), int(y), (PETALOS[giro], tono))


def _montones(c: Cuadro, t: float, sube: float) -> None:
    """Abajo se juntan los pétalos: un tapete que crece con el tiempo."""
    alto, ancho = len(c), len(c[0])
    for x in range(ancho):
        altura = sube * (1.2 + 0.8 * math.sin(x * 0.13) + 0.5 * math.sin(x * 0.41 + 1))
        for k in range(int(math.ceil(altura))):
            y = alto - 1 - k
            h = _hash(x, k, 3)
            tono = _mezcla(CEMPA_CENTRO, CEMPA_ORILLA, (h % 100) / 100)
            _poner(c, x, y, ("o@*%&"[h % 5], tono if h % 9 else ROSA_MEXICANO))


def _vela(c: Cuadro, x: int, y: int, t: float, alto_vela: int = 3) -> None:
    """Una vela con su flama que baila y su resplandor."""
    flama = 0.7 + 0.3 * math.sin(t * 13 + x) * math.sin(t * 7.7 + x * 0.3)
    lado = int(round(math.sin(t * 5 + x)))
    _poner(c, x + lado, y - 2, ("'", (255, 240, 160)))
    _poner(c, x, y - 1, ("^" if flama > 0.7 else "*", _mezcla((255, 140, 20), (255, 245, 190), flama)))
    _halo(c, x, y - 1, 3.5, 1.6, (110, 55, 0), flama)
    for k in range(alto_vela):
        _texto(c, x - 1, y + k, "|█|" if k else "[_]", (240, 230, 205))


def _calaverita(c: Cuadro, x: int, y: int, t: float) -> None:
    """Calaverita de azúcar: blanca, con ojos de flor y sonrisa de colores."""
    arte = (" .-\"\"-. ", "( @  @ )", " \\ <> / ", "  |''|  ")
    for j, fila in enumerate(arte):
        for i, ch in enumerate(fila):
            if ch == " ":
                continue
            color = (245, 240, 235)
            if ch == "@":
                color = PAPEL_PICADO[(int(t * 3) + i) % len(PAPEL_PICADO)]
            elif ch in "<>":
                color = ROSA_MEXICANO
            elif ch == "'":
                color = (40, 170, 230)
            _poner(c, x + i, y + j, (ch, color))


# Las flores se pintan en «pixeles» de media celda (▀ con color de letra arriba
# y de fondo abajo): así un pixel es casi cuadrado y la flor sale redonda, con
# sus capas de pétalos, su tallo y sus hojas. (Dany: «no se ven como flores,
# parece fuego».)
Pixeles = list[list[Color]]

#: claro, medio, oscuro (el pliegue entre capas) y el botón del centro.
VARIEDADES_CEMPA: tuple[tuple[Color, Color, Color, Color], ...] = (
    ((255, 214, 50), (232, 150, 10), (150, 75, 0), (175, 85, 5)),     # amarilla
    ((255, 150, 20), (215, 85, 0), (130, 38, 0), (110, 35, 0)),       # naranja
)
TALLO: Color = (70, 150, 45)
HOJA: Color = (40, 105, 35)
HOJA_CLARA: Color = (95, 170, 60)


_SPRITES: dict[tuple[int, ...], tuple[tuple[int, int, Color], ...]] = {}


def _sprite_flor(radio: int, variedad: int, abre_q: int, fase_q: int,
                 paleta: tuple[tuple[Color, Color, Color, Color], ...] | None = None) -> tuple[tuple[int, int, Color], ...]:
    """La cabeza de una flor en pixeles: tres capas de pétalos con orilla en
    ondas, el pliegue oscuro entre capa y capa, luz de arriba a la izquierda y
    el botón del centro. Se guarda: hay pocos tamaños distintos."""
    paleta = paleta or VARIEDADES_CEMPA
    clave = (radio, variedad, abre_q, fase_q, id(paleta))
    if clave in _SPRITES:
        return _SPRITES[clave]
    claro, medio, oscuro, centro = paleta[variedad]
    abre = abre_q / 4
    fase = fase_q * 0.7
    if abre < 0.3:                                        # botón cerrado: bolita verde con punta naranja
        r = max(1.0, radio * 0.3)
        lim = int(r) + 1
        px = tuple((dx, dy, medio if dy < -r * 0.3 else HOJA_CLARA)
                   for dy in range(-lim, lim + 1) for dx in range(-lim, lim + 1) if math.hypot(dx, dy * 1.2) <= r)
        _SPRITES[clave] = px
        return px
    r = radio * (0.35 + 0.65 * abre)
    n = max(7, int(r * 1.5))
    anillos = (1.0, 0.7, 0.42)

    def borde(k: int, a: float) -> float:
        return r * anillos[k] * (0.84 + 0.16 * abs(math.cos((n - 2 * k) * (a + fase + k * 0.4) / 2)))

    puntos: list[tuple[int, int, Color]] = []
    lim = int(r * 1.1) + 1
    for dy in range(-lim, lim + 1):
        for dx in range(-lim, lim + 1):
            d = math.hypot(dx, dy)
            a = math.atan2(dy, dx)
            if d > borde(0, a):
                continue
            if d < r * 0.17:
                puntos.append((dx, dy, _escala(centro, 1.0 if (dx + dy) % 2 else 0.75)))
                continue
            anillo = 2 if d < borde(2, a) else 1 if d < borde(1, a) else 0
            orilla = borde(anillo, a)
            adentro = borde(anillo + 1, a) if anillo < 2 else r * 0.17
            f = (d - adentro) / max(0.5, orilla - adentro)   # 0 en el pliegue, 1 en la orilla del pétalo
            luz = 0.78 + 0.32 * (-dx * 0.6 - dy * 0.8) / max(1.0, r)
            color = _mezcla(oscuro, medio, f / 0.28) if f < 0.28 else _mezcla(medio, claro, (f - 0.28) / 0.72)
            if anillo == 0 and d > orilla - 0.9:
                luz *= 0.8
            puntos.append((dx, dy, _escala(color, luz)))
    px = tuple(puntos)
    _SPRITES[clave] = px
    return px


def _pintar(px: Pixeles, x: int, y: int, color: Color) -> None:
    if 0 <= y < len(px) and 0 <= x < len(px[0]):
        px[y][x] = color


def _planta(px: Pixeles, x: float, base: float, radio: float, variedad: int, abre: float, fase: int, meneo: float,
            paleta: tuple[tuple[Color, Color, Color, Color], ...] | None = None) -> None:
    """Una mata de cempasúchil (u otra flor, con `paleta`): tallo, dos hojas y la flor arriba."""
    paleta = paleta or VARIEDADES_CEMPA
    largo = max(1, int(radio * 1.9))
    cabeza_x, cabeza_y = x + meneo, base - largo
    grueso = 2 if radio >= 6 else 1
    for k in range(largo):                                # el tallo se dobla con el meneo
        sx = int(round(x + meneo * k / largo))
        for g in range(grueso):
            _pintar(px, sx + g, int(base) - k, TALLO)
    if radio >= 3:                                        # hojas: una a cada lado, a media altura
        for lado in (-1, 1):
            hy = base - largo * (0.35 if lado < 0 else 0.55)
            hx = x + meneo * 0.45 + lado
            largo_hoja = radio * 0.9
            for i in range(int(largo_hoja * 2) + 1):
                s = i / (largo_hoja * 2)
                cx_ = hx + lado * s * largo_hoja * 1.6
                cy_ = hy - s * largo_hoja * 0.7
                ancho_hoja = math.sin(math.pi * s) * radio * 0.22
                for w in range(-int(ancho_hoja), int(ancho_hoja) + 1):
                    _pintar(px, int(cx_), int(cy_ + w), HOJA_CLARA if w == 0 else HOJA)
    if radio < 1.2:                                       # de lejos, la flor es un puntito
        _pintar(px, int(round(cabeza_x)), int(round(cabeza_y)), paleta[variedad][0 if abre > 0.5 else 3])
        return
    sprite = _sprite_flor(int(round(radio)), variedad, min(4, int(abre * 4)), fase % 6, paleta)
    ix, iy = int(round(cabeza_x)), int(round(cabeza_y))
    for dx, dy, color in sprite:
        _pintar(px, ix + dx, iy + dy, color)


def _a_celdas(c: Cuadro, px: Pixeles, fila0: int) -> None:
    """Pasa los pixeles a celdas: ▀ con el de arriba de letra y el de abajo de fondo."""
    def q(col: Color) -> Color:
        # Colores redondeados: menos cambios de color que mandar a la consola,
        # que en la PC de la tienda es lo que más cuesta.
        return (col[0] | 15, col[1] | 15, col[2] | 15)

    for y in range(fila0, len(c)):
        arriba, abajo = px[2 * y], px[2 * y + 1]
        for x in range(len(c[0])):
            a, b = q(arriba[x]), q(abajo[x])
            c.fondo[(x, y)] = b
            c[y][x] = (" ", b) if a == b else ("▀", a)


# La greca escalonada (xicalcoliuhqui) del dintel, en un mosaico de 8 x 6.
_GRECA = ("########", "#......#", "#.####.#", "#.#..#.#", "#.#.##.#", "#.#....#")


def _puerta_mictlan(px: Pixeles, cx: float, base: float, alto_p: float, t: float) -> None:
    """La puerta al Mictlán: un portal de piedra escalonado, con greca en el
    dintel, y adentro un remolino de luz dorada y rosa que se enciende y echa
    rayos al cielo. Los pétalos del camino se van hacia ella."""
    alto_px, ancho = len(px), len(px[0])
    w = alto_p * 1.15
    enciende = min(1.0, max(0.0, (t - 0.8) / 1.2))
    # El resplandor detrás, sobre el cielo y el horizonte.
    radio = w * 1.25
    for y in range(max(0, int(base - alto_p - radio * 0.6)), min(alto_px, int(base + 4))):
        for x in range(max(0, int(cx - radio)), min(ancho, int(cx + radio) + 1)):
            d = math.hypot((x - cx) / radio, (y - (base - alto_p * 0.4)) / (radio * 0.75))
            if d < 1:
                f = (1 - d) ** 2 * 0.65 * enciende
                px[y][x] = _mezcla(px[y][x], (200, 70, 120), f)
    # Rayos que giran despacio, saliendo de la puerta.
    if enciende > 0:
        for k in range(9):
            a = -math.pi / 2 + (k - 4) * 0.28 + math.sin(t * 0.7 + k) * 0.05
            for paso in range(int(alto_p * 0.6), int(alto_p * 2.4)):
                x = int(cx + math.cos(a) * paso * 1.3)
                y = int(base - alto_p * 0.35 + math.sin(a) * paso)
                if 0 <= y < alto_px and 0 <= x < ancho and y < base - 1:
                    f = 0.22 * enciende * (1 - paso / (alto_p * 2.4)) * (0.6 + 0.4 * math.sin(t * 2 + k * 1.7))
                    px[y][x] = _mezcla(px[y][x], (255, 205, 120), f)

    piedra, sombra, clara = (78, 62, 88), (45, 34, 55), (120, 100, 128)
    mitad = w / 2
    cuerpo = base - alto_p * 0.78                          # donde empieza el cuerpo, abajo de los escalones
    for y in range(max(0, int(base - alto_p)), min(alto_px, int(base) + 1)):
        for x in range(max(0, int(cx - mitad)), min(ancho, int(cx + mitad) + 1)):
            dx = abs(x - cx)
            if y < cuerpo:                                 # tres escalones arriba, cada vez más angostos
                escalon = int((cuerpo - y) / (alto_p * 0.074)) + 1
                if escalon > 3 or dx > mitad * (1 - 0.16 * escalon):
                    continue
                px[y][x] = clara if y == int(cuerpo - (escalon - 1) * alto_p * 0.074) - 1 else piedra
                continue
            # El vano de la puerta: un trapecio, más angosto arriba.
            alto_vano = alto_p * 0.6
            arriba_vano = base - alto_vano
            if y >= arriba_vano:
                abre_vano = mitad * (0.36 + 0.08 * (y - arriba_vano) / alto_vano)
                if dx < abre_vano:
                    u = (x - cx) / abre_vano
                    v = (y - (arriba_vano + alto_vano * 0.55)) / (alto_vano * 0.6)
                    r = min(1.0, math.hypot(u, v))
                    giro = math.sin(math.atan2(v, u) * 3 + r * 7 - t * 4)
                    luz = (0.55 + 0.45 * giro) * enciende
                    color = _mezcla((255, 235, 160), (230, 40, 150), r ** 0.8)
                    px[y][x] = _mezcla((20, 8, 30), color, 0.25 + 0.75 * luz)
                    continue
                if dx < abre_vano + 1.5:
                    px[y][x] = sombra                      # el marco del vano
                    continue
            # El dintel con la greca, y el resto de piedra con su luz de la puerta.
            if cuerpo + 2 <= y < cuerpo + 8 and dx < mitad - 1:
                fila = _GRECA[int(y - cuerpo - 2)]
                px[y][x] = clara if fila[int(x - cx + 400) % 8] == "#" else sombra
                continue
            borde = dx > mitad - 1.5
            px[y][x] = sombra if borde else _mezcla(piedra, (150, 70, 110), 0.3 * enciende * (1 - dx / mitad))

    # Pétalos que vuelan en remolino hacia la puerta.
    for k in range(40):
        h = _hash(k, 777)
        vida = (t * 0.35 + (h % 100) / 100) % 1
        a = (h >> 8) % 628 / 100 + vida * 5
        d = (1 - vida) * w * 1.1
        x = int(cx + math.cos(a) * d * 1.4)
        y = int(base - alto_p * 0.3 + math.sin(a) * d * 0.5)
        if 0 <= y < alto_px and 0 <= x < ancho:
            px[y][x] = VARIEDADES_CEMPA[h % 2][0]


def cuadro_cempasuchil(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: un campo de cempasúchil hasta el horizonte, con sus tallos y
    hojas, que florece de enfrente hacia atrás mientras la cámara avanza despacio
    por un camino de velas; llueven pétalos y arriba ondea el papel picado.
    (Dany: «que fuera un campo completo, no solo un par de flores».)"""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    horizonte = int(alto * 0.42)

    # Todo va en pixeles de media celda: el cielo, la puerta y el campo.
    alto_px = 2 * alto
    h0 = 2 * horizonte
    avance = t * 0.4
    px: Pixeles = []
    for y in range(alto_px):
        if y < h0:                                        # cielo de noche, cálido en el horizonte
            px.append([_mezcla((16, 6, 28), (95, 35, 60), (y / max(1, h0)) ** 2.2)] * ancho)
            continue
        f = max(0.0, (y - h0) / max(1, alto_px - h0))
        px.append([_mezcla((55, 32, 24), (12, 26, 10), f ** 0.7)] * ancho)
    for y in range(h0, alto_px):                          # yerba y follaje, más grandes enfrente
        f = (y - h0) / max(1, alto_px - h0)
        fila = list(px[y])
        corre = int(avance * 30 * f)
        for x in range(ancho):
            h = _hash(x, y - corre, 23)
            if h % 4 == 0:
                fila[x] = _escala(HOJA if h % 3 else TALLO, 0.35 + 0.55 * f)
        px[y] = fila

    cx = ancho / 2
    # Al final del camino, la puerta al Mictlán (Dany: «que el camino lleve a algo
    # como la puerta al Mictlán»). Crece un poco: la cámara se le acerca.
    _puerta_mictlan(px, cx, h0 + 1, max(10.0, h0 * 0.58) * (1 + 0.035 * t), t)

    cerca, lejos, razon = 1.3, 16.0, 1.2
    filas = int(math.log(lejos / cerca) / math.log(razon)) + 1
    corrido = (avance / 0.5) % 1
    vuelta = int(avance / 0.5)
    piso = alto_px - h0

    def a_pixeles(X: float, z: float) -> tuple[float, float, float]:
        return cx + X * 30 / z, h0 + piso * cerca * 1.05 / z, 12.5 / z

    # El camino de en medio: tierra con pétalos regados, que se angosta hacia el horizonte.
    for y in range(h0 + 1, alto_px):
        z = piso * cerca * 1.05 / (y - h0)
        media = 0.65 * 30 / z
        corre = int(avance * 60 / z)
        cerca_f = min(1.0, cerca * 2 / z)
        for x in range(int(cx - media), int(cx + media) + 1):
            h = _hash(x, y - corre, 9)
            tierra = _escala((70, 48, 32), 0.45 + 0.4 * cerca_f + (h % 10) / 60)
            _pintar(px, x, y, _escala(VARIEDADES_CEMPA[h % 2][0], 0.45 + 0.45 * cerca_f) if h % 7 == 0 else tierra)

    flores = 0
    velas: list[tuple[int, int, float]] = []
    for n in range(filas, -1, -1):                        # de atrás para adelante
        k = n + vuelta
        z = cerca * razon ** (n - corrido)
        if z <= cerca * 0.75:
            continue
        lejania = min(1.0, (z - cerca) / (lejos - cerca))
        _, base, r = a_pixeles(0, z)
        if k % 2 == 0:
            for lado in (-1, 1):
                velas.append((int(cx + lado * 1.0 * 30 / z), int(base), r))
        mitad = z * ancho / 2 / 30 + 1
        X = -mitad + (_hash(k, 41) % 100) / 100 * 1.5
        while X < mitad:
            h = _hash(k, int(round(X * 10)), 17)
            Xj = X + ((h >> 5) % 40 - 20) / 100
            X += 1.5
            if abs(Xj) < 1.15:                            # deja libre el camino
                continue
            x, base, r = a_pixeles(Xj, z)
            abre = min(1.0, max(0.0, t * 1.4 - lejania * 4.5 - (h % 100) / 160))
            if base - r * 3 > alto_px or x + r < 0 or x - r > ancho:
                continue
            meneo = math.sin(t * 1.5 + (h % 628) / 100) * r * 0.12
            _planta(px, x, base, r, h % 2, abre, h >> 9, meneo)
            flores += 1

    _a_celdas(c, px, 0)
    for k in range(ancho * horizonte // 30):              # estrellas, solo en el cielo oscuro
        h = _hash(k, 1031)
        x, y = h % ancho, (h >> 8) % max(1, horizonte - 1)
        if sum(c.fondo.get((x, y), (0, 0, 0))) < 200:
            b = 0.3 + 0.3 * math.sin(t * (1 + h % 3) + (h >> 16) % 7)
            c[y][x] = ("." if b < 0.5 else "+", _mezcla((120, 90, 160), (230, 220, 255), b))

    for vx, base_px, r in velas:                          # las velas del camino, encima de todo
        vy = base_px // 2
        if r > 5:
            _vela(c, vx, vy - 1, t + vx)
        elif 0 <= vy - 1 < alto and 0 <= vx < ancho:
            flama = 0.7 + 0.3 * math.sin(t * 11 + vx)
            c[vy - 1][vx] = ("*" if r > 2 else "'", _mezcla((255, 140, 20), (255, 240, 180), flama))

    _lluvia_petalos(c, t, int(ancho * horizonte / 12), hasta=horizonte)   # sobre el cielo, no sobre las flores
    _papel_picado(c, t, 0)

    _texto(c, 1, 6, "// MAXIMODA_DIA_DE_MUERTOS", CEMPA_ORILLA)
    _texto(c, 1, 7, f"flores {flores}   petalos {int(ancho * horizonte / 12)}", TEXTO_HUD)
    _texto(c, 1, 8, "destino: puerta al mictlan", TEXTO_HUD)
    _texto(c, 1, alto - 1, "py cempasuchil.py", TEXTO_HUD)
    fps = f"corriendo  -  {FPS} fps"
    _texto(c, ancho - len(fps) - 1, alto - 1, fps, TEXTO_HUD)
    return c


def cuadro_letrero_muertos(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: MAXIMODA de cempasúchil, papel picado, calaveritas, velas y
    pétalos que no dejan de caer y se amontonan abajo."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    for y in range(alto):
        color = _mezcla((18, 6, 28), (62, 18, 52), (y / max(1, alto - 1)) ** 1.6)
        for x in range(ancho):
            c.fondo[(x, y)] = color
    _papel_picado(c, t + 3, 0)
    _lluvia_petalos(c, t + 6.5, int(ancho * alto / 16), 0.6)   # atrás del letrero

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(7, alto // 2 - 8)
    lineas = lineas_terminal(hoy)

    # Las letras se van llenando de flor, de abajo hacia arriba, letra por letra.
    inicio = 0
    for k, letra in enumerate(LETRAS):
        ancho_letra = len(_SOMBRA[letra][0])
        lleno = min(1.0, max(0.0, (t - k * 0.1) / 0.6))
        for j in range(6):
            for i, ch in enumerate(_SOMBRA[letra][j]):
                if ch == " ":
                    continue
                x, y = x0 + inicio + i, y0 + j
                if ch == "█":
                    if (5 - j) / 5 > lleno:
                        _poner(c, x, y, (".", (90, 50, 60)))
                        continue
                    h = _hash(x, y, 31)
                    tono = _mezcla(CEMPA_ORILLA, CEMPA_CENTRO, j / 4 + (h % 30) / 100)
                    _poner(c, x, y, ("█" if h % 4 else "@", tono))
                else:
                    _poner(c, x, y, (ch, ROSA_MEXICANO))
        inicio += ancho_letra

    if ancho - w >= 24:                                       # calaveritas a los lados
        _calaverita(c, x0 - 11, y0 + 1, t)
        _calaverita(c, x0 + w + 3, y0 + 1, t + 1)

    if t > 1.0:
        cinta = " *~  D I A   D E   M U E R T O S  ~* "
        sx = (ancho - len(cinta)) // 2
        for k, ch in enumerate(cinta):
            _poner(c, sx + k, y0 + 7, (ch, (255, 215, 60)))
            c.fondo[(sx + k, y0 + 7)] = (160, 15, 95)

    if t > 1.6:
        letras = int((t - 1.6) * 80)
        y = y0 + 9
        _limpiar(c, x0 - 1, y, x0 + w, y + len(lineas))
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            if linea.startswith("[>]"):
                _texto(c, x0, y, visible, (255, 255, 255))
                for k in range(len(visible)):
                    c.fondo[(x0 + k, y)] = (190, 20, 110)
            elif linea.startswith("root"):
                _texto(c, x0, y, visible, CEMPA_ORILLA)
            else:
                _texto(c, x0, y, visible[:3], ROSA_MEXICANO)
                _texto(c, x0 + 3, y, visible[3:], (245, 235, 225))
            if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
                _poner(c, x0 + len(visible), y, ("█", CEMPA_ORILLA))
            letras -= len(linea)
            y += 1

    _montones(c, t, 1.6 + min(1.4, t * 0.3))
    for k in range(max(1, ancho // 22)):                      # velas sobre el tapete
        _vela(c, 6 + k * 22, alto - 6, t + k)
    return c


# ───────────────────────────────────────────────────────────── Regreso a clases

# La temporada que de verdad mueve la tienda (15 de julio al 10 de septiembre).
# Un pizarrón donde se escribe MAXIMODA con gis mientras pasa el camión escolar;
# luego, una hoja de cuaderno donde el lápiz escribe el letrero.
PIZARRON: Color = (28, 72, 48)
GIS: Color = (232, 236, 226)
MADERA: Color = (120, 78, 40)
AMARILLO_CAMION: Color = (255, 190, 20)
GRAFITO: Color = (70, 70, 82)
T_GIS = 2.6             # lo que tarda en escribirse MAXIMODA en el pizarrón

_CAMION = (
    " ______________________________     ",
    "|  [__] [__] [__] [__] [__] |  \\    ",
    "|  M A X I M O D A          |___\\__ ",
    "|___________________________|______|",
    "  '-(@)-'          '-(@)-'  '-(@)-' ",
)
_AVION = ("__|__", "\\_|_/")
# Un uniforme dibujado con gis: playera tipo polo y falda o short.
_UNIFORME = (
    "    ___     ___    ",
    "   /   \\___/   \\   ",
    "  /|    |=|    |\\  ",
    " / |    |=|    | \\ ",
    "/__|           |__\\",
    "   |  MAXIMODA |   ",
    "   |___________|   ",
    "    \\         /    ",
    "     \\_______/     ",
    "     |   |   |     ",
    "     |___|___|     ",
)


def _letras_de_gis(c: Cuadro, x0: int, y0: int, avance: float, color: Color, t: float) -> tuple[int, int]:
    """MAXIMODA escrita columna por columna, con trazo de gis que se corta a ratos.
    Devuelve dónde va el gis (para pintar el polvito)."""
    filas = filas_letrero()
    w = len(filas[0])
    hasta = int(w * min(1.0, avance))
    for j, fila in enumerate(filas):
        for i, ch in enumerate(fila[:hasta]):
            if ch == " ":
                continue
            h = _hash(i, j, 61)
            if ch == "█":
                letra = "█" if h % 7 else "▓"            # el gis no pinta parejo
                _poner(c, x0 + i, y0 + j, (letra, _escala(color, 0.82 + (h % 20) / 100)))
            else:
                _poner(c, x0 + i, y0 + j, (ch, _escala(color, 0.55)))
    fila_gis = int(2.5 + 2.5 * math.sin(t * 9))
    return x0 + hasta, y0 + fila_gis


def cuadro_pizarron(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: en el pizarrón se escribe MAXIMODA con gis, luego unas cuentas y
    dibujitos; vuelan aviones de papel y abajo pasa el camión escolar."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    piso = alto - 7
    for y in range(alto):                                 # pared y piso del salón
        color = (52, 40, 58) if y < piso else (70, 52, 38)
        for x in range(ancho):
            c.fondo[(x, y)] = color
    # El pizarrón con su marco de madera.
    bx0, by0, bx1, by1 = 3, 2, ancho - 4, piso - 2
    for y in range(by0, by1 + 1):
        for x in range(bx0, bx1 + 1):
            borde = y in (by0, by1) or x in (bx0, bx1)
            # Lo mal borrado: barridas suaves del borrador.
            barrida = 0.5 + 0.5 * math.sin(x * 0.09 + y * 0.6) * math.sin(x * 0.031 - y * 0.2)
            c.fondo[(x, y)] = MADERA if borde else _mezcla(PIZARRON, (58, 98, 74), 0.18 * barrida)
            c[y][x] = VACIO
    for x in range(bx0 + 4, bx1 - 3):                     # la repisa con gises y borrador
        c[by1 + 1][x] = ("▀", (150, 100, 55))
    _texto(c, bx0 + 8, by1, "=", GIS)
    _texto(c, bx0 + 11, by1, "=", (255, 200, 210))
    _texto(c, bx1 - 14, by1, "[####]", (90, 90, 140))

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(bx0 + 2, (ancho - w) // 2)
    y0 = by0 + 2
    if t > 0.3:
        gx, gy = _letras_de_gis(c, x0, y0, (t - 0.3) / T_GIS, GIS, t)
        if t - 0.3 < T_GIS:                               # el gis y su polvito
            _texto(c, gx, gy, "=", (250, 250, 245))
            for k in range(5):
                h = _hash(k, int(t * 20))
                _poner(c, gx + h % 3 - 1, gy + 1 + (h >> 3) % 3, (".", _escala(GIS, 0.6)))

    # Lo que se escribe después: cuentas y dibujitos de gis.
    if t > T_GIS + 0.4:
        renglones = ["regreso a clases " + str(hoy.year if hoy.month >= 7 else hoy.year),
                     "1 + 1 = uniforme nuevo",
                     "a b c d e f g ... z",
                     "tarea: estrenar zapatos"]
        letras = int((t - T_GIS - 0.4) * 40)
        y = y0 + 8
        for renglon in renglones:
            if letras <= 0 or y > by1 - 2:
                break
            _texto(c, x0 + 2, y, renglon[:letras], _escala(GIS, 0.9))
            letras -= len(renglon)
            y += 1
        # El uniforme de gis, que se va dibujando renglón por renglón.
        ux = bx1 - len(_UNIFORME[0]) - 4
        if ux > x0 + 38 and y0 + 8 + len(_UNIFORME) <= by1 - 1:
            dibujado = int((t - T_GIS - 0.4) * 6)
            for j, fila in enumerate(_UNIFORME[:dibujado]):
                _texto(c, ux, y0 + 8 + j, fila, _escala(GIS, 0.92) if "MAXIMODA" not in fila else (255, 220, 120))
        # Una manzanita y estrellas a un lado.
        mx = x0 + 30
        for j, fila in enumerate(("  ,(", " .--.", "(    )", " '--'")):
            _texto(c, mx, y0 + 8 + j, fila, (240, 120, 120) if j else (140, 200, 120))
        _texto(c, mx + 8, y0 + 9, "*  *", _escala(GIS, 0.7))

    # Aviones de papel que cruzan el salón.
    for k in range(3):
        u = (t * 0.22 + k * 0.37) % 1.3 - 0.15
        x = int(bx0 + u * (bx1 - bx0))
        abajo = by0 + 15                                  # debajo de lo escrito
        hueco = max(1, by1 - 2 - len(_AVION) - abajo)
        y = int(abajo + (k * 5 + math.sin(t * 2 + k) * 2 + u * 4) % hueco)
        if y + len(_AVION) > by1 - 1:
            continue
        for j, fila in enumerate(_AVION):
            _texto(c, x, y + j, fila, (245, 245, 250))

    # El camión escolar pasa por el piso, de izquierda a derecha.
    largo = len(_CAMION[0])
    cx = int(-largo + (t / 6.5) * (ancho + largo * 1.2))
    for j, fila in enumerate(_CAMION):
        for i, ch in enumerate(fila):
            if ch == " ":
                continue
            color = AMARILLO_CAMION
            if ch in "[]_" and j == 1:
                color = (120, 190, 230)                   # ventanas
            elif ch == "@":
                color = (40, 40, 40)
            elif j == 2 and ch.isalpha():
                color = (30, 30, 30)
            _poner(c, cx + i, piso + 1 + j, (ch, color))
    for x in range(ancho):                                # las rayas del piso
        if (x + int(t * 10)) % 6 == 0:
            _poner(c, x, alto - 1, ("_", (110, 85, 60)))

    # El reloj del salón, arriba del pizarrón, con la manecilla que corre.
    rx = ancho // 2
    _texto(c, rx - 2, 0, "(   )", (220, 220, 225))
    _poner(c, rx, 0, ("|/-\\"[int(t * 4) % 4], (230, 60, 60)))

    _texto(c, 1, 0, "// MAXIMODA_REGRESO_A_CLASES", AMARILLO_CAMION)
    _texto(c, ancho - 18, 0, "py pizarron.py", TEXTO_HUD)
    return c


def cuadro_letrero_clases(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: hoja de cuaderno de rayas, MAXIMODA que escribe un lápiz,
    regla, dibujitos y la cinta de REGRESO A CLASES."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    for y in range(alto):                                 # la hoja: renglones azules y margen rojo
        color = (238, 236, 222) if y % 2 else (226, 230, 236)
        for x in range(ancho):
            c.fondo[(x, y)] = color
        _poner(c, 7, y, ("│", (225, 80, 80)))
    for y in range(1, alto - 2, 2):                       # el espiral del cuaderno
        _texto(c, 1, y, "-O", (130, 130, 140))

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(9, (ancho - w) // 2)
    y0 = max(3, alto // 2 - 9)
    avance = min(1.0, t / 1.6)
    hasta = int(w * avance)
    for j, fila in enumerate(filas):
        for i, ch in enumerate(fila[:hasta]):
            if ch == " ":
                continue
            color = _mezcla((40, 90, 200), (220, 40, 60), j / 4) if ch == "█" else GRAFITO
            _poner(c, x0 + i, y0 + j, (ch, color))
    if avance < 1:                                        # el lápiz que va escribiendo
        lx, ly = x0 + hasta, y0 + int(2.5 + 2.5 * math.sin(t * 10))
        _texto(c, lx, ly, ">", GRAFITO)
        _texto(c, lx + 1, ly, "=====", AMARILLO_CAMION)
        _texto(c, lx + 6, ly, "]", (240, 140, 160))

    # Dibujitos en las orillas: sol, estrellas y un corazón.
    if ancho - w > 30:
        for j, fila in enumerate(("\\ | /", "- O -", "/ | \\")):
            _texto(c, ancho - 10, 2 + j, fila, (240, 170, 20))
        _texto(c, 10, alto - 8, "<3", (220, 50, 80))
        _texto(c, ancho - 14, alto - 9, "*  *", (60, 120, 220))

    if t > 1.2:                                           # la cinta
        cinta = " >>  R E G R E S O   A   C L A S E S  << "
        sx = (ancho - len(cinta)) // 2
        for k, ch in enumerate(cinta):
            _poner(c, sx + k, y0 + 7, (ch, (255, 255, 255)))
            c.fondo[(sx + k, y0 + 7)] = (40, 90, 200)

    if t > 1.6:
        lineas = lineas_terminal(hoy)
        letras = int((t - 1.6) * 80)
        y = y0 + 9
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            if linea.startswith("[>]"):
                _texto(c, x0, y, visible, (255, 255, 255))
                for k in range(len(visible)):
                    c.fondo[(x0 + k, y)] = (215, 45, 60)
            elif linea.startswith("root"):
                _texto(c, x0, y, visible, (40, 90, 200))
            else:
                _texto(c, x0, y, visible[:3], (215, 45, 60))
                _texto(c, x0 + 3, y, visible[3:], GRAFITO)
            if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
                _poner(c, x0 + len(visible), y, ("█", GRAFITO))
            letras -= len(linea)
            y += 1

    # Un camión escolar dibujado que pasa arriba de la regla.
    largo = len(_CAMION[0])
    bx = int(ancho - (t / 4.8) * (ancho + largo * 0.6))
    for j, fila in enumerate(_CAMION):
        for i, ch in enumerate(fila):
            if ch != " " and bx + i > 8:
                _poner(c, bx + i, alto - 3 - len(_CAMION) + j, (ch, (215, 150, 0) if ch != "@" else GRAFITO))

    # La regla abajo.
    for x in range(9, ancho - 2):
        n = x - 9
        _poner(c, x, alto - 2, ("|" if n % 5 == 0 else "'", (120, 90, 40)))
        c.fondo[(x, alto - 2)] = (245, 205, 90)
        c.fondo[(x, alto - 1)] = (245, 205, 90)
        if n % 10 == 0:
            _texto(c, x, alto - 1, str(n // 10), (120, 90, 40))
    return c


# ───────────────────────────────────────────────────────────── Año nuevo

# Del 26 de diciembre al 6 de enero (Dany: «año nuevo lucete, quiero algo
# vistoso»). Una ciudad de noche: cuenta regresiva 3, 2, 1 con números enormes,
# un estallido, y las chispas vuelan a formar MAXIMODA en dorado entre fuegos
# artificiales; luego el letrero con el año nuevo gigante, dos copas que
# brindan, confeti y serpentinas.
ORO_VIEJO: Color = (200, 140, 20)
ORO_BRILLO: Color = (255, 236, 150)
NOCHE: Color = (8, 10, 32)
NOCHE_BAJA: Color = (40, 14, 60)
EDIFICIO: Color = (16, 16, 34)
VENTANA: Color = (255, 205, 110)
CONFETI: tuple[Color, ...] = ((255, 70, 90), (90, 200, 255), (255, 210, 60), (180, 110, 255), (90, 255, 150), (255, 140, 40))
T_CERO = 3.0            # cuando la cuenta llega a cero y revienta
T_FORMAR = 1.5          # lo que tardan las chispas en formar MAXIMODA

# Números de 5×7 puntos: cada punto se pinta con bloques, del tamaño que quepa.
_DIGITOS = {
    "0": (" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "),
    "1": ("  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "),
    "2": (" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"),
    "3": ("#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "),
    "4": ("   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "),
    "5": ("#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "),
    "6": ("  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "),
    "7": ("#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "),
    "8": (" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "),
    "9": (" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "),
}
_COPA = (
    "\\:::::/",
    " \\:::/",
    "  \\_/",
    "   |",
    "   |",
    " __|__",
)


def anio_que_llega(hoy: date) -> int:
    """El año que se festeja: en diciembre, el que viene; en enero, el que empezó."""
    return hoy.year + 1 if hoy.month == 12 else hoy.year


def ancho_numeros(texto: str, sx: int) -> int:
    return len(texto) * 5 * sx + (len(texto) - 1) * sx


def _numeros(c: Cuadro, x0: int, y0: int, texto: str, sx: int, sy: int, color_de, sombra: Color | None = None) -> None:
    """Números grandes de bloques; `color_de(i, j)` da el color de cada punto."""
    for n, d in enumerate(texto):
        filas = _DIGITOS.get(d)
        if not filas:
            continue
        bx = x0 + n * 6 * sx
        for j, fila in enumerate(filas):
            for i, p in enumerate(fila):
                if p != "#":
                    continue
                for dy in range(sy):
                    for dx in range(sx):
                        x, y = bx + i * sx + dx, y0 + j * sy + dy
                        if sombra is not None and 0 <= y + 1 < len(c) and 0 <= x + 1 < len(c[0]) and c[y + 1][x + 1][0] == " ":
                            c[y + 1][x + 1] = ("▓", sombra)
                        _poner(c, x, y, ("█", color_de(bx + i * sx + dx, j)))


def _noche(c: Cuadro, t: float) -> None:
    """Cielo de noche que baja de azul a morado, con estrellas que titilan."""
    alto, ancho = len(c), len(c[0])
    for y in range(alto):
        tono = _mezcla(NOCHE, NOCHE_BAJA, y / max(1, alto - 1))
        for x in range(ancho):
            c.fondo[(x, y)] = tono
    for k in range(ancho * alto // 30):
        h = _hash(k, 2026)
        x, y = h % ancho, (h >> 8) % max(1, alto - 6)
        b = 0.3 + 0.35 * math.sin(t * (1.5 + h % 3) + (h >> 16) % 7)
        _poner(c, x, y, ("." if b < 0.5 else "+" if b < 0.62 else "*", _escala(ESTRELLAS, b)))


def _ciudad(c: Cuadro, t: float, brillo: float = 0.0) -> None:
    """Edificios recortados abajo, con ventanas que se prenden y se apagan.
    `brillo` los ilumina (el destello de los fuegos)."""
    alto, ancho = len(c), len(c[0])
    x = 0
    k = 0
    while x < ancho:
        h = _hash(k, 1231)
        w = 4 + h % 6
        alto_ed = 3 + (h >> 4) % max(1, min(8, alto // 4))
        if k % 7 == 3:
            alto_ed += 3                                  # alguna torre más alta
        color = _mezcla(EDIFICIO, (90, 60, 120), brillo)
        for y in range(alto - alto_ed, alto):
            for xx in range(x, min(ancho, x + w)):
                c.fondo[(xx, y)] = color
                c[y][xx] = VACIO
                if y > alto - alto_ed and 0 < xx - x < w - 1 and (xx - x) % 2 == 1 and y % 2 == 0:
                    hv = _hash(xx, y, int(t * 0.7 + (_hash(xx, y) % 5)))
                    if hv % 3:
                        _poner(c, xx, y, ("■", _escala(VENTANA, 0.55 + (hv % 40) / 100)))
        if k % 7 == 3:                                    # la antena con su foquito
            ax = x + w // 2
            _poner(c, ax, alto - alto_ed - 1, ("|", (120, 120, 150)))
            _poner(c, ax, alto - alto_ed - 2, ("o", (255, 40, 60) if int(t * 2) % 2 else (90, 20, 30)))
        x += w + (h >> 9) % 2
        k += 1


def _destinos_maximoda(x0: int, y0: int) -> list[tuple[int, int, str]]:
    return [(x0 + i, y0 + j, ch) for j, fila in enumerate(filas_letrero()) for i, ch in enumerate(fila) if ch != " "]


def _dorado(x: int, y: int, t: float) -> Color:
    """Dorado con un brillo que barre de izquierda a derecha."""
    base = _mezcla(ORO, ORO_VIEJO, (y % 6) / 5)
    barrido = (t * 40) % 160 - 30
    f = max(0.0, 1 - abs(x - y * 0.6 - barrido) / 6)
    return _mezcla(base, ORO_BRILLO, f)


def cuadro_cuenta_regresiva(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: 3, 2, 1 enormes sobre la ciudad, el estallido, y las chispas
    que vuelan a formar MAXIMODA en dorado entre fuegos artificiales."""
    hoy = hoy or date.today()
    anio = anio_que_llega(hoy)
    c = _nuevo(ancho, alto)
    estallido = max(0.0, 1 - (t - T_CERO) / 0.5) if t >= T_CERO else 0.0
    _noche(c, t)
    _fuegos(c, t + (1.5 if t > T_CERO else 0.0))
    _ciudad(c, t, brillo=estallido * 0.8)

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(2, alto // 2 - 7)

    if t < T_CERO:                                        # 3, 2, 1
        n = 3 - int(t)
        dentro = t % 1.0
        sy = 2 if alto >= 30 else 1
        sx = 2 * sy
        cx = (ancho - ancho_numeros(str(n), sx)) // 2
        cy = max(1, (alto - 7 * sy) // 2 - 3)
        pulso = max(0.0, 1 - dentro * 3)                  # cada número entra con destello
        color = _mezcla(ORO, (255, 255, 255), pulso)
        _halo(c, ancho // 2, cy + 7 * sy // 2, 14 + 8 * pulso, 7 + 4 * pulso, (120, 80, 10), 0.6 * (1 - dentro))
        _numeros(c, cx, cy, str(n), sx, sy, lambda x, j: _escala(_mezcla(color, (255, 110, 30), j / 8), 1 - dentro * 0.45),
                 sombra=(70, 40, 10))
        for k in range(int(dentro * 24)):                 # tic-tac: las chispitas del segundero
            a = k / 24 * math.tau - math.pi / 2
            _poner(c, int(ancho / 2 + math.cos(a) * (8 * sx + 4)), int(cy + 7 * sy / 2 + math.sin(a) * (4 * sy + 2)),
                   ("·", _escala(ORO_BRILLO, 0.7)))
        titulo = f"C U E N T A   R E G R E S I V A   A   {' '.join(str(anio))}"
        _texto(c, (ancho - len(titulo)) // 2, max(0, cy - 2), titulo, _escala(ORO_BRILLO, 0.75))
    else:
        e = t - T_CERO
        centro = (ancho / 2, alto / 2 - 2)
        if estallido > 0:                                 # el flashazo
            _halo(c, int(centro[0]), int(centro[1]), ancho * 0.6 * (1.2 - estallido * 0.5), alto * 0.6, (255, 240, 200), estallido)
        avance = min(1.0, e / T_FORMAR)
        for k, (dx, dy, ch) in enumerate(_destinos_maximoda(x0, y0)):
            h = _hash(k, 7)
            retraso = (h % 100) / 100 * 0.35
            s = min(1.0, max(0.0, (avance - retraso) / (1 - 0.35)))
            if s <= 0:
                continue
            s = 1 - (1 - s) ** 3                          # frena al llegar
            ang = (h >> 7) % 628 / 100
            radio = 10 + (h >> 3) % 22
            mx = centro[0] + math.cos(ang) * radio * 2.0  # primero salen disparadas
            my = centro[1] + math.sin(ang) * radio * 0.8
            px = (1 - s) ** 2 * centro[0] + 2 * (1 - s) * s * mx + s * s * dx
            py = (1 - s) ** 2 * centro[1] + 2 * (1 - s) * s * my + s * s * dy
            if s >= 1:
                color = _dorado(dx, dy - y0, e) if ch == "█" else (120, 70, 10)
                _poner(c, dx, dy, (ch, color))
            else:
                chispa = COLORES_FUEGOS[h % len(COLORES_FUEGOS)]
                _poner(c, int(px), int(py), ("*" if s < 0.7 else "+", _mezcla(chispa, ORO_BRILLO, s)))
        if avance >= 1:
            cinta = f" *  F E L I Z   {' '.join(str(anio))}  * "
            sx_ = (ancho - len(cinta)) // 2
            for k, chh in enumerate(cinta):
                _poner(c, sx_ + k, y0 + 7, (chh, (20, 12, 30)))
                c.fondo[(sx_ + k, y0 + 7)] = _dorado(sx_ + k, 3, e)
    if hoy.month == 12:
        _texto(c, 1, 0, _cuenta_regresiva(datetime(hoy.year, hoy.month, hoy.day, 12)), TEXTO_HUD)
    else:
        _texto(c, 1, 0, f"// feliz {anio}", TEXTO_HUD)
    _texto(c, ancho - 17, 0, "py anio_nuevo.py", TEXTO_HUD)
    return c


def _confeti(c: Cuadro, t: float, cuantos: int) -> None:
    alto, ancho = len(c), len(c[0])
    for k in range(cuantos):
        h = _hash(k, 1225)
        v = 3 + h % 5
        y = int((h >> 5) % alto + t * v) % alto
        x = int((h >> 11) % ancho + math.sin(t * 2 + k) * 2) % ancho
        ch = "■,'`~"[(h >> 3) % 5]
        if c[y][x][0] == " ":
            _poner(c, x, y, (ch, CONFETI[h % len(CONFETI)]))


def _serpentina(c: Cuadro, t: float, y: int, fase: float) -> None:
    ancho = len(c[0])
    for x in range(ancho):
        yy = y + int(round(math.sin(x / 5 + fase + t * 1.5) * 1.2))
        color = CONFETI[(x // 9 + int(fase)) % len(CONFETI)]
        _poner(c, x, yy, ("~", color))


def cuadro_letrero_anio_nuevo(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: el año nuevo gigante en dorado, dos copas que brindan, confeti
    y serpentinas; abajo MAXIMODA y las líneas de la terminal."""
    hoy = hoy or date.today()
    anio = str(anio_que_llega(hoy))
    c = _nuevo(ancho, alto)
    _noche(c, t + 10)
    _serpentina(c, t, 1, 0.0)
    _serpentina(c, t, alto - 2, 2.5)
    _fuegos(c, t + 4)
    _confeti(c, t, ancho * alto // 25)                    # antes que lo demás: no tapa letras

    sy = 2 if alto >= 34 else 1
    sx = 2
    w = ancho_numeros(anio, sx)
    ax = (ancho - w) // 2
    ay = 3
    entra = min(1.0, t / 0.6)
    _halo(c, ancho // 2, ay + 7 * sy // 2, w * 0.7, 7 * sy * 0.9, (110, 70, 0), 0.7 * entra)
    if entra > 0:
        _numeros(c, ax, ay + int((1 - entra) * -8), anio, sx, sy, lambda x, j: _dorado(x, j, t), sombra=(90, 50, 0))

    # Las copas: se acercan, chocan y salen chispas y burbujas.
    choque = 1.0
    junta = min(1.0, t / choque)
    abajo = ay + 7 * sy + 1
    gx_izq = int(ax - 14 + junta * 6)
    gx_der = int(ax + w + 7 - junta * 6)
    if gx_izq > 1 and gx_der + 8 < ancho:
        for j, fila in enumerate(_COPA):
            for gx in (gx_izq, gx_der):
                for i, chh in enumerate(fila):
                    if chh == ":":                        # la champaña
                        _poner(c, gx + i, ay + 3 + j, ("▒", _mezcla(ORO_BRILLO, ORO, j / 2)))
                    elif chh != " ":
                        _poner(c, gx + i, ay + 3 + j, (chh, (210, 230, 255)))
        for k in range(6):                                # burbujitas
            for gx in (gx_izq, gx_der):
                by = ay + 3 + 1 - int((t * 3 + k) % 3)
                _poner(c, gx + 2 + k % 3, by - 1, ("°", (255, 230, 140)))
        if choque <= t < choque + 0.7:                    # ¡chin chin!
            for gx in (gx_izq + 7, gx_der - 1):
                for k in range(8):
                    a = k / 8 * math.tau
                    r = (t - choque) * 8
                    _poner(c, int(gx + math.cos(a) * r * 1.6), int(ay + 3 + math.sin(a) * r * 0.7), ("*", ORO_BRILLO))

    # MAXIMODA con la letra de bloques de las otras portadas: champaña que
    # baja a dorado, sombra vino, un brillo que la barre y destellos.
    if t > 0.5:
        filas = filas_letrero()
        mw = len(filas[0])
        mx = (ancho - mw) // 2
        my = abajo + 1
        hasta = int(mw * min(1.0, (t - 0.5) / 0.6))       # entra de izquierda a derecha
        for j, fila in enumerate(filas):
            for i, chh in enumerate(fila[:hasta]):
                if chh == " ":
                    continue
                if chh == "█":
                    base = _mezcla((255, 246, 205), ORO, j / 3) if j < 4 else _mezcla(ORO, (235, 120, 20), (j - 3) / 2)
                    barrido = ((t - 0.5) * 45) % (mw + 60) - 20
                    color = _mezcla(base, (255, 255, 255), max(0.0, 1 - abs(i - j * 0.8 - barrido) / 5))
                    if _hash(i, j, int(t * 6)) % 41 == 0:  # destellos que titilan
                        _poner(c, mx + i, my + j, ("*", (255, 255, 255)))
                        continue
                else:
                    color = (170, 30, 60)                 # la sombra, color vino
                _poner(c, mx + i, my + j, (chh, color))
        my += 1                                           # la letra de bloques es un renglón más alta
        cinta = "  ¡ F E L I Z   A Ñ O   N U E V O !  "
        cx = (ancho - len(cinta)) // 2
        for k, chh in enumerate(cinta):
            _poner(c, cx + k, my + 6, (chh, (255, 255, 255)))
            c.fondo[(cx + k, my + 6)] = _mezcla((150, 20, 50), (200, 40, 80), k / len(cinta))
        if t > 1.4:
            letras = int((t - 1.4) * 80)
            y = my + 8
            lineas = lineas_terminal(hoy)
            for linea in lineas:
                if letras <= 0 or y >= alto - 3:
                    break
                visible = linea[:letras]
                if linea.startswith("[>]"):
                    _texto(c, mx, y, visible, (20, 12, 30))
                    for k in range(len(visible)):
                        c.fondo[(mx + k, y)] = ORO
                elif linea.startswith("root"):
                    _texto(c, mx, y, visible, ORO_BRILLO)
                else:
                    _texto(c, mx, y, visible[:3], ORO)
                    _texto(c, mx + 3, y, visible[3:], (225, 225, 240))
                if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
                    _poner(c, mx + len(visible), y, ("█", ORO_BRILLO))
                letras -= len(linea)
                y += 1
    _texto(c, 1, 0, f"// MAXIMODA_{anio}", ORO)
    return c


# ───────────────────────────────────────────── lo que comparten las de abajo

def _maximoda(c: Cuadro, x0: int, y0: int, color_de, sombra: Color, hasta: int | None = None,
              t: float = 0.0, destellos: int = 0) -> None:
    """MAXIMODA con la letra de bloques. `color_de(i, j)` pinta cada bloque;
    `hasta` corta por columnas (para que entre); `destellos` = 1 de cada N bloques titila."""
    filas = filas_letrero()
    for j, fila in enumerate(filas):
        for i, ch in enumerate(fila if hasta is None else fila[:hasta]):
            if ch == " ":
                continue
            if ch != "█":
                _poner(c, x0 + i, y0 + j, (ch, sombra))
            elif destellos and _hash(i, j, int(t * 6)) % destellos == 0:
                _poner(c, x0 + i, y0 + j, ("*", (255, 255, 255)))
            else:
                _poner(c, x0 + i, y0 + j, ("█", color_de(i, j)))


def _cinta(c: Cuadro, y: int, texto: str, letra_de, fondo_de) -> None:
    """Una cinta de color de orilla a orilla del texto; `*_de(f)` con f de 0 a 1."""
    x0 = (len(c[0]) - len(texto)) // 2
    for k, ch in enumerate(texto):
        f = k / max(1, len(texto) - 1)
        x = x0 + k
        if 0 <= x < len(c[0]) and 0 <= y < len(c):
            c[y][x] = (ch, letra_de(f))
            c.fondo[(x, y)] = fondo_de(f)


def _teclear(c: Cuadro, x0: int, y: int, t: float, hoy: date, prompt: Color, signo: Color, texto: Color,
             resalta: tuple[Color, Color], cursor: Color) -> None:
    """Las líneas de la terminal, 80 letras por segundo, con cursor que parpadea."""
    letras = int(t * 80)
    lineas = lineas_terminal(hoy)
    for linea in lineas:
        if letras <= 0 or y >= len(c) - 1:
            break
        visible = linea[:letras]
        if linea.startswith("[>]"):
            _texto(c, x0, y, visible, resalta[0])
            for k in range(len(visible)):
                c.fondo[(x0 + k, y)] = resalta[1]
        elif linea.startswith("root"):
            _texto(c, x0, y, visible, prompt)
        else:
            _texto(c, x0, y, visible[:3], signo)
            _texto(c, x0 + 3, y, visible[3:], texto)
        if (letras < len(linea) or linea is lineas[-1]) and int(t * 3) % 2 == 0:
            _poner(c, x0 + len(visible), y, ("█", cursor))
        letras -= len(linea)
        y += 1


def _faltan_para(hoy: date, mes: int, dia: int, nombre: str) -> str:
    fecha = date(hoy.year, mes, dia)
    if fecha < hoy:
        fecha = date(hoy.year + 1, mes, dia)
    dias = (fecha - hoy).days
    return f"hoy es {nombre}" if dias == 0 else f"falta 1 dia para {nombre}" if dias == 1 else f"faltan {dias} dias para {nombre}"


def _fondo_degradado(c: Cuadro, arriba: Color, abajo: Color) -> None:
    alto, ancho = len(c), len(c[0])
    for y in range(alto):
        tono = _mezcla(arriba, abajo, y / max(1, alto - 1))
        for x in range(ancho):
            c.fondo[(x, y)] = tono


# ───────────────────────────────────────────── pixeles a doble resolución

# Las tres de abajo se pintan como la de Día de Muertos: en pixeles cuadrados
# (dos por celda, con ▀) y al final se pasan a celdas; encima van las letras.

def _lienzo(ancho: int, alto: int) -> Pixeles:
    return [[(0, 0, 0)] * ancho for _ in range(2 * alto)]


def _px_cielo(px: Pixeles, arriba: Color, abajo: Color, hasta: int | None = None) -> None:
    alto = len(px) if hasta is None else hasta
    for y in range(alto):
        tono = _mezcla(arriba, abajo, y / max(1, alto - 1))
        fila = px[y]
        for x in range(len(fila)):
            fila[x] = tono


def _px_luz(px: Pixeles, x: int, y: int, color: Color, f: float) -> None:
    """Mezcla un color sobre el pixel (f de 0 a 1)."""
    if 0 <= y < len(px) and 0 <= x < len(px[0]) and f > 0:
        px[y][x] = _mezcla(px[y][x], color, f)


def _px_resplandor(px: Pixeles, cx: float, cy: float, r: float, color: Color, fuerza: float) -> None:
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            d = math.hypot(x - cx, y - cy) / r
            if d < 1:
                _px_luz(px, x, y, color, (1 - d) ** 2 * fuerza)


def _px_estrellas(px: Pixeles, t: float, hasta: int, semilla: int) -> None:
    ancho = len(px[0])
    for k in range(ancho * hasta // 140):
        h = _hash(k, semilla)
        x, y = h % ancho, (h >> 8) % max(1, hasta)
        b = 0.12 + 0.3 * (0.5 + 0.5 * math.sin(t * (1.3 + h % 3) + (h >> 16) % 7)) * (1.0 if h % 3 else 1.8)
        _px_luz(px, x, y, (210, 215, 255), min(0.75, b))


def _px_fuegos(px: Pixeles, t: float, colores: tuple[Color, ...], techo: int, piso: int, cuantos: int = 4) -> None:
    """Fuegos artificiales en pixeles: el cohete sube con chispas, revienta en una
    palmera con estela que cae y titila, y el cielo se ilumina un instante."""
    ancho = len(px[0])
    for n in range(cuantos):
        h = _hash(n, 1810)
        periodo = 2.6 + (h % 10) / 8
        salida = 0.2 + n * 0.55
        if t < salida:
            continue
        ronda = int((t - salida) / periodo)
        fase = (t - salida) % periodo
        h = _hash(n, ronda, 16)
        x0 = ancho * (0.12 + 0.76 * ((h % 1000) / 1000))
        cima = techo + (h >> 10) % max(1, (piso - techo) // 2)
        color = colores[(h >> 4) % len(colores)]
        subida = 0.7
        if fase < subida:
            y = piso - (piso - cima) * (fase / subida) ** 0.8
            for k in range(6):                            # la estela del cohete
                _px_luz(px, int(x0 + math.sin(k + t * 30) * 0.5), int(y + k), (255, 220, 160), 1 - k / 6)
            continue
        e = fase - subida
        if e > 1.9:
            continue
        if e < 0.35:                                       # el cielo se prende
            _px_resplandor(px, x0, cima, 26, color, 0.35 * (1 - e / 0.35))
        rayos = 30
        for k in range(rayos):
            a = k / rayos * math.tau + (h % 7) / 10
            v = 13 + (_hash(n, ronda, k) % 6)
            for paso in range(3):                         # la estela: dónde estuvo antes
                ee = max(0.0, e - paso * 0.06)
                d = v * (1 - math.exp(-ee * 2.2)) * 1.1
                x = x0 + math.cos(a) * d
                y = cima + math.sin(a) * d + 5 * ee * ee
                vida = max(0.0, 1 - e / 1.9)
                titila = 0.6 + 0.4 * math.sin(t * 40 + k) if e > 1.1 else 1.0
                tono = _mezcla((255, 255, 235), color, min(1.0, e * 5))
                _px_luz(px, int(x), int(y), tono, vida * titila * (1 - paso / 3) * 0.95)


def _banda_oscura(c: Cuadro, y0: int, y1: int, f: float) -> None:
    """Oscurece el fondo detrás de un letrero para que se lea sobre cualquier dibujo."""
    for y in range(max(0, y0), min(len(c), y1)):
        f_y = f * (0.5 if y in (y0, y1 - 1) else 1.0)       # orillas suaves
        for x in range(len(c[0])):
            fondo = c.fondo.get((x, y))
            if fondo:
                c.fondo[(x, y)] = _escala(fondo, 1 - f_y)
            if c[y][x][0] == "▀":
                c[y][x] = ("▀", _escala(c[y][x][1], 1 - f_y))


# ───────────────────────────────────────────────────────────── Independencia

# Del 11 al 17 de septiembre: la noche del Grito en el Zócalo. El Palacio de
# tezontle con sus balcones, series de foquitos tricolor y la campana de bronce
# que se mece en su espadaña; la bandera monumental con su escudo ondea; la
# gente abajo agita banderitas y revientan fuegos verdes, blancos, rojos y
# dorados. Tres ¡VIVA! y MAXIMODA tricolor de metal. Luego el letrero con
# papel picado de estrellas, los años de independencia y la cinta.
VERDE_MX: Color = (0, 135, 70)
BLANCO_MX: Color = (240, 240, 235)
ROJO_MX: Color = (205, 25, 45)
TRICOLOR: tuple[Color, ...] = (VERDE_MX, BLANCO_MX, ROJO_MX)
FUEGOS_PATRIOS: tuple[Color, ...] = ((40, 220, 110), (255, 50, 70), (255, 200, 60), (40, 220, 110), (255, 50, 70), (255, 230, 160))
TEZONTLE: Color = (118, 52, 44)
CANTERA_CLARA: Color = (196, 170, 140)
BRONCE: Color = (190, 130, 45)


def _tricolor(i: int, j: int, ancho_letrero: int) -> Color:
    """MAXIMODA tricolor con brillo de metal: más claro arriba, más oscuro abajo."""
    tercio = min(2, i * 3 // max(1, ancho_letrero))
    base = TRICOLOR[tercio]
    if j <= 1:
        return _mezcla(base, (255, 255, 255), 0.35 - 0.15 * j)
    return _escala(base, 1.0 - 0.09 * (j - 1))


def _px_bandera(px: Pixeles, x0: int, y0: int, w: int, h: int, t: float) -> None:
    """La bandera ondeando: tres franjas, sombras de los pliegues y el escudo."""
    escudo = ("..bbb...", ".bbbbbb.", "bbwbbbb.", ".bbbbbbb", "..bbbb..", "...gg...", ".gggggg.", "gg.gg.gg", ".nnnnnn.")
    for u in range(w):
        ola = math.sin(u * 0.32 - t * 4.2)
        dy = ola * 1.6 * (u / w) + math.sin(u * 0.11 - t * 2.1) * 1.2 * (u / w)
        luz = 0.78 + 0.22 * math.cos(u * 0.32 - t * 4.2)
        franja = TRICOLOR[min(2, u * 3 // w)]
        for v in range(h):
            y = int(round(y0 + v + dy))
            _pintar(px, x0 + u, y, _escala(franja, luz * (0.96 if v % 6 == 0 else 1.0)))
        # el escudo en la franja blanca
        eu = u - (w // 2 - 4)
        if 0 <= eu < 8:
            for ev, fila in enumerate(escudo):
                ch = fila[eu]
                if ch == ".":
                    continue
                color = {"b": (120, 75, 30), "w": (230, 200, 120), "g": (45, 125, 55), "n": (60, 120, 170)}[ch]
                _pintar(px, x0 + u, int(round(y0 + (h - len(escudo)) // 2 + ev + dy)), _escala(color, luz))


def _px_campana(px: Pixeles, cx: float, top: float, t: float) -> float:
    """La campana de bronce que se mece desde su yugo; devuelve el ángulo."""
    ang = math.sin(t * 3.0) * 0.5
    s, co = math.sin(ang), math.cos(ang)
    perfil = (1.5, 2.2, 2.6, 2.8, 3.0, 3.2, 3.5, 4.0, 4.8, 5.4)   # media anchura en cada renglón
    for u in range(-6, 7):                                 # el yugo de madera
        _pintar(px, int(cx + u), int(top), (95, 62, 32))
        _pintar(px, int(cx + u), int(top) + 1, (70, 45, 25))
    for v, media in enumerate(perfil):
        for u10 in range(int(-media * 2), int(media * 2) + 1):
            u = u10 / 2
            x = cx + u * co - (v + 2) * s
            y = top + 2 + u * s + v * co
            luz = 1.0 - abs(u / media + 0.35) * 0.55        # brillo a la izquierda, sombra a la derecha
            color = _mezcla(_escala(BRONCE, 0.55 + 0.6 * luz), (255, 230, 160), 0.35 if abs(u / media + 0.45) < 0.12 else 0.0)
            if v == len(perfil) - 1:
                color = _escala(color, 0.7)               # el labio de abajo
            _pintar(px, int(round(x)), int(round(y)), color)
    bx = cx - (len(perfil) + 2) * s                       # el badajo
    by = top + 2 + (len(perfil) + 0.5) * co
    _pintar(px, int(round(bx)), int(round(by)), (55, 40, 28))
    return ang


def _px_palacio(px: Pixeles, t: float, piso: int) -> tuple[float, float]:
    """El Palacio: tezontle, cantera en marcos y cornisas, balcones y foquitos.
    Devuelve dónde cuelga la campana."""
    ancho, alto = len(px[0]), len(px)
    x0, x1 = 2, ancho - 2
    techo = max(int(alto * 0.45), piso - 26)
    for y in range(techo, piso):
        for x in range(x0, x1):
            ruido = (_hash(x // 2, y // 2, 9) % 20) / 100
            px[y][x] = _escala(TEZONTLE, 0.82 + ruido)
    niveles = (techo + 3, techo + 11, techo + 19)
    for ny in niveles:                                     # cornisas de cantera
        for x in range(x0, x1):
            _pintar(px, x, ny - 2, CANTERA_CLARA)
            if (x + int(t * 6)) % 4 == 0:                  # series de foquitos tricolor
                foco = TRICOLOR[(x // 4 + ny) % 3]
                prende = (_hash(x, ny, int(t * 3)) % 5) != 0
                _pintar(px, x, ny - 3, foco if prende else _escala(foco, 0.35))
        for x in range(x0 + 3, x1 - 4, 7):                 # ventanas con marco y balcón
            prendida = _hash(x, ny, int(t * 0.5)) % 4 != 0
            for dy in range(4):
                for dx in range(3):
                    _pintar(px, x + dx, ny + dy, (255, 205, 120) if prendida and dy else (60, 40, 35))
            for dx in range(-1, 4):
                _pintar(px, x + dx, ny - 1, CANTERA_CLARA)
                _pintar(px, x + dx, ny + 4, (30, 25, 25))  # el barandal
    cx = ancho / 2                                         # el cuerpo central más alto y la espadaña
    for y in range(techo - 14, techo):
        media = 14 if y > techo - 6 else 9
        for x in range(int(cx - media), int(cx + media)):
            px[y][x] = _escala(TEZONTLE, 0.9 + (_hash(x, y) % 10) / 100)
    for y in range(techo - 13, techo - 1):                 # el arco donde va la campana
        for x in range(int(cx - 6), int(cx + 6)):
            if (x - cx) ** 2 / 36 + ((y - (techo - 7)) ** 2) / 49 < 1 or y > techo - 7:
                px[y][x] = (22, 16, 22)
    for x in range(int(cx - 10), int(cx + 10)):
        _pintar(px, x, techo - 15, CANTERA_CLARA)
    for y in range(techo - 21, techo - 15):                # el asta de la espadaña
        _pintar(px, int(cx), y, (210, 210, 210))
    for u in range(7):
        for v in range(4):
            _pintar(px, int(cx) + 1 + u, techo - 21 + v + int(math.sin(t * 5 - u) * 0.6), TRICOLOR[u * 3 // 7])
    for y in range(techo + 22, piso):                      # la puerta central
        for x in range(int(cx - 4), int(cx + 4)):
            px[y][x] = (35, 25, 25)
    return cx, techo - 12


def _px_gente(px: Pixeles, t: float, piso: int) -> None:
    """La gente en el Zócalo, en dos filas de siluetas que se mecen, con
    banderitas que se agitan."""
    ancho, alto = len(px[0]), len(px)
    for y in range(piso, alto):
        for x in range(ancho):
            px[y][x] = _mezcla((60, 55, 70), (30, 26, 36), (y - piso) / max(1, alto - piso))
    for fila, (tono, paso, sube) in enumerate((((52, 44, 60), 3, 1), ((22, 18, 26), 4, 4))):
        for k in range(ancho // paso + 1):
            h = _hash(k, fila, 1521)
            x = k * paso + h % 2
            brinca = int(round(math.sin(t * 5 + k * 1.7) * 0.6)) if h % 3 == 0 else 0
            y = piso + sube - (h >> 3) % 2 + brinca
            for dx in (0, 1):                              # la cabeza
                for dy in (0, 1):
                    _pintar(px, x + dx, y + dy, tono)
            for yy in range(y + 2, alto):                  # hombros y cuerpo
                for dx in (-1, 0, 1, 2):
                    _pintar(px, x + dx, yy, tono)
            if h % 3 == 0:                                 # un brazo arriba con su banderita
                mueve = int(round(math.sin(t * 9 + k) * 1.2))
                for yy in range(y - 4, y + 2):
                    _pintar(px, x + 3, yy, tono)
                for u in range(3):
                    for v in range(2):
                        _pintar(px, x + 4 + u + mueve, y - 5 + v, TRICOLOR[u])


def cuadro_grito(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: la noche del Grito en el Zócalo, y MAXIMODA tricolor."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    piso = 2 * alto - max(6, alto // 3)
    _px_cielo(px, (6, 8, 30), (55, 25, 60))
    _px_estrellas(px, t, piso - 26, 1810)
    _px_fuegos(px, t, FUEGOS_PATRIOS, 4, piso - 30, cuantos=5)
    # La bandera monumental, en su asta, a un lado.
    ax = int(ancho * 0.12)
    for y in range(6, piso):
        _pintar(px, ax, y, (200, 200, 205))
        _pintar(px, ax + 1, y, (140, 140, 150))
    _px_bandera(px, ax + 2, 7, min(36, ancho // 3), 18, t)
    cx, cy = _px_palacio(px, t, piso)
    ang = _px_campana(px, cx, cy, t)
    _px_gente(px, t, piso)
    _a_celdas(c, px, 0)
    if abs(ang) > 0.5:                                     # ¡dong!
        lado = 1 if ang < 0 else -1
        for k in range(3):
            _poner(c, int(cx + lado * (9 + 3 * k)), int(cy / 2) + 3, (")" if lado > 0 else "(", _escala((255, 225, 140), 1 - k * 0.28)))
    gritos = ((0.9, "¡ V I V A !"), (1.7, "¡ V I V A !"), (2.5, "¡ V I V A   M É X I C O !"))
    for k, (cuando, grito) in enumerate(gritos):
        if cuando <= t < 3.4:
            n = int((t - cuando) * 22)
            gx = (ancho - len(grito)) // 2
            _cinta(c, 2 + k * 2, grito[:n].ljust(len(grito)) if n < len(grito) else grito,
                   lambda f: (20, 20, 20) if 1 / 3 <= f < 2 / 3 else (255, 255, 255),
                   lambda f: TRICOLOR[min(2, int(f * 3))])
    if t >= 3.4:                                           # MAXIMODA, del centro a las orillas
        filas = filas_letrero()
        w = len(filas[0])
        x0, y0 = max(0, (ancho - w) // 2), 2
        _banda_oscura(c, y0 - 1, y0 + 9, min(0.55, (t - 3.4) * 1.2))
        abre = min(1.0, (t - 3.4) / 0.9)
        mitad = w / 2
        for j, fila in enumerate(filas):
            for i, ch in enumerate(fila):
                if ch == " " or abs(i - mitad) > abre * mitad + 1:
                    continue
                if ch == "█" and _hash(i, j, int(t * 6)) % 70 == 0:
                    _poner(c, x0 + i, y0 + j, ("*", (255, 255, 255)))
                    continue
                _poner(c, x0 + i, y0 + j, (ch, _tricolor(i, j, w) if ch == "█" else (150, 150, 160)))
        if t > 4.4:
            _cinta(c, y0 + 7, "  ¡  V I V A   M É X I C O  !  ",
                   lambda f: (20, 20, 20) if 1 / 3 <= f < 2 / 3 else (255, 255, 255),
                   lambda f: TRICOLOR[min(2, int(f * 3))])
    _texto(c, 1, 0, _faltan_para(hoy, 9, 16, "el 16 de septiembre"), (170, 170, 190))
    _texto(c, ancho - 11, 0, "py grito.py", (170, 170, 190))
    return c


def _papel_picado_patrio(c: Cuadro, t: float) -> None:
    """Papel picado tricolor con estrellas, campanas y la palabra MÉXICO calada."""
    ancho = len(c[0])
    calados = (("#.#.###.#.#.", "##.#####.###", "#.#.###.#.#."),     # estrella
               ("####..######", "###....#####", "##......####"),     # campana
               ("#.#.#.#.#.#.", ".#.#.#.#.#.#", "#.#.#.#.#.#."))     # rombos
    _texto(c, 0, 0, "~" * ancho, (190, 180, 170))
    for n in range(ancho // 14 + 1):
        x0 = 1 + n * 14
        color = TRICOLOR[n % 3]
        dy = int(round(math.sin(t * 2.2 + n * 0.9) * 0.6 + 0.4))
        patron = calados[n % len(calados)]
        for j, fila in enumerate(patron):
            for i, ch in enumerate(fila):
                x, y = x0 + i, 1 + j + dy
                if 0 <= y < len(c) and 0 <= x < ancho:
                    if ch == "#":
                        c.fondo[(x, y)] = _escala(color, 0.9 + 0.1 * math.sin(t * 3 + i))
                        c[y][x] = VACIO
                    else:
                        c[y][x] = (".", _escala(color, 0.45))
        for i in range(12):
            _poner(c, x0 + i, 4 + dy, ("v" if i % 2 else "V", color))


def cuadro_letrero_independencia(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: papel picado patrio, fuegos, la bandera chica, MAXIMODA
    tricolor de metal, los años de independencia y la gente."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    piso = 2 * alto - 5
    _px_cielo(px, (6, 8, 30), (45, 20, 55))
    _px_estrellas(px, t + 4, piso, 916)
    w = len(filas_letrero()[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(7, alto // 2 - 6)
    _px_fuegos(px, t + 2, FUEGOS_PATRIOS, 12, max(14, 2 * y0 - 6), cuantos=3)
    _px_palacio(px, t, piso)                               # el Palacio, de noche, detrás del letrero
    _px_gente(px, t, piso)
    _a_celdas(c, px, 0)
    _papel_picado_patrio(c, t)
    hasta = int(w * min(1.0, t / 0.6))
    _banda_oscura(c, y0 - 1, y0 + 15, 0.72)
    _maximoda(c, x0, y0, lambda i, j: _tricolor(i, j, w), (150, 150, 160), hasta, t, destellos=60)
    if t > 0.6:
        _cinta(c, y0 + 7, "  ¡  V I V A   M É X I C O  !  ",
               lambda f: (20, 20, 20) if 1 / 3 <= f < 2 / 3 else (255, 255, 255),
               lambda f: TRICOLOR[min(2, int(f * 3))])
        anios = f"1810 - {hoy.year}  *  {hoy.year - 1810} años de independencia"
        _texto(c, (ancho - len(anios)) // 2, y0 - 2, anios, (230, 200, 120))
    if t > 1.2:
        _teclear(c, x0, y0 + 9, t - 1.2, hoy, BLANCO_MX, (60, 200, 120), (220, 220, 220), ((255, 255, 255), ROJO_MX), (60, 200, 120))
    _texto(c, 1, alto - 1, "// MAXIMODA_MX", (150, 220, 170))
    return c


# ───────────────────────────────────────────────────────────── San Valentín

# Del 10 al 14 de febrero: un corazón de cristal rojo, con volumen y brillo,
# se arma de chispas sobre luces desenfocadas, late (tun-tún), revienta en
# corazoncitos y pétalos de rosa, y queda MAXIMODA en rosa metálico. Luego el
# letrero: el corazón atravesado por la flecha de Cupido (con plumas y punta
# de plata), pétalos que caen y la cinta del 14 de febrero.
ROSA: Color = (255, 95, 160)
ROSA_CLARO: Color = (255, 205, 225)
ROJO_AMOR: Color = (225, 25, 75)
VINO: Color = (120, 15, 50)
CORAZONES: tuple[Color, ...] = (ROSA, ROJO_AMOR, ROSA_CLARO, (255, 140, 190))
_CORAZONCITO = (".#.#.", "#####", "#####", ".###.", "..#..")


def _dentro_corazon(nx: float, ny: float) -> bool:
    return (nx * nx + ny * ny - 1) ** 3 - nx * nx * ny ** 3 <= 0


def _latido(t: float) -> float:
    """Tun-tún: dos golpes cada 0.9 s."""
    f = t % 0.9
    return math.exp(-((f - 0.05) / 0.06) ** 2) + 0.6 * math.exp(-((f - 0.28) / 0.06) ** 2)


def _rosa_metal(i: int, j: int) -> Color:
    if j <= 1:
        return _mezcla(ROSA_CLARO, (255, 255, 255), 0.4 - 0.2 * j)
    return _mezcla(ROSA, ROJO_AMOR, (j - 2) / 3)


def _px_bokeh(px: Pixeles, t: float, cuantos: int) -> None:
    """Luces desenfocadas que flotan despacio (como foto de noche)."""
    ancho, alto = len(px[0]), len(px)
    for k in range(cuantos):
        h = _hash(k, 214)
        r = 3 + h % 6
        cx = (h % ancho + t * (1 + h % 3)) % (ancho + 2 * r) - r
        cy = ((h >> 8) % alto - t * (0.8 + (h >> 4) % 2)) % (alto + 2 * r) - r
        color = CORAZONES[(h >> 3) % 4]
        fuerza = 0.10 + 0.08 * math.sin(t * 1.5 + k)
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                d = math.hypot(x - cx, y - cy) / r
                if d < 1:
                    _px_luz(px, x, y, color, fuerza * (1.25 if d > 0.8 else 1.0))   # la orilla del bokeh brilla


def _px_corazon(px: Pixeles, cx: float, cy: float, r: float, aparece: float = 1.0, semilla: int = 0) -> None:
    """Corazón con volumen: orilla oscura, cuerpo rojo, brillo de cristal arriba a
    la izquierda. Con `aparece` < 1 se va armando de chispas que llegan volando."""
    ancho, alto = len(px[0]), len(px)
    for y in range(int(cy - r * 1.25), int(cy + r * 1.2) + 1):
        for x in range(int(cx - r * 1.2), int(cx + r * 1.2) + 1):
            nx, ny = (x - cx) / r, -(y - cy) / r
            f = (nx * nx + ny * ny - 1) ** 3 - nx * nx * ny ** 3
            if f > 0:
                continue
            hondo = min(1.0, (-f * 5) ** 0.5)
            color = _mezcla((95, 0, 28), (232, 35, 85), hondo)
            color = _escala(color, 0.82 + 0.25 * max(0.0, -nx * 0.45 + ny * 0.4 + 0.3))
            brillo = max(0.0, 1 - math.hypot((nx + 0.5) * 1.1, (ny - 0.78) * 1.6) / 0.32)
            color = _mezcla(color, (255, 225, 235), brillo ** 1.3 * 0.85)
            if math.hypot(nx + 0.6, ny - 0.86) < 0.08:
                color = (255, 255, 255)
            if aparece >= 1:
                _pintar(px, x, y, color)
                continue
            h = _hash(x, y, semilla)
            s = min(1.0, max(0.0, (aparece - (h % 100) / 100 * 0.45) / 0.55))
            if s >= 1:
                _pintar(px, x, y, color)
            elif s > 0 and h % 3 == 0:
                s = 1 - (1 - s) ** 2
                ox, oy = (h >> 7) % ancho, (h >> 15) % alto
                _px_luz(px, int(ox + (x - ox) * s), int(oy + (y - oy) * s), _mezcla(ROSA_CLARO, color, s), 0.9)


def _px_petalos(px: Pixeles, t: float, cuantos: int) -> None:
    """Pétalos de rosa que caen girando (se ven más anchos o más delgados)."""
    ancho, alto = len(px[0]), len(px)
    for k in range(cuantos):
        h = _hash(k, 1402)
        y = int((h % alto) + t * (5 + h % 4)) % alto
        x = int((h >> 8) % ancho + math.sin(t * 1.3 + k) * 3) % ancho
        color = ((205, 20, 55), (235, 70, 110), (180, 10, 45))[h % 3]
        gira = abs(math.sin(t * 3 + k))
        _pintar(px, x, y, color)
        if gira > 0.4:
            _pintar(px, x + 1, y, _escala(color, 0.8))
        _pintar(px, x, y + 1, _escala(color, 0.7))


def _px_flecha(px: Pixeles, x0: float, y0: float, x1: float, y1: float, plumas: bool = True) -> None:
    """La flecha de Cupido: plumas rosas atrás, vara dorada y punta de plata."""
    largo = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / largo, (y1 - y0) / largo
    for k in range(int(largo)):
        _pintar(px, int(round(x0 + ux * k)), int(round(y0 + uy * k)), (230, 190, 90) if k % 4 else (200, 150, 60))
    for k in range(6 if plumas else 0):                    # las plumas
        for lado in (-1, 1):
            for p in range(3):
                x = x0 + ux * (k + p) - uy * lado * (3 - p * 0.8)
                y = y0 + uy * (k + p) + ux * lado * (3 - p * 0.8)
                _pintar(px, int(round(x)), int(round(y)), (255, 150, 190) if p else (220, 90, 140))
    for k in range(5):                                     # la punta
        for w in range(-(4 - k), 5 - k):
            x = x1 + ux * k - uy * w * 0.6
            y = y1 + uy * k + ux * w * 0.6
            _pintar(px, int(round(x)), int(round(y)), (235, 240, 250) if w <= 0 else (160, 170, 190))


def _px_rosas(px: Pixeles, t: float, piso: int) -> None:
    """Una fila de rosas rojas abajo: botón en espiral, hojas y tallo; se mecen."""
    ancho = len(px[0])
    for k, x0 in enumerate(range(4, ancho, 11)):
        h = _hash(k, 1302)
        mece = math.sin(t * 1.6 + k) * 1.2
        alto_tallo = 7 + h % 5
        cx, cy = x0 + (h % 4) + mece, piso - alto_tallo - 4
        for j in range(alto_tallo + 4):                    # tallo
            _pintar(px, int(round(x0 + (h % 4) + mece * (1 - j / (alto_tallo + 4)))), int(cy) + 3 + j, (40, 120, 50))
        for lado in (-1, 1):                               # hojas
            hy = int(cy) + 6 + (h >> 4) % 3 + (lado > 0)
            for d in range(4):
                _pintar(px, int(cx) + lado * (1 + d), hy - (d == 3), (60, 160, 70) if d < 2 else (35, 110, 45))
                if d < 3:
                    _pintar(px, int(cx) + lado * (1 + d), hy + 1, (30, 95, 40))
        r = 3.6 + (h % 3) * 0.4
        rojo = ((200, 15, 50), (225, 30, 80), (235, 60, 120))[(h >> 6) % 3]
        for y in range(int(cy - r) - 1, int(cy + r) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                dx, dy = x - cx, (y - cy) * 1.15
                d = math.hypot(dx, dy)
                if d > r:
                    continue
                espiral = 0.5 + 0.5 * math.sin(math.atan2(dy, dx) * 2 + d * 2.2 - t * 0.3)
                luz = 0.55 + 0.45 * espiral * (1 - 0.4 * d / r) + 0.15 * (dy < 0)
                _pintar(px, x, y, _escala(rojo, min(1.15, luz)))


def _px_corazoncitos(px: Pixeles, t: float, cx: float, cy: float, e: float) -> None:
    """El corazón revienta en corazoncitos que salen volando y caen."""
    for k in range(34):
        h = _hash(k, 1214)
        a = k / 34 * math.tau + (h % 10) / 15
        v = 22 + h % 18
        x = cx + math.cos(a) * v * (1 - math.exp(-e * 2.5)) * 1.3
        y = cy + math.sin(a) * v * (1 - math.exp(-e * 2.5)) + 9 * e * e
        vida = max(0.0, 1 - e / 2.4)
        color = CORAZONES[h % 4]
        for j, fila in enumerate(_CORAZONCITO):
            for i, ch in enumerate(fila):
                if ch == "#":
                    _px_luz(px, int(x) + i - 2, int(y) + j - 2, color, vida)


def cuadro_corazon(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: el corazón de cristal se arma, late, revienta y deja MAXIMODA."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    _px_cielo(px, (26, 3, 22), (80, 10, 48))
    _px_bokeh(px, t, ancho // 6)
    cx, cy = ancho / 2, alto * 0.95
    r = alto * 0.62
    revienta = 3.7
    if t < revienta:
        late = 1 + 0.07 * _latido(t) if t > 1.4 else 1.0
        if t > 1.4:
            _px_resplandor(px, cx, cy, r * 1.9 * late, (200, 20, 80), 0.35 + 0.35 * _latido(t))
        _px_corazon(px, cx, cy, r * late, min(1.0, t / 1.4), semilla=14)
    else:
        e = t - revienta
        if e < 0.3:
            _px_resplandor(px, cx, cy, r * 2.5, (255, 170, 210), 0.8 * (1 - e / 0.3))
        _px_corazoncitos(px, t, cx, cy, e)
        _px_petalos(px, t, int(min(1.0, e) * ancho // 3))
    _a_celdas(c, px, 0)
    if t >= revienta + 0.2:
        filas = filas_letrero()
        w = len(filas[0])
        x0, y0 = max(0, (ancho - w) // 2), max(2, alto // 2 - 5)
        e = t - revienta - 0.2
        _banda_oscura(c, y0 - 1, y0 + 9, min(0.5, e))
        _maximoda(c, x0, y0, _rosa_metal, (150, 40, 90), int(w * min(1.0, e / 0.8)), t, destellos=45)
        if e > 1.0:
            _cinta(c, y0 + 7, " ♥  F E L I Z   1 4   D E   F E B R E R O  ♥ ",
                   lambda f: (255, 255, 255), lambda f: _mezcla(ROJO_AMOR, ROSA, f))
    _texto(c, 1, 0, _faltan_para(hoy, 2, 14, "el 14 de febrero"), (200, 160, 185))
    _texto(c, ancho - 14, 0, "py corazon.py", (200, 160, 185))
    return c


def cuadro_letrero_san_valentin(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: el corazón atravesado por la flecha, pétalos, MAXIMODA y la cinta."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    _px_cielo(px, (26, 3, 22), (80, 10, 48))
    _px_bokeh(px, t + 7, ancho // 6)
    w = len(filas_letrero()[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(8, alto // 2 - 5)
    r = max(4.0, (2 * y0 - 3) / 2.3)
    cx, cy = ancho / 2, 1 + r * 1.2
    late = 1 + 0.06 * _latido(t)
    vuela = min(1.0, t / 0.6)                              # la flecha entra volando
    cola_x, cola_y = cx - r * 2.6, cy + r * 0.55
    punta_x = cola_x + (r * 5.2) * vuela
    punta_y = cola_y - (r * 1.1) * vuela
    _px_resplandor(px, cx, cy, r * 1.8, (200, 20, 80), 0.3 + 0.3 * _latido(t))
    _px_flecha(px, cola_x, cola_y, punta_x, punta_y)
    _px_corazon(px, cx, cy, r * late)
    if vuela >= 1:                                         # la punta asoma por delante
        _px_flecha(px, cx + r * 0.75, cy - r * 0.16, punta_x, punta_y, plumas=False)
    _px_rosas(px, t, len(px))
    _px_petalos(px, t, ancho // 3)
    _a_celdas(c, px, 0)
    _banda_oscura(c, y0 - 1, y0 + 15, 0.45)
    _maximoda(c, x0, y0, _rosa_metal, (150, 40, 90), int(w * min(1.0, max(0.0, t - 0.3) / 0.6)), t, destellos=45)
    if t > 0.9:
        _cinta(c, y0 + 7, " ♥  F E L I Z   1 4   D E   F E B R E R O  ♥ ",
               lambda f: (255, 255, 255), lambda f: _mezcla(ROJO_AMOR, ROSA, f))
    if t > 1.4:
        _teclear(c, x0, y0 + 9, t - 1.4, hoy, ROSA_CLARO, ROSA, (235, 220, 230), ((255, 255, 255), ROJO_AMOR), ROSA)
    _texto(c, 1, alto - 1, "// MAXIMODA_14_FEB", ROSA)
    return c


# ───────────────────────────────────────────────────────── Día de las Madres

# Del 5 al 10 de mayo: amanece sobre unas lomas, crece un jardín de rosas de
# colores, un colibrí va de flor en flor, vuelan mariposas y caen pétalos;
# MAXIMODA en rosa y lila. Luego una tarjeta color crema con orilla de encaje,
# ramitos de rosas en las esquinas, un moño arriba y la cinta FELIZ DÍA MAMÁ.
ROSA_MAMA: Color = (235, 95, 155)
LILA: Color = (165, 115, 225)
CREMA: Color = (252, 244, 238)
TINTA: Color = (70, 55, 80)
PALETA_ROSAS: tuple[tuple[Color, Color, Color, Color], ...] = (
    ((255, 175, 205), (235, 95, 155), (150, 30, 85), (255, 220, 120)),     # rosa
    ((255, 110, 110), (215, 35, 55), (120, 10, 30), (255, 210, 90)),       # roja
    ((215, 180, 255), (165, 115, 225), (90, 50, 150), (255, 230, 140)),    # lila
    ((255, 250, 245), (235, 225, 225), (170, 150, 160), (255, 200, 60)),   # blanca
    ((255, 225, 140), (245, 185, 40), (170, 110, 10), (200, 90, 20)),      # amarilla
)


_ORDEN_ROSAS = (0, 1, 2, 0, 3, 2, 1, 0, 4, 2)               # más rosas, rojas y lilas


def _px_jardin(px: Pixeles, t: float, piso0: int, retraso: float = 1.2) -> list[tuple[float, float]]:
    """Pasto y rosas de colores de la fila de pixeles `piso0` para abajo; crecen
    y se abren. Devuelve dónde quedó cada flor (para el colibrí)."""
    alto, ancho = len(px), len(px[0])
    for y in range(piso0, alto):                           # el pasto, con briznas
        for x in range(ancho):
            verde = _mezcla((110, 185, 85), (38, 100, 45), (y - piso0) / max(1, alto - piso0))
            if _hash(x, y, 77) % 9 == 0:
                verde = _escala(verde, 1.18)
            px[y][x] = verde
    flores: list[tuple[float, float]] = []
    n = max(5, ancho // 9)
    for k in range(n):
        h = _hash(k, 105)
        x = (k + 0.5) * ancho / n + (h % 5) - 2
        radio = min(3.5 + (h >> 3) % 3, (alto - piso0) * 0.35)
        crece = min(1.0, max(0.0, (t - (h % 100) / 100 * retraso) / 1.4))
        if crece <= 0:
            continue
        base = alto - 2 - (h >> 7) % 4
        meneo = math.sin(t * 1.3 + k) * 0.8
        _planta(px, x, base, radio * (0.4 + 0.6 * crece), _ORDEN_ROSAS[(h >> 11) % len(_ORDEN_ROSAS)],
                min(1.0, crece * 1.3 - 0.2), k, meneo, PALETA_ROSAS)
        flores.append((x + meneo, base - max(1, int(radio * (0.4 + 0.6 * crece) * 1.9))))
    return flores


def _jardin(c: Cuadro, t: float, fila0: int, retraso: float = 1.2) -> None:
    """El jardín en celdas, de `fila0` para abajo."""
    px = _lienzo(len(c[0]), len(c))
    _px_jardin(px, t, 2 * fila0, retraso)
    _a_celdas(c, px, fila0)


def _px_lomas(px: Pixeles, base: float, amplitud: float, onda: float, fase: float, color: Color) -> None:
    ancho, alto = len(px[0]), len(px)
    for x in range(ancho):
        cima = base - amplitud * (0.6 * math.sin(x / onda + fase) + 0.4 * math.sin(x / (onda * 0.43) + fase * 2))
        for y in range(max(0, int(cima)), alto):
            px[y][x] = _mezcla(_escala(color, 1.12), color, min(1.0, (y - cima) / 6))   # la cresta, más clara


def _px_sol(px: Pixeles, cx: float, cy: float, r: float, t: float) -> None:
    _px_resplandor(px, cx, cy, r * 4, (255, 210, 150), 0.6)
    for k in range(12):                                    # rayos que giran despacio
        a = k / 12 * math.tau + t * 0.15
        for d in range(int(r * 1.4), int(r * 2.6)):
            _px_luz(px, int(cx + math.cos(a) * d), int(cy + math.sin(a) * d * 0.9), (255, 235, 170),
                    0.35 * (1 - (d - r * 1.4) / (r * 1.2)))
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            d = math.hypot(x - cx, y - cy) / r
            if d <= 1:
                _pintar(px, x, y, _mezcla((255, 250, 215), (255, 200, 110), d ** 2))


def _px_mariposa(px: Pixeles, x: float, y: float, t: float, color: Color, fase: int) -> None:
    """Mariposa vista de frente: las alas se abren y se cierran."""
    abre = abs(math.sin(t * 9 + fase))
    ix, iy = int(x), int(y)
    for lado in (-1, 1):
        for dx in range(1, 1 + max(1, round(3 * abre))):
            for dy in (-2, -1, 0):                         # ala de arriba, grande
                if not (dx == 3 and dy == -2):
                    _pintar(px, ix + lado * dx, iy + dy, color if dy > -2 or dx < 3 else _escala(color, 0.7))
            if dx <= 2:                                    # ala de abajo, chica
                _pintar(px, ix + lado * dx, iy + 1, _escala(color, 0.75))
        if abre > 0.5:
            _pintar(px, ix + lado * 2, iy - 1, (255, 245, 200))    # la manchita del ala
    for dy in range(-2, 2):
        _pintar(px, ix, iy + dy, (50, 35, 45))
    _pintar(px, ix - 1, iy - 3, (50, 35, 45))
    _pintar(px, ix + 1, iy - 3, (50, 35, 45))


def _px_colibri(px: Pixeles, x: float, y: float, t: float, mira: int = 1) -> None:
    """Colibrí de perfil: lomo verde tornasol, garganta roja, pico largo y las
    alas tan rápidas que se ven borrosas."""
    ix, iy = int(round(x)), int(round(y))
    verde, verde_osc, garganta = (40, 190, 120), (20, 120, 80), (225, 30, 70)
    for dx in range(-3, 3):                                # cuerpo
        for dy in (0, 1):
            _pintar(px, ix + mira * dx, iy + dy, verde if dy == 0 else (215, 230, 215))
    _pintar(px, ix + mira * -2, iy, verde_osc)
    for dx in range(-6, -3):                               # cola
        _pintar(px, ix + mira * dx, iy + (1 if dx < -4 else 0), verde_osc)
    _pintar(px, ix + mira * -6, iy + 2, verde_osc)
    for dy in (-1, 0):                                     # cabeza
        for dx in (3, 4):
            _pintar(px, ix + mira * dx, iy + dy, verde)
    _pintar(px, ix + mira * 4, iy - 1, (20, 20, 25))       # el ojo
    _pintar(px, ix + mira * 3, iy + 1, garganta)
    _pintar(px, ix + mira * 4, iy + 1, garganta)
    _pintar(px, ix + mira * 2, iy + 1, _escala(garganta, 0.8))
    for dx in range(5, 10):                                # pico
        _pintar(px, ix + mira * dx, iy, (45, 40, 40))
    arriba = int(t * 40) % 2                               # alas: arriba o abajo, borrosas
    for k in range(4):
        for w in range(3 - k // 2):
            wy = iy - 1 - k if arriba else iy + 2 + k
            _px_luz(px, ix + mira * (-1 + w - k // 2), wy, (210, 240, 230), 0.75 - k * 0.12)


def _px_corazoncito(px: Pixeles, x: int, y: int, color: Color, f: float) -> None:
    for j, fila in enumerate(_CORAZONCITO):
        for i, ch in enumerate(fila):
            if ch == "#":
                _px_luz(px, x + i - 2, y + j - 2, color, f)


def _px_boton_rosa(px: Pixeles, cx: float, cy: float, r: float, color: Color, t: float = 0.0) -> None:
    """Una rosa vista desde arriba: pétalos en espiral con luz y sombra."""
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            dx, dy = x - cx, (y - cy) * 1.15
            d = math.hypot(dx, dy)
            if d > r:
                continue
            espiral = 0.5 + 0.5 * math.sin(math.atan2(dy, dx) * 2 + d * 2.2 - t * 0.3)
            luz = 0.55 + 0.45 * espiral * (1 - 0.4 * d / r) + 0.15 * (dy < 0)
            _pintar(px, x, y, _escala(color, min(1.15, luz)))


def _px_ramito(px: Pixeles, cx: float, cy: float, t: float, hacia: int, semilla: int) -> None:
    """Ramito de esquina: hojas en abanico y tres rosas de distinto color."""
    for k in range(7):                                     # hojas
        a = math.radians(-90 + hacia * (15 + k * 22))
        for d in range(2, 10):
            w = math.sin(math.pi * d / 10) * 1.6
            for s in range(-int(w), int(w) + 1):
                x = cx + math.cos(a) * d - math.sin(a) * s
                y = cy + math.sin(a) * d * 0.8 + math.cos(a) * s * 0.8
                _pintar(px, int(x), int(y), (85, 160, 80) if s == 0 else (55, 125, 60))
    for k, (dx, dy, r) in enumerate(((0, 0, 4.2), (hacia * 6, -2, 3.2), (hacia * 2, 5, 3.0))):
        color = PALETA_ROSAS[(semilla + k) % 3][1]
        _px_boton_rosa(px, cx + dx, cy + dy, r, color, t + k)
    for k in range(3):                                     # florecitas blancas de relleno
        h = _hash(k, semilla, 9)
        _pintar(px, int(cx + hacia * (7 + h % 4)), int(cy + 3 + (h >> 4) % 4), (255, 250, 240))


def _px_encaje(px: Pixeles, color: Color) -> None:
    """Orilla de encaje: festones (medios círculos) con agujeritos, alrededor."""
    alto, ancho = len(px), len(px[0])
    for x in range(ancho):
        f = x % 8
        for y in range(4):
            dentro = math.hypot(f - 3.5, y) <= 3.8
            if dentro:
                hoyo = y == 1 and f in (2, 5)
                c = _escala(color, 0.9) if hoyo else color
                _pintar(px, x, y, c)
                _pintar(px, x, alto - 1 - y, c)
    for y in range(alto):
        f = y % 8
        for x in range(3):
            if math.hypot(x, f - 3.5) <= 3.6:
                _pintar(px, x, y, color)
                _pintar(px, ancho - 1 - x, y, color)


def _px_mono(px: Pixeles, cx: float, cy: float, t: float) -> None:
    """Un moño de listón rosa con sus puntas."""
    liston, sombra = (240, 110, 165), (190, 60, 120)
    for lado in (-1, 1):
        for d in range(1, 9):                              # las orejas del moño
            w = int(3 * math.sin(math.pi * d / 9) + 1)
            for s in range(-w, w + 1):
                _pintar(px, int(cx + lado * d), int(cy + s), sombra if abs(s) == w or d == 8 else liston)
        for d in range(1, 8):                              # las puntas que cuelgan y ondean
            x = cx + lado * (1 + d * 0.6)
            y = cy + 2 + d + math.sin(t * 3 + d * 0.8) * 0.6
            _pintar(px, int(x), int(y), liston)
            _pintar(px, int(x) + lado, int(y), sombra)
    for s in range(-2, 3):                                 # el nudo
        _pintar(px, int(cx), int(cy + s), sombra)
        _pintar(px, int(cx) + 1, int(cy + s), liston)
    _pintar(px, int(cx - 5), int(cy - 1), (255, 200, 225))


def _rosa_lila(w: int) -> Callable[[int, int], Color]:
    def color(i: int, j: int) -> Color:
        base = _mezcla(ROSA_MAMA, LILA, i / max(1, w))
        return _mezcla(base, (255, 255, 255), 0.22) if j <= 1 else _escala(base, 1 - 0.06 * (j - 2))
    return color


def cuadro_jardin_mama(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """La escena: amanece, crecen las rosas, llega el colibrí, mariposas y MAXIMODA."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    alto_px = len(px)
    amanece = min(1.0, t / 3)
    _px_cielo(px, _mezcla((70, 90, 170), (120, 165, 230), amanece), _mezcla((255, 150, 140), (255, 215, 200), amanece))
    _px_sol(px, ancho * 0.8, alto_px * (0.62 - 0.38 * amanece), 4.5, t)
    piso = max(alto_px // 2, alto_px - 24)
    _px_lomas(px, piso - 9, 5, 13, 1.0, (135, 160, 200))                  # lejos, azuladas
    _px_lomas(px, piso - 3, 3, 9, 2.5, (100, 160, 95))
    flores = _px_jardin(px, t, piso)
    for k in range(4):                                     # mariposas
        h = _hash(k, 510)
        x = (h % ancho + t * (6 + k * 2)) % (ancho + 8) - 4
        y = 8 + (h >> 5) % max(1, piso - 14) + math.sin(t * 2.2 + k) * 3
        _px_mariposa(px, x, y, t, (LILA, (255, 190, 60), ROSA_MAMA, (120, 180, 255))[k], k)
    if flores:                                             # el colibrí va de flor en flor
        paso = int(t / 1.6)
        medio = flores[1:-1] or flores                     # lejos de las orillas
        de, a = medio[(paso * 3) % len(medio)], medio[(paso * 3 + 3) % len(medio)]
        s = min(1.0, (t % 1.6) / 0.7)
        s = s * s * (3 - 2 * s)
        x = de[0] + (a[0] - de[0]) * s - 11
        y = de[1] + (a[1] - de[1]) * s - 2 - math.sin(math.pi * s) * 8 + math.sin(t * 7) * 0.6
        _px_colibri(px, x, y, t, 1)
    for k in range(ancho // 4):                            # pétalos que caen
        h = _hash(k, 55)
        y = int((h % alto_px) + t * (4 + h % 4)) % piso
        x = int((h >> 8) % ancho + math.sin(t + k) * 3) % ancho
        _pintar(px, x, y, PALETA_ROSAS[h % 3][1])
        if h % 2:
            _pintar(px, x + 1, y, PALETA_ROSAS[h % 3][0])
    _a_celdas(c, px, 0)
    if t >= 3.2:
        filas = filas_letrero()
        w = len(filas[0])
        x0, y0 = max(0, (ancho - w) // 2), max(1, piso // 2 - 10)
        hasta = int(w * min(1.0, (t - 3.2) / 0.9))
        _maximoda(c, x0, y0, _rosa_lila(w), (120, 60, 110), hasta, t, destellos=55)
        if t > 4.3:
            _cinta(c, y0 + 7, "  F E L I Z   D Í A   D E   L A S   M A D R E S  ",
                   lambda f: (255, 255, 255), lambda f: _mezcla(ROSA_MAMA, LILA, f))
    _texto(c, 1, 0, _faltan_para(hoy, 5, 10, "el 10 de mayo"), (40, 45, 80))
    _texto(c, ancho - 12, 0, "py mama.py", (40, 45, 80))
    return c


def cuadro_letrero_madres(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """El letrero: tarjeta color crema con encaje, ramitos en las esquinas, un
    moño, MAXIMODA en rosa y lila, la dedicatoria y la cinta FELIZ DÍA MAMÁ."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    px = _lienzo(ancho, alto)
    alto_px = len(px)
    w = len(filas_letrero()[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(5, alto // 2 - 6)
    piso = 2 * (y0 + 15)
    hay_jardin = alto_px - piso >= 8
    for y in range(alto_px):                               # el papel crema
        for x in range(ancho):
            px[y][x] = CREMA
    for k in range(ancho // 7):                            # corazoncitos que suben
        h = _hash(k, 1005)
        y = int((h % alto_px) - t * (3 + h % 3)) % alto_px
        _px_corazoncito(px, (h >> 9) % ancho, y, PALETA_ROSAS[h % 3][1], 0.2)
    if hay_jardin:
        _px_jardin(px, t + 3, piso, retraso=0.0)
    _px_encaje(px, (245, 190, 215))
    _px_ramito(px, 7, 7, t, 1, 0)                          # esquinas de arriba
    _px_ramito(px, ancho - 8, 7, t, -1, 1)
    if not hay_jardin:
        _px_ramito(px, 7, alto_px - 8, t, 1, 2)
        _px_ramito(px, ancho - 8, alto_px - 8, t, -1, 0)
    _px_mono(px, ancho / 2, 6, t)
    if t < 2.5:                                            # el colibrí cruza la tarjeta
        s = t / 2.5
        _px_colibri(px, -10 + (ancho + 20) * s, 2 * y0 - 8 + math.sin(t * 6) * 3, t, 1)
    _a_celdas(c, px, 0)
    dedicatoria = "con todo el cariño, para todas las mamás"
    n = int(t * 40)
    _texto(c, (ancho - len(dedicatoria)) // 2, y0 - 2, dedicatoria[:n], (150, 100, 135))
    hasta = int(w * min(1.0, max(0.0, t - 0.4) / 0.6))
    _maximoda(c, x0, y0, _rosa_lila(w), (215, 175, 200), hasta, t, destellos=55)
    if t > 1.0:
        _cinta(c, y0 + 7, " ♥  F E L I Z   D Í A   M A M Á  ♥ ",
               lambda f: (255, 255, 255), lambda f: _mezcla(ROSA_MAMA, LILA, f))
    if t > 1.5:
        _teclear(c, x0, y0 + 9, t - 1.5, hoy, LILA, ROSA_MAMA, TINTA, ((255, 255, 255), ROSA_MAMA), ROSA_MAMA)
    _texto(c, 3, alto - 1, "// MAXIMODA_10_MAYO", (150, 60, 110))
    return c


def cuadro(t: float, ancho: int, alto: int, portada: bool | str, figura: list[Punto], hoy: date | None = None) -> Cuadro:
    """El cuadro que toca. En Navidad, el árbol y luego el letrero navideño; en
    Halloween, el rey calabaza y luego su letrero; el resto del año, cyberpunk.
    (`portada` acepta True/False por compatibilidad: True es Navidad.)"""
    portada = NAVIDAD if portada is True else NORMAL if portada is False else portada
    if portada == NAVIDAD:
        if t < T_ARBOL:
            return cuadro_arbol(t, ancho, alto, figura, datetime.now())
        return cuadro_letrero_navidad(t - T_ARBOL, ancho, alto, hoy)
    if portada == HALLOWEEN:
        if t < T_ARBOL:
            return cuadro_rey_calabaza(t, ancho, alto, figura, hoy)
        return cuadro_letrero_halloween(t - T_ARBOL, ancho, alto, hoy)
    if portada == MUERTOS:
        if t < T_ARBOL:
            return cuadro_cempasuchil(t, ancho, alto, hoy)
        return cuadro_letrero_muertos(t - T_ARBOL, ancho, alto, hoy)
    if portada == ANIO_NUEVO:
        if t < T_ARBOL:
            return cuadro_cuenta_regresiva(t, ancho, alto, hoy)
        return cuadro_letrero_anio_nuevo(t - T_ARBOL, ancho, alto, hoy)
    if portada == INDEPENDENCIA:
        if t < T_ARBOL:
            return cuadro_grito(t, ancho, alto, hoy)
        return cuadro_letrero_independencia(t - T_ARBOL, ancho, alto, hoy)
    if portada == SAN_VALENTIN:
        if t < T_ARBOL:
            return cuadro_corazon(t, ancho, alto, hoy)
        return cuadro_letrero_san_valentin(t - T_ARBOL, ancho, alto, hoy)
    if portada == MADRES:
        if t < T_ARBOL:
            return cuadro_jardin_mama(t, ancho, alto, hoy)
        return cuadro_letrero_madres(t - T_ARBOL, ancho, alto, hoy)
    if portada == CLASES:
        if t < T_ARBOL:
            return cuadro_pizarron(t, ancho, alto, hoy)
        return cuadro_letrero_clases(t - T_ARBOL, ancho, alto, hoy)
    return cuadro_hacker(t, ancho, alto, hoy)


# ───────────────────────────────────────────────────────────── a la consola

def a_ansi(c: Cuadro) -> str:
    """Un cuadro en texto con color de 24 bits; solo cambia el color cuando hace falta."""
    partes: list[str] = []
    fondos: dict[tuple[int, int], Color] = getattr(c, "fondo", {})
    for y, fila in enumerate(c):
        actual: Color | None = None
        actual_fondo: Color | None = None
        for x, (ch, color) in enumerate(fila):
            f = fondos.get((x, y))
            if f != actual_fondo:
                partes.append(f"\x1b[48;2;{f[0]};{f[1]};{f[2]}m" if f else "\x1b[49m")
                actual_fondo = f
            if ch != " " and color != actual:
                partes.append(f"\x1b[38;2;{color[0]};{color[1]};{color[2]}m")
                actual = color
            partes.append(ch)
        if actual_fondo:
            partes.append("\x1b[49m")
        if y < len(c) - 1:
            partes.append("\n")
    return "".join(partes)


def _activar_colores() -> bool:
    """En Windows 10+ la consola entiende colores ANSI si se le pide."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        k = ctypes.windll.kernel32  # type: ignore[attr-defined]
        h = k.GetStdHandle(-11)
        modo = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(modo)):
            return False
        return bool(k.SetConsoleMode(h, modo.value | 0x0004))
    except Exception:  # noqa: BLE001
        return False


def _tecla() -> bool:
    if os.name != "nt":
        return False
    try:
        import msvcrt

        if msvcrt.kbhit():
            msvcrt.getwch()
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def animar(segundos: float, hoy: date | None = None) -> None:
    hoy = hoy or date.today()
    tam = os.get_terminal_size()
    if tam.columns < 60 or tam.lines < 20:
        return                                            # ventana muy chica: mejor nada
    portada = portada_de(hoy)
    ancho = max(40, min(tam.columns - 1, 160 if portada in (HALLOWEEN, MUERTOS) else 110))   # panorámicas
    alto = max(20, min(tam.lines - 1, 42))
    figura = armar_arbol() if portada == NAVIDAD else armar_espantapajaros() if portada == HALLOWEEN else []
    if portada != NORMAL:
        segundos = T_ARBOL + 4.8                          # la escena y luego su letrero
    out = sys.stdout
    out.write("\x1b[?25l\x1b[2J")
    try:
        inicio = time.monotonic()
        while (t := time.monotonic() - inicio) < segundos:
            out.write("\x1b[H" + a_ansi(cuadro(t, ancho, alto, portada, figura, hoy)) + "\x1b[0m")
            out.flush()
            if _tecla():
                break
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - inicio - t)))
    finally:
        out.write("\x1b[0m\x1b[2J\x1b[H\x1b[?25h")
        out.flush()


# ──────────────────────────────────────────── acompañar un comando largo

#: Lo que escribe PyInstaller ("1066 INFO: ...") y otros ruidos que no son un paso.
_RUIDO = re.compile(r"^\s*(\d+ (INFO|DEBUG|WARNING|ERROR)\b|\[|\'|\]|C:\\|\s*$)")
SEGUNDOS_POR_VUELTA = T_ARBOL + 4.8
FPS_ACOMPANANDO = 12      # más lento que la portada sola: el build necesita el procesador
COLA_SI_FALLA = 40        # renglones del log que se enseñan si algo sale mal


def paso_de_log(texto: str) -> tuple[str, str]:
    """(el último paso que anunció el actualizador, el último renglón cualquiera).

    Los pasos son lo que anuncia `scripts/actualizar.py`, que siempre terminan en
    "..." ("Build del kiosko...", "Aplicando migraciones..."); el ruido de
    PyInstaller o un aviso de una librería no cuentan como paso."""
    paso = ultima = ""
    for renglon in texto.splitlines():
        r = renglon.strip()
        if not r:
            continue
        ultima = r
        if not _RUIDO.match(renglon) and r.endswith(("...", "…")):
            paso = r
    return paso, ultima


#: Las etapas de una actualización, como se ven en el panel de abajo. Cada una
#: empieza cuando aparece en el log alguno de sus marcadores (lo que escriben
#: `actualizar.py`, el build y PyInstaller) y trae lo que suele tardar en la PC
#: de la tienda, para que la barra avance también dentro de una etapa larga.
ETAPAS: tuple[tuple[str, tuple[str, ...], float], ...] = (
    ("Preparar", ("Build del kiosko",), 45),
    ("Construir", ("INFO: PyInstaller",), 150),
    ("Empaquetar", ("Building PYZ", "Building EXE", "Building COLLECT"), 60),
    ("Comprimir", ("Build complete",), 25),
    ("Respaldo", ("Respaldando la base",), 20),
    ("Migrar", ("Aplicando migraciones",), 20),
    ("Publicar", ("Publicando a los kioskos",), 30),
)
ALTO_PANEL = 5
FONDO_PANEL: Color = (14, 16, 26)
ACENTO: dict[str, Color] = {NAVIDAD: (235, 70, 80), HALLOWEEN: (255, 140, 30), MUERTOS: (255, 160, 20),
                            CLASES: (255, 195, 40), ANIO_NUEVO: (255, 200, 60), INDEPENDENCIA: (0, 170, 85),
                            SAN_VALENTIN: (255, 90, 150), MADRES: (225, 120, 190), NORMAL: (0, 225, 255)}


def etapa_de(texto: str, actual: int = -1) -> int:
    """La etapa más avanzada que ya apareció en `texto` (nunca se regresa)."""
    for i in range(len(ETAPAS) - 1, actual, -1):
        if any(m in texto for m in ETAPAS[i][1]):
            return i
    return actual


def porcentaje(etapa: int, en_etapa: float, terminado: bool = False) -> float:
    """De 0 a 1. Las etapas que ya pasaron cuentan completas (aunque se hayan
    saltado, como migrar cuando no hay migraciones); la actual avanza con el
    tiempo hasta el 90 % de lo que suele tardar, para no prometer de más."""
    if terminado:
        return 1.0
    total = sum(e[2] for e in ETAPAS)
    hecho = sum(e[2] for e in ETAPAS[:max(0, etapa)])
    if etapa >= 0:
        esperado = ETAPAS[etapa][2]
        hecho += esperado * min(0.9, en_etapa / esperado)
    return max(0.0, min(1.0, hecho / total))


def panel_avance(ancho: int, etapa: int, avance: float, segundos: float, ultima: str, t: float,
                 acento: Color = (0, 225, 255)) -> Cuadro:
    """El panel de abajo: las etapas (hechas, la actual y las que faltan), una
    barra con su porcentaje y el último renglón del log."""
    c = _nuevo(ancho, ALTO_PANEL)
    borde, tenue, hecho_c, apagado = _escala(acento, 0.75), (120, 125, 140), (90, 220, 120), (75, 80, 95)
    for y in range(ALTO_PANEL):
        for x in range(ancho):
            c.fondo[(x, y)] = FONDO_PANEL
    reloj = f" {int(segundos) // 60:02d}:{int(segundos) % 60:02d} "
    _texto(c, 0, 0, "╭" + "─" * (ancho - 2) + "╮", borde)
    _texto(c, 2, 0, " ACTUALIZANDO MAXIMODA ", acento)
    _texto(c, ancho - len(reloj) - 2, 0, reloj, (235, 235, 240))
    for y in (1, 2, 3):
        _poner(c, 0, y, ("│", borde))
        _poner(c, ancho - 1, y, ("│", borde))
    _texto(c, 0, 4, "╰" + "─" * (ancho - 2) + "╯", borde)
    ayuda = " una tecla: ver el texto "
    _texto(c, ancho - len(ayuda) - 2, 4, ayuda, tenue)

    # Las etapas: ✓ hechas, ▶ la actual (parpadea suave), · las que faltan.
    x = 2
    for i, (nombre, _, _) in enumerate(ETAPAS):
        if i < etapa:
            marca, color = "✓", hecho_c
        elif i == etapa:
            marca, color = "▶", _mezcla(acento, (255, 255, 255), 0.25 + 0.25 * math.sin(t * 5))
        else:
            marca, color = "·", apagado
        pieza = f"{marca} {nombre}"
        if x + len(pieza) > ancho - 3:
            break
        _texto(c, x, 1, pieza, color)
        x += len(pieza) + 3

    # La barra, con brillo que corre y el porcentaje.
    cuenta = f" {int(avance * 100):3d}%  paso {max(1, etapa + 1)} de {len(ETAPAS)}"
    largo = max(10, ancho - 4 - len(cuenta))
    lleno = avance * largo
    for i in range(largo):
        if i < int(lleno):
            brillo = 0.75 + 0.25 * math.sin(i * 0.35 - t * 6)
            _poner(c, 2 + i, 2, ("█", _escala(_mezcla(_escala(acento, 0.7), acento, i / largo), brillo)))
        elif i == int(lleno):
            parcial = " ▏▎▍▌▋▊▉"[int((lleno - int(lleno)) * 8)]
            _poner(c, 2 + i, 2, (parcial if parcial != " " else "░", acento))
        else:
            _poner(c, 2 + i, 2, ("░", (45, 50, 65)))
    _texto(c, 2 + largo, 2, cuenta, (235, 235, 240))
    _texto(c, 2, 3, ("> " + ultima)[: ancho - 4], tenue)
    return c


def _apilar(arriba: Cuadro, abajo: Cuadro) -> Cuadro:
    """Un cuadro debajo de otro (con sus fondos)."""
    c = Lienzo([list(f) for f in arriba] + [list(f) for f in abajo])
    c.fondo = dict(getattr(arriba, "fondo", {}))
    for (x, y), color in getattr(abajo, "fondo", {}).items():
        c.fondo[(x, y + len(arriba))] = color
    return c


def _tamano(ruta: Path) -> int:
    try:
        return ruta.stat().st_size
    except OSError:
        return 0


def _cola(texto: str, n: int) -> str:
    return "\n".join(texto.splitlines()[-n:])


def acompanar(cmd: list[str], log: Path, hoy: date | None = None) -> int:
    """Corre `cmd` con su texto a `log` y la portada encima; devuelve su código.

    Lo primero es arrancar el comando: la portada va después y cualquier falla
    suya solo cambia a enseñar el texto, nunca detiene ni cambia el comando."""
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        salida = open(log, "w", encoding="utf-8", errors="replace")
    except OSError:
        salida = None
    try:
        proc = subprocess.Popen(cmd, stdout=salida, stderr=subprocess.STDOUT if salida else None,
                                stdin=subprocess.DEVNULL, env=env)
    except Exception as exc:  # noqa: BLE001
        print(f"*** No se pudo correr {cmd[0] if cmd else '(nada)'}: {exc}")
        if salida:
            salida.close()
        return 1
    # Desde aquí el comando ya corre: pase lo que pase con la portada (una
    # excepción, Ctrl+C), no se sale sin esperarlo, y sale su código. Si no,
    # abrir_pos.bat abriría el POS con el build a medias.
    try:
        if salida is not None:                          # sin log: el texto ya va a la pantalla
            _mirar(proc, log, salida, hoy)
    except BaseException:  # noqa: BLE001
        pass
    finally:
        if salida is not None:
            try:
                salida.close()
            except Exception:  # noqa: BLE001
                pass
    while True:
        try:
            return proc.wait()
        except KeyboardInterrupt:                       # el comando también lo recibió; que él decida
            continue


def _mirar(proc: subprocess.Popen, log: Path, salida, hoy: date | None) -> None:
    """La portada (o el texto en vivo) mientras corre `proc`; al final, el resumen."""
    out = sys.stdout
    leido = 0
    texto = ""
    import codecs

    decodificar = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def leer() -> str:
        nonlocal leido, texto
        try:
            with open(log, "rb") as f:
                f.seek(leido)
                crudo = f.read()
        except OSError:
            return ""
        leido += len(crudo)
        nuevo = decodificar.decode(crudo)
        texto += nuevo
        return nuevo

    con_arte = not os.environ.get("POS_SIN_ANIMACION") and out.isatty() and _activar_colores()
    inicio = time.monotonic()
    if con_arte:
        try:
            hoy = hoy or date.today()
            portada = portada_de(hoy)
            figura = armar_arbol() if portada == NAVIDAD else armar_espantapajaros() if portada == HALLOWEEN else []
            out.write("\x1b[?25l\x1b[2J")
            etapa, desde, ultima = -1, time.monotonic(), ""
            while proc.poll() is None:
                t = time.monotonic() - inicio
                tam = os.get_terminal_size()
                if tam.columns < 60 or tam.lines < 20 + ALTO_PANEL + 1:
                    break
                ancho = max(40, min(tam.columns - 1, 160 if portada in (HALLOWEEN, MUERTOS) else 110))
                alto = max(20, min(tam.lines - 1, 42 + ALTO_PANEL) - ALTO_PANEL)
                nuevo_ = leer()
                if nuevo_:
                    antes = etapa
                    etapa = etapa_de(texto[-(len(nuevo_) + 200):], etapa)
                    if etapa != antes:
                        desde = time.monotonic()
                    _, ultima = paso_de_log(texto[-4000:])
                panel = panel_avance(ancho, etapa, porcentaje(etapa, time.monotonic() - desde), t,
                                     ultima, t, ACENTO.get(portada, ACENTO[NORMAL]))
                arte = cuadro(t % SEGUNDOS_POR_VUELTA, ancho, alto, portada, figura, hoy)
                out.write("\x1b[H" + a_ansi(_apilar(arte, panel)) + "\x1b[0m")
                out.flush()
                if _tecla():
                    break
                time.sleep(max(0.0, 1 / FPS_ACOMPANANDO - (time.monotonic() - inicio - t)))
        except KeyboardInterrupt:
            pass
        except Exception:  # noqa: BLE001 — si la portada truena, se ve el texto y ya
            pass
        finally:
            try:
                out.write("\x1b[0m\x1b[2J\x1b[H\x1b[?25h")
                out.flush()
            except Exception:  # noqa: BLE001
                pass
        if proc.poll() is None:                         # se pidió el texto: lo que va y lo que siga
            out.write(_cola(texto, COLA_SI_FALLA) + "\n")
        else:                                           # terminó con la portada: abajo va el resumen
            proc.wait()
            leer()

    # Sin portada (o ya sin ella): el texto en vivo, como antes.
    while proc.returncode is None or leido < _tamano(log):
        try:
            nuevo = leer()
            if nuevo:
                out.write(nuevo)
                out.flush()
            elif proc.poll() is not None:
                break
            else:
                time.sleep(0.2)
        except KeyboardInterrupt:
            continue
    codigo = proc.wait()
    if con_arte and texto:
        paso, _ = paso_de_log(texto)
        if codigo != 0:
            out.write(f"\n*** Algo salió mal. Lo último que dijo (todo está en {log}):\n\n")
            out.write(_cola(texto, COLA_SI_FALLA) + "\n\n")
        else:
            finales = [r for r in texto.splitlines()[-200:] if r.strip() and not _RUIDO.match(r)]
            out.write("\n" + "\n".join("   " + r for r in finales[-6:]) + "\n")
            out.write(f"   (el detalle quedó en {log})\n\n")
        out.flush()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--mientras" in argv:
        # --mientras LOG -- comando ...   (el código que sale es el del comando)
        i = argv.index("--mientras")
        resto = argv[i + 1:]
        if not resto:
            return 2
        log, cmd = Path(resto[0]), resto[1:]
        if cmd[:1] == ["--"]:
            cmd = cmd[1:]
        if not cmd:
            return 2
        return acompanar(cmd, log)
    p = argparse.ArgumentParser(description="Portada animada del actualizador (solo estética).")
    p.add_argument("--segundos", type=float, default=6.0)
    args = p.parse_args(argv)
    try:
        if os.environ.get("POS_SIN_ANIMACION") or not sys.stdout.isatty() or not _activar_colores():
            return 0
        animar(args.segundos)
    except Exception:  # noqa: BLE001 — una portada nunca detiene una actualización
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
