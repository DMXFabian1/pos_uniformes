"""Punto de entrada para la app satelite de Presupuestos."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pos_uniformes.utils.venv_bootstrap import ensure_local_venv_site_packages

ensure_local_venv_site_packages(Path(__file__))

from PyQt6.QtCore import QLockFile, QStandardPaths, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from pos_uniformes.database.connection import init_db
from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import RolUsuario
from pos_uniformes.database.models import Usuario
from pos_uniformes.database.preflight import DatabasePreflightError, assert_database_ready
from pos_uniformes.services.catalogo.catalog_local_cache_service import load_catalog_cache
from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host
from pos_uniformes.ui.kiosko.quote_satellite_window import QuoteSatelliteWindow
from pos_uniformes.utils.config import settings
from pos_uniformes.utils.app_metadata import (
    satellite_display_name,
    satellite_internal_name,
    satellite_windows_icon_path,
)
from pos_uniformes.utils.satellite_excepthook import install_satellite_excepthook


def _show_splash_message(splash, msg: str, detalle: str = "", avance: float | None = None) -> None:
    """Lo que dice la pantalla de arranque: qué hace, qué pasa si no resulta y cuánto lleva."""
    splash.decir(msg, detalle, avance)
    QApplication.processEvents()


def bootstrap_schema() -> None:
    if not settings.auto_create_schema:
        return
    try:
        init_db()
    except SQLAlchemyError as exc:
        print(f"No fue posible inicializar el esquema: {exc}", file=sys.stderr)


def resolve_satellite_operator_id() -> int:
    with get_session() as session:
        users = session.scalars(
            select(Usuario).where(
                Usuario.activo.is_(True),
                Usuario.rol.in_((RolUsuario.CAJERO, RolUsuario.ADMIN)),
            )
        ).all()

        if not users:
            raise RuntimeError("No hay usuarios activos con rol ADMIN o CAJERO para abrir la app satelite.")

        def sort_key(user: Usuario) -> tuple[int, str, int]:
            role_priority = 0 if user.rol == RolUsuario.CAJERO else 1
            return (role_priority, str(user.username).lower(), int(user.id))

        return int(sorted(users, key=sort_key)[0].id)


def _modo_servidor_de_impresion(app) -> int:
    """`--servidor-impresion`: despacha la cola SIN abrir el kiosko.

    En la tienda las impresoras de etiquetas cuelgan del kiosko, y el kiosko no
    tiene Python —el lanzador solo le baja este .exe—, así que el servicio del
    repo no se podía instalar ahí. Con esto el mismo ejecutable sirve de
    servidor de impresión con la pantalla apagada (Daniel, 2026-10-05).

    Va ANTES del candado de instancia única: este proceso y la ventana del
    kiosko pueden convivir en la misma PC, cada uno con el suyo.
    """
    import logging

    from pos_uniformes.ui.helpers.servidor_impresion_runner import (
        correr,
        es_servidor_de_impresion,
        tomar_candado,
    )
    from pos_uniformes.utils.log_servidor_impresion import manejador_rotativo

    # Con tope (1 MB × 5, 2026-12-16): antes crecía para siempre.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[manejador_rotativo()],
    )
    log = logging.getLogger("servidor_impresion")

    forzar = "--forzar" in sys.argv
    drenar = "--drenar" in sys.argv
    es_servidor, origen = es_servidor_de_impresion()
    if not es_servidor and not forzar:
        # Una Estación no tiene impresoras: despachar desde ahí reclamaría los
        # trabajos de las demás para mandarlos a una impresora que no existe.
        log.warning(
            "Esta PC (%s) está marcada como «Estación», no como «Servidor de "
            "impresión». No arranco. Cámbialo en el menú admin → «Rol de "
            "impresión de esta PC».", origen,
        )
        return 2
    if not drenar and not tomar_candado():
        log.info("Ya hay un servidor de impresión corriendo en esta PC. No arranco otro.")
        return 0
    bootstrap_schema()
    return correr(app, drenar=drenar, origen=origen)


def _modo_medir(app) -> int:
    """`--medir`: el Medidor MAXIMODA, SIN abrir el kiosko (2026-12-16).

    Daniel: «si hacemos las pruebas aquí [en la Mac] es muy probable que nada
    falle». El kiosko no tiene Python, así que el mismo .exe mide su PC: la
    máquina, el disco, la red y las lecturas de Venta rápida y membresía.
    SOLO LEE (la base se abre de solo lectura). Va antes del candado de
    instancia única: se puede correr con el kiosko abierto.
    """
    import os
    from pathlib import Path

    from PyQt6.QtWidgets import QLabel

    from pos_uniformes.services.diagnostico import medidor_pc_runner as runner
    from pos_uniformes.utils.config import satellite_data_dir

    aviso = QLabel("Medidor MAXIMODA\n\nMidiendo esta PC (solo lee, no cambia nada).\nTarda como un minuto…")
    aviso.setWindowTitle("Medidor MAXIMODA")
    aviso.setMargin(24)
    aviso.setMinimumWidth(460)
    aviso.show()
    QApplication.processEvents()

    def _avance(texto: str) -> None:
        aviso.setText(f"Medidor MAXIMODA\n\nMidiendo esta PC (solo lee, no cambia nada).\n{texto}")
        QApplication.processEvents()

    carpeta = Path(satellite_data_dir()) / "reportes" / "mediciones"
    try:
        datos = runner.medir_todo(carpeta / "_prueba_disco", modo="Kiosko", avance=_avance)
        txt, js = runner.guardar_reporte(datos, carpeta)
        runner.copiar_a_compartida([txt, js])
    except Exception as exc:  # noqa: BLE001 — se le dice a quien lo corrió
        aviso.close()
        QMessageBox.warning(None, "Medidor MAXIMODA", f"No se pudo terminar la medición.\n\n{exc}")
        return 1
    aviso.close()
    try:
        os.startfile(str(txt))  # type: ignore[attr-defined]  # Windows: Bloc de notas
    except Exception:  # noqa: BLE001
        QMessageBox.information(None, "Medidor MAXIMODA", f"Listo. El reporte quedó en:\n{txt}")
    return 0


def main() -> int:
    # Una excepcion que escape de un slot no debe cerrar el kiosko.
    install_satellite_excepthook()
    # Como en main.py: sin esto, el motor web (WhatsApp Web, el mapa) no se
    # puede cargar después y todo abre en el navegador. En el ejecutable del
    # kiosko, que no trae el motor web, no cambia nada.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    if "--servidor-impresion" in sys.argv:
        return _modo_servidor_de_impresion(app)
    if "--medir" in sys.argv:
        return _modo_medir(app)
    # Log a archivo: el .exe no tiene consola (console=False) y sin esto los
    # errores (p. ej. «cobrada sin anotar») no quedaban en ningún lado.
    # Nivel INFO, igual que el POS; con POS_UNIFORMES_LOG_NIVEL=DEBUG también
    # quedan los errores que el kiosko ignora (ver utils/log_rotativo.py).
    from pos_uniformes.utils.kiosk_logging import configurar_log_kiosko
    from pos_uniformes.utils.log_rotativo import nivel_configurado

    ruta_del_log = configurar_log_kiosko(nivel=nivel_configurado())
    # Medidor de trabas y registro de cierres de golpe (2026-12-06): no cambia
    # nada de lo que se ve; deja en el log dónde se trabó la pantalla.
    from pos_uniformes.utils import medidor_de_trabas

    app._medidor_de_trabas = medidor_de_trabas.instalar(ruta_del_log.parent if ruta_del_log else None)
    app.setApplicationName(satellite_internal_name())  # carpeta de datos: no cambiar
    app.setOrganizationName("POSUniformes")
    from pos_uniformes.utils.qt_spanish import instalar_espanol_qt

    instalar_espanol_qt(app)  # Sí/No/Cancelar en vez de Yes/No/Cancel
    from pos_uniformes.ui.helpers.avisos_bonitos import instalar as instalar_avisos

    instalar_avisos(app)  # los QMessageBox con la cara del programa
    icon_path = satellite_windows_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))

    # ── Instancia única ───────────────────────────────────────────────
    lock_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    lock_file = QLockFile(str(Path(lock_dir) / "presupuestos_satelite.lock"))
    if not lock_file.tryLock(100):
        QMessageBox.information(
            None,
            "Ya está abierto",
            "Presupuestos Satélite ya está corriendo.\n\nBusca la ventana en la barra de tareas.",
        )
        return 0
    # El menu admin necesita soltar este candado antes de reiniciar la app
    # (os.execv) — si no, la instancia nueva muere con "Ya esta abierto".
    app._instance_lock = lock_file

    # ── Splash ────────────────────────────────────────────────────────
    from pos_uniformes.ui.helpers.satellite_splash import SplashDelKiosko
    from pos_uniformes.utils.app_metadata import version_visible

    splash = SplashDelKiosko(version_visible())
    splash.show()
    app.processEvents()

    # ── Arranque ──────────────────────────────────────────────────────
    # Meilisearch es LOCAL de esta PC: arranca solo (si está instalado) y
    # re-indexa en background — también cuando la PC principal está apagada.
    # Sin DB conserva el índice persistido en disco de la última vez online,
    # así la búsqueda con typos funciona igual en modo offline.
    try:
        from pos_uniformes.services.meilisearch_service import autostart_and_reindex
        autostart_and_reindex()
    except Exception as exc:  # noqa: BLE001
        print(f"Meilisearch no disponible: {exc}", file=sys.stderr)

    _show_splash_message(
        splash, "Buscando la PC principal…", "Es la que guarda las ventas y el catálogo.", 0.05
    )
    # Se espera un poco a que la PC principal aparezca. El caso que duele es la
    # luz: vuelve, todo se prende junto, el servidor tarda en levantar Postgres
    # y el kiosko —que bootea en segundos— probaba UNA vez y se quedaba en modo
    # local toda la mañana. Si ya está encendida, esto no cuesta nada: vuelve
    # en el primer intento.
    from pos_uniformes.services.kiosko.satellite_startup_service import ESPERA_ARRANQUE_SEG, esperar_base

    def _esperando(intento: int, restan: int) -> None:
        # No solo cuánto falta: qué va a pasar cuando se acabe la espera.
        _show_splash_message(
            splash,
            "Esperando a la PC principal…",
            f"Todavía no contesta. Si en {int(restan)} s no aparece, abro con el catálogo guardado.",
            1 - (restan / ESPERA_ARRANQUE_SEG if ESPERA_ARRANQUE_SEG else 1),
        )

    connection_available = esperar_base(avisar=_esperando)

    window = None
    if connection_available:
        # El sondeo solo dice que el puerto contesta. Con la red parpadeando,
        # la conexión de verdad puede fallar un segundo después — y el 02/10 eso
        # dejó al kiosko SIN ABRIR («Arranque no disponible: connection timeout
        # expired») teniendo su modo local perfectamente bueno. Si cualquier
        # paso de aquí falla, se cae a local en vez de rendirse: un kiosko que
        # no abre es un kiosko que no vende.
        _show_splash_message(splash, "Conectando con la tienda…", "La PC principal ya contestó.", 0.45)
        try:
            bootstrap_schema()
            assert_database_ready()
            _show_splash_message(splash, "Cargando el catálogo…", "Escuelas, prendas y precios al día.", 0.75)
            operator_id = resolve_satellite_operator_id()
            window = QuoteSatelliteWindow(user_id=operator_id, offline_mode=False)
        except DatabasePreflightError as exc:
            # Esta sí para todo: la base está, pero con un esquema que este
            # programa no entiende. Abrir en local escondería el problema y
            # alguien vendería contra un catálogo que ya no cuadra.
            splash.close()
            QMessageBox.critical(None, getattr(exc, "titulo", "Base de datos no lista"), str(exc))
            return 1
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "La base contestó el sondeo pero no la conexión (%s); se abre en local.", exc
            )
            connection_available = False

    if window is None:
        _show_splash_message(
            splash, "Abriendo en modo local",
            "La PC principal no contestó: trabajo con el catálogo guardado y subo las ventas cuando vuelva.", 0.75,
        )
        local_cache = load_catalog_cache()
        if local_cache is None:
            # Es el único caso en que de verdad no se puede abrir: sin catálogo
            # no hay precios ni SKUs que buscar. Se dice qué pasa y qué hacer,
            # sin pedirle que "revise la red" — eso no lo va a hacer nadie en
            # el mostrador.
            splash.close()
            QMessageBox.warning(
                None,
                "Falta encender la PC principal",
                "Esta pantalla todavía no tiene su copia del catálogo, y la PC "
                "principal (la de atrás) no contesta.\n\n"
                "Enciéndela, espera dos minutos y vuelve a abrir este programa.\n\n"
                "Si ya está encendida, avisa: puede ser la red.",
            )
            return 1
        window = QuoteSatelliteWindow(
            user_id=None,
            offline_mode=True,
            offline_catalog_cache=local_cache,
        )

    _show_splash_message(splash, "Listo", "", 1.0)
    window.showFullScreen()
    splash.finish(window)
    # WhatsApp listo antes de la primera credencial (2026-12-02).
    from pos_uniformes.ui.helpers.abrir_consultas import programar_precarga_whatsapp

    programar_precarga_whatsapp(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
