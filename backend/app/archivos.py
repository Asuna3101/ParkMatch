"""Guardado de imágenes subidas por los usuarios.

Las imágenes se guardan en la propia base de datos (tabla «archivo»). Así funcionan igual en
local y en servidores cuyo disco se borra en cada reinicio (como el plan gratis de Render).
Las que se subieron antes a las carpetas uploads/ y privado/ se siguen leyendo desde el disco.
"""
import uuid
from pathlib import Path
from typing import Optional, Tuple

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from . import config
from .models import Archivo

_TIPO_POR_EXTENSION = {ext: tipo for tipo, ext in config.TIPOS_FOTO.items()}


def guardar_imagen(db: Session, archivo: UploadFile, prefijo: str = "", privado: bool = False) -> str:
    """Valida tipo y tamaño, guarda con un nombre aleatorio y devuelve ese nombre.

    Se agrega a la sesión: queda guardado con el commit de quien llama.
    """
    extension = config.TIPOS_FOTO.get(archivo.content_type or "")
    if extension is None:
        raise HTTPException(422, f"«{archivo.filename}» no es una imagen válida. Usa JPG, PNG o WebP.")
    contenido = archivo.file.read(config.MAX_BYTES_FOTO + 1)
    if not contenido:
        raise HTTPException(422, f"«{archivo.filename}» está vacío.")
    if len(contenido) > config.MAX_BYTES_FOTO:
        raise HTTPException(422, f"«{archivo.filename}» pesa más de 5 MB.")
    nombre = f"{prefijo}{uuid.uuid4().hex}{extension}"
    db.add(Archivo(nombre=nombre, tipo=archivo.content_type, contenido=contenido, privado=privado))
    return nombre


def guardar_publica(db: Session, archivo: UploadFile, prefijo: str = "") -> str:
    """Para fotos que cualquiera puede ver. Devuelve la URL relativa."""
    return f"/uploads/{guardar_imagen(db, archivo, prefijo)}"


def leer(db: Session, nombre: str, privado: bool) -> Optional[Tuple[bytes, str]]:
    """Devuelve (contenido, tipo) o None. Una imagen pública nunca entrega un documento privado."""
    registro = db.get(Archivo, nombre)
    if registro is not None:
        return (registro.contenido, registro.tipo) if registro.privado == privado else None

    # Respaldo: archivos guardados en disco por versiones anteriores.
    carpeta: Path = config.CARPETA_PRIVADA if privado else config.CARPETA_UPLOADS
    ruta = (carpeta / nombre).resolve()
    if carpeta.resolve() not in ruta.parents or not ruta.is_file():
        return None
    tipo = _TIPO_POR_EXTENSION.get(ruta.suffix.lower(), "application/octet-stream")
    return ruta.read_bytes(), tipo
