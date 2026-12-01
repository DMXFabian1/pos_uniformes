"""Ruteo de tickets según el modo de esta máquina (local vs satélite).

Punto único que reemplaza a `open_tickets_print_dialog` en los flujos de venta:
consulta el ajuste por máquina y, o bien imprime local (comportamiento actual),
o bien encola los tickets para que los imprima el satélite.

Default = local, así que sin configurar nada el comportamiento no cambia.
"""

from __future__ import annotations

import logging

from PyQt6.QtWidgets import QWidget

logger = logging.getLogger(__name__)


def route_tickets(
    parent: QWidget,
    title: str,
    tickets: list[str],
    *,
    unit_label: str = "ticket",
    alt_tickets: list[str] | None = None,
    alt_checkbox_label: str | None = None,
    on_printed=None,
    on_back=None,
    tipo=None,
    directo: bool = False,
    destino: dict | None = None,
) -> None:
    """`tipo`: TICKET (lo normal) o CORTE. El corte es su propio tipo desde
    2026-10-07 para decidir en qué PC sale; hasta el 2026-11-06 este camino lo
    trataba como ticket, así que las fichas de «¿dónde se imprime?» ofrecían
    las PCs de tickets y no las de cortes (Daniel: «¿también puedo elegir la
    impresora a donde enviar el corte?»).

    `directo=True` (cobro en un paso, 2026-11-24): si esta PC imprime esto,
    sale en su impresora SIN la ventana de vista previa y `on_printed` se
    llama igual que al tocar «Imprimir». Queda abierta la ventana «✓ Cobrado»
    (cobro_listo_dialog) con «Imprimir otra vez» —sin volver a anotar— por si
    se atora el papel o no salió, y «Listo». Las empleadas pedían
    menos toques: antes eran Cobrar → Solo ticket → Imprimir → Cerrar.

    `destino` ({identificador, nombre}, de `destinos_para_cobro`): con
    `directo`, el ticket se manda a la cola de esa PC en vez de imprimirse
    aquí (Daniel: «la opción de enviar a la PC principal o imprimir aquí»)."""
    tickets = [t for t in tickets if t and t.strip()]
    if not tickets:
        return

    from pos_uniformes.database.models import TipoTrabajo
    from pos_uniformes.services.negocio.print_routing_cache_service import (
        imprimir_aqui_de_respaldo,
        load_print_routing,
        puede_imprimir,
    )

    tipo = tipo or TipoTrabajo.TICKET
    _modo, origen = load_print_routing()
    # Por TIPO: ver label_routing_helper.
    if not puede_imprimir(tipo):
        # Un corte se elige a dónde va aunque esta PC no lo imprima (Daniel,
        # 2026-11-07): la ventana sale sin la ficha «Aquí». Los tickets de venta
        # siguen yéndose solos a la cola: ahí no hay que decidir nada.
        otras = otras_impresoras_de_tickets(tipo) if tipo == TipoTrabajo.CORTE else []
        if imprimir_aqui_de_respaldo(tipo, otras):
            # La PC de cortes está apagada y esta tiene impresora: sale aquí
            # (las apagadas se ven en gris, por si se prefiere esperar).
            from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

            open_tickets_print_dialog(
                parent, title, tickets, unit_label=unit_label, alt_tickets=alt_tickets,
                alt_checkbox_label=alt_checkbox_label, on_printed=on_printed, on_back=on_back,
                destinos=otras, aqui_respaldo=True,
                enviar_a=_enviar_y_vigilar(parent, otras, origen, tipo),
            )
            return
        if otras:
            from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

            open_tickets_print_dialog(
                parent, title, tickets, unit_label=unit_label, alt_tickets=alt_tickets,
                alt_checkbox_label=alt_checkbox_label, on_printed=on_printed, on_back=on_back,
                destinos=otras, aqui_imprime=False,
                enviar_a=_enviar_y_vigilar(parent, otras, origen, tipo),
            )
            return
        # Sin diálogo no hay checkbox: al satélite siempre va el juego base.
        # Encolar exitosamente cuenta como "impreso" para on_printed.
        if _enviar_al_satelite(parent, tickets, origen, tipo=tipo) and on_printed is not None:
            try:
                on_printed()
            except Exception:  # noqa: BLE001
                logger.debug("Error ignorado en route_tickets", exc_info=True)
                pass
    elif directo and destino:
        mandar_directo(parent, title, tickets, destino, on_printed=on_printed, tipo=tipo, origen=origen)
    elif directo:
        imprimir_directo(parent, title, tickets, on_printed=on_printed, tipo=tipo, origen=origen)
    else:
        from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

        otras = otras_impresoras_de_tickets(tipo)
        open_tickets_print_dialog(
            parent,
            title,
            tickets,
            unit_label=unit_label,
            alt_tickets=alt_tickets,
            alt_checkbox_label=alt_checkbox_label,
            on_printed=on_printed,
            on_back=on_back,
            # Por si esta impresora falla: las otras PCs que imprimen esto.
            destinos=otras,
            enviar_a=_enviar_y_vigilar(parent, otras, origen, tipo),
        )


