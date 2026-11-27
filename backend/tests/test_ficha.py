"""Ficha individual de la cochera (RF-16): datos del arrendador y reseñas."""
from datetime import timedelta

from tests.conftest import proximo, registrar


def _reserva_finalizada(cliente, escenario):
    """Crea una reserva y la lleva a «finalizada» por la API, para poder calificar."""
    from datetime import datetime, timezone
    from app.database import SessionLocal
    from app.models import Reserva

    inicio = proximo(0, 10)
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(),
        "fin": (inicio + timedelta(hours=2)).isoformat()})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert cliente.post(f"/api/reservas/{rid}/confirmar", headers=escenario["cab_dueno"]).status_code == 200
    with SessionLocal() as db:
        reserva = db.get(Reserva, rid)
        reserva.estado = "finalizada"
        reserva.salida_real = datetime.now(timezone.utc)
        db.commit()
    return rid


def test_la_ficha_incluye_datos_del_arrendador(cliente, escenario):
    r = cliente.get(f"/api/cocheras/{escenario['cochera']['id']}")
    assert r.status_code == 200
    ficha = r.json()
    assert ficha["arrendador_nombre"] == "Rosa Dueña"
    assert ficha["arrendador_calificacion"] is None
    assert ficha["arrendador_total_calificaciones"] == 0
    assert ficha["arrendador_miembro_desde"]
    assert len(ficha["fotos"]) == 3
    assert ficha["ubicacion"]["latitud"] and ficha["ubicacion"]["longitud"]


def test_las_resenas_y_la_calificacion_del_arrendador_son_las_registradas(cliente, escenario):
    rid = _reserva_finalizada(cliente, escenario)
    r = cliente.post(f"/api/reservas/{rid}/calificar", headers=escenario["cab_cliente"],
                     json={"estrellas": 4, "comentario": "Todo en orden."})
    assert r.status_code in (200, 201), r.text
    ficha = cliente.get(f"/api/cocheras/{escenario['cochera']['id']}").json()
    assert ficha["arrendador_calificacion"] == 4.0
    assert ficha["arrendador_total_calificaciones"] == 1
    assert ficha["total_calificaciones"] == 1
    assert [x["comentario"] for x in ficha["resenas"]] == ["Todo en orden."]


def test_el_telefono_del_arrendador_solo_se_muestra_con_sesion(cliente, escenario):
    cab, _ = registrar(cliente, "arrendador", "Dueño Con Telefono")
    ficha_publica = cliente.get(f"/api/cocheras/{escenario['cochera']['id']}").json()
    assert ficha_publica["arrendador_telefono"] is None
