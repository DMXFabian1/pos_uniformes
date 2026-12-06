"""Centro de WhatsApp de la Oficina (2026-12-04, solo ADMIN).

Dany: «una especie de centro de control … en el que yo lo haga, para
gestionar el marketing por WhatsApp, tampoco quiero estar molestándolos a
cada rato y se den de baja».

Pestañas: Avisos (Monedero, apartados y gracias por la compra), Campañas (promociones, una por una),
Bajas, Historial y Reglas. Nada se manda solo: el programa abre el chat con
el mensaje listo, el dueño da Enviar en WhatsApp y luego marca aquí «Ya lo
envié», «Saltar» o «Pidió BAJA». Todas las reglas están en
services/whatsapp/centro_whatsapp_service.py.
"""

from __future__ import annotations

import logging
from datetime import timezone

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.database.connection import get_session
from pos_uniformes.database.models import Cliente, WhatsappCampana
from pos_uniformes.services.clientes.telefono import enmascarar_telefono
from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw
from pos_uniformes.ui.styles import clientes_styles

_logger = logging.getLogger(__name__)

#: Textos para arrancar una campaña. {cliente} = primer nombre,
#: {monedero} = su saldo. El pie de baja se agrega solo.
PLANTILLAS_CAMPANA: dict[str, str] = {
    "Regreso a clases": (
        "Hola {cliente} 👋, ya tenemos uniformes para el próximo ciclo escolar en MAXIMODA. "
        "Te esperamos en tienda 🧡"
    ),
    "Recordar su Monedero": (
        "Hola {cliente} 👋, tienes {monedero} en tu Monedero MAXIMODA para tu próxima compra. "
        "¡Te esperamos!"
    ),
    "Liquidación": (
        "Hola {cliente} 👋, tenemos prendas en Liquidación en MAXIMODA mientras haya existencia. "
        "Pásate a verlas 🧡"
    ),
    "En blanco": "Hola {cliente} 👋, ",
}


def open_centro_whatsapp_dialog(parent, *, usuario_id: int) -> None:
    CentroWhatsappDialog(parent, usuario_id=usuario_id).exec()


def _item(texto: str) -> QTableWidgetItem:
    return QTableWidgetItem(texto)


def _boton(texto: str, estilo: str) -> QPushButton:
    b = QPushButton(texto)
    b.setObjectName(estilo)
    b.setAutoDefault(False)
    return b


