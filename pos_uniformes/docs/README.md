# Documentación del POS

Índice de los documentos técnicos del POS, por tema. Lo vigente del día a día
(flujos detallados, sesiones de trabajo, referencia rápida) vive en el vault de
Obsidian, fuera del repo. Si un documento de aquí contradice al código, gana el código.

## Empezar aquí

- [Arquitectura del POS](ARQUITECTURA.md): mapa vigente del código, programas, capas y pruebas. Leer antes de cualquier cambio.
- [Protocolo de cambios seguros](protocolo_cambios.md): reglas para tocar el código sin romper nada.

## Caja y ventas

- [Origen de la venta](subflujo_caja_origen_venta.md): cómo se atribuye a quién se debe una venta.
- [Cliente y descuento](subflujo_caja_cliente_descuento.md): qué beneficio se ve y se aplica al enlazar un cliente.
- [Cambio de cliente con carrito](subflujo_caja_cambio_cliente.md): qué pasa si se escanea otro cliente a media venta.
- [Promo manual fallida o cancelada](subflujo_caja_promo_manual_cancelada.md): cuando la autorización de una promo no pasa.
- [Venta confirmada y nota final](subflujo_caja_venta_confirmada.md): qué pasa al confirmar el cobro.
- [Ticket de venta](subflujo_ticket_venta.md): cómo se arma el ticket y qué anomalías vigilar.
- [Política de redondeo de efectivo](politica_redondeo_efectivo.md): propuesta, todavía no aplicada.

## Empleadas

- [Empleadas, atribución y comisiones](empleadas_y_comisiones.md): diseño del módulo de empleadas.
- [Descansos y vacaciones](descansos_y_vacaciones.md): entrega del 2026-10-12.

## Inventario, catálogo y costos

- [Conteo por SKU y recordatorios](conteo_por_sku_y_recordatorios.md): mejora futura para sugerir reconteos.
- [Plantillas por patrón](plantillas_por_patron.md): patrones de nombre y talla del catálogo.
- [Costos de proveedores](costos_proveedores.md): lo que se paga por prenda y el margen.
- Reglas y guías de precios: viven en [Gestor_de_Inventarios/guias](../../Gestor_de_Inventarios/guias/README.md).
- `tarifarios/`: tarifarios impresos (PDF, Word, HTML) que salen de los [generadores](../../Gestor_de_Inventarios/generadores/README.md).

## Kiosko, impresión y etiquetas

- [Satélite: consulta y caché local](satelite_consulta_y_cache_local.md): cómo el kiosko trabaja con y sin red.
- [Arquitectura de impresión](arquitectura_impresion.md): una PC con impresoras y estaciones que encolan trabajos.
- [Pruebas del despachador al satélite](PRUEBAS_DESPACHADOR_SATELITE.md): guía para validar la impresión en Windows.
- [Etiquetas en Windows](etiquetas_windows.md): estado de la generación de etiquetas.

## Libreta móvil, respaldos y operación

- [La Libreta en casa](pwa_casa.md): consulta desde casa y la llave de sesiones.
- [Estrategia de respaldos automáticos](estrategia_respaldos_automaticos.md): cómo se protege y recupera la base.

## Histórico

- [Docs históricos](_historico/README.md): planes, checklists y mapas de marzo a julio de 2026. Ya no describen el código.

Up: [POS Uniformes](../../README.md)
