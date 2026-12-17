"""Dialogo de administracion del satelite (Ctrl+Shift+A, PIN admin)."""

from __future__ import annotations

import logging

import os
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtPrintSupport import QPrinterInfo
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QScrollArea,
    QStackedWidget,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pos_uniformes.services.kiosko.satellite_startup_service import probe_database_host
from pos_uniformes.services.ventas.ticket_print_settings_cache_service import (
    load_ticket_print_settings,
    save_ticket_print_settings,
)
from pos_uniformes.utils.config import settings, _appdata_config_dir, runtime_base_dir

logger = logging.getLogger(__name__)

#: Ya no hay un PIN fijo en el código: Administración, «Ver todas»
#: las cámaras, ejecutar desde el buzón y ligar productos piden el PIN del
#: dueño (`services/acceso/pin_dueno_service.py`). Daniel, 2026-11-19: «un solo PIN».

#: Lo propio de la ventana de Administración: cabecera, menú lateral y estado.
_ESTILO_ADMIN = """
QFrame#adminCabecera { background: #6b1f3a; }
QLabel#adminTitulo { color: #ffffff; font-size: 20px; font-weight: 800; background: transparent; }
QLabel#adminSubtitulo { color: #e9cfd6; font-size: 12px; background: transparent; }
QPushButton#adminBuzon { background: rgba(255, 255, 255, 0.14); color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.35);
                         border-radius: 10px; padding: 9px 16px; font-size: 13px; font-weight: 700; }
QPushButton#adminBuzon:hover { background: rgba(255, 255, 255, 0.24); }
QListWidget#adminMenu { background: #efe5d6; border: none; border-right: 1px solid #e0d2bd; outline: none;
                        padding: 8px 8px; font-size: 14px; }
QListWidget#adminMenu::item { padding: 10px 10px; border-radius: 9px; color: #4a3728; margin: 1px 0; }
QListWidget#adminMenu::item:disabled { padding: 14px 10px 4px 10px; }
QListWidget#adminMenu::item:hover:enabled { background: #e6d8c3; }
QListWidget#adminMenu::item:selected { background: #6b1f3a; color: #ffffff; font-weight: 700; }
QLabel#adminEstadoConexion { color: #1c7c54; font-weight: 700; font-size: 13px; }
QLabel#adminEstadoConexion[local="true"] { color: #a35a00; }
"""
_ENV_FILENAME = "pos_uniformes.env"


def _find_env_path() -> Path:
    appdata = _appdata_config_dir()
    if appdata is not None:
        candidate = appdata / _ENV_FILENAME
        if candidate.exists():
            return candidate
        return candidate
    return runtime_base_dir() / _ENV_FILENAME


def _write_env(host: str, password: str) -> None:
    path = _find_env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"POS_UNIFORMES_DB_HOST={host}",
        f"POS_UNIFORMES_DB_PORT={settings.db_port}",
        f"POS_UNIFORMES_DB_NAME={settings.db_name}",
        f"POS_UNIFORMES_DB_USER={settings.db_user}",
        f"POS_UNIFORMES_DB_PASSWORD={password}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _release_instance_lock() -> None:
    """Suelta el QLockFile de instancia única antes de reiniciar.

    En Windows os.execv arranca el proceso nuevo mientras el viejo muere: si
    el candado sigue tomado, la instancia nueva ve "Ya está abierto" y la app
    queda cerrada en vez de reiniciada.
    """
    app = QApplication.instance()
    lock = getattr(app, "_instance_lock", None)
    if lock is None:
        return
    try:
        lock.unlock()
    except Exception:  # noqa: BLE001 — reiniciar es mejor que quedarse trabado
        logger.debug("Error ignorado en _release_instance_lock", exc_info=True)
        pass


def _restart_app() -> None:
    _release_instance_lock()
    os.execv(sys.executable, sys.argv)


def _prompt_pin(parent: QWidget, motivo: str = "Abrir Administración.") -> bool:
    """True solo con el PIN del dueño correcto (el de Configuración › Empleadas).

    Sin red se valida contra la copia local del kiosko; los intentos fallidos
    bloquean 60 s. El diálogo ya dice qué pasó: quien llama no avisa nada."""
    from pos_uniformes.ui.helpers import pin_dueno_dialog

    return pin_dueno_dialog.pedir_pin_dueno(
        parent, en_linea=pin_dueno_dialog.en_linea_de(parent), motivo=motivo
    )


