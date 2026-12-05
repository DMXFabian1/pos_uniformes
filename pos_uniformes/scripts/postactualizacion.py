"""Lo que hay que dejar en su lugar DESPUÉS de cada actualización, solo.

    python -m pos_uniformes.scripts.postactualizacion [--forzar]

Lo llaman `abrir_pos.bat` y `actualizar_pc_principal.bat` al final. Aquí vive
todo lo que no es código: tareas de Windows, servicios que hay que reiniciar
con el código nuevo, limpiezas de cosas viejas. Así Daniel nunca tiene que
correr un instalador a mano cuando cambiamos la infraestructura.

Reglas de la casa:
- **Idempotente**: correrlo dos veces no hace daño (`schtasks /Create /F`).
- **Barato**: si `INFRA_VERSION` no cambió desde la última vez, no toca nada
  (salvo `--forzar`); el reinicio de servicios sí va siempre.
- **Nunca truena**: si algo falla, lo anota en `logs/postactualizacion.log` y
  la actualización sigue. El POS abre igual.
- Fuera de Windows no hace nada (la Mac de desarrollo no tiene schtasks).

**Para agregar un paso nuevo**: si es una tarea de Windows, métela en
`tareas_esperadas()`; si es algo que se retira, en `TAREAS_OBSOLETAS`. Sube
`INFRA_VERSION` y listo: entra sola en la siguiente actualización.

**Pasos únicos** (`--pasos-unicos`, solo desde `actualizar_pc_principal.bat`):
cosas que se hacen UNA vez en la PC principal y que antes había que correr a
mano — una migración de datos, un instalador. Van en `PASOS_UNICOS`; cada uno
queda anotado en `data/pasos_unicos.txt` cuando sale bien, y si falla se
reintenta en la siguiente actualización (queda en el log por qué).
"""

from __future__ import annotations

import logging
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pos_uniformes.services.respaldos.respaldo_estado_service import HORA_RESPALDO

#: Después del respaldo, para que el respaldo se lleve la base de antes.
HORA_MONEDEROS = "13:15"

# Súbela cuando cambien las tareas de abajo: es lo que dispara el trabajo.
#   1 = vigías cada 5 min (2026-09-09)
#   2 = supervisor único oculto + diarias por correr_oculto.vbs (2026-09-10)
#   3 = "POS Snapshot Casa" también oculta: se creaba directo con
#       programar_snapshot_casa.bat y abría la ventana negra cada 15 min;
#       la limpieza de la v2 no la conocía y la dejó viva (2026-09-12)
#   4 = "POS Asistencia": la lista de quién vino, a las 11:00 (2026-09-12)
#   5 = "POS Afluencia" (el contador de personas) también oculta; su instalador
#       la creaba con consola visible "que había que dejar abierta" (2026-09-13)
#   7 = "POS Respaldo" diaria a las 20:30. No existía ninguna tarea de respaldo:
#       el runner estaba escrito y nadie lo disparaba (2026-10-01)
#   8 = "POS Monederos" diaria a las 21:00: vencimientos del monedero de
#       clientes y cashback que no se acreditó (2026-11-08)
#   9 = "POS Respaldo" a las 13:00 y "POS Monederos" a las 13:15. A las 20:30
#       y 21:00 la PC ya estaba apagada (se apaga entre 16:24 y 18:08): el
#       respaldo automático no corrió ni una vez en semanas (2026-11-09)
INFRA_VERSION = 9

# Tareas que ya no van (las crearon versiones anteriores).
TAREAS_OBSOLETAS = (
    "POS Telegram bot",
    "POS Telegram vigia",
    "POS PWA servidor",
    "POS PWA vigia",
)

# Tarea diaria a hora fija que Daniel pudo haber elegido: si existe, respetamos
# su hora y no ponemos las dos automáticas.
TAREA_RESUMEN_FIJO = "POS Resumen diario"


