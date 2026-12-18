# POS Uniformes

Sistema de punto de venta de **MAXIMODA**, una tienda de uniformes escolares. Todo en español (código, docs, commits). En lo que ve la gente se dice MAXIMODA.

Son dos programas:
- **Oficina MAXIMODA** (`main.py`, nombre interno «POS Uniformes»): la oficina de Daniel, desde donde manda las actualizaciones a la PC principal.
- **Kiosko MAXIMODA** (`presupuestos_satelite_main.py`, nombre interno «Kiosko de Presupuestos»; en el código y los docs se le dice «satélite»): la pantalla de cara a la clienta en el piso.

Los nombres internos (`APP_INTERNAL_NAME` y `SATELLITE_INTERNAL_NAME` en `pos_uniformes/utils/app_metadata.py`) no se cambian: deciden la carpeta de datos de Qt y la sesión de WhatsApp.

## Ramas: dónde está el trabajo de verdad

- El tronco vivo es **`chore/reorganizacion-repo`**, y las ramas de trabajo salen de ahí (por ejemplo `feat/avisos-y-mapa`). **`main` se quedó en julio de 2026**: no partir de `main` ni confiar en sus docs.
- Cada rama tiene su propia carpeta de trabajo (`git worktree list`). No cambiar de rama en una carpeta que tiene trabajo sin commit.
- El repo en GitHub (`DMXFabian1/pos_uniformes`) es **público**: nunca commitear contraseñas, PINs, IPs con credenciales ni `pos_uniformes.env`.

## Qué hay en el repo

| Carpeta | Qué es |
|---|---|
| `pos_uniformes/` | POS principal: PyQt6 + SQLAlchemy 2 + PostgreSQL + Alembic. Incluye la API FastAPI (`api/`), el kiosko o satélite (`presupuestos_satelite_main.py`), la Libreta móvil estática servida en `/app` (`pwa/`), el conteo de afluencia por cámaras (`afluencia/`) y `reportes/`. |
| `pwa/` | App móvil React 18 + Vite + Tailwind para las vendedoras: Escanear, Catálogo, Contar (conteos de inventario sin papel, con la misma API que la Libreta), Presupuesto y Mis ventas. Docs en `pwa/README.md` y `pwa/docs/`. |
| `Gestor_de_Inventarios/` | App vieja (customtkinter + SQLite `data/productos.db`). Viven aquí las reglas de precios y las guías (`guias/`, única copia) y los generadores de tarifarios (`generadores/`, escriben en `tarifarios/` y `tarifarios_html/`). |
| `mapa_tienda/`, `mapas_escuelas/` | Mapas HTML y JS de la tienda y de las escuelas. |
| `_archivo/` | Lo que salió de la raíz en agosto de 2026. No se usa (ver su README). |
| `otros_proyectos/` | Proyectos ajenos al POS (`cien_mexicanos/`, `libro_mayor/`). Ignorar salvo que se pida. |

## Comandos

Python 3.12. Cada carpeta de trabajo usa su `pos_uniformes/.venv`. Si no existe, se puede usar el de otra carpeta, por ejemplo `../pos_uniformes-avisos-mapa/pos_uniformes/.venv/bin/python3`, que ya trae pytest y xdist.

```bash
# Pruebas: SIEMPRE desde pos_uniformes/ (pytest.ini vive ahí; desde la raíz falla
# la colección de test_pruebas_no_tocan_datos_reales.py por `from tests.conftest`)
cd pos_uniformes
"$PY" -m pytest tests/<dominio>/test_lo_que_toque.py -q   # mientras se trabaja
"$PY" -m pytest tests --fast -q                    # lo puro: ~1600 pruebas en ~11 s
"$PY" -m pytest tests -n 6 --dist load -q          # todo (ver aviso abajo)
# Smoke de arranque
"$PY" scripts/check_startup_health.py
# API + PWA (desde la raíz)
./dev.sh
```

**Suite completa:** corre desde `pos_uniformes/` (2026-12-06: unas 7970 pruebas). **Antes de integrar cualquier PR se corre completa en la Mac de Daniel**: es su regla del camino más seguro. Desde la raíz falla la colección de `test_pruebas_no_tocan_datos_reales.py`. El visor de PDF necesita `PyQt6.QtPdf`: desde PyQt6-WebEngine 6.140 viene aparte, en el paquete `PyQt6-Pdf` (`pip install PyQt6-Pdf`).

Las pruebas de Qt corren siempre en `QT_QPA_PLATFORM=offscreen` (lo pone `tests/conftest.py`). Un «Fatal Python error: Aborted» en una prueba de Qt que pasa sola suele ser una ventana de OTRA prueba que sigue viva: su `QTimer` dispara después y un mock que truena dentro de un slot tumba el proceso (así caía `test_satellite_splash`, por `test_satellite_db_resilience`, 2026-11-30). Detener los timers y quitar los mocks con `addCleanup`. Si `test_startup_smoke::test_database_preflight_passes` falla con "base desactualizada", es la base de prueba local que va atrás: `POS_UNIFORMES_DB_HOST=127.0.0.1 POS_UNIFORMES_DB_NAME=pos_uniformes_test "$PY" -m alembic upgrade head` desde `pos_uniformes/` (solo esa base; nunca la caja).

