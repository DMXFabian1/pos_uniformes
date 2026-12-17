"""Textos del corte de caja: los tickets (dueño y encargado), la vista previa
del encargado, el estado de la caja y las cuentas puras que los arman.

Vivían en `ui/dialogs/corte_caja_dialog.py`, y la API, el corte remoto del bot
y el historial los tomaban de ahí, cargando Qt solo para armar un texto. Aquí
no hay Qt: solo texto y Decimal. El diálogo los reexporta con los mismos
nombres. Se movieron sin cambiar una línea de su lógica (2026-11-30).
"""

from __future__ import annotations

import logging
from decimal import Decimal
from types import SimpleNamespace

from pos_uniformes.services.cortes.corte_caja_service import EstadoCaja
from pos_uniformes.services.libreta.libreta_service import texto_operaciones
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de

logger = logging.getLogger(__name__)


def _seccion_retiros(retiros: list, lines: list[str], tk_top, tk_mid, tk_row, tk_dbl, tk_bot, _TW) -> None:
    if not retiros:
        return
    lines.append("")
    lines.append("RETIROS DEL CAJON".center(_TW))
    lines.append(tk_top())
    for r in retiros:
        _fila_que_cabe(lines, f"{r.motivo}:", f"${Decimal(r.monto):,.2f}")
    if len(retiros) > 1:
        lines.append(tk_dbl())
        lines.append(tk_row("Total retiros:", f"${sum((Decimal(r.monto) for r in retiros), Decimal('0.00')):,.2f}"))
    lines.append(tk_bot())


def _tk():
    from pos_uniformes.services.ventas.ticket_texto import (
        TICKET_CHAR_WIDTH,
        tk_bot,
        tk_dbl,
        tk_field,
        tk_line,
        tk_mid,
        tk_row,
        tk_top,
    )

    return TICKET_CHAR_WIDTH, tk_top, tk_mid, tk_dbl, tk_bot, tk_row, tk_line, tk_field


def _fila_que_cabe(lines: list[str], etiqueta: str, valor: str) -> None:
    """Un renglón etiqueta/importe que NUNCA se corta.

    «Gasto (Préstamo a Katherine): -$300.00» no cabe en las 34 columnas de la
    caja y se recortaba a «Gasto (Préstamo a Kat»: Daniel no alcanzaba a leer a
    quién (2026-11-07). Si no cabe, la etiqueta se parte en renglones y el
    importe va en el último, o solo, a la derecha."""
    import textwrap

    _TW, _tk_top, _tk_mid, _tk_dbl, _tk_bot, tk_row, tk_line, _tk_field = _tk()
    ancho = _TW - 4
    if len(etiqueta) + 1 + len(valor) <= ancho:
        lines.append(tk_row(etiqueta, valor))
        return
    partes = textwrap.wrap(etiqueta, width=ancho) or [""]
    for parte in partes[:-1]:
        lines.append(tk_line(parte))
    ultima = partes[-1]
    if len(ultima) + 1 + len(valor) <= ancho:
        lines.append(tk_row(ultima, valor))
    else:
        lines.append(tk_line(ultima))
        lines.append(tk_row("", valor))


def _nombre_pila(p) -> str:
    return (getattr(p, "employee_name", "") or getattr(p, "employee_code", "") or "?").split()[0]


