# Mapa de módulos de la PWA

Qué hace cada archivo de `pwa/src/`. Actualízalo cuando agregues, muevas o borres un archivo.

## Entrada

- `main.jsx`: monta los providers en este orden: Router → Sesión → Carrito → Toast → Confirm → `App`.
- `App.jsx`: sin sesión muestra `LoginScreen`. Con sesión, el layout fijo (`Banner`, `EmployeeBar`, rutas, `FloatingCart`, `BottomNav`). Rutas: `/scanner` (inicio), `/catalog`, `/quotes`, `/quotes/current`, `/sales`, `/tickets`.
- `index.css`: base de Tailwind y clases propias (`btn-primary`, `btn-secondary`, `btn-ghost`, `card`, `chip*`, `input-field`, `touch-target`, `safe-area-*`).

## `services/`: reglas puras (con pruebas)

- `cart.js`: `addVariant` (suma si el SKU ya existe y acepta cantidad), `setQuantity` (0 elimina la línea), `removeSku`, `cartTotal`, `toQuotePayload` (cuerpo de `POST /quotes`).
- `catalog.js`: `guidedStep`, `groupVariantsByColor`, `isVisibleColor` (oculta "Sin color"), `selectFavoriteFamilies` (filtra, quita duplicados y ordena por `PIEZA_ORDER` y luego por nombre), `toggleInSet`, y las etiquetas `GENERO_LABEL` y `PRENDA_LABEL`.
- `scan.js`: `resolveCode` (cliente → SKU → no reconocido, con las búsquedas inyectadas), `historyEntry`, `pushHistory` y `MAX_SCAN_HISTORY`.
- `format.js`: `formatMoney` (`1,234.50`), `formatDateTime`, `initials` y `plural`.
- `*.test.js`: pruebas de Vitest (`npm test`).

## `api/`: un archivo por recurso

- `client.js`: `fetch` con token y errores normalizados (`message`, `code`, `status`; sin red da `status 0`).
- `auth.js`, `catalog.js`, `clients.js`, `favorites.js`, `quotes.js` y `sales.js`: funciones delgadas por endpoint (ver la tabla en `arquitectura.md`).

## `hooks/`

- `useGuidedCatalog.js`: estado del guiado (modo, nivel, escuela y filtros), la carga de opciones y productos, y las migas.
- `useFavorites.js`: favoritos con actualización optimista.
- `useDebouncedValue.js`: retrasa un valor (búsqueda rápida, 250 ms).

## `context/`

- `SessionContext.jsx`: `session`, `login`, `logout` y `deviceId`, persistidos con `lib/storage`.
- `CartContext.jsx`: `lines`, `client`, `total`, `addLine(variante, producto, cantidad?)`, `updateQty`, `removeLine`, `setClient` y `clear`.

## `lib/`

- `storage.js`: las llaves de `localStorage` (`KEYS`) y la lectura y escritura seguras (no truena en modo privado).

## `components/`: UI compartida

- `Banner.jsx`: aviso naranja si `/health` falla (revisa cada 30 s).
- `BottomNav.jsx`: barra inferior de 5 pestañas, con un contador del carrito en Presupuestos.
- `BottomSheet.jsx`: hoja inferior que se cierra arrastrando.
- `ConfirmModal.jsx`: `useConfirm()` devuelve una promesa `true/false`.
- `EmployeeBar.jsx`: empleada activa y botón "Cambiar".
- `EmptyState.jsx`: ícono, título y texto para listas vacías.
- `FloatingCart.jsx`: botón "Ver presupuesto (n) $total" (oculto en Escanear y en Presupuesto).
- `icons.jsx`: `<Icon name="search|close|chevronLeft|chevronRight|heart|school|box|cart|document|chart|ticket" />`.
- `PinKeypad.jsx`: teclado numérico del login.
- `PullToRefresh.jsx`: jalar para recargar en las listas.
- `Scanner.jsx`: cámara con `html5-qrcode`, linterna, zoom y manejo del permiso negado.
- `ScreenHeader.jsx`: título y subtítulo de las pantallas de lista.
- `SearchInput.jsx`: campo con lupa y botón para limpiar.
- `Skeleton.jsx`: `Skeleton`, `CardSkeleton` y `ListSkeleton`.
- `Spinner.jsx`: indicador de carga.
- `SwipeToDelete.jsx`: deslizar para borrar una línea del presupuesto.
- `Toast.jsx`: `useToast().show(msg, { type: success|error|info|warning, duration })`.

## `screens/`

- `LoginScreen.jsx`: elegir empleada y teclear el PIN (recuerda la última).
- `scanner/ScannerScreen.jsx`: orquesta la cámara y la resolución del código.
  - `ResultSheets.jsx`: `ClientSheet`, `ProductSheet` (con cantidad) y `UnknownCodeSheet`.
  - `ScanHistory.jsx`: botón "Recientes".
  - `ScannerActions.jsx`: "Ingresar codigo" e "Ir al catalogo".
- `catalog/CatalogScreen.jsx`: pestañas Guiado y Favoritos, y la búsqueda rápida.
  - `ModePicker.jsx`: Uniformes Escolares o Básicos.
  - `StepList.jsx`: lista de niveles o escuelas, con filtro si hay más de 6.
  - `Breadcrumbs.jsx`: "Atrás" y la ruta del guiado.
  - `GuidedProducts.jsx`: filtros (prenda, género, pieza) y las familias.
  - `QuickSearchResults.jsx`: resultados de `/search`.
  - `FavoritesTab.jsx`: familias marcadas.
  - `FamilyList.jsx` y `FamilyCard.jsx`: una tarjeta por familia, con tallas por color y el corazón.
  - `FilterChips.jsx`: chips de un solo valor (con "Todas" opcional).
- `QuoteCurrentScreen.jsx`: el presupuesto en curso; se guarda en el servidor.
- `QuotesScreen.jsx`: los borradores; "Listo para caja" y "Cancelar".
- `SalesScreen.jsx`: el resumen del día.
- `TicketsScreen.jsx`: los tickets confirmados y su detalle.