@dataclass(frozen=True)
class Tarea:
    """Una tarea de Windows, siempre oculta (via correr_oculto.vbs)."""

    nombre: str
    schedule: tuple[str, ...]      # p.ej. ("/SC", "ONLOGON")
    script: str                    # .bat dentro de scripts/
    args: tuple[str, ...] = field(default_factory=tuple)

    def comando(self, scripts_dir: Path) -> list[str]:
        vbs = scripts_dir / "correr_oculto.vbs"
        partes = ["wscript.exe", f'"{vbs}"', self.script, *self.args]
        return ["schtasks", "/Create", "/F", "/TN", self.nombre, *self.schedule, "/TR", " ".join(partes)]


#: La actualización de noche. Es OPCIONAL y viene apagada: se enciende desde el
#: celular con «/actualizar noche» (2026-11-06). A las 19:30: ya cerró la tienda
#: y se hizo el corte (18:50). (El respaldo ya no corre de noche: es a las 13:00.)
TAREA_ACTUALIZAR = Tarea("POS Actualizar", ("/SC", "DAILY", "/ST", "19:30"), "actualizar_desatendida.bat")


def tareas_esperadas(*, hay_telegram: bool, resumen_a_hora_fija: bool, snapshot_casa: bool = False, afluencia: bool = False, corte: bool = False, actualizar_de_noche: bool = False) -> list[Tarea]:
    """Las tareas que deben existir en esta PC (puro, testeable).

    `snapshot_casa`: la copia de la Libreta a la PC de la casa cada 15 min
    (PWA). Solo se conserva si ya existía: es opcional y la programó Daniel.
    Pase lo que pase, va OCULTA — la versión directa era la ventana negra.
    """
    tareas = [
        Tarea("POS Supervisor", ("/SC", "ONLOGON"), "supervisor.bat"),
        Tarea("POS Supervisor check", ("/SC", "MINUTE", "/MO", "30"), "supervisor.bat"),
        # El respaldo (2026-10-01): run_scheduled_backup.py estaba escrito desde
        # siempre y NADA lo corría — no había tarea ni instalador. Va aquí, con
        # el supervisor, porque no depende de que Telegram o el corte existan:
        # es lo último que debería faltar en una PC con la base.
        # A media jornada (2026-11-09): a las 20:30 la PC ya estaba apagada.
        Tarea("POS Respaldo", ("/SC", "DAILY", "/ST", HORA_RESPALDO), "respaldo_diario.bat", ("--callado",)),
        # Monedero de clientes (2026-11-08): asienta lo vencido y repone
        # cashback faltante. Idempotente; después del respaldo.
        Tarea("POS Monederos", ("/SC", "DAILY", "/ST", HORA_MONEDEROS), "vencer_monederos.bat"),
    ]
    if actualizar_de_noche:
        # Solo se conserva si Daniel ya la encendió: nunca se crea sola.
        tareas.append(TAREA_ACTUALIZAR)
    if snapshot_casa:
        tareas.append(Tarea("POS Snapshot Casa", ("/SC", "MINUTE", "/MO", "15"), "enviar_snapshot_casa.bat"))
    if afluencia:
        # El .bat vive en afluencia\, no en scripts\: correr_oculto.vbs arma la
        # ruta relativa a scripts\, por eso el "..\afluencia\".
        tareas.append(Tarea("POS Afluencia", ("/SC", "ONLOGON"), "..\\afluencia\\contador_afluencia.bat"))
    if corte:
        # El corte propuesto (2026-09-14: en la PC de Daniel estaban creadas
        # con el .bat directo, y eran LA ventana negra). Mismas horas que
        # instalar_corte_propuesto.bat; se recrean ocultas.
        tareas.append(Tarea("POS Corte 1630", ("/SC", "DAILY", "/ST", "16:30"), "corte_automatico.bat"))
        tareas.append(Tarea("POS Corte 1730", ("/SC", "DAILY", "/ST", "17:30"), "corte_automatico.bat"))
        tareas.append(Tarea("POS Corte recordatorio 1650", ("/SC", "DAILY", "/ST", "16:50"), "corte_automatico.bat", ("--recordar",)))
        tareas.append(Tarea("POS Corte recordatorio 1750", ("/SC", "DAILY", "/ST", "17:50"), "corte_automatico.bat", ("--recordar",)))
        # Último eslabón (2026-10-01): si no contestó y ya cerró, el corte se
        # hace solo. En el kiosko el botón del corte solo sale con el gafete de
        # Daniel, así que sin esto un día suyo fuera es un día sin corte.
        tareas.append(Tarea("POS Corte final", ("/SC", "DAILY", "/ST", "18:50"), "corte_automatico.bat", ("--cerrar",)))
    if hay_telegram and not resumen_a_hora_fija:
        # El resumen sale 15 min antes de cerrar; el script decide cuál toca.
        tareas.append(Tarea("POS Resumen 1645", ("/SC", "DAILY", "/ST", "16:45"), "resumen_diario_telegram.bat", ("--si-toca",)))
        tareas.append(Tarea("POS Resumen 1745", ("/SC", "DAILY", "/ST", "17:45"), "resumen_diario_telegram.bat", ("--si-toca",)))
    if hay_telegram:
        tareas.append(Tarea("POS Pendientes", ("/SC", "DAILY", "/ST", "13:30"), "resumen_diario_telegram.bat", ("--pendientes",)))
        # Dos horas después de abrir: ya hubo tiempo de que cada quien
        # hiciera su primer movimiento, que es de donde sale la presencia.
        tareas.append(Tarea("POS Asistencia", ("/SC", "DAILY", "/ST", "11:00"), "resumen_diario_telegram.bat", ("--asistencia",)))
    return tareas


