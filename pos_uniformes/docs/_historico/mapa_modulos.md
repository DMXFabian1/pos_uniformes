# Mapa de Modulos

## Estado actual del proyecto

- Fase vigente:
  - `Fase 5. Optimizacion fina`
- Ultimo checkpoint formal:
  - `2026-03-20`
  - `Fase 4` cerrada con estado `validated-manual`
- Regla vigente:
  - `ui/main_window.py` se acepta como coordinador principal, pero las mejoras nuevas deben nacer fuera de ahi y solo integrarse desde la ventana
- Iniciativa `API, app movil y modulo de empleadas` — YA INICIADA (2026-07-08):
  - existe la capa `api/` (FastAPI: `main.py`, `routers/`, `schemas/`, `services/`, `dependencies.py`)
  - existe el modelo `Empleada` y los servicios `employee_*`
  - la atribucion usa campos denormalizados `seller_employee_code` + `seller_employee_display_name` en `venta`/`presupuesto`/`apartado` (NO el `seller_employee_id` FK que proponia el diseno original)
  - documento base: `docs/arquitectura_api_movil_y_empleadas.md`
  - complementa `docs/empleadas_y_comisiones.md` y `docs/satelite_consulta_y_cache_local.md`
  - cliente movil: PWA en `pwa/` (React + Vite), con su propio mapa en `pwa/docs/mapa_modulos.md` y arquitectura en `pwa/docs/arquitectura.md`

## Entrada

- `main.py`
  - Arranque de la app.
  - Ejecuta precheck de DB.
  - Abre login y ventana principal.

## Base de datos

- `database/connection.py`
  - Configura engine y sesiones.
- `database/models.py`
  - Define entidades ORM.
- `database/preflight.py`
  - Verifica conexion y revision Alembic antes de abrir la app.

## UI principal

- `ui/main_window.py`
  - Coordinador central de eventos, refrescos y acciones.
  - Sigue siendo el archivo mas sensible del sistema.
  - Ya no debe recibir reglas densas nuevas; solo integracion y orquestacion.
- `ui/login_dialog.py`
  - Autenticacion de entrada.

## Tabs visuales

- `ui/views/dashboard_view.py`
  - Resumen general.
- `ui/views/cashier_view.py`
  - Construccion visual de caja.
- `ui/views/products_view.py`
  - Construccion visual de catalogo.
- `ui/views/inventory_view.py`
  - Construccion visual de inventario.
- `ui/views/history_view.py`
  - Vista de historial.
- `ui/views/quotes_view.py`
  - Vista de presupuestos.
- `ui/views/layaway_view.py`
  - Vista de apartados.
- `ui/views/analytics_view.py`
  - Vista de analitica.
- `ui/views/settings_view.py`
  - Vista de configuracion.
- `ui/views/bodega_view.py`
  - Modulo Bodega (mini-WMS): cajas, racks, distribucion fisica.
- `ui/views/panel_uniformes_view.py`
  - Panel Uniformes embebido (QWebEngineView + QWebChannel, conteo con bridge JS-Python).
- `ui/views/quick_sale_view.py`
  - Venta Rapida (app satelite): escaneo, tickets, promo 3pz, etiquetas.

## Dialogs

- `ui/dialogs/settings_dialogs.py`
  - Dialogs de configuracion y ajustes administrativos.
- `ui/dialogs/nueva_prenda_dialog.py`
  - «＋ Nueva prenda» (tandas 3-5 del alta, nov-2026). El asistente viejo `catalog_product_dialog.py` se retiró en la tanda 5.
- `ui/dialogs/ficha_prenda_dialogs.py` y `ui/dialogs/datos_prenda_dialog.py`
  - Desde la ficha de Inventario: talla que falta, otro color, «Corregir prenda» y «Más datos» (el reemplazo del editor viejo).
- `ui/dialogs/catalog_variant_dialog.py`
  - «Editar talla» y «Duplicar esta talla», siempre con la prenda ya elegida.
- `ui/dialogs/create_layaway_dialog.py`
  - Alta operativa de apartados con calendario, botones rapidos de vencimiento y pricing alineado al cliente.
- `ui/dialogs/layaway_payment_dialog.py`
  - Registro de abonos y cierre `Liquidar y entregar` con calculadora tipo Caja.
- Dialogs mas recientes (lista no exhaustiva, ver `ui/dialogs/`):
  - `bodega_ingreso_dialog.py`, `bodega_ubicaciones_dialog.py` — modulo Bodega
  - `conteo_print_dialog.py` — hojas de conteo (delega en `TicketPrintQueue`)
  - `quick_kiosk_dialog.py` — consulta rapida Ctrl+K
  - `meilisearch_settings_dialog.py`, `satellite_admin_dialog.py` — administracion busqueda/satelite
  - `label_print_confirmation_dialog.py` — confirmacion de etiquetas por SKU
  - `school_product_link_dialog.py` e `inventory_*_dialog.py` — ligas escuela-producto e inventario

## Servicios de dominio

- `services/auth_service.py`
  - Hash y validacion de password.
- `services/business_settings_service.py`
  - Configuracion general del negocio.
- `services/caja_service.py`
  - Sesiones y movimientos de caja.
- `services/catalog_service.py`
  - Catalogo y SKU.
- `services/catalog_audit_service.py`
  - Auditoria de catalogo.
- `services/client_service.py`
  - Clientes.
