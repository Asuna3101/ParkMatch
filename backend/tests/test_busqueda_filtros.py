"""Filtros de búsqueda: rango de precio, horario y medidas del vehículo (RF-13, RF-14, RF-15).

Como el resto de la suite, necesitan la base `parkmatch_test` (ver conftest.py).
"""
from datetime import datetime, timedelta

from app import config
from tests.conftest import proximo, publicar, registrar

URL = "/api/cocheras/buscar"
ZONA = {"lat": -12.1211, "lng": -77.0297, "radio_km": 5}


def buscar(cliente, **filtros):
    return cliente.get(URL, params={**ZONA, **filtros})


def titulos(respuesta):
    assert respuesta.status_code == 200, respuesta.text
    return sorted(c["titulo"] for c in respuesta.json())


def publicar_variadas(cliente, cabeceras):
    """Tres cocheras con precios y medidas distintos, todas en la misma zona."""
    publicar(cliente, cabeceras, titulo="Moto barata", tipo_vehiculo="moto", techada=False,
             precio_hora=3.0, largo_m=2.2, ancho_m=1.2)
    publicar(cliente, cabeceras, titulo="Auto medio", tipo_vehiculo="auto", techada=True,
             precio_hora=6.0, largo_m=5.0, ancho_m=2.5)
    publicar(cliente, cabeceras, titulo="Camioneta cara", tipo_vehiculo="camioneta", techada=False,
             precio_hora=12.0, largo_m=6.0, ancho_m=3.0)