def _bloque_cuenta(lines, *, corte, venta, tarjeta, tarjeta_ops, pagos_restar, retiros, sacar, tarjeta_neto=None, entradas=None, transferencia=None, transferencia_ops=None) -> None:
    """La cuenta de un corte, de arriba abajo (pedido de Daniel 2026-09-09):

        Reactivo en caja        (primera línea; se queda igual)
        Venta en efectivo
        Con tarjeta (N) / Transferencia (N) / VENTA TOTAL
                                (solo si hubo tarjeta o transferencia)
        ── Venta en efectivo − pagos − gastos ══ SACAR DE LA VENTA

    Sin "EN CAJA" ni "Se retira": la venta es la que manda y todo lo que
    sale del cajón se ve como resta."""
    _TW, tk_top, tk_mid, tk_dbl, tk_bot, tk_row, tk_line, _tk_field = _tk()
    venta = Decimal(venta or 0).quantize(Decimal("0.01"))
    tarjeta_monto = Decimal(tarjeta or 0).quantize(Decimal("0.01"))
    reactivo_ini = Decimal(getattr(corte, "reactivo_inicial", 0) or 0)
    reactivo_fin = Decimal(getattr(corte, "reactivo_final", 0) or 0)
    con_reactivo = reactivo_ini > 0 or reactivo_fin > 0

    lines.append(tk_top())
    if con_reactivo:
        lines.append(tk_row("Reactivo en caja:", f"${reactivo_ini:,.2f}"))
        lines.append(tk_mid())
    lines.append(tk_row("Venta en efectivo:", f"${venta:,.2f}"))
    transferencia_monto = Decimal(transferencia or 0).quantize(Decimal("0.01"))
    solo_tarjeta = tarjeta_monto > 0
    con_transferencia = transferencia_monto > 0
    # «con_tarjeta» = hubo dinero fuera del cajón (tarjeta o transferencia):
    # entonces sale VENTA TOTAL y la resta repite «Venta en efectivo».
    con_tarjeta = solo_tarjeta or con_transferencia
    llega = Decimal("0.00")
    if solo_tarjeta:
        # Lo que LLEGA por la terminal (neto del 4.5%) es la cifra que manda
        # (Daniel 2026-09-14); lo cobrado no va en el papel.
        from pos_uniformes.services.libreta.libreta_service import aplicar_comision_terminal

        llega = Decimal(tarjeta_neto if tarjeta_neto is not None else aplicar_comision_terminal(tarjeta_monto)).quantize(Decimal("0.01"))
        cuantas = f" ({tarjeta_ops})" if tarjeta_ops else ""
        lines.append(tk_row(f"Tarjeta, llega{cuantas}:", f"${llega:,.2f}"))
    if con_transferencia:
        # Transferencia (2026-12-17): llega completa, sin comisión.
        cuantas = f" ({transferencia_ops})" if transferencia_ops else ""
        lines.append(tk_row(f"Transferencia{cuantas}:", f"${transferencia_monto:,.2f}"))
    if con_tarjeta:
        lines.append(tk_row("VENTA TOTAL:", f"${(venta + llega + transferencia_monto):,.2f}"))
        if solo_tarjeta and con_transferencia:
            lines.append(tk_line("  (tarjeta y transferencia no"))
            lines.append(tk_line("   estan en el cajon)"))
        elif con_transferencia:
            lines.append(tk_line("  (la transferencia no esta en el"))
            lines.append(tk_line("   cajon)"))
        else:
            lines.append(tk_line("  (la tarjeta no esta en el cajon)"))
    entradas = list(entradas or [])
    restas = list(pagos_restar or []) or list(retiros or []) or entradas
    if restas:
        # «Venta en efectivo» salía dos veces seguidas (Daniel, 2026-11-07):
        # solo se repite cuando en medio quedó la tarjeta y el VENTA TOTAL,
        # para que la resta arranque de la cifra correcta.
        if con_tarjeta:
            lines.append(tk_mid())
            lines.append(tk_row("Venta en efectivo:", f"${venta:,.2f}"))
        # Lo que entró sin ser venta (el fondo de papá para la nómina) se
        # suma antes de restar los pagos: los pagos salen completos del cajón
        # y aquí se ve de dónde salieron (2026-10-20).
        for e in entradas:
            _fila_que_cabe(lines, f"Entro ({e.motivo}):", f"+${Decimal(e.monto):,.2f}")
        for p in pagos_restar or []:
            _fila_que_cabe(lines, f"Pago a {_nombre_pila(p)}:", f"-${Decimal(p.total):,.2f}")
        for r in retiros or []:
            _fila_que_cabe(lines, f"Gasto ({r.motivo}):", f"-${Decimal(r.monto):,.2f}")
    if con_reactivo:
        lines.append(tk_dbl())
        lines.append(tk_row("SACAR DE LA VENTA:", f"${Decimal(sacar):,.2f}"))
    if entradas and pagos_restar:
        entro = sum((Decimal(e.monto) for e in entradas), Decimal("0.00"))
        pagos_total = sum((Decimal(p.total) for p in pagos_restar), Decimal("0.00"))
        cubierto = min(entro, pagos_total)
        if cubierto > 0:
            lines.append(tk_line(f"  (de los pagos, ${cubierto:,.2f} salio"))
            lines.append(tk_line("   de lo que entro, no de venta)"))
    lines.append(tk_bot())
    if con_reactivo:
        if reactivo_fin < reactivo_ini:
            lines.append(tk_top())
            lines.append(tk_line("OJO: los pagos fueron mas que"))
            lines.append(tk_line("la venta. Se tomo del reactivo."))
            lines.append(tk_row("Reactivo que queda:", f"${reactivo_fin:,.2f}"))
            lines.append(tk_bot())
        else:
            lines.append("El reactivo de la caja se queda igual.".center(_TW))


