"""Configuracion de entorno para la aplicacion local."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import sys


def _to_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def runtime_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def _appdata_config_dir() -> Path | None:
    """Carpeta de config persistente en AppData (solo cuando corre como bundle)."""
    if not getattr(sys, "frozen", False):
        return None
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "PresupuestosSatelite"


def satellite_data_dir() -> Path:
    """Carpeta de datos del satélite (cache, etc.).

    Bundle  → %APPDATA%\\PresupuestosSatelite\\  (todo contenido en AppData)
    Dev/Mac → junto al código fuente (comportamiento anterior)
    """
    appdata_dir = _appdata_config_dir()
    if appdata_dir is not None:
        return appdata_dir
    return runtime_base_dir()


def _parse_env_file(path: Path, overrides: dict[str, str]) -> None:
    """Lee un archivo .env y agrega sus valores a overrides (sin sobreescribir)."""
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        normalized_key = key.strip()
        if not normalized_key:
            continue
        overrides.setdefault(normalized_key, value.strip().strip('"').strip("'"))


def load_runtime_env_overrides(base_dir: Path | None = None) -> dict[str, str]:
    # Orden de búsqueda: AppData primero (persiste entre updates), luego carpeta del exe
    search_dirs: list[Path] = []
    appdata_dir = _appdata_config_dir()
    if appdata_dir is not None:
        search_dirs.append(appdata_dir)
    search_dirs.append((base_dir or runtime_base_dir()).resolve())

    overrides: dict[str, str] = {}
    for search_dir in search_dirs:
        for candidate_name in ("pos_uniformes.env", ".env"):
            candidate = search_dir / candidate_name
            if candidate.exists():
                _parse_env_file(candidate, overrides)
                break  # primer archivo encontrado en este directorio gana
    return overrides


def _to_timeout_ms(value: str, default: int = 30_000) -> int:
    """Milisegundos no negativos; valores inválidos caen al default."""
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return parsed if parsed >= 0 else default


def _to_horas(value: str, default: int = 8) -> int:
    """Horas positivas; valores inválidos caen al default."""
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _to_puerto(value: str, default: int = 8000) -> int:
    try:
        puerto = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return puerto if 0 < puerto < 65536 else default


def server_db_host(default: str | None = None) -> str | None:
    """IP del servidor (PC principal) leida del .env — nunca se codifica en el codigo.

    Busca `POS_UNIFORMES_SERVER_HOST` y, si no existe, cae a
    `POS_UNIFORMES_DB_HOST`. Devuelve `default` (None) cuando no hay ninguna
    configurada, para que quien llame decida que hacer en vez de asumir una IP.
    """
    file_overrides = load_runtime_env_overrides()
    for name in ("POS_UNIFORMES_SERVER_HOST", "POS_UNIFORMES_DB_HOST"):
        raw_value = os.getenv(name, file_overrides.get(name))
        if raw_value and raw_value.strip():
            return raw_value.strip()
    return default


def server_db_port(default: int = 5432) -> int:
    """Puerto del servidor, leido del .env igual que `server_db_host`."""
    file_overrides = load_runtime_env_overrides()
    raw_value = os.getenv("POS_UNIFORMES_DB_PORT", file_overrides.get("POS_UNIFORMES_DB_PORT"))
    try:
        return int(str(raw_value).strip())
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    db_echo: bool
    auto_create_schema: bool
    backup_external_dir: str | None
    # Llave de las sesiones de la API (POS_API_SECRET_KEY). Vacía = la resuelve
    # utils/llave_api.py: la guardada en data/api_secret.key o una nueva.
    # Nunca usar este campo directo para firmar: ver llave_api.llave_sesiones().
    api_secret_key: str = ""
    api_token_expire_hours: int = 8
    # Dónde escucha la API móvil al arrancarla con api_server.py (o ./dev.sh):
    # POS_API_HOST / POS_API_PORT. En la tienda NSSM llama a uvicorn directo.
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    # Techo por query en el servidor (ms). Sin esto, una query colgada congela
    # la UI hasta que los TCP keepalives maten la conexión (~60s). 30s deja
    # margen a queries legítimamente lentas (historial amplio, snapshot de
    # catálogo por Wi-Fi degradado). 0 = sin límite.
    db_statement_timeout_ms: int = 30_000

    @property
    def database_url(self) -> str:
        # Override completo de la URL (p.ej. el servidor PWA de la casa lee
        # un snapshot SQLite: POS_UNIFORMES_DB_URL=sqlite:///C:/pos_movil/snapshot.sqlite)
        override = os.getenv("POS_UNIFORMES_DB_URL", "").strip()
        if override:
            return override
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @classmethod
    def from_env(cls) -> "Settings":
        file_overrides = load_runtime_env_overrides()

        def env_value(name: str, default: str) -> str:
            return os.getenv(name, file_overrides.get(name, default))

        def optional_env_value(name: str) -> str | None:
            raw_value = os.getenv(name, file_overrides.get(name))
            if raw_value is None:
                return None
            normalized_value = raw_value.strip()
            return normalized_value or None

        return cls(
            db_host=env_value("POS_UNIFORMES_DB_HOST", "localhost"),
            db_port=int(env_value("POS_UNIFORMES_DB_PORT", "5432")),
            db_name=env_value("POS_UNIFORMES_DB_NAME", "pos_uniformes"),
            db_user=env_value("POS_UNIFORMES_DB_USER", "postgres"),
            db_password=env_value("POS_UNIFORMES_DB_PASSWORD", "postgres"),
            db_echo=_to_bool(os.getenv("POS_UNIFORMES_DB_ECHO", str(file_overrides.get("POS_UNIFORMES_DB_ECHO") or "")), default=False),
            auto_create_schema=_to_bool(
                os.getenv(
                    "POS_UNIFORMES_AUTO_CREATE_SCHEMA",
                    str(file_overrides.get("POS_UNIFORMES_AUTO_CREATE_SCHEMA") or ""),
                ),
                default=False,
            ),
            backup_external_dir=optional_env_value("POS_UNIFORMES_BACKUP_EXTERNAL_DIR"),
            db_statement_timeout_ms=_to_timeout_ms(
                env_value("POS_UNIFORMES_DB_STATEMENT_TIMEOUT_MS", "30000")
            ),
            api_secret_key=(env_value("POS_API_SECRET_KEY", "") or "").strip(),
            api_token_expire_hours=_to_horas(env_value("POS_API_TOKEN_EXPIRE_HOURS", "8")),
            api_host=(env_value("POS_API_HOST", "0.0.0.0") or "").strip() or "0.0.0.0",
            api_port=_to_puerto(env_value("POS_API_PORT", "8000")),
        )


settings = Settings.from_env()


@lru_cache(maxsize=1)
def modo_pwa() -> str | None:
    """POS_PWA_MODO=casa|tienda (entorno o pos_uniformes.env). None si no está
    o no es válido: entonces el modo se deduce como siempre (SQLite = casa).
    Se lee una vez por proceso (las pruebas limpian con modo_pwa.cache_clear())."""
    raw = os.getenv("POS_PWA_MODO", load_runtime_env_overrides().get("POS_PWA_MODO", ""))
    valor = (raw or "").strip().lower()
    return valor if valor in {"casa", "tienda"} else None


def python_sin_consola() -> str:
    """El Python con el que arrancar servicios de fondo SIN ventana.

    En Windows 11 con Windows Terminal como terminal por defecto, un
    `python.exe` lanzado con CREATE_NO_WINDOW igual aparece como pestaña
    (2026-09-14: el bot y la PWA salían como "dos ventanas rebeldes"). Con
    `pythonw.exe` no hay consola que mostrar. Fuera de Windows, o si no
    existe, se usa el mismo Python de siempre."""
    import os
    import sys

    exe = str(sys.executable)
    if sys.platform.startswith("win") and exe.lower().endswith("python.exe"):
        pythonw = exe[: -len("python.exe")] + "pythonw.exe"
        if os.path.exists(pythonw):
            return pythonw
    return exe