def _imprimir_en_cola(textos: list[str], print_fn, al_terminar, title: str):
    """Imprime `textos` aquí, uno tras otro (cada uno con su corte), y al
    acabar llama `al_terminar(no_salieron)`. Devuelve la cola."""
    from PyQt6.QtCore import QTimer

    from pos_uniformes.ui.helpers.ticket_print_queue import TicketPrintQueue

    no_salieron: list[str] = []

    def _uno(texto: str) -> bool:
        try:
            ok = bool(print_fn(texto))
        except Exception:  # noqa: BLE001 — se ofrece reimprimir, no se truena
            logger.exception("Impresión directa: falló un ticket de %s", title)
            ok = False
        if not ok:
            no_salieron.append(texto)
        return ok

    cola = TicketPrintQueue(
        textos, print_fn=_uno, schedule=QTimer.singleShot,
        on_done=lambda _ok, _err: al_terminar(list(no_salieron)),
    )
    cola.start()
    return cola


def _anotar(on_printed, title: str) -> None:
    if on_printed is None:
        return
    try:
        on_printed()
    except Exception:  # noqa: BLE001 — igual que en la ventana: no rompe la impresión
        logger.exception("Cobro: on_printed falló en %s", title)


def ventana_cobrado(
    parent: QWidget,
    title: str,
    tickets: list[str],
    *,
    tipo,
    origen: str,
    print_fn,
):
    """La ventana «✓ Cobrado» que se queda abierta después de cobrar, para
    reimprimir (aquí o en otra PC) sin volver a anotar. Ver cobro_listo_dialog."""
    from pos_uniformes.ui.dialogs.cobro_listo_dialog import VentanaCobrado
    from pos_uniformes.ui.dialogs.printable_text_dialog import total_del_ticket

    otras = otras_impresoras_de_tickets(tipo)

    def _mandar(destino: dict, textos: list[str]) -> bool:
        try:
            ids = encolar_para_ids(str(destino["identificador"]), textos, origen, tipo=tipo)
        except Exception:  # noqa: BLE001 — la ventana lo dice
            logger.exception("Cobro: no se pudo reenviar %s", title)
            return False
        vigilar_envio(parent, ids, str(destino.get("nombre") or ""), imprimir_aqui=_imprimir_aqui_si_se_puede(parent))
        return True

    return VentanaCobrado(
        parent,
        tickets,
        total_txt=total_del_ticket(tickets[0]) if tickets else None,
        destinos=otras,
        reimprimir=lambda textos, fin: _imprimir_en_cola(textos, print_fn, fin, title),
        mandar=_mandar,
        al_cerrar_con_fallas=lambda fallidos: ofrecer_reimprimir(parent, title, fallidos, tipo=tipo, origen=origen),
    )


