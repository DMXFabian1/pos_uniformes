---
name: cambio-precios-catalogo
description: Subir o ajustar precios de uniformes y prendas generales (una talla por SKU o un lote), bajar un precio solo cuando Daniel lo pide explícitamente, agregar una excepción de precio por escuela, o renombrar una escuela, dejando sincronizados la caja (PostgreSQL, con bitácora en cambio_catalogo), productos.db, las reglas, las guías rápidas y los tarifarios. Trae un script con vista previa en solo lectura. Usar cuando Daniel diga "sube X a $N", "baja X a $N", "ponle $79 a la malla", "cámbiale el precio a SKU…", "la escuela Y cambia de nombre", "el pants de Z queda en…", etc.
---

# Cambio de precios o escuelas en el catálogo

La **caja** (PostgreSQL de la PC de la tienda) es la fuente de verdad. Todo lo demás se ajusta a ella.

## 0. Antes de empezar

- Confirmar que la rama tiene las reglas más recientes: `git log -3 --format='%h %cs %s' -- Gestor_de_Inventarios/guias/reglas_precios_v1.md`. Si Daniel menciona un cambio que no aparece ahí, avisar: puede haber quedado en otra rama, como pasó con `docs/costos-proveedores` en noviembre de 2026.
- La copia buena de reglas, guías y generadores es la de **`Gestor_de_Inventarios/`**. Lo que está en `_archivo/` no se toca.

## 1. Entender el cambio y mostrar el "antes"

- Identificar los SKUs afectados: escuela, `tipo_pieza`, `tipo_prenda`, `nivel_educativo` y tallas.
- Consultar los precios actuales en la caja (solo lectura) y en `Gestor_de_Inventarios/data/productos.db`:
  ```bash
  sqlite3 Gestor_de_Inventarios/data/productos.db "select sku,nombre,talla,precio from productos where escuela_id=? and tipo_pieza=?"
  ```
- Revisar la sección de `Gestor_de_Inventarios/guias/reglas_precios_v1.md` que aplica (escalera normal o excepción).
- **Regla de oro:** nunca bajar precios. Si el objetivo es menor al actual, avisar y pedir confirmación explícita. Cuando Daniel lo pide («Sí, a $79»), su frase **tal cual** va en `bajar_autorizado` **del renglón que baja** (una cita autoriza solo la talla de la que habló).
- La tabla `SKU | prenda | talla | antes | después | costo | margen` la da la vista previa del script (paso 2). **Esperar el OK de Daniel** antes de `--aplicar`.

## 2. Aplicar en la caja (con bitácora)

Con `scripts/aplicar_precios.py` (desde la raíz del repo). Llama a `CatalogService.aplicar_cambio_masivo_precio`, el mismo servicio del cambio masivo de precio de Inventario, y deja un renglón por talla en `cambio_catalogo`.

```bash
PY=pos_uniformes/.venv/bin/python3
S=.claude/skills/cambio-precios-catalogo/scripts/aplicar_precios.py
"$PY" $S plan.json --env-file <env de la caja>             # 1) vista previa, solo lectura
"$PY" $S plan.json --env-file <env de la caja> --aplicar   # 2) con el OK de Daniel
```

Plan de ejemplo (la malla del 24-nov):

```json
{
  "referencia": "PRECIO-2026-11-24",
  "motivo": "Malla Efecto Piel a $79",
  "observacion": "pedido de Daniel en el chat",
  "cambios": [
    {"sku": "SKU005642", "precio": 79, "bajar_autorizado": "Sí, a $79"}
  ]
}
```

| Clave | Qué es |
|---|---|
| `referencia` | Obligatoria, con fecha: `PRECIO-AAAA-MM-DD` |
| `motivo` | Obligatorio, legible (sale en la bitácora) |
| `observacion` | Opcional (va en la bitácora de todas las tallas) |
| `nota` | Opcional, texto libre; no se usa. Vale en el plan y en cada renglón |
| `cambios` | `{"sku": …, "precio": N}` o `{"variante_id": …, "precio": N}` |
| `cambios[].bajar_autorizado` | Solo en el renglón que baja: la cita textual de Daniel. Va en la bitácora **de esa talla** nada más |

