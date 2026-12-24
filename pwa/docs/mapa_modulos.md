# Mapa de módulos de la PWA

Qué hace cada archivo de `pwa/src/`. Actualízalo cuando agregues, muevas o borres un archivo.

## Entrada

- `main.jsx`: monta los providers en este orden: Router → Sesión → Carrito → Toast → Confirm → `App`.
- `App.jsx`: sin sesión muestra `LoginScreen`. Con sesión, el layout fijo (`Banner`, `TopBar`, rutas, `FloatingCart`, `BottomNav`). Rutas: `/scanner` (inicio), `/catalog`, `/contar`, `/contar/:id`, `/quote`, `/sales`. En `/contar/:id` se esconde `TopBar` para dar lugar a la hoja. `/quotes*` y `/tickets` redirigen.
- `index.css`: base de Tailwind y clases propias (`btn-primary`, `btn-secondary`, `btn-ghost`, `card`, `chip*`, `input-field`, `touch-target`, `safe-area-*`).

## `services/`: reglas puras (con pruebas)

- `quotes.js`: `sendQuoteToCashier` (crear + marcar listo; `sent` o `saved`).
- `cart.js`: `addVariant` (suma si el SKU ya existe y acepta cantidad), `setQuantity` (0 elimina la línea), `removeSku`, `cartTotal`, `toQuotePayload` (cuerpo de `POST /quotes`).
- `catalog.js`: `guidedStep`, `groupVariantsByColor`, `isVisibleColor` (oculta "Sin color"), `selectFavoriteFamilies` (filtra, quita duplicados y ordena por `PIEZA_ORDER` y luego por nombre), `toggleInSet`, `hasMixedPrices`, `pushRecentSchool`, `validRecentSchools`, y las etiquetas `GENERO_LABEL` y `PRENDA_LABEL`.
- `scan.js`: `resolveCode` (cliente → SKU → no reconocido, con las búsquedas inyectadas), `historyEntry`, `pushHistory` y `MAX_SCAN_HISTORY`.
- `conteo.js`: reglas de «Contar» (vacío no es cero): `agruparEscuelas` (Contando ahora → Te toca → Nunca → Contadas, esconde las recientes), `filtrarBasicos`, `separarAbiertas`, `limpiarValor`, `capturaInicial` y `prendasConBorrador` (el borrador del teléfono gana), `sumar`, `indexarHoja`, `itemsDePrenda`, `prendaCompleta`, `avanceLocal`, `piezasDePrenda`, `primeraPendiente`, `resumenParaTerminar`, `queSeCuenta`, `colorVisible` y `crearGuardiaRepeticion` (el escáner no cuenta dos veces la misma etiqueta mientras sigue enfrente).
- `encuadre.js`: `recorteDelMarco` (traduce el marco guía de la pantalla a píxeles del video con `object-cover`, para leer solo esa parte a resolución real) y `tamañoDeLectura`.
- `format.js`: `formatMoney` (`1,234.50`), `formatDateTime`, `initials`, `plural`, `greeting`, `firstName` y `avatarColorIndex`.
- `*.test.js`: pruebas de Vitest (`npm test`).

## `api/`: un archivo por recurso

- `client.js`: `fetch` con token y errores normalizados (`message`, `code`, `status`; sin red da `status 0`).
- `conteos.js`: `/api/v1/movil/conteos` (la misma API de la Libreta): `inicio`, `abrir`, `hoja`, `guardar` y `terminar`.
- `auth.js`, `catalog.js`, `clients.js`, `favorites.js`, `quotes.js` y `sales.js`: funciones delgadas por endpoint (ver la tabla en `arquitectura.md`).

## `hooks/`

- `useGuidedCatalog.js`: estado del guiado (modo, nivel, escuela y filtros), opciones y productos, migas, `goBack`, y escuelas recientes (`pickEscuela`, `goToSchool`).
- `useAddToCart.js`: agrega al carrito con vibración y aviso "Deshacer".
- `useFavorites.js`: favoritos con actualización optimista.
- `useConteoHoja.js`: la hoja abierta: captura, autoguardado por prenda (1.5 s), borrador en `localStorage` que se reintenta al abrir, conflictos con otra compañera, `subirTodo` y `terminar`.
- `useDebouncedValue.js`: retrasa un valor (búsqueda rápida, 250 ms).

