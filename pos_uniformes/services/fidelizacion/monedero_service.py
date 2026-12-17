"""Monedero de clientes: saldo de fidelización en MXN (cashback).

Única fuente de reglas del monedero: la UI del kiosko, la Libreta y la
administración del POS llaman aquí y nunca tocan saldos por su cuenta.

Cómo se lleva el dinero
-----------------------
- Libro de movimientos (`monedero_movimiento`): créditos en positivo
  (cashback, devolución de canje, ajuste a favor) y débitos en negativo
  (canje, reversa de cashback, expiración, ajuste en contra). Nada se edita
  ni se borra; se compensa con un movimiento nuevo.
- Cada crédito vence a los 12 meses de CALENDARIO de acreditado
  (`sumar_meses`): el 31 de marzo vence el 31 de marzo del año siguiente, y
  un 29 de febrero vence el 28 de febrero.
- Cada débito dice qué créditos consumió (`monedero_aplicacion`), primero los
  que vencen antes. Por eso el saldo disponible es exacto en cualquier
  momento: Σ (crédito − lo aplicado) de los créditos no vencidos.
- El saldo NO es un campo. La fila de `monedero` solo se bloquea
  (`SELECT … FOR UPDATE`) para que dos canjes no gasten el mismo peso.

Idempotencia: todo movimiento lleva una `idempotency_key` única derivada de
algo persistente (el `operacion_uuid` de la venta, el id del crédito que
vence, etc.). Repetir una operación devuelve el movimiento ya hecho.

Las funciones NO hacen commit: lo hace quien llama, para que la venta, el
canje y el cashback queden en la misma transacción.
"""

from __future__ import annotations

import calendar
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from pos_uniformes.database.models import (
    Cliente,
    LibretaVenta,
    Membresia,
    Monedero,
    MonederoAplicacion,
    MonederoConfig,
    MonederoMovimiento,
    Programa,
    RolUsuario,
    Usuario,
)

logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")
_CERO = Decimal("0.00")

MESES_VIGENCIA = 12

# Tipos de movimiento
CASHBACK = "cashback"
CANJE = "canje"
DEVOLUCION_CANJE = "devolucion_canje"
REVERSA_CASHBACK = "reversa_cashback"
EXPIRACION = "expiracion"
AJUSTE_ABONO = "ajuste_abono"
AJUSTE_CARGO = "ajuste_cargo"

TIPOS_CREDITO = (CASHBACK, DEVOLUCION_CANJE, AJUSTE_ABONO)
TIPOS_DEBITO = (CANJE, REVERSA_CASHBACK, EXPIRACION, AJUSTE_CARGO)

ETIQUETAS_TIPO = {
    CASHBACK: "Cashback",
    CANJE: "Pago con saldo",
    DEVOLUCION_CANJE: "Devolución de saldo",
    REVERSA_CASHBACK: "Reversa de cashback",
    EXPIRACION: "Vencimiento",
    AJUSTE_ABONO: "Ajuste a favor",
    AJUSTE_CARGO: "Ajuste en contra",
}

# Estados del monedero
ACTIVO = "activo"
BLOQUEADO = "bloqueado"
CERRADO = "cerrado"
ESTADOS = (ACTIVO, BLOQUEADO, CERRADO)

MENSAJE_SIN_CONEXION = "Para utilizar tu saldo, la terminal debe estar conectada al servidor."


# ─── Errores ─────────────────────────────────────────────────────────────


class MonederoError(Exception):
    """Algo que el monedero no permite; el mensaje es para la pantalla."""


class SaldoInsuficiente(MonederoError):
    pass


class MonederoNoActivo(MonederoError):
    pass


class CashbackYaGastado(MonederoError):
    """La reversa dejaría el saldo negativo: requiere un ajuste autorizado."""


class SinPermiso(PermissionError):
    pass


class OperacionConMonedero(MonederoError):
    """La venta movió el monedero: no se borra, se anula desde el POS."""


# ─── Reglas puras ────────────────────────────────────────────────────────


def _d(valor) -> Decimal:
    return Decimal(str(valor if valor is not None else "0")).quantize(_CENT)


def sumar_meses(momento: datetime, meses: int) -> datetime:
    """Suma meses de calendario. Si el día no existe en el mes destino, cae en
    el último día de ese mes (31-mar + 1 mes = 30-abr; 29-feb + 12 = 28-feb)."""
    total = momento.month - 1 + int(meses)
    anio = momento.year + total // 12
    mes = total % 12 + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    return momento.replace(year=anio, month=mes, day=dia)


def vencimiento_de(acreditado: datetime) -> datetime:
    return sumar_meses(acreditado, MESES_VIGENCIA)


def texto_vigencia_ticket(meses: int = MESES_VIGENCIA) -> str:
    """La leyenda del ticket que le dice al cliente que su Monedero vence.

    Daniel, 2026-11-12 («solucionemos estos»): la vigencia solo se veía en
    pantalla. Sale de MESES_VIGENCIA, la misma que usa `vencimiento_de`, para
    que el papel nunca diga otra cosa que la regla."""
    unidad = "mes" if int(meses) == 1 else "meses"
    return f"Tu Monedero vence {int(meses)} {unidad} después de cada compra"


def texto_vigencia_cambio(meses: int = MESES_VIGENCIA) -> str:
    """La leyenda del ticket de cambio cuando lo a favor entra al Monedero.

    En un cambio no hubo «compra»: lo a favor es un abono nuevo y vence a los
    MESES_VIGENCIA de hoy (Daniel, 2026-11-12: «sí, aplica las tres»)."""
    unidad = "mes" if int(meses) == 1 else "meses"
    return f"Este saldo vence en {int(meses)} {unidad}"


def importe_elegible(monto_total, monto_monedero=None) -> Decimal:
    """Lo que genera cashback: el total ya con descuentos y redondeo, menos lo
    pagado con el propio monedero. Nunca negativo."""
    elegible = _d(monto_total) - _d(monto_monedero)
    return elegible if elegible > _CERO else _CERO


def base_sin_comision_tarjeta(libreta_venta, base) -> tuple[Decimal, bool]:
    """Regla B (Daniel, 2026-11-12): si se pagó con tarjeta, el Monedero se
    gana sobre lo que deja la terminal. Lo pagado con saldo no pasa por la
    terminal, así que la comisión es solo sobre el resto. La misma cuenta
    que el motor (`base_monedero_con_comision`), para que el ticket y el
    abono digan lo mismo. Devuelve (base, si se le quitó comisión)."""
    base = _d(base)
    if not getattr(libreta_venta, "pago_tarjeta", False) or base <= 0:
        return base, False
    from pos_uniformes.services.beneficios.motor import base_monedero_con_comision
    from pos_uniformes.services.libreta.libreta_service import aplicar_comision_terminal

    pagado = importe_elegible(libreta_venta.monto_total, getattr(libreta_venta, "monto_monedero", None))
    if pagado <= 0:
        return base, False
    comision = max(pagado - aplicar_comision_terminal(pagado), _CERO)
    if comision <= 0:
        return base, False
    return base_monedero_con_comision(base, pagado, comision), True


def base_cashback_legada(libreta_venta, excluir_playeras: bool | None = None) -> tuple[Decimal, bool]:
    """La cuenta de antes del motor: (lo cobrado − el saldo − lo rebajado −
    las playeras de la promo 3pz), luego sin la comisión de la terminal. Solo
    para ventas SIN fotografía (ventas viejas o cobradas con el cálculo de
    respaldo).

    `excluir_playeras`: None sigue la fecha de la venta (desde el 13/11/2026
    la playera no gana); True/False fuerza una de las dos cuentas (para ver
    con cuál se abonó una venta, cambio_service)."""
    pagado = importe_elegible(libreta_venta.monto_total, getattr(libreta_venta, "monto_monedero", None))
    # E7: lo cobrado en Oferta o Liquidación no genera Monedero.
    from pos_uniformes.services.rebaja_service import importe_rebajado
    from pos_uniformes.services.deportivo import sports_uniform_pricing_service as spp

    detalle = getattr(libreta_venta, "detalle", None) or []
    sin_monedero = importe_rebajado(detalle)
    if excluir_playeras is None:
        excluir_playeras = spp.playera_3pz_sin_monedero_en(getattr(libreta_venta, "created_at", None))
    if excluir_playeras:
        # 2026-11-13 (Daniel: «Solo la playera»): la playera a $100 del 3pz
        # tampoco. Una venta de antes se queda con la cuenta de entonces.
        # Como el motor, solo se resta lo que la playera pagó SIN saldo: el
        # saldo que cae en ella ya se restó arriba (si no, se restaba dos
        # veces y el abono salía menor que el «ganaste» del ticket).
        sin_monedero += parte_sin_saldo(
            spp.importe_playeras_promo_3pz(detalle), libreta_venta.monto_total, pagado
        )
    base = max(pagado - sin_monedero, _CERO)
    return base_sin_comision_tarjeta(libreta_venta, base)


