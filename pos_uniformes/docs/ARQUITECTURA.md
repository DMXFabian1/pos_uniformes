# Arquitectura del POS

> Revisado contra el código el 2026-11-30 (rama `chore/reorganizacion-repo`).
> Este es el mapa corto del repo. El detalle de cada flujo vive en el vault de
> Obsidian (`1 Tienda/POS Uniformes/Índice POS Uniformes.md`). Si algo de aquí contradice
> al código, gana el código: corrige este archivo en el mismo PR.

## Qué es

Un punto de venta de escritorio para una tienda de uniformes escolares. Varias
PCs comparten **un solo PostgreSQL**, el de la PC principal (la «caja»).
Alrededor de esa base viven seis programas:

| Programa | Arranca en | Corre en | Para qué |
|---|---|---|---|
| POS principal | `main.py` | PC principal | Caja, catálogo, inventario, cortes, historial, configuración |
| Kiosko o satélite | `presupuestos_satelite_main.py` | PCs de mostrador | Presupuestos, venta rápida y consulta de catálogo. Sigue abriendo sin la PC principal, con un caché local |
| API móvil | `api_server.py` → `api/main.py` | PC principal | FastAPI para el celular. También sirve la Libreta móvil (`pwa/`) en `/app` y, si está compilada, la PWA React de vendedoras (`../pwa/dist`) en `/` (`api/pwa_vendedora.py`). El supervisor la corre en `:8000` y, con los certificados de `data/certs_pwa/`, también con HTTPS en `:8443` |
| Bot de Telegram | `scripts/telegram_bot.py` | PC principal | Órdenes desde el celular del dueño (corte, estado, avisos). Lo levanta `telegram_bot_vigia.py` |
| Afluencia | `afluencia/contador_afluencia.py` | PC con el DVR | Cuenta entradas por hora con las cámaras (tabla `afluencia_hora`) |
| Tareas programadas | `scripts/*.bat` / `*.py` | PC principal | Corte automático, respaldos, resumen diario y actualizaciones |

## Capas

```
ui/ (PyQt6)        api/routers/ (FastAPI)       scripts/ (tareas y bot)
      \                    |                          /
       \___________________|_________________________/
                           |
                      services/     ← reglas de negocio, probadas
                           |
             database/ (SQLAlchemy 2)  +  migrations/ (Alembic)
                           |
                PostgreSQL de la PC principal
```

La regla es que las flechas solo bajan: la interfaz y la API llaman a servicios,
y los servicios hablan con la base. Desde 2026-11-30 **ningún archivo de
`services/` ni de `api/` importa de `ui/` ni de Qt**:

- La lógica pura vive en `services/`: el texto del corte
  (`corte_ticket_texto_service.py`), los renglones del ticket (`ticket_texto.py`),
  la playera deportiva (`playera_deportiva_service.py`), las filas del catálogo
  (`catalog_snapshot_service.py`) y el HTML de la etiqueta de bodega
  (`bodega_label_service.py`).
- Lo que dibuja o imprime con Qt vive en `ui/helpers/`: la imagen del ticket
  (`ticket_imagen_helper.py` y `ticket_adornos_helper.py`) y el PDF de la
  etiqueta de bodega (`bodega_label_print_helper.py`).
- Los helpers viejos de `ui/helpers/` siguen exponiendo los mismos nombres, así
  que la interfaz no cambió.

Queda pendiente que muchos archivos de `ui/` abren sesiones de base por su
cuenta.

Código nuevo: `tests/test_capas_sin_ui.py` falla si un archivo de `services/` o
`api/` importa de `ui/` o de Qt.

## Carpetas de `pos_uniformes/`

