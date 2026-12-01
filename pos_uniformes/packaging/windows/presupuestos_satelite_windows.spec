# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_submodules


PROJECT_ROOT = Path(SPEC).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT.parent))

from pos_uniformes.utils.pyinstaller_data_helper import collect_tree_datas
from pos_uniformes.utils.app_metadata import satellite_windows_icon_path

VERSION = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip()
APP_NAME = f"PresupuestosSatelite-{VERSION}"
WINDOWS_ICON = satellite_windows_icon_path()

datas = []

# Incluir favoritos como seed para el primer arranque en Windows
_favorites_seed = PROJECT_ROOT / "data" / "favorites.json"
if _favorites_seed.exists():
    datas += [(str(_favorites_seed), "data")]

datas += collect_tree_datas(
    PROJECT_ROOT / "assets",
    "pos_uniformes/assets",
)
datas += collect_tree_datas(
    PROJECT_ROOT / "migrations",
    "pos_uniformes/migrations",
    include_python_files=True,
)
datas += [
    (str(PROJECT_ROOT / "alembic.ini"), "pos_uniformes"),
    (str(PROJECT_ROOT / "pos_uniformes.env.example"), "."),
    (str(PROJECT_ROOT / "VERSION"), "."),
    (str(PROJECT_ROOT / "scripts" / "setup_satelite.ps1"), "."),
]

# El mapa de escuelas (Leaflet): se abre en el navegador desde Conteos con el
# estado de los conteos calculado al momento (services/mapa_escuelas_service).
_mapa_escuelas = PROJECT_ROOT.parent / "mapas_escuelas" / "mapa_escuelas_san_felipe.html"
if _mapa_escuelas.exists():
    datas += [(str(_mapa_escuelas), "mapas_escuelas")]

# Traducción de Qt al español: sin este .qm los QMessageBox del exe salen
# con Yes/No/Cancel aunque en desarrollo se vean en español.
import PyQt6

_qt_translations = Path(PyQt6.__file__).parent / "Qt6" / "translations"
_qtbase_es = _qt_translations / "qtbase_es.qm"
if _qtbase_es.exists():
    datas += [(str(_qtbase_es), "PyQt6/Qt6/translations")]

hiddenimports = []
hiddenimports += collect_submodules("psycopg")
hiddenimports += collect_submodules("alembic")
hiddenimports += collect_submodules("meilisearch")
hiddenimports += [
    "pos_uniformes.ui.dialogs.satellite_admin_dialog",
    # Imports lazy (dentro de métodos) — mismo precedente que el admin dialog:
    "pos_uniformes.ui.dialogs.label_print_confirmation_dialog",
    "pos_uniformes.services.inventario.inventory_label_service",
    "pos_uniformes.services.mapa_escuelas_service",
    "pos_uniformes.ui.helpers.abrir_consultas",
    # Las consultas en una ventana del programa: el PDF con QtPdf (viene en
    # PyQt6, ~6 MB). El mapa y WhatsApp Web usan QtWebEngine (~150 MB), que
    # desde 2026-12-01 va en el kiosko a propósito (Daniel eligió WhatsApp
    # dentro del kiosko: una sola ventana, sin recargar, credencial pegada
    # sola). Sin él, abren en Edge modo ventana, una ventana por credencial.
    "pos_uniformes.ui.dialogs.visor_consulta_dialog",
    "pos_uniformes.ui.helpers.whatsapp_chat_helper",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "pos_uniformes.ui.dialogs.visor_escoces_dialog",
    "pos_uniformes.ui.helpers.avisos_bonitos",
    "PyQt6.QtPdf",
    "PyQt6.QtPdfWidgets",
    "pos_uniformes.ui.helpers.quick_sale_sports_uniform_helper",
    "pos_uniformes.services.negocio.label_printer_settings_cache_service",
    # Anuncios / cartelera (todos con imports lazy dentro de métodos):
    "pos_uniformes.ui.anuncio_overlay",
    "pos_uniformes.ui.helpers.anuncio_cartelera",
    "pos_uniformes.ui.helpers.anuncio_listener",
    "pos_uniformes.services.avisos.anuncio_service",
    "pos_uniformes.services.avisos.anuncio_local_cache_service",
    "pos_uniformes.services.avisos.anuncio_image_service",
    "pos_uniformes.services.kiosko.satellite_identity_service",
    "pos_uniformes.services.satelite_registry_service",
    # Cámaras del DVR (imports lazy + QtMultimedia, que PyInstaller no ve):
    "pos_uniformes.ui.dialogs.camera_wall_dialog",
    "pos_uniformes.ui.dialogs.camera_playback_dialog",
    # Caja con reactivo y nómina (imports lazy desde Libreta y calendario):
    "pos_uniformes.ui.dialogs.corte_caja_dialog",
    "pos_uniformes.ui.dialogs.historial_pagos_dialog",
    "pos_uniformes.ui.dialogs.historial_cortes_dialog",
    "pos_uniformes.services.cortes.historial_cortes_service",
    "pos_uniformes.services.alertas_service",
    "pos_uniformes.services.calendario.dia_calendario_service",
    "pos_uniformes.ui.dialogs.dia_calendario_dialog",
    "pos_uniformes.ui.dialogs.equipo_dialog",
    "pos_uniformes.services.equipo_service",
    "pos_uniformes.services.cajon.retiros_service",
    "pos_uniformes.services.horario_tienda_service",
    "pos_uniformes.services.cortes.corte_remoto_service",
    "pos_uniformes.services.cortes.corte_caja_service",
    "pos_uniformes.services.nomina.nomina_service",
    "pos_uniformes.services.pendientes_service",
    "pos_uniformes.services.camaras.dvr_settings_cache_service",
    # QR del folio de la venta en el ticket (2026-11-12): se dibuja al imprimir.
    "pos_uniformes.services.ventas.folio_venta_service",
    "pos_uniformes.ui.helpers.quick_sale_folio_helper",
    "pos_uniformes.ui.dialogs.venta_folio_dialog",
    "pos_uniformes.services.cambio_service",
    "pos_uniformes.ui.dialogs.cambio_dialog",
    "pos_uniformes.ui.widgets",
    "pos_uniformes.ui.widgets.nivel_empleada_tarjeta",
    "pos_uniformes.ui.helpers.libreta_empleada_grupos",
    "qrcode",
    "qrcode.image.pil",
    "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets",
    # pywin32: TODOS sus imports en el código son lazy (dentro de funciones),
    # así que PyInstaller no los detecta — sin esto el kiosko no imprime
    # etiquetas/tickets RAW ("falta pywin32").
    "win32print",
    "win32ui",
    "pywintypes",
]


a = Analysis(
    [str(PROJECT_ROOT / "presupuestos_satelite_main.py")],
    pathex=[str(PROJECT_ROOT.parent)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(WINDOWS_ICON) if WINDOWS_ICON is not None else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=APP_NAME,
)