def parte_sin_saldo(importe, total, pagado) -> Decimal:
    """De `importe` (parte de una venta de `total`), lo que se pagó sin saldo
    cuando de ese total se pagaron `pagado` sin saldo: el saldo se reparte en
    proporción, como en el motor (2026-11-13)."""
    importe, total, pagado = _d(importe), _d(total), _d(pagado)
    if importe <= 0:
        return _CERO
    if total <= 0 or pagado >= total:
        return importe.quantize(_CENT)
    return min((importe * pagado / total).quantize(_CENT), importe).quantize(_CENT)


def _base_del_calculo(calc: dict, libreta_venta) -> tuple[Decimal, bool] | None:
    """(base, con comisión de tarjeta) de UN cálculo plano del motor, o None
    si no sirve para esta venta (no trae la parte del Monedero, o no
    describe lo que se guardó: otro total, otro saldo, otro medio de pago,
    o una base mayor que lo que se pagó sin saldo)."""
    from pos_uniformes.services.beneficios.motivos import MONEDERO_SIN_COMISION
    from pos_uniformes.services.beneficios.motor import base_monedero_con_comision

    parte = calc.get("monedero")
    if not isinstance(parte, dict) or parte.get("base") in (None, ""):
        if parte is None and _bloqueo_elegido(calc) and _mismo_total_y_saldo(calc, libreta_venta):
            # 2026-11-12, Daniel, a «Mayorista que eligió mayoreo y ninguna
            # prenda calificó: ¿gana Monedero o no?»: «no». El motor bloqueó
            # el Monedero por lo que se eligió (mayoreo, o precio de
            # empleada): base 0, no se cae a la cuenta de antes. Antes el
            # ticket decía «no suma Monedero» y el servidor abonaba igual.
            # Aquí NO se pide el mismo medio de pago: la elección no depende
            # de cómo se pagó, y el dueño puede corregir «pagó con tarjeta»
            # después (cambiar_pago_tarjeta no toca la fotografía); si no,
            # acreditar_faltantes le reponía el Monedero con la cuenta de antes.
            return _CERO, False
        return None
    if not _describe_la_venta(calc, libreta_venta):
        return None
    total, saldo = _d(calc.get("total")), _d(calc.get("saldo_usado"))
    pagado = importe_elegible(total, saldo)
    base = max(_d(parte["base"]), _CERO)
    if base > pagado:
        # 2026-11-12: desde que la base del motor manda también sin saldo ya
        # no hay max()/min() contra la cuenta de antes que la acote. Una
        # fotografía que dice ganar sobre más de lo que entró (kiosko con
        # error, cola alterada) no describe esta venta: cuenta de antes.
        return None
    comision = _d(calc.get("comision_tarjeta"))
    if comision > 0 and base > 0 and MONEDERO_SIN_COMISION not in (calc.get("motivos_ticket") or ()):
        # Fotografía de un kiosko de antes de la regla B (2026-11-12): su
        # motor todavía no le quitaba la comisión a la base. Se le quita aquí,
        # una sola vez, con la misma cuenta del motor de hoy.
        base = base_monedero_con_comision(base, pagado, comision)
    return base, comision > 0 and _con_tarjeta(calc)


# Motivos con los que el motor le quita el Monedero a una venta por lo que se
# ELIGIÓ en ella (2026-11-12): el Mayorista que pidió precio de mayoreo (C4,
# aunque ninguna prenda calificara) y el precio de empleada (D1). Una venta
# con fotografía válida y uno de estos motivos no gana Monedero.
# No entran SIN_PROGRAMA (un kiosko sin conexión puede no conocer el programa
# del cliente: lo decide la tasa de la base) ni CLIENTE_INACTIVO (lo decide el
# estado del monedero en la base al abonar, no lo que vio el kiosko).
def _bloqueo_elegido(calc: dict) -> bool:
    from pos_uniformes.services.beneficios.motivos import EMPLEADA_SIN_MONEDERO, MAYOREO_SIN_MONEDERO

    elegidos = {MAYOREO_SIN_MONEDERO, EMPLEADA_SIN_MONEDERO}
    return any(m in elegidos for m in (calc.get("motivos_ticket") or ()))


def _con_tarjeta(calc: dict) -> bool:
    return any(
        isinstance(p, dict) and p.get("medio") == "tarjeta" and _d(p.get("importe")) > 0
        for p in calc.get("pagos") or ()
    )


def _mismo_total_y_saldo(calc: dict, libreta_venta) -> bool:
    """Si el cálculo trae el mismo total y el mismo saldo que lo que se guardó
    (sin mirar el medio de pago)."""
    total, saldo = _d(calc.get("total")), _d(calc.get("saldo_usado"))
    return total == _d(libreta_venta.monto_total) and saldo == _d(getattr(libreta_venta, "monto_monedero", None))


def _describe_la_venta(calc: dict, libreta_venta) -> bool:
    """Si el cálculo es de ESTA venta: mismo total, mismo saldo y mismo medio
    de pago que lo que se guardó."""
    if not _mismo_total_y_saldo(calc, libreta_venta):
        return False
    pagado = importe_elegible(_d(calc.get("total")), _d(calc.get("saldo_usado")))
    return not (pagado > 0 and _con_tarjeta(calc) != bool(getattr(libreta_venta, "pago_tarjeta", False)))


def base_cashback_de_venta(libreta_venta) -> tuple[Decimal, bool]:
    """Sobre cuánto gana Monedero una venta, y si se le quitó la comisión de
    la tarjeta (2026-11-12).

    Una sola cuenta: la del motor de beneficios. Si la venta trae su
    fotografía (`libreta_venta.calculo`), la base es la del motor, que ya
    excluye las prendas rebajadas, reparte el saldo usado entre renglones y
    quita la comisión de la terminal (regla B). Antes el servidor hacía su
    propia cuenta (cobrado − saldo − rebajado) y, cuando se pagaba con saldo
    una compra con prendas rebajadas, restaba dos veces el saldo que caía en
    esas prendas: prenda normal $100 + Liquidación $100 pagando $100 con
    saldo daba base $0 en vez de $50, y el ticket decía otra cosa.

    Primero el cálculo del servidor (con el cliente y el saldo de la base),
    luego el del kiosko. Sin fotografía que sirva (venta vieja, cobrada con
    el cálculo de respaldo, de otro total/saldo/medio de pago, o dañada), la
    cuenta de antes (`base_cashback_legada`).

    La base del motor manda SIEMPRE que haya fotografía, con o sin saldo
    (2026-11-12). Sin saldo, las dos cuentas solo difieren en los centavos
    del redondeo de la tienda (R1) que le tocan a una prenda rebajada: el
    motor los deja fuera de la base y la cuenta de antes los contaba.
    Daniel decidió: «los centavos no ganan». Por eso ya no hay max() contra
    la cuenta de antes: el ticket (que imprime la base del motor) y el abono
    dicen lo mismo.

    Si la fotografía de esta venta dice que el motor bloqueó el Monedero por
    lo que se eligió (MAYOREO_SIN_MONEDERO, EMPLEADA_SIN_MONEDERO), la base
    es 0 (2026-11-12, Daniel: el Mayorista que eligió mayoreo y ninguna
    prenda calificó «no» gana Monedero). Así tampoco lo repone
    `acreditar_faltantes`."""
    del_motor = _base_de_la_fotografia(libreta_venta)
    if del_motor is not None:
        return del_motor
    return base_cashback_legada(libreta_venta)


def _base_de_la_fotografia(libreta_venta) -> tuple[Decimal, bool] | None:
    foto = getattr(libreta_venta, "calculo", None)
    if isinstance(foto, dict):
        servidor = foto.get("servidor")
        candidatos = [servidor.get("calculo") if isinstance(servidor, dict) else None, foto.get("calculo")]
        for calc in candidatos:
            if not isinstance(calc, dict):
                continue
            try:
                resultado = _base_del_calculo(calc, libreta_venta)
            except (ArithmeticError, TypeError, ValueError):
                # Fotografía dañada: no tumba el abono, se usa la cuenta de antes.
                logger.warning("Monedero: fotografía ilegible en la venta %s", getattr(libreta_venta, "id", None))
                resultado = None
            if resultado is not None:
                return resultado
    return None


def calcular_cashback(importe, tasa) -> Decimal:
    """Cashback = importe × tasa %, truncado al centavo (nunca se da de más)."""
    if tasa is None:
        return _CERO
    tasa = Decimal(str(tasa))
    importe = _d(importe)
    if tasa <= 0 or importe <= 0:
        return _CERO
    return (importe * tasa / Decimal("100")).quantize(_CENT, rounding=ROUND_DOWN)


#: Desde cuándo con tarjeta se gana la mitad del % (Daniel, 2026-12-01). Las
#: ventas de antes se quedan con la tasa con la que ganaron: si se vuelven a
#: calcular (abono faltante, corrección de la forma de pago), no cambian.
DESDE_MITAD_CON_TARJETA = date(2026, 12, 2)


