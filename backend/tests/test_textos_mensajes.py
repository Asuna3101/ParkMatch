"""Textos de las notificaciones de chat (RF-18). Reglas puras: no usan la base de datos."""
from app import textos


def test_un_mensaje_suelto_muestra_el_extracto():
    assert textos.aviso_mensaje("Luis", 1, "¿Entra una camioneta?") == ("Mensaje de Luis", "¿Entra una camioneta?")


def test_varios_mensajes_seguidos_se_agrupan():
    titulo, texto = textos.aviso_mensaje("Luis", 3, "Gracias")
    assert titulo == "3 mensajes nuevos de Luis" and texto == "Último: Gracias"


def test_el_extracto_es_de_una_linea_y_tiene_limite():
    assert "\n" not in textos.vista_mensaje("hola\n\nque   tal")
    assert textos.vista_mensaje("hola\n\nque   tal") == "hola que tal"
    largo = textos.vista_mensaje("a" * 500)
    assert len(largo) == 90 and largo.endswith("…")


def test_la_notificacion_cabe_en_las_columnas_de_la_base_de_datos():
    titulo, texto = textos.aviso_mensaje("N" * 120, 99, "x" * 1000)
    assert len(textos.vista_mensaje("x" * 1000, 80)) <= 80
    assert len(texto) <= 300   # el título se recorta a 120 al guardarlo
