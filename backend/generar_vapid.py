"""Genera el par de claves VAPID para las notificaciones push del navegador.

Uso (desde la carpeta backend, con el entorno virtual activo):
    python generar_vapid.py

Copia las dos líneas que imprime en tu archivo .env y reinicia el backend.
La clave privada es un secreto: no la subas a GitHub ni la compartas.
"""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


clave = ec.generate_private_key(ec.SECP256R1())
privada = _b64(clave.private_numbers().private_value.to_bytes(32, "big"))
publica = _b64(clave.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

print("# Pega estas líneas en backend/.env")
print(f"VAPID_PUBLIC_KEY={publica}")
print(f"VAPID_PRIVATE_KEY={privada}")
print("VAPID_SUBJECT=mailto:tu-correo@ejemplo.com")
