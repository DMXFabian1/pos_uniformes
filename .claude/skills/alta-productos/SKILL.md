---
name: alta-productos
description: Dar de alta productos nuevos en el catálogo del POS (uniformes de una escuela, piezas generales, accesorios), copiar el uniforme de una escuela a otra (con otros colores), agregar una talla a una prenda que ya existe, sacar el QR o la etiqueta de un SKU, o cambiar color/nombre de productos existentes — de forma coherente con el catálogo: mismos valores, patrón de nombre, tallas, precios por escalera, SKU automático, bitácora y liga al uniforme. Usar cuando Daniel diga "da de alta…", "agrega el pants de la escuela X", "nueva escuela igual a Y", "copia el uniforme de…", "cambia el color de…", "crea estos productos", "agrega la talla X a…", "otra talla de…", "nueva variante de…", "me pasas el QR", "me pasas la etiqueta". Si la talla ya existe y lo que llegó son piezas, es entradas-inventario.
---

# Alta de productos coherente con el catálogo

Scripts en `scripts/`, todos desde la raíz del repo con el Python del proyecto (`$PY`, ver `CLAUDE.md`):

| Script | Qué hace | Escribe |
|---|---|---|
| `buscar_hermanos.py` | Valores de catálogo, casi-duplicados, productos hermanos con su patrón, lo que ya tiene la escuela y (§4) lo que elige el motor del alta: modelo, precio por talla con su origen y «Ya tiene / Le falta» | No (solo lectura) |
| `copiar_escuela.py` | Deja una escuela igual a otra con **`services/copiar_escuela_service.py`**, lo mismo que la pantalla «Nueva prenda → Escuela igual a otra»: cada prenda sale `NUEVA` / `YA ESTÁ` / `CAMBIA COLOR` / `SE LIGA`. Solo lee sin opciones; `--ensayo` hace la copia y la deshace; `--aplicar` guarda | Solo con `--ensayo` (rollback) o `--aplicar` |
| `aplicar_alta.py` | Ejecuta uno o varios planes **en una sola transacción**. Las altas van por el **motor del alta del POS** (`services/prenda/alta_prenda_service.py`, el mismo de la pantalla «Nueva prenda»); `editar` y `ligar_al_uniforme` por `CatalogService` y `uniforme_service`; `agregar_tallas` (una talla más a una prenda que ya existe) por `CatalogService.crear_variante`. Ensayo por defecto; guarda solo con `--aplicar`. `--ver TEXTO` solo busca la prenda por partes del nombre y enseña sus tallas | Sí (`--ver`: no) |
| `etiquetas.py` | QR y etiquetas de uno o varios SKU con el generador del POS (`qr_generator` y `label_generator`), en la carpeta de `--salida` (nunca en `pos_uniformes/generated/`). Modos `standard` y `dk1221` por defecto | Solo PNG en `--salida` (la base, solo lectura) |

**El motor del alta** (tanda 2, 2026-11-13) hace que Claude y la pantalla den de alta igual: revisa los valores (nada se crea sin confirmar), arma el nombre sin repetir la escuela, crea prenda y tallas, **liga la prenda a su uniforme**, **propone la receta** del Pants 3pz o la Chamarra (o completa la de los conjuntos de la escuela que no tenían; una receta que ya existe no se toca, ni la de un conjunto con existencia propia: eso solo se avisa), da entrada a lo que llegó como **ENTRADA normal** por talla (`ALTA-ENTRADA`, corregible; la talla se puede borrar mientras solo tenga esa entrada y sus correcciones) y deja en la bitácora **el origen**: «Claude (skill alta-productos) · modelo: …» o «Copia de escuela: A → B · modelo: …». Todo junto o nada. Si la escuela tiene varios niveles, hay que decir el nivel. Los avisos de precio salen por talla («Talla GD: queda más bajo…») y, si la pieza tiene dos escaleras en la base (Pants 2pz de secundaria), se toma la del modelo y se avisa. Servicios: `hermanos_service` (modelo, «igual en N escuelas», «Ya tiene / Le falta»), `precio_sugerido_service` (precio por talla «como las demás» / «del modelo» / «a mano», 5/9 solo sugerido) y `alta_prenda_service` (plan → ensayo → aplicar).

