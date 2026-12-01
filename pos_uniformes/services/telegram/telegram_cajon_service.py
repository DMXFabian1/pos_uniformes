"""`/cajon` — corregir lo que NO salió del cajón, desde el celular.

El diálogo del corte lista los pagos y retiros del periodo con una casilla:
*«desmarca el que NO salió del cajón»*. Sirve para lo que se pagó por
transferencia, lo que ya se había contado, o un retiro apuntado dos veces.

Desde Telegram no existía (Daniel, 2026-10-04), y esa es la que mueve números:
el corte se cuadraba contra dinero que nunca salió y la diferencia aparecía como
**faltante**. De lejos, eso se ve como si la caja no cuadrara.

Se hace **antes** del corte y en un comando aparte a propósito: `/corte` sigue
siendo de un solo toque, como está en la cabeza de Daniel y como lo usa la tarea
automática. Aquí solo se corrige lo que ya está apuntado.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal

logger = logging.getLogger(__name__)

#: Prefijo de los botones de esta pantalla.
PREFIJO = "cj:"

#: Título de la pantalla: el mismo del botón del menú («💵 Lo que salió del
#: cajón»), en el formato común del bot (2026-11-20).
TITULO = "Lo que salió del cajón"

#: Botón para seguir con el corte. Es el «Hacer el corte de hoy…» de 🧾
#: Cortes, que ya tiene su manejador; antes el texto decía «Luego /corte» y
#: había que escribirlo (2026-11-20).
BOTON_CORTE = ("🧾 Hacer el corte…", "co:nuevo")

#: El último renglón. La propuesta del corte lo cambia por el suyo cuando
#: abre esta pantalla con «‹ Volver a la propuesta».
PIE = "Toca uno para cambiarlo. Cuando termines, «🧾 Hacer el corte…»."


@dataclass(frozen=True)
class Fila:
    """Un pago o un retiro del periodo, como se ve en la lista."""

    clase: str          # "pago" | "retiro"
    id: int
    quien: str
    monto: Decimal
    cuando: str
    en_cajon: bool

    @property
    def dato(self) -> str:
        """El botón dice a qué estado lo deja, no «invierte»: un doble toque
        (o Telegram reentregando el toque) volvía a restar un pago que se hizo
        por transferencia (auditoría 2026-11-07, #12)."""
        return f"{PREFIJO}{self.clase}:{self.id}:{'fuera' if self.en_cajon else 'dentro'}"


def _cuando(momento) -> str:
    try:
        return momento.astimezone().strftime("%d/%m %H:%M")
    except Exception:  # noqa: BLE001
        logger.debug("Error ignorado en _cuando", exc_info=True)
        return ""


def filas_del_periodo(session) -> list[Fila]:
    """Lo que salió (o no) del cajón en el periodo abierto, para revisarlo."""
    from datetime import datetime

    from pos_uniformes.services.cortes.corte_caja_service import (
        estado_caja,
        pagos_registrados_del_periodo,
    )
    from pos_uniformes.services.nombres_empleadas_service import mostrar, nombres_por_codigo

    ahora = datetime.now().astimezone()
    estado = estado_caja(session, ahora)
    nombres = nombres_por_codigo(session)

    filas: list[Fila] = []
    for p in pagos_registrados_del_periodo(session, estado.desde, estado.hasta, solo_en_cajon=False):
        quien = mostrar(p.employee_name or p.employee_code, nombres)
        filas.append(
            Fila("pago", int(p.id), str(quien).split()[0], Decimal(str(p.total)),
                 _cuando(p.created_at), bool(p.en_cajon))
        )
    try:
        from pos_uniformes.services.cajon.retiros_service import retiros_del_periodo

        for r in retiros_del_periodo(session, estado.desde, estado.hasta, solo_en_cajon=False):
            filas.append(
                Fila("retiro", int(r.id), str(r.motivo or "Retiro"), Decimal(str(r.monto)),
                     _cuando(r.created_at), bool(r.en_cajon))
            )
    except Exception:  # noqa: BLE001 — sin retiros se sigue con los pagos
        # Se anota: callarlo del todo escondió un bug mientras se escribía esto,
        # y en la tienda escondería una lista a medias sin decir por qué.
        logging.getLogger(__name__).exception("No se pudieron leer los retiros del periodo")
        session.rollback()
    return filas


def texto_y_botones(session) -> tuple[str, str]:
    """(texto, botones) de la lista. Un botón por renglón: tocarlo lo cambia."""
    from pos_uniformes.services.telegram import telegram_service
    from pos_uniformes.services.telegram.telegram_formato import encabezado, mensaje

    filas = filas_del_periodo(session)
    if not filas:
        return (
            mensaje(
                "💵", TITULO,
                principal="No hay pagos ni retiros apuntados desde el último corte.",
                detalle="Cuando los haya, aquí se pueden desmarcar los que no salieron "
                        "del cajón (una transferencia, algo ya contado).",
            ),
            telegram_service.teclado([[("‹ Menú", "m:raiz")]]),
        )

    fuera = [f for f in filas if not f.en_cajon]
    # Formato común del bot (2026-11-20): encabezado arriba; la lista se
    # sigue editando en el mismo mensaje con cada toque.
    lineas = [encabezado("💵", TITULO), "Lo apuntado desde el último corte:", ""]
    try:
        from datetime import datetime

        from pos_uniformes.services.cortes.corte_caja_service import inicio_periodo
        from pos_uniformes.services.cajon.entradas_service import entradas_del_periodo

        for e in entradas_del_periodo(session, inicio_periodo(session), datetime.now().astimezone()):
            lineas.append(f"➕ Entró ({e.motivo}) — ${Decimal(str(e.monto)):,.2f} · {_cuando(e.created_at)}")
    except Exception:  # noqa: BLE001 — base sin la tabla todavía
        session.rollback()
    for f in filas:
        marca = "✅" if f.en_cajon else "⬜"
        lineas.append(f"{marca} {f.quien} — ${f.monto:,.2f} · {f.cuando}")
    lineas.append("")
    lineas.append("✅ salió del cajón · ⬜ no salió (no se le resta)")
    if fuera:
        total = sum(f.monto for f in fuera)
        lineas.append(f"Fuera del cajón: ${total:,.2f}")
    lineas.append("")
    lineas.append(PIE)

    botones = [
        [(f"{'✅' if f.en_cajon else '⬜'} {f.quien} ${f.monto:,.0f}", f.dato)]
        for f in filas
    ]
    botones.append([BOTON_CORTE])
    botones.append([("‹ Menú", "m:raiz")])
    return "\n".join(lineas), telegram_service.teclado(botones)


def es_del_cajon(dato: str) -> bool:
    return str(dato or "").startswith(PREFIJO)


def atender(dato: str, *, session_factory) -> tuple[str, str, str]:
    """Un botón: deja ese pago/retiro dentro o fuera del cajón."""
    from pos_uniformes.services.cortes.corte_caja_service import marcar_fuera_del_cajon

    partes = str(dato or "")[len(PREFIJO):].split(":")
    if len(partes) not in (2, 3) or partes[0] not in ("pago", "retiro"):
        return "No conozco ese botón", "", ""
    try:
        fila_id = int(partes[1])
    except ValueError:
        return "No conozco ese botón", "", ""
    if len(partes) == 3 and partes[2] not in ("fuera", "dentro"):
        return "No conozco ese botón", "", ""

    with session_factory() as session:
        actual = next(
            (f for f in filas_del_periodo(session) if f.clase == partes[0] and f.id == fila_id),
            None,
        )
        if actual is None:
            texto, botones = texto_y_botones(session)
            return "Ese ya no está en el periodo", texto, botones
        if len(partes) == 2:
            # Botón de antes (invertía): no se adivina; se enseña la lista al día.
            texto, botones = texto_y_botones(session)
            return "Ese botón es de antes; aquí está la lista al día", texto, botones
        queda_en_cajon = partes[2] == "dentro"
        if actual.en_cajon == queda_en_cajon:
            texto, botones = texto_y_botones(session)
            return "Ya estaba así", texto, botones
        ids = {f"{partes[0]}s_ids": [fila_id]}
        marcar_fuera_del_cajon(session, en_cajon=queda_en_cajon, **ids)
        session.commit()
        texto, botones = texto_y_botones(session)
    aviso = "Sí salió del cajón" if not actual.en_cajon else "No salió del cajón"
    return aviso, texto, botones