def _build_anuncios_boxes(dialog: QWidget) -> list[QGroupBox]:
    """Sección de anuncios/cartelera: este satélite + satélites + crear + lista.

    Devuelve la lista de cajas. Toda la I/O de DB es defensiva: si la PC
    principal está apagada, avisa en vez de reventar.
    """
    estado_img: dict = {"bytes": None, "mime": None, "nombre": None}
    # Estado de satélites conocidos (para el selector de destinos y la lista).
    sat_estado: list[dict] = []

    def _nombre_de(identificador: str) -> str:
        for s in sat_estado:
            if s["identificador"] == identificador:
                return s["nombre"]
        return identificador

    # — Este satélite (identidad) —
    este_box = QGroupBox("Este satélite")
    try:
        from pos_uniformes.services.kiosko.satellite_identity_service import (
            get_satellite_id,
            get_satellite_name,
        )

        _mi_id = get_satellite_id()
        _mi_nombre = get_satellite_name()
    except Exception:  # noqa: BLE001
        _mi_id, _mi_nombre = "", ""
    nombre_in = QLineEdit(_mi_nombre)
    nombre_in.setPlaceholderText("Nombre de esta pantalla (ej. Entrada, Caja 2)")
    guardar_nombre_btn = QPushButton("Guardar nombre")
    id_lbl = QLabel(f"id: {_mi_id}")
    id_lbl.setObjectName("satNota")

    # — Satélites (presencia) —
    satelites_box = QGroupBox("Satélites")
    satelites_list = QListWidget()
    refrescar_sat_btn = QPushButton("Actualizar")
    limpiar_sat_btn = QPushButton("Quitar las que ya no están")

    # — Crear —
    crear_box = QGroupBox("Nuevo anuncio")
    titulo_in = QLineEdit()
    titulo_in.setPlaceholderText("Título (opcional)")
    mensaje_in = QTextEdit()
    mensaje_in.setPlaceholderText("Mensaje (opcional)")
    mensaje_in.setFixedHeight(90)
    duracion_in = QSpinBox()
    duracion_in.setRange(3, 120)
    duracion_in.setValue(8)
    duracion_in.setSuffix(" s en cartelera")
    imagen_btn = QPushButton("Elegir imagen…")
    imagen_lbl = QLabel("Sin imagen")
    imagen_lbl.setWordWrap(True)
    quitar_img_btn = QPushButton("Quitar imagen")
    quitar_img_btn.setVisible(False)
    inmediato_chk = QCheckBox("Mostrar ahora (aviso inmediato)")
    acuse_chk = QCheckBox("Pedir que confirmen que lo vieron («Enterada»)")
    # Cuánto vive el anuncio. Lo de siempre era «para siempre», que es lo que
    # deja un «hoy cerramos temprano» puesto la semana que entra.
    plazo_cb = QComboBox()
    for etiqueta, horas in (
        ("Se quita en 12 h", 12.0),
        ("Se quita en 3 h", 3.0),
        ("Se quita en 1 h", 1.0),
        ("Se quita mañana (24 h)", 24.0),
        ("Hasta que yo lo quite", 0.0),
    ):
        plazo_cb.addItem(etiqueta, horas)
    # Destinos: por defecto TODOS; se puede destildar y elegir satélites.
    todos_chk = QCheckBox("Mostrar en todos los satélites")
    todos_chk.setChecked(True)
    destinos_list = QListWidget()
    destinos_list.setMaximumHeight(120)
    destinos_list.setEnabled(False)  # habilitado solo si se destilda "todos"
    enviar_btn = QPushButton("Enviar anuncio")
    enviar_btn.setObjectName("primaryButton")
    resultado_lbl = QLabel("")
    resultado_lbl.setWordWrap(True)
    resultado_lbl.setObjectName("satNota")

    # — Lista de activos —
    lista_box = QGroupBox("Anuncios activos")
    lista = QListWidget()
    quitar_btn = QPushButton("Quitar seleccionado")
    quitar_todos_btn = QPushButton("Quitar todos")

    def _refrescar_satelites() -> None:
        """Baja la lista de satélites conocidos + su estado encendido/apagado."""
        sat_estado.clear()
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services import satelite_registry_service as rsvc

            with get_session() as session:
                sat_estado.extend(rsvc.listar_con_estado(session))
        except Exception:  # noqa: BLE001
            logger.debug("Error ignorado en _refrescar_satelites", exc_info=True)
            pass
        # Lista de presencia (solo lectura).
        satelites_list.clear()
        if not sat_estado:
            satelites_list.addItem("(Sin satélites registrados o sin conexión)")
        else:
            # Cada PC dice con su latido qué versión trae: se ve quién ya tomó
            # la actualización y quién se quedó atrás (2026-11-06).
            try:
                from pos_uniformes.services.kiosko.satellite_update_service import version_remota

                publicada = version_remota()
            except Exception:  # noqa: BLE001
                publicada = None
            for s in sat_estado:
                punto = "🟢" if s["online"] else "⚪"
                marca = "  (este)" if s["identificador"] == _mi_id else ""
                trae = (s.get("version") or "").strip()
                if not trae:
                    version = ""
                elif publicada and trae != publicada:
                    version = f"   ·   ⚠️ versión {rsvc.version_legible(trae)} (falta actualizar)"
                else:
                    version = f"   ·   versión {rsvc.version_legible(trae)}"
                satelites_list.addItem(f"{punto}  {s['nombre']}{marca}{version}")
        # Lista de destinos (checkable) para el nuevo anuncio.
        destinos_list.clear()
        for s in sat_estado:
            punto = "🟢" if s["online"] else "⚪"
            item = QListWidgetItem(f"{punto}  {s['nombre']}")
            item.setData(Qt.ItemDataRole.UserRole, s["identificador"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            destinos_list.addItem(item)

    def _guardar_nombre() -> None:
        """Mismas reglas que el ✏️ Cambiar del buzón: un solo camino (2026-10-15)."""
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services.buzon import buzon_service as bz
        from pos_uniformes.services.kiosko.satellite_identity_service import (
            get_satellite_id,
            get_satellite_name,
            set_satellite_name,
        )

        viejo = get_satellite_name()
        try:
            with get_session() as session:
                limpio = bz.renombrar_esta_pc(
                    session, nombre_in.text(), viejo=viejo, identificador=get_satellite_id()
                )
                session.commit()
        except bz.NoSePuede as exc:
            QMessageBox.warning(dialog, "Ese nombre no", str(exc))
            return
        except Exception:  # noqa: BLE001 — sin red: el latido lo alinea después
            limpio = " ".join(nombre_in.text().split())[:60]
            if not limpio or limpio.casefold() in {r.casefold() for r in bz.RESERVADOS}:
                QMessageBox.warning(dialog, "Ese nombre no", "Escoge otro nombre.")
                return
        try:
            efectivo = set_satellite_name(limpio)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(dialog, "No se pudo guardar", str(exc))
            return
        nombre_in.setText(efectivo)
        QMessageBox.information(
            dialog,
            "Nombre guardado",
            f"Esta PC se llamará «{efectivo}», también en el buzón. "
            "En las demás pantallas se ve en ~1 min.",
        )

    def _destinos_elegidos() -> list[str] | None:
        """None = todos; si no, los identificadores marcados."""
        if todos_chk.isChecked():
            return None
        elegidos: list[str] = []
        for i in range(destinos_list.count()):
            item = destinos_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                elegidos.append(item.data(Qt.ItemDataRole.UserRole))
        return elegidos or None

    def _quitar_imagen() -> None:
        estado_img.update(bytes=None, mime=None, nombre=None)
        imagen_lbl.setText("Sin imagen")
        quitar_img_btn.setVisible(False)

    def _elegir_imagen() -> None:
        path, _ = QFileDialog.getOpenFileName(
            dialog, "Elegir imagen", "", "Imágenes (*.png *.jpg *.jpeg *.webp *.gif *.bmp)"
        )
        if not path:
            return
        try:
            from pos_uniformes.services.avisos.anuncio_image_service import preparar_imagen

            data, mime = preparar_imagen(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(dialog, "Imagen no válida", str(exc))
            return
        estado_img.update(bytes=data, mime=mime, nombre=Path(path).name)
        imagen_lbl.setText(f"{Path(path).name} — {len(data) // 1024} KB (reducida)")
        quitar_img_btn.setVisible(True)

    def _refrescar_lista() -> None:
        lista.clear()
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.avisos import anuncio_service as asvc
            from pos_uniformes.services.telegram import telegram_avisos_service as avsvc

            with get_session() as session:
                activos = asvc.listar_activos(session)
                for a in activos:
                    etiqueta = a.titulo or (a.mensaje or "")[:40] or "(imagen)"
                    if a.imagen is not None:
                        etiqueta += "  🖼"
                    if a.destinos:
                        destino = ", ".join(_nombre_de(x) for x in a.destinos)
                    else:
                        destino = "Todos"
                    etiqueta += f"   → {destino}"
                    if a.expira_en is not None:
                        etiqueta += f"   ⏱ {avsvc.falta_para(a.expira_en)}"
                    if a.pide_acuse:
                        vistos = asvc.quien_vio(session, a.id)
                        if vistos:
                            quienes = ", ".join(
                                (v.empleada or v.satelite_nombre or "alguien") for v in vistos
                            )
                            etiqueta += f"   ✅ {quienes}"
                        else:
                            etiqueta += "   ⏳ nadie lo ha visto"
                    item = QListWidgetItem(etiqueta)
                    item.setData(Qt.ItemDataRole.UserRole, a.id)
                    lista.addItem(item)
            if not activos:
                lista.addItem("(No hay anuncios activos)")
        except Exception:  # noqa: BLE001
            lista.addItem("(Sin conexión con la PC principal)")

    def _enviar() -> None:
        titulo = titulo_in.text().strip()
        mensaje = mensaje_in.toPlainText().strip()
        if not titulo and not mensaje and not estado_img["bytes"]:
            QMessageBox.warning(
                dialog, "Anuncio vacío", "Escribe un título o mensaje, o elige una imagen."
            )
            return
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.avisos import anuncio_service as asvc

            with get_session() as session:
                anuncio = asvc.crear_anuncio(
                    session,
                    titulo=titulo or None,
                    mensaje=mensaje or None,
                    imagen=estado_img["bytes"],
                    imagen_mime=estado_img["mime"],
                    destinos=_destinos_elegidos(),
                    duracion_seg=duracion_in.value(),
                    pide_acuse=acuse_chk.isChecked(),
                    expira_en=(
                        asvc.vence_en(plazo_cb.currentData())
                        if plazo_cb.currentData()
                        else None
                    ),
                    creado_por="satelite",
                    # Sin «ahora» ni «Enterada» es un cartel para rotar: desde
                    # el 6 dic 2026 solo la vitrina rota en el kiosko.
                    tipo=(
                        asvc.TIPO_VITRINA
                        if not inmediato_chk.isChecked() and not acuse_chk.isChecked()
                        else asvc.TIPO_AVISO
                    ),
                )
                if inmediato_chk.isChecked():
                    asvc.notificar(session, "inmediato", anuncio.id)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(
                dialog,
                "No se pudo enviar",
                f"¿La PC principal está encendida?\n\n{exc}",
            )
            return
        titulo_in.clear()
        mensaje_in.clear()
        _quitar_imagen()
        inmediato_chk.setChecked(False)
        acuse_chk.setChecked(False)
        resultado_lbl.setText("✅ Anuncio enviado.")
        _refrescar_lista()

    def _quitar_seleccionado() -> None:
        item = lista.currentItem()
        anuncio_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not anuncio_id:
            return
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.avisos import anuncio_service as asvc

            with get_session() as session:
                asvc.desactivar(session, int(anuncio_id))
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(dialog, "No se pudo quitar", str(exc))
            return
        _refrescar_lista()

    def _quitar_todos() -> None:
        if (
            QMessageBox.question(
                dialog, "Quitar todos", "¿Quitar todos los anuncios activos?"
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            from pos_uniformes.database.connection import get_session
            from pos_uniformes.services.avisos import anuncio_service as asvc

            with get_session() as session:
                asvc.desactivar_todos(session)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(dialog, "No se pudo quitar", str(exc))
            return
        _refrescar_lista()

    imagen_btn.clicked.connect(_elegir_imagen)
    quitar_img_btn.clicked.connect(_quitar_imagen)
    enviar_btn.clicked.connect(_enviar)
    quitar_btn.clicked.connect(_quitar_seleccionado)
    quitar_todos_btn.clicked.connect(_quitar_todos)
    guardar_nombre_btn.clicked.connect(_guardar_nombre)
    def _limpiar_satelites() -> None:
        """Quita del registro las pantallas que llevan un mes sin aparecer.

        Se puede borrar sin miedo: una pantalla viva se vuelve a registrar sola
        en su siguiente latido, al minuto. Lo único que se pierde es el nombre
        que se le haya puesto a mano, y solo de una que lleva un mes ausente.
        """
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services import satelite_registry_service as rsvc

        try:
            with get_session() as session:
                viejas = rsvc.listar_viejos(session)
                if not viejas:
                    QMessageBox.information(
                        dialog, "Pantallas",
                        "Todas las pantallas de la lista han aparecido este mes. "
                        "No hay nada que quitar.",
                    )
                    return
                nombres = ", ".join(s.nombre or s.identificador for s in viejas)
                if QMessageBox.question(
                    dialog, "Quitar del registro",
                    f"Llevan un mes sin aparecer:\n\n{nombres}\n\n"
                    "Si alguna sigue viva, se vuelve a registrar sola al prenderla. "
                    "¿Las quito?",
                ) != QMessageBox.StandardButton.Yes:
                    return
                quitadas = rsvc.retirar_viejos(session)
                session.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(dialog, "No se pudo", f"¿La PC principal está encendida?\n\n{exc}")
            return
        _refrescar_satelites()
        QMessageBox.information(
            dialog, "Listo", f"Se quitaron {len(quitadas)}: {', '.join(quitadas)}"
        )

    limpiar_sat_btn.clicked.connect(_limpiar_satelites)
    refrescar_sat_btn.clicked.connect(_refrescar_satelites)
    todos_chk.toggled.connect(lambda marcado: destinos_list.setEnabled(not marcado))

    # — Layout: Este satélite —
    este_layout = QVBoxLayout()
    este_hint = QLabel(
        "Ponle un nombre a esta pantalla para reconocerla al mandar anuncios."
    )
    este_hint.setWordWrap(True)
    este_layout.addWidget(este_hint)
    nombre_row = QHBoxLayout()
    nombre_row.addWidget(nombre_in, 1)
    nombre_row.addWidget(guardar_nombre_btn)
    este_layout.addLayout(nombre_row)
    este_layout.addWidget(id_lbl)
    este_box.setLayout(este_layout)

    # — Layout: Satélites —
    sat_layout = QVBoxLayout()
    sat_hint = QLabel("🟢 encendido · ⚪ apagado (sin señal reciente).")
    sat_hint.setWordWrap(True)
    sat_layout.addWidget(sat_hint)
    sat_layout.addWidget(satelites_list)
    sat_layout.addWidget(refrescar_sat_btn)
    sat_layout.addWidget(limpiar_sat_btn)
    satelites_box.setLayout(sat_layout)

    # — Layout: Crear —
    crear_layout = QVBoxLayout()
    crear_hint = QLabel(
        "Se muestra en la cartelera cuando el satélite está inactivo. Marca "
        "«Mostrar ahora» para que además salte de inmediato."
    )
    crear_hint.setWordWrap(True)
    crear_layout.addWidget(crear_hint)
    crear_layout.addWidget(titulo_in)
    crear_layout.addWidget(mensaje_in)
    img_row = QHBoxLayout()
    img_row.addWidget(imagen_btn)
    img_row.addWidget(quitar_img_btn)
    img_row.addWidget(imagen_lbl, 1)
    crear_layout.addLayout(img_row)
    crear_layout.addWidget(duracion_in)
    crear_layout.addWidget(plazo_cb)
    crear_layout.addWidget(inmediato_chk)
    crear_layout.addWidget(acuse_chk)
    crear_layout.addWidget(todos_chk)
    crear_layout.addWidget(QLabel("O elige en cuáles mostrarlo:"))
    crear_layout.addWidget(destinos_list)
    crear_layout.addWidget(enviar_btn)
    crear_layout.addWidget(resultado_lbl)
    crear_box.setLayout(crear_layout)

    # — Layout: Lista de activos —
    lista_layout = QVBoxLayout()
    lista_layout.addWidget(lista)
    lista_btn_row = QHBoxLayout()
    lista_btn_row.addWidget(quitar_btn)
    lista_btn_row.addWidget(quitar_todos_btn)
    lista_layout.addLayout(lista_btn_row)
    lista_box.setLayout(lista_layout)

    _refrescar_satelites()
    _refrescar_lista()
    return [este_box, satelites_box, crear_box, lista_box]


def _build_temporada_box(dialog: QWidget) -> QGroupBox:
    """Encender, apagar o fijar los adornos de temporada en ESTA máquina.

    Existían desde octubre pero solo se podían mirar antes de tiempo con un
    .bat que vencía en dos horas, y apagarlos no se podía. Daniel los quiso
    desde el menú (2026-10-07).
    """
    from pos_uniformes.services.calendario import temporada_service as temp

    box = QGroupBox("Adornos de temporada")
    box.setObjectName("infoCard")
    layout = QVBoxLayout()
    layout.setSpacing(8)

    ayuda = QLabel(
        "El dibujito del ticket y el motivo de la pantalla. Lo normal es dejarlo "
        "en automático: casi todo el año no sale nada, y eso es a propósito — un "
        "adorno que sale siempre deja de notarse."
    )
    ayuda.setWordWrap(True)
    ayuda.setObjectName("subtleLine")
    layout.addWidget(ayuda)

    combo = QComboBox()
    combo.addItem("🗓  Automático (por fecha)", (temp.AUTO, ""))
    combo.addItem("🚫  Apagados", (temp.APAGADA, ""))
    for nombre, archivo in temp.ARCHIVOS.items():
        combo.addItem(f"📌  Siempre: {nombre}", (temp.FIJA, archivo))
    modo_actual, archivo_actual = temp.ajuste()
    for i in range(combo.count()):
        if combo.itemData(i) == (modo_actual, archivo_actual):
            combo.setCurrentIndex(i)
            break
    layout.addWidget(combo)

    estado = QLabel("")
    estado.setWordWrap(True)
    estado.setObjectName("satNota")

    def _refrescar_estado() -> None:
        t = temp.actual()
        if t is None:
            estado.setText("Ahora mismo no se imprime ningún adorno.")
        else:
            estado.setText(f"Ahora mismo: {t.emoji}  {t.nombre} — «{t.saludo}»")

    _refrescar_estado()
    layout.addWidget(estado)

    guardar = QPushButton("Guardar temporada")
    guardar.setObjectName("primaryButton")

    def _guardar() -> None:
        modo, archivo = combo.currentData()
        try:
            en_la_tienda = temp.guardar_ajuste(modo, archivo)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error", f"No se pudo guardar:\n{exc}")
            return
        # Una prueba de dos horas puesta antes taparía lo que se acaba de
        # elegir, y el menú parecería no servir.
        temp.quitar_forzada()
        _refrescar_estado()
        _repintar_adornos(dialog)
        if en_la_tienda:
            QMessageBox.information(
                dialog, "Guardado",
                estado.text() + "\n\nLas demás pantallas se enteran en un minuto.",
            )
        else:
            # Decirlo importa: creería que ya quedó en toda la tienda.
            QMessageBox.warning(
                dialog, "Solo en esta pantalla",
                estado.text()
                + "\n\nNo se pudo avisar a la base, así que las otras pantallas "
                  "siguen como estaban. Vuelve a guardar cuando haya conexión.",
            )

    guardar.clicked.connect(_guardar)
    layout.addWidget(guardar)

    # ── Probar sin tocar la tienda ───────────────────────────────────────
    # La prueba es de ESTA pantalla y vence sola a las dos horas: así se
    # mira un borrador de Navidad en octubre sin que la tienda lo vea y sin
    # que se quede puesto por accidente. Manda sobre el ajuste mientras dura.
    prueba_fila = QHBoxLayout()
    prueba_combo = QComboBox()
    for nombre, archivo in temp.ARCHIVOS.items():
        prueba_combo.addItem(nombre, archivo)
    probar = QPushButton("Probar aquí 2 h")
    probar.setObjectName("secondaryButton")
    quitar = QPushButton("Volver a lo normal")
    quitar.setObjectName("ghostButton")
    prueba_fila.addWidget(QLabel("Previsualizar:"))
    prueba_fila.addWidget(prueba_combo, 1)
    prueba_fila.addWidget(probar)
    prueba_fila.addWidget(quitar)
    layout.addLayout(prueba_fila)
    prueba_estado = QLabel("")
    prueba_estado.setObjectName("subtleLine")
    prueba_estado.setWordWrap(True)
    layout.addWidget(prueba_estado)

    def _refrescar_prueba() -> None:
        f = temp.forzada()
        prueba_estado.setText(
            f"Prueba puesta en esta pantalla: {f.emoji} {f.nombre} (vence sola en ≤ 2 h)."
            if f is not None else
            "Sin prueba. La prueba solo se ve en esta pantalla; la tienda sigue con lo de arriba."
        )

    def _probar() -> None:
        t = temp.forzar(prueba_combo.currentData())
        if t is None:
            QMessageBox.warning(dialog, "Temporada", "No conozco esa temporada.")
            return
        _refrescar_estado()
        _refrescar_prueba()
        _repintar_adornos(dialog)

    def _quitar_prueba() -> None:
        temp.quitar_forzada()
        _refrescar_estado()
        _refrescar_prueba()
        _repintar_adornos(dialog)

    probar.clicked.connect(_probar)
    quitar.clicked.connect(_quitar_prueba)
    _refrescar_prueba()

    box.setLayout(layout)
    return box


def _build_fechas_box(dialog: QWidget) -> QGroupBox:
    """Mover el inicio, el fin o la prioridad de cada temporada, para toda la tienda.

    Las fechas de fábrica viven en el código; esto es la campaña de ESTA
    tienda. Vacío = de fábrica. Se guarda en la base (todas las pantallas) y
    en esta máquina (para sin red), igual que el modo. Daniel, 2026-10-10.
    """
    from pos_uniformes.services.calendario import temporada_service as temp

    box = QGroupBox("Temporadas: fechas, estado y mensajes")
    box.setObjectName("infoCard")
    layout = QVBoxLayout()
    layout.setSpacing(8)

    ayuda = QLabel(
        "Mes-día, por ejemplo 10-15. Deja vacío para usar lo de fábrica. "
        "Si dos temporadas se empalman, gana la de mayor prioridad. Borrador y "
        "En revisión solo se ven con «Probar aquí»; Archivado no sale nunca."
    )
    ayuda.setWordWrap(True)
    ayuda.setObjectName("subtleLine")
    layout.addWidget(ayuda)

    forma = QFormLayout()
    forma.setSpacing(6)
    campos: dict[str, tuple[QLineEdit, QLineEdit, QSpinBox]] = {}
    configuradas = temp.fechas_configuradas()
    for t in temp.TEMPORADAS:
        archivo = temp.ARCHIVOS.get(t.nombre, "")
        if not archivo:
            continue
        de_fabrica = f"{t.desde[0]:02d}-{t.desde[1]:02d} a {t.hasta[0]:02d}-{t.hasta[1]:02d}"
        ajuste = configuradas.get(archivo, {}) if isinstance(configuradas, dict) else {}
        desde = QLineEdit(str(ajuste.get("desde", "") or ""))
        desde.setPlaceholderText(f"{t.desde[0]:02d}-{t.desde[1]:02d}")
        desde.setMaximumWidth(80)
        hasta = QLineEdit(str(ajuste.get("hasta", "") or ""))
        hasta.setPlaceholderText(f"{t.hasta[0]:02d}-{t.hasta[1]:02d}")
        hasta.setMaximumWidth(80)
        prioridad = QSpinBox()
        prioridad.setRange(0, 99)
        prioridad.setValue(int(ajuste.get("prioridad", t.prioridad) or 0))
        prioridad.setMaximumWidth(60)
        estado = QComboBox()
        for etiqueta, valor in (("Aprobado", temp.APROBADO), ("Borrador", temp.BORRADOR),
                                ("En revisión", temp.EN_REVISION), ("Archivado", temp.ARCHIVADO)):
            estado.addItem(etiqueta, valor)
        estado.setCurrentIndex(max(0, estado.findData(ajuste.get("estado") or temp.APROBADO)))
        saludo = QLineEdit(str(ajuste.get("saludo", "") or ""))
        saludo.setPlaceholderText(t.saludo)
        saludo.setMaxLength(60)
        secundario = QLineEdit(str(ajuste.get("secundario", "") or ""))
        secundario.setPlaceholderText("renglón secundario (opcional)")
        secundario.setMaxLength(60)
        fila = QHBoxLayout()
        fila.addWidget(desde)
        fila.addWidget(QLabel("a"))
        fila.addWidget(hasta)
        fila.addWidget(QLabel("prioridad"))
        fila.addWidget(prioridad)
        fila.addWidget(estado)
        fila.addStretch()
        contenedor = QWidget()
        contenedor.setLayout(fila)
        contenedor.setToolTip(f"De fábrica: {de_fabrica}, prioridad {t.prioridad}")
        forma.addRow(f"{t.emoji} {t.nombre}", contenedor)
        textos = QHBoxLayout()
        textos.addWidget(saludo, 1)
        textos.addWidget(secundario, 1)
        caja_textos = QWidget()
        caja_textos.setLayout(textos)
        forma.addRow("", caja_textos)
        campos[archivo] = (desde, hasta, prioridad, estado, saludo, secundario)
    layout.addLayout(forma)

    guardar = QPushButton("Guardar fechas")
    guardar.setObjectName("primaryButton")

    def _guardar() -> None:
        datos: dict = {}
        for archivo, (desde, hasta, prioridad, estado, saludo, secundario) in campos.items():
            de_fabrica = next(
                t for t in temp.TEMPORADAS if temp.ARCHIVOS.get(t.nombre) == archivo
            )
            entrada: dict = {}
            if desde.text().strip():
                entrada["desde"] = desde.text().strip()
            if hasta.text().strip():
                entrada["hasta"] = hasta.text().strip()
            if prioridad.value() != de_fabrica.prioridad:
                entrada["prioridad"] = prioridad.value()
            if estado.currentData() != temp.APROBADO:
                entrada["estado"] = estado.currentData()
            if saludo.text().strip():
                entrada["saludo"] = saludo.text().strip()
            if secundario.text().strip():
                entrada["secundario"] = secundario.text().strip()
            if entrada:
                datos[archivo] = entrada
        try:
            en_la_tienda = temp.guardar_fechas(datos)
        except ValueError as exc:
            QMessageBox.warning(dialog, "Revisa las fechas", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error", f"No se pudo guardar:\n{exc}")
            return
        _repintar_adornos(dialog)
        if en_la_tienda:
            QMessageBox.information(
                dialog, "Guardado", "Las demás pantallas se enteran en un minuto."
            )
        else:
            QMessageBox.warning(
                dialog, "Solo en esta pantalla",
                "No se pudo avisar a la base, así que las otras pantallas siguen "
                "como estaban. Vuelve a guardar cuando haya conexión.",
            )

    guardar.clicked.connect(_guardar)
    layout.addWidget(guardar)
    box.setLayout(layout)
    return box


def _repintar_adornos(dialog: QWidget) -> None:
    """Todo lo que se adorne relee la temporada sin cerrar la aplicación.

    Sin esto habría que reiniciar el kiosko para ver si lo que se eligió era
    lo que se quería, y entonces nadie lo cambia.

    Se busca por capacidad —quien tenga `releer_temporada`— y no por una lista
    de widgets: hoy son la barra del encabezado y el fondo de venta rápida, y
    el que se adorne mañana se va a repintar sin que nadie toque esto.

    Se recorren TODAS las ventanas de la aplicación y no `dialog.window()`:
    un diálogo ya es una ventana, así que eso devolvía el propio menú y los
    adornos se buscaban donde no hay ninguno. Guardar no cambiaba nada hasta
    cerrar el programa (Daniel, 2026-10-08).
    """
    try:
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        ventanas = list(app.topLevelWidgets()) if app is not None else []
        padre = dialog.parent() if dialog is not None else None
        if padre is not None and padre.window() not in ventanas:
            ventanas.append(padre.window())
        vistos = set()
        for ventana in ventanas:
            for w in [ventana, *ventana.findChildren(QWidget)]:
                if id(w) in vistos:
                    continue
                vistos.add(id(w))
                releer = getattr(w, "releer_temporada", None)
                if callable(releer):
                    releer()
    except Exception:  # noqa: BLE001 — se verá al reabrir; no vale un error
        logger.debug("Error ignorado en _repintar_adornos", exc_info=True)
        pass


def _build_precios_box(dialog: QWidget) -> QGroupBox:
    """Pestaña Precios: cambiar el precio de una prenda sin salir del kiosko.

    Es la puerta que ya existe (Ctrl+Shift+A pide el PIN del dueño), no una
    trasera: las empleadas no la ven. Daniel, 2026-09-24: "un comando en venta
    rápida para hacer ajustes".

    Usa las mismas funciones que `scripts/cambiar_precio.py` — buscar la prenda
    y listar sus tallas — para que la consola y esta ventana no puedan decir
    cosas distintas.
    """
    from decimal import Decimal, InvalidOperation

    box = QGroupBox("Cambiar el precio de una prenda")
    layout = QVBoxLayout()
    hint = QLabel(
        "Escribe un pedazo del nombre y toca Buscar. Cambia solo el precio: "
        "no renombra, no toca SKUs ni existencia. El POS y el kiosko se "
        "re-indexan al abrir, o con el botón Sincronizar de la sección Búsqueda."
    )
    hint.setWordWrap(True)
    layout.addWidget(hint)

    fila = QHBoxLayout()
    busca_in = QLineEdit()
    busca_in.setPlaceholderText("Prenda — p. ej. «3pz Deportivo UVEG»")
    fila.addWidget(busca_in, 1)
    buscar_btn = QPushButton("Buscar")
    buscar_btn.setObjectName("secondaryButton")
    fila.addWidget(buscar_btn)
    layout.addLayout(fila)

    encontrada = QLabel("")
    encontrada.setWordWrap(True)
    layout.addWidget(encontrada)

    tabla = QTableWidget(0, 3)
    tabla.setHorizontalHeaderLabels(["SKU", "Talla", "Precio"])
    tabla.horizontalHeader().setStretchLastSection(True)
    tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tabla.setMaximumHeight(220)
    layout.addWidget(tabla)

    cambio = QHBoxLayout()
    cambio.addWidget(QLabel("Precio nuevo:"))
    precio_in = QLineEdit()
    precio_in.setPlaceholderText("750")
    precio_in.setMaximumWidth(140)
    cambio.addWidget(precio_in)
    aplicar_btn = QPushButton("Aplicar a todas sus tallas")
    aplicar_btn.setObjectName("primaryButton")
    aplicar_btn.setEnabled(False)
    cambio.addWidget(aplicar_btn)
    cambio.addStretch()
    layout.addLayout(cambio)

    estado = {"prenda": None}

    def _sin_conexion() -> bool:
        if probe_database_host(0.5):
            return False
        QMessageBox.warning(
            dialog, "Sin conexión",
            "Los precios viven en la PC principal. Enciéndela e intenta de nuevo.",
        )
        return True

    def _pintar(variantes) -> None:
        tabla.setRowCount(len(variantes))
        for i, v in enumerate(variantes):
            tabla.setItem(i, 0, QTableWidgetItem(str(v.sku)))
            tabla.setItem(i, 1, QTableWidgetItem(str(v.talla)))
            tabla.setItem(i, 2, QTableWidgetItem(f"${float(v.precio_venta):,.2f}"))

    def _buscar() -> None:
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.database.models import Escuela
        from pos_uniformes.scripts.cambiar_precio import buscar_prendas, tallas_de

        texto = busca_in.text().strip()
        estado["prenda"] = None
        aplicar_btn.setEnabled(False)
        tabla.setRowCount(0)
        if not texto or _sin_conexion():
            return
        with get_session() as session:
            prendas = buscar_prendas(session, texto)
            if not prendas:
                encontrada.setText(f"No hay ninguna prenda activa que diga «{texto}».")
                return
            if len(prendas) > 1:
                nombres = " · ".join(p.nombre_base or p.nombre for p in prendas[:6])
                encontrada.setText(
                    f"«{texto}» empata con {len(prendas)} prendas: {nombres}. Sé más específico."
                )
                return
            prenda = prendas[0]
            escuela = session.get(Escuela, prenda.escuela_id).nombre if prenda.escuela_id else "general"
            variantes = tallas_de(session, prenda, None)
            encontrada.setText(f"#{prenda.id}  {prenda.nombre_base}   [{escuela}]")
            _pintar(variantes)
            estado["prenda"] = (int(prenda.id), str(prenda.nombre_base or prenda.nombre))
            aplicar_btn.setEnabled(bool(variantes))

    def _aplicar() -> None:
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.database.models import Producto
        from pos_uniformes.scripts.cambiar_precio import tallas_de

        if estado["prenda"] is None or _sin_conexion():
            return
        try:
            nuevo = Decimal(precio_in.text().strip().replace(",", "").replace("$", ""))
        except InvalidOperation:
            QMessageBox.warning(dialog, "Precio", "Eso no es un precio.")
            return
        if nuevo < 0:
            QMessageBox.warning(dialog, "Precio", "El precio no puede ser negativo.")
            return

        producto_id, nombre = estado["prenda"]
        with get_session() as session:
            producto = session.get(Producto, producto_id)
            variantes = tallas_de(session, producto, None) if producto else []
            cambian = [v for v in variantes if Decimal(str(v.precio_venta)) != nuevo]
            if not cambian:
                QMessageBox.information(dialog, "Precios", "Ya estaban todas en ese precio.")
                return
            antes = sorted({f"${float(v.precio_venta):,.2f}" for v in cambian})
            ok = QMessageBox.question(
                dialog, "Confirmar",
                f"{nombre}\n\n"
                f"{len(cambian)} talla(s): {', '.join(antes)}  →  ${nuevo:,.2f}\n\n"
                "¿Lo cambio?",
            )
            if ok != QMessageBox.StandardButton.Yes:
                return
            for v in cambian:
                v.precio_venta = nuevo
                session.add(v)
            session.commit()
            _pintar(tallas_de(session, producto, None))
        QMessageBox.information(
            dialog, "Listo",
            f"{len(cambian)} talla(s) con precio nuevo.\n\n"
            "El POS y el kiosko lo toman al abrir; si están abiertos, usa "
            "Sincronizar en la sección Búsqueda.",
        )

    buscar_btn.clicked.connect(_buscar)
    busca_in.returnPressed.connect(_buscar)
    aplicar_btn.clicked.connect(_aplicar)
    box.setLayout(layout)
    return box


def _build_camaras_box(dialog: QWidget) -> QGroupBox:
    """Pestaña Cámaras: cómo llegar al DVR y qué canales son de entrada.

    Marcar un canal = las empleadas lo ven sin PIN (cámaras de entrada). Los
    demás solo se ven en modo administrador dentro del visor.
    """
    from pos_uniformes.services.camaras.dvr_settings_cache_service import (
        CanalDVR,
        DVRSettings,
        detectar_canales,
        load_dvr_settings,
        save_dvr_settings,
    )

    actual = load_dvr_settings()
    box = QGroupBox("DVR de cámaras")
    layout = QVBoxLayout()
    hint = QLabel(
        "El kiosko reproduce las cámaras del DVR por la red local (Ctrl+Shift+C o botón "
        "Cámaras). Marca las cámaras de ENTRADA: son las únicas que ven las empleadas; "
        "el resto solo con el PIN del dueño."
    )
    hint.setWordWrap(True)
    layout.addWidget(hint)

    form = QFormLayout()
    host_input = QLineEdit(actual.host)
    host_input.setPlaceholderText("escribe la IP, ej. 192.168.0.11")
    user_input = QLineEdit(actual.user)
    user_input.setPlaceholderText("escribe el usuario del DVR")
    pass_input = QLineEdit(actual.password)
    pass_input.setEchoMode(QLineEdit.EchoMode.Password)
    http_port = QSpinBox()
    http_port.setRange(1, 65535)
    http_port.setValue(actual.http_port)
    rtsp_port = QSpinBox()
    rtsp_port.setRange(1, 65535)
    rtsp_port.setValue(actual.rtsp_port)
    form.addRow("IP del DVR", host_input)
    form.addRow("Usuario", user_input)
    form.addRow("Contraseña", pass_input)
    form.addRow("Puerto web (HTTP)", http_port)
    form.addRow("Puerto video (RTSP)", rtsp_port)
    layout.addLayout(form)

    canales_label = QLabel("Canales (marca los de entrada):")
    layout.addWidget(canales_label)
    canales_list = QListWidget()
    canales_list.setObjectName("dvrCanalesList")
    canales_list.setMinimumHeight(180)
    # Colores explícitos: en Windows con tema oscuro el QListWidget salía
    # negro y los canales detectados no se veían.
    canales_list.setStyleSheet(
        "QListWidget { background: #ffffff; color: #2b2b2b; border: 1px solid #cfc6b8; }"
        "QListWidget::item { padding: 6px 4px; }"
        "QListWidget::item:selected { background: #e8dcc6; color: #2b2b2b; }"
    )
    canales_vacio = QLabel("Sin canales todavía. Pulsa 'Detectar canales' con el DVR encendido.")
    canales_vacio.setStyleSheet("color: #8a8177; font-size: 12px;")
    layout.addWidget(canales_list)
    layout.addWidget(canales_vacio)

    def _poblar(canales: list[CanalDVR]) -> None:
        canales_list.clear()
        canales_vacio.setVisible(not canales)
        for c in canales:
            item = QListWidgetItem(f"Canal {c.canal} · {c.nombre}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if c.entrada else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, (c.canal, c.nombre))
            canales_list.addItem(item)

    def _leer_canales() -> list[CanalDVR]:
        out: list[CanalDVR] = []
        for i in range(canales_list.count()):
            item = canales_list.item(i)
            canal, nombre = item.data(Qt.ItemDataRole.UserRole)
            out.append(CanalDVR(canal=int(canal), nombre=str(nombre), entrada=item.checkState() == Qt.CheckState.Checked))
        return out

    def _leer_settings() -> DVRSettings:
        return DVRSettings(
            host=host_input.text().strip(),
            user=user_input.text().strip(),
            password=pass_input.text(),
            http_port=int(http_port.value()),
            rtsp_port=int(rtsp_port.value()),
            canales=_leer_canales(),
        )

    _poblar(actual.canales)

    status = QLabel("")
    status.setWordWrap(True)

    def _faltantes() -> str:
        faltan = []
        if not host_input.text().strip():
            faltan.append("la IP del DVR")
        if not user_input.text().strip():
            faltan.append("el usuario")
        if not pass_input.text():
            faltan.append("la contraseña")
        return " y ".join(faltan)

    def _detectar() -> None:
        if _faltantes():
            QMessageBox.warning(dialog, "DVR", f"Falta {_faltantes()}. El texto gris es solo un ejemplo: escríbelo en el campo.")
            return
        try:
            canales = detectar_canales(_leer_settings())
        except RuntimeError as exc:
            s = _leer_settings()
            QMessageBox.warning(
                dialog,
                "DVR",
                f"{exc}\n\nSe intentó: http://{s.host}:{s.http_port} con el usuario '{s.user}'.\n"
                "Revisa que este equipo vea al DVR (misma red, no invitados) y que la contraseña sea la de la app DMSS.",
            )
            return
        # Conserva las marcas que ya tenía el usuario; los nuevos se marcan
        # solos si el nombre dice ENTRADA.
        marcados = {c.canal: c.entrada for c in _leer_canales()}
        for c in canales:
            if c.canal in marcados:
                c.entrada = marcados[c.canal]
        _poblar(canales)
        status.setText(f"{len(canales)} canales detectados. Revisa las marcas y pulsa Guardar.")

    def _guardar() -> None:
        settings_nuevos = _leer_settings()
        if not settings_nuevos.configurado():
            QMessageBox.warning(dialog, "DVR", f"Falta {_faltantes() or 'la IP o el usuario del DVR'}.")
            return
        save_dvr_settings(settings_nuevos)
        status.setText("Configuración de cámaras guardada.")

    detect_button = QPushButton("Detectar canales")
    detect_button.clicked.connect(_detectar)
    save_button = QPushButton("Guardar cámaras")
    save_button.clicked.connect(_guardar)
    buttons = QHBoxLayout()
    buttons.addWidget(detect_button)
    buttons.addWidget(save_button)
    buttons.addStretch()
    layout.addLayout(buttons)
    layout.addWidget(status)
    box.setLayout(layout)
    return box


def _build_conexion_box(dialog: QDialog, parent: QWidget) -> QGroupBox:
    """La tarjeta «Conexión con la PC principal» (IP, contraseña, probar, guardar)."""
    # — Conexion —
    # Una sola tarjeta: antes «Estado de conexión» repetía arriba la misma IP
    # que se editaba abajo, y la ruta del .env salía cortada (Daniel,
    # 2026-11-06: «hay cosas que son de sobra»).
    config_box = QGroupBox("Conexión con la PC principal")
    config_form = QFormLayout()
    config_form.setSpacing(8)
    host_input = QLineEdit(settings.db_host)
    host_input.setPlaceholderText("192.168.0.10")
    password_input = QLineEdit(settings.db_password)
    password_input.setEchoMode(QLineEdit.EchoMode.Password)
    password_input.setPlaceholderText("Contrasena de la base de datos")
    config_form.addRow("IP de la PC principal:", host_input)
    config_form.addRow("Contraseña de la base:", password_input)

    en_local = bool(getattr(parent, "offline_mode", False))
    estado_conexion = QLabel(
        f"●  Trabajando en modo local: la PC principal ({settings.db_host}) no contestó al abrir."
        if en_local else f"●  Conectado a {settings.db_host}"
    )
    estado_conexion.setObjectName("adminEstadoConexion")
    estado_conexion.setProperty("local", "true" if en_local else "false")
    estado_conexion.setWordWrap(True)
    ruta_env = str(_find_env_path())
    env_path_label = QLabel()
    env_path_label.setObjectName("satNota")
    env_path_label.setToolTip(ruta_env)
    env_path_label.setText(
        env_path_label.fontMetrics().elidedText(f"Se guarda en {ruta_env}", Qt.TextElideMode.ElideMiddle, 520)
    )

    test_result_label = QLabel("")
    test_result_label.setWordWrap(True)
    test_btn = QPushButton("Probar conexión")
    save_conn_btn = QPushButton("Guardar y reiniciar")
    save_conn_btn.setObjectName("primaryButton")

    def handle_test() -> None:
        host = host_input.text().strip()
        if not host:
            test_result_label.setText("Ingresa una IP.")
            return
        test_result_label.setText(f"Probando {host}...")
        from PyQt6.QtWidgets import QApplication
        QApplication.processEvents()
        if probe_database_host(override_host=host):
            test_result_label.setText(f"✓ Conexión exitosa a {host}")
            test_result_label.setStyleSheet("color: green;")
        else:
            test_result_label.setText(f"✗ Sin respuesta en {host}. Verifica la IP y que la PC principal esté encendida.")
            test_result_label.setStyleSheet("color: red;")

    def handle_save_conn() -> None:
        host = host_input.text().strip()
        password = password_input.text().strip()
        if not host:
            QMessageBox.warning(dialog, "Datos incompletos", "Ingresa el host.")
            return
        try:
            _write_env(host, password)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error al guardar", f"No se pudo escribir .env:\n{exc}")
            return
        QMessageBox.information(dialog, "Guardado", f"Configuración guardada. Reiniciando hacia {host}.")
        dialog.accept()
        _restart_app()

    test_btn.clicked.connect(handle_test)
    save_conn_btn.clicked.connect(handle_save_conn)
    conn_btn_row = QHBoxLayout()
    conn_btn_row.addWidget(test_btn)
    conn_btn_row.addWidget(save_conn_btn)

    config_layout = QVBoxLayout()
    config_layout.setSpacing(10)
    config_layout.addWidget(estado_conexion)
    config_layout.addLayout(config_form)
    config_layout.addWidget(test_result_label)
    config_layout.addLayout(conn_btn_row)
    config_layout.addWidget(env_path_label)
    config_box.setLayout(config_layout)
    return config_box


def _sin_red_ni_copia_del_pin(parent: QWidget) -> bool:
    """¿El kiosko no tiene base ni la copia local del PIN del dueño?

    Entonces ningún PIN se puede validar, y la conexión (lo único que lo
    arreglaría) vive en Administración: sin esta salida quedaría encerrado."""
    from pos_uniformes.services.acceso import pin_dueno_service
    from pos_uniformes.ui.helpers import pin_dueno_dialog

    if pin_dueno_dialog.en_linea_de(parent):
        return False
    try:
        return pin_dueno_service.leer_copia_local() is None
    except Exception:  # noqa: BLE001 — sin poder leerla, es como no tenerla
        logger.debug("Error ignorado en _sin_red_ni_copia_del_pin", exc_info=True)
        return True


def _abrir_solo_conexion(parent: QWidget) -> None:
    """Rescate: solo la tarjeta de conexión, sin el resto de Administración."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Conexión con la PC principal")
    dialog.setMinimumWidth(560)
    layout = QVBoxLayout(dialog)
    aviso = QLabel(
        "Este kiosko no encuentra la PC principal y todavía no guarda la copia "
        "del PIN del dueño, así que aquí solo se puede arreglar la conexión. "
        "En cuanto conecte, Administración vuelve a pedir el PIN del dueño."
    )
    aviso.setWordWrap(True)
    layout.addWidget(aviso)
    layout.addWidget(_build_conexion_box(dialog, parent))
    cerrar = QPushButton("Cerrar")
    cerrar.clicked.connect(dialog.reject)
    layout.addWidget(cerrar)
    dialog.exec()


def open_satellite_admin_dialog(parent: QWidget) -> None:
    if _sin_red_ni_copia_del_pin(parent):
        _abrir_solo_conexion(parent)
        return
    if not _prompt_pin(parent):
        return

    dialog = QDialog(parent)
    dialog.setWindowTitle("Administración")
    dialog.setMinimumWidth(860)

    config_box = _build_conexion_box(dialog, parent)

    # — Impresora de tickets —
    printer_box = QGroupBox("Impresora de tickets")
    printer_form = QFormLayout()
    printer_form.setSpacing(8)

    cached_printer, cached_copies = load_ticket_print_settings()

    printer_combo = QComboBox()
    printer_combo.addItem("Impresora predeterminada del sistema", "")
    for p in QPrinterInfo.availablePrinters():
        printer_combo.addItem(p.printerName(), p.printerName())

    # Seleccionar la impresora guardada
    idx = printer_combo.findData(cached_printer)
    printer_combo.setCurrentIndex(idx if idx >= 0 else 0)

    copies_spin = QSpinBox()
    copies_spin.setRange(1, 5)
    copies_spin.setValue(cached_copies)

    printer_form.addRow("Impresora:", printer_combo)
    printer_form.addRow("Copias:", copies_spin)

    save_printer_btn = QPushButton("Guardar preferencias de impresion")
    save_printer_btn.setObjectName("primaryButton")

    def handle_save_printer() -> None:
        selected = str(printer_combo.currentData() or "")
        copies = copies_spin.value()
        try:
            save_ticket_print_settings(selected, copies)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error", f"No se pudo guardar:\n{exc}")
            return
        name = printer_combo.currentText()
        QMessageBox.information(dialog, "Guardado", f"Impresora '{name}' guardada para tickets.")

    save_printer_btn.clicked.connect(handle_save_printer)

    printer_layout = QVBoxLayout()
    printer_layout.addLayout(printer_form)
    printer_layout.addWidget(save_printer_btn)
    printer_box.setLayout(printer_layout)

    # — Impresoras de etiquetas (una por tipo de rollo) —
    from pos_uniformes.services.negocio.label_printer_settings_cache_service import (
        load_label_printer_settings,
        save_label_printer_settings,
    )

    label_box = QGroupBox("Impresoras de etiquetas")
    label_form = QFormLayout()
    label_form.setSpacing(8)

    cached_normal, cached_label = load_label_printer_settings()

    def _build_label_combo(selected: str) -> QComboBox:
        combo = QComboBox()
        combo.addItem("Autodetectar (Brother)", "")
        for p in QPrinterInfo.availablePrinters():
            combo.addItem(p.printerName(), p.printerName())
        found = combo.findData(selected)
        combo.setCurrentIndex(found if found >= 0 else 0)
        return combo

    normal_label_combo = _build_label_combo(cached_normal)
    label_label_combo = _build_label_combo(cached_label)

    label_form.addRow("Normal / Split / Continua:", normal_label_combo)
    label_form.addRow("Label (troquelada):", label_label_combo)

    save_label_btn = QPushButton("Guardar impresoras de etiquetas")
    save_label_btn.setObjectName("primaryButton")

    def handle_save_label_printers() -> None:
        normal_sel = str(normal_label_combo.currentData() or "")
        label_sel = str(label_label_combo.currentData() or "")
        try:
            save_label_printer_settings(normal_sel, label_sel)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(
            dialog,
            "Guardado",
            "Impresoras de etiquetas guardadas.\n"
            f"Normal/Split/Continua: {normal_label_combo.currentText()}\n"
            f"Label: {label_label_combo.currentText()}",
        )

    save_label_btn.clicked.connect(handle_save_label_printers)

    label_layout = QVBoxLayout()
    label_layout.addWidget(
        QLabel("Normal, Split y Continua salen a la primera; Label (rollo troquelado) a la segunda.")
    )
    label_layout.addLayout(label_form)
    label_layout.addWidget(save_label_btn)
    label_box.setLayout(label_layout)

    # — Impresión ESC/POS (crudo) de tickets —
    from pos_uniformes.services.negocio.escpos_settings_cache_service import (
        EscPosSettings,
        load_escpos_settings,
        save_escpos_settings,
    )

    escpos_box = QGroupBox("Impresión de tickets (ESC/POS)")
    escpos_layout = QVBoxLayout()
    escpos_help = QLabel(
        "ESC/POS manda el texto directo a la térmica (sin el driver de Windows), "
        "así la 1ª hoja no sale ancha/recortada y el corte es exacto. Si la caja o "
        "los acentos salen raros, ajusta el «Codepage» y vuelve a probar."
    )
    escpos_help.setWordWrap(True)
    _esc = load_escpos_settings()
    escpos_enabled = QCheckBox("Usar ESC/POS crudo (recomendado para térmica)")
    escpos_enabled.setChecked(_esc.enabled)
    escpos_fullcut = QCheckBox("Corte total (desmarca para corte parcial)")
    escpos_fullcut.setChecked(_esc.full_cut)
    escpos_imagen = QCheckBox("Ticket dibujado (logo nítido, cajas con línea, total grande)")
    escpos_imagen.setChecked(getattr(_esc, "ticket_como_imagen", False))
    escpos_imagen_hint = QLabel(
        "El ticket se manda como imagen de 576 puntos en vez de como texto. Es "
        "lo que permite el logo sin apolillar y las cajas con línea de verdad. "
        "Cambia cómo se ve el ticket: pruébalo en una PC antes de ponerlo en las dos."
    )
    escpos_imagen_hint.setWordWrap(True)
    escpos_imagen_hint.setObjectName("satNota")
    escpos_adornos = QCheckBox("Adornos de temporada en el ticket dibujado (lápices, calaveritas, corazones…)")
    escpos_adornos.setChecked(getattr(_esc, "adornos_de_temporada", True))
    escpos_adornos_hint = QLabel(
        "Solo aplica con el ticket dibujado. Desmárcalo para volver al ticket "
        "dibujado de antes; los datos, el logo y el dibujo del pie no cambian."
    )
    escpos_adornos_hint.setWordWrap(True)
    escpos_adornos_hint.setObjectName("satNota")
    escpos_renglones = QCheckBox("Dibujar por renglones (para la impresora que pierde líneas o encima el principio)")
    escpos_renglones.setChecked(getattr(_esc, "imagen_por_renglones", False))
    escpos_renglones_hint = QLabel(
        "Manda el ticket dibujado en tiras, como lo hace el driver del fabricante. "
        "Enciéndelo SOLO en la PC cuya térmica imprime el principio encimado en una "
        "raya o se come renglones; a las demás no les hace falta."
    )
    escpos_renglones_hint.setWordWrap(True)
    escpos_renglones_hint.setObjectName("satNota")
    escpos_form = QFormLayout()
    escpos_codepage = QSpinBox()
    escpos_codepage.setRange(0, 255)
    escpos_codepage.setValue(_esc.codepage)
    escpos_form.addRow("Codepage (ESC t n; 2 = CP850):", escpos_codepage)
    escpos_feed = QSpinBox()
    escpos_feed.setRange(0, 20)
    escpos_feed.setValue(_esc.feed_lines)
    escpos_form.addRow("Líneas antes del corte:", escpos_feed)

    def _escpos_actuales() -> EscPosSettings:
        from dataclasses import replace

        # Sobre lo guardado, para no pisar con defaults lo que este cuadro no
        # enseña (corte calculado, puntos tras corte).
        return replace(
            _esc,
            enabled=escpos_enabled.isChecked(),
            codepage=escpos_codepage.value(),
            encoding=_esc.encoding,
            feed_lines=escpos_feed.value(),
            full_cut=escpos_fullcut.isChecked(),
            ticket_como_imagen=escpos_imagen.isChecked(),
            adornos_de_temporada=escpos_adornos.isChecked(),
            imagen_por_renglones=escpos_renglones.isChecked(),
        )

    save_escpos_btn = QPushButton("Guardar ESC/POS")
    save_escpos_btn.setObjectName("primaryButton")

    def handle_save_escpos() -> None:
        try:
            save_escpos_settings(_escpos_actuales())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(dialog, "Error", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(dialog, "Guardado", "Ajustes ESC/POS guardados.")

    save_escpos_btn.clicked.connect(handle_save_escpos)

    test_escpos_btn = QPushButton("Imprimir hoja de prueba")
    test_escpos_btn.setObjectName("secondaryButton")

    def handle_test_escpos() -> None:
        printer_name = str(printer_combo.currentData() or "")
        if not printer_name:
            QMessageBox.warning(
                dialog, "Sin impresora",
                "Elige primero la impresora de tickets arriba.",
            )
            return
        prueba = (
            "┌────────────────────────────────────┐\n"
            "│           HOJA DE PRUEBA           │\n"
            "├────────────────────────────────────┤\n"
            "│         PRODUCTOS BÁSICOS          │\n"
            "│ Suéter · Falda Escocés · Camisón   │\n"
            "├────────────────────────────────────┤\n"
            "│ Talla        Exist.    Pedido      │\n"
            "│ 9-12          ____      ____       │\n"
            "│ 13-18         ____      ____       │\n"
            "└────────────────────────────────────┘\n"
        )
        try:
            from pos_uniformes.ui.helpers.escpos_ticket_print_helper import (
                print_ticket_escpos,
            )

            print_ticket_escpos(printer_name, prueba, copies=1)
            QMessageBox.information(
                dialog, "Enviado",
                "Se envió la hoja de prueba. Revisa la caja, los acentos y el corte.",
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(
                dialog, "Error",
                f"No se pudo imprimir la prueba (¿Windows/impresora?):\n{exc}",
            )

    test_escpos_btn.clicked.connect(handle_test_escpos)

    escpos_layout.addWidget(escpos_help)
    escpos_layout.addWidget(escpos_enabled)
    escpos_layout.addWidget(escpos_fullcut)
    escpos_layout.addWidget(escpos_imagen)
    escpos_layout.addWidget(escpos_imagen_hint)
    escpos_layout.addWidget(escpos_adornos)
    escpos_layout.addWidget(escpos_adornos_hint)
    escpos_layout.addWidget(escpos_renglones)
    escpos_layout.addWidget(escpos_renglones_hint)
    escpos_layout.addLayout(escpos_form)
    escpos_btn_row = QHBoxLayout()
    escpos_btn_row.addWidget(save_escpos_btn)
    escpos_btn_row.addWidget(test_escpos_btn)
    escpos_btn_row.addStretch()
    escpos_layout.addLayout(escpos_btn_row)
    escpos_box.setLayout(escpos_layout)

    # — Meilisearch —
    meili_box = QGroupBox("Meilisearch (busqueda rapida)")
    meili_layout = QVBoxLayout()
    meili_layout.setSpacing(8)

    # Diagnostico
    meili_diag_form = QFormLayout()
    meili_diag_form.setSpacing(4)
    meili_status_label = QLabel("")
    meili_status_label.setWordWrap(True)
    meili_docs_label = QLabel("")
    meili_docs_label.setObjectName("subtleLine")
    meili_binary_label = QLabel("")
    meili_binary_label.setObjectName("subtleLine")
    meili_task_label = QLabel("")
    meili_task_label.setObjectName("subtleLine")

    def refresh_meili_diagnostics() -> None:
        import shutil
        from pathlib import Path
        # Conexion
        try:
            from pos_uniformes.services.meilisearch_service import is_available, _get_client
            if is_available():
                meili_status_label.setText("✓ Conectado (127.0.0.1:7700)")
                meili_status_label.setStyleSheet("color: green; font-weight: bold;")
                # Doc count
                try:
                    client = _get_client()
                    stats = client.index("variantes").get_stats()
                    n_docs = getattr(stats, "number_of_documents", None)
                    if n_docs is None:
                        n_docs = stats.get("numberOfDocuments", "?") if isinstance(stats, dict) else "?"
                    meili_docs_label.setText(f"{n_docs} documentos indexados")
                except Exception:
                    meili_docs_label.setText("No se pudo leer stats del indice")
            else:
                meili_status_label.setText("✗ No disponible")
                meili_status_label.setStyleSheet("color: red; font-weight: bold;")
                meili_docs_label.setText("—")
        except Exception:
            meili_status_label.setText("✗ No disponible")
            meili_status_label.setStyleSheet("color: red; font-weight: bold;")
            meili_docs_label.setText("—")
        # Binario — multiplataforma
        if sys.platform == "win32":
            bin_path = Path(r"C:\Meilisearch\meilisearch.exe")
            found = bin_path.exists()
            bin_display = str(bin_path)
        else:
            bin_which = shutil.which("meilisearch")
            found = bin_which is not None
            bin_display = bin_which or "meilisearch"
        meili_binary_label.setText(
            f"✓ Binario: {bin_display}" if found else "✗ Binario no encontrado"
        )
        meili_binary_label.setStyleSheet("color: green;" if found else "color: orange;")
        # Tarea programada / servicio
        if sys.platform == "win32":
            try:
                import subprocess
                result = subprocess.run(
                    ["schtasks", "/Query", "/TN", "MeilisearchPOS", "/FO", "CSV", "/NH"],
                    capture_output=True, text=True, timeout=5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode == 0 and "MeilisearchPOS" in result.stdout:
                    meili_task_label.setText("✓ Tarea programada 'MeilisearchPOS' activa")
                    meili_task_label.setStyleSheet("color: green;")
                else:
                    meili_task_label.setText("✗ Sin tarea programada (no arranca al encender PC)")
                    meili_task_label.setStyleSheet("color: orange;")
            except Exception:
                meili_task_label.setText("? No se pudo verificar tarea programada")
        elif sys.platform == "darwin":
            try:
                import subprocess
                result = subprocess.run(
                    ["pgrep", "-x", "meilisearch"],
                    capture_output=True, text=True, timeout=5,
                )
                if result.returncode == 0:
                    meili_task_label.setText("✓ Proceso meilisearch activo")
                    meili_task_label.setStyleSheet("color: green;")
                else:
                    meili_task_label.setText("— Proceso no detectado (puede estar en otra maquina)")
                    meili_task_label.setStyleSheet("color: orange;")
            except Exception:
                meili_task_label.setText("? No se pudo verificar proceso")
        else:
            meili_task_label.setText("— Verificacion no disponible en esta plataforma")

    refresh_meili_diagnostics()

    meili_diag_form.addRow("Estado:", meili_status_label)
    meili_diag_form.addRow("Indice:", meili_docs_label)
    meili_diag_form.addRow("Binario:", meili_binary_label)
    meili_diag_form.addRow("Autostart:", meili_task_label)

    # Botones de accion
    install_btn = QPushButton("Instalar / iniciar")
    reindex_btn = QPushButton("Re-indexar catalogo")
    autostart_btn = QPushButton("Crear tarea programada")
    meili_result_label = QLabel("")
    meili_result_label.setWordWrap(True)

    def _set_meili_busy(busy: bool) -> None:
        install_btn.setEnabled(not busy)
        reindex_btn.setEnabled(not busy)
        autostart_btn.setEnabled(not busy)

    def handle_reindex() -> None:
        _set_meili_busy(True)
        meili_result_label.setText("Verificando conexion a base de datos...")
        from PyQt6.QtWidgets import QApplication
        QApplication.processEvents()
        if not probe_database_host():
            meili_result_label.setText(
                "✗ No se puede re-indexar: la PC principal no responde.\n"
                "Enciende la PC principal y vuelve a intentar."
            )
            meili_result_label.setStyleSheet("color: red;")
            _set_meili_busy(False)
            return
        meili_result_label.setText("Indexando...")
        QApplication.processEvents()
        try:
            from pos_uniformes.services.meilisearch_service import configure_index, index_from_db, _get_client
            if _get_client() is None:
                meili_result_label.setText("✗ No se pudo conectar con Meilisearch en 127.0.0.1:7700")
                meili_result_label.setStyleSheet("color: red;")
                _set_meili_busy(False)
                return
            configure_index()
            from pos_uniformes.database.connection import get_session
            with get_session() as session:
                count = index_from_db(session)
            meili_result_label.setText(f"✓ Indexados: {count} documentos")
            meili_result_label.setStyleSheet("color: green;")
        except Exception as exc:
            meili_result_label.setText(f"✗ Error: {exc}")
            meili_result_label.setStyleSheet("color: red;")
        refresh_meili_diagnostics()
        _set_meili_busy(False)

    def handle_install() -> None:
        _set_meili_busy(True)
        meili_result_label.setText("Verificando...")
        from PyQt6.QtWidgets import QApplication

        def on_progress(msg: str) -> None:
            meili_result_label.setText(msg)
            QApplication.processEvents()

        try:
            from pos_uniformes.services.meilisearch_service import ensure_installed, is_available
            result = ensure_installed(on_progress=on_progress)
            meili_result_label.setText(result)
            if is_available():
                meili_result_label.setStyleSheet("color: green;")
                refresh_meili_diagnostics()
                handle_reindex()
                return
            else:
                meili_result_label.setStyleSheet("color: orange;")
        except Exception as exc:
            meili_result_label.setText(f"✗ Error: {exc}")
            meili_result_label.setStyleSheet("color: red;")
        refresh_meili_diagnostics()
        _set_meili_busy(False)

    def handle_create_scheduled_task() -> None:
        _set_meili_busy(True)
        meili_result_label.setText("Creando tarea programada...")
        from PyQt6.QtWidgets import QApplication
        QApplication.processEvents()
        try:
            import subprocess
            bin_path = r"C:\Meilisearch\meilisearch.exe"
            args = "--no-analytics --db-path C:\\Meilisearch\\data --http-addr 127.0.0.1:7700"
            result = subprocess.run(
                [
                    "schtasks", "/Create",
                    "/TN", "MeilisearchPOS",
                    "/TR", f'"{bin_path}" {args}',
                    "/SC", "ONLOGON",
                    "/RL", "HIGHEST",
                    "/F",
                ],
                capture_output=True, text=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0:
                meili_result_label.setText("✓ Tarea 'MeilisearchPOS' creada — arrancara al iniciar sesion")
                meili_result_label.setStyleSheet("color: green;")
            else:
                meili_result_label.setText(f"✗ Error: {result.stderr.strip() or result.stdout.strip()}")
                meili_result_label.setStyleSheet("color: red;")
        except Exception as exc:
            meili_result_label.setText(f"✗ Error: {exc}")
            meili_result_label.setStyleSheet("color: red;")
        refresh_meili_diagnostics()
        _set_meili_busy(False)

    install_btn.clicked.connect(handle_install)
    reindex_btn.clicked.connect(handle_reindex)
    autostart_btn.clicked.connect(handle_create_scheduled_task)

    btn_row = QHBoxLayout()
    btn_row.addWidget(install_btn)
    btn_row.addWidget(reindex_btn)
    btn_row.addWidget(autostart_btn)

    meili_layout.addLayout(meili_diag_form)
    meili_layout.addLayout(btn_row)
    meili_layout.addWidget(meili_result_label)
    meili_box.setLayout(meili_layout)

    # — Impresoras de esta PC (ajuste por máquina) —
    # La caja vive en un helper porque esto mismo se configura desde
    # Configuración del POS principal: dos copias se separan, y separarse aquí
    # significa que una guarde sin la lista y la máquina vuelva a "todo o nada"
    # en silencio (2026-10-07).
    from pos_uniformes.ui.helpers.impresoras_de_la_pc_widget import (
        construir_caja_impresoras,
    )

    # El aviso de «esta PC no imprime nada» lo da la propia caja de impresoras
    # («📡 Estación: …»); aquí se repetía debajo con otras palabras (2026-11-07).

    def _aplicar_visibilidad_rol(marcados: set[str]) -> None:
        """Cada caja de configuración se ve solo si esa impresora existe aquí.

        Preguntarle a la PC principal por su etiquetadora Brother, que está en
        el kiosko, es pedirle que autodetecte hardware que no tiene."""
        tickets = bool({"TICKET", "CORTE", "CONTEO"} & marcados)
        etiquetas = "ETIQUETA" in marcados
        printer_box.setVisible(tickets)
        escpos_box.setVisible(tickets)
        label_box.setVisible(etiquetas)

    routing_box = construir_caja_impresoras(dialog, al_cambiar=_aplicar_visibilidad_rol)

    # — Cerrar —
    close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    close_buttons.rejected.connect(dialog.reject)
    close_buttons.button(QDialogButtonBox.StandardButton.Close).setText("Cerrar")

    # Rediseño en pestañas: antes eran 5 secciones apiladas (saturado en el
    # táctil, Meilisearch quedaba fuera). Ahora se agrupan en 3 pestañas
    # despejadas; cada una con su propio scroll por si la pantalla es chica.
    def _make_tab(*boxes: QWidget) -> QScrollArea:
        page_layout = QVBoxLayout()
        page_layout.setSpacing(16)
        page_layout.setContentsMargins(12, 12, 12, 12)
        for box in boxes:
            page_layout.addWidget(box)
        page_layout.addStretch()
        page = QWidget()
        page.setLayout(page_layout)
        page_scroll = QScrollArea()
        page_scroll.setWidgetResizable(True)
        page_scroll.setWidget(page)
        page_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        # Sin esto, el viewport pinta el color del SISTEMA (negro en modo
        # oscuro) detrás de las tarjetas crema.
        page_scroll.setStyleSheet(
            "QScrollArea { background: #f4ede2; }"
            "QScrollArea > QWidget > QWidget { background: #f4ede2; }"
        )
        return page_scroll

    # — Conteos (calendario admin) —
    conteo_box = QGroupBox("Calendario de conteos")
    conteo_layout = QVBoxLayout()
    conteo_hint = QLabel(
        "Configura la frecuencia de conteo por escuela y revisa cuáles ya "
        "requieren conteo (lista y calendario)."
    )
    conteo_hint.setWordWrap(True)
    open_calendario_btn = QPushButton("Abrir calendario de conteos")
    open_calendario_btn.setObjectName("primaryButton")

    def _abrir_calendario_conteos() -> None:
        from pos_uniformes.ui.dialogs.conteo_calendario_dialog import ConteoCalendarioDialog

        ConteoCalendarioDialog(dialog).exec()

    open_calendario_btn.clicked.connect(_abrir_calendario_conteos)

    subir_conteo_btn = QPushButton("Subir conteo (registrar físico)")
    subir_conteo_btn.setObjectName("secondaryButton")

    def _abrir_subir_conteo() -> None:
        from pos_uniformes.ui.dialogs.conteo_subir_dialog import ConteoSubirDialog

        ConteoSubirDialog(dialog).exec()

    subir_conteo_btn.clicked.connect(_abrir_subir_conteo)

    conteo_layout.addWidget(conteo_hint)
    conteo_layout.addWidget(open_calendario_btn)
    conteo_layout.addWidget(subir_conteo_btn)
    conteo_layout.addStretch()
    conteo_box.setLayout(conteo_layout)

    # — Anuncios / Cartelera —
    # Nunca impedir que el menú admin abra si la pestaña de anuncios falla al
    # construirse (p.ej. DB en estado raro): se omite la pestaña y ya.
    try:
        anuncios_boxes = _build_anuncios_boxes(dialog)
    except Exception:  # noqa: BLE001
        anuncios_boxes = []

    # — Actualizaciones (buscar y aplicar vía el lanzador) —
    update_box = QGroupBox("Actualizaciones")
    update_layout = QVBoxLayout()
    try:
        from pos_uniformes.utils.app_metadata import version_visible

        _version_txt = version_visible()      # «6 nov · 6ba73b01», la misma de la cabecera
    except Exception:  # noqa: BLE001
        _version_txt = "?"
    update_hint = QLabel(
        f"Esta PC trae la versión <b>{_version_txt}</b>. Al actualizar, el programa se "
        "cierra, copia la versión nueva desde la PC principal y se vuelve a abrir."
    )
    update_hint.setWordWrap(True)
    buscar_updates_btn = QPushButton("🔄  Buscar actualizaciones")
    buscar_updates_btn.setObjectName("secondaryButton")

    def _buscar_updates() -> None:
        handler = getattr(parent, "buscar_actualizaciones_interactivo", None)
        if handler is not None:
            handler(dialog)

    buscar_updates_btn.clicked.connect(_buscar_updates)
    update_layout.addWidget(update_hint)
    update_layout.addWidget(buscar_updates_btn)
    update_box.setLayout(update_layout)

    # — Buzón entre PCs (mandar y copiar comandos sin WhatsApp) —
    abrir_buzon_btn = QPushButton("💬 Abrir buzón")
    abrir_buzon_btn.setObjectName("primaryButton")

    def _abrir_buzon() -> None:
        from pos_uniformes.ui.dialogs.buzon_dialog import abrir_buzon

        abrir_buzon(dialog)

    abrir_buzon_btn.clicked.connect(_abrir_buzon)

    # ── El armazón (2026-11-06) ───────────────────────────────────────────
    # Daniel: «hay que mejorar toda esta ventana». Eran nueve pestañas que no
    # cabían (se leían «…», «Im…», «Te…»). Ahora es un menú a la izquierda con
    # los nombres completos, agrupado por de qué es cada cosa. Conteos y
    # Precios —que no se usan desde aquí— bajaron a «Mantenimiento», y el buzón
    # dejó de ser una página con un solo botón: va en la cabecera.
    try:
        from pos_uniformes.services.kiosko.satellite_identity_service import get_satellite_name

        nombre_pc = (get_satellite_name() or "").strip() or "Esta PC"
    except Exception:  # noqa: BLE001
        nombre_pc = "Esta PC"

    cabecera = QFrame()
    cabecera.setObjectName("adminCabecera")
    cab = QHBoxLayout(cabecera)
    cab.setContentsMargins(20, 14, 16, 14)
    cab_textos = QVBoxLayout()
    cab_textos.setSpacing(1)
    titulo = QLabel("Administración")
    titulo.setObjectName("adminTitulo")
    subtitulo = QLabel(f"{nombre_pc}  ·  Versión {_version_txt}")
    subtitulo.setObjectName("adminSubtitulo")
    cab_textos.addWidget(titulo)
    cab_textos.addWidget(subtitulo)
    cab.addLayout(cab_textos, 1)
    abrir_buzon_btn.setText("💬  Buzón entre PCs")
    abrir_buzon_btn.setObjectName("adminBuzon")
    abrir_buzon_btn.setToolTip(
        "El chat entre la PC principal, los kioskos y Claude: para pasar comandos y capturas."
    )
    cab.addWidget(abrir_buzon_btn)

    menu = QListWidget()
    menu.setObjectName("adminMenu")
    menu.setFixedWidth(214)
    menu.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    paginas = QStackedWidget()

    def _grupo(texto: str) -> None:
        item = QListWidgetItem(texto)
        item.setFlags(Qt.ItemFlag.NoItemFlags)             # un letrero, no una opción
        item.setData(Qt.ItemDataRole.UserRole, -1)
        fuente = item.font()
        fuente.setPointSize(max(8, fuente.pointSize() - 2))
        fuente.setBold(True)
        item.setFont(fuente)
        item.setForeground(QColor("#a08c78"))
        menu.addItem(item)

    def _seccion(texto: str, *cajas: QWidget) -> None:
        item = QListWidgetItem(texto)
        item.setData(Qt.ItemDataRole.UserRole, paginas.addWidget(_make_tab(*cajas)))
        menu.addItem(item)

    _grupo("ESTA PC")
    _seccion("🔌   Conexión y versión", config_box, update_box)
    _seccion("🖨   Impresoras", routing_box, printer_box, label_box, escpos_box)
    _seccion("📹   Cámaras", _build_camaras_box(dialog))
    _seccion("🔍   Búsqueda", meili_box)
    _grupo("LA TIENDA")
    if anuncios_boxes:
        _seccion("📣   Anuncios", *anuncios_boxes)
    _seccion("🎃   Temporada", _build_temporada_box(dialog), _build_fechas_box(dialog))
    _grupo("POCO USADO")
    _seccion("🧰   Mantenimiento", conteo_box, _build_precios_box(dialog))
    # Medidor MAXIMODA (2026-12-16): «algo de prueba… en el menú de administrador».
    from pos_uniformes.ui.helpers.medidor_pc_helper import construir_caja as _caja_medidor

    _seccion("🧪   Pruebas", _caja_medidor(dialog))

    def _al_escoger(fila: int) -> None:
        item = menu.item(fila)
        indice = item.data(Qt.ItemDataRole.UserRole) if item is not None else -1
        if indice is not None and indice >= 0:
            paginas.setCurrentIndex(indice)

    menu.currentRowChanged.connect(_al_escoger)
    menu.setCurrentRow(1)                                  # la primera opción de verdad
    dialog.menu = menu                                     # para las pruebas
    dialog.paginas = paginas

    cuerpo = QHBoxLayout()
    cuerpo.setContentsMargins(0, 0, 0, 0)
    cuerpo.setSpacing(0)
    cuerpo.addWidget(menu)
    cuerpo.addWidget(paginas, 1)

    pie = QHBoxLayout()
    pie.setContentsMargins(12, 8, 12, 10)
    pie.addWidget(close_buttons)

    outer = QVBoxLayout()
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    outer.addWidget(cabecera)
    outer.addLayout(cuerpo, 1)
    outer.addLayout(pie)
    dialog.setLayout(outer)
    dialog.setStyleSheet(dialog.styleSheet() + _ESTILO_ADMIN)

    # Tamaño acotado a la pantalla; cada sección scrollea si hace falta.
    screen = dialog.screen() or QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        dialog.resize(
            min(avail.width(), max(940, int(avail.width() * 0.6))), int(avail.height() * 0.8)
        )
        dialog.setMaximumHeight(avail.height())

    dialog.exec()
