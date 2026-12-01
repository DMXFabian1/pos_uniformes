#!/usr/bin/env python3
"""Aplica un plan de catálogo por el motor del alta del POS (alta_prenda_service).

Las altas pasan por `services/prenda/alta_prenda_service.py`, el mismo motor que usa
la pantalla «Nueva prenda»: revisa valores (nada se crea sin confirmar), arma
el nombre, crea prenda y tallas, la liga al uniforme, propone o completa la
receta (Pants 3pz / Chamarra) sin pisar una que ya existe, da entrada a lo que
llegó como ENTRADA normal y deja en la bitácora el origen («Claude (skill
alta-productos) · modelo: …» o «Copia de escuela: A → B · modelo: …»).

TODO el plan va en UNA transacción: si algo falla, no se guarda nada, y en el
ensayo los SKU que se ven son los que de verdad quedarían.
Por defecto es ENSAYO (ROLLBACK). Solo con --aplicar hace COMMIT.

Uso (desde la raíz del repo):
    python .claude/skills/alta-productos/scripts/aplicar_alta.py plan.json [otro.json ...]
    ... --aplicar                       # guarda
    ... --env-file /ruta/pos_uniformes.env   # p. ej. la caja (ver CLAUDE.md)
    ... --db-url postgresql+psycopg://...
    python .claude/skills/alta-productos/scripts/aplicar_alta.py --ver malboro   # solo lee: la
                                        # prenda (por partes del nombre) con SKU, talla, color,
                                        # precio y existencia de cada talla

Cada archivo trae UN spec o una LISTA de specs. Un spec puede tener cualquiera
de estos bloques (los nombres de catálogo deben EXISTIR tal cual; aquí no se crean):

  Alta de producto nuevo:
  {"producto": {"nombre": "Pants 2pz Deportivo",          # SIN la escuela: el POS la agrega
                "categoria": "Deportivo", "marca": "Sin marca",
                "escuela": "Técnica 18 (San Bartolo)",     # o null para producto general
                "tipo_prenda": "Deportivo", "tipo_pieza": "Pants 2pz",
                "nivel_educativo": "Secundaria", "atributo": "Deportivo",
                "genero": "Unisex", "escudo": "Con Escudo", "ubicacion": null, "descripcion": null},
   "color": "Sin color",
   "variantes": [{"talla": "10", "precio": 650}, {"talla": "12", "precio": 650, "costo": 400, "llegan": 5}],
   "uniforme": {"grupo": "Deportivo", "orden": 2},          # opcional; sin él se liga con su grupo;
                                                            # false = no ligar
   "modelo": "Pants 2pz Deportivo Otra Escuela",            # opcional, para la bitácora
   "origen": "Copia de escuela: A → B",                     # opcional (si no, --origen)
   "confirmados": ["Valor nuevo"]}                          # solo si Daniel aprobó crearlo

  Ligar productos que YA existen al uniforme de una escuela:
  {"escuela": "Ignacio Allende (Jaral)",
   "ligar_al_uniforme": [{"producto": "Falda Escoces", "grupo": "Diario", "orden": 9}]}

  (en "ligar_al_uniforme" y "editar" se puede usar "producto_id" en vez de "producto")

  Editar productos que YA existen (color de todas sus tallas y/o nombre):
  {"editar": [{"producto": "Chaleco Rojo Ignacio Allende (Jaral)",   # nombre completo actual
               "color": "Azul",                                     # opcional
               "nombre": "Chaleco Azul"}]}                          # opcional, SIN escuela

Al editar se conservan SKU, talla, precio, costo_referencia y stock_mínimo
(actualizar_variante los sobrescribe si no se le pasan) y todos los campos del
producto (actualizar_producto también).

  Agregar tallas a una prenda que YA existe (p. ej. «Infantil» a la Chamarra Yellowstone):
  {"agregar_tallas": [{"producto_id": 671,               # o "producto": nombre completo actual
                       "color": "Surtido",              # opcional: si la prenda tiene un solo color, ese
                       "tallas": [{"talla": "Infantil", "precio": 289, "costo": 150}],
                       "confirmados": ["Talla nueva"]}]} # solo si Daniel aprobó una talla que no existe

  - Va por CatalogService.crear_variante con SKU automático (el siguiente libre
    de la secuencia, no el consecutivo de la prenda) y la bitácora queda
    «Claude (skill alta-productos) · talla agregada», firmada por el ADMIN.
  - Sin color y con varios colores en la prenda: ERROR (hay que decir cuál).
    Un color que la prenda no usa (GD Rojo en una prenda Surtido) solo se avisa.
  - Si la talla con ese color YA existe: ERROR con su SKU, precio y existencia
    (si llegaron piezas, es la skill entradas-inventario, no una talla nueva).
    Si está dada de baja, el ERROR lo dice: se reactiva en el POS.
  - La talla se escribe como ya está en la base (si la base dice «Única» y no
    «Unitalla», «uni» se guarda «Única»). Una que ninguna talla usa («Niño»)
    es ERROR salvo que venga en "confirmados", y se sugiere la que sí existe
    (Niño/Niña/Kids → Infantil, Joven → Juvenil, Uni/Única → Unitalla,
    Señora → Dama).
  - Un precio fuera del rango de las demás tallas de la prenda solo se avisa.
    Más de dos decimales es ERROR.
  - NO da existencia: "llegan"/"stock"/"cantidad"/"piezas" aquí es ERROR. Las
    piezas se capturan después con entradas-inventario (conteo o llegada).
  - Solo se leen producto_id/producto, color, tallas y confirmados (y en cada
    talla: talla, precio, costo). Otra clave («colr») es ERROR, no se ignora.
  - Se revisa contra la base ANTES de escribir nada: un "editar" de color en el
    mismo plan no se ve aquí (poner el color explícito).
"""
from __future__ import annotations

