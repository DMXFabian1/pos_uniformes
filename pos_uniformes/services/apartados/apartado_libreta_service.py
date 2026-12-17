"""El apartado del kiosko con su ficha formal (2026-12-02).

Daniel: «ahorita solo es apartar y cuando vuelve esa persona solo se anota
que alguien vino a abonar y se lleva su apartado [...] para que no queden
esos registros volando».

Hasta hoy el apartado y sus abonos vivían solo en la Libreta, sueltos. Aquí
cada renglón «apartado» de la Libreta crea su `Apartado` formal (folio,
total, saldo, vencimiento a 30 días como dice el ticket, o
60/90 si en junio-julio se eligió más) y cada abono que
llega con la liga a su apartado crea su `ApartadoAbono` y baja el saldo.

Reglas:

- **Las piezas no se mueven aquí.** La Libreta ya las descontó al apartar
  (`libreta_service.descontar_stock`, referencia `libreta:N`). El apartado
  formal solo las enlista; no reserva otra vez.
- **Nunca tumba la Libreta.** Todo va en su propio tramo (savepoint): si algo
  falla, la venta/abono queda anotado igual que antes y se avisa en el log.
- **Idempotente.** Un renglón de la Libreta crea a lo más un apartado o un
  abono (`libreta_venta_id` es único).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from pos_uniformes.database.models import (
    Apartado,
    ApartadoAbono,
    ApartadoDetalle,
    EstadoApartado,
    LibretaVenta,
    Variante,
)
from pos_uniformes.services.apartados.apartado_plazo_service import DIAS_POR_MES, vencimiento

logger = logging.getLogger(__name__)

#: «El cliente tiene 30 dias naturales para liquidar el total» (ticket).
#: En junio y julio se puede elegir 60 o 90 (apartado_plazo_service).
DIAS_PARA_LIQUIDAR = DIAS_POR_MES
PREFIJO_FOLIO = "APT"
SUFIJO_ANTICIPO = " · anticipo"
#: Para los anticipos sin liga (encolados antes de actualizar el kiosko):
#: el apartado de la misma empleada y el mismo nombre, hecho poco antes.
_VENTANA_ANTICIPO = timedelta(minutes=15)
_CENTAVOS = Decimal("0.01")


def folio_de(entry: LibretaVenta) -> str:
    """`APT` + los 32 hex del `operacion_uuid` (o el id si no trae uuid)."""
    raw = getattr(entry, "operacion_uuid", None)
    if raw:
        try:
            return PREFIJO_FOLIO + uuid.UUID(str(raw)).hex.upper()
        except ValueError:
            pass
    return f"{PREFIJO_FOLIO}-L{entry.id}"


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(_CENTAVOS)


def _aware(fecha: datetime | None) -> datetime:
    fecha = fecha or datetime.now(timezone.utc)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


def apartado_de_libreta(session, libreta_venta_id: int) -> Apartado | None:
    return session.scalar(select(Apartado).where(Apartado.libreta_venta_id == int(libreta_venta_id)))


def apartado_por_uuid(session, operacion_uuid: str | None) -> Apartado | None:
    """El apartado formal del renglón de Libreta con ese `operacion_uuid`."""
    if not operacion_uuid:
        return None
    return session.scalar(
        select(Apartado)
        .join(LibretaVenta, LibretaVenta.id == Apartado.libreta_venta_id)
        .where(LibretaVenta.operacion_uuid == str(operacion_uuid))
    )


def crear_desde_libreta(session, entry: LibretaVenta, *, plazo_dias: int | None = None) -> Apartado | None:
    """La ficha formal de un renglón «apartado». None si no es apartado.

    `plazo_dias`: 30 (siempre), o 60/90 si en junio-julio se eligió más."""
    if str(getattr(entry, "tipo", "")) != "apartado" or getattr(entry, "id", None) is None:
        return None
    ya = apartado_de_libreta(session, entry.id)
    if ya is not None:
        return ya

    creado = _aware(entry.created_at)
    total = _d(entry.monto_total)
    apartado = Apartado(
        libreta_venta_id=entry.id,
        usuario_id=None,
        cliente_id=entry.cliente_id,
        folio=folio_de(entry),
        cliente_nombre=(str(entry.cliente or "").strip() or "Sin nombre")[:150],
        estado=EstadoApartado.ACTIVO,
        subtotal=total,
        total=total,
        total_abonado=Decimal("0.00"),
        saldo_pendiente=total,
        fecha_compromiso=vencimiento(creado, plazo_dias or DIAS_PARA_LIQUIDAR),
        seller_employee_code=str(entry.employee_code or "").upper() or None,
        seller_employee_display_name=(entry.employee_name or None),
    )
    apartado.created_at = creado

    # Una fila por talla (la tabla no deja repetir variante): se suman.
    por_variante: dict[int, ApartadoDetalle] = {}
    subtotal = Decimal("0.00")
    # Sin autoflush: buscar la variante no debe empujar un detalle a medio armar.
    with session.no_autoflush:
        for linea in entry.detalle or []:
            sku = str(linea.get("sku") or "").strip()
            try:
                cantidad = int(linea.get("cantidad") or 0)
            except (TypeError, ValueError):
                continue
            if not sku or cantidad <= 0:
                continue
            variante = session.scalar(select(Variante).where(Variante.sku == sku))
            if variante is None:
                logger.warning("Apartado %s: el SKU %s ya no existe; queda fuera del detalle", apartado.folio, sku)
                continue
            precio = _d(linea.get("precio"))
            renglon = (precio * cantidad).quantize(_CENTAVOS)
            subtotal += renglon
            detalle = por_variante.get(variante.id)
            if detalle is None:
                detalle = ApartadoDetalle(
                    variante=variante, cantidad=cantidad, precio_unitario=precio, subtotal_linea=renglon
                )
                por_variante[variante.id] = detalle
                apartado.detalles.append(detalle)
            else:
                detalle.cantidad += cantidad
                detalle.subtotal_linea = _d(detalle.subtotal_linea) + renglon
    if subtotal > 0:
        apartado.subtotal = subtotal

    session.add(apartado)
    session.flush()
    return apartado


def _recalcular(apartado: Apartado) -> None:
    """Saldo y estado según lo abonado. No toca entregado ni cancelado."""
    vivos = [a for a in apartado.abonos if not a.anulado]
    abonado = sum((_d(a.monto) for a in vivos), Decimal("0.00"))
    apartado.total_abonado = abonado
    if apartado.estado in (EstadoApartado.ENTREGADO, EstadoApartado.CANCELADO):
        apartado.saldo_pendiente = max(_d(apartado.total) - abonado, Decimal("0.00"))
        return
    saldo = _d(apartado.total) - abonado
    if saldo <= 0:
        apartado.saldo_pendiente = Decimal("0.00")
        apartado.estado = EstadoApartado.LIQUIDADO
        if apartado.liquidado_at is None:
            apartado.liquidado_at = datetime.now(timezone.utc)
    else:
        apartado.saldo_pendiente = saldo
        apartado.estado = EstadoApartado.ACTIVO
        apartado.liquidado_at = None


def _anticipo_sin_liga(session, entry: LibretaVenta) -> Apartado | None:
    """El apartado de un anticipo que llegó sin liga: «Nombre · anticipo» de
    la misma empleada, con su apartado hecho minutos antes y sin abonos."""
    cliente = str(entry.cliente or "")
    if not cliente.endswith(SUFIJO_ANTICIPO):
        return None
    nombre = cliente[: -len(SUFIJO_ANTICIPO)].strip()
    creado = _aware(entry.created_at)
    candidatos = session.scalars(
        select(Apartado)
        .join(LibretaVenta, LibretaVenta.id == Apartado.libreta_venta_id)
        .where(
            LibretaVenta.employee_code == str(entry.employee_code or "").upper(),
            LibretaVenta.cliente == nombre,
            Apartado.estado == EstadoApartado.ACTIVO,
        )
        .order_by(LibretaVenta.id.desc())
        .limit(5)
    ).all()
    for apartado in candidatos:
        hecho = _aware(apartado.created_at)
        if timedelta(0) <= creado - hecho <= _VENTANA_ANTICIPO and not apartado.abonos:
            return apartado
    return None


def abonar_desde_libreta(
    session,
    entry: LibretaVenta,
    *,
    apartado_uuid: str | None = None,
    apartado: Apartado | None = None,
) -> ApartadoAbono | None:
    """Liga un renglón «abono» a su apartado y baja el saldo.

    `apartado_uuid`: el `operacion_uuid` del renglón «apartado» (lo manda el
    kiosko). Sin él, solo se liga un anticipo reconocible. `apartado`: la
    ficha ya elegida (al ligar los abonos de antes, revisados por el dueño).
    None si el abono se queda suelto (como siempre)."""
    if str(getattr(entry, "tipo", "")) != "abono" or getattr(entry, "id", None) is None:
        return None
    ya = session.scalar(select(ApartadoAbono).where(ApartadoAbono.libreta_venta_id == entry.id))
    if ya is not None:
        return ya
    if apartado is None:
        apartado = apartado_por_uuid(session, apartado_uuid) if apartado_uuid else _anticipo_sin_liga(session, entry)
    if apartado is None:
        return None
    if apartado.estado in (EstadoApartado.ENTREGADO, EstadoApartado.CANCELADO):
        logger.warning("Abono %s: el apartado %s ya está cerrado; queda suelto", entry.id, apartado.folio)
        return None

    monto = _d(entry.monto_total)
    tarjeta = bool(entry.pago_tarjeta)
    # 2026-12-17: transferencia tampoco es efectivo del cajón.
    transferencia = bool(getattr(entry, "pago_transferencia", False)) and not tarjeta
    es_anticipo = str(entry.cliente or "").endswith(SUFIJO_ANTICIPO) and not apartado.abonos
    abono = ApartadoAbono(
        apartado=apartado,
        usuario_id=None,
        libreta_venta_id=entry.id,
        monto=monto,
        metodo_pago="Tarjeta" if tarjeta else ("Transferencia" if transferencia else "Efectivo"),
        monto_efectivo=Decimal("0.00") if (tarjeta or transferencia) else monto,
        referencia="ANTICIPO" if es_anticipo else None,
        seller_employee_code=str(entry.employee_code or "").upper() or None,
        seller_employee_display_name=(entry.employee_name or None),
    )
    abono.created_at = _aware(entry.created_at)
    session.add(abono)
    session.flush()
    session.refresh(apartado, ["abonos"])
    _recalcular(apartado)
    session.flush()
    return abono


def ligar_sin_bloquear(
    session, entry: LibretaVenta, *, apartado_uuid: str | None = None, plazo_dias: int | None = None
) -> None:
    """Lo que llama la Libreta al anotar: en su propio tramo, nunca truena."""
    tipo = str(getattr(entry, "tipo", ""))
    if tipo not in ("apartado", "abono"):
        return
    try:
        with session.begin_nested():
            if tipo == "apartado":
                crear_desde_libreta(session, entry, plazo_dias=plazo_dias)
            else:
                abonar_desde_libreta(session, entry, apartado_uuid=apartado_uuid)
    except Exception:  # noqa: BLE001 — la Libreta vale más que la ficha
        logger.exception("Libreta %s: no se pudo ligar el %s a su apartado", getattr(entry, "id", None), tipo)


def al_borrar_de_libreta(session, entry: LibretaVenta) -> None:
    """El dueño borró el renglón de la Libreta (se anotó por error).

    - Si era el apartado: su ficha queda CANCELADA. Las piezas las regresa
      la Libreta al borrar (`devolver_stock`), aquí no se mueven.
    - Si era un abono ligado: se anula y el saldo vuelve a subir."""
    if getattr(entry, "id", None) is None:
        return
    try:
        with session.begin_nested():
            tipo = str(getattr(entry, "tipo", ""))
            ahora = datetime.now(timezone.utc)
            if tipo == "apartado":
                apartado = apartado_de_libreta(session, entry.id)
                if apartado is not None and apartado.estado != EstadoApartado.CANCELADO:
                    apartado.estado = EstadoApartado.CANCELADO
                    apartado.cancelado_at = ahora
                    apartado.observacion = "Se borró de la Libreta."
            elif tipo == "abono":
                abono = session.scalar(select(ApartadoAbono).where(ApartadoAbono.libreta_venta_id == entry.id))
                if abono is not None and not abono.anulado:
                    abono.anulado = True
                    abono.anulado_at = ahora
                    abono.anulado_observacion = "Se borró de la Libreta."
                    session.flush()
                    session.refresh(abono.apartado, ["abonos"])
                    _recalcular(abono.apartado)
            session.flush()
    except Exception:  # noqa: BLE001
        logger.exception("Libreta %s: no se pudo actualizar su apartado al borrarla", getattr(entry, "id", None))