def imprimir_directo(
    parent: QWidget,
    title: str,
    tickets: list[str],
    *,
    on_printed=None,
    tipo=None,
    origen: str = "",
    print_fn=None,
):
    """Imprime aquí sin vista previa, anota y deja abierta la ventana
    «✓ Cobrado» (Imprimir otra vez / Listo). Devuelve esa ventana (pruebas).

    Mismo orden que el botón «Imprimir» de la ventana de siempre: arranca la
    impresión (el primer ticket sale en ese momento) y luego `on_printed`."""
    from pos_uniformes.database.models import TipoTrabajo

    tipo = tipo or TipoTrabajo.TICKET
    if print_fn is None:
        from pos_uniformes.ui.dialogs.printable_text_dialog import _print_ticket_job as print_fn

    ventana = ventana_cobrado(parent, title, tickets, tipo=tipo, origen=origen, print_fn=print_fn)
    ventana.imprimiendo()
    _imprimir_en_cola(tickets, print_fn, ventana.termino, title)
    _anotar(on_printed, title)
    ventana.exec()
    return ventana


def destinos_para_cobro() -> list[dict]:
    """Las otras PCs que imprimen tickets, para ofrecerlas en la ventana de
    cobro junto a «Imprimir aquí». Vacío si esta PC no imprime tickets (ahí
    se encolan solos, como siempre) o si no hay conexión."""
    try:
        from pos_uniformes.database.models import TipoTrabajo
        from pos_uniformes.services.negocio.print_routing_cache_service import puede_imprimir

        if not puede_imprimir(TipoTrabajo.TICKET):
            return []
    except Exception:  # noqa: BLE001 — sin saberlo, solo «aquí»
        return []
    return otras_impresoras_de_tickets()


def mandar_directo(
    parent: QWidget,
    title: str,
    tickets: list[str],
    destino: dict,
    *,
    on_printed=None,
    tipo=None,
    origen: str = "",
    print_fn=None,
) -> bool:
    """Manda los tickets a la cola de `destino`, anota y deja la ventana
    «✓ Cobrado» para reimprimir.

    Igual que la ficha de otra PC en la ventana de imprimir, pero sin el
    aviso «Enviado»: si no sale allá, `vigilar_envio` avisa.
    Si no se pudo encolar, NO anota: abre la ventana de siempre con
    `on_printed`, para imprimirlo aquí o elegir otra PC. Devuelve si se mandó."""
    from pos_uniformes.database.models import TipoTrabajo

    tipo = tipo or TipoTrabajo.TICKET
    nombre = str(destino.get("nombre") or "la otra PC")
    try:
        ids = encolar_para_ids(str(destino["identificador"]), tickets, origen, tipo=tipo)
    except Exception:  # noqa: BLE001
        logger.exception("Cobro: no se pudo mandar %s a %s", title, nombre)
        from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

        otras = otras_impresoras_de_tickets(tipo)
        open_tickets_print_dialog(
            parent,
            f"No se pudo mandar a {nombre}: imprímelo aquí",
            tickets,
            on_printed=on_printed,
            destinos=otras,
            enviar_a=_enviar_y_vigilar(parent, otras, origen, tipo),
        )
        return False
    vigilar_envio(parent, ids, nombre, imprimir_aqui=_imprimir_aqui_si_se_puede(parent))
    _anotar(on_printed, title)
    # Igual que al imprimir aquí: la ventana se queda para reimprimir.
    if print_fn is None:
        from pos_uniformes.ui.dialogs.printable_text_dialog import _print_ticket_job as print_fn
    ventana = ventana_cobrado(parent, title, tickets, tipo=tipo, origen=origen, print_fn=print_fn)
    ventana.mandado(nombre)
    ventana.exec()
    return True