import argparse
import difflib
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import _comun

BLOQUES = ("producto", "ligar_al_uniforme", "editar", "agregar_tallas")

#: Cómo dice Daniel una talla → cómo está en la base (clave ya normalizada:
#: sin acentos ni mayúsculas). Solo se SUGIERE: si lo escrito no existe, se
#: pregunta. «Niño» para la Yellowstone era «Infantil» (2026-11-29).
SINONIMOS_TALLA_SKILL = {
    "nino": "Infantil", "nina": "Infantil", "ninos": "Infantil", "ninas": "Infantil",
    "kids": "Infantil", "kid": "Infantil", "infantil": "Infantil",
    "joven": "Juvenil", "jovenes": "Juvenil", "juvenil": "Juvenil",
    "uni": "Unitalla", "unica": "Unitalla", "talla unica": "Unitalla", "unitalla": "Unitalla",
    "senora": "Dama", "senoras": "Dama", "dama": "Dama",
}

ORIGEN_TALLA = "talla agregada"
#: Claves que piden existencia: agregar_tallas no la da (va con entradas-inventario).
SIN_EXISTENCIA = ("llegan", "stock", "existencia", "piezas", "cantidad", "cantidades", "hay", "conteo")
#: Lo único que se lee de cada bloque y de cada talla: lo demás es ERROR (una
#: clave mal escrita, «colr», no se ignora en silencio).
CLAVES_BLOQUE = ("producto_id", "producto", "color", "tallas", "confirmados")
CLAVES_TALLA = ("talla", "precio", "costo")


def leer_specs(rutas: list[Path]) -> list[dict]:
    specs: list[dict] = []
    for ruta in rutas:
        data = json.loads(ruta.read_text(encoding="utf-8"))
        specs.extend(data if isinstance(data, list) else [data])
    return specs


def validar(spec: dict, i: int) -> None:
    if not isinstance(spec, dict):
        raise SystemExit(f"ERROR: el spec #{i} debe ser un objeto JSON {{…}}, no {type(spec).__name__}.")
    if not any(spec.get(k) for k in BLOQUES):
        raise SystemExit(f"ERROR: el spec #{i} no trae 'producto', 'ligar_al_uniforme', 'editar' ni 'agregar_tallas'.")
    if spec.get("producto") and not spec.get("variantes"):
        raise SystemExit(f"ERROR: el spec #{i} trae producto pero no variantes.")


# ── agregar_tallas ─────────────────────────────────────────────────────────

@dataclass
class TallaNueva:
    producto: object
    talla: str
    color: str
    precio: Decimal
    costo: Decimal | None = None
    spec: int = 0          # índice del spec que la pidió
    sku: str = ""          # el real, al crearla


@dataclass
class PlanTallas:
    tallas: list[TallaNueva] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)


def _dinero(valor) -> str:
    """$289, o $300.56 si lleva centavos (para que el ensayo enseñe lo que se guarda)."""
    d = Decimal(valor)
    return f"${d:,.0f}" if d == d.to_integral_value() else f"${d:,.2f}"


