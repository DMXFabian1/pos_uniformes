"""Medidor MAXIMODA: la parte pura (sin base, sin disco, sin Qt).

Daniel (2026-12-16): «siento que si hacemos las pruebas aquí es muy probable
que nada falle, esta PC tiene muchos más recursos y mejor SSD que las otras
máquinas». Las pruebas y las medidas de la Mac no dicen cómo se siente el
programa en la PC principal (AMD A4-7210 de 2015) ni en los kioskos.

Este módulo solo sabe:
- cronometrar algo varias veces y resumirlo (mediana, peor caso);
- ponerle semáforo según cuánto se nota en la pantalla;
- leer lo que el medidor de trabas ya dejó en `kiosko.log`;
- armar el reporte en texto y comparar dos reportes.

Lo que toca la base, el disco y la red vive en `medidor_pc_runner.py`.
"""

from __future__ import annotations

import re
import statistics
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field

#: Versión del formato del reporte (para comparar reportes viejos y nuevos).
VERSION_REPORTE = 1

#: Hasta aquí no se nota (milisegundos), para algo que la empleada espera.
VERDE_MS = 100.0
#: Hasta aquí se nota pero no traba; arriba es «se siente trabado».
AMARILLO_MS = 500.0


@dataclass
class Medida:
    """Una cosa medida varias veces."""

    clave: str
    titulo: str
    que_es: str
    tiempos_ms: list[float] = field(default_factory=list)
    fallas: int = 0
    error: str | None = None
    #: Algo que la empleada espera (semáforo) o un trabajo de fondo (sin semáforo).
    con_semaforo: bool = True
    nota: str = ""

    @property
    def veces(self) -> int:
        return len(self.tiempos_ms)

    @property
    def mediana_ms(self) -> float | None:
        return statistics.median(self.tiempos_ms) if self.tiempos_ms else None

    @property
    def peor_ms(self) -> float | None:
        return max(self.tiempos_ms) if self.tiempos_ms else None

    @property
    def mejor_ms(self) -> float | None:
        return min(self.tiempos_ms) if self.tiempos_ms else None

    def semaforo(self) -> str:
        if self.error and not self.tiempos_ms:
            return "NO SE PUDO"
        if not self.con_semaforo or self.peor_ms is None:
            return ""
        return semaforo_de(self.peor_ms)

    def a_dict(self) -> dict:
        datos = asdict(self)
        datos.update(mediana_ms=self.mediana_ms, peor_ms=self.peor_ms, mejor_ms=self.mejor_ms)
        return datos


def semaforo_de(ms: float) -> str:
    if ms < VERDE_MS:
        return "VERDE"
    if ms < AMARILLO_MS:
        return "AMARILLO"
    return "ROJO"


def cronometrar(
    medida: Medida,
    accion: Callable[[], object],
    veces: int,
    *,
    reloj: Callable[[], float] = time.perf_counter,
    max_fallas: int = 3,
) -> Medida:
    """Corre `accion` `veces` veces y anota cuánto tardó cada una.

    Una falla no tumba el medidor: se cuenta y se anota el primer error.
    Tras `max_fallas` seguidas deja de intentar (p. ej. la base no contesta).
    """
    seguidas = 0
    for _ in range(max(0, veces)):
        inicio = reloj()
        try:
            accion()
        except Exception as exc:  # noqa: BLE001 — el medidor nunca truena
            medida.fallas += 1
            seguidas += 1
            if medida.error is None:
                medida.error = f"{type(exc).__name__}: {exc}"[:300]
            if seguidas >= max_fallas:
                break
            continue
        seguidas = 0
        medida.tiempos_ms.append((reloj() - inicio) * 1000.0)
    return medida


# ── Lo que ya anotó el kiosko ─────────────────────────────────────────

_RE_TRABA = re.compile(r"La pantalla lleva ([\d.]+) s sin responder")
_RE_FIN = re.compile(r"La pantalla volvió a responder tras ([\d.]+) s trabada")
_RE_FECHA = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_RE_ARCHIVO = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')


