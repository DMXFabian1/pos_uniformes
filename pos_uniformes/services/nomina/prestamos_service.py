"""Préstamos a empleadas: lo pide ella, lo apruebas tú, se descuenta del sueldo.

Daniel, 2026-10-01: *"me gustaría que mis muchachas solicitaran préstamos… y
que se descuente en su sueldo"*. Las tres decisiones que lo definen:

- **Ella pide, tú apruebas.** Mientras no apruebes, no existe para la nómina.
- **Se descuenta completo en el siguiente pago.** Sin abonos ni saldos: un
  préstamo vive poco y se cobra de una vez.
- **Puede haber varios a la vez** (Daniel, 2026-10-26: «solo les permite un
  préstamo»): lo que importa es que la SUMA de lo pedido, lo que ya debe y lo
  nuevo quepa en el tope. Antes se rechazaba el segundo aunque cupiera.
- **El efectivo sale del cajón** y queda anotado solo como retiro, para que el
  corte de esa noche cuadre sin que nadie se acuerde de apuntarlo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pos_uniformes.database.models import PrestamoEmpleada

PEDIDO, APROBADO, RECHAZADO, COBRADO = "pedido", "aprobado", "rechazado", "cobrado"
#: `prestamo_empleada.tipo` (2026-11-12): la compra a cuenta se reconoce por
#: columna, ya no por el texto de su motivo.
TIPO_PRESTAMO, TIPO_COMPRA = "prestamo", "compra_cuenta"

#: No se presta más de esta parte de lo que lleva ganado en el ciclo
#: (Daniel, 2026-10-01). Así el préstamo siempre cabe en su siguiente pago.
PORCENTAJE_TOPE = Decimal("0.70")

_CENT = Decimal("0.01")


class NoSePuede(ValueError):
    pass


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def ganado_hasta_hoy(session: Session, employee_code: str, hoy=None) -> Decimal:
    """Lo que lleva ganado en este ciclo, antes de cualquier préstamo.

    Es lo mismo que cobraría si le pagaran hoy: su sueldo acumulado más
    comisiones, menos faltas."""
    from pos_uniformes.services.nomina import nomina_service as nom

    det = nom.pago_pendiente(session, employee_code, hoy)
    bruto = det.sueldo_base + det.monto_comisiones - det.descuento_faltas
    return max(bruto, Decimal("0.00")).quantize(_CENT)


def tope_para(session: Session, employee_code: str, hoy=None) -> Decimal:
    """Lo más que se le puede prestar hoy: el 70% de lo que lleva ganado.

    Sube conforme avanza su ciclo y se reinicia cuando se le paga; recién
    pagada casi no puede pedir, que es justo la idea: el préstamo tiene que
    caber en lo que ya se ganó."""
    return (ganado_hasta_hoy(session, employee_code, hoy) * PORCENTAJE_TOPE).quantize(_CENT)


def comprometido(session: Session, employee_code: str) -> Decimal:
    """Lo que ya pidió (sin respuesta) más lo aprobado que todavía debe."""
    pendientes_ = session.scalars(
        select(PrestamoEmpleada).where(
            PrestamoEmpleada.employee_code == str(employee_code),
            PrestamoEmpleada.estado.in_((PEDIDO, APROBADO)),
        )
    ).all()
    return sum((Decimal(str(p.monto)) for p in pendientes_), Decimal("0.00")).quantize(_CENT)


def disponible_para(session: Session, employee_code: str, hoy=None) -> Decimal:
    """Lo que todavía puede pedir hoy: el tope menos lo que ya tiene encima."""
    return max(tope_para(session, employee_code, hoy) - comprometido(session, employee_code), Decimal("0.00")).quantize(_CENT)


@dataclass(frozen=True)
class EstadoParaLibreta:
    """Lo que la Libreta le enseña de sus préstamos al pintarse."""

    pendientes: list[PrestamoEmpleada]   # sin respuesta, del más viejo al más nuevo
    por_cobrar: Decimal                  # lo aprobado que todavía debe
    disponible: Decimal                  # lo que todavía puede pedir hoy


def estado_para_libreta(session: Session, employee_code: str, hoy=None) -> EstadoParaLibreta:
    """Da lo mismo que `pendientes_de`, `total_por_cobrar` y `disponible_para`
    juntos, pero lee sus préstamos abiertos UNA vez en vez de tres.

    Revisión de optimización (2026-12-16): la Libreta se pinta en el hilo de
    la pantalla del kiosko, que es una PC lenta y va por Wi-Fi; cada consulta
    que se ahorra es un rato menos de pantalla quieta. Las reglas son las de
    siempre: comprometido = lo pedido + lo aprobado; disponible = tope − eso.
    """
    abiertos = list(session.scalars(
        select(PrestamoEmpleada).where(
            PrestamoEmpleada.employee_code == str(employee_code),
            PrestamoEmpleada.estado.in_((PEDIDO, APROBADO)),
        ).order_by(PrestamoEmpleada.id)
    ).all())
    pendientes_ = [p for p in abiertos if p.estado == PEDIDO]
    por_cobrar_ = sum((Decimal(str(p.monto)) for p in abiertos if p.estado == APROBADO), Decimal("0.00"))
    comprometido_ = sum((Decimal(str(p.monto)) for p in abiertos), Decimal("0.00")).quantize(_CENT)
    disponible = max(tope_para(session, employee_code, hoy) - comprometido_, Decimal("0.00")).quantize(_CENT)
    return EstadoParaLibreta(pendientes=pendientes_, por_cobrar=por_cobrar_, disponible=disponible)


def pedir(session: Session, *, employee_code: str, nombre: str, monto, motivo: str) -> PrestamoEmpleada:
    """La empleada lo pide desde la Libreta. Queda esperando tu respuesta."""
    monto = Decimal(str(monto))
    if monto <= 0:
        raise NoSePuede("El préstamo tiene que ser mayor a cero.")
    tope = tope_para(session, employee_code)
    if tope <= 0:
        raise NoSePuede(
            "Todavía no llevas nada ganado en este ciclo, así que no hay de dónde "
            "descontarlo. Inténtalo más adelante."
        )
    encima = comprometido(session, employee_code)
    disponible = max(tope - encima, Decimal("0.00")).quantize(_CENT)
    if monto > disponible:
        if disponible <= 0:
            raise NoSePuede(
                f"Con los ${encima:,.2f} que ya tienes pedidos o por descontar llegas al tope de hoy "
                f"(${tope:,.2f}, el 70% de lo que llevas ganado). Cuando te paguen vuelve a subir."
            )
        if encima:
            raise NoSePuede(
                f"Lo más que puedes pedir hoy son ${disponible:,.2f}: el 70% de lo que llevas "
                f"ganado (${tope:,.2f}) menos los ${encima:,.2f} que ya tienes pedidos o por "
                "descontar. Si necesitas más, háblalo con Daniel."
            )
        raise NoSePuede(
            f"Lo más que puedes pedir hoy son ${tope:,.2f} — el 70% de lo que llevas "
            "ganado. Si necesitas más, háblalo con Daniel."
        )
    motivo = (motivo or "").strip()
    if not motivo:
        raise NoSePuede("Escribe para qué es: sin motivo no se puede autorizar.")

    prestamo = PrestamoEmpleada(
        employee_code=str(employee_code), employee_name=str(nombre or ""),
        monto=monto, motivo=motivo, estado=PEDIDO, tipo=TIPO_PRESTAMO,
    )
    session.add(prestamo)
    session.flush()
    return prestamo


def pendiente_de(session: Session, employee_code: str) -> PrestamoEmpleada | None:
    """Su solicitud sin responder, si tiene una."""
    return session.scalars(
        select(PrestamoEmpleada).where(
            PrestamoEmpleada.employee_code == str(employee_code),
            PrestamoEmpleada.estado == PEDIDO,
        ).order_by(PrestamoEmpleada.id)
    ).first()


def pendientes_de(session: Session, employee_code: str) -> list[PrestamoEmpleada]:
    """Todas sus solicitudes sin responder (puede tener varias, 2026-10-26)."""
    return list(session.scalars(
        select(PrestamoEmpleada).where(
            PrestamoEmpleada.employee_code == str(employee_code),
            PrestamoEmpleada.estado == PEDIDO,
        ).order_by(PrestamoEmpleada.id)
    ).all())


def pendientes(session: Session) -> list[PrestamoEmpleada]:
    """Todo lo que está esperando tu respuesta, del más viejo al más nuevo."""
    return list(session.scalars(
        select(PrestamoEmpleada)
        .where(PrestamoEmpleada.estado == PEDIDO)
        .order_by(PrestamoEmpleada.id)
    ).all())


def por_cobrar(session: Session, employee_code: str, hasta=None) -> list[PrestamoEmpleada]:
    """Lo aprobado que todavía no se le descuenta.

    Con `hasta` (el día del pago) solo lo que ya toca descontar ese día: una
    compra a cuenta «del pago siguiente» se salta los pagos anteriores a su
    `cobrar_desde` (2026-11-12). Sin `hasta`, todo lo que debe."""
    q = select(PrestamoEmpleada).where(
        PrestamoEmpleada.employee_code == str(employee_code),
        PrestamoEmpleada.estado == APROBADO,
    )
    if hasta is not None:
        q = q.where(or_(PrestamoEmpleada.cobrar_desde.is_(None), PrestamoEmpleada.cobrar_desde <= hasta))
    return list(session.scalars(q.order_by(PrestamoEmpleada.id)).all())


def total_por_cobrar(session: Session, employee_code: str, hasta=None) -> Decimal:
    """Cuánto se le descuenta en el siguiente pago.

    Si la consulta falla, falla: antes devolvía cero «por si la base no tiene
    la tabla todavía» (la tabla existe desde octubre), así que un error
    pasajero pagaba el sueldo completo sin descontar préstamos ni compras a
    cuenta, y su `rollback` soltaba el candado de la nómina (revisión de
    deuda, 2026-11-12). Quien muestra el pago ya avisa «sin conexión»."""
    prestamos = por_cobrar(session, employee_code, hasta)
    return sum((Decimal(str(p.monto)) for p in prestamos), Decimal("0.00"))


def aprobar(session: Session, prestamo_id: int, *, quien: str) -> PrestamoEmpleada:
    """Lo autorizas: el dinero sale del cajón y queda anotado como retiro.

    Sin ese retiro, el corte de la noche saldría corto justo por el préstamo y
    parecería un descuadre."""
    prestamo = _pedido(session, prestamo_id)
    _revisar_al_aprobar(session, prestamo)
    prestamo.estado = APROBADO
    prestamo.resuelto_por = str(quien)
    prestamo.resuelto_at = _ahora()
    session.add(prestamo)

    from pos_uniformes.services.nomina import compra_a_cuenta_service as cac

    if cac.al_aprobar(session, prestamo):
        # Compra a cuenta: el retiro salió cuando se vendió (2026-11-12).
        session.flush()
        return prestamo

    from pos_uniformes.services.cajon.retiros_service import registrar_retiro

    registrar_retiro(
        session,
        monto=Decimal(str(prestamo.monto)),
        motivo=f"Préstamo a {prestamo.employee_name or prestamo.employee_code}",
        creado_por=str(quien),
        revisar_repetido=False,
        prestamo_id=prestamo.id,   # ligado por columna (2026-11-12)
    )
    session.flush()
    return prestamo


def _revisar_al_aprobar(session: Session, prestamo: PrestamoEmpleada) -> None:
    """El tope se revisó cuando lo pidió; aprobarlo días después lo daba por
    bueno aunque ya le hubieran pagado (el tope vuelve a cero) o ya no
    trabajara aquí (auditoría 2026-11-07, sección 5)."""
    from pos_uniformes.database.models import Empleada

    nombre = prestamo.employee_name or prestamo.employee_code
    empleada = session.scalar(select(Empleada).where(Empleada.codigo == str(prestamo.employee_code)))
    if empleada is not None and not empleada.activo:
        raise NoSePuede(f"{nombre} ya no está activa: no se le puede prestar. Recházalo.")
    monto = Decimal(str(prestamo.monto))
    tope = tope_para(session, prestamo.employee_code)
    otros = comprometido(session, prestamo.employee_code) - monto
    disponible = max(tope - otros, Decimal("0.00")).quantize(_CENT)
    if monto > disponible:
        raise NoSePuede(
            f"Ya no cabe: hoy lo más que se le puede prestar a {nombre} son ${disponible:,.2f} "
            f"(el 70% de lo que lleva ganado, ${tope:,.2f}, menos lo que ya debe). "
            "Lo pidió antes; desde entonces le pagaron o pidió más. Recházalo y que lo pida otra vez."
        )


def rechazar(session: Session, prestamo_id: int, *, quien: str) -> PrestamoEmpleada:
    prestamo = _pedido(session, prestamo_id)
    prestamo.estado = RECHAZADO
    prestamo.resuelto_por = str(quien)
    prestamo.resuelto_at = _ahora()
    session.add(prestamo)
    from pos_uniformes.services.nomina import compra_a_cuenta_service as cac

    cac.al_rechazar(session, prestamo)   # sin autorizar se paga en caja
    session.flush()
    return prestamo


def marcar_cobrados(
    session: Session,
    employee_code: str,
    *,
    pago_id: int | None = None,
    cubierto: Decimal | None = None,
    hasta=None,
) -> Decimal:
    """Al pagarle, los préstamos aprobados quedan saldados. Devuelve cuánto.

    `cubierto` es lo que el pago ALCANZÓ a cubrir. El total de un pago no baja
    de cero, así que un préstamo más grande que el sueldo no se cobra completo
    y lo que falta tiene que seguir debiéndose: marcarlo todo como cobrado
    perdonaba la diferencia sin que nadie lo decidiera (bug 2026-10-04).

    Se saldan los más viejos primero. El que queda a medias se PARTE: la mitad
    cobrada queda como fila saldada (con el rastro del pago) y el préstamo
    original se queda con lo que falta, esperando el siguiente pago. Así la
    suma de lo que debe sigue siendo la correcta y no se pierde la historia.

    Sin `cubierto` se cobra todo, como antes.
    """
    restante = None if cubierto is None else max(Decimal(str(cubierto)), Decimal("0.00"))
    total = Decimal("0.00")
    for p in por_cobrar(session, employee_code, hasta):
        monto = Decimal(str(p.monto))
        if restante is not None and restante <= 0:
            break   # el pago se acabó: lo demás sigue debiéndose
        if restante is None or restante >= monto:
            p.estado = COBRADO
            p.cobrado_at = _ahora()
            p.pago_id = pago_id
            session.add(p)
            total += monto
            if restante is not None:
                restante -= monto
            continue
        # Alcanzó para una parte: la parte cobrada se va a su propia fila y el
        # préstamo se queda con el resto (mismo id, misma fecha: es la misma deuda).
        parte = restante.quantize(_CENT)
        session.add(PrestamoEmpleada(
            employee_code=p.employee_code,
            employee_name=p.employee_name,
            monto=parte,
            motivo=(f"{p.motivo} (parte del #{p.id})" if p.motivo else f"parte del #{p.id}")[:200],
            estado=COBRADO,
            resuelto_por=p.resuelto_por,
            resuelto_at=p.resuelto_at,
            pago_id=pago_id,
            cobrado_at=_ahora(),
            created_at=p.created_at,
            cobrar_desde=p.cobrar_desde,
            # La parte es de la misma deuda: mismo tipo, misma venta, y apunta
            # a su original por columna (2026-11-12). El «(parte del #N)» del
            # motivo se queda solo para leerlo.
            tipo=p.tipo or TIPO_PRESTAMO,
            libreta_venta_id=p.libreta_venta_id,
            origen_id=p.id,
        ))
        p.monto = (monto - parte).quantize(_CENT)
        session.add(p)
        total += parte
        restante = Decimal("0.00")
    session.flush()
    return total


def regresar_cobrados(session: Session, pago_id: int) -> Decimal:
    """Deshacer un pago regresa la deuda que ese pago había cobrado.

    `deshacer_pago` borraba el pago y la columna `pago_id` del préstamo se
    quedaba en NULL (ondelete SET NULL), pero el préstamo seguía «cobrado»:
    al volver a pagarle recibía el sueldo completo y la deuda se perdía sin
    que nadie lo decidiera (auditoría 2026-11-07).

    Lo inverso de `marcar_cobrados`: un préstamo saldado entero vuelve a
    «aprobado» (se le cobra en el siguiente pago); una PARTE cobrada se suma de
    regreso al préstamo del que salió, y si ese ya no estuviera pendiente, la
    parte misma vuelve a ser deuda. Devuelve cuánto se regresó.

    La parte encuentra su original por `origen_id` (2026-11-12), ya no por el
    «(parte del #N)» del motivo."""
    total = Decimal("0.00")
    cobrados = session.scalars(
        select(PrestamoEmpleada).where(PrestamoEmpleada.pago_id == int(pago_id), PrestamoEmpleada.estado == COBRADO)
    ).all()
    for p in cobrados:
        monto = Decimal(str(p.monto))
        total += monto
        origen = session.get(PrestamoEmpleada, int(p.origen_id)) if p.origen_id is not None else None
        if origen is not None and origen.estado == APROBADO and origen.employee_code == p.employee_code:
            origen.monto = (Decimal(str(origen.monto)) + monto).quantize(_CENT)
            session.add(origen)
            session.delete(p)
            continue
        p.estado = APROBADO
        p.cobrado_at = None
        p.pago_id = None
        session.add(p)
    session.flush()
    return total.quantize(_CENT)


def _pedido(session: Session, prestamo_id: int) -> PrestamoEmpleada:
    prestamo = session.get(PrestamoEmpleada, int(prestamo_id))
    if prestamo is None:
        raise NoSePuede("Ese préstamo ya no existe.")
    if prestamo.estado != PEDIDO:
        raise NoSePuede(f"Ese préstamo ya está {prestamo.estado}.")
    return prestamo