def _lista_de_textos(valor) -> list[str] | None:
    """"confirmados" como lista de textos (o un texto suelto); None si no tiene esa forma."""
    if valor in (None, ""):
        return []
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list) and all(isinstance(v, str) for v in valor):
        return valor
    return None


def resolver_talla(escrita: str, usos: dict[str, int], confirmados: set[str]) -> tuple[str | None, str | None, str | None]:
    """La talla como se guarda: (talla, aviso, error).

    Primero la forma única del POS (Uni → Unitalla, Ch → CH); luego la
    escritura que ya usa la base (infantil → Infantil). Si ninguna talla de la
    base la usa, es error salvo que esté en `confirmados`, y se sugiere la que
    sí existe (sinónimos de la skill y parecidas)."""
    from pos_uniformes.services.catalogo import catalogo_valores_service as valores

    limpia = valores.limpiar(escrita)
    if not limpia:
        return None, None, "Hay una talla vacía."
    oficial = valores.forma_oficial_talla(limpia)
    por_clave: dict[str, list[str]] = {}
    for valor in usos:
        por_clave.setdefault(valores.normalizar(valor), []).append(valor)
    existentes = por_clave.get(valores.normalizar(oficial), []) or por_clave.get(valores.normalizar(limpia), [])
    if not existentes and oficial != limpia:
        # La forma única no está, pero sí otra escritura de lo mismo (la base
        # guarda «Única» y no «Unitalla»): se usa la de la base.
        existentes = [v for v in usos if valores.forma_oficial_talla(v) == oficial]
    if existentes:
        talla = oficial if oficial in existentes else max(existentes, key=lambda v: usos.get(v, 0))
        aviso = f"La talla «{limpia}» se guarda como «{talla}» (así está en la base)." if talla != limpia else None
        return talla, aviso, None
    if valores.normalizar(limpia) in confirmados or valores.normalizar(oficial) in confirmados:
        return oficial, f"Se crea la talla «{oficial}»: ninguna otra prenda la usa (confirmada).", None

    sugerencias: list[str] = []
    destino = SINONIMOS_TALLA_SKILL.get(valores.normalizar(limpia))
    if destino:
        sugerencias.extend(por_clave.get(valores.normalizar(destino), []))
    rev = valores.revisar_valor(valores.CAMPO_TALLA, oficial, usos)
    sugerencias.extend(p.valor for p in rev.sugerencias)
    if not sugerencias:
        sugerencias.extend(difflib.get_close_matches(oficial, list(usos), n=2, cutoff=0.6))
    vistas: list[str] = []
    for s in sugerencias:
        if s not in vistas:
            vistas.append(s)
    pista = ", ".join(f"«{s}» (en {usos.get(s, 0)} talla{'' if usos.get(s, 0) == 1 else 's'})" for s in vistas[:3])
    texto = f"La talla «{limpia}» no la usa ninguna prenda de la base."
    if pista:
        texto += f" ¿Es {pista}?"
    texto += ' Si de verdad es nueva y Daniel lo aprobó, ponla en "confirmados".'
    return None, None, texto


def resolver_color(escrito: str, usos: dict[str, int], confirmados: set[str]) -> tuple[str | None, str | None, str | None]:
    """El color como ya está en la base: (color, aviso, error)."""
    from pos_uniformes.services.catalogo import catalogo_valores_service as valores

    oficial = valores.forma_oficial_color(escrito)
    if not oficial:
        return None, None, "El color está vacío."
    iguales = [v for v in usos if valores.normalizar(v) == valores.normalizar(oficial)]
    if iguales:
        color = oficial if oficial in iguales else max(iguales, key=lambda v: usos.get(v, 0))
        return color, (f"El color «{escrito}» se guarda como «{color}»." if color != escrito else None), None
    if valores.normalizar(oficial) in confirmados or valores.normalizar(escrito) in confirmados:
        return oficial, f"Se crea el color «{oficial}» (confirmado).", None
    return None, None, valores.revisar_valor(valores.CAMPO_COLOR, oficial, usos).texto_pregunta() + \
        ' Usa el que ya existe o ponlo en "confirmados" si Daniel lo aprobó.'