def mitad_con_tarjeta_en(momento: datetime | None) -> bool:
    """¿La regla de la mitad con tarjeta aplica a una venta de `momento`? Sin fecha, sí."""
    if not isinstance(momento, datetime):
        return True
    dia = (momento.astimezone() if momento.tzinfo else momento).date()
    return dia >= DESDE_MITAD_CON_TARJETA


def tasa_segun_pago(tasa, pago_tarjeta: bool, momento: datetime | None = None) -> Decimal:
    """El % que se abona a una venta pagada toda con tarjeta o toda sin ella:
    con tarjeta, la mitad del % del programa (Daniel, 2026-12-01, «La mitad
    del % de su programa»). La misma cuenta que el motor
    (`tasa_monedero_segun_pago`), para que el ticket y el abono digan lo mismo."""
    tasa = _d(tasa)
    if not pago_tarjeta or not mitad_con_tarjeta_en(momento):
        return tasa
    from pos_uniformes.services.beneficios.contrato import ReglasCtx
    from pos_uniformes.services.beneficios.motor import tasa_monedero_segun_pago

    return tasa_monedero_segun_pago(tasa, Decimal("1"), Decimal("1"), ReglasCtx.fraccion_monedero_tarjeta)


def _tasa_de_la_venta(libreta_venta, tasa_programa) -> Decimal:
    """La tasa del programa ajustada por cómo se pagó ESTA venta (lo pagado
    con saldo no cuenta: si todo fue con saldo, no hay tarjeta de por medio)."""
    pagado = importe_elegible(libreta_venta.monto_total, getattr(libreta_venta, "monto_monedero", None))
    con_tarjeta = bool(getattr(libreta_venta, "pago_tarjeta", False)) and pagado > 0
    return tasa_segun_pago(tasa_programa, con_tarjeta, _con_zona(getattr(libreta_venta, "created_at", None)))


def _al_medio_peso_hacia_arriba(monto: Decimal) -> Decimal:
    """Siguiente múltiplo de $0.50 (o el mismo si ya lo es)."""
    medios = (monto * 2).to_integral_value(rounding="ROUND_CEILING")
    return (medios / 2).quantize(_CENT)


def canje_ajustado(total, disponible, deseado=None) -> Decimal:
    """Cuánto saldo se puede usar en una venta.

    Nunca más que el saldo disponible, el total de la venta, ni lo que pidió
    la clienta. Y se ajusta para que lo que queda por cobrar en efectivo o
    tarjeta caiga en la regla de redondeo de la tienda (pesos o medios
    pesos): si el monedero pagara $37.42, la empleada tendría que cobrar
    centavos que la tienda no maneja."""
    total = _d(total)
    tope = min(_d(disponible), total)
    if deseado is not None:
        tope = min(tope, _d(deseado))
    if tope <= 0:
        return _CERO
    if tope >= total:
        return total
    resto = _al_medio_peso_hacia_arriba(total - tope)
    canje = (total - resto).quantize(_CENT)
    return canje if canje > 0 else _CERO


@dataclass(frozen=True)
class OpcionesSaldo:
    """Los botones de «Usar saldo» (Daniel, 2026-12-02: «Todo / Mitad / Otro
    monto»). Cada monto ya viene ajustado con `canje_ajustado`: es lo que de
    verdad se usaría, y lo que queda por cobrar cae en pesos o medios pesos."""

    todo: Decimal    # lo más que se puede usar en esta venta
    mitad: Decimal   # la mitad de `todo`, ajustada; 0 si no tiene caso


def opciones_saldo(total, disponible) -> OpcionesSaldo:
    """Montos para los botones Todo y Mitad (pura).

    «Mitad» es la mitad de lo que se usaría con «Todo» (no la del saldo):
    con saldo de $500 y compra de $300, Todo = $300 y Mitad = $150. Si la
    mitad ajustada sale en cero o igual a Todo, no tiene caso y va en 0."""
    todo = canje_ajustado(total, disponible)
    if todo <= 0:
        return OpcionesSaldo(_CERO, _CERO)
    mitad = canje_ajustado(total, disponible, (todo / 2).quantize(_CENT))
    if mitad <= 0 or mitad >= todo:
        mitad = _CERO
    return OpcionesSaldo(todo, mitad)


def revisar_monto_saldo(total, disponible, monto) -> tuple[Decimal | None, str | None]:
    """El monto que la empleada tecleó en «Otro monto» (pura).

    Devuelve (lo que de verdad se usaría, None) o (None, por qué no). Si
    pide más de lo que se puede, se le dice el máximo en vez de recortarlo
    en silencio."""
    try:
        monto = _d(monto)
    except Exception:  # noqa: BLE001 — texto que no es número
        return None, "Escribe un monto."
    if monto <= 0:
        return None, "Escribe un monto mayor a $0."
    todo = canje_ajustado(total, disponible)
    if monto > todo:
        return None, f"Lo más que puede usar en esta compra es ${todo:,.2f}."
    usado = canje_ajustado(total, disponible, monto)
    if usado <= 0:
        return None, "Ese monto es muy chico: lo que queda por cobrar no cae en pesos o medios pesos."
    return usado, None


# ─── Quién usa el saldo ──────────────────────────────────────────────────

#: Cuántas veces se puede fallar el teléfono antes de no dejar usar el saldo
#: de ese cliente en la venta en curso.
INTENTOS_TITULAR = 3


def _digitos(texto) -> str:
    return "".join(ch for ch in str(texto or "") if ch.isdigit())


def titular_por_telefono(telefono_normalizado, telefono, ultimos4) -> bool | None:
    """¿Los 4 dígitos que dio son los últimos de su teléfono? (pura)

    Daniel, 2026-12-02 («hazlo», revisión del Monedero, hueco 2): el QR del
    cliente es solo su código (`CLI-000123`), consecutivo, y se puede
    teclear. Para USAR saldo ahora se pide además lo que solo sabe el
    titular: los últimos 4 dígitos de su teléfono.

    None si el cliente no tiene un teléfono con al menos 4 dígitos (entonces
    lo autoriza el dueño con su PIN)."""
    registrado = _digitos(telefono_normalizado) or _digitos(telefono)
    if len(registrado) < 4:
        return None
    dados = _digitos(ultimos4)
    return len(dados) == 4 and registrado[-4:] == dados


def titular_de_cliente(session, cliente_id: int, ultimos4) -> bool | None:
    """`titular_por_telefono` con el teléfono que hay en la base."""
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        return False
    return titular_por_telefono(cliente.telefono_normalizado, cliente.telefono, ultimos4)


def tiene_telefono(session, cliente_id: int) -> bool:
    return titular_de_cliente(session, cliente_id, "") is not None


# ─── Configuración ───────────────────────────────────────────────────────


def config_vigente(session, momento: datetime | None = None) -> MonederoConfig | None:
    """La última configuración vigente en `momento` (habilitada o no)."""
    momento = momento or datetime.now(timezone.utc)
    return session.scalars(
        select(MonederoConfig)
        .where(MonederoConfig.vigente_desde <= momento)
        .order_by(MonederoConfig.vigente_desde.desc(), MonederoConfig.id.desc())
        .limit(1)
    ).first()


def tasa_vigente(session, momento: datetime | None = None) -> Decimal | None:
    """La tasa de cashback vigente, o None si no hay o está deshabilitado.

    Sin tasa configurada el cashback queda apagado: nunca se asume un %."""
    config = config_vigente(session, momento)
    if config is None or not config.habilitado:
        return None
    tasa = Decimal(str(config.tasa_cashback))
    return tasa if tasa > 0 else None


#: Estados en los que una membresía estuvo vigente en algún momento: la que
#: sigue activa y las que terminaron (con `hasta`). Las propuestas pendientes o
#: rechazadas nunca dieron programa.
_ESTADOS_QUE_FUERON_VIGENTES = ("activa", "reemplazada", "cancelada", "vencida")


def programa_en(session, cliente_id: int, momento: datetime | None = None) -> Programa | None:
    """El programa del que el cliente era miembro en `momento` (o None)."""
    momento = _ahora(momento)
    return session.scalars(
        select(Programa)
        .join(Membresia, Membresia.programa_id == Programa.id)
        .where(
            Membresia.cliente_id == int(cliente_id),
            Membresia.estado.in_(_ESTADOS_QUE_FUERON_VIGENTES),
            Membresia.desde.is_not(None),
            Membresia.desde <= momento,
            or_(Membresia.hasta.is_(None), Membresia.hasta > momento),
        )
        .order_by(Membresia.desde.desc(), Membresia.id.desc())
        .limit(1)
    ).first()


def tasa_para_cliente(session, cliente_id: int | None, momento: datetime | None = None) -> Decimal | None:
    """E5-A (2026-11-10): el % que va al Monedero es el del programa del
    cliente en `momento` (Club 5, Leal 10, Profesional 13, Mayorista 15).

    None si el Monedero está apagado (la configuración general sigue siendo
    el interruptor), si el cliente no tiene programa o si su programa da 0 %."""
    if cliente_id is None or tasa_vigente(session, momento) is None:
        return None
    return _tasa_del_programa(programa_en(session, cliente_id, momento))


