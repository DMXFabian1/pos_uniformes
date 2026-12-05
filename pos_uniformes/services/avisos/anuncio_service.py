"""Servicio de anuncios/cartelera que se difunden a los satélites.

A diferencia de la cola de trabajos (una máquina reclama y consume cada
trabajo), un anuncio es *broadcast*: todos los satélites leen los que están
`activo=True` y los muestran. Se crea desde el menú admin del propio satélite y
se replica al resto por la DB central; el trigger `anuncio_notify` avisa por
LISTEN/NOTIFY para que la cartelera se refresque al instante.

Convención del repo: estas funciones mutan la Session pero NO hacen commit; el
llamador controla la transacción. Solo se hace flush donde se necesita el id.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pos_uniformes.database.models import Anuncio, AnuncioVisto

import logging
logger = logging.getLogger(__name__)

# Tope defensivo del tamaño de imagen embebida (ya reducida antes de llegar aquí).
MAX_IMAGEN_BYTES = 4 * 1024 * 1024  # 4 MB

#: Recado para las empleadas: lo de siempre (`/aviso`, el menú admin).
TIPO_AVISO = "aviso"
#: Publicidad para las clientas: rota cuando nadie usa el kiosko (`/vitrina`,
#: Dany 5 dic 2026). No pide «Enterada» y no sale en `/avisos`.
TIPO_VITRINA = "vitrina"
TIPOS = (TIPO_AVISO, TIPO_VITRINA)


def _limpiar(texto: str | None) -> str | None:
    """Normaliza texto: recorta espacios y trata el vacío como None."""
    if texto is None:
        return None
    t = texto.strip()
    return t or None


def _normalizar_destinos(destinos) -> list[str] | None:
    """Lista de identificadores destino, o None si va a TODOS.

    Acepta lista/tupla/set; recorta vacíos y duplica-nada. Lista vacía → None.
    """
    if not destinos:
        return None
    limpios = [str(d).strip() for d in destinos if str(d).strip()]
    # Quita duplicados conservando orden.
    vistos: list[str] = []
    for d in limpios:
        if d not in vistos:
            vistos.append(d)
    return vistos or None


def _aware(momento: datetime | None) -> datetime | None:
    """Normaliza a UTC: SQLite devuelve naive y comparar mezclado reventaría."""
    if momento is None:
        return None
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento


def vence_en(horas: float) -> datetime:
    """Momento de vencimiento a N horas de ahora, para quien crea el anuncio."""
    return datetime.now(timezone.utc) + timedelta(hours=horas)


#: Las fechas de «cada año» se leen en la hora de la tienda (San Felipe, Gto.):
#: «del 1 al 14 de febrero» es allá, no en UTC.
ZONA_TIENDA = "America/Mexico_City"


def _zona_tienda():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(ZONA_TIENDA)
    except Exception:  # noqa: BLE001 — sin base de zonas: la hora de la PC
        return datetime.now().astimezone().tzinfo


def _dia_mes(momento: datetime) -> tuple[int, int]:
    local = _aware(momento).astimezone(_zona_tienda())
    return (local.month, local.day)


def en_temporada(anuncio: Anuncio, ahora: datetime | None = None) -> bool:
    """¿Hoy cae dentro de la temporada de un anuncio «cada año»?

    Cuenta solo día y mes de `visible_desde` y `expira_en`, en la hora de la
    tienda, con los dos días incluidos. Si la temporada cruza el año (26 dic a
    3 ene) también vale.
    """
    desde, hasta = anuncio.visible_desde, anuncio.expira_en
    if desde is None or hasta is None:
        return False
    hoy = _dia_mes(_aware(ahora) or datetime.now(timezone.utc))
    ini, fin = _dia_mes(desde), _dia_mes(hasta)
    if ini <= fin:
        return ini <= hoy <= fin
    return hoy >= ini or hoy <= fin


def proximo_inicio(anuncio: Anuncio, ahora: datetime | None = None) -> datetime | None:
    """Cuándo vuelve a empezar un anuncio «cada año» (hora de la tienda)."""
    if anuncio.visible_desde is None:
        return None
    local = (_aware(ahora) or datetime.now(timezone.utc)).astimezone(_zona_tienda())
    mes, dia = _dia_mes(anuncio.visible_desde)
    for anio in (local.year, local.year + 1):
        try:
            inicio = datetime(anio, mes, dia, tzinfo=_zona_tienda())
        except ValueError:  # 29 de febrero en un año que no lo tiene
            inicio = datetime(anio, mes, 28, tzinfo=_zona_tienda())
        if inicio.date() > local.date():
            return inicio
    return None


def vigente(anuncio: Anuncio, ahora: datetime | None = None) -> bool:
    """¿Toca mostrarlo ahora? Sin `expira_en` vive hasta que se quite, y sin
    `visible_desde` se ve desde ya.

    La vigencia se resuelve en Python, no en SQL, para que valga igual con el
    SQLite de los tests y con Postgres, y porque los anuncios activos son
    siempre un puño.
    """
    momento = _aware(ahora) or datetime.now(timezone.utc)
    if getattr(anuncio, "cada_anio", False):
        return en_temporada(anuncio, momento)
    desde = _aware(getattr(anuncio, "visible_desde", None))
    if desde is not None and desde > momento:
        return False
    expira = _aware(anuncio.expira_en)
    if expira is None:
        return True
    return expira > momento


def es_vitrina(anuncio: Anuncio) -> bool:
    return (getattr(anuncio, "tipo", None) or TIPO_AVISO) == TIPO_VITRINA


def visible_para(anuncio: Anuncio, identificador: str | None) -> bool:
    """¿Este satélite debe mostrar el anuncio? Sin destinos = todos."""
    destinos = anuncio.destinos
    if not destinos:
        return True
    if not identificador:
        return False
    return identificador in destinos


def crear_anuncio(
    session: Session,
    *,
    titulo: str | None = None,
    mensaje: str | None = None,
    imagen: bytes | None = None,
    imagen_mime: str | None = None,
    destinos=None,
    duracion_seg: int = 8,
    prioridad: int = 0,
    expira_en: datetime | None = None,
    pide_acuse: bool = False,
    sonido: str | None = None,
    creado_por: str = "satelite",
    tipo: str = TIPO_AVISO,
    visible_desde: datetime | None = None,
    cada_anio: bool = False,
    relleno: bool = False,
) -> Anuncio:
    """Crea un anuncio activo. Requiere al menos texto o imagen.

    `destinos`: lista de identificadores de satélite; None/vacía = todos.
    `tipo`: «aviso» o «vitrina». Una vitrina nunca pide acuse.
    La imagen debe venir ya reducida (JPEG/PNG); se rechaza si excede el tope.
    Devuelve el Anuncio con id asignado (flush). No hace commit.
    """
    titulo = _limpiar(titulo)
    mensaje = _limpiar(mensaje)
    if not titulo and not mensaje and not imagen:
        raise ValueError("El anuncio necesita al menos un título, mensaje o imagen.")
    if imagen is not None and len(imagen) > MAX_IMAGEN_BYTES:
        raise ValueError(
            f"La imagen pesa {len(imagen)} bytes; el máximo es {MAX_IMAGEN_BYTES}."
        )
    if imagen is None:
        imagen_mime = None
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de anuncio desconocido: {tipo!r}.")
    if tipo == TIPO_VITRINA:
        pide_acuse = False
    if relleno and tipo != TIPO_VITRINA:
        raise ValueError("Solo una imagen de la vitrina puede ser «para los huecos».")
    if cada_anio and (visible_desde is None or expira_en is None):
        raise ValueError("Un anuncio «cada año» necesita fecha de inicio y de fin.")
    anuncio = Anuncio(
        titulo=titulo,
        mensaje=mensaje,
        imagen=imagen,
        imagen_mime=imagen_mime,
        destinos=_normalizar_destinos(destinos),
        activo=True,
        duracion_seg=max(1, int(duracion_seg)),
        prioridad=int(prioridad),
        expira_en=expira_en,
        pide_acuse=bool(pide_acuse),
        sonido=(sonido or None),
        creado_por=(creado_por or "satelite")[:60],
        tipo=tipo,
        visible_desde=visible_desde,
        cada_anio=bool(cada_anio),
        relleno=bool(relleno),
    )
    session.add(anuncio)
    session.flush()  # asigna id
    return anuncio


def listar_activos(
    session: Session, *, para: str | None = None, tipo: str | None = None
) -> list[Anuncio]:
    """Anuncios activos, en el orden en que rota la cartelera.

    Prioridad más alta primero; a igual prioridad, el más viejo primero (orden
    estable para que la rotación no salte al agregar/quitar).

    Si `para` (identificador de satélite) se pasa, filtra a los dirigidos a ese
    satélite (o a todos). Sin `para`, devuelve todos los activos (para el admin).
    `tipo` («aviso» o «vitrina») deja solo esos; sin `tipo`, todos.
    """
    stmt = (
        select(Anuncio)
        .where(Anuncio.activo.is_(True))
        .order_by(Anuncio.prioridad.desc(), Anuncio.creado_en.asc(), Anuncio.id.asc())
    )
    if tipo is not None:
        stmt = stmt.where(Anuncio.tipo == tipo)
    ahora = datetime.now(timezone.utc)
    activos = [a for a in session.scalars(stmt).all() if vigente(a, ahora)]
    if para is not None:
        activos = [a for a in activos if visible_para(a, para)]
    return quitar_relleno_si_sobra(activos)


def quitar_relleno_si_sobra(activos: list[Anuncio]) -> list[Anuncio]:
    """Las imágenes «para los huecos» solo cuentan si no hay otra de la
    vitrina al aire. Los avisos no cuentan: un recado no es una promo."""
    hay_vitrina = any(es_vitrina(a) and not getattr(a, "relleno", False) for a in activos)
    if not hay_vitrina:
        return activos
    return [a for a in activos if not getattr(a, "relleno", False)]


def vitrina_por_estado(
    session: Session, *, ahora: datetime | None = None
) -> dict[str, list[Anuncio]]:
    """Las imágenes de la vitrina que no se han quitado, en tres montones:

    - «al_aire»: las que hoy rotan en el kiosko.
    - «programadas»: las que empiezan después (`visible_desde` en el futuro).
    - «vencidas»: las que ya pasaron su fecha de fin y nadie quitó.

    Las de «cada año» nunca vencen: fuera de su temporada son programadas.
    Se ordenan por cuándo se ven: lo programado por su (próximo) inicio, lo
    demás en el orden en que rota.
    """
    momento = _aware(ahora) or datetime.now(timezone.utc)
    stmt = (
        select(Anuncio)
        .where(Anuncio.activo.is_(True), Anuncio.tipo == TIPO_VITRINA)
        .order_by(Anuncio.prioridad.desc(), Anuncio.creado_en.asc(), Anuncio.id.asc())
    )
    montones: dict[str, list[Anuncio]] = {
        "al_aire": [], "programadas": [], "vencidas": [], "relleno": [],
    }
    for a in session.scalars(stmt).all():
        if a.relleno:
            montones["relleno"].append(a)
            continue
        if a.cada_anio:
            montones["al_aire" if en_temporada(a, momento) else "programadas"].append(a)
            continue
        expira = _aware(a.expira_en)
        desde = _aware(a.visible_desde)
        if expira is not None and expira <= momento:
            montones["vencidas"].append(a)
        elif desde is not None and desde > momento:
            montones["programadas"].append(a)
        else:
            montones["al_aire"].append(a)
    def _cuando(a: Anuncio) -> datetime:
        if a.cada_anio:
            return proximo_inicio(a, momento) or momento
        return _aware(a.visible_desde)

    montones["programadas"].sort(key=_cuando)
    # El relleno sale solo si no hay nada más al aire.
    if not montones["al_aire"]:
        montones["al_aire"], montones["relleno"] = montones["relleno"], []
    return montones


def cambiar_fechas(
    session: Session,
    anuncio_id: int,
    *,
    visible_desde: datetime | None | object = ...,
    expira_en: datetime | None | object = ...,
) -> Anuncio | None:
    """Mueve el inicio o el fin de un anuncio. `None` = sin fecha (desde ya /
    hasta que se quite); sin pasar el argumento, no se toca. No hace commit."""
    anuncio = session.get(Anuncio, int(anuncio_id))
    if anuncio is None:
        return None
    if visible_desde is not ...:
        anuncio.visible_desde = visible_desde
    if expira_en is not ...:
        anuncio.expira_en = expira_en
    session.flush()
    return anuncio


def listar_todos(session: Session, *, limite: int = 200) -> list[Anuncio]:
    """Todos los anuncios (para el panel admin), más reciente primero."""
    stmt = select(Anuncio).order_by(Anuncio.creado_en.desc(), Anuncio.id.desc()).limit(limite)
    return list(session.scalars(stmt).all())


def obtener(session: Session, anuncio_id: int) -> Anuncio | None:
    return session.get(Anuncio, anuncio_id)


def desactivar(session: Session, anuncio_id: int) -> Anuncio | None:
    """Quita un anuncio de la cartelera (activo=False). No hace commit."""
    anuncio = session.get(Anuncio, anuncio_id)
    if anuncio is None:
        return None
    anuncio.activo = False
    session.flush()
    return anuncio


def desactivar_todos(session: Session, *, tipo: str | None = None) -> int:
    """Apaga todos los anuncios activos de una. Devuelve cuántos apagó.

    Con `tipo`, solo los de ese tipo: «Quitar todos» en `/avisos` no debe
    vaciar la vitrina."""
    stmt = update(Anuncio).where(Anuncio.activo.is_(True))
    if tipo is not None:
        stmt = stmt.where(Anuncio.tipo == tipo)
    stmt = stmt.values(activo=False)
    resultado = session.execute(stmt)
    return int(resultado.rowcount or 0)


def notificar(session: Session, accion: str, anuncio_id: int) -> None:
    """Emite un NOTIFY manual al canal 'anuncio' (respaldo del trigger).

    El trigger de la DB ya notifica en INSERT/UPDATE, así que normalmente no hace
    falta; se expone para forzar un aviso sin escribir. Best-effort: en motores
    sin pg_notify (SQLite de tests) no hace nada.
    """
    payload = f'{{"accion": "{accion}", "id": {int(anuncio_id)}}}'
    try:
        from sqlalchemy import text

        session.execute(text("SELECT pg_notify('anuncio', :p)"), {"p": payload})
    except Exception:  # noqa: BLE001 — motor sin NOTIFY o sin conexión: ignorar
        logger.debug("Error ignorado en notificar", exc_info=True)


def to_cache_dict(anuncio: Anuncio) -> dict:
    """Representa un anuncio para el cache local (sin los bytes de imagen).

    Los bytes se guardan aparte como archivo; aquí solo va la metadata + el mime
    para reconstruir el nombre del archivo de imagen.
    """
    return {
        "id": anuncio.id,
        "titulo": anuncio.titulo,
        "mensaje": anuncio.mensaje,
        "imagen_mime": anuncio.imagen_mime,
        "tiene_imagen": anuncio.imagen is not None,
        "duracion_seg": anuncio.duracion_seg,
        "prioridad": anuncio.prioridad,
        "pide_acuse": bool(anuncio.pide_acuse),
        "creado_en": (_aware(anuncio.creado_en) or datetime.now(timezone.utc)).isoformat(),
    }


def cache_payload(anuncios: Sequence[Anuncio]) -> list[dict]:
    """Metadata de varios anuncios para persistir en el cache local."""
    return [to_cache_dict(a) for a in anuncios]


def filas_para_cache(session: Session, *, para: str | None = None) -> list[dict]:
    """Anuncios activos CON bytes de imagen, listos para `save_anuncios_cache`.

    Se usa desde el hilo de fondo del watchdog: baja los anuncios de la DB y los
    escribe al cache local para que la cartelera funcione aun sin conexión.
    `para` (identificador de este satélite) filtra a los que le corresponden, y
    **deja fuera los que esta pantalla ya acusó**.

    Eso último no es un adorno: la cartelera recordaba los acusados en memoria,
    así que bastaba reiniciar el kiosko —cosa que pasa cada vez que se publica
    una versión— para que el mismo recado volviera a salirle a quien ya lo
    había leído. Lo que se acusó tiene que quedar acusado al apagar la máquina.
    """
    ya_vistos: set[int] = set()
    if para:
        ya_vistos = {
            int(i)
            for (i,) in session.execute(
                select(AnuncioVisto.anuncio_id).where(AnuncioVisto.satelite == str(para))
            ).all()
        }
    filas: list[dict] = []
    for a in listar_activos(session, para=para):
        if a.id in ya_vistos:
            continue
        # En la vitrina, el texto de una imagen es el nombre con el que Dany la
        # reconoce en la lista; a la clienta solo le sale la imagen.
        solo_imagen = es_vitrina(a) and a.imagen is not None
        filas.append(
            {
                "id": a.id,
                "tipo": getattr(a, "tipo", None) or TIPO_AVISO,
                "titulo": None if solo_imagen else a.titulo,
                "mensaje": None if solo_imagen else a.mensaje,
                "imagen_mime": a.imagen_mime,
                "imagen_bytes": a.imagen,
                "duracion_seg": a.duracion_seg,
                "prioridad": a.prioridad,
                "pide_acuse": bool(a.pide_acuse),
                "sonido": getattr(a, "sonido", None),
                "creado_en": (_aware(a.creado_en) or datetime.now(timezone.utc)).isoformat(),
            }
        )
    return filas


# ── Acuse de recibo ──────────────────────────────────────────────────────────


def marcar_visto(
    session: Session,
    anuncio_id: int,
    *,
    satelite: str = "",
    satelite_nombre: str | None = None,
    empleada: str | None = None,
) -> AnuncioVisto | None:
    """Registra que en esta pantalla alguien tocó «Enterada». No hace commit.

    Idempotente por pantalla: el segundo toque devuelve la fila de la primera
    vez sin agregar renglones ni mover la hora. Lo que vale es cuándo se vio
    por primera vez, y así tocar dos veces no manda dos avisos a Daniel.

    Devuelve None si el anuncio no existe.
    """
    anuncio = session.get(Anuncio, int(anuncio_id))
    if anuncio is None:
        return None
    satelite = (str(satelite or "").strip())[:80]
    previo = session.scalar(
        select(AnuncioVisto).where(
            AnuncioVisto.anuncio_id == anuncio.id, AnuncioVisto.satelite == satelite
        )
    )
    if previo is not None:
        return previo
    visto = AnuncioVisto(
        anuncio_id=anuncio.id,
        satelite=satelite,
        satelite_nombre=(_limpiar(satelite_nombre) or None),
        empleada=(_limpiar(empleada) or None),
    )
    session.add(visto)
    session.flush()
    return visto


def ya_visto_en(session: Session, anuncio_id: int, satelite: str = "") -> bool:
    """¿Esta pantalla ya acusó este anuncio?"""
    return (
        session.scalar(
            select(AnuncioVisto).where(
                AnuncioVisto.anuncio_id == int(anuncio_id),
                AnuncioVisto.satelite == (str(satelite or "").strip())[:80],
            )
        )
        is not None
    )


def quien_vio(session: Session, anuncio_id: int) -> list[AnuncioVisto]:
    """Los acuses de un anuncio, el primero que contestó primero."""
    stmt = (
        select(AnuncioVisto)
        .where(AnuncioVisto.anuncio_id == int(anuncio_id))
        .order_by(AnuncioVisto.visto_en.asc(), AnuncioVisto.id.asc())
    )
    return list(session.scalars(stmt).all())


# ── Darle más vida a uno que ya está puesto ──────────────────────────────────


def alargar(session: Session, anuncio_id: int, horas: float) -> Anuncio | None:
    """Le suma horas al vencimiento. No hace commit.

    Cuenta desde *ahora*, no desde el vencimiento viejo: si ya venció o le
    faltan minutos, «+3 h» tiene que querer decir tres horas más de hoy, no
    tres horas desde un momento que ya pasó.
    """
    anuncio = session.get(Anuncio, int(anuncio_id))
    if anuncio is None:
        return None
    ahora = datetime.now(timezone.utc)
    base = _aware(anuncio.expira_en)
    if base is None or base < ahora:
        base = ahora
    anuncio.expira_en = base + timedelta(hours=float(horas))
    session.flush()
    return anuncio


def reponer(session: Session, anuncio_id: int, *, horas: float = 12.0) -> Anuncio | None:
    """Vuelve a poner el mismo aviso como nuevo, para que lo acusen otra vez.

    Crea una copia con id nuevo y apaga el original en vez de revivirlo. Es a
    propósito: cada kiosko recuerda qué ids ya acusó para no estorbar dos veces
    con lo mismo, así que revivir el original no haría que nadie lo volviera a
    ver. Con id nuevo, todas las pantallas lo preguntan de cero — y los acuses
    de la vuelta anterior quedan guardados como lo que fueron.
    """
    viejo = session.get(Anuncio, int(anuncio_id))
    if viejo is None:
        return None
    nuevo = Anuncio(
        titulo=viejo.titulo,
        mensaje=viejo.mensaje,
        imagen=viejo.imagen,
        imagen_mime=viejo.imagen_mime,
        destinos=list(viejo.destinos) if viejo.destinos else None,
        activo=True,
        duracion_seg=viejo.duracion_seg,
        prioridad=viejo.prioridad,
        pide_acuse=viejo.pide_acuse,
        expira_en=vence_en(horas),
        creado_por=viejo.creado_por,
        tipo=getattr(viejo, "tipo", None) or TIPO_AVISO,
    )
    session.add(nuevo)
    viejo.activo = False
    session.flush()
    return nuevo


# ── Cuando ya lo vieron, el aviso terminó ────────────────────────────────────


#: Una pantalla que lleva más de esto sin aparecer ya no cuenta para dar un
#: aviso por visto. Un kiosko que se retiró o se descompuso seguía en la lista
#: y dejaba el aviso esperando un acuse que no iba a llegar nunca.
DIAS_PANTALLA_VIVA = 7


def pantallas_esperadas(session: Session, anuncio: Anuncio) -> list[str]:
    """Identificadores de los satélites que deberían acusar este anuncio.

    Con `destinos`, son esos. Sin destinos, los satélites que han dado señales
    de vida en los últimos `DIAS_PANTALLA_VIVA` días — uno retirado hace meses
    no puede dejar el aviso colgado.

    Lista vacía = no se pudo averiguar, y entonces no se cierra nada: más vale
    un aviso de más que uno que se apagó sin que nadie lo viera.
    """
    if anuncio.destinos:
        return [str(d) for d in anuncio.destinos]
    try:
        from pos_uniformes.services import satelite_registry_service as rsvc

        corte = datetime.now(timezone.utc) - timedelta(days=DIAS_PANTALLA_VIVA)
        vivas = []
        for sat in rsvc.listar_con_estado(session):
            visto = _aware(sat.get("ultimo_visto"))
            if visto is None or visto >= corte:
                vivas.append(str(sat["identificador"]))
        return vivas
    except Exception:  # noqa: BLE001
        return []


def cerrar_si_ya_lo_vieron(session: Session, anuncio_id: int) -> tuple[bool, int]:
    """Apaga el aviso si ya lo acusaron todas las pantallas. (cerrado, faltan).

    Daniel (02/10): "una vez que ponen enterada, debería de ya no salir de
    nuevo, solo que me avise que ya se enteraron y ya". Un aviso es un recado,
    no un cartel: cuando llegó a quien tenía que llegar, su trabajo terminó.
    Lo que sí se queda puesto es el cartel (`/cartel`), que para eso existe.

    No hace commit.
    """
    anuncio = session.get(Anuncio, int(anuncio_id))
    if anuncio is None or not anuncio.activo:
        return False, 0
    esperadas = pantallas_esperadas(session, anuncio)
    if not esperadas:
        return False, 0
    vistas = {str(v.satelite) for v in quien_vio(session, anuncio.id) if v.satelite}
    faltan = [p for p in esperadas if p not in vistas]
    if faltan:
        return False, len(faltan)
    anuncio.activo = False
    session.flush()
    return True, 0