def buscar_producto(session, conf: dict):
    """(producto, error). Por `producto_id` o nombre exacto; si no, sugiere parecidos."""
    from sqlalchemy import select

    from pos_uniformes.database.models import Producto
    from pos_uniformes.services.catalogo import catalogo_valores_service as valores

    if conf.get("producto_id") not in (None, ""):
        crudo = conf["producto_id"]
        try:
            ident = int(crudo)
        except (TypeError, ValueError):
            ident = None
        if isinstance(crudo, bool) or ident is None or str(ident) != str(crudo).strip():
            return None, f'"producto_id" debe ser un número entero («{crudo}»). Para buscar por nombre usa "producto".'
        prod = session.get(Producto, ident)
        if prod is None:
            return None, f"El producto id {ident} no existe."
        return prod, None
    if not isinstance(conf.get("producto"), (str, type(None))):
        return None, f'"producto" debe ser el nombre de la prenda («{conf.get("producto")}»).'
    nombre = valores.limpiar(conf.get("producto"))
    if not nombre:
        return None, 'Falta "producto_id" o "producto".'
    prod = session.scalar(select(Producto).where(Producto.nombre == nombre))
    if prod is not None:
        return prod, None
    nombres = [str(n) for n in session.scalars(select(Producto.nombre).where(Producto.activo.is_(True))).all()]
    clave = valores.normalizar(nombre)
    por_clave = {valores.normalizar(n): n for n in nombres}
    if clave in por_clave:  # solo cambian mayúsculas o acentos
        parecidos = [por_clave[clave]]
    else:
        parecidos = [por_clave[k] for k in difflib.get_close_matches(clave, list(por_clave), n=3, cutoff=0.6)]
        parecidos += [n for n in nombres if clave in valores.normalizar(n) and n not in parecidos][:3]
    texto = f"El producto «{nombre}» no existe con ese nombre exacto."
    if parecidos:
        texto += " ¿Es " + " / ".join(f"«{p}»" for p in parecidos[:3]) + "? (o usa \"producto_id\")"
    return None, texto