def ofrecer_reimprimir(parent: QWidget, title: str, tickets: list[str], *, tipo=None, origen: str = "") -> None:
    """La ventana de siempre con lo que no salió: reintentar aquí o mandarlo a
    otra PC. Sin `on_printed`: la operación ya quedó anotada y no se duplica."""
    from pos_uniformes.database.models import TipoTrabajo
    from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

    tipo = tipo or TipoTrabajo.TICKET
    otras = otras_impresoras_de_tickets(tipo)
    open_tickets_print_dialog(
        parent,
        f"No salió: {title} (ya quedó anotado)",
        tickets,
        destinos=otras,
        enviar_a=_enviar_y_vigilar(parent, otras, origen, tipo),
    )


def otras_impresoras_de_tickets(tipo=None) -> list[dict]:
    """Las otras PCs que imprimen tickets (o cortes), para elegirlas en la ventana.

    Vacío si no hay conexión o la base no las conoce: la ventana queda como
    siempre, sin selector."""
    nombre = str(getattr(tipo, "value", tipo) or "TICKET").upper()
    try:
        from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

        if not probe_database_host(0.5):
            return []
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.satelite_registry_service import otras_impresoras
        from pos_uniformes.services.kiosko.satellite_identity_service import get_satellite_id

        with get_session() as session:
            return otras_impresoras(session, nombre, get_satellite_id())
    except Exception:  # noqa: BLE001 — sin esto se imprime aquí, como siempre
        return []


def _encolar(session, tickets: list[str], *, origen: str, destino: str | None, tipo) -> list:
    """Cada tipo con su cola: el corte entra como CORTE, lo demás como TICKET."""
    from pos_uniformes.database.models import TipoTrabajo
    from pos_uniformes.services.trabajos import trabajos_service as svc

    if tipo == TipoTrabajo.CORTE:
        return [svc.enviar_corte(session, t, origen=origen, destino=destino) for t in tickets if t and t.strip()]
    return svc.enviar_tickets(session, tickets, origen=origen, destino=destino)


def encolar_para(destino: str, tickets: list[str], origen: str, *, tipo=None) -> int:
    """Encola los tickets dirigidos a la PC `destino`. Devuelve cuántos."""
    return len(encolar_para_ids(destino, tickets, origen, tipo=tipo))


def encolar_para_ids(destino: str, tickets: list[str], origen: str, *, tipo=None) -> list[int]:
    """Como `encolar_para`, pero devuelve los ids (para revisar si salieron)."""
    from pos_uniformes.database.connection import get_session

    with get_session() as session:
        creados = _encolar(session, tickets, origen=origen, destino=destino, tipo=tipo)
        session.commit()
        return [int(t.id) for t in creados]


def _enviar_y_vigilar(parent: QWidget, otras: list[dict], origen: str, tipo):
    """El `enviar_a` de la ventana: encola y, al rato, revisa que haya salido.

    Si la otra PC no lo tomó (se apagó justo después de su último latido),
    avisa aquí mismo en vez de dejar creer que salió (2026-11-12)."""

    def enviar(destino: str, textos: list[str]) -> int:
        ids = encolar_para_ids(destino, textos, origen, tipo=tipo)
        nombre = next((d.get("nombre", "") for d in otras if d.get("identificador") == destino), "")
        vigilar_envio(parent, ids, nombre, imprimir_aqui=_imprimir_aqui_si_se_puede(parent))
        return len(ids)

    return enviar


def _imprimir_aqui_si_se_puede(parent: QWidget | None):
    """Cómo imprimir aquí lo que no salió allá, o None si esta PC no tiene
    ninguna impresora (entonces el aviso no lo ofrece)."""
    try:
        from pos_uniformes.services.negocio.print_routing_cache_service import impresoras_de_esta_pc

        if not impresoras_de_esta_pc():
            return None
    except Exception:  # noqa: BLE001 — sin saberlo, no se ofrece
        logger.debug("Error ignorado en _imprimir_aqui_si_se_puede", exc_info=True)
        return None

    def imprimir(textos: list[str]) -> None:
        from pos_uniformes.ui.dialogs.printable_text_dialog import open_tickets_print_dialog

        open_tickets_print_dialog(parent, "Imprimir aquí", textos)

    return imprimir


