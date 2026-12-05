"""Centro de WhatsApp por la API: para manejarlo desde Arasaka (2026-12-04).

Dany eligió «Por la API del POS»: Arasaka sigue con su candado de solo
lectura sobre la base y, para marcar «ya lo envié», «saltar» o «baja», se lo
pide a esta API. Las reglas para no molestar viven en un solo lugar:
`services/whatsapp/centro_whatsapp_service.py`, igual que la ventana de la
Oficina.

Solo el dueño (gafete VEND-1). Lo que escribe se firma con el usuario ADMIN,
como el resto de las acciones del dueño desde el celular, y solo se permite
conectado a la tienda (la copia de la casa es de consulta).

Nada se manda solo: cada respuesta trae `url` (wa.me con el mensaje listo)
para que quien llama abra el chat y el dueño dé Enviar.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pos_uniformes.api.dependencies import get_current_employee, get_db
from pos_uniformes.api.routers.movil import _solo_tienda, _usuario_admin, _rol
from pos_uniformes.services.whatsapp import centro_whatsapp_service as cw

router = APIRouter(prefix="/api/v1/whatsapp", tags=["whatsapp"])


def _solo_dueno(current) -> None:
    empleada, _payload = current
    if _rol(empleada.codigo) != "dueno":
        raise HTTPException(status_code=403, detail={"error": {
            "code": "solo_dueno", "message": "Solo el dueño maneja el Centro de WhatsApp."}})


def _error(exc: cw.CentroWhatsappError) -> HTTPException:
    return HTTPException(status_code=409, detail={"error": {"code": "regla", "message": str(exc)}})


def _dinero(valor: Decimal) -> str:
    return f"{Decimal(valor or 0):.2f}"


def _aviso_json(a: cw.Aviso) -> dict:
    return {
        "clave": a.clave, "tipo": a.tipo, "cliente_id": a.cliente_id, "nombre": a.nombre,
        "telefono_final": a.telefono[-4:], "descripcion": a.descripcion, "texto": a.texto,
        "pospuesto": a.pospuesto, "url": None if a.pospuesto else cw.url_whatsapp(a.telefono, a.texto),
    }


def _destinataria_json(d: cw.Destinataria, texto: str | None = None) -> dict:
    datos = {"cliente_id": d.cliente_id, "nombre": d.nombre, "telefono_final": d.telefono[-4:],
             "monedero": _dinero(d.monedero), "descanso": d.descanso}
    if texto is not None:
        datos["texto"] = texto
        datos["url"] = cw.url_whatsapp(d.telefono, texto)
    return datos


def _reglas_json() -> dict:
    r = cw.REGLAS
    return {
        "dias_entre_promos": r.dias_entre_promos, "max_promos_30_dias": r.max_promos_30_dias,
        "max_promos_dia": r.max_promos_dia, "hora_inicio": r.hora_inicio, "hora_fin": r.hora_fin,
        "meses_sin_compra": r.meses_sin_compra, "max_avisos_dia": r.max_avisos_dia, "pie_baja": cw.PIE_BAJA,
    }


# ─── Resumen ────────────────────────────────────────────────────────────


@router.get("/resumen")
def resumen(current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    avisos = cw.avisos_pendientes(db)
    return {
        "avisos_por_mandar": sum(1 for a in avisos if not a.pospuesto),
        "avisos_pospuestos": sum(1 for a in avisos if a.pospuesto),
        "promos_enviadas_hoy": cw.promos_enviadas_hoy(db),
        "promos_restantes_hoy": cw.promos_restantes_hoy(db),
        "en_horario": cw.en_horario(cw.ahora()),
        "bajas": len(cw.bajas(db)),
        "campanas_abiertas": [{"id": c.id, "nombre": c.nombre} for c in cw.campanas_abiertas(db)],
        "reglas": _reglas_json(),
    }


# ─── Avisos ─────────────────────────────────────────────────────────────


@router.get("/avisos")
def avisos(current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    return {"avisos": [_aviso_json(a) for a in cw.avisos_pendientes(db)]}


class MarcarAviso(BaseModel):
    clave: str = Field(min_length=1, max_length=80)
    estado: str = Field(pattern="^(enviado|saltado)$")


@router.post("/avisos/marcar")
def marcar_aviso(body: MarcarAviso, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    _solo_tienda()
    aviso = next((a for a in cw.avisos_pendientes(db) if a.clave == body.clave), None)
    if aviso is None:
        raise HTTPException(status_code=404, detail={"error": {
            "code": "sin_aviso", "message": "Ese aviso ya no está pendiente."}})
    try:
        m = cw.registrar_aviso(db, aviso, estado=body.estado, usuario_id=_usuario_admin(db).id)
    except cw.CentroWhatsappError as exc:
        raise _error(exc) from exc
    return {"ok": True, "mensaje_id": m.id}


# ─── Campañas ───────────────────────────────────────────────────────────


class FiltrosIn(BaseModel):
    con_monedero: bool = False
    tipo_cliente_ids: list[int] = Field(default_factory=list)

    def a_filtros(self) -> cw.Filtros:
        return cw.Filtros(con_monedero=self.con_monedero, tipo_cliente_ids=tuple(self.tipo_cliente_ids))


class AudienciaIn(BaseModel):
    filtros: FiltrosIn = Field(default_factory=FiltrosIn)
    texto: str = Field(default="", max_length=2000)


@router.post("/audiencia")
def ver_audiencia(body: AudienciaIn, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    """A quién le llegaría, sin guardar nada (por eso no pide estar en la tienda)."""
    _solo_dueno(current)
    gente = cw.audiencia(db, body.filtros.a_filtros())
    ejemplo = None
    if gente.recibiran and body.texto.strip():
        d = gente.recibiran[0]
        ejemplo = {"nombre": d.nombre, "texto": cw.armar_texto(body.texto, nombre=d.nombre, monedero=d.monedero)}
    return {
        "recibiran": len(gente.recibiran), "descansan": len(gente.descansan), "bajas": gente.bajas,
        "sin_telefono": gente.sin_telefono, "sin_compra_reciente": gente.sin_compra_reciente,
        "promos_restantes_hoy": cw.promos_restantes_hoy(db), "ejemplo": ejemplo,
    }


class CampanaIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    texto: str = Field(min_length=1, max_length=2000)
    filtros: FiltrosIn = Field(default_factory=FiltrosIn)


@router.post("/campanas")
def crear_campana(body: CampanaIn, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    _solo_tienda()
    try:
        c = cw.crear_campana(db, nombre=body.nombre, texto=body.texto, filtros=body.filtros.a_filtros(),
                             usuario_id=_usuario_admin(db).id)
    except cw.CentroWhatsappError as exc:
        raise _error(exc) from exc
    return {"id": c.id, "nombre": c.nombre}


def _campana(db: Session, campana_id: int):
    from pos_uniformes.database.models import WhatsappCampana

    c = db.get(WhatsappCampana, int(campana_id))
    if c is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "sin_campana", "message": "No existe esa campaña."}})
    return c


@router.get("/campanas/{campana_id}")
def ver_campana(campana_id: int, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    """La campaña y quién sigue (con su mensaje y su enlace listos)."""
    _solo_dueno(current)
    c = _campana(db, campana_id)
    avance = cw.pendientes_de_campana(db, c.id)
    siguiente = avance.pendientes[0] if avance.pendientes else None
    return {
        "id": c.id, "nombre": c.nombre, "texto": c.texto, "cerrada": c.cerrada_en is not None,
        "hechas": avance.hechas, "faltan": len(avance.pendientes), "restantes_hoy": avance.restantes_hoy,
        "en_horario": avance.en_horario,
        "siguiente": _destinataria_json(siguiente, cw.texto_para(c, siguiente)) if siguiente else None,
        "puede_enviar": cw.puede_enviar_promo(db, c.id, siguiente) if siguiente else None,
    }


class MarcarPromo(BaseModel):
    cliente_id: int
    estado: str = Field(pattern="^(enviado|saltado|baja)$")


@router.post("/campanas/{campana_id}/marcar")
def marcar_promo(campana_id: int, body: MarcarPromo, current=Depends(get_current_employee),
                 db: Session = Depends(get_db)) -> dict:
    """«Ya lo envié», «Saltar» o «Pidió BAJA» (baja = marca la baja y la salta)."""
    _solo_dueno(current)
    _solo_tienda()
    c = _campana(db, campana_id)
    usuario_id = _usuario_admin(db).id
    persona = next((d for d in cw.pendientes_de_campana(db, c.id).pendientes if d.cliente_id == body.cliente_id), None)
    if persona is None:
        raise HTTPException(status_code=404, detail={"error": {
            "code": "sin_pendiente", "message": "Esa clienta ya no está pendiente en esta campaña."}})
    try:
        if body.estado == cw.ENVIADO:
            motivo = cw.puede_enviar_promo(db, c.id, persona)
            if motivo:
                raise cw.CentroWhatsappError(motivo)
            m = cw.registrar_promo(db, c, persona, estado=cw.ENVIADO, usuario_id=usuario_id)
        else:
            if body.estado == "baja":
                cw.marcar_baja(db, persona.cliente_id, usuario_id=usuario_id)
            m = cw.registrar_promo(db, c, persona, estado=cw.SALTADO, usuario_id=usuario_id)
    except cw.CentroWhatsappError as exc:
        raise _error(exc) from exc
    return {"ok": True, "mensaje_id": m.id}


@router.post("/campanas/{campana_id}/cerrar")
def cerrar_campana(campana_id: int, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    _solo_tienda()
    c = _campana(db, campana_id)
    cw.cerrar_campana(db, c.id, usuario_id=_usuario_admin(db).id)
    return {"ok": True}


# ─── Bajas e historial ──────────────────────────────────────────────────


@router.get("/bajas")
def ver_bajas(current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    return {"bajas": [
        {"cliente_id": c.id, "nombre": c.nombre, "desde": c.whatsapp_baja_en.isoformat() if c.whatsapp_baja_en else None,
         "motivo": c.whatsapp_baja_motivo or ""}
        for c in cw.bajas(db)
    ]}


class BajaIn(BaseModel):
    cliente_id: int
    motivo: str = Field(default="Respondió BAJA", max_length=200)


@router.post("/bajas")
def marcar_baja(body: BajaIn, current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    _solo_tienda()
    try:
        cw.marcar_baja(db, body.cliente_id, usuario_id=_usuario_admin(db).id, motivo=body.motivo)
    except cw.CentroWhatsappError as exc:
        raise _error(exc) from exc
    return {"ok": True}


class QuitarBajaIn(BaseModel):
    motivo: str = Field(min_length=1, max_length=200)


@router.post("/bajas/{cliente_id}/quitar")
def quitar_baja(cliente_id: int, body: QuitarBajaIn, current=Depends(get_current_employee),
                db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    _solo_tienda()
    try:
        cw.quitar_baja(db, cliente_id, usuario_id=_usuario_admin(db).id, motivo=body.motivo)
    except cw.CentroWhatsappError as exc:
        raise _error(exc) from exc
    return {"ok": True}


@router.get("/historial")
def ver_historial(current=Depends(get_current_employee), db: Session = Depends(get_db)) -> dict:
    _solo_dueno(current)
    from pos_uniformes.database.models import Cliente

    filas = []
    for m in cw.historial(db, limite=200):
        cliente = db.get(Cliente, m.cliente_id) if m.cliente_id else None
        filas.append({
            "fecha": m.created_at.isoformat() if m.created_at else None, "nombre": cliente.nombre if cliente else "",
            "telefono_final": m.telefono[-4:], "tipo": m.tipo, "clave": m.clave, "estado": m.estado,
        })
    return {"historial": filas}
