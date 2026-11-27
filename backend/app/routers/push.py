"""Suscripciones a notificaciones push del navegador (RF-18, RF-19 y RF-20)."""
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config, push, schemas
from ..database import get_db
from ..deps import usuario_actual
from ..models import PushSuscripcion, Usuario

router = APIRouter(prefix="/api/push", tags=["Notificaciones push"])


@router.get("/config")
def configuracion(usuario: Usuario = Depends(usuario_actual)):
    """¿Puede este servidor enviar push? Con la clave pública el navegador crea su suscripción."""
    habilitado = push.disponible()
    return {"habilitado": habilitado, "clave_publica": config.VAPID_PUBLIC_KEY if habilitado else None}


@router.post("/suscripciones", status_code=status.HTTP_201_CREATED)
def suscribir(datos: schemas.PushSuscripcionEntrada, peticion: Request,
              usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Registra este navegador. Si ya estaba registrado (aunque fuera por otra cuenta), pasa a esta persona."""
    agente = (peticion.headers.get("user-agent") or "")[:200] or None
    existente = db.scalar(select(PushSuscripcion).where(PushSuscripcion.endpoint == datos.endpoint))
    if existente is None:
        db.add(PushSuscripcion(usuario_id=usuario.id, endpoint=datos.endpoint, p256dh=datos.keys.p256dh,
                               auth=datos.keys.auth, agente=agente))
    else:
        existente.usuario_id, existente.p256dh, existente.auth, existente.agente = (
            usuario.id, datos.keys.p256dh, datos.keys.auth, agente)
    db.commit()
    return {"suscrito": True}


@router.post("/suscripciones/baja", status_code=status.HTTP_204_NO_CONTENT)
def dar_de_baja(datos: schemas.PushBajaEntrada, usuario: Usuario = Depends(usuario_actual),
                db: Session = Depends(get_db)):
    """Quita este navegador. Solo puede quitar sus propias suscripciones."""
    db.execute(delete(PushSuscripcion).where(PushSuscripcion.endpoint == datos.endpoint,
                                             PushSuscripcion.usuario_id == usuario.id))
    db.commit()
