"""Códigos de motivo del motor de beneficios (T1).

Cada decisión del motor deja un código que explica por qué una línea llevó
(o no) un descuento, un abono o un ajuste. Los códigos son estables: la
fotografía de la venta (T2) los guarda y la sombra de M1b los compara.
"""

from __future__ import annotations

# ─── Rebajas (E7, C7, C13) ───
REBAJA_SIN_OTRO_BENEFICIO = "REBAJA_SIN_OTRO_BENEFICIO"
# Llegó una promo 3pz con el pants base rebajado (Daniel, 2026-11-12: «Sí,
# que no aplique»). El kiosko ya no la arma; si llega, queda registrada.
TRES_PZ_CON_PANTS_REBAJADO = "3PZ_CON_PANTS_REBAJADO"

# ─── Mayorista (C4, T9) ───
MAYOREO = "MAYOREO"
TRES_PZ_SIN_MAYOREO = "3PZ_SIN_MAYOREO"
MAYOREO_SIN_LINEAS_ELEGIBLES = "MAYOREO_SIN_LINEAS_ELEGIBLES"
MAYOREO_SIN_MONEDERO = "MAYOREO_SIN_MONEDERO"

# ─── Empleadas (C8, C9, R2, D1 del código) ───
EMPLEADA_NIVEL = "EMPLEADA_NIVEL"
TOPE_UNIFORME_10 = "TOPE_UNIFORME_10"
TRES_PZ_EMPLEADA_BASE = "3PZ_EMPLEADA_BASE"
TOPE_MES_AGOTADO = "TOPE_MES_AGOTADO"
EMPLEADA_BASE = "EMPLEADA_BASE"
OTRA_PERSONA_5 = "OTRA_PERSONA_5"
DESCUENTO_TICKET_REPARTIDO = "DESCUENTO_TICKET_REPARTIDO"
EMPLEADA_SIN_MONEDERO = "EMPLEADA_SIN_MONEDERO"
EMPLEADA_SIN_LEAL = "EMPLEADA_SIN_LEAL"

# ─── Gana el mayor ───
GANA_MAYOREO = "GANA_MAYOR(mayoreo)"
GANA_EMPLEADA = "GANA_MAYOR(empleada)"

# ─── Redondeo (R1, I8, D2) ───
REDONDEO_REPARTIDO = "REDONDEO_REPARTIDO"
REDONDEO_EXCEPCION_D2 = "REDONDEO_EXCEPCION_D2"

# ─── Monedero y Leal (C2, T9) ───
SALDO_REPARTIDO = "SALDO_REPARTIDO"
SIN_PROGRAMA = "SIN_PROGRAMA"
CLIENTE_INACTIVO = "CLIENTE_INACTIVO"
REBAJA_SIN_LEAL = "REBAJA_SIN_LEAL"
# La playera a $100 de la promo 3pz no genera Monedero (Daniel, 2026-11-13:
# «Solo la playera»). El pants base sí; Club/Leal no cambia.
TRES_PZ_PLAYERA_SIN_MONEDERO = "3PZ_PLAYERA_SIN_MONEDERO"

# ─── Tarjeta (T4) ───
COMISION_UNICA = "T4_COMISION_UNICA"
# Regla B (Daniel, 2026-11-12): el Monedero se gana sobre lo que deja la terminal.
MONEDERO_SIN_COMISION = "MONEDERO_SIN_COMISION"
# Daniel (2026-12-01): con tarjeta se gana la mitad del % del programa.
MONEDERO_MITAD_TARJETA = "MONEDERO_MITAD_TARJETA"

# ─── Sin conexión (C12) ───
SIN_CONEXION_SIN_MAYOREO = "SIN_CONEXION_SIN_MAYOREO"
SIN_CONEXION_SIN_SALDO = "SIN_CONEXION_SIN_SALDO"
SIN_CONEXION_EMPLEADA_BASE = "SIN_CONEXION_EMPLEADA_BASE"

# ─── Agrupación (Q6, P3) ───
LINEAS_AGRUPADAS = "LINEAS_AGRUPADAS_Q6"

# ─── Entrada rechazada (A2, auditoría M1a) ───
# No es un motivo de línea: es el código de `SkuConCategoriasIncompatibles`,
# para que la sombra de M1b registre la discrepancia sin tocar la venta.
SKU_CATEGORIAS_INCOMPATIBLES = "SKU_CATEGORIAS_INCOMPATIBLES"

# ─── A3 (Daniel, 11/11): mayoreo y empleada a la vez ───
# La pieza cupo en el tope y lo consumió (C8, C9, como hoy), pero el mayoreo
# le dio un % igual o mayor que el del nivel y es el que se cobró. Solo el
# mayoreo: desde 2026-11-19 la pieza que gana el QR no gasta tope.
TOPE_CONSUMIDO_CON_MAYOREO = "TOPE_CONSUMIDO_CON_MAYOREO"

# ─── QR de descuento de temporada (2026-11-16, `descuento_qr_service`) ───
DESCUENTO_QR = "DESCUENTO_QR"
GANA_QR = "GANA_MAYOR(qr_temporada)"
QR_SIN_MONEDERO = "QR_SIN_MONEDERO"
# Daniel, 2026-11-19 («¿La pieza de empleada con QR debe gastar su tope
# mensual?» → «No, que no cuente»). Para la empleada: «Esta pieza se cobró con
# el QR de temporada y no gasta tu tope del mes; lo que te queda sigue para tus
# otras piezas». Reemplaza a TOPE_CONSUMIDO_CON_QR (16/11), que la cobraba
# contra el tope. El mayoreo sigue con A3: ese sí gasta el tope. Si el QR
# empata con el nivel (y el mayoreo no gana) tampoco gasta: se cobra al mismo %
# con el QR (revisión del 19/11).
QR_NO_GASTA_TOPE = "QR_NO_GASTA_TOPE"
# Motivos del ticket: por qué el QR no se aplicó como se pidió.
QR_15_A_10 = "QR_15_A_10"                       # bajo $600 de ropa normal
QR_VENCIDO = "QR_VENCIDO"
QR_SIN_CONEXION = "QR_SIN_CONEXION"
QR_SIN_LINEAS_ELEGIBLES = "QR_SIN_LINEAS_ELEGIBLES"