def _tasa_del_programa(programa: Programa | None) -> Decimal | None:
    """El % al Monedero de un programa ya leído (sin ir a la base)."""
    if programa is None:
        return None
    tasa = Decimal(str(programa.tasa_monedero or 0))
    return tasa if tasa > 0 else None


def descuento_disponible(session, cliente_id: int | None, momento: datetime | None = None) -> Decimal | None:
    """E5-A: el % que el cliente puede tomar como descuento en lugar de
    Monedero (solo programas con `permite_descuento`, hoy Mayorista). No
    depende del interruptor del Monedero: es su precio de mayoreo."""
    if cliente_id is None:
        return None
    return _descuento_del_programa(programa_en(session, cliente_id, momento))


def _descuento_del_programa(programa: Programa | None) -> Decimal | None:
    """El % de descuento de un programa ya leído (solo los que lo permiten)."""
    if programa is None or not programa.permite_descuento:
        return None
    tasa = Decimal(str(programa.tasa_monedero or 0))
    return tasa if tasa > 0 else None


@dataclass(frozen=True)
class BeneficiosCliente:
    """Programa, % al Monedero y % de descuento del cliente en un momento."""

    programa: Programa | None
    tasa: Decimal | None
    descuento: Decimal | None


def beneficios_de_cliente(session, cliente_id: int, momento: datetime | None = None) -> BeneficiosCliente:
    """Lo mismo que `programa_en` + `tasa_para_cliente` + `descuento_disponible`,
    pero leyendo el programa UNA vez (2026-12-06, Daniel: «hay que optimizar»).

    Antes cada una iba a la base por su cuenta: tres lecturas iguales del
    programa por cliente. Las reglas son las mismas funciones de arriba."""
    momento = _ahora(momento)
    programa = programa_en(session, cliente_id, momento)
    tasa = None if tasa_vigente(session, momento) is None else _tasa_del_programa(programa)
    return BeneficiosCliente(programa, tasa, _descuento_del_programa(programa))


def guardar_config(session, *, tasa, habilitado: bool, usuario_id: int, nota: str | None = None) -> MonederoConfig:
    """Agrega una configuración nueva (las anteriores se conservan: son la
    bitácora). Solo ADMIN. Aplica a ventas desde este momento."""
    _validar_admin(session, usuario_id)
    tasa = Decimal(str(tasa)).quantize(_CENT)
    if tasa < 0 or tasa > 100:
        raise MonederoError("La tasa de cashback debe estar entre 0 y 100 %.")
    if habilitado and tasa <= 0:
        raise MonederoError("Para habilitar el cashback hace falta una tasa mayor a 0 %.")
    config = MonederoConfig(
        tasa_cashback=tasa,
        habilitado=bool(habilitado),
        vigente_desde=datetime.now(timezone.utc),
        usuario_id=int(usuario_id),
        nota=(nota or "").strip()[:200] or None,
    )
    session.add(config)
    session.flush()
    return config


# ─── Permisos ────────────────────────────────────────────────────────────


def _validar_admin(session, usuario_id: int | None) -> Usuario:
    usuario = session.get(Usuario, int(usuario_id)) if usuario_id is not None else None
    if usuario is None or not usuario.activo or usuario.rol != RolUsuario.ADMIN:
        raise SinPermiso("Solo un administrador puede hacer esta operación del monedero.")
    return usuario


# ─── Monedero ────────────────────────────────────────────────────────────


def monedero_de_cliente(session, cliente_id: int, *, bloquear: bool = False) -> Monedero | None:
    stmt = select(Monedero).where(Monedero.cliente_id == int(cliente_id))
    if bloquear:
        stmt = stmt.with_for_update()
    return session.scalars(stmt).first()


def _obtener_o_crear(session, cliente_id: int) -> Monedero:
    """El monedero del cliente, bloqueado; se crea la primera vez que gana
    cashback (no se asigna a todos los clientes de golpe)."""
    monedero = monedero_de_cliente(session, cliente_id, bloquear=True)
    if monedero is not None:
        return monedero
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise MonederoError("El cliente no existe.")
    try:
        with session.begin_nested():
            session.add(Monedero(cliente_id=int(cliente_id), estado=ACTIVO))
            session.flush()
    except IntegrityError:
        # Otra terminal lo creó al mismo tiempo: se usa el suyo.
        pass
    monedero = monedero_de_cliente(session, cliente_id, bloquear=True)
    if monedero is None:  # pragma: no cover — no debería pasar
        raise MonederoError("No se pudo abrir el monedero del cliente.")
    return monedero


def _ahora(momento: datetime | None) -> datetime:
    momento = momento or datetime.now(timezone.utc)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento


def _con_zona(momento: datetime | None) -> datetime | None:
    if momento is None:
        return None
    return momento if momento.tzinfo is not None else momento.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class CreditoRestante:
    movimiento: MonederoMovimiento
    restante: Decimal

    @property
    def expira_at(self) -> datetime | None:
        return _con_zona(self.movimiento.expira_at)


def _creditos(session, monedero_id: int | None) -> list[CreditoRestante]:
    """Cada crédito con lo que le queda (monto − lo que ya consumieron).

    `monedero_id` None: los créditos de TODOS los monederos en una sola
    consulta (para el reporte).

    2026-12-02 (Daniel, «vamos a lo seguro»): la suma de lo aplicado se
    filtra por monedero ANTES de agrupar. Antes se sumaban las aplicaciones
    de toda la tienda en cada consulta de saldo y luego se tomaban las de un
    cliente; el resultado es el mismo, pero crecía con todo el libro."""
    credito = MonederoMovimiento.__table__.alias("credito_aplicado")
    aplicado = (
        select(MonederoAplicacion.credito_id, func.coalesce(func.sum(MonederoAplicacion.monto), 0).label("aplicado"))
        .join(credito, credito.c.id == MonederoAplicacion.credito_id)
    )
    if monedero_id is not None:
        aplicado = aplicado.where(credito.c.monedero_id == int(monedero_id))
    aplicado = aplicado.group_by(MonederoAplicacion.credito_id).subquery()
    stmt = (
        select(MonederoMovimiento, func.coalesce(aplicado.c.aplicado, 0))
        .outerjoin(aplicado, aplicado.c.credito_id == MonederoMovimiento.id)
        .where(MonederoMovimiento.tipo.in_(TIPOS_CREDITO))
        .order_by(MonederoMovimiento.expira_at.asc(), MonederoMovimiento.id.asc())
    )
    if monedero_id is not None:
        stmt = stmt.where(MonederoMovimiento.monedero_id == int(monedero_id))
    filas = session.execute(stmt).all()
    return [CreditoRestante(mov, (_d(mov.monto) - _d(usado)).quantize(_CENT)) for mov, usado in filas]


@dataclass(frozen=True)
class SaldoMonedero:
    disponible: Decimal
    vencido_por_procesar: Decimal   # ya venció pero el proceso diario aún no lo asienta
    expirado: Decimal               # vencimientos ya asentados (histórico)
    proximo_vencimiento: datetime | None
    monto_proximo_vencimiento: Decimal


def saldo(session, monedero_id: int, momento: datetime | None = None) -> SaldoMonedero:
    momento = _ahora(momento)
    disponible = vencido = proximo_monto = _CERO
    proximo: datetime | None = None
    for credito in _creditos(session, monedero_id):
        if credito.restante <= 0:
            continue
        if credito.expira_at is not None and credito.expira_at <= momento:
            vencido += credito.restante
            continue
        disponible += credito.restante
        if credito.expira_at is not None and (proximo is None or credito.expira_at < proximo):
            proximo = credito.expira_at
            proximo_monto = credito.restante
        elif credito.expira_at is not None and credito.expira_at == proximo:
            proximo_monto += credito.restante
    expirado = -_d(
        session.scalar(
            select(func.coalesce(func.sum(MonederoMovimiento.monto), 0)).where(
                MonederoMovimiento.monedero_id == int(monedero_id),
                MonederoMovimiento.tipo == EXPIRACION,
            )
        )
    )
    return SaldoMonedero(
        disponible=disponible.quantize(_CENT),
        vencido_por_procesar=vencido.quantize(_CENT),
        expirado=expirado.quantize(_CENT),
        proximo_vencimiento=proximo,
        monto_proximo_vencimiento=proximo_monto.quantize(_CENT),
    )


@dataclass(frozen=True)
class ResumenCliente:
    cliente_id: int
    codigo: str
    nombre: str
    tiene_monedero: bool
    estado: str
    disponible: Decimal
    proximo_vencimiento: datetime | None
    monto_proximo_vencimiento: Decimal
    tasa: Decimal | None
    #: E5-A: % que puede tomar como descuento en vez de Monedero (Mayorista).
    descuento_disponible: Decimal | None = None
    #: Nombre del programa del cliente hoy («Maximoda Club»), para el ticket.
    programa: str | None = None

    @property
    def puede_canjear(self) -> bool:
        return self.tiene_monedero and self.estado == ACTIVO and self.disponible > 0


