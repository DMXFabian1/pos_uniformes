"""Los apartados de antes y sus abonos sueltos (entrega 3b, 2026-12-02).

Antes del #91 el apartado y sus abonos vivían solo en la Libreta, sin liga:
el abono decía el nombre que la empleada escribió y nada más. Daniel eligió
(tarjeta, 2026-12-02) «Lista para que yo la revise»: se lee la caja SIN
escribir, se propone qué abonos son de cada apartado viejo, Daniel lo
revisa, y solo lo que él apruebe se liga.

- `proponer(session)` solo lee. Devuelve una `Propuesta` por cada renglón
  «apartado» de la Libreta que no tiene ficha formal, con los abonos que
  parecen suyos, y la lista de abonos que no encontraron dueño.
- `aplicar(session, propuestas, aprobados=...)` crea la ficha formal y liga
  los abonos SOLO de los apartados aprobados. No hace commit.

Cómo se reparte cada abono (del más viejo al más nuevo):

1. Su nombre, sin acentos, mayúsculas ni « · anticipo», es IGUAL al del
   apartado, el apartado es de antes del abono y todavía debía: es suyo.
   Si hay dos así (dos apartados de la misma clienta), se lo lleva el más
   viejo que todavía debe y se anota la duda.
2. Si no hay igual, pero todas las palabras de un nombre están en el otro
   («Maria» y «Maria Lopez»), y es UN solo apartado: es suyo, como
   «parecido», para revisarlo con más cuidado.
3. Si no, se queda suelto (se enseña aparte, con los posibles dueños).

Las piezas NO se mueven: la Libreta ya las descontó al apartar. El dinero
tampoco: los abonos ya están en la Libreta y en sus cortes; aquí solo se
amarran.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from pos_uniformes.database.models import Apartado, ApartadoAbono, EstadoApartado, LibretaVenta
from pos_uniformes.services.apartados.apartado_libreta_service import (
    SUFIJO_ANTICIPO,
    abonar_desde_libreta,
    crear_desde_libreta,
)
from pos_uniformes.services.apartados.apartado_plazo_service import DIAS_POR_MES, vencimiento

_CENTAVOS = Decimal("0.01")
EXACTO = "igual"
PARECIDO = "parecido"


@dataclass
class AbonoViejo:
    libreta_id: int
    fecha: datetime
    monto: Decimal
    cliente: str
    empleada: str
    tarjeta: bool
    coincidencia: str = ""
    posibles: list[int] = field(default_factory=list)


@dataclass
class Propuesta:
    libreta_id: int
    folio: str
    cliente: str
    empleada: str
    fecha: datetime
    total: Decimal
    piezas: int
    abonos: list[AbonoViejo] = field(default_factory=list)
    dudas: list[str] = field(default_factory=list)

    @property
    def abonado(self) -> Decimal:
        return sum((a.monto for a in self.abonos), Decimal("0.00"))

    @property
    def saldo(self) -> Decimal:
        return max(self.total - self.abonado, Decimal("0.00"))

    @property
    def pagado(self) -> bool:
        return self.total > 0 and self.abonado >= self.total

    @property
    def estado_propuesto(self) -> str:
        """Pagado completo = se lo llevó (así se hacía: liquidaba y se lo
        llevaba). Si debe, queda abierto con su vencimiento a 30 días."""
        return EstadoApartado.ENTREGADO.value if self.pagado else EstadoApartado.ACTIVO.value

    @property
    def vence(self) -> datetime:
        return vencimiento(self.fecha, DIAS_POR_MES)

    @property
    def revisar(self) -> bool:
        return bool(self.dudas) or any(a.coincidencia == PARECIDO for a in self.abonos)


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(_CENTAVOS)


def _aware(fecha: datetime | None) -> datetime:
    fecha = fecha or datetime.min.replace(tzinfo=timezone.utc)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


def clave_nombre(texto: str | None) -> str:
    """«María  López · anticipo» → «maria lopez»."""
    limpio = str(texto or "")
    if limpio.endswith(SUFIJO_ANTICIPO):
        limpio = limpio[: -len(SUFIJO_ANTICIPO)]
    base = unicodedata.normalize("NFKD", limpio)
    base = "".join(c for c in base if not unicodedata.combining(c)).lower()
    base = re.sub(r"[^a-z0-9ñ ]+", " ", base)
    return " ".join(base.split())


def _parecidos(a: str, b: str) -> bool:
    pa, pb = set(a.split()), set(b.split())
    if not pa or not pb:
        return False
    return pa <= pb or pb <= pa


def _folio(entry: LibretaVenta) -> str:
    if entry.operacion_uuid:
        from pos_uniformes.services.ventas.folio_venta_service import folio_corto

        try:
            return folio_corto(str(entry.operacion_uuid))
        except ValueError:
            pass
    return f"L{entry.id}"


def proponer(
    session, *, desde: datetime | None = None, con_ligas: bool = True
) -> tuple[list[Propuesta], list[AbonoViejo]]:
    """Solo lee. (propuestas, abonos que no encontraron dueño).

    `con_ligas=False`: la base todavía no tiene la migración `b8e4f0a2c3d5`
    (no existe `libreta_venta_id`), así que ningún renglón tiene ficha."""
    q_apartados = select(LibretaVenta).where(LibretaVenta.tipo == "apartado")
    q_abonos = select(LibretaVenta).where(LibretaVenta.tipo == "abono")
    if con_ligas:
        con_ficha = select(Apartado.libreta_venta_id).where(Apartado.libreta_venta_id.is_not(None))
        ligados = select(ApartadoAbono.libreta_venta_id).where(ApartadoAbono.libreta_venta_id.is_not(None))
        q_apartados = q_apartados.where(LibretaVenta.id.not_in(con_ficha))
        q_abonos = q_abonos.where(LibretaVenta.id.not_in(ligados))
    if desde is not None:
        q_apartados = q_apartados.where(LibretaVenta.created_at >= desde)
        q_abonos = q_abonos.where(LibretaVenta.created_at >= desde)
    apartados = sorted(session.scalars(q_apartados).all(), key=lambda e: (_aware(e.created_at), e.id))
    abonos = sorted(session.scalars(q_abonos).all(), key=lambda e: (_aware(e.created_at), e.id))

    propuestas = [
        Propuesta(
            libreta_id=int(e.id),
            folio=_folio(e),
            cliente=str(e.cliente or "").strip() or "Sin nombre",
            empleada=str(e.employee_name or e.employee_code or ""),
            fecha=_aware(e.created_at),
            total=_d(e.monto_total),
            piezas=int(e.piezas or 0),
        )
        for e in apartados
    ]
    claves = {p.libreta_id: clave_nombre(p.cliente) for p in propuestas}
    sueltos: list[AbonoViejo] = []

    for e in abonos:
        abono = AbonoViejo(
            libreta_id=int(e.id),
            fecha=_aware(e.created_at),
            monto=_d(e.monto_total),
            cliente=str(e.cliente or "").strip(),
            empleada=str(e.employee_name or e.employee_code or ""),
            tarjeta=bool(e.pago_tarjeta),
        )
        clave = clave_nombre(abono.cliente)
        # Solo apartados hechos antes del abono y que todavía debían.
        vivos = [p for p in propuestas if p.fecha <= abono.fecha and not p.pagado]
        iguales = [p for p in vivos if clave and claves[p.libreta_id] == clave]
        if iguales:
            dueno = iguales[0]
            abono.coincidencia = EXACTO
            if len(iguales) > 1:
                otros = ", ".join(p.folio for p in iguales[1:])
                dueno.dudas.append(f"El abono L{abono.libreta_id} también podría ser de {otros} (mismo nombre).")
        else:
            parecidos = [p for p in vivos if clave and _parecidos(claves[p.libreta_id], clave)]
            if len(parecidos) != 1:
                abono.posibles = [p.libreta_id for p in parecidos]
                sueltos.append(abono)
                continue
            dueno = parecidos[0]
            abono.coincidencia = PARECIDO
        if abono.monto > dueno.saldo:
            dueno.dudas.append(
                f"El abono L{abono.libreta_id} (${abono.monto:,.2f}) pasa de lo que debía (${dueno.saldo:,.2f})."
            )
        dueno.abonos.append(abono)
    return propuestas, sueltos


MANUAL = "a mano"


def asignar_a_mano(
    propuestas: list[Propuesta], sueltos: list[AbonoViejo], asignaciones: dict[int, int]
) -> list[str]:
    """Pasa abonos sueltos al apartado que Daniel dijo («L50 es de L40»).
    `asignaciones`: {libreta_id del abono: libreta_id del apartado}. Cambia
    las listas en su lugar y devuelve los problemas (para enseñarlos)."""
    problemas: list[str] = []
    por_id = {p.libreta_id: p for p in propuestas}
    for abono_id, apartado_id in asignaciones.items():
        abono = next((a for a in sueltos if a.libreta_id == abono_id), None)
        dueno = por_id.get(apartado_id)
        if abono is None:
            problemas.append(f"L{abono_id} no está entre los abonos sin dueño.")
            continue
        if dueno is None:
            problemas.append(f"L{apartado_id} no está entre los apartados de la lista.")
            continue
        if abono.fecha < dueno.fecha:
            problemas.append(f"L{abono_id} es de antes que el apartado L{apartado_id}.")
            continue
        abono.coincidencia = MANUAL
        sueltos.remove(abono)
        dueno.abonos.append(abono)
        dueno.abonos.sort(key=lambda a: (a.fecha, a.libreta_id))
    return problemas


def aplicar(
    session,
    propuestas: list[Propuesta],
    *,
    aprobados: set[int],
    entregados: set[int] | frozenset[int] = frozenset(),
    revisado_por: str = "Daniel",
) -> int:
    """Crea la ficha y liga los abonos de los apartados aprobados (por su
    `libreta_id`). Los pagados completos quedan ENTREGADOS en la fecha del
    último abono. `entregados`: los que Daniel dice que ya se liquidaron y
    se llevaron aunque el pago no esté en la Libreta; quedan ENTREGADOS hoy,
    con lo que falta escrito en la nota (no se inventa ningún abono).
    No hace commit. Devuelve cuántos apartados se ligaron."""
    hechos = 0
    hoy = datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y")
    for p in propuestas:
        if p.libreta_id not in aprobados:
            continue
        entry = session.get(LibretaVenta, p.libreta_id)
        if entry is None or entry.tipo != "apartado":
            continue
        apartado = crear_desde_libreta(session, entry)
        if apartado is None:
            continue
        for a in p.abonos:
            abono_entry = session.get(LibretaVenta, a.libreta_id)
            if abono_entry is not None:
                abonar_desde_libreta(session, abono_entry, apartado=apartado)
        nota = f"Apartado de antes del 2026-12-02: ficha y abonos ligados el {hoy}, revisado por {revisado_por}."
        if p.pagado and p.abonos:
            apartado.estado = EstadoApartado.ENTREGADO
            ultimo = max(a.fecha for a in p.abonos)
            apartado.entregado_at = ultimo
            apartado.liquidado_at = apartado.liquidado_at or ultimo
            nota += " Se dio por entregado al liquidar (así se hacía)."
        elif p.libreta_id in entregados:
            ahora = datetime.now(timezone.utc)
            apartado.estado = EstadoApartado.ENTREGADO
            apartado.entregado_at = ahora
            apartado.liquidado_at = apartado.liquidado_at or ahora
            nota += (
                f" {revisado_por} dice que ya se liquidó y se entregó; ${p.saldo:,.2f} de ese pago no"
                " quedaron en la Libreta. Fecha real de entrega desconocida."
            )
        apartado.observacion = f"{apartado.observacion}\n{nota}" if apartado.observacion else nota
        session.flush()
        hechos += 1
    return hechos


__all__ = ["AbonoViejo", "Propuesta", "aplicar", "asignar_a_mano", "clave_nombre", "proponer"]
