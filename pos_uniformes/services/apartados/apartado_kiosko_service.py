"""Lo que el kiosko hace con un apartado ya hecho (entrega 2, 2026-12-01).

Encontrarlo (por el QR del ticket, el folio corto o el nombre), ver cuánto
debe, abonarle y entregarlo cuando ya no debe nada. Todo con datos sueltos
(`ResumenApartado`), para que la pantalla no dependa de la sesión.

El abono NO se escribe aquí: viaja por la cola de la Libreta como siempre,
con `apartado_uuid`, y `apartado_libreta_service` lo liga al subir. Aquí
solo se valida contra el saldo que se ve.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from pos_uniformes.database.models import (
    Apartado,
    ApartadoAbono,
    ApartadoDetalle,
    EstadoApartado,
    LibretaVenta,
    Variante,
)

_CENTAVOS = Decimal("0.01")
ABIERTOS = (EstadoApartado.ACTIVO, EstadoApartado.LIQUIDADO)


class ApartadoError(ValueError):
    """Lo que la empleada debe leer tal cual (no se puede entregar, etc.)."""


@dataclass(frozen=True)
class AbonoVisto:
    fecha: datetime | None
    monto: Decimal
    forma: str
    anticipo: bool


@dataclass(frozen=True)
class PiezaApartada:
    nombre: str
    talla: str
    cantidad: int


@dataclass(frozen=True)
class ResumenApartado:
    id: int
    folio: str
    operacion_uuid: str | None
    cliente: str
    empleada: str
    creado: datetime | None
    vence: datetime | None
    estado: str
    total: Decimal
    abonado: Decimal
    saldo: Decimal
    piezas: tuple[PiezaApartada, ...] = field(default_factory=tuple)
    abonos: tuple[AbonoVisto, ...] = field(default_factory=tuple)
    entregado: datetime | None = None
    entrego: str = ""

    @property
    def abierto(self) -> bool:
        return self.estado in (EstadoApartado.ACTIVO.value, EstadoApartado.LIQUIDADO.value)

    @property
    def se_puede_abonar(self) -> bool:
        return self.estado == EstadoApartado.ACTIVO.value and self.saldo > 0

    @property
    def se_puede_entregar(self) -> bool:
        return self.estado == EstadoApartado.LIQUIDADO.value or (
            self.estado == EstadoApartado.ACTIVO.value and self.saldo <= 0
        )

    def vencido(self, hoy: date | None = None) -> bool:
        if not self.abierto or self.vence is None:
            return False
        return _fecha_local(self.vence) < (hoy or date.today())

    def dias_para_vencer(self, hoy: date | None = None) -> int | None:
        if self.vence is None:
            return None
        return (_fecha_local(self.vence) - (hoy or date.today())).days


def _fecha_local(momento: datetime) -> date:
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone().date()


def _utc(momento: datetime | None) -> datetime:
    if momento is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(_CENTAVOS)


def _folio_corto(apartado: Apartado, operacion_uuid: str | None) -> str:
    if operacion_uuid:
        from pos_uniformes.services.ventas.folio_venta_service import folio_corto

        try:
            return folio_corto(operacion_uuid)
        except ValueError:
            pass
    return str(apartado.folio)


def _sin_acentos(texto: str) -> str:
    base = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in base if not unicodedata.combining(c)).lower().strip()


def _cargar(session, condicion):
    return (
        select(Apartado)
        .options(
            selectinload(Apartado.detalles).selectinload(ApartadoDetalle.variante).selectinload(Variante.producto),
            selectinload(Apartado.abonos),
        )
        .where(condicion)
    )


def resumen(session, apartado: Apartado) -> ResumenApartado:
    operacion_uuid = None
    if apartado.libreta_venta_id is not None:
        operacion_uuid = session.scalar(
            select(LibretaVenta.operacion_uuid).where(LibretaVenta.id == apartado.libreta_venta_id)
        )
    nombres: dict[str, str] = {}
    if apartado.libreta_venta_id is not None:
        entry = session.get(LibretaVenta, apartado.libreta_venta_id)
        for linea in (entry.detalle or []) if entry is not None else []:
            nombres.setdefault(str(linea.get("sku") or ""), str(linea.get("nombre") or ""))
    piezas = tuple(
        PiezaApartada(
            nombre=nombres.get(d.variante.sku) or getattr(d.variante.producto, "nombre", "") or d.variante.sku,
            talla=str(d.variante.talla or ""),
            cantidad=int(d.cantidad),
        )
        for d in apartado.detalles
    )
    abonos = tuple(
        AbonoVisto(
            fecha=a.created_at,
            monto=_d(a.monto),
            forma=str(a.metodo_pago or "Efectivo"),
            anticipo=str(a.referencia or "") == "ANTICIPO",
        )
        for a in sorted((a for a in apartado.abonos if not a.anulado), key=lambda a: (_utc(a.created_at), a.id or 0))
    )
    return ResumenApartado(
        id=int(apartado.id),
        folio=_folio_corto(apartado, operacion_uuid),
        operacion_uuid=str(operacion_uuid) if operacion_uuid else None,
        cliente=str(apartado.cliente_nombre or ""),
        empleada=str(apartado.seller_employee_display_name or apartado.seller_employee_code or ""),
        creado=apartado.created_at,
        vence=apartado.fecha_compromiso,
        estado=EstadoApartado(apartado.estado).value,
        total=_d(apartado.total),
        abonado=_d(apartado.total_abonado),
        saldo=_d(apartado.saldo_pendiente),
        piezas=piezas,
        abonos=abonos,
        entregado=apartado.entregado_at,
        entrego=str(apartado.delivery_employee_display_name or apartado.delivery_employee_code or ""),
    )


def por_folio(session, raw: str) -> ResumenApartado | None:
    """El apartado del QR del ticket o de su folio corto (`3F9A-12BC`)."""
    from pos_uniformes.services.ventas.folio_venta_service import buscar_venta

    entry = buscar_venta(session, raw)
    if entry is None or str(entry.tipo) != "apartado":
        return None
    return por_libreta(session, int(entry.id))


def por_libreta(session, libreta_venta_id: int) -> ResumenApartado | None:
    apartado = session.scalar(_cargar(session, Apartado.libreta_venta_id == int(libreta_venta_id)))
    return resumen(session, apartado) if apartado is not None else None


def por_id(session, apartado_id: int) -> ResumenApartado | None:
    apartado = session.scalar(_cargar(session, Apartado.id == int(apartado_id)))
    return resumen(session, apartado) if apartado is not None else None


def buscar_abiertos(
    session,
    texto: str = "",
    *,
    limite: int = 20,
    solo_vencidos: bool = False,
    hoy: date | None = None,
) -> list[ResumenApartado]:
    """Los apartados abiertos cuyo nombre lleva todas las palabras de `texto`
    (sin importar acentos ni mayúsculas). Sin texto, los más recientes.

    Con `solo_vencidos` (entrega 3, 2026-12-02): solo los que ya pasaron su
    fecha y todavía deben, del que venció hace más al más reciente."""
    palabras = _sin_acentos(texto).split()
    condicion = Apartado.estado.in_(ABIERTOS)
    orden = (Apartado.created_at.desc(), Apartado.id.desc())
    if solo_vencidos:
        condicion = Apartado.estado == EstadoApartado.ACTIVO
        orden = (Apartado.fecha_compromiso.asc(), Apartado.id.asc())
    candidatos = session.scalars(_cargar(session, condicion).order_by(*orden)).all()
    encontrados = []
    for apartado in candidatos:
        nombre = _sin_acentos(apartado.cliente_nombre)
        if not all(p in nombre for p in palabras):
            continue
        visto = resumen(session, apartado)
        if solo_vencidos and not (visto.saldo > 0 and visto.vencido(hoy)):
            continue
        encontrados.append(visto)
        if len(encontrados) >= limite:
            break
    return encontrados


def contar_vencidos(session, *, hoy: date | None = None) -> int:
    """Cuántos apartados ya vencieron y todavía deben (para el botón)."""
    return len(buscar_abiertos(session, solo_vencidos=True, limite=10_000, hoy=hoy))


def validar_abono(resumen_: ResumenApartado, monto: Decimal) -> str | None:
    """None si el abono se puede registrar; si no, el porqué para la pantalla."""
    if not resumen_.se_puede_abonar:
        return "Este apartado ya no lleva abonos."
    monto = _d(monto)
    if monto <= 0:
        return "Captura un monto válido."
    if monto > resumen_.saldo:
        return f"El abono no puede pasar de lo que debe (${resumen_.saldo:,.2f})."
    return None


def entregar(session, apartado_id: int, *, employee_code: str, employee_name: str = "") -> ResumenApartado:
    """La clienta se lleva su apartado: solo si ya no debe nada. No hace commit.

    Las piezas ya salieron del inventario al apartar; entregar no las mueve."""
    apartado = session.get(Apartado, int(apartado_id))
    if apartado is None:
        raise ApartadoError("No encontré ese apartado.")
    if apartado.estado == EstadoApartado.ENTREGADO:
        raise ApartadoError("Este apartado ya se entregó.")
    if apartado.estado == EstadoApartado.CANCELADO:
        raise ApartadoError("Este apartado está cancelado: no se puede entregar.")
    if _d(apartado.saldo_pendiente) > 0:
        raise ApartadoError(f"Todavía debe ${_d(apartado.saldo_pendiente):,.2f}: primero que liquide.")
    ahora = datetime.now(timezone.utc)
    apartado.estado = EstadoApartado.ENTREGADO
    apartado.entregado_at = ahora
    if apartado.liquidado_at is None:
        apartado.liquidado_at = ahora
    apartado.delivery_employee_code = str(employee_code or "").upper() or None
    apartado.delivery_employee_display_name = employee_name or None
    session.flush()
    return por_id(session, apartado.id)


def cancelar(
    session,
    apartado_id: int,
    *,
    employee_code: str,
    employee_name: str = "",
    hoy: date | None = None,
) -> ResumenApartado:
    """Cancela el apartado (entrega 3, 2026-12-02). No hace commit.

    - Las piezas regresan al inventario: se deshace la reserva que hizo la
      Libreta al apartar (`devolver_stock(..., motivo="cancelada")`, una
      sola vez aunque después se borre el renglón).
    - El dinero NO se mueve: el anticipo y los abonos no se reembolsan
      (regla de la tienda, dice el ticket). Quedan en la Libreta y en la ficha.
    - Queda escrito quién lo canceló, cuándo, y si ya estaba vencido.
    Quien llama pide antes el PIN del dueño."""
    from pos_uniformes.services.libreta.libreta_service import devolver_stock

    apartado = session.get(Apartado, int(apartado_id))
    if apartado is None:
        raise ApartadoError("No encontré ese apartado.")
    if apartado.estado == EstadoApartado.CANCELADO:
        raise ApartadoError("Este apartado ya estaba cancelado.")
    if apartado.estado == EstadoApartado.ENTREGADO:
        raise ApartadoError("Este apartado ya se entregó: no se puede cancelar.")
    antes = por_id(session, apartado.id)
    ahora = datetime.now(timezone.utc)
    quien = employee_name or str(employee_code or "").upper() or "kiosko"
    porque = "vencido" if antes is not None and antes.vencido(hoy) else "antes de vencer"
    nota = (
        f"Cancelado en el kiosko el {ahora.astimezone().strftime('%d/%m/%Y %H:%M')} por {quien} "
        f"con PIN del dueño ({porque}). Abonado ${_d(apartado.total_abonado):,.2f}, no se reembolsa."
    )
    apartado.estado = EstadoApartado.CANCELADO
    apartado.cancelado_at = ahora
    apartado.observacion = f"{apartado.observacion}\n{nota}" if apartado.observacion else nota
    if apartado.libreta_venta_id is not None:
        entry = session.get(LibretaVenta, apartado.libreta_venta_id)
        if entry is not None:
            devolver_stock(session, entry, motivo="cancelada")
    session.flush()
    return por_id(session, apartado.id)


def con_abono_pendiente(
    resumen_: ResumenApartado, monto: Decimal, *, tarjeta: bool, transferencia: bool = False,
) -> ResumenApartado:
    """Cómo queda el apartado con un abono que aún va en la cola (para
    enseñarlo al momento, antes de que suba)."""
    from dataclasses import replace

    monto = _d(monto)
    saldo = max(resumen_.saldo - monto, Decimal("0.00"))
    return replace(
        resumen_,
        abonado=resumen_.abonado + monto,
        saldo=saldo,
        estado=EstadoApartado.LIQUIDADO.value if saldo <= 0 else resumen_.estado,
        abonos=resumen_.abonos + (
            AbonoVisto(
                datetime.now(timezone.utc), monto,
                "Tarjeta" if tarjeta else ("Transferencia" if transferencia else "Efectivo"), False,
            ),
        ),
    )


__all__ = [
    "AbonoVisto",
    "ApartadoAbono",
    "ApartadoError",
    "PiezaApartada",
    "ResumenApartado",
    "buscar_abiertos",
    "cancelar",
    "con_abono_pendiente",
    "contar_vencidos",
    "entregar",
    "por_folio",
    "por_id",
    "por_libreta",
    "validar_abono",
]