@dataclass
class ResumenTrabas:
    trabas: int = 0
    segundos_total: float = 0.0
    peor_s: float = 0.0
    por_dia: dict[str, int] = field(default_factory=dict)
    #: Dónde estaba la pantalla (el renglón de NUESTRO código más cercano).
    donde: list[tuple[str, int]] = field(default_factory=list)
    cierres_de_golpe: int = 0
    aperturas: int = 0

    def a_dict(self) -> dict:
        return asdict(self)


def _lugar_propio(pila: list[str]) -> str | None:
    """El último renglón de la pila que es código del POS (no Qt ni Python)."""
    for renglon in reversed(pila):
        m = _RE_ARCHIVO.search(renglon)
        if not m:
            continue
        ruta = m.group(1).replace("\\", "/")
        if "pos_uniformes/" in ruta and "medidor_de_trabas" not in ruta:
            corta = ruta.split("pos_uniformes/")[-1]
            return f"{corta}:{m.group(2)} ({m.group(3)})"
    return None


def resumir_log_kiosko(lineas: Iterable[str], lineas_fallas: Iterable[str] = ()) -> ResumenTrabas:
    """Cuenta las trabas que anotó `medidor_de_trabas` y los cierres de golpe."""
    resumen = ResumenTrabas()
    lugares: Counter[str] = Counter()
    por_dia: Counter[str] = Counter()
    pila: list[str] | None = None
    dia_actual = ""

    def cerrar_pila() -> None:
        nonlocal pila
        if pila is not None:
            lugar = _lugar_propio(pila)
            if lugar:
                lugares[lugar] += 1
        pila = None

    for linea in lineas:
        fecha = _RE_FECHA.match(linea)
        if fecha:
            cerrar_pila()
            dia_actual = fecha.group(1)
        if _RE_TRABA.search(linea):
            resumen.trabas += 1
            if dia_actual:
                por_dia[dia_actual] += 1
            pila = []
            continue
        fin = _RE_FIN.search(linea)
        if fin:
            segundos = float(fin.group(1))
            resumen.segundos_total += segundos
            resumen.peor_s = max(resumen.peor_s, segundos)
            continue
        if pila is not None and not fecha:
            pila.append(linea)
    cerrar_pila()

    for linea in lineas_fallas:
        if linea.startswith("=== Kiosko abierto"):
            resumen.aperturas += 1
        elif "Fatal Python error" in linea or "Windows fatal exception" in linea:
            resumen.cierres_de_golpe += 1

    resumen.segundos_total = round(resumen.segundos_total, 1)
    resumen.por_dia = dict(sorted(por_dia.items()))
    resumen.donde = lugares.most_common(5)
    return resumen


# ── El reporte ────────────────────────────────────────────────────────


def _ms(valor: float | None) -> str:
    if valor is None:
        return "—"
    if valor >= 1000:
        return f"{valor / 1000:.2f} s"
    return f"{valor:.0f} ms" if valor >= 10 else f"{valor:.1f} ms"


