# Arquitectura de la PWA

Complementa [`pos_uniformes/docs/arquitectura_api_movil_y_empleadas.md`](../../pos_uniformes/docs/arquitectura_api_movil_y_empleadas.md), que fija el *qué* del módulo (alcance, identidad, topología). Este documento cubre el *cómo* dentro de `pwa/`.

## Capas

```
screens/  ──>  hooks/  ──>  api/  ──fetch──>  FastAPI (PC principal)
   │             │
   │             └──>  services/   (reglas puras, con pruebas)
   ├──> context/  (Sesión, Carrito)  ──>  services/cart, lib/storage
   └──> components/  (UI compartida, sin reglas de negocio)
```

| Capa | Puede usar | No debe |
|---|---|---|
| `services/` | nada (JS puro) | importar React, `api/`, `localStorage` o `window` |
| `api/` | `lib/storage` (token) | tener estado o lógica de UI |
| `lib/` | APIs del navegador | conocer reglas de negocio |
| `hooks/` | `api/`, `services/` | pintar UI |
| `context/` | `services/`, `lib/` | llamar a la API |
| `components/` | `services/format`, `icons` | llamar a la API (excepción: `Banner` consulta `/health`) |
| `screens/` | todo lo anterior | repetir una regla que ya está en `services/` |

**Por qué así:** es la misma separación que el POS de escritorio (`ui/` delega en `services/`). Las reglas que importan (cuánto suma el carrito, qué es un código escaneado, cómo se ordenan los favoritos) se pueden probar sin navegador ni API, y no se duplican entre pantallas.

## Flujos principales

### Sesión

1. `LoginScreen` pide `GET /api/v1/auth/employees` y muestra solo las que tienen PIN.
2. Al teclear el PIN: `POST /api/v1/auth/login` con `{ employee_id, pin, device_id }`.
3. `SessionContext.login` guarda la sesión y el token en `localStorage` (`lib/storage.js`). El `device_id` sobrevive al logout para que la API reconozca el teléfono.
4. `api/client.js` adjunta `Authorization: Bearer <token>` a cada llamada.
5. "Cambiar" (barra superior) borra la sesión local y vuelve al login.

### Escanear (`screens/scanner/`)

1. `components/Scanner` abre la cámara trasera (QR y códigos de barras) y llama `onScan(texto)`.
2. `services/scan.resolveCode` intenta, en este orden: cliente por QR (`/clients/by-qr/:codigo`), luego variante por SKU (`/catalog/sku/:sku`). Si ninguno responde, el código es "no reconocido".
3. Si es un **cliente**, se muestra 2 s y se asigna al carrito; después se abre Catálogo.
4. Si es un **producto**, aparece una hoja con un contador de cantidad y "Agregar al presupuesto".
5. Los últimos 5 aciertos quedan en "Recientes" (solo en memoria).

### Catálogo (`screens/catalog/`)

- **Búsqueda rápida** (`/api/v1/search`, Meilisearch): si hay texto, reemplaza al guiado.
- **Guiado** (`hooks/useGuidedCatalog`): Uniformes → nivel → escuela → productos, o Básicos → productos. Los filtros de prenda, género y pieza los manda la API en la misma respuesta. Cambiar un paso limpia lo que cuelga de él (`services/catalog.guidedStep`).
- **Favoritos** (`hooks/useFavorites`): el corazón se marca al instante, se confirma con el servidor y se revierte si falla.
- Tocar una talla la agrega al carrito: marca ✓ verde, vibración corta y un toast.

### Presupuesto

1. El carrito vive en memoria (`CartContext` + `services/cart`). Si se recarga la página, se pierde. Es intencional: el presupuesto real es el que se guarda en el servidor.
2. `QuoteCurrentScreen` → `POST /api/v1/quotes` con `services/cart.toQuotePayload`. El folio lo asigna el servidor.
3. `QuotesScreen` lista los borradores (`GET /api/v1/quotes`). "Listo para caja" llama `POST /:id/ready` y "Cancelar" llama `DELETE /:id`. Las dos avisan si fallan.

### Ventas y tickets

- `SalesScreen`: `GET /api/v1/sales/today` (monto, tickets y piezas del día).
- `TicketsScreen`: `GET /api/v1/sales` y el detalle con `GET /api/v1/sales/:id`.

## Endpoints que consume

| Archivo | Endpoint | Pantalla |
|---|---|---|
| `api/auth.js` | `GET /auth/employees`, `POST /auth/login`, `GET /health` | Login, Banner |
| `api/clients.js` | `GET /clients/by-qr/:codigo` | Escanear |
| `api/catalog.js` | `GET /catalog/sku/:sku` | Escanear |
| | `GET /catalog/guided/options`, `GET /catalog/guided/products` | Catálogo, Favoritos |
| | `GET /search` | Catálogo (búsqueda rápida) |
| | `GET /catalog`, `GET /catalog/:id` | *sin uso hoy* |
| `api/favorites.js` | `GET /favorites`, `POST /favorites/toggle` | Catálogo |
| `api/quotes.js` | `GET/POST /quotes`, `POST /quotes/:id/ready`, `DELETE /quotes/:id` | Presupuestos |
| | `GET/PUT /quotes/:id` | *sin uso hoy* |
| `api/sales.js` | `GET /sales/today`, `GET /sales`, `GET /sales/:id` | Ventas, Tickets |

Todos van con el prefijo `/api/v1` menos `/health`. Los errores de la API llegan como `{ error: { code, message } }`. `api/client.js` los convierte en `Error` con `message`, `code` y `status`. Si no hay red, el error es `status: 0` y `code: 'sin_conexion'`.

## Sin conexión

- `Banner` consulta `/health` cada 30 s y muestra "Sin conexion con la PC principal" en naranja.
- El service worker sirve la app (HTML, JS, CSS e íconos) desde el cache, y `/api/v1/catalog*` con `StaleWhileRevalidate` por 4 h.
- Nada que escriba datos funciona sin red, y la UI lo dice (principio 4 del documento base: *degradación explícita*).

## Decisiones registradas

- `2026-12-03`: se retira la pestaña "Búsqueda" (catálogo paginado). No tenía botón para abrirse desde que la búsqueda rápida la reemplazó. Los endpoints siguen en `api/catalog.js` por si vuelve.
- `2026-12-03`: `package-lock.json` entra al repo y la CI usa `npm ci`, para que todos los teléfonos reciban el mismo build.
