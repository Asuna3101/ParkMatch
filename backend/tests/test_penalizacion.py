"""Acceso con código, salida y penalización por exceso de tiempo (requisitos 25 y 26 · US-19, US-32)."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app import tarifas
from app.database import SessionLocal
from app.routers import reservas
from tests.conftest import proximo

FIN = datetime(2026, 11, 30, 12, 0)


# ------------------------------------------------------------- cálculo (unitario)
@pytest.mark.parametrize("salida, precio, esperado", [
    (FIN - timedelta(minutes=5), "6", (0, "0.00", "0.00")),       # sale antes: no hay exceso
    (FIN, "6", (0, "0.00", "0.00")),                               # sale justo a la hora
    (FIN + timedelta(minutes=30), "6", (30, "3.00", "0.30")),      # ejemplo del requisito 26
    (FIN + timedelta(seconds=1), "6", (1, "0.10", "0.01")),        # un segundo cuenta como un minuto
    (FIN + timedelta(minutes=90), "9", (90, "13.50", "1.35")),
])
def test_calcular_exceso(salida, precio, esperado):
    minutos, cargo, penalizacion = tarifas.calcular_exceso(FIN, salida, Decimal(precio))
    assert (minutos, cargo, penalizacion) == (esperado[0], Decimal(esperado[1]), Decimal(esperado[2]))


# ------------------------------------------------------------------- flujo (API)
@pytest.fixture
def en_curso(cliente, escenario, monkeypatch):
    """Reserva de lunes 10:00 a 12:00 (S/ 12) con el ingreso ya registrado."""
    cab_cliente, cab_dueno = escenario["cab_cliente"], escenario["cab_dueno"]
    reserva = cliente.post("/api/reservas", headers=cab_cliente, json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(0, 10).isoformat(),
        "fin": proximo(0, 12).isoformat()}).json()
    cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=cab_dueno)
    codigo = cliente.get(f"/api/reservas/{reserva['id']}", headers=cab_cliente).json()["codigo"]["codigo"]

    inicio = datetime.fromisoformat(reserva["inicio"])
    fin = datetime.fromisoformat(reserva["fin"])
    monkeypatch.setattr(reservas, "_ahora", lambda: inicio - timedelta(minutes=10))
    r = cliente.post(f"/api/reservas/{reserva['id']}/ingreso", json={"codigo": codigo}, headers=cab_dueno)
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "en_curso" and r.json()["ingreso_real"]
    return {**escenario, "reserva": reserva, "codigo": codigo, "inicio": inicio, "fin": fin}


def _a_las(monkeypatch, momento):
    monkeypatch.setattr(reservas, "_ahora", lambda: momento)


def test_el_codigo_no_vale_antes_de_tiempo_ni_si_es_otro(cliente, escenario, monkeypatch):
    cab_cliente, cab_dueno = escenario["cab_cliente"], escenario["cab_dueno"]
    reserva = cliente.post("/api/reservas", headers=cab_cliente, json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(0, 10).isoformat(),
        "fin": proximo(0, 12).isoformat()}).json()
    cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=cab_dueno)
    codigo = cliente.get(f"/api/reservas/{reserva['id']}", headers=cab_cliente).json()["codigo"]["codigo"]
    inicio = datetime.fromisoformat(reserva["inicio"])

    _a_las(monkeypatch, inicio - timedelta(hours=1))   # se activa 30 min antes
    r = cliente.post(f"/api/reservas/{reserva['id']}/ingreso", json={"codigo": codigo}, headers=cab_dueno)
    assert r.status_code == 409 and "todavía no es válido" in r.json()["detail"]

    _a_las(monkeypatch, inicio)
    r = cliente.post(f"/api/reservas/{reserva['id']}/ingreso", json={"codigo": "ZZZZ9999"}, headers=cab_dueno)
    assert r.status_code == 422


def test_el_codigo_es_de_un_solo_uso(cliente, en_curso):
    r = cliente.post(f"/api/reservas/{en_curso['reserva']['id']}/ingreso",
                     json={"codigo": en_curso["codigo"]}, headers=en_curso["cab_dueno"])
    assert r.status_code == 409


def test_salida_a_tiempo_sin_cargos(cliente, en_curso, monkeypatch):
    _a_las(monkeypatch, en_curso["fin"] - timedelta(minutes=15))
    r = cliente.post(f"/api/reservas/{en_curso['reserva']['id']}/salida", headers=en_curso["cab_dueno"])
    assert r.status_code == 200
    salida = r.json()
    assert salida["estado"] == "finalizada" and salida["salida_real"]
    assert salida["minutos_exceso"] == 0 and salida["penalizacion"] == 0 and salida["total_final"] == 12.0


def test_salida_tarde_cobra_tiempo_adicional_y_penalizacion(cliente, en_curso, monkeypatch):
    _a_las(monkeypatch, en_curso["fin"] + timedelta(minutes=30))
    r = cliente.post(f"/api/reservas/{en_curso['reserva']['id']}/salida", headers=en_curso["cab_dueno"])
    assert r.status_code == 200
    salida = r.json()
    # S/ 6 la hora: 30 min adicionales = S/ 3.00; penalización 10 % prorrateado = S/ 0.30
    assert (salida["minutos_exceso"], salida["cargo_exceso"], salida["penalizacion"]) == (30, 3.0, 0.3)
    assert salida["total_final"] == 15.3 and salida["excedida"] is False

    avisos = cliente.get("/api/notificaciones", headers=en_curso["cab_cliente"]).json()["notificaciones"]
    assert any(a["titulo"] == "Tiempo adicional" and "S/ 3.30" in a["texto"] for a in avisos)
    registro = next(x for x in cliente.get("/api/auditoria", headers=en_curso["cab_dueno"]).json()
                    if x["accion"] == "salida_registrada")
    assert registro["detalle"]["minutos_exceso"] == 30 and registro["detalle"]["penalizacion"] == 0.3


def test_solo_se_cierra_una_reserva_en_curso(cliente, en_curso, monkeypatch):
    _a_las(monkeypatch, en_curso["fin"])
    url = f"/api/reservas/{en_curso['reserva']['id']}/salida"
    assert cliente.post(url, headers=en_curso["cab_dueno"]).status_code == 200
    assert cliente.post(url, headers=en_curso["cab_dueno"]).status_code == 409


# ------------------------------------------------- detección automática (US-19)
def test_la_reserva_excedida_muestra_el_cargo_estimado(cliente, en_curso, monkeypatch):
    _a_las(monkeypatch, en_curso["fin"] + timedelta(minutes=20))
    detalle = cliente.get(f"/api/reservas/{en_curso['reserva']['id']}", headers=en_curso["cab_cliente"]).json()
    assert detalle["estado"] == "en_curso" and detalle["excedida"] is True
    assert (detalle["minutos_exceso"], detalle["cargo_exceso"], detalle["penalizacion"]) == (20, 2.0, 0.2)
    assert detalle["total_final"] == 14.2


def test_la_revision_avisa_una_sola_vez_a_ambas_partes(cliente, en_curso):
    rid = en_curso["reserva"]["id"]
    with SessionLocal() as db:
        # todavía no termina el horario: nada que avisar
        assert reservas.avisar_tiempo_excedido(db, en_curso["fin"] - timedelta(minutes=1)) == 0
        assert reservas.avisar_tiempo_excedido(db, en_curso["fin"] + timedelta(minutes=5)) == 1
        # la revisión se repite cada minuto, pero el aviso no se duplica
        assert reservas.avisar_tiempo_excedido(db, en_curso["fin"] + timedelta(minutes=6)) == 1

    def avisos(cabeceras, titulo):
        bandeja = cliente.get("/api/notificaciones", headers=cabeceras).json()["notificaciones"]
        return [a for a in bandeja if a["titulo"] == titulo]

    del_conductor = avisos(en_curso["cab_cliente"], "Tiempo excedido")
    del_dueno = avisos(en_curso["cab_dueno"], "Salida pendiente")
    assert len(del_conductor) == 1 and len(del_dueno) == 1
    assert "penalización del 10 %" in del_conductor[0]["texto"]
    assert "Luis Conductor sigue en" in del_dueno[0]["texto"]
    assert del_conductor[0]["enlace"] == f"/reservas?reserva={rid}"


def test_la_revision_ignora_reservas_que_ya_salieron(cliente, en_curso, monkeypatch):
    _a_las(monkeypatch, en_curso["fin"] + timedelta(minutes=10))
    cliente.post(f"/api/reservas/{en_curso['reserva']['id']}/salida", headers=en_curso["cab_dueno"])
    with SessionLocal() as db:
        assert reservas.avisar_tiempo_excedido(db, en_curso["fin"] + timedelta(hours=1)) == 0