def resumen_cliente(session, cliente_id: int, momento: datetime | None = None) -> ResumenCliente:
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise MonederoError("El cliente no existe.")
    monedero = monedero_de_cliente(session, cliente.id)
    # Una sola lectura del programa para el %, el descuento y el nombre.
    b = beneficios_de_cliente(session, cliente.id, momento)
    tasa, descuento = b.tasa, b.descuento
    nombre_programa = b.programa.nombre if b.programa is not None else None
    if monedero is None:
        return ResumenCliente(cliente.id, cliente.codigo_cliente, cliente.nombre, False, ACTIVO, _CERO, None, _CERO,
                              tasa, descuento, nombre_programa)
    s = saldo(session, monedero.id, momento)
    return ResumenCliente(
        cliente.id,
        cliente.codigo_cliente,
        cliente.nombre,
        True,
        monedero.estado,
        s.disponible,
        s.proximo_vencimiento,
        s.monto_proximo_vencimiento,
        tasa,
        descuento,
        nombre_programa,
    )


def disponible_de_cliente(session, cliente_id: int, momento: datetime | None = None) -> Decimal:
    """Solo el saldo disponible (el renglón «Saldo en monedero» del ticket).

    Es el mismo `disponible` de `resumen_cliente`, sin leer el programa ni la
    configuración, que el ticket no usa (2026-12-06): 3 idas a la base en
    lugar de 7 al terminar un cobro con saldo."""
    monedero = monedero_de_cliente(session, int(cliente_id))
    if monedero is None:
        return _CERO
    return saldo(session, monedero.id, momento).disponible


# ─── Movimientos ─────────────────────────────────────────────────────────


def _por_llave(session, llave: str) -> MonederoMovimiento | None:
    return session.scalars(select(MonederoMovimiento).where(MonederoMovimiento.idempotency_key == llave)).first()


def _nuevo_movimiento(session, **campos) -> MonederoMovimiento:
    mov = MonederoMovimiento(**campos)
    session.add(mov)
    session.flush()
    return mov


def _aplicar(session, debito: MonederoMovimiento, monto: Decimal, creditos: list[CreditoRestante]) -> None:
    """Reparte `monto` del débito entre los créditos dados, en ese orden."""
    pendiente = _d(monto)
    for credito in creditos:
        if pendiente <= 0:
            break
        if credito.restante <= 0:
            continue
        toma = min(pendiente, credito.restante)
        session.add(MonederoAplicacion(debito_id=debito.id, credito_id=credito.movimiento.id, monto=toma))
        pendiente -= toma
    if pendiente > 0:
        raise SaldoInsuficiente("Saldo insuficiente en el monedero.")
    session.flush()


def _vigentes(session, monedero_id: int, momento: datetime) -> list[CreditoRestante]:
    """Créditos no vencidos con algo de saldo, los que vencen antes primero."""
    return [
        c for c in _creditos(session, monedero_id)
        if c.restante > 0 and (c.expira_at is None or c.expira_at > momento)
    ]


#: Marca en `libreta_venta.calculo` de una venta que no ganó cashback porque
#: el monedero estaba bloqueado o cerrado. Daniel (2026-12-02, hueco 5:
#: «Se pierde»): lo comprado mientras estaba bloqueado nunca abona, aunque
#: luego se desbloquee; sin la marca, `acreditar_faltantes` lo abonaba de
#: golpe al desbloquear (dentro de sus 30 días).
MARCA_SIN_CASHBACK_POR_ESTADO = "monedero_sin_cashback"


def _marcar_sin_cashback_por_estado(libreta_venta: LibretaVenta, estado: str, momento: datetime) -> None:
    calculo = dict(libreta_venta.calculo or {})
    if calculo.get(MARCA_SIN_CASHBACK_POR_ESTADO):
        return
    calculo[MARCA_SIN_CASHBACK_POR_ESTADO] = {"estado": str(estado), "at": momento.isoformat()}
    libreta_venta.calculo = calculo  # se reasigna para que SQLAlchemy lo guarde


def acreditar_cashback(
    session,
    *,
    libreta_venta: LibretaVenta,
    momento: datetime | None = None,
    fecha_programa: datetime | None = None,
) -> MonederoMovimiento | None:
    """Acredita el cashback de una venta confirmada de la Libreta.

    Devuelve el movimiento (el ya existente si se repite) o None si la venta
    no genera cashback: sin cliente, no es venta, cashback apagado en la
    fecha de la venta, cliente sin programa, eligió descuento de programa
    en vez de Monedero, llevó descuento de empleada, importe cero, o monedero
    bloqueado/cerrado (y entonces la venta queda marcada y ya no gana nunca,
    ver `MARCA_SIN_CASHBACK_POR_ESTADO`). La tasa es la del programa del cliente cuando se HIZO
    la venta (no al sincronizar), y queda guardada en el movimiento.

    `fecha_programa` (2026-12-04, ligar una venta desde la oficina): la fecha
    con la que se busca el programa del cliente cuando se dio de alta DESPUÉS
    de la venta. Sin ella, la de la venta. El interruptor del Monedero
    (`tasa_vigente`) se mira siempre en la fecha de la venta."""
    if libreta_venta is None or libreta_venta.cliente_id is None:
        return None
    if str(libreta_venta.tipo) != "venta":
        return None
    if Decimal(str(getattr(libreta_venta, "descuento_programa", None) or 0)) > 0:
        return None  # E5-A: eligió descuento en vez de Monedero
    if getattr(libreta_venta, "descuento_empleada", False):
        # D1 (Daniel, 2026-11-11): con descuento de empleada no se gana
        # Monedero, igual que el Mayorista: o descuento o Monedero.
        return None
    llave = _llave_venta("cashback", libreta_venta)
    existente = _por_llave(session, llave)
    if existente is not None:
        return existente
    if (libreta_venta.calculo or {}).get(MARCA_SIN_CASHBACK_POR_ESTADO):
        return None  # hueco 5: se hizo con el monedero bloqueado, ya no gana
    fecha_venta = _con_zona(libreta_venta.created_at) or _ahora(momento)
    tasa = tasa_para_cliente(session, libreta_venta.cliente_id, fecha_venta)
    if tasa is None and fecha_programa is not None and tasa_vigente(session, fecha_venta) is not None:
        tasa = tasa_para_cliente(session, libreta_venta.cliente_id, _con_zona(fecha_programa))
    if tasa is None:
        return None
    base, con_tarjeta = base_cashback_de_venta(libreta_venta)
    tasa = _tasa_de_la_venta(libreta_venta, tasa)  # 2026-12-01: la mitad con tarjeta
    monto = calcular_cashback(base, tasa)
    if monto <= 0:
        return None
    monedero = _obtener_o_crear(session, libreta_venta.cliente_id)
    if monedero.estado != ACTIVO:
        _marcar_sin_cashback_por_estado(libreta_venta, monedero.estado, _ahora(momento))
        return None
    acreditado = _ahora(momento)
    return _nuevo_movimiento(
        session,
        monedero_id=monedero.id,
        tipo=CASHBACK,
        monto=monto,
        libreta_venta_id=libreta_venta.id,
        operacion_uuid=libreta_venta.operacion_uuid,
        idempotency_key=llave,
        tasa_snapshot=tasa,
        base_calculo=base,
        expira_at=vencimiento_de(acreditado),
        motivo=(
            f"Cashback {tasa}% sobre ${base:,.2f}"
            f"{' (pago con tarjeta)' if con_tarjeta else ''} (venta {_ref_venta(libreta_venta)})"
        ),
        employee_code=(libreta_venta.employee_code or None),
        origen=libreta_venta.origen,
        created_at=acreditado,
    )


# ─── Corrección de la forma de pago ──────────────────────────────────────

#: Prefijo de las llaves de los movimientos que corrigen el cashback cuando el
#: dueño cambia la forma de pago de una venta ya abonada (2026-12-01).
PREFIJO_REAJUSTE_PAGO = "reajuste_pago"


@dataclass(frozen=True)
class ReajustePago:
    """Lo que pasó con el Monedero al corregir la forma de pago.

    antes/despues: el cashback de la venta antes y después de corregir.
    movimiento: el movimiento que lo corrigió (None si no hizo falta).
    no_quitado: lo que no se le pudo quitar porque ya lo gastó (o venció)."""

    antes: Decimal
    despues: Decimal
    movimiento: MonederoMovimiento | None
    no_quitado: Decimal = _CERO

    @property
    def diferencia(self) -> Decimal:
        return (self.despues - self.antes).quantize(_CENT)


def _es_reajuste_pago(mov: MonederoMovimiento) -> bool:
    return str(mov.idempotency_key or "").startswith(f"{PREFIJO_REAJUSTE_PAGO}:")


