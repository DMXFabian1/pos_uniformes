"""Dibujo en pixeles de la pantalla de actualizar del kiosko.

    python scripts/arte_kiosko.py --escribir

Dany (02/12): «pongámosle arte ascii» y luego «¿no se puede algo más
elaborado, como los demás?». El kiosko no tiene Python, así que el dibujo se
arma aquí y se guarda **dentro** de `lanzador_satelite.ps1` (entre las marcas
`# --- ESCENA` y `# --- FIN ESCENA`), una fila de texto por cada fila de
pixeles, un dígito hexadecimal por pixel = el número de `[ConsoleColor]`.
El lanzador junta dos filas de pixeles en un renglón con medio bloque (▀).

Escena: la tienda MAXIMODA de día (letrero, toldo a rayas, aparador con polo,
falda y suéter, puerta con letrero de abierto), un árbol, el sol y el camión
escolar. Del 1 al 25 de diciembre, de noche: nieve, luces en el toldo, corona
en la puerta, luna, estrellas y copos. Sin Python en el kiosko; esto solo se
corre al cambiar el dibujo.
"""
from __future__ import annotations
import sys
from datetime import date
from pathlib import Path

ANCHO, ALTO = 78, 32
# Índices de [ConsoleColor]: así el .ps1 los usa tal cual.
K, NB, DG, DC, DR, DM, DY, GR, DK, B, G, C, R, M, Y, W = range(16)
HEX = "0123456789ABCDEF"

FUENTE = {
    "M": ("X...X", "XX.XX", "X.X.X", "X...X", "X...X"),
    "A": (".X.", "X.X", "XXX", "X.X", "X.X"),
    "X": ("X.X", "X.X", ".X.", "X.X", "X.X"),
    "I": ("XXX", ".X.", ".X.", ".X.", "XXX"),
    "O": ("XXX", "X.X", "X.X", "X.X", "XXX"),
    "D": ("XX.", "X.X", "X.X", "X.X", "XX."),
}