# ─────────────────────────────────────────────────────────── infraestructura
def _base() -> Path:
    from pos_uniformes.utils.config import satellite_data_dir

    return satellite_data_dir()


def scripts_dir() -> Path:
    return Path(__file__).resolve().parent


def ruta_version() -> Path:
    return _base() / "data" / "infra_version.txt"


def version_aplicada() -> int:
    try:
        return int(ruta_version().read_text(encoding="utf-8").strip())
    except Exception:  # noqa: BLE001 — nunca aplicada, archivo raro, etc.
        return 0


def marcar_aplicada(version: int = INFRA_VERSION) -> None:
    p = ruta_version()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(version), encoding="utf-8")


def _correr(cmd: list[str], timeout: float = 30.0, cwd: Path | None = None, guardar_en: Path | None = None) -> bool:
    """`guardar_en`: dónde dejar lo que imprimió (para que Daniel lo pueda leer)."""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=cwd, stdin=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001
        return False
    if guardar_en is not None:
        try:
            guardar_en.parent.mkdir(parents=True, exist_ok=True)
            guardar_en.write_bytes(r.stdout + r.stderr)
        except Exception:  # noqa: BLE001
            pass
    return r.returncode == 0


def existe_tarea(nombre: str) -> bool:
    return _correr(["schtasks", "/Query", "/TN", nombre], timeout=15)


def borrar_tarea(nombre: str) -> bool:
    return _correr(["schtasks", "/Delete", "/F", "/TN", nombre], timeout=15)


def crear_tarea(t: Tarea) -> bool:
    return _correr(t.comando(scripts_dir()))


def hay_telegram() -> bool:
    try:
        from pos_uniformes.services.telegram import telegram_service

        return bool(telegram_service.token_configurado() and telegram_service.chat_id_configurado())
    except Exception:  # noqa: BLE001
        return False


def huella_del_codigo() -> str:
    """Con qué código corren bot y PWA: VERSION más el commit, si git contesta."""
    partes = []
    try:
        partes.append((_raiz_repo() / "pos_uniformes" / "VERSION").read_text(encoding="utf-8").strip())
    except Exception:  # noqa: BLE001
        pass
    try:
        salida = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(_raiz_repo()),
            capture_output=True, text=True, timeout=10,
        )
        if salida.returncode == 0:
            partes.append(salida.stdout.strip())
    except Exception:  # noqa: BLE001
        pass
    return "+".join(partes)


def ruta_huella_reiniciada() -> Path:
    return _base() / "data" / "servicios_reiniciados_con.txt"


