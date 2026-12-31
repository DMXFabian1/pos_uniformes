"""Los botones de la propuesta del corte.

Daniel (2026-10-04): *"¿cómo harías más sencilla esta interacción con el bot?"*.

La respuesta no era otro comando: el bot ya tiene 31, y ese mismo día le agregué
uno con cuatro palabras que hay que recordar (`/corte 5000 fondo 2000 otros 350
nota`). El menú arregló **mirar** cosas; **hacer** cosas seguía siendo escribir.

Esta propuesta llega todas las tardes y contestarla es lo que más se hace con el
bot. Que traiga sus botones es lo que más veces al día ahorra escribir — el
mismo patrón que ya funcionó con el aviso del préstamo: **la decisión se toma
donde llega el mensaje**, no acordándose de un comando y volviendo a buscar.

Sin estado a propósito
----------------------
Telegram no guarda nada entre toques, así que cada botón lleva todo lo que
necesita en su propio dato y **hace el corte de una**. Juntar retiro y fondo en
la misma operación pediría recordar lo que se tocó antes; para eso sigue estando
`/corte 5000 fondo 2000`, que es justo el caso raro. Lo común —hacerlo tal cual,
o retirar una cifra— queda en un toque o dos.
"""

from __future__ import annotations

from decimal import Decimal

from pos_uniformes.services.telegram.telegram_formato import cifra, encabezado

import logging
logger = logging.getLogger(__name__)

#: Prefijo de los botones de esta pantalla.
PREFIJO = "cc:"

#: Cantidades de siempre para retirar o dejar de fondo. Se filtran a las que
#: caben, y la cifra calculada va primero: casi siempre es la que se usa.
DE_SIEMPRE = (500, 1000, 2000, 3000, 5000)


def _teclado(filas):
    from pos_uniformes.services.telegram import telegram_service

    return telegram_service.teclado(filas)


def _pesos(valor: Decimal | int) -> str:
    return f"${Decimal(valor):,.0f}"


def botones_de_propuesta(retiro: Decimal, fondo: Decimal) -> str:
    """Los botones que acompañan a «¿Hacemos el corte?».

    `retiro` es lo que saldría del cajón tal cual, y `fondo` lo que quedaría.

    Cada botón dice **lo que va a pasar al tocarlo**, y los que abren otra
    pantalla terminan en «…». Antes decían «Retirar otra cantidad» y «Cambiar
    el fondo», que suenan a ajustar un dato y volver, cuando en realidad
    llevan a una pantalla donde cualquier cifra cierra el corte de una
    (Daniel, 07/10: «esas opciones son poco claras»).
    """
    return _teclado(
        [
            # La cifra va EN el botón: es la del mensaje, y tenerla a la mano
            # al momento de tocar es lo que hace que no haya que releer.
            # Y la lleva también en el dato: si al tocarlo ya no es la misma
            # (hubo ventas desde el mensaje), se enseña la nueva y se vuelve a
            # preguntar (auditoría 2026-11-07).
            [(f"✅ Hacer el corte y sacar {_pesos(retiro)}", f"{PREFIJO}ok:{Decimal(retiro):.2f}")],
            # «Bajarle a la venta» y no «sacar otra cantidad»: es la misma
            # operación preguntada por el lado que Daniel la piensa. Él sabe
            # cuánto quiere bajar —lo de tarjeta, un depósito—, no cuánto
            # queda de retiro; y así se llama después en la lista de cortes,
            # «lo bajaste tú $1,200» (07/10).
            [("✂️ Bajarle a la venta…", f"{PREFIJO}bajar"),
             ("🪙 Dejar otro fondo…", f"{PREFIJO}fondo")],
            # «Algo no salió del cajón» era una negación y no decía qué iba a
            # pasar. Esto es lo que se va a hacer: apuntarlo.
            [("➖ Apuntar algo que ya salió del cajón", f"{PREFIJO}cajon")],
            [("🚫 Hoy no", f"{PREFIJO}no")],
        ]
    )


