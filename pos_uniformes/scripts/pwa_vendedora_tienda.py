"""Deja la PWA de las vendedoras (React, `pwa/`) en línea en la PC principal.

    python -m pos_uniformes.scripts.pwa_vendedora_tienda [--compilar] [--certificados]

Lo corre la actualización de la PC principal (pasos de `postactualizacion`),
así nadie tiene que abrir una terminal (Dany, 2026-12-05: «que se mantenga en
línea sin que tenga que hacer todo lo de la terminal»):

- **Compilar** (cada actualización, barato): si cambió algo de `pwa/` desde la
  última vez, `npm ci` + `npm run build` → `pwa/dist/`, que la API sirve en
  `/`. Si no hay Node, lo instala con winget (una vez).
- **Certificados** (una vez): con mkcert crea una autoridad de la tienda y un
  certificado para la IP de esta PC, en `data/certs_pwa/` (fuera del repo).
  El supervisor, al verlos, levanta la API también con HTTPS en 8443, y la
  API entrega la autoridad en `/certificado` para instalarla en cada iPhone.
  También abre el puerto 8443 en el firewall (solo para la red local).

Nunca truena: devuelve True/False y deja la salida en logs/ para revisarla.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

PUERTO_SEGURO = 8443
#: Lo que cambia la PWA compilada. node_modules y dist no cuentan.
_ARCHIVOS_RAIZ = ("package.json", "package-lock.json", "vite.config.js", "index.html",
                  "tailwind.config.js", "postcss.config.js")
_CARPETAS = ("src", "public")


# ─────────────────────────────────────────────────────────────── rutas
def raiz_repo() -> Path:
    return Path(__file__).resolve().parents[2]


def dir_pwa() -> Path:
    return raiz_repo() / "pwa"


def _base() -> Path:
    from pos_uniformes.utils.config import runtime_base_dir

    return runtime_base_dir()


def ruta_huella_compilada() -> Path:
    return _base() / "data" / "pwa_vendedora_compilada.txt"


def _log(nombre: str) -> Path:
    p = _base() / "logs" / nombre
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _correr(cmd: list[str], *, cwd: Path | None = None, timeout: float = 600,
            env: dict | None = None, log: Path | None = None) -> bool:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
    except Exception as exc:  # noqa: BLE001
        if log:
            log.write_text(f"{cmd}: {exc}", encoding="utf-8")
        return False
    if log:
        log.write_bytes(r.stdout + r.stderr)
    return r.returncode == 0


# ─────────────────────────────────────────────────────────────── puros
def huella_pwa(carpeta: Path) -> str:
    """sha1 del contenido de la PWA (rutas + bytes), en orden estable."""
    h = hashlib.sha1()
    archivos = [carpeta / n for n in _ARCHIVOS_RAIZ if (carpeta / n).is_file()]
    for sub in _CARPETAS:
        if (carpeta / sub).is_dir():
            archivos += [p for p in (carpeta / sub).rglob("*") if p.is_file()]
    for p in sorted(archivos, key=lambda x: x.relative_to(carpeta).as_posix()):
        h.update(p.relative_to(carpeta).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def necesita_compilar(*, huella: str, guardada: str, hay_dist: bool) -> bool:
    return not hay_dist or huella != guardada


def nombres_para_certificado(ips: list[str], extra: str | None = None) -> list[str]:
    """Para quién vale el certificado: las IP de la LAN de esta PC, el nombre
    de Tailscale y localhost. Sin repetidos y sin direcciones de enlace local."""
    nombres: list[str] = []
    for n in [*ips, extra or "", "pos-principal", "localhost", "127.0.0.1"]:
        n = (n or "").strip()
        if not n or n.startswith("169.254.") or n in nombres:
            continue
        nombres.append(n)
    return nombres


# ─────────────────────────────────────────────────────────────── mundo
def _ips_de_esta_pc() -> list[str]:
    try:
        return socket.gethostbyname_ex(socket.gethostname())[2]
    except Exception:  # noqa: BLE001
        return []


def _buscar(exe: str, *extra: Path) -> str | None:
    encontrado = shutil.which(exe)
    if encontrado:
        return encontrado
    for p in extra:
        if p.exists():
            return str(p)
    return None


def _winget(paquete: str, log: str) -> bool:
    return _correr(["winget", "install", "--id", paquete, "-e", "--silent",
                    "--accept-package-agreements", "--accept-source-agreements"],
                   timeout=900, log=_log(log))


def _npm() -> str | None:
    rutas = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs" / "npm.cmd"]
    return _buscar("npm.cmd" if sys.platform.startswith("win") else "npm", *rutas)


def _mkcert() -> str | None:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    # winget deja los portables en Links del usuario, o en Program Files si corrió como administrador.
    return _buscar("mkcert", local / "Microsoft" / "WinGet" / "Links" / "mkcert.exe",
                   pf / "WinGet" / "Links" / "mkcert.exe")


def compilar(*, forzar: bool = False) -> bool:
    """Compila `pwa/` si cambió. True si quedó al día (o no había nada que hacer)."""
    carpeta = dir_pwa()
    if not (carpeta / "package.json").exists():
        return True  # esta copia no trae la PWA
    huella = huella_pwa(carpeta)
    try:
        guardada = ruta_huella_compilada().read_text(encoding="utf-8").strip()
    except Exception:  # noqa: BLE001
        guardada = ""
    hay_dist = (carpeta / "dist" / "index.html").exists()
    if not forzar and not necesita_compilar(huella=huella, guardada=guardada, hay_dist=hay_dist):
        return True
    npm = _npm()
    if npm is None and sys.platform.startswith("win"):
        _winget("OpenJS.NodeJS.LTS", "pwa_instalar_node.log")
        npm = _npm()
    if npm is None:
        _log("pwa_compilar.log").write_text("No hay Node/npm en esta PC.", encoding="utf-8")
        return False
    if not _correr([npm, "ci", "--no-audit", "--no-fund"], cwd=carpeta, timeout=1200, log=_log("pwa_npm_ci.log")):
        return False
    if not _correr([npm, "run", "build"], cwd=carpeta, timeout=900, log=_log("pwa_compilar.log")):
        return False
    ruta_huella_compilada().parent.mkdir(parents=True, exist_ok=True)
    ruta_huella_compilada().write_text(huella, encoding="utf-8")
    if not hay_dist:
        # Primera vez: la API decide al arrancar si sirve la PWA en "/".
        from pos_uniformes.scripts import supervisor

        supervisor.pedir_reinicio()
    return True


def certificados() -> bool:
    """Crea (una vez) la autoridad de la tienda y el certificado de esta PC."""
    from pos_uniformes.api.pwa_vendedora import dir_certs
    from pos_uniformes.utils.config import server_db_host

    destino = dir_certs()
    if not all((destino / n).exists() for n in ("cert.pem", "key.pem", "rootCA.pem")):
        mkcert = _mkcert()
        if mkcert is None and sys.platform.startswith("win"):
            _winget("FiloSottile.mkcert", "pwa_instalar_mkcert.log")
            mkcert = _mkcert()
        if mkcert is None:
            _log("pwa_certificados.log").write_text("No hay mkcert en esta PC.", encoding="utf-8")
            return False
        ca = destino / "ca"
        ca.mkdir(parents=True, exist_ok=True)
        # CAROOT propio: la autoridad vive con los certificados, no en el perfil.
        env = {**os.environ, "CAROOT": str(ca)}
        host = server_db_host()
        extra = host if host and host not in {"localhost", "127.0.0.1"} else None
        nombres = nombres_para_certificado(_ips_de_esta_pc(), extra)
        if not _correr([mkcert, "-cert-file", str(destino / "cert.pem"), "-key-file", str(destino / "key.pem"), *nombres],
                       env=env, timeout=120, log=_log("pwa_certificados.log")):
            return False
        shutil.copyfile(ca / "rootCA.pem", destino / "rootCA.pem")
    if sys.platform.startswith("win"):
        regla = "POS PWA segura (HTTPS)"
        _correr(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 f"if (-not (Get-NetFirewallRule -DisplayName '{regla}' -ErrorAction SilentlyContinue)) "
                 f"{{ New-NetFirewallRule -DisplayName '{regla}' -Direction Inbound -Protocol TCP "
                 f"-LocalPort {PUERTO_SEGURO} -RemoteAddress LocalSubnet -Action Allow | Out-Null }}"],
                timeout=60, log=_log("pwa_firewall.log"))
    return True


def ruta_marca_instalada() -> Path:
    return _base() / "data" / "pwa_vendedora_instalada.txt"


def falta_instalar(*, hay_certs: bool, hay_dist: bool, marcada: bool) -> bool:
    """¿Hay que correr el instalador (con permisos de administrador)? (puro).

    La marca la deja el instalador al terminar bien: así corre UNA vez (también
    para relevar al supervisor viejo) y después solo si algo desapareció."""
    return not (hay_certs and hay_dist and marcada)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--falta" in argv:
        from pos_uniformes.api.pwa_vendedora import dir_certs

        falta = falta_instalar(
            hay_certs=(dir_certs() / "cert.pem").exists() and (dir_certs() / "key.pem").exists(),
            hay_dist=(dir_pwa() / "dist" / "index.html").exists(),
            marcada=ruta_marca_instalada().exists(),
        )
        return 1 if falta else 0
    if "--marcar" in argv:
        ruta_marca_instalada().parent.mkdir(parents=True, exist_ok=True)
        ruta_marca_instalada().write_text("ok", encoding="utf-8")
        return 0
    ok = True
    if "--certificados" in argv or not argv:
        ok = certificados() and ok
        print("Certificados:", "listos" if ok else "fallaron (ver logs/pwa_certificados.log)")
    if "--compilar" in argv or not argv:
        c = compilar(forzar="--forzar" in argv)
        print("PWA compilada:", "al día" if c else "falló (ver logs/pwa_compilar.log)")
        ok = ok and c
    if not ok:
        _mostrar_logs()
    return 0 if ok else 1


def _mostrar_logs() -> None:
    """Lo último de cada log de la PWA, para verlo en la ventana sin buscarlo."""
    for p in sorted((_base() / "logs").glob("pwa_*.log")):
        try:
            lineas = p.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-15:]
        except Exception:  # noqa: BLE001
            continue
        print(f"\n--- {p.name} ---")
        print("\n".join(lineas) or "(vacío)")


if __name__ == "__main__":
    sys.exit(main())
