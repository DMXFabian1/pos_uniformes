"""Revisión diaria del libro del Monedero (2026-12-02).

Daniel, «vamos a lo seguro» (revisión del Monedero): el saldo de cada
cliente sale del libro (`monedero_movimiento` + `monedero_aplicacion`), y
por construcción siempre cuadra. Esta revisión lo comprueba una vez al día
y, si algo se dañó (una edición a mano en la base, un respaldo mal
restaurado, un error futuro), lo dice por Telegram en vez de que aparezca
como una clienta con saldo raro.

Solo lee. No corrige nada: un descuadre se arregla con un ajuste
autorizado en Monederos, después de ver qué pasó.

Qué revisa:
1. Cada cargo (canje, reversa, vencimiento, ajuste en contra) consumió
   exactamente su monto de abonos.
2. Ningún abono se consumió de más (eso sería saldo negativo).
3. Cada aplicación liga un cargo con un abono del MISMO monedero.
4. Los abonos son positivos y los cargos negativos.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from pos_uniformes.database.models import MonederoAplicacion, MonederoMovimiento
from pos_uniformes.services.fidelizacion.monedero_service import TIPOS_CREDITO, TIPOS_DEBITO

_CENT = Decimal("0.01")
#: Cuántos ejemplos se nombran por tipo de descuadre (el mensaje es corto).
EJEMPLOS = 5


@dataclass(frozen=True)
class Descuadre:
    tipo: str
    movimiento_id: int
    monedero_id: int
    detalle: str


def _d(valor) -> Decimal:
    return Decimal(str(valor if valor is not None else "0")).quantize(_CENT)


def revisar_libro(session) -> list[Descuadre]:
    """Todos los descuadres del libro; lista vacía si cuadra."""
    hallados: list[Descuadre] = []

    # 4) Signos.
    for mov in session.scalars(
        select(MonederoMovimiento).where(
            (MonederoMovimiento.tipo.in_(TIPOS_CREDITO) & (MonederoMovimiento.monto <= 0))
            | (MonederoMovimiento.tipo.in_(TIPOS_DEBITO) & (MonederoMovimiento.monto >= 0))
        )
    ):
        hallados.append(Descuadre("signo", mov.id, mov.monedero_id, f"{mov.tipo} con monto {_d(mov.monto)}"))

    # 1) Cada cargo consumió exactamente su monto.
    por_debito = (
        select(MonederoAplicacion.debito_id, func.sum(MonederoAplicacion.monto).label("aplicado"))
        .group_by(MonederoAplicacion.debito_id)
        .subquery()
    )
    for mov, aplicado in session.execute(
        select(MonederoMovimiento, func.coalesce(por_debito.c.aplicado, 0))
        .outerjoin(por_debito, por_debito.c.debito_id == MonederoMovimiento.id)
        .where(MonederoMovimiento.tipo.in_(TIPOS_DEBITO))
    ):
        if _d(aplicado) != -_d(mov.monto):
            hallados.append(Descuadre(
                "cargo", mov.id, mov.monedero_id,
                f"{mov.tipo} de {-_d(mov.monto)} consumió {_d(aplicado)} de abonos",
            ))

    # 2) Ningún abono consumido de más.
    por_credito = (
        select(MonederoAplicacion.credito_id, func.sum(MonederoAplicacion.monto).label("aplicado"))
        .group_by(MonederoAplicacion.credito_id)
        .subquery()
    )
    for mov, aplicado in session.execute(
        select(MonederoMovimiento, por_credito.c.aplicado)
        .join(por_credito, por_credito.c.credito_id == MonederoMovimiento.id)
        .where(MonederoMovimiento.tipo.in_(TIPOS_CREDITO))
    ):
        if _d(aplicado) > _d(mov.monto):
            hallados.append(Descuadre(
                "abono", mov.id, mov.monedero_id,
                f"{mov.tipo} de {_d(mov.monto)} se consumió {_d(aplicado)}",
            ))

    # 3) Aplicaciones cruzadas o a algo que no es abono.
    debito, credito = aliased(MonederoMovimiento), aliased(MonederoMovimiento)
    for aplic, deb, cred in session.execute(
        select(MonederoAplicacion, debito, credito)
        .join(debito, debito.id == MonederoAplicacion.debito_id)
        .join(credito, credito.id == MonederoAplicacion.credito_id)
        .where(
            (debito.monedero_id != credito.monedero_id)
            | credito.tipo.not_in(TIPOS_CREDITO)
            | debito.tipo.not_in(TIPOS_DEBITO)
        )
    ):
        hallados.append(Descuadre(
            "aplicacion", deb.id, deb.monedero_id,
            f"aplicación {aplic.id}: {deb.tipo} #{deb.id} (monedero {deb.monedero_id}) "
            f"contra {cred.tipo} #{cred.id} (monedero {cred.monedero_id})",
        ))
    return hallados


def texto_aviso(descuadres: list[Descuadre]) -> str:
    """Lo que dice el aviso de Telegram (vacío si el libro cuadra)."""
    if not descuadres:
        return ""
    n = len(descuadres)
    monederos = len({d.monedero_id for d in descuadres})
    lineas = [
        f"El libro del Monedero tiene {n} descuadre{'s' if n != 1 else ''} "
        f"en {monederos} monedero{'s' if monederos != 1 else ''}. No toqué nada.",
    ]
    for d in descuadres[:EJEMPLOS]:
        lineas.append(f"• Movimiento #{d.movimiento_id}: {d.detalle}")
    if n > EJEMPLOS:
        lineas.append(f"• … y {n - EJEMPLOS} más.")
    lineas.append("Revísalo en Configuración › Monederos antes de hacer ajustes.")
    return "\n".join(lineas)