Si con `-n 6` fallan pruebas con `execnet DumpError: can't serialize` (subpruebas con Decimal o enums), es pytest 9.0.x: actualizar con `pip install -r requirements-dev.txt` (pide pytest 9.1 o más; 2026-12-18).

Para ahorrar tokens, mandar la salida a un archivo y mostrar solo el resumen y los nombres de las pruebas que fallan.
Migraciones: Alembic en `pos_uniformes/migrations/versions/`. Se corren con `python -m alembic upgrade head` desde `pos_uniformes/`.

## ⚠️ Base de datos de producción

- La caja (PostgreSQL de la PC de la tienda) es `server_db_host()` en `utils/config.py`. `main.py` **se conecta sola a producción** si la encuentra en la LAN y no hay `POS_UNIFORMES_DB_HOST` definido. Los generadores `*_db.py` de tarifarios también leen de ahí.
- **Nunca escribir en la caja ni correr migraciones contra ella sin confirmar antes con Daniel**, mostrando primero un dry-run o el resumen de cambios. Leer sí está permitido.
- En esta Mac, la configuración del proyecto apunta a la base **local** (que puede estar atrasada en migraciones). La conexión a la caja vive en `/Users/danielfabian/Documents/Playground 2/pos_uniformes/pos_uniformes.env`: pasarla con `--env-file` a los scripts de las skills, o con `set -a; . <ese env>; set +a` en la shell. No copiar sus valores a ningún archivo del repo.

## Reglas de arquitectura (de `pos_uniformes/docs/protocolo_cambios.md`)

- `ui/pos/main_window.py` es el coordinador y el archivo más delicado. **No agregarle lógica nueva**: va en `services/` (servicio puro y probado) o en un dialog, vista o helper propio, y `main_window.py` solo conecta. No leerlo completo: buscar el método y leer solo ese rango.
- `services/` y `tests/` están por carpetas de dominio (`services/fidelizacion/`, `tests/fidelizacion/`…; la lista en `pos_uniformes/docs/ARQUITECTURA.md`). Un servicio nuevo va en la carpeta de su dominio, y su prueba en la carpeta del mismo dominio en `tests/` (si no hay, en la raíz de `tests/`).
- Una regla de negocio nueva lleva su prueba.
- No mezclar refactor con comportamiento nuevo ni tocar dos dominios a la vez.

## Documentación: el vault de Obsidian manda

- La documentación viva está en el vault `~/Documents/Obsidian Vault/`, ordenado por áreas (2026-12-03): el POS vive en `1 Tienda/POS Uniformes/` (con `Gestor de Precios/`, `Mapa Tienda/` y `Arasaka/` al lado). La app del celular de las vendedoras (`pwa/`) tiene su nota `PWA de vendedoras`; sus notas de mayo de 2026 quedaron en `9 Archivo/`. La entrada es `Índice POS Uniformes.md`, y la nota de la sesión actual es `Sesión de Trabajo.md`. Las notas no llevan número desde el 2026-12-03 (la entrada es `Índice POS Uniformes.md`) y están en carpetas por tema: **buscarlas por nombre**, no por ruta; el mapa de rutas está en la nota `Cómo funciona la bóveda.md` de la raíz del vault.
- `pos_uniformes/docs/obsidian/` (una copia vieja con secretos) salió del repo el 2026-11-19 y está en `.gitignore`: **no volver a copiar notas del vault al repo**.
- El mapa vigente del código es `pos_uniformes/docs/ARQUITECTURA.md`: si un cambio lo vuelve falso, corregirlo en el mismo PR. Los docs viejos (arquitectura, diagrama de base, mapa de módulos, planes y checklists de marzo a julio) se movieron a `pos_uniformes/docs/_historico/` el 2026-11-30. Ante una contradicción, ganan el código y el vault.
- Las notas del vault usan wikilinks `[[Nota]]` y tienen nombres únicos. Para revisarlo, usar la skill `obsidian-notes`.

## Precios: la fuente de verdad es la caja

- Los precios válidos son los del PostgreSQL de la caja. `productos.db` y los documentos se ajustan a ella, nunca al revés.
- Regla de oro: **nunca bajar precios** (`precio_nuevo = MAX(actual, objetivo)`), salvo que Daniel lo pida explícitamente.
- En la caja, los cambios se aplican con `CatalogService.aplicar_cambio_masivo_precio`, que deja bitácora en `cambio_catalogo`.
- Usar la skill `cambio-precios-catalogo`.

## Commits

Prefijo de dominio en español y fecha cuando aplica: `precios: …`, `escuelas: …`, `docs: …`, `feat(satélite): …`, `fix(backup): …`, `chore: …`.

## Build Windows

La versión visible sale de `pos_uniformes/VERSION`. El build (`.github/workflows/windows-build.yml`) solo corre en pushes a `main` y `codex/etiquetas-windows`. El tronco vivo tiene su propio CI, `.github/workflows/pruebas-rapidas.yml`: corre `pytest --fast` en cada push y PR hacia `chore/reorganizacion-repo`, sin PyQt6 ni PostgreSQL. Si truena porque una prueba "rápida" necesita la base o Qt, hay que arreglar la clasificación en `tests/conftest.py`, no saltarse la prueba.
