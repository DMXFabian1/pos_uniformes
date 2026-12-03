# analisis-precios (scripts)

La skill «analisis-precios» vive en la cuenta de Daniel (se guardó desde el chat el 2026-12-03), no en este repo. Aquí está solo su script, para que sea legible, tenga pruebas y viaje con el tronco.

- `scripts/analizar_precios.py`: revisa los precios de la caja en **solo lectura** (escalera contra las demás escuelas, tallas que bajan, 5/9, margen, precios raros, rebajas que no cuadran y productos.db). Con `--plan <carpeta fuera del repo>` deja `plan_normalizar.json` (solo sube) y `respaldo_precios.csv`.
- Quien escribe en la caja es `../cambio-precios-catalogo/scripts/aplicar_precios.py`, con vista previa, OK de Daniel y bitácora en `cambio_catalogo`.
- Pruebas: `pos_uniformes/tests/test_skill_precios_y_piezas.py`.

Related: [cambio-precios-catalogo](../cambio-precios-catalogo/SKILL.md) · [piezas-por-escuela](../piezas-por-escuela/README.md)