**Conexión:** sin opciones, usan la configuración del proyecto (en la Mac suele ser la base local). Para la caja, `--env-file` con el env que indica `CLAUDE.md`. El script imprime `⚠ PRODUCCIÓN / RED` cuando no es local. Nunca escribir en la caja sin el OK de Daniel. Para probar la skill sin base, `--db-url sqlite:///ruta/mini.db` (por ejemplo, una caja en miniatura hecha con `pos_uniformes/tests/_ayuda_mini_caja.py`).

## Caso A — Escuela igual a otra (lo más común)

Un solo script, sobre el mismo servicio que la pantalla (`copiar_escuela_service`, encima del motor del alta, todo en una transacción):
```bash
"$PY" .claude/skills/alta-productos/scripts/copiar_escuela.py --origen "Ignacio Allende" --destino "Ignacio Allende (Jaral)" \
    --colores Rojo=Azul --color-de "Pants Suelto=Gris" --excluir Boina [--env-file …]          # 1. solo lee: el plan
"$PY" … mismas opciones … --ensayo     # 2. hace la copia y la deshace: enseña los SKU reales
"$PY" … mismas opciones … --aplicar    # 3. guarda (solo con el OK de Daniel)
```
- `--colores A=B` cambia el color de todas las prendas de ese color; `--color-de PATRÓN=COLOR` fija el de una prenda (gana sobre `--colores`); `--excluir PATRÓN` deja prendas fuera; `--confirmar VALOR` crea un color nuevo que Daniel aprobó. Todos se pueden repetir.
- Las prendas `NUEVA` salen con **los mismos precios del origen** (talla por talla), existencia 0, el mismo lugar en el uniforme y la receta (Pants 3pz / Chamarra). Si no se elige color, toman el que el destino ya usa para ese color del origen («Sin color» → «Gris»).
- `YA ESTÁ` no se toca (nunca se duplica ni se bajan precios). `CAMBIA COLOR` solo cuando se eligió otro color: cambia color y nombre ("Suéter Botones M Rojo" → "… Azul") sin tocar SKU, precios ni existencia. `SE LIGA`: pieza general del uniforme del origen que faltaba en el del destino.
- **Escuela nueva:** si el destino no existe, el script enseña las escuelas parecidas (sin acentos, y las del mismo nombre con otro lugar) y no deja seguir. Preguntar a Daniel «¿Es la misma que …?». Si dice que es otra, repetir con `--escuela-nueva` (la crea un usuario ADMIN).
- Revisar los avisos `⚠` y "Solo en el destino". La bitácora queda «Copia de escuela: A → B · modelo: …». Volver a correr el script después de aplicar debe decir «El destino ya tiene todo lo marcado».

## Caso B — Producto suelto

1. **Buscar hermanos:**
   ```bash
   "$PY" .claude/skills/alta-productos/scripts/buscar_hermanos.py --pieza "Pants 2pz" --prenda Deportivo --nivel Secundaria --escuela "Nombre escuela"
   ```
   - **Valores de catálogo:** usar **exactamente** los que existen. Si sale `NO EXISTE` con parecidos (escuela incluida), preguntar a Daniel. **Nunca** crear uno nuevo por escribirlo distinto. Ante casi-duplicados (`Basico`/`Básico`), usar el de la mayoría y mencionarlo.
   - **Patrón:** nombre sin escuela más común (el POS agrega la escuela), marca, categoría, atributo, género y escudo dominantes. Juego de tallas más común.
   - **Precios:** los que da el motor en la sección 4 (el más común en la caja para esa pieza, nivel y talla; si no hay, el del modelo), confirmados contra `Gestor_de_Inventarios/guias/reglas_precios_v1.md` (gana la excepción de la escuela si la hay). La regla 5/9 **solo se sugiere** («¿$289?»); un precio que ya es el de las demás escuelas no se discute (corbata $70, camiseta $52). Nunca bajar precios. $0 no pasa.
   - **Ya tiene / Le falta:** la sección 4 dice qué piezas tienen las demás escuelas del nivel y esta no («lo tienen 41 de 44»).
   - **Lo que ya existe en la escuela:** no duplicar.