class Lienzo:
    def __init__(self, fondo: int = K) -> None:
        self.px = [[fondo] * ANCHO for _ in range(ALTO)]

    def p(self, x: int, y: int, c: int) -> None:
        if 0 <= x < ANCHO and 0 <= y < ALTO:
            self.px[y][x] = c

    def rect(self, x0: int, y0: int, x1: int, y1: int, c: int) -> None:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.p(x, y, c)

    def circulo(self, cx: float, cy: float, r: float, c: int) -> None:
        for y in range(int(cy - r) - 1, int(cy + r) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    self.p(x, y, c)

    def texto(self, x: int, y: int, t: str, c: int) -> None:
        for ch in t:
            g = FUENTE[ch]
            for dy, fila in enumerate(g):
                for dx, v in enumerate(fila):
                    if v == "X":
                        self.p(x + dx, y + dy, c)
            x += len(g[0]) + 1

    def filas(self) -> list[str]:
        return ["".join(HEX[c] for c in fila) for fila in self.px]


def _cielo(l: Lienzo, noche: bool) -> None:
    for y in range(ALTO):
        for x in range(ANCHO):
            arriba, abajo = (K, DM) if noche else (B, C)
            if y < 7:
                c = arriba
            elif y < 10:
                c = abajo if (x + 2 * y) % 4 == 0 else arriba
            elif y < 13:
                c = arriba if (x + 2 * y) % 4 == 0 else abajo
            else:
                c = abajo
            l.p(x, y, c)


def _nube(l: Lienzo, x: int, y: int) -> None:
    l.circulo(x, y + 1, 2.2, W)
    l.circulo(x + 3, y, 2.8, W)
    l.circulo(x + 6, y + 1, 2.2, W)
    l.rect(x - 1, y + 3, x + 7, y + 3, GR)


def _arbol(l: Lienzo, nieve: bool) -> None:
    l.rect(7, 20, 9, 28, DY)
    l.rect(7, 20, 7, 28, DK)
    l.p(9, 24, K)
    l.circulo(8, 14, 6.4, DG)
    l.circulo(6.5, 12, 3.8, G)
    l.circulo(11, 15, 2.6, G)
    for x, y in ((5, 16), (9, 10), (12, 12), (4, 13), (10, 18)):
        l.p(x, y, DG)
    if nieve:
        for x in range(2, 15):
            top = next((y for y in range(ALTO) if l.px[y][x] in (G, DG)), None)
            if top is not None:
                l.p(x, top, W)
        for x, y, c in ((5, 14, R), (10, 11, Y), (8, 17, M), (12, 16, R), (6, 10, Y), (9, 14, C), (4, 17, Y)):
            l.p(x, y, c)


def _polo(l: Lienzo, x: int, y: int) -> None:
    l.p(x + 4, y - 1, DK)                  # gancho
    l.rect(x, y, x + 8, y + 1, W)          # mangas
    l.rect(x + 2, y, x + 6, y + 5, W)      # cuerpo
    l.p(x, y + 1, GR); l.p(x + 8, y + 1, GR)
    l.p(x + 3, y, NB); l.p(x + 5, y, NB)   # cuello
    l.p(x + 4, y + 1, NB); l.p(x + 4, y + 2, NB)
    l.p(x + 6, y + 3, M)                   # la M en la bolsa
    l.rect(x + 2, y + 5, x + 6, y + 5, GR)


def _falda(l: Lienzo, x: int, y: int) -> None:
    l.p(x + 4, y - 1, DK)
    l.rect(x + 1, y, x + 7, y, NB)
    l.rect(x + 1, y + 1, x + 7, y + 1, NB)
    l.rect(x, y + 2, x + 8, y + 5, NB)
    for dx in (1, 3, 5, 7):
        l.rect(x + dx, y + 2, x + dx, y + 5, B)


def _sueter(l: Lienzo, x: int, y: int) -> None:
    l.p(x + 4, y - 1, DK)
    l.rect(x, y, x + 8, y + 5, DG)
    l.p(x + 4, y, W); l.p(x + 3, y, G); l.p(x + 5, y, G); l.p(x + 4, y + 1, G)
    l.rect(x, y + 5, x + 1, y + 5, G); l.rect(x + 7, y + 5, x + 8, y + 5, G)
    l.rect(x + 2, y + 5, x + 6, y + 5, G)
    l.rect(x + 1, y + 1, x + 1, y + 4, DK)
    l.rect(x + 7, y + 1, x + 7, y + 4, DK)


def _edificio(l: Lienzo, navidad: bool) -> None:
    l.rect(16, 5, 62, 6, DK)               # cornisa
    l.rect(17, 7, 61, 28, GR)
    for y in range(19, 29, 3):             # ladrillo
        for x in range(17, 62):
            if (x + (y // 3) * 3) % 7 == 0:
                l.p(x, y, DK)
    l.rect(20, 7, 58, 13, DM)              # letrero
    l.rect(21, 8, 57, 12, M)
    l.texto(22, 8, "MAXIMODA", W)
    for x in range(17, 62):                # toldo a rayas, borde de olas
        c = M if (x // 3) % 2 == 0 else W
        l.rect(x, 14, x, 15, c)
        if x % 3 != 2:
            l.p(x, 16, c)
    l.rect(19, 18, 45, 28, DK)             # aparador
    l.rect(20, 19, 44, 27, DC)
    for i in range(5):
        l.p(38 + i, 19 + i, C); l.p(39 + i, 19 + i, C)
    l.rect(21, 20, 43, 20, DK)             # tubo
    _polo(l, 21, 22)
    _falda(l, 30, 22)
    _sueter(l, 36, 22)
    l.rect(20, 27, 44, 27, DY)             # repisa
    l.rect(47, 17, 58, 28, DK)             # puerta
    l.rect(48, 18, 57, 28, DY)
    l.rect(49, 19, 56, 23, DC)
    l.p(55, 25, Y)
    l.rect(50, 25, 53, 26, W)              # ABIERTO
    l.rect(51, 25, 52, 25, R)
    if navidad:
        l.circulo(52.5, 21, 2.5, DG)       # corona
        l.circulo(52.5, 21, 1.1, DC)
        l.p(52, 23, R); l.p(53, 23, R); l.p(51, 24, R); l.p(54, 24, R)
        luces = (R, Y, G, C, M)
        for i, x in enumerate(range(17, 62, 2)):
            l.p(x, 17, luces[i % len(luces)])
        l.rect(16, 4, 62, 4, W)            # nieve
        l.rect(20, 6, 58, 6, W)


def _calle(l: Lienzo, nieve: bool) -> None:
    l.rect(0, 29, ANCHO - 1, 29, W if nieve else GR)
    l.rect(0, 30, ANCHO - 1, 30, DK)
    l.rect(0, 31, ANCHO - 1, 31, K)
    for x in range(2, ANCHO, 8):
        l.rect(x, 31, x + 3, 31, Y)


def _camion(l: Lienzo, nieve: bool) -> None:
    x0, x1 = 64, 77
    l.rect(x0, 19, x1, 28, DY)
    l.rect(x0, 19, x1, 19, Y)
    for x in range(x0 + 1, x1 - 3, 4):
        l.rect(x, 21, x + 2, 23, NB)
        l.p(x, 21, C)
    l.rect(x1 - 1, 21, x1, 24, NB)
    l.rect(x0, 25, x1, 25, K)
    l.p(x1, 26, W); l.p(x0, 26, R)
    for cx in (x0 + 3, x1 - 3):
        l.circulo(cx, 29, 1.6, K)
        l.p(cx, 29, GR)
    if nieve:
        l.rect(x0, 18, x1, 18, W)


def _sol(l: Lienzo) -> None:
    for dx, dy in ((0, -5), (0, 5), (-5, 0), (5, 0), (-4, -4), (4, -4), (-4, 4), (4, 4)):
        l.p(70 + dx, 6 + dy, Y)
    l.circulo(70, 6, 3.2, DY)
    l.circulo(70, 6, 2.5, Y)


def _luna_y_estrellas(l: Lienzo) -> None:
    l.circulo(70, 6, 3.0, W)
    l.circulo(71.6, 5, 2.6, K)
    for x, y in ((3, 2), (14, 4), (26, 1), (37, 3), (49, 2), (58, 1), (64, 10), (75, 12), (2, 8), (33, 0), (44, 4), (8, 5)):
        l.p(x, y, W if (x + y) % 3 else Y)


def _copos(l: Lienzo) -> None:
    for i in range(40):
        x = (i * 37 + 11) % ANCHO
        y = (i * 23 + 5) % 28
        if l.px[y][x] in (K, DM):
            l.p(x, y, W)


def es_navidad(hoy: date) -> bool:
    return hoy.month == 12 and hoy.day <= 25


def dibujar(navidad: bool) -> list[str]:
    l = Lienzo()
    _cielo(l, noche=navidad)
    if navidad:
        _luna_y_estrellas(l)
    else:
        _sol(l)
        _nube(l, 3, 3)
        _nube(l, 33, 1)
    _edificio(l, navidad)
    _arbol(l, navidad)
    _calle(l, navidad)
    _camion(l, navidad)
    if navidad:
        _copos(l)
    return l.filas()


LANZADOR = Path(__file__).resolve().parent / "lanzador_satelite.ps1"
MARCA_INICIO = "# --- ESCENA (la escribe scripts/arte_kiosko.py; no editar a mano) ---"
MARCA_FIN = "# --- FIN ESCENA ---"


def bloque_ps1() -> str:
    """El pedazo de PowerShell con las dos escenas, en ASCII."""
    lineas = [MARCA_INICIO]
    for nombre, navidad in (("ESCENA_NORMAL", False), ("ESCENA_NAVIDAD", True)):
        filas = dibujar(navidad)
        lineas.append(f"$script:{nombre} = @(")
        lineas += [f'    "{f}"' + ("," if i < len(filas) - 1 else "") for i, f in enumerate(filas)]
        lineas.append(")")
    lineas.append(MARCA_FIN)
    return "\r\n".join(lineas)


def escribir(ruta: Path = LANZADOR) -> bool:
    """Pone el bloque en el lanzador (CRLF, ASCII). True si cambió algo."""
    texto = ruta.read_bytes().decode("ascii")
    ini = texto.index(MARCA_INICIO)
    fin = texto.index(MARCA_FIN) + len(MARCA_FIN)
    nuevo = texto[:ini] + bloque_ps1() + texto[fin:]
    if nuevo == texto:
        return False
    ruta.write_bytes(nuevo.encode("ascii"))
    return True


if __name__ == "__main__":
    if "--escribir" in sys.argv:
        print("Escena actualizada en el lanzador." if escribir() else "El lanzador ya tenía esta escena.")
    else:
        for f in dibujar(es_navidad(date.today())):
            print(f)