def _bloque_pagos(lines, pagos: list, ya_pagados: list, *, total: bool, titulo: str | None = None) -> None:
    """PAGAR A X (desglose) · YA PAGADO A X (hora) (desglose). Si no hay nada, lo dice."""
    _TW, tk_top, tk_mid, tk_dbl, tk_bot, tk_row, tk_line, _tk_field = _tk()
    lines.append("")
    if titulo:
        lines.append(titulo.center(_TW))
    lines.append(tk_top())
    idx = 0
    for p in pagos:
        if idx:
            lines.append(tk_mid())
        idx += 1
        _fila_que_cabe(lines, f"PAGAR A {_nombre_pila(p).upper()}:", f"${Decimal(p.total):,.2f}")
        _desglose_pago(p, lines, tk_row)
    for p in ya_pagados:
        if idx:
            lines.append(tk_mid())
        idx += 1
        hora = _hora_local(getattr(p, "created_at", None)).strftime("%H:%M") if getattr(p, "created_at", None) else ""
        _fila_que_cabe(lines, f"YA PAGADO A {_nombre_pila(p).upper()}:", f"${Decimal(p.total):,.2f}")
        if hora:
            lines.append(tk_line(f"  (se le pago a las {hora})"))
        _desglose_pago(p, lines, tk_row)
    if not pagos and not ya_pagados:
        lines.append(tk_line("Hoy no se paga a nadie."))
    elif total and len(pagos) + len(ya_pagados) > 1:
        lines.append(tk_dbl())
        suma = sum((Decimal(p.total) for p in list(pagos) + list(ya_pagados)), Decimal("0.00"))
        lines.append(tk_row("TOTAL PAGOS:", f"${suma:,.2f}"))
    lines.append(tk_bot())


def _hoy_del_corte(momento):
    """La fecha local del corte (para el recordatorio del pago del dueño)."""
    from datetime import date

    if momento is None:
        return date.today()
    try:
        return (momento.astimezone() if getattr(momento, "tzinfo", None) else momento).date()
    except Exception:  # noqa: BLE001
        return date.today()


def lineas_pago_dueno(session, momento=None) -> list[str]:
    """El recordatorio del pago del dueño para el corte, o [] (sin cuenta
    activa, base sin migrar o cualquier error). Solo se lee: no toca el
    esperado ni ninguna cifra del corte."""
    try:
        from pos_uniformes.services.nomina.pago_dueno_service import lineas_recordatorio_corte

        lineas = lineas_recordatorio_corte(session, _hoy_del_corte(momento))
    except Exception:  # noqa: BLE001 — el corte nunca se cae por el recordatorio
        logger.warning("Corte: sin recordatorio del pago del dueño", exc_info=True)
        return []
    if not isinstance(lineas, list) or not all(isinstance(t, str) for t in lineas):
        return []
    return lineas


def _partir_renglon(texto: str, ancho: int) -> list[str]:
    """Parte un renglón por sus « · » para que quepa; si aun así no cabe, por palabras."""
    import textwrap

    if len(texto) <= ancho:
        return [texto]
    renglones: list[str] = []
    actual = ""
    for parte in texto.split(" · "):
        junto = f"{actual} · {parte}" if actual else parte
        if len(junto) <= ancho:
            actual = junto
            continue
        if actual:
            renglones.append(actual)
        actual = parte
    if actual:
        renglones.append(actual)
    salida: list[str] = []
    for r in renglones:
        salida.extend(textwrap.wrap(r, width=ancho) or [""])
    return salida


