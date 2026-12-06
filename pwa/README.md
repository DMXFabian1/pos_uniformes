# PWA POS Uniformes (vendedoras)

App web instalable para el teléfono de cada vendedora. Sirve para escanear y consultar precios, armar presupuestos ligados a un cliente y mandarlos a caja, y ver las ventas y los tickets propios.

**No cobra, no descuenta inventario y no corta caja.** Eso sigue siendo trabajo de `Caja` en el POS principal.

- Stack: React 18, Vite 5, Tailwind 3, `vite-plugin-pwa` (Workbox) y `html5-qrcode` para la cámara.
- Backend: la API FastAPI del POS (`pos_uniformes/api/`), que corre en la PC principal y es la única que habla con PostgreSQL.
- Red: solo el Wi-Fi de la tienda. Nada se expone a internet.

Diseño completo del módulo: [`pos_uniformes/docs/arquitectura_api_movil_y_empleadas.md`](../pos_uniformes/docs/arquitectura_api_movil_y_empleadas.md).

## Arranque rápido

Necesitas Node 18 o más nuevo y la API del POS corriendo en `:8000`.

```bash
cd pwa
npm ci            # instala exactamente lo que dice package-lock.json
npm run dev       # https://<IP-de-la-Mac>:5173 (ábrelo en el iPhone)
```

Desde la raíz del repo, `./dev.sh` levanta la API y la PWA juntas y muestra la IP que hay que abrir en el teléfono.

### HTTPS y cámara

Safari solo deja usar la cámara con HTTPS. Hay dos opciones:

| Situación | Qué pasa |
|---|---|
| Existen `pwa/.certs/key.pem` y `pwa/.certs/cert.pem` (p. ej. de `mkcert`, con la CA instalada en el iPhone) | Vite los usa y el iPhone no muestra advertencia. |
| No existen | Vite genera un certificado autofirmado (`@vitejs/plugin-basic-ssl`). El iPhone muestra "conexión no privada" una vez: *Mostrar detalles → visitar este sitio web*. |

`.certs/` está en `.gitignore` y nunca va al repo.

### Variables de entorno

Copia `.env.example` a `.env`:

| Variable | Uso |
|---|---|
| `VITE_API_URL` | En desarrollo **déjala vacía**: Vite reenvía `/api` y `/health` a `http://localhost:8000`. En un build de producción servido aparte, pon la IP fija de la PC principal (`http://192.168.1.100:8000`) y agrega el origen de la PWA a `POS_CORS_ORIGINS` en la API. |

## En la tienda: siempre en línea, sin terminal

En la PC principal no se usa Vite ni `./dev.sh`. La misma API que ya cuida el
supervisor (la de la Libreta, `:8000`) entrega esta PWA ya compilada:

| Qué | Dónde |
|---|---|
| Compilar `pwa/` → `pwa/dist/` | Lo hace `actualizar_pc_principal.bat` en cada actualización, solo si cambió algo de `pwa/` (`pos_uniformes/scripts/pwa_vendedora_tienda.py`). Si no hay Node, lo instala con winget. Logs: `pos_uniformes/logs/pwa_*.log`. |
| Servirla | `pos_uniformes/api/pwa_vendedora.py`: la PWA en `/`, la Libreta sigue en `/app`. |
| HTTPS (para la cámara) | La primera actualización crea con mkcert una autoridad de la tienda y un certificado para la IP de la PC en `pos_uniformes/data/certs_pwa/` (fuera del repo). El supervisor, al verlos, levanta otra copia de la API con HTTPS en **8443**. |
| Encendida siempre | El supervisor revisa cada 60 s que `:8000` y `:8443` contesten y los levanta si se cayeron. Arranca solo al iniciar sesión en Windows. |

**La primera vez en la PC principal** (o si algo no quedó) es automático:
`actualizar_pc_principal.bat` revisa si falta algo y, si falta, corre solo
`pos_uniformes\scripts\instalar_pwa_vendedora.bat` (también se puede correr
con doble clic). Pide permiso de
administrador (instala Node y mkcert, abre el 8443), crea el certificado,
compila la PWA y reinicia el supervisor, todo con la ventana a la vista. Si
falla, muestra en pantalla lo último de `logs\pwa_*.log`.

**En cada iPhone, una sola vez:**

1. En Safari abre `http://192.168.0.10:8000/certificado` y acepta descargar el perfil.
2. Ajustes → *Perfil descargado* → Instalar.
3. Ajustes → General → Información → *Ajustes de confianza de certificados* → activa «mkcert …».
4. Abre `https://192.168.0.10:8443` (ya sin aviso), Compartir → *Agregar a inicio*.

