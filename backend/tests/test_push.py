"""Notificaciones push del navegador (RF-18 a RF-20): suscripciones, permisos y envío.

Nunca contactan a un servicio de push real: el envío se sustituye por un registro en memoria.
Necesitan PostgreSQL (parkmatch_test).
"""
import pytest
from sqlalchemy import select

from app import config, push
from app.database import SessionLocal
from app.models import PushSuscripcion
from tests.conftest import registrar

SUB = {"endpoint": "https://push.ejemplo.test/send/abc123456789012345", "keys": {"p256dh": "BPclave-publica-ejemplo", "auth": "autenticacion"}}


@pytest.fixture
def push_activo(monkeypatch):
    """Simula un servidor con claves VAPID y librería; registra los envíos en lugar de hacerlos."""
    monkeypatch.setattr(config, "VAPID_PUBLIC_KEY", "clave-publica-de-prueba")
    monkeypatch.setattr(config, "VAPID_PRIVATE_KEY", "clave-privada-de-prueba")
    monkeypatch.setattr(push, "_libreria", lambda: object())
    enviados = []
    monkeypatch.setattr(push, "_enviar_uno", lambda s, carga: enviados.append((s["endpoint"], carga)) or None)
    # el envío «en segundo plano» se hace de inmediato para poder comprobarlo
    monkeypatch.setattr(push, "enviar_en_segundo_plano", lambda uid, carga: push.enviar_a_usuario(uid, carga))
    return enviados


def suscribir(cliente, cab, **cambios):
    return cliente.post("/api/push/suscripciones", headers=cab, json={**SUB, **cambios})


def test_sin_claves_vapid_el_push_queda_deshabilitado_y_se_usan_alertas_internas(cliente, escenario, monkeypatch):
    monkeypatch.setattr(config, "VAPID_PUBLIC_KEY", "")
    r = cliente.get("/api/push/config", headers=escenario["cab_cliente"])
    assert r.json() == {"habilitado": False, "clave_publica": None}
    assert push.enviar_a_usuario(escenario["conductor"]["id"], {"titulo": "x", "texto": "y"}) == 0


def test_con_claves_la_configuracion_entrega_la_clave_publica(cliente, escenario, push_activo):
    r = cliente.get("/api/push/config", headers=escenario["cab_cliente"])
    assert r.json() == {"habilitado": True, "clave_publica": "clave-publica-de-prueba"}
    assert "clave-privada" not in r.text
    assert cliente.get("/api/push/config").status_code == 401


def test_suscribir_requiere_sesion_y_datos_validos(cliente, escenario):
    assert cliente.post("/api/push/suscripciones", json=SUB).status_code == 401
    assert suscribir(cliente, escenario["cab_cliente"], endpoint="http://inseguro.test/abcdefghijklmnop").status_code == 422
    assert suscribir(cliente, escenario["cab_cliente"], keys={"p256dh": "x", "auth": "y"}).status_code == 422
    assert suscribir(cliente, escenario["cab_cliente"]).status_code == 201


def test_suscribir_dos_veces_no_duplica_y_el_navegador_pasa_a_la_ultima_cuenta(cliente, escenario):
    assert suscribir(cliente, escenario["cab_cliente"]).status_code == 201
    assert suscribir(cliente, escenario["cab_cliente"]).status_code == 201
    assert suscribir(cliente, escenario["cab_dueno"]).status_code == 201     # mismo navegador, otra cuenta
    with SessionLocal() as db:
        filas = db.scalars(select(PushSuscripcion)).all()
    assert len(filas) == 1 and filas[0].usuario_id == escenario["dueno"]["id"]


def test_solo_se_puede_dar_de_baja_la_propia_suscripcion(cliente, escenario):
    suscribir(cliente, escenario["cab_cliente"])
    r = cliente.post("/api/push/suscripciones/baja", headers=escenario["cab_dueno"], json={"endpoint": SUB["endpoint"]})
    assert r.status_code == 204
    with SessionLocal() as db:
        assert len(db.scalars(select(PushSuscripcion)).all()) == 1           # la ajena sigue ahí
    cliente.post("/api/push/suscripciones/baja", headers=escenario["cab_cliente"], json={"endpoint": SUB["endpoint"]})
    with SessionLocal() as db:
        assert db.scalars(select(PushSuscripcion)).all() == []