def _bloque_pago_dueno(lines: list[str], pago_dueno: list[str] | None) -> None:
    """PAGO DE DANIEL (no sale del cajón): un recordatorio, no una resta."""
    if not pago_dueno:
        return
    _TW, tk_top, _tk_mid, _tk_dbl, tk_bot, _tk_row, tk_line, _tk_field = _tk()
    lines.append("")
    lines.append(pago_dueno[0].strip().center(_TW))
    lines.append(tk_top())
    for renglon in pago_dueno[1:]:
        for parte in _partir_renglon(renglon.strip(), _TW - 4):
            lines.append(tk_line(parte))
    lines.append(tk_bot())


def texto_ticket_corte(corte, por_empleada: list | None = None, *, pagos: list | None = None, venta_efectivo=None, retiros: list | None = None, reimpresion: bool = False, tarjeta=None, tarjeta_ops: int | None = None, tarjeta_neto=None, entradas: list | None = None, pago_dueno: list[str] | None = None, transferencia=None, transferencia_ops: int | None = None) -> str:
    """Ticket del dueño (CORTE DE CAJA): misma cuenta simple que el del
    encargado + POR EMPLEADA con operaciones. Sin esperado ni diferencia.

    Si el dueño ajustó su cifra, la "venta en efectivo" que se imprime es la
    que cuadra con su cifra (cifra − reactivo + pagos + gastos): el ticket
    siempre suma y nada delata el ajuste."""
    from datetime import datetime

    _TW, tk_top, tk_mid, tk_dbl, tk_bot, tk_row, tk_line, tk_field = _tk()
    pagos = list(pagos or [])
    retiros = list(retiros or [])
    lines: list[str] = []
    lines.append("CORTE DE CAJA".center(_TW))
    lines.append(str(corte.periodo_label or "").center(_TW))
    if reimpresion:
        lines.append("* REIMPRESION *".center(_TW))
    lines.append(tk_top())
    if reimpresion and getattr(corte, "created_at", None):
        tk_field("Corte:", _hora_local(corte.created_at).strftime("%d/%m/%Y %H:%M"), lines)
    tk_field("Impreso:", datetime.now().strftime("%d/%m/%Y %H:%M"), lines)
    if corte.creado_por:
        tk_field("Por:", _nombre_de(corte.creado_por), lines)
    if corte.nota:
        tk_field("Nota:", str(corte.nota), lines)
    lines.append(tk_bot())

    con_reactivo = Decimal(corte.reactivo_inicial or 0) > 0 or Decimal(corte.reactivo_final or 0) > 0
    # Sumas persistidas en el corte (valen aunque no se pasen las listas).
    total_pagos = Decimal(getattr(corte, "retiros_pagos", 0) or 0) or sum((Decimal(p.total) for p in pagos), Decimal("0.00"))
    total_gastos = Decimal(getattr(corte, "otros_retiros", 0) or 0) or sum((Decimal(r.monto) for r in retiros), Decimal("0.00"))
    if con_reactivo and (_con_ajuste(corte) or venta_efectivo is None):
        venta = Decimal(corte.monto_final) - Decimal(corte.reactivo_inicial or 0) + total_pagos + total_gastos
    elif venta_efectivo is not None:
        venta = Decimal(venta_efectivo)
    else:
        venta = Decimal(corte.monto_final)
    sacar = (Decimal(corte.monto_final) - Decimal(corte.reactivo_final or 0)).quantize(Decimal("0.01"))
    # Sin las listas (p.ej. corte viejo o ticket rápido) las restas salen como totales.
    pagos_restar = pagos or ([SimpleNamespace(employee_name="empleadas", total=total_pagos)] if total_pagos > 0 else [])
    gastos_restar = retiros or ([SimpleNamespace(motivo="otros", monto=total_gastos)] if total_gastos > 0 else [])
    _bloque_cuenta(lines, corte=corte, venta=venta, tarjeta=tarjeta, tarjeta_ops=tarjeta_ops, pagos_restar=pagos_restar, retiros=gastos_restar, sacar=sacar, tarjeta_neto=tarjeta_neto, entradas=entradas, transferencia=transferencia, transferencia_ops=transferencia_ops)
    if not con_reactivo:
        lines.append(tk_row("Total del dia:", f"${Decimal(corte.monto_final):,.2f}"))
    if pagos:
        _bloque_pagos(lines, pagos, [], total=True, titulo="PAGOS A EMPLEADAS")
    if por_empleada:
        lines.append("")
        lines.append("POR EMPLEADA".center(_TW))
        lines.append(tk_top())
        first = True
        for r in por_empleada:
            if not first:
                lines.append(tk_mid())
            first = False
            lines.append(tk_line(_nombre_de(r.employee_name or r.employee_code)[: _TW - 4]))
            lines.append(tk_row(f"{r.operaciones} ops:", f"{r.comisiones} com."))
        lines.append(tk_bot())
    _bloque_pago_dueno(lines, pago_dueno)
    lines.append("")
    lines.append("Corte generado por la Libreta.".center(_TW))
    return "\n".join(lines)


