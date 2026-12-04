"""El WhatsApp a la clienta cuando el dueño liga su venta (2026-12-04).

Dany: «me gustaría que cada que ligue saldo le llegue un mensaje automático a
los clientes». Eligió (tarjeta, 4 dic) «WhatsApp del kiosko, un toque»: al
ligar se abre el chat de la clienta en el WhatsApp del programa con este
mensaje ya escrito, y él da Enviar. Nada se manda solo: igual que la
credencial, sin API (decisión de 2026-11-10).

Aquí solo se arma el texto y el enlace. Abrir la ventana es de la UI
(`ui/helpers/abrir_consultas.abrir_whatsapp_web`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pos_uniformes.services.clientes.credencial_whatsapp_service import (
    _marca,
    _nombre_del_negocio,
    _pila,
    enlace_web,
)
from pos_uniformes.services.clientes.telefono import normalizar_telefono
from pos_uniformes.services.fidelizacion import monedero_service as mon

_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


@dataclass(frozen=True)
class AvisoMonedero:
    cliente_id: int
    nombre: str
    mensaje: str
    url_web: str


def _dia(momento: datetime | None) -> str:
    if momento is None:
        return ""
    local = momento.astimezone() if momento.tzinfo else momento
    return f"{local.day} de {_MESES[local.month - 1]}"


def mensaje_monedero_ligado(
    nombre: str,
    codigo: str,
    abono: Decimal,
    disponible: Decimal,
    fecha_venta: datetime | None,
    negocio: str | None,
) -> str:
    """El texto del aviso. Corto, sin promociones: es un aviso de su saldo."""
    cuando = _dia(fecha_venta)
    compra = f"Tu compra del {cuando}" if cuando else "Tu compra"
    return (
        f"¡Hola {_pila(nombre)}! 👋\n"
        f"{compra} en {_marca(negocio)} ya sumó *${abono:,.2f}* a tu Monedero. 🎉\n"
        f"Saldo disponible: *${disponible:,.2f}*. Úsalo en tu próxima compra; "
        f"cada abono vence a los {mon.MESES_VIGENCIA} meses.\n"
        f"Al pagar, da tu código {codigo} y te pediremos los últimos 4 dígitos de tu teléfono."
    )


def preparar(session, *, cliente_id: int, abono, venta_id: int) -> AvisoMonedero | None:
    """El aviso listo para abrir, o None si no hay qué avisar (no ganó
    Monedero) o la clienta no tiene un teléfono de 10 dígitos."""
    from pos_uniformes.database.models import Cliente, LibretaVenta

    abono = Decimal(str(abono or 0))
    if abono <= 0:
        return None
    cliente = session.get(Cliente, int(cliente_id))
    if cliente is None:
        return None
    telefono = normalizar_telefono(cliente.telefono)
    if not telefono:
        return None
    venta = session.get(LibretaVenta, int(venta_id))
    disponible = mon.resumen_cliente(session, int(cliente.id)).disponible
    mensaje = mensaje_monedero_ligado(
        cliente.nombre,
        cliente.codigo_cliente,
        abono,
        Decimal(str(disponible)),
        venta.created_at if venta is not None else None,
        _nombre_del_negocio(session),
    )
    return AvisoMonedero(
        cliente_id=int(cliente.id), nombre=str(cliente.nombre), mensaje=mensaje, url_web=enlace_web(telefono, mensaje)
    )