def cashback_vigente_de_venta(session, libreta_venta_id: int) -> Decimal:
    """El cashback que una venta deja hoy: lo abonado menos lo que se le quitó
    al corregir la forma de pago. No resta lo gastado ni lo vencido (eso es
    del cliente) ni la reversa por anulación."""
    total = _CERO
    for mov in movimientos_de_operacion(session, libreta_venta_id):
        if mov.tipo == CASHBACK:
            total += _d(mov.monto)
        elif mov.tipo == REVERSA_CASHBACK and _es_reajuste_pago(mov):
            total += _d(mov.monto)  # negativo
    return total.quantize(_CENT)


def reajustar_cashback_por_pago(
    session,
    libreta_venta: LibretaVenta,
    *,
    momento: datetime | None = None,
) -> ReajustePago | None:
    """Corrige el cashback de una venta cuando el dueño cambia su forma de
    pago en la Libreta (Daniel, 2026-12-01: «estaría bien arreglar eso»).

    Antes, «Cambiar forma de pago» recalculaba el neto pero dejaba el
    Monedero como se abonó: una venta cobrada como efectivo y corregida a
    tarjeta se quedaba con el cashback sin la comisión de la terminal
    (regla B), y al revés.

    Se recalcula con la misma cuenta del abono (`base_cashback_de_venta`, ya
    con la forma de pago nueva) y la tasa con la que se abonó. Nada se edita:
    - si le toca más, un `cashback` nuevo por la diferencia, ligado a la
      venta y al abono original, con el mismo vencimiento;
    - si le toca menos, una `reversa_cashback` por la diferencia, tomada de
      lo que le quede de ese cashback. Si ya lo gastó, se quita solo lo que
      queda (nunca saldo negativo) y se avisa en `no_quitado`.
    Una venta anulada, sin cashback, sin cambio o de antes de
    `DESDE_MITAD_CON_TARJETA` (lo abonado entonces se respeta) no hace nada
    (None o diferencia 0). No hace commit: lo hace quien llama."""
    if libreta_venta is None or libreta_venta.id is None:
        return None
    original = _por_llave(session, _llave_venta("cashback", libreta_venta))
    if original is None or original.libreta_venta_id != libreta_venta.id:
        return None
    if _por_llave(session, f"reversa:{original.id}") is not None:
        return None  # venta anulada: su cashback ya se revirtió
    if not mitad_con_tarjeta_en(_con_zona(libreta_venta.created_at)):
        # Daniel (2026-12-01): «la compra que generó ayer más monedero hay que
        # respetarla». Lo abonado antes de estas reglas no se toca.
        return None
    # La tasa del programa cuando se hizo la venta (la del abono pudo salir ya
    # a la mitad por tarjeta); si ya no se puede leer, la del abono.
    fecha_venta = _con_zona(libreta_venta.created_at) or _ahora(momento)
    tasa_programa = tasa_para_cliente(session, libreta_venta.cliente_id, fecha_venta) if libreta_venta.cliente_id else None
    if tasa_programa is None:
        tasa_programa = _d(original.tasa_snapshot)
    if tasa_programa <= 0:
        return None
    session.scalars(select(Monedero).where(Monedero.id == original.monedero_id).with_for_update()).first()
    antes = cashback_vigente_de_venta(session, libreta_venta.id)
    base, con_tarjeta = base_cashback_de_venta(libreta_venta)
    tasa = _tasa_de_la_venta(libreta_venta, tasa_programa)
    despues = calcular_cashback(base, tasa)
    diferencia = (despues - antes).quantize(_CENT)
    if diferencia == 0:
        return ReajustePago(antes, despues, None)
    momento = _ahora(momento)
    previos = sum(1 for m in movimientos_de_operacion(session, libreta_venta.id) if _es_reajuste_pago(m))
    llave = f"{PREFIJO_REAJUSTE_PAGO}:{original.id}:{previos + 1}"
    from pos_uniformes.services.libreta.libreta_service import forma_de_pago

    forma = "tarjeta" if con_tarjeta else forma_de_pago(libreta_venta)
    motivo = (
        f"Corrección: la venta {_ref_venta(libreta_venta)} se cambió a pago con {forma}. "
        f"Cashback {tasa}% sobre ${base:,.2f} = ${despues:,.2f} (antes ${antes:,.2f})"
    )
    comunes = dict(
        monedero_id=original.monedero_id,
        libreta_venta_id=libreta_venta.id,
        operacion_uuid=libreta_venta.operacion_uuid,
        movimiento_relacionado_id=original.id,
        idempotency_key=llave,
        motivo=motivo,
        employee_code=(libreta_venta.employee_code or None),
        origen=libreta_venta.origen,
        created_at=momento,
    )
    if diferencia > 0:
        monedero = session.get(Monedero, original.monedero_id)
        if monedero is None or monedero.estado != ACTIVO:
            return ReajustePago(antes, antes, None)
        mov = _nuevo_movimiento(
            session,
            tipo=CASHBACK,
            monto=diferencia,
            tasa_snapshot=tasa,
            base_calculo=base,
            expira_at=original.expira_at or vencimiento_de(momento),
            **comunes,
        )
        return ReajustePago(antes, despues, mov)
    # Le toca menos: se quita de lo que le queda de los abonos de ESTA venta.
    quitar = -diferencia
    creditos: list[CreditoRestante] = []
    for mov in movimientos_de_operacion(session, libreta_venta.id):
        if mov.tipo == CASHBACK:
            mas, _gastado = _donde_quedo(session, mov)
            creditos.extend(c for c in mas if c.expira_at is None or c.expira_at > momento)
    disponible = sum((c.restante for c in creditos), _CERO).quantize(_CENT)
    toma = min(quitar, disponible).quantize(_CENT)
    no_quitado = (quitar - toma).quantize(_CENT)
    if toma <= 0:
        return ReajustePago(antes, antes, None, no_quitado)
    reversa = _nuevo_movimiento(session, tipo=REVERSA_CASHBACK, monto=-toma, **comunes)
    _aplicar(session, reversa, toma, creditos)
    return ReajustePago(antes, (antes - toma).quantize(_CENT), reversa, no_quitado)


def texto_reajuste_pago(reajuste: ReajustePago | None) -> str:
    """Lo que se le dice al dueño después de cambiar la forma de pago."""
    if reajuste is None or (reajuste.diferencia == 0 and reajuste.no_quitado <= 0):
        return ""
    texto = ""
    if reajuste.diferencia > 0:
        texto = f"Monedero de la clienta: +${reajuste.diferencia:,.2f} (queda en ${reajuste.despues:,.2f})."
    elif reajuste.diferencia < 0:
        texto = f"Monedero de la clienta: -${-reajuste.diferencia:,.2f} (queda en ${reajuste.despues:,.2f})."
    if reajuste.no_quitado > 0:
        texto += (
            f" No se le quitaron ${reajuste.no_quitado:,.2f} porque ya los había usado; "
            "si hace falta, haz un ajuste en Monederos."
        )
    return texto.strip()


def canjear(
    session,
    *,
    libreta_venta: LibretaVenta,
    monto,
    employee_code: str | None = None,
    momento: datetime | None = None,
) -> MonederoMovimiento:
    """Paga parte (o todo) de una venta con saldo. Bloquea el monedero, valida
    y asienta el débito en la misma transacción que la venta.

    Requiere conexión: esta función solo corre contra la base, nunca desde la
    cola offline."""
    if libreta_venta.cliente_id is None:
        raise MonederoError("Para usar saldo hay que identificar al cliente con su QR.")
    if str(libreta_venta.tipo) != "venta":
        raise MonederoError("El saldo solo se puede usar en ventas.")
    monto = _d(monto)
    if monto <= 0:
        raise MonederoError("El monto a usar debe ser mayor a cero.")
    if monto > _d(libreta_venta.monto_total):
        raise MonederoError("No se puede usar más saldo que el total de la venta.")
    llave = _llave_venta("canje", libreta_venta)
    existente = _por_llave(session, llave)
    if existente is not None:
        return existente
    monedero = monedero_de_cliente(session, libreta_venta.cliente_id, bloquear=True)
    if monedero is None:
        raise SaldoInsuficiente("El cliente todavía no tiene saldo en su monedero.")
    if monedero.estado != ACTIVO:
        raise MonederoNoActivo(f"El monedero está {monedero.estado}: no se puede usar el saldo.")
    momento = _ahora(momento)
    creditos = _vigentes(session, monedero.id, momento)
    disponible = sum((c.restante for c in creditos), _CERO)
    if monto > disponible:
        raise SaldoInsuficiente(f"Saldo insuficiente: disponible ${disponible:,.2f}.")
    debito = _nuevo_movimiento(
        session,
        monedero_id=monedero.id,
        tipo=CANJE,
        monto=-monto,
        libreta_venta_id=libreta_venta.id,
        operacion_uuid=libreta_venta.operacion_uuid,
        idempotency_key=llave,
        motivo=f"Pago con saldo (venta {_ref_venta(libreta_venta)})",
        employee_code=(employee_code or libreta_venta.employee_code or None),
        origen=libreta_venta.origen,
        created_at=momento,
    )
    _aplicar(session, debito, monto, creditos)
    return debito


