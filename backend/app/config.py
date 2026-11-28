"""Configuración de la aplicación, leída del archivo .env."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/parkmatch",
)
# Render y otros servicios entregan la URL sin driver (postgres://… o postgresql://…).
# SQLAlchemy 2.1 usaría entonces psycopg 3, que no está instalado: se fija psycopg2.
for _prefijo in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefijo):
        DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len(_prefijo):]
SECRET_KEY = os.getenv("SECRET_KEY", "clave-insegura-solo-para-desarrollo")
ALGORITMO_JWT = "HS256"
TOKEN_MINUTOS = int(os.getenv("TOKEN_MINUTOS", "480"))

ORIGENES_CORS = [
    o.strip()
    for o in os.getenv("ORIGENES_CORS", "http://localhost:5173").split(",")
    if o.strip()
]

ZONA = ZoneInfo(os.getenv("ZONA_HORARIA", "America/Lima"))

# Dirección del frontend: se usa para armar los enlaces de los correos y del QR.
FRONTEND_URL = (os.getenv("FRONTEND_URL") or os.getenv("RENDER_EXTERNAL_URL")
                or "http://localhost:5173").rstrip("/")

# Frontend ya compilado (npm run build). Si la carpeta existe, el backend lo sirve en la
# misma dirección que la API: es lo que se usa en el despliegue con Docker.
CARPETA_FRONTEND = Path(os.getenv("CARPETA_FRONTEND", str(RAIZ / "static")))

# Modo demostración: como no hay servidor de correo, el enlace para recuperar
# la contraseña también se devuelve en la respuesta, para poder probarlo.
# Viene APAGADO por defecto: encendido, cualquiera que conozca un correo podría
# cambiar la contraseña de esa cuenta. Actívalo solo en el .env de la demo.
MODO_DEMO = os.getenv("MODO_DEMO", "false").lower() in ("1", "true", "si", "sí")

# Correo saliente (opcional). Si no se configura, los correos se escriben
# en la consola del backend y en el archivo correos_enviados.log.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PUERTO = int(os.getenv("SMTP_PUERTO", "587"))
SMTP_USUARIO = os.getenv("SMTP_USUARIO", "")
SMTP_CLAVE = os.getenv("SMTP_CLAVE", "")
SMTP_REMITENTE = os.getenv("SMTP_REMITENTE", "ParkMatch <no-responder@parkmatch.pe>")

# Notificaciones push del navegador (Web Push, RF-18 a RF-20). Sin claves VAPID el servidor sigue
# funcionando y solo se usan las alertas dentro de la aplicación. Genera las claves con:
#     python generar_vapid.py
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "").strip()
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:soporte@parkmatch.pe").strip()

CARPETA_UPLOADS = RAIZ / "uploads"        # fotos públicas: cocheras y perfiles
CARPETA_UPLOADS.mkdir(exist_ok=True)
CARPETA_PRIVADA = RAIZ / "privado"        # documentos de identidad: nunca públicos
CARPETA_PRIVADA.mkdir(exist_ok=True)

# ---------------------------------------------------------- reglas de negocio
# Recuperación de contraseña (requisito 3): el enlace vale 24 horas.
HORAS_RECUPERACION = 24

# Penalización por exceso de tiempo (requisito 26 · US-19): además del tiempo
# adicional usado, se cobra un 10 % del precio por hora, prorrateado por minuto.
PENALIZACION_PORCENTAJE = 10

# Cada cuántos segundos se buscan reservas en curso que ya pasaron su hora de
# salida, para avisar a ambas partes (US-19). 0 desactiva la revisión.
SEGUNDOS_REVISION_EXCESO = int(os.getenv("SEGUNDOS_REVISION_EXCESO", "60"))

# Política de cancelación (requisito 53 · US-29): hay devolución si se cancela
# con al menos estas horas de anticipación al ingreso.
HORAS_CANCELACION = 2

# Código de acceso (requisito 25): sirve desde estos minutos antes del ingreso
# y hasta la hora de salida reservada.
MINUTOS_ANTES_INGRESO = 30

# Calificaciones (requisito 28 · US-20): se puede calificar hasta estos días
# después de terminada la reserva.
DIAS_PARA_CALIFICAR = 14

# Reglas del anuncio (requisito 6)
MIN_FOTOS = 3
MAX_FOTOS = 8
MAX_BYTES_FOTO = 5 * 1024 * 1024
TIPOS_FOTO = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