def _con_ajuste(corte) -> bool:
    """True si la cifra del dueño no es la real (solo cortes por periodo con esperado guardado)."""
    esperado = getattr(corte, "monto_esperado", None)
    if esperado is None or getattr(corte, "hasta", None) is None and getattr(corte, "desde", None) is None:
        return False
    return Decimal(esperado or 0) > 0 and Decimal(corte.monto_final) != Decimal(esperado)


def pagos_previos_del_periodo(session, resultado) -> list:
    """Pagos del periodo que NO registró este corte (ya se pagaron antes)."""
    from pos_uniformes.services.cortes.corte_caja_service import pagos_registrados_del_periodo

    nuevos = {id(p) for p in resultado.pagos} | {getattr(p, "id", None) for p in resultado.pagos}
    return [
        p for p in pagos_registrados_del_periodo(session, resultado.estado.desde, resultado.estado.hasta)
        if id(p) not in nuevos and getattr(p, "id", None) not in nuevos
    ]


def contado_desde_venta(estado: EstadoCaja, venta: Decimal, otros_retiros: Decimal) -> Decimal:
    """Lo que debe quedar en el cajón si la venta en efectivo fue `venta`.

    reactivo + venta + entradas (no venta) − pagos ya hechos − retiros
    apuntados − otros retiros. (Puro para poder probarlo.)"""
    total = (
        Decimal(estado.reactivo)
        + Decimal(venta)
        + Decimal(getattr(estado, "entradas", 0) or 0)
        - Decimal(estado.pagos)
        - Decimal(estado.retiros)
        - Decimal(otros_retiros or 0)
    )
    return max(total, Decimal("0.00")).quantize(Decimal("0.01"))


def contar_tarjeta(rows: list) -> int:
    """Cuántos cobros (venta/abono) fueron con tarjeta = vouchers a cuadrar.

    Son cobros, no operaciones: un abono con tarjeta deja voucher aunque no
    sea operación (Daniel, 2026-11-12), así que puede salir mayor."""
    return sum(1 for r in rows or [] if getattr(r, "pago_tarjeta", False) and str(getattr(r, "tipo", "")) in ("venta", "abono"))


def _hora_local(momento):
    return momento.astimezone() if getattr(momento, "tzinfo", None) else momento


def _desglose_pago(p, lines: list[str], tk_row) -> None:
    """Sueldo + comisiones × tarifa − faltas, para que se sepa por qué es esa cantidad."""
    dias = getattr(p, "dias_trabajados", None)
    if dias is not None:
        lines.append(tk_row(f"  {int(dias)} dia(s) x ${Decimal(p.tarifa_dia or 0):,.2f}:", f"${Decimal(p.sueldo_base):,.2f}"))
    else:
        lines.append(tk_row("  Sueldo:", f"${Decimal(p.sueldo_base):,.2f}"))
    com = int(p.comisiones or 0)
    tarifa = Decimal(p.tarifa_comision or 0)
    tarifa_txt = f"${tarifa:,.0f}" if tarifa == tarifa.to_integral() else f"${tarifa:,.2f}"
    lines.append(tk_row(f"  {com} comisiones x {tarifa_txt}:", f"+${Decimal(p.monto_comisiones):,.2f}"))
    faltas = int(p.faltas or 0)
    if faltas:
        lines.append(tk_row(f"  {faltas} falta(s):", f"-${Decimal(p.descuento_faltas):,.2f}"))
    # El préstamo sí se restaba del total pero no salía en el papel: la cuenta
    # del ticket no cerraba a simple vista (Daniel, 2026-10-26).
    prestamo = Decimal(getattr(p, "descuento_prestamos", 0) or 0)
    if prestamo:
        lines.append(tk_row("  Prestamo:", f"-${prestamo:,.2f}"))


