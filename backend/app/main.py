"""ParkMatch — API del MVP.

Para levantarla:   uvicorn app.main:app --reload
Documentación interactiva:   http://localhost:8000/docs
"""
import asyncio
import logging

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import archivos, avisos, config, schemas
from .database import SessionLocal, get_db
from .inicializar import asegurar_base_de_datos
from .models import Conversacion, Usuario
from .routers import admin, auth, chat, cocheras, comunidad, cuenta, perfil, push, reservas
from .security import leer_token
from .ws import gestor

app = FastAPI(title="ParkMatch API", version="1.0.0",
              description="Marketplace P2P para la reserva de cocheras entre particulares.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ORIGENES_CORS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/demo", StaticFiles(directory=config.RAIZ / "demo_fotos"), name="demo")

app.include_router(auth.router)
app.include_router(cocheras.router)
app.include_router(reservas.router)
app.include_router(chat.router)
app.include_router(cuenta.router)
app.include_router(perfil.router)
app.include_router(comunidad.router)
app.include_router(admin.router)
app.include_router(push.router)


@app.on_event("startup")
def _preparar_base_de_datos():
    asegurar_base_de_datos()


def _revisar_excesos_una_vez() -> None:
    with SessionLocal() as db:
        reservas.avisar_tiempo_excedido(db)


async def _revisar_excesos_periodicamente() -> None:
    """Cada SEGUNDOS_REVISION_EXCESO busca reservas en curso que pasaron su hora de salida (US-19)."""
    while True:
        await asyncio.sleep(config.SEGUNDOS_REVISION_EXCESO)
        try:
            await run_in_threadpool(_revisar_excesos_una_vez)
        except Exception:   # un fallo puntual (p. ej. la base reiniciándose) no debe detener la revisión
            logging.getLogger("parkmatch").exception("Falló la revisión de reservas excedidas")


@app.on_event("startup")
async def _iniciar_revision_de_excesos():
    if config.SEGUNDOS_REVISION_EXCESO > 0:
        app.state.revision_excesos = asyncio.create_task(_revisar_excesos_periodicamente())


@app.on_event("shutdown")
async def _detener_revision_de_excesos():
    tarea = getattr(app.state, "revision_excesos", None)
    if tarea is not None:
        tarea.cancel()

_ETIQUETAS = {
    "nombre": "El nombre", "correo": "El correo", "contrasena": "La contraseña",
    "telefono": "El teléfono", "rol": "El tipo de cuenta", "texto": "El mensaje",
    "medio": "El medio de pago", "inicio": "La hora de ingreso", "fin": "La hora de salida",
    "precio_hora": "El precio por hora", "franjas": "El calendario",
}
_MOTIVOS = {
    "missing": "es obligatorio.",
    "string_too_short": "es demasiado corto.",
    "string_too_long": "es demasiado largo.",
    "greater_than": "debe ser mayor que cero.",
    "literal_error": "no es una opción válida.",
    "too_short": "necesita al menos un elemento.",
}


@app.exception_handler(RequestValidationError)
async def error_de_validacion(request: Request, error: RequestValidationError):
    """Convierte el primer error de validación en un mensaje legible en español."""
    primero = error.errors()[0]
    campo = next((p for p in reversed(primero["loc"]) if isinstance(p, str) and p != "body"), "")
    etiqueta = _ETIQUETAS.get(campo, f"El campo «{campo}»" if campo else "El dato enviado")
    tipo, original = primero["type"], primero["msg"]

    if "email address" in original:
        mensaje = "Escribe un correo válido, por ejemplo nombre@correo.com."
    elif tipo == "value_error":
        mensaje = original.replace("Value error, ", "")   # ya viene en español
    else:
        mensaje = f"{etiqueta} {_MOTIVOS.get(tipo, 'no es válido.')}"
    return JSONResponse(status_code=422, content={"detail": mensaje})


@app.get("/api/salud", tags=["Sistema"])
def salud():
    return {"estado": "ok"}


