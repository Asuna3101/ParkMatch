"""Notificaciones push reales del navegador (Web Push + VAPID) — RF-18, RF-19 y RF-20.

Diferencia importante:
  · Alerta interna: la notificación guardada en la base de datos y mostrada dentro de ParkMatch.
  · Push real: un mensaje que el servidor entrega al navegador a través de su servicio de push,
    y que el navegador muestra aunque la pestaña de ParkMatch esté cerrada.

Si faltan las claves VAPID o la librería pywebpush, `disponible()` es False y todo sigue
funcionando solo con alertas internas. Un fallo al enviar nunca rompe la operación del usuario.
"""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from sqlalchemy import delete, select

from . import config
from .database import SessionLocal
from .models import PushSuscripcion

registro = logging.getLogger("parkmatch.push")
_hilos = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push")


def _libreria():
    try:
        import pywebpush
        return pywebpush
    except ImportError:   # la dependencia es opcional en tiempo de ejecución
        return None


def disponible() -> bool:
    """¿Puede este servidor enviar push? Necesita las claves VAPID y la librería."""
    return bool(config.VAPID_PUBLIC_KEY and config.VAPID_PRIVATE_KEY and _libreria())


def carga_de(aviso) -> dict:
    """Contenido de la notificación que recibe el service worker."""
    return {"id": aviso.get("id"), "titulo": aviso["titulo"], "texto": aviso["texto"],
            "enlace": aviso.get("enlace") or "/", "tag": aviso.get("enlace") or f"n{aviso.get('id')}"}


def _enviar_uno(suscripcion: dict, carga: dict) -> Optional[int]:
    """Envía a un navegador. Devuelve el código HTTP si el servicio de push rechazó la suscripción."""
    lib = _libreria()
    try:
        lib.webpush(
            subscription_info={"endpoint": suscripcion["endpoint"],
                               "keys": {"p256dh": suscripcion["p256dh"], "auth": suscripcion["auth"]}},
            data=json.dumps(carga, ensure_ascii=False),
            vapid_private_key=config.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": config.VAPID_SUBJECT},   # pywebpush modifica el diccionario: uno nuevo por envío
            ttl=3600,
        )
        return None
    except Exception as error:   # noqa: BLE001 — cualquier fallo de red o de la librería
        respuesta = getattr(error, "response", None)
        return getattr(respuesta, "status_code", -1)


def enviar_a_usuario(usuario_id: int, carga: dict) -> int:
    """Envía la carga a todos los navegadores de la persona. Devuelve cuántos la recibieron."""
    if not disponible():
        return 0
    with SessionLocal() as db:
        suscripciones = db.scalars(select(PushSuscripcion).where(PushSuscripcion.usuario_id == usuario_id)).all()
        datos = [{"id": s.id, "endpoint": s.endpoint, "p256dh": s.p256dh, "auth": s.auth} for s in suscripciones]
    entregados, caducadas = 0, []
    for suscripcion in datos:
        codigo = _enviar_uno(suscripcion, carga)
        if codigo is None:
            entregados += 1
        elif codigo in (404, 410):          # el navegador ya no acepta push: se elimina la suscripción
            caducadas.append(suscripcion["id"])
        else:
            registro.warning("Push no entregado (código %s) para la suscripción %s", codigo, suscripcion["id"])
    if caducadas:
        with SessionLocal() as db:
            db.execute(delete(PushSuscripcion).where(PushSuscripcion.id.in_(caducadas)))
            db.commit()
    return entregados


def enviar_en_segundo_plano(usuario_id: int, carga: dict) -> None:
    """No hace esperar al usuario que originó la acción mientras se contacta al servicio de push."""
    if not disponible():
        return
    _hilos.submit(_seguro, usuario_id, carga)


def _seguro(usuario_id: int, carga: dict) -> None:
    try:
        enviar_a_usuario(usuario_id, carga)
    except Exception:   # noqa: BLE001
        registro.exception("Error inesperado al enviar push")
