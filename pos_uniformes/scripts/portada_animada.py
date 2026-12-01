"""Portada animada en arte ASCII para la ventana de actualización.

    python scripts/portada_animada.py [--segundos 5]

La corren `abrir_pos.bat` (solo cuando hay algo que actualizar) y
`actualizar_pc_principal.bat`, antes de empezar. Es **solo estética**: no toca
git, la base ni los kioskos, y pase lo que pase sale con código 0 para que el
.bat siga igual que siempre. (Dany, 2026-12-01: «quiero algo así», un árbol de
Navidad en 3D hecho de letras que gira; luego, «que se vea más rollo hacker».)

- Verde de monitor viejo: lluvia de caracteres tipo Matrix, MAXIMODA que se
  descifra de entre los caracteres y unas líneas que se teclean solas.
- En temporada navideña (1 de diciembre al 6 de enero), antes sale el árbol a
  colores como en el video: se arma solo (ramas, guirnalda, esferas, luces y
  estrella), gira con luz de un lado, sobre un disco de nieve y bajo estrellas.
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
from datetime import date

Color = tuple[int, int, int]
Celda = tuple[str, Color]
Cuadro = list[list[Celda]]

VACIO: Celda = (" ", (0, 0, 0))
LETRAS = "MAXIMODA"                 # el nombre de la tienda
FPS = 25

# Paleta del árbol (a color, como en el video)
VERDE_OSCURO: Color = (8, 48, 22)
VERDE_CLARO: Color = (120, 205, 95)
ESCARCHA: Color = (225, 240, 225)
ORO: Color = (255, 196, 70)
ROJO: Color = (225, 35, 45)
PLATA: Color = (215, 222, 238)
SUELO: Color = (150, 160, 190)
ESTRELLAS: Color = (200, 210, 235)
TEXTO_HUD: Color = (125, 130, 145)
TIEMPO_HUD: Color = (235, 90, 110)
LUZ_CALIDA: Color = (255, 225, 150)
LUCES: tuple[Color, ...] = (LUZ_CALIDA, LUZ_CALIDA, (255, 90, 90), (120, 190, 255), (255, 150, 220), LUZ_CALIDA)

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
        color = (ROJO, ORO, PLATA, ROJO, ORO)[k % 5]
        puntos.append(Punto(x, h - 0.035, z, "@", color, "esfera", cuando("esfera", rnd.random()), *_normal(x, z, 0.2)))

    for i in range(170):                                  # luces
        h = rnd.uniform(0.03, 0.9)
        a = rnd.random() * math.tau
        r = radio(h) * 1.02
        x, z = r * math.cos(a), r * math.sin(a)
        puntos.append(Punto(x, h - 0.035, z, "*", LUCES[i % len(LUCES)], "luz", cuando("luz", i / 170), *_normal(x, z)))

    puntos.append(Punto(0.0, 0.96, 0.0, "*", ORO, "estrella", ARMADO["estrella"][0]))
    return puntos


def _nuevo(ancho: int, alto: int) -> Cuadro:
    return [[VACIO for _ in range(ancho)] for _ in range(alto)]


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


def cuadro_arbol(t: float, ancho: int, alto: int, puntos: list[Punto]) -> Cuadro:
    c = _nuevo(ancho, alto)
    _cielo(c, t)

    alto_arbol = alto - 7
    cx = ancho // 2
    arriba = 2
    esc_y = alto_arbol * 0.95
    esc_x = esc_y * 1.6                                   # las celdas son el doble de altas que anchas
    giro = 2.4 + t * 0.55
    cs, sn = math.cos(giro), math.sin(giro)

    # Suelo nevado: un disco de puntos, más claro al frente y al centro.
    suelo_y = arriba + esc_y + 0.3
    radio_suelo = esc_x * 1.05
    for y in range(int(suelo_y - 3), int(suelo_y + 4)):
        for x in range(int(cx - radio_suelo), int(cx + radio_suelo) + 1):
            dx = (x - cx) / radio_suelo
            dy = (y - suelo_y) / 3.0
            d = dx * dx + dy * dy
            if d > 1 or _hash(x, y, 5) % 3 == 0:
                continue
            luz = (1 - d) * (0.55 + 0.45 * max(0.0, dy + 0.4))
            _poner(c, x, y, (".:"[_hash(x, y) % 2] if luz < 0.5 else ":", _escala(SUELO, 0.3 + 0.7 * luz)))

    zbuf = [[-9.0] * ancho for _ in range(alto)]
    brillo_luz: list[tuple[int, int, Color]] = []
    luces_on = letras = 0
    for p in puntos:
        if t < p.aparece:
            continue
        x = p.x * cs + p.z * sn
        z = -p.x * sn + p.z * cs                          # z > 0: hacia quien mira
        sx = int(round(cx + x * esc_x))
        sy = int(round(arriba + (1.0 - p.y) * esc_y))
        adorno = 0.0 if p.tipo == "aguja" else 0.25     # los adornos van encima de las ramas
        if not (0 <= sy < alto and 0 <= sx < ancho) or z + adorno <= zbuf[sy][sx]:
            continue
        nx = p.nx * cs + p.nz * sn
        nz = -p.nx * sn + p.nz * cs
        difusa = max(0.0, nx * _LX + p.ny * _LY + nz * _LZ)
        fondo = 0.55 + 0.45 * (z + 1) / 2                 # lo de atrás, más oscuro
        nuevo = max(0.0, 1 - (t - p.aparece) / DESTELLO)  # al aparecer, un destello
        letra, color = p.letra, p.color

        if p.tipo == "aguja":
            luz = (0.42 + 0.58 * difusa) * fondo
            base = ESCARCHA if p.color == ESCARCHA else _mezcla(VERDE_OSCURO, VERDE_CLARO, luz)
            color = _mezcla(base, ESCARCHA, nuevo)
            letra = p.letra if luz > 0.45 else _RAMPA[max(1, min(len(_RAMPA) - 1, int(luz * 2.2 * len(_RAMPA))))]
            letras += 1
        elif p.tipo == "guirnalda":
            color = _mezcla(_escala(ORO, 0.35 + 0.65 * difusa * fondo + 0.2), (255, 255, 230), nuevo)
        elif p.tipo == "esfera":
            luz = 0.35 + 0.65 * difusa * fondo
            color = _mezcla(_escala(p.color, luz), (255, 255, 255), max(nuevo, difusa - 0.75))
            letra = "@" if z > -0.1 else "o"
        elif p.tipo == "luz":
            fase = math.sin(t * 5 + p.x * 40 + p.z * 30)
            if fase < -0.35:
                continue                                  # apagada en este instante
            luces_on += 1
            color = _escala(p.color, (0.65 + 0.35 * fase) * (0.6 + 0.4 * fondo))
            letra = "*" if fase > 0.4 else "o"
            if z > -0.3:
                brillo_luz.append((sx, sy, color))
        elif p.tipo == "estrella":
            continue                                      # se dibuja aparte
        zbuf[sy][sx] = z + adorno
        c[sy][sx] = (letra, color)

    # Cada luz tiñe un poco lo que tiene alrededor: el brillo cálido del video.
    for sx, sy, color in brillo_luz:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            x, y = sx + dx, sy + dy
            if 0 <= y < alto and 0 <= x < ancho and c[y][x][0] != " ":
                ch, actual = c[y][x]
                c[y][x] = (ch, _mezcla(actual, color, 0.35))

    if t >= ARMADO["estrella"][0]:
        sy = int(round(arriba + 0.065 * esc_y))
        b = 0.75 + 0.25 * math.sin(t * 4)
        rayos = ((0, 0, "*", 1.0), (-1, 0, "-", b), (1, 0, "-", b), (0, -1, "|", b), (0, 1, "|", b * 0.7),
                 (-2, 0, "-", b * 0.5), (2, 0, "-", b * 0.5), (-1, -1, "\\", b * 0.5), (1, -1, "/", b * 0.5))
        for dx, dy, ch, f in rayos:
            _poner(c, cx + dx, sy + dy, (ch, _escala((255, 230, 120), f)))

    # HUD como en el video.
    grados = math.degrees(giro) % 360
    _texto(c, ancho - 11, 0, f"t {t:05.2f}s", TIEMPO_HUD)
    base = alto - 4
    _texto(c, 1, base, "maximoda  -  uniformes  -  2026", TEXTO_HUD)
    _texto(c, 1, base + 1, f"rotacion {grados:6.1f}    luces {luces_on:3d}", TEXTO_HUD)
    _texto(c, 1, base + 2, f"letras {letras:,}", TEXTO_HUD)
    _texto(c, 1, base + 3, "py arbol_maximoda.py", TEXTO_HUD)
    fps = f"corriendo  -  {FPS} fps"
    _texto(c, ancho - len(fps) - 1, base + 3, fps, TEXTO_HUD)
    return c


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
FOSFORO: Color = (0, 255, 70)
FOSFORO_VIVO: Color = (150, 255, 170)
CABEZA: Color = (215, 255, 220)

# Cuándo pasa cada cosa (segundos desde que empieza su parte).
T_DESCIFRAR = 1.2       # antes, solo lluvia
T_TECLEAR = 3.0         # MAXIMODA ya descifrada; empiezan las líneas
T_ARBOL = 5.0           # en temporada, lo que dura el árbol antes del letrero


def _hash(*n: int) -> int:
    h = 2166136261
    for v in n:
        h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    return h


def _glifo(*n: int) -> str:
    return GLIFOS[_hash(*n) % len(GLIFOS)]


def _lluvia(c: Cuadro, t: float, fuerza: float = 1.0) -> None:
    """Lluvia de caracteres tipo Matrix: cada columna con su velocidad y su estela."""
    alto, ancho = len(c), len(c[0])
    for x in range(ancho):
        h = _hash(x, 99)
        if h % 5 == 0:
            continue                                      # columnas vacías, para que respire
        v = 7 + h % 14
        largo = 6 + (h >> 5) % 16
        cabeza = int((h % 97) + t * v) % (alto + largo)
        for k in range(largo):
            y = cabeza - k
            if not 0 <= y < alto:
                continue
            f = (1 - k / largo) * fuerza
            color = CABEZA if k == 0 and fuerza >= 1 else _escala(FOSFORO, 0.15 + 0.85 * f)
            c[y][x] = (_glifo(x, y, int(t * 12) + k), _escala(color, fuerza if k == 0 else 1.0))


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


def cuadro_hacker(t: float, ancho: int, alto: int, hoy: date | None = None) -> Cuadro:
    """Lluvia → MAXIMODA se descifra de entre los caracteres → líneas que se teclean."""
    hoy = hoy or date.today()
    c = _nuevo(ancho, alto)
    _lluvia(c, t, fuerza=1.0 if t < T_DESCIFRAR else 0.45)
    if t < T_DESCIFRAR:
        return c

    filas = filas_letrero()
    w = len(filas[0])
    x0 = max(0, (ancho - w) // 2)
    y0 = max(1, alto // 2 - 7)
    lineas = lineas_terminal(hoy)
    _limpiar(c, x0 - 3, y0 - 1, x0 + w + 3, y0 + 10 + len(lineas))

    avance = min(1.0, (t - T_DESCIFRAR) / (T_TECLEAR - T_DESCIFRAR - 0.3))
    glitch = int(t * 10) % 9 == 0 and t > T_TECLEAR       # de vez en cuando la imagen «salta»
    for j, fila in enumerate(filas):
        corrido = (1 if j % 2 else -1) if glitch and j in (1, 4) else 0
        for i, ch in enumerate(fila):
            if ch == " ":
                continue
            umbral = (_hash(i, j, 7) % 1000) / 1000
            if umbral < avance:
                celda = (ch, FOSFORO_VIVO if ch == "█" else _escala(FOSFORO, 0.6))
            else:
                celda = (_glifo(i, j, int(t * 20)), _escala(FOSFORO, 0.55))
            _poner(c, x0 + i + corrido, y0 + j, celda)

    sub = "[ S I S T E M A   D E   P U N T O   D E   V E N T A ]"
    if avance >= 1:
        _texto(c, (ancho - len(sub)) // 2, y0 + 7, sub, FOSFORO)

    if t >= T_TECLEAR:
        letras = int((t - T_TECLEAR) * 80)                # 80 letras por segundo
        y = y0 + 9
        for linea in lineas:
            if letras <= 0:
                break
            visible = linea[:letras]
            color = FOSFORO_VIVO if linea.startswith("[>]") else FOSFORO
            _texto(c, x0, y, visible, color)
            if letras < len(linea) or linea is lineas[-1]:
                if int(t * 3) % 2 == 0:                   # cursor que parpadea
                    _poner(c, x0 + len(visible), y, ("_", FOSFORO_VIVO))
            letras -= len(linea)
            y += 1
    return c


def cuadro(t: float, ancho: int, alto: int, navidad: bool, puntos: list[Punto], hoy: date | None = None) -> Cuadro:
    """El cuadro que toca: en temporada, primero el árbol en verde fósforo."""
    if navidad and t < T_ARBOL:
        return cuadro_arbol(t, ancho, alto, puntos)
    desfase = T_ARBOL - T_DESCIFRAR if navidad else 0.0  # tras el árbol, directo a descifrar
    return cuadro_hacker(t - desfase, ancho, alto, hoy)


# ───────────────────────────────────────────────────────────── a la consola

def a_ansi(c: Cuadro) -> str:
    """Un cuadro en texto con color de 24 bits; solo cambia el color cuando hace falta."""
    partes: list[str] = []
    for y, fila in enumerate(c):
        actual: Color | None = None
        for ch, color in fila:
            if ch != " " and color != actual:
                partes.append(f"\x1b[38;2;{color[0]};{color[1]};{color[2]}m")
                actual = color
            partes.append(ch)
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
        segundos += T_ARBOL - T_DESCIFRAR                 # el árbol va antes, sin recortar lo demás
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
