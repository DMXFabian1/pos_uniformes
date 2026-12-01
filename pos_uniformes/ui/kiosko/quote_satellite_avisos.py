"""Los avisos (anuncios) del kiosko: la cartelera, el listener que los trae al
instante, y el acuse cuando alguien toca «Enterada» (se guarda en la base o se
encola sin conexión, y se le avisa a Daniel por Telegram).

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(mejora 3 de legibilidad: terminar de partir la ventana), junto con
`_fecha_iso`, que solo usa esta parte. `QuoteSatelliteWindow` hereda de
`AvisosDelKioskoMixin`, así que se llaman igual que antes
(`self._setup_anuncio_cartelera()`, etc.) y usan el mismo estado
(`self._anuncio_*`). Las pruebas que parchean `get_session` para estos
métodos deben parchear este módulo.
"""

from __future__ import annotations

import logging
from datetime import datetime

from PyQt6.QtCore import QTimer

from pos_uniformes.database.connection import get_session

# Mismo nombre que la ventana: estos métodos salieron de ahí (2026-11-30).
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")


def _fecha_iso(valor) -> datetime | None:
    """Lee un ISO guardado en disco. None si no se puede."""
    try:
        return datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None


class AvisosDelKioskoMixin:
    """Métodos de `QuoteSatelliteWindow` que viven aquí (ver el docstring del módulo)."""

    def _setup_anuncio_cartelera(self) -> None:
        """Crea el controlador de la cartelera y arranca el listener de anuncios.

        Nunca impide que la ventana funcione si algo falla (kiosko robusto).
        """
        try:
            from pos_uniformes.ui.helpers.anuncio_cartelera import AnuncioCartelera
            from pos_uniformes.services.avisos.anuncio_local_cache_service import load_anuncios_cache

            self._anuncio_cartelera = AnuncioCartelera(
                self, al_acusar=self._registrar_acuse_de_aviso
            )
            # Arranca con lo último cacheado (funciona aun sin conexión).
            self._anuncio_cartelera.set_anuncios(load_anuncios_cache())
            self._anuncio_cartelera.start()
        except Exception:  # noqa: BLE001
            self._anuncio_cartelera = None
            return

        # Si hay conexión, el watchdog ya refrescará; forzamos un primer refresco
        # pronto para no depender de su ciclo de 5 min al abrir.
        if not self.offline_mode:
            QTimer.singleShot(1_000, self._start_background_db_refresh)

        # Listener NOTIFY: refresca/avisa al instante cuando cambia un anuncio.
        try:
            from pos_uniformes.ui.helpers.anuncio_listener import AnuncioNotifyListener

            self._anuncio_listener = AnuncioNotifyListener(self)
            self._anuncio_listener.recibido.connect(self._on_anuncio_notify)
            self._anuncio_listener.start()
        except Exception:  # noqa: BLE001
            self._anuncio_listener = None

    def _quien_esta_atendiendo(self) -> str | None:
        """Nombre de la empleada con sesión en venta rápida, si hay alguna.

        Es quien firma el acuse del aviso. Si nadie está logueado el acuse se
        guarda igual (alguien tocó la pantalla) pero sin nombre: vale más un
        «alguien en Entrada lo vio» que nada.
        """
        try:
            vista = getattr(self, "quick_sale_widget", None)
            nombre = getattr(vista, "_employee_name", None) or getattr(
                vista, "_employee_code", None
            )
            return str(nombre).strip() or None if nombre else None
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _quien_esta_atendiendo", exc_info=True)
            return None

    def _avisar_acuse_atrasado(self, subido: dict) -> None:
        """Le avisa a Daniel de un acuse que estuvo esperando a que volviera la PC.

        Se dice de cuándo fue: «lo vieron hace dos horas» y «acaban de verlo»
        no son la misma noticia, y la hora que vale es la del toque.
        """
        from pos_uniformes.services.telegram import telegram_avisos_service as av

        cuando = av.hace_cuanto(_fecha_iso(subido.get("visto_en")))
        texto = av.aviso_de_acuse(
            etiqueta=str(subido.get("etiqueta") or "(aviso)"),
            empleada=subido.get("empleada"),
            pantalla=subido.get("satelite_nombre"),
            faltan=int(subido.get("faltan") or 0),
            cerrado=bool(subido.get("cerrado")),
        )
        if cuando and cuando != "ahora":
            texto += f"\n\n(Lo tocaron {cuando}; la PC principal estaba apagada.)"
        try:
            from pos_uniformes.services.telegram.telegram_service import enviar_mensaje

            enviar_mensaje(texto)
        except Exception:  # noqa: BLE001 — el acuse ya quedó escrito
            logger.exception("No se pudo avisar el acuse atrasado")

    def _registrar_acuse_de_aviso(self, anuncio: dict) -> None:
        """Alguien tocó «Enterada»: lo escribe en la DB y le avisa a Daniel.

        Todo off-thread y best-effort: el aviso ya se cerró en la pantalla y la
        caja no puede quedarse esperando a la PC principal ni a Telegram.
        """
        import threading

        anuncio_id = anuncio.get("id")
        if not anuncio_id:
            return
        etiqueta = (anuncio.get("titulo") or anuncio.get("mensaje") or "(aviso)").strip()
        empleada = self._quien_esta_atendiendo()

        def _worker() -> None:
            try:
                from pos_uniformes.services.kiosko.satellite_identity_service import (
                    get_satellite_id,
                    get_satellite_name,
                )

                mi_id = get_satellite_id()
                mi_nombre = get_satellite_name()
            except Exception:  # noqa: BLE001
                mi_id, mi_nombre = "", ""
            nuevo = False
            faltan = 0
            cerrado = False
            try:
                from pos_uniformes.services.avisos import anuncio_service as asvc

                with get_session() as session:
                    nuevo = not asvc.ya_visto_en(session, int(anuncio_id), mi_id)
                    asvc.marcar_visto(
                        session,
                        int(anuncio_id),
                        satelite=mi_id,
                        satelite_nombre=mi_nombre,
                        empleada=empleada,
                    )
                    # Si ya lo vieron en todas, el aviso terminó su trabajo.
                    cerrado, faltan = asvc.cerrar_si_ya_lo_vieron(session, int(anuncio_id))
                    session.commit()
            except Exception:  # noqa: BLE001 — sin DB se encola, no se pierde
                logger.exception("No se pudo guardar el acuse del aviso %s", anuncio_id)
                try:
                    from pos_uniformes.services.avisos import acuse_local_queue_service as cola

                    cola.encolar(
                        int(anuncio_id), satelite=mi_id, satelite_nombre=mi_nombre,
                        empleada=empleada, etiqueta=etiqueta,
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("Tampoco se pudo encolar el acuse")
                self.marcar_sin_conexion()
                return
            if not nuevo:
                return  # ya se había avisado desde esta pantalla
            try:
                from pos_uniformes.services.telegram import telegram_avisos_service as av
                from pos_uniformes.services.telegram.telegram_service import enviar_mensaje

                enviar_mensaje(
                    av.aviso_de_acuse(
                        etiqueta=etiqueta, empleada=empleada, pantalla=mi_nombre,
                        faltan=faltan, cerrado=cerrado,
                    )
                )
            except Exception:  # noqa: BLE001 — sin internet el acuse igual quedó escrito
                logger.debug("Error ignorado en _worker", exc_info=True)
                pass

        threading.Thread(target=_worker, daemon=True, name="anuncio-acuse").start()

    def _on_anuncio_notify(self, accion: str, anuncio_id: int) -> None:
        """Llega un NOTIFY del canal 'anuncio': recarga y, si aplica, avisa ya."""
        if accion == "inmediato" and anuncio_id:
            self._anuncio_inmediato_pendiente = anuncio_id
        self._start_background_db_refresh()

    def _on_anuncios_ready(self) -> None:
        """El cache de anuncios se refrescó: actualiza la cartelera (hilo de UI)."""
        cartelera = getattr(self, "_anuncio_cartelera", None)
        if cartelera is None:
            return
        from pos_uniformes.services.avisos.anuncio_local_cache_service import load_anuncios_cache

        anuncios = load_anuncios_cache()
        cartelera.set_anuncios(anuncios)
        pendiente = self._anuncio_inmediato_pendiente
        if pendiente:
            self._anuncio_inmediato_pendiente = None
            match = next((a for a in anuncios if a.get("id") == pendiente), None)
            if match:
                cartelera.mostrar_inmediato(match)
