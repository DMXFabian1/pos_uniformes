"""Ejecutar el corte "a distancia": lo pide Daniel por Telegram (/corte) o la
tarea programada. Hace el corte automático, encola el ticket del encargado a
la impresora de la tienda y devuelve el texto para responder.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pos_uniformes.services.telegram.telegram_formato import cifra, encabezado

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoCorte:
    hecho: bool
    mensaje: str
    impreso: bool = False
    #: El texto del papel; "" si no se pudo armar completo. Con él se hace la
    #: foto que llega al celular, aunque la impresora no lo haya recibido
    #: (2026-12-31).
    ticket: str = ""


class CorteHecho(str):
    """El mensaje de un corte que SÍ se hizo (2026-11-20). Es un texto como
    cualquier otro; el bot lo reconoce para conservarlo y, desde 2026-12-31,
    trae el ticket para mandar su foto."""

    ticket: str = ""

    def __new__(cls, mensaje: str, ticket: str = "") -> CorteHecho:
        texto = super().__new__(cls, mensaje)
        texto.ticket = ticket
        return texto


def texto_estado_actual(session, ahora: datetime | None = None) -> str:
    """Qué hay en caja ahora mismo (para /estado)."""
    from pos_uniformes.services.cortes.corte_caja_service import estado_caja, pagos_que_tocan_hoy
    from pos_uniformes.services.libreta.libreta_service import texto_operaciones

    ahora = ahora or datetime.now().astimezone()
    e = estado_caja(session, ahora)
    avisos = pagos_que_tocan_hoy(session, ahora.date())
    desde = f"desde {e.desde.astimezone():%d/%m %H:%M}" if e.desde else "sin corte previo"
    # Formato común del bot (2026-11-20): encabezado con la hora, y la cifra
    # que se viene a buscar —lo que debe haber en el cajón— justo debajo.
    lineas = [
        encabezado("💰", "Caja ahora", ahora, hora=True),
        cifra(e.esperado, "debe haber en el cajón"),
        "",
        f"Cuenta {desde}:",
        f"• Venta efectivo: ${e.resumen.efectivo:,.2f} ({texto_operaciones(e.resumen.operaciones, getattr(e.resumen, 'num_abonos', 0), corto=True)})",
    ]
    if e.resumen.tarjeta:
        lineas.append(f"• Tarjeta: ${e.resumen.tarjeta:,.2f}")
    if e.pagos:
        lineas.append(f"• Pagos ya hechos: -${e.pagos:,.2f}")
    if e.total_retiros:
        lineas.append(f"• Retiros apuntados: -${e.total_retiros:,.2f}")
    if avisos:
        lineas.append("• Pagos que tocan hoy: " + ", ".join(f"{a.employee_name.split()[0]} ${a.total_estimado:,.2f}" for a in avisos))
    lineas.append(f"• Reactivo: ${e.reactivo:,.2f} · Debe haber: ${e.esperado:,.2f}")
    return "\n".join(lineas)


def cifras_de_propuesta(session, ahora: datetime | None = None):
    """(retiro, fondo) de la propuesta. Un solo lugar que haga esta cuenta.

    La hacían tres —el texto, los botones y la pantalla de cantidades— y tres
    copias de una resta de dinero es una que algún día va a decir otra cosa.
    """
    from pos_uniformes.services.cortes.corte_caja_service import estado_caja, pagos_que_tocan_hoy

    ahora = ahora or datetime.now().astimezone()
    e = estado_caja(session, ahora)
    avisos = pagos_que_tocan_hoy(session, ahora.date())
    return max(_de_la_venta(e, avisos), Decimal("0.00")), Decimal(e.reactivo)


def _de_la_venta(e, avisos) -> Decimal:
    """Lo que queda de la venta tras pagar y lo que ya salió. Negativo si los
    pagos fueron más: eso se toma del fondo.

    Suma lo que entró sin ser venta (fondo de papá): está en el cajón para
    cubrir la nómina y la propuesta no lo contaba (auditoría 2026-11-07)."""
    total_pagos = sum((Decimal(a.total_estimado) for a in avisos), Decimal("0.00"))
    entradas = Decimal(getattr(e, "entradas", 0) or 0)
    return (e.resumen.efectivo + entradas - e.pagos - total_pagos - e.total_retiros).quantize(Decimal("0.01"))


def tarjeta_del_periodo(session, ahora: datetime | None = None) -> Decimal:
    """Lo cobrado con tarjeta desde el último corte.

    Se ofrece como cantidad para bajarle a la venta porque es lo que Daniel
    baja casi siempre: no entró al cajón, así que la cifra del papel no debe
    contarlo (07/10)."""
    from pos_uniformes.services.cortes.corte_caja_service import estado_caja

    ahora = ahora or datetime.now().astimezone()
    return Decimal(estado_caja(session, ahora).resumen.tarjeta or 0)


def texto_propuesta_corte(session, ahora: datetime | None = None) -> str:
    """Lo que llega al celular a la hora del corte: qué hay y qué pasaría si
    lo haces. Nada se guarda ni se imprime hasta que Daniel conteste."""
    from pos_uniformes.services.cortes.corte_caja_service import estado_caja, pagos_que_tocan_hoy
    from pos_uniformes.services.libreta.libreta_service import texto_operaciones

    ahora = ahora or datetime.now().astimezone()
    e = estado_caja(session, ahora)
    avisos = pagos_que_tocan_hoy(session, ahora.date())
    de_la_venta = _de_la_venta(e, avisos)
    # Formato común del bot (2026-11-20): encabezado con fecha y hora, y la
    # venta en efectivo como cifra principal; el desglose y lo que pasaría
    # quedan como detalle.
    lineas = [
        encabezado("🧾", "¿Hacemos el corte?", ahora, hora=True),
        cifra(e.resumen.efectivo, "de venta en efectivo "
              f"({texto_operaciones(e.resumen.operaciones, getattr(e.resumen, 'num_abonos', 0), corto=True)})"),
        "",
    ]
    if e.resumen.tarjeta:
        lineas.append(f"• Con tarjeta: ${e.resumen.tarjeta:,.2f} (no entra al cajón)")
    if getattr(e, "entradas", 0):
        lineas.append(f"• Entró sin ser venta (fondo de papá…): +${Decimal(e.entradas):,.2f}")
    for a in avisos:
        prest = Decimal(getattr(a, "prestamos", 0) or 0)
        resta = f" (ya sin ${prest:,.2f} del préstamo)" if prest else ""
        lineas.append(f"• Pagar a {a.employee_name.split()[0]}: ${Decimal(a.total_estimado):,.2f}{resta}")
    if e.pagos:
        lineas.append(f"• Pagos ya hechos: -${e.pagos:,.2f}")
    if e.total_retiros:
        lineas.append(f"• Ya salió del cajón: -${e.total_retiros:,.2f}")
    # Lo que PASA si se hace, aparte de lo que HAY. Antes iban las dos cifras
    # en un mismo renglón separadas por un punto, y la consecuencia se leía
    # como un dato más de la lista. Y que se imprime en la tienda no se decía
    # en ninguna parte: eso es lo que vuelve el corte un hecho, no un número
    # (Daniel, 07/10: «esas opciones son poco claras»).
    if de_la_venta >= 0:
        consecuencia = [f"  sacas ${de_la_venta:,.2f} y se quedan ${e.reactivo:,.2f} para mañana"]
    else:
        # Decía «sacas $-1,200» (auditoría 2026-11-07, #11): los pagos fueron
        # más que la venta y la diferencia sale del fondo.
        queda = (Decimal(e.reactivo) + de_la_venta).quantize(Decimal("0.01"))
        consecuencia = ["  no sacas nada: los pagos son más que la venta",
                        f"  se toman ${-de_la_venta:,.2f} del fondo"
                        + (f" y se quedan ${queda:,.2f} para mañana" if queda >= 0
                           else f" y aun así faltan ${-queda:,.2f}")]
    if lineas[-1]:
        lineas.append("")
    lineas += ["Si lo hago ahora:", *consecuencia, "  se imprime el ticket en la tienda"]
    return "\n".join(lineas)


def propuesta_de_corte(session, ahora: datetime | None = None) -> tuple[str, str]:
    """(texto, botones) de la propuesta. Lo que se manda a Telegram, de una.

    Juntos y no en dos llamadas: el texto dice una cifra y los botones ofrecen
    esa misma: pedirlos por separado deja la puerta abierta a que un día no
    coincidan.
    """
    ahora = ahora or datetime.now().astimezone()
    return texto_propuesta_corte(session, ahora), botones_propuesta_corte(session, ahora)


def botones_propuesta_corte(session, ahora: datetime | None = None) -> str:
    """Los botones que acompañan a la propuesta.

    Antes el mensaje terminaba dictando comandos —«toca /corte», «o escribe
    /corte 5000 y agrega sintarjeta»—: cuatro renglones de instrucciones para la
    cosa que más se hace con el bot. Ahora la decisión se toma ahí mismo.
    """
    from pos_uniformes.services.telegram.telegram_corte_botones_service import botones_de_propuesta

    retiro, fondo = cifras_de_propuesta(session, ahora)
    return botones_de_propuesta(retiro, fondo)


def _local_hora(corte) -> str:
    momento = getattr(corte, "created_at", None)
    try:
        return momento.astimezone().strftime("a las %H:%M") if momento else "hoy"
    except Exception:  # noqa: BLE001
        logger.debug("Error ignorado en _local_hora", exc_info=True)
        return "hoy"


#: Un corte de hace menos que esto es «el mismo» (doble toque, dedazo): el
#: segundo pide la palabra «segundo». Uno más viejo es otro corte del día.
MINUTOS_ENTRE_CORTES = 60


def _reciente(previo, ahora: datetime) -> bool:
    momento = getattr(previo, "hasta", None) or getattr(previo, "created_at", None)
    if momento is None:
        return True
    try:
        a = ahora if ahora.tzinfo else ahora.astimezone()
        m = momento if momento.tzinfo else momento.astimezone()
        return (a - m).total_seconds() < MINUTOS_ENTRE_CORTES * 60
    except Exception:  # noqa: BLE001 — sin saberlo, se frena como antes
        logger.debug("Error ignorado en _reciente", exc_info=True)
        return True


def hacer_corte_y_avisar(
    session, *, creado_por: str, ahora: datetime | None = None,
    retirar: Decimal | None = None, sin_tarjeta: bool | None = None,
    fondo: Decimal | None = None, otros: Decimal | None = None, nota: str = "",
) -> ResultadoCorte:
    """Corte + ticket a la impresora. Devuelve el mensaje para Telegram.

    `retirar`: cuánto sale del cajón (Daniel entrega menos). El ticket cuadra
    con esa cifra —venta declarada = retiro + pagos + salidas— y el real
    calculado queda guardado en `monto_esperado`, que solo ve él.
    `sin_tarjeta`: los cobros con tarjeta del periodo quedan privados y el
    papel no los menciona. **None = lo que el dueño dejó guardado** (la casilla
    del corte del kiosko, que vive en `caja_parametros.ocultar_tarjeta`). Antes
    el default era False y pisaba esa preferencia: el kiosko ocultaba las
    tarjetas y el celular las sacaba, y para que coincidieran había que
    acordarse de escribir «sintarjeta» cada noche (Daniel, 2026-10-07).
    `fondo`: cuánto se deja en el cajón esa noche (si no, el de siempre).
    `otros`: una salida de último momento que no quedó apuntada.
    `nota`: por qué. Los tres faltaban desde el celular (2026-10-04)."""
    from pos_uniformes.services.trabajos import trabajos_service
    from pos_uniformes.services.cortes.corte_caja_service import (
        cerrar_corte_automatico,
        estado_caja,
        operaciones_del_periodo,
        pagos_que_tocan_hoy,
    )
    from pos_uniformes.services.libreta.libreta_service import resumir_por_empleada
    from pos_uniformes.services.cortes.corte_ticket_texto_service import (
        contar_tarjeta,
        lineas_pago_dueno,
        pagos_previos_del_periodo,
        texto_ticket_corte_encargado,
    )

    ahora = ahora or datetime.now().astimezone()
    if sin_tarjeta is None:
        from pos_uniformes.services.cortes.corte_caja_service import cargar_parametros

        try:
            sin_tarjeta = bool(getattr(cargar_parametros(session), "ocultar_tarjeta", False))
        except Exception:  # noqa: BLE001 — sin preferencia, como siempre
            sin_tarjeta = False
    estado = estado_caja(session, ahora)
    avisos = pagos_que_tocan_hoy(session, ahora.date())
    if not estado.resumen.hubo_movimiento and not avisos:
        return ResultadoCorte(False, "Sin corte: no hay ventas ni pagos desde el último corte.")
    from pos_uniformes.services.cortes.corte_caja_service import ultimo_corte

    previo = ultimo_corte(session)
    if (previo is not None and previo.fecha == ahora.date() and "segundo" not in (nota or "").lower()
            and _reciente(previo, ahora)):
        # Dos toques con una venta en medio hacían dos cortes el mismo día.
        # El segundo se pide con la palabra «segundo» en la nota (2026-10-10).
        # Pero solo si el otro es de hace un rato: con un corte a mediodía el
        # de la tarde no se podía hacer (ningún botón manda «segundo») y el
        # cierre automático fallaba diciendo «Cerré el día» (auditoría
        # 2026-11-07, #7).
        hora_previo = _local_hora(previo)
        return ResultadoCorte(
            False,
            f"Hoy ya hay un corte ({hora_previo}). Si de verdad quieres otro, manda:\n"
            "/corte segundo",
        )
    if retirar is not None:
        # «/corte 50000» con un dedo de más cerraba un corte con más dinero
        # del que había y el ticket declaraba una venta inflada (2026-10-10).
        # Pero se comparaba contra TODO el cajón: con el fondo adentro y sin
        # la nómina de hoy, que el corte paga antes de retirar. Con fondo
        # $2,000, efectivo $4,000 y nómina $1,400 dejaba pasar «/corte 5500»
        # y declaraba una venta de $6,900 (auditoría 2026-11-07). Lo que de
        # verdad se puede sacar es lo que queda después de pagar y de dejar
        # el fondo.
        pagos_hoy = sum((Decimal(getattr(a, "total_estimado", 0) or 0) for a in avisos), Decimal("0.00"))
        se_queda = Decimal(estado.reactivo) if fondo is None else min(Decimal(fondo), Decimal(estado.reactivo))
        se_puede = (Decimal(estado.esperado) - pagos_hoy - se_queda).quantize(Decimal("0.01"))
        if Decimal(retirar) > se_puede:
            cuenta = [f"en el cajón ${Decimal(estado.esperado):,.2f}"]
            if pagos_hoy:
                cuenta.append(f"menos los pagos de hoy ${pagos_hoy:,.2f}")
            cuenta.append(f"menos el fondo que se queda ${se_queda:,.2f}")
            return ResultadoCorte(
                False,
                f"No hay tanto en el cajón: lo más que se puede sacar es ${max(se_puede, Decimal('0')):,.2f} "
                f"({', '.join(cuenta)}) y pediste ${Decimal(retirar):,.2f}.\n"
                "Revisa la cifra y vuelve a mandar /corte.",
            )

    auto = cerrar_corte_automatico(
        session, creado_por=creado_por, ahora=ahora, retirar=retirar,
        fondo_final=fondo, otros_retiros=otros or Decimal("0.00"),
        nota=nota or None,
        avisar=False,      # el mensaje de este corte ya es el aviso (2026-11-20)
    )
    if sin_tarjeta:
        from pos_uniformes.services.libreta.libreta_service import marcar_privadas_del_periodo

        marcar_privadas_del_periodo(
            session, auto.estado.desde, auto.estado.hasta, creado_por=creado_por
        )
    # El corte se guarda AQUÍ, antes de armar el papel y encolarlo. Antes el
    # único commit venía después de enviar_corte: si eso fallaba (o fallaba
    # la lectura de retiros, que hace rollback), el corte y sus pagos se
    # perdían y el celular ya había dicho «Corte hecho» (2026-10-10).
    session.commit()
    rows = operaciones_del_periodo(session, auto.estado.desde, auto.estado.hasta)
    ya_pagados = pagos_previos_del_periodo(session, auto)
    # Retiros y entradas del papel. Si no se pueden leer, el corte ya quedó
    # guardado (commit de arriba), pero el papel NO sale: antes salía sin
    # retiros ni entradas, como si no hubiera habido (revisión de deuda,
    # 2026-11-12). El mensaje lo dice y se reimprime desde 🧾 Cortes.
    from pos_uniformes.services.cortes.corte_caja_service import datos_ticket_encargado
    from pos_uniformes.services.cajon.entradas_service import entradas_del_periodo
    from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

    try:
        retiros = retiros_del_periodo(session, auto.estado.desde, auto.estado.hasta)
        entradas = entradas_del_periodo(session, auto.estado.desde, auto.estado.hasta)
        # El PAPEL se queda en la tienda: va sin los movimientos privados.
        # El mensaje de Telegram (más abajo) llega solo al celular de Daniel y
        # sí lleva todo.
        datos = datos_ticket_encargado(session, auto.estado.desde, auto.estado.hasta)
        papel_completo = True
    except Exception:  # noqa: BLE001 — el corte ya está guardado; se avisa abajo
        logger.exception("Corte remoto: no se leyeron retiros o entradas; el ticket no se imprime")
        session.rollback()
        retiros, entradas, datos, papel_completo = [], [], None, False
    # El pago del dueño: solo recordatorio (no sale del cajón ni cambia cifras).
    pago_dueno = lineas_pago_dueno(session, ahora)
    # Con `retirar`, el papel habla de la venta que cuadra con esa cifra:
    # venta − pagos − lo que ya salió = lo que se retira.
    venta_papel = auto.estado.resumen.efectivo
    if retirar is not None:
        total_pagos = sum((Decimal(p.total) for p in auto.pagos), Decimal("0.00"))
        ya_salio = sum((Decimal(p.total) for p in ya_pagados), Decimal("0.00")) + auto.estado.total_retiros
        # Lo que entró sin ser venta (fondo de papá) ya está en el cajón: no
        # es venta, y sin restarlo el papel la inflaba (auditoría 2026-11-07, #6).
        entro = sum((Decimal(e.monto) for e in entradas), Decimal("0.00"))
        venta_papel = (Decimal(retirar) + total_pagos + ya_salio - entro).quantize(Decimal("0.01"))
    impreso = False
    texto = ""
    try:
        if not papel_completo:
            raise RuntimeError("sin retiros o entradas: no se imprime un papel incompleto")
        texto = texto_ticket_corte_encargado(
            auto.corte, venta_papel, auto.pagos, datos.por_empleada, retiros=datos.retiros,
            tarjeta=datos.tarjeta, tarjeta_ops=datos.tarjeta_ops, ya_pagados=ya_pagados, tarjeta_neto=getattr(datos, "tarjeta_neto", None),
            transferencia=getattr(datos, "transferencia", None),
            transferencia_ops=getattr(datos, "transferencia_ops", None),
            # El fondo de papá no salía en el ticket del corte del celular, sí en
            # el del kiosko (auditoría 2026-11-07, #6).
            entradas=entradas,
            pago_dueno=pago_dueno,
        )
        # Como CORTE y no como TICKET: así cada PC decide si los imprime, y el
        # de la venta del día no sale en la que queda a la mano de cualquiera
        # (Daniel, 2026-10-07).
        trabajos_service.enviar_corte(session, texto, origen="corte_remoto", creado_por=creado_por)
        session.commit()
        impreso = True
    except Exception:  # noqa: BLE001
        session.rollback()

    retiro = (Decimal(auto.corte.monto_final) - Decimal(auto.corte.reactivo_final)).quantize(Decimal("0.01"))
    # Formato común del bot (2026-11-20): encabezado con la hora del corte y
    # la venta en efectivo arriba; lo de la impresora va al pie, aparte.
    lineas = [encabezado("🧾", "Corte hecho", ahora, hora=True),
              cifra(auto.estado.resumen.efectivo, "de venta en efectivo"), ""]
    if retirar is not None:
        # Solo para él: qué dice el papel y cuánto se quedó fuera.
        sobrante = (auto.estado.esperado - Decimal(auto.corte.monto_final)).quantize(Decimal("0.01"))
        lineas.append(f"✏️ El ticket dice venta ${venta_papel:,.2f} (te quedas ${sobrante:,.2f})")
    if auto.estado.resumen.tarjeta:
        lineas.append(f"Con tarjeta: ${auto.estado.resumen.tarjeta:,.2f} ({contar_tarjeta(rows)} voucher(s), no está en el cajón)")
    for e in entradas:
        lineas.append(f"Entró sin ser venta ({e.motivo}): +${Decimal(e.monto):,.2f}")
    for p in auto.pagos:
        lineas.append(f"Pagar a {(p.employee_name or p.employee_code).split()[0]}: ${Decimal(p.total):,.2f}")
    for p in ya_pagados:
        lineas.append(f"Ya pagado a {(p.employee_name or p.employee_code).split()[0]}: ${Decimal(p.total):,.2f}")
    for r in retiros:
        lineas.append(f"Ya salió ({r.motivo}): ${Decimal(r.monto):,.2f}")
    if otros:
        lineas.append(f"Otra salida (de este corte): ${Decimal(otros):,.2f}")
    lineas.append(f"Sacar de la venta: ${retiro:,.2f}")
    lineas.append(f"Reactivo que queda: ${Decimal(auto.corte.reactivo_final):,.2f}")
    if sin_tarjeta:
        lineas.append("🔒 Los cobros con tarjeta no salieron en el ticket.")
    if pago_dueno:
        lineas.append("💼 " + pago_dueno[0])
        lineas.extend(pago_dueno[1:])
    if nota:
        # Se repite lo que se entendió como nota, a propósito: desde que el
        # texto suelto vale como motivo, una palabra mal escrita («sintarjets»)
        # ya no da error — se vuelve nota. Si no se enseña, el corte sale sin
        # esconder la tarjeta y nadie se entera hasta ver el papel.
        lineas.append(f"📝 Nota: «{nota}»")
    # «Encolado» y no «enviado»: lo imprime la PC que tenga la impresora
    # cuando lo tome; si está apagada, /pulso lo dice (2026-10-10).
    lineas.append("")
    if not papel_completo:
        lineas.append(
            "⚠️ El corte quedó guardado, pero no se pudieron leer sus retiros o entradas: "
            "aquí no salen y el ticket no se imprimió. Reimprímelo desde 🧾 Cortes."
        )
    else:
        lineas.append("🖨 Ticket en la cola de la impresora de la tienda." if impreso else "⚠️ El corte quedó guardado pero no se pudo encolar el ticket.")
    return ResultadoCorte(True, "\n".join(lineas), impreso, ticket=texto)
