"""Las reglas de los conteos de inventario, todas en un solo lugar.

Hasta el 2026-12-03 estos números y decisiones vivían regados en ocho
archivos (servicios y pantallas), y algunos se parecían sin ser iguales
(7, 14 y 90 días). Aquí quedan juntos, con su nombre, para que se puedan
leer de una sentada y cambiar en un solo lugar. Cada uno trae la fecha y
el porqué de la decisión de Daniel.

Este archivo es **puro**: sin Qt, sin base de datos y sin importar nada del
programa, para que cualquier módulo lo pueda usar sin vueltas. Los módulos
de antes siguen ofreciendo los mismos nombres (por ejemplo
`conteo_service.DIAS_VIGENCIA_DEFAULT` o `conteo_mapa_service.semaforo`),
pero ahora los toman de aquí. `tests/conteo/test_conteo_reglas.py` vigila que
nadie vuelva a escribir su propio número.

Lo que hace cada regla no cambió al juntarlas (paso 1 del camino B del
rediseño de Conteos, 2026-12-03).
"""

from __future__ import annotations

# ─── Vigencia: cuándo un conteo ya se venció ─────────────────────────────

#: Días que dura buena una talla contada si su escuela no tiene vigencia
#: propia (`config_conteo_escuela.dias_vigencia`) y para los básicos sin
#: configurar (`configuracion_negocio.dias_vigencia_basicos`). 2026-05-26.
DIAS_VIGENCIA_DEFAULT = 90


def requiere_conteo(dias_desde_conteo: int | None, dias_vigencia: int) -> bool:
    """Una talla pide conteo si nunca se contó o si ya cumplió su vigencia.

    El día en que se cumple la vigencia ya cuenta como vencida (`>=`)."""
    if dias_desde_conteo is None:
        return True
    return dias_desde_conteo >= dias_vigencia


#: Calendario de conteos: faltando esto o menos para vencer, la escuela se
#: pinta en ámbar («por vencer») en lugar de verde.
DIAS_POR_VENCER = 7


# ─── Al elegir qué contar ────────────────────────────────────────────────

#: Contada hace menos de esto: no se ofrece al empezar ni al imprimir, salvo
#: con «Ver todas» (kiosko y celular). Lo pidieron las empleadas, 2026-09-13.
DIAS_RECIEN_CONTADA = 14

#: Al elegir una escuela contada hace menos de esto, el selector avisa
#: «Ojo: ya se contó…, ¿de verdad hace falta otra vez?». 2026-09-13.
DIAS_AVISO_YA_CONTADA = 7


# ─── Al revisar un conteo (solo el dueño) ────────────────────────────────

#: Desde aquí, «Revisar conteo» muestra el aviso ámbar: conviene recontar
#: antes de corregir, porque desde entonces ya se vendió. 2026-11-15.
DIAS_AVISO_VIEJO = 7

#: Desde aquí, el botón de corregir dice la edad del conteo. 2026-11-15.
DIAS_BOTON_VIEJO = 14


# ─── El semáforo: una sola regla para kiosko, mapa, panel y celular ──────

#: Estado de una talla.
AL_DIA, VIEJA, NUNCA = "al_dia", "vieja", "nunca"

#: Color de algo que se cuenta (una escuela, un tipo de básicos, una prenda).
ROJO, AMBAR, VERDE = "rojo", "ambar", "verde"


def semaforo(en_rojo: int, faltan: int, *, nunca: int = 0, tallas: int = 0) -> str:
    """Cómo va algo que se cuenta: una escuela, un tipo de básicos, lo que sea.

    `rojo` en dos casos, y los dos quieren decir *"aquí no sabemos qué hay"*:
      - el sistema cree que hay **menos que nada** (se vendió sin contar), o
      - **nunca se ha contado** ni una talla, así que el número nunca fue
        verificado por nadie (Daniel, 2026-09-22).
    `ambar` = le falta contarse: ya venció, o se contó a medias.
    `verde` = contado y al día.

    Si cada pantalla decidiera su color, una escuela saldría roja en una y
    gris en otra, que es lo que pasaba en el kiosko hasta el 2026-09-22.
    """
    if en_rojo:
        return ROJO
    if tallas and nunca >= tallas:
        return ROJO
    if faltan:
        return AMBAR
    return VERDE


# El orden de «Te toca contar» (`conteo_jornada_service.lo_que_toca`), para
# leerlo aquí aunque el cálculo viva allá porque necesita los datos:
#   1. lo que está en rojo (se vendió sin contar), de lo más rojo a lo menos;
#      entra aunque se haya contado ayer (2026-09-22);
#   2. lo empezado, de lo que menos falta a lo que más;
#   3. lo vencido entero, de lo más viejo a lo más nuevo;
#   4. lo que nunca se ha contado, por nombre.
#   Lo que alguien está contando ahora no entra.


# ─── Qué se cuenta ───────────────────────────────────────────────────────

#: Piezas que no se cuentan sueltas: se arman de sus componentes (Pants 3pz =
#: Pants 2pz + playera; la Chamarra sale del conjunto).
TIPOS_VIRTUALES = frozenset({"Pants 3pz", "Chamarra"})

#: Lo que NO es uniforme y por eso no entra a básicos (misma lista que el
#: formulario de catálogo usa para "ropa normal": ui/helpers/categorias_catalogo).
#: En minúsculas: se compara contra categoría y tipo de prenda. 2026-09-20:
#: básico = todo producto general de uniforme, menos esto.
CATEGORIAS_ROPA_NORMAL = frozenset({
    "ropa casual", "casual", "calzado", "accesorios", "temporada", "ropa interior", "interior", "pijamas", "descanso", "deportivo casual", "formal",
})

#: "Productos básicos" (sin escuela) se tratan como una entidad más en el
#: calendario. Usan este id-centinela (no hay Escuela con id 0) y este nombre.
ESCUELA_ID_BASICOS = 0
NOMBRE_BASICOS = "Productos básicos"


# ─── Quién puede qué ─────────────────────────────────────────────────────

#: El gafete del dueño. Solo él revisa, aplica, descarta y reasigna; además
#: de pasar el gafete, Conteos le pide su PIN (2026-11-19). Cualquiera con
#: gafete puede contar, seguir y terminar una jornada (2026-09-13).
DUENO_CODE = "VEND-1"

#: Marca en `notas` de una jornada que el dueño descartó (sin aplicar).
DESCARTADA = "descartada"
