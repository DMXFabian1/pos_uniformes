# piezas-por-escuela (scripts)

La skill «piezas-por-escuela» vive en la cuenta de Daniel (se guardó desde el chat el 2026-12-03), no en este repo. Aquí está solo su script, para que sea legible, tenga pruebas y viaje con el tronco.

- `scripts/piezas_por_escuela.py`: en **solo lectura**, qué piezas tiene cada escuela y cuántas hay. Sin opciones, la tabla de todas; con `--escuela`, la ficha de una (pieza por pieza, lo que le falta contra su nivel, vendido, conteo y lo que pidieron y no había); con `--pieza --nivel`, qué escuelas no tienen esa pieza.
- No hace cuentas propias: usa `escuela_piezas_service`, `hermanos_service` y `escuela_estado_service`, así que cuadra con la matriz de Piezas, el alta y el mapa.
- Pruebas: `pos_uniformes/tests/test_skill_precios_y_piezas.py`.

Related: [analisis-ventas](../analisis-ventas/SKILL.md) · [alta-productos](../alta-productos/SKILL.md) · [analisis-precios](../analisis-precios/README.md)
