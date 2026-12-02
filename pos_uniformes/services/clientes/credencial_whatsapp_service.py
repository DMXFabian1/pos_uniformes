"""Credencial de bienvenida por WhatsApp al dar de alta un cliente en el kiosko.

La empleada registra al cliente y el kiosko deja todo listo: la credencial
generada, el chat del cliente abierto en WhatsApp Web con el mensaje escrito
y la imagen copiada. Ella solo pega (Ctrl+V) y envía (Daniel, 2026-11-10:
«sin tantos clics»; «que usemos whatsapp web, no la app de escritorio»).

No manda nada solo: no hay API de WhatsApp Business. Desde 2026-12-02 el
mensaje explica sus beneficios y las reglas del Monedero (Daniel: «explicándole
los términos y los beneficios … quiero que el cliente se sienta respetado»).
Los % salen de la configuración del momento, nunca escritos a mano.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

import logging
logger = logging.getLogger(__name__)

NEGOCIO_POR_OMISION = "Maximoda"
#: Lo mismo que `monedero_service.MESES_VIGENCIA` (no se importa aquí para que
#: armar el texto no cargue la base); una prueba vigila que coincidan.
MESES_VIGENCIA = 12


class SinTelefonoParaWhatsappError(ValueError):
    """La ficha no tiene un teléfono que sirva para WhatsApp."""


def normalizar_telefono(telefono: str | None) -> str:
    """El número como lo pide WhatsApp: con 52 y sin el 1 viejo de celular.

    Si no son 10 dígitos de México (ni 52 + 10), regresa "".
    """
    digitos = "".join(ch for ch in (telefono or "") if ch.isdigit())
    if len(digitos) == 13 and digitos.startswith("521"):
        digitos = "52" + digitos[3:]
    if len(digitos) == 10:
        return "52" + digitos
    if len(digitos) == 12 and digitos.startswith("52"):
        return digitos
    return ""


@dataclass(frozen=True)
class Beneficios:
    """Lo que el mensaje le explica al cliente de su Monedero (2026-12-02).

    Sale de la configuración de ESE momento (el % del programa, la mitad con
    tarjeta, el gasto para subir a Leal): si el dueño cambia un %, el mensaje
    cambia solo. Sin Monedero encendido no hay beneficios que contar."""

    tasa: Decimal
    tasa_tarjeta: Decimal
    permite_descuento: bool = False
    #: Club → Leal: a qué programa sube, con qué % y con cuánto gasto al año.
    sube_a: str | None = None
    sube_tasa: Decimal | None = None
    sube_con: Decimal | None = None


def _pct(valor: Decimal) -> str:
    """5.00 → «5», 2.50 → «2.5»."""
    texto = f"{Decimal(valor).normalize():f}"
    return texto.rstrip("0").rstrip(".") if "." in texto else texto


def _pesos(valor: Decimal) -> str:
    return f"${Decimal(valor):,.0f}"


def _linea_subir(b: Beneficios) -> str:
    if not (b.sube_a and b.sube_tasa and b.sube_con):
        return ""
    if b.sube_tasa == b.tasa * 2:
        premio = f"¡tu Monedero se duplica al *{_pct(b.sube_tasa)}%*! 🌟"
    else:
        premio = f"tu Monedero sube al *{_pct(b.sube_tasa)}%* 🌟"
    return (
        f"🚀 *¡Sube de nivel!* Junta {_pesos(b.sube_con)} en compras a precio normal en un año y pasas "
        f"automáticamente a *{b.sube_a}*: {premio}\n"
    )


def _linea_descuento(b: Beneficios) -> str:
    return "🏷️ Si lo prefieres, puedes cambiar tu % por descuento directo en tu compra.\n" if b.permite_descuento else ""


def mensaje_bienvenida(
    nombre: str,
    codigo: str,
    negocio: str = NEGOCIO_POR_OMISION,
    programa: str | None = None,
    beneficios: Beneficios | None = None,
) -> str:
    """Bienvenida con sus beneficios y las reglas claras, con un tono que haga
    sentir respetado al cliente (Daniel, 2026-12-02)."""
    pila = _pila(nombre)
    marca = _marca(negocio)
    texto = f"¡Hola, {pila}! 👋\nTe damos la bienvenida a *{marca}* 💜 Gracias por tu confianza.\n\n"
    if programa:
        texto += f"🎉 Ya eres parte de *{programa}*. Aquí está tu credencial 🪪 y tu código es *{codigo}*.\n"
    else:
        texto += f"Aquí está tu credencial 🪪 y tu código es *{codigo}*.\n"
    if beneficios is not None:
        b = beneficios
        texto += (
            "\n✨ *Tus beneficios*\n"
            f"💰 En cada compra te regresamos el *{_pct(b.tasa)}%* a tu Monedero, para usarlo en tus siguientes compras.\n"
            "🛍️ Puedes pagar con tu saldo todo o una parte de tu compra.\n"
            f"{_linea_descuento(b)}{_linea_subir(b)}"
            "\n📌 *Para que lo tengas claro*\n"
            f"💳 Si pagas con tarjeta, se abona la mitad ({_pct(b.tasa_tarjeta)}%).\n"
            "🏷️ Las prendas en Oferta o Liquidación no suman al Monedero.\n"
            f"🗓️ Cada abono dura {MESES_VIGENCIA} meses desde tu compra.\n"
            "🔒 Para usar tu saldo te pediremos los últimos 4 dígitos de tu teléfono: así solo tú puedes usarlo.\n"
        )
    texto += (
        "📲 Muestra esta credencial o di tu código al pagar.\n\n"
        f"Gracias por elegirnos, {pila}. Aquí estamos para atenderte 🙌"
    )
    return texto


def mensaje_reenvio(
    nombre: str,
    codigo: str,
    negocio: str = NEGOCIO_POR_OMISION,
    programa: str | None = None,
    beneficios: Beneficios | None = None,
) -> str:
    """Para el cliente que perdió su credencial (Daniel, 2026-11-10): corto y
    con el programa en que está HOY (2026-12-02)."""
    pila = _pila(nombre)
    marca = _marca(negocio)
    texto = f"¡Hola, {pila}! 👋\nTe reenviamos tu credencial de cliente de *{marca}* 🪪 Tu código es *{codigo}*.\n"
    if programa and beneficios is not None:
        b = beneficios
        texto += (
            f"\n💎 Eres parte de *{programa}*: ganas el *{_pct(b.tasa)}%* en tu Monedero en cada compra "
            f"({_pct(b.tasa_tarjeta)}% si pagas con tarjeta).\n"
            f"{_linea_descuento(b)}{_linea_subir(b)}"
        )
    elif programa:
        texto += f"\n💎 Eres parte de *{programa}*.\n"
    texto += "\n📲 Muéstrala o di tu código al pagar. ¡Gracias por seguir con nosotros! 🙌"
    return texto


def _pila(nombre: str) -> str:
    return (nombre or "").strip().split(" ")[0] or "hola"


def _marca(negocio: str | None) -> str:
    return ((negocio or "").strip() or NEGOCIO_POR_OMISION).upper()


def enlace_web(telefono_wa: str, mensaje: str) -> str:
    """WhatsApp Web con el chat del cliente y el texto ya escrito."""
    return f"https://web.whatsapp.com/send?phone={telefono_wa}&text={quote(mensaje)}"


@dataclass(frozen=True)
class EnvioCredencial:
    cliente_id: int
    nombre: str
    codigo: str
    telefono_wa: str
    mensaje: str
    imagen: Path
    url_web: str
    #: El programa en que ya quedó (Maximoda Club al registrarse), o None.
    programa: str | None = None


def preparar(
    session, cliente_id: int, *, render=None, negocio: str | None = None, reenvio: bool = False
) -> EnvioCredencial:
    """Genera la credencial del cliente y arma el mensaje y los enlaces.

    `render(cliente) -> Path` es inyectable para las pruebas. Por omisión es
    `CustomerCardService.render_for_client`, que no escribe en la ficha.
    """
    from pos_uniformes.database.models import Cliente

    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        raise ValueError("No se encontró al cliente.")
    telefono_wa = normalizar_telefono(cliente.telefono)
    if not telefono_wa:
        raise SinTelefonoParaWhatsappError("El cliente no tiene un teléfono de 10 dígitos para WhatsApp.")
    if render is None:
        from pos_uniformes.services.clientes.customer_card_service import CustomerCardService

        render = CustomerCardService.render_for_client
    imagen = Path(render(cliente))
    if negocio is None:
        negocio = _nombre_del_negocio(session)
    programa = _programa_activo(session, int(cliente.id))
    beneficios = _beneficios(session, int(cliente.id))
    redactar = mensaje_reenvio if reenvio else mensaje_bienvenida
    mensaje = redactar(cliente.nombre, cliente.codigo_cliente, negocio, programa, beneficios)
    return EnvioCredencial(
        cliente_id=int(cliente.id),
        nombre=str(cliente.nombre),
        codigo=str(cliente.codigo_cliente),
        telefono_wa=telefono_wa,
        mensaje=mensaje,
        imagen=imagen,
        url_web=enlace_web(telefono_wa, mensaje),
        programa=programa,
    )


def _programa_activo(session, cliente_id: int) -> str | None:
    try:
        from pos_uniformes.services.fidelizacion import membresia_service

        estado = membresia_service.estado_de_cliente(session, cliente_id)
        return str(estado.activa.programa.nombre) if estado.activa is not None else None
    except Exception:  # noqa: BLE001 - es adorno del mensaje; sin él va sin programa
        logger.debug("Error ignorado en _programa_activo", exc_info=True)
        return None


def _beneficios(session, cliente_id: int) -> Beneficios | None:
    """Los beneficios de su programa de hoy, o None (Monedero apagado, sin
    programa, o algo falló: entonces el mensaje va sin ellos)."""
    try:
        from sqlalchemy import select

        from pos_uniformes.database.models import ConfiguracionNegocio, Programa
        from pos_uniformes.services.fidelizacion import membresia_service, monedero_service

        tasa = monedero_service.tasa_para_cliente(session, cliente_id)
        if tasa is None:
            return None
        programa = monedero_service.programa_en(session, cliente_id)
        sube_a = sube_tasa = sube_con = None
        if programa is not None and programa.clave == "CLUB":
            leal = session.scalars(
                select(Programa).where(Programa.clave == "LEAL", Programa.estado == membresia_service.PROGRAMA_ACTIVO)
            ).first()
            config = session.scalars(select(ConfiguracionNegocio).limit(1)).first()
            if leal is not None and Decimal(str(leal.tasa_monedero or 0)) > tasa:
                sube_a = str(leal.nombre)
                sube_tasa = Decimal(str(leal.tasa_monedero))
                sube_con = Decimal(str(getattr(config, "leal_spend_threshold", None) or "3000"))
        return Beneficios(
            tasa=tasa,
            tasa_tarjeta=monedero_service.tasa_segun_pago(tasa, True),
            permite_descuento=bool(getattr(programa, "permite_descuento", False)),
            sube_a=sube_a,
            sube_tasa=sube_tasa,
            sube_con=sube_con,
        )
    except Exception:  # noqa: BLE001 - sin beneficios el mensaje sigue saliendo
        logger.warning("Credencial: no se pudieron leer los beneficios del cliente %s", cliente_id, exc_info=True)
        return None


def _nombre_del_negocio(session) -> str:
    try:
        from pos_uniformes.services.negocio.business_settings_service import BusinessSettingsService

        config = BusinessSettingsService.get_or_create(session)
        return str(config.nombre_negocio or NEGOCIO_POR_OMISION)
    except Exception:  # noqa: BLE001 - el nombre es adorno; sin él va el de siempre
        return NEGOCIO_POR_OMISION
