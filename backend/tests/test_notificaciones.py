"""Notificaciones (RF-18 a RF-20): mensajes de chat, contador, lectura, historial y permisos.

Necesitan PostgreSQL (parkmatch_test).
"""
from datetime import timedelta

from tests.conftest import proximo, registrar


def abrir(cliente, escenario):
    return cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]},
                        headers=escenario["cab_cliente"]).json()


def escribir(cliente, cab, conv, texto):
    r = cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": texto}, headers=cab)
    assert r.status_code == 201, r.text


def bandeja(cliente, cab, **params):
    r = cliente.get("/api/notificaciones", headers=cab, params=params)
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------- RF-18 · mensajes
def test_un_mensaje_nuevo_notifica_al_destinatario_y_no_al_emisor(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "¿Entra una camioneta?")
    avisos = bandeja(cliente, escenario["cab_dueno"])
    assert avisos["sin_leer"] == 1
    n = avisos["notificaciones"][0]
    assert n["tipo"] == "mensaje" and n["titulo"] == "Mensaje de Luis Conductor"
    assert n["texto"] == "¿Entra una camioneta?" and n["enlace"] == f"/chat/{conv['id']}" and n["leida"] is False
    assert bandeja(cliente, escenario["cab_cliente"])["sin_leer"] == 0


def test_los_mensajes_seguidos_se_agrupan_en_una_sola_notificacion(cliente, escenario):
    conv = abrir(cliente, escenario)
    for texto in ("uno", "dos", "tres"):
        escribir(cliente, escenario["cab_cliente"], conv, texto)
    avisos = bandeja(cliente, escenario["cab_dueno"])
    assert avisos["sin_leer"] == 1 and len(avisos["notificaciones"]) == 1
    assert avisos["notificaciones"][0]["titulo"] == "3 mensajes nuevos de Luis Conductor"
    assert avisos["notificaciones"][0]["texto"] == "Último: tres"


def test_abrir_la_conversacion_marca_leidas_las_notificaciones_y_el_siguiente_mensaje_crea_otra(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "uno")
    cliente.get(f"/api/conversaciones/{conv['id']}/mensajes", headers=escenario["cab_dueno"])
    assert bandeja(cliente, escenario["cab_dueno"])["sin_leer"] == 0
    escribir(cliente, escenario["cab_cliente"], conv, "dos")
    avisos = bandeja(cliente, escenario["cab_dueno"])
    assert avisos["sin_leer"] == 1 and len(avisos["notificaciones"]) == 2
    assert avisos["notificaciones"][0]["titulo"] == "Mensaje de Luis Conductor"   # ya no hay mensajes previos sin leer


def test_leer_por_http_actualiza_el_contador_de_notificaciones(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    assert cliente.post(f"/api/conversaciones/{conv['id']}/leer", headers=escenario["cab_dueno"]).status_code == 204
    assert cliente.get("/api/notificaciones/contador", headers=escenario["cab_dueno"]).json()["sin_leer"] == 0


def test_la_respuesta_notifica_a_la_otra_persona(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_dueno"], conv, "Sí, entra")
    n = bandeja(cliente, escenario["cab_cliente"])["notificaciones"][0]
    assert n["titulo"] == "Mensaje de Rosa Dueña" and n["enlace"] == f"/chat/{conv['id']}"


def test_un_mensaje_por_websocket_tambien_genera_la_notificacion(cliente, escenario):
    conv = abrir(cliente, escenario)
    token = escenario["cab_cliente"]["Authorization"].split()[1]
    with cliente.websocket_connect(f"/ws?token={token}") as ws:
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "Hola por ws"})
        assert ws.receive_json()["tipo"] == "mensaje"
    assert bandeja(cliente, escenario["cab_dueno"])["notificaciones"][0]["texto"] == "Hola por ws"


