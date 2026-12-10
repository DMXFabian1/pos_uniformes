# piezas-por-escuela (scripts)

La skill «piezas-por-escuela» vive en la cuenta de Daniel (se guardó desde el chat el 2026-12-03), no en este repo. Aquí está solo su script, para que sea legible, tenga pruebas y viaje con el tronco.

- `scripts/piezas_por_escuela.py`: en **solo lectura**, cuántas piezas lleva el uniforme de cada escuela y cuáles (Dany lo aclaró el 2026-12-03). Sin opciones, la tabla de todos los uniformes: piezas, obligatorias, por grupo (Diario, Deportivo, otras) y cuántas lleva un niño y una niña. Con `--escuela`, el uniforme pieza por pieza (grupo, color, género, obligatoria u opcional, propia o general y de qué se arma un Pants 3pz o una Chamarra), más existencia, lo que le falta contra su nivel, vendido y conteo. Con `--pieza --nivel`, qué escuelas no tienen esa pieza; con `--existencias`, la tabla de existencia por escuela.
- No hace cuentas propias: usa `uniforme_service` (el uniforme armado, o la propuesta si la escuela no lo tiene), `conjunto_componente`, `escuela_piezas_service`, `hermanos_service` y `escuela_estado_service`, así que cuadra con la pantalla del uniforme, la matriz de Piezas, el alta y el mapa.
- Pruebas: `pos_uniformes/tests/test_skill_precios_y_piezas.py`.

Related: [analisis-ventas](../analisis-ventas/SKILL.md) · [alta-productos](../alta-productos/SKILL.md) · [analisis-precios](../analisis-precios/README.md)
