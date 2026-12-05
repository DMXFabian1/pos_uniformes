"""La vitrina del kiosko desde Telegram: publicidad para las clientas.

Dany, 5 dic 2026: «me gustaría una implementación [como los avisos] pero que
sea para mostrar publicidad en el kiosko». Le gustó el «modo vitrina»:
imágenes que él sube y que rotan cuando nadie usa el kiosko; al tocar, solo
se quitan. `/cartel` era el principio de esa idea, así que `/cartel` y
`/vitrina` son lo mismo desde hoy.

Lo que la hace distinta de un aviso (`telegram_avisos_service`):

- **No vence a las 12 h.** Una promo dura lo que dure la promo: hasta que se
  quite, o hasta la fecha que se diga (`hasta 24dic`).
- **Puede empezar otro día** (`desde 2ene`): se sube hoy y sale sola.
- **Nunca pide «Enterada»** ni interrumpe: es para las clientas, no un recado.
- **Tiene su propia lista** (`/vitrina` a secas), separada de `/avisos`, y su
  «Quitar todos» no toca los avisos (ni al revés).

Cómo se usa:

- Una foto con pie `/vitrina Suéteres Navidad` → a la vitrina. El texto es
  el nombre con el que se reconoce en la lista; a la clienta solo le sale la
  imagen.
- Al principio del texto valen, en cualquier orden:
  `hasta 24dic`, `desde 2ene` (o `del 2ene al 20ene`), `7d` (dura 7 días),
  `@principal` (solo esa pantalla) y `10s` (segundos en pantalla; 8 si no
  se dice).
- `cada año del 1feb al 14feb San Valentín` → sale sola todos los años en
  esas fechas (las imágenes de temporada que mandó Dany el 5 dic 2026).
- `relleno Siempre contigo` → la imagen para los huecos: sale solo cuando
  no hay ninguna otra al aire.
- `/vitrina` sin nada → la lista: al aire, programadas y vencidas, con
  botones para quitarlas, darles más días o quitarles la fecha.

Este módulo es solo texto y botones; lo guarda `anuncio_service` con
`tipo="vitrina"`.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

from pos_uniformes.services.telegram.telegram_formato import encabezado

import logging
logger = logging.getLogger(__name__)

#: Prefijo de los botones de la vitrina (máx. 64 bytes por regla de Telegram).
PREFIJO = "vi:"

#: Segundos que se ve cada imagen si no se dice otra cosa (igual que la
#: cartelera de siempre).
SEGUNDOS_DEFAULT = 8

#: Lo que puede durar una imagen en pantalla. Menos de 3 s no se alcanza a
#: ver; más de un minuto deja de ser rotación.
SEGUNDOS_MIN, SEGUNDOS_MAX = 3, 60

#: La tienda está en San Felipe, Gto. «hasta el 24» es hasta que acaba el 24
#: allá, no en UTC.
ZONA_TIENDA = "America/Mexico_City"

#: Una fecha sin año que cayó hace más de esto se lee como del año que entra
#: («desde 2ene» dicho en diciembre). Si cayó hace menos, es de este año.
_DIAS_ATRAS_MISMO_ANIO = 180

_MESES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
_MESES_CORTOS = {v: k for k, v in _MESES.items() if k != "set"}

_FECHA_CON_MES = re.compile(r"^(\d{1,2})\s*(?:-|/|de)?\s*([a-záéíóúñ]+)\.?$", re.IGNORECASE)
_FECHA_NUMERICA = re.compile(r"^(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?$")
_SEGUNDOS = re.compile(r"^(\d{1,3})\s*(s|seg|segs|segundos?)$", re.IGNORECASE)


def _zona():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(ZONA_TIENDA)
    except Exception:  # noqa: BLE001 — sin base de zonas: la hora de la PC
        return datetime.now().astimezone().tzinfo


def _ahora(ahora: datetime | None = None) -> datetime:
    momento = ahora or datetime.now(timezone.utc)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(_zona())


# ── Leer fechas ──────────────────────────────────────────────────────────────


def _mes(palabra: str) -> int | None:
    palabra = palabra.strip().lower().rstrip(".")
    if len(palabra) < 3 or not palabra.isalpha():
        return None
    mes = _MESES.get(palabra[:3])
    if mes is None:
        return None
    # «dic» y «diciembre» sí; «dicho» no.
    completos = {
        1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio",
        7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre",
        12: "diciembre",
    }
    if palabra == "set" or completos[mes].startswith(palabra):
        return mes
    return None


def _con_anio(dia: int, mes: int, anio: int | None, hoy: date) -> date | None:
    try:
        if anio is not None:
            return date(anio if anio >= 100 else 2000 + anio, mes, dia)
        fecha = date(hoy.year, mes, dia)
    except ValueError:
        return None
    if fecha < hoy - timedelta(days=_DIAS_ATRAS_MISMO_ANIO):
        try:
            fecha = date(hoy.year + 1, mes, dia)
        except ValueError:
            return None
    return fecha


def leer_fecha(texto: str, hoy: date) -> date | None:
    """«24dic», «24 dic», «24 de diciembre», «24/12», «24/12/2026», «hoy»,
    «mañana». None si no es una fecha."""
    t = (texto or "").strip().lower()
    if t == "hoy":
        return hoy
    if t in ("mañana", "manana"):
        return hoy + timedelta(days=1)
    m = _FECHA_NUMERICA.match(t)
    if m:
        anio = int(m.group(3)) if m.group(3) else None
        return _con_anio(int(m.group(1)), int(m.group(2)), anio, hoy)
    m = _FECHA_CON_MES.match(t)
    if m:
        mes = _mes(m.group(2))
        if mes is None:
            return None
        return _con_anio(int(m.group(1)), mes, None, hoy)
    return None


def _tomar_fecha(palabras: list[str], hoy: date) -> tuple[date | None, int]:
    """La fecha al principio de `palabras` y cuántas palabras ocupó (1 a 3)."""
    for n in (3, 2, 1):
        if len(palabras) < n:
            continue
        fecha = leer_fecha(" ".join(palabras[:n]), hoy)
        if fecha is not None:
            return fecha, n
    return None, 0


def fecha_corta(fecha: date) -> str:
    return f"{fecha.day} {_MESES_CORTOS[fecha.month]}"


# ── Mandar ───────────────────────────────────────────────────────────────────


AYUDA_CORTA = (
    "🪟 CÓMO PONER ALGO EN LA VITRINA\n"
    "La vitrina es la publicidad que ven las clientas cuando nadie usa el "
    "kiosko. Mándame la foto con este pie:\n\n"
    "/vitrina Suéteres Navidad — se queda hasta que la quites\n"
    "/vitrina hasta 24dic Suéteres — se quita sola al acabar el 24\n"
    "/vitrina desde 2ene hasta 20ene Regreso a clases — sale sola el 2\n"
    "/vitrina @principal 10s Mochilas — solo en esa pantalla, 10 segundos\n"
    "/vitrina cada año del 1feb al 14feb San Valentín — sale sola todos los años\n"
    "/vitrina relleno Siempre contigo — sale cuando no hay otra al aire\n\n"
    "El texto es el nombre para reconocerla aquí; a la clienta solo le sale "
    "la imagen. /cartel hace lo mismo.\n"
    "Para ver lo que hay: /vitrina"
)


class _Pedido:
    """Lo que se leyó del principio del texto."""

    def __init__(self) -> None:
        self.resto = ""
        self.desde: date | None = None
        self.hasta: date | None = None
        self.horas: float | None = None
        self.segundos = SEGUNDOS_DEFAULT
        self.pantalla: dict | None = None
        self.cada_anio = False
        self.relleno = False
        self.quejas: list[str] = []


def _leer_prefijos(session, crudo: str, *, hoy: date, hay_imagen: bool) -> _Pedido:
    """Come `hasta X`, `desde X`, `7d`, `@pantalla` y `10s` del principio.

    Solo del principio, como en `/aviso`: «Hasta agotar existencias» en el
    nombre no debe leerse como fecha. Un plazo o una fecha solos valen si hay
    foto: «/vitrina 7d» sin foto es una vitrina que dice «7d».
    """
    from pos_uniformes.services.telegram import telegram_avisos_service as av

    pedido = _Pedido()
    palabras = crudo.split()
    while palabras:
        primera = palabras[0]
        clave = primera.lower()
        if clave in ("relleno", "huecos") and (len(palabras) > 1 or hay_imagen):
            pedido.relleno = True
            palabras = palabras[1:]
            continue
        if clave in ("anual", "cadaaño", "cadaanio") or (
            clave == "cada" and len(palabras) > 1
            and palabras[1].lower() in ("año", "anio", "ano")
        ):
            pedido.cada_anio = True
            palabras = palabras[1:] if clave != "cada" else palabras[2:]
            continue
        if clave in ("hasta", "desde", "del", "al") and len(palabras) > 1:
            clave = {"del": "desde", "al": "hasta"}.get(clave, clave)
            fecha, usadas = _tomar_fecha(palabras[1:], hoy)
            quedan = palabras[1 + usadas:]
            if fecha is not None and (quedan or hay_imagen):
                if clave == "hasta":
                    pedido.hasta = fecha
                else:
                    pedido.desde = fecha
                palabras = quedan
                continue
            break
        if primera.startswith("@") and len(primera) > 1:
            encontrada = av.buscar_pantalla(session, primera[1:])
            if encontrada is None:
                pedido.quejas.append(
                    f"No encontré la pantalla «{primera}», así que va a todas."
                )
            else:
                pedido.pantalla = encontrada
            palabras = palabras[1:]
            continue
        m = _SEGUNDOS.match(primera)
        if m and (len(palabras) > 1 or hay_imagen):
            pedidos = int(m.group(1))
            pedido.segundos = max(SEGUNDOS_MIN, min(SEGUNDOS_MAX, pedidos))
            if pedido.segundos != pedidos:
                pedido.quejas.append(
                    f"La dejé en {pedido.segundos} s (va de {SEGUNDOS_MIN} a {SEGUNDOS_MAX})."
                )
            palabras = palabras[1:]
            continue
        plazo = av.leer_plazo(primera)
        if plazo is not None and (len(palabras) > 1 or hay_imagen):
            pedido.horas = plazo
            palabras = palabras[1:]
            continue
        break
    pedido.resto = " ".join(palabras)
    return pedido


def _inicio_del_dia(fecha: date) -> datetime:
    return datetime.combine(fecha, time(0, 0), tzinfo=_zona())


def _fin_del_dia(fecha: date) -> datetime:
    return datetime.combine(fecha, time(23, 59, 59), tzinfo=_zona())


def describir_fechas(desde: datetime | None, hasta: datetime | None,
                     ahora: datetime | None = None, *, cada_anio: bool = False,
                     relleno: bool = False) -> str:
    """«Del 5 dic al 24 dic», «Desde 2 ene, sin fecha de fin», «Hasta que la quites»,
    «Cada año, del 1 feb al 14 feb»."""
    from pos_uniformes.services.avisos.anuncio_service import _aware

    local = _ahora(ahora)
    # Lo que vuelve de SQLite llega sin zona: es UTC (`_aware`), no la hora de la PC.
    d = _aware(desde).astimezone(_zona()) if desde is not None else None
    h = _aware(hasta).astimezone(_zona()) if hasta is not None else None
    if relleno:
        return "Para los huecos: sale cuando no hay otra al aire"
    if cada_anio and d is not None and h is not None:
        return f"Cada año, del {fecha_corta(d.date())} al {fecha_corta(h.date())}"
    if d is not None and d > local:
        if h is not None:
            return f"Del {fecha_corta(d.date())} al {fecha_corta(h.date())}"
        return f"Desde el {fecha_corta(d.date())}, sin fecha de fin"
    if h is not None:
        if h <= local:
            return f"Terminó el {fecha_corta(h.date())}"
        return f"Hasta el {fecha_corta(h.date())}"
    return "Hasta que la quites"


def mandar(
    session,
    argumento: str,
    *,
    quien: str = "telegram",
    imagen: bytes | None = None,
    imagen_mime: str | None = None,
    ahora: datetime | None = None,
) -> str:
    """`/vitrina [hasta X] [desde X] [@pantalla] [10s] nombre` → la pone. Hace commit.

    Devuelve lo que se contesta en el chat. Si las fechas no cuadran no se
    pone nada y se dice por qué: más vale preguntar que poner una promo que
    nunca sale.
    """

    crudo = (argumento or "").strip()
    if not crudo and imagen is None:
        return AYUDA_CORTA

    local = _ahora(ahora)
    pedido = _leer_prefijos(session, crudo, hoy=local.date(), hay_imagen=imagen is not None)
    if not pedido.resto and imagen is None:
        return AYUDA_CORTA

    if pedido.relleno:
        # Para los huecos: sin fechas, sale cuando no hay otra al aire.
        return _poner(session, pedido, quien=quien, imagen=imagen, imagen_mime=imagen_mime,
                      local=local, desde=None, hasta=None, relleno=True)

    if pedido.cada_anio:
        return _mandar_cada_anio(session, pedido, quien=quien, imagen=imagen,
                                 imagen_mime=imagen_mime, local=local)

    desde = _inicio_del_dia(pedido.desde) if pedido.desde is not None else None
    if desde is not None and desde <= local:
        desde = None  # ya empezó: sale desde ya
    if pedido.hasta is not None:
        hasta = _fin_del_dia(pedido.hasta)
    elif pedido.horas is not None:
        hasta = (desde or local) + timedelta(hours=pedido.horas)
    else:
        hasta = None

    if hasta is not None and hasta <= local:
        return (
            f"No la puse: el {fecha_corta(hasta.date())} ya pasó. "
            "¿Querías otra fecha? Ejemplo: /vitrina hasta 24dic Suéteres"
        )
    if desde is not None and hasta is not None and hasta <= desde:
        return (
            f"No la puse: termina ({fecha_corta(hasta.date())}) antes de empezar "
            f"({fecha_corta(desde.date())})."
        )

    return _poner(session, pedido, quien=quien, imagen=imagen, imagen_mime=imagen_mime,
                  local=local, desde=desde, hasta=hasta)


def _mandar_cada_anio(session, pedido: _Pedido, *, quien, imagen, imagen_mime, local) -> str:
    """`cada año del 1feb al 14feb …`: necesita las dos fechas; el año no cuenta."""
    if pedido.desde is None or pedido.hasta is None:
        return (
            "No la puse: para que salga cada año dime cuándo empieza y cuándo "
            "termina. Ejemplo: /vitrina cada año del 1feb al 14feb San Valentín"
        )
    desde = _inicio_del_dia(pedido.desde)
    fin = pedido.hasta
    # El año solo sirve para guardar las fechas: si el fin cae antes que el
    # inicio, la temporada cruza el año (26 dic a 3 ene).
    try:
        fin = fin.replace(year=desde.year + (1 if (fin.month, fin.day) < (desde.month, desde.day) else 0))
    except ValueError:
        fin = fin.replace(year=desde.year + 1, day=28)
    return _poner(session, pedido, quien=quien, imagen=imagen, imagen_mime=imagen_mime,
                  local=local, desde=desde, hasta=_fin_del_dia(fin), cada_anio=True)


def _poner(session, pedido: _Pedido, *, quien, imagen, imagen_mime, local,
           desde: datetime | None, hasta: datetime | None, cada_anio: bool = False,
           relleno: bool = False) -> str:
    """Crea la imagen de vitrina y arma lo que se contesta. Hace commit."""
    from pos_uniformes.services.avisos import anuncio_service as asvc
    from pos_uniformes.services.telegram import telegram_avisos_service as av

    titulo, mensaje = av.partir_texto(pedido.resto)
    anuncio = asvc.crear_anuncio(
        session,
        titulo=titulo,
        mensaje=mensaje,
        imagen=imagen,
        imagen_mime=imagen_mime,
        destinos=[pedido.pantalla["identificador"]] if pedido.pantalla else None,
        duracion_seg=pedido.segundos,
        prioridad=0,
        expira_en=hasta.astimezone(timezone.utc) if hasta else None,
        visible_desde=desde.astimezone(timezone.utc) if desde else None,
        pide_acuse=False,
        tipo=asvc.TIPO_VITRINA,
        cada_anio=cada_anio,
        relleno=relleno,
        creado_por=(quien or "telegram")[:60],
    )
    session.commit()

    if pedido.pantalla:
        donde = f"En {pedido.pantalla['nombre']}"
        if not pedido.pantalla["online"]:
            donde += " (está apagada: la verá al encender)"
    else:
        donde = "En todos los kioskos"
    nombre = (titulo or mensaje or "").strip()
    if cada_anio:
        que = ("Puesta en la vitrina" if asvc.en_temporada(anuncio, local)
               else "Programada en la vitrina")
    else:
        que = "Programada en la vitrina" if desde is not None else "Puesta en la vitrina"
    lineas = [f"«{nombre}»" if nombre else "(sin nombre, solo la imagen)"]
    if imagen is None:
        lineas.append("(sin foto: sale el texto en grande)")
    lineas.append("")
    lineas.append(describir_fechas(anuncio.visible_desde, anuncio.expira_en, ahora=local,
                                   cada_anio=cada_anio, relleno=relleno)
                  + f" · {anuncio.duracion_seg} s en pantalla.")
    lineas.append("Sale cuando nadie usa el kiosko; al tocar la pantalla se quita.")
    lineas.append("Para verla, quitarla o darle más días: /vitrina")
    if pedido.quejas:
        lineas.append("")
        lineas.extend(pedido.quejas)
    return (
        encabezado("🪟", que, local, hora=True)
        + "\n" + donde + "\n\n" + "\n".join(lineas)
    )


def mandar_foto(
    session,
    *,
    file_id: str,
    pie: str = "",
    quien: str = "telegram",
    token: str | None = None,
) -> str:
    """Una foto con pie `/vitrina …` → a la vitrina. Hace commit.

    Si la bajada o la imagen fallan se dice por qué y no se crea nada: un
    cuadro negro en la vitrina es peor que nada.
    """
    from pos_uniformes.services.avisos.anuncio_image_service import preparar_imagen
    from pos_uniformes.services.telegram.telegram_service import bajar_archivo

    try:
        crudos = bajar_archivo(file_id, token=token)
    except Exception as exc:  # noqa: BLE001
        return f"No pude bajar la foto de Telegram: {exc}"
    try:
        datos, mime = preparar_imagen(crudos)
    except Exception as exc:  # noqa: BLE001
        return f"No pude usar esa imagen: {exc}"
    return mandar(session, pie, quien=quien, imagen=datos, imagen_mime=mime)


# ── Ver, quitar y alargar ────────────────────────────────────────────────────


def _etiqueta(anuncio) -> str:
    texto = (anuncio.titulo or anuncio.mensaje or "").strip().replace("\n", " ")
    if not texto:
        return f"Imagen {anuncio.id}"
    return texto if len(texto) <= 40 else texto[:39] + "…"


def _renglon(anuncio, nombres: dict[str, str], ahora: datetime | None = None) -> list[str]:
    detalle = [describir_fechas(anuncio.visible_desde, anuncio.expira_en, ahora=ahora,
                                cada_anio=bool(anuncio.cada_anio),
                                relleno=bool(anuncio.relleno)),
               f"{anuncio.duracion_seg} s"]
    if anuncio.destinos:
        detalle.append("solo " + ", ".join(nombres.get(d, d) for d in anuncio.destinos))
    if anuncio.imagen is None:
        detalle.append("sin foto")
    return [f"«{_etiqueta(anuncio)}»", "   " + " · ".join(detalle)]


_TITULOS = (
    ("al_aire", "🟢 Al aire"),
    ("programadas", "🕒 Programadas"),
    ("vencidas", "⚪ Vencidas (ya no salen)"),
    ("relleno", "🔁 Para los huecos (salen cuando no hay otra)"),
)


def resumen(session, ahora: datetime | None = None) -> str:
    """Lo que hay en la vitrina, por estado."""
    from pos_uniformes.services.avisos import anuncio_service as asvc
    from pos_uniformes.services.telegram import telegram_avisos_service as av

    montones = asvc.vitrina_por_estado(session, ahora=ahora)
    if not any(montones.values()):
        return "\n".join([encabezado("🪟", "Vitrina"), "La vitrina está vacía.", "",
                          AYUDA_CORTA.split("\n", 1)[1]])
    nombres = {p["identificador"]: p["nombre"] for p in av.pantallas(session)}
    lineas = [encabezado("🪟", "Vitrina")]
    for clave, titulo in _TITULOS:
        if not montones[clave]:
            continue
        lineas.append("")
        lineas.append(f"{titulo} ({len(montones[clave])})")
        for a in montones[clave]:
            lineas.extend(_renglon(a, nombres, ahora))
    lineas.append("")
    lineas.append("Toca una para quitarla o cambiarle la fecha.")
    return "\n".join(lineas)


def detalle(session, anuncio_id: int, ahora: datetime | None = None
            ) -> tuple[str, list[list[tuple[str, str]]]]:
    """(texto, filas de botones) de UNA imagen de la vitrina."""
    from pos_uniformes.services.avisos import anuncio_service as asvc
    from pos_uniformes.services.telegram import telegram_avisos_service as av

    anuncio = asvc.obtener(session, int(anuncio_id))
    if anuncio is None or not asvc.es_vitrina(anuncio):
        return "Esa imagen ya no existe.", []
    nombres = {p["identificador"]: p["nombre"] for p in av.pantallas(session)}
    texto = encabezado("🪟", "Vitrina") + "\n" + "\n".join(_renglon(anuncio, nombres, ahora))
    if not anuncio.activo:
        return texto + "\n\n(ya la quitaste)", []
    filas: list[list[tuple[str, str]]] = [[("🗑 Quitarla", f"{PREFIJO}quitar:{anuncio.id}")]]
    if anuncio.cada_anio or anuncio.relleno:
        # Sus fechas son la temporada de cada año: «+7 días» o «que salga ya»
        # la descompondrían para siempre. Para cambiarlas, se vuelve a subir.
        return texto, filas
    if anuncio.expira_en is not None:
        filas.append([
            ("📅 +7 días", f"{PREFIJO}mas:{anuncio.id}:7"),
            ("♾ Sin fecha de fin", f"{PREFIJO}sinfin:{anuncio.id}"),
        ])
    desde = asvc._aware(anuncio.visible_desde)
    if desde is not None and desde > _ahora(ahora):
        filas.append([("▶️ Que salga ya", f"{PREFIJO}ya:{anuncio.id}")])
    return texto, filas


def texto_y_botones(session, ahora: datetime | None = None) -> tuple[str, str]:
    """(texto, botones) de `/vitrina` a secas."""
    from pos_uniformes.services.avisos import anuncio_service as asvc
    from pos_uniformes.services.telegram import telegram_service

    montones = asvc.vitrina_por_estado(session, ahora=ahora)
    filas = []
    for clave, _ in _TITULOS:
        icono = {"al_aire": "🟢", "programadas": "🕒", "vencidas": "⚪", "relleno": "🔁"}[clave]
        filas.extend([(f"{icono} {_etiqueta(a)}", f"{PREFIJO}ver:{a.id}")] for a in montones[clave])
    if montones["vencidas"]:
        filas.append([("🧹 Quitar las vencidas", f"{PREFIJO}limpiar")])
    filas.append([("‹ Menú", "m:raiz")])
    return resumen(session, ahora=ahora), telegram_service.teclado(filas)


def es_de_vitrina(dato: str) -> bool:
    return str(dato or "").startswith(PREFIJO)


def _con_volver(filas: list[list[tuple[str, str]]]) -> str:
    from pos_uniformes.services.telegram import telegram_service

    return telegram_service.teclado(filas + [[("‹ Vitrina", f"{PREFIJO}lista")]])


def atender(dato: str, *, session_factory, ahora: datetime | None = None) -> tuple[str, str, str]:
    """Un botón de la vitrina: (aviso corto, texto nuevo, botones nuevos)."""
    from pos_uniformes.services.avisos import anuncio_service as asvc

    partes = str(dato or "")[len(PREFIJO):].split(":")
    nombre = partes[0] if partes else ""

    def _id() -> int | None:
        try:
            return int(partes[1])
        except (IndexError, ValueError):
            return None

    def _de_vitrina(session, anuncio_id) -> bool:
        anuncio = asvc.obtener(session, anuncio_id)
        return anuncio is not None and asvc.es_vitrina(anuncio)

    def _lista(session, corto: str) -> tuple[str, str, str]:
        texto, botones = texto_y_botones(session, ahora=ahora)
        return corto, texto, botones

    if nombre in ("ver", "quitar", "mas", "sinfin", "ya"):
        anuncio_id = _id()
        if anuncio_id is None:
            return "No conozco ese botón", "", ""
        with session_factory() as session:
            # Un botón viejo de vitrina nunca debe tocar un aviso.
            if not _de_vitrina(session, anuncio_id):
                return _lista(session, "Esa imagen ya no existe")
            if nombre == "ver":
                texto, filas = detalle(session, anuncio_id, ahora=ahora)
                return "", texto, _con_volver(filas)
            if nombre == "quitar":
                asvc.desactivar(session, anuncio_id)
                session.commit()
                return _lista(session, "Quitada")
            if nombre == "mas":
                try:
                    dias = float(partes[2])
                except (IndexError, ValueError):
                    dias = 7.0
                anuncio = asvc.obtener(session, anuncio_id)
                base = asvc._aware(anuncio.expira_en)
                momento = _ahora(ahora)
                if base is None or base < momento:
                    base = _fin_del_dia(momento.date())
                nuevo_fin = _fin_del_dia(base.astimezone(_zona()).date() + timedelta(days=dias))
                asvc.cambiar_fechas(session, anuncio_id,
                                    expira_en=nuevo_fin.astimezone(timezone.utc))
                session.commit()
                corto = f"Hasta el {fecha_corta(nuevo_fin.date())}"
            elif nombre == "sinfin":
                asvc.cambiar_fechas(session, anuncio_id, expira_en=None)
                session.commit()
                corto = "Hasta que la quites"
            else:  # "ya"
                asvc.cambiar_fechas(session, anuncio_id, visible_desde=None)
                session.commit()
                corto = "Ya está al aire"
            texto, filas = detalle(session, anuncio_id, ahora=ahora)
        return corto, texto, _con_volver(filas)

    if nombre == "limpiar":
        with session_factory() as session:
            vencidas = asvc.vitrina_por_estado(session, ahora=ahora)["vencidas"]
            for a in vencidas:
                asvc.desactivar(session, a.id)
            session.commit()
            n = len(vencidas)
            return _lista(session, f"Se quitaron {n}" if n != 1 else "Se quitó 1")

    # "vi:" pelón o "vi:lista": la lista.
    with session_factory() as session:
        return _lista(session, "")