| Carpeta | Qué hay |
|---|---|
| `database/` | `connection.py` (engine y sesiones), `models.py` (todos los modelos), `preflight.py` (revisa la conexión y que el esquema esté en la última migración antes de abrir). Desde 2026-12-02 las tablas en desuso no se borran: pasan al esquema `archivo` de la base, que el programa no lee (ahí están la Caja antigua `sesion_caja`/`movimiento_caja` y la importación del Gestor de marzo `importacion_catalogo`, `importacion_catalogo_incidencia` y `producto_asset`; `importacion_catalogo_fila` sigue en `public` porque se lee su `producto_fallback`) |
| `migrations/versions/` | Migraciones Alembic. `migrations/env.py` toma la URL de `utils/config.py`, no de `alembic.ini` |
| `services/` | La lógica: unos 40 módulos sueltos que no forman grupo (`resumen_*`, `alertas_service`, `sonidos_service`…) y 29 subpaquetes por dominio, uno por renglón en [«`services/` por carpeta»](#services-por-carpeta), abajo |
| `ui/` | `pos/`: `main_window.py` (coordinador del POS), `main_window_configuracion.py` (la pestaña Configuración del POS: `ConfiguracionDelPOSMixin`, que `MainWindow` hereda; mismos métodos y mismo `self`. Una prueba que parchee `get_session` para un método de Configuración parchea este módulo), `main_window_inventario.py` (la pestaña Inventario del POS: `InventarioDelPOSMixin`, igual que Configuración; ahí viven también `INVENTORY_PAGE_SIZE` y `_normalize_filter_value`), `main_window_catalogo.py` (la pestaña Catálogo del POS: `CatalogoDelPOSMixin`, igual que Configuración; `_catalogo_oculto` se queda en `main_window.py`), `main_window_historial.py` (la pestaña Historial del POS: `HistorialDelPOSMixin`, igual que Configuración), `main_window_analisis.py` (la pestaña Análisis del POS: `AnalisisDelPOSMixin`, igual que Configuración), `kiosko/`: `quote_satellite_window.py` (el kiosko), `quote_satellite_libreta.py` (la Libreta del kiosko: `LibretaDelKioskoMixin`, que la ventana hereda; mismos métodos y mismo `self`. Una prueba que parchee `get_session` para un método de la Libreta parchea este módulo), `quote_satellite_carrito.py` (el carrito del kiosko: `CarritoDelKioskoMixin`, igual que la Libreta; los textos, cuentas y estilos del recuadro «Piezas agregadas» y su ventana viven en `ui/helpers/piezas_agregadas_helper.py`), `quote_satellite_presupuestos.py` (presupuestos guardados, sin conexión y tarifario: `PresupuestosGuardadosMixin`), `quote_satellite_guiado.py` (el flujo guiado escuela → prenda → talla: `FlujoGuiadoMixin`), `quote_satellite_busqueda.py` (la búsqueda, la demanda no atendida y Meilisearch: `BusquedaDelKioskoMixin`), `quote_satellite_catalogo.py` (el catálogo con sus filtros y paginación: `CatalogoDelKioskoMixin`), `quote_satellite_avisos.py` (los avisos: cartelera, listener y acuse: `AvisosDelKioskoMixin`), `quote_satellite_consulta.py` (la consulta por SKU: `ConsultaSkuDelKioskoMixin`), `quote_satellite_etiquetas.py` (ofrecer, armar e imprimir etiquetas: `EtiquetasDelKioskoMixin`), `quote_satellite_conteos.py` (la página de Conteos: gafete, hoja, captura, comparación y mapa: `ConteosDelKioskoMixin`), `barra_sin_conexion.py` (la barra amarilla de «Sin conexión con la PC principal» y su botón «Reconectar», que lanza al momento el chequeo del watchdog; desde 2026-12-03), `refresco_a_mano.py` (los tres botones «Refrescar»: dicen «Actualizando…» y luego «✓ Al día» o «Sin conexión»; el catálogo baja por el mismo hilo de fondo del watchdog y la pantalla no se traba; desde 2026-12-03); el cursor fijo en el campo de escribir de Consultar y Venta rápida lo lleva `ui/helpers/foco_de_escaneo.py` (desde 2026-12-06), y en `ui/` mismo: `views/` (pestañas), `dialogs/`, `helpers/` y `styles/` |
| `api/` | `main.py`, `routers/` (auth, catalog, clients, movil, quotes, sales, search, bodega y conteos móviles…), `schemas/`, `services/` y `dependencies.py` |
| `pwa/` | La Libreta móvil: HTML y JS estáticos que sirve la API |
| `utils/` | Configuración (`config.py`), etiquetas, QR, escritura atómica de archivos y el excepthook de la GUI |
| `scripts/` | Respaldos, actualizaciones, corte automático, bot, generadores de tarifarios, builds de Windows y el smoke `check_startup_health.py`. Los arreglos de una sola vez y las limpiezas de catálogo viven en `scripts/herramientas/` (se corren con `python -m pos_uniformes.scripts.herramientas.<nombre>`) |
| `tests/` | Unas 590 pruebas en 29 carpetas por dominio (`kiosko/`, `inventario/`, `nomina/`, `telegram/`…). En la raíz quedan las guardias de todo el programa (`test_capas_sin_ui`, `test_errores_con_rastro`…) y las pruebas de piezas sueltas. Ver «Pruebas» abajo |
| `docs/` | Esta carpeta. Lo viejo está en `docs/_historico/` |

### `services/` por carpeta

Casi todas se armaron el 2026-12-01, al ordenar `services/` por dominio (sin cambiar nombres de archivo). Lo que llegó después dice su fecha. Sus pruebas van en la carpeta del mismo dominio en `tests/` cuando existe (`tests/fidelizacion/`, `tests/telegram/`…; los conteos en `tests/conteo/`); si no, en la raíz de `tests/`.

| Carpeta | Qué hay |
|---|---|
| `acceso/` | Contraseñas, usuarios y roles y el PIN del dueño: `auth_service`, `user_service` y `pin_dueno_service` |
| `analitica/` | Los 5 `analytics_*` y los 2 `analitica_*` |
| `apartados/` | `apartado_service` y los 3 `layaway_*`. Desde 2026-12-02, el flujo de apartados del kiosko: `apartado_libreta_service` da su ficha formal a cada apartado y abono de la Libreta, `apartado_plazo_service` el plazo de 1 a 3 meses en junio-julio, `apartado_kiosko_service` buscar, abonar, entregar, ver los vencidos y cancelar (con PIN del dueño, regresa las piezas) y `apartado_viejos_service` propone qué abonos sueltos son de cada apartado de antes (`scripts/apartados_viejos.py`, solo lectura salvo `--aplicar --confirmo`). La pantalla: `ui/dialogs/apartado_dialog.py`, `apartado_buscar_dialog.py` y `ui/helpers/quick_sale_apartado_helper.py` |
| `avisos/` | Los 3 `anuncio_*` y la cola de acuses `acuse_local_queue`. Desde 2026-12-05, `vitrina_temporadas_service` (las imágenes de temporada de la vitrina; ver `telegram/`) |
| `beneficios/` | El motor central de beneficios: cálculo puro (`motor`, `reparto`, `contrato`, `motivos`, `fotografia`) |
| `buzon/` | El buzón entre las PCs: `buzon_service` y `buzon_ejecutar_service` |
| `cajon/` | `entradas_service` y `retiros_service`: dinero que entra o sale del cajón sin ser venta ni pago a empleada |
| `calendario/` | Temporadas, el detalle de cada día y los recordatorios: `temporada_service`, `dia_calendario_service` y `recordatorio_service` |
| `camaras/` | El conteo de personas: `afluencia_service`, `camaras_revision_service` y `dvr_settings_cache_service` |
| `catalogo/` | Los 6 `catalog_*` y `catalogo_valores_service` |
| `clientes/` | Identidad de clientes, con `client_service`, `customer_card_service` y `scanned_client_flow_service` |
| `compras/` | `compra_service` y `supplier_service` |
| `configuracion/` | Los 9 `settings_*`: las acciones de la pestaña Configuración |
| `cortes/` | Los 4 `corte_*` y `historial_cortes_service` |
| `deportivo/` | El uniforme deportivo: los 2 `sports_uniform_*` y `playera_deportiva_service` |
| `diagnostico/` | El Medidor MAXIMODA (desde 2026-12-16): `medidor_pc_service` (cronometrar, semáforo, leer las trabas de `kiosko.log`, el reporte) y `medidor_pc_runner` (mide máquina, disco, red y lecturas de Venta rápida y membresía con la base de SOLO LECTURA). Se corre con `scripts/medir_pc.bat` en la principal y con `PresupuestosSatelite-….exe --medir` (o `scripts/medir_kiosko.bat`, publicado en `pos_updates`) en un kiosko, o desde el menú de administración del kiosko → «🧪 Pruebas» (`ui/helpers/medidor_pc_helper.py`, que abre otro proceso con `--medir` para no trabar la venta) |
| `empleadas/` | Los 5 `employee_*` |
| `escuelas/` | Los 4 `school_*` y los 2 `escuela_*` |
| `fidelizacion/` | Programas y membresías, con `monedero_service`. Desde 2026-12-02: `monedero_revision_service` (la revisión diaria del libro) e `identificacion_cliente_service` (si el cliente de cada venta se identificó por QR o por búsqueda). Desde 2026-12-04: `ligar_venta_service`, que liga desde la oficina una venta cobrada sin cliente y le abona su Monedero; su pestaña «Ligar venta» está en `ui/dialogs/ligar_venta_tab.py` y el botón «⭐ Ligar clienta» de la Libreta del kiosko en `ui/helpers/libreta_ligar_clienta_helper.py`. Al ligar, `aviso_monedero_ligado` arma el WhatsApp para la clienta y, al abrirse, lo anota en el Centro de WhatsApp con la clave `monedero_abono:<movimiento>` |
| `inventario/` | `inventario_*`, `inventory_*`, `conteo_*` y `bodega_*` (las pruebas de conteos están en `tests/conteo/`) |
| `kiosko/` | `quote_*` y `satellite_*`. Desde 2026-12-16, `actualizacion_sola_service`: el kiosko abierto revisa cada 2 min si la PC principal publicó una versión (con «/actualizar si» o al abrir la Oficina) y se reinicia solo con el lanzador cuando está libre (sin venta a medias, sin diálogos y 2 min sin tocarlo), una vez por versión, y avisa por Telegram cuando quedó. Ya no le muestra la ventana «Actualización disponible» a la clienta |
| `libreta/` | Los 6 `libreta_*`, `ranking_libreta_service` y `exportacion_libreta_service` |
| `negocio/` | Los 3 `business_*` y la configuración de impresoras: `escpos_settings_cache`, `label_printer_settings_cache` y `print_routing_cache` |
| `nomina/` | Nómina, asistencia, descansos, vacaciones, préstamos, calendario de empleadas, ausencias, incentivos, compras a cuenta de las empleadas (`compra_a_cuenta_service`) y el pago del dueño (`pago_dueno_service`) |
| `prenda/` | Alta, corrección y datos de una prenda: `alta_prenda`, `nueva_prenda`, `corregir_prenda` y `datos_prenda` |
| `respaldos/` | Respaldo y restauración de PostgreSQL, su estado y la copia de la tienda en casa: `backup_service`, `respaldo_estado`, `pedir_copia`, `frescura_copia` y `db_sync` |
| `telegram/` | El bot y sus avisos, los 22 `telegram_*`. Desde 2026-12-31, `telegram_foto_corte_service` manda la foto del ticket después de un corte pedido por el bot; la dibuja `scripts/ticket_a_png.py` en su propio proceso, porque usa Qt y el bot no lo carga. Desde 2026-12-02, `telegram_precio_especial_service` le avisa al dueño cuando se pone el precio especial en la venta rápida del kiosko, que ya no pide su PIN. Desde 2026-12-05, `telegram_vitrina_service` maneja `/vitrina` (antes `/cartel`), la publicidad del kiosko para las clientas: `anuncio.tipo = "vitrina"`, con fechas `visible_desde`/`expira_en`, `cada_anio` para las imágenes de temporada, `relleno` para la que sale entre temporadas (se cargan de una vez con `scripts/vitrina_temporadas.py` y `services/avisos/vitrina_temporadas_service.py`) y su propia lista, aparte de `/avisos` |
| `trabajos/` | La cola de trabajos del satélite: `trabajos_service`, `trabajo_dispatcher` y `trabajo_queue_view_service` |
| `ventas/` | `sale_*`, `venta_service`, `folio_venta_service`, `ticket_texto`, `ticket_print_settings_cache_service` y `descuento_qr_*` |
| `whatsapp/` | Desde 2026-12-04, el Centro de WhatsApp de la Oficina: `centro_whatsapp_service` decide avisos de servicio y promociones con las reglas para no molestar (1 cada 14 días y máximo 2 en 30 días por clienta) y guarda lo enviado en `whatsapp_mensaje` y las bajas en `cliente.whatsapp_baja_en`. La ventana es `ui/dialogs/centro_whatsapp_dialog.py`, y la API `api/routers/whatsapp.py` (`/api/v1/whatsapp`, solo VEND-1) es por donde lo maneja Arasaka sin escribir en la base |

Al agregar un servicio a una carpeta, se suma aquí en su renglón, con fecha si es nuevo. Una carpeta nueva lleva renglón nuevo, en orden alfabético.

## Piezas que conviene conocer

- **A qué base se conecta** (`utils/config.py`): manda `POS_UNIFORMES_DB_HOST`.
  Si no está definida, `main.py` busca la PC principal en la LAN
  (`server_db_host()`) y **se conecta a producción**.
- **Arranque**: excepthook global a `data/pos_errors.log`, log rotativo
  `data/logs/pos.log` (`utils/log_rotativo.py`), luego
  `assert_database_ready()`, luego el login y `MainWindow`. El kiosko hace lo
  mismo, pero si la base no contesta abre con el caché local
  (`services/catalogo/catalog_local_cache_service.py`).
- **Impresión centralizada**: las estaciones encolan trabajos en la tabla
  `trabajo`. Solo la PC con impresoras los imprime (`services/trabajos/trabajo_dispatcher.py`
  y `ui/helpers/trabajo_print_handlers.py`), con LISTEN/NOTIFY en el canal
  `trabajo_nuevo`. Detalle en [arquitectura_impresion.md](arquitectura_impresion.md).
  El servidor de impresión anota en `logs/servidor_impresion.log`, que rota a
  1 MB × 5 como `kiosko.log` (`utils/log_servidor_impresion.py`, 2026-12-16).
- **El ↻ del POS principal** (`MainWindow.refresh_all`) corre después de casi
  cada acción. Lo que nadie ve no se rehace ahí: queda pendiente
  (`ui/helpers/refresco_pendiente.py`) y se rehace la primera vez que algo lo
  lee. Desde 2026-12-01 así va el catálogo oculto: antes de leerlo, sus lectores
  llaman `_asegura_catalogo()`.
  Inventario (sus listas de ~5,000 tallas, su ficha y su tabla) también queda
  pendiente si no está a la vista; se rehace al abrir la pestaña
  (`_al_cambiar_de_pestana`) o cuando algo refresca su tabla directo.
- **Reglas de los conteos** (desde 2026-12-03): todas en
  `services/inventario/conteo_reglas.py`, archivo puro sin Qt ni base: vigencia
  (90 días por omisión y `requiere_conteo`), los 7 y 14 días de los avisos, el
  semáforo, qué es un básico, las piezas que no se cuentan y el gafete del
  dueño. Los módulos de antes ofrecen los mismos nombres tomándolos de ahí, y
  `tests/conteo/test_conteo_reglas.py` no deja que nadie vuelva a escribir su
  propio número.
- **La sección Conteos lee una sola vez** (desde 2026-12-03): su refresco va
  en un hilo y trae ahí también lo vencido; `conteo_mapa_service.todo` arma el
  mapa con una sola lectura (`_leer`, 11 consultas sin importar cuántas
  escuelas) y la misma sirve para «lo que toca». El mapa la recibe con
  `ConteoMapaWidget.poner_datos`.
- **Contar desde la PWA** (desde 2026-12-03): la app React de `pwa/` trae la
  pestaña «Contar» (`pwa/src/screens/conteos/`), que usa la misma API que la
  Libreta (`api/routers/conteos_movil.py`) sin cambiarla: una prenda a la vez,
  − y + por talla, autoguardado y borrador en el teléfono, y un modo escáner
  opcional que suma 1 por etiqueta (busca el SKU con `/api/v1/catalog/sku`).
- **«Contar ›» pregunta papel o pantalla** (desde 2026-12-03): cada renglón de
  «Te toca contar» trae un solo botón que abre `ui/dialogs/conteo_como_dialog.py`
  («¿Cómo vas a contar?»). Papel va a `_conteos_imprimir_hoja(destino=…)`;
  pantalla, a `_conteos_contar_en_pantalla`, que abre la jornada y entra a
  capturar. A la empleada le sale primero lo suyo a medias y abajo «Contar otra
  cosa…»; el dueño conserva su barra de dos botones.
- **Avisos en vivo**: anuncios entre PCs por el canal `anuncio`
  (`ui/helpers/anuncio_listener.py`).
- **Búsqueda**: Meilisearch, que arranca solo (`services/meilisearch_service.py`).
  Si no contesta, la búsqueda sigue con la base o el caché.
- **Precios**: la fuente de verdad es la base de la caja. Las reglas y guías por
  familia están solo en
  [`Gestor_de_Inventarios/guias/`](../../Gestor_de_Inventarios/guias/README.md).

- **Errores y logs**: cada programa escribe su log (POS en `data/logs/pos.log`,
  kiosko en `logs/kiosko.log`, bot en el suyo). Los `except` que ignoran un
  error a propósito dejan `logger.debug(..., exc_info=True)`: para verlos, se
  arranca con `POS_UNIFORMES_LOG_NIVEL=DEBUG`. `tests/test_errores_con_rastro.py`
  no deja agregar `except Exception: pass` mudos en `services/`, `api/`,
  `database/`, `utils/` ni en `ui/` (todo, desde 2026-12-01); en `scripts/`
  todavía quedan. El kiosko también lee
  `POS_UNIFORMES_LOG_NIVEL` (desde 2026-11-30). Las acciones del kiosko que
  cambian algo (guardar, emitir o cancelar un presupuesto, borrar uno local,
  abrir, eliminar o reasignar una jornada de conteo) dejan `logger.info` con
  quién lo hizo; `tests/kiosko/test_kiosko_deja_rastro_de_acciones.py` lo cuida.

## Pruebas

Se corren siempre desde `pos_uniformes/` (ahí vive `pytest.ini`).

- `pytest tests --fast`: lo puro, sin PostgreSQL ni Qt. Son unas 1600 pruebas en
  segundos. Es lo que corre el CI en cada push y PR al tronco
  (`.github/workflows/pruebas-rapidas.yml`).
- `pytest tests -n 6 --dist load`: todo, unas 7970 pruebas (2026-12-06). Se corre
  completa en la Mac de Daniel antes de integrar cualquier PR. Necesita la base
  de prueba local `127.0.0.1/pos_uniformes_test` al día en migraciones.
- `tests/conftest.py` marca cada archivo como `db` o `qt` leyendo su código,
  sin importarlo. También hereda la marca de los módulos de prueba que importa
  y de los servicios que cargan Qt. Además fija la zona horaria
  (America/Mexico_City) y `QT_QPA_PLATFORM=offscreen`, y **aborta si la base no
  es local y de prueba**.

## Cómo hacer un cambio

Ver [protocolo_cambios.md](protocolo_cambios.md). En corto:

1. La regla de negocio va en la carpeta de su dominio en `services/`, con su
   prueba en la carpeta del mismo dominio en `tests/` (o en la raíz si no hay).
2. `ui/pos/main_window.py` solo conecta; no se le agrega lógica.
3. No mezclar un refactor con un cambio de comportamiento.
4. Si cambia el esquema, va una migración Alembic. Nunca se corre contra la caja
   sin confirmarlo antes con Daniel.

Related: [Protocolo de cambios seguros](protocolo_cambios.md), [Arquitectura de impresión](arquitectura_impresion.md), [Satélite: consulta y caché local](satelite_consulta_y_cache_local.md), [Docs históricos](_historico/README.md)