def _llave_venta(prefijo: str, libreta_venta: LibretaVenta) -> str:
    if libreta_venta.operacion_uuid:
        return f"{prefijo}:{libreta_venta.operacion_uuid}"
    return f"{prefijo}:libreta:{libreta_venta.id}"


def _ref_venta(libreta_venta: LibretaVenta) -> str:
    return f"#{libreta_venta.id}" if libreta_venta.id is not None else (libreta_venta.operacion_uuid or "")


def movimientos_de_operacion(session, libreta_venta_id: int) -> list[MonederoMovimiento]:
    return list(
        session.scalars(
            select(MonederoMovimiento)
            .where(MonederoMovimiento.libreta_venta_id == int(libreta_venta_id))
            .order_by(MonederoMovimiento.id)
        ).all()
    )


def tiene_movimientos(session, libreta_venta_id: int) -> bool:
    return session.scalar(
        select(MonederoMovimiento.id).where(MonederoMovimiento.libreta_venta_id == int(libreta_venta_id)).limit(1)
    ) is not None


def _consumido_por(session, credito_id: int) -> dict[str, Decimal]:
    """Cuánto de un crédito consumió cada tipo de débito."""
    filas = session.execute(
        select(MonederoMovimiento.tipo, func.sum(MonederoAplicacion.monto))
        .join(MonederoMovimiento, MonederoMovimiento.id == MonederoAplicacion.debito_id)
        .where(MonederoAplicacion.credito_id == int(credito_id))
        .group_by(MonederoMovimiento.tipo)
    ).all()
    return {tipo: _d(total) for tipo, total in filas}


def _donde_quedo(session, credito: MonederoMovimiento, _nivel: int = 0) -> tuple[list[CreditoRestante], Decimal]:
    """Dónde está hoy el saldo de un crédito y cuánto se gastó de verdad.

    (Daniel, 2026-11-12) Si el cliente pagó con ese saldo y esa venta luego se
    anuló, el dinero regresó como una `devolucion_canje` nueva: el crédito
    original lo sigue viendo «gastado», pero el cliente lo tiene completo.
    Aquí se sigue ese dinero hasta la devolución (y, si también se usó y se
    devolvió, hasta la siguiente).

    Devuelve los créditos con lo que les queda (el original primero) y lo que
    se gastó sin regresar. Lo que venció o ya se revirtió no cuenta como
    gastado."""
    aplicaciones = session.execute(
        select(MonederoAplicacion, MonederoMovimiento.tipo)
        .join(MonederoMovimiento, MonederoMovimiento.id == MonederoAplicacion.debito_id)
        .where(MonederoAplicacion.credito_id == int(credito.id))
        .order_by(MonederoAplicacion.id)
    ).all()
    restante = (_d(credito.monto) - sum((_d(a.monto) for a, _t in aplicaciones), _CERO)).quantize(_CENT)
    creditos = [CreditoRestante(credito, restante)] if restante > 0 else []
    gastado = _CERO
    for aplic, tipo in aplicaciones:
        if tipo in (EXPIRACION, REVERSA_CASHBACK):
            continue
        devolucion = _por_llave(session, f"devolucion:{aplic.id}") if tipo == CANJE else None
        if devolucion is None or _nivel >= 20:
            gastado += _d(aplic.monto)
            continue
        mas, gastado_alla = _donde_quedo(session, devolucion, _nivel + 1)
        creditos.extend(mas)
        gastado += gastado_alla
    return creditos, gastado.quantize(_CENT)


@dataclass(frozen=True)
class ResultadoAnulacion:
    reversas: list[MonederoMovimiento]
    devoluciones: list[MonederoMovimiento]

    @property
    def cashback_revertido(self) -> Decimal:
        return -sum((_d(m.monto) for m in self.reversas), _CERO)

    @property
    def saldo_devuelto(self) -> Decimal:
        return sum((_d(m.monto) for m in self.devoluciones), _CERO)


def anular_operacion(
    session,
    libreta_venta: LibretaVenta,
    *,
    usuario_id: int,
    motivo: str,
    momento: datetime | None = None,
) -> ResultadoAnulacion:
    """Compensa todo lo que una venta hizo en el monedero, sin borrar nada.

    - Cashback otorgado → `reversa_cashback` por lo que quede de él. Si ya se
      gastó (aunque sea en parte), se detiene: no se crea deuda de monedero;
      hace falta un ajuste autorizado.
    - Saldo usado para pagar → `devolucion_canje` por cada crédito consumido,
      con el MISMO vencimiento que tenía ese crédito.

    Valida todo antes de escribir. Repetirla no duplica nada (llaves)."""
    _validar_admin(session, usuario_id)
    motivo = (motivo or "").strip()
    if not motivo:
        raise MonederoError("La anulación necesita un motivo.")
    momento = _ahora(momento)
    movimientos = movimientos_de_operacion(session, libreta_venta.id)
    if not movimientos:
        return ResultadoAnulacion([], [])
    monederos = {m.monedero_id for m in movimientos}
    for monedero_id in sorted(monederos):
        session.scalars(select(Monedero).where(Monedero.id == monedero_id).with_for_update()).first()

    # 1) Validar
    planes: list[tuple[MonederoMovimiento, list[CreditoRestante]]] = []
    for mov in movimientos:
        if mov.tipo != CASHBACK or _por_llave(session, f"reversa:{mov.id}") is not None:
            continue
        creditos, gastado = _donde_quedo(session, mov)
        if gastado > 0:
            raise CashbackYaGastado(
                f"El cliente ya usó ${gastado:,.2f} del cashback de esta venta. "
                "Revertirlo dejaría su saldo en negativo: haz primero un ajuste autorizado."
            )
        planes.append((mov, creditos))

    # 2) Escribir
    reversas: list[MonederoMovimiento] = []
    for mov, creditos in planes:
        restante = sum((c.restante for c in creditos), _CERO).quantize(_CENT)
        if restante <= 0:
            continue  # ya venció: no queda nada que revertir
        reversa = _nuevo_movimiento(
            session,
            monedero_id=mov.monedero_id,
            tipo=REVERSA_CASHBACK,
            monto=-restante,
            operacion_uuid=mov.operacion_uuid,
            movimiento_relacionado_id=mov.id,
            idempotency_key=f"reversa:{mov.id}",
            motivo=f"Reversa de cashback por anulación: {motivo}",
            usuario_id=int(usuario_id),
            created_at=momento,
        )
        _aplicar(session, reversa, restante, creditos)
        reversas.append(reversa)

    devoluciones: list[MonederoMovimiento] = []
    for mov in movimientos:
        if mov.tipo != CANJE:
            continue
        aplicaciones = session.scalars(
            select(MonederoAplicacion).where(MonederoAplicacion.debito_id == mov.id).order_by(MonederoAplicacion.id)
        ).all()
        for aplic in aplicaciones:
            llave = f"devolucion:{aplic.id}"
            if _por_llave(session, llave) is not None:
                continue
            credito_original = session.get(MonederoMovimiento, aplic.credito_id)
            devoluciones.append(
                _nuevo_movimiento(
                    session,
                    monedero_id=mov.monedero_id,
                    tipo=DEVOLUCION_CANJE,
                    monto=_d(aplic.monto),
                    operacion_uuid=mov.operacion_uuid,
                    movimiento_relacionado_id=mov.id,
                    idempotency_key=llave,
                    expira_at=credito_original.expira_at,
                    motivo=f"Devolución del saldo usado, por anulación: {motivo}",
                    usuario_id=int(usuario_id),
                    created_at=momento,
                )
            )
    return ResultadoAnulacion(reversas, devoluciones)


def soltar_operacion(session, libreta_venta_id: int) -> None:
    """Quita la liga de los movimientos a la Libreta para poder borrar la
    operación ya compensada. El movimiento conserva `operacion_uuid`.

    Es el único cambio que el trigger de la base permite sobre un movimiento."""
    for mov in movimientos_de_operacion(session, libreta_venta_id):
        mov.libreta_venta_id = None
    session.flush()


def procesar_vencimientos(session, momento: datetime | None = None) -> int:
    """Asienta como `expiracion` lo que quede de cada crédito vencido.

    Correrlo dos veces no duplica nada (llave `expira:<crédito>`). El saldo
    disponible ya excluye lo vencido aunque esto no haya corrido."""
    momento = _ahora(momento)
    monederos = session.scalars(
        select(MonederoMovimiento.monedero_id)
        .where(
            MonederoMovimiento.tipo.in_(TIPOS_CREDITO),
            MonederoMovimiento.expira_at <= momento,
        )
        .distinct()
    ).all()
    asentados = 0
    for monedero_id in monederos:
        session.scalars(select(Monedero).where(Monedero.id == monedero_id).with_for_update()).first()
        for credito in _creditos(session, monedero_id):
            if credito.restante <= 0 or credito.expira_at is None or credito.expira_at > momento:
                continue
            llave = f"expira:{credito.movimiento.id}"
            if _por_llave(session, llave) is not None:
                continue
            expiracion = _nuevo_movimiento(
                session,
                monedero_id=monedero_id,
                tipo=EXPIRACION,
                monto=-credito.restante,
                operacion_uuid=credito.movimiento.operacion_uuid,
                movimiento_relacionado_id=credito.movimiento.id,
                idempotency_key=llave,
                motivo=f"Venció el saldo acreditado el {_fecha_corta(credito.movimiento.created_at)}",
                created_at=momento,
            )
            _aplicar(session, expiracion, credito.restante, [credito])
            asentados += 1
    return asentados


