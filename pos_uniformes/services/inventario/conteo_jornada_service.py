"""Jornadas de conteo: abrir, retomar, ver el avance, terminar y revisar.

Una jornada es el folio que le faltaba al conteo: quién cuenta, qué (una
escuela, o una prenda de los básicos) y cuándo empezó. Con eso:

- se puede **dejar a medias** y seguir mañana (la jornada queda abierta);
- se ve el **avance**: cuántas tallas de cuántas, cuántas prendas completas;
- Daniel **revisa por bloque**: las diferencias de una jornada terminada,
  y las aplica de un golpe con `confirmar_ajustes_lote`.

Reglas:
- Una jornada la retoma **solo quien la abrió**. Si otra empleada la toma,
  las mezclas de criterio se vuelven imposibles de auditar.
- Terminar no aplica nada al inventario. Revisar sí, y lo hace el dueño.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from pos_uniformes.database.models import ConteoInventario, ConteoJornada, Escuela
from pos_uniformes.services.nombres_empleadas_service import mostrar, nombres_por_codigo

from pos_uniformes.services.inventario.conteo_reglas import (  # noqa: E402 — reglas en un solo lugar
    DESCARTADA,
    DIAS_RECIEN_CONTADA,
    DUENO_CODE,
)


class JornadaAjena(Exception):
    """Ya no se lanza (2026-09-13): la jornada es de la escuela, no de quien la
    abrió. Se conserva por si algún código viejo la captura."""


class JornadaEnProceso(Exception):
    """Esa escuela (o prenda de básicos) ya tiene una jornada abierta. Trae la
    jornada para que la pantalla ofrezca seguirla en vez de abrir otra."""

    def __init__(self, jornada: "ConteoJornada") -> None:
        self.jornada = jornada
        super().__init__(f"{jornada.titulo} ya la está contando {jornada.empleada_nombre or jornada.empleada_code}.")


@dataclass(frozen=True)
class JornadaRef:
    """Foto plana de una jornada, para pasarla a la UI sin arrastrar la sesión.

    Un objeto ORM fuera de su sesión revienta al tocarle un atributo; la UI
    abre y cierra sesiones a cada rato. Esto no.
    """

    id: int
    titulo: str
    escuela_id: int | None
    tipo_pieza: str
    empleada_code: str
    empleada_nombre: str
    total_tallas: int
    iniciada_at: datetime | None
    terminada_at: datetime | None = None
    revisada_at: datetime | None = None
    aplicada: bool = True   # False = el dueño la descartó
    prenda: str = ""        # básicos: una sola prenda; "" = todo el tipo
    hojas_impresas: int = 0
    impresa_at: datetime | None = None

    @property
    def quien(self) -> str:
        return self.empleada_nombre or self.empleada_code

    @property
    def hoja_texto(self) -> str:
        """'hoja impresa 10:32' / '2 hojas impresas, la última 10:40' / ''."""
        if not self.hojas_impresas or self.impresa_at is None:
            return ""
        hora = self.impresa_at.astimezone().strftime("%H:%M") if self.impresa_at.tzinfo else self.impresa_at.strftime("%H:%M")
        if self.hojas_impresas == 1:
            return f"hoja impresa {hora}"
        return f"{self.hojas_impresas} hojas impresas, la última {hora}"

    @property
    def estado(self) -> str:
        return estado_de(self)


def ref(jornada: ConteoJornada) -> JornadaRef:
    return JornadaRef(
        id=int(jornada.id),
        titulo=str(jornada.titulo or ""),
        escuela_id=jornada.escuela_id,
        tipo_pieza=str(jornada.tipo_pieza or ""),
        empleada_code=str(jornada.empleada_code or ""),
        empleada_nombre=str(jornada.empleada_nombre or ""),
        total_tallas=int(jornada.total_tallas or 0),
        iniciada_at=jornada.iniciada_at,
        terminada_at=jornada.terminada_at,
        revisada_at=jornada.revisada_at,
        aplicada=(jornada.notas or "") != DESCARTADA,
        prenda=str(getattr(jornada, "prenda", "") or ""),
        hojas_impresas=int(getattr(jornada, "hojas_impresas", 0) or 0),
        impresa_at=getattr(jornada, "impresa_at", None),
    )


def clave_alcance(escuela_id: int | None, tipo_pieza: str = "", prenda: str = ""):
    """La llave con la que se indexa un alcance en `ultimos_conteos`,
    `coberturas` y `abiertas_por_alcance`.

    Formas: `escuela_id`, `(escuela_id, prenda)`, `("basicos", tipo)` y
    `("basicos", tipo, prenda)`. La de escuela con prenda existe desde que se
    puede contar una sola prenda de una escuela (Daniel, 2026-10-05: "hazlo
    para las escuelas también"), igual que ya se hacía en básicos.
    """
    prenda = (prenda or "").strip()
    if escuela_id is not None:
        return (int(escuela_id), prenda) if prenda else int(escuela_id)
    tipo = (tipo_pieza or "").strip()
    return ("basicos", tipo, prenda) if prenda else ("basicos", tipo)


def alcance(session: Session, escuela_id: int | None, tipo_pieza: str = "", prenda: str = "") -> list[dict]:
    """Los grupos producto→tallas de una escuela (o prenda básica), en el
    orden que comparten la pantalla de captura y la hoja de papel.

    Es UNA sola función a propósito: si la hoja dice "7. Suéter Cuello V" y la
    pantalla dice "7. Suéter Cuello V", es porque las dos preguntaron aquí.
    `prenda` (básicos): solo ese producto — "a veces no quiero contar todos
    los pantalones, solo un tipo o solo un color" (Daniel 2026-09-14).
    """
    from pos_uniformes.services.inventario.conteo_service import (
        obtener_variantes_agrupadas_por_producto,
        obtener_variantes_basicos_agrupadas,
    )

    if escuela_id is None:
        grupos = obtener_variantes_basicos_agrupadas(session, tipo_pieza=tipo_pieza or None)
    else:
        grupos = obtener_variantes_agrupadas_por_producto(session, escuela_id)
    # El recorte por prenda vale para las dos: una escuela también se puede
    # contar de una sola prenda (2026-10-05).
    if (prenda or "").strip():
        grupos = [g for g in grupos if str(g.get("producto_nombre") or "") == prenda.strip()]
    return [g for g in grupos if not g.get("virtual")]


def alcances_en_lote(
    session: Session, jornadas: list[ConteoJornada], *, cache: dict | None = None
) -> dict[int, list[dict]]:
    """`alcance()` de varias jornadas con pocas consultas: dos para todas las
    escuelas y una para todos los básicos (el tablero pedía una por una).

    `cache`: un dict que se reusa entre llamadas del mismo refresco para no
    traer dos veces las tallas de las mismas escuelas (2026-09-22)."""
    from pos_uniformes.services.inventario.conteo_service import (
        agrupar_variantes_por_producto,
        obtener_variantes_basicos_agrupadas,
        obtener_variantes_para_conteo_varias,
    )

    cache = cache if cache is not None else {}
    por_escuela = cache.setdefault("por_escuela", {})
    out: dict[int, list[dict]] = {}
    escuela_ids = sorted({int(j.escuela_id) for j in jornadas if j.escuela_id is not None})
    faltan = [e for e in escuela_ids if e not in por_escuela]
    if faltan:
        por_escuela.update(obtener_variantes_para_conteo_varias(session, faltan))
    basicos = cache.get("basicos")
    for j in jornadas:
        if j.escuela_id is not None:
            grupos = agrupar_variantes_por_producto(por_escuela.get(int(j.escuela_id), []))
        else:
            if basicos is None:
                basicos = obtener_variantes_basicos_agrupadas(session)
                cache["basicos"] = basicos
            grupos = [g for g in basicos if not j.tipo_pieza or g["tipo_pieza"] == j.tipo_pieza]
        prenda = (getattr(j, "prenda", "") or "").strip()
        if prenda:
            grupos = [g for g in grupos if str(g.get("producto_nombre") or "") == prenda]
        out[j.id] = [g for g in grupos if not g.get("virtual")]
    return out


def prendas_basicas(session: Session, tipo_pieza: str) -> list[str]:
    """Los productos básicos de un tipo (para elegir una sola prenda)."""
    return [str(g["producto_nombre"]) for g in alcance(session, None, tipo_pieza)]


def prendas_de_escuela(session: Session, escuela_id: int) -> list[str]:
    """Los productos de una escuela, para contar una sola prenda de ahí.

    Lo mismo que `prendas_basicas` pero del lado de las escuelas: antes una
    escuela se contaba entera o nada, y por eso dos personas no podían
    repartirse los colores de la misma playera (2026-10-05)."""
    return [str(g["producto_nombre"]) for g in alcance(session, int(escuela_id))]


def nombre_corto_prenda(prenda: str) -> str:
    """'Pantalón Gris Escolar | Oficial | Pantalón' → 'Pantalón Gris Escolar'."""
    return str(prenda or "").split("|")[0].strip()


def abrir_jornada(
    session: Session,
    *,
    escuela_id: int | None,
    tipo_pieza: str = "",
    empleada_code: str,
    empleada_nombre: str = "",
    prenda: str = "",
) -> ConteoJornada:
    """Abre una jornada nueva y deja anotado cuántas tallas abarca.

    Una sola abierta por escuela (o prenda de básicos): si ya hay una, lanza
    `JornadaEnProceso` con ella, para que quien llega la siga y no se pisen.
    """
    if not empleada_code or not empleada_code.strip():
        raise ValueError("Una jornada necesita el gafete de quien cuenta.")
    prenda = (prenda or "").strip()
    abierta = jornada_abierta_de(session, escuela_id, tipo_pieza, prenda)
    if abierta is not None:
        raise JornadaEnProceso(abierta)
    grupos = alcance(session, escuela_id, tipo_pieza, prenda)
    total = sum(len(g["variantes"]) for g in grupos)
    if escuela_id is None:
        titulo = f"Básicos · {tipo_pieza}" if tipo_pieza else "Básicos"
        if prenda:
            titulo = f"Básicos · {nombre_corto_prenda(prenda)}"
    else:
        escuela = session.get(Escuela, escuela_id)
        titulo = escuela.nombre if escuela is not None else f"Escuela {escuela_id}"
        if prenda:
            # Que el título diga QUÉ se cuenta: si no, la hoja y el tablero
            # dirían "Chazarilla" para una jornada de una sola prenda y no
            # habría forma de distinguirla de la de toda la escuela.
            titulo = f"{titulo} · {nombre_corto_prenda(prenda)}"
    jornada = ConteoJornada(
        escuela_id=escuela_id,
        tipo_pieza=(tipo_pieza or "").strip(),
        prenda=prenda,
        titulo=titulo[:160],
        empleada_code=empleada_code.strip().upper(),
        empleada_nombre=(empleada_nombre or "").strip(),
        total_tallas=total,
    )
    session.add(jornada)
    session.flush()
    return jornada


def registrar_impresion(
    session: Session,
    *,
    escuela_id: int | None,
    tipo_pieza: str = "",
    prenda: str = "",
    empleada_code: str,
    empleada_nombre: str = "",
) -> tuple[ConteoJornada, bool]:
    """Imprimir la hoja cuenta como empezar a contar (Daniel, 2026-09-18: las
    chicas imprimían conteos que otra ya estaba haciendo, porque imprimir no
    dejaba huella). Abre la jornada a nombre de quien imprime, o si ya hay
    una abierta se pega a ella. Devuelve (jornada, ya_habia)."""
    prenda = (prenda or "").strip()
    abierta = jornada_abierta_de(session, escuela_id, tipo_pieza, prenda)
    ya_habia = abierta is not None
    jornada = abierta or abrir_jornada(
        session, escuela_id=escuela_id, tipo_pieza=tipo_pieza, prenda=prenda,
        empleada_code=empleada_code, empleada_nombre=empleada_nombre,
    )
    jornada.hojas_impresas = int(jornada.hojas_impresas or 0) + 1
    jornada.impresa_at = func.now()
    session.add(jornada)
    session.flush()
    return jornada, ya_habia


def jornada_abierta_de(session: Session, escuela_id: int | None, tipo_pieza: str = "", prenda: str = "") -> ConteoJornada | None:
    """La jornada sin terminar que choca con ese alcance, si hay.

    Una de todo el alcance (la escuela entera, o todo el tipo de básicos)
    choca con cualquiera de ahí; una de una prenda choca con la de todo el
    alcance y con la de esa misma prenda, no con la de otra prenda."""
    q = select(ConteoJornada).where(ConteoJornada.terminada_at.is_(None))
    if escuela_id is None:
        q = q.where(ConteoJornada.escuela_id.is_(None), ConteoJornada.tipo_pieza == (tipo_pieza or "").strip())
        prenda = (prenda or "").strip()
        if prenda:
            q = q.where(or_(ConteoJornada.prenda == "", ConteoJornada.prenda == prenda))
    else:
        # Igual que en básicos: una de toda la escuela choca con cualquiera de
        # esa escuela, y una de una prenda choca con la de toda la escuela y
        # con la de esa misma prenda — pero NO con la de otra prenda, que es
        # lo que deja a dos personas contar dos colores a la vez.
        q = q.where(ConteoJornada.escuela_id == escuela_id)
        prenda = (prenda or "").strip()
        if prenda:
            q = q.where(or_(ConteoJornada.prenda == "", ConteoJornada.prenda == prenda))
    return session.scalars(q.order_by(ConteoJornada.iniciada_at.desc())).first()


def abiertas_por_alcance(session: Session) -> dict:
    """{escuela_id | ("basicos", tipo) | ("basicos", tipo, prenda): jornada
    abierta} para marcar "en proceso" en los selectores."""
    out: dict = {}
    for j in jornadas_abiertas(session):
        clave = clave_alcance(j.escuela_id, j.tipo_pieza, getattr(j, "prenda", ""))
        out.setdefault(clave, j)
    return out


def jornadas_abiertas(session: Session) -> list[ConteoJornada]:
    """Las que nadie ha terminado, la más reciente primero."""
    return list(
        session.scalars(
            select(ConteoJornada)
            .where(ConteoJornada.terminada_at.is_(None))
            .order_by(ConteoJornada.iniciada_at.desc())
        ).all()
    )


def jornadas_por_revisar(session: Session) -> list[ConteoJornada]:
    """Terminadas y todavía no aplicadas al inventario."""
    return list(
        session.scalars(
            select(ConteoJornada)
            .where(ConteoJornada.terminada_at.is_not(None), ConteoJornada.revisada_at.is_(None))
            .order_by(ConteoJornada.terminada_at.desc())
        ).all()
    )


def jornadas_recientes(session: Session, *, limite: int = 8) -> list[ConteoJornada]:
    """Las últimas terminadas (aplicadas, descartadas o por revisar), para el historial."""
    return list(
        session.scalars(
            select(ConteoJornada)
            .where(ConteoJornada.terminada_at.is_not(None))
            .order_by(ConteoJornada.terminada_at.desc())
            .limit(limite)
        ).all()
    )


def estado_de(jornada) -> str:
    """'Por revisar' / 'Aplicada' / 'Descartada' / 'A medias'. Vale con JornadaRef."""
    terminada = getattr(jornada, "terminada_at", None)
    revisada = getattr(jornada, "revisada_at", None)
    if terminada is None:
        return "A medias"
    if revisada is None:
        return "Por revisar"
    return "Aplicada" if getattr(jornada, "aplicada", True) else "Descartada"


def puede_seguirla(jornada: ConteoJornada, empleada_code: str) -> bool:
    """Cualquiera con gafete. La jornada es de la escuela, no de quien la
    abrió: da igual con qué sesión se imprimió la hoja, cada talla guarda
    quién la contó (`contado_por`)."""
    return bool((empleada_code or "").strip())


def quien_capturo(session: Session, jornada_id: int) -> dict[int, str]:
    """{variante_id: contado_por} de lo capturado en la jornada."""
    filas = session.execute(
        select(ConteoInventario.variante_id, ConteoInventario.contado_por)
        .where(ConteoInventario.jornada_id == jornada_id)
        .order_by(ConteoInventario.contado_at.asc(), ConteoInventario.id.asc())
    ).all()
    nombres = nombres_por_codigo(session)
    return {int(vid): mostrar(por or "", nombres) for vid, por in filas}


def capturado_en_jornada(session: Session, jornada_id: int) -> dict[int, int]:
    """{variante_id: stock_fisico} de lo que ya se capturó en la jornada.

    Si una talla se capturó dos veces (raro, pero posible al retomar), manda
    la última.
    """
    filas = session.execute(
        select(ConteoInventario.variante_id, ConteoInventario.stock_fisico)
        .where(ConteoInventario.jornada_id == jornada_id)
        .order_by(ConteoInventario.contado_at.asc(), ConteoInventario.id.asc())
    ).all()
    return {int(vid): int(fisico) for vid, fisico in filas}


def capturado_por_jornada(session: Session, jornada_ids: list[int]) -> dict[int, dict[int, int]]:
    """Lo mismo que `capturado_en_jornada` pero para varias de un jalón (el
    tablero: una consulta en vez de una por escuela)."""
    if not jornada_ids:
        return {}
    filas = session.execute(
        select(ConteoInventario.jornada_id, ConteoInventario.variante_id, ConteoInventario.stock_fisico)
        .where(ConteoInventario.jornada_id.in_(jornada_ids))
        .order_by(ConteoInventario.contado_at.asc(), ConteoInventario.id.asc())
    ).all()
    out: dict[int, dict[int, int]] = {int(j): {} for j in jornada_ids}
    for jid, vid, fisico in filas:
        out[int(jid)][int(vid)] = int(fisico)
    return out


@dataclass(frozen=True)
class Conflicto:
    """Una talla que otra persona ya capturó en esta jornada con otro número."""

    variante_id: int
    producto: str
    talla: str
    quien: str          # tal como quedó en contado_por: "Ana López (VEND-3)"
    fisico_suyo: int
    fisico_tuyo: int | None
    cuando: str         # "hoy 10:32"

    @property
    def nombre_corto(self) -> str:
        return primer_nombre(self.quien)


@dataclass(frozen=True)
class Guardado:
    guardadas: int
    conflictos: list[Conflicto]


def primer_nombre(contado_por: str) -> str:
    """'Ana López (VEND-3)' → 'Ana'; 'VEND-3' → 'VEND-3'."""
    nombre = str(contado_por or "").split("(")[0].strip()
    return nombre.split()[0] if nombre else str(contado_por or "")


def guardar_tallas(
    session: Session,
    jornada: ConteoJornada,
    items: list[dict],
    *,
    contado_por: str,
    reemplazar_ajenas: bool = False,
) -> Guardado:
    """Guarda tallas de una jornada como se llena una hoja: se puede corregir.

    `items`: [{"variante_id": int, "fisico": int | None, "pedido": int | None}].
    - fisico None o vacío = "no la conté": si había renglón, se borra; si no, nada.
    - Si la talla ya tenía renglón en ESTA jornada, se actualiza (no se
      duplica: la revisión de Daniel vería dos veces la misma talla). Con el
      mismo número se queda la fecha del conteo; con otro número es un conteo
      nuevo: «el sistema decía» se vuelve a medir contra la tienda de hoy.
    - `pedido` (cuántas pedir) va en `notas` como "Pedido: N".
    - Si el renglón lo capturó OTRA persona con otro número, no se pisa: va en
      `conflictos` para que la pantalla pregunte. Con `reemplazar_ajenas` gana
      lo que llega.
    """
    from pos_uniformes.database.models import Producto, Variante
    from pos_uniformes.services.inventario.conteo_service import registrar_conteo, variante_para_contar

    guardadas = 0
    conflictos: list[Conflicto] = []
    for item in items:
        vid = int(item.get("variante_id"))
        fisico = item.get("fisico")
        pedido = item.get("pedido")
        nota = f"Pedido: {int(pedido)}" if pedido not in (None, "") else None
        fisico = None if fisico in (None, "") else int(fisico)
        existente = session.scalar(
            select(ConteoInventario).where(
                ConteoInventario.jornada_id == jornada.id, ConteoInventario.variante_id == vid
            )
        )
        ajeno = (
            existente is not None
            and (existente.contado_por or "") != (contado_por or "")
            and int(existente.stock_fisico) != fisico
        )
        if ajeno and not reemplazar_ajenas:
            v = session.get(Variante, vid)
            prod = session.get(Producto, v.producto_id) if v is not None else None
            conflictos.append(Conflicto(
                variante_id=vid,
                producto=str(prod.nombre) if prod is not None else "",
                talla=str(v.talla or "") if v is not None else "",
                quien=mostrar(existente.contado_por or "", nombres_por_codigo(session)),
                fisico_suyo=int(existente.stock_fisico),
                fisico_tuyo=fisico,
                cuando=cuando(existente.contado_at),
            ))
            continue
        if fisico is None:
            if existente is not None and not existente.ajustado:
                session.delete(existente)
            continue
        if existente is None:
            registrar_conteo(session, vid, fisico, contado_por, notas=nota, jornada_id=jornada.id)
        elif not existente.ajustado:
            if fisico != int(existente.stock_fisico):
                # Un número nuevo es un conteo nuevo: se mide contra la tienda
                # de HOY. Si se dejara el «sistema decía» de la primera captura
                # con la fecha de hoy, un ajuste a mano hecho entre las dos
                # quedaría «antes del conteo» y Aplicar lo corregiría dos veces.
                variante = variante_para_contar(session, vid)
                existente.stock_sistema = int(variante.stock_tienda)
                existente.stock_fisico = fisico
                existente.diferencia = fisico - int(existente.stock_sistema)
                existente.contado_at = func.now()
                variante.ultimo_conteo_at = func.now()
                session.add(variante)
            # Mismo número: se queda la fecha (y el «sistema decía») de cuando se contó.
            existente.notas = nota
            existente.contado_por = contado_por
            session.add(existente)
        guardadas += 1
    session.flush()
    return Guardado(guardadas, conflictos)


def hoja_de_jornada(session: Session, jornada: ConteoJornada) -> dict:
    """La hoja tal como se dibuja: prendas numeradas, cada una con sus tallas
    y lo ya capturado. Es lo que consume el celular."""
    filas = session.execute(
        select(ConteoInventario.variante_id, ConteoInventario.stock_fisico, ConteoInventario.notas, ConteoInventario.contado_por)
        .where(ConteoInventario.jornada_id == jornada.id)
    ).all()
    capturado = {}
    quien_por_vid = {int(vid): primer_nombre(por) for vid, _f, _n, por in filas}
    for vid, fisico, notas, _por in filas:
        # «Pedido: N», aunque luego se le agregue «· No se corrigió: …» (tanda 4).
        from pos_uniformes.services.revision_service import _ellas_sugieren

        pedido = _ellas_sugieren(notas) if notas and str(notas).startswith("Pedido:") else None
        capturado[int(vid)] = (int(fisico), pedido)
    grupos = alcance(session, jornada.escuela_id, jornada.tipo_pieza, getattr(jornada, "prenda", ""))
    prendas = []
    for numero, g in enumerate(grupos, 1):
        tallas = []
        for v in g["variantes"]:
            fisico, pedido = capturado.get(v.variante_id, (None, None))
            tallas.append({
                "variante_id": v.variante_id, "talla": str(v.talla or "U"),
                "color": str(getattr(v, "color", "") or ""), "fisico": fisico, "pedido": pedido,
                "quien": quien_por_vid.get(v.variante_id, ""),
            })
        prendas.append({
            "numero": numero, "total": len(grupos),
            "nombre": str(g["producto_nombre"]).split(" | ")[0].strip(),
            "tipo_pieza": str(g.get("tipo_pieza") or ""),
            "tallas": tallas,
            "completa": bool(tallas) and all(t["fisico"] is not None for t in tallas),
        })
    a = avance(session, jornada)
    return {
        "jornada": _dict_ref(ref(jornada)),
        "avance": {"tallas_hechas": a.tallas_hechas, "tallas_total": a.tallas_total,
                   "prendas_hechas": a.prendas_hechas, "prendas_total": a.prendas_total},
        "prendas": prendas,
    }


def _dict_ref(r: "JornadaRef") -> dict:
    return {
        "id": r.id, "titulo": r.titulo, "escuela_id": r.escuela_id, "tipo_pieza": r.tipo_pieza,
        "empleada_code": r.empleada_code, "empleada_nombre": r.empleada_nombre,
        "iniciada_at": r.iniciada_at.isoformat() if r.iniciada_at else None,
        "terminada_at": r.terminada_at.isoformat() if r.terminada_at else None,
        "estado": r.estado, "cuando": cuando(r.terminada_at or r.iniciada_at),
        "hojas_impresas": r.hojas_impresas, "hoja": r.hoja_texto,
    }


@dataclass(frozen=True)
class Avance:
    tallas_hechas: int
    tallas_total: int
    prendas_hechas: int
    prendas_total: int

    @property
    def completa(self) -> bool:
        return self.tallas_total > 0 and self.tallas_hechas >= self.tallas_total

    @property
    def porcentaje(self) -> int:
        return int(round(100 * self.tallas_hechas / self.tallas_total)) if self.tallas_total else 0


def avance(session: Session, jornada: ConteoJornada, hechas: dict[int, int] | None = None, grupos: list[dict] | None = None) -> Avance:
    """Cuántas tallas y cuántas prendas van (puro sobre la consulta).
    `hechas` y `grupos`: lo capturado y el alcance, si ya se trajeron en lote
    (`capturado_por_jornada`, `alcances_en_lote`)."""
    if hechas is None:
        hechas = capturado_en_jornada(session, jornada.id)
    if grupos is None:
        grupos = alcance(session, jornada.escuela_id, jornada.tipo_pieza, getattr(jornada, "prenda", ""))
    prendas_total = len(grupos)
    prendas_hechas = sum(
        1 for g in grupos
        if g["variantes"] and all(v.variante_id in hechas for v in g["variantes"])
    )
    total = sum(len(g["variantes"]) for g in grupos) or jornada.total_tallas
    # Solo las tallas que siguen en el alcance: si la escuela se partió en
    # dos después (Práxedis, 2026-09-14), la jornada vieja no dice "94 de 38".
    en_alcance = {v.variante_id for g in grupos for v in g["variantes"]}
    tallas_hechas = sum(1 for vid in hechas if vid in en_alcance) if en_alcance else len(hechas)
    return Avance(
        tallas_hechas=tallas_hechas,
        tallas_total=total,
        prendas_hechas=prendas_hechas,
        prendas_total=prendas_total,
    )


def avances_en_lote(session: Session, jornadas: list[ConteoJornada], *, cache: dict | None = None) -> dict[int, Avance]:
    """El avance de varias jornadas con tres consultas en vez de tres por cada
    una (35 jornadas por revisar eran 99 idas a la base — 2026-09-22)."""
    jornadas = list(jornadas)
    if not jornadas:
        return {}
    grupos = alcances_en_lote(session, jornadas, cache=cache)
    hechas = capturado_por_jornada(session, [int(j.id) for j in jornadas])
    return {
        int(j.id): avance(session, j, hechas=hechas.get(int(j.id), {}), grupos=grupos.get(int(j.id), []))
        for j in jornadas
    }


def terminar_jornada(session: Session, jornada: ConteoJornada, *, empleada_code: str) -> ConteoJornada:
    """La cierra. No aplica nada al inventario: eso lo hace la revisión."""
    if not puede_seguirla(jornada, empleada_code):
        raise ValueError("Para terminar una jornada hace falta el gafete.")
    jornada.terminada_at = func.now()
    session.add(jornada)
    session.flush()
    return jornada


@dataclass(frozen=True)
class LineaRevision:
    producto: str
    talla: str
    sistema: int
    fisico: int
    diferencia: int


@dataclass(frozen=True)
class ResumenRevision:
    jornada_id: int
    titulo: str
    quien: str
    lineas: list[LineaRevision]

    @property
    def con_diferencia(self) -> list[LineaRevision]:
        return [l for l in self.lineas if l.diferencia != 0]

    @property
    def piezas_de_menos(self) -> int:
        return -sum(l.diferencia for l in self.lineas if l.diferencia < 0)

    @property
    def piezas_de_mas(self) -> int:
        return sum(l.diferencia for l in self.lineas if l.diferencia > 0)


def resumen_para_revisar(session: Session, jornada: ConteoJornada) -> ResumenRevision:
    """Lo que Daniel ve antes de aplicar: cada talla contada y su diferencia."""
    from pos_uniformes.database.models import Producto, Variante

    filas = session.execute(
        select(
            Producto.nombre, Variante.talla,
            ConteoInventario.stock_sistema, ConteoInventario.stock_fisico, ConteoInventario.diferencia,
        )
        .join(Variante, Variante.id == ConteoInventario.variante_id)
        .join(Producto, Producto.id == Variante.producto_id)
        .where(ConteoInventario.jornada_id == jornada.id, ConteoInventario.ajustado.is_(False))
        .order_by(Producto.nombre, ConteoInventario.id)
    ).all()
    lineas = [LineaRevision(str(p), str(t or ""), int(s), int(f), int(d)) for p, t, s, f, d in filas]
    return ResumenRevision(
        jornada_id=jornada.id,
        titulo=jornada.titulo,
        quien=mostrar(jornada.empleada_nombre or jornada.empleada_code, nombres_por_codigo(session)),
        lineas=lineas,
    )


class JornadaYaRevisada(ValueError):
    """La jornada ya se aplicó o se descartó: no se vuelve a decidir (2026-11-15).

    Re-aplicar no ajustaba nada pero re-sellaba la fecha; descartar una ya
    aplicada la marcaba «Descartada» con el stock ya corregido."""


def _bloquear_sin_revisar(session: Session, jornada: ConteoJornada) -> ConteoJornada:
    """Bloquea la fila de la jornada (SELECT … FOR UPDATE) y la relee de la base.

    Si el kiosko y el POS tocan Aplicar casi a la vez, la segunda transacción
    espera aquí a que la primera haga commit, ve `revisada_at` ya puesto y
    lanza `JornadaYaRevisada`, en vez de volver a sumar las diferencias.
    (En SQLite el FOR UPDATE se ignora; la relectura sigue valiendo.)"""
    if jornada.id is not None:
        bloqueada = session.scalars(
            select(ConteoJornada)
            .where(ConteoJornada.id == jornada.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one_or_none()
        if bloqueada is not None:
            jornada = bloqueada
    _no_revisada(jornada)
    return jornada


def _no_revisada(jornada: ConteoJornada) -> None:
    if jornada.revisada_at is not None:
        hecho = "se descartó" if (jornada.notas or "") == DESCARTADA else "ya se aplicó al inventario"
        raise JornadaYaRevisada(f"Este conteo ya se revisó: {hecho}. No se puede volver a aplicar ni descartar.")


class Aplicado(tuple):
    """Lo que hizo `aplicar_jornada`: se desempaca como (ajustados, omitidos),
    igual que antes, y trae además las tallas que se saltaron (tanda 4) y el
    resumen con que se decidió (para que «✓ Listo» diga lo que de verdad pasó)."""

    saltadas: dict[int, datetime]
    resumen: object

    def __new__(cls, ajustados: int, omitidos: int, saltadas: dict[int, datetime] | None = None, *, resumen=None):
        obj = super().__new__(cls, (int(ajustados), int(omitidos)))
        obj.saltadas = dict(saltadas or {})
        obj.resumen = resumen
        return obj

    @property
    def ajustados(self) -> int:
        return self[0]

    @property
    def omitidos(self) -> int:
        return self[1]


def aplicar_jornada(session: Session, jornada: ConteoJornada, *, revisada_por: str) -> Aplicado:
    """Aplica al inventario las diferencias de la jornada. Solo el dueño.

    Tanda 4 (decisión de Daniel, 2026-11-15): una talla con diferencia que
    tuvo **otro ajuste después del conteo** (otro conteo aplicado, un ajuste a
    mano o el recuento de una caja que subió el total) NO se corrige: sumarle
    la diferencia vieja la corregiría dos veces. Se queda `ajustado = False`,
    con «No se corrigió: otro ajuste el 20 oct» en sus notas, para recontarla.
    La decisión se toma aquí, con la jornada bloqueada, con el mismo resumen
    que enseña la pantalla (`conteo_resumen_service.resumen_de_jornada`, que
    usa `ajustes_posteriores`), no con lo que la pantalla leyó antes. La
    jornada sí queda revisada.

    Devuelve `Aplicado`: (ajustados, omitidos) como `confirmar_ajustes_lote`,
    `.saltadas` = {conteo_id: fecha del otro ajuste} y `.resumen` (el de antes
    de corregir, leído aquí).
    """
    from pos_uniformes.services.inventario.conteo_resumen_service import con_nota_no_corregida, resumen_de_jornada
    from pos_uniformes.services.inventario.conteo_service import confirmar_ajustes_lote

    if (revisada_por or "").strip().upper() != DUENO_CODE:
        raise PermissionError("Solo el dueño aplica un conteo al inventario.")
    jornada = _bloquear_sin_revisar(session, jornada)
    # El mismo resumen que enseña la pantalla, leído aquí con la jornada bloqueada.
    resumen = resumen_de_jornada(session, jornada)
    ids = [t.conteo_id for t in resumen.a_corregir]
    saltadas = {t.conteo_id: t.ajuste_posterior for t in resumen.saltadas}
    ajustados, omitidos = confirmar_ajustes_lote(session, ids, revisada_por) if ids else (0, 0)
    for conteo_id, cuando_otro in saltadas.items():
        c = session.get(ConteoInventario, conteo_id)
        c.notas = con_nota_no_corregida(c.notas, cuando_otro)
        session.add(c)
    jornada.revisada_at = func.now()
    jornada.revisada_por = revisada_por.strip().upper()
    session.add(jornada)
    session.flush()
    return Aplicado(ajustados, omitidos, saltadas, resumen=resumen)


def descartar_jornada(session: Session, jornada: ConteoJornada, *, revisada_por: str) -> None:
    """La marca revisada sin aplicar nada. Los renglones quedan como historia."""
    if (revisada_por or "").strip().upper() != DUENO_CODE:
        raise PermissionError("Solo el dueño descarta un conteo.")
    jornada = _bloquear_sin_revisar(session, jornada)
    jornada.revisada_at = func.now()
    jornada.revisada_por = revisada_por.strip().upper()
    jornada.notas = DESCARTADA
    if jornada.terminada_at is None:
        jornada.terminada_at = func.now()
    session.add(jornada)
    session.flush()


def puede_eliminarla(jornada: ConteoJornada, empleada_code: str) -> bool:
    """Una jornada a medias la borra el dueño, o quien la abrió."""
    code = (empleada_code or "").strip().upper()
    return jornada.terminada_at is None and (code == DUENO_CODE or code == jornada.empleada_code)


def eliminar_jornada(session: Session, jornada: ConteoJornada, *, empleada_code: str) -> int:
    """Borra una jornada a medias (duplicada, abierta por error) con sus
    tallas capturadas, que nunca tocaron el inventario. Devuelve cuántas
    tallas se fueron con ella. Si alguna ya se aplicó, no se borra."""
    if not puede_eliminarla(jornada, empleada_code):
        raise PermissionError("Solo el dueño, o quien la abrió, puede eliminar una jornada a medias.")
    renglones = list(session.scalars(select(ConteoInventario).where(ConteoInventario.jornada_id == jornada.id)).all())
    if any(r.ajustado for r in renglones):
        raise ValueError("Esa jornada ya tiene tallas aplicadas al inventario: no se puede borrar.")
    for r in renglones:
        session.delete(r)
    session.delete(jornada)
    session.flush()
    return len(renglones)


def reasignar_jornada(session: Session, jornada: ConteoJornada, *, a_code: str, a_nombre: str = "", por_code: str) -> ConteoJornada:
    """Cambia a nombre de quién está la jornada (solo el dueño). Lo ya
    capturado conserva quién lo contó."""
    if (por_code or "").strip().upper() != DUENO_CODE:
        raise PermissionError("Solo el dueño reasigna una jornada.")
    if not (a_code or "").strip():
        raise ValueError("Elige a quién se la pasas.")
    jornada.empleada_code = a_code.strip().upper()
    jornada.empleada_nombre = (a_nombre or "").strip()
    session.add(jornada)
    session.flush()
    return jornada


def _a_local(momento: datetime) -> datetime:
    """Pasa a hora local un momento que vino de la BASE. Sin zona = UTC.

    Las columnas son `DateTime(timezone=True)`: Postgres devuelve con zona y
    esto no cambia nada, pero el SQLite de las pruebas devuelve el UTC pelón.
    Tomarlo por local daba fechas del futuro después de las 6 de la tarde —
    «hoy» se volvía «02/10 05:35», y las pruebas se ponían rojas cada noche.

    Solo para fechas de la base: una escrita a mano sin zona sí quiere decir
    hora local, y por eso la normalización va aquí y no dentro de `UltimoConteo`.
    """
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone()


def cuando(momento: datetime | None) -> str:
    """'hoy 10:20' / 'ayer 16:05' / '08/09 12:40' para las tarjetas."""
    if momento is None:
        return ""
    local = _a_local(momento)
    hoy = datetime.now().date()
    dias = (hoy - local.date()).days
    hora = local.strftime("%H:%M")
    if dias == 0:
        return f"hoy {hora}"
    if dias == 1:
        return f"ayer {hora}"
    return local.strftime("%d/%m ") + hora


# ─── ¿Cuándo se contó por última vez? ───────────────────────────────────
# DIAS_RECIEN_CONTADA (14): contada hace menos de esto, fuera del menú salvo
# "Ver todas". Vive en `conteo_reglas`.


@dataclass(frozen=True)
class UltimoConteo:
    fecha: datetime | None      # None = nunca
    quien: str = ""             # nombre de quien terminó la última jornada (si la hubo)

    def dias(self, hoy: date | None = None) -> int | None:
        """Días desde el último conteo; None si nunca."""
        if self.fecha is None:
            return None
        hoy = hoy or date.today()
        f = self.fecha.astimezone().date() if self.fecha.tzinfo else self.fecha.date()
        return (hoy - f).days

    def reciente(self, hoy: date | None = None, dias: int = DIAS_RECIEN_CONTADA) -> bool:
        """Se contó hace menos de `dias`: no hace falta volver todavía."""
        d = self.dias(hoy)
        return d is not None and d < dias

    def texto(self, hoy: date | None = None) -> str:
        """'hoy', 'ayer', 'hace 3 días', 'hace 2 meses' o 'nunca'."""
        if self.fecha is None:
            return "nunca"
        dias = self.dias(hoy)
        if dias <= 0:
            base = "hoy"
        elif dias == 1:
            base = "ayer"
        elif dias < 30:
            base = f"hace {dias} días"
        elif dias < 365:
            m = dias // 30
            base = "hace 1 mes" if m == 1 else f"hace {m} meses"
        else:
            base = f"hace más de {dias // 365} año" + ("s" if dias // 365 > 1 else "")
        return f"{base} ({self.quien.split()[0]})" if self.quien else base


@dataclass(frozen=True)
class ConteoDelHistorial:
    """Un conteo terminado de una escuela (o tipo de básicos), para auditarlo:
    cuándo, quién, cuántas tallas, qué tanto se movió y si dejó pedido."""

    jornada_id: int
    titulo: str
    quien: str
    terminada_at: datetime | None
    revisada_at: datetime | None
    tallas: int
    faltaron: int      # piezas que había de menos contra el sistema
    sobraron: int      # piezas que había de más
    pedido_piezas: int  # lo que Daniel decidió pedir a partir de este conteo
    estado: str
    no_corregidas: int = 0   # tallas que al aplicar se saltaron por otro ajuste (tanda 4)

    @property
    def diferencia(self) -> int:
        return self.sobraron - self.faltaron

    @property
    def estado_texto(self) -> str:
        """«Aplicada» o, si se saltaron tallas, «Aplicada · 1 no se corrigió»."""
        n = self.no_corregidas
        if not n:
            return self.estado
        return f"{self.estado} · {n} no se corrigió" if n == 1 else f"{self.estado} · {n} no se corrigieron"


def historial_de_alcance(
    session: Session, escuela_id: int | None, tipo_pieza: str = "", *, prenda: str = "", limite: int = 30
) -> list[ConteoDelHistorial]:
    """Los conteos terminados de una escuela (o tipo de básicos), del más nuevo
    al más viejo, con sus cifras. Para la ventana de historial (2026-09-22:
    "¿cómo puedo compararlo con conteos anteriores?")."""
    wheres = [ConteoJornada.terminada_at.is_not(None)]
    if escuela_id is not None:
        wheres.append(ConteoJornada.escuela_id == int(escuela_id))
    else:
        wheres.append(ConteoJornada.escuela_id.is_(None))
        if tipo_pieza:
            wheres.append(ConteoJornada.tipo_pieza == tipo_pieza)
    if prenda:
        wheres.append(ConteoJornada.prenda == prenda)
    jornadas = session.scalars(
        select(ConteoJornada).where(*wheres).order_by(ConteoJornada.terminada_at.desc()).limit(int(limite))
    ).all()
    if not jornadas:
        return []
    from pos_uniformes.services.inventario.conteo_resumen_service import MARCA_NO_CORREGIDA

    cifras = {
        int(jid): (int(tallas or 0), int(faltaron or 0), int(sobraron or 0), int(pedido or 0), int(saltadas or 0))
        for jid, tallas, faltaron, sobraron, pedido, saltadas in session.execute(
            select(
                ConteoInventario.jornada_id,
                func.count(ConteoInventario.id),
                func.sum(case((ConteoInventario.diferencia < 0, -ConteoInventario.diferencia), else_=0)),
                func.sum(case((ConteoInventario.diferencia > 0, ConteoInventario.diferencia), else_=0)),
                func.sum(func.coalesce(ConteoInventario.pedido, 0)),
                func.sum(case((ConteoInventario.notas.contains(MARCA_NO_CORREGIDA, autoescape=True), 1), else_=0)),
            )
            .where(ConteoInventario.jornada_id.in_([j.id for j in jornadas]))
            .group_by(ConteoInventario.jornada_id)
        ).all()
    }
    salida = []
    for j in jornadas:
        tallas, faltaron, sobraron, pedido, saltadas = cifras.get(int(j.id), (0, 0, 0, 0, 0))
        salida.append(
            ConteoDelHistorial(
                jornada_id=int(j.id),
                titulo=ref(j).titulo,
                quien=j.empleada_nombre or j.empleada_code or "",
                terminada_at=j.terminada_at,
                revisada_at=j.revisada_at,
                tallas=tallas,
                faltaron=faltaron,
                sobraron=sobraron,
                pedido_piezas=pedido,
                estado=estado_de(j),
                no_corregidas=saltadas,
            )
        )
    return salida


@dataclass(frozen=True)
class Cobertura:
    """Cuántas tallas de un alcance se contaron en la vuelta de ahora.

    Existe porque "cuándo se contó esto" se estaba sacando del MÁXIMO de las
    fechas de sus tallas: contar UNA talla ponía el alcance entero como
    "contado hoy", y el menú lo escondía por recién contado. Pasó en la tienda
    el 2026-10-05 — una muchacha contó una playera de Chazarilla (un solo
    color) y la escuela desapareció del menú, así que la que seguía ya no pudo
    registrar lo demás.
    """

    total: int = 0
    contadas: int = 0

    @property
    def completa(self) -> bool:
        return self.total > 0 and self.contadas >= self.total

    @property
    def a_medias(self) -> bool:
        return 0 < self.contadas < self.total

    @property
    def faltan(self) -> int:
        return max(self.total - self.contadas, 0)

    def texto(self) -> str:
        if self.a_medias:
            return f"va a medias: {self.contadas} de {self.total} tallas"
        return ""


def coberturas(session: Session, *, dias: int = DIAS_RECIEN_CONTADA, hoy: date | None = None) -> dict:
    """Cuánto se lleva contado de cada alcance en los últimos `dias`.

    Mismas claves que `ultimos_conteos`: `escuela_id`, `("basicos", tipo)` y
    `("basicos", tipo, prenda)`. Con esto el menú puede esconder solo lo que
    está COMPLETO y enseñar lo que va a medias, que es justo lo que alguien
    tiene que terminar.
    """
    from datetime import datetime as _dt, time as _time, timedelta as _td

    from pos_uniformes.database.models import Producto, TipoPieza, Variante

    hoy = hoy or date.today()
    corte = _dt.combine(hoy - _td(days=dias), _time.min).astimezone()
    contada = Variante.ultimo_conteo_at.is_not(None) & (Variante.ultimo_conteo_at >= corte)

    salida: dict = {}

    filas = session.execute(
        select(
            Producto.escuela_id,
            Producto.nombre,
            func.count(Variante.id),
            func.count(case((contada, 1))),
        )
        .join(Variante, Variante.producto_id == Producto.id)
        .where(Producto.escuela_id.is_not(None), Producto.activo.is_(True))
        .group_by(Producto.escuela_id, Producto.nombre)
    ).all()
    por_escuela: dict[int, list[int]] = {}
    for escuela_id, prenda, total, contadas in filas:
        salida[(int(escuela_id), str(prenda))] = Cobertura(int(total or 0), int(contadas or 0))
        acumulado = por_escuela.setdefault(int(escuela_id), [0, 0])
        acumulado[0] += int(total or 0)
        acumulado[1] += int(contadas or 0)
    for escuela_id, (total, contadas) in por_escuela.items():
        salida[int(escuela_id)] = Cobertura(total, contadas)

    basicos = session.execute(
        select(
            TipoPieza.nombre,
            Producto.nombre,
            func.count(Variante.id),
            func.count(case((contada, 1))),
        )
        .join(Variante, Variante.producto_id == Producto.id)
        .join(TipoPieza, TipoPieza.id == Producto.tipo_pieza_id)
        .where(Producto.escuela_id.is_(None), Producto.activo.is_(True))
        .group_by(TipoPieza.nombre, Producto.nombre)
    ).all()
    por_tipo: dict[str, list[int]] = {}
    for tipo, prenda, total, contadas in basicos:
        salida[("basicos", str(tipo), str(prenda))] = Cobertura(int(total or 0), int(contadas or 0))
        acumulado = por_tipo.setdefault(str(tipo), [0, 0])
        acumulado[0] += int(total or 0)
        acumulado[1] += int(contadas or 0)
    for tipo, (total, contadas) in por_tipo.items():
        salida[("basicos", tipo)] = Cobertura(total, contadas)
    return salida


def cobertura_de(coberturas_dict: dict, escuela_id: int | None, tipo_pieza: str = "", prenda: str = "") -> Cobertura:
    """La Cobertura de un alcance, o una vacía si no se pudo calcular."""
    clave = clave_alcance(escuela_id, tipo_pieza, prenda)
    valor = (coberturas_dict or {}).get(clave)
    return valor if isinstance(valor, Cobertura) else Cobertura()


def ultimos_conteos(session: Session) -> dict:
    """Cuándo se contó cada escuela (y cada prenda básica) por última vez.

    Claves: `escuela_id` (int) para escuelas y `("basicos", tipo_pieza)` para
    básicos. Primero manda la última **jornada terminada** (trae quién);
    si una escuela nunca tuvo jornada, se cae a la fecha de conteo más
    reciente de sus tallas (los conteos de antes de las jornadas).
    """
    from pos_uniformes.database.models import Producto, Variante

    salida: dict = {}
    # 1. Jornadas terminadas: la más reciente por escuela / prenda básica.
    filas = session.execute(
        select(ConteoJornada.escuela_id, ConteoJornada.tipo_pieza, ConteoJornada.empleada_nombre,
               ConteoJornada.empleada_code, ConteoJornada.terminada_at, ConteoJornada.prenda)
        .where(ConteoJornada.terminada_at.is_not(None))
        .order_by(ConteoJornada.terminada_at.desc())
    ).all()
    nombres = nombres_por_codigo(session)
    for escuela_id, tipo_pieza, nombre, code, terminada, prenda in filas:
        quien = mostrar(nombre or code or "", nombres)
        if prenda:
            # Una prenda sola cuenta para esa prenda Y como último toque al
            # alcance completo. Ojo: ese "último toque" ya NO decide si el
            # alcance se esconde del menú — eso lo decide la cobertura, porque
            # una prenda contada no es la escuela contada (ver `coberturas`).
            salida.setdefault(
                clave_alcance(escuela_id, str(tipo_pieza or ""), str(prenda)),
                UltimoConteo(_a_local(terminada), quien),
            )
        clave = int(escuela_id) if escuela_id is not None else ("basicos", str(tipo_pieza or ""))
        if clave not in salida:
            salida[clave] = UltimoConteo(_a_local(terminada), quien)
    # 2. Conteos viejos (sin jornada): la talla contada más recientemente.
    viejos = session.execute(
        select(Producto.escuela_id, Producto.nombre, func.max(Variante.ultimo_conteo_at))
        .join(Variante, Variante.producto_id == Producto.id)
        .where(Producto.escuela_id.is_not(None), Variante.ultimo_conteo_at.is_not(None))
        .group_by(Producto.escuela_id, Producto.nombre)
    ).all()
    ultima_de_escuela: dict[int, datetime] = {}
    for escuela_id, prenda, fecha in viejos:
        if fecha is None:
            continue
        local = _a_local(fecha)
        salida.setdefault((int(escuela_id), str(prenda)), UltimoConteo(local, ""))
        previa = ultima_de_escuela.get(int(escuela_id))
        if previa is None or local > previa:
            ultima_de_escuela[int(escuela_id)] = local
    for escuela_id, fecha in ultima_de_escuela.items():
        # La jornada terminada manda sobre esto (ya se puso arriba); esto solo
        # cubre las escuelas que nunca tuvieron jornada.
        salida.setdefault(int(escuela_id), UltimoConteo(fecha, ""))
    # 3. Básicos sin jornada: por prenda (nombre del producto) y por tipo.
    from pos_uniformes.database.models import TipoPieza

    viejos_basicos = session.execute(
        select(TipoPieza.nombre, Producto.nombre, func.max(Variante.ultimo_conteo_at))
        .join(Variante, Variante.producto_id == Producto.id)
        .join(TipoPieza, TipoPieza.id == Producto.tipo_pieza_id)
        .where(Producto.escuela_id.is_(None), Variante.ultimo_conteo_at.is_not(None))
        .group_by(TipoPieza.nombre, Producto.nombre)
    ).all()
    for tipo, prenda, fecha in viejos_basicos:
        if fecha is None:
            continue
        salida.setdefault(("basicos", str(tipo), str(prenda)), UltimoConteo(_a_local(fecha), ""))
        clave_tipo = ("basicos", str(tipo))
        actual = salida.get(clave_tipo)
        if actual is None or (actual.fecha is not None and actual.quien == "" and _mas_nuevo(fecha, actual.fecha)):
            salida[clave_tipo] = UltimoConteo(_a_local(fecha), "")
    return salida


def _mas_nuevo(a: datetime, b: datetime) -> bool:
    """a > b tolerando naive vs con zona (SQLite vs Postgres)."""
    if (a.tzinfo is None) != (b.tzinfo is None):
        a = a.replace(tzinfo=None)
        b = b.replace(tzinfo=None)
    return a > b


@dataclass(frozen=True)
class FilaTablero:
    """Una escuela (o prenda básica) en el tablero de Conteos: cuándo se contó
    por última vez, quién, cuántas tallas y en qué quedó."""

    titulo: str
    escuela_id: int | None
    tipo_pieza: str
    ultimo: UltimoConteo
    tallas: str            # "51 de 52", "" si no hay jornada
    estado: str            # "Aplicada" / "Por revisar" / "Descartada" / "Conteo viejo" / "Nunca" / "En proceso"
    quien_en_proceso: str  # nombre si hay jornada abierta
    jornada_id: int | None = None   # la última jornada terminada, para abrir su comparativo
    prendas_hechas: int = 0
    prendas_total: int = 0

    @property
    def dias(self) -> int | None:
        return self.ultimo.dias()

    @property
    def prendas_faltantes(self) -> int:
        """Prendas que el último conteo dejó sin contar (la Calceta se contó de
        un color y faltaron los demás — Daniel, 2026-09-22)."""
        return max(0, self.prendas_total - self.prendas_hechas)

    @property
    def quedo_a_medias(self) -> bool:
        return self.prendas_total > 0 and self.prendas_hechas < self.prendas_total


def tablero_conteos(session: Session, *, cache: dict | None = None) -> list[FilaTablero]:
    """TODAS las escuelas y prendas básicas con su último conteo (Daniel,
    2026-09-14: "sé que esas no son todas las escuelas que se han contado").
    Orden: en proceso primero, luego de la contada más reciente a la más
    vieja, y al final las que nunca se han contado."""
    from pos_uniformes.services.catalogo.catalog_school_link_service import list_all_schools
    from pos_uniformes.services.inventario.conteo_service import obtener_variantes_basicos_agrupadas

    ultimos = ultimos_conteos(session)
    abiertas = abiertas_por_alcance(session)
    # Última jornada terminada por alcance: tallas y estado.
    ultimas: dict = {}
    for j in session.scalars(
        select(ConteoJornada).where(ConteoJornada.terminada_at.is_not(None)).order_by(ConteoJornada.terminada_at.desc())
    ).all():
        clave = ("basicos", j.tipo_pieza) if j.escuela_id is None else int(j.escuela_id)
        if clave not in ultimas:
            ultimas[clave] = j
    capturado = capturado_por_jornada(session, [j.id for j in ultimas.values()])
    alcances = alcances_en_lote(session, list(ultimas.values()), cache=cache)

    def fila(titulo: str, escuela_id: int | None, tipo_pieza: str, clave) -> FilaTablero:
        u = ultimos.get(clave, UltimoConteo(None))
        j = ultimas.get(clave)
        abierta = abiertas.get(clave)
        hechas = total = 0
        if j is not None:
            a = avance(session, j, capturado.get(j.id), alcances.get(j.id))
            tallas = f"{a.tallas_hechas} de {a.tallas_total}"
            estado = estado_de(j)
            hechas, total = a.prendas_hechas, a.prendas_total
        elif u.fecha is not None:
            tallas, estado = "", "Conteo viejo"
        else:
            tallas, estado = "", "Nunca"
        quien = ""
        if abierta is not None:
            quien = abierta.empleada_nombre or abierta.empleada_code
            estado = "En proceso"
        return FilaTablero(
            titulo, escuela_id, tipo_pieza, u, tallas, estado, quien,
            j.id if j is not None else None, prendas_hechas=hechas, prendas_total=total,
        )

    filas: list[FilaTablero] = []
    for e in list_all_schools(session):
        eid = int(e["escuela_id"])
        filas.append(fila(str(e["escuela_nombre"]), eid, "", eid))
    try:
        grupos = (cache or {}).get("basicos")
        if grupos is None:
            grupos = obtener_variantes_basicos_agrupadas(session)
            if cache is not None:
                cache["basicos"] = grupos
        tipos = sorted({g["tipo_pieza"] for g in grupos if not g.get("virtual") and g["tipo_pieza"]})
    except Exception:  # noqa: BLE001
        tipos = []
    for t in tipos:
        filas.append(fila(f"Básicos · {t}", None, t, ("basicos", t)))

    def orden(f: FilaTablero):
        if f.quien_en_proceso:
            return (0, 0)
        if f.ultimo.fecha is None:
            return (2, 0)
        return (1, -(f.ultimo.fecha.timestamp()))

    filas.sort(key=orden)
    return filas


@dataclass(frozen=True)
class PorContar:
    """Algo que hay que contar: una escuela o un tipo de básicos, con cuántas
    de sus tallas están sin contar o ya vencieron.

    Se mide **talla por talla**, igual que el mapa, no por la última jornada:
    un tipo contado en dos tandas ya no se ve "a medias" para siempre, y lo
    que se cerró sin terminar sigue apareciendo hasta que de verdad se cuente
    (Daniel, 2026-09-22: la Calceta se contó de un color y faltaban seis).
    """

    titulo: str
    escuela_id: int | None
    tipo_pieza: str
    tallas: int          # cuántas tiene en total
    al_dia: int          # contadas y todavía vigentes
    viejas: int          # contadas pero ya vencieron
    nunca: int           # nunca se han contado
    ultimo: UltimoConteo
    quien_en_proceso: str = ""
    en_rojo: int = 0     # tallas cuya existencia quedó por debajo de cero

    @property
    def faltan(self) -> int:
        return self.viejas + self.nunca

    @property
    def empezado(self) -> bool:
        """Ya se contó una parte: lo que falta es terminar."""
        return self.al_dia > 0 and self.faltan > 0

    @property
    def salud(self) -> str:
        """El mismo semáforo que usan el mapa y el panel.

        Un alcance no es una escuela (puede ser un tipo de básicos), pero la
        pregunta es la misma: ¿se vendió sin contar, le falta contarse, o está
        al día? La regla vive en `conteo_mapa_service.semaforo`."""
        from pos_uniformes.services.inventario import conteo_mapa_service  # noqa: PLC0415

        return conteo_mapa_service.semaforo(
            self.en_rojo, self.faltan, nunca=self.nunca, tallas=self.tallas
        )

    @property
    def motivo(self) -> str:
        if self.en_rojo:
            cuantas = "una talla" if self.en_rojo == 1 else f"{self.en_rojo} tallas"
            return f"{cuantas} en rojo · se vendió sin contar"
        if self.al_dia == 0:
            return "nunca se ha contado" if self.nunca == self.tallas else f"le toca · {self.faltan} tallas"
        return f"faltan {self.faltan} de {self.tallas} tallas"


def lo_que_toca(session: Session, *, limite: int | None = None, mapa: dict | None = None) -> list[PorContar]:
    """Lo que hay que contar hoy, medido talla por talla (el mismo criterio del
    mapa): lo que nunca se contó y lo que ya venció. Lo que alguien está
    contando ahora no entra.

    Orden, de lo que más conviene hacer primero:
      1. lo que está **en rojo** (existencia por debajo de cero: se vendió sin
         contar), de lo más rojo al menos — entra aunque se haya contado ayer;
      2. lo **empezado** (falta poco para cerrarlo), de lo que menos falta al que más;
      3. lo **vencido** entero, de lo más viejo a lo más nuevo;
      4. lo que **nunca** se ha contado, por nombre.

    `mapa`: `conteo_mapa_service.resumen()` ya calculado, para no pedirlo dos veces.
    """
    from pos_uniformes.services.inventario import conteo_mapa_service as mapa_service

    datos = mapa if mapa is not None else mapa_service.resumen(session)
    ultimos = ultimos_conteos(session)
    filas: list[PorContar] = []
    for e in datos.get("escuelas", []):
        filas.append(
            PorContar(
                titulo=str(e["nombre"]), escuela_id=int(e["escuela_id"]), tipo_pieza="",
                tallas=int(e["tallas"]), al_dia=int(e["al_dia"]), viejas=int(e["viejas"]), nunca=int(e["nunca"]),
                ultimo=ultimo_conteo_de(ultimos, int(e["escuela_id"])),
                quien_en_proceso=str(e.get("en_proceso") or ""),
                en_rojo=int(e.get("en_rojo") or 0),
            )
        )
    for b in datos.get("basicos", []):
        tipo = str(b["tipo_pieza"])
        filas.append(
            PorContar(
                titulo=f"Básicos · {tipo}", escuela_id=None, tipo_pieza=tipo,
                tallas=int(b["tallas"]), al_dia=int(b["al_dia"]), viejas=int(b["viejas"]), nunca=int(b["nunca"]),
                ultimo=ultimo_conteo_de(ultimos, None, tipo),
                quien_en_proceso=str(b.get("en_proceso") or ""),
                en_rojo=int(b.get("en_rojo") or 0),
            )
        )
    # Lo que está en rojo entra aunque se haya contado ayer: que el sistema crea
    # que hay menos que nada le gana a cualquier vigencia.
    pendientes = [f for f in filas if (f.faltan > 0 or f.en_rojo) and not f.quien_en_proceso]

    def orden(f: PorContar):
        if f.en_rojo:
            return (0, -f.en_rojo, f.titulo)
        if f.empezado:
            return (1, f.faltan, f.titulo)
        if f.ultimo.fecha is not None:
            return (2, -(f.ultimo.dias() or 0), f.titulo)
        return (3, 0, f.titulo)

    pendientes.sort(key=orden)
    return pendientes[:limite] if limite is not None else pendientes


def ultimo_conteo_de(ultimos: dict, escuela_id: int | None, tipo_pieza: str = "", prenda: str = "") -> UltimoConteo:
    return ultimos.get(clave_alcance(escuela_id, tipo_pieza, prenda), UltimoConteo(None))