def planear_tallas(session, specs: list[dict]) -> PlanTallas:
    """Revisa TODOS los bloques agregar_tallas sin escribir nada."""
    from sqlalchemy import select

    from pos_uniformes.database.models import ConjuntoComponente, Variante
    from pos_uniformes.services.catalogo import catalogo_valores_service as valores

    plan = PlanTallas()
    usos_talla = valores.contar_usos(session, valores.CAMPO_TALLA)
    usos_color = valores.contar_usos(session, valores.CAMPO_COLOR)
    vistas: set[tuple] = set()
    forma = '{"agregar_tallas": [{"producto_id": 671, "tallas": [{"talla": "Infantil", "precio": 289}]}]}'
    for i_spec, spec in enumerate(specs):
        bloques = spec.get("agregar_tallas")
        if not bloques:
            continue
        if not isinstance(bloques, list) or not all(isinstance(b, dict) for b in bloques):
            plan.errores.append(f'"agregar_tallas" debe ser una lista de bloques, así: {forma}')
            continue
        conf_spec = _lista_de_textos(spec.get("confirmados"))
        if conf_spec is None:
            plan.errores.append('"confirmados" debe ser una lista de textos, p. ej. ["Niño"].')
            continue
        confirmados_spec = {valores.normalizar(c) for c in conf_spec}
        for conf in bloques:
            prod, error = buscar_producto(session, conf)
            if error:
                plan.errores.append(error)
                continue
            nombre = prod.nombre
            if not prod.activo:
                plan.errores.append(f"{nombre}: la prenda está dada de baja. Reactívala en el POS antes de agregarle tallas.")
                continue
            for clave in conf:
                if clave in SIN_EXISTENCIA:
                    plan.errores.append(
                        f'{nombre}: agregar_tallas no da existencia («{clave}»). Quítalo y captura las piezas '
                        "después con la skill entradas-inventario (conteo o llegada)."
                    )
                elif clave not in CLAVES_BLOQUE:
                    plan.errores.append(
                        f'{nombre}: no conozco «{clave}» en agregar_tallas. Solo van {", ".join(CLAVES_BLOQUE)}.'
                    )
            tallas = conf.get("tallas") or []
            if not tallas:
                plan.errores.append(f'{nombre}: falta "tallas" (lista de {{"talla", "precio"}}).')
                continue
            if not isinstance(tallas, list) or not all(isinstance(t, dict) for t in tallas):
                plan.errores.append(
                    f'{nombre}: "tallas" debe ser una lista de {{"talla": …, "precio": …}}, no {json.dumps(tallas, ensure_ascii=False)}.'
                )
                continue
            conf_bloque = _lista_de_textos(conf.get("confirmados"))
            if conf_bloque is None:
                plan.errores.append(f'{nombre}: "confirmados" debe ser una lista de textos, p. ej. ["Niño"].')
                continue
            if not isinstance(conf.get("color"), (str, type(None))):
                plan.errores.append(f'{nombre}: "color" debe ser un texto («{conf.get("color")}»).')
                continue
            confirmados = confirmados_spec | {valores.normalizar(c) for c in conf_bloque}
            todas = session.scalars(select(Variante).where(Variante.producto_id == prod.id)).all()
            activas = [v for v in todas if v.activo]

            color_escrito = valores.limpiar(conf.get("color"))
            if color_escrito:
                color, aviso, error = resolver_color(color_escrito, usos_color, confirmados)
                if aviso:
                    plan.avisos.append(f"{nombre}: {aviso}")
                if error:
                    plan.errores.append(f"{nombre}: {error}")
                    continue
                propios = sorted({v.color for v in activas})
                if propios and valores.normalizar(color) not in {valores.normalizar(c) for c in propios}:
                    plan.avisos.append(
                        f"{nombre}: la prenda solo tiene {', '.join(propios)}; la talla nueva queda en {color}. "
                        "Revisa que Daniel quiera otro color."
                    )
            else:
                colores = sorted({v.color for v in activas})
                if len(colores) == 1:
                    color = colores[0]
                elif not colores:
                    plan.errores.append(f'{nombre}: no tiene tallas activas para saber el color. Pon "color".')
                    continue
                else:
                    plan.errores.append(
                        f'{nombre}: tiene varios colores ({", ".join(colores)}). Di de qué color es la talla nueva ("color").'
                    )
                    continue

            precios = [Decimal(v.precio_venta) for v in activas if v.precio_venta is not None]
            if session.scalar(select(ConjuntoComponente.id).where(ConjuntoComponente.conjunto_id == prod.id).limit(1)):
                plan.avisos.append(
                    f"{nombre}: es un conjunto (se arma de sus piezas). La talla nueva necesita la misma talla en cada pieza."
                )
            for t in tallas:
                for clave in t:
                    if clave in SIN_EXISTENCIA:
                        plan.errores.append(
                            f'{nombre} · {t.get("talla")}: agregar_tallas no da existencia («{clave}»). Quítalo y '
                            "captura las piezas después con la skill entradas-inventario (conteo o llegada)."
                        )
                    elif clave not in CLAVES_TALLA:
                        plan.errores.append(
                            f'{nombre} · {t.get("talla")}: no conozco «{clave}» en una talla. '
                            f'Solo van {", ".join(CLAVES_TALLA)}.'
                        )
                escrita = valores.limpiar(t.get("talla"))
                # Primero las tallas de ESTA prenda, aunque estén dadas de baja:
                # así una talla de baja dice «ya existe… reactívala» y no «no la usa nadie».
                def _claves(texto: str) -> set[str]:
                    return {valores.normalizar(texto), valores.normalizar(valores.forma_oficial_talla(texto))}

                propia = next((v for v in todas if escrita and _claves(v.talla) & _claves(escrita)), None)
                if propia is not None:
                    talla = valores.limpiar(propia.talla)
                else:
                    talla, aviso, error = resolver_talla(escrita, usos_talla, confirmados)
                    if aviso:
                        plan.avisos.append(f"{nombre}: {aviso}")
                    if error:
                        plan.errores.append(f"{nombre}: {error}")
                        continue
                try:
                    precio = Decimal(str(t.get("precio")))
                except (InvalidOperation, ValueError):
                    precio = None
                if precio is None or not precio.is_finite() or precio <= 0:
                    plan.errores.append(f'{nombre} · {talla}: falta el precio o es $0 («{t.get("precio")}»).')
                    continue
                if precio != precio.quantize(Decimal("0.01")):
                    plan.errores.append(f'{nombre} · {talla}: el precio lleva más de dos decimales («{t.get("precio")}»).')
                    continue
                costo = None
                if t.get("costo") not in (None, ""):
                    try:
                        costo = Decimal(str(t["costo"]))
                    except (InvalidOperation, ValueError):
                        costo = Decimal(-1)
                    if not costo.is_finite() or costo < 0:
                        plan.errores.append(f'{nombre} · {talla}: el costo no puede ser negativo («{t["costo"]}»).')
                        continue

                clave_t = valores.normalizar(talla)
                clave_c = valores.normalizar(color)
                ya = next((v for v in todas if valores.normalizar(v.talla) == clave_t
                           and valores.normalizar(v.color) == clave_c), None)
                if ya is not None:
                    if ya.activo:
                        plan.errores.append(
                            f"{nombre}: ya existe: {ya.sku} {ya.talla} {ya.color} {_dinero(ya.precio_venta)}, "
                            f"existencia {ya.stock_actual}; si llegaron piezas, es entradas-inventario "
                            "(conteo o llegada), no una talla nueva."
                        )
                    else:
                        plan.errores.append(
                            f"{nombre}: ya existe pero está dada de baja: {ya.sku} {ya.talla} {ya.color} "
                            f"{_dinero(ya.precio_venta)}. Reactívala en el POS en vez de crear otra."
                        )
                    continue
                if (prod.id, clave_t, clave_c) in vistas:
                    plan.errores.append(f"{nombre}: la talla {talla} {color} está dos veces en el plan.")
                    continue
                vistas.add((prod.id, clave_t, clave_c))

                if precios and not (min(precios) <= precio <= max(precios)):
                    plan.avisos.append(
                        f"{nombre} · {talla}: {_dinero(precio)} queda fuera del rango de las demás tallas "
                        f"({_dinero(min(precios))} a {_dinero(max(precios))}). Revisa que sea el precio que dijo Daniel."
                    )
                plan.tallas.append(TallaNueva(prod, talla, color, precio, costo, spec=i_spec))
    return plan


