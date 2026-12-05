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
5. Tocar el avatar (barra superior) pide confirmar, **vacía el carrito** (para que no se acredite a la siguiente vendedora) y vuelve al login.

### Escanear (`screens/scanner/`)

1. `components/Scanner` abre la cámara trasera (QR y códigos de barras) y llama `onScan(texto)`.
2. `services/scan.resolveCode` intenta, en este orden: cliente por QR (`/clients/by-qr/:codigo`), luego variante por SKU (`/catalog/sku/:sku`). Si ninguno responde, el código es "no reconocido".
3. Si es un **cliente**, se muestra 2 s y se asigna al carrito; después se abre Catálogo. La barra superior muestra "Atendiendo a …" con una ✕ para quitarlo.
4. Si es un **producto**, aparece una hoja con un contador de cantidad y "Agregar al presupuesto".
5. Los últimos 5 aciertos quedan en "Recientes" (solo en memoria).

### Catálogo (`screens/catalog/`)

- **Búsqueda rápida** (`/api/v1/search`, Meilisearch): si hay texto, reemplaza a Explorar y Favoritos.
- **Escuelas recientes**: las últimas 4 escuelas abiertas (localStorage `pos_recent_schools`) se ofrecen a un toque al inicio; se descartan si ya no existen en `/guided/options`.
- **Guiado** (`hooks/useGuidedCatalog`): Uniformes → nivel → escuela → productos, o Básicos → productos. Los filtros de prenda, género y pieza los manda la API en la misma respuesta. Cambiar un paso limpia lo que cuelga de él (`services/catalog.guidedStep`).
- **Favoritos** (`hooks/useFavorites`): el corazón se marca al instante, se confirma con el servidor y se revierte si falla.
- Tocar una talla la agrega al carrito (`hooks/useAddToCart`): ✓ verde, vibración corta y aviso con **Deshacer** (`CartContext.undoLastAdd`). Si las tallas cuestan distinto, cada botón muestra su precio.

### Presupuesto

1. El carrito vive en memoria (`CartContext` + `services/cart`). Si se recarga la página, se pierde. Es intencional: el presupuesto real es el que se guarda en el servidor.
2. `screens/quote/QuoteScreen` → **Mandar a caja** usa `services/quotes.sendQuoteToCashier`: `POST /quotes` y enseguida `POST /quotes/:id/ready`. Si lo segundo falla, el presupuesto queda guardado y la hoja lo explica. El folio (lo asigna el servidor) se muestra en grande.
3. **Guardar para después** solo hace `POST /quotes`. Abajo, "Guardados" lista los borradores (`GET /quotes`) con "Mandar a caja" (`POST /:id/ready`) y "Cancelar" (`DELETE /:id`). Todo avisa si falla.

### Ventas y tickets

- `screens/sales/SalesScreen`: "Hoy llevas" (`GET /sales/today`) y debajo "Mis tickets" (`GET /sales`), con el detalle en una hoja (`GET /sales/:id`).

## Endpoints que consume

| Archivo | Endpoint | Pantalla |
|---|---|---|
| `api/auth.js` | `GET /auth/employees`, `POST /auth/login`, `GET /health` | Login, Banner |
| `api/clients.js` | `GET /clients/by-qr/:codigo` | Escanear |
| `api/catalog.js` | `GET /catalog/sku/:sku` | Escanear, escáner de Contar |
| | `GET /catalog/guided/options`, `GET /catalog/guided/products` | Catálogo, Favoritos |
| | `GET /search` | Catálogo (búsqueda rápida) |
| | `GET /catalog`, `GET /catalog/:id` | *sin uso hoy* |
| `api/favorites.js` | `GET /favorites`, `POST /favorites/toggle` | Catálogo |
| `api/quotes.js` | `GET/POST /quotes`, `POST /quotes/:id/ready`, `DELETE /quotes/:id` | Presupuesto |
| | `GET/PUT /quotes/:id` | *sin uso hoy* |
| `api/sales.js` | `GET /sales/today`, `GET /sales`, `GET /sales/:id` | Mis ventas |
| `api/conteos.js` | `GET/POST /movil/conteos`, `GET /movil/conteos/:id`, `POST /movil/conteos/:id/tallas`, `POST /movil/conteos/:id/terminar` | Contar |

Todos van con el prefijo `/api/v1` menos `/health`. Los errores de la API llegan como `{ error: { code, message } }` o, si vienen de un `HTTPException`, como `{ detail: { error: … } }`; el cliente lee los dos. `api/client.js` los convierte en `Error` con `message`, `code` y `status`. Si no hay red, el error es `status: 0` y `code: 'sin_conexion'`.

## Sin conexión

- `Banner` consulta `/health` cada 30 s y muestra "Sin conexion con la PC principal" en naranja.
- El service worker sirve la app (HTML, JS, CSS e íconos) desde el cache, y `/api/v1/catalog*` con `StaleWhileRevalidate` por 4 h.
- Nada que escriba datos funciona sin red, y la UI lo dice (principio 4 del documento base: *degradación explícita*).
- Excepción: en Contar, lo capturado que no alcanza a subir se queda en `localStorage` (`pos_conteo_<jornada>`) y se reintenta al volver a abrir la hoja. La hoja dice «Sin subir (está en el teléfono)».

## Decisiones registradas

- `2026-12-03`: se retira la pestaña "Búsqueda" (catálogo paginado). No tenía botón para abrirse desde que la búsqueda rápida la reemplazó. Los endpoints siguen en `api/catalog.js` por si vuelve.
- `2026-12-03`: rediseño para las vendedoras. 4 pestañas (Escanear, Catálogo, Presupuesto, Mis ventas); las rutas viejas `/quotes*` y `/tickets` redirigen. "Mandar a caja" en un toque, escuelas recientes, Deshacer al agregar, avisos abajo cerca del pulgar, textos con acentos y tono amable.
- `2026-12-03`: la PWA pasa al tronco (`chore/reorganizacion-repo`) y estrena la pestaña **Contar**: conteos de inventario sin papel con la API `/api/v1/movil/conteos` (la de la Libreta, sin cambios). Una prenda a la vez con − y + por talla, autoguardado por prenda, borrador en el teléfono si no hay WiFi, conflictos con otra compañera en una hoja amable, y un escáner opcional que suma 1 por etiqueta. Reglas: vacío no es cero, nunca se enseña el stock del sistema y nada toca el inventario hasta que el dueño revise.
- `2026-12-03`: `package-lock.json` entra al repo y la CI usa `npm ci`, para que todos los teléfonos reciban el mismo build.