- `services/compra_service.py`
  - Compras.
- `services/inventario_service.py`
  - Movimientos y ajustes de inventario.
- `services/loyalty_service.py`
  - Reglas de niveles y beneficios.
- `services/manual_promo_service.py`
  - Verificacion y auditoria de promo manual.
- `services/marketing_audit_service.py`
  - Historial de cambios de marketing.
- `services/presupuesto_service.py`
  - Presupuestos.
- `services/supplier_service.py`
  - Proveedores.
- `services/user_service.py`
  - Usuarios.
- `services/venta_service.py`
  - Ventas.
- `services/apartado_service.py`
  - Apartados.
- `services/backup_service.py`
  - Respaldos de DB y estado visible del ultimo respaldo automatico.
- `services/customer_card_service.py`
  - Credenciales/QR de cliente.
- Bloques mas recientes (lista no exhaustiva, ver `services/`):
  - `meilisearch_service.py` — busqueda typo-tolerant con auto-arranque
  - `bodega_service.py` y afines — modulo Bodega
  - `employee_identity_service.py` y demas `employee_*` — empleadas
  - `satellite_startup_service.py`, `catalog_local_cache_service.py`, `catalog_snapshot_service.py`, `offline_quote_storage_service.py`, `school_links_cache_service.py` — satelite y cache offline
  - `inventory_label_service.py`, `ticket_print_queue.py` (en `ui/helpers/`) — etiquetas e impresion segura

## Servicios puros ya extraidos

- `services/sale_discount_service.py`
  - Reglas de descuentos y totales.
- `services/manual_promo_flow_service.py`
  - Estado y decisiones de promo manual.
- `services/sale_note_service.py`
  - Notas operativas de la venta.
- `services/sale_loyalty_notice_service.py`
  - Mensajes de cambio de nivel.
- `services/scanned_client_flow_service.py`
  - Decision y copy para cliente escaneado.
- `services/sale_discount_option_service.py`
  - Opciones del combo de descuento.
- `services/sale_discount_lock_service.py`
  - Estado de bloqueo de descuento por cliente.
- `services/sale_client_discount_service.py`
  - Resolucion del descuento efectivo del cliente.
- `services/search_filter_service.py`
  - Busqueda textual compartida.
- `services/active_filter_service.py`
  - Formateo de filtros activos.
- `services/layaway_pricing_service.py`
  - Reglas de precio efectivo, redondeo y anticipo minimo en Apartados.
- `services/layaway_closure_service.py`
  - Cierre operativo de apartados, confirmacion de entrega y liquidacion final.
- `services/sale_cart_update_service.py`
  - Ajuste seguro de cantidades del carrito sin volver a escanear lineas.

## Utilidades

- `utils/qr_generator.py`
  - Generacion de QR.
- `utils/label_generator.py`
  - Generacion de etiquetas.
- `utils/date_format.py`
  - Formato visible consistente de fechas y horas en todo el POS.
- `utils/config.py`
  - Variables de entorno y configuracion local.

## Scripts operativos

- `scripts/check_startup_health.py`
  - Precheck rapido para detectar anomalias base.
- `scripts/backup_database.py`
  - Respaldo manual.
- `scripts/run_scheduled_backup.py`
  - Runner listo para tarea programada de respaldo automatico.
- `scripts/restore_database.py`
  - Restauracion.
- `scripts/create_initial_users.py`
  - Usuarios iniciales.
- `scripts/import_legacy_products.py`
  - Importacion legada.

## Pruebas

- `tests/`
  - Smoke de arranque.
  - Reglas puras extraidas de caja.
  - Filtros y busquedas.
  - Textos y decisiones operativas.
  - Respaldo manual y automatico.
  - Apartados, entrega, redondeo y pricing.
  - Fechas visibles y helpers compartidos.

## Mapa operativo rapido

- Si el cambio toca ventas, cobro o carrito:
  - revisar `ui/views/cashier_view.py`
  - revisar `services/venta_service.py`
  - revisar servicios `sale_*`
- Si el cambio toca apartados:
  - revisar `ui/views/layaway_view.py`
  - revisar `ui/dialogs/create_layaway_dialog.py`
  - revisar `ui/dialogs/layaway_payment_dialog.py`
  - revisar servicios `layaway_*` y `apartado_service.py`
- Si el cambio toca catalogo o inventario:
  - revisar `ui/views/products_view.py`
  - revisar `ui/views/inventory_view.py`
  - revisar helpers de tabla/filtros
- Si el cambio toca respaldos:
  - revisar `services/backup_service.py`
  - revisar `scripts/backup_database.py`
  - revisar `scripts/run_scheduled_backup.py`
  - revisar `ui/dialogs/settings_dialogs.py`
- Si el cambio toca fechas visibles:
  - revisar `utils/date_format.py`
  - revisar `ui/helpers/date_field_helper.py`

## Proximo foco recomendado

- `Fase 5`:
  - respaldo automatico y visibilidad operativa
  - polish visual y consistencia de UX
  - mejoras localizadas de estabilidad
- Despues:
  - abrir frente unificado `API, app movil y modulo de empleadas`
  - orden propuesto: contrato de modelo -> empleadas backend -> API lectura + auth -> API presupuestos -> PWA movil -> hardening concurrencia -> atribucion cross-canal -> analitica y comisiones
  - documento base: `docs/arquitectura_api_movil_y_empleadas.md`
