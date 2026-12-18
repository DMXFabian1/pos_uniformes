"""Cambios de prenda desde la venta (folio del ticket).

Daniel (2026-11-12): «para registrar cambios y salidas, y si hay diferencia
que se vaya a Monedero, o en caso de que el cliente deba pagar diferencia;
también para que los inventarios cuadren, porque entra ropa y sale otra».

Reglas que eligió Daniel (2026-11-12):

1. Lo que regresa vale **lo que pagó** en esa venta (con sus descuentos y
   redondeo), no el precio de hoy.
2. El Monedero que ganó por lo que regresa **se le quita**: se descuenta de
   lo que se le reconoce (si ya lo gastó, igual se descuenta de aquí).
3. Si queda **a favor del cliente**, va a su Monedero. Sin cliente registrado
   hay que identificarlo o darlo de alta antes de cerrar el cambio.
4. **15 días** (lo que dice el ticket). Después, solo si el dueño lo autoriza.
5. (2026-11-12, Daniel: «solucionemos estos») Lo vendido en **Liquidación**
   no se regresa: el ticket dice «sin cambios ni devoluciones» y ahora el
   sistema hace lo mismo. Solo el dueño lo puede autorizar (p. ej. una prenda
   defectuosa), con la misma autorización que el plazo vencido. Lo de Oferta
   sí se cambia, y llevarse algo en Liquidación en un cambio sí se puede.
   Ventas viejas sin el tipo de rebaja (`"rebaja"` vacío o `true`): no se
   sabe si fue Liquidación, así que se dejan cambiar.

Lo que se lleva vale el precio de hoy (con su Oferta o Liquidación si la
tiene). Lo que paga de diferencia se redondea como cualquier cobro (R1).

6. (2026-11-12, Daniel: «Sí, que no aplique») Promo 3pz y E7: la playera a
   $100 solo va con un pants base que no está rebajado. Si en el cambio se
   regresa el pants base de la promo y se lleva un Pants 2pz deportivo en
   Oferta o Liquidación, la playera que se queda pierde la promo: se cobra la
   diferencia contra su precio normal (`cargo_promo_3pz`).

7. (2026-12-02, Daniel: «te doy libertad») Saldo a favor con el dueño: si
   lo que queda a favor pasa de $300 (`TOPE_A_FAVOR_SIN_DUENO`) o iría a un
   cliente distinto al de la venta, hace falta el gafete y el PIN del dueño
   (`razon_saldo_con_dueno`). Antes, dentro de los 15 días, regresar todo sin
   llevarse nada pasaba la venta entera al Monedero sin autorización.

8. (2026-12-18, Daniel: un cambio con $1 a favor y la venta sin cliente no
   se pudo terminar, ni con su gafete) Venta sin cliente y poco a favor: hasta
   $50 (`TOPE_A_FAVOR_SIN_CLIENTE`; Daniel: «sube hasta 50, más de eso ya
   necesita mi autorización») el cambio se cierra parejo, sin pedir
   cliente ni dueño, y queda anotado en el cálculo («a_favor_sin_abonar»).
   Arriba de $50, o se elige al cliente para abonarle, o el dueño autoriza
   cerrarlo sin abonar (`saldo_sin_abonar`). Elegir cliente sigue igual.

9. (2026-12-18) La diferencia que paga se puede cobrar en efectivo, tarjeta
   o transferencia (`pago_transferencia`, igual que la venta desde el #158).

En la Libreta queda una operación tipo «cambio»: su monto es la diferencia
que entró al cajón (el corte la cuenta como dinero de venta), sin piezas ni
comisiones (no es una venta nueva). El stock se mueve con su referencia: lo
que regresa entra (CANCELACION_VENTA) y lo que se lleva sale (SALIDA_VENTA).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import select

from pos_uniformes.database.models import LibretaVenta

logger = logging.getLogger(__name__)

TIPO = "cambio"
PLAZO_DIAS = 15
ENTRA, SALE = "entra", "sale"
_CENT = Decimal("0.01")
_CERO = Decimal("0.00")


class CambioError(ValueError):
    """El cambio no se puede hacer así (el texto se le enseña a la empleada)."""


class FueraDePlazo(CambioError):
    """Pasaron más de 15 días: solo con autorización del dueño."""


class EnLiquidacion(CambioError):
    """Regresa una prenda vendida en Liquidación: solo con autorización del dueño."""


MENSAJE_LIQUIDACION = "Las prendas en Liquidación no tienen cambio ni devolución. Solo el dueño lo puede autorizar."


class NecesitaCliente(CambioError):
    """Queda saldo a favor y la venta no tiene cliente: hay que identificarlo."""


class SaldoNecesitaDueno(CambioError):
    """El saldo a favor pasa del tope o va a otro cliente: solo con el dueño."""


#: Lo más que puede ir a Monedero en un cambio sin el gafete del dueño
#: (Daniel, 2026-12-02: «te doy libertad, no había pensado en cómo gestionar
#: las devoluciones»). Un cambio de talla queda parejo y no lo toca; lo que
#: pasa de aquí es, en la práctica, una devolución convertida en saldo.
TOPE_A_FAVOR_SIN_DUENO = Decimal("300.00")

#: Lo más que puede quedar a favor en un cambio de una venta SIN cliente y
#: cerrarse parejo sin pedir nada (Daniel, 2026-12-18: un cambio con $1 a
#: favor no se pudo terminar; «sube hasta 50, más de eso ya necesita mi
#: autorización»). Arriba de esto: cliente o gafete del dueño.
TOPE_A_FAVOR_SIN_CLIENTE = Decimal("50.00")


def saldo_sin_abonar(a_favor, cliente_id, autorizo_dueno: bool = False) -> bool:
    """¿Lo que queda a favor se queda sin abonar (el cambio cierra parejo)? (pura)

    Solo cuando no hay cliente a quién abonarlo: hasta
    `TOPE_A_FAVOR_SIN_CLIENTE` sin pedir nada; arriba, solo si el dueño lo
    autorizó. Con cliente, lo a favor siempre va a su Monedero."""
    a_favor = _d(a_favor)
    if a_favor <= 0 or cliente_id is not None:
        return False
    return a_favor <= TOPE_A_FAVOR_SIN_CLIENTE or bool(autorizo_dueno)


def mensaje_sin_cliente(a_favor) -> str:
    """El aviso cuando queda más del tope a favor y la venta no tiene cliente."""
    return (
        f"Le quedan ${_d(a_favor):,.2f} a favor y la venta no tiene cliente: "
        "elígelo o dalo de alta para abonarlo a su Monedero, "
        "o que el dueño autorice cerrarlo sin abonar."
    )


def razon_saldo_con_dueno(
    a_favor, cliente_venta_id, cliente_destino_id, estado_monedero_destino: str | None = None
) -> str | None:
    """Por qué el saldo a favor de un cambio necesita al dueño, o None (pura).

    Tres casos (2026-12-02, revisión del Monedero):
    1. Lo que queda a favor pasa de `TOPE_A_FAVOR_SIN_DUENO`: regresar
       prendas sin llevarse casi nada vuelve la venta saldo.
    2. La venta tenía cliente y el saldo iría a OTRO: el saldo es de quien
       compró. Si la venta no tenía cliente, se identifica a quien vino
       (eso ya lo pedía `NecesitaCliente`) y basta con el tope.
    3. El Monedero de quien recibe está bloqueado o cerrado (hueco 7): el
       saldo entraría a un monedero que no se puede usar y nadie lo notaría.
       `estado_monedero_destino` None = todavía no tiene monedero (se crea
       activo al abonar)."""
    a_favor = _d(a_favor)
    if a_favor <= 0:
        return None
    estado = str(estado_monedero_destino or "").strip().lower()
    if estado and estado != "activo":
        return f"El Monedero de este cliente está {estado}: el saldo a favor solo con autorización del dueño."
    if a_favor > TOPE_A_FAVOR_SIN_DUENO:
        return (
            f"Quedan ${a_favor:,.2f} a favor: más de ${TOPE_A_FAVOR_SIN_DUENO:,.0f} "
            "a Monedero solo con autorización del dueño."
        )
    if cliente_venta_id is not None and cliente_destino_id is not None \
            and int(cliente_destino_id) != int(cliente_venta_id):
        return "El saldo iría a otro cliente, no al de la venta: solo con autorización del dueño."
    return None


def _d(valor) -> Decimal:
    return Decimal(str(valor if valor not in (None, "") else 0))


# ─── Lo que se vendió y cuánto vale cada pieza ───────────────────────────


@dataclass(frozen=True)
class RenglonVendido:
    renglon: int            # posición en el detalle de la venta
    sku: str
    nombre: str
    talla: str
    vendidas: int
    ya_cambiadas: int
    valor_pieza: Decimal    # lo que pagó por pieza (con descuentos y redondeo)
    rebajada: bool          # Oferta/Liquidación: no generó Monedero
    liquidacion: bool = False   # vendida en Liquidación: sin cambio (salvo el dueño)
    rol_3pz: str = ""           # "base" | "playera" de la promo 3pz, o vacío
    precio_normal: Decimal | None = None   # de la playera en promo: su precio de hoy
    playera_sin_monedero: bool = False     # playera 3pz que no generó Monedero (2026-11-13)

    @property
    def disponibles(self) -> int:
        return max(self.vendidas - self.ya_cambiadas, 0)

    @property
    def sin_monedero(self) -> bool:
        """No generó Monedero en esa venta: rebajada o la playera a $100 del 3pz."""
        return self.rebajada or self.playera_sin_monedero


def vendida_en_liquidacion(linea: dict) -> bool:
    """¿Este renglón de la venta se vendió en Liquidación? (2026-11-12)

    Solo cuenta si el detalle lo dice («liquidacion»). Si dice «oferta», o
    es una venta vieja que solo trae `true` o nada, no se sabe: se permite."""
    from pos_uniformes.services.rebaja_service import LIQUIDACION

    return str(linea.get("rebaja") or "").strip().lower() == LIQUIDACION


def liquidacion_que_regresa(renglones: list[RenglonVendido], regresa: dict[int, int]) -> list[RenglonVendido]:
    """Los renglones en Liquidación que se intentan regresar (regla pura)."""
    return [renglones[int(i)] for i, q in regresa.items()
            if int(q) > 0 and 0 <= int(i) < len(renglones) and renglones[int(i)].liquidacion]


def _precio_cobrado(linea: dict, venta) -> Decimal:
    """El precio por pieza ya con su descuento (antes del redondeo)."""
    precio = _d(linea.get("precio"))
    pct = linea.get("desc_empleada_pct")
    if pct in (None, "") and getattr(venta, "descuento_programa", None) and not linea.get("rebaja") \
            and not linea.get("promo_3pz"):
        pct = venta.descuento_programa
    if pct not in (None, ""):
        precio = precio * (Decimal(100) - _d(pct)) / Decimal(100)
    return precio


def valores_por_pieza(venta) -> list[Decimal]:
    """Lo que pagó por pieza en cada renglón. Se reparte el total cobrado
    (con redondeo) en proporción, así la suma cuadra con lo que pagó."""
    detalle = list(venta.detalle or [])
    brutos = [_precio_cobrado(l, venta) for l in detalle]
    cantidades = [int(l.get("cantidad", 0) or 0) for l in detalle]
    suma = sum((b * q for b, q in zip(brutos, cantidades)), Decimal(0))
    total = _d(venta.monto_total)
    if suma <= 0:
        return [_CERO for _ in detalle]
    factor = total / suma
    return [b * factor for b in brutos]


def cambios_de_venta(session, venta) -> list[LibretaVenta]:
    """Los cambios que ya se hicieron sobre esta venta."""
    filas = session.scalars(
        select(LibretaVenta).where(LibretaVenta.tipo == TIPO, LibretaVenta.created_at >= venta.created_at)
    ).all()
    return [f for f in filas if ((f.calculo or {}).get("cambio") or {}).get("venta_id") == venta.id]


# ─── Promo 3pz en el cambio (E7, 2026-11-12: «Sí, que no aplique») ───────

#: La marca que el kiosko le pone a lo que se lleva cuando es un Pants 2pz
#: deportivo (el que puede ser base de la promo 3pz).
LLAVE_PANTS_3PZ = "pants_2pz_deportivo"
BASE_3PZ, PLAYERA_3PZ = "base", "playera"
MENSAJE_PROMO_3PZ = "La playera iba en promo con ese pants: el pants nuevo está en {}, la playera se cobra a precio normal."


def roles_promo_3pz(detalle: list[dict], calculo: dict | None) -> list[str]:
    """Qué renglón de la venta fue el pants base y cuál la playera de la promo.

    La Libreta marca `promo_3pz` solo con mayoreo; la fotografía del motor
    (`calculo.entrada.lineas`) lo trae siempre, ligado por `linea_uid`. La
    playera se reconoce por su nombre («… (promo 3pz)»). Sin ninguna de las
    dos marcas, el renglón no es de la promo."""
    from pos_uniformes.services.deportivo.sports_uniform_pricing_service import PROMO_NAME_SUFFIX

    lineas = (((calculo or {}).get("entrada") or {}).get("lineas")) or []
    uids_3pz = {str(l.get("linea_uid")) for l in lineas if isinstance(l, dict) and l.get("promo_3pz")}
    roles = []
    for l in detalle:
        playera = str(l.get("nombre") or "").endswith(PROMO_NAME_SUFFIX)
        es_3pz = playera or bool(l.get("promo_3pz")) or (bool(l.get("linea_uid")) and str(l["linea_uid"]) in uids_3pz)
        roles.append(PLAYERA_3PZ if playera else BASE_3PZ if es_3pz else "")
    return roles


def playeras_sin_monedero(detalle: list[dict], calculo: dict | None, roles: list[str],
                          vendida_en: datetime | None = None,
                          sin_foto: bool | None = None) -> list[bool]:
    """Qué playeras de la promo 3pz NO generaron Monedero en esa venta (pura).

    Daniel (2026-11-13): «Solo la playera». Para no quitarle de más ni de
    menos al regresar algo, se sigue lo que de verdad pasó en la venta:
    - Con fotografía del motor, lo dice el motivo `3PZ_PLAYERA_SIN_MONEDERO`
      de su línea (las fotografías de antes no lo traen: esa playera ganó).
      Se lee el mismo cálculo que usa el abono (`monedero_service.
      _base_de_la_fotografia`): primero el del servidor, pero saltándose uno
      sin la parte del Monedero (bloqueado, p. ej. cliente inactivo al
      recalcular: ahí el motor no marca la playera y el abono sale del
      cálculo del kiosko).
    - Sin fotografía, la cuenta de antes (`base_cashback_legada`): `sin_foto`
      si se sabe con cuál cuenta se abonó (`playera_sin_monedero_segun_abono`);
      si no, por fecha: desde el 13/11/2026 la playera no gana."""
    from pos_uniformes.services.beneficios.motivos import TRES_PZ_PLAYERA_SIN_MONEDERO
    from pos_uniformes.services.deportivo.sports_uniform_pricing_service import playera_3pz_sin_monedero_en

    motivos_por_uid: dict[str, set] = {}
    hay_foto = False
    calculo = calculo if isinstance(calculo, dict) else {}
    servidor = calculo.get("servidor")
    for calc in (servidor.get("calculo") if isinstance(servidor, dict) else None, calculo.get("calculo")):
        lineas = calc.get("lineas") if isinstance(calc, dict) else None
        if not isinstance(lineas, list) or not lineas:
            continue
        parte = calc.get("monedero")
        if not isinstance(parte, dict) or parte.get("base") in (None, ""):
            continue  # bloqueado: el abono no sale de este cálculo
        hay_foto = True
        for linea in lineas:
            if not isinstance(linea, dict):
                continue
            for origen in linea.get("lineas_origen") or ():
                if isinstance(origen, (list, tuple)) and origen:
                    motivos_por_uid.setdefault(str(origen[0]), set(linea.get("motivos") or ()))
        break
    regla_nueva = playera_3pz_sin_monedero_en(vendida_en) if sin_foto is None else bool(sin_foto)
    salida = []
    for l, rol in zip(detalle, roles):
        if rol != PLAYERA_3PZ or l.get("rebaja"):
            salida.append(False)
            continue
        uid = str(l.get("linea_uid") or "")
        if hay_foto and uid in motivos_por_uid:
            salida.append(TRES_PZ_PLAYERA_SIN_MONEDERO in motivos_por_uid[uid])
        else:
            salida.append(regla_nueva)
    return salida


def playera_sin_monedero_segun_abono(session, venta) -> bool | None:
    """Venta sin fotografía: ¿se abonó SIN la playera 3pz? (2026-11-13)

    La regla rige desde que se instaló, no desde las 00:00 del 13/11: una
    venta de ese día abonada antes por el servidor viejo sí ganó por la
    playera. El movimiento de cashback guarda la base con la que se abonó
    (`base_calculo`); se compara con las dos cuentas de antes. None si no
    hay abono con base o no se distingue (se usa la fecha)."""
    from pos_uniformes.services.fidelizacion import monedero_service as mon

    bases = [m.base_calculo for m in mon.movimientos_de_operacion(session, venta.id)
             if m.tipo == mon.CASHBACK and m.base_calculo is not None]
    if not bases:
        return None
    base = _d(bases[0]).quantize(_CENT)
    con = mon.base_cashback_legada(venta, excluir_playeras=False)[0].quantize(_CENT)
    sin = mon.base_cashback_legada(venta, excluir_playeras=True)[0].quantize(_CENT)
    if con == sin:
        return None
    if base == con:
        return False
    if base == sin:
        return True
    return None


def _pants_rebajados_que_lleva(lleva: list[dict]) -> int:
    from pos_uniformes.services.rebaja_service import es_rebajado

    return sum(int(it.get("cantidad", 0) or 0) for it in lleva if it.get(LLAVE_PANTS_3PZ) and es_rebajado(it))


def cargo_promo_3pz(renglones: list[RenglonVendido], regresa: dict[int, int], lleva: list[dict]) -> Decimal:
    """Lo que se cobra porque la playera de la promo pierde la promo (pura).

    Por cada pants base que regresa y se cambia por un Pants 2pz deportivo
    rebajado, una playera en promo que se queda se cobra a su precio normal:
    la diferencia contra lo que pagó por ella. Si se regresa el pants por uno
    a precio normal (o la playera también regresa), no cambia nada."""
    bases = sum(int(q) for i, q in regresa.items()
                if 0 <= int(i) < len(renglones) and renglones[int(i)].rol_3pz == BASE_3PZ)
    piezas = min(bases, _pants_rebajados_que_lleva(lleva))
    cargo = _CERO
    for r in renglones:
        if piezas <= 0:
            break
        if r.rol_3pz != PLAYERA_3PZ or r.precio_normal is None:
            continue
        k = min(piezas, max(r.disponibles - int(regresa.get(r.renglon, 0)), 0))
        piezas -= k
        cargo += max(r.precio_normal - r.valor_pieza, _CERO) * k
    return cargo.quantize(_CENT)


def aviso_promo_3pz(renglones: list[RenglonVendido], regresa: dict[int, int], lleva: list[dict]) -> str:
    """El texto corto para la empleada cuando hay cargo de la promo 3pz."""
    from pos_uniformes.services.rebaja_service import ETIQUETAS, LLAVE, es_rebajado

    if cargo_promo_3pz(renglones, regresa, lleva) <= 0:
        return ""
    pants = next(it for it in lleva if it.get(LLAVE_PANTS_3PZ) and es_rebajado(it))
    return MENSAJE_PROMO_3PZ.format(ETIQUETAS.get(str(pants.get(LLAVE) or ""), "Oferta"))


def _precios_normales(session, skus: set[str]) -> dict[str, Decimal]:
    from pos_uniformes.database.models import Variante

    if not skus:
        return {}
    filas = session.execute(select(Variante.sku, Variante.precio_venta).where(Variante.sku.in_(skus))).all()
    return {str(sku): _d(precio) for sku, precio in filas}


def renglones_vendidos(session, venta) -> list[RenglonVendido]:
    ya: dict[int, int] = {}
    for c in cambios_de_venta(session, venta):
        for l in c.detalle or []:
            if l.get("cambio") == ENTRA:
                r = int(l.get("renglon", -1))
                ya[r] = ya.get(r, 0) + int(l.get("cantidad", 0) or 0)
    valores = valores_por_pieza(venta)
    detalle = list(venta.detalle or [])
    calculo = venta.calculo if isinstance(venta.calculo, dict) else None
    roles = roles_promo_3pz(detalle, calculo)
    sin_foto = playera_sin_monedero_segun_abono(session, venta) if PLAYERA_3PZ in roles else None
    sin_monedero = playeras_sin_monedero(detalle, calculo, roles, getattr(venta, "created_at", None), sin_foto)
    normales = _precios_normales(
        session, {str(l.get("sku", "")) for l, rol in zip(detalle, roles) if rol == PLAYERA_3PZ}
    )
    return [
        RenglonVendido(
            renglon=i, sku=str(l.get("sku", "")), nombre=str(l.get("nombre", "")), talla=str(l.get("talla", "")),
            vendidas=int(l.get("cantidad", 0) or 0), ya_cambiadas=ya.get(i, 0), valor_pieza=valores[i],
            rebajada=bool(l.get("rebaja")), liquidacion=vendida_en_liquidacion(l),
            rol_3pz=roles[i], precio_normal=normales.get(str(l.get("sku", ""))) if roles[i] == PLAYERA_3PZ else None,
            playera_sin_monedero=sin_monedero[i],
        )
        for i, l in enumerate(detalle)
    ]


# ─── La cuenta del cambio (pura) ─────────────────────────────────────────


@dataclass(frozen=True)
class Cuenta:
    valor_regresa: Decimal       # lo que pagó por lo que regresa
    cashback_quitado: Decimal    # el Monedero que había ganado por eso
    reconocido: Decimal          # valor_regresa − cashback_quitado
    valor_lleva: Decimal         # lo nuevo, a precio de hoy
    a_pagar: Decimal             # lo que paga de diferencia (redondeado)
    a_favor: Decimal             # lo que va a su Monedero
    cargo_promo_3pz: Decimal = _CERO   # la playera que pierde la promo 3pz (E7)


def cuenta(valor_regresa: Decimal, cashback_quitado: Decimal, valor_lleva: Decimal,
           cargo_promo_3pz: Decimal = _CERO) -> Cuenta:
    from pos_uniformes.services.beneficios.reparto import redondeo_tienda

    valor_regresa = valor_regresa.quantize(_CENT)
    cashback_quitado = min(cashback_quitado.quantize(_CENT), valor_regresa)
    reconocido = valor_regresa - cashback_quitado
    valor_lleva = valor_lleva.quantize(_CENT)
    cargo_promo_3pz = max(cargo_promo_3pz.quantize(_CENT), _CERO)
    diferencia = valor_lleva + cargo_promo_3pz - reconocido
    a_pagar = redondeo_tienda(diferencia) if diferencia > 0 else _CERO
    a_favor = -diferencia if diferencia < 0 else _CERO
    return Cuenta(valor_regresa, cashback_quitado, reconocido, valor_lleva, max(a_pagar, _CERO), a_favor,
                  cargo_promo_3pz)


def cashback_proporcional(abono: Decimal, ya_quitado: Decimal, renglones: list[RenglonVendido],
                          regresa: dict[int, int]) -> Decimal:
    """La parte del Monedero que ganó la venta por lo que regresa: el abono
    repartido entre lo que sí lo generó (sin Oferta/Liquidación ni la playera
    a $100 del 3pz que no ganó, 2026-11-13), truncado al centavo. Nunca más
    de lo que queda sin quitar en cambios anteriores."""
    if abono <= 0:
        return _CERO
    elegible_total = sum((r.valor_pieza * r.vendidas for r in renglones if not r.sin_monedero), Decimal(0))
    if elegible_total <= 0:
        return _CERO
    elegible = sum((renglones[i].valor_pieza * q for i, q in regresa.items() if not renglones[i].sin_monedero),
                   Decimal(0))
    quitar = (abono * elegible / elegible_total).quantize(_CENT, rounding=ROUND_DOWN)
    return max(min(quitar, abono - ya_quitado), _CERO)


def contexto_cashback(session, venta) -> tuple[Decimal, Decimal]:
    """(Monedero que ganó la venta, lo que ya se le quitó en otros cambios)."""
    from pos_uniformes.services.fidelizacion import monedero_service as mon

    # 2026-12-01: menos lo que se le quitó al corregir la forma de pago.
    abono = mon.cashback_vigente_de_venta(session, venta.id)
    ya = sum((_d(((c.calculo or {}).get("cambio") or {}).get("cashback_quitado")) for c in cambios_de_venta(session, venta)), _CERO)
    return abono, ya


def cashback_a_quitar(session, venta, renglones: list[RenglonVendido], regresa: dict[int, int]) -> Decimal:
    abono, ya = contexto_cashback(session, venta)
    return cashback_proporcional(abono, ya, renglones, regresa)


def _valor_lleva(lleva: list[dict]) -> Decimal:
    return sum((_d(it.get("precio")) * int(it.get("cantidad", 0) or 0) for it in lleva), _CERO)


def preparar(session, venta, regresa: dict[int, int], lleva: list[dict]) -> tuple[list[RenglonVendido], Cuenta]:
    """Valida lo que regresa y calcula la cuenta (no escribe nada)."""
    if venta is None or str(venta.tipo) != "venta":
        raise CambioError("Solo se puede cambiar lo de una venta.")
    regresa = {int(i): int(q) for i, q in regresa.items() if int(q) > 0}
    if not regresa:
        raise CambioError("Elige qué prenda regresa el cliente.")
    renglones = renglones_vendidos(session, venta)
    for i, q in regresa.items():
        if i < 0 or i >= len(renglones):
            raise CambioError("Esa prenda no está en la venta.")
        if q > renglones[i].disponibles:
            r = renglones[i]
            raise CambioError(
                f"De «{r.nombre} T:{r.talla}» se vendieron {r.vendidas} y ya se cambiaron {r.ya_cambiadas}: "
                f"quedan {r.disponibles} para cambio."
            )
    valor_regresa = sum((renglones[i].valor_pieza * q for i, q in regresa.items()), Decimal(0))
    quitar = cashback_a_quitar(session, venta, renglones, regresa)
    cargo = cargo_promo_3pz(renglones, regresa, lleva)
    return renglones, cuenta(valor_regresa, quitar, _valor_lleva(lleva), cargo)


def dias_desde(venta, momento: datetime | None = None) -> int:
    momento = momento or datetime.now(timezone.utc)
    creada = venta.created_at if venta.created_at.tzinfo else venta.created_at.replace(tzinfo=timezone.utc)
    return (momento - creada).days


# ─── Registrar ───────────────────────────────────────────────────────────


@dataclass
class ResultadoCambio:
    cambio: LibretaVenta
    cuenta: Cuenta
    folio_venta: str
    regresa: list[dict] = field(default_factory=list)
    lleva: list[dict] = field(default_factory=list)


def _admin_id(session) -> int:
    from pos_uniformes.database.models import RolUsuario, Usuario
    from pos_uniformes.services.fidelizacion.monedero_service import SinPermiso

    admin = session.scalars(
        select(Usuario).where(Usuario.activo.is_(True), Usuario.rol == RolUsuario.ADMIN).order_by(Usuario.id)
    ).first()
    if admin is None:
        raise SinPermiso("No hay un administrador activo para abonar el saldo del cambio.")
    return admin.id


def _mover_stock(session, cambio: LibretaVenta, renglones: list[dict]) -> None:
    from pos_uniformes.database.models import TipoMovimientoInventario, Variante
    from pos_uniformes.services.inventario.inventario_service import InventarioService

    referencia = f"libreta:{cambio.id}"
    for r in renglones:
        sku = str(r.get("sku") or "").strip()
        cantidad = int(r.get("cantidad", 0) or 0)
        if not sku or cantidad <= 0:
            continue
        entra = r.get("cambio") == ENTRA
        try:
            with session.begin_nested():
                variante = session.scalar(select(Variante).where(Variante.sku == sku))
                if variante is None:
                    continue
                InventarioService.registrar_movimiento(
                    session, variante,
                    TipoMovimientoInventario.CANCELACION_VENTA if entra else TipoMovimientoInventario.SALIDA_VENTA,
                    cantidad if entra else -cantidad,
                    referencia=referencia,
                    observacion=f"cambio en el kiosko ({cambio.employee_code}): {'regresa' if entra else 'se lleva'}",
                    creado_por=str(cambio.employee_code or "kiosko"),
                    allow_negative_stock=True,
                )
        except Exception:  # noqa: BLE001 — el cambio vale más que el número; queda en el log
            logger.exception("Cambio %s: no se pudo mover el stock de %s (sku %s)", cambio.id, cantidad, sku)


def registrar_cambio(
    session,
    *,
    venta_id: int,
    regresa: dict[int, int],
    lleva: list[dict],
    employee_code: str,
    employee_name: str = "",
    cliente_id: int | None = None,
    pago_tarjeta: bool = False,
    pago_transferencia: bool = False,
    autorizo_dueno: bool = False,
    origen: str | None = None,
    momento: datetime | None = None,
) -> ResultadoCambio:
    """Registra el cambio completo: Libreta, stock y Monedero. No hace commit.

    `regresa` = {renglón de la venta: piezas}; `lleva` = renglones del
    carrito (sku, nombre, talla, cantidad, precio y, si aplica, rebaja)."""
    from pos_uniformes.database.models import Cliente
    from pos_uniformes.services.fidelizacion import monedero_service as mon
    from pos_uniformes.services.ventas.folio_venta_service import folio_corto
    from pos_uniformes.services.libreta.libreta_service import neto_de_cobro

    momento = momento or datetime.now(timezone.utc)
    venta = session.scalars(select(LibretaVenta).where(LibretaVenta.id == int(venta_id)).with_for_update()).first()
    if venta is None:
        raise CambioError("No encontré la venta.")
    if dias_desde(venta, momento) > PLAZO_DIAS and not autorizo_dueno:
        raise FueraDePlazo(
            f"Esta venta tiene {dias_desde(venta, momento)} días: el plazo de cambio es de {PLAZO_DIAS}. "
            "Solo el dueño lo puede autorizar."
        )
    renglones, c = preparar(session, venta, regresa, lleva)
    if liquidacion_que_regresa(renglones, regresa) and not autorizo_dueno:
        raise EnLiquidacion(MENSAJE_LIQUIDACION)
    if pago_tarjeta and pago_transferencia:
        raise CambioError("La diferencia se paga con tarjeta o con transferencia, no con las dos.")
    cliente_id = cliente_id or venta.cliente_id
    sin_abonar = saldo_sin_abonar(c.a_favor, cliente_id, autorizo_dueno)
    if c.a_favor > 0 and cliente_id is None and not sin_abonar:
        raise NecesitaCliente(mensaje_sin_cliente(c.a_favor))
    estado_destino = None
    if c.a_favor > 0 and cliente_id is not None:
        monedero_destino = mon.monedero_de_cliente(session, int(cliente_id))
        estado_destino = monedero_destino.estado if monedero_destino is not None else None
    razon = razon_saldo_con_dueno(c.a_favor, venta.cliente_id, cliente_id, estado_destino)
    if razon and not autorizo_dueno:
        raise SaldoNecesitaDueno(razon)
    folio = folio_corto(venta.operacion_uuid) if venta.operacion_uuid else f"#{venta.id}"
    renglones_regresa = [
        {
            "cambio": ENTRA, "renglon": i, "sku": renglones[i].sku,
            "nombre": f"↩ Regresa: {renglones[i].nombre}", "talla": renglones[i].talla, "cantidad": q,
            "precio": str(renglones[i].valor_pieza.quantize(_CENT)),
        }
        for i, q in sorted({int(k): int(v) for k, v in regresa.items() if int(v) > 0}.items())
    ]
    renglones_lleva = [
        {
            "cambio": SALE, "sku": str(it.get("sku", "")), "nombre": f"→ Se lleva: {it.get('nombre', '')}",
            "talla": str(it.get("talla", "")), "cantidad": int(it.get("cantidad", 0) or 0),
            "precio": str(_d(it.get("precio")).quantize(_CENT)),
            **({"rebaja": str(it["rebaja"]), "precio_normal": str(it.get("precio_normal") or "")} if it.get("rebaja") else {}),
        }
        for it in lleva if int(it.get("cantidad", 0) or 0) > 0
    ]
    nombre_cliente = venta.cliente
    if cliente_id and cliente_id != venta.cliente_id:
        cli = session.get(Cliente, int(cliente_id))
        nombre_cliente = getattr(cli, "nombre", None) or nombre_cliente
    cambio = LibretaVenta(
        employee_code=str(employee_code).upper(),
        employee_name=employee_name or "",
        tipo=TIPO,
        cliente=nombre_cliente,
        cliente_id=int(cliente_id) if cliente_id else None,
        piezas=0,
        comisiones=0,
        monto_total=c.a_pagar,
        monto_neto=neto_de_cobro(c.a_pagar, _CERO, bool(pago_tarjeta)),   # transferencia: sin comisión
        pago_tarjeta=bool(pago_tarjeta) and c.a_pagar > 0,
        pago_transferencia=bool(pago_transferencia) and not pago_tarjeta and c.a_pagar > 0,
        descuento_empleada=False,
        detalle=renglones_regresa + renglones_lleva,
        origen=origen,
        operacion_uuid=str(uuid.uuid4()),
        monto_monedero=_CERO,
        calculo={"cambio": {
            "venta_id": venta.id,
            "venta_uuid": venta.operacion_uuid,
            "folio_venta": folio,
            "valor_regresa": str(c.valor_regresa),
            "cashback_quitado": str(c.cashback_quitado),
            "valor_lleva": str(c.valor_lleva),
            "a_pagar": str(c.a_pagar),
            "a_favor": str(c.a_favor),
            **({"a_favor_sin_abonar": str(c.a_favor)} if sin_abonar else {}),
            "autorizo_dueno": bool(autorizo_dueno),
            **({"cargo_promo_3pz": str(c.cargo_promo_3pz)} if c.cargo_promo_3pz > 0 else {}),
        }},
        created_at=momento,
    )
    session.add(cambio)
    session.flush()
    _mover_stock(session, cambio, renglones_regresa + renglones_lleva)
    if c.a_favor > 0 and not sin_abonar:
        mov = mon.ajustar(
            session, cliente_id=int(cliente_id), monto=c.a_favor, usuario_id=_admin_id(session),
            motivo=f"Saldo a favor por cambio de la venta {folio} ({cambio.employee_code})",
            llave=f"cambio:{cambio.operacion_uuid}", momento=momento,
        )
        mov.libreta_venta_id = cambio.id
        mov.operacion_uuid = cambio.operacion_uuid
        session.flush()
    return ResultadoCambio(cambio, c, folio, renglones_regresa, renglones_lleva)


def es_cambio_o_tiene_cambios(session, entry) -> str | None:
    """Por qué no se puede borrar así esta operación (o None si se puede).
    Borrar un cambio, o una venta que ya tuvo cambios, descuadraría el stock
    y el Monedero."""
    if str(getattr(entry, "tipo", "")) == TIPO:
        return "Un cambio no se borra: si se hizo mal, haz otro cambio que lo regrese."
    if str(getattr(entry, "tipo", "")) == "venta" and cambios_de_venta(session, entry):
        return "Esta venta ya tuvo cambios: no se puede borrar (descuadraría el stock y el Monedero)."
    return None
