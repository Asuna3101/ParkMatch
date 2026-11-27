"""Chat (RF-17): lectura, eco del cliente_id, permisos y validaciones por WebSocket.

Necesitan PostgreSQL (parkmatch_test). Complementan a test_chat.py.
"""
from tests.conftest import registrar


def token(cabeceras):
    return cabeceras["Authorization"].split()[1]


def abrir(cliente, escenario):
    return cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]},
                        headers=escenario["cab_cliente"]).json()


def test_la_lista_de_conversaciones_identifica_la_cochera_y_al_otro_participante(cliente, escenario):
    conv = abrir(cliente, escenario)
    assert conv["cochera_id"] == escenario["cochera"]["id"]
    assert conv["cochera_titulo"] == "Cochera techada en Miraflores"
    assert conv["otro_nombre"] == "Rosa Dueña"
    lista = cliente.get("/api/conversaciones", headers=escenario["cab_dueno"]).json()
    assert lista[0]["otro_nombre"] == "Luis Conductor"


def test_el_historial_es_persistente_y_ordenado_con_fecha_y_emisor(cliente, escenario):
    conv = abrir(cliente, escenario)
    for cab, texto in ((escenario["cab_cliente"], "Hola"), (escenario["cab_dueno"], "Buenas"), (escenario["cab_cliente"], "¿Hay espacio?")):
        assert cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": texto}, headers=cab).status_code == 201
    mensajes = cliente.get(f"/api/conversaciones/{conv['id']}/mensajes", headers=escenario["cab_cliente"]).json()
    assert [m["texto"] for m in mensajes] == ["Hola", "Buenas", "¿Hay espacio?"]
    assert [m["emisor_id"] for m in mensajes] == [escenario["conductor"]["id"], escenario["dueno"]["id"], escenario["conductor"]["id"]]
    assert all(m["enviado_en"] for m in mensajes)


def test_leer_marca_solo_lo_recibido_y_es_idempotente(cliente, escenario):
    conv = abrir(cliente, escenario)
    cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "uno"}, headers=escenario["cab_cliente"])
    cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "dos"}, headers=escenario["cab_dueno"])
    assert cliente.get("/api/conversaciones", headers=escenario["cab_dueno"]).json()[0]["sin_leer"] == 1
    for _ in range(2):
        assert cliente.post(f"/api/conversaciones/{conv['id']}/leer", headers=escenario["cab_dueno"]).status_code == 204
    assert cliente.get("/api/conversaciones", headers=escenario["cab_dueno"]).json()[0]["sin_leer"] == 0
    # el mensaje del dueño sigue sin leer para el arrendatario
    assert cliente.get("/api/conversaciones", headers=escenario["cab_cliente"]).json()[0]["sin_leer"] == 1


def test_un_tercero_no_puede_marcar_como_leida_una_conversacion_ajena(cliente, escenario):
    conv = abrir(cliente, escenario)
    cab_intruso, _ = registrar(cliente, "arrendatario", "Pedro Intruso")
    assert cliente.post(f"/api/conversaciones/{conv['id']}/leer", headers=cab_intruso).status_code == 403
    assert cliente.post(f"/api/conversaciones/{conv['id']}/leer").status_code == 401


def test_el_servidor_devuelve_el_cliente_id_por_websocket_y_por_http(cliente, escenario):
    conv = abrir(cliente, escenario)
    with cliente.websocket_connect(f"/ws?token={token(escenario['cab_cliente'])}") as ws:
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "Hola", "cliente_id": "c-1"})
        evento = ws.receive_json()
        assert evento["tipo"] == "mensaje" and evento["cliente_id"] == "c-1" and evento["mensaje"]["texto"] == "Hola"
        r = cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "Otro", "cliente_id": "c-2"},
                         headers=escenario["cab_cliente"])
        assert r.status_code == 201
        assert ws.receive_json()["cliente_id"] == "c-2"


def test_leer_por_websocket_avisa_al_otro_participante(cliente, escenario):
    conv = abrir(cliente, escenario)
    cliente.post(f"/api/conversaciones/{conv['id']}/mensajes", json={"texto": "Hola"}, headers=escenario["cab_cliente"])
    with cliente.websocket_connect(f"/ws?token={token(escenario['cab_cliente'])}") as emisor, \
            cliente.websocket_connect(f"/ws?token={token(escenario['cab_dueno'])}") as lector:
        lector.send_json({"tipo": "leer", "conversacion_id": conv["id"]})
        evento = emisor.receive_json()
        assert evento == {"tipo": "lectura", "conversacion_id": conv["id"], "lector_id": escenario["dueno"]["id"]}
    assert cliente.get("/api/conversaciones", headers=escenario["cab_dueno"]).json()[0]["sin_leer"] == 0


def test_el_websocket_rechaza_mensajes_invalidos_y_conversaciones_ajenas(cliente, escenario):
    conv = abrir(cliente, escenario)
    cab_intruso, _ = registrar(cliente, "arrendatario", "Pedro Intruso")
    with cliente.websocket_connect(f"/ws?token={token(cab_intruso)}") as ws:
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "hola"})
        assert ws.receive_json()["tipo"] == "error"
        ws.send_json({"tipo": "leer", "conversacion_id": conv["id"]})        # no responde ni marca nada
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "   "})
        assert ws.receive_json()["tipo"] == "error"
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "x" * 1001})
        assert ws.receive_json()["tipo"] == "error"
        ws.send_json({"tipo": "mensaje", "conversacion_id": conv["id"], "texto": "ok", "cliente_id": "con espacios!"})
        assert ws.receive_json()["tipo"] == "error"
        ws.send_json({"tipo": "ping"})
        assert ws.receive_json() == {"tipo": "pong"}
    assert cliente.get(f"/api/conversaciones/{conv['id']}/mensajes", headers=escenario["cab_cliente"]).json() == []


def test_el_websocket_rechaza_un_token_invalido(cliente):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with cliente.websocket_connect("/ws?token=falso") as ws:
            ws.receive_json()


def test_el_arrendador_no_inicia_conversaciones_pero_si_responde(cliente, escenario):
    r = cliente.post("/api/conversaciones", json={"cochera_id": escenario["cochera"]["id"]}, headers=escenario["cab_dueno"])
    assert r.status_code == 403