2. Escribir el spec JSON en el scratchpad. El formato está en el docstring de `aplicar_alta.py`. Cambios del motor:
   - Sin `"uniforme"`, una prenda de escuela **se liga sola** a su uniforme con el grupo que le toca; `"uniforme": false` para no ligarla.
   - `"llegan"` por talla (o `"stock"`, igual) entra como ENTRADA normal. Un Pants 3pz o una Chamarra no llevan existencia (se arman de sus piezas).
   - `"modelo"` (nombre de la prenda copiada) y `"origen"` van a la bitácora. `--origen` cambia el origen general y `--usuario` el ADMIN que firma.
   - Tallas y colores nuevos se guardan en una sola forma (Uni → Unitalla, Blanca → Blanco) y el ensayo lo avisa.
   - Un valor de catálogo que no existe solo se crea si viene en `"confirmados"`, y eso solo después de que Daniel lo apruebe. Una escuela nueva, solo con un usuario ADMIN.

## Agregar una talla a una prenda que ya existe

«Nueva variante de…» casi siempre es **otra talla** de una prenda que ya está. Si no dice la talla o el color, preguntar.

1. **Buscar la prenda** con `--ver` (solo lee). El nombre puede venir mal escrito («malboro», «yellow stone»): busca por partes del nombre, sin acentos ni mayúsculas, y si no hay, las más parecidas. Confirmar cuál es.
   ```bash
   "$PY" .claude/skills/alta-productos/scripts/aplicar_alta.py --ver malboro [--env-file …]
   ```
   `buscar_hermanos.py` no sirve aquí: no busca por nombre ni da SKU ni existencia por talla.
2. **Enseñar sus tallas** (salen de `--ver`, también las dadas de baja):

   | SKU | Talla | Color | Precio | Existencia |
   |---|---|---|---|---|
   | SKU005657 | Juvenil | Surtido | $469 | 0 |
   | … | Adulto | Surtido | … | … |

3. **Si la talla ya existe, decirlo** («Juvenil ya está: SKU005657 a $469») y preguntar si en realidad llegaron o se contaron piezas. Eso es la skill `entradas-inventario` (conteo si estaban guardadas sin registro, llegada si vienen del maquilador). No duplicar.
4. **Nombrar la talla con los valores que ya hay.** «Niño» no existe en la base: es `Infantil`. Lo mismo Joven → `Juvenil`, Uni/Única → `Unitalla` (o la forma que ya use la base, p. ej. `Única`), Señora → `Dama`. Si hay duda, preguntar («¿Infantil, como la Malboro?»).
5. **Spec** en el scratchpad y ensayo:
   ```json
   {"agregar_tallas": [{"producto_id": 671, "tallas": [{"talla": "Infantil", "precio": 289}]}]}
   ```
   ```bash
   "$PY" .claude/skills/alta-productos/scripts/aplicar_alta.py plan_talla.json [--env-file …]   # ensayo: SKU real
   "$PY" … plan_talla.json --aplicar                                                          # con el OK de Daniel
   ```
6. **Las piezas van después**, con `entradas-inventario` (la talla nace en 0).

Qué revisa `agregar_tallas`:

| Caso | Qué hace |
|---|---|
| Sin `color` y la prenda tiene un solo color | Usa ese |
| Sin `color` y la prenda tiene varios | ERROR: pide el color |
| La talla con ese color ya existe | ERROR con su SKU, precio y existencia |
| Ya existe pero dada de baja | ERROR: reactivarla en el POS, no crear otra |
| Color que la prenda no usa (GD Rojo en una Surtido) | Solo aviso |
| La talla no la usa ninguna prenda («Niño») | ERROR con la sugerencia (Infantil). Solo pasa con `"confirmados"` y el OK de Daniel |
| `infantil`, `uni` | Se guarda como está en la base (`Infantil`; `Unitalla`, o `Única` si la base solo tiene esa) y se avisa |
| Precio fuera del rango de las demás tallas | Solo aviso (una talla chica puede ser más barata) |
| `"llegan"`, `"stock"`, `"cantidad"`, `"piezas"` | ERROR: no da existencia |
| Otra clave (`"colr"`) o forma rara (tallas como textos) | ERROR que dice qué va |
| Precio con más de dos decimales | ERROR |
| Prenda mal escrita | ERROR con las parecidas; usar `producto_id` (o `--ver`) |

El SKU es automático: el siguiente libre de la secuencia, **no** el consecutivo de la prenda (la Infantil de la Yellowstone salió SKU005704). Bitácora: «Claude (skill alta-productos) · talla agregada». Va en la misma transacción que el resto del plan.

## Editar color o nombre de productos existentes

Bloque `editar` del plan: `{"editar": [{"producto_id": 596, "color": "Azul", "nombre": "Chaleco Azul"}]}`. Conserva SKU, precio, costo, stock mínimo y todos los campos del producto. El nombre va **sin** escuela (si la trae, el script la quita para que el POS no la duplique). Si el nombre lleva el color viejo, cambiar los dos.

## 3. Vista previa, ensayo y aplicar

1. Mostrar a Daniel la tabla de lo que cambia (altas con tallas y precios, ediciones antes → después, piezas del uniforme) y **esperar su OK**.
2. Ensayo: `aplicar_alta.py plan.json [--env-file …]`. Primero se planean todas las altas: si alguna trae errores (valor que no existe, precio en $0, ya existe) no se toca nada y se listan. Después todo va en una transacción: los SKU que se ven son los reales, se ve el grupo del uniforme y la receta que queda, y si algo falla no se guarda nada. En la caja, avisar antes de ensayar.
3. Con el OK: el mismo comando con `--aplicar`. Verificar después con `buscar_hermanos.py --escuela …` o con `copiar_escuela.py`, que debe dar 0 cambios.

Si sale "faltan migraciones": no migrar la caja sin permiso. Para probar, usar una copia local (`createdb -T pos_uniformes pos_uniformes_prueba`, `alembic upgrade head` con `POS_UNIFORMES_DB_NAME` apuntando a la copia, un `--env-file` hacia ella) y borrarla al terminar.

## 4. Después

- Ofrecer etiquetas o QR de los SKU nuevos (POS: Inventario → etiqueta). Si se cambió el color de productos con stock, avisar que las etiquetas físicas quedan con el color viejo.
- **«Me pasas el QR?»** → `etiquetas.py` a una carpeta del scratchpad y mandar los PNG a Daniel. El QR lleva **solo el SKU**. Un uniforme no lleva precio en la etiqueta (regla del POS).
  ```bash
  "$PY" .claude/skills/alta-productos/scripts/etiquetas.py SKU005642 [SKU…] --salida <scratchpad>/etiquetas [--modos standard dk1221] [--env-file …]
  ```
  Quedan `<salida>/qr/SKU.png`, `<salida>/standard/SKU_standard.png` y `<salida>/dk1221/SKU_dk1221.png`. Un SKU que no existe se dice y sigue con los demás (sale con código 1). No acepta una `--salida` dentro del repo.
- `productos.db` (Gestor) **no** se actualiza solo y tiene su propio contador de SKU. Solo agregar ahí si Daniel lo pide, con el mismo SKU de la caja.
- Los tarifarios `*_db.py` toman los cambios al regenerarse (skill `cambio-precios-catalogo`, paso 5).
- Anotar con la skill `actualizar-vault`. Los cambios de escuelas van en `Servicios - Catálogo e Inventario` y en `Historial de Sesiones de Precios`.
