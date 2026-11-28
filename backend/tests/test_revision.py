"""Correcciones de la revisión: ingreso fuera de horario, reembolso si la confirmación falla,
numeración de comprobantes, historial de actividad e imágenes guardadas en la base."""
from datetime import datetime, timedelta

from sqlalchemy import text

from app import pasarela
from app.database import SessionLocal, engine
from app.models import LogAuditoria, Reserva
from app.routers import reservas
from tests.conftest import PNG, proximo, registrar
from tests.test_comunidad import hacer_admin
from tests.test_pagos import confirmar, reservar_con_tarjeta


def _solicitar(cliente, escenario, dia=0):
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(dia, 10).isoformat(),
        "fin": proximo(dia, 12).isoformat()})
    assert r.status_code == 201, r.text
    return r.json()


def test_el_codigo_no_vale_despues_de_la_hora_de_salida(cliente, escenario, monkeypatch):
    reserva = _solicitar(cliente, escenario)
    confirmar(cliente, escenario, reserva)
    codigo = cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()["codigo"]["codigo"]

    fin = datetime.fromisoformat(reserva["fin"])
    monkeypatch.setattr(reservas, "_ahora", lambda: fin + timedelta(minutes=1))
    r = cliente.post(f"/api/reservas/{reserva['id']}/ingreso", json={"codigo": codigo},
                     headers=escenario["cab_dueno"])
    assert r.status_code == 409 and "ya terminó" in r.json()["detail"]


def test_si_la_base_rechaza_el_cruce_se_devuelve_el_cobro(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    # Otra reserva confirmada aparece en el mismo horario sin pasar por la primera barrera.
    _, otro = registrar(cliente, "arrendatario", "Otra Persona")
    with SessionLocal() as db:
        db.add(Reserva(cochera_id=escenario["cochera"]["id"], arrendatario_id=otro["id"],
                       inicio=datetime.fromisoformat(reserva["inicio"]), fin=datetime.fromisoformat(reserva["fin"]),
                       estado="confirmada", costo_total=1, medio_pago="acordado"))
        db.commit()
    monkeypatch.setattr(reservas, "hay_reserva_confirmada", lambda *a, **k: False)
    devoluciones = []
    original = pasarela.reembolsar
    monkeypatch.setattr(pasarela, "reembolsar", lambda ref, monto: devoluciones.append(ref) or original(ref, monto))

    r = confirmar(cliente, escenario, reserva)
    assert r.status_code == 409
    assert len(devoluciones) == 1 and devoluciones[0].startswith("SBX-")
    assert cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()["estado"] == "solicitada"


def test_los_comprobantes_tienen_numeros_distintos(cliente, escenario):
    numeros = []
    for dia in (0, 1, 2):
        reserva = reservar_con_tarjeta(cliente, escenario, dia=dia)
        r = confirmar(cliente, escenario, reserva)
        assert r.status_code == 200, r.text
        numeros.append(r.json()["pago"]["comprobante_numero"])
    assert len(set(numeros)) == 3 and all(n.startswith("PM-") and len(n) == 9 for n in numeros)


def test_el_historial_propio_no_se_pierde_con_la_actividad_ajena(cliente, escenario):
    with engine.begin() as con:
        con.execute(text(
            "INSERT INTO log_auditoria (usuario_id, accion, entidad, detalle) "
            "SELECT NULL, 'ruido', 'sistema', '{}'::jsonb FROM generate_series(1, 300)"))
    acciones = [x["accion"] for x in cliente.get("/api/auditoria", headers=escenario["cab_dueno"]).json()]
    assert "cochera_publicada" in acciones and "ruido" not in acciones


def test_las_fotos_se_guardan_en_la_base_y_el_dni_no_es_publico(cliente, escenario):
    foto = escenario["cochera"]["fotos"][0]
    r = cliente.get(foto)
    assert r.status_code == 200 and r.content == PNG and r.headers["content-type"] == "image/png"

    cab = escenario["cab_cliente"]
    cliente.post("/api/perfil/documento", headers=cab, files={"documento": ("dni.png", PNG, "image/png")})
    with SessionLocal() as db:
        nombre = db.scalar(text("SELECT documento_url FROM usuario WHERE id = :i"),
                           {"i": escenario["conductor"]["id"]})
    assert cliente.get(f"/uploads/{nombre}").status_code == 404
    admin = hacer_admin(cliente)
    r = cliente.get(f"/api/admin/verificaciones/{escenario['conductor']['id']}/documento", headers=admin)
    assert r.status_code == 200 and r.content == PNG