def test_el_destinatario_conectado_recibe_la_notificacion_en_tiempo_real(cliente, escenario):
    conv = abrir(cliente, escenario)
    token = escenario["cab_dueno"]["Authorization"].split()[1]
    with cliente.websocket_connect(f"/ws?token={token}") as ws:
        escribir(cliente, escenario["cab_cliente"], conv, "Hola")
        tipos = {ws.receive_json()["tipo"], ws.receive_json()["tipo"]}
        assert tipos == {"notificacion", "mensaje"}


# ------------------------------------------------------------- lectura y contador
def test_marcar_una_notificacion_como_leida(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    nid = bandeja(cliente, escenario["cab_dueno"])["notificaciones"][0]["id"]
    assert cliente.post(f"/api/notificaciones/{nid}/leida", headers=escenario["cab_dueno"]).status_code == 204
    assert bandeja(cliente, escenario["cab_dueno"])["sin_leer"] == 0
    assert cliente.post(f"/api/notificaciones/{nid}/leida", headers=escenario["cab_dueno"]).status_code == 204   # idempotente


def test_nadie_puede_leer_ni_marcar_notificaciones_ajenas(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    nid = bandeja(cliente, escenario["cab_dueno"])["notificaciones"][0]["id"]
    assert cliente.post(f"/api/notificaciones/{nid}/leida", headers=escenario["cab_cliente"]).status_code == 404
    assert bandeja(cliente, escenario["cab_dueno"])["sin_leer"] == 1            # sigue sin leer
    assert bandeja(cliente, escenario["cab_cliente"])["notificaciones"] == []
    assert cliente.post(f"/api/notificaciones/{nid}/leida").status_code == 401
    assert cliente.get("/api/notificaciones").status_code == 401


def test_el_contador_separa_mensajes_y_reservas(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    inicio = proximo(0, 10)
    cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(), "fin": (inicio + timedelta(hours=1)).isoformat()})
    assert cliente.get("/api/notificaciones/contador", headers=escenario["cab_dueno"]).json() == {
        "sin_leer": 2, "mensajes": 1, "reservas": 1}
    assert cliente.post("/api/notificaciones/leidas", headers=escenario["cab_dueno"]).status_code == 204
    assert cliente.get("/api/notificaciones/contador", headers=escenario["cab_dueno"]).json()["sin_leer"] == 0


# ------------------------------------------------------------------- historial
def test_el_historial_se_pagina_y_filtra(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    for hora in (10, 11, 12):
        inicio = proximo(0, hora)
        cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
            "cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(),
            "fin": (inicio + timedelta(hours=1)).isoformat()})
    todas = bandeja(cliente, escenario["cab_dueno"])
    assert len(todas["notificaciones"]) == 4 and todas["hay_mas"] is False
    pagina = bandeja(cliente, escenario["cab_dueno"], limite=2)
    assert len(pagina["notificaciones"]) == 2 and pagina["hay_mas"] is True
    siguiente = bandeja(cliente, escenario["cab_dueno"], limite=2, antes_id=pagina["notificaciones"][-1]["id"])
    assert len(siguiente["notificaciones"]) == 2 and siguiente["hay_mas"] is False
    ids = [n["id"] for n in pagina["notificaciones"] + siguiente["notificaciones"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 4
    assert [n["tipo"] for n in bandeja(cliente, escenario["cab_dueno"], grupo="mensajes")["notificaciones"]] == ["mensaje"]
    assert len(bandeja(cliente, escenario["cab_dueno"], grupo="reservas")["notificaciones"]) == 3
    assert cliente.get("/api/notificaciones", headers=escenario["cab_dueno"], params={"grupo": "otro"}).status_code == 422


def test_solo_no_leidas_oculta_las_leidas(cliente, escenario):
    conv = abrir(cliente, escenario)
    escribir(cliente, escenario["cab_cliente"], conv, "hola")
    cliente.post("/api/notificaciones/leidas", headers=escenario["cab_dueno"])
    assert bandeja(cliente, escenario["cab_dueno"], solo_no_leidas=True)["notificaciones"] == []
    assert len(bandeja(cliente, escenario["cab_dueno"])["notificaciones"]) == 1
