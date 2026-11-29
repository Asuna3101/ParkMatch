"""Textos de las notificaciones (RF-18, RF-19 y RF-20).

Funciones puras, en hora de Lima y en soles, sin tocar la base de datos.
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from . import config

_DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def _local(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        return momento.replace(tzinfo=config.ZONA)
    return momento.astimezone(config.ZONA)


def _hora(momento: datetime) -> str:
    texto = _local(momento).strftime("%H:%M")
    return "24:00" if texto == "23:59" else texto


def fecha_corta(momento: datetime) -> str:
    """«mar 3 mar» para un martes 3 de marzo."""
    local = _local(momento)
    return f"{_DIAS[local.weekday()]} {local.day} {_MESES[local.month - 1]}"


def horario(inicio: datetime, fin: datetime) -> str:
    """«mar 3 mar, 10:00 a 12:30»."""
    return f"{fecha_corta(inicio)}, {_hora(inicio)} a {_hora(fin)}"


def soles(monto) -> str:
    return f"S/ {Decimal(monto):.2f}"


def solicitud_recibida(solicitante: str, cochera: str, inicio: datetime, fin: datetime, monto) -> str:
    """Aviso al arrendador (RF-19): quién, qué cochera, cuándo, cuánto y en qué estado."""
    return (f"{solicitante} solicita «{cochera}» el {horario(inicio, fin)} · {soles(monto)}. "
            "Estado: por confirmar.")


def reserva_confirmada(cochera: str, inicio: datetime, fin: datetime, monto) -> str:
    """Aviso al arrendatario (RF-20)."""
    return (f"«{cochera}» · {horario(inicio, fin)} · {soles(monto)}. "
            "Estado: confirmada. Tu código de acceso ya está disponible.")


def reserva_rechazada(cochera: str, inicio: datetime, fin: datetime, motivo: Optional[str] = None) -> str:
    texto = f"«{cochera}» · {horario(inicio, fin)}. Estado: rechazada."
    return f"{texto} Motivo: {motivo}" if motivo else texto


def reserva_cancelada(solicitante: str, cochera: str, inicio: datetime, fin: datetime) -> str:
    return f"{solicitante} canceló su reserva en «{cochera}» ({horario(inicio, fin)})."


def tiempo_excedido_arrendatario(cochera: str, fin: datetime) -> str:
    """Aviso al arrendatario cuando su horario terminó y el auto sigue dentro (US-19)."""
    return (f"Tu horario en «{cochera}» terminó a las {_hora(fin)}. Desde ahora se cobra el tiempo "
            f"adicional y una penalización del {config.PENALIZACION_PORCENTAJE} % de la tarifa por hora, "
            "por cada minuto.")


def tiempo_excedido_arrendador(arrendatario: str, cochera: str, fin: datetime) -> str:
    """Aviso al arrendador: el vehículo no salió a tiempo (US-19)."""
    return (f"{arrendatario} sigue en «{cochera}» después de las {_hora(fin)}. Al registrar la salida "
            "se calculará el cargo adicional.")


def pago_aprobado(cochera: str, monto, comprobante: str) -> str:
    """Aviso al arrendatario cuando la tarjeta se cobró bien (US-31)."""
    return f"Se cobraron {soles(monto)} a tu tarjeta por «{cochera}». Comprobante {comprobante}."


def pago_rechazado(cochera: str, motivo: str) -> str:
    """Aviso al arrendatario cuando la tarjeta fue rechazada (US-31): dice por qué y cómo reintentar."""
    return (f"No se pudo cobrar tu reserva en «{cochera}»: {motivo} Tu solicitud sigue pendiente: "
            "elige otra tarjeta en Mis reservas para que el dueño pueda aceptarla de nuevo.")


def cargo_exceso(minutos: int, monto, estado: str, motivo: Optional[str] = None) -> str:
    """Aviso al arrendatario tras una salida tardía (US-19)."""
    texto = f"Saliste {minutos} min después del horario. Cargo adicional: {soles(monto)}"
    if estado == "pagado":
        return f"{texto}, cobrado a tu tarjeta."
    if motivo:
        return f"{texto}. Tu tarjeta lo rechazó ({motivo}); queda pendiente de pago con el dueño."
    return f"{texto}, pendiente de pago con el dueño."


def enlace_reserva(reserva_id: int) -> str:
    """Lleva directo a la reserva dentro del panel de reservas."""
    return f"/reservas?reserva={reserva_id}"


def vista_mensaje(texto: str, limite: int = 90) -> str:
    """Extracto de un mensaje de chat para la notificación (una sola línea)."""
    plano = " ".join(texto.split())
    return plano if len(plano) <= limite else plano[: limite - 1].rstrip() + "…"


def aviso_mensaje(emisor: str, sin_leer: int, ultimo: str) -> tuple:
    """(título, texto) de la notificación de chat. Con varios mensajes seguidos se agrupan en uno."""
    if sin_leer <= 1:
        return f"Mensaje de {emisor}", vista_mensaje(ultimo)
    return f"{sin_leer} mensajes nuevos de {emisor}", f"Último: {vista_mensaje(ultimo, 80)}"
