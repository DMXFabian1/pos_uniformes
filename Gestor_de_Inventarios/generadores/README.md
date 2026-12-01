# generadores

Los scripts que arman los tarifarios. Se mudaron aquí desde la raíz de `Gestor_de_Inventarios/` el 2026-12-01; lo que generan no cambió de lugar.

| Script | Qué hace |
|---|---|
| `generar_tarifarios_db.py` | Tarifarios por familia con los precios de la caja (solo lectura; requiere `POS_UNIFORMES_DB_HOST`). |
| `generar_tarifario_escuelas_db.py` | Tarifario por escuela con los precios de la caja. |
| `generar_tarifario_escuelas_vertical.py` | Versión vertical del de escuelas, con fotos de `fotos_escuelas/`. |
| `generar_indices_tarifario.py`, `generar_guia_tarifario.py`, `generar_juego_tarifario.py` | Índices, guía y juego completo a partir de los anteriores. |
| `generar_tarifarios.py`, `generar_tarifarios_html.py` | Versiones viejas con precios escritos en el código. |

Se corren desde `Gestor_de_Inventarios/`, por ejemplo `python3 generadores/generar_tarifarios_db.py`. Escriben en `Gestor_de_Inventarios/tarifarios/` y `Gestor_de_Inventarios/tarifarios_html/`, igual que antes.
