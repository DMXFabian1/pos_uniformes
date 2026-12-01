"""Portada animada en arte ASCII para la ventana de actualización.

    python scripts/portada_animada.py [--segundos 5]

La corren `abrir_pos.bat` (solo cuando hay algo que actualizar) y
`actualizar_pc_principal.bat`, antes de empezar. Es **solo estética**: no toca
git, la base ni los kioskos, y pase lo que pase sale con código 0 para que el
.bat siga igual que siempre. (Dany, 2026-12-01: «quiero algo así», un árbol de
Navidad en 3D hecho de letras que gira; luego, «que se vea más rollo hacker».)

- Verde de monitor viejo: lluvia de caracteres tipo Matrix, MAXIMODA que se
  descifra de entre los caracteres y unas líneas que se teclean solas.
- En temporada navideña (1 de diciembre al 6 de enero), antes sale un árbol
  hecho con las letras de MAXIMODA que gira, en el mismo verde.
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

# Paleta
VERDES: tuple[Color, ...] = ((24, 110, 48), (34, 139, 58), (46, 160, 72), (70, 180, 90), (18, 90, 40))
ORO: Color = (255, 200, 60)
ROJO: Color = (220, 40, 50)
PLATA: Color = (210, 215, 230)
SUELO: Color = (90, 100, 130)
TEXTO_HUD: Color = (40, 170, 70)
LUCES: tuple[Color, ...] = ((255, 80, 80), (255, 210, 80), (110, 200, 255), (255, 140, 220), (140, 255, 140))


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


def armar_arbol(semilla: int = 7) -> list[Punto]:
    """Nube de puntos de un árbol con ramas en niveles, guirnalda, esferas y luces."""
    rnd = random.Random(semilla)
    puntos: list[Punto] = []
    niveles = 7

    def radio(h: float) -> float:
        # Cono con «faldas»: cada nivel se abre hacia abajo y se cierra arriba.
        base = 0.95 * (1.0 - h) ** 1.05
        nivel = (h * niveles) % 1.0
        return base * (0.62 + 0.38 * (1.0 - nivel))

    for i in range(4200):
        h = rnd.random() ** 1.25 * 0.94
        r = radio(h) * (0.55 + 0.45 * math.sqrt(rnd.random()))
        a = rnd.random() * math.tau
        caida = (r / max(radio(h), 1e-6)) * 0.03          # las puntas cuelgan un poco
        puntos.append(Punto(r * math.cos(a), h - caida, r * math.sin(a),
                            LETRAS[i % len(LETRAS)], rnd.choice(VERDES), "aguja"))

    for i in range(200):                                  # guirnalda en espiral
        s = i / 200
        h = 0.05 + s * 0.85
        a = s * math.tau * 5
        r = radio(h) * 1.02
        puntos.append(Punto(r * math.cos(a), h, r * math.sin(a), "~", ORO, "guirnalda"))

    for _ in range(38):                                   # esferas
        h = rnd.uniform(0.05, 0.85)
        a = rnd.random() * math.tau
        r = radio(h) * 1.03
        puntos.append(Punto(r * math.cos(a), h, r * math.sin(a), "@", rnd.choice((ROJO, ORO, PLATA, ROJO)), "esfera"))

    for i in range(170):                                  # luces
        h = rnd.uniform(0.03, 0.9)
        a = rnd.random() * math.tau
        r = radio(h) * 1.01
        puntos.append(Punto(r * math.cos(a), h, r * math.sin(a), "o", LUCES[i % len(LUCES)], "luz"))

    puntos.append(Punto(0.0, 0.96, 0.0, "*", ORO, "estrella"))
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


def cuadro_arbol(t: float, ancho: int, alto: int, puntos: list[Punto]) -> Cuadro:
    c = _nuevo(ancho, alto)
    _lluvia(c, t, fuerza=0.5)

    alto_arbol = alto - 7
    cx = ancho // 2
    arriba = 2
    esc_y = alto_arbol * 0.95
    esc_x = esc_y * 1.45                                  # las celdas son el doble de altas que anchas
    giro = t * 0.9
    cs, sn = math.cos(giro), math.sin(giro)

    # Suelo nevado: una elipse de puntos.
    suelo_y = arriba + esc_y + 0.5
    for i in range(int(ancho * 0.9)):
        a = i / (ancho * 0.9) * math.tau
        for k, rr in enumerate((1.25, 1.0, 0.75)):
            x = cx + math.cos(a) * esc_x * rr * 0.95
            y = suelo_y + math.sin(a) * 1.6 * rr
            _poner(c, int(x), int(y), (".:"[k % 2], _fosforo(_escala(SUELO, 0.6 + 0.2 * k))))

    zbuf = [[-9.0] * ancho for _ in range(alto)]
    luces_on = 0
    for p in puntos:
        x = p.x * cs + p.z * sn
        z = -p.x * sn + p.z * cs                          # z > 0: hacia quien mira
        sx = int(round(cx + x * esc_x))
        sy = int(round(arriba + (1.0 - p.y) * esc_y))
        if not (0 <= sy < alto and 0 <= sx < ancho) or z <= zbuf[sy][sx]:
            continue
        luz = 0.45 + 0.55 * (z + 1) / 2                   # lo de atrás, más oscuro
        color, letra = p.color, p.letra
        if p.tipo == "luz":
            fase = math.sin(t * 6 + p.x * 40 + p.z * 30)
            if fase < -0.2:
                continue                                  # apagada en este instante
            luces_on += 1
            color = _escala(p.color, 0.6 + 0.4 * fase)
            luz = 1.0
        elif p.tipo == "aguja":
            letra = p.letra if z > -0.2 else "."
        elif p.tipo == "estrella":
            luz = 1.0
        zbuf[sy][sx] = z
        c[sy][sx] = (letra, _fosforo(_escala(color, luz)))

    # La estrella de la punta, con su brillo.
    sy = int(round(arriba + 0.075 * esc_y))
    brillo = 0.7 + 0.3 * math.sin(t * 5)
    for dx, dy, ch in ((0, 0, "*"), (-1, 0, "-"), (1, 0, "-"), (0, -1, "|"), (-2, 0, "<"), (2, 0, ">")):
        _poner(c, cx + dx, sy + dy, (ch, _escala(CABEZA, brillo if ch != "*" else 1.0)))

    # HUD como en una pantalla de código.
    grados = math.degrees(giro) % 360
    _texto(c, ancho - 10, 0, f"t {t:5.2f}s", TEXTO_HUD)
    base = alto - 4
    _texto(c, 1, base, "maximoda  -  uniformes  -  2026", TEXTO_HUD)
    _texto(c, 1, base + 1, f"rotacion {grados:6.1f}    luces {luces_on:3d}", TEXTO_HUD)
    _texto(c, 1, base + 2, f"letras {len(puntos):,}", TEXTO_HUD)
    _texto(c, 1, base + 3, "root@maximoda:~# ./actualizar_pos", (150, 255, 170))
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
T_ARBOL = 3.0           # en temporada, lo que dura el árbol antes del letrero


def _hash(*n: int) -> int:
    h = 2166136261
    for v in n:
        h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    return h


def _glifo(*n: int) -> str:
    return GLIFOS[_hash(*n) % len(GLIFOS)]


def _fosforo(color: Color) -> Color:
    """Cualquier color, en verde de monitor viejo (se conserva qué tan claro es)."""
    luz = (0.3 * color[0] + 0.59 * color[1] + 0.11 * color[2]) / 255
    return _escala((60, 255, 110), min(1.0, 0.25 + luz * 1.3))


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