def _tabla(columnas: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setObjectName("cliTabla")
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(34)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def _fecha(momento) -> str:
    if momento is None:
        return ""
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone().strftime("%d/%m/%Y %H:%M")


class CentroWhatsappDialog(QDialog):
    def __init__(self, parent, *, usuario_id: int, abrir_sesion=get_session, abrir_chat=None) -> None:
        super().__init__(parent)
        clientes_styles.aplicar(self)
        self.usuario_id = int(usuario_id)
        self._abrir_sesion = abrir_sesion
        if abrir_chat is None:
            from pos_uniformes.ui.helpers.abrir_consultas import abrir_whatsapp_web

            abrir_chat = abrir_whatsapp_web
        self._abrir_chat_externo = abrir_chat
        self._avisos: list[cw.Aviso] = []
        self._campana: dict | None = None  # {"id", "nombre", "texto"}
        self._pendientes: list[cw.Destinataria] = []
        self._chat_abierto_para: str | None = None
        self._aviso_abierto: str | None = None

        self.setWindowTitle("Centro de WhatsApp")
        self.resize(1080, 720)
        ly = QVBoxLayout(self)
        ly.setContentsMargins(18, 18, 18, 14)
        ly.setSpacing(12)
        encabezado = QFrame()
        encabezado.setObjectName("cliHeaderCard")
        ly_enc = QVBoxLayout(encabezado)
        ly_enc.setContentsMargins(18, 14, 18, 14)
        titulo = QLabel("💬 Centro de WhatsApp")
        titulo.setObjectName("cliTitulo")
        sub = QLabel("Avisos y promociones a clientas, sin molestarlas. Nada se manda solo: tú das Enviar.")
        sub.setObjectName("cliSubtitulo")
        ly_enc.addWidget(titulo)
        ly_enc.addWidget(sub)
        ly.addWidget(encabezado)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("fichaPestanas")
        self._pestana_avisos = self._tab_avisos()
        self._pestana_campanas = self._tab_campanas()
        self._pestana_bajas = self._tab_bajas()
        self._pestana_historial = self._tab_historial()
        self.tabs.addTab(self._pestana_avisos, "Avisos")
        self.tabs.addTab(self._pestana_campanas, "Campañas")
        self.tabs.addTab(self._pestana_bajas, "Bajas")
        self.tabs.addTab(self._pestana_historial, "Historial")
        self.tabs.addTab(self._tab_reglas(), "Reglas")
        self.tabs.currentChanged.connect(self._al_cambiar_pestana)
        ly.addWidget(self.tabs, 1)
        cerrar = _boton("Cerrar", "toolbarGhostButton")
        cerrar.clicked.connect(self.accept)
        ly.addWidget(cerrar, alignment=Qt.AlignmentFlag.AlignRight)
        self.cargar_avisos()

    # ─── Utilidades ──────────────────────────────────────────────────────

    def _hacer(self, accion, *, guardar: bool = True):
        """Corre `accion(session)`; con `guardar`, commit si sale bien."""
        try:
            with self._abrir_sesion() as session:
                try:
                    resultado = accion(session)
                    if guardar:
                        session.commit()
                    return resultado
                except Exception:
                    session.rollback()
                    raise
        except cw.CentroWhatsappError as exc:
            QMessageBox.warning(self, "Centro de WhatsApp", str(exc))
        except Exception as exc:  # noqa: BLE001
            _logger.exception("Centro de WhatsApp: operación fallida")
            QMessageBox.critical(self, "Centro de WhatsApp", f"No se pudo completar.\n\n{exc}")
        return None

    def _leer(self, consulta):
        return self._hacer(consulta, guardar=False)

    def _abrir_chat(self, telefono: str, texto: str) -> bool:
        if not self._abrir_chat_externo(cw.url_whatsapp(telefono, texto), self):
            QMessageBox.warning(self, "Centro de WhatsApp", "No se pudo abrir WhatsApp.")
            return False
        return True

    def _al_cambiar_pestana(self, _indice: int) -> None:
        actual = self.tabs.currentWidget()
        if actual is self._pestana_avisos:
            self.cargar_avisos()
        elif actual is self._pestana_campanas:
            self.cargar_campanas()
        elif actual is self._pestana_bajas:
            self.cargar_bajas()
        elif actual is self._pestana_historial:
            self.cargar_historial()

    # ─── Avisos ──────────────────────────────────────────────────────────

    def _tab_avisos(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        nota = QLabel(
            "Avisos de servicio: no cuentan como promoción y llegan aunque la clienta haya pedido BAJA, "
            f"pero máximo {cw.REGLAS.max_avisos_dia} al día por clienta. "
            "El «gracias por tu compra» sale al día siguiente y no le llega a quien pidió BAJA."
        )
        nota.setWordWrap(True)
        nota.setObjectName("cliNota")
        ly.addWidget(nota)
        self.tabla_avisos = _tabla(["Clienta", "Aviso", "Estado"])
        self.tabla_avisos.itemSelectionChanged.connect(self._mostrar_aviso)
        ly.addWidget(self.tabla_avisos, 1)
        self.texto_aviso = QPlainTextEdit()
        self.texto_aviso.setReadOnly(True)
        self.texto_aviso.setMaximumHeight(110)
        ly.addWidget(self.texto_aviso)
        botones = QHBoxLayout()
        self.btn_aviso_abrir = _boton("Abrir chat ▸", "toolbarPrimaryButton")
        self.btn_aviso_enviado = _boton("Ya lo envié ✓", "toolbarSecondaryButton")
        self.btn_aviso_saltar = _boton("Saltar (no mandar)", "toolbarGhostButton")
        self.btn_aviso_abrir.clicked.connect(self._abrir_aviso)
        self.btn_aviso_enviado.clicked.connect(lambda: self._marcar_aviso(cw.ENVIADO))
        self.btn_aviso_saltar.clicked.connect(lambda: self._marcar_aviso(cw.SALTADO))
        for b in (self.btn_aviso_abrir, self.btn_aviso_enviado, self.btn_aviso_saltar):
            botones.addWidget(b)
        botones.addStretch()
        ly.addLayout(botones)
        return w

    def cargar_avisos(self) -> None:
        avisos = self._leer(lambda s: cw.avisos_pendientes(s))
        self._avisos = list(avisos or [])
        self.tabla_avisos.setRowCount(len(self._avisos))
        for fila, aviso in enumerate(self._avisos):
            self.tabla_avisos.setItem(fila, 0, _item(aviso.nombre))
            self.tabla_avisos.setItem(fila, 1, _item(aviso.descripcion))
            self.tabla_avisos.setItem(fila, 2, _item(aviso.pospuesto or "Por mandar"))
        if hasattr(self, "tabs"):
            self.tabs.setTabText(0, f"Avisos ({len(self._avisos)})" if self._avisos else "Avisos")
        self._mostrar_aviso()

    def _aviso_elegido(self) -> cw.Aviso | None:
        fila = self.tabla_avisos.currentRow()
        if 0 <= fila < len(self._avisos) and self.tabla_avisos.selectedItems():
            return self._avisos[fila]
        return None

    def _mostrar_aviso(self) -> None:
        aviso = self._aviso_elegido()
        self.texto_aviso.setPlainText(aviso.texto if aviso else "")
        listo = aviso is not None and aviso.pospuesto is None
        self.btn_aviso_abrir.setEnabled(listo)
        self.btn_aviso_enviado.setEnabled(listo and self._aviso_abierto == (aviso.clave if aviso else None))
        self.btn_aviso_saltar.setEnabled(aviso is not None)

    def _abrir_aviso(self) -> None:
        aviso = self._aviso_elegido()
        if aviso is None or aviso.pospuesto:
            return
        if self._abrir_chat(aviso.telefono, aviso.texto):
            self._aviso_abierto = aviso.clave
            self._mostrar_aviso()

    def _marcar_aviso(self, estado: str) -> None:
        aviso = self._aviso_elegido()
        if aviso is None:
            return
        hecho = self._hacer(lambda s: cw.registrar_aviso(s, aviso, estado=estado, usuario_id=self.usuario_id))
        if hecho is not None:
            self._aviso_abierto = None
            self.cargar_avisos()

    # ─── Campañas ────────────────────────────────────────────────────────

    def _tab_campanas(self) -> QWidget:
        w = QWidget()
        ly = QHBoxLayout(w)
        ly.setSpacing(14)

        # Izquierda: armar una campaña nueva.
        izq = QVBoxLayout()
        seccion = QLabel("Nueva campaña")
        seccion.setObjectName("cliSeccion")
        izq.addWidget(seccion)
        self.campana_nombre = QLineEdit()
        self.campana_nombre.setPlaceholderText("Nombre (por ejemplo: Regreso a clases)")
        izq.addWidget(self.campana_nombre)
        self.campana_plantilla = QComboBox()
        self.campana_plantilla.addItems(list(PLANTILLAS_CAMPANA))
        self.campana_plantilla.currentTextChanged.connect(self._poner_plantilla)
        izq.addWidget(self.campana_plantilla)
        self.campana_texto = QPlainTextEdit()
        self.campana_texto.setPlaceholderText("Mensaje. {cliente} = su nombre, {monedero} = su saldo.")
        self.campana_texto.textChanged.connect(self._limpiar_conteo)
        izq.addWidget(self.campana_texto, 1)
        pie = QLabel(f"Al final se agrega solo: «{cw.PIE_BAJA}»")
        pie.setObjectName("cliNota")
        pie.setWordWrap(True)
        izq.addWidget(pie)
        self.campana_con_monedero = QCheckBox("Solo clientas con saldo en su Monedero")
        self.campana_con_monedero.toggled.connect(self._limpiar_conteo)
        izq.addWidget(self.campana_con_monedero)
        fila = QHBoxLayout()
        self.btn_ver_audiencia = _boton("¿A quién le llega?", "toolbarSecondaryButton")
        self.btn_ver_audiencia.clicked.connect(self.ver_audiencia)
        self.btn_crear_campana = _boton("Crear campaña", "toolbarPrimaryButton")
        self.btn_crear_campana.clicked.connect(self.crear_campana)
        fila.addWidget(self.btn_ver_audiencia)
        fila.addWidget(self.btn_crear_campana)
        fila.addStretch()
        izq.addLayout(fila)
        self.campana_conteo = QLabel("")
        self.campana_conteo.setWordWrap(True)
        izq.addWidget(self.campana_conteo)

        # Derecha: mandar la campaña, una clienta a la vez.
        der = QVBoxLayout()
        seccion2 = QLabel("Enviar")
        seccion2.setObjectName("cliSeccion")
        der.addWidget(seccion2)
        self.campana_elegida = QComboBox()
        self.campana_elegida.currentIndexChanged.connect(self._elegir_campana)
        der.addWidget(self.campana_elegida)
        self.envio_estado = QLabel("")
        self.envio_estado.setWordWrap(True)
        der.addWidget(self.envio_estado)
        self.envio_siguiente = QLabel("")
        self.envio_siguiente.setObjectName("cliSeccion")
        der.addWidget(self.envio_siguiente)
        self.envio_texto = QPlainTextEdit()
        self.envio_texto.setReadOnly(True)
        der.addWidget(self.envio_texto, 1)
        botones = QHBoxLayout()
        self.btn_promo_abrir = _boton("Abrir chat ▸", "toolbarPrimaryButton")
        self.btn_promo_enviado = _boton("Ya lo envié ✓", "toolbarSecondaryButton")
        self.btn_promo_saltar = _boton("Saltar", "toolbarGhostButton")
        self.btn_promo_baja = _boton("Pidió BAJA", "cliPeligro")
        self.btn_promo_abrir.clicked.connect(self.abrir_siguiente)
        self.btn_promo_enviado.clicked.connect(lambda: self.marcar_siguiente(cw.ENVIADO))
        self.btn_promo_saltar.clicked.connect(lambda: self.marcar_siguiente(cw.SALTADO))
        self.btn_promo_baja.clicked.connect(self.baja_siguiente)
        for b in (self.btn_promo_abrir, self.btn_promo_enviado, self.btn_promo_saltar, self.btn_promo_baja):
            botones.addWidget(b)
        der.addLayout(botones)
        self.btn_cerrar_campana = _boton("Terminar esta campaña", "toolbarGhostButton")
        self.btn_cerrar_campana.clicked.connect(self.cerrar_campana)
        der.addWidget(self.btn_cerrar_campana, alignment=Qt.AlignmentFlag.AlignRight)

        caja_izq, caja_der = QFrame(), QFrame()
        for caja, contenido in ((caja_izq, izq), (caja_der, der)):
            caja.setObjectName("cliProgramaCard")
            caja.setLayout(contenido)
        ly.addWidget(caja_izq, 1)
        ly.addWidget(caja_der, 1)
        self._poner_plantilla(self.campana_plantilla.currentText())
        self._pintar_envio()
        return w

    def _poner_plantilla(self, nombre: str) -> None:
        self.campana_texto.setPlainText(PLANTILLAS_CAMPANA.get(nombre, ""))
        if nombre != "En blanco" and not self.campana_nombre.text().strip():
            self.campana_nombre.setText(nombre)

    def _filtros(self) -> cw.Filtros:
        return cw.Filtros(con_monedero=self.campana_con_monedero.isChecked())

    def _limpiar_conteo(self, *_args) -> None:
        self.campana_conteo.setText("")

    def ver_audiencia(self) -> None:
        filtros = self._filtros()
        texto = self.campana_texto.toPlainText()

        def _consulta(s):
            gente = cw.audiencia(s, filtros)
            return gente, cw.promos_restantes_hoy(s)

        datos = self._leer(_consulta)
        if datos is None:
            return
        gente, restantes = datos
        lineas = [
            f"<b>{len(gente.recibiran)}</b> recibirán · <b>{len(gente.descansan)}</b> descansan "
            f"(promoción reciente) · <b>{gente.bajas}</b> pidieron baja.",
            f"No entran: {gente.sin_compra_reciente} sin compra en {cw.REGLAS.meses_sin_compra} meses, "
            f"{gente.sin_telefono} sin teléfono.",
            f"Hoy puedes mandar {restantes} promociones más.",
        ]
        if gente.recibiran:
            ejemplo = gente.recibiran[0]
            vista = cw.armar_texto(texto, nombre=ejemplo.nombre, monedero=ejemplo.monedero)
            lineas.append(f"<br><i>Así le llega a {ejemplo.nombre}:</i><br>{vista.replace(chr(10), '<br>')}")
        self.campana_conteo.setText("<br>".join(lineas))

    def crear_campana(self) -> None:
        nombre = self.campana_nombre.text()
        texto = self.campana_texto.toPlainText()
        filtros = self._filtros()
        nueva = self._hacer(
            lambda s: cw.crear_campana(s, nombre=nombre, texto=texto, filtros=filtros, usuario_id=self.usuario_id).id
        )
        if nueva is not None:
            self.cargar_campanas(elegir=nueva)

    def cargar_campanas(self, elegir: int | None = None) -> None:
        abiertas = self._leer(
            lambda s: [{"id": c.id, "nombre": c.nombre, "texto": c.texto} for c in cw.campanas_abiertas(s)]
        ) or []
        actual = elegir if elegir is not None else (self._campana or {}).get("id")
        self.campana_elegida.blockSignals(True)
        self.campana_elegida.clear()
        for c in abiertas:
            self.campana_elegida.addItem(c["nombre"], c)
        indice = next((i for i, c in enumerate(abiertas) if c["id"] == actual), 0 if abiertas else -1)
        self.campana_elegida.setCurrentIndex(indice)
        self.campana_elegida.blockSignals(False)
        self._elegir_campana()

    def _elegir_campana(self, *_args) -> None:
        self._campana = self.campana_elegida.currentData()
        self._chat_abierto_para = None
        self._recargar_pendientes()

    def _recargar_pendientes(self) -> None:
        self._avance = None
        if self._campana is not None:
            self._avance = self._leer(lambda s: cw.pendientes_de_campana(s, self._campana["id"]))
        self._pendientes = list(self._avance.pendientes) if self._avance else []
        self._pintar_envio()

    def _siguiente(self) -> cw.Destinataria | None:
        return self._pendientes[0] if self._pendientes else None

    def _pintar_envio(self) -> None:
        siguiente = self._siguiente()
        avance = getattr(self, "_avance", None)
        if self._campana is None:
            self.envio_estado.setText("No hay campañas abiertas. Crea una a la izquierda.")
        elif avance is not None:
            aviso = "" if avance.en_horario else (
                f" · Fuera de horario ({cw.REGLAS.hora_inicio}:00 a {cw.REGLAS.hora_fin}:00)"
            )
            self.envio_estado.setText(
                f"Marcadas: {avance.hechas} · Faltan: {len(self._pendientes)} · "
                f"Te quedan {avance.restantes_hoy} promociones hoy{aviso}"
            )
        if siguiente is None:
            self.envio_siguiente.setText("Nadie más por ahora." if self._campana else "")
            self.envio_texto.setPlainText("")
        else:
            self.envio_siguiente.setText(
                f"Siguiente: {siguiente.nombre} ({enmascarar_telefono(siguiente.telefono[-10:])})"
            )
            self.envio_texto.setPlainText(
                cw.armar_texto(self._campana["texto"], nombre=siguiente.nombre, monedero=siguiente.monedero)
            )
        hay = siguiente is not None
        self.btn_promo_abrir.setEnabled(hay)
        self.btn_promo_enviado.setEnabled(hay and self._chat_abierto_para == (siguiente.telefono if hay else None))
        self.btn_promo_saltar.setEnabled(hay)
        self.btn_promo_baja.setEnabled(hay)
        self.btn_cerrar_campana.setEnabled(self._campana is not None)

    def abrir_siguiente(self) -> None:
        siguiente = self._siguiente()
        if siguiente is None or self._campana is None:
            return
        motivo = self._leer(lambda s: cw.puede_enviar_promo(s, self._campana["id"], siguiente) or "")
        if motivo is None:
            return
        if motivo:
            QMessageBox.information(self, "Centro de WhatsApp", motivo)
            return
        texto = cw.armar_texto(self._campana["texto"], nombre=siguiente.nombre, monedero=siguiente.monedero)
        if self._abrir_chat(siguiente.telefono, texto):
            self._chat_abierto_para = siguiente.telefono
            self._pintar_envio()

    def marcar_siguiente(self, estado: str) -> None:
        siguiente = self._siguiente()
        if siguiente is None or self._campana is None:
            return
        campana_id = self._campana["id"]

        def _accion(s):
            campana = s.get(WhatsappCampana, campana_id)
            return cw.registrar_promo(s, campana, siguiente, estado=estado, usuario_id=self.usuario_id).id

        if self._hacer(_accion) is not None:
            self._chat_abierto_para = None
            self._recargar_pendientes()

    def baja_siguiente(self) -> None:
        siguiente = self._siguiente()
        if siguiente is None or self._campana is None:
            return
        respuesta = QMessageBox.question(
            self, "Pidió BAJA",
            f"{siguiente.nombre} ya no recibirá promociones (sus avisos de Monedero y apartados sí). ¿Seguro?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        campana_id = self._campana["id"]

        def _accion(s):
            cw.marcar_baja(s, siguiente.cliente_id, usuario_id=self.usuario_id)
            campana = s.get(WhatsappCampana, campana_id)
            return cw.registrar_promo(s, campana, siguiente, estado=cw.SALTADO, usuario_id=self.usuario_id).id

        if self._hacer(_accion) is not None:
            self._chat_abierto_para = None
            self._recargar_pendientes()

    def cerrar_campana(self) -> None:
        if self._campana is None:
            return
        campana_id = self._campana["id"]
        if self._hacer(lambda s: cw.cerrar_campana(s, campana_id, usuario_id=self.usuario_id) or True):
            self._campana = None
            self.cargar_campanas()

    # ─── Bajas ───────────────────────────────────────────────────────────

    def _tab_bajas(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        nota = QLabel(
            "Quien responde BAJA ya no entra en ninguna promoción. El programa no lee las respuestas de "
            "WhatsApp: márcala aquí o con «Pidió BAJA» al enviar una campaña."
        )
        nota.setWordWrap(True)
        nota.setObjectName("cliNota")
        ly.addWidget(nota)
        fila = QHBoxLayout()
        self.baja_buscar = QLineEdit()
        self.baja_buscar.setPlaceholderText("Nombre, teléfono o código de la clienta que pidió BAJA")
        self.btn_marcar_baja = _boton("Marcar BAJA", "cliPeligro")
        self.btn_marcar_baja.clicked.connect(self.marcar_baja_buscada)
        fila.addWidget(self.baja_buscar, 1)
        fila.addWidget(self.btn_marcar_baja)
        ly.addLayout(fila)
        self.tabla_bajas = _tabla(["Clienta", "Teléfono", "Desde", "Motivo"])
        ly.addWidget(self.tabla_bajas, 1)
        self.btn_quitar_baja = _boton("Vuelve a recibir promociones", "toolbarGhostButton")
        self.btn_quitar_baja.clicked.connect(self.quitar_baja_elegida)
        ly.addWidget(self.btn_quitar_baja, alignment=Qt.AlignmentFlag.AlignLeft)
        self._bajas: list[dict] = []
        return w

    def cargar_bajas(self) -> None:
        self._bajas = self._leer(
            lambda s: [
                {"id": c.id, "nombre": c.nombre, "telefono": c.telefono, "desde": c.whatsapp_baja_en,
                 "motivo": c.whatsapp_baja_motivo or ""}
                for c in cw.bajas(s)
            ]
        ) or []
        self.tabla_bajas.setRowCount(len(self._bajas))
        for fila, b in enumerate(self._bajas):
            self.tabla_bajas.setItem(fila, 0, _item(b["nombre"]))
            self.tabla_bajas.setItem(fila, 1, _item(enmascarar_telefono(b["telefono"])))
            self.tabla_bajas.setItem(fila, 2, _item(_fecha(b["desde"])))
            self.tabla_bajas.setItem(fila, 3, _item(b["motivo"]))

    def marcar_baja_buscada(self) -> None:
        from pos_uniformes.services.fidelizacion import monedero_service as mon

        texto = self.baja_buscar.text().strip()
        if not texto:
            return
        encontradas = self._leer(lambda s: [(c.id, c.nombre, c.telefono) for c in mon.buscar_clientes(s, texto, 20)])
        if not encontradas:
            QMessageBox.information(self, "Centro de WhatsApp", "No encontré a esa clienta.")
            return
        opciones = [f"{nombre} · {enmascarar_telefono(tel)}" for _id, nombre, tel in encontradas]
        elegida, ok = QInputDialog.getItem(self, "Marcar BAJA", "¿Quién pidió BAJA?", opciones, 0, False)
        if not ok:
            return
        cliente_id = encontradas[opciones.index(elegida)][0]
        if self._hacer(lambda s: cw.marcar_baja(s, cliente_id, usuario_id=self.usuario_id).id) is not None:
            self.baja_buscar.clear()
            self.cargar_bajas()

    def quitar_baja_elegida(self) -> None:
        fila = self.tabla_bajas.currentRow()
        if not (0 <= fila < len(self._bajas)):
            return
        baja = self._bajas[fila]
        motivo, ok = QInputDialog.getText(
            self, "Vuelve a recibir promociones", f"¿Por qué {baja['nombre']} vuelve a recibir promociones?"
        )
        if not ok:
            return
        if self._hacer(lambda s: cw.quitar_baja(s, baja["id"], usuario_id=self.usuario_id, motivo=motivo).id):
            self.cargar_bajas()

    # ─── Historial y reglas ──────────────────────────────────────────────

    def _tab_historial(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        self.tabla_historial = _tabla(["Fecha", "Clienta", "Tipo", "De qué", "Estado"])
        ly.addWidget(self.tabla_historial)
        return w

    def cargar_historial(self) -> None:
        filas = self._leer(
            lambda s: [
                (m.created_at, m.cliente_id, m.telefono, m.tipo, m.clave, m.estado,
                 (s.get(Cliente, m.cliente_id).nombre if m.cliente_id else ""))
                for m in cw.historial(s)
            ]
        ) or []
        self.tabla_historial.setRowCount(len(filas))
        for i, (cuando, _cid, tel, tipo, clave, estado, nombre) in enumerate(filas):
            self.tabla_historial.setItem(i, 0, _item(_fecha(cuando)))
            self.tabla_historial.setItem(i, 1, _item(nombre or enmascarar_telefono(tel[-10:])))
            self.tabla_historial.setItem(i, 2, _item("Promoción" if tipo == cw.PROMOCION else "Aviso"))
            self.tabla_historial.setItem(i, 3, _item(clave))
            self.tabla_historial.setItem(i, 4, _item("Enviado" if estado == cw.ENVIADO else "Saltado"))

    def _tab_reglas(self) -> QWidget:
        w = QWidget()
        ly = QVBoxLayout(w)
        r = cw.REGLAS
        reglas = [
            ("Promociones por clienta", f"1 cada {r.dias_entre_promos} días"),
            ("Máximo por clienta en 30 días", f"{r.max_promos_30_dias} promociones"),
            ("Promociones por día (toda la tienda)", str(r.max_promos_dia)),
            ("Horario de promociones", f"{r.hora_inicio}:00 a {r.hora_fin}:00"),
            ("Quién recibe promociones", f"Quien compró en los últimos {r.meses_sin_compra} meses"),
            ("Avisos de servicio por día", f"{r.max_avisos_dia} por clienta"),
            ("Pie de baja en promociones", "Siempre"),
        ]
        for texto, valor in reglas:
            fila = QHBoxLayout()
            etiqueta = QLabel(texto)
            dato = QLabel(f"<b>{valor}</b>")
            fila.addWidget(etiqueta)
            fila.addStretch()
            fila.addWidget(dato)
            ly.addLayout(fila)
        nota = QLabel("Frecuencia elegida por Dany el 4 dic 2026. Para cambiar una regla se ajusta en el programa (centro_whatsapp_service).")
        nota.setObjectName("cliNota")
        nota.setWordWrap(True)
        ly.addWidget(nota)
        ly.addStretch()
        return w