@app.get("/uploads/{nombre}", include_in_schema=False)
def imagen_publica(nombre: str, db: Session = Depends(get_db)):
    """Fotos de cocheras y perfiles. Los documentos de identidad nunca salen por aquí."""
    encontrado = archivos.leer(db, nombre, privado=False)
    if encontrado is None:
        raise HTTPException(404, "No encontramos esa imagen.")
    contenido, tipo = encontrado
    # El nombre es aleatorio y no cambia nunca: el navegador puede guardarla en caché.
    return Response(content=contenido, media_type=tipo,
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


# ---------------------------------------------------------------- WebSocket
def _usuario_del_token(token: str):
    usuario_id = leer_token(token)
    if usuario_id is None:
        return None
    with SessionLocal() as db:
        return db.get(Usuario, usuario_id)


def _procesar_mensaje(usuario_id: int, conversacion_id: int, texto: str, cliente_id=None):
    """Valida, guarda y devuelve (destinatarios, evento). Corre en un hilo."""
    with SessionLocal() as db:
        conversacion = db.get(Conversacion, conversacion_id)
        if conversacion is None or usuario_id not in (conversacion.arrendatario_id, conversacion.arrendador_id):
            return None
        evento = chat.guardar_mensaje(db, conversacion, usuario_id, texto, cliente_id)
        return [conversacion.arrendatario_id, conversacion.arrendador_id], evento, avisos.pendientes(db)


def _procesar_lectura(usuario_id: int, conversacion_id: int):
    """Marca como leída una conversación. Devuelve la lista de (destinatarios, evento) o None."""
    with SessionLocal() as db:
        conversacion = db.get(Conversacion, conversacion_id)
        if conversacion is None or usuario_id not in (conversacion.arrendatario_id, conversacion.arrendador_id):
            return None
        return chat.marcar_leidos(db, conversacion, usuario_id) or None


@app.websocket("/ws")
async def canal(ws: WebSocket, token: str = ""):
    """Canal en tiempo real. El cliente se identifica con su token JWT.

    Cliente → servidor:  {"tipo": "mensaje", "conversacion_id": 1, "texto": "Hola", "cliente_id": "abc"}
                         {"tipo": "leer", "conversacion_id": 1}      {"tipo": "ping"}
    Servidor → cliente:  {"tipo": "mensaje", "mensaje": {...}}
                         {"tipo": "lectura", "conversacion_id": 1, "lector_id": 2}
                         {"tipo": "reserva", "evento": "confirmada", ...}
    """
    usuario = await run_in_threadpool(_usuario_del_token, token)
    if usuario is None:
        await ws.close(code=4401)
        return

    await gestor.conectar(usuario.id, ws)
    try:
        while True:
            try:
                datos = await ws.receive_json()
            except ValueError:
                await ws.send_json({"tipo": "error", "detalle": "El mensaje no es válido."})
                continue
            if not isinstance(datos, dict):
                continue
            if datos.get("tipo") == "ping":
                await ws.send_json({"tipo": "pong"})
                continue
            if datos.get("tipo") == "leer":
                try:
                    lectura = await run_in_threadpool(_procesar_lectura, usuario.id, int(datos.get("conversacion_id")))
                except (TypeError, ValueError):
                    continue
                for destinatarios, evento in lectura or []:
                    await gestor.enviar(destinatarios, evento)
                continue
            if datos.get("tipo") != "mensaje":
                continue
            try:
                entrada = schemas.MensajeEntrada(texto=str(datos.get("texto", "")), cliente_id=datos.get("cliente_id"))
                conversacion_id = int(datos.get("conversacion_id"))
            except (ValidationError, TypeError, ValueError):
                await ws.send_json({"tipo": "error", "detalle": "El mensaje no es válido."})
                continue
            resultado = await run_in_threadpool(_procesar_mensaje, usuario.id, conversacion_id,
                                                entrada.texto, entrada.cliente_id)
            if resultado is None:
                await ws.send_json({"tipo": "error", "detalle": "No participas en esa conversación."})
                continue
            destinatarios, evento, avisos_pendientes = resultado
            await gestor.enviar(destinatarios, evento)
            await run_in_threadpool(avisos.entregar, avisos_pendientes)   # la notificación llega después del mensaje
    except WebSocketDisconnect:
        pass
    finally:
        gestor.desconectar(usuario.id, ws)


# ------------------------------------------------------- frontend compilado
# Va al final para no tapar ninguna ruta de la API. Cualquier ruta que no sea un archivo
# real (p. ej. /reservas o /cocheras/3) devuelve index.html y la resuelve React Router.
if (config.CARPETA_FRONTEND / "index.html").is_file():
    _RAIZ_FRONTEND = config.CARPETA_FRONTEND.resolve()

    @app.get("/{ruta:path}", include_in_schema=False)
    def frontend(ruta: str):
        if ruta == "ws" or ruta.startswith(("api/", "uploads/", "demo/")):
            raise HTTPException(404, "No encontramos esa dirección.")
        archivo = (_RAIZ_FRONTEND / ruta).resolve()
        if ruta and _RAIZ_FRONTEND in archivo.parents and archivo.is_file():
            # Los archivos de /assets llevan un hash en el nombre: se pueden guardar en caché.
            cache = "public, max-age=31536000, immutable" if ruta.startswith("assets/") else "no-cache"
            return FileResponse(archivo, headers={"Cache-Control": cache})
        return FileResponse(_RAIZ_FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