## `context/`

- `SessionContext.jsx`: `session`, `login`, `logout` y `deviceId`, persistidos con `lib/storage`.
- `CartContext.jsx`: `lines`, `client`, `total`, `addLine(variante, producto, cantidad?)`, `undoLastAdd`, `updateQty`, `removeLine`, `setClient` y `clear`.

## `lib/`

- `storage.js`: las llaves de `localStorage` (`KEYS` y `conteoBorradorKey(id)`) y la lectura y escritura seguras (no truena en modo privado).
- `lectorQr.js`: `leerQr(canvas)` con `BarcodeDetector` nativo si existe (Android) y si no `zxing-wasm` (iPhone); el `.wasm` va dentro de la app para funcionar sin internet. `prepararLector()` lo carga antes de la primera lectura.
- `pitido.js`: un solo `AudioContext` que se despierta con el primer toque (`instalarDesbloqueoAudio`), porque Safari deja mudo el audio que no nace de un toque; `pitido()`.

## `components/`: UI compartida

- `Avatar.jsx`: círculo con iniciales y color estable por persona.
- `Banner.jsx`: aviso naranja si `/health` falla (revisa cada 30 s).
- `BottomNav.jsx`: barra inferior de 5 pestañas (Escanear, Catálogo, Contar, Presupuesto, Mis ventas), con el número de prendas en Presupuesto.
- `BottomSheet.jsx`: hoja inferior que se cierra arrastrando.
- `ConfirmModal.jsx`: `useConfirm()` devuelve una promesa `true/false`.
- `EmptyState.jsx`: ícono, título y texto para listas vacías.
- `FloatingCart.jsx`: barra "n prendas · $total · Ver presupuesto" (oculta en Escanear, Presupuesto y Contar); `cartBarVisible` también lo usa `Toast`.
- `icons.jsx`: `<Icon name="search|close|chevronLeft|chevronRight|heart|school|box|cart|document|chart|ticket" />`.
- `PinKeypad.jsx`: teclado numérico del login.
- `PullToRefresh.jsx`: jalar para recargar en las listas.
- `Scanner.jsx`: cámara propia (`getUserMedia` + `<video>` a pantalla completa) que lee solo QR dentro del marco (`services/encuadre` + `lib/lectorQr`). Arranca en el lente principal en iPhone de varios lentes, botones 1x/2x/3x, linterna, pista «aleja un poco el teléfono» y manejo del permiso negado. `active=false` solo pausa la lectura: la cámara sigue prendida para que la siguiente lectura sea inmediata. Con `repeatGuard` la misma etiqueta no cuenta dos veces mientras sigue enfrente.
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
- `conteos/ConteosScreen.jsx` (`/contar`): «Sigue donde te quedaste», lo que cuentan las compañeras, y Escuelas / Básicos con buscador. Confirma antes de empezar y avisa si se contó hace menos de 7 días.
  - `HojaScreen.jsx` (`/contar/:id`): una prenda a la vez, tira de prendas para brincar, «Anterior / Siguiente», «No hay de las demás (0)», terminar con resumen.
  - `TallaFila.jsx`: talla con − número + (vacío se ve «—»).
  - `EscanerConteo.jsx`: cada etiqueta suma 1 a su talla, con «Deshacer la última»; avisa si la pieza no es de este conteo.
  - `ConflictoSheet.jsx`: otra compañera anotó otro número: «Dejar el de ella» o «Poner el mío».
  - `ElegirPrendaSheet.jsx`: básicos, todas o una prenda.
  - `ListaParaContar.jsx` (`Renglon`, `GrupoTitulo`), `BarraAvance.jsx` y `Hoja.jsx` (hoja inferior fija).
- `quote/QuoteScreen.jsx`: presupuesto en curso, "Mandar a caja" / "Guardar para después" y guardados.
  - `CartLine.jsx`: prenda con contador grande (− se vuelve 🗑 en 1).
  - `SavedQuotes.jsx`: guardados por mandar a caja.
  - `SentSheet.jsx`: confirmación con el folio en grande.
- `sales/SalesScreen.jsx`: "Hoy llevas" + "Mis tickets".
  - `TicketDetailSheet.jsx`: detalle de un ticket.
