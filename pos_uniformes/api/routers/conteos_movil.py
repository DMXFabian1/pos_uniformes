"""Contar desde el celular: la misma hoja de siempre, sin papel.

Cinco puertas bajo `/api/v1/movil/conteos`, todas con JWT y con el candado
de "solo en tienda" (en casa el snapshot es de solo lectura):

    GET  /                    mis jornadas a medias + qué se puede empezar
    POST /                    abrir una jornada (escuela o prenda básica)
    GET  /{id}                la hoja: prendas numeradas, tallas y lo capturado
    POST /{id}/tallas         guardar (corregible; vacío = no la conté)
    POST /{id}/terminar       cerrar; queda pendiente de la revisión de Daniel

Reglas que se conservan del kiosko: no viaja el stock del sistema, vacío no
es cero, y nada toca el inventario hasta que Daniel aplique.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pos_uniformes.api.dependencies import get_current_employee, get_db
from pos_uniformes.api.routers.movil import _solo_tienda
from pos_uniformes.services.nombres_empleadas_service import mostrar as _nombre_de

router = APIRouter(prefix="/api/v1/movil/conteos", tags=["movil-conteos"])


class AbrirRequest(BaseModel):
    escuela_id: int | None = None
    tipo_pieza: str = ""
    prenda: str = ""   # básicos: una sola prenda (nombre del producto)


class TallaIn(BaseModel):
    variante_id: int
    fisico: int | None = Field(default=None, ge=0, le=999999)
    pedido: int | None = Field(default=None, ge=0, le=999999)


class TallasRequest(BaseModel):
    items: list[TallaIn]
    reemplazar: bool = False   # True = pisar lo que otra capturó con otro número


def _quien(empleada) -> tuple[str, str]:
    code = str(empleada.codigo).strip().upper()
    nombre = str(empleada.nombre_completo or "")
    return code, f"{nombre} ({code})" if nombre else code


def _jornada_mia(db: Session, jornada_id: int, code: str):
    from pos_uniformes.database.models import ConteoJornada
    from pos_uniformes.services.inventario.conteo_jornada_service import puede_seguirla

    j = db.get(ConteoJornada, jornada_id)
    if j is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "no_existe", "message": "Esa jornada no existe."}})
    if not puede_seguirla(j, code):
        raise HTTPException(status_code=403, detail={"error": {
            "code": "jornada_ajena",
            "message": f"Esa jornada la abrió {_nombre_de(j.empleada_nombre or j.empleada_code)}."}})
    return j


@router.get("")
def listar(current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    """Mis jornadas a medias (y las de otras, marcadas) + qué escuelas tocan."""
    from pos_uniformes.services.inventario import conteo_jornada_service as jn

    empleada, _p = current
    code, _ = _quien(empleada)
    abiertas = []
    for j in jn.jornadas_abiertas(db):
        a = jn.avance(db, j)
        d = jn._dict_ref(jn.ref(j))
        d.update({
            "mia": jn.puede_seguirla(j, code),
            "avance": {"tallas_hechas": a.tallas_hechas, "tallas_total": a.tallas_total,
                       "prendas_hechas": a.prendas_hechas, "prendas_total": a.prendas_total},
        })
        abiertas.append(d)

    escuelas: list[dict] = []
    vencidas_ids: set[int] = set()
    try:
        from pos_uniformes.services.inventario.conteo_calendario_service import escuelas_con_conteo_vencido

        vencidas = escuelas_con_conteo_vencido(db)
        # ⚠ solo para las que ya se contaron y se les pasó la vigencia; una
        # escuela nunca contada va en su propio grupo, no con alerta (si todo
        # trae ⚠, nada destaca — Daniel 2026-09-18).
        vencidas_ids = {
            int(v.escuela_id) for v in vencidas
            if getattr(v, "escuela_id", None) and getattr(v, "dias_para_vencer", None) is not None
        }
    except Exception:  # noqa: BLE001 — sin calendario igual se puede contar
        db.rollback()
    from pos_uniformes.services.catalogo.catalog_school_link_service import list_all_schools

    # Cuándo se contó cada una: para no contar la misma escuela a cada rato.
    try:
        ultimos = jn.ultimos_conteos(db)
    except Exception:  # noqa: BLE001
        db.rollback()
        ultimos = {}

    # Quién está contando qué ahora mismo: la ficha dice "En proceso · Fanny"
    # y al tocarla se sigue esa jornada en vez de abrir otra.
    en_proceso = {}
    for j in jn.jornadas_abiertas(db):
        clave = jn.clave_alcance(j.escuela_id, j.tipo_pieza, getattr(j, "prenda", ""))
        en_proceso.setdefault(clave, {"jornada_id": j.id, "quien": _nombre_de(j.empleada_nombre or j.empleada_code), "cuando": jn.cuando(j.iniciada_at), "hoja": jn.ref(j).hoja_texto})

    def _ultimo(escuela_id, tipo_pieza="", prenda=""):
        u = jn.ultimo_conteo_de(ultimos, escuela_id, tipo_pieza, prenda)
        dias = None
        if u.fecha is not None:
            f = u.fecha.astimezone().date() if u.fecha.tzinfo else u.fecha.date()
            dias = (date.today() - f).days
        return {"texto": u.texto(), "dias": dias, "quien": u.quien, "reciente": u.reciente()}

    for e in list_all_schools(db):
        escuelas.append({
            "escuela_id": int(e["escuela_id"]), "nombre": str(e["escuela_nombre"]),
            "toca": int(e["escuela_id"]) in vencidas_ids,
            "ultimo": _ultimo(int(e["escuela_id"])),
            "en_proceso": en_proceso.get(int(e["escuela_id"])),
        })
    escuelas.sort(key=lambda x: (not x["toca"], x["nombre"]))

    from pos_uniformes.services.inventario.conteo_service import obtener_variantes_basicos_agrupadas

    try:
        grupos = [g for g in obtener_variantes_basicos_agrupadas(db) if not g.get("virtual") and g["tipo_pieza"]]
    except Exception:  # noqa: BLE001
        db.rollback()
        grupos = []
    # Por tipo, y dentro de cada tipo sus prendas: "a veces no quiero contar
    # todos los pantalones, solo un tipo o solo un color" (Daniel 2026-09-14).
    basicos = []
    for t in sorted({g["tipo_pieza"] for g in grupos}):
        prendas = [str(g["producto_nombre"]) for g in grupos if g["tipo_pieza"] == t]
        cortos = [jn.nombre_corto_prenda(pr) for pr in prendas]
        # Dos prendas con el mismo nombre corto ("Camisa Cuello olan Blanca" ×2):
        # se enseña el completo para que la ficha no salga repetida.
        repetidos = {c for c in cortos if cortos.count(c) > 1}
        basicos.append({
            "tipo_pieza": t, "ultimo": _ultimo(None, t), "en_proceso": en_proceso.get(("basicos", t)),
            "prendas": [{
                "nombre": pr, "corto": pr if jn.nombre_corto_prenda(pr) in repetidos else jn.nombre_corto_prenda(pr),
                "ultimo": _ultimo(None, t, pr), "en_proceso": en_proceso.get(("basicos", t, pr)),
            } for pr in prendas],
        })
    return {"modo": "tienda" if _es_tienda() else "casa", "abiertas": abiertas, "escuelas": escuelas, "basicos": basicos}


def _es_tienda() -> bool:
    try:
        _solo_tienda()
        return True
    except HTTPException:
        return False


# ── Mapa de conteos (qué está contado y qué no), por capas ──────────────────
@router.get("/mapa")
def mapa(current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    from pos_uniformes.services.inventario import conteo_mapa_service as mapa_svc

    return mapa_svc.resumen(db)


@router.get("/mapa/escuela/{escuela_id}")
def mapa_escuela(escuela_id: int, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    from pos_uniformes.services.inventario import conteo_mapa_service as mapa_svc

    return mapa_svc.escuela(db, escuela_id)


@router.get("/mapa/basicos/{tipo_pieza}")
def mapa_basicos(tipo_pieza: str, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    from pos_uniformes.services.inventario import conteo_mapa_service as mapa_svc

    return mapa_svc.basicos(db, tipo_pieza)


# ── Cómo va cada escuela (conteo, stock, pedido, venta y demanda) ───────────
@router.get("/escuelas")
def escuelas(current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    """Las escuelas ordenadas por lo que más urge, con todo lo suyo junto.

    Es lo mismo que enseña el mapa del panel, pero para el celular: no se
    calcula aquí nada, lo arma `escuela_estado_service`."""
    from pos_uniformes.services.escuelas import escuela_estado_service as ee

    orden = {"rojo": 0, "ambar": 1, "verde": 2}
    filas = [
        {
            "escuela_id": est.escuela_id,
            "nombre": est.nombre,
            "niveles": est.niveles,
            "salud": est.salud,
            "titular": est.titular,
            "tallas": est.tallas,
            "al_dia": est.al_dia,
            "pct_al_dia": est.pct_al_dia,
            "en_rojo": est.en_rojo,
            "faltan": est.faltan_de_contar,
            "agotadas": est.agotadas,
            "piezas": est.piezas_en_tienda,
            "vendido": est.vendido_piezas,
            "pedido": len(est.pedido),
            "faltas": len(est.faltas_sentidas),
            "ultimo": est.ultimo_conteo.texto(),
            "en_proceso": est.quien_en_proceso,
        }
        for est in ee.estados_de_todas(db).values()
    ]
    filas.sort(key=lambda f: (orden.get(f["salud"], 3), -f["en_rojo"], -f["faltan"], f["nombre"]))
    return {"escuelas": filas}


@router.post("")
def abrir(body: AbrirRequest, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_tienda()
    from pos_uniformes.services.inventario import conteo_jornada_service as jn

    empleada, _p = current
    code, _ = _quien(empleada)
    if body.escuela_id is None and not body.tipo_pieza.strip():
        raise HTTPException(status_code=422, detail={"error": {
            "code": "sin_alcance", "message": "Elige una escuela o una prenda de básicos."}})
    try:
        j = jn.abrir_jornada(
            db, escuela_id=body.escuela_id, tipo_pieza=body.tipo_pieza.strip(), prenda=body.prenda.strip(),
            empleada_code=code, empleada_nombre=str(empleada.nombre_completo or ""),
        )
    except jn.JornadaEnProceso as en_proceso:
        # Una sola abierta por escuela: se devuelve la que ya existe, con la
        # marca, y el celular la sigue. Nadie se pisa con nadie.
        db.rollback()
        hoja = jn.hoja_de_jornada(db, en_proceso.jornada)
        hoja["en_proceso"] = {"quien": _nombre_de(en_proceso.jornada.empleada_nombre or en_proceso.jornada.empleada_code)}
        return hoja
    db.commit()
    db.refresh(j)
    return jn.hoja_de_jornada(db, j)


@router.get("/{jornada_id}")
def hoja(jornada_id: int, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    from pos_uniformes.services.inventario import conteo_jornada_service as jn

    empleada, _p = current
    code, _ = _quien(empleada)
    j = _jornada_mia(db, jornada_id, code)
    return jn.hoja_de_jornada(db, j)


@router.post("/{jornada_id}/tallas")
def guardar(jornada_id: int, body: TallasRequest, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_tienda()
    from pos_uniformes.services.inventario import conteo_jornada_service as jn

    empleada, _p = current
    code, contado_por = _quien(empleada)
    j = _jornada_mia(db, jornada_id, code)
    if j.terminada_at is not None:
        raise HTTPException(status_code=409, detail={"error": {
            "code": "terminada", "message": "Esa jornada ya se terminó."}})
    res = jn.guardar_tallas(db, j, [i.model_dump() for i in body.items], contado_por=contado_por, reemplazar_ajenas=body.reemplazar)
    db.commit()
    a = jn.avance(db, j)
    # Lo que otra capturó con otro número no se pisó: el celular pregunta y,
    # si la empleada dice que sí, vuelve a mandar con reemplazar=true.
    conflictos = [{
        "variante_id": c.variante_id, "producto": c.producto, "talla": c.talla,
        "quien": c.nombre_corto, "fisico_suyo": c.fisico_suyo, "fisico_tuyo": c.fisico_tuyo, "cuando": c.cuando,
    } for c in res.conflictos]
    return {"ok": True, "guardadas": res.guardadas, "conflictos": conflictos, "avance": {
        "tallas_hechas": a.tallas_hechas, "tallas_total": a.tallas_total,
        "prendas_hechas": a.prendas_hechas, "prendas_total": a.prendas_total}}


@router.post("/{jornada_id}/terminar")
def terminar(jornada_id: int, current: tuple = Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_tienda()
    from pos_uniformes.services.inventario import conteo_jornada_service as jn

    empleada, _p = current
    code, _ = _quien(empleada)
    j = _jornada_mia(db, jornada_id, code)
    if j.terminada_at is None:
        jn.terminar_jornada(db, j, empleada_code=code)
        db.commit()
    a = jn.avance(db, j)
    return {"ok": True, "tallas": a.tallas_hechas, "de": a.tallas_total,
            "mensaje": f"Listo. {a.tallas_hechas} tallas quedaron pendientes de que Daniel las revise."}
