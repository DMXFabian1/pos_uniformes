"""Medidor MAXIMODA: lo que de verdad mide (máquina, disco, red, base).

Corre igual en la PC principal (`scripts\\medir_pc.bat`, con el Python del
repo) y en un kiosko (`PresupuestosSatelite-….exe --medir`, porque ahí no hay
Python). La parte pura y el reporte viven en `medidor_pc_service.py`.

Reglas (Daniel, 2026-12-16; prioridad: que nada se trabe ni se caiga):
- **Solo lee.** La base se abre con `default_transaction_read_only=on`: si
  algo intentara escribir en la caja, el propio Postgres lo rechaza.
- **Nunca truena.** Cada medida atrapa su error y el reporte dice «NO SE PUDO».
- **No toca lo del programa.** Los archivos de prueba del disco van a una
  carpeta propia y se borran al final; el catálogo guardado solo se lee.
- **No es Qt.** Quien lo llama decide cómo mostrar el avance.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import platform
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pos_uniformes.services.diagnostico import medidor_pc_service as svc
from pos_uniformes.services.diagnostico.medidor_pc_service import Medida, cronometrar

logger = logging.getLogger(__name__)

Avance = Callable[[str], None]

#: Carpeta dentro de la carpeta compartida donde los kioskos dejan su reporte.
CARPETA_COMPARTIDA = "mediciones"


def _nada(_texto: str) -> None:
    pass


# ── La máquina ────────────────────────────────────────────────────────


def _procesador() -> str:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as clave:
                return str(winreg.QueryValueEx(clave, "ProcessorNameString")[0]).strip()
        if sys.platform == "darwin":
            salida = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=5
            )
            return salida.stdout.strip() or platform.machine()
        for linea in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if linea.startswith("model name"):
                return linea.split(":", 1)[1].strip()
    except Exception:  # noqa: BLE001
        logger.debug("No se leyó el procesador", exc_info=True)
    return platform.processor() or platform.machine()


def _memoria() -> str:
    try:
        if sys.platform == "win32":
            class _Estado(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            estado = _Estado()
            estado.dwLength = ctypes.sizeof(_Estado)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado))  # type: ignore[attr-defined]
            total = estado.ullTotalPhys / 2**30
            libre = estado.ullAvailPhys / 2**30
            return f"{total:.1f} GB ({libre:.1f} GB libres ahora, {estado.dwMemoryLoad}% en uso)"
        paginas = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        return f"{paginas / 2**30:.1f} GB"
    except Exception:  # noqa: BLE001
        logger.debug("No se leyó la memoria", exc_info=True)
        return ""


def _tipo_de_disco() -> str:
    """SSD o HDD (solo Windows, con PowerShell; si tarda o falla, vacío)."""
    if sys.platform != "win32":
        return ""
    try:
        salida = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-PhysicalDisk | ForEach-Object { \"$($_.MediaType) $($_.FriendlyName)\" }"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "; ".join(l.strip() for l in salida.stdout.splitlines() if l.strip())
    except Exception:  # noqa: BLE001
        logger.debug("No se leyó el tipo de disco", exc_info=True)
        return ""


def describir_maquina(carpeta: Path) -> dict:
    datos = {
        "nombre": socket.gethostname(),
        "sistema": f"{platform.system()} {platform.release()} ({platform.version()})",
        "procesador": _procesador(),
        "nucleos": str(os.cpu_count() or "?"),
        "memoria": _memoria(),
        "disco": _tipo_de_disco(),
        "python": platform.python_version(),
    }
    try:
        uso = shutil.disk_usage(carpeta)
        datos["espacio_libre"] = f"{uso.free / 2**30:.1f} GB de {uso.total / 2**30:.0f} GB"
    except Exception:  # noqa: BLE001
        logger.debug("No se leyó el espacio libre", exc_info=True)
    return datos


# ── Procesador: un trabajo fijo, igual en todas las PCs ───────────────

_PRENDAS = ["Playera Polo", "Pants Deportivo", "Falda Tableada", "Jumper", "Suéter Cuello V",
            "Camisa Blanca", "Short Deportivo", "Bata Médica", "Chamarra", "Calceta"]
_ESCUELAS = ["Benito Juárez", "Niños Héroes", "Sor Juana Inés", "Álvaro Obregón", "Lázaro Cárdenas"]


def _filas_de_prueba(n: int = 12_000) -> list[dict]:
    """Un catálogo inventado del tamaño del de la tienda (siempre el mismo)."""
    azar = random.Random(2026)
    return [
        {
            "sku": f"SKU{i:06d}",
            "nombre": f"{azar.choice(_PRENDAS)} {azar.choice(_ESCUELAS)}",
            "talla": str(azar.choice([4, 6, 8, 10, 12, 14, 16, "CH", "M", "G"])),
            "precio": round(azar.uniform(90, 650), 2),
            "existencia": azar.randint(0, 40),
        }
        for i in range(n)
    ]


def _normalizar(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c)).lower()


def trabajo_fijo(filas: list[dict]) -> int:
    """Lo mismo que hace el kiosko con el catálogo: normalizar, indexar,
    ordenar y guardar/leer en JSON. Siempre igual, para comparar PCs."""
    indice = {f["sku"]: f for f in filas}
    textos = [_normalizar(f"{f['nombre']} {f['talla']}") for f in filas]
    encontrados = sum(1 for t in textos if "deportivo" in t)
    ordenadas = sorted(filas, key=lambda f: (f["nombre"], f["talla"], f["precio"]))
    regreso = json.loads(json.dumps(ordenadas, ensure_ascii=False))
    return len(indice) + encontrados + len(regreso)


# ── Disco ─────────────────────────────────────────────────────────────


def medir_disco(carpeta: Path) -> list[Medida]:
    grande = Medida("disco_escribir_5mb", "Guardar 5 MB (como el catálogo)",
                    "escribir y asegurar en disco un archivo del tamaño del catálogo guardado",
                    con_semaforo=False)
    leer = Medida("disco_leer_5mb", "Leer esos 5 MB", "leerlos de vuelta", con_semaforo=False)
    chico = Medida("disco_escribir_chico", "Guardar un archivo chico (4 KB)",
                   "como la cola de la Libreta o un renglón del log, asegurado en disco")
    prueba = Path(tempfile.mkdtemp(prefix="medidor_", dir=carpeta))
    try:
        contenido = os.urandom(5 * 2**20)
        ruta = prueba / "grande.bin"

        def _escribir() -> None:
            with open(ruta, "wb") as f:
                f.write(contenido)
                f.flush()
                os.fsync(f.fileno())

        def _leer() -> None:
            hashlib.md5(ruta.read_bytes()).hexdigest()  # noqa: S324 — solo para obligar a leerlo

        cronometrar(grande, _escribir, 5)
        cronometrar(leer, _leer, 5)
        poquito = os.urandom(4096)
        contador = iter(range(10_000))

        def _chico() -> None:
            with open(prueba / f"c{next(contador)}.bin", "wb") as f:
                f.write(poquito)
                f.flush()
                os.fsync(f.fileno())

        cronometrar(chico, _chico, 100)
    finally:
        shutil.rmtree(prueba, ignore_errors=True)
    return [grande, leer, chico]


# ── Catálogo guardado en esta PC ──────────────────────────────────────


def rutas_del_catalogo_guardado() -> list[Path]:
    """Donde puede estar `catalog_cache.json`: la del programa que corre y la
    del kiosko instalado en esta PC (en la principal también hay uno)."""
    from pos_uniformes.services.catalogo import catalog_local_cache_service as cache

    rutas = [cache._cache_path()]  # noqa: SLF001 — solo para leerlo
    appdata = os.environ.get("APPDATA")
    if appdata:
        rutas.append(Path(appdata) / "PresupuestosSatelite" / "data" / "catalog_cache.json")
    vistas: list[Path] = []
    for r in rutas:
        if r not in vistas:
            vistas.append(r)
    return vistas


def _leer_catalogo(ruta: Path) -> list[dict] | None:
    """Igual que `load_catalog_cache`, pero de la ruta que se le diga."""
    payload = json.loads(ruta.read_text(encoding="utf-8"))
    filas = payload.get("rows") if isinstance(payload, dict) else None
    return filas if isinstance(filas, list) else None


def medir_catalogo_local() -> tuple[list[Medida], list[dict] | None, str]:
    existentes = [r for r in rutas_del_catalogo_guardado() if r.exists()]
    if not existentes:
        return [], None, "No hay catálogo guardado en esta PC (normal si aquí no se abre el kiosko)."
    ruta = existentes[0]
    filas: list[dict] | None = None

    def _cargar() -> None:
        nonlocal filas
        filas = _leer_catalogo(ruta)

    cargar = cronometrar(
        Medida("catalogo_cargar", "Abrir el catálogo guardado",
               "lo que hace el kiosko al arrancar sin esperar a la caja", con_semaforo=False),
        _cargar, 3,
    )
    cargar.nota = f"{ruta.stat().st_size / 2**20:.1f} MB"
    medidas = [cargar]
    if filas:
        filas_ok = filas

        def _indice() -> None:
            {str(f.get("sku", "")).strip().upper(): f for f in filas_ok if f.get("sku")}

        indice = cronometrar(
            Medida("catalogo_indice", "Armar el índice por SKU",
                   "cada vez que llega el catálogo nuevo (cada 5 min)"),
            _indice, 5,
        )
        indice.nota = f"{len(filas_ok):,} renglones"
        medidas.append(indice)
    return medidas, filas, str(ruta)


# ── Red y base de datos (solo lectura) ────────────────────────────────


def medir_red(host: str, puerto: int) -> Medida:
    medida = Medida("red_tcp", "Tocar la puerta de la caja (red)",
                    f"abrir y cerrar una conexión a {host}:{puerto}, sin entrar")

    def _tocar() -> None:
        with socket.create_connection((host, puerto), timeout=2):
            pass

    return cronometrar(medida, _tocar, 20)


def _engines():
    """Dos engines de SOLO LECTURA: uno que reusa conexiones (como el
    programa) y otro que abre una nueva cada vez (lo que cuesta reconectar)."""
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    from pos_uniformes.database.connection import build_connect_args
    from pos_uniformes.utils.config import settings

    args = build_connect_args(15_000, solo_lectura=True)
    reusa = create_engine(settings.database_url, future=True, pool_pre_ping=True, connect_args=args)
    nueva = create_engine(settings.database_url, future=True, poolclass=NullPool, connect_args=args)
    return reusa, nueva


def medir_base(avance: Avance = _nada) -> list[Medida]:
    from sqlalchemy import func, select, text
    from sqlalchemy.orm import Session

    from pos_uniformes.database.models import Cliente, Empleada, Monedero, Variante

    reusa, nueva = _engines()
    medidas: list[Medida] = []
    try:
        def _con_conexion_nueva() -> None:
            with nueva.connect() as c:
                c.execute(text("SELECT 1"))

        medidas.append(cronometrar(
            Medida("base_conectar", "Entrar a la caja (conexión nueva)",
                   "lo que tarda reconectar después de un corte o al arrancar"),
            _con_conexion_nueva, 10,
        ))

        def _sesion() -> Session:
            return Session(bind=reusa, autoflush=False, expire_on_commit=False)

        def _uno() -> None:
            with _sesion() as s:
                s.execute(text("SELECT 1"))

        medidas.append(cronometrar(
            Medida("base_ida_y_vuelta", "Ida y vuelta a la caja (ya conectado)",
                   "la consulta más chica posible: el piso de cualquier lectura"),
            _uno, 20,
        ))

        # Muestras para medir (fuera del cronómetro).
        with _sesion() as s:
            skus = list(s.scalars(select(Variante.sku).order_by(func.random()).limit(10)))
            gafetes = list(s.scalars(
                select(Empleada.codigo).where(Empleada.activo.is_(True)).limit(5)
            ))
            con_monedero = list(s.execute(
                select(Cliente.id, Cliente.codigo_cliente)
                .join(Monedero, Monedero.cliente_id == Cliente.id)
                .where(Cliente.activo.is_(True))
                .order_by(func.random()).limit(10)
            ))
            if len(con_monedero) < 5:
                con_monedero += list(s.execute(
                    select(Cliente.id, Cliente.codigo_cliente)
                    .where(Cliente.activo.is_(True)).order_by(func.random()).limit(10)
                ))

        avance("Leyendo gafetes y productos…")
        if gafetes:
            vueltas = iter(gafetes * 4)

            def _gafete() -> None:
                codigo = next(vueltas)
                with _sesion() as s:
                    s.scalar(select(Empleada).where(Empleada.codigo == codigo, Empleada.activo.is_(True)))

            medidas.append(cronometrar(
                Medida("venta_gafete", "Venta rápida: escanear el gafete",
                       "validar a la empleada en la puerta de la Venta rápida"),
                _gafete, len(gafetes) * 4,
            ))

        if skus:
            from pos_uniformes.services.kiosko.quote_kiosk_lookup_service import (
                load_quote_kiosk_lookup_snapshot,
            )

            vueltas_sku = iter(skus * 2)

            def _sku() -> None:
                with _sesion() as s:
                    load_quote_kiosk_lookup_snapshot(s, sku=next(vueltas_sku))

            medidas.append(cronometrar(
                Medida("venta_sku_en_caja", "Venta rápida: SKU que no está en el catálogo local",
                       "cuando el producto es nuevo y se busca directo en la caja"),
                _sku, len(skus) * 2,
            ))

        avance("Leyendo membresías…")
        if con_monedero:
            from pos_uniformes.services.fidelizacion import monedero_service as mon
            from pos_uniformes.services.ventas.sale_selected_client_service import (
                find_active_sale_client_by_code,
            )

            vueltas_cli = iter(con_monedero * 2)

            def _membresia() -> None:
                _id, codigo = next(vueltas_cli)
                with _sesion() as s:
                    cliente = find_active_sale_client_by_code(s, codigo)
                    if cliente is not None:
                        mon.resumen_cliente(s, cliente.id)
                        mon.tiene_telefono(s, cliente.id)

            medidas.append(cronometrar(
                Medida("membresia_leer", "Membresía: escanear el QR de la clienta",
                       "buscar a la clienta, leer su Monedero y si tiene teléfono"),
                _membresia, len(con_monedero) * 2,
            ))
        else:
            medidas.append(Medida("membresia_leer", "Membresía: escanear el QR de la clienta",
                                  "", error="No hay clientas activas para probar"))

        avance("Bajando el catálogo completo (como cada 5 minutos)…")
        from pos_uniformes.services.catalogo.catalog_snapshot_service import load_catalog_snapshot_rows

        renglones = 0

        def _catalogo() -> None:
            nonlocal renglones
            with _sesion() as s:
                renglones = len(load_catalog_snapshot_rows(s))

        catalogo = cronometrar(
            Medida("catalogo_bajar", "Bajar el catálogo completo de la caja",
                   "el refresco de cada 5 min (va en segundo plano, no traba si está bien hecho)",
                   con_semaforo=False),
            _catalogo, 3,
        )
        catalogo.nota = f"{renglones:,} renglones"
        medidas.append(catalogo)
    finally:
        reusa.dispose()
        nueva.dispose()
    return medidas


# ── Lo que ya anotó el kiosko ─────────────────────────────────────────


def carpetas_de_logs_del_kiosko() -> list[Path]:
    candidatas: list[Path] = []
    try:
        from pos_uniformes.utils.config import satellite_data_dir

        candidatas.append(satellite_data_dir() / "logs")
    except Exception:  # noqa: BLE001
        logger.debug("Sin carpeta de datos del kiosko", exc_info=True)
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidatas.append(Path(appdata) / "PresupuestosSatelite" / "logs")
    vistas: list[Path] = []
    for c in candidatas:
        if c.is_dir() and c not in vistas:
            vistas.append(c)
    return vistas


def leer_trabas() -> dict:
    carpetas = carpetas_de_logs_del_kiosko()
    if not carpetas:
        return {"encontrado": False}
    lineas: list[str] = []
    fallas: list[str] = []
    for carpeta in carpetas:
        # Del más viejo al más nuevo: kiosko.log.5 … kiosko.log
        for ruta in sorted(carpeta.glob("kiosko.log*"), key=lambda p: p.name, reverse=True):
            try:
                lineas += ruta.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                logger.debug("No se pudo leer %s", ruta, exc_info=True)
        ruta_fallas = carpeta / "kiosko_fallas.log"
        if ruta_fallas.exists():
            try:
                fallas += ruta_fallas.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                logger.debug("No se pudo leer %s", ruta_fallas, exc_info=True)
    datos = svc.resumir_log_kiosko(lineas, fallas).a_dict()
    datos["encontrado"] = bool(lineas or fallas)
    datos["carpetas"] = [str(c) for c in carpetas]
    return datos


# ── Todo junto ────────────────────────────────────────────────────────


def _version_programa() -> str:
    try:
        from pos_uniformes.utils.app_metadata import version_visible

        return version_visible()
    except Exception:  # noqa: BLE001
        logger.debug("No se leyó la versión del programa", exc_info=True)
        return "?"


def medir_todo(carpeta_trabajo: Path, *, modo: str, avance: Avance = _nada,
               con_base: bool = True) -> dict:
    """Corre todas las medidas y devuelve el reporte como dict."""
    from pos_uniformes.utils.config import settings

    inicio = time.monotonic()
    carpeta_trabajo.mkdir(parents=True, exist_ok=True)
    avance("Revisando la máquina…")
    maquina = describir_maquina(carpeta_trabajo)
    maquina["base"] = f"{settings.db_host}:{settings.db_port}/{settings.db_name}"
    secciones: list[dict] = []

    def _seccion(titulo: str, medidas: list[Medida], nota: str = "") -> None:
        secciones.append({"titulo": titulo, "nota": nota, "medidas": [m.a_dict() for m in medidas]})

    avance("Midiendo el procesador…")
    filas = _filas_de_prueba()
    cpu = cronometrar(
        Medida("cpu_trabajo_fijo", "Trabajo fijo con 12 000 productos inventados",
               "normalizar, indexar, ordenar y pasar a JSON; igual en todas las PCs",
               con_semaforo=False),
        lambda: trabajo_fijo(filas), 5,
    )
    _seccion("Procesador", [cpu], "el mismo trabajo en todas las PCs: sirve para comparar")

    avance("Midiendo el disco…")
    _seccion("Disco", medir_disco(carpeta_trabajo))

    avance("Abriendo el catálogo guardado…")
    medidas_cat, _filas, donde = medir_catalogo_local()
    _seccion("Catálogo guardado en esta PC", medidas_cat, donde)

    avance("Midiendo la red hasta la caja…")
    red = medir_red(settings.db_host, settings.db_port)
    _seccion("Red hasta la caja", [red])

    if con_base and red.tiempos_ms:
        avance("Midiendo lecturas en la caja (solo lectura)…")
        try:
            medidas_base = medir_base(avance)
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudo medir la base", exc_info=True)
            medidas_base = [Medida("base_conectar", "Entrar a la caja", "", error=str(exc)[:300])]
        _seccion("Caja (solo lectura)", medidas_base,
                 "todo por la red, como lo hace el programa; ninguna escritura")
    elif con_base:
        _seccion("Caja (solo lectura)", [], "no se midió: la caja no contestó en la red")

    avance("Leyendo lo que anotó el kiosko…")
    trabas = leer_trabas()
    try:
        carpeta_trabajo.rmdir()  # solo si quedó vacía (los de prueba ya se borraron)
    except OSError:
        pass

    return {
        "version_reporte": svc.VERSION_REPORTE,
        "modo": modo,
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "version_programa": _version_programa(),
        "maquina": maquina,
        "secciones": secciones,
        "trabas": trabas,
        "duracion_s": round(time.monotonic() - inicio, 1),
    }


def guardar_reporte(datos: dict, carpeta: Path) -> tuple[Path, Path]:
    """Escribe el .txt (para leer) y el .json (para comparar)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = datos["maquina"].get("nombre", "pc")
    sello = datetime.now().strftime("%Y-%m-%d_%H%M")
    base = carpeta / f"medicion_{nombre}_{sello}"
    txt = base.with_suffix(".txt")
    js = base.with_suffix(".json")
    txt.write_text(svc.armar_reporte_texto(datos), encoding="utf-8")
    js.write_text(json.dumps(datos, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return txt, js


def copiar_a_compartida(archivos: list[Path]) -> Path | None:
    """Kiosko: deja una copia en \\\\<principal>\\pos_updates\\mediciones para
    que la principal la junte. Si no se puede, no pasa nada."""
    try:
        from pos_uniformes.utils.config import server_db_host

        host = server_db_host()
        if not host or sys.platform != "win32":
            return None
        destino = Path(rf"\\{host}\pos_updates") / CARPETA_COMPARTIDA
        destino.mkdir(parents=True, exist_ok=True)
        for a in archivos:
            shutil.copy2(a, destino / a.name)
        return destino
    except Exception:  # noqa: BLE001
        logger.debug("No se pudo copiar la medición a la carpeta compartida", exc_info=True)
        return None


def juntar_de_kioskos(origen: Path, destino: Path) -> list[Path]:
    """Principal: trae a `reportes/mediciones` lo que dejaron los kioskos."""
    traidos: list[Path] = []
    if not origen.is_dir():
        return traidos
    destino.mkdir(parents=True, exist_ok=True)
    for a in sorted(origen.glob("medicion_*")):
        if a.suffix in {".txt", ".json"} and not (destino / a.name).exists():
            shutil.copy2(a, destino / a.name)
            traidos.append(destino / a.name)
    return traidos