def ver_prendas(session, texto: str, limite: int = 8) -> int:
    """Solo lectura: prendas cuyo nombre trae TODAS las palabras de `texto`
    (sin acentos ni mayúsculas; «malboro», «yellow stone»), con sus tallas
    (SKU, talla, color, precio, existencia). Si no hay, las más parecidas."""
    from sqlalchemy import select

    from pos_uniformes.database.models import Producto, Variante
    from pos_uniformes.services.catalogo import catalogo_valores_service as valores

    productos = session.scalars(select(Producto).order_by(Producto.nombre)).all()
    palabras = valores.normalizar(texto).split()
    if not palabras:
        print("ERROR: --ver necesita un texto (p. ej. --ver malboro).")
        return 2

    def clave(p) -> str:
        return valores.normalizar(p.nombre)

    hallados = [p for p in productos if all(w in clave(p) for w in palabras)]
    if not hallados:  # «yellow stone» → «Yellowstone»: probar sin espacios y por parecido
        junto = "".join(palabras)
        hallados = [p for p in productos if junto in clave(p).replace(" ", "")]
    if not hallados:
        por_clave = {clave(p): p for p in productos}
        hallados = [por_clave[k] for k in difflib.get_close_matches(valores.normalizar(texto), list(por_clave), n=3, cutoff=0.5)]
        if hallados:
            print(f"Ninguna prenda trae «{texto}» en el nombre. Las más parecidas:")
    if not hallados:
        print(f"Ninguna prenda se parece a «{texto}».")
        return 1
    if len(hallados) > limite:
        print(f"{len(hallados)} prendas traen «{texto}»; se enseñan {limite}. Afina el texto.")
    for p in hallados[:limite]:
        baja = "  (DADA DE BAJA)" if not p.activo else ""
        print(f"\n#{p.id}  {p.nombre}{baja}")
        variantes = session.scalars(select(Variante).where(Variante.producto_id == p.id).order_by(Variante.sku)).all()
        if not variantes:
            print("  (sin tallas)")
        for v in variantes:
            estado = "" if v.activo else "  de baja"
            print(f"  {v.sku:<12} {v.talla:<9} {v.color:<12} {_dinero(v.precio_venta):>7}  existencia {v.stock_actual}{estado}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("specs", type=Path, nargs="*")
    ap.add_argument("--ver", metavar="TEXTO",
                    help="solo lectura: busca la prenda por partes del nombre y enseña sus tallas "
                         "(SKU, talla, color, precio, existencia); no lleva specs")
    ap.add_argument("--aplicar", action="store_true", help="hacer COMMIT (sin esto: ensayo con ROLLBACK)")
    ap.add_argument("--usuario", help="usuario ADMIN que firma la bitácora (por defecto, el primer ADMIN activo)")
    ap.add_argument("--origen", default=None, help="origen para la bitácora (por defecto «Claude (skill alta-productos)»)")
    _comun.agregar_argumentos_db(ap)
    args = ap.parse_args(argv)

    if args.ver is not None:
        if args.specs or args.aplicar:
            ap.error("--ver solo lee: va sin specs ni --aplicar.")
        from sqlalchemy.orm import Session

        with Session(_comun.motor(args, solo_lectura=True)) as session:
            return ver_prendas(session, args.ver)
    if not args.specs:
        ap.error("falta el spec JSON (o --ver TEXTO para buscar una prenda).")

    specs = leer_specs(args.specs)
    for i, spec in enumerate(specs, 1):
        validar(spec, i)

    engine = _comun.motor(args)
    print(f"Modo: {'APLICAR (commit)' if args.aplicar else 'ENSAYO (rollback)'} · {len(specs)} spec(s) en una transacción")

    from sqlalchemy import select
    from sqlalchemy.exc import ProgrammingError
    from sqlalchemy.orm import Session

    from pos_uniformes.database.models import Escuela, Producto, RolUsuario, Usuario, Variante
    from pos_uniformes.services.prenda import alta_prenda_service as alta
    from pos_uniformes.services import uniforme_service
    from pos_uniformes.services.catalogo.catalog_service import CatalogService

    origen = args.origen or alta.ORIGEN_CLAUDE

    with Session(engine, autoflush=False, expire_on_commit=False) as session:
        def por_nombre(modelo, nombre, campo):
            if nombre in (None, ""):
                return None
            obj = session.scalar(select(modelo).where(modelo.nombre == nombre))
            if obj is None:
                raise SystemExit(f"ERROR: {campo} «{nombre}» no existe en el catálogo. "
                                 "Usar el valor existente (buscar_hermanos.py) o pedir a Daniel que lo cree. "
                                 "No se guardó nada.")
            return obj

        def producto_existente(conf: dict):
            """Por `producto_id` si viene (sobrevive a un renombre en el mismo plan), si no por nombre exacto."""
            if conf.get("producto_id"):
                prod = session.get(Producto, int(conf["producto_id"]))
            else:
                prod = session.scalar(select(Producto).where(Producto.nombre == conf["producto"]))
            if prod is None:
                ref = conf.get("producto_id") or conf.get("producto")
                raise SystemExit(f"ERROR: producto «{ref}» no existe. No se guardó nada.")
            return prod

        filtro = [Usuario.rol == RolUsuario.ADMIN, Usuario.activo.is_(True)]
        if args.usuario:
            filtro.append(Usuario.username == args.usuario)
        admin = session.scalar(select(Usuario).where(*filtro).order_by(Usuario.id).limit(1))
        if admin is None:
            print(f"ERROR: no hay usuario ADMIN activo{f' «{args.usuario}»' if args.usuario else ''}.")
            return 2

        def planear_todo() -> tuple[dict[int, "alta.PlanPrenda"], PlanTallas] | None:
            """Primero se planean TODAS las altas y las tallas agregadas (sin
            escribir): si alguna trae errores (valor que no existe, precio en $0,
            ya existe…) no se toca nada."""
            planes: dict[int, alta.PlanPrenda] = {}
            saltar = 0
            usos = alta._Usos(session)
            for i, spec in enumerate(specs):
                if not spec.get("producto"):
                    continue
                plan = alta.planear(session, spec, saltar_skus=saltar, usos=usos)
                saltar += len(plan.tallas)
                planes[i] = plan
                for aviso in plan.todos_los_avisos:
                    print(f"⚠ {plan.nombre}: {aviso}")
                if plan.receta_texto:
                    print(f"  {plan.nombre}: {plan.receta_texto}")
            errores = [f"{p.nombre or p.nombre_sin_escuela}: {e}" for p in planes.values() for e in p.todos_los_errores]
            tallas = planear_tallas(session, specs)
            for aviso in tallas.avisos:
                print(f"⚠ {aviso}")
            errores += tallas.errores
            if errores:
                print("\nERROR: el plan no se puede aplicar. No se guardó nada.")
                for e in errores:
                    print(f"  - {e}")
                return None
            return planes, tallas

        def agregar_tallas(plan_tallas: PlanTallas, i_spec: int) -> None:
            nuevas = [t for t in plan_tallas.tallas if t.spec == i_spec]
            for t in nuevas:
                v = CatalogService.crear_variante(
                    session, admin, t.producto, None, t.talla, t.color, t.precio,
                    costo_referencia=t.costo, observacion=f"{origen} · {ORIGEN_TALLA}",
                )
                t.sku = v.sku
            for prod_id in dict.fromkeys(t.producto.id for t in nuevas):
                de_esta = [t for t in nuevas if t.producto.id == prod_id]
                print(f"\nTallas agregadas a «{de_esta[0].producto.nombre}» (sin existencia: van con entradas-inventario)")
                for t in de_esta:
                    costo = f" · costo {_dinero(t.costo)}" if t.costo is not None else ""
                    print(f"  {t.sku:<12} {t.talla:<9} {t.color:<12} {_dinero(t.precio)}{costo}")

        def ligar_pieza(escuela, producto, conf: dict) -> None:
            if escuela is None:
                raise SystemExit("ERROR: ligar al uniforme requiere escuela. No se guardó nada.")
            uni = uniforme_service.uniforme_de(session, escuela.id, crear=True)
            pieza = uniforme_service.agregar_pieza(
                session, uni.id, producto.id, grupo=conf.get("grupo"),
                obligatoria=bool(conf.get("obligatoria", True)), orden=conf.get("orden"),
            )
            print(f"  uniforme {escuela.nombre}: + «{producto.nombre}» · {pieza.grupo} · orden {pieza.orden}")

        def editar(conf: dict) -> None:
            prod = producto_existente(conf)
            nuevo_nombre = (conf.get("nombre") or "").strip()
            if nuevo_nombre:
                escuela_nombre = prod.escuela.nombre if prod.escuela else ""
                if escuela_nombre and nuevo_nombre.endswith(escuela_nombre):
                    # actualizar_producto vuelve a pegar la escuela: quitarla evita «… X X».
                    nuevo_nombre = nuevo_nombre[: -len(escuela_nombre)].strip()
                antes = prod.nombre
                CatalogService.actualizar_producto(
                    session, admin, prod, prod.categoria, prod.marca, nuevo_nombre,
                    descripcion=prod.descripcion, escuela=prod.escuela, tipo_prenda=prod.tipo_prenda,
                    tipo_pieza=prod.tipo_pieza, nivel_educativo=prod.nivel_educativo,
                    atributo=prod.atributo, genero=prod.genero, escudo=prod.escudo,
                    ubicacion=prod.ubicacion,
                )
                print(f"\nEditar: «{antes}» → «{prod.nombre}»")
            else:
                print(f"\nEditar: «{prod.nombre}»")
            color = (conf.get("color") or "").strip()
            if color:
                variantes = session.scalars(
                    select(Variante).where(Variante.producto_id == prod.id, Variante.activo.is_(True))
                ).all()
                for v in sorted(variantes, key=lambda v: v.sku):
                    antes = v.color
                    CatalogService.actualizar_variante(
                        session, admin, v, prod, v.sku, v.talla, color, v.precio_venta,
                        costo_referencia=v.costo_referencia, stock_minimo=v.stock_minimo,
                    )
                    print(f"  {v.sku:<12} {v.talla:<5} {antes} → {v.color} · ${v.precio_venta:.0f} · stock {v.stock_actual}")

        try:
            planeado = planear_todo()
            if planeado is None:
                return 1
            planes, plan_tallas = planeado
            for i, spec in enumerate(specs):
                prod = spec.get("producto")
                if prod:
                    nombre_escuela = planes[i].escuela  # ya revisado por el motor
                else:
                    nombre_escuela = spec.get("escuela")
                escuela = por_nombre(Escuela, nombre_escuela, "escuela") if not prod else None

                for conf in spec.get("editar") or []:
                    editar(conf)

                if prod:
                    # Prenda, tallas, uniforme, receta, entrada y bitácora, todo junto.
                    resultado = alta.aplicar(session, planes[i], admin, origen)
                    creado = resultado.productos[0]
                    print(f"\nAlta: «{creado.nombre}»  [{creado.bitacora}]")
                    print("\n".join(resultado.texto().splitlines()[1:]))
                    if spec.get("ligar_al_uniforme") and nombre_escuela:
                        escuela = por_nombre(Escuela, nombre_escuela, "escuela")

                if spec.get("agregar_tallas"):
                    agregar_tallas(plan_tallas, i)

                ligar = spec.get("ligar_al_uniforme") or []
                if ligar:
                    print()
                for conf in ligar:
                    ligar_pieza(escuela, producto_existente(conf), conf)
        except (ValueError, PermissionError) as exc:
            session.rollback()
            print(f"\nERROR del POS: {exc}\nNo se guardó nada.")
            return 1
        except ProgrammingError as exc:
            session.rollback()
            print(f"\nERROR: la base no coincide con el código de esta rama ({type(exc.orig).__name__}). "
                  "Probablemente le faltan migraciones (alembic upgrade head). No se guardó nada.")
            return 1

        if args.aplicar:
            session.commit()
            print("\nCOMMIT hecho. Quedó registro en cambio_catalogo.")
        else:
            session.rollback()
            print("\nENSAYO: rollback, no se guardó nada. Los SKU pueden correrse si alguien da de alta antes de aplicar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
