"""Compatibilidad entre un vehículo y una cochera (RF-21).

Funciones puras: no tocan la base de datos, así que se prueban solas.
"""
from decimal import Decimal
from typing import Optional

# Qué tipos de cochera admiten cada tipo de vehículo: en una de camioneta cabe un auto.
# La búsqueda por filtros (GET /api/cocheras/buscar) usa esta misma tabla.
ADMITE = {"moto": ("moto", "auto", "camioneta"), "auto": ("auto", "camioneta"), "camioneta": ("camioneta",)}

NOMBRES = {"moto": "moto", "auto": "auto", "camioneta": "camioneta"}


def motivo_incompatible(
    tipo_cochera: str,
    largo_cochera: Decimal,
    ancho_cochera: Decimal,
    tipo_vehiculo: str,
    largo_vehiculo: Optional[Decimal] = None,
    ancho_vehiculo: Optional[Decimal] = None,
) -> Optional[str]:
    """Devuelve el motivo si el vehículo no cabe, o None si es compatible.

    Las medidas del vehículo son opcionales: si la persona no las registró,
    solo se comprueba el tipo. Así no se rechaza a nadie por un dato que no dio.
    """
    if tipo_cochera not in ADMITE.get(tipo_vehiculo, ()):
        return (f"Tu {NOMBRES.get(tipo_vehiculo, tipo_vehiculo)} no cabe en una cochera "
                f"para {NOMBRES.get(tipo_cochera, tipo_cochera)}.")
    if largo_vehiculo is not None and Decimal(largo_vehiculo) > Decimal(largo_cochera):
        return f"Tu vehículo mide {largo_vehiculo} m de largo y la cochera solo {largo_cochera} m."
    if ancho_vehiculo is not None and Decimal(ancho_vehiculo) > Decimal(ancho_cochera):
        return f"Tu vehículo mide {ancho_vehiculo} m de ancho y la cochera solo {ancho_cochera} m."
    return None
