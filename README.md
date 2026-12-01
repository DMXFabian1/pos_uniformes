# POS Uniformes

Sistema de punto de venta de una tienda de uniformes escolares en San Felipe, Gto.
Este archivo es la puerta de entrada a toda la documentación del repo.

> [!IMPORTANT]
> La rama viva es `chore/reorganizacion-repo`; `main` se quedó en julio de 2026.
> La documentación del día a día (flujos, sesiones, referencia rápida) vive en el
> vault de Obsidian de la Mac, fuera del repo, porque tiene datos privados. Este repo
> es público: nunca copiar notas del vault aquí.

## Por dónde empezar

- [POS Uniformes](pos_uniformes/README.md): instalar, correr y probar el POS en Mac y Windows.
- [Arquitectura del POS](pos_uniformes/docs/ARQUITECTURA.md): el mapa vigente del código.
- [Protocolo de cambios seguros](pos_uniformes/docs/protocolo_cambios.md): cómo hacer un cambio sin romper nada.
- [Documentación del POS](pos_uniformes/docs/README.md): índice de todos los documentos técnicos, por tema.
- [CLAUDE.md](CLAUDE.md): reglas para trabajar en el repo con Claude (ramas, pruebas, producción, precios).

## Carpetas

| Carpeta | Qué es | Leer primero |
|---|---|---|
| `pos_uniformes/` | El POS: caja, kiosko, API, Libreta móvil, afluencia y reportes | [README](pos_uniformes/README.md) |
| `Gestor_de_Inventarios/` | App vieja de inventario; aquí viven las reglas de precios, las guías y los generadores de tarifarios | [Guías y reglas de precios](Gestor_de_Inventarios/guias/README.md), [Generadores](Gestor_de_Inventarios/generadores/README.md) |
| `mapas_escuelas/` | Mapa interactivo de las escuelas | [README](mapas_escuelas/README.md) |
| `mapa_tienda/` | Mapa HTML de la tienda | `mapa_tienda/index.html` |
| `pwa/` | App móvil React (en pausa) | `pwa/package.json` |
| `otros_proyectos/` | Proyectos que no son el POS | [README](otros_proyectos/README.md) |
| `_archivo/` | Lo que ya no se usa, guardado por si acaso | [README](_archivo/README.md) |

## Otros documentos del POS

- [Checklist de operación](pos_uniformes/CHECKLIST_OPERACION.md): qué revisar antes y después de trabajar.
- [Instalación en Windows](pos_uniformes/WINDOWS_SETUP.md): paquete y build del `.exe`.
- [Afluencia](pos_uniformes/afluencia/README.md): conteo de personas por hora con las cámaras.
- [Sonidos para los avisos](pos_uniformes/assets/sonidos/LEEME.md): qué sonido usa cada aviso.