def _fecha_corta(momento: datetime | None) -> str:
    if momento is None:
        return "?"
    local = _con_zona(momento).astimezone()
    return local.strftime("%d/%m/%Y")


def ajustar(
    session,
    *,
    cliente_id: int,
    monto,
    motivo: str,
    usuario_id: int,
    referencia: str | None = None,
    llave: str | None = None,
    momento: datetime | None = None,
) -> MonederoMovimiento:
    """Ajuste manual autorizado: positivo = a favor, negativo = en contra.

    Solo ADMIN y siempre con motivo. Un ajuste a favor vence a los 12 meses,
    como cualquier crédito. Uno en contra nunca deja el saldo negativo."""
    _validar_admin(session, usuario_id)
    motivo = (motivo or "").strip()
    if not motivo:
        raise MonederoError("El ajuste necesita un motivo.")
    monto = _d(monto)
    if monto == 0:
        raise MonederoError("El ajuste no puede ser de $0.00.")
    llave = llave or f"ajuste:{uuid.uuid4()}"
    existente = _por_llave(session, llave)
    if existente is not None:
        return existente
    momento = _ahora(momento)
    texto = motivo if not referencia else f"{motivo} (ref. {referencia.strip()})"
    if monto > 0:
        monedero = _obtener_o_crear(session, cliente_id)
        return _nuevo_movimiento(
            session,
            monedero_id=monedero.id,
            tipo=AJUSTE_ABONO,
            monto=monto,
            idempotency_key=llave,
            expira_at=vencimiento_de(momento),
            motivo=texto[:2000],
            usuario_id=int(usuario_id),
            created_at=momento,
        )
    monedero = monedero_de_cliente(session, cliente_id, bloquear=True)
    if monedero is None:
        raise SaldoInsuficiente("El cliente no tiene monedero.")
    creditos = _vigentes(session, monedero.id, momento)
    disponible = sum((c.restante for c in creditos), _CERO)
    if -monto > disponible:
        raise SaldoInsuficiente(f"El ajuste dejaría el saldo en negativo (disponible ${disponible:,.2f}).")
    debito = _nuevo_movimiento(
        session,
        monedero_id=monedero.id,
        tipo=AJUSTE_CARGO,
        monto=monto,
        idempotency_key=llave,
        motivo=texto[:2000],
        usuario_id=int(usuario_id),
        created_at=momento,
    )
    _aplicar(session, debito, -monto, creditos)
    return debito


def cambiar_estado(session, *, cliente_id: int, estado: str, motivo: str, usuario_id: int) -> Monedero:
    """Bloquea, desbloquea o cierra el monedero. Solo ADMIN, con motivo."""
    _validar_admin(session, usuario_id)
    if estado not in ESTADOS:
        raise MonederoError(f"Estado inválido: {estado}")
    motivo = (motivo or "").strip()
    if not motivo:
        raise MonederoError("El cambio de estado necesita un motivo.")
    monedero = _obtener_o_crear(session, cliente_id)
    monedero.estado = estado
    monedero.motivo_estado = motivo[:200]
    monedero.updated_at = datetime.now(timezone.utc)
    session.flush()
    return monedero


# ─── Consultas ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class FilaHistorial:
    movimiento: MonederoMovimiento
    saldo_contable: Decimal   # suma acumulada del libro tras este movimiento

    @property
    def etiqueta(self) -> str:
        return ETIQUETAS_TIPO.get(self.movimiento.tipo, self.movimiento.tipo)


def historial(session, monedero_id: int) -> list[FilaHistorial]:
    """Movimientos del más reciente al más viejo, con el saldo acumulado."""
    movimientos = session.scalars(
        select(MonederoMovimiento)
        .where(MonederoMovimiento.monedero_id == int(monedero_id))
        .order_by(MonederoMovimiento.created_at.asc(), MonederoMovimiento.id.asc())
    ).all()
    acumulado = _CERO
    filas: list[FilaHistorial] = []
    for mov in movimientos:
        acumulado = (acumulado + _d(mov.monto)).quantize(_CENT)
        filas.append(FilaHistorial(mov, acumulado))
    return list(reversed(filas))


def buscar_clientes(session, texto: str, limite: int = 50) -> list[Cliente]:
    """Clientes activos por código, nombre o teléfono (para consultar)."""
    texto = (texto or "").strip()
    stmt = select(Cliente).where(Cliente.activo.is_(True))
    if texto:
        patron = f"%{texto}%"
        stmt = stmt.where(
            Cliente.codigo_cliente.ilike(patron) | Cliente.nombre.ilike(patron) | Cliente.telefono.ilike(patron)
        )
    return list(session.scalars(stmt.order_by(Cliente.nombre).limit(limite)).all())


@dataclass(frozen=True)
class ReporteMonedero:
    desde: datetime
    hasta: datetime
    por_tipo: dict[str, Decimal]
    operaciones_por_tipo: dict[str, int]
    saldo_vigente_total: Decimal
    proximo_a_vencer: Decimal
    dias_proximo: int
    clientes_con_monedero: int
    ajustes: list[MonederoMovimiento]

    @property
    def cashback_generado(self) -> Decimal:
        return self.por_tipo.get(CASHBACK, _CERO)

    @property
    def saldo_utilizado(self) -> Decimal:
        return -self.por_tipo.get(CANJE, _CERO) - self.por_tipo.get(DEVOLUCION_CANJE, _CERO)

    @property
    def expirado(self) -> Decimal:
        return -self.por_tipo.get(EXPIRACION, _CERO)

    @property
    def reversiones(self) -> Decimal:
        return -self.por_tipo.get(REVERSA_CASHBACK, _CERO)


def reporte(session, desde: datetime, hasta: datetime, *, dias_proximo: int = 30, momento: datetime | None = None) -> ReporteMonedero:
    momento = _ahora(momento)
    filas = session.execute(
        select(MonederoMovimiento.tipo, func.sum(MonederoMovimiento.monto), func.count(MonederoMovimiento.id))
        .where(MonederoMovimiento.created_at >= desde, MonederoMovimiento.created_at < hasta)
        .group_by(MonederoMovimiento.tipo)
    ).all()
    por_tipo = {tipo: _d(total) for tipo, total, _n in filas}
    conteos = {tipo: int(n) for tipo, _total, n in filas}
    limite = momento + timedelta(days=dias_proximo)
    vigente = proximo = _CERO
    # 2026-12-02: todos los créditos en una consulta (antes, una por monedero).
    clientes_con_monedero = int(session.scalar(select(func.count(Monedero.id))) or 0)
    for credito in _creditos(session, None):
        if credito.restante <= 0 or credito.expira_at is None or credito.expira_at <= momento:
            continue
        vigente += credito.restante
        if credito.expira_at <= limite:
            proximo += credito.restante
    ajustes = list(
        session.scalars(
            select(MonederoMovimiento)
            .where(
                MonederoMovimiento.tipo.in_((AJUSTE_ABONO, AJUSTE_CARGO)),
                MonederoMovimiento.created_at >= desde,
                MonederoMovimiento.created_at < hasta,
            )
            .order_by(MonederoMovimiento.created_at.desc())
        ).all()
    )
    return ReporteMonedero(
        desde=desde,
        hasta=hasta,
        por_tipo=por_tipo,
        operaciones_por_tipo=conteos,
        saldo_vigente_total=vigente.quantize(_CENT),
        proximo_a_vencer=proximo.quantize(_CENT),
        dias_proximo=dias_proximo,
        clientes_con_monedero=clientes_con_monedero,
        ajustes=ajustes,
    )


def acreditar_faltantes(session, *, dias: int = 30, momento: datetime | None = None) -> int:
    """Red de seguridad: acredita el cashback de ventas con cliente que se
    quedaron sin él (p. ej. falló al sincronizar). Idempotente por llave.
    Solo mira los últimos `dias` días."""
    momento = _ahora(momento)
    desde = momento - timedelta(days=dias)
    ventas = session.scalars(
        select(LibretaVenta).where(
            LibretaVenta.cliente_id.is_not(None),
            LibretaVenta.tipo == "venta",
            LibretaVenta.created_at >= desde,
        )
    ).all()
    acreditadas = 0
    for venta in ventas:
        if _por_llave(session, _llave_venta("cashback", venta)) is not None:
            continue
        try:
            with session.begin_nested():
                if acreditar_cashback(session, libreta_venta=venta, momento=momento) is not None:
                    acreditadas += 1
        except Exception:  # noqa: BLE001 — una venta mala no detiene a las demás
            logger.exception("Monedero: no se pudo acreditar el cashback de la venta %s", venta.id)
    return acreditadas
