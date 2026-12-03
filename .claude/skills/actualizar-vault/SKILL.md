---
name: actualizar-vault
description: Mantener al día el vault de Obsidian del POS (~/Documents/Obsidian Vault) después de un cambio de código, de precios o de una sesión de trabajo — qué nota tocar, cómo anotar, revisar enlaces con obsidian-notes y no filtrar secretos al repo público. Usar al cerrar una tarea, cuando Daniel diga "documenta esto", "actualiza Obsidian" o "revisa el vault".
---

# Actualizar el vault de Obsidian

Vault: `/Users/danielfabian/Documents/Obsidian Vault/`. Si la sesión no tiene acceso, pedir acceso a esa carpeta. El vault es la documentación viva y vive fuera del repo; la copia vieja `pos_uniformes/docs/obsidian/` se quitó del repo el 2026-11-19.

Desde el 2026-12-03 las notas no llevan número (el mapa de nombres viejo → nuevo está en `Cómo funciona la bóveda.md`), el vault va por áreas y el POS vive en `1 Tienda/POS Uniformes/`, con sus notas en carpetas por tema (`1 Empezar`, `2 Cómo está hecho`, `3 Vender y clientes`, `4 Dinero y empleadas`, `5 Inventario`, `6 Kiosko y avisos`, `7 Tableros y precios`, `8 Calidad`, `Bitácora`). En la tabla de abajo las notas van por **nombre**: buscar el archivo por nombre (`find … -name 'Sesión de Trabajo.md'`) en vez de armar la ruta, y no crear una nota con el mismo nombre en otra carpeta. Las reglas y el mapa de rutas están en `Cómo funciona la bóveda.md`, en la raíz del vault.

## Qué nota tocar

| Cambio | Nota |
|---|---|
| Cualquier sesión de trabajo | `Sesión de Trabajo.md`: estado actual y pendientes |
| Algo que ya llegó a la tienda (versión, migración, función nueva) | `Novedades y estado.md`: arriba, con fecha. La portada `Índice POS Uniformes` ya no lleva noticias: explica qué es el sistema y enlaza |
| Una palabra nueva de la tienda o un tema nuevo | El glosario y el mapa de `Cómo leer este vault.md`, la guía para quien llega nuevo |
| Servicio o flujo (ventas, apartados, caja, Libreta, nómina, Telegram, satélite, conteos, buzón…) | La nota del dominio; buscarla en `Índice POS Uniformes.md` |
| Tablas o migraciones nuevas | `Base de Datos.md`, más las migraciones pendientes de aplicar en la tienda |
| Precios o escuelas | `Historial de Sesiones de Precios.md` y, si cambia una regla, `Reglas de Precios.md` |
| IPs, rutas, PINs, comandos | `Referencia Rápida.md` (solo en el vault, nunca en el repo) |
| Deuda o pendiente nuevo | `Deuda Técnica.md` |
| Una decisión de Daniel (regla, precio, qué sí y qué no) | Una línea en `Registro de decisiones.md`: fecha, qué, por qué (con sus palabras) y enlace al detalle |
| Se cierra un mes | Su etapa en `Historia del proyecto.md`: el problema, qué se hizo, a dónde llegó y el enlace al historial del mes |
| Tema nuevo sin nota | Nota nueva `Título.md` (sin número; el nombre dice de qué trata y no puede repetirse) en la carpeta de su tema, enlazada desde `Índice POS Uniformes` |

## Cómo escribir

- Editar la sección vigente: **reemplazar** lo que quedó viejo en vez de solo agregar abajo. Las notas no deben volverse muros. Si `Sesión de Trabajo` se llena, mover lo cerrado a la nota del mes, `Historial de Sesiones AAAA-MM` (en `Bitácora/`); si el mes no existe, crearla y enlazarla desde el índice `Historial de Sesiones`.
- Fechar las afirmaciones que envejecen ("(2026-11-10)") y citar el commit corto cuando lo haya.
- Enlazar con wikilinks usando el nombre completo de la nota, por ejemplo `[[Referencia Rápida#Rutas en producción]]`; los nombres son únicos. Cerrar las notas nuevas con una línea `Related:`.
- Si el código contradice una nota, corregir la nota y decirlo.
- **Nunca** copiar contenido del vault al repo: el repo en GitHub es público y el vault tiene contraseñas y PINs.

## Revisar

Al terminar, cargar la skill `obsidian-notes` y correr su revisión sobre el vault. Reportar el antes y el después. Errores esperados: 0. El aviso de "carpetas sin índice" es falso para las carpetas que tienen `Índice …`.

Mostrar a Daniel un resumen de qué notas se cambiaron y en qué. Para borrar o archivar notas, preguntar antes.
