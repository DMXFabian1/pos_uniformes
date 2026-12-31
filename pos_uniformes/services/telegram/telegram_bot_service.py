"""Bot de Telegram para ordenar cosas desde el celular (solo Daniel).

Comandos:
    /corte        hace el corte ahora, imprime el ticket en la tienda y
                  manda su foto al chat
    /corte 5000   igual, pero se retiran $5,000 (el ticket cuadra con eso)
    /corte sintarjeta   igual, pero los cobros con tarjeta quedan ocultos
    /nocorte      deja pasar el corte que se propuso hoy
    /estado       qué hay en caja ahora mismo
    /hoy          cómo va el día ahora mismo, en un vistazo
    /pulso        ¿está todo en pie? la tienda entera en una pantalla
    /cortes       los últimos cortes; tocando uno se ajusta o se borra
    /ajustar N X  cambia la cifra de un corte, diciendo por qué
    /resumen      el resumen del día (el mismo de la noche)
    /pendientes   lo que falta por registrar
    /asistencia   quién vino hoy (deducido de su primer movimiento)
    /prenda       precio y existencia por talla
    /escuela      cómo va una escuela (contada, surtida, vendida)
    /contar       qué falta contar, lo rojo primero
    /faltas       lo que pidieron y no había
    /pagos        a quién le toca cobrar y cuánto
    /pagar X si   registra el pago (sin el "si" solo enseña el desglose)
    /retiro N X   saca del cajón dejando dicho para qué
    /entrada N X  dinero que entró al cajón sin ser venta (fondo de papá)
    /cajon        corrige lo que NO salió del cajón, antes del corte
    /mipago       el pago de Daniel: cuál toca, cuánto, días de más
    /mepagaron    registra que ya le pagaron (pregunta antes)
    /prestamos    aprobar o rechazar lo que pidieron
    /aviso X      pone X a pantalla completa en las pantallas de la tienda
    /avisos       los avisos puestos, quién los vio, y quitarlos
    /vitrina X    publicidad: rota en el kiosko cuando nadie lo usa (con
                  foto; `hasta 24dic`, `desde 2ene`). Sin X, la lista.
    /cartel X     lo mismo que /vitrina (así empezó la idea)
    (una foto)    mandarle una foto al bot la pone a pantalla completa
    /ayuda        esta lista

Solo responde al chat configurado (POS_UNIFORMES_TELEGRAM_CHAT_ID); a
cualquier otro lo ignora. `atender_texto` es la lógica (testeable); el
`escuchar` hace long-polling contra la API.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from pos_uniformes.services.cortes.corte_remoto_service import CorteHecho

logger = logging.getLogger("telegram_bot")

CODIGO_REMOTO = "VEND-1"  # Daniel: el que manda /corte

#: Todos los comandos, con sus variantes: sale con «/ayuda todo». De aquí
#: salen también los nombres que conoce `comando_desconocido`.
# Tiene que caber en UN mensaje (telegram_service._MAX, con margen): si no,
# sale partida y deja de ser pantalla (2026-11-20; prueba en test_telegram_revision_formato).
AYUDA_COMPLETA = (
    "❔ TODOS LOS COMANDOS\n"
    "\n🧾 CAJA\n"
    "/corte — hacer el corte ahora, imprimir el ticket en la tienda y mandarte su foto\n"
    "/corte 5000 — el mismo corte, pero se retiran $5,000\n"
    "/corte sintarjeta — sin que se vean los cobros con tarjeta\n"
    "   (se pueden juntar: /corte 5000 sintarjeta)\n"
    "/corte fondo 2000 — deja ese fondo · /corte otros 350 — una salida no apuntada\n"
    "/corte contarjeta — con los de tarjeta aunque los tengas ocultos\n"
    "/corte segundo — otro corte si el anterior fue hace menos de una hora\n"
    "/nocorte — dejar pasar el corte propuesto hoy\n"
    "/estado — qué hay en caja ahora\n"
    "/pulso — la tienda entera en una pantalla\n"
    "/hoy — cómo va el día ahora mismo\n"
    "/resumen — el resumen del día completo · /resumen ayer · /resumen 5/11\n"
    "/pendientes — lo que falta por registrar\n"
    "/cortes — los últimos cortes; toca uno para ajustarlo o borrarlo\n"
    "/cortes 30 — los de los últimos 30 días (para rastrear el dinero)\n"
    "/ajustar 12 12500 depósito al banco — enseña cómo queda; con «si» al final se cambia\n"
    "/sintarjeta 12 — esconde los cobros con tarjeta de un corte ya hecho\n"
    "/contarjeta 12 — los vuelve a enseñar (si fue un error)\n"
    "/retiro 500 gasolina — saca del cajón, con su motivo (no más de lo que hay; «forzar» al final si sí)\n"
    "/entrada 1750 papá — dinero que entró al cajón sin ser venta (para la\n"
    "   nómina); los pagos salen del cajón normal y el corte lo suma\n"
    "/deshacer — los retiros y entradas de hoy, para deshacer uno (antes del corte)\n"
    "/cajon — desmarca lo que NO salió del cajón (una transferencia,\n"
    "   algo ya contado). Antes del corte\n"
    "\n💰 PAGOS\n"
    "/pagos — a quién le toca cobrar y cuánto\n"
    "/pagar Fanny — el desglose; con «si» al final se registra\n"
    "/deshacerpago — enseña el último pago y cómo deshacerlo (solo de hoy y antes del corte)\n"
    "/fechapago Stayce 18/10 — mueve su último pago a ese día (si se registró tarde)\n"
    "/prestamos — los préstamos que te pidieron, para aprobar o rechazar\n"
    "/descansos — los días que te pidieron, con cómo queda la semana\n"
    "/programas — clientes propuestos a Profesional o Mayorista\n"
    "/receso 2026-10-27 2026-11-04 — tus vacaciones: el calendario lo dice\n"
    "   y tu martes deja de ocupar el cupo · /receso quitar\n"
    "/sonidos — los sonidos que puede hacer un aviso\n"
    "\n💼 MI PAGO (lo que te paga tu papá; no sale del cajón)\n"
    "/mipago — cuál toca, cuánto, los 4 del mes y tus días de más · /mipago dic\n"
    "/mepagaron — registra el que toca (pregunta antes) · /mepagaron 2400 18/11\n"
    "   · /mepagaron 2 de 4 o /mepagaron pago 14/11 para elegir cuál\n"
    "/deshacermipago — deshace el último (pregunta antes) · /deshacermipago 21/11\n"
    "/diasdemas — tus días de más: págamelo o guárdamelo\n"
    "/vino_yo · /falta_yo · /descanso_yo — tus días (o con espacio: /vino yo)\n"
    "\n🏪 LA TIENDA\n"
    "/prenda playera justo sierra — precio y cuántas hay por talla\n"
    "/escuela conalep — cómo va esa escuela\n"
    "/contar — qué falta contar, lo más urgente primero\n"
    "/faltas — lo que pidieron y no había · /faltas 30 = los últimos 30 días\n"
    "\n📣 LAS PANTALLAS\n"
    "/aviso Junta a las 6 — sale a pantalla completa en la tienda\n"
    "/aviso 3h Hoy cerramos temprano — y se quita solo en 3 horas\n"
    "/aviso @caja2 Ven un momento — solo en esa pantalla\n"
    "/vitrina — la publicidad del kiosko (una foto con pie /vitrina la pone)\n"
    "Mándame una foto y sale a pantalla completa (el pie de foto es el aviso)\n"
    "/avisos — los que están puestos, quién los vio, y quitarlos\n"
    "\n⚙️ EL SISTEMA\n"
    "/version — qué versión trae la PC principal y cuál corren los kioskos\n"
    "/actualizar — trae lo nuevo y actualiza la tienda (respaldo antes, y vuelta atrás si falla)\n"
    "/actualizar noche — que se actualice sola cada noche (/actualizar noche no lo quita)\n"
    "/volver — los kioskos vuelven a la versión anterior\n"
    "/camaras — si el contador de personas cuenta bien\n"
    "/latido — aviso de fuera si esta PC se apaga (healthchecks.io)\n"
    "\n👥 GENTE\n"
    "/asistencia — quién vino hoy, con un comando por empleada para marcar\n"
    "/falta_Fanny · /descanso_Fanny · /vino_Fanny — o con espacio: /falta Fanny\n"
    "\n/menu — los botones, para no acordarse de nada\n"
    "/ayuda — la ayuda corta · /ayuda todo — esta lista"
)


#: La ayuda de todos los días (Daniel, 2026-11-20: formato común). Corta, por
#: secciones, y dice que casi todo está en /menu: `responder` la manda con los
#: botones del tablero debajo. Lo completo, con «/ayuda todo».
AYUDA = (
    "❔ AYUDA\n"
    "Casi todo está en /menu, con botones: toca y listo.\n"
    "\n🧾 CAJA\n"
    "/corte — el corte ahora · /corte 5000 retira eso\n"
    "/nocorte — hoy no hay corte\n"
    "/estado — qué hay en caja\n"
    "/retiro 500 gasolina — sacar del cajón, con su motivo\n"
    "/entrada 1750 papá — dinero que entró sin ser venta\n"
    "\n💰 PAGOS\n"
    "/pagos — a quién le toca cobrar y cuánto\n"
    "/pagar Fanny — el desglose; con «si» al final se paga\n"
    "/mipago — tu pago (no sale del cajón)\n"
    "\n🏪 LA TIENDA\n"
    "/hoy · /resumen · /pendientes — cómo va el día\n"
    "/prenda playera — precio y existencias por talla\n"
    "/escuela conalep — cómo va una escuela\n"
    "\n📣 LAS PANTALLAS\n"
    "/aviso Junta a las 6 — sale a pantalla completa\n"
    "Una foto mandada aquí también sale a pantalla completa\n"
    "\nTodos los comandos, con sus variantes: /ayuda todo"
)


@dataclass(frozen=True)
class Comando:
    nombre: str
    argumento: str = ""


def error_legible(exc: BaseException) -> str:
    """«Falló: …» en palabras de la tienda, no el error de Python.

    Antes salía crudo: «Falló: (psycopg.OperationalError) connection to
    server at 192.168.0.10…» (auditoría 2026-11-07, sección 5). El detalle
    completo queda en el log; aquí, qué pasó y qué hacer. Empieza siempre con
    «Falló» porque así se reconoce un botón que no se hizo."""
    nombre = type(exc).__name__
    texto = str(exc)
    bajo = f"{nombre} {texto}".lower()
    if any(x in bajo for x in ("operationalerror", "connection to server", "could not connect",
                                "no route to host", "connection refused", "server closed the connection",
                                "interfaceerror")):
        return ("Falló: no pude hablar con la base de datos de la tienda (¿está prendida la PC principal "
                "y con red?). No se guardó nada; inténtalo en un rato.")
    if "timeout" in bajo or "timed out" in bajo:
        return "Falló: la tienda tardó demasiado en contestar. No sé si se hizo; revísalo antes de repetirlo."
    if isinstance(exc, (ValueError, PermissionError)) and texto and "\n" not in texto and len(texto) < 300:
        # Los nuestros ya vienen en español («Ese retiro ya se registró…»).
        return f"Falló: {texto}"
    return f"Falló: algo no salió ({nombre}). No se guardó nada; el detalle quedó en el registro del bot."


def parsear(texto: str) -> Comando | None:
    t = (texto or "").strip()
    if not t.startswith("/"):
        return None
    partes = t[1:].split(maxsplit=1)
    nombre = partes[0].split("@")[0].lower()
    argumento = partes[1].strip() if len(partes) > 1 else ""
    # «/deshacer_r12» (tocable) = «/deshacer r12».
    if nombre.startswith("deshacer_") and nombre != "deshacer_pago":
        return Comando("deshacer", nombre[len("deshacer_"):])
    # "/falta_Fanny" (tocable en Telegram, una sola palabra) = "/falta Fanny".
    for base in ("falta", "descanso", "vino"):
        if nombre.startswith(base + "_") and len(nombre) > len(base) + 1:
            return Comando(base, (partes[0].split("@")[0][len(base) + 1:] + " " + argumento).strip())
    return Comando(nombre, argumento)


@dataclass(frozen=True)
class OpcionesCorte:
    """Lo que trae `/corte`. Son los mismos campos del diálogo del kiosko.

    `nota` se queda con lo que no es ninguna otra cosa: así `/corte 5000
    deposité al banco` guarda el motivo sin pedir una palabra clave más. Un
    corte sin explicación es el hueco que ya se tapó al ajustar; hacerlo de
    lejos no tenía por qué ser la excepción.
    """

    retirar: Decimal | None = None
    #: None = "como lo tengas guardado"; True/False = lo dijiste en el comando.
    #: Antes era un bool y su default (False) pisaba la preferencia del dueño,
    #: así que el celular enseñaba las tarjetas aunque el kiosko estuviera en
    #: ocultar (Daniel, 2026-10-07).
    sin_tarjeta: bool | None = None
    fondo: Decimal | None = None
    otros: Decimal | None = None
    nota: str = ""
    #: Lo que hay que decirle aunque el corte se haya hecho. Hoy solo una cosa:
    #: la nota menciona las tarjetas y nadie pidió ocultarlas, así que lo más
    #: probable es que la opción se escribiera mal y se haya guardado como
    #: recado — que es justo lo que pasó el 6-oct y no dio señal ninguna.
    aviso: str = ""


_SIN_TARJETA = {"sintarjeta", "sin-tarjeta", "sin_tarjeta", "st"}
#: Lo contrario, para un día suelto: «/corte contarjeta».
_CON_TARJETA = {"contarjeta", "con-tarjeta", "con_tarjeta", "contarjetas"}
#: «sin tarjeta» escrito con espacio: dos palabras que juntas son la opción.
#: Daniel lo escribió así el 6-oct, se guardó como NOTA y el corte salió con
#: las tarjetas — un dedazo que se veía igual que una decisión.
_PARTIDAS = {("sin", "tarjeta"), ("sin", "tarjetas"), ("con", "tarjeta"), ("con", "tarjetas")}
#: Palabras que presentan una cifra. Lo demás que no sea número es nota.
_FONDO = {"fondo", "reactivo"}
_OTROS = {"otros", "otro", "salida", "salidas", "gasto"}

_AYUDA_CORTE = (
    "Se usa así:\n"
    "/corte — con la cifra calculada\n"
    "/corte 5000 — se retiran $5,000\n"
    "/corte fondo 2000 — deja ese fondo en el cajón\n"
    "/corte otros 350 — descuenta una salida no apuntada\n"
    "/corte sintarjeta — sin los cobros con tarjeta\n"
    "/corte contarjeta — con ellos, aunque los tengas ocultos por default\n"
    "/corte 5000 deposité al banco — lo demás queda como nota\n"
    "(se pueden juntar: /corte 5000 fondo 2000 deposité al banco)"
)


def leer_cifra(palabra: str) -> Decimal | None:
    """'$5,000.50' → 5000.50; '5000,50' → 5000.50; 'abc' → None.

    La coma vale como separador de miles solo cuando va de tres en tres
    (5,000 · 1,250,000.75); si va seguida de uno o dos dígitos al final es
    el decimal de quien escribe a la mexicana (5000,50). Antes se borraban
    todas las comas y «/corte 5000,50» retiraba medio millón (2026-10-10).
    Es la única regla: la usan /corte, /retiro y /ajustar."""
    import re

    crudo = str(palabra or "").strip().lower().replace("$", "").replace("_", "").replace(" ", "")
    if not crudo:
        return None
    # El punto de miles, igual que la coma: «1.500» son mil quinientos, no
    # $1.50. Antes «/retiro 1.500 gasolina» apuntaba $1.50 y «/corte 5.000»
    # cortaba sacando $5 sin preguntar (2026-11-07). Con punto y coma juntos,
    # «1.500,50» es a la europea: miles con punto, centavos con coma.
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d{1,2})?", crudo):
        crudo = crudo.replace(".", "").replace(",", ".")
    elif "," in crudo:
        if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d{1,2})?", crudo):
            crudo = crudo.replace(",", "")
        elif re.fullmatch(r"-?\d+,\d{1,2}", crudo) and "." not in crudo:
            crudo = crudo.replace(",", ".")
        else:
            return None   # «5,00,0» o «1,5,5»: no se adivina
    elif "." in crudo and not re.fullmatch(r"-?\d*\.\d{1,2}", crudo):
        return None   # «5000.500» o «1.5.5»: tres centavos no existen, no se adivina
    try:
        valor = Decimal(crudo)
    except (InvalidOperation, ValueError):
        return None
    if not valor.is_finite():
        return None
    return valor.quantize(Decimal("0.01"))


_cifra = leer_cifra


def leer_opciones_corte(argumento: str) -> OpcionesCorte:
    """'5000 fondo 2000 deposité al banco' → todo lo del diálogo, en una línea."""
    retirar = fondo = otros = None
    sin_tarjeta: bool | None = None
    nota: list[str] = []

    palabras = (argumento or "").split()
    i = 0
    while i < len(palabras):
        palabra = palabras[i]
        limpia = palabra.strip().lower()
        siguiente_limpia = (
            palabras[i + 1].strip().lower() if i + 1 < len(palabras) else ""
        )
        if (limpia, siguiente_limpia) in _PARTIDAS:
            sin_tarjeta = limpia == "sin"
            i += 2
            continue
        if limpia in _SIN_TARJETA:
            sin_tarjeta = True
            i += 1
            continue
        if limpia in _CON_TARJETA:
            sin_tarjeta = False
            i += 1
            continue
        if limpia in _FONDO or limpia in _OTROS:
            siguiente = _cifra(palabras[i + 1]) if i + 1 < len(palabras) else None
            if siguiente is None:
                raise ValueError(f"Después de «{palabra}» falta la cantidad.\n\n" + _AYUDA_CORTE)
            if siguiente < 0:
                raise ValueError("Una cantidad no puede ser negativa.")
            if limpia in _FONDO:
                fondo = siguiente
            else:
                otros = siguiente
            i += 2
            continue
        valor = _cifra(palabra)
        if valor is not None and not nota:
            # La cifra suelta es lo que se retira, y solo si todavía no empezó
            # la nota: en «5000 deposité 2 cajas» el 2 es parte del recado.
            if valor < 0:
                raise ValueError("Lo que se retira no puede ser negativo.")
            if retirar is not None:
                # «/corte 5000 3000»: la segunda pisaba a la primera sin
                # decir nada (2026-10-10). No se adivina cuál quiso.
                raise ValueError(
                    f"Van dos cantidades ({retirar:,.2f} y {valor:,.2f}) y no sé cuál es la "
                    "que se retira. Manda una sola.\n\n" + _AYUDA_CORTE
                )
            retirar = valor
            i += 1
            continue
        nota.append(palabra)
        i += 1

    texto_nota = " ".join(nota).strip()
    aviso = ""
    if sin_tarjeta is None and "tarjet" in texto_nota.lower():
        aviso = (
            f"Ojo: «{texto_nota}» se guardó como NOTA, no como opción. "
            "Si querías esconder los cobros con tarjeta, se escribe "
            "«sintarjeta» (o «sin tarjeta»)."
        )
    return OpcionesCorte(
        retirar=retirar, sin_tarjeta=sin_tarjeta, fondo=fondo, otros=otros,
        nota=texto_nota, aviso=aviso,
    )


def dia_de_argumento(argumento: str, hoy: date) -> date:
    """«», «hoy», «ayer», «antier», «5/11» o «5/11/2026» → la fecha.
    Lo demás es error: antes «/resumen ayer» daba el de hoy callado."""
    from datetime import timedelta

    t = (argumento or "").strip().lower()
    if t in ("", "hoy"):
        return hoy
    if t == "ayer":
        return hoy - timedelta(days=1)
    if t in ("antier", "anteayer", "antes de ayer"):
        return hoy - timedelta(days=2)
    partes = t.replace("-", "/").split("/")
    try:
        if len(partes) in (2, 3):
            d, m = int(partes[0]), int(partes[1])
            a = int(partes[2]) if len(partes) == 3 else hoy.year
            if a < 100:
                a += 2000
            dia = date(a, m, d)
            if len(partes) == 2 and dia > hoy:
                dia = date(a - 1, m, d)
            return dia
    except ValueError:
        pass
    raise ValueError(f"No entendí «{argumento.strip()}» como día. Por ejemplo: /resumen ayer o /resumen 5/11")


def _sin_argumento(cmd, texto: str) -> str:
    """`texto` con un aviso corto al final si al comando se le puso algo que
    no lleva.

    Antes «/contar Playera» o «/pagos Fanny» tragaban el argumento en
    silencio y contestaban lo de siempre: parecía que sí lo habían tomado en
    cuenta (2026-10-10). El aviso iba ARRIBA; desde el formato común
    (2026-11-20) la primera línea es el encabezado y el aviso va de pie."""
    if not (cmd.argumento or "").strip():
        return texto
    return f"{texto}\n\n(/{cmd.nombre} no lleva nada después; «{cmd.argumento.strip()}» no se usó)"


def _sin_pendientes(hoy: date | None = None) -> str:
    """«📝 PENDIENTES · vie 20 nov» + «✅ Sin pendientes.» (formato común, 2026-11-20)."""
    from pos_uniformes.services.telegram.telegram_formato import encabezado

    return encabezado("📝", "Pendientes", hoy or date.today()) + "\n✅ Sin pendientes."


def atender_texto(texto: str, *, session_factory, hoy: date | None = None) -> str:
    """Devuelve la respuesta para un mensaje. `session_factory()` abre sesión."""
    cmd = parsear(texto)
    if cmd is None:
        # Un «gracias», un sticker o una nota de voz recibían las 2 KB de la
        # ayuda completa cada vez (2026-10-10). Una línea basta.
        return "No entendí. Para ver qué puedo hacer: /menu (botones) o /ayuda."
    if cmd.nombre in ("ayuda", "help", "start"):
        if (cmd.argumento or "").strip().lower() in ("todo", "todos", "completa", "toda"):
            return AYUDA_COMPLETA
        return AYUDA
    if cmd.nombre == "corte":
        from pos_uniformes.services.cortes.corte_remoto_service import hacer_corte_y_avisar

        try:
            opciones = leer_opciones_corte(cmd.argumento)
        except ValueError as exc:
            return str(exc)
        with session_factory() as session:
            hecho = hacer_corte_y_avisar(
                session, creado_por=CODIGO_REMOTO,
                retirar=opciones.retirar, sin_tarjeta=opciones.sin_tarjeta,
                fondo=opciones.fondo, otros=opciones.otros, nota=opciones.nota,
            )
        mensaje = hecho.mensaje
        # El aviso va DESPUÉS y no cancela nada: el corte ya se hizo y hay que
        # decir lo que se guardó, no tragárselo.
        mensaje += ("\n\n⚠️ " + opciones.aviso if opciones.aviso else "")
        if hecho.hecho:
            _retirar_propuesta_del_corte()
            # Marca para el bucle: solo esto se conserva como registro del
            # día; un error de /corte va a la pantalla (2026-11-20).
            return CorteHecho(mensaje, hecho.ticket)
        return mensaje
    if cmd.nombre in ("actualizar", "actualiza"):
        from pos_uniformes.services.telegram import telegram_actualizar_service as tact

        return tact.atender_actualizar(cmd.argumento)
    if cmd.nombre in ("camaras", "cámaras", "afluencia"):
        from pos_uniformes.services.camaras import camaras_revision_service as crev

        with session_factory() as session:
            return crev.texto(crev.revisar(session, hoy=hoy))
    if cmd.nombre in ("version", "versión"):
        from pos_uniformes.services.telegram import telegram_actualizar_service as tact

        return tact.atender_version()
    if cmd.nombre == "volver":
        from pos_uniformes.services.telegram import telegram_actualizar_service as tact

        return tact.atender_volver(cmd.argumento)
    if cmd.nombre == "nocorte":
        from pos_uniformes.services.cortes.corte_propuesta_service import cancelar

        if (cmd.argumento or "").strip():
            # «/nocorte mañana» cancelaba HOY (auditoría 2026-11-07, sección 5).
            return (f"/nocorte solo deja pasar el corte de HOY y no lleva nada después; "
                    f"«{cmd.argumento.strip()}» no lo entiendo. No cancelé nada.\n"
                    "Si es el de hoy: /nocorte (solo).")

        from pos_uniformes.services.telegram.telegram_formato import mensaje

        # Formato común (2026-11-20). /corte se queda escrito: el corte lleva
        # cantidad y motivo, y a propósito no tiene botón en el menú.
        if cancelar(hoy):
            principal = "Ok, hoy no se hace el corte."
        else:
            principal = "Anotado: hoy no se hace el corte, ni te lo propongo ni lo cierro solo."
        return mensaje("🧾", "Sin corte hoy", cuando=hoy or date.today(),
                       principal=principal, pie="Cuando quieras, /corte.")
    if cmd.nombre == "estado":
        from pos_uniformes.services.cortes.corte_remoto_service import texto_estado_actual

        with session_factory() as session:
            return _sin_argumento(cmd, texto_estado_actual(session))
    if cmd.nombre == "resumen":
        from pos_uniformes.services.resumen_diario_service import formatear, recolectar

        try:
            dia = dia_de_argumento(cmd.argumento, hoy or date.today())
        except ValueError as exc:
            return str(exc)
        with session_factory() as session:
            texto = formatear(recolectar(session, dia, todo_el_dia=True))
            if dia == (hoy or date.today()):
                # La salud es de ahora: en el resumen de otro día no aplica.
                try:
                    from pos_uniformes.services.telegram.telegram_pulso_service import texto_salud

                    texto += "\n\n" + texto_salud(session)
                except Exception:  # noqa: BLE001
                    logger.warning("No se pudo armar la salud del resumen", exc_info=True)
            return texto
    if cmd.nombre == "hoy":
        from pos_uniformes.services.nomina import asistencia_service as asis
        from pos_uniformes.services.resumen_diario_service import recolectar, texto_hoy

        with session_factory() as session:
            datos = recolectar(session, hoy)
            estan = [
                a.nombre for a in asis.asistencia_del_dia(session, hoy)
                if a.estado == asis.PRESENTE
            ]
            texto = texto_hoy(datos, quien_esta=estan)
            try:
                from pos_uniformes.services import comparativa_service as comp

                linea = comp.texto(comp.comparar(session, hoy))
            except Exception:  # noqa: BLE001 — el día sale igual sin comparación
                linea = ""
            return _sin_argumento(cmd, texto + (f"\n\n{linea}" if linea else ""))
    if cmd.nombre in ("pulso", "pulse", "todo"):
        from pos_uniformes.services.telegram.telegram_pulso_service import pulso

        with session_factory() as session:
            return _sin_argumento(cmd, pulso(session, hoy=hoy))
    if cmd.nombre == "pendientes":
        from pos_uniformes.services.resumen_diario_service import texto_solo_pendientes

        with session_factory() as session:
            return _sin_argumento(cmd, texto_solo_pendientes(session, hoy) or _sin_pendientes(hoy))
    if cmd.nombre == "asistencia":
        with session_factory() as session:
            return _sin_argumento(cmd, mensaje_asistencia(session, hoy)[0])
    if cmd.nombre in ("menu", "menú"):
        from pos_uniformes.services.telegram import telegram_menu_service as menu

        with session_factory() as session:
            return menu.menu_raiz(session, hoy=hoy)[0]
    if cmd.nombre in ("prestamos", "préstamos"):
        from pos_uniformes.services.telegram import telegram_prestamos_service as prs

        with session_factory() as session:
            return prs.texto_y_botones(session)[0]
    if cmd.nombre == "aviso":
        from pos_uniformes.services.telegram import telegram_avisos_service as av

        with session_factory() as session:
            return av.mandar(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("vitrina", "cartel", "cartelera"):
        # `/cartel` fue el principio de la vitrina (Dany, 5 dic 2026): son lo
        # mismo. Sin nada, la lista; con texto, la pone.
        from pos_uniformes.services.telegram import telegram_vitrina_service as vi

        with session_factory() as session:
            if not cmd.argumento.strip():
                return vi.resumen(session)
            return vi.mandar(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre == "avisos":
        from pos_uniformes.services.telegram import telegram_avisos_service as av

        with session_factory() as session:
            return av.resumen(session)
    if cmd.nombre in ("cajon", "cajón"):
        from pos_uniformes.services.telegram import telegram_cajon_service as cj

        with session_factory() as session:
            return cj.texto_y_botones(session)[0]
    if cmd.nombre == "cortes":
        from pos_uniformes.services.telegram import telegram_cortes_service as ct

        with session_factory() as session:
            return ct.resumen(session, dias=ct.dias_de_argumento(cmd.argumento))
    if cmd.nombre == "ajustar":
        from pos_uniformes.services.telegram import telegram_cortes_service as ct

        with session_factory() as session:
            return ct.ajustar(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("sintarjeta", "sin-tarjeta", "sin_tarjeta"):
        from pos_uniformes.services.telegram import telegram_cortes_service as ct

        with session_factory() as session:
            return ct.esconder_tarjetas(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("contarjeta", "con-tarjeta", "con_tarjeta"):
        from pos_uniformes.services.telegram import telegram_cortes_service as ct

        with session_factory() as session:
            return ct.mostrar_tarjetas(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("sonidos", "sonido"):
        from pos_uniformes.services import sonidos_service as sn

        from pos_uniformes.services.telegram.telegram_formato import mensaje

        nombres = sn.nombres()
        if not nombres:
            return mensaje(
                "🔊", "Sonidos", principal="No hay sonidos todavía.",
                detalle="Se ponen como archivos .wav en pos_uniformes\\assets\\sonidos "
                        "y entran a los kioskos con actualizar_pc_principal.bat.",
            )
        return mensaje(
            "🔊", "Sonidos", principal="Los que puedo poner en un aviso:",
            detalle=[f"· sonido={n}" for n in nombres],
            pie=f"Ejemplo:\n/aviso sonido={nombres[0]} 🤡 Te veo...",
        )
    if cmd.nombre == "descansos":
        from pos_uniformes.services.telegram import telegram_descansos_service as dsc

        with session_factory() as session:
            return dsc.texto_y_botones(session, hoy=hoy)[0]
    if cmd.nombre == "programas":
        from pos_uniformes.services.telegram import telegram_membresias_service as mbs

        with session_factory() as session:
            return mbs.texto_y_botones(session)[0]
    if cmd.nombre in ("vacaciones", "primas", "ingreso") and _vacaciones_en_obra():
        from pos_uniformes.services.nomina import vacaciones_service as vs

        return vs.EN_CONSTRUCCION_TEXTO
    if cmd.nombre == "receso":
        with session_factory() as session:
            return _receso(session, cmd.argumento, hoy=hoy)
    if cmd.nombre == "vacaciones":
        from pos_uniformes.services.telegram import telegram_vacaciones_service as vac

        with session_factory() as session:
            return vac.comando(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre == "primas":
        from pos_uniformes.services.telegram import telegram_vacaciones_service as vac

        with session_factory() as session:
            return vac.primas(session)[0]
    if cmd.nombre == "ingreso":
        from pos_uniformes.services.telegram import telegram_vacaciones_service as vac

        with session_factory() as session:
            return vac.ingreso(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre == "pagos":
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return _sin_argumento(cmd, pg.pagos(session, hoy=hoy))
    if cmd.nombre == "pagar":
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.pagar(session, cmd.argumento, quien=CODIGO_REMOTO, hoy=hoy)
    if cmd.nombre == "retiro":
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.retiro(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("entrada", "entro", "entró", "fondo"):
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.entrada(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("latido", "vigilancia"):
        from pos_uniformes.services import latido_externo_service as lat

        if (cmd.argumento or "").strip():
            return lat.guardar_url(cmd.argumento)
        return lat.texto_estado() + "\n\n" + lat.instrucciones()
    if cmd.nombre == "deshacer":
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.deshacer(session, cmd.argumento, quien=CODIGO_REMOTO, hoy=hoy)
    if cmd.nombre in ("deshacerpago", "deshacer_pago"):
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.deshacer_pago(session, cmd.argumento, quien=CODIGO_REMOTO)
    if cmd.nombre in ("fechapago", "fecha_pago", "pagofecha"):
        from pos_uniformes.services.telegram import telegram_pagos_service as pg

        with session_factory() as session:
            return pg.fecha_pago(session, cmd.argumento, quien=CODIGO_REMOTO, hoy=hoy)
    if cmd.nombre in ("prenda", "precio"):
        from pos_uniformes.services.telegram import telegram_inventario_service as inv

        with session_factory() as session:
            return inv.prenda(session, cmd.argumento)
    if cmd.nombre == "contar":
        from pos_uniformes.services.telegram import telegram_inventario_service as inv

        with session_factory() as session:
            return _sin_argumento(cmd, inv.contar(session))
    if cmd.nombre == "escuela":
        from pos_uniformes.services.telegram import telegram_inventario_service as inv

        with session_factory() as session:
            return inv.escuela(session, cmd.argumento)
    if cmd.nombre == "faltas":
        from pos_uniformes.services.telegram import telegram_inventario_service as inv

        dias = inv.DIAS_FALTAS
        if cmd.argumento:
            try:
                dias = max(1, min(365, int(cmd.argumento.strip())))
            except ValueError:
                return f"No entendí «{cmd.argumento}» como días. Por ejemplo: /faltas 30"
        with session_factory() as session:
            return inv.faltas(session, dias, hoy=hoy)
    if cmd.nombre in ("mipago", "mi_pago", "mispagos", "mepagaron", "me_pagaron", "yamepagaron",
                      "deshacermipago", "diasdemas", "dias_de_mas", "díasdemás"):
        # «💼 Mi pago» (los mismos de `_MI_PAGO`; aquí escritos para que se vean).
        from pos_uniformes.services.telegram import telegram_mi_pago_service as mp

        return mp.comando(cmd.nombre, cmd.argumento, session_factory=session_factory, hoy=hoy)[0]
    if cmd.nombre in ("vino", "falta", "descanso"):
        from pos_uniformes.services.nomina import asistencia_service as asis
        from pos_uniformes.services.telegram import telegram_mi_pago_service as mp

        accion = {"vino": asis.VINO, "falta": asis.NO_VINO, "descanso": asis.DESCANSA}[cmd.nombre]
        with session_factory() as session:
            if mp.es_el_dueno(cmd.argumento, session=session):
                # «/vino yo»: Daniel marca SU día; las empleadas, igual que siempre.
                return mp.marcar_dueno(session, cmd.nombre, hoy=hoy)[0]
            duda = mp.duda_del_dueno(cmd.argumento, cmd.nombre, session=session)
            if duda:
                # «/vino yo» con una Yolanda: ni él ni ella sin preguntar.
                return duda
            code = asis.buscar_code(session, cmd.argumento)
            if code is None:
                return f"¿Quién? Escribe el nombre como aparece en la lista: /{cmd.nombre} Fanny"
            hecho = asis.marcar(session, code, accion, hoy)
            return hecho + "\n\n" + mensaje_asistencia(session, hoy)[0]
    return comando_desconocido(cmd.nombre)


def comandos_conocidos() -> list[str]:
    """Los comandos que salen en la ayuda (de ahí se sacan, para no llevar
    dos listas) más los que se atienden y no se anuncian."""
    import re

    nombres = set(re.findall(r"/([a-záéíóúñ_]+)", AYUDA_COMPLETA))
    nombres |= {"ayuda", "menu", "asistencia", "vino", "falta", "descanso", "version", "volver", "camaras"}
    nombres |= {"mipago", "mepagaron", "deshacermipago", "diasdemas"}
    return sorted(nombres)


def comando_desconocido(nombre: str) -> str:
    """«No conozco /x. ¿Quisiste decir /y?» en vez de las 2,800 letras de la
    ayuda (auditoría 2026-11-07, sección 5)."""
    import difflib

    parecidos = difflib.get_close_matches(nombre, comandos_conocidos(), n=2, cutoff=0.6)
    texto = f"No conozco /{nombre}."
    if parecidos:
        texto += " ¿Quisiste decir " + " o ".join(f"/{p}" for p in parecidos) + "?"
    return texto + "\nPara ver todo: /ayuda (o /menu con botones)."


#: Los de «💼 Mi pago» (telegram_mi_pago_service). Llevan botones y `hoy`.
_MI_PAGO = frozenset({
    "mipago", "mi_pago", "mispagos", "mepagaron", "me_pagaron", "yamepagaron",
    "deshacermipago", "diasdemas", "dias_de_mas", "díasdemás",
})


#: Comandos cuya respuesta lleva botones. Sin esto, `/avisos` decía «toca uno
#: para quitarlo» y mandaba el texto pelón: no había nada que tocar, y había
#: que acordarse de entrar por el menú — justo lo que el menú vino a evitar.
_CON_BOTONES = {
    "avisos": ("pos_uniformes.services.telegram.telegram_avisos_service", "texto_y_botones"),
    "cajon": ("pos_uniformes.services.telegram.telegram_cajon_service", "texto_y_botones"),
    "cortes": ("pos_uniformes.services.telegram.telegram_cortes_service", "texto_y_botones"),
    "cajón": ("pos_uniformes.services.telegram.telegram_cajon_service", "texto_y_botones"),
    "prestamos": ("pos_uniformes.services.telegram.telegram_prestamos_service", "texto_y_botones"),
    "descansos": ("pos_uniformes.services.telegram.telegram_descansos_service", "texto_y_botones"),
    "programas": ("pos_uniformes.services.telegram.telegram_membresias_service", "texto_y_botones"),
    "primas": ("pos_uniformes.services.telegram.telegram_vacaciones_service", "primas"),
    "vacaciones": ("pos_uniformes.services.telegram.telegram_vacaciones_service", "con_botones"),
    "préstamos": ("pos_uniformes.services.telegram.telegram_prestamos_service", "texto_y_botones"),
    "menu": ("pos_uniformes.services.telegram.telegram_menu_service", "menu_raiz"),
    "menú": ("pos_uniformes.services.telegram.telegram_menu_service", "menu_raiz"),
}


def _corte_solo_con_nota(argumento: str) -> str:
    """La nota de un `/corte` que no trae NADA más, o '' si trae algo.

    `/corte abc` hacía el corte con nota «abc»: cerraba el periodo e imprimía
    el ticket. Un corte no se deshace fácil y un dedazo no debería hacerlo
    (2026-10-08). Cuando viene una cifra, un fondo o lo de la tarjeta, la
    intención está clara y no se pregunta nada.
    """
    try:
        o = leer_opciones_corte(argumento)
    except ValueError:
        return ""
    if o.retirar is not None or o.fondo is not None or o.otros is not None:
        return ""
    if o.sin_tarjeta is not None:
        return ""
    return o.nota


def _vacaciones_en_obra() -> bool:
    from pos_uniformes.services.nomina import vacaciones_service as vs

    return bool(vs.EN_CONSTRUCCION)


def _receso(session, argumento: str, *, hoy: date | None = None) -> str:
    """`/receso 2026-10-27 2026-11-04` apunta las vacaciones de Daniel en el
    calendario; `/receso quitar` las borra; `/receso` solo las enseña.

    Es lo único de vacaciones que sí se usa mientras el módulo está en
    construcción (Daniel, 2026-10-13: «solo sí dejar mi periodo vacacional
    claro»). Esos días su martes no cuenta en el cupo de las muchachas y el
    calendario y los pendientes dicen «Daniel (vacaciones)».
    """
    from pos_uniformes.services.nomina import calendario_empleadas_service as cal

    arg = (argumento or "").strip().lower()
    if arg in ("quitar", "borrar", "no"):
        n = cal.quitar_receso(session, CODIGO_REMOTO, actor=CODIGO_REMOTO, origen="telegram")
        return "No había receso apuntado." if not n else f"Listo, quité tu receso ({n} días)."
    if arg:
        partes = arg.split()
        if len(partes) != 2:
            return "Así: /receso 2026-10-27 2026-11-04 (desde y hasta), o /receso quitar"
        try:
            desde, hasta = (date.fromisoformat(x) for x in partes)
        except ValueError:
            return "No entendí las fechas. Así: /receso 2026-10-27 2026-11-04"
        if hasta < desde:
            return "La segunda fecha va después de la primera."
        if (hasta - desde).days > 60:
            return "Más de 60 días no parece un receso. Revísalo."
        cal.marcar_receso(session, CODIGO_REMOTO, desde, hasta, actor=CODIGO_REMOTO, origen="telegram")
    dias = cal.receso_de(session, CODIGO_REMOTO)
    if not dias:
        return "No tienes receso apuntado. Así: /receso 2026-10-27 2026-11-04"
    hoy = hoy or date.today()
    estado = "ya pasó" if dias[-1] < hoy else ("va corriendo" if dias[0] <= hoy else f"empieza en {(dias[0] - hoy).days} días")
    from pos_uniformes.services.telegram.telegram_formato import mensaje

    return mensaje(
        "🏖️", "Tu receso",
        principal=f"Del {dias[0]:%d/%m/%Y} al {dias[-1]:%d/%m/%Y} ({len(dias)} días, {estado}).",
        detalle="Esos días tu martes no ocupa el cupo de las muchachas y el calendario lo dice.",
        pie="/receso quitar lo borra.",
    )


def responder(texto: str, *, session_factory, hoy: date | None = None) -> tuple[str, str]:
    """(respuesta, botones) para un mensaje. Es lo que usa el bucle del bot.

    `atender_texto` sigue devolviendo solo texto porque así se usa en mil
    lados; aquí se le agregan los botones a los pocos comandos que los tienen.
    """
    cmd = parsear(texto)
    if cmd is not None and cmd.nombre == "corte":
        from pos_uniformes.services.cortes import corte_remoto_service as crs
        from pos_uniformes.services.telegram import telegram_corte_botones_service as cb

        nota = _corte_solo_con_nota(cmd.argumento)
        if nota:
            # Corta o larga, se pregunta. Una larga no cabe en el botón y
            # antes se dejaba pasar: el corte se hacía sin preguntar
            # (2026-10-10). Ahora la nota larga se guarda y el botón lleva
            # solo una clave.
            with session_factory() as session:
                retiro, _ = crs.cifras_de_propuesta(session)
            return cb.preguntar_por_la_nota(nota, retiro)
    if cmd is not None and cmd.nombre in _MI_PAGO:
        from pos_uniformes.services.telegram import telegram_mi_pago_service as mp

        return mp.comando(cmd.nombre, cmd.argumento, session_factory=session_factory, hoy=hoy)
    if cmd is not None and cmd.nombre in ("vino", "falta", "descanso"):
        from pos_uniformes.services.telegram import telegram_mi_pago_service as mp

        if mp.es_el_dueno(cmd.argumento):
            with session_factory() as session:
                if mp.es_el_dueno(cmd.argumento, session=session):
                    # Con botones: si quedó día de más, Págamelo / Guárdamelo.
                    return mp.marcar_dueno(session, cmd.nombre, hoy=hoy)
    if cmd is not None and cmd.nombre in ("ayuda", "help", "start"):
        # La ayuda corta lleva debajo los botones del tablero: lo que dice
        # «está en /menu» se toca ahí mismo (formato común, 2026-11-20).
        texto_ayuda = atender_texto(texto, session_factory=session_factory, hoy=hoy)
        if texto_ayuda == AYUDA:
            from pos_uniformes.services.telegram import telegram_menu_service as menu

            return texto_ayuda, menu.botones_raiz()
        return texto_ayuda, ""
    if (cmd is not None and cmd.nombre in ("vitrina", "cartel", "cartelera")
            and not cmd.argumento.strip()):
        # Solo `/vitrina` a secas lleva la lista con botones; con texto, la pone.
        from pos_uniformes.services.telegram import telegram_vitrina_service as vi

        with session_factory() as session:
            return vi.texto_y_botones(session)
    destino = _CON_BOTONES.get(cmd.nombre) if cmd is not None else None
    if destino is not None and cmd.nombre in ("vacaciones", "primas") and _vacaciones_en_obra():
        destino = None
    if destino is None:
        return atender_texto(texto, session_factory=session_factory, hoy=hoy), ""
    modulo, funcion = destino
    try:
        import importlib

        hacer = getattr(importlib.import_module(modulo), funcion)
        # Si la función sabe recibir el argumento, se le pasa: sin esto
        # `/cortes 30` contestaba con los botones pero con los 14 días de
        # siempre, callado, que es la peor forma de ignorar algo.
        import inspect

        extra = {}
        if "argumento" in inspect.signature(hacer).parameters:
            extra["argumento"] = cmd.argumento
        with session_factory() as session:
            return hacer(session, **extra)
    except Exception:  # noqa: BLE001 — sin botones se contesta igual
        logger.exception("No se pudieron armar los botones de /%s", cmd.nombre)
        return atender_texto(texto, session_factory=session_factory, hoy=hoy), ""


def atender_foto(msg: dict, *, session_factory, token: str | None = None) -> str | None:
    """Una foto mandada al bot → aviso a pantalla completa. None si no hay foto.

    El pie de foto es el aviso, y ahí valen el plazo y la `@pantalla` igual que
    en `/aviso`. Mandar una foto es el gesto más corto que hay para poner algo
    en las pantallas, así que no lleva comando.
    """
    from pos_uniformes.services.telegram import telegram_service

    file_id = telegram_service.foto_mas_grande(msg)
    if not file_id:
        return None
    pie = (msg.get("caption") or "").strip()
    # Un pie que empieza con otro comando no es un aviso. Antes se atendía
    # como texto, pero por ESE camino «/corte abc» se saltaba la pregunta
    # anti-dedazo y hacía el corte (2026-10-10). Los comandos van solos.
    if pie.startswith("/") and not pie.lower().startswith(("/aviso", "/cartel", "/vitrina")):
        return (
            f"No atiendo «{pie.split()[0]}» en el pie de una foto. "
            "Mándalo como mensaje aparte; la foto sola, con /aviso o /vitrina, sí la pongo."
        )
    if pie.lower().startswith(("/cartel", "/vitrina")):
        # A la vitrina: publicidad para las clientas, sin «Enterada» (5 dic 2026).
        pie = pie.split(maxsplit=1)[1].strip() if " " in pie else ""
        from pos_uniformes.services.telegram import telegram_vitrina_service as vi

        with session_factory() as session:
            return vi.mandar_foto(
                session, file_id=file_id, pie=pie, quien=CODIGO_REMOTO, token=token,
            )
    if pie.lower().startswith("/aviso"):
        pie = pie.split(maxsplit=1)[1].strip() if " " in pie else ""

    from pos_uniformes.services.telegram import telegram_avisos_service as av

    with session_factory() as session:
        return av.mandar_foto(
            session, file_id=file_id, pie=pie, quien=CODIGO_REMOTO, token=token,
        )


def mensaje_asistencia(session, hoy: date | None = None) -> tuple[str, str]:
    """(texto, botones JSON) de la lista de asistencia de hoy.

    Los botones quedaron en desuso (Daniel prefiere los comandos tocables
    que van en el propio texto: /falta_Fanny, /descanso_Fanny); se devuelve
    "" para no mandarlos. La infraestructura de toques sigue viva por si
    vuelve a hacer falta."""
    from pos_uniformes.services.nomina import asistencia_service as asis

    lista = asis.asistencia_del_dia(session, hoy)
    return asis.texto_asistencia(lista, hoy), ""


def atender_toque(
    dato: str, *, session_factory, hoy: date | None = None, enviar=None
) -> tuple[str, str, str] | None:
    """Un botón tocado: (aviso corto, texto nuevo, botones nuevos).

    Puede ser del menú (`m:…`) o de la lista de asistencia. None si no es de
    ninguno de los dos.

    `enviar(texto)` es para lo que tarda más de lo que Telegram espera por una
    respuesta: el botón contesta al instante y el resultado llega después.
    """
    from pos_uniformes.services.nomina import asistencia_service as asis
    from pos_uniformes.services.telegram import telegram_menu_service as menu

    if menu.es_del_menu(dato):
        return menu.atender(dato, session_factory=session_factory, hoy=hoy)

    from pos_uniformes.services.telegram import telegram_respaldo_service as rs

    if rs.es_de_respaldo(dato):
        if enviar is None:
            return "No puedo hacerlo desde aquí", "", ""
        return rs.atender(dato, enviar=enviar)

    from pos_uniformes.services.telegram import telegram_avisos_service as av

    if av.es_de_avisos(dato):
        return av.atender(dato, session_factory=session_factory)

    from pos_uniformes.services.telegram import telegram_vitrina_service as vi

    if vi.es_de_vitrina(dato):
        return vi.atender(dato, session_factory=session_factory)

    from pos_uniformes.services.telegram import telegram_cajon_service as cj

    if cj.es_del_cajon(dato):
        return cj.atender(dato, session_factory=session_factory)

    from pos_uniformes.services.telegram import telegram_cortes_service as ct

    if ct.es_de_cortes(dato):
        return ct.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_corte_botones_service as cb

    if cb.es_de_corte(dato):
        return cb.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_prestamos_service as prs

    if prs.es_de_prestamos(dato):
        return prs.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_descansos_service as dsc

    if dsc.es_de_descansos(dato):
        return dsc.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_membresias_service as mbs

    if mbs.es_de_membresias(dato):
        return mbs.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_vacaciones_service as vac

    if vac.es_de_vacaciones(dato):
        if _vacaciones_en_obra():
            from pos_uniformes.services.nomina import vacaciones_service as vs

            return vs.EN_CONSTRUCCION_TEXTO, "", ""
        return vac.atender(dato, session_factory=session_factory, quien=CODIGO_REMOTO)

    from pos_uniformes.services.telegram import telegram_mi_pago_service as mp

    if mp.es_de_mi_pago(dato):
        return mp.atender(dato, session_factory=session_factory, hoy=hoy, quien=CODIGO_REMOTO)

    toque = asis.interpretar_toque(dato)
    if toque is None:
        return None
    code, accion = toque
    with session_factory() as session:
        aviso = asis.marcar(session, code, accion, hoy)
        texto, botones = mensaje_asistencia(session, hoy)
    return aviso, texto, botones


MAX_ANTIGUEDAD_SEG = 10 * 60  # mensajes más viejos (bot apagado) no se ejecutan


def _es_viejo(msg: dict, ahora: float | None = None) -> bool:
    """Un /corte mandado ayer, con el bot apagado, no debe ejecutarse hoy."""
    try:
        fecha = float(msg.get("date") or 0)
    except (TypeError, ValueError):
        return False
    if not fecha:
        return False
    return ((ahora if ahora is not None else time.time()) - fecha) > MAX_ANTIGUEDAD_SEG


ESPERA_GETUPDATES_SEG = 25  # una vuelta cada ~25 s: alertas casi al momento y pocas consultas

#: Hasta dónde ya atendimos, en disco. Vivía solo en memoria: cada reinicio
#: del bot (al abrir el POS, al actualizar, al reiniciar la PC) arrancaba sin
#: offset y Telegram reenviaba el último lote; un /retiro o un botón de hace
#: minutos se ejecutaba dos veces (2026-10-10).
_ARCHIVO_OFFSET = "bot_offset.json"


def ruta_offset():
    from pos_uniformes.utils.config import runtime_base_dir

    return runtime_base_dir() / "data" / _ARCHIVO_OFFSET


def _leer_offset() -> int | None:
    import json

    try:
        ruta = ruta_offset()
        if not ruta.exists():
            return None
        valor = json.loads(ruta.read_text(encoding="utf-8")).get("offset")
        return int(valor) if valor is not None else None
    except Exception:  # noqa: BLE001 — sin memoria se arranca como antes
        logger.debug("Error ignorado en _leer_offset", exc_info=True)
        return None


def _guardar_offset(offset: int | None) -> None:
    import json

    if offset is None:
        return
    try:
        ruta = ruta_offset()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        from pos_uniformes.utils.archivo_atomico import escribir_json

        escribir_json(ruta, {"offset": int(offset)})
    except Exception:  # noqa: BLE001 — recordar no vale un error
        logger.debug("Error ignorado en _guardar_offset", exc_info=True)


#: Lo que sale al teclear «/» en Telegram (setMyCommands). Lo más usado
#: arriba. Sin esto había que saberse los nombres (auditoría 2026-11-07).
#: Eran 29 y no se leían; quedan los 12 de diario (Daniel, 2026-11-20). Los
#: demás siguen funcionando escritos, salen en «/ayuda todo» y casi todos
#: están en /menu.
COMANDOS_MENU: tuple[tuple[str, str], ...] = (
    ("menu", "Todo con botones"),
    ("hoy", "Cómo va el día"),
    ("estado", "Qué hay en caja ahora"),
    ("corte", "Hacer el corte ahora (/corte 5000 retira eso)"),
    ("nocorte", "Dejar pasar el corte de hoy"),
    ("resumen", "Resumen del día (/resumen ayer)"),
    ("pagos", "A quién le toca cobrar"),
    ("mipago", "Tu pago: cuál toca y cuánto (no sale del cajón)"),
    ("retiro", "Sacar del cajón: /retiro 500 gasolina"),
    ("prenda", "Precio y existencias: /prenda playera"),
    ("pendientes", "Lo que falta por registrar"),
    ("ayuda", "Ayuda corta (/ayuda todo: todos los comandos)"),
)


def registrar_comandos(token: str) -> None:
    """Le dice a Telegram la lista de comandos para que la ofrezca al teclear «/»."""
    import json

    from pos_uniformes.services.telegram import telegram_service

    telegram_service._llamar(token, "setMyCommands", {
        "commands": json.dumps([{"command": c, "description": d} for c, d in COMANDOS_MENU], ensure_ascii=False)
    })


def escuchar(*, session_factory, token: str, chat_id: str, una_vez: bool = False, alertas: bool = True, on_tick=None) -> None:
    """Long-polling: atiende mensajes del chat autorizado hasta que lo paren.
    En cada vuelta también manda las alertas encoladas (cortes, retiros) y
    lo que vea el vigilante (cierre sin corte, movimientos fuera de horario)."""
    from pos_uniformes.services.telegram import telegram_service
    from pos_uniformes.services.alertas_service import Vigilante, procesar

    offset = _leer_offset()
    # Solo el primer lote tras arrancar (o tras un hueco sin línea) puede
    # traer mensajes de cuando nadie escuchaba. Lo que llega después es en
    # vivo: filtrarlo por antigüedad hacía que con el reloj de la PC 10 min
    # adelantado el bot no atendiera NADA (auditoría 2026-11-07, #29).
    rezago = True
    vigilante = Vigilante() if alertas else None
    logger.info("Bot escuchando (chat %s)…", chat_id)
    try:
        asegurar_menu_fijado(session_factory=session_factory, token=token, chat_id=chat_id)
    except Exception:  # noqa: BLE001 — sin menú fijado, el bot funciona igual
        logger.exception("No se pudo dejar el menú fijado")
    try:
        registrar_comandos(token)
    except Exception:  # noqa: BLE001 — sin autocompletar, el bot funciona igual
        logger.warning("No se pudo registrar la lista de comandos")

    def _mandar(texto: str, botones: str = "") -> None:
        # Alertas, cortes y avisos del vigilante: se quedan en el chat. Lo que
        # se barre a las 24 h son las respuestas a comandos y el ruido.
        if _es_propuesta_del_corte(texto, botones) and len(texto) <= telegram_service._MAX:
            # La propuesta (o su recordatorio) que la tarea dejó en la cola
            # sin token: su id se apunta para poder quitarla (revisión 2026-11-20).
            mid = telegram_service.enviar_y_dar_id(
                texto, token=token, chat_id=chat_id, botones=botones or None, conservar=True
            )
            _adoptar_propuesta(mid)
            return
        telegram_service.enviar_mensaje(
            texto, token=token, chat_id=chat_id, botones=botones or None, conservar=True
        )

    while True:
        if on_tick is not None:
            try:
                on_tick()  # latido: el vigía sabe que seguimos vivos
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en escuchar", exc_info=True)
        if alertas:
            procesar(session_factory, _mandar, vigilante)
            # El latido hacia afuera (healthchecks.io): si deja de llegar, es
            # el servicio de afuera el que avisa (auditoría 2026-11-07, §6).
            try:
                from pos_uniformes.services import latido_externo_service

                latido_externo_service.latir()
            except Exception:  # noqa: BLE001 — nunca tumba el bot
                logger.debug("latido externo", exc_info=True)
        # Cada uno por su lado: si fallaba la limpieza, el menú tampoco se
        # refrescaba (auditoría 2026-11-07, #35).
        try:
            limpiar_si_toca(session_factory=session_factory, token=token, chat_id=chat_id)
        except Exception:  # noqa: BLE001 — la limpieza nunca tumba el bot
            logger.exception("Falló el barrido de mensajes")
        try:
            refrescar_menu_si_toca(
                session_factory=session_factory, token=token, chat_id=chat_id
            )
        except Exception:  # noqa: BLE001
            logger.exception("Falló el refresco del menú")
        if on_tick is not None:
            # Segundo latido: el barrido y el menú pueden tardar, y la espera
            # de getUpdates son hasta 40 s más.
            try:
                on_tick()
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en escuchar", exc_info=True)
        try:
            datos = {"timeout": ESPERA_GETUPDATES_SEG}
            if offset is not None:
                datos["offset"] = offset
            payload = telegram_service._llamar(token, "getUpdates", datos, timeout=ESPERA_GETUPDATES_SEG + 15)
        except Exception as exc:  # noqa: BLE001
            if "conflict" in str(exc).lower():
                # 409: OTRO bot está usando este token (uno en la Mac contra
                # producción, dos instancias). No es un hueco de internet y
                # contarlo como tal mandaba «Volví a tener línea» falsos
                # (2026-10-10).
                logger.error("Otro bot está usando el mismo token (409 Conflict): %s", exc)
                # Se dice por el chat (mandar mensajes sí funciona con el 409;
                # lo que no llega son los comandos). Antes solo en el log
                # (auditoría 2026-11-07, #28).
                aviso = _conflicto.otro(time.time())
                if aviso:
                    try:
                        _mandar(aviso)
                    except Exception:  # noqa: BLE001
                        logger.warning("No se pudo avisar del 409")
                time.sleep(30)
                if una_vez:
                    return
                continue
            logger.warning("getUpdates falló: %s", exc)
            rezago = True
            # Se anota el hueco: el bot no puede avisar mientras está
            # incomunicado —esa es la falla— pero sí contarlo al volver.
            try:
                from pos_uniformes.services import bot_conexion_service as conexion

                conexion.anotar_fallo()
            except Exception:  # noqa: BLE001 — llevar la cuenta no tumba el bot
                logger.debug("Error ignorado en escuchar", exc_info=True)
            time.sleep(10)
            if una_vez:
                return
            continue
        _conflicto.listo()
        try:
            from pos_uniformes.services import bot_conexion_service as conexion

            de_regreso = conexion.anotar_ok()
            if de_regreso:
                _mandar(de_regreso)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo contar el hueco de conexión")
        es_rezago, rezago = rezago, False
        for upd in payload.get("result", []):
            offset = int(upd["update_id"]) + 1
            toque = upd.get("callback_query")
            if toque:
                try:
                    _atender_toque(toque, session_factory=session_factory, token=token, chat_id=chat_id)
                finally:
                    _guardar_offset(offset)
                continue
            _guardar_offset(offset)
            if upd.get("edited_message") and not upd.get("message"):
                # Editar «/retiro 50» a «500» no hace nada: se dice, en vez
                # de dejarlo creer que sí (2026-10-10).
                editado = upd["edited_message"]
                if str((editado.get("chat") or {}).get("id", "")) == str(chat_id):
                    try:
                        _mandar("No atiendo mensajes editados; mándalo de nuevo como mensaje nuevo.")
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("No se pudo avisar de la edición: %s", exc)
                _guardar_offset(offset)
                continue
            msg = upd.get("message") or {}
            chat = str((msg.get("chat") or {}).get("id", ""))
            texto = msg.get("text") or ""
            if chat != str(chat_id):
                logger.info("Mensaje ignorado de chat %s", chat)
                continue
            if _es_de_servicio(msg):
                # «V.I.K.Y fijó "📅 Hoy…"»: cuando el bot fija el menú de la
                # mañana, Telegram le entrega su propio aviso de servicio como
                # un mensaje sin texto, y contestaba «No entendí» (2026-10-20).
                # Ese aviso nunca se apuntaba y se quedaba uno por día para
                # siempre (2026-11-20): ahora se borra en cuanto llega.
                _quitar_aviso_de_servicio(msg, token=token, chat_id=chat_id)
                continue
            # Lo que escribe Daniel también se limpia en la mañana: el bot sí
            # puede borrarlo en un chat privado (2026-10-15).
            try:
                from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza

                limpieza.anotar(int(msg.get("message_id") or 0), ts=float(msg.get("date") or 0) or None)
            except Exception:  # noqa: BLE001 — no anotarlo no impide contestar
                logger.debug("Error ignorado en escuchar", exc_info=True)
            trae_foto = bool(telegram_service.foto_mas_grande(msg))
            botones = ""
            if es_rezago and _es_viejo(msg):
                logger.info("Mensaje viejo ignorado: %r", texto)
                if trae_foto:
                    respuesta = (
                        "Ya estoy en línea. No puse esa foto porque es de antes de "
                        "arrancar; si todavía la quieres en las pantallas, mándala otra vez."
                    )
                else:
                    respuesta = (
                        f"Ya estoy en línea. No atendí «{texto[:40]}» porque es de antes de arrancar; "
                        "si todavía lo quieres, mándalo otra vez."
                    ) if parsear(texto) else ""
                if not respuesta:
                    continue
            else:
                try:
                    if trae_foto:
                        respuesta = atender_foto(
                            msg, session_factory=session_factory, token=token
                        ) or ""
                    else:
                        respuesta, botones = responder(
                            texto, session_factory=session_factory
                        )
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Error atendiendo %r", texto)
                    respuesta = error_legible(exc)
                if not respuesta:
                    continue
            try:
                if es_rezago or trae_foto:
                    telegram_service.enviar_mensaje(
                        respuesta, token=token, chat_id=chat_id, botones=botones or None
                    )
                elif _conservar_respuesta(texto, respuesta):
                    # El corte es el registro del día: se conserva hasta el
                    # día siguiente y no lo pisa la siguiente consulta. Solo
                    # si se hizo; los errores van a la pantalla (2026-11-20).
                    _mandar_corte_hecho(
                        respuesta, botones, token=token, chat_id=chat_id,
                        session_factory=session_factory,
                    )
                    _quitar_comando(msg, token=token, chat_id=chat_id)
                    _mandar_foto_del_corte(respuesta, token=token, chat_id=chat_id)
                else:
                    # Una sola pantalla (Daniel, 2026-11-20): la respuesta
                    # reescribe la pantalla de trabajo y el comando se quita.
                    mostrar_en_pantalla(respuesta, botones, token=token, chat_id=chat_id)
                    _quitar_comando(msg, token=token, chat_id=chat_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("No se pudo responder: %s", exc)
            finally:
                _guardar_offset(offset)
        if una_vez:
            return


def mostrar_en_pantalla(texto: str, botones: str = "", *, token: str, chat_id: str,
                       nueva: bool = False) -> int:
    """Pone `texto` en la pantalla de trabajo: la reescribe si es de hoy y sigue
    hasta abajo; si no, manda una nueva y quita la anterior. Devuelve su id.

    Lo que no cabe en un mensaje sale como siempre, partido (no se puede
    editar en dos). `nueva=True` obliga a mandar otra (un botón de dinero
    tiene que nacer con la fecha de hoy)."""
    from datetime import date

    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    if len(texto or "") > telegram_service._MAX:
        telegram_service.enviar_mensaje(texto, token=token, chat_id=chat_id, botones=botones or None)
        return 0
    hoy = date.today().isoformat()
    pid, dia, tapada = limpieza.pantalla()
    if pid and dia == hoy and not tapada and not nueva:
        try:
            telegram_service.editar_mensaje(pid, texto, token=token, chat_id=chat_id, botones=botones or None)
            return pid
        except Exception as exc:  # noqa: BLE001
            if not telegram_service.es_respuesta_de_telegram(exc):
                raise                      # sin red: tampoco saldría una nueva
            if "not modified" in str(exc):
                return pid
            # La borró a mano o ya no se puede editar: se manda otra.
    mid = telegram_service.enviar_y_dar_id(texto, token=token, chat_id=chat_id, botones=botones or None)
    if mid:
        limpieza.recordar_pantalla(mid, hoy)
        if pid and pid != mid and pid != limpieza.menu_fijado():
            if telegram_service.borrar_con_motivo(pid, token=token, chat_id=chat_id) == "ok":
                limpieza.olvidar(pid)
    return mid


def _quitar_comando(msg: dict, *, token: str, chat_id: str) -> None:
    """Borra el comando que escribió Daniel, ya contestado. Si no se pudo, se
    queda apuntado y se va con el barrido."""
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    mid = int(msg.get("message_id") or 0)
    if mid <= 0:
        return
    try:
        if telegram_service.borrar_con_motivo(mid, token=token, chat_id=chat_id) == "ok":
            limpieza.olvidar(mid)
    except Exception:  # noqa: BLE001 — se queda para el barrido
        logger.debug("No se pudo quitar el comando", exc_info=True)


_LLAVES_DE_SERVICIO = (
    "pinned_message", "new_chat_members", "left_chat_member", "new_chat_title",
    "new_chat_photo", "delete_chat_photo", "message_auto_delete_timer_changed",
)


def _quitar_aviso_de_servicio(msg: dict, *, token: str, chat_id: str) -> None:
    """Borra el aviso «fijó un mensaje»; si no hay red, lo apunta para el barrido."""
    if "pinned_message" not in msg:
        return
    mid = int(msg.get("message_id") or 0)
    if mid <= 0:
        return
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    try:
        if telegram_service.borrar_con_motivo(mid, token=token, chat_id=chat_id) == "red":
            limpieza.anotar(mid, ts=float(msg.get("date") or 0) or None)
    except Exception:  # noqa: BLE001 — un aviso que se queda no tumba el bot
        logger.debug("No se pudo quitar el aviso de servicio", exc_info=True)


def _es_de_servicio(msg: dict) -> bool:
    """Un aviso del chat (mensaje fijado, etc.) o algo que mandó el propio bot:
    no es algo que Daniel haya escrito, no se contesta."""
    if any(llave in msg for llave in _LLAVES_DE_SERVICIO):
        return True
    return bool((msg.get("from") or {}).get("is_bot"))


#: Botones que mueven dinero: el corte, el cajón, los cortes (ajustar), los
#: préstamos, «✅ Sí, pagar» del menú y los Sí de «💼 Mi pago» (registrar o
#: deshacer un pago de Daniel: el de ayer llevaba la fecha de ayer).
_PREFIJOS_DE_DINERO = ("cc:", "cj:", "co:", "pr:", "m:pagarok:", "mp:pagarok:", "mp:deshacerok:")


def boton_vencido(dato: str, fecha_mensaje: int | float | None, ahora: datetime | None = None) -> str | None:
    """Si el botón mueve dinero y su mensaje es de otro día, el texto que lo
    dice; None si se puede atender.

    Los botones se quedaban vivos hasta que la limpieza de la mañana borraba
    el mensaje: el «Hoy no» de anoche, tocado antes de abrir, cancelaba el
    corte de HOY, y «Hacer el corte y sacar $3,200» de anteayer cortaba el
    periodo de hoy con otra cifra (auditoría 2026-11-07)."""
    dato = str(dato or "")
    if not dato.startswith(_PREFIJOS_DE_DINERO):
        return None
    del_mensaje = _dia_de_otro_dia(fecha_mensaje, ahora)
    if del_mensaje is None:
        return None
    if dato.startswith("mp:deshacerok:"):
        # Mi pago no es la nómina: /pagar le paga a una empleada del cajón.
        para_hoy = "Para deshacer uno de tus pagos: /deshacermipago (o mira /mipago)."
    elif dato.startswith("mp:"):
        para_hoy = "Para registrar tu pago: /mepagaron (o mira /mipago)."
    else:
        para_hoy = "Para lo de hoy: /corte, /pagar o /menu."
    return (
        f"Ese botón es del {del_mensaje:%d/%m} y ya no hace nada: las cifras de ese día ya no son las de hoy.\n\n"
        + para_hoy
    )


def _dia_de_otro_dia(fecha_mensaje: int | float | None, ahora: datetime | None = None) -> datetime | None:
    """La fecha del mensaje si es de otro día; None si es de hoy o no trae.

    Ojo: en Telegram `message.date` es la del envío; editarlo no la cambia."""
    if not fecha_mensaje:
        return None
    ahora = ahora or datetime.now().astimezone()
    del_mensaje = datetime.fromtimestamp(float(fecha_mensaje), tz=ahora.tzinfo or None).astimezone(ahora.tzinfo)
    return None if del_mensaje.date() == ahora.date() else del_mensaje


def _lleva_boton_de_dinero(botones: str) -> bool:
    """¿El teclado trae un botón de `_PREFIJOS_DE_DINERO`?"""
    if not botones:
        return False
    try:
        filas = json.loads(botones).get("inline_keyboard") or []
    except (ValueError, AttributeError):
        return False
    return any(str(b.get("callback_data") or "").startswith(_PREFIJOS_DE_DINERO)
               for fila in filas for b in fila if isinstance(b, dict))


class _Conflicto:
    """Otro proceso con el mismo token (409). Se avisa si dura más de un par
    de minutos —un reinicio deja al viejo vivo unos segundos— y una vez por
    episodio."""

    SEGUNDOS = 120

    def __init__(self) -> None:
        self.desde: float | None = None
        self.avisado = False

    def otro(self, ahora: float) -> str:
        if self.desde is None:
            self.desde = ahora
        if self.avisado or ahora - self.desde < self.SEGUNDOS:
            return ""
        self.avisado = True
        from pos_uniformes.services.telegram.telegram_formato import encabezado

        return (encabezado("⚠️", "Otro bot con mi token", datetime.fromtimestamp(ahora), hora=True) + "\n"
                "Hay otro bot usando mi token (¿uno abierto en otra PC o en la Mac?).\n"
                "Mientras siga así, tus comandos y botones le llegan a él y no a mí. Ciérralo.")

    def listo(self) -> None:
        self.desde = None
        self.avisado = False


_conflicto = _Conflicto()


def _atender_toque(toque: dict, *, session_factory, token: str, chat_id: str) -> None:
    """Un botón tocado en el celular: marca, avisa y reescribe la lista en el
    mismo mensaje. Solo del chat autorizado."""
    from pos_uniformes.services.telegram import telegram_service

    msg = toque.get("message") or {}
    chat = str((msg.get("chat") or {}).get("id", ""))
    if chat != str(chat_id):
        logger.info("Toque ignorado de chat %s", chat)
        return
    dato = str(toque.get("data") or "")

    def _mandar(texto: str, botones: str = "") -> None:
        telegram_service.enviar_mensaje(
            texto, token=token, chat_id=chat_id, botones=botones or None
        )

    vencido = boton_vencido(dato, msg.get("date"))
    if vencido:
        # Se reescribe el mensaje viejo sin botones: así ya no se puede tocar.
        resultado = ("Es de otro día", vencido, "")
    else:
        try:
            resultado = atender_toque(
                dato, session_factory=session_factory, enviar=_mandar
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error atendiendo el toque %r", dato)
            resultado = (error_legible(exc), "", "")
    if resultado is None:
        # Un botón de una versión vieja del bot: antes, globito vacío y nada
        # (2026-10-10). Mejor decirlo.
        resultado = ("No conozco ese botón; es de una versión vieja. Usa /menu.", "", "")
    try:
        telegram_service.responder_toque(str(toque.get("id", "")), resultado[0] if resultado else "", token=token)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo responder el toque: %s", exc)
    if resultado and not resultado[1] and str(resultado[0]).startswith("Falló"):
        # El globito dura dos segundos y con la base caída era lo único que se
        # veía: parecía que el botón no hizo nada. Se deja también en el chat
        # (auditoría 2026-11-07, #27). El mensaje tocado no se toca: sus
        # botones siguen ahí para intentarlo otra vez.
        try:
            from pos_uniformes.services.telegram.telegram_formato import encabezado

            _mandar(encabezado("⚠️", "Botón sin hacer", datetime.now(), hora=True)
                    + f"\nEse botón no se pudo hacer.\n{resultado[0]}\n\nNo cambió nada; inténtalo otra vez en un rato.")
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo avisar del botón fallido: %s", exc)
    if resultado and resultado[1] and msg.get("message_id") is not None:
        tocado = int(msg["message_id"])
        try:
            from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza

            # Sin poder leer la lista no se sabe: se trata como el menú, que
            # así no se reescribe ni se borra (2026-11-20).
            es_el_menu = (limpieza.estado_o_none() is None
                          or tocado == limpieza.menu_fijado())
        except Exception:  # noqa: BLE001
            es_el_menu = False
        # «💵 Ya me pagaron» de un /mipago de ayer: la pregunta editada sobre
        # ese mensaje conservaba su fecha de ayer y su «Sí» nacía vencido
        # (revisión 2026-11-19). Va en un mensaje nuevo, con la fecha de hoy.
        nace_vencido = bool(_dia_de_otro_dia(msg.get("date"))) and _lleva_boton_de_dinero(resultado[2])
        if dato.startswith("cc:") and resultado[0] == "Corte hecho":
            _corte_hecho_en_un_mensaje(
                tocado, resultado[1], es_el_menu=es_el_menu, token=token, chat_id=chat_id
            )
            _mandar_foto_del_corte(resultado[1], token=token, chat_id=chat_id)
            return
        if es_el_menu or nace_vencido:
            # El menú fijado se queda siendo el menú. Si se reescribiera, al
            # primer toque el tablero de arriba se convertiría en una lista de
            # cortes y ya no habría de dónde salir (2026-10-08). Lo que se
            # abre desde él va a la pantalla de trabajo (2026-11-20): antes
            # cada toque dejaba un mensaje nuevo.
            try:
                mostrar_en_pantalla(
                    resultado[1], resultado[2] or "", token=token, chat_id=chat_id,
                    nueva=nace_vencido,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("No se pudo responder al menú: %s", exc)
            return
        try:
            telegram_service.editar_mensaje(
                tocado, resultado[1], token=token, chat_id=chat_id, botones=resultado[2]
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo actualizar la lista: %s", exc)


#: Encabezados de la propuesta del corte y de su recordatorio.
_ENCABEZADOS_DE_PROPUESTA = ("🧾 ¿HACEMOS EL CORTE?", "⏰ SIGUE PENDIENTE EL CORTE")


def _es_propuesta_del_corte(texto: str, botones: str = "") -> bool:
    return bool(botones) and "cc:" in str(botones) and str(texto or "").lstrip().startswith(
        _ENCABEZADOS_DE_PROPUESTA
    )


def _adoptar_propuesta(mid: int) -> None:
    try:
        from pos_uniformes.services.cortes import corte_propuesta_service as cps

        cps.adoptar_mensaje(mid)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo apuntar la propuesta del corte: %s", exc)


def _es_comando_de_corte(texto: str) -> bool:
    cmd = parsear(texto or "")
    return cmd is not None and cmd.nombre == "corte"


def _conservar_respuesta(texto: str, respuesta) -> bool:
    """¿La respuesta es el registro de un corte hecho? Solo eso se conserva;
    «No hay tanto en el cajón», «ya hay corte» o un error van a la pantalla."""
    return _es_comando_de_corte(texto) and isinstance(respuesta, CorteHecho)


def _mandar_corte_hecho(texto: str, botones: str = "", *, token: str, chat_id: str,
                        session_factory=None) -> None:
    """Manda el corte hecho y lo conserva. Si no sale, a la cola: un corte
    hecho nunca se queda sin aviso en el chat (2026-11-20)."""
    from pos_uniformes.services.telegram import telegram_service

    try:
        telegram_service.enviar_mensaje(
            texto, token=token, chat_id=chat_id, botones=botones or None, conservar=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo mandar el corte: %s", exc)
        if not telegram_service._ya_se_mando(exc):
            _encolar_aviso_del_corte(texto, session_factory=session_factory)


def _mandar_foto_del_corte(mensaje: str, *, token: str, chat_id: str) -> None:
    """Después del aviso, la foto del ticket (Daniel, 2026-12-31). Es un
    extra: si falla, el corte y su aviso ya quedaron."""
    try:
        from pos_uniformes.services.telegram import telegram_foto_corte_service as foto

        foto.mandar_aparte(mensaje, token=token, chat_id=chat_id)
    except Exception:  # noqa: BLE001
        logger.warning("No se pudo mandar la foto del corte", exc_info=True)


def _encolar_aviso_del_corte(texto: str, *, session_factory=None) -> bool:
    """Deja el aviso del corte en la cola de alertas; el bot lo manda cuando
    vuelva la red y, al mandarlo, quita la propuesta (2026-11-20)."""
    try:
        from pos_uniformes.services import alertas_service

        if session_factory is None:
            from pos_uniformes.database.connection import get_session as session_factory
        with session_factory() as session:
            if alertas_service.encolar(session, str(texto)):
                return True
    except Exception as exc:  # noqa: BLE001
        logger.error("Corte hecho sin aviso en el chat (tampoco se encoló): %s", exc)
        return False
    logger.error("Corte hecho sin aviso en el chat (no se pudo encolar).")
    return False


def _retirar_propuesta_del_corte(*, salvo: int = 0) -> None:
    """El corte ya se hizo: la propuesta de la tarde (con sus botones) sale
    del chat. Sin red se queda y la quita el barrido."""
    try:
        from pos_uniformes.services.cortes import corte_propuesta_service as cps

        cps.retirar_mensaje(salvo=salvo)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo quitar la propuesta del corte: %s", exc)


def _corte_hecho_en_un_mensaje(tocado: int, texto: str, *, es_el_menu: bool,
                               token: str, chat_id: str) -> None:
    """Un solo mensaje del corte (Daniel, 2026-11-20).

    - Se tocó la propuesta: ella misma se reescribe con «✅ corte hecho».
    - Se tocó otro mensaje (la pantalla, el menú): el corte sale en un
      mensaje nuevo que se conserva, el de los botones se quita (salvo el
      menú) y la propuesta, si estaba, también.
    """
    from pos_uniformes.services.cortes import corte_propuesta_service as cps
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    try:
        propuesta = cps.mensaje_de_hoy()
    except Exception:  # noqa: BLE001
        propuesta = 0
    if propuesta and tocado == propuesta:
        try:
            telegram_service.editar_mensaje(tocado, texto, token=token, chat_id=chat_id, botones="")
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo reescribir la propuesta del corte: %s", exc)
            if not telegram_service._ya_se_mando(exc):
                # Sin aviso en el chat: a la cola; al salir quita la propuesta.
                _encolar_aviso_del_corte(texto)
            return
        # Ya es el registro del corte, no la propuesta: un segundo corte no
        # debe borrarlo (2026-11-20).
        _retirar_propuesta_del_corte(salvo=tocado)
        return
    try:
        telegram_service.enviar_mensaje(texto, token=token, chat_id=chat_id, conservar=True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo mandar el corte: %s", exc)
        if not telegram_service._ya_se_mando(exc):
            # Sin red: al menos el mensaje tocado dice el resultado, y deja
            # de ser la pantalla (la siguiente consulta lo pisaba) y se
            # conserva. Si ni eso, a la cola (2026-11-20).
            mostrado = False
            if not es_el_menu:
                try:
                    telegram_service.editar_mensaje(tocado, texto, token=token, chat_id=chat_id, botones="")
                    mostrado = True
                except Exception:  # noqa: BLE001
                    logger.debug("Error ignorado en _corte_hecho_en_un_mensaje", exc_info=True)
            if not mostrado:
                _encolar_aviso_del_corte(texto)
                return
            try:
                if limpieza.pantalla()[0] == tocado:
                    limpieza.recordar_pantalla(0, "")
                limpieza.conservar(tocado)
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en _corte_hecho_en_un_mensaje", exc_info=True)
            # `salvo`: el tocado ya ES el registro del corte; si era una
            # propuesta vieja no se debe borrar (revisión 2026-11-20).
            _retirar_propuesta_del_corte(salvo=tocado)
            return
        # Tardó la respuesta pero el corte ya salió: se sigue como si nada.
    _retirar_propuesta_del_corte(salvo=tocado)
    if es_el_menu:
        return
    motivo = telegram_service.borrar_con_motivo(tocado, token=token, chat_id=chat_id)
    if motivo == "ok":
        limpieza.olvidar(tocado)
        if limpieza.pantalla()[0] == tocado:
            limpieza.recordar_pantalla(0, "")
    else:
        # No se pudo borrar: que al menos ya no tenga los botones del corte.
        try:
            telegram_service.editar_mensaje(
                tocado, "✅ Corte hecho (el detalle está abajo).", token=token, chat_id=chat_id, botones=""
            )
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _corte_hecho_en_un_mensaje", exc_info=True)


def asegurar_menu_fijado(*, session_factory, token: str, chat_id: str) -> int:
    """Deja un menú fijado arriba del chat. Devuelve su id (0 si no se pudo).

    La primera vez lo manda y lo fija; después solo lo reescribe, porque
    mandar uno nuevo cada arranque dejaría el chat lleno de menús viejos
    —justo lo que se quiere evitar— y además desfijaría el anterior.
    """
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_menu_service as menu
    from pos_uniformes.services.telegram import telegram_service

    try:
        with session_factory() as session:
            texto, botones = menu.menu_raiz(session)
    except Exception:  # noqa: BLE001 — sin base, el menú sin el día puesto
        texto, botones = menu.menu_raiz()

    estado = limpieza.estado_o_none()
    if estado is None:
        # No se pudo leer la lista: con «0» se mandaba un menú nuevo en cada
        # vuelta, fijado y sin apuntar (2026-11-20). Se espera a la próxima.
        logger.info("Menú fijado: no se pudo leer la lista; no se toca")
        return 0
    # Del MISMO estado leído: otra lectura que fallara daría 0 y saldría un
    # menú nuevo con el viejo fijado para siempre (revisión 2026-11-20).
    fijado = int(estado.get("menu_id") or 0)
    huerfano = 0
    if fijado:
        # Si no cambió una letra, no se toca. Telegram contesta «message is
        # not modified» con un error, y por ese camino el menú se daba por
        # perdido y se mandaba uno NUEVO: en una mañana tranquila el chat se
        # habría llenado de tableros, que es lo contrario de lo que se quiso.
        import hashlib

        huella = hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]
        if huella == str(estado.get("menu_huella") or ""):
            limpieza.anotar_menu_refrescado()
            return fijado
        try:
            telegram_service.editar_mensaje(
                fijado, texto, token=token, chat_id=chat_id, botones=botones
            )
            limpieza.anotar_menu_refrescado()
            limpieza.anotar_huella_del_menu(texto)
            return fijado
        except Exception as exc:  # noqa: BLE001
            if telegram_service.es_limite_de_velocidad(exc):
                # 429: el menú sigue bien; mandar otro borraba el bueno (2026-11-20).
                logger.info("Menú fijado: Telegram pidió esperar (%s)", exc)
                return fijado
            if not telegram_service.es_respuesta_de_telegram(exc):
                # Sin red (o se tardó la respuesta): NO se manda otro. Antes
                # se mandaba uno nuevo y el viejo se quedaba fijado para
                # siempre (2026-11-20). Se reintenta en el siguiente refresco.
                logger.info("Menú fijado: sin red para reescribirlo (%s)", exc)
                return fijado
            if "not modified" in str(exc):
                limpieza.anotar_menu_refrescado()
                limpieza.anotar_huella_del_menu(texto)
                return fijado
            # Lo borró a mano, o es de hace mucho: se manda uno nuevo y el
            # viejo se retira (antes se quedaba huérfano y fijado).
            logger.info("El menú fijado ya no se puede reescribir (%s)", exc)
            huerfano = fijado

    try:
        respuesta = telegram_service._llamar(token, "sendMessage", {
            "chat_id": chat_id, "text": texto, "reply_markup": botones,
            "disable_web_page_preview": "true",
        })
        mid = int((respuesta.get("result") or {}).get("message_id") or 0)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo mandar el menú: %s", exc)
        return 0
    if mid:
        if not limpieza.recordar_menu(mid):
            # No quedó apuntado: se quita antes de fijarlo, o se quedaría
            # fijado para siempre sin que nadie lo retire (2026-11-20).
            telegram_service.borrar_con_motivo(mid, token=token, chat_id=chat_id)
            return 0
        # Quedó abajo de la pantalla de trabajo: ya no se ve al editarla.
        limpieza.tapar_pantalla(mid)
        limpieza.anotar_menu_refrescado()
        limpieza.anotar_huella_del_menu(texto)
        telegram_service.fijar_mensaje(mid, token=token, chat_id=chat_id)
        if huerfano and huerfano != mid:
            _retirar_menu_viejo(huerfano, token=token, chat_id=chat_id)
    return mid


def refrescar_menu_si_toca(*, session_factory, token: str, chat_id: str) -> bool:
    """Reescribe la cabecera del menú fijado cada tantos minutos.

    El menú se escribía SOLO al arrancar el bot, y su cabecera lleva las
    cifras del día: se quedaba diciendo «todavía no se registra ninguna venta»
    a media tarde. Un tablero fijado que miente es peor que no tenerlo
    (Daniel, 2026-10-08, viéndolo en su propia pantalla).
    """
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza

    if not limpieza.menu_fijado() or not limpieza.toca_refrescar_menu():
        return False
    asegurar_menu_fijado(session_factory=session_factory, token=token, chat_id=chat_id)
    return True


def limpiar_si_toca(*, session_factory, token: str, chat_id: str, ahora=None) -> int:
    """Barre lo que ya cumplió su tiempo (en CADA vuelta) y, una vez al día
    desde la apertura, deja un menú nuevo fijado (Daniel, 2026-10-15 y
    2026-11-20: «todavía no se limpia solo»).

    El menú nuevo se manda ANTES de quitar el viejo: nunca se queda el chat
    sin menú. Sin red, el menú de ayer se queda y se reintenta en la siguiente
    vuelta (antes el día se daba por limpio igual)."""
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    borrados = limpieza.barrer(
        borrar=lambda mid: telegram_service.borrar_con_motivo(mid, token=token, chat_id=chat_id),
        ahora=ahora,
    )
    # Sin poder leer la lista no se decide nada: con la lista vacía «tocaba»
    # y el menú viejo salía 0 (nunca se retiraba; 2026-11-20).
    estado = limpieza.estado_o_none()
    if estado is None or not limpieza.toca_limpiar(ahora):
        return borrados
    viejo = int(estado.get("menu_id") or 0)
    if not limpieza.recordar_menu(0):         # que asegurar_menu_fijado mande uno nuevo
        return borrados
    nuevo = asegurar_menu_fijado(session_factory=session_factory, token=token, chat_id=chat_id)
    if not nuevo:
        limpieza.recordar_menu(viejo)         # sin red: se queda el de ayer
        return borrados
    limpieza.marcar_limpieza_de_hoy(ahora)
    if viejo and viejo != nuevo:
        _retirar_menu_viejo(viejo, token=token, chat_id=chat_id)
    return borrados


def _retirar_menu_viejo(viejo: int, *, token: str, chat_id: str) -> None:
    """Quita un menú que ya no es el fijado: se borra; si Telegram ya no deja,
    se desfija; si no hubo red, se apunta para el barrido."""
    from pos_uniformes.services.telegram import telegram_limpieza_service as limpieza
    from pos_uniformes.services.telegram import telegram_service

    motivo = telegram_service.borrar_con_motivo(viejo, token=token, chat_id=chat_id)
    if motivo == "ok":
        return
    if motivo == "no":
        telegram_service.desfijar_mensaje(viejo, token=token, chat_id=chat_id)
        return
    telegram_service.desfijar_mensaje(viejo, token=token, chat_id=chat_id)
    limpieza.anotar(viejo)