def test_un_mensaje_de_chat_envia_push_al_destinatario_suscrito(cliente, escenario, push_activo):
    suscribir(cliente, escenario["cab_dueno"])
    conv = cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]}, headers=escenario["cab_cliente"]).json()
    cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "Hola"}, headers=escenario["cab_cliente"])
    assert len(push_activo) == 1
    endpoint, carga = push_activo[0]
    assert endpoint == SUB["endpoint"]
    assert carga["titulo"] == "Mensaje de Luis Conductor" and carga["enlace"] == f"/chat/{conv['id']}"
    assert carga["tag"] == f"/chat/{conv['id']}"


def test_una_solicitud_de_reserva_envia_push_al_arrendador_con_enlace_directo(cliente, escenario, push_activo):
    from datetime import timedelta
    from tests.conftest import proximo
    suscribir(cliente, escenario["cab_dueno"])
    inicio = proximo(0, 10)
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(), "fin": (inicio + timedelta(hours=2)).isoformat()})
    assert len(push_activo) == 1
    carga = push_activo[0][1]
    assert carga["titulo"] == "Nueva solicitud de reserva" and "Luis Conductor" in carga["texto"]
    assert carga["enlace"] == f"/reservas?reserva={r.json()['id']}"
    # aceptar envía push al arrendatario si está suscrito
    suscribir(cliente, escenario["cab_cliente"], endpoint="https://push.ejemplo.test/send/otro-navegador-123456")
    cliente.post(f"/api/reservas/{r.json()['id']}/confirmar", headers=escenario["cab_dueno"])
    assert push_activo[-1][1]["titulo"] == "Reserva confirmada"
    assert push_activo[-1][0].endswith("otro-navegador-123456")


def test_quien_no_se_suscribio_no_recibe_push_pero_si_la_alerta_interna(cliente, escenario, push_activo):
    conv = cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]}, headers=escenario["cab_cliente"]).json()
    cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "Hola"}, headers=escenario["cab_cliente"])
    assert push_activo == []
    assert cliente.get("/api/notificaciones", headers=escenario["cab_dueno"]).json()["sin_leer"] == 1


def test_una_suscripcion_caducada_se_elimina(cliente, escenario, monkeypatch, push_activo):
    suscribir(cliente, escenario["cab_dueno"])
    monkeypatch.setattr(push, "_enviar_uno", lambda s, carga: 410)
    assert push.enviar_a_usuario(escenario["dueno"]["id"], {"titulo": "x", "texto": "y"}) == 0
    with SessionLocal() as db:
        assert db.scalars(select(PushSuscripcion)).all() == []


def test_un_fallo_temporal_conserva_la_suscripcion(cliente, escenario, monkeypatch, push_activo):
    suscribir(cliente, escenario["cab_dueno"])
    monkeypatch.setattr(push, "_enviar_uno", lambda s, carga: 500)
    push.enviar_a_usuario(escenario["dueno"]["id"], {"titulo": "x", "texto": "y"})
    with SessionLocal() as db:
        assert len(db.scalars(select(PushSuscripcion)).all()) == 1


def test_un_error_del_servicio_de_push_nunca_rompe_la_accion_del_usuario(cliente, escenario, monkeypatch, push_activo):
    suscribir(cliente, escenario["cab_dueno"])
    def explota(s, carga):
        raise RuntimeError("servicio caído")
    monkeypatch.setattr(push, "_enviar_uno", explota)
    monkeypatch.setattr(push, "enviar_en_segundo_plano", push._seguro)
    conv = cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]}, headers=escenario["cab_cliente"]).json()
    r = cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "Hola"}, headers=escenario["cab_cliente"])
    assert r.status_code == 201


def test_la_carga_del_push_lleva_titulo_texto_enlace_y_tag():
    carga = push.carga_de({"id": 7, "titulo": "T", "texto": "X", "enlace": "/reservas?reserva=3"})
    assert carga == {"id": 7, "titulo": "T", "texto": "X", "enlace": "/reservas?reserva=3", "tag": "/reservas?reserva=3"}
    assert push.carga_de({"id": 8, "titulo": "T", "texto": "X"})["enlace"] == "/"
