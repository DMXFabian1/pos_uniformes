"""La página de Conteos del kiosko: el gafete de quien cuenta, el aviso de
conteos vencidos, la hoja y la tira para imprimir, empezar, capturar,
comparar, revisar, reasignar y borrar conteos, y el mapa de escuelas.

Los métodos salieron tal cual de `ui/kiosko/quote_satellite_window.py` el 2026-11-30
(fase 4 del plan de arquitectura, sección 7), junto con `_COLOR_SEMAFORO`.
`QuoteSatelliteWindow` hereda de `ConteosDelKioskoMixin`, así que se llaman
igual que antes (`self._refresh_conteos_vista()`, etc.) y usan el mismo
estado (`self._conteos_*`, `self.conteos_*`...).

Para las pruebas: lo que aquí se usa de `get_session` y `QMessageBox` se
parcha en ESTE módulo (`pos_uniformes.ui.kiosko.quote_satellite_conteos`), no en la
ventana.
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.database.connection import get_session
from pos_uniformes.ui.views.quick_sale_view import QuickSaleWidget

# El mismo logger de antes, para que el log del kiosko no cambie.
logger = logging.getLogger("pos_uniformes.ui.kiosko.quote_satellite_window")

#: Los colores del kiosko para el semáforo compartido. La **regla** de cuándo
#: algo está en rojo vive en `conteo_mapa_service.semaforo`; aquí solo se
#: traduce a la paleta de la Libreta, que es la que usa esta pantalla.
_COLOR_SEMAFORO = {"rojo": "#b91c1c", "ambar": "#b45309", "verde": "#8a8177"}


class ConteosDelKioskoMixin:
    """Métodos de la página de Conteos de `QuoteSatelliteWindow` (ver el docstring del módulo)."""

    def _build_conteos_page(self) -> QWidget:
        """Página "Conteos": donde se trabaja.

        Entra con gafete (cada conteo lleva nombre) y usa las mismas piezas
        que la Libreta — gate, saludo, tarjetas de números, secciones — para
        que se sienta la misma app y no un módulo pegado.
        """
        from pos_uniformes.ui.views.quick_sale_view import _GATE_STYLE

        page = QWidget()
        page_layout = QVBoxLayout()
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page.setLayout(page_layout)

        # ── Gate: la misma pantalla que Libreta y Venta rápida ──────────
        from pos_uniformes.ui.helpers.pantalla_de_gafete import construir_gate

        gate = construir_gate(
            emoji="📋",
            titulo="Conteos",
            ayuda="Escanea tu gafete para contar",
            hoja=_GATE_STYLE,
            al_escanear=self._on_conteos_gate_scan,
        )
        self.conteos_gate = gate.raiz
        self.conteos_gate_input = gate.entrada
        self.conteos_gate_error = gate.error
        page_layout.addWidget(self.conteos_gate)

        # ── Zona de trabajo ─────────────────────────────────────────────
        self.conteos_work = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Encabezado: saludo grande + subtítulo, como la Libreta.
        header = QHBoxLayout()
        header.setSpacing(8)
        titulo_col = QVBoxLayout()
        titulo_col.setSpacing(0)
        self.conteos_titulo_label = QLabel("📋 Conteos")
        self.conteos_titulo_label.setObjectName("libretaSaludo")
        titulo_col.addWidget(self.conteos_titulo_label)
        self.conteos_quien_label = QLabel("")
        self.conteos_quien_label.setObjectName("libretaSubtitulo")
        titulo_col.addWidget(self.conteos_quien_label)
        header.addLayout(titulo_col)
        header.addStretch()
        actualizar_btn = QPushButton("Actualizar")
        actualizar_btn.setAutoDefault(False)
        actualizar_btn.clicked.connect(self._refresh_conteos_vista)
        header.addWidget(actualizar_btn)
        # El calendario de vigencias es cosa del dueño; a las chicas no les dice nada.
        # La ventana de auditoría: comparar con conteos anteriores, ver cómo
        # evoluciona y sacar pedidos sin tener que entrar a revisar (2026-09-22).
        self.conteos_historial_btn = QPushButton("📊 Historial")
        self.conteos_historial_btn.setAutoDefault(False)
        self.conteos_historial_btn.setToolTip(
            "Todos los conteos de cada escuela: compararlos, ver cómo evoluciona y decidir pedidos"
        )
        self.conteos_historial_btn.clicked.connect(self._open_conteo_historial)
        header.addWidget(self.conteos_historial_btn)
        self.conteos_calendario_btn = QPushButton("📅 Calendario")
        self.conteos_calendario_btn.setAutoDefault(False)
        self.conteos_calendario_btn.clicked.connect(lambda: self._set_page("calendario"))
        header.addWidget(self.conteos_calendario_btn)
        salir_btn = QPushButton("Salir")
        salir_btn.setAutoDefault(False)
        salir_btn.clicked.connect(self._conteos_logout)
        header.addWidget(salir_btn)
        layout.addLayout(header)

        # Tarjetas de números: la destacada dice qué toca.
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self._conteos_cards: dict[str, tuple[QFrame, QLabel, QLabel, QLabel]] = {}
        for index, (key, titulo) in enumerate(
            (("por_contar", "POR CONTAR"), ("por_revisar", "POR REVISAR"),
             ("a_medias", "A MEDIAS"), ("mias", "MÍAS"))
        ):
            card = QFrame()
            card.setObjectName("libretaCardDestacada" if index == 0 else "libretaCard")
            card_ly = QVBoxLayout()
            card_ly.setContentsMargins(16, 12, 16, 12)
            card_ly.setSpacing(2)
            t = QLabel(titulo)
            t.setObjectName("libretaCardTituloClaro" if index == 0 else "libretaCardTitulo")
            v = QLabel("—")
            v.setObjectName("libretaCardValorClaro" if index == 0 else "libretaCardValor")
            sub = QLabel("")
            sub.setObjectName("libretaCardSubClaro" if index == 0 else "libretaCardSub")
            sub.setWordWrap(True)
            card.setMinimumWidth(0)
            card_ly.addWidget(t)
            card_ly.addWidget(v)
            card_ly.addWidget(sub)
            card.setLayout(card_ly)
            cards_row.addWidget(card, 1)
            self._conteos_cards[key] = (card, t, v, sub)
        self._conteos_cards["por_revisar"][0].setVisible(False)
        self.conteos_cards_row = cards_row
        self.conteos_cards_widget = QWidget()
        self.conteos_cards_widget.setLayout(cards_row)
        layout.addWidget(self.conteos_cards_widget)

        # Barra de acciones con marco (como la de la Libreta): los tres
        # pasos, y los dos que se hacen aquí son botones.
        self.conteos_acciones_bar = QFrame()
        self.conteos_acciones_bar.setObjectName("libretaAccionesBar")
        acciones_ly = QHBoxLayout(self.conteos_acciones_bar)
        acciones_ly.setContentsMargins(12, 8, 12, 8)
        acciones_ly.setSpacing(8)
        orden_btn = QPushButton("🖨 Imprimir otra hoja")
        orden_btn.setAutoDefault(False)
        orden_btn.setToolTip("Para contar algo que no está en la lista de arriba")
        orden_btn.clicked.connect(lambda: self._conteos_imprimir_hoja())
        acciones_ly.addWidget(orden_btn)
        self.conteos_imprimir_otra_btn = orden_btn
        acciones_ly.addStretch()
        empezar_btn = QPushButton("＋ Ya conté — capturar lo que anoté")
        empezar_btn.setObjectName("primaryButton")
        empezar_btn.setAutoDefault(False)
        empezar_btn.clicked.connect(self._conteos_empezar)
        acciones_ly.addWidget(empezar_btn)
        self.conteos_ya_conte_btn = empezar_btn
        layout.addWidget(self.conteos_acciones_bar)

        def _panel() -> tuple[QFrame, QVBoxLayout]:
            marco = QFrame()
            marco.setObjectName("libretaPanel")
            interior = QVBoxLayout(marco)
            interior.setContentsMargins(10, 10, 10, 10)
            interior.setSpacing(8)
            return marco, interior

        # Aviso en ámbar cuando no hay servidor (mismo tono que la Libreta).
        self.conteos_pendiente_label = QLabel("")
        self.conteos_pendiente_label.setStyleSheet("font-size: 12px; color: #b9770e;")
        self.conteos_pendiente_label.setWordWrap(True)
        self.conteos_pendiente_label.setVisible(False)
        layout.addWidget(self.conteos_pendiente_label)

        # Lo que toca contar, con su botón de imprimir en el renglón: es lo
        # primero que necesita ver quien entra a contar (2026-09-22).
        self.conteos_toca_titulo = QLabel("TE TOCA CONTAR")
        self.conteos_toca_titulo.setObjectName("libretaSeccion")
        layout.addWidget(self.conteos_toca_titulo)
        self.conteos_toca_panel, self.conteos_toca_box = _panel()
        layout.addWidget(self.conteos_toca_panel)

        self.conteos_jornadas_titulo = QLabel("JORNADAS SIN TERMINAR  ·  toca Seguir para retomar la tuya")
        self.conteos_jornadas_titulo.setObjectName("libretaSeccion")
        layout.addWidget(self.conteos_jornadas_titulo)
        self.conteos_jornadas_panel, self.conteos_jornadas_box = _panel()
        layout.addWidget(self.conteos_jornadas_panel)

        self.conteos_revisar_titulo = QLabel("POR REVISAR  ·  terminadas, esperando que las apliques")
        self.conteos_revisar_titulo.setObjectName("libretaSeccion")
        self.conteos_revisar_titulo.setVisible(False)
        layout.addWidget(self.conteos_revisar_titulo)
        self.conteos_revisar_panel, self.conteos_revisar_box = _panel()
        self.conteos_revisar_panel.setVisible(False)
        layout.addWidget(self.conteos_revisar_panel)

        # Para la empleada, en lugar de la barra de arriba: un solo botón, bajo
        # su lista, para lo que no está ahí. Elige qué y luego la misma pregunta
        # de «Contar ›» (paso 3, 2026-12-03). Va después de las secciones que
        # se reacomodan, así que siempre queda al final de ellas.
        self.conteos_otra_fila = QWidget()
        otra_ly = QHBoxLayout(self.conteos_otra_fila)
        otra_ly.setContentsMargins(0, 0, 0, 0)
        self.conteos_otra_btn = QPushButton("＋ Contar otra cosa…")
        self.conteos_otra_btn.setAutoDefault(False)
        self.conteos_otra_btn.setMinimumHeight(44)
        self.conteos_otra_btn.setToolTip("Para contar algo que no está en la lista")
        self.conteos_otra_btn.clicked.connect(self._conteos_contar_otra_cosa)
        otra_ly.addWidget(self.conteos_otra_btn)
        otra_ly.addStretch()
        self.conteos_otra_fila.setVisible(False)
        layout.addWidget(self.conteos_otra_fila)

        # Tablero: TODAS las escuelas y prendas básicas con su último conteo
        # (antes eran solo las 8 jornadas más recientes, y Daniel no veía las
        # demás — 2026-09-14).
        # Desde el 20/09 el tablero es el MAPA (Daniel: "una guía visual para ver
        # qué está contado y qué no… la sección Conteos"); la tabla de siempre
        # queda a un clic (ahí vive el doble clic al comparativo).
        titulo_fila = QHBoxLayout()
        self.conteos_mapa_titulo = QLabel("ESCUELAS Y BÁSICOS  ·  qué está contado y qué no")
        self.conteos_mapa_titulo.setObjectName("libretaSeccion")
        titulo_fila.addWidget(self.conteos_mapa_titulo, 1)
        # Para quien viene a contar, el panorama de la tienda va cerrado: lo abre
        # si tiene curiosidad, no le estorba mientras trabaja.
        self.conteos_mapa_abrir_btn = QPushButton("Ver cómo va la tienda")
        self.conteos_mapa_abrir_btn.setAutoDefault(False)
        self.conteos_mapa_abrir_btn.setCheckable(True)
        self.conteos_mapa_abrir_btn.toggled.connect(self._conteos_alternar_mapa)
        self.conteos_mapa_abrir_btn.setVisible(False)
        titulo_fila.addWidget(self.conteos_mapa_abrir_btn)
        self.conteos_ver_tabla_btn = QPushButton("Ver tabla")
        self.conteos_ver_tabla_btn.setAutoDefault(False)
        self.conteos_ver_tabla_btn.setCheckable(True)
        self.conteos_ver_tabla_btn.setToolTip("La lista de siempre: doble clic en una escuela abre el comparativo con su conteo anterior")
        self.conteos_ver_tabla_btn.toggled.connect(self._conteos_alternar_tabla)
        titulo_fila.addWidget(self.conteos_ver_tabla_btn)
        # El mapa de Leaflet con todas las escuelas del municipio y su anillo de
        # conteo, calculado al abrirlo (Daniel 10/10: «el mapa al satélite»).
        self.conteos_mapa_escuelas_btn = QPushButton("🏫 Mapa de escuelas")
        self.conteos_mapa_escuelas_btn.setAutoDefault(False)
        self.conteos_mapa_escuelas_btn.setToolTip("Abre en el navegador el mapa de las escuelas con cómo va su conteo ahora (necesita internet para el mapa) · Ctrl+Shift+M")
        self.conteos_mapa_escuelas_btn.clicked.connect(self._abrir_mapa_escuelas)
        titulo_fila.addWidget(self.conteos_mapa_escuelas_btn)
        layout.addLayout(titulo_fila)
        from pos_uniformes.ui.dialogs.conteo_mapa_dialog import ConteoMapaWidget

        # `auto=False`: se arma cuando la página se abre (_refresh_conteos_vista),
        # no al construir la ventana (WebEngine + consulta por Wi-Fi).
        self.conteos_mapa = ConteoMapaWidget(auto=False, scroll_propio=False)
        # El botón de una prenda del mapa saca su hoja en tira, sin preguntar
        # destino: es una sola y elegir estorba (2026-09-22).
        self.conteos_mapa.imprimir_prenda.connect(self._conteos_imprimir_prenda_del_mapa)
        layout.addWidget(self.conteos_mapa, 1)
        self.conteos_historial_table = QTableWidget(0, 6)
        self.conteos_historial_table.setObjectName("libretaTabla")
        self.conteos_historial_table.setHorizontalHeaderLabels(
            ["Escuela / prenda", "Último conteo", "Fecha", "Quién", "Tallas", "Estado"]
        )
        self.conteos_historial_table.verticalHeader().setVisible(False)
        self.conteos_historial_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.conteos_historial_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.conteos_historial_table.setShowGrid(False)
        self.conteos_historial_table.setAlternatingRowColors(True)
        self.conteos_historial_table.setMinimumHeight(180)
        # Doble clic en una escuela: el comparativo de su último conteo contra
        # el anterior (Daniel 2026-09-14: "una vez aplicado no puedo volver a verlo").
        self.conteos_historial_table.cellDoubleClicked.connect(self._conteos_comparar_fila)
        hh = self.conteos_historial_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.conteos_historial_table.setVisible(False)
        layout.addWidget(self.conteos_historial_table, 1)

        aviso = QLabel("Lo que se captura queda pendiente de revisión: no cambia el inventario solo.")
        aviso.setObjectName("libretaSubtitulo")
        layout.addWidget(aviso)

        self.conteos_layout = layout
        self.conteos_work.setLayout(layout)
        self.conteos_work.setVisible(False)
        page_layout.addWidget(self.conteos_work, 1)
        self._conteos_code: str | None = None
        self._conteos_nombre = ""
        return page

    def _build_conteo_banner(self) -> QWidget:
        """Aviso de conteo pendiente (oculto si no hay nada vencido)."""
        self.conteo_banner = QFrame()
        self.conteo_banner.setObjectName("conteoBanner")
        self.conteo_banner.setStyleSheet(
            "#conteoBanner { background: #fff3e0; border: 1px solid #e0a96d; border-radius: 10px; }"
            "#conteoBanner QLabel { color: #8a4b1a; font-weight: 700; background: transparent; border: none; }"
        )
        row = QHBoxLayout()
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(10)
        self.conteo_banner_label = QLabel("")
        row.addWidget(self.conteo_banner_label, 1)
        # Antes imprimía directo (ConteoOrdenDialog) sin gafete y sin dejar
        # huella: esa era una de las puertas por donde salían hojas repetidas.
        # Ahora lleva a Conteos, donde imprimir abre la jornada a tu nombre.
        banner_btn = QPushButton("Ir a Conteos")
        banner_btn.setObjectName("secondaryButton")
        banner_btn.clicked.connect(lambda: self._set_page("conteos"))
        row.addWidget(banner_btn)
        self.conteo_banner.setLayout(row)
        self.conteo_banner.setVisible(False)
        return self.conteo_banner

    def _refresh_conteo_banner(self) -> None:
        """Consulta escuelas con conteo vencido y muestra/oculta el banner.

        La consulta va en un hilo: corre cada 10 min y por Wi-Fi podía dejar
        la pantalla congelada hasta que Postgres contestara.
        """
        banner = getattr(self, "conteo_banner", None)
        if banner is None:
            return
        if self.offline_mode:
            banner.setVisible(False)
            return
        if getattr(self, "_conteo_banner_running", False):
            return
        self._conteo_banner_running = True
        import threading

        def _worker() -> None:
            vencidas = None
            try:
                from pos_uniformes.services.inventario.conteo_calendario_service import (
                    escuelas_con_conteo_vencido,
                )
                from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

                if probe_database_host():
                    with get_session() as session:
                        vencidas = escuelas_con_conteo_vencido(session)
            except Exception:  # noqa: BLE001 — sin conexión: no molestar
                vencidas = None
            finally:
                self._conteo_banner_running = False
                try:
                    self._conteo_banner_ready.emit(vencidas)
                except RuntimeError:
                    pass  # la ventana ya se cerró

        threading.Thread(target=_worker, daemon=True, name="conteo-banner").start()

    def _on_conteo_banner_ready(self, vencidas) -> None:
        banner = getattr(self, "conteo_banner", None)
        if banner is None:
            return
        n = len(vencidas or [])
        if n == 0:
            banner.setVisible(False)
            return
        if n == 1:
            texto = f"⚠  Conteo pendiente: {vencidas[0].escuela_nombre}"
        else:
            texto = f"⚠  Conteo pendiente en {n} escuelas"
        self.conteo_banner_label.setText(texto)
        banner.setVisible(True)

    def _refresh_conteos_pendiente(self) -> None:
        """Qué escuelas traen conteo vencido, en la página Conteos.

        Es la misma consulta del banner, dicha en voz alta: quien entra aquí
        viene a trabajar y lo primero que necesita saber es qué toca.
        """
        etiqueta = getattr(self, "conteos_pendiente_label", None)
        if etiqueta is None:
            return
        from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

        # Sonda corta antes de tocar SQLAlchemy: con el servidor apagado, una
        # conexión sin límite congela la pantalla (esto corre en el hilo de UI).
        if self.offline_mode or not probe_database_host(0.5):
            etiqueta.setText("Sin conexion con la PC principal: no se puede saber qué escuela toca.")
            etiqueta.setVisible(True)
            self._conteos_card("por_contar", "—", "sin conexión")
            return
        etiqueta.setVisible(False)
        try:
            from pos_uniformes.services.inventario.conteo_calendario_service import (
                escuelas_con_conteo_vencido,
            )

            with get_session() as session:
                vencidas = escuelas_con_conteo_vencido(session)
        except Exception:  # noqa: BLE001 — sin conexión: no molestar
            etiqueta.setText("")
            return
        self._conteos_pintar_pendiente(vencidas)

    def _conteos_pintar_pendiente(self, vencidas, *, sin_conexion: bool = False) -> None:
        """Pinta la tarjeta POR CONTAR y el aviso de conexión con lo que ya se
        leyó (en el hilo de `_refresh_conteos_vista`, desde 2026-12-03).
        `vencidas` None = no se pudo leer: no se toca la tarjeta."""
        etiqueta = getattr(self, "conteos_pendiente_label", None)
        if etiqueta is None:
            return
        if sin_conexion:
            etiqueta.setText("Sin conexion con la PC principal: no se puede saber qué escuela toca.")
            etiqueta.setVisible(True)
            self._conteos_card("por_contar", "—", "sin conexión")
            return
        etiqueta.setVisible(False)
        if vencidas is None:
            etiqueta.setText("")
            return
        nombres = ", ".join(v.escuela_nombre for v in vencidas[:2])
        if len(vencidas) > 2:
            nombres += f" y {len(vencidas) - 2} más"
        self._conteos_card(
            "por_contar", str(len(vencidas)),
            f"toca: {nombres}" if vencidas else "todo al día",
        )

    def _conteos_card(self, key: str, valor: str, sub: str = "") -> None:
        """Escribe una tarjeta de números de Conteos (si existe)."""
        cards = getattr(self, "_conteos_cards", None) or {}
        if key not in cards:
            return
        card, _t, v, s_ = cards[key]
        v.setText(valor)
        s_.setText(sub)
        s_.setVisible(bool(sub))

    def _conteos_es_dueno(self) -> bool:
        from pos_uniformes.services.inventario.conteo_jornada_service import DUENO_CODE

        return str(self._conteos_code or "") == DUENO_CODE

    def _conteos_destacar_card(self, key: str) -> None:
        """Cuál de las tarjetas va en color: la que dice qué hacer ahora.
        Para el dueño, lo que espera su revisión; para contar, lo que toca."""
        for nombre, (card, titulo, valor, sub) in getattr(self, "_conteos_cards", {}).items():
            on = nombre == key
            card.setObjectName("libretaCardDestacada" if on else "libretaCard")
            titulo.setObjectName("libretaCardTituloClaro" if on else "libretaCardTitulo")
            valor.setObjectName("libretaCardValorClaro" if on else "libretaCardValor")
            sub.setObjectName("libretaCardSubClaro" if on else "libretaCardSub")
            for w in (card, titulo, valor, sub):
                w.style().unpolish(w)
                w.style().polish(w)

    def _conteos_aplicar_rol(self) -> None:
        """La pantalla se acomoda a quién entró (2026-09-22, Daniel: "el diseño
        abruma"): quien viene a contar ve lo suyo; el dueño, el panorama.

        - Empleada: lo que le toca, con su botón de imprimir, y capturar. El
          mapa de toda la tienda queda cerrado detrás de un botón.
        - Dueño: las tarjetas de números (lo que espera su revisión primero),
          el calendario y el mapa abierto, como hasta ahora.
        """
        dueno = self._conteos_es_dueno()
        for nombre in ("conteos_cards_widget", "conteos_calendario_btn", "conteos_historial_btn"):
            w = getattr(self, nombre, None)
            if w is not None:
                w.setVisible(dueno)
        if dueno:
            # Lo que está frenado esperándolo va primero y en color; "mías" no
            # le dice nada al dueño.
            cards = getattr(self, "_conteos_cards", {})
            fila = getattr(self, "conteos_cards_row", None)
            if "mias" in cards:
                cards["mias"][0].setVisible(False)
            revisar = cards.get("por_revisar")
            if revisar is not None and fila is not None and fila.indexOf(revisar[0]) > 0:
                fila.removeWidget(revisar[0])
                fila.insertWidget(0, revisar[0], 1)
            self._conteos_destacar_card("por_revisar")
        else:
            self._conteos_destacar_card("por_contar")
        self._conteos_ordenar_secciones(dueno)
        # La barra de arriba: el dueño la conserva con sus dos botones; la
        # empleada tiene uno solo bajo su lista («Contar otra cosa»), porque
        # cada renglón ya trae su «Contar ›».
        for nombre, visible in (
            ("conteos_acciones_bar", dueno),
            ("conteos_otra_fila", not dueno),
        ):
            w = getattr(self, nombre, None)
            if w is not None:
                w.setVisible(visible)
        jornadas_titulo = getattr(self, "conteos_jornadas_titulo", None)
        if jornadas_titulo is not None:
            jornadas_titulo.setText(
                "JORNADAS SIN TERMINAR  ·  toca Seguir para retomar la tuya" if dueno
                else "LO QUE VA A MEDIAS  ·  toca Seguir para retomar lo tuyo"
            )
        # El mapa: abierto para el dueño; para la empleada, un botón que lo abre.
        boton = getattr(self, "conteos_mapa_abrir_btn", None)
        mapa = getattr(self, "conteos_mapa", None)
        tabla_btn = getattr(self, "conteos_ver_tabla_btn", None)
        titulo = getattr(self, "conteos_mapa_titulo", None)
        if boton is not None:
            boton.setVisible(not dueno)
            if not dueno and boton.isChecked():
                boton.setChecked(False)
        if titulo is not None:
            titulo.setText(
                "ESCUELAS Y BÁSICOS  ·  qué está contado y qué no" if dueno
                else "CÓMO VA LA TIENDA"
            )
        if tabla_btn is not None:
            tabla_btn.setVisible(dueno)
            if not dueno and tabla_btn.isChecked():
                tabla_btn.setChecked(False)
        if mapa is not None:
            mapa.setVisible(dueno)

    def _conteos_ordenar_secciones(self, dueno: bool) -> None:
        """El orden de las secciones según quién entró.

        - Dueño: lo que espera su revisión, luego lo que toca contar, luego
          las jornadas a medias (como hasta ahora).
        - Empleada (paso 3, 2026-12-03): primero lo suyo a medias, que es lo
          que hay que terminar, y luego lo que le toca.
        """
        layout = getattr(self, "conteos_layout", None)
        nombres = (
            ("conteos_revisar_titulo", "conteos_revisar_panel", "conteos_toca_titulo", "conteos_toca_panel",
             "conteos_jornadas_titulo", "conteos_jornadas_panel") if dueno
            else ("conteos_jornadas_titulo", "conteos_jornadas_panel", "conteos_toca_titulo", "conteos_toca_panel",
                  "conteos_revisar_titulo", "conteos_revisar_panel")
        )
        orden = [w for w in (getattr(self, n, None) for n in nombres) if w is not None]
        if layout is None or len(orden) < 2 or any(layout.indexOf(w) < 0 for w in orden):
            return
        if [layout.indexOf(w) for w in orden] == sorted(layout.indexOf(w) for w in orden):
            return   # ya están en ese orden
        base = min(layout.indexOf(w) for w in orden)
        for w in orden:
            layout.removeWidget(w)
        for i, w in enumerate(orden):
            layout.insertWidget(base + i, w)

    def _open_conteo_historial(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_historial_dialog import abrir_historial_conteos

        if not self._conteos_es_dueno():
            return  # el historial es del dueño (el botón ya está oculto para las demás)
        if self.offline_mode:
            QMessageBox.information(
                self, "Sin conexión",
                "El historial se lee de la PC principal. Enciéndela e intenta de nuevo.",
            )
            return
        abrir_historial_conteos(self)

    def _conteos_alternar_mapa(self, abierto: bool) -> None:
        mapa = getattr(self, "conteos_mapa", None)
        boton = getattr(self, "conteos_mapa_abrir_btn", None)
        if mapa is None:
            return
        mapa.setVisible(abierto)
        if boton is not None:
            boton.setText("Ocultar" if abierto else "Ver cómo va la tienda")
        if abierto:
            mapa.recargar()

    def _conteos_pintar_toca(self, filas) -> None:
        """La lista de lo que toca contar: un renglón por escuela o tipo de
        básicos, con el botón que imprime SU hoja sin preguntar."""
        box = getattr(self, "conteos_toca_box", None)
        titulo = getattr(self, "conteos_toca_titulo", None)
        if box is None:
            return
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        dueno = self._conteos_es_dueno()
        if titulo is not None:
            titulo.setText(("LO QUE TOCA CONTAR" if dueno else "TE TOCA CONTAR") + (f"  ·  {len(filas)}" if filas else ""))
        if not filas:
            vacio = QLabel("Todo al día: nada vencido ni sin contar. 🎉")
            vacio.setObjectName("libretaPanelVacio")
            box.addWidget(vacio)
            return
        mostrar = filas[:5]
        for fila in mostrar:
            box.addWidget(self._conteos_fila_toca(fila))
        if len(filas) > len(mostrar):
            mas = QPushButton(f"▾ ver las otras {len(filas) - len(mostrar)}")
            mas.setObjectName("toolbarGhostButton")
            mas.setAutoDefault(False)
            mas.setStyleSheet("border: none; color: #a8481f; font-size: 13px; background: transparent;")
            mas.clicked.connect(lambda _c=False, f=filas: self._conteos_pintar_toca_todas(f))
            box.addWidget(mas)

    def _conteos_pintar_toca_todas(self, filas) -> None:
        box = getattr(self, "conteos_toca_box", None)
        if box is None:
            return
        while box.count():
            item = box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        for fila in filas:
            box.addWidget(self._conteos_fila_toca(fila))

    def _conteos_fila_toca(self, fila) -> QWidget:
        card = QFrame()
        card.setObjectName("libretaCard")
        card.setMinimumHeight(54)
        ly = QHBoxLayout(card)
        ly.setContentsMargins(16, 10, 12, 10)
        ly.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        nombre = QLabel(fila.titulo)
        nombre.setStyleSheet("font-size: 15px; font-weight: 800; color: #2c2a27; background: transparent; border: none;")
        col.addWidget(nombre)
        # El color lo dice el semáforo compartido (conteo_mapa_service.semaforo),
        # no este widget: hasta el 22/09 el kiosko tenía su propia regla y una
        # escuela con tallas en rojo — lo más urgente — salía en gris, mientras
        # que en el mapa salía en rojo. Dos semáforos que se contradecían.
        color = _COLOR_SEMAFORO.get(fila.salud, "#8a8177")
        if fila.ultimo.fecha is None:
            detalle = fila.motivo
        elif fila.empezado:
            # Se contó una parte: la hoja saldrá solo con lo que falta.
            detalle = f"{fila.motivo} · se contó {fila.ultimo.texto()}"
        else:
            detalle = f"{fila.motivo} · último: {fila.ultimo.texto()}"
        sub = QLabel(detalle)
        sub.setWordWrap(True)
        sub.setStyleSheet(f"font-size: 12px; color: {color}; background: transparent; border: none;")
        col.addWidget(sub)
        ly.addLayout(col, 1)
        # Un solo botón: «Contar ›» pregunta en papel o en la pantalla (Daniel,
        # 2026-12-03: «que elijan cada vez»). Antes era «Imprimir hoja».
        boton = QPushButton("Contar ›")
        boton.setObjectName("primaryButton")
        boton.setAutoDefault(False)
        boton.setMinimumSize(120, 44)
        boton.clicked.connect(
            lambda _c=False, f=fila: self._conteos_contar(
                escuela_id=f.escuela_id, tipo_pieza=f.tipo_pieza, titulo=f.titulo,
                solo_lo_que_falta=f.empezado,
            )
        )
        ly.addWidget(boton)
        return card

    def _refresh_conteos_vista(self) -> None:
        """Lo pendiente, las jornadas abiertas y (dueño) lo que falta revisar.

        La lectura va en un hilo: por Wi-Fi son ~2 s y antes congelaba la
        pantalla completa (2026-09-22). Mientras llega, lo que ya estaba
        pintado se queda y el encabezado dice que está actualizando.
        """
        # Antes aquí se llamaba `_refresh_conteos_pendiente()`, que esperaba a la
        # PC principal y consultaba en el hilo de la pantalla: la congelaba en
        # cada refresco. Desde 2026-12-03 esa lectura va en el mismo hilo que
        # todo lo demás y se pinta al llegar (paso 2 del rediseño).
        if getattr(self, "_conteos_cargando", False):
            return
        code = str(self._conteos_code or "")
        # El mapa se arma con la misma lectura cuando lo va a ver el dueño (lo
        # tiene abierto) o ya está a la vista; si no, solo se lee el resumen.
        mapa_w = getattr(self, "conteos_mapa", None)
        from pos_uniformes.services.inventario.conteo_reglas import DUENO_CODE

        con_mapa = mapa_w is not None and (code == DUENO_CODE or mapa_w.isVisible())
        self._conteos_cargando = True
        self._conteos_avisar_cargando(True)
        import threading

        def _worker() -> None:
            datos = {"code": code, "abiertas": [], "por_revisar": [], "recientes": [], "toca": [], "sin_conexion": False,
                     "vencidas": None, "mapa": None}
            try:
                from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

                if self.offline_mode or not probe_database_host(0.5):
                    datos["sin_conexion"] = True
                    datos["sin_red"] = True   # la PC principal no contesta
                else:
                    from pos_uniformes.services.inventario import conteo_jornada_service as jn
                    from pos_uniformes.services.inventario import conteo_mapa_service as mapa_service
                    from pos_uniformes.services.inventario.conteo_calendario_service import (
                        escuelas_con_conteo_vencido,
                    )

                    with get_session() as session:
                        try:   # como antes: si esto falla, la página sigue
                            datos["vencidas"] = escuelas_con_conteo_vencido(session)
                        except Exception:  # noqa: BLE001
                            logger.debug("Conteos: no se pudo leer lo vencido", exc_info=True)
                            session.rollback()
                        cache: dict = {}   # las tallas de cada escuela, una sola vez
                        jornadas_abiertas = jn.jornadas_abiertas(session)
                        pendientes = jn.jornadas_por_revisar(session) if code == jn.DUENO_CODE else []
                        # Todo en lote: antes eran ~150 idas a la base (99 solo
                        # para el avance de las 35 por revisar).
                        avances = jn.avances_en_lote(session, list(jornadas_abiertas) + list(pendientes), cache=cache)
                        datos["abiertas"] = [
                            (jn.ref(j), avances[int(j.id)], jn.puede_seguirla(j, code))
                            for j in jornadas_abiertas
                        ]
                        datos["por_revisar"] = [(jn.ref(j), avances[int(j.id)]) for j in pendientes]
                        datos["recientes"] = jn.tablero_conteos(session, cache=cache)
                        # Una sola lectura de las tallas para «lo que toca» y el
                        # mapa (antes eran dos, más ~70 del mapa por su lado).
                        resumen = mapa_service.todo(session) if con_mapa else mapa_service.resumen(session)
                        datos["mapa"] = resumen if con_mapa else None
                        datos["toca"] = jn.lo_que_toca(session, mapa=resumen)
            except Exception:  # noqa: BLE001 — sin conexión: la página sigue
                logger.exception("Conteos: no se pudieron leer las jornadas")
                datos["sin_conexion"] = True
            finally:
                self._conteos_datos_listos.emit(datos)

        threading.Thread(target=_worker, daemon=True, name="conteos-vista").start()

    def _conteos_avisar_cargando(self, cargando: bool) -> None:
        etiqueta = getattr(self, "conteos_quien_label", None)
        if etiqueta is not None and cargando:
            etiqueta.setText("actualizando…")

    def _on_conteos_datos_listos(self, datos) -> None:
        """Ya llegó lo de la base (o no hubo conexión): se pinta."""
        self._conteos_cargando = False
        from pos_uniformes.ui.helpers.conteos_jornadas_helper import pintar_jornadas

        code = str(datos.get("code") or "")
        if code != str(self._conteos_code or ""):
            return   # cambió de persona mientras cargaba
        pintar_jornadas(
            self,
            abiertas=datos.get("abiertas") or [],
            por_revisar=datos.get("por_revisar") or [],
            recientes=datos.get("recientes") or [],
            code=code,
        )
        pintar_pendiente = getattr(self, "_conteos_pintar_pendiente", None)
        if pintar_pendiente is not None:
            pintar_pendiente(datos.get("vencidas"), sin_conexion=bool(datos.get("sin_red")))
        self._conteos_aplicar_rol()
        self._conteos_pintar_toca(datos.get("toca") or [])
        mapa = getattr(self, "conteos_mapa", None)
        if mapa is not None and mapa.isVisible():
            if datos.get("mapa"):
                mapa.poner_datos(datos["mapa"])   # lo que ya se leyó: no vuelve a la base
            else:
                mapa.recargar()   # en hilo; no más de una vez por minuto

    def _conteos_imprimir_hoja(
        self, *, escuela_id=None, tipo_pieza: str = "", titulo: str = "", prenda: str = "",
        solo_lo_que_falta: bool = False, preguntar_destino: bool = True, destino: str = "",
    ) -> None:
        """La hoja de conteo en papel carta (HP), para una escuela o prenda.

        Mismo orden y numeración que la pantalla de captura. La tira térmica
        de antes sigue en el admin (Ctrl+Shift+A → Conteos) como respaldo.
        Con `titulo` ya decidido (otra hoja de una jornada en proceso) no pregunta qué.

        `preguntar_destino=False` la manda derecho a la tira, sin el selector:
        es lo que pide el botón de **una** prenda en el mapa, donde elegir entre
        carta y tira para una sola hoja estorba más de lo que ayuda (Daniel,
        2026-09-22). Cuando son varias prendas se sigue preguntando.

        `destino` («carta» o «tira») ya decidido: no vuelve a preguntar. Lo usa
        «Contar ›», que pregunta papel o pantalla de una vez (2026-12-03).
        """
        from types import SimpleNamespace

        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoNuevaJornadaDialog

        # Imprimir cuenta como empezar a contar: queda a nombre de quien
        # imprime, y por eso hace falta el gafete (2026-09-18).
        if self._conteos_contado_por() is None:
            return
        if titulo:
            dlg = SimpleNamespace(escuela_id=escuela_id, tipo_pieza=tipo_pieza, titulo=titulo, prenda=prenda, abierta_elegida=lambda: None)
        else:
            dlg = ConteoNuevaJornadaDialog(self, titulo="Imprimir hoja de conteo", boton="Imprimir")
            if dlg.exec() != int(QDialog.DialogCode.Accepted):
                return
            abierta = dlg.abierta_elegida()
            if abierta is not None and not self._conteos_confirmar_otra_hoja(abierta):
                return
        from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host

        if self.offline_mode or not probe_database_host(0.5):
            QMessageBox.warning(self, "Sin conexión", "La hoja se arma con el catálogo de la PC principal. Enciéndela e intenta de nuevo.")
            return

        # Quien imprime decide a dónde va: carta (HP) o tira (tickets). La
        # tira es el respaldo cuando la HP anda fallando (2026-09-11).
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoDestinoDialog

        if destino:
            pass   # ya lo eligió en «¿Cómo vas a contar?»
        elif preguntar_destino:
            destino_dlg = ConteoDestinoDialog(self, titulo=dlg.titulo)
            if destino_dlg.exec() != int(QDialog.DialogCode.Accepted) or not destino_dlg.destino:
                return
            destino = destino_dlg.destino
        else:
            destino = ConteoDestinoDialog.TIRA
        if destino == ConteoDestinoDialog.TIRA:
            self._conteos_imprimir_tira(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))
            self._conteos_anotar_impresion(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))
            return
        try:
            from pos_uniformes.services.inventario.conteo_hoja_carta_service import (
                construir_hoja_html,
                grupos_para_hoja,
            )

            with get_session() as session:
                titulo, grupos = grupos_para_hoja(
                    session, escuela_id=dlg.escuela_id, tipo_pieza=dlg.tipo_pieza, prenda=getattr(dlg, "prenda", ""),
                    solo_lo_que_falta=solo_lo_que_falta,
                )
            if not grupos:
                QMessageBox.information(self, "Sin piezas", f"{titulo} no tiene piezas para contar.")
                return
            html = construir_hoja_html(grupos, titulo=titulo, quien=str(self._conteos_nombre or ""))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo armar la hoja", str(exc))
            return
        from pos_uniformes.ui.helpers.conteo_hoja_carta_print_helper import imprimir_hoja_carta

        if imprimir_hoja_carta(self, html, f"Hoja de conteo · {titulo}"):
            self._set_status(f"Hoja de {titulo} enviada a la impresora.")
            self._conteos_anotar_impresion(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))

    def _conteos_confirmar_otra_hoja(self, abierta) -> bool:
        """Esa escuela ya la está contando alguien (o ya imprimió su hoja):
        antes de gastar papel, que lo diga con todas sus letras."""
        cuando = abierta.iniciada_at.strftime("%H:%M") if abierta.iniciada_at else "hoy"
        hoja = abierta.hoja_texto
        caja = QMessageBox(self)
        caja.setIcon(QMessageBox.Icon.Warning)
        caja.setWindowTitle("Esa hoja ya se imprimió")
        caja.setText(
            f"{abierta.titulo} la está contando {abierta.quien} desde las {cuando}"
            + (f" ({hoja})." if hoja else ".")
        )
        caja.setInformativeText(
            "Si ya tienen esa hoja en la mano, no hace falta otra: cuando terminen, capturan en esa misma jornada.\n"
            "Imprime otra solo si se van a repartir las prendas."
        )
        otra = caja.addButton("Sí, imprimir otra hoja", QMessageBox.ButtonRole.AcceptRole)
        caja.addButton("No imprimir", QMessageBox.ButtonRole.RejectRole)
        caja.setDefaultButton(caja.buttons()[-1])
        caja.exec()
        return caja.clickedButton() is otra

    def _conteos_anotar_impresion(self, escuela_id, tipo_pieza: str, prenda: str = "") -> None:
        """La hoja salió: la jornada queda abierta a nombre de quien imprimió
        (o se anota una hoja más en la que ya estaba). Best-effort."""
        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        try:
            with get_session() as session:
                jornada, ya_habia = jn.registrar_impresion(
                    session, escuela_id=escuela_id, tipo_pieza=tipo_pieza, prenda=prenda,
                    empleada_code=str(self._conteos_code or ""), empleada_nombre=str(self._conteos_nombre or ""),
                )
                session.commit()
                titulo, quien = jornada.titulo, jornada.empleada_nombre or jornada.empleada_code
        except Exception:  # noqa: BLE001 — la hoja ya salió; esto es la huella
            logger.exception("Conteos: no se pudo anotar la impresión de la hoja")
            return
        self._set_status(f"{titulo}: hoja impresa, queda en proceso a nombre de {quien}." if not ya_habia else f"{titulo}: otra hoja para la jornada de {quien}.")
        self._refresh_conteos_vista()

    def _conteos_imprimir_prenda_del_mapa(self, escuela_id, tipo_pieza: str, prenda: str) -> None:
        """El botón 🖨 de una prenda en «Cómo va la tienda».

        Sale su hoja y nada más, en tira. Pasa por el mismo camino que las
        demás, así que sigue pidiendo gafete y queda anotado a nombre de quien
        imprime; lo único que se salta es el selector de destino."""
        from pos_uniformes.services.inventario.conteo_jornada_service import nombre_corto_prenda

        corto = nombre_corto_prenda(prenda) if prenda else ""
        titulo = corto or (f"Básicos · {tipo_pieza}" if tipo_pieza else "Conteo")
        self._conteos_imprimir_hoja(
            escuela_id=escuela_id, tipo_pieza=tipo_pieza, titulo=titulo, prenda=prenda,
            solo_lo_que_falta=True, preguntar_destino=False,
        )

    def _conteos_imprimir_tira(self, escuela_id: int | None, tipo_pieza: str, prenda: str = "") -> None:
        """La hoja de siempre en la impresora de tickets: una tira por prenda.

        Mismo generador que el admin (`conteo_sheet_service`) y misma salida
        (`open_conteo_print_dialog`, que en un kiosko la encola al servidor).
        """
        from pos_uniformes.services.inventario.conteo_sheet_service import (
            build_conteo_sheets,
            build_conteo_sheets_basicos,
        )
        from pos_uniformes.ui.dialogs.conteo_print_dialog import open_conteo_print_dialog

        try:
            with get_session() as session:
                if escuela_id is None:
                    from pos_uniformes.services.inventario.conteo_jornada_service import nombre_corto_prenda

                    titulo = f"Básicos · {nombre_corto_prenda(prenda)}" if prenda else (f"Básicos · {tipo_pieza}" if tipo_pieza else "Básicos")
                    sheets = build_conteo_sheets_basicos(session, tipo_pieza=tipo_pieza or None, prenda=prenda or None)
                else:
                    from pos_uniformes.database.models import Escuela

                    escuela = session.get(Escuela, escuela_id)
                    titulo = escuela.nombre if escuela is not None else f"Escuela {escuela_id}"
                    sheets = build_conteo_sheets(session, escuela_id, titulo)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudieron armar las tiras", str(exc))
            return
        if not sheets:
            QMessageBox.information(self, "Sin piezas", f"{titulo} no tiene piezas para contar.")
            return
        open_conteo_print_dialog(self, f"Conteo — {titulo}", sheets)
        self._set_status(f"{len(sheets)} tiras de {titulo} enviadas a la impresora de tickets.")

    def _conteos_empezar(self) -> None:
        """Abre una jornada nueva y entra directo a capturar."""
        quien = self._conteos_contado_por()
        if quien is None:
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoNuevaJornadaDialog

        dlg = ConteoNuevaJornadaDialog(self)
        if dlg.exec() != int(QDialog.DialogCode.Accepted):
            return
        self._conteos_contar_en_pantalla(dlg.escuela_id, dlg.tipo_pieza, getattr(dlg, "prenda", ""))

    def _conteos_contar(
        self, *, escuela_id, tipo_pieza: str = "", titulo: str = "", prenda: str = "",
        solo_lo_que_falta: bool = False,
    ) -> None:
        """«Contar ›»: pregunta una vez si en papel o aquí en la pantalla.

        Papel → la hoja de siempre, ya sin preguntar a qué impresora.
        Pantalla → abre la jornada y entra directo a capturar.
        (Paso 3 del rediseño; Daniel, 2026-12-03: «que elijan cada vez».)
        """
        if self._conteos_contado_por() is None:
            return
        from pos_uniformes.ui.dialogs.conteo_como_dialog import ConteoComoDialog, preguntar_como

        como = preguntar_como(self, titulo=titulo)
        if not como:
            return
        if como == ConteoComoDialog.PANTALLA:
            self._conteos_contar_en_pantalla(escuela_id, tipo_pieza, prenda)
            return
        self._conteos_imprimir_hoja(
            escuela_id=escuela_id, tipo_pieza=tipo_pieza, titulo=titulo or "Conteo", prenda=prenda,
            solo_lo_que_falta=solo_lo_que_falta, destino=como,
        )

    def _conteos_contar_otra_cosa(self) -> None:
        """Lo que no está en la lista: elige qué y luego la misma pregunta.
        Si eso ya lo está contando alguien, ofrece seguirlo en lugar de abrir otro."""
        if self._conteos_contado_por() is None:
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoNuevaJornadaDialog

        dlg = ConteoNuevaJornadaDialog(self, titulo="Contar otra cosa", boton="Siguiente ›")
        if dlg.exec() != int(QDialog.DialogCode.Accepted):
            return
        abierta = dlg.abierta_elegida()
        if abierta is not None:
            self._conteos_ofrecer_seguir(abierta)
            return
        self._conteos_contar(
            escuela_id=dlg.escuela_id, tipo_pieza=dlg.tipo_pieza,
            titulo=dlg.titulo, prenda=getattr(dlg, "prenda", ""),
        )

    def _conteos_contar_en_pantalla(self, escuela_id, tipo_pieza: str = "", prenda: str = "") -> None:
        """Abre la jornada a nombre de quien cuenta y entra a capturar. Si ya
        la está contando alguien, no abre otra: ofrece seguir esa."""
        quien = self._conteos_contado_por()
        if quien is None:
            return
        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        try:
            with get_session() as session:
                jornada = jn.abrir_jornada(
                    session,
                    escuela_id=escuela_id,
                    tipo_pieza=tipo_pieza,
                    prenda=prenda,
                    empleada_code=str(self._conteos_code or ""),
                    empleada_nombre=str(self._conteos_nombre or ""),
                )
                session.commit()
                session.refresh(jornada)
                foto = jn.ref(jornada)
            # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
            logger.info("Conteo: jornada %s (%s) abierta por %s", foto.id, foto.titulo, quien)
        except jn.JornadaEnProceso as en_proceso:
            # Ya la está contando alguien: no se abre otra, se sigue esa.
            self._conteos_ofrecer_seguir(jn.ref(en_proceso.jornada))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se pudo abrir la jornada", str(exc))
            return
        self._conteos_capturar(foto)

    def _conteos_ofrecer_seguir(self, foto) -> None:
        """Esa escuela ya tiene una jornada abierta: seguirla (capturar en la
        misma) o imprimir otra hoja para repartirse las prendas."""
        cuando = foto.iniciada_at.strftime("%H:%M") if foto.iniciada_at else "hoy"
        caja = QMessageBox(self)
        caja.setWindowTitle("Ya la están contando")
        caja.setText(f"{foto.titulo} la empezó {foto.quien} a las {cuando} y sigue a medias.")
        caja.setInformativeText("Captura en esa misma jornada; lo que anotes queda a tu nombre.")
        seguir = caja.addButton("Seguirla", QMessageBox.ButtonRole.AcceptRole)
        otra_hoja = caja.addButton("Imprimir otra hoja", QMessageBox.ButtonRole.ActionRole)
        caja.addButton(QMessageBox.StandardButton.Cancel)
        caja.setDefaultButton(seguir)
        caja.exec()
        pulsado = caja.clickedButton()
        if pulsado is seguir:
            self._conteos_capturar(foto)
        elif pulsado is otra_hoja:
            self._conteos_imprimir_hoja(escuela_id=foto.escuela_id, tipo_pieza=foto.tipo_pieza, titulo=foto.titulo, prenda=getattr(foto, "prenda", ""))

    def _conteos_capturar(self, foto) -> None:
        """Abre la captura amarrada a una jornada (nueva o retomada)."""
        quien = self._conteos_contado_por()
        if quien is None:
            return
        from pos_uniformes.ui.dialogs.conteo_subir_dialog import ConteoSubirDialog

        ConteoSubirDialog(
            self, contado_por=quien, jornada=foto, empleada_code=str(self._conteos_code or "")
        ).exec()
        self._refresh_conteo_banner()
        self._refresh_conteos_vista()

    def _conteos_comparar_fila(self, fila: int, _col: int = 0) -> None:
        """Abre el comparativo de la última jornada terminada de esa escuela."""
        item = self.conteos_historial_table.item(fila, 0)
        jornada_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if jornada_id is None:
            self._set_status("Esa escuela todavía no tiene un conteo terminado que comparar.")
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoComparativoDialog

        ConteoComparativoDialog(self, jornada_id=int(jornada_id)).exec()

    def _conteos_eliminar(self, foto) -> None:
        """Borra una jornada a medias (duplicada o abierta por error) con lo
        que llevara capturado. Nunca tocó el inventario, así que no se pierde
        nada aplicado."""
        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        code = str(self._conteos_code or "")
        if not jn.puede_eliminarla(foto, code):
            self._set_status("Solo el dueño, o quien la abrió, puede eliminarla.")
            return
        r = QMessageBox.question(
            self, "Eliminar jornada",
            f"Se borra la jornada de {foto.titulo} ({foto.quien}, {jn.cuando(foto.iniciada_at)}) y lo que llevara capturado.\n\n¿Eliminar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            from pos_uniformes.database.models import ConteoJornada

            with get_session() as session:
                j = session.get(ConteoJornada, foto.id)
                n = jn.eliminar_jornada(session, j, empleada_code=code) if j is not None else 0
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se eliminó", str(exc))
            return
        # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
        logger.info(
            "Conteo: jornada %s (%s, de %s) eliminada por %s con %s tallas",
            foto.id, foto.titulo, foto.quien, code, n,
        )
        self._set_status(f"Jornada de {foto.titulo} eliminada" + (f" ({n} tallas)." if n else "."))
        self._refresh_conteos_vista()

    def _conteos_reasignar(self, foto) -> None:
        """El dueño pasa una jornada a medias a otra empleada."""
        from PyQt6.QtWidgets import QInputDialog

        from pos_uniformes.services.inventario import conteo_jornada_service as jn

        if str(self._conteos_code or "") != jn.DUENO_CODE:
            self._set_status("Solo el dueño reasigna jornadas.")
            return
        try:
            from pos_uniformes.database.models import Empleada

            with get_session() as session:
                gente = [
                    (str(e.codigo).upper(), str(e.nombre_completo or ""))
                    for e in session.query(Empleada).filter(Empleada.activo.is_(True)).order_by(Empleada.nombre_completo).all()
                ]
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Sin conexión", str(exc))
            return
        gente = [g for g in gente if g[0] != foto.empleada_code]
        if not gente:
            self._set_status("No hay otra empleada activa a quién pasársela.")
            return
        opciones = [f"{n} ({c})" if n else c for c, n in gente]
        elegido, ok = QInputDialog.getItem(
            self, "Reasignar jornada", f"¿A quién le pasas {foto.titulo}?", opciones, 0, False,
        )
        if not ok or not elegido:
            return
        a_code, a_nombre = gente[opciones.index(elegido)]
        try:
            from pos_uniformes.database.models import ConteoJornada

            with get_session() as session:
                j = session.get(ConteoJornada, foto.id)
                if j is not None:
                    jn.reasignar_jornada(session, j, a_code=a_code, a_nombre=a_nombre, por_code=jn.DUENO_CODE)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "No se reasignó", str(exc))
            return
        # Rastro (2026-11-30): quién hizo qué, para el log del kiosko.
        logger.info(
            "Conteo: jornada %s (%s) pasa de %s a %s (%s) por %s",
            foto.id, foto.titulo, foto.empleada_code, a_code, a_nombre, jn.DUENO_CODE,
        )
        self._set_status(f"{foto.titulo} ahora es de {a_nombre or a_code}.")
        self._refresh_conteos_vista()

    def _conteos_revisar(self, foto) -> None:
        """El dueño revisa y corrige (o no usa) una jornada terminada.

        Con «Siguiente por revisar» (en el «✓ Listo» de la ventana) se abre la
        que sigue, para revisar en tanda sin volver a la tarjeta."""
        from pos_uniformes.services.inventario.conteo_jornada_service import DUENO_CODE

        if str(self._conteos_code or "") != DUENO_CODE:
            self._set_status("Solo el dueño revisa conteos.")
            return
        from pos_uniformes.ui.dialogs.conteo_jornada_dialogs import ConteoRevisionDialog

        vistas: set[int] = set()
        while foto is not None and int(foto.id) not in vistas:
            vistas.add(int(foto.id))
            dlg = ConteoRevisionDialog(self, jornada=foto, revisada_por=DUENO_CODE)
            dlg.exec()
            foto = getattr(dlg, "siguiente_jornada", None)
        self._refresh_conteo_banner()
        self._refresh_conteos_vista()

    def _open_conteo_orden(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_orden_dialog import ConteoOrdenDialog

        ConteoOrdenDialog(self).exec()
        self._refresh_conteo_banner()

    def _conteos_alternar_tabla(self, tabla: bool) -> None:
        self.conteos_historial_table.setVisible(tabla)
        self.conteos_mapa.setVisible(not tabla)
        self.conteos_ver_tabla_btn.setText("Ver mapa" if tabla else "Ver tabla")

    def _abrir_mapa_escuelas(self) -> None:
        from pos_uniformes.ui.helpers.abrir_consultas import abrir_mapa_escuelas

        abrir_mapa_escuelas(self)

    def _open_conteo_mapa(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_mapa_dialog import ConteoMapaDialog

        ConteoMapaDialog(self).exec()

    def _open_conteo_subir(self) -> None:
        from pos_uniformes.ui.dialogs.conteo_subir_dialog import ConteoSubirDialog

        # Cada conteo queda a nombre de quien pasó el gafete. Sin gafete no
        # se abre: el diálogo escribe en `contado_por` y ese dato tiene que
        # servir para preguntarle a alguien.
        quien = self._conteos_contado_por()
        if quien is None:
            return
        ConteoSubirDialog(self, contado_por=quien).exec()
        self._refresh_conteo_banner()

    def _conteos_contado_por(self) -> str | None:
        """Quién está contando, tal como se guardará. None si no hay gafete."""
        code = getattr(self, "_conteos_code", None)
        if not code:
            self._set_status("Pasa tu gafete para contar.")
            return None
        nombre = getattr(self, "_conteos_nombre", "") or ""
        return f"{nombre} ({code})" if nombre else str(code)

    def _on_conteos_gate_scan(self) -> None:
        """Gafete en la página Conteos. Mismo criterio que la Libreta."""
        code = QuickSaleWidget._clean_scanned_code(self.conteos_gate_input.text())
        self.conteos_gate_input.clear()
        if not code:
            return
        if not self._gafete_libreta_valido(code):
            self.conteos_gate_error.setText(f"Gafete '{code}' no encontrado o inactivo.")
            self.conteos_gate_error.setVisible(True)
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)
            return
        from pos_uniformes.services.inventario.conteo_jornada_service import DUENO_CODE

        # El gafete del dueño ya no basta: además, su PIN (2026-11-19).
        if code == DUENO_CODE and not self._pedir_pin_dueno("Para abrir Conteos como dueño."):
            self.conteos_gate_error.setText("No se confirmó el PIN del dueño.")
            self.conteos_gate_error.setVisible(True)
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)
            return
        self.conteos_gate_error.setVisible(False)
        self._conteos_code = code
        self._conteos_nombre = self._nombre_de_gafete(code)

        if code == DUENO_CODE:
            self.conteos_titulo_label.setText("📋 Conteos de la tienda")
            self.conteos_quien_label.setText("")
        else:
            self.conteos_titulo_label.setText(f"Hola, {self._conteos_nombre or code} 👋")
            self.conteos_quien_label.setText("")
        self.conteos_gate.setVisible(False)
        self.conteos_work.setVisible(True)
        self._refresh_conteos_vista()

    def _nombre_de_gafete(self, code: str) -> str:
        """Nombre completo de la empleada. Cadena vacía si no se puede leer."""
        if getattr(self, "offline_mode", False):
            return ""
        try:
            from sqlalchemy import select as _select

            from pos_uniformes.database.models import Empleada

            with get_session() as session:
                emp = session.scalar(_select(Empleada).where(Empleada.codigo == code))
            return str(emp.nombre_completo) if emp is not None else ""
        except Exception:  # noqa: BLE001 — sin nombre se usa el código
            logger.exception("Conteos: no se pudo leer el nombre de '%s'", code)
            return ""

    def _conteos_logout(self) -> None:
        """Cierra la sesión de conteo: la página vuelve al gafete."""
        self._conteos_code = None
        self._conteos_nombre = ""
        self.conteos_work.setVisible(False)
        self.conteos_gate.setVisible(True)
        self.conteos_gate_error.setVisible(False)
        # El cursor solo se mueve si de verdad estás parado en Conteos: si no,
        # este foco diferido llega tarde y se lo quita a otra pantalla.
        if getattr(self, "current_page_key", None) == "conteos":
            QTimer.singleShot(0, self.conteos_gate_input.setFocus)
