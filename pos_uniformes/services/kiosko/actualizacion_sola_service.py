"""El kiosko toma solo la versión que Daniel publicó por Telegram.

Antes (hasta el 16 dic 2026) el kiosko solo se actualizaba al cerrarse y
volver a abrirse. Abierto, buscaba UNA vez a los 20 s y le sacaba a quien
estuviera enfrente la ventana «Actualización disponible»; si la PC principal
publicaba después, el kiosko no se enteraba hasta el día siguiente. Daniel
(16 dic): «hay que hacer una revisión a esta manera de actualizar, me gustaría
que ya no genere malestar» y «me gustaría más que fuera por Telegram, así yo
decido cuándo correrla o no».

Cómo queda:
- Daniel decide CUÁNDO con «/actualizar si» (o abriendo la Oficina). Eso
  publica la versión nueva en la PC principal; nada se publica solo.
- El kiosko abierto revisa cada `MINUTOS_ENTRE_REVISIONES` si hay algo
  publicado distinto de lo que corre. Es leer un archivo de texto del share,
  en un hilo aparte: la pantalla no espera.
- Si lo hay, se reinicia por su cuenta con el lanzador, pero SOLO cuando está
  libre (`motivo_para_esperar`): sin carrito, sin piezas en Venta rápida, sin
  cobros pendientes de anotar, sin la Libreta o Conteos del dueño abiertos, sin
  ninguna ventana encima y con `MINUTOS_QUIETO` sin que nadie lo toque. Sin
  preguntarle a nadie: la clienta no tiene por qué ver esa ventana.
- Una sola vez por versión (`puede_intentar`): si el lanzador no logró
  cambiarla, no se queda reiniciándose cada dos minutos; avisa por Telegram y
  espera a que lo abran a mano.
- Al volver a abrir, avisa por Telegram que ya quedó (`aviso_al_arrancar`).

Aquí solo viven las decisiones y los textos (sin Qt, sin red): la ventana del
kiosko junta el estado, llama y actúa.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: Cada cuánto el kiosko abierto revisa si la PC principal publicó algo.
MINUTOS_ENTRE_REVISIONES = 2
#: Cuánto tiempo sin que nadie toque la pantalla antes de reiniciarse solo.
MINUTOS_QUIETO = 2

#: Marca de «ya lo intenté con esta versión» (data/ del kiosko).
ARCHIVO_INTENTO = "actualizacion_sola_intento.txt"
#: La última versión con la que abrió este kiosko (para avisar que cambió).
ARCHIVO_ULTIMA = "actualizacion_sola_ultima.txt"


@dataclass(frozen=True)
class EstadoKiosko:
    """Lo que la ventana sabe de sí misma en el momento de revisar."""

    piezas_en_carrito: int = 0          # presupuesto (`quote_cart`)
    piezas_en_venta_rapida: int = 0
    cobros_sin_anotar: int = 0          # cobrados y aún no escritos en la Libreta
    sesion_de_dueno: bool = False       # Libreta o Conteos abiertos como dueño
    ventana_encima: bool = False        # cualquier diálogo abierto
    segundos_sin_tocar: float = 0.0


def motivo_para_esperar(estado: EstadoKiosko, *, minutos_quieto: float = MINUTOS_QUIETO) -> str | None:
    """None si el kiosko puede reiniciarse ya; si no, por qué espera (para el log).

    El orden no cambia la respuesta, solo el texto: primero lo que tiene que
    ver con dinero.
    """
    if estado.cobros_sin_anotar > 0:
        return "hay cobros sin anotar en la Libreta"
    if estado.piezas_en_venta_rapida > 0:
        return "hay una venta rápida a medias"
    if estado.piezas_en_carrito > 0:
        return "hay prendas en el carrito"
    if estado.sesion_de_dueno:
        return "está abierta la sesión del dueño"
    if estado.ventana_encima:
        return "hay una ventana abierta"
    if estado.segundos_sin_tocar < minutos_quieto * 60:
        return "lo están usando"
    return None


def _limpio(texto: str | None) -> str:
    return (texto or "").strip()


def puede_intentar(*, remota: str | None, local: str | None, intento: str | None) -> bool:
    """¿Toca reiniciarse para tomar `remota`?

    Sí cuando hay algo publicado distinto de lo que corre y no se ha intentado
    ya con ESA versión. Si se intentó y el kiosko sigue en la de antes, el
    lanzador no pudo cambiarla: reintentar cada dos minutos solo lo dejaría
    cerrándose y abriéndose frente a las clientas.
    """
    remota, local = _limpio(remota), _limpio(local)
    if not remota or remota == local:
        return False
    return _limpio(intento) != remota


@dataclass(frozen=True)
class AvisoArranque:
    """Qué decir por Telegram al abrir, y qué dejar en las marcas."""

    texto: str | None       # None: no hay nada que avisar
    intento: str            # lo que queda en ARCHIVO_INTENTO
    ultima: str             # lo que queda en ARCHIVO_ULTIMA


def aviso_al_arrancar(
    *, nombre: str, local: str, intento: str | None, ultima: str | None,
    legible=lambda v: v,
) -> AvisoArranque:
    """Al abrir el kiosko: ¿cambió de versión?, ¿falló un intento?

    - Si abre con una versión distinta de la última vez, ya la tomó (solo o
      porque lo abrieron): «Kiosko X ya está en …».
    - Si intentó solo tomar una versión y abrió con otra, el lanzador no pudo:
      se avisa para abrirlo a mano. La marca se queda, para no reintentar.
    - La primera vez que corre esta versión del programa no hay «última»: se
      anota sin avisar (si no, cada kiosko mandaría un mensaje al estrenarla).
    """
    local = _limpio(local)
    intento = _limpio(intento)
    ultima = _limpio(ultima)
    nombre = _limpio(nombre) or "El kiosko"

    if intento and intento != local:
        texto = (
            f"⚠️ {nombre} intentó tomar la versión {legible(intento)} y sigue en "
            f"{legible(local)}. Ciérralo y ábrelo desde su acceso del escritorio para que la tome."
        )
        return AvisoArranque(texto, intento, local)
    if ultima and ultima != local:
        return AvisoArranque(f"✅ {nombre} ya está en la versión {legible(local)}.", "", local)
    return AvisoArranque(None, "", local)


def aviso_no_se_pudo_lanzar(*, nombre: str, remota: str, local: str, legible=lambda v: v) -> str:
    nombre = _limpio(nombre) or "El kiosko"
    return (
        f"⚠️ {nombre} no encontró su lanzador para tomar la versión {legible(remota)}; sigue en "
        f"{legible(local)}. Ciérralo y ábrelo desde su acceso del escritorio."
    )


# ── Marcas en disco (data/ del kiosko) ───────────────────────────────────────

def ruta_marca(nombre: str, carpeta: Path | None = None) -> Path:
    if carpeta is None:
        from pos_uniformes.utils.config import satellite_data_dir

        carpeta = satellite_data_dir() / "data"
    return Path(carpeta) / nombre


def leer_marca(nombre: str, carpeta: Path | None = None) -> str:
    try:
        return ruta_marca(nombre, carpeta).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def escribir_marca(nombre: str, valor: str, carpeta: Path | None = None) -> None:
    ruta = ruta_marca(nombre, carpeta)
    if not valor:
        try:
            ruta.unlink(missing_ok=True)
        except OSError:
            pass
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(valor, encoding="utf-8")
