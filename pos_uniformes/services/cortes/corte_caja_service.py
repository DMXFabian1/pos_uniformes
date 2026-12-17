"""Corte de caja por periodo con reactivo (fondo). Distinto de la Caja
antigua del POS principal (tablas sesion_caja / movimiento_caja), cuyo
caja_service.py se retiró el 2026-11-12: esas tablas quedaron congeladas y
el 2026-12-02 pasaron al esquema `archivo` de la base (no se borraron).

Reglas (Daniel, 2026-09-08):
- El cajón siempre tiene un fondo ("reactivo"). Efectivo esperado =
  reactivo + ventas en efectivo + abonos en efectivo del periodo
  - pagos a empleadas - otros retiros.
- El corte es por MOMENTO: cubre desde el corte anterior hasta ahora. Lo que
  se venda después queda para el siguiente corte, aunque sea el mismo día.
- Al cerrar se captura lo contado y cuánto se queda como reactivo (por
  defecto el mismo fondo). Solo el dueño (VEND-1) y el encargado (ENC-1) lo hacen.

La lógica de sumas es pura; lo que lleva `session` toca la base.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import ProgrammingError

_CENT = Decimal("0.01")
_SIN_CORTE_DIAS = 90
DUENO_CODE = "VEND-1"  # Daniel: su cifra es la oficial; el real solo lo ve él  # sin corte previo: periodo abierto hacia atrás

logger = logging.getLogger(__name__)


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(_CENT)


@dataclass(frozen=True)
class ParametrosCaja:
    reactivo_actual: Decimal = Decimal("0.00")
    sueldo_base: Decimal = Decimal("0.00")
    tarifa_comision: Decimal = Decimal("0.00")
    descuento_falta: Decimal = Decimal("0.00")
    ocultar_tarjeta: bool = False   # cómo dejó el dueño la casilla del corte


@dataclass(frozen=True)
class ResumenPeriodo:
    operaciones: int
    piezas: int
    ventas: Decimal          # cobrado en ventas (efectivo + tarjeta)
    abonos: Decimal          # cobrado en abonos (efectivo + tarjeta)
    apartados: Decimal       # comprometido, no es dinero recibido
    tarjeta: Decimal         # lo cobrado con tarjeta (no está en el cajón)
    efectivo: Decimal        # ventas + abonos pagados en efectivo
    tarjeta_neto: Decimal = Decimal("0.00")   # lo que de verdad LLEGA por la terminal (tras el 4.5%)
    monedero: Decimal = Decimal("0.00")       # pagado con saldo de monedero: ni cajón ni terminal
    #: Cuántos renglones de la Libreta hubo en el periodo, cuenten o no como
    #: operación (2026-11-12). La compra de empleada con precio especial ya
    #: no suma a `operaciones`, pero sí es movimiento: su dinero entró.
    movimientos: int = 0
    #: Cuántos abonos hubo (2026-11-12). No son operación (Daniel: «no
    #: cuentan como operación»), pero su efectivo sí va en `efectivo`: los
    #: textos del corte los nombran aparte para que «$X (N operaciones)» no
    #: parezca que el dinero de los abonos salió de la nada.
    num_abonos: int = 0
    #: Transferencia (2026-12-17): llega completa a la cuenta, no al cajón.
    transferencia: Decimal = Decimal("0.00")
    transferencia_ops: int = 0

    @property
    def hubo_movimiento(self) -> bool:
        """¿Hay algo que cortar? No basta con `operaciones` (2026-11-12):
        si lo único del periodo fue la compra de una empleada con precio
        especial, hay 0 operaciones pero su efectivo está en el cajón, y el
        corte (automático, remoto, del encargado o del celular) debe salir.
        Igual con un periodo de solo abonos: no son operación (Daniel,
        2026-11-12) pero entró dinero y hay que cortarlo.
        Antes de esa regla, `operaciones > 0` decía lo mismo que esto."""
        return bool(self.movimientos or self.operaciones or self.ventas or self.abonos or self.apartados)


@dataclass(frozen=True)
class EstadoCaja:
    desde: datetime | None
    hasta: datetime
    reactivo: Decimal
    resumen: ResumenPeriodo
    pagos: Decimal           # pagos a empleadas registrados en el periodo
    otros_retiros: Decimal = Decimal("0.00")   # capturado a mano al cerrar (dueño)
    retiros: Decimal = Decimal("0.00")         # apuntados con motivo (caja_retiro)
    entradas: Decimal = Decimal("0.00")        # entró y no es venta (caja_entrada: el fondo de papá)

    @property
    def total_retiros(self) -> Decimal:
        return (self.retiros + self.otros_retiros).quantize(_CENT)

    @property
    def esperado(self) -> Decimal:
        return (self.reactivo + self.resumen.efectivo + self.entradas - self.pagos - self.total_retiros).quantize(_CENT)


# ─── Lógica pura ─────────────────────────────────────────────────────────

def resumir_periodo(rows: list) -> ResumenPeriodo:
    """Suma las operaciones de la Libreta de un periodo (mismas reglas que
    el corte por día: tarjeta no está en caja, apartado no es dinero).

    Operaciones y piezas siguen la regla única de la Libreta
    (`libreta_service.cuenta_como_operacion`, 2026-11-12): la compra de una
    empleada con precio especial no cuenta, y un abono tampoco (Daniel,
    2026-11-12: «no cuentan como operación»). Su DINERO sí: entró al cajón o
    a la terminal, y el corte lo espera; por eso `movimientos` cuenta toda
    fila y un periodo con solo abonos sigue siendo `hubo_movimiento`. (Las compras a cuenta ya vienen
    quitadas por `sin_compras_a_cuenta`.)"""
    from pos_uniformes.services.libreta.libreta_service import clave_operacion, cuenta_como_operacion, pagos_de

    piezas = movimientos = num_abonos = 0
    #: Ventas unidas en una operación cuentan 1 (2026-11-13); su dinero y
    #: sus piezas, fila por fila como siempre.
    claves: set = set()
    ventas = abonos = apartados = tarjeta = efectivo = tarjeta_neto = monedero = Decimal("0.00")
    transferencia = Decimal("0.00")
    transferencia_ops = 0
    for row in rows:
        movimientos += 1
        if cuenta_como_operacion(row):
            claves.add(clave_operacion(row))
            piezas += int(row.piezas or 0)
        monto = _d(row.monto_total)
        tipo = str(row.tipo)
        if tipo == "apartado":
            apartados += monto
            continue
        if tipo == "abono":
            abonos += monto
            num_abonos += 1
        else:
            ventas += monto
        pagos = pagos_de(row)
        monedero += pagos.monedero
        efectivo += pagos.efectivo
        if pagos.tarjeta > 0:
            tarjeta += pagos.tarjeta
            tarjeta_neto += _d(getattr(row, "monto_neto", None) or pagos.tarjeta)
        if pagos.transferencia > 0:
            transferencia += pagos.transferencia
            transferencia_ops += 1
    return ResumenPeriodo(
        operaciones=len(claves),
        piezas=piezas,
        ventas=ventas.quantize(_CENT),
        abonos=abonos.quantize(_CENT),
        apartados=apartados.quantize(_CENT),
        tarjeta=tarjeta.quantize(_CENT),
        efectivo=efectivo.quantize(_CENT),
        tarjeta_neto=tarjeta_neto.quantize(_CENT),
        monedero=monedero.quantize(_CENT),
        movimientos=movimientos,
        num_abonos=num_abonos,
        transferencia=transferencia.quantize(_CENT),
        transferencia_ops=transferencia_ops,
    )


def diferencia(contado: Decimal, esperado: Decimal) -> Decimal:
    """Positivo = sobra, negativo = falta."""
    return (_d(contado) - _d(esperado)).quantize(_CENT)


# ─── Acceso a datos ──────────────────────────────────────────────────────

def cargar_parametros(session) -> ParametrosCaja:
    from pos_uniformes.database.models import CajaParametros

    fila = session.get(CajaParametros, 1)
    if fila is None:
        return ParametrosCaja()
    return ParametrosCaja(
        reactivo_actual=_d(fila.reactivo_actual),
        sueldo_base=_d(fila.sueldo_base),
        tarifa_comision=_d(fila.tarifa_comision),
        descuento_falta=_d(fila.descuento_falta),
        ocultar_tarjeta=bool(getattr(fila, "ocultar_tarjeta", False)),
    )


def guardar_parametros(session, **campos) -> ParametrosCaja:
    """Actualiza solo los campos dados (reactivo_actual, sueldo_base, ...)."""
    from pos_uniformes.database.models import CajaParametros

    fila = session.get(CajaParametros, 1)
    if fila is None:
        fila = CajaParametros(id=1)
        session.add(fila)
    permitidos = {"reactivo_actual", "sueldo_base", "tarifa_comision", "descuento_falta", "ocultar_tarjeta"}
    for nombre, valor in campos.items():
        if nombre not in permitidos:
            raise ValueError(f"parámetro desconocido: {nombre}")
        setattr(fila, nombre, bool(valor) if nombre == "ocultar_tarjeta" else _d(valor))
    session.commit()
    return cargar_parametros(session)


def ultimo_corte(session):
    from pos_uniformes.database.models import LibretaCorte

    return session.scalars(
        select(LibretaCorte).order_by(LibretaCorte.created_at.desc()).limit(1)
    ).first()


def inicio_periodo(session) -> datetime | None:
    """Momento del corte anterior; None si nunca se ha hecho corte."""
    corte = ultimo_corte(session)
    if corte is None:
        return None
    return corte.hasta or corte.created_at


def operaciones_del_periodo(session, desde: datetime | None, hasta: datetime) -> list:
    from pos_uniformes.database.models import LibretaVenta

    if desde is None:
        desde = hasta - timedelta(days=_SIN_CORTE_DIAS)
    stmt = (
        select(LibretaVenta)
        .where(LibretaVenta.created_at > desde, LibretaVenta.created_at <= hasta)
        .order_by(LibretaVenta.created_at.desc())
    )
    return sin_compras_a_cuenta(session, list(session.scalars(stmt).all()))


def sin_compras_a_cuenta(session, rows: list) -> list:
    """Quita las compras a cuenta de las empleadas: no son venta del cajón.

    (Daniel, 2026-11-12: «en el corte no quiero que aparezcan las compras a
    cuenta ni que se descuenten de la venta».) Su retiro tampoco cuenta
    (`retiros_service`). Si Daniel no la autoriza, vuelve a ser venta: ella
    la paga en caja y entonces sí la espera el corte.

    Por `prestamo_empleada.libreta_venta_id` (2026-11-12), la misma liga con
    la que `retiros_service` deja fuera el retiro: venta y retiro salen
    juntos o no sale ninguno.

    Si la consulta falla, falla el corte: quitar el retiro sin quitar su venta
    daría un esperado falso."""
    from pos_uniformes.services.nomina.compra_a_cuenta_service import estados_en_libreta

    a_cuenta = estados_en_libreta(session, rows)
    return [r for r in rows if getattr(r, "id", None) not in a_cuenta] if a_cuenta else rows


def sin_compras_a_cuenta_tolerante(session, rows: list, *, quien: str) -> list:
    """`sin_compras_a_cuenta`, sin tumbar una pantalla que no es el corte.

    El corte falla a propósito si no puede leer las compras a cuenta (quitar
    el retiro sin su venta daría un esperado falso). Analítica y el Resumen
    no tienen esperado y pintan mucho más que dinero: una base atrasada sin
    `prestamo_empleada.libreta_venta_id` no debe dejarlos en blanco
    (revisión, 2026-11-12; el Resumen, 2026-11-19). Solo `ProgrammingError`
    (la columna o la tabla no existe): en esa base ninguna venta puede estar
    ligada a una compra a cuenta, así que las filas tal cual SON lo cobrable.
    Cualquier otro error sigue subiendo, igual que en el corte.

    `quien` es el nombre de la pantalla que llama («Analítica», «Resumen»)
    y encabeza el aviso del log."""
    try:
        return sin_compras_a_cuenta(session, rows)
    except ProgrammingError:
        session.rollback()
        logger.warning("%s: sin prestamo_empleada.libreta_venta_id (¿migración pendiente?); "
                       "no hay compras a cuenta que quitar", quien)
        return rows


def pagos_del_periodo(session, desde: datetime | None, hasta: datetime) -> Decimal:
    from pos_uniformes.database.models import EmpleadaPago

    stmt = select(func.coalesce(func.sum(EmpleadaPago.total), 0)).where(
        EmpleadaPago.created_at <= hasta, EmpleadaPago.en_cajon.is_(True)
    )
    if desde is not None:
        stmt = stmt.where(EmpleadaPago.created_at > desde)
    return _d(session.scalar(stmt))


def marcar_fuera_del_cajon(session, *, pagos_ids: list[int] = (), retiros_ids: list[int] = (), en_cajon: bool = False) -> int:
    """Daniel desmarca en el corte lo que no salió del cajón en este periodo
    (un pago hecho con otro dinero, un retiro ya contado). Queda anotado en
    el registro y deja de restarse. Devuelve cuántos cambió."""
    from pos_uniformes.database.models import CajaRetiro, EmpleadaPago

    n = 0
    for modelo, ids in ((EmpleadaPago, pagos_ids), (CajaRetiro, retiros_ids)):
        for rid in ids:
            fila = session.get(modelo, int(rid))
            if fila is not None and bool(fila.en_cajon) != en_cajon:
                fila.en_cajon = en_cajon
                session.add(fila)
                n += 1
    session.flush()
    return n


def pagos_registrados_del_periodo(session, desde: datetime | None, hasta: datetime, *, solo_en_cajon: bool = True) -> list:
    """Filas EmpleadaPago del periodo (para desglosarlas en el ticket). Por
    default solo las que sí salieron del cajón; el diálogo del corte pide todas."""
    from pos_uniformes.database.models import EmpleadaPago

    stmt = select(EmpleadaPago).where(EmpleadaPago.created_at <= hasta)
    if solo_en_cajon:
        stmt = stmt.where(EmpleadaPago.en_cajon.is_(True))
    if desde is not None:
        stmt = stmt.where(EmpleadaPago.created_at > desde)
    return list(session.scalars(stmt.order_by(EmpleadaPago.id)).all())


def estado_caja(session, ahora: datetime | None = None, otros_retiros=Decimal("0.00")) -> EstadoCaja:
    """Lo que debería haber en el cajón ahora mismo."""
    ahora = ahora or datetime.now().astimezone()
    desde = inicio_periodo(session)
    params = cargar_parametros(session)
    rows = operaciones_del_periodo(session, desde, ahora)
    # Sin red de «base sin la tabla todavía» (las tablas existen desde
    # septiembre): si no se pueden leer, el esperado no se puede calcular y
    # contar cero lo inventaba; además el rollback deshacía lo que quien
    # llamó tenía sin commit (revisión de deuda, 2026-11-12).
    from pos_uniformes.services.cajon.entradas_service import total_entradas
    from pos_uniformes.services.cajon.retiros_service import total_retiros

    retiros = total_retiros(session, desde, ahora)
    entradas = total_entradas(session, desde, ahora)
    return EstadoCaja(
        desde=desde,
        hasta=ahora,
        reactivo=params.reactivo_actual,
        resumen=resumir_periodo(rows),
        pagos=pagos_del_periodo(session, desde, ahora),
        otros_retiros=_d(otros_retiros),
        retiros=retiros,
        entradas=entradas,
    )


def cerrar_corte(
    session,
    *,
    contado,
    creado_por: str,
    reactivo_final=None,
    otros_retiros=Decimal("0.00"),
    nota: str | None = None,
    ahora: datetime | None = None,
    avisar: bool = True,
):
    """Cierra el periodo: guarda el corte y deja `reactivo_final` como fondo
    del siguiente. `contado` es el efectivo real en el cajón.

    `avisar=False`: quien lo hizo ya le dice a Daniel (el bot o la tarea del
    corte). Antes el corte del celular llegaba dos veces (2026-11-20)."""
    from pos_uniformes.database.models import LibretaCorte

    ahora = ahora or datetime.now().astimezone()
    estado = estado_caja(session, ahora, otros_retiros=otros_retiros)
    contado = _d(contado)
    reactivo_final = estado.reactivo if reactivo_final is None else _d(reactivo_final)
    if reactivo_final < 0 or contado < 0:
        raise ValueError("El contado y el reactivo no pueden ser negativos.")
    if reactivo_final > contado:
        raise ValueError("El reactivo que se queda no puede ser mayor a lo contado.")
    local = ahora.astimezone() if ahora.tzinfo else ahora
    # Regla de Daniel: su cifra final es la OFICIAL — la que se presenta, la
    # que ve el encargado y la que se audita (ticket y PWA solo leen
    # `monto_final`). Lo REAL (lo que de verdad se vendió) queda en
    # `monto_esperado` y SOLO lo ve él (historial con Ctrl+Shift+R, Telegram).
    corte = LibretaCorte(
        fecha=local.date(),
        periodo_label=_etiqueta_periodo(estado.desde, ahora),
        monto_final=contado,
        operaciones=estado.resumen.operaciones,
        piezas=estado.resumen.piezas,
        nota=(nota or "").strip()[:200] or None,
        creado_por=str(creado_por or "").strip().upper()[:40],
        desde=estado.desde,
        hasta=ahora,
        reactivo_inicial=estado.reactivo,
        monto_esperado=estado.esperado,
        retiros_pagos=estado.pagos,
        otros_retiros=estado.total_retiros,
        reactivo_final=reactivo_final,
    )
    session.add(corte)
    guardar_parametros(session, reactivo_actual=reactivo_final)  # hace commit
    if avisar:
        _avisar_corte(session, corte, estado)
    return corte


def _avisar_corte(session, corte, estado: EstadoCaja) -> None:
    """Alerta al celular de Daniel (cola que manda el bot). Nunca rompe el corte."""
    try:
        from pos_uniformes.services.alertas_service import encolar, texto_alerta_corte

        pagos = pagos_registrados_del_periodo(session, estado.desde, estado.hasta)
        encolar(session, texto_alerta_corte(corte, estado.resumen.efectivo, pagos=pagos))
    except Exception as exc:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning("Corte guardado, pero la alerta no se encoló: %s", exc)
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _avisar_corte", exc_info=True)


def ajustes_en_rango(session, desde, hasta) -> Decimal:
    """Cuánto cambió el dueño sus cortes en este rango (negativo = sacó dinero).

    Su cifra es la OFICIAL: la Libreta también la respeta, así
    que el efectivo mostrado se corrige con esta suma: esas son las cifras
    OFICIALES. Ver lo real (lo que de verdad se vendió) la ignora.
    """
    from pos_uniformes.database.models import LibretaCorte

    try:
        stmt = select(
            func.coalesce(func.sum(LibretaCorte.monto_final - LibretaCorte.monto_esperado), 0)
        ).where(
            LibretaCorte.creado_por == DUENO_CODE,
            LibretaCorte.hasta.is_not(None),
            LibretaCorte.monto_esperado > 0,
        )
        if desde is not None:
            stmt = stmt.where(LibretaCorte.hasta >= desde)
        if hasta is not None:
            stmt = stmt.where(LibretaCorte.hasta <= hasta)
        return _d(session.scalar(stmt))
    except ProgrammingError:
        # Solo una base sin las columnas nuevas vale cero. Una caída de red o
        # cualquier otro error sube: el efectivo oficial sin los ajustes del
        # dueño sería una cifra falsa (revisión de deuda, 2026-11-12).
        logger.warning("Corte: la base no tiene las columnas de ajuste; se cuentan en cero", exc_info=True)
        session.rollback()
        return Decimal("0.00")


def recordar_ocultar_tarjeta(session, valor: bool) -> None:
    """Guarda cómo dejó el dueño la casilla del corte. Nunca rompe el corte."""
    try:
        guardar_parametros(session, ocultar_tarjeta=bool(valor))
    except Exception:  # noqa: BLE001 — base sin la columna todavía
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en recordar_ocultar_tarjeta", exc_info=True)


def _etiqueta_periodo(desde: datetime | None, hasta: datetime) -> str:
    h = (hasta.astimezone() if hasta.tzinfo else hasta).strftime("%d/%m %H:%M")
    if desde is None:
        return f"hasta {h}"
    d = (desde.astimezone() if desde.tzinfo else desde).strftime("%d/%m %H:%M")
    return f"{d} → {h}"


# ─── Corte automático del encargado ──────────────────────────────────────

@dataclass(frozen=True)
class CorteAutomatico:
    corte: object            # LibretaCorte guardado
    estado: EstadoCaja       # estado con el que se cerró (ya incluye los pagos)
    pagos: list              # EmpleadaPago registrados en este corte


def pagos_que_tocan_hoy(session, hoy=None) -> list:
    """Empleadas cuyo pago cae hoy o ya se pasó y que no han cobrado hoy."""
    from datetime import date as _date

    from pos_uniformes.services.nomina.calendario_empleadas_service import cargar_horario
    from pos_uniformes.services.nomina.nomina_service import avisos_de_pago

    hoy = hoy or _date.today()
    pendientes = []
    for a in avisos_de_pago(session, hoy, dias=0):
        if a.dias_para_pago is None or a.dias_para_pago > 0:
            continue
        if cargar_horario(session, a.employee_code).fecha_ultimo_pago == hoy:
            continue  # ya cobró hoy
        pendientes.append(a)
    return pendientes


@dataclass(frozen=True)
class DatosTicketEncargado:
    """Lo que lleva el ticket del encargado, ya SIN los movimientos privados.

    Ese papel se queda en la tienda y lo lee el encargado, así que nunca
    incluye lo que el dueño marcó como privado: ni el dinero de tarjeta, ni
    las piezas, ni las comisiones de esas ventas."""

    por_empleada: list
    tarjeta: Decimal
    tarjeta_ops: int
    retiros: list
    tarjeta_neto: Decimal = Decimal("0.00")
    #: Transferencia (2026-12-17): no está en el cajón; se nombra aparte.
    transferencia: Decimal = Decimal("0.00")
    transferencia_ops: int = 0


def datos_ticket_encargado(session, desde: datetime | None, hasta: datetime) -> DatosTicketEncargado:
    from pos_uniformes.services.libreta.libreta_service import resumir_por_empleada, sin_privados

    rows = operaciones_del_periodo(session, desde, hasta)
    # Las comisiones y las piezas van completas: la empleada cobra lo que
    # trabajó. Lo que desaparece es el DINERO de los cobros privados.
    visibles = sin_privados(rows)
    from pos_uniformes.services.libreta.libreta_service import pagos_de

    # Con monedero, por la terminal pasó solo el resto (no el total).
    tarjeta = sum(
        (
            pagos_de(r).tarjeta
            for r in visibles
            if str(r.tipo) in ("venta", "abono") and bool(getattr(r, "pago_tarjeta", False))
        ),
        Decimal("0.00"),
    )
    ops = sum(
        1
        for r in visibles
        if str(r.tipo) in ("venta", "abono") and bool(getattr(r, "pago_tarjeta", False))
    )
    tarjeta_neto = sum(
        (
            _d(getattr(r, "monto_neto", None) or pagos_de(r).tarjeta)
            for r in visibles
            if str(r.tipo) in ("venta", "abono") and bool(getattr(r, "pago_tarjeta", False))
        ),
        Decimal("0.00"),
    )
    transferencias = [
        pagos_de(r).transferencia
        for r in visibles
        if str(r.tipo) in ("venta", "abono") and pagos_de(r).transferencia > 0
    ]
    from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

    retiros = retiros_del_periodo(session, desde, hasta)  # sin red: un papel sin retiros miente
    return DatosTicketEncargado(
        por_empleada=resumir_por_empleada(rows), tarjeta=tarjeta, tarjeta_ops=ops, retiros=retiros,
        tarjeta_neto=tarjeta_neto.quantize(_CENT),
        transferencia=sum(transferencias, Decimal("0.00")).quantize(_CENT),
        transferencia_ops=len(transferencias),
    )


def cerrar_corte_automatico(
    session, *, creado_por: str, ahora: datetime | None = None, nota: str | None = None,
    retirar: Decimal | None = None, fondo_final: Decimal | None = None,
    otros_retiros: Decimal = Decimal("0.00"), avisar: bool = True,
) -> CorteAutomatico:
    """Corte de un botón (encargado): registra los pagos que tocan hoy, cierra
    con el esperado como cifra final y deja el mismo fondo. Nadie cuenta ni
    captura nada; el ticket dice cuánto se vendió, a quién pagar y cuánto
    se retira.

    `retirar` (solo Daniel, desde el celular) fija cuánto sale del cajón: el
    corte cierra en fondo + esa cifra y el resto se queda. El real calculado
    igual queda guardado en `monto_esperado`, que solo ve él.

    `fondo_final` y `otros_retiros` son los dos campos del diálogo que faltaban
    desde el celular (2026-10-04): cuánto se deja de fondo esa noche, y una
    salida de último momento que no quedó apuntada. Sin ellos, un corte hecho
    de lejos cuadraba contra un fondo que ya no era y sin contar ese gasto.
    """
    from pos_uniformes.services.nomina.nomina_service import registrar_pago_con_monto

    ahora = ahora or datetime.now().astimezone()
    hoy = (ahora.astimezone() if ahora.tzinfo else ahora).date()
    pagos = []
    for aviso in pagos_que_tocan_hoy(session, hoy):
        # Fechados EXACTAMENTE a la hora del corte: así caen dentro del
        # periodo que se cierra (<= hasta) aunque `ahora` venga del caller.
        pagos.append(registrar_pago_con_monto(session, aviso.employee_code, creado_por=creado_por, fecha=hoy, momento=ahora))
    otros_retiros = _d(otros_retiros)
    estado = estado_caja(session, ahora, otros_retiros=otros_retiros)
    # Si los pagos superaron la venta, el fondo baja (no hay de dónde más
    # sacar); si no, se queda igual y el resto se retira.
    fondo = min(estado.reactivo, max(estado.esperado, Decimal("0.00")))
    contado = max(estado.esperado, Decimal("0.00"))
    if fondo_final is not None:
        # Lo que él decide dejar manda sobre lo calculado, pero nunca más de lo
        # que hay: un fondo mayor al contado dejaría el cajón debiendo.
        fondo = min(_d(fondo_final), contado)
    if retirar is not None:
        fondo = estado.reactivo if fondo_final is None else min(_d(fondo_final), estado.reactivo)
        contado = (fondo + _d(retirar)).quantize(_CENT)
    corte = cerrar_corte(
        session,
        contado=contado,
        creado_por=creado_por,
        reactivo_final=fondo,
        otros_retiros=otros_retiros,
        nota=nota,
        ahora=ahora,
        avisar=avisar,
    )
    return CorteAutomatico(corte=corte, estado=estado, pagos=pagos)
