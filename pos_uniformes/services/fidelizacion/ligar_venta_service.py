"""Ligar desde la oficina una venta ya cobrada a un cliente (2026-12-04).

Por qué existe
--------------
Dany, 4 dic 2026: «me gustaría tener una herramienta para mí como
administrador para enlazar ventas con clientes y estas les den monedero».
Caso real: la venta #2056 ($656) se cobró a las 12:04:56 y la clienta se dio
de alta a las 12:05, segundos DESPUÉS. La venta quedó sin cliente y la
clienta sin su Monedero. A otras dos clientas nuevas les pasó lo mismo.

Qué hace
--------
`revisar` dice, sin tocar nada, qué pasaría: si se puede ligar y cuánto
Monedero ganaría. `ligar` lo hace en una sola transacción (el commit es de
quien llama): pone el cliente en la venta, la marca `cliente_por="oficina"`,
deja la huella en `libreta_venta.calculo["ligada_en_oficina"]` y en la
bitácora del cliente (`cliente_evento`), y abona el cashback con la MISMA
cuenta de siempre (`monedero_service.acreditar_cashback`): mismas reglas,
misma llave (no se puede abonar dos veces la misma venta).

Reglas (si una falla, no se liga nada)
--------------------------------------
- Solo el dueño: un usuario ADMIN en la Oficina (`ligar`) o el gafete
  VEND-1 en la Libreta del kiosko (`ligar_por_dueno`, desde el 2026-12-04).
- Solo ventas (no apartados ni abonos), sin cliente todavía, que no hayan
  movido ningún Monedero y de los últimos `PLAZO_DIAS` días.
- El cliente existe, está activo y no está archivado.
- Motivo obligatorio (queda en la bitácora).

El programa con que gana: el que tenía el cliente el día de la venta; si se
dio de alta después (el caso de siempre), el que tiene al ligarla. Lo demás
(Oferta/Liquidación no suman, mitad con tarjeta, sin comisión de terminal,
descuento de empleada no gana) lo decide `acreditar_cashback`, igual que en
el kiosko.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from pos_uniformes.database.models import Cliente, LibretaVenta, MonederoMovimiento
from pos_uniformes.services.fidelizacion import monedero_service as mon

#: Hasta cuántos días atrás se puede ligar una venta (lo mismo que mira la
#: red de seguridad `acreditar_faltantes`).
PLAZO_DIAS = 30

#: Lo que se guarda en `libreta_venta.cliente_por` cuando la liga el dueño
#: (desde la Oficina o desde la Libreta del kiosko; `calculo` dice de dónde).
CLIENTE_POR_OFICINA = "oficina"

#: Llave en `libreta_venta.calculo` con quién, cuándo y por qué se ligó.
MARCA_LIGADA = "ligada_en_oficina"

#: Tipo del evento en la bitácora del cliente.
EVENTO_VENTA_LIGADA = "venta_ligada"

MOTIVO_MINIMO = 5


class NoSePuedeLigar(mon.MonederoError):
    """La venta o el cliente no cumplen una regla; el texto dice cuál."""


@dataclass(frozen=True)
class Revision:
    """Lo que pasaría al ligar (no cambia nada)."""

    venta_id: int
    cliente_id: int
    cliente_nombre: str
    total: Decimal
    programa: str | None
    tasa: Decimal | None
    base: Decimal
    cashback: Decimal
    #: Si se liga pero no gana Monedero, por qué (para decirlo antes).
    sin_monedero_por: str | None


@dataclass(frozen=True)
class Resultado:
    venta_id: int
    cliente_id: int
    cliente_nombre: str
    cashback: Decimal
    movimiento_id: int | None


def ventas_sin_cliente(session, *, momento: datetime | None = None, limite: int = 200) -> list[LibretaVenta]:
    """Ventas recientes (dentro del plazo) sin cliente, la más nueva primero."""
    desde = mon._ahora(momento) - timedelta(days=PLAZO_DIAS)
    return list(
        session.scalars(
            select(LibretaVenta)
            .where(
                LibretaVenta.tipo == "venta",
                LibretaVenta.cliente_id.is_(None),
                LibretaVenta.created_at >= desde,
            )
            .order_by(LibretaVenta.created_at.desc(), LibretaVenta.id.desc())
            .limit(limite)
        ).all()
    )


def clientes_recientes(session, limite: int = 30) -> list[Cliente]:
    """Los clientes activos dados de alta más recientemente: casi siempre la
    venta por ligar es de alguien que se acaba de registrar."""
    return list(
        session.scalars(
            select(Cliente)
            .where(Cliente.activo.is_(True), Cliente.archivado_en.is_(None))
            .order_by(Cliente.created_at.desc(), Cliente.id.desc())
            .limit(limite)
        ).all()
    )


def _venta(session, venta_id: int, momento: datetime) -> LibretaVenta:
    venta = session.get(LibretaVenta, int(venta_id))
    if venta is None:
        raise NoSePuedeLigar(f"No existe la venta #{venta_id}.")
    if str(venta.tipo) != "venta":
        raise NoSePuedeLigar(f"La operación #{venta_id} es un {venta.tipo}: solo se ligan ventas.")
    if venta.cliente_id is not None:
        raise NoSePuedeLigar(f"La venta #{venta_id} ya tiene cliente.")
    if session.scalar(
        select(MonederoMovimiento.id).where(MonederoMovimiento.libreta_venta_id == venta.id).limit(1)
    ) is not None:
        raise NoSePuedeLigar(f"La venta #{venta_id} ya movió un Monedero.")
    hecha = mon._con_zona(venta.created_at)
    if hecha is not None and hecha < momento - timedelta(days=PLAZO_DIAS):
        raise NoSePuedeLigar(f"La venta #{venta_id} tiene más de {PLAZO_DIAS} días: ya no se puede ligar.")
    return venta


def _cliente(session, cliente_id: int) -> Cliente:
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise NoSePuedeLigar("Ese cliente no existe.")
    if not cliente.activo or cliente.archivado_en is not None:
        raise NoSePuedeLigar(f"{cliente.nombre} está inactivo o archivado.")
    return cliente


def _por_que_no_gana(session, venta: LibretaVenta, cliente: Cliente, tasa, cashback: Decimal) -> str | None:
    if getattr(venta, "descuento_empleada", False):
        return "es una compra con descuento de empleada"
    if Decimal(str(getattr(venta, "descuento_programa", None) or 0)) > 0:
        return "llevó descuento de programa"
    if tasa is None:
        return "el cliente no tiene programa o el Monedero estaba apagado ese día"
    monedero = mon.monedero_de_cliente(session, cliente.id)
    if monedero is not None and monedero.estado != mon.ACTIVO:
        return f"su Monedero está {monedero.estado}"
    if cashback <= 0:
        return "lo cobrado no suma Monedero (Oferta, Liquidación o promoción)"
    return None


def _tasa(session, venta: LibretaVenta, cliente_id: int, momento: datetime):
    """(programa, tasa del programa) como la usará `acreditar_cashback`."""
    fecha_venta = mon._con_zona(venta.created_at) or momento
    tasa = mon.tasa_para_cliente(session, cliente_id, fecha_venta)
    programa = mon.programa_en(session, cliente_id, fecha_venta)
    if tasa is None and mon.tasa_vigente(session, fecha_venta) is not None:
        tasa = mon.tasa_para_cliente(session, cliente_id, momento)
        programa = mon.programa_en(session, cliente_id, momento)
    return programa, tasa


def revisar(session, *, venta_id: int, cliente_id: int, momento: datetime | None = None) -> Revision:
    """Qué pasaría al ligar `venta_id` a `cliente_id`. No cambia nada."""
    momento = mon._ahora(momento)
    venta = _venta(session, venta_id, momento)
    cliente = _cliente(session, cliente_id)
    programa, tasa = _tasa(session, venta, cliente.id, momento)
    base, _con_tarjeta = mon.base_cashback_de_venta(venta)
    cashback = mon._d("0")
    if tasa is not None:
        cashback = mon.calcular_cashback(base, mon._tasa_de_la_venta(venta, tasa))
    return Revision(
        venta_id=venta.id,
        cliente_id=cliente.id,
        cliente_nombre=cliente.nombre,
        total=Decimal(str(venta.monto_total)),
        programa=programa.nombre if programa is not None else None,
        tasa=tasa,
        base=base,
        cashback=cashback,
        sin_monedero_por=_por_que_no_gana(session, venta, cliente, tasa, cashback),
    )


def ligar(
    session,
    *,
    venta_id: int,
    cliente_id: int,
    usuario_id: int,
    motivo: str,
    momento: datetime | None = None,
) -> Resultado:
    """Desde la Oficina (usuario ADMIN): liga la venta al cliente y abona su
    Monedero. No hace commit."""
    usuario = mon._validar_admin(session, usuario_id)
    return _ligar(session, venta_id=venta_id, cliente_id=cliente_id, motivo=motivo, momento=momento,
                  usuario_id=int(usuario.id), employee_code=None, donde="oficina")


def ligar_por_dueno(
    session,
    *,
    venta_id: int,
    cliente_id: int,
    actor: str,
    motivo: str,
    momento: datetime | None = None,
) -> Resultado:
    """Desde la Libreta del kiosko con el gafete del dueño (VEND-1), como
    «Cambiar pago» y «Reasignar» (Dany, 2026-12-04: «me gustaría tener acceso
    desde mi Libreta, que es algo que uso más»). Mismas reglas. No hace commit."""
    from pos_uniformes.services.nomina.nomina_service import OWNER_CODE

    codigo = str(actor or "").strip().upper()
    if codigo != OWNER_CODE:
        raise mon.SinPermiso("Solo el dueño puede ligar una venta a un cliente.")
    return _ligar(session, venta_id=venta_id, cliente_id=cliente_id, motivo=motivo, momento=momento,
                  usuario_id=None, employee_code=codigo, donde="libreta")


def _ligar(session, *, venta_id, cliente_id, motivo, momento, usuario_id, employee_code, donde) -> Resultado:
    motivo = (motivo or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise NoSePuedeLigar(f"Escribe un motivo de al menos {MOTIVO_MINIMO} letras.")
    momento = mon._ahora(momento)
    venta = _venta(session, venta_id, momento)
    cliente = _cliente(session, cliente_id)

    calculo = dict(venta.calculo or {})
    calculo[MARCA_LIGADA] = {
        "usuario_id": usuario_id,
        "employee_code": employee_code,
        "donde": donde,  # «oficina» o «libreta» (kiosko)
        "at": momento.isoformat(),
        "motivo": motivo[:255],
        "cliente_antes": venta.cliente,  # el nombre que tecleó la empleada, si tecleó
    }
    venta.calculo = calculo  # se reasigna para que SQLAlchemy lo guarde
    venta.cliente_id = int(cliente.id)
    venta.cliente = cliente.nombre[:120]
    venta.cliente_por = CLIENTE_POR_OFICINA
    session.flush()

    movimiento = mon.acreditar_cashback(session, libreta_venta=venta, momento=momento, fecha_programa=momento)
    cashback = Decimal(str(movimiento.monto)) if movimiento is not None else mon._d("0")

    from pos_uniformes.services.clientes import identidad_service as identidad

    identidad.registrar_evento(
        session,
        cliente,
        EVENTO_VENTA_LIGADA,
        detalle={
            "libreta_venta_id": int(venta.id),
            "total": str(venta.monto_total),
            "cashback": str(cashback),
            "motivo": motivo[:255],
            "donde": donde,
        },
        usuario_id=usuario_id,
        employee_code=employee_code,
        origen=identidad.ORIGEN_POS_ADMIN,
    )
    session.flush()
    return Resultado(
        venta_id=int(venta.id),
        cliente_id=int(cliente.id),
        cliente_nombre=cliente.nombre,
        cashback=cashback,
        movimiento_id=int(movimiento.id) if movimiento is not None else None,
    )
