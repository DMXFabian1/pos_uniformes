"""Resumen diario del negocio (para mandarlo por Telegram al cierre).

Junta en un solo texto lo que el sistema ya calcula: ventas del día,
cortes (con sobrante/faltante), pagos a empleadas, faltas, afluencia y
conversión de las cámaras, y qué viene mañana (descansos y pagos).

`recolectar(session, hoy)` lee la base; `formatear(datos)` es puro.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de
from pos_uniformes.services.nombres_empleadas_service import nombres_por_codigo
from pos_uniformes.services.telegram.telegram_formato import cifra, encabezado, es_encabezado, mensaje

import logging
logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")
_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


@dataclass(frozen=True)
class CorteResumen:
    hora: str
    creado_por: str
    contado: Decimal
    esperado: Decimal
    reactivo_final: Decimal
    retiros_pagos: Decimal
    otros_retiros: Decimal

    @property
    def diferencia(self) -> Decimal:
        return (self.contado - self.esperado).quantize(_CENT)


@dataclass(frozen=True)
class PagoResumen:
    nombre: str
    total: Decimal
    comisiones: int
    faltas: int
    prestamo: Decimal = Decimal("0.00")


@dataclass
class DatosResumen:
    fecha: date
    operaciones: int = 0
    piezas: int = 0
    ventas: Decimal = Decimal("0.00")
    abonos: Decimal = Decimal("0.00")
    apartados: Decimal = Decimal("0.00")
    efectivo: Decimal = Decimal("0.00")
    tarjeta: Decimal = Decimal("0.00")
    #: Transferencia (2026-12-17): no está en el cajón ni pasa por la terminal.
    transferencia: Decimal = Decimal("0.00")
    por_empleada: list[tuple[str, int, int]] = field(default_factory=list)  # (nombre, operaciones, comisiones)
    cortes: list[CorteResumen] = field(default_factory=list)
    horas_sin_corte: float | None = None  # desde el último corte (None = nunca)
    #: Fecha del último corte cuando hoy no hay (None = nunca, o no se leyó).
    ultimo_corte_fecha: date | None = None
    #: Cuántos apartados nuevos: el monto NO va, es dinero comprometido, no
    #: cobrado (regla «solo dinero real»; auditoría 2026-11-07).
    apartados_n: int = 0
    pagos: list[PagoResumen] = field(default_factory=list)
    faltaron: list[str] = field(default_factory=list)
    #: Desde dónde se cuenta el dinero: el último corte (None = el día de
    #: calendario, sin ningún corte o al mirar un día que no es hoy).
    inicio_corte: datetime | None = None

    @property
    def hubo_movimiento(self) -> bool:
        """¿Pasó algo en el periodo? No basta con `operaciones`: desde
        2026-11-12 la compra de una empleada con precio especial no cuenta
        como operación, pero su dinero sí entró. Un día con solo esa compra
        no debe decir «ninguna venta» y esconder el efectivo. Lo mismo un día
        con solo abonos: no son operación (Daniel, 2026-11-12) pero entró
        dinero, y `abonos` lo cuenta."""
        return bool(self.operaciones or self.ventas or self.abonos or self.apartados_n)

    @property
    def periodo(self) -> str:
        """«desde el corte de ayer a las 16:56», o «hoy»."""
        from pos_uniformes.services.libreta.libreta_service import etiqueta_desde_el_corte

        return etiqueta_desde_el_corte(self.inicio_corte, self.fecha)
    afluencia_entradas: int | None = None
    afluencia_pasan: int | None = None
    afluencia_ventas: int | None = None
    descansan_manana: list[str] = field(default_factory=list)
    pagos_proximos: list[tuple[str, str, Decimal]] = field(default_factory=list)  # (nombre, cuándo, total)
    pendientes: str = ""  # bloque de pendientes_service.texto_pendientes (ya formateado)
    #: Bloque «📱 WHATSAPP» del Centro de WhatsApp ('' = nada que contar).
    whatsapp: str = ""
    #: «💼 Tu pago: toca hoy el 3 de 4 · $2,500 → /mipago» ('' = nada que decir).
    pago_dueno: str = ""
    retiros: list[tuple[str, Decimal, str]] = field(default_factory=list)  # (motivo, monto, quién)


def _apartados(n: int) -> str:
    return "1 apartado nuevo" if n == 1 else f"{n} apartados nuevos"


def _pesos(v: Decimal) -> str:
    return f"${Decimal(v):,.2f}"


def formatear(d: DatosResumen) -> str:
    """Texto listo para Telegram (sin markdown, para que nada se rompa).

    Formato común (2026-11-20): encabezado con la fecha y, si hubo
    movimiento, lo que entró (efectivo + tarjeta) como cifra principal."""
    lineas = [encabezado("📒", "Resumen del día", d.fecha)]
    if d.hubo_movimiento:
        lineas.append(cifra(entro_real(d), "entró", emoji="💵"))
    lineas.append("")

    lineas.append("💰 VENTAS" + (f" ({d.periodo})" if d.inicio_corte is not None else ""))
    if d.hubo_movimiento:
        lineas.append(f"• {d.operaciones} operaciones · {d.piezas} piezas")
        lineas.append(f"• Ventas: {_pesos(d.ventas)}")
        if d.abonos:
            lineas.append(f"• Abonos: {_pesos(d.abonos)}")
        if d.apartados_n:
            lineas.append(f"• {_apartados(d.apartados_n)} (no es dinero cobrado)")
        lineas.append(
            f"• Efectivo: {_pesos(d.efectivo)} · Tarjeta: {_pesos(d.tarjeta)}"
            + (f" · Transferencia: {_pesos(d.transferencia)}" if d.transferencia else "")
        )
        if d.por_empleada:
            lineas.append("• Por empleada: " + ", ".join(f"{n} {o} ops/{c} com." for n, o, c in d.por_empleada))
    else:
        lineas.append(
            f"• Sin operaciones {d.periodo}." if d.inicio_corte is not None
            else "• Sin operaciones registradas hoy."
        )
    lineas.append("")

    lineas.append("🧾 CORTES")
    if d.cortes:
        for c in d.cortes:
            dif = c.diferencia
            if dif != 0 and str(c.creado_por or "").upper() == "VEND-1":
                estado = f"ajustado (real {_pesos(c.esperado)})"  # solo el dueño lo ve
            elif dif == 0:
                estado = "cuadró exacto ✅"
            elif dif > 0:
                estado = f"sobraron {_pesos(dif)} ⚠️"
            else:
                estado = f"FALTARON {_pesos(-dif)} ❗"
            lineas.append(f"• {c.hora} por {c.creado_por}: en caja {_pesos(c.contado)} · {estado}")
            extras = [f"fondo que queda {_pesos(c.reactivo_final)}"]
            if c.retiros_pagos:
                extras.append(f"pagos {_pesos(c.retiros_pagos)}")
            if c.otros_retiros:
                extras.append(f"otros retiros {_pesos(c.otros_retiros)}")
            lineas.append("   " + " · ".join(extras))
    elif d.ultimo_corte_fecha is not None and d.ultimo_corte_fecha >= d.fecha - timedelta(days=1):
        # El resumen sale a las 17:45 y la propuesta del corte a las 17:30:
        # que todavía no haya corte de hoy es lo normal, no una alarma. Antes
        # salía «❗ SIN CORTE HOY» casi a diario (el viernes ya pasaban las 24 h
        # desde el del jueves) y enseñaba a ignorar el ❗ (auditoría 2026-11-07).
        lineas.append("• Todavía no hay corte de hoy." if d.hubo_movimiento else "• Sin corte hoy (no hubo ventas).")
    elif d.ultimo_corte_fecha is not None and d.hubo_movimiento:
        lineas.append(f"• ❗ AYER NO HUBO CORTE. El último fue el {d.ultimo_corte_fecha:%d/%m}.")
    else:
        if d.horas_sin_corte is None:
            lineas.append("• Sin corte hoy (nunca se ha hecho uno).")
        elif not d.hubo_movimiento and d.horas_sin_corte >= 24:
            # Sin ventas hoy no había nada que cortar HOY: sin el ❗, pero se
            # dice desde cuándo, por si lo de ayer sigue sin corte (2026-10-10).
            lineas.append(f"• Sin corte hoy (no hubo ventas). El último fue hace {d.horas_sin_corte / 24:.1f} días.")
        elif d.horas_sin_corte >= 24:
            lineas.append(f"• ❗ SIN CORTE HOY. El último fue hace {d.horas_sin_corte / 24:.1f} días.")
        else:
            lineas.append("• Sin corte hoy.")
    lineas.append("")

    if d.retiros:
        lineas.append("💸 RETIROS DEL CAJÓN")
        for motivo, monto, quien in d.retiros:
            lineas.append(f"• {motivo}: {_pesos(monto)} ({quien})")
        lineas.append(f"• Total: {_pesos(sum((m for _, m, _ in d.retiros), Decimal('0.00')))}")
        lineas.append("")

    if d.pagos or d.faltaron:
        lineas.append("👥 EMPLEADAS")
        for p in d.pagos:
            detalle = f"{p.comisiones} com."
            if p.faltas:
                detalle += f", {p.faltas} falta(s) descontada(s)"
            if p.prestamo:
                detalle += f", préstamo −{_pesos(p.prestamo)}"
            lineas.append(f"• Pagado a {p.nombre}: {_pesos(p.total)} ({detalle})")
        if d.faltaron:
            lineas.append("• Faltaron hoy: " + ", ".join(d.faltaron))
        lineas.append("")

    if d.afluencia_entradas is not None:
        lineas.append("🚶 AFLUENCIA (cámaras)")
        entradas = d.afluencia_entradas or 0
        ventas = d.afluencia_ventas or 0
        conv = f"{100.0 * ventas / entradas:.0f}%" if entradas else "—"
        lineas.append(f"• Entraron {entradas} personas · pasaron por fuera {d.afluencia_pasan or 0}")
        lineas.append(f"• Compraron {ventas} → conversión {conv}")
        lineas.append("")

    if d.pendientes:
        lineas.append(d.pendientes)
        lineas.append("")

    if d.whatsapp:
        lineas.append(d.whatsapp)
        lineas.append("")

    if d.pago_dueno:
        lineas.append(d.pago_dueno)
        lineas.append("")

    lineas.append("📅 MAÑANA")
    lineas.append("• Descansa: " + (", ".join(d.descansan_manana) or "nadie"))
    if d.pagos_proximos:
        lineas.append("• Pagos: " + " | ".join(f"{n} {cuando} {_pesos(t)}" for n, cuando, t in d.pagos_proximos))
    return "\n".join(lineas).rstrip()


# ─── Acceso a datos ──────────────────────────────────────────────────────

def entro_real(d: "DatosResumen") -> Decimal:
    """Lo que entró: efectivo + tarjeta + transferencia (2026-12-17). Los
    abonos ya vienen dentro (`resumir_periodo` suma cada abono a su forma de
    pago); sumarlos otra vez inflaba «Entró» en `/hoy` (auditoría 2026-11-07)."""
    return d.efectivo + d.tarjeta + d.transferencia


def texto_hoy(d: DatosResumen, *, quien_esta: list[str] | None = None, ahora=None) -> str:
    """Cómo va el día **ahora**, en un vistazo (Daniel, 2026-09-25).

    El resumen de la noche es para cerrar; esto es para consultarlo tres veces
    al día sin leer un muro. Solo **dinero real** —efectivo, tarjeta, abonos—;
    los apartados van aparte y marcados, porque son dinero comprometido, no
    cobrado.
    """
    from datetime import datetime

    momento = ahora or datetime.now()
    # Formato común (2026-11-20): encabezado con fecha y hora, y lo que entró
    # como cifra principal. Encabeza el menú fijado: se queda igual de corto.
    lineas = [encabezado("📅", "Hoy", datetime.combine(d.fecha, momento.time()), hora=True)]
    if d.hubo_movimiento:
        # La misma línea que /pulso, con la misma etiqueta: «entró hoy» o
        # «entró desde el corte…»; lo de antes del corte no es «hoy» (2026-11-20).
        cuando = d.periodo if d.inicio_corte is not None else "hoy"
        lineas.append(cifra(entro_real(d), f"entró {cuando}"))
    # Sin movimiento, «Ninguna venta {periodo}» ya dice desde cuándo.
    lineas.append("")

    if not d.hubo_movimiento:
        lineas.append(
            f"Ninguna venta {d.periodo}." if d.inicio_corte is not None
            else "Todavía no se registra ninguna venta."
        )
    else:
        lineas.append(
            f"efectivo {_pesos(d.efectivo)} · tarjeta {_pesos(d.tarjeta)}"
            + (f" · transferencia {_pesos(d.transferencia)}" if d.transferencia else "")
        )
        if d.abonos:
            lineas.append(f"(incluye {_pesos(d.abonos)} de abonos)")
        lineas.append(f"🛍 {d.operaciones} operaciones · {d.piezas} piezas")
        if d.apartados_n:
            lineas.append(f"📦 {_apartados(d.apartados_n)} (no es dinero cobrado)")

    if quien_esta:
        lineas.append("")
        lineas.append("👥 " + ", ".join(quien_esta))

    if d.horas_sin_corte is not None and d.horas_sin_corte >= 1:
        lineas.append("")
        horas = int(d.horas_sin_corte)
        cuanto = "una hora" if horas == 1 else f"{horas} horas"
        lineas.append(f"🧾 Sin corte desde hace {cuanto}.")
    elif not d.cortes:
        lineas.append("")
        lineas.append("🧾 Todavía no hay corte hoy.")

    return "\n".join(lineas)


def recolectar(session, hoy: date | None = None, *, todo_el_dia: bool = False) -> DatosResumen:
    """Lee todo lo del día. Cada bloque es defensivo: si una tabla no existe
    (base sin migrar) ese bloque se omite y el resto sale igual."""
    from pos_uniformes.services.cortes.corte_caja_service import resumir_periodo
    from pos_uniformes.services.libreta.libreta_service import (
        cuenta_como_operacion,
        listar_operaciones,
        resumir_por_empleada,
        ventana_hoy,
    )

    nombres_por_codigo(session)   # los códigos salen como nombres en todo el resumen

    hoy = hoy or date.today()
    dia_desde, dia_hasta = ventana_hoy(hoy)
    d = DatosResumen(fecha=hoy)

    # El dinero cuenta DESDE EL ÚLTIMO CORTE, como la Libreta y el corte: lo
    # vendido después del corte de ayer es dinero de hoy (Daniel, 2026-10-15).
    # Solo al mirar el día de hoy; un día pasado se lee por calendario.
    desde, hasta = dia_desde, dia_hasta
    if hoy == date.today():
        try:
            from pos_uniformes.services.cortes.corte_caja_service import inicio_periodo
            from pos_uniformes.services.libreta.libreta_service import hora_local

            d.inicio_corte = hora_local(inicio_periodo(session))
        except Exception:  # noqa: BLE001 — sin el dato, el día de calendario
            session.rollback()
        if todo_el_dia and d.inicio_corte is not None and d.inicio_corte.date() == hoy:
            # El RESUMEN del día cuenta el día completo aunque ya se haya hecho
            # el corte: desde donde empezó el primer corte de hoy. Si Daniel
            # contestaba la propuesta de las 17:30 antes de las 17:45, el
            # resumen salía «Sin operaciones desde el corte de hoy a las 17:3x»
            # (auditoría 2026-11-07). /hoy sigue desde el último corte, como la
            # Libreta.
            d.inicio_corte = _inicio_del_primer_corte_de_hoy(session, hoy)
        if d.inicio_corte is not None:
            desde = d.inicio_corte

    from pos_uniformes.services.libreta.libreta_service import desde_el_corte

    from pos_uniformes.services.cortes.corte_caja_service import sin_compras_a_cuenta

    rows = desde_el_corte(listar_operaciones(session, desde=desde, hasta=hasta), d.inicio_corte, hoy)
    # Como el corte: la compra a cuenta de una empleada no es efectivo que
    # entró; sin esto /resumen y el corte no cuadraban (revisión, 2026-11-12).
    rows = sin_compras_a_cuenta(session, rows)
    r = resumir_periodo(rows)
    d.operaciones, d.piezas = r.operaciones, r.piezas
    d.ventas, d.abonos, d.apartados, d.efectivo, d.tarjeta = r.ventas, r.abonos, r.apartados, r.efectivo, r.tarjeta
    d.transferencia = r.transferencia
    # Con la regla única (2026-11-12): el apartado de una empleada con precio
    # especial no cuenta como apartado nuevo.
    d.apartados_n = sum(1 for row in rows if cuenta_como_operacion(row, ("apartado",)))
    d.por_empleada = [
        (_nombre_de(e.employee_name or e.employee_code, corto=True), e.operaciones, e.comisiones)
        for e in resumir_por_empleada(rows)
    ]

    _bloque(session, lambda: _cortes(session, d, hoy))
    _bloque(session, lambda: _pagos(session, d, desde, hasta))
    _bloque(session, lambda: _faltas(session, d, hoy))
    # Las cámaras sí van por día: cuenta gente que entró hoy, no dinero.
    _bloque(session, lambda: _afluencia(session, d, dia_desde, dia_hasta))
    _bloque(session, lambda: _manana(session, d, hoy))
    _bloque(session, lambda: _pendientes(session, d, hoy))
    _bloque(session, lambda: _retiros(session, d, desde, hasta))
    _bloque(session, lambda: _pago_dueno(session, d, hoy))
    if hoy == date.today():  # lo pendiente es de ahora; un día pasado no lo tiene
        _bloque(session, lambda: _whatsapp(session, d))
    return d


def _whatsapp(session, d: DatosResumen) -> None:
    """Avisos y campañas del Centro de WhatsApp (sin sus tablas, nada)."""
    from pos_uniformes.services.whatsapp.centro_whatsapp_service import texto_resumen

    d.whatsapp = texto_resumen(session)


def _pago_dueno(session, d: DatosResumen, hoy: date) -> None:
    """La línea del pago de Daniel si hoy toca, mañana toca o va atrasado.
    Sin cuenta configurada (o sin tablas), nada: el resumen sale igual."""
    from pos_uniformes.services.telegram.telegram_mi_pago_service import aviso

    d.pago_dueno = aviso(session, hoy, incluir_manana=True)


def _inicio_del_primer_corte_de_hoy(session, hoy: date):
    """Dónde empezó el periodo que cerró el primer corte de hoy (None si fue
    el primer corte de la historia: entonces se cuenta el día de calendario)."""
    from pos_uniformes.database.models import LibretaCorte
    from pos_uniformes.services.libreta.libreta_service import hora_local

    primero = session.query(LibretaCorte).filter(LibretaCorte.fecha == hoy).order_by(LibretaCorte.id).first()
    if primero is None or primero.desde is None:
        return None
    return hora_local(primero.desde)


def _retiros(session, d: DatosResumen, desde: datetime, hasta: datetime) -> None:
    from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

    d.retiros = [(r.motivo, Decimal(r.monto), _nombre_de(r.creado_por)) for r in retiros_del_periodo(session, desde - timedelta(seconds=1), hasta)]


def _pendientes(session, d: DatosResumen, hoy: date) -> None:
    from pos_uniformes.services.pendientes_service import pendientes_del_dia, texto_pendientes

    d.pendientes = texto_pendientes(pendientes_del_dia(session, hoy))


def texto_solo_pendientes(session, hoy: date | None = None) -> str:
    """Recordatorio de mediodía: solo lo que falta por registrar.

    Formato común (2026-11-20): «📌 PENDIENTES · vie 20 nov» y la lista; el
    título que trae el bloque («📌 PENDIENTES») no se repite."""
    from pos_uniformes.services.pendientes_service import pendientes_del_dia, texto_pendientes

    hoy = hoy or date.today()
    texto = texto_pendientes(pendientes_del_dia(session, hoy))
    renglones = texto.splitlines()
    if renglones and (renglones[0].startswith("📌") or es_encabezado(renglones[0])):
        renglones = renglones[1:]
    # Avisos de WhatsApp por mandar: a mediodía todavía hay tiempo (10–19 h).
    linea_wa = ""
    if hoy == date.today():
        try:
            from pos_uniformes.services.whatsapp.centro_whatsapp_service import linea_avisos

            linea_wa = linea_avisos(session)
        except Exception:  # noqa: BLE001 — base sin migrar: el recordatorio sale igual
            session.rollback()
    if linea_wa:
        renglones.append(linea_wa)
    if not renglones:
        return ""
    return mensaje("📌", "Pendientes", cuando=hoy, detalle=renglones)


def _bloque(session, fn) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001
        try:
            session.rollback()
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _bloque", exc_info=True)


def _cortes(session, d: DatosResumen, hoy: date) -> None:
    from pos_uniformes.database.models import LibretaCorte

    filas = (
        session.query(LibretaCorte)
        .filter(LibretaCorte.fecha == hoy)
        .order_by(LibretaCorte.id)
        .all()
    )
    for c in filas:
        momento = c.hasta or c.created_at
        momento = momento.astimezone() if momento.tzinfo else momento
        d.cortes.append(
            CorteResumen(
                hora=momento.strftime("%H:%M"),
                creado_por=_nombre_de(c.creado_por),
                contado=Decimal(c.monto_final),
                esperado=Decimal(c.monto_esperado or 0),
                reactivo_final=Decimal(c.reactivo_final or 0),
                retiros_pagos=Decimal(c.retiros_pagos or 0),
                otros_retiros=Decimal(c.otros_retiros or 0),
            )
        )
    if not filas:
        ultimo = session.query(LibretaCorte).order_by(LibretaCorte.id.desc()).first()
        if ultimo is not None:
            d.ultimo_corte_fecha = ultimo.fecha
            momento = ultimo.hasta or ultimo.created_at
            ahora = datetime.now(momento.tzinfo) if momento.tzinfo else datetime.now()
            d.horas_sin_corte = (ahora - momento).total_seconds() / 3600


def _pagos(session, d: DatosResumen, desde: datetime, hasta: datetime) -> None:
    from pos_uniformes.database.models import EmpleadaPago

    filas = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.created_at >= desde, EmpleadaPago.created_at <= hasta)
        .order_by(EmpleadaPago.id)
        .all()
    )
    d.pagos = [
        PagoResumen(
            nombre=_nombre_de(p.employee_name or p.employee_code, corto=True),
            total=Decimal(p.total),
            comisiones=int(p.comisiones or 0),
            faltas=int(p.faltas or 0),
            prestamo=Decimal(str(getattr(p, "descuento_prestamos", 0) or 0)),
        )
        for p in filas
    ]


def _faltas(session, d: DatosResumen, hoy: date) -> None:
    from pos_uniformes.database.models import Empleada, EmpleadaEvento
    from pos_uniformes.services.nomina.calendario_empleadas_service import FALTA

    nombres = {e.codigo.upper(): e.nombre_completo.split()[0] for e in session.query(Empleada).all()}
    filas = session.query(EmpleadaEvento).filter(EmpleadaEvento.fecha == hoy, EmpleadaEvento.tipo == FALTA).all()
    d.faltaron = [nombres.get(f.employee_code.upper(), f.employee_code) for f in filas]


def _afluencia(session, d: DatosResumen, desde: datetime, hasta: datetime) -> None:
    from pos_uniformes.services.camaras.afluencia_service import resumen_afluencia, totales

    filas = [f for f in resumen_afluencia(session, desde=desde, hasta=hasta) if f.hora.date() == d.fecha]
    t = totales(filas)
    if t is None or not (t.entradas or t.pasan):
        return
    d.afluencia_entradas, d.afluencia_pasan, d.afluencia_ventas = t.entradas, t.pasan, t.ventas


def _manana(session, d: DatosResumen, hoy: date) -> None:
    from pos_uniformes.services.nomina.nomina_service import avisos_de_pago, resumen_para_encargado

    r = resumen_para_encargado(session, hoy)
    d.descansan_manana = [n.split()[0] for n in r.descansan_manana]
    proximos = []
    for a in avisos_de_pago(session, hoy, dias=7):
        if a.dias_para_pago is None:
            cuando = "sin fecha"
        elif a.dias_para_pago < 0:
            cuando = f"ATRASADO {-a.dias_para_pago}d"
        elif a.dias_para_pago == 0:
            cuando = "hoy (pendiente)"
        elif a.dias_para_pago == 1:
            cuando = "mañana"
        else:
            cuando = _DIAS[a.fecha_pago.weekday()] if a.fecha_pago else ""
        proximos.append((a.employee_name.split()[0], cuando, a.total_estimado))
    d.pagos_proximos = proximos
