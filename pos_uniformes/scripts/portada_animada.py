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
- En temporada navideña (1 de diciembre al 6 de enero), en su lugar, el árbol a
  colores como en el video: se arma solo (ramas, guirnalda, esferas, luces y
  estrella), gira con luz de un lado, sobre un disco de nieve y bajo estrellas.
  Luego, un letrero navideño: MAXIMODA de bastón de dulce que cae letra por
  letra, guirnalda de luces, moño de FELIZ NAVIDAD y nieve. (Dany: «haz dos».)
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
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime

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

def es_temporada_navidena(hoy: date) -> bool:
    return hoy.month == 12 or (hoy.month == 1 and hoy.day <= 6)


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


def _fuegos(c: Cuadro, t: float) -> None:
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
        color = COLORES_FUEGOS[(h >> 3) % len(COLORES_FUEGOS)]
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


def cuadro(t: float, ancho: int, alto: int, navidad: bool, puntos: list[Punto], hoy: date | None = None) -> Cuadro:
    """El cuadro que toca: en diciembre, el árbol y luego el letrero navideño;
    el resto del año, el letrero cyberpunk."""
    if not navidad:
        return cuadro_hacker(t, ancho, alto, hoy)
    if t < T_ARBOL:
        return cuadro_arbol(t, ancho, alto, puntos, datetime.now())
    return cuadro_letrero_navidad(t - T_ARBOL, ancho, alto, hoy)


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
    ancho = max(40, min(tam.columns - 1, 110))
    alto = max(20, min(tam.lines - 1, 42))
    navidad = es_temporada_navidena(hoy)
    puntos = armar_arbol() if navidad else []
    if navidad:
        segundos = T_ARBOL + 4.8                          # árbol y luego el letrero navideño
    out = sys.stdout
    out.write("\x1b[?25l\x1b[2J")
    try:
        inicio = time.monotonic()
        while (t := time.monotonic() - inicio) < segundos:
            out.write("\x1b[H" + a_ansi(cuadro(t, ancho, alto, navidad, puntos, hoy)) + "\x1b[0m")
            out.flush()
            if _tecla():
                break
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - inicio - t)))
    finally:
        out.write("\x1b[0m\x1b[2J\x1b[H\x1b[?25h")
        out.flush()


def main(argv: list[str] | None = None) -> int:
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