# ------------------------------------------------------------- RF-13: precio
def test_precio_minimo_descarta_las_mas_baratas(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    # además de las 3 anteriores existe la del escenario: "Cochera techada en Miraflores" (S/ 6)
    assert titulos(buscar(cliente, precio_min=6)) == [
        "Auto medio", "Camioneta cara", "Cochera techada en Miraflores"]
    assert titulos(buscar(cliente, precio_min=6.5)) == ["Camioneta cara"]


def test_rango_de_precio_incluye_los_extremos(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    assert titulos(buscar(cliente, precio_min=3, precio_max=6)) == [
        "Auto medio", "Cochera techada en Miraflores", "Moto barata"]
    # mínimo y máximo iguales: solo el precio exacto
    assert titulos(buscar(cliente, precio_min=12, precio_max=12)) == ["Camioneta cara"]
    assert titulos(buscar(cliente, precio_min=7, precio_max=11)) == []


def test_precio_minimo_mayor_que_el_maximo_es_rechazado(cliente, escenario):
    r = buscar(cliente, precio_min=10, precio_max=5)
    assert r.status_code == 422
    assert "mínimo" in r.json()["detail"]


def test_precio_minimo_invalido_es_rechazado(cliente):
    assert buscar(cliente, precio_min=-1).status_code == 422
    assert buscar(cliente, precio_min="abc").status_code == 422
    assert buscar(cliente, precio_min=0).status_code == 200     # cero equivale a "sin mínimo"


def test_precio_se_combina_con_el_resto_de_filtros(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    # entre S/ 5 y S/ 15, descubiertas, para camioneta → solo la camioneta
    assert titulos(buscar(cliente, precio_min=5, precio_max=15, techada="false",
                          tipo_vehiculo="camioneta")) == ["Camioneta cara"]
    # entre S/ 5 y S/ 15, techadas, para auto → la del escenario y la "Auto medio"
    assert titulos(buscar(cliente, precio_min=5, precio_max=15, techada="true",
                          tipo_vehiculo="auto")) == ["Auto medio", "Cochera techada en Miraflores"]


# ------------------------------------------------------- RF-15: medidas
def test_medidas_del_vehiculo_deben_caber_en_la_cochera(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    # largo 4.5 m: no entra en la moto (2.2); entra en las de 5.0, 5.0 y 6.0
    assert titulos(buscar(cliente, largo_m=4.5)) == [
        "Auto medio", "Camioneta cara", "Cochera techada en Miraflores"]
    # ancho 2.8 m: solo la camioneta (3.0)
    assert titulos(buscar(cliente, ancho_m=2.8)) == ["Camioneta cara"]
    # largo y ancho juntos
    assert titulos(buscar(cliente, largo_m=5.5, ancho_m=2.6)) == ["Camioneta cara"]


def test_medidas_iguales_a_las_de_la_cochera_si_caben(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    assert titulos(buscar(cliente, largo_m=5.0, ancho_m=2.5)) == [
        "Auto medio", "Camioneta cara", "Cochera techada en Miraflores"]


def test_vehiculo_mas_grande_que_cualquier_cochera_no_devuelve_resultados(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    assert buscar(cliente, largo_m=7).json() == []
    assert buscar(cliente, ancho_m=3.5).json() == []


def test_medidas_invalidas_son_rechazadas(cliente):
    # los topes son los mismos que al publicar una cochera: 20 m de largo y 10 m de ancho
    for nombre, tope in (("largo_m", 20), ("ancho_m", 10)):
        assert buscar(cliente, **{nombre: 0}).status_code == 422
        assert buscar(cliente, **{nombre: -2}).status_code == 422
        assert buscar(cliente, **{nombre: tope + 1}).status_code == 422
        assert buscar(cliente, **{nombre: "x"}).status_code == 422
        assert buscar(cliente, **{nombre: tope}).status_code == 200


def test_tipo_y_medidas_se_combinan(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    # Una moto cabe en cualquier tipo de cochera, pero con 2.0 × 1.0 m solo importan las medidas
    assert len(buscar(cliente, tipo_vehiculo="moto", largo_m=2.0, ancho_m=1.0).json()) == 4
    # Un auto de 4.8 × 1.9 m: las cocheras de moto no sirven (tipo ni medidas)
    assert titulos(buscar(cliente, tipo_vehiculo="auto", largo_m=4.8, ancho_m=1.9)) == [
        "Auto medio", "Camioneta cara", "Cochera techada en Miraflores"]


# ----------------------------------------------------- RF-14: disponibilidad
def _horario(dia, desde, hasta):
    return {"inicio": proximo(dia, desde).isoformat(), "fin": proximo(dia, hasta).isoformat()}


def test_horario_invalido_recibe_un_mensaje_claro(cliente, escenario):
    # salida igual o anterior a la llegada
    r = buscar(cliente, **_horario(0, 12, 10))
    assert r.status_code == 422 and "posterior" in r.json()["detail"]

    # horario que ya pasó
    ayer = (datetime.now(config.ZONA) - timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    r = buscar(cliente, inicio=ayer.isoformat(), fin=(ayer + timedelta(hours=2)).isoformat())
    assert r.status_code == 422 and "ya pasó" in r.json()["detail"]

    # cruza la medianoche
    noche = proximo(0, 22)
    r = buscar(cliente, inicio=noche.isoformat(), fin=(noche + timedelta(hours=3)).isoformat())
    assert r.status_code == 422 and "mismo día" in r.json()["detail"]

    # menos de 30 minutos
    r = buscar(cliente, inicio=proximo(0, 10).isoformat(), fin=proximo(0, 10, 15).isoformat())
    assert r.status_code == 422 and "mínima" in r.json()["detail"]


def test_horario_fuera_del_calendario_no_devuelve_cocheras(cliente, escenario):
    # la del escenario abre de lunes a viernes: el sábado no hay nada libre
    assert buscar(cliente, **_horario(5, 10, 12)).json() == []
    assert len(buscar(cliente, **_horario(0, 10, 12)).json()) == 1


def test_una_reserva_confirmada_saca_a_la_cochera_de_los_resultados(cliente, escenario):
    cid = escenario["cochera"]["id"]
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": cid, **_horario(0, 10, 12)})
    assert r.status_code == 201, r.text
    r = cliente.post(f"/api/reservas/{r.json()['id']}/confirmar", headers=escenario["cab_dueno"])
    assert r.status_code == 200, r.text

    # el horario ocupado (y uno que se cruza) ya no se ofrece...
    assert buscar(cliente, **_horario(0, 10, 12)).json() == []
    assert buscar(cliente, **_horario(0, 11, 13)).json() == []
    # ...pero uno contiguo o posterior sí
    assert len(buscar(cliente, **_horario(0, 12, 14)).json()) == 1
    assert len(buscar(cliente, **_horario(0, 8, 10)).json()) == 1


def test_horario_se_combina_con_precio_y_medidas(cliente, escenario):
    publicar_variadas(cliente, escenario["cab_dueno"])
    # "Camioneta cara" no tiene calendario propio distinto: usa el mismo (lunes a viernes 08–22)
    r = buscar(cliente, precio_min=10, largo_m=5.5, **_horario(0, 10, 12))
    assert titulos(r) == ["Camioneta cara"]
    assert r.json()[0]["costo_horario"] == 24.0          # 2 h × S/ 12
    assert buscar(cliente, precio_min=10, **_horario(5, 10, 12)).json() == []