def vigilar_envio(
    parent: QWidget | None,
    ids: list[int],
    nombre_destino: str,
    *,
    segundos: int | None = None,
    imprimir_aqui=None,
) -> None:
    """Dentro de unos segundos revisa esos trabajos y avisa si no salieron.

    `imprimir_aqui(textos)`: si se da (esta PC tiene impresora), el aviso
    ofrece «Imprimir aquí y cancelar el de allá»; cancelar va primero, para
    que el de allá no salga después también (2026-11-12).

    El temporizador cuelga de `parent`: si esa ventana ya se cerró, no avisa
    (y no truena). Sin `parent` no hay a quién avisar."""
    if parent is None or not ids:
        return
    from PyQt6.QtCore import QTimer

    from pos_uniformes.services.trabajos import trabajos_service as svc

    espera = svc.SEGUNDOS_PARA_REVISAR if segundos is None else segundos
    timer = QTimer(parent)
    timer.setSingleShot(True)

    def revisar() -> None:
        timer.deleteLater()
        try:
            from pos_uniformes.database.connection import get_session

            with get_session() as session:
                texto = svc.aviso_no_ha_salido(svc.sin_salir(session, ids), nombre_destino)
        except Exception:  # noqa: BLE001 — sin base no se puede saber; no se inventa un aviso
            logger.debug("Error ignorado en revisar", exc_info=True)
            return
        if not texto:
            return
        from PyQt6.QtWidgets import QMessageBox

        if imprimir_aqui is None:
            QMessageBox.warning(parent, "Todavía no sale", texto)
            return
        caja = QMessageBox(parent)
        caja.setIcon(QMessageBox.Icon.Warning)
        caja.setWindowTitle("Todavía no sale")
        caja.setText(texto + "\n\n¿Lo imprimes aquí? Se cancela el de allá para que no salga dos veces.")
        aqui = caja.addButton("🖨  Imprimir aquí y cancelar allá", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("Esperar", QMessageBox.ButtonRole.RejectRole)
        caja.exec()
        if caja.clickedButton() is not aqui:
            return
        try:
            from pos_uniformes.database.connection import get_session

            with get_session() as session:
                textos = svc.cancelar_los_que_no_salieron(session, ids)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Impresión: no se pudo cancelar el envío a %s", nombre_destino)
            QMessageBox.warning(parent, "No se pudo cancelar", f"No se pudo cancelar el de allá: no se imprime aquí para que no salga dos veces.\n\n{exc}")
            return
        if textos:
            imprimir_aqui(textos)
        else:
            QMessageBox.information(parent, "Ya salió", f"{nombre_destino} lo tomó justo ahora: no se imprime aquí.")

    timer.timeout.connect(revisar)
    timer.start(int(espera * 1000))


def _enviar_al_satelite(parent: QWidget, tickets: list[str], origen: str, *, tipo=None) -> bool:
    from PyQt6.QtWidgets import QMessageBox

    from pos_uniformes.database.connection import get_session

    try:
        with get_session() as session:
            creados = _encolar(session, tickets, origen=origen, destino=None, tipo=tipo)
            session.commit()
            ids = [int(t.id) for t in creados]
        n = len(creados)
        QMessageBox.information(
            parent,
            "Enviado al satélite",
            f"{n} {'ticket' if n == 1 else 'tickets'} en cola para imprimir en el satélite.",
        )
        # Sin destino también se revisa: con el servidor de impresión apagado
        # se enteraban hasta la alerta de los 15 min (2026-11-12).
        vigilar_envio(parent, ids, "la PC que imprime")
        return True
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(
            parent,
            "No se pudo enviar al satélite",
            "No se pudo encolar el ticket para el satélite.\n\n"
            f"{exc}\n\nRevisa la conexión con la PC principal.",
        )
        return False
