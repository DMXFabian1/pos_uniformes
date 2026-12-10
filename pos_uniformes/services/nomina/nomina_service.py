"""Nómina de empleadas: cuánto se le paga a cada una y cuándo.

Regla (Daniel, 2026-09-08): por ciclo de pago (7 días de calendario)
    total = sueldo_base + comisiones × tarifa_comision − faltas × descuento_falta
Los valores viven en `caja_parametros` (hoy 1300 + 2/comisión − 216.67/falta).

Al registrar el pago se guarda el desglose en `empleada_pago`, se anota el
evento "pago" del calendario y el corte de caja lo descuenta del cajón.
Solo el dueño (VEND-1) y el encargado (ENC-1) registran pagos.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from pos_uniformes.services.cortes.corte_caja_service import ParametrosCaja, cargar_parametros
from pos_uniformes.services.nomina.calendario_empleadas_service import (
    ENCARGADO_CODE,
    VACACIONES,
    HorarioEmpleada,
    bloquear_empleadas,
    cargar_horario,
    comisiones_desde_ultimo_pago,
    es_dia_trabajado,
    estado_del_dia,
    faltas_netas_en_rango,
    fecha_proximo_pago,
    quienes_descansan,
    registrar_pago,
)

DIAS_POR_SEMANA = 6  # tarifa por día = sueldo_base / 6

_CENT = Decimal("0.01")
OWNER_CODE = "VEND-1"
AUTO_CODE = "AUTO"  # el corte automático (tarea programada) también registra pagos
QUIEN_PUEDE_PAGAR = frozenset({OWNER_CODE, ENCARGADO_CODE, AUTO_CODE})


def puede_pagar(employee_code: str | None) -> bool:
    return str(employee_code or "").strip().upper() in QUIEN_PUEDE_PAGAR


@dataclass(frozen=True)
class DetallePago:
    employee_code: str
    desde: date | None      # primer día que cubre (día siguiente al último pago)
    hasta: date             # último día que cubre (el día del pago)
    comisiones: int
    sueldo_base: Decimal    # modo por_dia: días × tarifa_dia
    tarifa_comision: Decimal
    faltas: int
    descuento_falta: Decimal
    dias_trabajados: int | None = None   # solo modo por_dia
    tarifa_dia: Decimal | None = None    # solo modo por_dia
    #: Préstamos aprobados que se le descuentan COMPLETOS en este pago.
    prestamos: Decimal = Decimal("0.00")

    @property
    def por_dia(self) -> bool:
        return self.dias_trabajados is not None

    @property
    def monto_comisiones(self) -> Decimal:
        return (self.tarifa_comision * self.comisiones).quantize(_CENT)

    @property
    def descuento_faltas(self) -> Decimal:
        return (self.descuento_falta * self.faltas).quantize(_CENT)

    @property
    def total(self) -> Decimal:
        total = (
            self.sueldo_base + self.monto_comisiones
            - self.descuento_faltas - self.prestamos
        )
        # Nunca negativo: si el préstamo se come el pago, se le entrega cero,
        # no se le cobra la diferencia.
        return max(total, Decimal("0.00")).quantize(_CENT)

    @property
    def prestamo_sin_cubrir(self) -> Decimal:
        """Lo que el pago no alcanzó a cubrir del préstamo.

        Como el total no baja de cero, un préstamo más grande que el sueldo
        dejaría un pedazo sin cobrar; esto lo hace visible en vez de que se
        pierda callado."""
        bruto = self.sueldo_base + self.monto_comisiones - self.descuento_faltas
        return max(self.prestamos - bruto, Decimal("0.00")).quantize(_CENT)

    @property
    def prestamo_cubierto(self) -> Decimal:
        """Lo que este pago SÍ alcanzó a descontar del préstamo.

        Es lo que se guarda como descuento y lo que se marca cobrado: lo que
        no cubrió sigue debiéndose."""
        return (self.prestamos - self.prestamo_sin_cubrir).quantize(_CENT)


@dataclass(frozen=True)
class AvisoPago:
    employee_code: str
    employee_name: str
    fecha_pago: date | None  # None = nunca se le ha pagado (sin ciclo)
    dias_para_pago: int | None
    comisiones: int
    total_estimado: Decimal
    #: Préstamos aprobados que ya van restados en `total_estimado`. Se guarda
    #: aparte para poder decir POR QUÉ el pago bajó: un total más chico sin
    #: explicación se lee como un error del programa (Daniel, 2026-10-04).
    prestamos: Decimal = Decimal("0.00")


# ─── Lógica pura ─────────────────────────────────────────────────────────

def calcular_pago(
    horario: HorarioEmpleada,
    *,
    comisiones: int,
    params: ParametrosCaja,
    hasta: date,
) -> DetallePago:
    desde = horario.fecha_ultimo_pago + timedelta(days=1) if horario.fecha_ultimo_pago else None
    inicio = desde or (hasta - timedelta(days=horario.ciclo_dias_pago - 1))
    if horario.por_dia:
        # Cobra solo los días que trabajó (marcados en su patrón o apuntados
        # como "trabajó"); no hay faltas: el día que no vino no se paga.
        tarifa_dia = (params.sueldo_base / DIAS_POR_SEMANA).quantize(_CENT)
        dias = 0
        dia = inicio
        while dia <= hasta:
            # Las vacaciones se pagan (LFT art. 76) aunque no se trabajen.
            if es_dia_trabajado(horario, dia) or estado_del_dia(horario, dia) == VACACIONES:
                dias += 1
            dia += timedelta(days=1)
        return DetallePago(
            employee_code=horario.employee_code,
            desde=desde,
            hasta=hasta,
            comisiones=int(comisiones or 0),
            sueldo_base=(tarifa_dia * dias).quantize(_CENT),
            tarifa_comision=params.tarifa_comision,
            faltas=0,
            descuento_falta=Decimal("0.00"),
            dias_trabajados=dias,
            tarifa_dia=tarifa_dia,
        )
    # Faltas menos días que trabajó de más (vino en su descanso): solo se
    # descuenta si laboró menos días de los que le tocan.
    faltas = faltas_netas_en_rango(horario, inicio, hasta)
    return DetallePago(
        employee_code=horario.employee_code,
        desde=desde,
        hasta=hasta,
        comisiones=int(comisiones or 0),
        sueldo_base=params.sueldo_base,
        tarifa_comision=params.tarifa_comision,
        faltas=faltas,
        descuento_falta=params.descuento_falta,
    )


# ─── Acceso a datos ──────────────────────────────────────────────────────

def ve_privados(quien: str | None) -> bool:
    """¿Esta persona ve el DINERO de los movimientos privados? Solo Daniel.

    Las comisiones no entran aquí: cuentan para todos, porque la empleada
    cobra lo que trabajó (decisión de Daniel, 2026-09-09)."""
    return quien is None or str(quien).strip().upper() == OWNER_CODE


def pago_pendiente(session, employee_code: str, hoy: date | None = None) -> DetallePago:
    """Lo que se le pagaría hoy a la empleada (sin registrar nada).

    El pago SIEMPRE lleva las comisiones completas, aunque la venta esté
    oculta para el encargado: esconder dinero de Daniel no puede acabar en
    que la empleada cobre de menos."""
    hoy = hoy or date.today()
    from pos_uniformes.services.nomina import prestamos_service

    horario = cargar_horario(session, employee_code)
    comisiones = comisiones_desde_ultimo_pago(session, employee_code, horario)
    detalle = calcular_pago(horario, comisiones=comisiones, params=cargar_parametros(session), hasta=hoy)
    prestamos = prestamos_service.total_por_cobrar(session, employee_code, hoy)
    return replace(detalle, prestamos=prestamos) if prestamos else detalle


def registrar_pago_con_monto(session, employee_code: str, *, creado_por: str, fecha: date | None = None, momento: datetime | None = None):
    """Calcula, guarda el desglose y anota el pago en el calendario.

    Devuelve la fila `EmpleadaPago`. Lanza PermissionError si quien paga no
    es el dueño ni el encargado."""
    from pos_uniformes.database.models import Empleada, EmpleadaPago

    if not puede_pagar(creado_por):
        raise PermissionError("Solo el dueño o el encargado registran pagos.")
    fecha = fecha or date.today()
    code = str(employee_code).strip().upper()
    # Nunca en un día que todavía no llega. El 5 de noviembre, con el domingo 8
    # seleccionado en el calendario, «Le pagué este día» registró un pago de
    # $1,370 con las 35 comisiones de la semana en curso: el contador quedó en
    # cero, el siguiente pago brincó una semana y el corte de esa tarde habría
    # restado dinero que nadie entregó (Daniel, 2026-11-05). Pagar ANTES de
    # tiempo es pagar HOY: la fecha del pago es el día en que se entregó.
    if fecha > date.today():
        raise ValueError(
            f"El {fecha:%d/%m} todavía no llega: no se puede registrar un pago en ese día. "
            "Si le pagas hoy por adelantado, elige el día de hoy."
        )
    # Un pago por persona por día. Desde el celular, «/pagar X si» dos veces
    # o dos toques en «Sí, pagar» registraban dos pagos de $1,300 el mismo
    # día: el pendiente del sueldo semanal nunca baja a cero por sí solo
    # (2026-10-10). El candado va aquí, en el servicio, para que valga para
    # el bot, el menú, el kiosko y lo que venga.
    # El candado va ANTES de revisar: dos pagos simultáneos (bot y celular a
    # la vez) ya no pueden pasar los dos la revisión; y una reasignación en
    # curso termina antes de que se cuenten las comisiones (D4, 2026-11-08).
    bloquear_empleadas(session, [code])
    ya_cobro = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha == fecha)
        .first()
    )
    if ya_cobro is not None:
        raise ValueError(
            f"Ya se le pagó hoy (${ya_cobro.total:,.2f}). "
            "Si fue un error, deshaz ese pago antes de volver a pagar."
        )
    detalle = pago_pendiente(session, code, fecha)
    emp = session.query(Empleada).filter(Empleada.codigo == code).first()
    pago = EmpleadaPago(
        employee_code=code,
        employee_name=(emp.nombre_completo if emp else code),
        fecha=fecha,
        desde=detalle.desde,
        hasta=detalle.hasta,
        comisiones=detalle.comisiones,
        sueldo_base=detalle.sueldo_base,
        tarifa_comision=detalle.tarifa_comision,
        monto_comisiones=detalle.monto_comisiones,
        faltas=detalle.faltas,
        descuento_faltas=detalle.descuento_faltas,
        descuento_prestamos=detalle.prestamo_cubierto,
        total=detalle.total,
        creado_por=str(creado_por).strip().upper(),
        dias_trabajados=detalle.dias_trabajados,
        tarifa_dia=detalle.tarifa_dia,
        # Explícito (no server_default). El corte automático pasa `momento`
        # = la hora del corte, así el pago queda DENTRO del periodo que cierra
        # (bug 2026-09-09: el bot fijaba la hora antes de registrar el pago y
        # el pago de Fanny no se restó de la venta).
        created_at=momento or datetime.now().astimezone(),
    )
    session.add(pago)
    if detalle.prestamos:
        from pos_uniformes.services.nomina import prestamos_service

        session.flush()   # el pago necesita id para dejar el rastro
        prestamos_service.marcar_cobrados(
            session, code, pago_id=int(pago.id), cubierto=detalle.prestamo_cubierto, hasta=fecha
        )
    registrar_pago(session, code, fecha)  # commit incluido
    return pago


def _pago_bloqueado(session, pago_id: int):
    """El pago, ya con el candado de su empleada tomado y releído después del
    candado (otro proceso pudo borrarlo o cambiarlo mientras esperábamos)."""
    from pos_uniformes.database.models import EmpleadaPago

    pago = session.get(EmpleadaPago, int(pago_id))
    if pago is None:
        raise ValueError("Ese pago ya no existe.")
    bloquear_empleadas(session, [pago.employee_code])
    from sqlalchemy import select

    pago = session.execute(
        select(EmpleadaPago).where(EmpleadaPago.id == int(pago_id)).execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if pago is None:
        raise ValueError("Ese pago ya no existe.")
    return pago


def deshacer_pago(session, pago_id: int, *, creado_por: str) -> dict:
    """Quita un pago registrado por error (SOLO Daniel, VEND-1).

    Borra la fila `empleada_pago`, quita la marca 💵 de ese día en el
    calendario (si no hay otro pago ese día) y regresa `fecha_ultimo_pago`
    de la empleada al día anterior al periodo que cubría el pago — así el
    siguiente corte/pago vuelve a contar ese tramo completo.
    """
    from pos_uniformes.database.models import EmpleadaEvento, EmpleadaHorario, EmpleadaPago
    from pos_uniformes.services.nomina.calendario_empleadas_service import PAGO

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise PermissionError("Solo Daniel puede deshacer pagos.")
    pago = _pago_bloqueado(session, pago_id)
    code = str(pago.employee_code).upper()
    anterior = (pago.desde - timedelta(days=1)) if pago.desde else None
    horario = session.get(EmpleadaHorario, code)
    fecha_restaurada = None
    if horario is not None and horario.fecha_ultimo_pago == pago.fecha:
        horario.fecha_ultimo_pago = anterior
        fecha_restaurada = anterior
    otro_mismo_dia = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha == pago.fecha, EmpleadaPago.id != pago.id)
        .first()
    )
    if otro_mismo_dia is None:
        for ev in session.query(EmpleadaEvento).filter(
            EmpleadaEvento.employee_code == code, EmpleadaEvento.fecha == pago.fecha, EmpleadaEvento.tipo == PAGO
        ).all():
            session.delete(ev)
    # El préstamo que este pago había descontado vuelve a deberse.
    from pos_uniformes.services.nomina.prestamos_service import regresar_cobrados

    prestamo_regresado = regresar_cobrados(session, int(pago.id))
    resumen = {"employee_code": code, "employee_name": pago.employee_name, "fecha": pago.fecha, "total": pago.total,
               "fecha_ultimo_pago": fecha_restaurada, "prestamo_regresado": prestamo_regresado}
    session.delete(pago)
    session.commit()
    return resumen


def borrar_pago_del_dia(session, employee_code: str, fecha: date, *, creado_por: str) -> dict:
    """Borra el pago de ESE día desde el calendario de la Libreta (SOLO Daniel).

    El caso (Dany, 2026-12-09): Nayeli descansó el fin de semana y aun así el
    calendario la mostraba pagada; desde el calendario no había forma de
    quitarlo (solo desde «Historial de pagos», que pocos encuentran).

    - Si ese día hay un pago guardado (`empleada_pago`), se deshace igual que
      en el historial (`deshacer_pago`): se va el registro, la marca 💵 y el
      ciclo vuelve a contar desde antes; el préstamo descontado vuelve a deberse.
    - Si solo quedó la marca 💵 sin pago guardado (marcas viejas), se quita la
      marca y, si ese era su último pago, el ciclo regresa al pago anterior.
    """
    from pos_uniformes.database.models import EmpleadaEvento, EmpleadaHorario, EmpleadaPago
    from pos_uniformes.services.nomina.calendario_empleadas_service import PAGO

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise PermissionError("Solo Daniel puede borrar pagos.")
    code = str(employee_code).strip().upper()
    pago = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha == fecha)
        .order_by(EmpleadaPago.created_at.desc())
        .first()
    )
    if pago is not None:
        return {**deshacer_pago(session, int(pago.id), creado_por=creado_por), "solo_marca": False}

    marcas = session.query(EmpleadaEvento).filter(
        EmpleadaEvento.employee_code == code, EmpleadaEvento.fecha == fecha, EmpleadaEvento.tipo == PAGO
    ).all()
    if not marcas:
        raise ValueError(f"El {fecha:%d/%m} no tiene ningún pago registrado.")
    for ev in marcas:
        session.delete(ev)
    session.flush()
    horario = session.get(EmpleadaHorario, code)
    fecha_restaurada = None
    if horario is not None and horario.fecha_ultimo_pago == fecha:
        # El último pago que quede antes de ese día (guardado o solo marcado).
        previo_pago = (
            session.query(EmpleadaPago.fecha)
            .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha < fecha)
            .order_by(EmpleadaPago.fecha.desc())
            .first()
        )
        previa_marca = (
            session.query(EmpleadaEvento.fecha)
            .filter(EmpleadaEvento.employee_code == code, EmpleadaEvento.tipo == PAGO, EmpleadaEvento.fecha < fecha)
            .order_by(EmpleadaEvento.fecha.desc())
            .first()
        )
        candidatas = [fila[0] for fila in (previo_pago, previa_marca) if fila is not None]
        fecha_restaurada = max(candidatas) if candidatas else None
        horario.fecha_ultimo_pago = fecha_restaurada
    session.commit()
    return {"employee_code": code, "employee_name": code, "fecha": fecha, "total": None,
            "fecha_ultimo_pago": fecha_restaurada, "prestamo_regresado": 0, "solo_marca": True}


def mover_fecha_pago(session, pago_id: int, nueva_fecha: date, *, creado_por: str) -> dict:
    """Corrige el DÍA de un pago que se registró tarde (SOLO Daniel, VEND-1).

    El caso (2026-10-20): a Stayce se le pagó el domingo y se registró el
    lunes desde el bot; el calendario pintaba el pago en lunes y el siguiente
    ciclo arrancaba un día corrido. Mover la fecha deja:

    - `empleada_pago.fecha` en el día real; `created_at` NO se toca (es cuándo
      se capturó).
    - las comisiones del pago se vuelven a contar hasta el FIN del día nuevo:
      el pago de Stayce traía las 20 piezas del lunes porque se capturó el
      lunes a las 17:14, pero el domingo que le pagó esas piezas no existían.
      Se le quitan al pago (y el total baja), y el siguiente ciclo las cuenta
      desde el día siguiente (`_corte_de_comisiones`): ni perdidas ni dobles.
    - la marca 💵 del calendario en el día nuevo (y fuera del viejo, si no
      hay otro pago ahí);
    - `fecha_ultimo_pago` de la empleada en el día nuevo, si ese pago era el
      último: de ahí sale cuándo le toca el siguiente.

    No se puede mover a un día en que ya tiene otro pago, ni a un día que
    todavía no llega, ni antes del periodo que cubrió.
    """
    from pos_uniformes.database.models import EmpleadaEvento, EmpleadaHorario, EmpleadaPago
    from pos_uniformes.services.nomina.calendario_empleadas_service import PAGO

    if str(creado_por or "").strip().upper() != "VEND-1":
        raise PermissionError("Solo Daniel puede cambiar la fecha de un pago.")
    pago = _pago_bloqueado(session, pago_id)
    vieja = pago.fecha
    if nueva_fecha == vieja:
        raise ValueError(f"Ese pago ya está en el {vieja:%d/%m}.")
    if nueva_fecha > date.today():
        raise ValueError("No se puede poner un pago en un día que todavía no llega.")
    if pago.desde and nueva_fecha < pago.desde:
        raise ValueError(
            f"Ese pago cubre desde el {pago.desde:%d/%m}; no puede quedar antes de eso."
        )
    code = str(pago.employee_code).upper()
    otro = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha == nueva_fecha, EmpleadaPago.id != pago.id)
        .first()
    )
    if otro is not None:
        raise ValueError(f"Ya hay otro pago el {nueva_fecha:%d/%m} (${otro.total:,.2f}).")

    pago.fecha = nueva_fecha
    # La marca del calendario: se va del día viejo si ahí no queda otro pago.
    queda_otro = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha == vieja, EmpleadaPago.id != pago.id)
        .first()
    )
    if queda_otro is None:
        for ev in session.query(EmpleadaEvento).filter(
            EmpleadaEvento.employee_code == code, EmpleadaEvento.fecha == vieja, EmpleadaEvento.tipo == PAGO
        ).all():
            session.delete(ev)
    ya_marcado = (
        session.query(EmpleadaEvento)
        .filter(EmpleadaEvento.employee_code == code, EmpleadaEvento.fecha == nueva_fecha, EmpleadaEvento.tipo == PAGO)
        .first()
    )
    if ya_marcado is None:
        session.add(EmpleadaEvento(employee_code=code, fecha=nueva_fecha, tipo=PAGO))
    horario = session.get(EmpleadaHorario, code)
    ciclo_movido = False
    if horario is not None and horario.fecha_ultimo_pago == vieja:
        horario.fecha_ultimo_pago = nueva_fecha
        ciclo_movido = True
    if pago.hasta == vieja:
        pago.hasta = nueva_fecha
    comisiones_de, total_de = int(pago.comisiones or 0), pago.total
    recontar_comisiones_de_pago(session, pago)
    session.flush()
    return {
        "employee_code": code, "employee_name": pago.employee_name, "de": vieja, "a": nueva_fecha,
        "total": pago.total, "ciclo_movido": ciclo_movido,
        "comisiones_de": comisiones_de, "comisiones_a": int(pago.comisiones or 0),
        "total_de": total_de, "total_a": pago.total,
    }


def recontar_comisiones_de_pago(session, pago) -> int:
    """Vuelve a contar las comisiones de un pago hasta el FIN del día de su
    `fecha` (desde el corte del pago anterior), y ajusta monto y total.
    Devuelve cuántas quedaron."""
    from datetime import datetime, time
    from decimal import Decimal

    from sqlalchemy import func as sa_func

    from pos_uniformes.database.models import EmpleadaPago, LibretaVenta

    code = str(pago.employee_code).upper()
    anterior = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.id != pago.id,
                EmpleadaPago.created_at < pago.created_at)
        .order_by(EmpleadaPago.created_at.desc())
        .first()
    )
    if anterior is not None and anterior.created_at is not None:
        tope = datetime.combine(anterior.fecha + timedelta(days=1), time.min).astimezone()
        inicio = min(anterior.created_at.astimezone(), tope)
    else:
        inicio = datetime.combine(pago.desde or pago.fecha, time.min).astimezone()
    fin = datetime.combine(pago.fecha + timedelta(days=1), time.min).astimezone()
    comisiones = int(session.query(sa_func.coalesce(sa_func.sum(LibretaVenta.comisiones), 0)).filter(
        LibretaVenta.employee_code == code,
        LibretaVenta.created_at >= inicio, LibretaVenta.created_at < fin,
    ).scalar() or 0)
    monto_viejo = Decimal(pago.monto_comisiones or 0)
    monto_nuevo = Decimal(comisiones) * Decimal(pago.tarifa_comision)
    pago.comisiones = comisiones
    pago.monto_comisiones = monto_nuevo
    pago.total = Decimal(pago.total or 0) - monto_viejo + monto_nuevo
    return comisiones


_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def _dia_corto(d: date) -> str:
    return f"{_DIAS[d.weekday()]} {d.day} de {_MESES[d.month - 1]}"


def desglose_de_pago(pago) -> str:
    """«sueldo $1,300.00 + 83 comisiones $166.00 − 1 falta $200.00 − préstamo $300.00»"""
    partes = [f"sueldo ${Decimal(pago.sueldo_base):,.2f}"]
    if pago.comisiones:
        partes.append(f"+ {pago.comisiones} comisiones ${Decimal(pago.monto_comisiones):,.2f}")
    if pago.faltas:
        partes.append(f"− {pago.faltas} falta{'s' if pago.faltas != 1 else ''} ${Decimal(pago.descuento_faltas):,.2f}")
    prestamo = Decimal(getattr(pago, "descuento_prestamos", 0) or 0)
    if prestamo:
        partes.append(f"− préstamo ${prestamo:,.2f}")
    return " ".join(partes)


def detalle_del_dia(session, employee_code: str, fecha: date, hoy: date | None = None) -> list[str]:
    """Lo que pasó (o va a pasar) ese día con el trabajo y el dinero de la
    empleada, un renglón por dato.

    El calendario solo decía «día normal de trabajo» en cualquier día que no
    fuera hoy: no se veía cuánto vendió un día pasado, cuánto se le pagó ni en
    qué pago entró, y de un día futuro no se sabía si tocaba cobrar
    (Daniel, 2026-11-05)."""
    from datetime import time

    from sqlalchemy import func as sa_func

    from pos_uniformes.database.models import EmpleadaPago, LibretaVenta
    from pos_uniformes.services.libreta.libreta_service import contar_operaciones_sql

    hoy = hoy or date.today()
    code = str(employee_code).strip().upper()
    lineas: list[str] = []
    pagos = (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == code, EmpleadaPago.fecha >= fecha)
        .order_by(EmpleadaPago.fecha, EmpleadaPago.id)
        .all()
    )
    if fecha <= hoy:
        inicio = datetime.combine(fecha, time.min).astimezone()
        comisiones, ventas = session.query(
            # Ventas unidas en una operación cuentan 1 (2026-11-13); las
            # comisiones, todas.
            sa_func.coalesce(sa_func.sum(LibretaVenta.comisiones), 0), contar_operaciones_sql()
        ).filter(
            LibretaVenta.employee_code == code,
            LibretaVenta.created_at >= inicio,
            LibretaVenta.created_at < inicio + timedelta(days=1),
        ).one()
        if ventas:
            lineas.append(
                f"⭐ {int(comisiones)} comisi{'ón' if int(comisiones) == 1 else 'ones'} "
                f"en {ventas} venta{'s' if ventas != 1 else ''}"
            )
        else:
            lineas.append("Sin ventas apuntadas ese día" if fecha < hoy else "Todavía sin ventas hoy")
        del_dia = [p for p in pagos if p.fecha == fecha]
        for pago in del_dia:
            lineas.append(f"💵 Se le pagaron ${Decimal(pago.total):,.2f}")
            lineas.append(f"    {desglose_de_pago(pago)}")
            if pago.desde is not None:
                lineas.append(f"    cubre del {_dia_corto(pago.desde)} al {_dia_corto(pago.hasta)}")
        if not del_dia:
            if pagos:
                lineas.append(f"Entró en el pago del {_dia_corto(pagos[0].fecha)} (${Decimal(pagos[0].total):,.2f})")
            else:
                proximo = fecha_proximo_pago(cargar_horario(session, code), hoy)
                lineas.append(
                    "Todavía no se paga" + (f": va en el pago del {_dia_corto(proximo)}" if proximo else "")
                )
        return lineas

    # ── Un día que todavía no llega ──────────────────────────────────────
    horario = cargar_horario(session, code)
    proximo = fecha_proximo_pago(horario, hoy)
    if proximo is None:
        return lineas
    if proximo < hoy:
        lineas.append(f"⚠ Tiene un pago atrasado desde el {_dia_corto(proximo)}")
        return lineas
    ciclo = horario.ciclo_dias_pago if (not horario.por_dia and horario.ciclo_dias_pago > 0) else 7
    toca = proximo
    while toca < fecha:
        toca += timedelta(days=ciclo)
    if toca == fecha:
        lineas.append("💵 Ese día le toca cobrar")
        if toca == proximo:
            pendiente = pago_pendiente(session, code, hoy)
            lineas.append(f"    hasta hoy lleva {pendiente.comisiones} comisi{'ón' if pendiente.comisiones == 1 else 'ones'}: "
                f"serían ${pendiente.total:,.2f}")
    else:
        lineas.append(f"Lo de ese día se paga el {_dia_corto(toca)}")
    return lineas


def ultimo_pago_registrado(session, employee_code: str):
    from pos_uniformes.database.models import EmpleadaPago

    return (
        session.query(EmpleadaPago)
        .filter(EmpleadaPago.employee_code == str(employee_code).strip().upper())
        .order_by(EmpleadaPago.created_at.desc())
        .first()
    )


def _empleadas_activas(session) -> list:
    from pos_uniformes.database.models import Empleada

    return list(
        session.query(Empleada)
        .filter(Empleada.activo.is_(True))
        .order_by(Empleada.nombre_completo)
        .all()
    )


def avisos_de_pago(session, hoy: date | None = None, dias: int = 7) -> list[AvisoPago]:
    """Empleadas a las que les toca pago en los próximos `dias` (incluye hoy y
    atrasados), con lo que llevan acumulado. Ordenado por fecha de pago."""
    from pos_uniformes.services.nomina import prestamos_service

    hoy = hoy or date.today()
    params = cargar_parametros(session)
    avisos: list[AvisoPago] = []
    for emp in _empleadas_activas(session):
        if emp.codigo.upper() in QUIEN_PUEDE_PAGAR:
            continue
        horario = cargar_horario(session, emp.codigo)
        proximo = fecha_proximo_pago(horario, hoy)
        if proximo is not None and (proximo - hoy).days > dias:
            continue
        comisiones = comisiones_desde_ultimo_pago(session, emp.codigo, horario)
        detalle = calcular_pago(horario, comisiones=comisiones, params=params, hasta=max(hoy, proximo or hoy))
        # El préstamo tiene que ir AQUÍ y no solo en el pago: con este número
        # el corte decide cuánto se retira del cajón, y estimar de más deja
        # dinero apartado que nunca se le entrega (bug 2026-10-04).
        prestamos = prestamos_service.total_por_cobrar(session, emp.codigo, max(hoy, proximo or hoy))
        if prestamos:
            detalle = replace(detalle, prestamos=prestamos)
        avisos.append(
            AvisoPago(
                employee_code=emp.codigo.upper(),
                employee_name=emp.nombre_completo,
                fecha_pago=proximo,
                dias_para_pago=(proximo - hoy).days if proximo else None,
                comisiones=comisiones,
                total_estimado=detalle.total,
                prestamos=prestamos,
            )
        )
    avisos.sort(key=lambda a: (a.fecha_pago is None, a.fecha_pago or hoy, a.employee_name))
    return avisos


@dataclass(frozen=True)
class ResumenEncargado:
    descansan_hoy: list[str]
    descansan_manana: list[str]
    pagos: list[AvisoPago]


def resumen_para_encargado(session, hoy: date | None = None) -> ResumenEncargado:
    """Lo que el encargado necesita ver al entrar: quién descansa hoy y
    mañana, y a quién le toca pago esta semana y cuánto."""
    from pos_uniformes.services.nomina.calendario_empleadas_service import cargar_horarios_todos

    hoy = hoy or date.today()
    horarios = cargar_horarios_todos(session)
    nombres = {e.codigo.upper(): e.nombre_completo for e in _empleadas_activas(session)}

    def _nombres(codes: list[str]) -> list[str]:
        return [nombres.get(c, c) for c in codes if c in nombres]

    return ResumenEncargado(
        descansan_hoy=_nombres(quienes_descansan(horarios, hoy)),
        descansan_manana=_nombres(quienes_descansan(horarios, hoy + timedelta(days=1))),
        pagos=avisos_de_pago(session, hoy),
    )


_DIAS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def cuando_pago(a: AvisoPago) -> str:
    """'HOY' · 'mañana' · 'viernes 11/09' · 'ATRASADO 2 día(s)' · 'sin fecha…' (en español, no %A)."""
    if a.fecha_pago is None:
        return "sin fecha (nunca se le ha pagado)"
    if a.dias_para_pago is not None and a.dias_para_pago < 0:
        return f"ATRASADO {-a.dias_para_pago} día(s)"
    if a.dias_para_pago == 0:
        return "HOY"
    if a.dias_para_pago == 1:
        return "mañana"
    return f"{_DIAS_ES[a.fecha_pago.weekday()]} {a.fecha_pago.strftime('%d/%m')}"


def texto_resumen_encargado(resumen: ResumenEncargado, hoy: date | None = None) -> str:
    """Texto corto para la pantalla del encargado / la app del celular."""
    hoy = hoy or date.today()
    partes = []
    partes.append("Hoy descansa: " + (", ".join(resumen.descansan_hoy) or "nadie"))
    partes.append("Mañana descansa: " + (", ".join(resumen.descansan_manana) or "nadie"))
    if resumen.pagos:
        lineas = []
        for a in resumen.pagos:
            cuando = cuando_pago(a)
            lineas.append(f"{a.employee_name}: {cuando} · {a.comisiones} comisiones · ${a.total_estimado:,.2f}")
        partes.append("Pagos: " + " | ".join(lineas))
    else:
        partes.append("Pagos: ninguno en los próximos 7 días")
    return "\n".join(partes)


# ─── Historial de pagos (vista del dueño) ────────────────────────────────

@dataclass(frozen=True)
class TotalEmpleada:
    employee_code: str
    employee_name: str
    pagos: int
    comisiones: int
    faltas: int
    monto_comisiones: Decimal
    descuento_faltas: Decimal
    total: Decimal
    descuento_prestamos: Decimal = Decimal("0.00")


def listar_pagos(session, *, desde: date, hasta: date, employee_code: str | None = None) -> list:
    """Pagos registrados con fecha entre `desde` y `hasta` (inclusive), del
    más reciente al más viejo."""
    from pos_uniformes.database.models import EmpleadaPago

    q = session.query(EmpleadaPago).filter(EmpleadaPago.fecha >= desde, EmpleadaPago.fecha <= hasta)
    if employee_code:
        q = q.filter(EmpleadaPago.employee_code == str(employee_code).strip().upper())
    return list(q.order_by(EmpleadaPago.fecha.desc(), EmpleadaPago.id.desc()).all())


def resumir_pagos_por_empleada(pagos: list) -> list[TotalEmpleada]:
    """Totales por empleada (puro). Ordenado por total pagado, mayor primero."""
    acc: dict[str, dict] = {}
    for p in pagos:
        code = str(p.employee_code).upper()
        a = acc.setdefault(code, {
            "nombre": p.employee_name or code, "pagos": 0, "comisiones": 0, "faltas": 0,
            "monto_comisiones": Decimal("0.00"), "descuento_faltas": Decimal("0.00"), "total": Decimal("0.00"),
            "descuento_prestamos": Decimal("0.00"),
        })
        a["pagos"] += 1
        a["comisiones"] += int(p.comisiones or 0)
        a["faltas"] += int(p.faltas or 0)
        a["monto_comisiones"] += Decimal(str(p.monto_comisiones or 0))
        a["descuento_faltas"] += Decimal(str(p.descuento_faltas or 0))
        a["descuento_prestamos"] += Decimal(str(getattr(p, "descuento_prestamos", 0) or 0))
        a["total"] += Decimal(str(p.total or 0))
    filas = [
        TotalEmpleada(
            employee_code=code,
            employee_name=a["nombre"],
            pagos=a["pagos"],
            comisiones=a["comisiones"],
            faltas=a["faltas"],
            monto_comisiones=a["monto_comisiones"].quantize(_CENT),
            descuento_faltas=a["descuento_faltas"].quantize(_CENT),
            total=a["total"].quantize(_CENT),
            descuento_prestamos=a["descuento_prestamos"].quantize(_CENT),
        )
        for code, a in acc.items()
    ]
    filas.sort(key=lambda t: (t.total, t.employee_name), reverse=True)
    return filas


def rango_mes(year: int, month: int) -> tuple[date, date]:
    primero = date(year, month, 1)
    siguiente = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return primero, siguiente - timedelta(days=1)
