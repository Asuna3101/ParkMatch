"""Notificaciones dentro de la aplicación (requisitos 18, 19, 20 y 55).

Cada aviso se guarda en la tabla notificacion y, una vez confirmada la
transacción, se entrega en tiempo real por el WebSocket a quien esté conectado.
"""
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import push, textos
from .models import Mensaje, Notificacion
from .ws import gestor

_CLAVE = "avisos_pendientes"


def notificar(db: Session, usuario_id: int, tipo: str, titulo: str, texto: str,
              enlace: Optional[str] = None, referencia: Optional[str] = None) -> Optional[Notificacion]:
    """Agrega la notificación a la transacción en curso. Se entrega con despachar().

    Si se indica una referencia (el hecho que origina el aviso) y ya existe una
    notificación con esa referencia para la persona, no se crea otra y devuelve None.
    """
    if referencia:
        ya_pendiente = any(a.usuario_id == usuario_id and a.referencia == referencia
                           for a in db.info.get(_CLAVE, []))
        existente = db.scalar(select(Notificacion.id).where(
            Notificacion.usuario_id == usuario_id, Notificacion.referencia == referencia))
        if ya_pendiente or existente is not None:
            return None
    aviso = Notificacion(usuario_id=usuario_id, tipo=tipo, titulo=titulo[:120],
                         texto=texto[:300], enlace=enlace, referencia=referencia)
    db.add(aviso)
    db.info.setdefault(_CLAVE, []).append(aviso)
    return aviso


def _evento(aviso: Notificacion) -> dict:
    return {"tipo": "notificacion", "notificacion": {
        "id": aviso.id, "tipo": aviso.tipo, "titulo": aviso.titulo, "texto": aviso.texto,
        "enlace": aviso.enlace, "leida": False,
        "creado_en": (aviso.creado_en or datetime.now(timezone.utc)).isoformat(),
    }}


def notificar_mensaje(db: Session, conversacion, emisor, mensaje: Mensaje) -> Optional[Notificacion]:
    """Notificación de un mensaje nuevo para la otra persona del chat (RF-18).

    Los mensajes seguidos se agrupan: mientras la persona no abra la conversación hay UNA sola
    notificación sin leer por chat, que se actualiza («3 mensajes nuevos de Luis»). Al leer el
    chat se marca como leída y el siguiente mensaje crea una notificación nueva.
    """
    destinatario = conversacion.arrendador_id if emisor.id == conversacion.arrendatario_id else conversacion.arrendatario_id
    enlace = f"/chat/{conversacion.id}"
    db.flush()   # asegura mensaje.id y que el conteo incluya este mensaje
    sin_leer = db.scalar(select(func.count()).select_from(Mensaje).where(
        Mensaje.conversacion_id == conversacion.id, Mensaje.emisor_id == emisor.id, Mensaje.leido.is_(False))) or 1
    titulo, texto = textos.aviso_mensaje(emisor.nombre, sin_leer, mensaje.texto)

    vigente = db.scalar(select(Notificacion).where(
        Notificacion.usuario_id == destinatario, Notificacion.tipo == "mensaje",
        Notificacion.enlace == enlace, Notificacion.leida.is_(False)
    ).order_by(Notificacion.id.desc()).limit(1))
    if vigente is None:
        return notificar(db, destinatario, "mensaje", titulo, texto, enlace=enlace,
                         referencia=f"mensaje:{conversacion.id}:{mensaje.id}")
    vigente.titulo, vigente.texto = titulo[:120], texto[:300]
    vigente.creado_en = datetime.now(timezone.utc)
    db.info.setdefault(_CLAVE, []).append(vigente)
    return vigente


def pendientes(db: Session) -> List[tuple]:
    """Saca los avisos ya guardados: lista de (usuario_id, evento)."""
    avisos = db.info.pop(_CLAVE, [])
    return [(a.usuario_id, _evento(a)) for a in avisos if a.id is not None]


def entregar(avisos: List[tuple]) -> None:
    """Entrega avisos ya extraídos con pendientes(): alerta interna en tiempo real y push del navegador."""
    for usuario_id, evento in avisos:
        gestor.enviar_desde_hilo([usuario_id], evento)
        push.enviar_en_segundo_plano(usuario_id, push.carga_de(evento["notificacion"]))


def despachar(db: Session) -> None:
    """Llamar DESPUÉS de db.commit(). Envía por WebSocket los avisos pendientes."""
    entregar(pendientes(db))