def _cantidades(tope: Decimal) -> list[int]:
    """Las de siempre que caben, de mayor a menor."""
    return [c for c in sorted(DE_SIEMPRE, reverse=True) if Decimal(c) <= tope]


def pantalla_bajar(retiro: Decimal, tarjeta: Decimal) -> tuple[str, str]:
    """(texto, botones) para bajarle una cantidad a la venta del corte.

    `retiro` es lo que saldría tal cual: es el tope, porque bajar más que eso
    dejaría la venta del papel por debajo de lo que ya salió del cajón.

    Cada botón hace el corte, así que cada uno lo dice. Lo de tarjeta va
    primero porque es lo que más se baja.
    """
    filas = [[("✅ Nada, el corte tal cual", f"{PREFIJO}ok")]]
    ofrecidas: list[int] = []
    if 0 < tarjeta <= retiro:
        # La cifra exacta en la etiqueta y en el dato: la etiqueta redondeaba
        # ($705.60 → «$706») y el dato truncaba (705): «Bajar $706» bajaba
        # $705 (auditoría 2026-11-07, #15).
        tarjeta = Decimal(tarjeta).quantize(Decimal("0.01"))
        if tarjeta == tarjeta.to_integral_value():
            ofrecidas.append(int(tarjeta))
        etiqueta = _pesos(tarjeta) if tarjeta == tarjeta.to_integral_value() else f"${tarjeta:,.2f}"
        filas.append([(
            f"Bajar {etiqueta}  (lo de tarjeta)", f"{PREFIJO}baja:{tarjeta:.2f}"
        )])
    for c in sorted(DE_SIEMPRE):
        if Decimal(c) > retiro or c in ofrecidas:
            continue
        filas.append([(f"Bajar {_pesos(c)}", f"{PREFIJO}baja:{c}")])
    filas.append([("‹ Volver", f"{PREFIJO}volver")])

    # Formato común del bot (2026-11-20): la pregunta va de encabezado y lo
    # que sale tal cual, de cifra principal (es el tope de lo que se baja).
    texto = [
        encabezado("✂️", "¿Cuánto le bajo a la venta?"),
        cifra(retiro, "saldrían tal cual"),
        "",
        "Lo que bajes no aparece en el ticket de la tienda.",
        "Cada botón hace el corte con esa cantidad ya restada.",
        "",
        "Para una cifra exacta o con motivo:",
        "/corte 5000 fondo 2000 deposité al banco",
    ]
    return "\n".join(texto), _teclado(filas)


def pantalla_cantidades(que: str, sugerida: Decimal, tope: Decimal) -> tuple[str, str]:
    """(texto, botones) para elegir cuánto sacar o cuánto dejar de fondo.

    Cada cifra cierra el corte al tocarla, así que **el botón lo dice**: no
    «$5,000» sino «Hacer el corte sacando $5,000». Antes la advertencia vivía
    en el texto de arriba, escrita `**hace el corte**` — y como el bot manda
    sin formato, los asteriscos salían a la vista y la única advertencia del
    flujo se leía como basura (07/10).
    """
    accion = "ret" if que == "retirar" else "fnd"
    if que == "retirar":
        emoji, titulo = "💵", "¿Cuánto sacas del cajón?"
        def etiqueta(monto: str) -> str:
            return f"Hacer el corte sacando {monto}"
    else:
        emoji, titulo = "🪙", "¿Cuánto se queda para mañana?"
        def etiqueta(monto: str) -> str:
            return f"Hacer el corte dejando {monto}"

    filas = []
    if sugerida > 0:
        filas.append([(
            f"✅ {etiqueta(_pesos(sugerida))}  (lo calculado)",
            f"{PREFIJO}{accion}:{int(sugerida)}",
        )])
    for c in _cantidades(tope):
        if Decimal(c) == sugerida.quantize(Decimal("1")):
            continue
        # Uno por renglón: tres cifras sueltas en fila se tocan sin leer, y
        # aquí cada toque hace el corte.
        filas.append([(etiqueta(_pesos(c)), f"{PREFIJO}{accion}:{c}")])
    filas.append([("‹ Volver", f"{PREFIJO}volver")])

    # Formato común del bot (2026-11-20): la pregunta como encabezado.
    texto = [
        encabezado(emoji, titulo),
        "",
        "Cada botón hace el corte con esa cantidad.",
        "",
        "Para las dos cosas a la vez, o con un motivo:",
        "/corte 5000 fondo 2000 deposité al banco",
    ]
    return "\n".join(texto), _teclado(filas)