Desde ahí la vendedora solo toca el ícono. Las actualizaciones de la PWA llegan
solas (el service worker se renueva al abrirla).

Si el iPhone no llega a `:8443` pero sí a `:8000`, es el firewall de Windows.
En una PowerShell **como administrador**:
`New-NetFirewallRule -DisplayName "POS PWA segura (HTTPS)" -Direction Inbound -Protocol TCP -LocalPort 8443 -RemoteAddress LocalSubnet -Action Allow`

## Scripts

| Comando | Qué hace |
|---|---|
| `npm run dev` | Servidor de desarrollo con HTTPS y proxy a la API |
| `npm run build` | Build de producción en `dist/` (incluye el service worker) |
| `npm run preview` | Sirve `dist/` con HTTPS para probar el build |
| `npm test` | Pruebas unitarias (Vitest) de `src/services/` |
| `npm run test:watch` | Pruebas en modo observador |

La CI (`.github/workflows/pwa.yml`) corre `npm ci`, `npm test` y `npm run build` en cada push o PR que toque `pwa/`.

## Estructura

```
pwa/
├── docs/                  arquitectura y mapa de módulos de la PWA
├── public/icons/          íconos del manifest
├── src/
│   ├── main.jsx           providers (Router, Sesión, Carrito, Toast, Confirm)
│   ├── App.jsx            login o layout + rutas
│   ├── api/               un archivo por recurso de la API (fetch puro)
│   ├── services/          reglas puras + pruebas (*.test.js)
│   ├── hooks/             estado reutilizable con React (guiado, favoritos…)
│   ├── context/           Sesión y Carrito
│   ├── lib/               utilidades de plataforma (localStorage)
│   ├── components/        UI compartida (BottomSheet, Toast, Icon, Scanner…)
│   └── screens/           una pantalla por ruta; las grandes tienen carpeta
│       ├── catalog/       Catálogo (escuelas recientes, guiado, favoritos, búsqueda)
│       ├── quote/         Presupuesto (en curso + guardados, "Mandar a caja")
│       ├── sales/         Mis ventas (resumen del día + tickets)
│       └── scanner/       Escanear (cámara, hojas de resultado, historial)
├── vite.config.js         PWA, HTTPS, proxy y Vitest
└── tailwind.config.js     paleta (brand, surface, ink…) y animaciones
```

El detalle de cada archivo está en [`docs/mapa_modulos.md`](docs/mapa_modulos.md). Las capas y las reglas están en [`docs/arquitectura.md`](docs/arquitectura.md).

## Antes de tocar código

Se sigue el mismo protocolo que el POS principal ([`protocolo_cambios.md`](../pos_uniformes/docs/protocolo_cambios.md)):

1. Si es una regla (cálculo, orden, decisión), va en `src/services/` con su prueba. Las pantallas solo la llaman.
2. Ninguna pantalla debe volver a pasar de unas 250 líneas. Si crece, se parte en su carpeta.
3. Toda llamada que cambie datos en el servidor (guardar, mandar a caja, cancelar) atrapa el error y lo muestra con un toast rojo. La vendedora nunca debe creer que algo se guardó si no se guardó.
4. Los textos de la UI van en español y hablan como la vendedora ("Mandar a caja", no "Marcar como ready").
5. Corre `npm test` y `npm run build` y anota el cambio en [`ARQUITECTURA.md`](../pos_uniformes/docs/ARQUITECTURA.md) si lo vuelve falso, y en `docs/mapa_modulos.md` y `docs/arquitectura.md` de la PWA.

### Prueba manual mínima en el teléfono

- Login con PIN.
- Escanear el QR de un cliente: se asigna y abre Catálogo.
- Escanear un SKU, cambiar la cantidad y agregar.
- Guiado: Uniformes → nivel → escuela → filtros → agregar una talla.
- Marcar y desmarcar un favorito.
- "Mandar a caja": aparece el folio en grande y el presupuesto llega al POS.
- "Guardar para después" y luego mandarlo desde "Guardados".
- Agregar una talla y tocar "Deshacer".
- Volver al Catálogo: la escuela usada aparece en "Escuelas recientes".
- Apagar la API: aparece el aviso naranja, y "Mandar a caja" dice que se guardó pero falta mandarlo (o que no se pudo guardar).

## Problemas conocidos

- `npm run build` advierte que un chunk pesa más de 500 kB (es `html5-qrcode`). No afecta en la LAN; si algún día importa, se carga la cámara con `import()` diferido.
- El catálogo se cachea 4 h en el teléfono (Workbox `StaleWhileRevalidate`). Un cambio de precio se ve en la segunda carga.
