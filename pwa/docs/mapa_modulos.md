# Mapa de módulos de la PWA

Qué hace cada archivo de `pwa/src/`. Actualízalo cuando agregues, muevas o borres un archivo.

## Entrada

- `main.jsx`: monta los providers en este orden: Router → Sesión → Carrito → Toast → Confirm → `App`.
- `App.jsx`: sin sesión muestra `LoginScreen`. Con sesión, el layout fijo (`Banner`, `TopBar`, rutas, `FloatingCart`, `BottomNav`). Rutas: `/scanner` (inicio), `/catalog`, `/quote`, `/sales`. `/quotes*` y `/tickets` redirigen.
- `index.css`: base de Tailwind y clases propias (`btn-primary`, `btn-secondary`, `btn-ghost`, `card`, `chip*`, `input-field`, `touch-target`, `safe-area-*`).

## `services/`: reglas puras (con pruebas)

- `quotes.js`: `sendQuoteToCashier` (crear + marcar listo; `sent` o `saved`).
- `cart.js`: `addVariant` (suma si el SKU ya existe y acepta cantidad), `setQuantity` (0 elimina la línea), `removeSku`, `cartTotal`, `toQuotePayload` (cuerpo de `POST /quotes`).
- `catalog.js`: `guidedStep`, `groupVariantsByColor`, `isVisibleColor` (oculta "Sin color"), `selectFavoriteFamilies` (filtra, quita duplicados y ordena por `PIEZA_ORDER` y luego por nombre), `toggleInSet`, `hasMixedPrices`, `pushRecentSchool`, `validRecentSchools`, y las etiquetas `GENERO_LABEL` y `PRENDA_LABEL`.
- `scan.js`: `resolveCode` (cliente → SKU → no reconocido, con las búsquedas inyectadas), `historyEntry`, `pushHistory` y `MAX_SCAN_HISTORY`.
- `format.js`: `formatMoney` (`1,234.50`), `formatDateTime`, `initials`, `plural`, `greeting`, `firstName` y `avatarColorIndex`.
- `*.test.js`: pruebas de Vitest (`npm test`).

## `api/`: un archivo por recurso

- `client.js`: `fetch` con token y errores normalizados (`message`, `code`, `status`; sin red da `status 0`).
- `auth.js`, `catalog.js`, `clients.js`, `favorites.js`, `quotes.js` y `sales.js`: funciones delgadas por endpoint (ver la tabla en `arquitectura.md`).

## `hooks/`

- `useGuidedCatalog.js`: estado del guiado (modo, nivel, escuela y filtros), opciones y productos, migas, `goBack`, y escuelas recientes (`pickEscuela`, `goToSchool`).
- `useAddToCart.js`: agrega al carrito con vibración y aviso "Deshacer".
- `useFavorites.js`: favoritos con actualización optimista.
- `useDebouncedValue.js`: retrasa un valor (búsqueda rápida, 250 ms).

## `context/`

- `SessionContext.jsx`: `session`, `login`, `logout` y `deviceId`, persistidos con `lib/storage`.
- `CartContext.jsx`: `lines`, `client`, `total`, `addLine(variante, producto, cantidad?)`, `undoLastAdd`, `updateQty`, `removeLine`, `setClient` y `clear`.

## `lib/`

- `storage.js`: las llaves de `localStorage` (`KEYS`) y la lectura y escritura seguras (no truena en modo privado).

## `components/`: UI compartida

- `Avatar.jsx`: círculo con iniciales y color estable por persona.
- `Banner.jsx`: aviso naranja si `/health` falla (revisa cada 30 s).
- `BottomNav.jsx`: barra inferior de 4 pestañas, con el número de prendas en Presupuesto.
- `BottomSheet.jsx`: hoja inferior que se cierra arrastrando.
- `ConfirmModal.jsx`: `useConfirm()` devuelve una promesa `true/false`.
- `EmptyState.jsx`: ícono, título y texto para listas vacías.
- `FloatingCart.jsx`: barra "n prendas · $total · Ver presupuesto" (oculta en Escanear y Presupuesto); `cartBarVisible` también lo usa `Toast`.
- `icons.jsx`: `<Icon name="search|close|chevronLeft|chevronRight|heart|school|box|cart|document|chart|ticket" />`.
- `PinKeypad.jsx`: teclado numérico del login.
- `PullToRefresh.jsx`: jalar para recargar en las listas.
- `Scanner.jsx`: cámara con `html5-qrcode`, linterna, zoom y manejo del permiso negado.
- `SearchInput.jsx`: campo con lupa y botón para limpiar.
- `Skeleton.jsx`: `Skeleton`, `CardSkeleton` y `ListSkeleton`.
- `Spinner.jsx`: indicador de carga.
- `SwipeToDelete.jsx`: deslizar para borrar una línea del presupuesto.
- `Toast.jsx`: `useToast().show(msg, { type, duration, action: { label, onClick } })`. Se muestra abajo, encima del carrito; los avisos con acción se quitan al cambiar de pantalla.
- `TopBar.jsx`: saludo, avatar (tocar = cambiar de vendedora) y "Atendiendo a …" con ✕.

## `screens/`

- `LoginScreen.jsx`: tarjetas grandes con avatar de cada vendedora y PIN (recuerda la última).
- `scanner/ScannerScreen.jsx`: orquesta la cámara y la resolución del código.
  - `ResultSheets.jsx`: `ClientSheet`, `ProductSheet` (con cantidad) y `UnknownCodeSheet`.
  - `ScanHistory.jsx`: botón "Recientes".
  - `ScannerActions.jsx`: "Ingresar codigo" e "Ir al catalogo".
- `catalog/CatalogScreen.jsx`: pestañas Guiado y Favoritos, y la búsqueda rápida.
  - `ModePicker.jsx`: escuelas recientes + Uniformes escolares / Básicos.
  - `StepList.jsx`: lista de niveles o escuelas, con filtro si hay más de 6.
  - `Breadcrumbs.jsx`: "Atrás" y la ruta del guiado.
  - `GuidedProducts.jsx`: filtros (prenda, género, pieza) y las familias.
  - `QuickSearchResults.jsx`: resultados de `/search`.
  - `FavoritesTab.jsx`: familias marcadas.
  - `FamilyList.jsx` y `FamilyCard.jsx`: una tarjeta por familia, con tallas por color y el corazón.
  - `FilterChips.jsx`: chips de un solo valor (con "Todas" opcional).
- `quote/QuoteScreen.jsx`: presupuesto en curso, "Mandar a caja" / "Guardar para después" y guardados.
  - `CartLine.jsx`: prenda con contador grande (− se vuelve 🗑 en 1).
  - `SavedQuotes.jsx`: guardados por mandar a caja.
  - `SentSheet.jsx`: confirmación con el folio en grande.
- `sales/SalesScreen.jsx`: "Hoy llevas" + "Mis tickets".
  - `TicketDetailSheet.jsx`: detalle de un ticket.
