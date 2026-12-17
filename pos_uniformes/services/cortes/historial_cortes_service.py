"""Historial de cortes (solo dueño): listar por mes y reconstruir el ticket.

Un corte guardado (`libreta_corte`) trae su periodo (`desde`/`hasta`), así
que las operaciones, los pagos y los retiros de ese periodo se vuelven a
consultar y el dinero del ticket sale igual al original. Los cortes viejos
(antes del corte por periodo, 2026-09-08) no tienen `desde`/`hasta`: se toma
el corte anterior como inicio y `created_at` como fin.

Lo que NO sale igual (2026-11-12): las «ops» por empleada se cuentan con la
regla vigente. Un corte anterior a la decisión de Daniel de que el abono no
es operación («no cuentan como operación») se reimprime sin contar sus
abonos, aunque el papel original sí los contó. Se acepta así: Daniel dijo que
no le hace falta recalcular los cortes viejos, y el dinero (efectivo,
tarjeta, pagos y retiros) no cambia. El `operaciones` guardado en
`libreta_corte` se queda con el número de su día.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

import logging
logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")
FORMATO_DUENO = "dueno"
FORMATO_ENCARGADO = "encargado"
_QUIEN_ENCARGADO = {"ENC-1", "AUTO"}


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(_CENT)


def listar_cortes_mes(session, desde: date, hasta: date) -> list:
    """Cortes con fecha en [desde, hasta], el más reciente primero."""
    from pos_uniformes.database.models import LibretaCorte

    stmt = (
        select(LibretaCorte)
        .where(LibretaCorte.fecha >= desde, LibretaCorte.fecha <= hasta)
        .order_by(LibretaCorte.fecha.desc(), LibretaCorte.id.desc())
    )
    return anotar_entradas(session, session.scalars(stmt).all())


def anotar_entradas(session, cortes) -> list:
    """Le pone a cada corte `entradas_periodo`: lo que entró al cajón en su
    periodo sin ser venta (el fondo de papá).

    El corte no lo guarda en una columna, pero sí está en el cajón: sin
    restarlo, la «venta» de `/cortes`, del detalle y del historial salía
    inflada con ese dinero, y `/ajustar` partía de una venta que no era
    (auditoría 2026-11-07, #6). Una sola consulta para todos."""
    cortes = list(cortes)
    nuevos = [c for c in cortes if not es_legacy(c) and getattr(c, "hasta", None) is not None]
    if not nuevos:
        return cortes
    try:
        from pos_uniformes.database.models import CajaEntrada

        stmt = select(CajaEntrada.monto, CajaEntrada.created_at).where(
            CajaEntrada.created_at <= max(c.hasta for c in nuevos)
        )
        desdes = [c.desde for c in nuevos]
        if all(d is not None for d in desdes):
            stmt = stmt.where(CajaEntrada.created_at > min(desdes))
        filas = list(session.execute(stmt).all())
    except Exception:  # noqa: BLE001 — sin la tabla (base sin migrar), como antes
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en anotar_entradas", exc_info=True)
        filas = []
    for c in nuevos:
        total = sum(
            (Decimal(str(monto)) for monto, cuando in filas
             if cuando <= c.hasta and (c.desde is None or cuando > c.desde)),
            Decimal("0.00"),
        )
        c.entradas_periodo = total.quantize(_CENT)
    return cortes


def _entradas(corte) -> Decimal:
    return _d(getattr(corte, "entradas_periodo", 0))


def es_legacy(corte) -> bool:
    """Corte de antes del corte por periodo (2026-09-08): era el total DEL DÍA
    ("HOY"), sin reactivo ni esperado. La migración le puso `hasta = created_at`
    pero no tiene `desde`."""
    return getattr(corte, "desde", None) is None


def periodo_del_corte(session, corte) -> tuple[datetime | None, datetime]:
    """(desde, hasta) del corte. Los viejos cubren su día: de las 00:00 a la
    hora en que se hicieron (nunca 90 días atrás ni "desde el anterior")."""
    hasta = corte.hasta or corte.created_at
    if not es_legacy(corte):
        return corte.desde, hasta
    local = hasta.astimezone() if getattr(hasta, "tzinfo", None) else hasta
    inicio_dia = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return inicio_dia, hasta


@dataclass(frozen=True)
class DatosReimpresion:
    por_empleada: list
    pagos: list
    retiros: list
    venta_efectivo: Decimal
    tarjeta: Decimal = Decimal("0.00")
    tarjeta_ops: int = 0
    transferencia: Decimal = Decimal("0.00")
    transferencia_ops: int = 0


def datos_para_reimprimir(session, corte, *, para_encargado: bool = False) -> DatosReimpresion:
    """Vuelve a consultar lo del periodo del corte para armar el ticket.

    `para_encargado=True` deja fuera los movimientos privados del dueño: ese
    papel se queda en la tienda."""
    from pos_uniformes.services.cortes.corte_caja_service import (
        operaciones_del_periodo,
        pagos_registrados_del_periodo,
        resumir_periodo,
    )
    from pos_uniformes.services.libreta.libreta_service import resumir_por_empleada, sin_privados

    desde, hasta = periodo_del_corte(session, corte)
    rows = operaciones_del_periodo(session, desde, hasta)
    if para_encargado:
        rows = sin_privados(rows)
    try:
        from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

        retiros = retiros_del_periodo(session, desde, hasta)
    except Exception:  # noqa: BLE001 — base sin la tabla todavía
        session.rollback()
        retiros = []
    resumen = resumir_periodo(rows)
    return DatosReimpresion(
        por_empleada=resumir_por_empleada(rows),
        pagos=pagos_registrados_del_periodo(session, desde, hasta),
        retiros=retiros,
        venta_efectivo=resumen.efectivo,
        tarjeta=resumen.tarjeta,
        tarjeta_ops=sum(1 for r in rows if getattr(r, "pago_tarjeta", False) and str(r.tipo) in ("venta", "abono")),
        transferencia=resumen.transferencia,
        transferencia_ops=resumen.transferencia_ops,
    )


def formato_original(corte) -> str:
    """El encargado y la tarea automática imprimen el ticket simple."""
    return FORMATO_ENCARGADO if str(corte.creado_por or "").upper() in _QUIEN_ENCARGADO else FORMATO_DUENO


def diferencia_corte(corte) -> Decimal | None:
    """Sobró (+) / faltó (−) contra lo esperado. None en cortes viejos sin esperado."""
    if corte.hasta is None or es_legacy(corte):
        return None  # los viejos no guardaron esperado
    return (_d(corte.monto_final) - _d(corte.monto_esperado)).quantize(_CENT)


def es_del_dueno(corte) -> bool:
    return str(corte.creado_por or "").upper() == "VEND-1"


def venta_oficial(corte) -> Decimal:
    """La venta que cuadra con la cifra del corte (la del ticket).

    cifra − reactivo con que abrió + pagos + gastos − lo que entró sin ser
    venta (`anotar_entradas`). En los cortes viejos (sin reactivo) la cifra
    ERA el total del día."""
    if es_legacy(corte):
        return _d(corte.monto_final)
    return (
        _d(corte.monto_final) - _d(corte.reactivo_inicial)
        + _d(corte.retiros_pagos) + _d(corte.otros_retiros) - _entradas(corte)
    ).quantize(_CENT)


def venta_real(corte) -> Decimal | None:
    """Lo que de verdad se vendió (sin los ajustes del dueño). None en los viejos."""
    if es_legacy(corte) or _d(corte.monto_esperado) <= 0:
        return None
    return (
        _d(corte.monto_esperado) - _d(corte.reactivo_inicial)
        + _d(corte.retiros_pagos) + _d(corte.otros_retiros) - _entradas(corte)
    ).quantize(_CENT)


def retirado(corte) -> Decimal:
    if es_legacy(corte):
        return Decimal("0.00")  # eran totales del día, no retiros
    return (_d(corte.monto_final) - _d(corte.reactivo_final)).quantize(_CENT)


@dataclass(frozen=True)
class TotalesCortes:
    cortes: int
    en_caja: Decimal
    retirado: Decimal
    pagos: Decimal
    otros_retiros: Decimal
    venta: Decimal = Decimal("0.00")        # lo entregado (efectivo, con ajustes)
    venta_real: Decimal = Decimal("0.00")   # lo mismo sin los ajustes del dueño
    tarjeta: Decimal = Decimal("0.00")      # cobrado con tarjeta en el mes
    transferencia: Decimal = Decimal("0.00")  # cobrado por transferencia en el mes (2026-12-17)

    @property
    def ajustes(self) -> Decimal:
        """Cuánto bajó (o subió) el dueño la cifra de los cortes del mes."""
        return (self.venta - self.venta_real).quantize(_CENT)

    @property
    def vendido(self) -> Decimal:
        """Lo que de verdad se vendió: efectivo real + tarjeta + transferencia.

        El corte solo mide el cajón, y ahí la tarjeta no entra ("tarjeta no
        está en caja"). Sumarla es lo que convierte la cifra del corte en
        **venta** (Daniel, 2026-10-01: "quiero saber solo ventas"). La
        transferencia (2026-12-17) tampoco pasa por el cajón y se suma igual."""
        return (self.venta_real + self.tarjeta + self.transferencia).quantize(_CENT)


def fuera_del_cajon_del_mes(session, desde: date, hasta: date) -> tuple[Decimal, Decimal]:
    """(tarjeta, transferencia) cobradas en el mes: ninguna pasa por el
    cajón, así que ningún corte las sabe (2026-12-17)."""
    from datetime import datetime, time as _time

    from pos_uniformes.services.cortes.corte_caja_service import operaciones_del_periodo, resumir_periodo

    inicio = datetime.combine(desde, _time.min).astimezone()
    fin = datetime.combine(hasta, _time.max).astimezone()
    resumen = resumir_periodo(operaciones_del_periodo(session, inicio, fin))
    return resumen.tarjeta, resumen.transferencia


def totales_cortes(cortes: list, *, tarjeta: Decimal | int = 0, transferencia: Decimal | int = 0) -> TotalesCortes:
    return TotalesCortes(
        cortes=len(cortes),
        en_caja=sum((_d(c.monto_final) for c in cortes), Decimal("0.00")),
        retirado=sum((retirado(c) for c in cortes), Decimal("0.00")),
        pagos=sum((_d(c.retiros_pagos) for c in cortes), Decimal("0.00")),
        otros_retiros=sum((_d(c.otros_retiros) for c in cortes), Decimal("0.00")),
        venta=sum((venta_oficial(c) for c in cortes), Decimal("0.00")),
        venta_real=sum(((venta_real(c) or venta_oficial(c)) for c in cortes), Decimal("0.00")),
        tarjeta=_d(tarjeta),
        transferencia=_d(transferencia),
    )


class SinPermiso(PermissionError):
    pass


def borrar_corte(session, corte_id: int, *, creado_por: str) -> dict:
    """Borra un corte (SOLO Daniel, VEND-1) y deja el periodo coherente.

    - Si era el ÚLTIMO corte: el periodo abierto vuelve a arrancar en el
      corte anterior (lo vendido se junta) y el reactivo regresa al que
      tenía ese corte al abrir (`reactivo_inicial`).
    - Si era uno de en medio: el siguiente corte hereda su `desde`, así que
      el tramo no se pierde.
    Los pagos y retiros no se tocan: siguen fechados y caen en el periodo
    que los contenga. Devuelve un resumen para el aviso.
    """
    from pos_uniformes.database.models import LibretaCorte
    from pos_uniformes.services.cortes.corte_caja_service import guardar_parametros

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise SinPermiso("Solo Daniel puede borrar cortes.")
    corte = session.get(LibretaCorte, int(corte_id))
    if corte is None:
        raise ValueError("Ese corte ya no existe.")
    siguiente = session.scalars(
        select(LibretaCorte).where(LibretaCorte.id != corte.id, LibretaCorte.created_at > corte.created_at)
        .order_by(LibretaCorte.created_at).limit(1)
    ).first()
    resumen = {"id": corte.id, "fecha": corte.fecha, "monto_final": _d(corte.monto_final), "era_ultimo": siguiente is None, "reactivo_restaurado": None}
    if siguiente is None:
        if not es_legacy(corte):
            guardar_parametros(session, reactivo_actual=corte.reactivo_inicial)
            resumen["reactivo_restaurado"] = _d(corte.reactivo_inicial)
    elif not es_legacy(siguiente) and siguiente.desde is not None:
        siguiente.desde = corte.desde
        siguiente.periodo_label = _etiqueta(siguiente.desde, siguiente.hasta or siguiente.created_at)
    session.delete(corte)
    session.commit()
    return resumen


def _etiqueta(desde, hasta) -> str:
    from pos_uniformes.services.cortes.corte_caja_service import _etiqueta_periodo

    return _etiqueta_periodo(desde, hasta)


def quitar_ajuste(session, corte_id: int, *, creado_por: str) -> dict:
    """Deja la cifra oficial igual a la real (SOLO el dueño, VEND-1).

    Sirve para deshacer un ajuste que fue de prueba o que ya no aplica: la
    cifra que se presenta vuelve a ser lo que de verdad se vendió, y el
    corte deja de tener diferencia. Si el corte no tenía ajuste, no hace
    nada. El reactivo no se toca: solo cambia lo que se retiró.
    """
    from pos_uniformes.database.models import LibretaCorte

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise SinPermiso("Solo el dueño puede quitar el ajuste de un corte.")
    corte = session.get(LibretaCorte, int(corte_id))
    if corte is None:
        raise ValueError("Ese corte ya no existe.")
    if es_legacy(corte) or _d(corte.monto_esperado) <= 0:
        raise ValueError("Ese corte no guarda la cifra real: no hay ajuste que quitar.")
    corte.nota = None   # sin ajuste no hay nada que explicar
    antes = _d(corte.monto_final)
    real = _d(corte.monto_esperado)
    if antes == real:
        return {"id": corte.id, "cambio": False, "monto_final": antes}
    corte.monto_final = real
    session.commit()
    return {"id": corte.id, "cambio": True, "antes": antes, "monto_final": real, "ajuste": (antes - real)}


def ajustar_corte(session, corte_id: int, *, venta, creado_por: str, nota: str = "", guardar: bool = True) -> dict:
    """Cambia la venta OFICIAL de un corte ya hecho (SOLO el dueño, VEND-1).

    `venta` es lo que se reporta. La cifra del corte se recalcula con la
    misma cuenta del ticket (venta + reactivo − pagos − gastos), así que
    "se retira" cuadra con lo que de verdad se entregó. Lo que de verdad se
    vendió sigue guardado aparte y solo lo ve el dueño.

    `nota`: **por qué**. Es obligatoria cuando el ajuste mueve dinero, porque
    sin ella ese dinero queda sin explicación: en septiembre salieron $16,349
    en ajustes y no había una sola palabra de a dónde fueron (2026-10-01). Si
    el ajuste deja la cifra igual a la real, no hace falta.
    """
    from pos_uniformes.database.models import LibretaCorte

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise SinPermiso("Solo el dueño puede ajustar un corte.")
    corte = session.get(LibretaCorte, int(corte_id))
    if corte is None:
        raise ValueError("Ese corte ya no existe.")
    if es_legacy(corte):
        raise ValueError("Los cortes viejos no guardan la venta: no se pueden ajustar.")
    anotar_entradas(session, [corte])
    venta = _d(venta)
    if venta < 0:
        raise ValueError("La venta no puede ser negativa.")
    nuevo_final = (
        venta + _d(corte.reactivo_inicial) + _entradas(corte) - _d(corte.retiros_pagos) - _d(corte.otros_retiros)
    ).quantize(_CENT)
    if nuevo_final < _d(corte.reactivo_final):
        raise ValueError(
            "Con esa venta no alcanza para dejar el reactivo del cajón "
            f"(${_d(corte.reactivo_final):,.2f})."
        )
    antes = _d(corte.monto_final)
    real_antes = venta_real(corte)
    hay_ajuste = real_antes is not None and venta != real_antes
    nota = (nota or "").strip()[:200]
    if hay_ajuste and not nota:
        raise ValueError(
            "Escribe por qué se ajusta: sin eso, ese dinero queda sin explicación."
        )
    if not guardar:
        # Solo revisar (el /ajustar del celular pregunta antes de hacerlo).
        return {"id": corte.id, "venta": venta, "monto_final": nuevo_final, "antes": antes,
                "venta_antes": venta_oficial(corte), "nota": nota}
    corte.monto_final = nuevo_final
    # La nota acompaña al ajuste; si se deja la cifra real, se borra con él.
    corte.nota = nota if hay_ajuste else None
    session.commit()
    real = venta_real(corte)
    return {
        "id": corte.id,
        "venta": venta,
        "venta_real": real,
        "sin_reportar": (real - venta) if real is not None else Decimal("0.00"),
        "monto_final": nuevo_final,
        "antes": antes,
        "retirado": retirado(corte),
        "nota": corte.nota or "",
    }