def texto_estado_caja(estado: EstadoCaja) -> str:
    r = estado.resumen
    partes = [
        f"Periodo: {_periodo(estado)}",
        f"Fondo (reactivo) con que abrió: ${estado.reactivo:,.2f}",
        f"VENTA EN EFECTIVO: ${r.efectivo:,.2f}   ({texto_operaciones(r.operaciones, getattr(r, 'num_abonos', 0))})",
    ]
    if r.tarjeta:
        partes.append(f"Con tarjeta llega ${r.tarjeta_neto:,.2f} (cobrado ${r.tarjeta:,.2f}; no está en el cajón)")
    if getattr(r, "transferencia", 0):
        partes.append(f"Por transferencia ${r.transferencia:,.2f} (no está en el cajón)")
    if estado.entradas:
        partes.append(f"Entró al cajón sin ser venta (fondo de papá...): +${estado.entradas:,.2f}")
    if estado.pagos:
        partes.append(f"Pagos a empleadas ya hechos: -${estado.pagos:,.2f}")
    if estado.retiros:
        partes.append(f"Retiros apuntados (proveedor, renta...): -${estado.retiros:,.2f}")
    partes.append(f"En el cajón debe haber: ${estado.esperado:,.2f}")
    return "\n".join(partes)


def texto_estado_caja_sin_totales(estado: EstadoCaja) -> str:
    """El encabezado del corte cuando los pagos y retiros van desglosados abajo."""
    r = estado.resumen
    partes = [
        f"Periodo: {_periodo(estado)}",
        f"Fondo (reactivo) con que abrió: ${estado.reactivo:,.2f}",
        f"VENTA EN EFECTIVO: ${r.efectivo:,.2f}   ({texto_operaciones(r.operaciones, getattr(r, 'num_abonos', 0))})",
    ]
    if r.tarjeta:
        partes.append(f"Con tarjeta llega ${r.tarjeta_neto:,.2f} (cobrado ${r.tarjeta:,.2f}; no está en el cajón)")
    if getattr(r, "transferencia", 0):
        partes.append(f"Por transferencia ${r.transferencia:,.2f} (no está en el cajón)")
    if estado.entradas:
        partes.append(f"Entró al cajón sin ser venta (fondo de papá...): +${estado.entradas:,.2f}")
    return "\n".join(partes)


def _cuando(momento) -> str:
    if momento is None:
        return ""
    m = momento.astimezone() if getattr(momento, "tzinfo", None) else momento
    return m.strftime("%d/%m %H:%M")


def _periodo(estado: EstadoCaja) -> str:
    h = estado.hasta.astimezone() if estado.hasta.tzinfo else estado.hasta
    if estado.desde is None:
        return f"todo lo registrado hasta {h:%d/%m %H:%M}"
    d = estado.desde.astimezone() if estado.desde.tzinfo else estado.desde
    return f"del {d:%d/%m %H:%M} al {h:%d/%m %H:%M}"