| Qué hace el script | Cuándo |
|---|---|
| Vista previa: antes → después, costo, margen, y si el SKU está en productos.db | Siempre, sin `--aplicar` (no escribe) |
| ⚠ margen < 40 % sobre precio | Si la talla tiene `costo_referencia` |
| ⚠ «más del doble» | El precio nuevo pasa del doble del actual: revisar que no sea error de dedo |
| ⚠ «la cita no se usa» | Un renglón trae `bajar_autorizado` pero no baja |
| ERROR «regla de oro» | Un renglón baja y no trae su propio `bajar_autorizado` |
| ERROR | SKU que no existe, precio negativo, en $0, no numérico, con más de 2 decimales o de más de $20,000 (error de dedo: si de verdad vale eso, desde el POS), talla repetida, clave desconocida, `bajar_autorizado` en el plan y no en el renglón |
| «no hay nada que aplicar» / «no se escribió nada» | Todas las tallas ya tienen ese precio (vista previa / `--aplicar`). Si solo productos.db está distinto, lo dice |
| Una transacción, firma el primer ADMIN activo (`--usuario` para otro) | `--aplicar`, solo con las tallas que cambian |

- Un renglón con error frena todo el plan: no se guarda nada.
- Para renombrar una escuela (no lo hace el script): actualizar `escuela.nombre` y el nombre de sus productos, dejando registro en `cambio_catalogo`.
- Lote grande por escalera (toda una escuela): armar el plan con los SKUs de la consulta del paso 1. Como referencia vieja, `_archivo/sincronizar_precios_postgres.py`.

## 3. Igualar productos.db

La vista previa ya dice, por SKU, si está en `Gestor_de_Inventarios/data/productos.db` y con qué precio.

```bash
"$PY" $S plan.json --env-file <env de la caja> --aplicar --igualar-productos-db
```

- Iguala productos.db **al precio que quedó en la caja**, después de guardar en ella, y corre `PRAGMA wal_checkpoint(TRUNCATE)` para que el `.db` versionado no quede en `-wal`.
- Iguala aunque la caja no haya cambiado (sirve para poner al día productos.db). Si allá estaba **más alto**, lo **baja**: la caja manda, y la regla de oro es para la caja, no para productos.db.
- Sin `--igualar-productos-db` solo avisa qué SKUs quedaron distintos.
- Las prendas generales nuevas (ropa casual, `SKU0056xx`/`SKU0057xx`) suelen **no estar** en productos.db: entonces no hay nada que igualar, y está bien.
- Al renombrar una escuela: actualizar a mano la tabla `escuelas` y los nombres, y el mismo `wal_checkpoint`.

## 4. Actualizar los textos

| Qué | Dónde |
|---|---|
| Reglas | `Gestor_de_Inventarios/guias/reglas_precios_v1.md` (es la única copia) |
| Guía rápida de la familia | `Gestor_de_Inventarios/guias/guia_rapida_<familia>_compacta.md` (es la única copia) |
| Generadores con precios escritos en el código | `Gestor_de_Inventarios/generadores/generar_tarifarios{,_html}.py` (y su copia en `pos_uniformes/scripts/`), solo si la excepción tiene que aparecer en esos tarifarios |

Desde el 2026-12-01 reglas y guías viven solo en `Gestor_de_Inventarios/guias/`; ya no se copian a `pos_uniformes/docs/`. Las copias viejas de `docs/` que diferían quedaron en `_archivo/precios_divergentes_docs/` (ver su README): si un cambio toca una de esas familias, revisar ahí lo que solo existía en la copia. La copia de los generadores en `pos_uniformes/scripts/` sigue aparte: al copiar, revisar con `diff` y no pisar algo que solo exista en la copia.
Una excepción se anota con la fecha, por ejemplo: `` - `Escuela` Nivel: 2pz `650` en linea completa (2026-11-10); 3pz sigue la escalera … ``.

## 5. Regenerar los tarifarios

- Los generadores `Gestor_de_Inventarios/generadores/generar_tarifarios_db.py` y `generar_tarifario_escuelas_db.py` **leen los precios directo de la caja** (solo lectura, requieren `POS_UNIFORMES_DB_HOST`). Después del paso 2 basta con correrlos:
  ```bash
  cd Gestor_de_Inventarios && python3 generadores/generar_tarifarios_db.py
  ```
- Los generadores con precios escritos en el código (`generar_tarifarios.py`, `generar_tarifarios_html.py`) solo se corren si se editaron en el paso 4.
- Los reportes y respaldos viejos no se tocan.

## 6. Cerrar

- Commit con una línea por cambio y la fecha, por ejemplo `precios: Pants 2pz Deportivo Técnica 18 a 650 (10-nov-2026)`. En el cuerpo: tallas, antes y después, y "aplicado en la caja (con bitácora en cambio_catalogo) y en productos.db".
- Proponer la nota para el vault (`Gestor de Precios/02 - Historial de Sesiones de Precios.md`) con la skill `actualizar-vault`.
