"""Cómo se identificó al cliente en cada venta, por empleada (2026-12-02).

Daniel, «vamos a lo seguro» (revisión del Monedero, hueco 4): sin este dato
no se podía saber si una empleada liga ventas de clientes sin cuenta a una
ficha (la suya, la de una amiga) para juntar Monedero. Desde la migración
`c9f1a3b5d7e2` cada venta con cliente guarda `cliente_por`: «qr» o
«busqueda». Aquí solo se cuenta; no cambia ninguna regla.

Una señal para revisar (no una prueba de nada): muchas ventas ligadas por
búsqueda, o muchas a un mismo cliente, de la misma empleada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select

from pos_uniformes.database.models import LibretaVenta
from pos_uniformes.services.fidelizacion.ligar_venta_service import CLIENTE_POR_OFICINA
from pos_uniformes.services.libreta.libreta_service import CLIENTE_POR_BUSQUEDA, CLIENTE_POR_QR


@dataclass(frozen=True)
class FilaIdentificacion:
    employee_code: str
    por_qr: int
    por_busqueda: int
    sin_dato: int          # ventas de antes de guardar el dato
    clientes_distintos: int
    #: 2026-12-04: ventas que el dueño ligó después desde la oficina
    #: (`ligar_venta_service`): no las ligó la empleada, no cuentan en `total`.
    por_oficina: int = 0

    @property
    def total(self) -> int:
        return self.por_qr + self.por_busqueda + self.sin_dato


def por_empleada(session, desde: datetime, hasta: datetime) -> list[FilaIdentificacion]:
    """Ventas con cliente entre `desde` (incluido) y `hasta` (excluido),
    agrupadas por empleada; las que más ligaron por búsqueda primero."""
    filas = session.execute(
        select(
            LibretaVenta.employee_code,
            LibretaVenta.cliente_por,
            func.count(LibretaVenta.id),
        )
        .where(
            LibretaVenta.tipo == "venta",
            LibretaVenta.cliente_id.is_not(None),
            LibretaVenta.created_at >= desde,
            LibretaVenta.created_at < hasta,
        )
        .group_by(LibretaVenta.employee_code, LibretaVenta.cliente_por)
    ).all()
    distintos = dict(
        session.execute(
            select(LibretaVenta.employee_code, func.count(func.distinct(LibretaVenta.cliente_id)))
            .where(
                LibretaVenta.tipo == "venta",
                LibretaVenta.cliente_id.is_not(None),
                LibretaVenta.created_at >= desde,
                LibretaVenta.created_at < hasta,
            )
            .group_by(LibretaVenta.employee_code)
        ).all()
    )
    cuentas: dict[str, dict[str, int]] = {}
    for codigo, por, n in filas:
        c = cuentas.setdefault(str(codigo or ""), {"qr": 0, "busqueda": 0, "nada": 0, "oficina": 0})
        llave = (
            "qr" if por == CLIENTE_POR_QR
            else "busqueda" if por == CLIENTE_POR_BUSQUEDA
            else "oficina" if por == CLIENTE_POR_OFICINA
            else "nada"
        )
        c[llave] += int(n)
    resultado = [
        FilaIdentificacion(codigo, c["qr"], c["busqueda"], c["nada"], int(distintos.get(codigo, 0)), c["oficina"])
        for codigo, c in cuentas.items()
    ]
    return sorted(resultado, key=lambda f: (-f.por_busqueda, -f.total, f.employee_code))