def armar_reporte_texto(datos: dict) -> str:
    """El reporte para leer en el Bloc de notas."""
    r: list[str] = []
    maquina = datos.get("maquina", {})
    r.append("=" * 64)
    r.append(f"  MEDIDOR MAXIMODA — {maquina.get('nombre', '?')}  ({datos.get('modo', '?')})")
    r.append(f"  {datos.get('fecha', '')}   versión del programa: {datos.get('version_programa', '?')}")
    r.append("=" * 64)
    r.append("")
    r.append("Solo LEE: no escribe nada en la caja ni cambia el programa.")
    r.append(f"Semáforo para lo que la empleada espera: VERDE < {VERDE_MS:.0f} ms (no se nota),")
    r.append(f"AMARILLO < {AMARILLO_MS:.0f} ms (se nota), ROJO = se siente trabado.")
    r.append("Se juzga por el PEOR caso: una sola espera larga es la que se siente.")
    r.append("")
    r.append("LA MÁQUINA")
    for etiqueta, clave in (
        ("Sistema", "sistema"),
        ("Procesador", "procesador"),
        ("Núcleos", "nucleos"),
        ("Memoria", "memoria"),
        ("Disco", "disco"),
        ("Espacio libre", "espacio_libre"),
        ("Base de datos", "base"),
    ):
        if maquina.get(clave):
            r.append(f"  {etiqueta:<15} {maquina[clave]}")
    r.append("")

    for seccion in datos.get("secciones", []):
        r.append(seccion["titulo"].upper())
        if seccion.get("nota"):
            r.append(f"  ({seccion['nota']})")
        for m in seccion.get("medidas", []):
            semaforo = _semaforo_dict(m)
            linea = f"  {m['titulo']:<52} mediana {_ms(m.get('mediana_ms')):>9}   peor {_ms(m.get('peor_ms')):>9}"
            if semaforo:
                linea += f"   {semaforo}"
            r.append(linea)
            detalle = m.get("que_es", "")
            extra = []
            if m.get("tiempos_ms"):
                extra.append(f"{len(m['tiempos_ms'])} veces")
            if m.get("fallas"):
                extra.append(f"{m['fallas']} fallaron")
            if m.get("nota"):
                extra.append(m["nota"])
            if extra:
                detalle = f"{detalle} [{', '.join(extra)}]" if detalle else f"[{', '.join(extra)}]"
            if detalle:
                r.append(f"      {detalle}")
            if m.get("error"):
                r.append(f"      Error: {m['error']}")
        r.append("")

    trabas = datos.get("trabas")
    if trabas is not None:
        r.append("LO QUE YA ANOTÓ EL KIOSKO (medidor de trabas, kiosko.log)")
        if not trabas.get("encontrado", True):
            r.append("  No hay kiosko.log en esta PC.")
        else:
            r.append(f"  Trabas de 2 s o más: {trabas.get('trabas', 0)}"
                     f"  (peor: {trabas.get('peor_s', 0):.1f} s, en total {trabas.get('segundos_total', 0):.0f} s)")
            r.append(f"  Cierres de golpe: {trabas.get('cierres_de_golpe', 0)}"
                     f"  (el kiosko se abrió {trabas.get('aperturas', 0)} veces)")
            for dia, n in list(trabas.get("por_dia", {}).items())[-7:]:
                r.append(f"    {dia}: {n} trabas")
            if trabas.get("donde"):
                r.append("  Dónde estaba la pantalla cuando se trabó:")
                for lugar, n in trabas["donde"]:
                    r.append(f"    {n}× {lugar}")
        r.append("")

    if datos.get("duracion_s") is not None:
        r.append(f"La medición tardó {datos['duracion_s']:.0f} s.")
    return "\n".join(r) + "\n"


def _semaforo_dict(m: dict) -> str:
    if m.get("error") and not m.get("tiempos_ms"):
        return "NO SE PUDO"
    if not m.get("con_semaforo", True) or m.get("peor_ms") is None:
        return ""
    return semaforo_de(m["peor_ms"])


def comparar(a: dict, b: dict) -> str:
    """Cuántas veces más lenta es la PC `b` que la `a`, medida por medida."""
    nombre_a = a.get("maquina", {}).get("nombre", "A")
    nombre_b = b.get("maquina", {}).get("nombre", "B")
    medidas_a = {m["clave"]: m for s in a.get("secciones", []) for m in s.get("medidas", [])}
    r = [f"Comparación: {nombre_b} contra {nombre_a} (mediana; ×2 = el doble de lento)", ""]
    factores: list[float] = []
    for s in b.get("secciones", []):
        for m in s.get("medidas", []):
            otra = medidas_a.get(m["clave"])
            if not otra or not otra.get("mediana_ms") or not m.get("mediana_ms"):
                continue
            factor = m["mediana_ms"] / otra["mediana_ms"]
            factores.append(factor)
            r.append(f"  {m['titulo']:<52} {_ms(otra['mediana_ms']):>9} → {_ms(m['mediana_ms']):>9}   ×{factor:.1f}")
    if factores:
        r.append("")
        r.append(f"  En general (mediana de los factores): ×{statistics.median(factores):.1f}")
    return "\n".join(r) + "\n"