def texto_previa_corte_encargado(estado: EstadoCaja, avisos: list, pago_dueno: list[str] | None = None) -> str:
    """Lo que ve el encargado antes de imprimir: venta, a quién pagar, retiro."""
    total_pagos = sum((a.total_estimado for a in avisos), Decimal("0.00"))
    entradas = Decimal(getattr(estado, "entradas", 0) or 0)
    retiro = (estado.resumen.efectivo + entradas - estado.pagos - total_pagos - estado.total_retiros).quantize(Decimal("0.01"))
    lineas = [f"VENTA: ${estado.resumen.efectivo:,.2f}"]
    if entradas:
        lineas.append(f"Entró sin ser venta: +${entradas:,.2f}")
    if avisos:
        lineas.append("")
        lineas.append("PAGAR HOY:")
        for a in avisos:
            prest = Decimal(getattr(a, "prestamos", 0) or 0)
            resta = f"  (ya sin ${prest:,.2f} del préstamo)" if prest else ""
            lineas.append(f"  {a.employee_name.split()[0]}  ${a.total_estimado:,.2f}{resta}")
    if estado.pagos:
        lineas.append(f"Pagos ya hechos: -${estado.pagos:,.2f}")
    if estado.total_retiros:
        lineas.append(f"Ya salió del cajón: -${estado.total_retiros:,.2f}")
    lineas.append("")
    lineas.append(f"SE RETIRA: ${retiro:,.2f}")
    lineas.append(f"Se queda de fondo: ${estado.reactivo:,.2f}")
    if pago_dueno:
        lineas.append("")
        lineas.extend(t.strip() for t in pago_dueno)
    return "\n".join(lineas)


def texto_ticket_corte_encargado(
    corte, venta_efectivo, pagos: list, por_empleada: list | None = None, retiros: list | None = None,
    reimpresion: bool = False, tarjeta=None, tarjeta_ops: int | None = None, ya_pagados: list | None = None, tarjeta_neto=None,
    entradas: list | None = None, pago_dueno: list[str] | None = None,
    transferencia=None, transferencia_ops: int | None = None,
) -> str:
    """Ticket simple para el encargado: la cuenta (reactivo · venta · restas ·
    SACAR), a quién pagar con desglose y las comisiones.

    `pagos` = los que ESTE corte registra; `ya_pagados` = pagos hechos antes
    dentro del periodo (ya salieron del cajón): salen como YA PAGADO y se
    restan igual, para que nunca diga "no se paga a nadie" restando dinero."""
    from datetime import datetime

    _TW, tk_top, tk_mid, tk_dbl, tk_bot, tk_row, tk_line, _tk_field = _tk()
    pagos = list(pagos or [])
    ya_pagados = list(ya_pagados or [])
    sacar = (Decimal(corte.monto_final) - Decimal(corte.reactivo_final)).quantize(Decimal("0.01"))

    lines: list[str] = []
    lines.append("CORTE".center(_TW))
    lines.append(str(corte.periodo_label or "").center(_TW))
    if reimpresion and getattr(corte, "created_at", None):
        lines.append("* REIMPRESION *".center(_TW))
        lines.append(("Corte: " + _hora_local(corte.created_at).strftime("%d/%m/%Y %H:%M")).center(_TW))
    lines.append(datetime.now().strftime("%d/%m/%Y %H:%M").center(_TW))
    # La nota del corte («depósito al banco») solo salía en el ticket completo
    # del dueño; el simple, que es el que se imprime siempre, se la tragaba
    # (Daniel, 2026-11-07).
    nota = str(getattr(corte, "nota", "") or "").strip()
    if nota:
        import textwrap

        for parte in textwrap.wrap(f"Nota: {nota}", width=_TW - 2):
            lines.append(parte.center(_TW))
    lines.append("")
    _bloque_cuenta(lines, corte=corte, venta=venta_efectivo, tarjeta=tarjeta, tarjeta_ops=tarjeta_ops, tarjeta_neto=tarjeta_neto,
                   pagos_restar=pagos + ya_pagados, retiros=retiros, sacar=sacar, entradas=entradas,
                   transferencia=transferencia, transferencia_ops=transferencia_ops)
    _bloque_pagos(lines, pagos, ya_pagados, total=False)
    if por_empleada:
        lines.append("")
        lines.append("COMISIONES".center(_TW))
        lines.append(tk_top())
        first = True
        for r in por_empleada:
            if not first:
                lines.append(tk_mid())
            first = False
            lines.append(tk_row(f"{_nombre_pila(r)}:", f"{r.comisiones} com."))
        lines.append(tk_bot())
    # Recordatorio del pago del dueño: va al final y no entra en ninguna cuenta.
    _bloque_pago_dueno(lines, pago_dueno)
    return "\n".join(lines)