#: Tope de `callback_data` en Telegram. Lo que no quepa no puede ir en botón.
_TOPE_DATO = 64


def cabe_en_un_boton(nota: str) -> bool:
    """¿La nota cabe en el dato del botón de confirmar?

    Una que no cabe son más de 50 letras, o sea una frase — y una frase se
    escribe a propósito. El dedazo que preocupa es corto: «abc»,
    «sintarjets». Por eso lo que no cabe se deja pasar en vez de inventarle
    un rodeo (2026-10-08).
    """
    return len(f"{PREFIJO}nota:{nota}".encode("utf-8")) <= _TOPE_DATO


#: Las notas que no caben en un botón esperan aquí, con una clave corta.
_ARCHIVO_NOTAS = "corte_notas_pendientes.json"
#: Una nota guardada que nadie confirmó en este plazo se olvida.
HORAS_NOTA_PENDIENTE = 12.0


def ruta_notas():
    from pos_uniformes.utils.config import runtime_base_dir

    return runtime_base_dir() / "data" / _ARCHIVO_NOTAS


def _leer_notas() -> dict:
    import json

    try:
        return json.loads(ruta_notas().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _escribir_notas(datos: dict) -> None:
    import json

    ruta = ruta_notas()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    from pos_uniformes.utils.archivo_atomico import escribir_json

    escribir_json(ruta, datos, ensure_ascii=False)


def guardar_nota_pendiente(nota: str) -> str:
    """Guarda la nota y devuelve su clave (`#a1b2c3d4`), que sí cabe en el botón."""
    import hashlib
    import time

    clave = "#" + hashlib.sha1(f"{time.time()}{nota}".encode("utf-8")).hexdigest()[:8]
    datos = {k: v for k, v in _leer_notas().items()
             if time.time() - float(v.get("cuando", 0)) < HORAS_NOTA_PENDIENTE * 3600}
    datos[clave] = {"nota": nota, "cuando": time.time()}
    _escribir_notas(datos)
    return clave


def nota_pendiente(clave: str) -> str | None:
    """La nota guardada bajo esa clave, o None si venció o no existe."""
    import time

    entrada = _leer_notas().get(clave)
    if not entrada:
        return None
    if time.time() - float(entrada.get("cuando", 0)) >= HORAS_NOTA_PENDIENTE * 3600:
        return None
    return str(entrada.get("nota") or "") or None


def preguntar_por_la_nota(nota: str, retiro: Decimal) -> tuple[str, str]:
    """(texto, botones) para confirmar un `/corte` que solo trae nota.

    Existe porque `/corte` toma cualquier palabra suelta como nota y HACE el
    corte: `/corte abc` cerraba el periodo e imprimía el ticket. Un corte no
    se deshace fácil y un dedazo no debería hacerlo (Daniel, 2026-10-08).

    Si la nota no cabe en el dato del botón (64 bytes), se guarda en disco y
    el botón lleva solo una clave. Antes la nota larga se dejaba pasar sin
    preguntar, y «lo que no cabe» no es más seguro que lo que cabe
    (2026-10-10).
    """
    dato = nota if cabe_en_un_boton(nota) else guardar_nota_pendiente(nota)
    # Formato común del bot (2026-11-20): encabezado, la pregunta con la nota
    # justo debajo y el detalle aparte.
    return (
        encabezado("🧾", "Corte con nota") + "\n"
        f"¿Hago el corte con la nota «{nota}»?\n\n"
        f"Saldrían {_pesos(retiro)} del cajón y se imprime el ticket en la tienda.\n"
        "Si era un dedazo, no toques nada.",
        _teclado([
            [(f"✅ Sí, hacer el corte ({_pesos(retiro)})", f"{PREFIJO}nota:{dato}")],
            # Su propio dato: antes mandaba «no», el mismo de «Hoy no», y un
            # dedazo cancelaba el corte de todo el día — sin propuesta, sin
            # recordatorio ni cierre automático (auditoría 2026-11-07).
            [("🚫 No, fue un dedazo", f"{PREFIJO}nada")],
        ]),
    )


def es_de_corte(dato: str) -> bool:
    return str(dato or "").startswith(PREFIJO)


def atender(dato: str, *, session_factory, quien: str) -> tuple[str, str, str]:
    """Un botón de la propuesta: (aviso corto, texto nuevo, botones nuevos)."""
    from pos_uniformes.services.cortes import corte_remoto_service as crs
    from pos_uniformes.services.cortes.corte_caja_service import estado_caja, pagos_que_tocan_hoy

    accion, _, crudo = str(dato or "")[len(PREFIJO):].partition(":")

    if accion == "nada":
        # «Fue un dedazo»: solo se cierra la pregunta. El corte de hoy sigue
        # como estaba (propuesta, recordatorio y cierre automático).
        return "Ok", "Ok, no hice nada. El corte de hoy sigue en pie.\n\nCuando quieras, /corte.", ""

    if accion == "no":
        from pos_uniformes.services.cortes.corte_propuesta_service import cancelar

        if cancelar():
            return "Hoy no", "Ok, hoy no se hace el corte.\n\nCuando quieras, /corte.", ""
        return "", "No hay ningún corte propuesto hoy. Si lo quieres hacer, /corte.", ""

    if accion == "cajon":
        from pos_uniformes.services.telegram import telegram_cajon_service as cj

        import json

        with session_factory() as session:
            texto, botones = cj.texto_y_botones(session)
        # Con botón de regreso: antes «vuelve con /corte» obligaba a escribir,
        # justo lo que esta pantalla vino a evitar (2026-10-10).
        try:
            teclado = json.loads(botones) if botones else {"inline_keyboard": []}
            filas = teclado.setdefault("inline_keyboard", [])
            # Aquí el «Hacer el corte…» del cajón ES volver a la propuesta:
            # va uno solo, el de regreso (2026-11-20).
            filas[:] = [f for f in filas
                        if not any(b.get("callback_data") == cj.BOTON_CORTE[1] for b in f)]
            filas.append(
                [{"text": "‹ Volver a la propuesta", "callback_data": f"{PREFIJO}volver"}]
            )
            botones = json.dumps(teclado, ensure_ascii=False)
        except Exception:  # noqa: BLE001 — sin botón de regreso, el texto lo dice
            return "", texto + "\n\nCuando termines, manda /corte.", botones
        volver = "Toca uno para cambiarlo. Cuando termines, «‹ Volver a la propuesta»."
        if cj.PIE in texto:
            texto = texto.replace(cj.PIE, volver)
        else:
            texto += "\n\nCuando termines, toca «‹ Volver a la propuesta»."
        return "", texto, botones

    # «retirar» ya no se ofrece, pero se sigue atendiendo: los mensajes viejos
    # se quedan en el chat con sus botones, y tocar uno no debe contestar «no
    # conozco ese botón».
    if accion in ("bajar", "retirar", "fondo", "volver"):
        with session_factory() as session:
            texto, botones = _pantalla(session, accion)
        return "", texto, botones

    if accion == "nota":
        # El corte que se preguntó antes de hacer. La nota viaja en el dato
        # del botón: sin estado, como todo lo de esta pantalla.
        if not crudo.strip():
            # `cc:nota:` sin nota haría el corte igual, que es justo lo que
            # este botón existe para impedir.
            return "No conozco ese botón", "", ""
        nota = crudo
        if crudo.startswith("#"):
            nota = nota_pendiente(crudo)
            if not nota:
                return "Ya venció", "Esa pregunta ya venció. Si todavía quieres el corte, manda /corte otra vez.", ""
        with session_factory() as session:
            resultado = crs.hacer_corte_y_avisar(
                session, creado_por=quien, nota=nota
            )
            session.commit()
        return _respuesta_del_corte(resultado)

    if accion == "ok" and crudo:
        # «Hacer el corte y sacar $3,200»: se hace solo si siguen siendo $3,200.
        mostrado = _cifra(crudo)
        with session_factory() as session:
            ahora_sale, fondo_ahora = crs.cifras_de_propuesta(session)
        if mostrado is not None and abs(Decimal(ahora_sale) - mostrado) >= Decimal("1"):
            # Formato común del bot (2026-11-20): encabezado y la cifra nueva arriba.
            return (
                "Cambió la cifra",
                encabezado("⚠️", "Cambió la cifra") + "\n"
                + cifra(ahora_sale, "saldrían ahora") + "\n\n"
                f"Desde ese mensaje cambiaron los números: ahora saldrían {_pesos(ahora_sale)} "
                f"(el botón decía {_pesos(mostrado)}). No hice el corte.\n\n¿Lo hago con la cifra de ahora?",
                botones_de_propuesta(ahora_sale, fondo_ahora),
            )

    if accion in ("ok", "ret", "fnd", "baja"):
        retirar = fondo = None
        if accion == "ret":
            retirar = _cifra(crudo)
        elif accion == "fnd":
            fondo = _cifra(crudo)
        elif accion == "baja":
            # Bajar y retirar son la misma palanca por lados distintos: lo que
            # se baja de la venta es lo que deja de salir del cajón.
            cuanto = _cifra(crudo)
            if cuanto is not None:
                with session_factory() as session:
                    calculado, _ = crs.cifras_de_propuesta(session)
                retirar = max(calculado - cuanto, Decimal("0.00"))
        if accion != "ok" and (retirar is None and fondo is None):
            return "No conozco ese botón", "", ""
        with session_factory() as session:
            resultado = crs.hacer_corte_y_avisar(
                session, creado_por=quien, retirar=retirar, fondo=fondo
            )
            session.commit()
        return _respuesta_del_corte(resultado)

    return "No conozco ese botón", "", ""


def _respuesta_del_corte(resultado) -> tuple[str, str, str]:
    """Lo que contesta el botón que hizo (o no) el corte. Si se hizo, el
    mensaje lleva el ticket para que el bot mande su foto."""
    from pos_uniformes.services.cortes.corte_remoto_service import CorteHecho

    if not resultado.hecho:
        return "", resultado.mensaje, ""
    return "Corte hecho", CorteHecho(resultado.mensaje, resultado.ticket), ""


def _cifra(crudo: str) -> Decimal | None:
    try:
        return Decimal(str(crudo)).quantize(Decimal("0.01"))
    except Exception:  # noqa: BLE001
        logger.debug("Error ignorado en _cifra", exc_info=True)
        return None


def _pantalla(session, accion: str) -> tuple[str, str]:
    """La pantalla de cantidades, o la propuesta de vuelta."""
    from datetime import datetime

    from pos_uniformes.services.cortes import corte_remoto_service as crs

    ahora = datetime.now().astimezone()
    retiro, fondo = crs.cifras_de_propuesta(session, ahora)

    if accion == "volver":
        return crs.texto_propuesta_corte(session, ahora), botones_de_propuesta(retiro, fondo)
    if accion in ("bajar", "retirar"):
        return pantalla_bajar(retiro, crs.tarjeta_del_periodo(session, ahora))
    return pantalla_cantidades("fondo", fondo, max(retiro, fondo))