def reiniciar_servicios(*, solo_si_cambio: bool = False) -> bool:
    """Bot y PWA toman el código nuevo; si el supervisor no corre, se levanta.

    Con `solo_si_cambio`, el reinicio solo se pide si el código es distinto
    del que ya corrían. Antes se pedía SIEMPRE y abrir_pos.bat corre esto en
    cada apertura: cada vez que Daniel abría el POS se mataba el bot a media
    vuelta, Telegram reenviaba lo último y el vigilante volvía a avisar
    (2026-10-10). Devuelve True si se pidió el reinicio."""
    from pos_uniformes.scripts import supervisor

    huella = huella_del_codigo()
    pedido = True
    if solo_si_cambio:
        try:
            anterior = ruta_huella_reiniciada().read_text(encoding="utf-8").strip()
        except Exception:  # noqa: BLE001
            anterior = ""
        pedido = not huella or huella != anterior
    if pedido:
        supervisor.pedir_reinicio()
        try:
            ruta_huella_reiniciada().parent.mkdir(parents=True, exist_ok=True)
            ruta_huella_reiniciada().write_text(huella, encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    if not sys.platform.startswith("win"):
        return pedido
    vbs = scripts_dir() / "correr_oculto.vbs"
    try:
        subprocess.Popen(
            ["wscript.exe", str(vbs), "supervisor.bat"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except Exception:  # noqa: BLE001 — el mutex evita duplicados; si falla, la tarea lo levanta
        pass
    return pedido


# ───────────────────────────────────────────────────────────── pasos únicos
def _raiz_repo() -> Path:
    """La carpeta que contiene `pos_uniformes/` (desde ahí corre `python -m`)."""
    return scripts_dir().parent.parent


def _powershell(script: str, timeout: float = 60.0) -> bool:
    return _correr(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=timeout)


def paso_meilisearch_oculto() -> bool:
    """La tarea MeilisearchPOS arrancaba `meilisearch.exe` con sesión Interactive:
    esa era la ventana negra al prender la PC. Se cambia a S4U (sin ventana)
    y se relanza. Si la tarea no existe en esta PC, no hay nada que hacer."""
    if not existe_tarea("MeilisearchPOS"):
        return True
    return _powershell(
        "$t = Get-ScheduledTask -TaskName MeilisearchPOS -ErrorAction Stop; "
        "if ($t.Principal.LogonType -eq 'S4U') { exit 0 }; "
        "$u = $t.Principal.UserId; if (-not $u) { $u = $env:USERNAME }; "
        "$p = New-ScheduledTaskPrincipal -UserId $u -LogonType S4U -RunLevel Highest; "
        "Set-ScheduledTask -TaskName MeilisearchPOS -Principal $p | Out-Null; "
        "Stop-Process -Name meilisearch -Force -ErrorAction SilentlyContinue; "
        "Start-ScheduledTask -TaskName MeilisearchPOS",
    )


def paso_descontar_ventas_pasadas() -> bool:
    """Las ventas de la Libreta anteriores a que la venta descontara sola
    (2026-09-14) se restan del stock. El script salta lo ya descontado."""
    salida = _base() / "logs" / "descontar_ventas_pasadas.log"
    return _correr(
        [sys.executable, "-m", "pos_uniformes.scripts.descontar_ventas_pasadas", "--aplicar"],
        timeout=600, cwd=_raiz_repo(), guardar_en=salida,
    )


def paso_instalar_afluencia() -> bool:
    """El contador de personas: entorno propio, modelo, tarea oculta. El
    instalador es idempotente; se le quita el teclado para que su `pause`
    no detenga la actualización. Al final abre la ventana para dibujar las
    líneas (eso sí lo hace Daniel, con el ratón)."""
    afl = scripts_dir().parent / "afluencia"
    instalador = afl / "instalar_afluencia.bat"
    if not instalador.exists():
        return True
    if not _correr(["cmd", "/c", str(instalador)], timeout=1800, cwd=afl):
        return False
    try:
        subprocess.Popen(
            ["cmd", "/c", "start", "Lineas de afluencia", str(afl / "dibujar_lineas.bat")],
            cwd=afl, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
    except Exception:  # noqa: BLE001 — se puede abrir después con dibujar_lineas.bat
        pass
    return True


def paso_pwa_certificados() -> bool:
    from pos_uniformes.scripts import pwa_vendedora_tienda

    return pwa_vendedora_tienda.certificados()


def paso_pwa_compilar() -> bool:
    from pos_uniformes.scripts import pwa_vendedora_tienda

    return pwa_vendedora_tienda.compilar()


@dataclass(frozen=True)
class PasoUnico:
    nombre: str
    que_hace: str
    correr: Callable[[], bool]
    # True = corre en CADA actualización (es idempotente y barato); no se anota.
    cada_vez: bool = False


PASOS_UNICOS: tuple[PasoUnico, ...] = (
    PasoUnico("meilisearch_s4u", "Meilisearch arranca sin ventana negra", paso_meilisearch_oculto),
    # Cada vez: un kiosko que aún no se actualizó sigue vendiendo sin descontar
    # hasta que se reinicia; la siguiente actualización barre lo que dejó.
    PasoUnico("descontar_ventas_pasadas", "stock: descontadas las ventas de la Libreta que no habían descontado", paso_descontar_ventas_pasadas, cada_vez=True),
    PasoUnico("instalar_afluencia", "contador de personas instalado (afluencia)", paso_instalar_afluencia),
    # PWA de las vendedoras en línea sin terminal (2026-12-05): certificados
    # HTTPS una vez; compilar en cada actualización (no hace nada si pwa/ no cambió).
    PasoUnico("pwa_vendedora_https", "PWA de vendedoras: certificado HTTPS de la tienda", paso_pwa_certificados),
    PasoUnico("pwa_vendedora_compilar", "PWA de vendedoras compilada (pwa/dist)", paso_pwa_compilar, cada_vez=True),
)


def ruta_pasos() -> Path:
    return _base() / "data" / "pasos_unicos.txt"


def pasos_hechos() -> set[str]:
    try:
        return {l.strip() for l in ruta_pasos().read_text(encoding="utf-8").splitlines() if l.strip()}
    except Exception:  # noqa: BLE001
        return set()


def marcar_paso(nombre: str) -> None:
    p = ruta_pasos()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(nombre + "\n")


def pasos_pendientes(hechos: set[str]) -> list[PasoUnico]:
    return [p for p in PASOS_UNICOS if p.cada_vez or p.nombre not in hechos]


def correr_pasos_unicos() -> list[str]:
    """Corre lo que falte, en orden; cada paso se anota solo si salió bien."""
    if not sys.platform.startswith("win"):
        return []
    hechos: list[str] = []
    for paso in pasos_pendientes(pasos_hechos()):
        try:
            ok = paso.correr()
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            if not paso.cada_vez:
                marcar_paso(paso.nombre)
            hechos.append(f"hecho: {paso.que_hace}")
        else:
            hechos.append(f"PENDIENTE (se reintenta al actualizar): {paso.que_hace} [{paso.nombre}]")
    return hechos


def aplicar(*, forzar: bool = False) -> list[str]:
    """Deja la infraestructura al día. Devuelve qué hizo (para log/tests)."""
    hechos: list[str] = []
    if not sys.platform.startswith("win"):
        return ["fuera de Windows: nada que hacer"]
    if forzar or version_aplicada() < INFRA_VERSION:
        for nombre in TAREAS_OBSOLETAS:
            if existe_tarea(nombre) and borrar_tarea(nombre):
                hechos.append(f"quitada la tarea vieja: {nombre}")
        fijo = existe_tarea(TAREA_RESUMEN_FIJO)
        # El snapshot a la casa solo se conserva si Daniel ya lo tenía; se
        # recrea con /F por encima de la versión visible (misma /TN).
        snapshot = existe_tarea("POS Snapshot Casa")
        # El contador de personas solo si está instalado en esta PC (tiene su venv).
        afluencia = existe_tarea("POS Afluencia") or (scripts_dir().parent / "afluencia" / ".venv").exists()
        # El corte propuesto solo si Daniel ya lo tenía instalado (cualquiera de sus tareas).
        corte = existe_tarea("POS Corte 1630") or existe_tarea("POS Corte 1730")
        de_noche = existe_tarea(TAREA_ACTUALIZAR.nombre)
        for t in tareas_esperadas(hay_telegram=hay_telegram(), resumen_a_hora_fija=fijo, snapshot_casa=snapshot, afluencia=afluencia, corte=corte, actualizar_de_noche=de_noche):
            hechos.append(f"tarea al dia: {t.nombre}" if crear_tarea(t) else f"NO se pudo crear: {t.nombre}")
        marcar_aplicada()
        hechos.append(f"infraestructura en la version {INFRA_VERSION}")
    else:
        hechos.append(f"infraestructura ya en la version {INFRA_VERSION}")
    # Cada vez (es barato y no hace nada si ya está bien): el acceso del
    # Escritorio se llama «Oficina MAXIMODA» y lleva su icono.
    if not acceso_oficina():
        hechos.append("no se pudo revisar el acceso del Escritorio (Oficina MAXIMODA)")
    hechos.extend(limpiar_registro_satelites())
    return hechos


def acceso_oficina() -> bool:
    """Deja el acceso del Escritorio como «Oficina MAXIMODA», con su icono, y
    retira el viejo «POS Uniformes» si abría este repo. Solo donde ya había
    acceso: no crea uno en una PC que nunca lo tuvo. (Dany, 2026-12-02: esta
    PC «ahora pasó a ser mi oficina»; los íconos salían en blanco.)
    También deja «Kiosko MAXIMODA» si falta, para abrir el kiosko en esta misma
    PC (Dany, 2026-12-02: «no me crea el acceso directo de satélite en la pc
    principal»)."""
    ps1 = scripts_dir() / "crear_accesos_principal.ps1"
    if not ps1.exists():
        return True
    return _correr(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-File", str(ps1), "-SoloSiExiste"], timeout=30.0)


def limpiar_registro_satelites() -> list[str]:
    """Quita del registro las pantallas que llevan un mes sin aparecer.

    Va en CADA actualización, no solo al subir de versión: el registro se
    ensucia con el uso (una Mac donde se probó el kiosko una tarde, un equipo
    retirado), no con las versiones.

    Es seguro porque el registro **se cura solo**: una pantalla viva se vuelve a
    registrar en su siguiente latido, al minuto. Si la base no contesta, no pasa
    nada — se intenta la próxima vez.
    """
    try:
        from pos_uniformes.database.connection import get_session
        from pos_uniformes.services import satelite_registry_service as rsvc

        with get_session() as session:
            quitadas = rsvc.retirar_viejos(session)
            session.commit()
    except Exception as exc:  # noqa: BLE001 — la limpieza nunca detiene la actualización
        return [f"Aviso: no se pudo limpiar el registro de pantallas ({exc})."]
    if not quitadas:
        return []
    return [f"pantallas retiradas del registro (un mes sin aparecer): {', '.join(quitadas)}"]


def _log() -> logging.Logger:
    from logging.handlers import RotatingFileHandler

    ruta = _base() / "logs" / "postactualizacion.log"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(ruta, maxBytes=500_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%d/%m %H:%M:%S"))
    log = logging.getLogger("postactualizacion")
    log.setLevel(logging.INFO)
    log.addHandler(h)
    return log


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        log = _log()
    except Exception:  # noqa: BLE001
        log = logging.getLogger("postactualizacion")
    try:
        hechos = aplicar(forzar="--forzar" in argv)
    except Exception as exc:  # noqa: BLE001 — jamás detener la actualización
        log.exception("Postactualizacion")
        print(f"Aviso: no se pudo dejar todo al dia ({exc}). El POS abre igual.")
        return 0
    if "--pasos-unicos" in argv:
        try:
            hechos += correr_pasos_unicos()
        except Exception as exc:  # noqa: BLE001
            log.exception("Pasos unicos")
            hechos.append(f"Aviso: los pasos unicos no se pudieron correr ({exc}).")
    for h in hechos:
        log.info(h)
        print(f"  {h}")
    try:
        if reiniciar_servicios(solo_si_cambio="--forzar" not in argv):
            print("  bot y PWA se reinician con el codigo nuevo")
        else:
            print("  bot y PWA siguen: el codigo no cambio")
    except Exception:  # noqa: BLE001
        log.exception("Reinicio de servicios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
