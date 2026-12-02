"""Plazo del apartado: cuántos días tiene la clienta para liquidar (2026-12-01).

Todo el año el plazo es de 1 mes (30 días naturales, como dice el ticket).
En junio y julio, la temporada de regreso a clases, Daniel pidió poder
elegir 1, 2 o 3 meses: «me gustaria que en junio y julio pueda decidir si
son uno, dos o tres meses». Cada mes cuenta como 30 días naturales, igual
que la regla del ticket.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

DIAS_POR_MES = 30
MESES_NORMAL = (1,)
#: Junio y julio: se puede elegir.
MESES_TEMPORADA = (1, 2, 3)
MESES_CON_ELECCION = (6, 7)


def meses_disponibles(hoy: date | datetime | None = None) -> tuple[int, ...]:
    """Los plazos (en meses) que se pueden elegir al apartar hoy."""
    hoy = hoy or date.today()
    return MESES_TEMPORADA if hoy.month in MESES_CON_ELECCION else MESES_NORMAL


def dias_de(meses: int | None) -> int:
    """Días naturales de un plazo en meses. Sin plazo o inválido = 1 mes."""
    try:
        meses = int(meses or 1)
    except (TypeError, ValueError):
        meses = 1
    return DIAS_POR_MES * max(1, min(meses, max(MESES_TEMPORADA)))


def normalizar_dias(plazo_dias) -> int:
    """El plazo en días que llega de la cola: solo 30, 60 o 90; lo demás, 30."""
    try:
        valor = int(plazo_dias)
    except (TypeError, ValueError):
        return DIAS_POR_MES
    validos = {dias_de(m) for m in MESES_TEMPORADA}
    return valor if valor in validos else DIAS_POR_MES


def vencimiento(desde: date | datetime, plazo_dias: int) -> date | datetime:
    return desde + timedelta(days=normalizar_dias(plazo_dias))


def etiqueta(meses: int) -> str:
    return "1 mes" if int(meses) == 1 else f"{int(meses)} meses"


def termino_ticket(plazo_dias: int) -> str:
    """El renglón 2.1 de los términos del ticket con el plazo elegido."""
    return f"  2.1. El cliente tiene {normalizar_dias(plazo_dias)} dias naturales para liquidar el total."
