"""Centro de WhatsApp: promociones y avisos sin molestar a las clientas (2026-12-04).

Por qué existe
--------------
Dany, 4 dic 2026: «una especie de centro de control … en el que yo lo haga,
para gestionar el marketing por WhatsApp, tampoco quiero estar molestándolos
a cada rato y se den de baja».

Qué hace
--------
WhatsApp sigue yendo SIN API: el programa abre el chat con el mensaje listo y
el dueño da Enviar. Este servicio decide a quién, qué y cuándo, y recuerda lo
que ya se mandó (`whatsapp_mensaje`):

- **Avisos de servicio** (`avisos_pendientes`): Monedero abonado, Monedero por
  vencer, apartado por vencer y apartado liquidado. No cuentan como
  promoción y llegan aunque la clienta haya pedido BAJA, pero máximo
  `REGLAS.max_avisos_dia` al día por teléfono (el resto se pospone).
- **Campañas de promoción** (`crear_campana`, `audiencia`, `pendientes_de_campana`):
  a quién va, quién «descansa» y quién pidió baja. Cada texto lleva al final
  `PIE_BAJA`.
- **Bajas** (`marcar_baja`, `quitar_baja`): quien responde BAJA ya no entra
  en ninguna promoción. El programa no lee las respuestas (no hay API): la
  baja la marca el dueño.

Reglas para no molestar (Dany eligió la frecuencia el 4 dic 2026; lo demás
fue la recomendación que aceptó al arrancar)
-----------------------------------------------------------------------
- 1 promoción cada 14 días por clienta, y máximo 2 en 30 días.
- Máximo 40 promociones al día en toda la tienda, de 10:00 a 19:00.
- Solo clientas que compraron en los últimos 12 meses.
- Una promoción marcada como «saltada» no cuenta: no le llegó.

Todo se guarda en la sesión de quien llama; el commit es suyo.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from pos_uniformes.database.models import (
    Apartado,
    Cliente,
    EstadoApartado,
    LibretaVenta,
    Monedero,
    MonederoMovimiento,
    RolUsuario,
    Usuario,
    Venta,
    WhatsappCampana,
    WhatsappMensaje,
)
from pos_uniformes.services.clientes.credencial_whatsapp_service import normalizar_telefono
from pos_uniformes.services.clientes.identidad_service import registrar_evento
from pos_uniformes.services.fidelizacion import monedero_service as mon

ZONA_TIENDA = "America/Mexico_City"
TIENDA = "MAXIMODA"

PROMOCION = "promocion"
AVISO = "aviso"
ENVIADO = "enviado"
SALTADO = "saltado"

PIE_BAJA = "Si ya no quieres recibir promociones, responde BAJA."

EVENTO_BAJA = "whatsapp_baja"
EVENTO_QUITAR_BAJA = "whatsapp_baja_quitada"

# Tipos de aviso de servicio (también son el inicio de su `clave`).
AVISO_MONEDERO_ABONO = "monedero_abono"
AVISO_MONEDERO_VENCE = "monedero_vence"
#: Cuántos abonos caben en un aviso sumado (la clave guarda sus ids en 80 letras).
MAX_ABONOS_SUMADOS = 8
AVISO_APARTADO_VENCE = "apartado_vence"
AVISO_APARTADO_LIQUIDADO = "apartado_liquidado"
AVISO_GRACIAS_COMPRA = "gracias_compra"


@dataclass(frozen=True)
class Reglas:
    dias_entre_promos: int = 14
    max_promos_30_dias: int = 2
    max_promos_dia: int = 40
    hora_inicio: int = 10
    hora_fin: int = 19
    meses_sin_compra: int = 12
    max_avisos_dia: int = 1
    #: Hasta cuántos días después de un abono de Monedero se avisa.
    dias_aviso_abono: int = 7
    #: Cuántos días antes de la fecha compromiso se recuerda un apartado.
    dias_aviso_apartado: int = 3
    #: Cuántos días antes se avisa que vence saldo del Monedero.
    dias_aviso_monedero_vence: int = 15
    #: Hasta cuántos días después de liquidado se avisa que está listo.
    dias_aviso_liquidado: int = 30
    #: «Gracias por tu compra»: sale desde el día siguiente y hasta estos días
    #: después (2026-12-06, Dany eligió el aviso de gracias).
    dias_aviso_gracias: int = 2


REGLAS = Reglas()


class CentroWhatsappError(ValueError):
    """Algo impide la acción; el mensaje es para el dueño."""


# ─── Tiempo de la tienda ────────────────────────────────────────────────


def _zona():
    try:
        return ZoneInfo(ZONA_TIENDA)
    except Exception:  # noqa: BLE001 — sistema sin base de zonas
        return timezone(timedelta(hours=-6))


def _con_zona(momento: datetime | None) -> datetime | None:
    if momento is None:
        return None
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento


def ahora(momento: datetime | None = None) -> datetime:
    return _con_zona(momento) or datetime.now(timezone.utc)


def inicio_del_dia(momento: datetime) -> datetime:
    """Las 00:00 de la tienda del día de `momento`, en UTC."""
    local = ahora(momento).astimezone(_zona())
    return datetime.combine(local.date(), time.min, tzinfo=_zona()).astimezone(timezone.utc)


def en_horario(momento: datetime, reglas: Reglas = REGLAS) -> bool:
    hora = ahora(momento).astimezone(_zona()).hour
    return reglas.hora_inicio <= hora < reglas.hora_fin


# ─── Reglas puras ───────────────────────────────────────────────────────


def motivo_descanso(promos_enviadas: list[datetime], momento: datetime, reglas: Reglas = REGLAS) -> str | None:
    """Por qué esta clienta no debe recibir otra promoción hoy, o None.

    `promos_enviadas`: cuándo se le mandaron promociones (solo las enviadas,
    no las saltadas)."""
    momento = ahora(momento)
    fechas = [ahora(f) for f in promos_enviadas]
    if not fechas:
        return None
    ultima = max(fechas)
    siguiente = ultima + timedelta(days=reglas.dias_entre_promos)
    if momento < siguiente:
        dia = siguiente.astimezone(_zona()).strftime("%d/%m")
        return f"Recibió una promoción hace menos de {reglas.dias_entre_promos} días (puede el {dia})."
    hace_30 = momento - timedelta(days=30)
    if sum(1 for f in fechas if f > hace_30) >= reglas.max_promos_30_dias:
        return f"Ya recibió {reglas.max_promos_30_dias} promociones en los últimos 30 días."
    return None


def primer_nombre(nombre: str | None) -> str:
    partes = (nombre or "").strip().split()
    return partes[0].capitalize() if partes else ""


def _dinero(monto) -> str:
    return f"${Decimal(monto or 0):,.2f}"


def armar_texto(plantilla: str, *, nombre: str, monedero: Decimal | None = None, con_pie: bool = True) -> str:
    """Pone los datos de la clienta en el texto de la campaña.

    {cliente} = su primer nombre, {nombre} = nombre completo,
    {monedero} = su saldo («$32.80»). Al final, el pie de baja."""
    texto = (plantilla or "").strip()
    texto = texto.replace("{cliente}", primer_nombre(nombre) or "")
    texto = texto.replace("{nombre}", (nombre or "").strip())
    texto = texto.replace("{monedero}", _dinero(monedero or 0))
    if con_pie and PIE_BAJA not in texto:
        texto = f"{texto}\n\n{PIE_BAJA}"
    return texto


def url_whatsapp(telefono: str, texto: str) -> str:
    from urllib.parse import quote

    return f"https://wa.me/{telefono}?text={quote(texto)}"


# ─── Consultas ──────────────────────────────────────────────────────────


def _validar_admin(session, usuario_id: int | None) -> Usuario:
    usuario = session.get(Usuario, int(usuario_id)) if usuario_id is not None else None
    if usuario is None or not usuario.activo or usuario.rol != RolUsuario.ADMIN:
        raise CentroWhatsappError("Solo el administrador puede usar el Centro de WhatsApp.")
    return usuario


def _promos_por_telefono(session) -> dict[str, list[datetime]]:
    filas = session.execute(
        select(WhatsappMensaje.telefono, WhatsappMensaje.created_at).where(
            WhatsappMensaje.tipo == PROMOCION, WhatsappMensaje.estado == ENVIADO
        )
    ).all()
    salida: dict[str, list[datetime]] = {}
    for telefono, cuando in filas:
        salida.setdefault(telefono, []).append(ahora(cuando))
    return salida


def promos_enviadas_hoy(session, momento: datetime | None = None) -> int:
    desde = inicio_del_dia(ahora(momento))
    return int(
        session.scalar(
            select(func.count(WhatsappMensaje.id)).where(
                WhatsappMensaje.tipo == PROMOCION,
                WhatsappMensaje.estado == ENVIADO,
                WhatsappMensaje.created_at >= desde,
            )
        )
        or 0
    )


def promos_restantes_hoy(session, momento: datetime | None = None, reglas: Reglas = REGLAS) -> int:
    return max(0, reglas.max_promos_dia - promos_enviadas_hoy(session, momento))


def _ultima_compra(session) -> dict[int, datetime]:
    """Cuándo compró por última vez cada clienta (Libreta y POS viejo)."""
    salida: dict[int, datetime] = {}
    consultas = (
        select(LibretaVenta.cliente_id, func.max(LibretaVenta.created_at))
        .where(LibretaVenta.cliente_id.is_not(None))
        .group_by(LibretaVenta.cliente_id),
        select(Venta.cliente_id, func.max(Venta.created_at))
        .where(Venta.cliente_id.is_not(None))
        .group_by(Venta.cliente_id),
    )
    for consulta in consultas:
        for cliente_id, cuando in session.execute(consulta).all():
            cuando = ahora(cuando)
            if cliente_id not in salida or cuando > salida[cliente_id]:
                salida[int(cliente_id)] = cuando
    return salida


def _saldo(session, cliente_id: int, momento: datetime) -> Decimal:
    monedero = mon.monedero_de_cliente(session, cliente_id)
    if monedero is None or monedero.estado != mon.ACTIVO:
        return Decimal("0.00")
    return mon.saldo(session, monedero.id, momento).disponible


# ─── Audiencia de una campaña ───────────────────────────────────────────


@dataclass(frozen=True)
class Filtros:
    #: Solo clientas con saldo en su Monedero.
    con_monedero: bool = False
    #: Solo estos tipos de cliente (`cliente_tipo.id`); vacío = todos.
    tipo_cliente_ids: tuple[int, ...] = ()

    def a_dict(self) -> dict:
        return {"con_monedero": self.con_monedero, "tipo_cliente_ids": list(self.tipo_cliente_ids)}

    @classmethod
    def de_dict(cls, datos: dict | None) -> "Filtros":
        datos = datos or {}
        return cls(
            con_monedero=bool(datos.get("con_monedero")),
            tipo_cliente_ids=tuple(int(x) for x in datos.get("tipo_cliente_ids") or ()),
        )


@dataclass(frozen=True)
class Destinataria:
    cliente_id: int
    nombre: str
    telefono: str
    monedero: Decimal
    descanso: str | None = None


@dataclass
class Audiencia:
    recibiran: list[Destinataria] = field(default_factory=list)
    descansan: list[Destinataria] = field(default_factory=list)
    bajas: int = 0
    sin_telefono: int = 0
    sin_compra_reciente: int = 0


def audiencia(session, filtros: Filtros, momento: datetime | None = None, reglas: Reglas = REGLAS) -> Audiencia:
    """A quién le llegaría una promoción con estos filtros, sin tocar nada."""
    momento = ahora(momento)
    resultado = Audiencia()
    compras = _ultima_compra(session)
    promos = _promos_por_telefono(session)
    limite_compra = momento - timedelta(days=round(reglas.meses_sin_compra * 365 / 12))
    consulta = select(Cliente).where(Cliente.activo.is_(True), Cliente.archivado_en.is_(None))
    if filtros.tipo_cliente_ids:
        consulta = consulta.where(Cliente.tipo_cliente_id.in_(filtros.tipo_cliente_ids))
    vistos: set[str] = set()
    for cliente in session.scalars(consulta.order_by(Cliente.nombre, Cliente.id)).all():
        if cliente.whatsapp_baja_en is not None:
            resultado.bajas += 1
            continue
        telefono = normalizar_telefono(cliente.telefono)
        if not telefono:
            resultado.sin_telefono += 1
            continue
        ultima = compras.get(cliente.id)
        if ultima is None or ultima < limite_compra:
            resultado.sin_compra_reciente += 1
            continue
        if telefono in vistos:
            # Un teléfono compartido (mamá con dos fichas) recibe una sola.
            continue
        saldo = _saldo(session, cliente.id, momento)
        if filtros.con_monedero and saldo <= 0:
            continue
        vistos.add(telefono)
        descanso = motivo_descanso(promos.get(telefono, []), momento, reglas)
        persona = Destinataria(cliente.id, cliente.nombre, telefono, saldo, descanso)
        (resultado.descansan if descanso else resultado.recibiran).append(persona)
    return resultado


# ─── Campañas ───────────────────────────────────────────────────────────


def _clave_campana(campana_id: int) -> str:
    return f"campana:{int(campana_id)}"


def crear_campana(session, *, nombre: str, texto: str, filtros: Filtros, usuario_id: int) -> WhatsappCampana:
    _validar_admin(session, usuario_id)
    nombre = (nombre or "").strip()
    texto = (texto or "").strip()
    if not nombre:
        raise CentroWhatsappError("Ponle un nombre a la campaña.")
    if not texto:
        raise CentroWhatsappError("Escribe el mensaje de la campaña.")
    campana = WhatsappCampana(nombre=nombre[:120], texto=texto, filtros=filtros.a_dict(), usuario_id=usuario_id)
    session.add(campana)
    session.flush()
    return campana


def campanas_abiertas(session) -> list[WhatsappCampana]:
    return list(
        session.scalars(
            select(WhatsappCampana).where(WhatsappCampana.cerrada_en.is_(None)).order_by(WhatsappCampana.id.desc())
        ).all()
    )


def cerrar_campana(session, campana_id: int, *, usuario_id: int, momento: datetime | None = None) -> None:
    _validar_admin(session, usuario_id)
    campana = session.get(WhatsappCampana, int(campana_id))
    if campana is None:
        raise CentroWhatsappError("La campaña no existe.")
    if campana.cerrada_en is None:
        campana.cerrada_en = ahora(momento)


@dataclass(frozen=True)
class AvanceCampana:
    pendientes: list[Destinataria]
    hechas: int
    restantes_hoy: int
    en_horario: bool


def pendientes_de_campana(
    session, campana_id: int, momento: datetime | None = None, reglas: Reglas = REGLAS
) -> AvanceCampana:
    """Quién falta de esta campaña (ya sin las que se enviaron o saltaron)."""
    momento = ahora(momento)
    campana = session.get(WhatsappCampana, int(campana_id))
    if campana is None:
        raise CentroWhatsappError("La campaña no existe.")
    hechos = set(
        session.scalars(
            select(WhatsappMensaje.telefono).where(WhatsappMensaje.clave == _clave_campana(campana.id))
        ).all()
    )
    gente = audiencia(session, Filtros.de_dict(campana.filtros), momento, reglas)
    return AvanceCampana(
        pendientes=[d for d in gente.recibiran if d.telefono not in hechos],
        hechas=len(hechos),
        restantes_hoy=promos_restantes_hoy(session, momento, reglas),
        en_horario=en_horario(momento, reglas),
    )


def texto_para(campana: WhatsappCampana, destinataria: Destinataria) -> str:
    return armar_texto(campana.texto, nombre=destinataria.nombre, monedero=destinataria.monedero)


def puede_enviar_promo(
    session, campana_id: int, destinataria: Destinataria, momento: datetime | None = None, reglas: Reglas = REGLAS
) -> str | None:
    """Revisa justo antes de abrir el chat. None = adelante; si no, por qué no."""
    momento = ahora(momento)
    if not en_horario(momento, reglas):
        return f"Las promociones se mandan de {reglas.hora_inicio}:00 a {reglas.hora_fin}:00."
    if promos_restantes_hoy(session, momento, reglas) <= 0:
        return f"Hoy ya se mandaron {reglas.max_promos_dia} promociones. Sigue mañana."
    cliente = session.get(Cliente, destinataria.cliente_id)
    if cliente is not None and cliente.whatsapp_baja_en is not None:
        return f"{cliente.nombre} pidió no recibir promociones."
    ya = session.scalar(
        select(WhatsappMensaje.id).where(
            WhatsappMensaje.clave == _clave_campana(campana_id), WhatsappMensaje.telefono == destinataria.telefono
        )
    )
    if ya is not None:
        return "Este número ya está marcado en esta campaña."
    return motivo_descanso(_promos_por_telefono(session).get(destinataria.telefono, []), momento, reglas)


# ─── Registrar lo que pasó ──────────────────────────────────────────────


def registrar(
    session,
    *,
    telefono: str,
    tipo: str,
    clave: str,
    estado: str,
    usuario_id: int,
    cliente_id: int | None = None,
    campana_id: int | None = None,
    texto: str = "",
    momento: datetime | None = None,
) -> WhatsappMensaje:
    """Anota que un mensaje se envió o se saltó. Si ya estaba, no lo repite."""
    _validar_admin(session, usuario_id)
    if tipo not in (PROMOCION, AVISO):
        raise CentroWhatsappError(f"Tipo de mensaje desconocido: {tipo}")
    if estado not in (ENVIADO, SALTADO):
        raise CentroWhatsappError(f"Estado desconocido: {estado}")
    telefono = normalizar_telefono(telefono)
    if not telefono:
        raise CentroWhatsappError("El teléfono no sirve para WhatsApp.")
    existente = session.scalar(
        select(WhatsappMensaje).where(WhatsappMensaje.clave == clave, WhatsappMensaje.telefono == telefono)
    )
    if existente is not None:
        return existente
    mensaje = WhatsappMensaje(
        cliente_id=cliente_id,
        telefono=telefono,
        tipo=tipo,
        clave=clave[:80],
        campana_id=campana_id,
        estado=estado,
        texto=texto or "",
        usuario_id=usuario_id,
        created_at=ahora(momento),
    )
    session.add(mensaje)
    session.flush()
    return mensaje


def registrar_promo(
    session, campana: WhatsappCampana, destinataria: Destinataria, *, estado: str, usuario_id: int,
    momento: datetime | None = None,
) -> WhatsappMensaje:
    return registrar(
        session,
        telefono=destinataria.telefono,
        tipo=PROMOCION,
        clave=_clave_campana(campana.id),
        estado=estado,
        usuario_id=usuario_id,
        cliente_id=destinataria.cliente_id,
        campana_id=campana.id,
        texto=texto_para(campana, destinataria) if estado == ENVIADO else "",
        momento=momento,
    )


# ─── Bajas ──────────────────────────────────────────────────────────────


def marcar_baja(session, cliente_id: int, *, usuario_id: int, motivo: str = "Respondió BAJA",
                momento: datetime | None = None) -> Cliente:
    _validar_admin(session, usuario_id)
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise CentroWhatsappError("La clienta no existe.")
    if cliente.whatsapp_baja_en is None:
        cliente.whatsapp_baja_en = ahora(momento)
        cliente.whatsapp_baja_motivo = (motivo or "Respondió BAJA").strip()[:200]
        registrar_evento(session, cliente, EVENTO_BAJA, detalle={"motivo": cliente.whatsapp_baja_motivo},
                         usuario_id=usuario_id, origen="centro_whatsapp")
    return cliente


def quitar_baja(session, cliente_id: int, *, usuario_id: int, motivo: str) -> Cliente:
    _validar_admin(session, usuario_id)
    motivo = (motivo or "").strip()
    if not motivo:
        raise CentroWhatsappError("Escribe por qué vuelve a recibir promociones (por ejemplo: ella lo pidió).")
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise CentroWhatsappError("La clienta no existe.")
    if cliente.whatsapp_baja_en is not None:
        cliente.whatsapp_baja_en = None
        cliente.whatsapp_baja_motivo = None
        registrar_evento(session, cliente, EVENTO_QUITAR_BAJA, detalle={"motivo": motivo[:200]},
                         usuario_id=usuario_id, origen="centro_whatsapp")
    return cliente


def bajas(session) -> list[Cliente]:
    return list(
        session.scalars(
            select(Cliente).where(Cliente.whatsapp_baja_en.is_not(None)).order_by(Cliente.whatsapp_baja_en.desc())
        ).all()
    )


def historial(session, limite: int = 300) -> list[WhatsappMensaje]:
    return list(
        session.scalars(select(WhatsappMensaje).order_by(WhatsappMensaje.created_at.desc()).limit(limite)).all()
    )


# ─── Avisos de servicio ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Aviso:
    clave: str
    tipo: str
    cliente_id: int | None
    nombre: str
    telefono: str
    descripcion: str
    texto: str
    #: Por qué se pospone (ya recibió su aviso de hoy), o None.
    pospuesto: str | None = None


def _fecha(momento: datetime | None) -> str:
    if momento is None:
        return "sin fecha"
    return ahora(momento).astimezone(_zona()).strftime("%d/%m/%Y")


def texto_monedero_abono(nombre: str, abono: Decimal, saldo: Decimal, vence: datetime | None) -> str:
    return (
        f"Hola {primer_nombre(nombre)} 👋, gracias por tu compra en {TIENDA}. "
        f"Se abonaron {_dinero(abono)} a tu Monedero; ahora tienes {_dinero(saldo)} "
        f"para tu próxima compra (vence el {_fecha(vence)})."
    )


def texto_monedero_vence(nombre: str, monto: Decimal, vence: datetime | None) -> str:
    return (
        f"Hola {primer_nombre(nombre)} 👋, te recordamos que {_dinero(monto)} de tu Monedero {TIENDA} "
        f"vencen el {_fecha(vence)}. Aprovéchalos en tu próxima visita."
    )


def texto_gracias_compra(nombre: str, saldo: Decimal) -> str:
    # Texto elegido por Dany (2026-12-06, versión «Corto»): que guarde el ticket.
    texto = (
        f"Hola {primer_nombre(nombre)} 👋, gracias por tu compra en {TIENDA}. "
        "Te recomendamos guardar tu ticket: lo necesitas para cualquier cambio de talla."
    )
    if saldo and saldo > 0:
        # Línea del Monedero elegida por Dany (2026-12-06, versión «Regalo»).
        texto += f" 🎁 Tu Monedero {TIENDA} tiene {_dinero(saldo)} esperándote para tu próxima compra."
    return texto


def _plantillas(session) -> dict[str, str]:
    from pos_uniformes.database.models import ConfiguracionNegocio
    from pos_uniformes.services.configuracion.settings_whatsapp_template_service import (
        build_default_settings_whatsapp_templates,
        resolve_settings_whatsapp_templates,
    )

    defaults = build_default_settings_whatsapp_templates()
    config = session.scalar(select(ConfiguracionNegocio).order_by(ConfiguracionNegocio.id).limit(1))
    if config is None:
        return defaults
    return resolve_settings_whatsapp_templates(config, default_templates=defaults)


def _rellenar(plantilla: str, datos: dict[str, str]) -> str:
    texto = plantilla
    for llave, valor in datos.items():
        texto = texto.replace("{" + llave + "}", valor)
    return texto


def avisos_pendientes(session, momento: datetime | None = None, reglas: Reglas = REGLAS) -> list[Aviso]:
    """Los avisos de servicio que faltan por mandar, sin tocar nada."""
    momento = ahora(momento)
    ya = set()
    for clave, telefono in session.execute(select(WhatsappMensaje.clave, WhatsappMensaje.telefono)).all():
        ya.add((clave, telefono))
        # Un aviso de abonos sumados («monedero_abono:12+15») cubre cada abono.
        if clave.startswith(f"{AVISO_MONEDERO_ABONO}:") and "+" in clave:
            for mov_id in clave.split(":", 1)[1].split("+"):
                ya.add((f"{AVISO_MONEDERO_ABONO}:{mov_id}", telefono))
    hoy = inicio_del_dia(momento)
    avisos_hoy: dict[str, int] = {}
    for (tel,) in session.execute(
        select(WhatsappMensaje.telefono).where(
            WhatsappMensaje.tipo == AVISO, WhatsappMensaje.estado == ENVIADO, WhatsappMensaje.created_at >= hoy
        )
    ).all():
        avisos_hoy[tel] = avisos_hoy.get(tel, 0) + 1

    crudos: list[Aviso] = []

    def agregar(clave, tipo, cliente_id, nombre, telefono_crudo, descripcion, texto):
        telefono = normalizar_telefono(telefono_crudo)
        if not telefono or (clave, telefono) in ya:
            return
        crudos.append(Aviso(clave, tipo, cliente_id, nombre or "", telefono, descripcion, texto))

    # Monedero abonado en los últimos días.
    desde_abono = momento - timedelta(days=reglas.dias_aviso_abono)
    abonos = session.execute(
        select(MonederoMovimiento, Cliente)
        .join(Monedero, Monedero.id == MonederoMovimiento.monedero_id)
        .join(Cliente, Cliente.id == Monedero.cliente_id)
        .where(MonederoMovimiento.tipo == mon.CASHBACK, MonederoMovimiento.created_at >= desde_abono)
        .order_by(MonederoMovimiento.created_at)
    ).all()
    # Si una clienta tiene varios abonos sin avisar, van sumados en un solo
    # aviso (Dany, 2026-12-06: «no sería mejor ir sumándolos?»). Su clave
    # junta los abonos («monedero_abono:12+15») y, al marcarlo, ninguno
    # vuelve a salir.
    pendientes_abono: dict[int, tuple[Cliente, list]] = {}
    for mov, cliente in abonos:
        telefono = normalizar_telefono(cliente.telefono)
        if not telefono or (f"{AVISO_MONEDERO_ABONO}:{mov.id}", telefono) in ya:
            continue
        pendientes_abono.setdefault(cliente.id, (cliente, []))[1].append(mov)
    for cliente, movs in pendientes_abono.values():
        movs = movs[-MAX_ABONOS_SUMADOS:]  # la clave cabe en 80 letras
        saldo = _saldo(session, cliente.id, momento)
        total = sum((Decimal(m.monto or 0) for m in movs), Decimal("0"))
        vence = max((m.expira_at for m in movs if m.expira_at is not None), default=None)
        descripcion = f"⭐ Monedero abonado {_dinero(total)}"
        if len(movs) > 1:
            descripcion += f" ({' + '.join(_dinero(m.monto) for m in movs)})"
        agregar(
            f"{AVISO_MONEDERO_ABONO}:{'+'.join(str(m.id) for m in movs)}",
            AVISO_MONEDERO_ABONO, cliente.id, cliente.nombre, cliente.telefono,
            descripcion,
            texto_monedero_abono(cliente.nombre, total, saldo, vence),
        )

    # Saldo del Monedero que vence pronto (un aviso por clienta y fecha).
    limite_vence = momento + timedelta(days=reglas.dias_aviso_monedero_vence)
    por_vencer: dict[int, tuple[Decimal, datetime]] = {}
    for credito in mon._creditos(session, None):  # noqa: SLF001 — misma consulta del reporte
        vence = credito.expira_at
        if credito.restante <= 0 or vence is None or not (momento < vence <= limite_vence):
            continue
        monedero_id = credito.movimiento.monedero_id
        monto, primera = por_vencer.get(monedero_id, (Decimal("0"), vence))
        por_vencer[monedero_id] = (monto + credito.restante, min(primera, vence))
    for monedero_id, (monto, vence) in por_vencer.items():
        monedero = session.get(Monedero, monedero_id)
        if monedero is None or monedero.estado != mon.ACTIVO:
            continue
        cliente = session.get(Cliente, monedero.cliente_id)
        if cliente is None:
            continue
        agregar(
            f"{AVISO_MONEDERO_VENCE}:{cliente.id}:{ahora(vence).astimezone(_zona()).date().isoformat()}",
            AVISO_MONEDERO_VENCE, cliente.id, cliente.nombre, cliente.telefono,
            f"⏳ Monedero {_dinero(monto)} vence el {_fecha(vence)}",
            texto_monedero_vence(cliente.nombre, monto, vence),
        )

    plantillas = _plantillas(session)

    # Apartados por vencer.
    limite_apartado = momento + timedelta(days=reglas.dias_aviso_apartado)
    for apartado in session.scalars(
        select(Apartado).where(
            Apartado.estado == EstadoApartado.ACTIVO,
            Apartado.fecha_compromiso.is_not(None),
            Apartado.fecha_compromiso <= limite_apartado,
            Apartado.fecha_compromiso >= momento - timedelta(days=1),
        )
    ).all():
        telefono = apartado.cliente.telefono if apartado.cliente is not None else None
        telefono = telefono or apartado.cliente_telefono
        datos = {
            "cliente": primer_nombre(apartado.cliente_nombre),
            "folio": apartado.folio,
            "saldo": f"{Decimal(apartado.saldo_pendiente or 0):,.2f}",
            "vencimiento": "por vencer",
            "fecha_compromiso": _fecha(apartado.fecha_compromiso),
        }
        agregar(
            f"{AVISO_APARTADO_VENCE}:{apartado.id}", AVISO_APARTADO_VENCE, apartado.cliente_id,
            apartado.cliente_nombre, telefono,
            f"📦 Apartado {apartado.folio} vence el {_fecha(apartado.fecha_compromiso)} · "
            f"saldo {_dinero(apartado.saldo_pendiente)}",
            _rellenar(plantillas["layaway_reminder"], datos),
        )

    # Apartados liquidados que no se han entregado.
    desde_liquidado = momento - timedelta(days=reglas.dias_aviso_liquidado)
    for apartado in session.scalars(
        select(Apartado).where(
            Apartado.estado == EstadoApartado.LIQUIDADO,
            Apartado.liquidado_at.is_not(None),
            Apartado.liquidado_at >= desde_liquidado,
        )
    ).all():
        telefono = apartado.cliente.telefono if apartado.cliente is not None else None
        telefono = telefono or apartado.cliente_telefono
        datos = {
            "cliente": primer_nombre(apartado.cliente_nombre),
            "folio": apartado.folio,
            "fecha_compromiso": _fecha(apartado.fecha_compromiso),
        }
        agregar(
            f"{AVISO_APARTADO_LIQUIDADO}:{apartado.id}", AVISO_APARTADO_LIQUIDADO, apartado.cliente_id,
            apartado.cliente_nombre, telefono,
            f"✅ Apartado {apartado.folio} liquidado, listo para recoger",
            _rellenar(plantillas["layaway_liquidated"], datos),
        )

    # Gracias por la compra: desde el día siguiente. Una por clienta y día de
    # compra. Si esa compra le abonó Monedero no sale: el aviso del Monedero ya
    # le da las gracias. Tampoco a quien pidió BAJA (es más cortesía que
    # servicio y no la queremos molestar).
    hoy_tienda = inicio_del_dia(momento)
    desde_gracias = hoy_tienda - timedelta(days=reglas.dias_aviso_gracias)
    con_abono = set(
        session.scalars(
            select(MonederoMovimiento.libreta_venta_id).where(
                MonederoMovimiento.tipo == mon.CASHBACK,
                MonederoMovimiento.libreta_venta_id.is_not(None),
                MonederoMovimiento.created_at >= desde_gracias - timedelta(days=1),
            )
        ).all()
    )
    vistas: set[tuple[int, str]] = set()
    for venta, cliente in session.execute(
        select(LibretaVenta, Cliente)
        .join(Cliente, Cliente.id == LibretaVenta.cliente_id)
        .where(
            LibretaVenta.tipo == "venta",
            LibretaVenta.privado.is_(False),
            LibretaVenta.descuento_empleada.is_(False),
            LibretaVenta.created_at >= desde_gracias,
            LibretaVenta.created_at < hoy_tienda,
            Cliente.whatsapp_baja_en.is_(None),
        )
        .order_by(LibretaVenta.created_at)
    ).all():
        if venta.id in con_abono:
            continue
        dia = ahora(venta.created_at).astimezone(_zona()).date().isoformat()
        if (cliente.id, dia) in vistas:
            continue
        vistas.add((cliente.id, dia))
        agregar(
            f"{AVISO_GRACIAS_COMPRA}:{cliente.id}:{dia}", AVISO_GRACIAS_COMPRA, cliente.id, cliente.nombre,
            cliente.telefono,
            f"🙏 Gracias por su compra del {_fecha(venta.created_at)} ({_dinero(venta.monto_total)})",
            texto_gracias_compra(cliente.nombre, _saldo(session, cliente.id, momento)),
        )

    # Máximo `max_avisos_dia` por teléfono: los demás se posponen a mañana.
    salida: list[Aviso] = []
    cuenta = dict(avisos_hoy)
    for aviso in crudos:
        if cuenta.get(aviso.telefono, 0) >= reglas.max_avisos_dia:
            if avisos_hoy.get(aviso.telefono, 0) >= reglas.max_avisos_dia:
                razon = "Ya recibió su aviso de hoy; mándalo mañana."
            else:
                razon = "Tiene otro aviso arriba en la lista; uno al día."
            salida.append(replace(aviso, pospuesto=razon))
            continue
        cuenta[aviso.telefono] = cuenta.get(aviso.telefono, 0) + 1
        salida.append(aviso)
    return salida


def registrar_aviso(session, aviso: Aviso, *, estado: str, usuario_id: int,
                    momento: datetime | None = None) -> WhatsappMensaje:
    if estado == ENVIADO and aviso.pospuesto:
        raise CentroWhatsappError(aviso.pospuesto)
    return registrar(
        session,
        telefono=aviso.telefono,
        tipo=AVISO,
        clave=aviso.clave,
        estado=estado,
        usuario_id=usuario_id,
        cliente_id=aviso.cliente_id,
        texto=aviso.texto if estado == ENVIADO else "",
        momento=momento,
    )


# ─── Resumen para Telegram ──────────────────────────────────────────────

_NOMBRE_AVISO = {
    AVISO_MONEDERO_ABONO: "Monedero abonado",
    AVISO_MONEDERO_VENCE: "Monedero por vencer",
    AVISO_APARTADO_VENCE: "apartado por vencer",
    AVISO_APARTADO_LIQUIDADO: "apartado listo",
    AVISO_GRACIAS_COMPRA: "gracias por su compra",
}


def _desglose(avisos: list[Aviso]) -> str:
    cuenta: dict[str, int] = {}
    for a in avisos:
        cuenta[a.tipo] = cuenta.get(a.tipo, 0) + 1
    return ", ".join(f"{n} {_NOMBRE_AVISO.get(t, t)}" for t, n in cuenta.items())


def linea_avisos(session, momento: datetime | None = None) -> str:
    """Una línea para el recordatorio de mediodía: «📱 WhatsApp: 3 avisos por
    mandar (2 Monedero abonado, 1 apartado listo)». Vacía si no hay."""
    listos = [a for a in avisos_pendientes(session, momento) if not a.pospuesto]
    if not listos:
        return ""
    n = len(listos)
    return f"📱 WhatsApp: {n} aviso{'s' if n != 1 else ''} por mandar ({_desglose(listos)}) → Centro de WhatsApp"


def texto_resumen(session, momento: datetime | None = None) -> str:
    """Bloque «📱 WHATSAPP» del resumen diario por Telegram.

    Dice qué falta por mandar (avisos y campañas abiertas), qué se mandó hoy y
    si alguien pidió BAJA hoy. Vacío si no hay nada que contar: el resumen no
    se llena de ceros."""
    momento = ahora(momento)
    hoy = inicio_del_dia(momento)
    avisos = avisos_pendientes(session, momento)
    listos = [a for a in avisos if not a.pospuesto]
    pospuestos = len(avisos) - len(listos)

    hechos = session.execute(
        select(WhatsappMensaje.tipo, WhatsappMensaje.estado).where(WhatsappMensaje.created_at >= hoy)
    ).all()
    avisos_enviados = sum(1 for t, e in hechos if t == AVISO and e == ENVIADO)
    promos_enviadas = sum(1 for t, e in hechos if t == PROMOCION and e == ENVIADO)
    saltados = sum(1 for _, e in hechos if e == SALTADO)

    bajas_hoy = session.scalar(
        select(func.count()).select_from(Cliente).where(Cliente.whatsapp_baja_en >= hoy)
    ) or 0

    campanas = []
    for c in campanas_abiertas(session):
        try:
            avance = pendientes_de_campana(session, c.id, momento)
        except CentroWhatsappError:
            continue
        if avance.pendientes:
            campanas.append((c.nombre, len(avance.pendientes)))

    if not (listos or pospuestos or hechos or bajas_hoy or campanas):
        return ""

    lineas = ["📱 WHATSAPP"]
    if listos:
        lineas.append(f"• Por mandar: {len(listos)} aviso{'s' if len(listos) != 1 else ''} ({_desglose(listos)})")
    if pospuestos:
        lineas.append(f"• Para mañana: {pospuestos} (ya recibieron su aviso de hoy)")
    for nombre, faltan in campanas:
        lineas.append(f"• Campaña «{nombre}»: faltan {faltan}")
    if hechos:
        partes = []
        if avisos_enviados:
            partes.append(f"{avisos_enviados} aviso{'s' if avisos_enviados != 1 else ''}")
        if promos_enviadas:
            partes.append(f"{promos_enviadas} promo{'s' if promos_enviadas != 1 else ''}")
        enviado = " y ".join(partes) if partes else "nada"
        lineas.append(f"• Mandado hoy: {enviado}" + (f" · saltados {saltados}" if saltados else ""))
    if bajas_hoy:
        lineas.append(f"• ⚠️ Pidieron BAJA hoy: {bajas_hoy}")
    return "\n".join(lineas)


# ─── Una clienta (para su ficha) ────────────────────────────────────────


@dataclass(frozen=True)
class MensajeDeClienta:
    fecha: datetime | None
    tipo: str        # «Aviso» / «Promoción»
    que: str         # «Monedero abonado», «Campaña Regreso a clases»…
    estado: str      # «Enviado» / «Saltado»
    texto: str


def _que_es(clave: str, campanas: dict[int, str]) -> str:
    prefijo, _, resto = (clave or "").partition(":")
    if prefijo == "campana":
        try:
            return f"Campaña «{campanas[int(resto)]}»"
        except (KeyError, ValueError):
            return "Campaña"
    return _NOMBRE_AVISO.get(prefijo, prefijo).capitalize()


def historial_de_clienta(session, cliente: Cliente, limite: int = 200) -> list[MensajeDeClienta]:
    """Lo que se le ha mandado a esta clienta por el Centro (por su id o por
    su teléfono, que puede ser compartido), lo más reciente primero. Solo lee."""
    telefono = normalizar_telefono(cliente.telefono) if cliente.telefono else ""
    condicion = WhatsappMensaje.cliente_id == cliente.id
    if telefono:
        condicion = condicion | (WhatsappMensaje.telefono == telefono)
    filas = list(
        session.scalars(
            select(WhatsappMensaje).where(condicion)
            .order_by(WhatsappMensaje.created_at.desc(), WhatsappMensaje.id.desc()).limit(limite)
        ).all()
    )
    ids = {int(c) for c in (f.campana_id for f in filas) if c is not None}
    campanas = dict(
        session.execute(select(WhatsappCampana.id, WhatsappCampana.nombre).where(WhatsappCampana.id.in_(ids))).all()
    ) if ids else {}
    return [
        MensajeDeClienta(
            fecha=f.created_at,
            tipo="Promoción" if f.tipo == PROMOCION else "Aviso",
            que=_que_es(f.clave, campanas),
            estado="Enviado" if f.estado == ENVIADO else "Saltado",
            texto=" ".join((f.texto or "").split())[:160],
        )
        for f in filas
    ]
