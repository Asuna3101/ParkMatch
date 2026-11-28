"""Pagos simulados: tarjetas, cobro, comprobante y reembolso (requisitos 24 y 51 a 58 · US-26 a US-30)."""
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app import config, pasarela
from app.security import cifrar
from tests.conftest import proximo, registrar

APROBADA = "4242 4242 4242 4242"
FONDOS_INSUFICIENTES = "4000 0000 0000 9995"
RECHAZADA_POR_BANCO = "4000 0000 0000 0002"


def tarjeta(cliente, cabeceras, numero=APROBADA, **cambios):
    datos = {"titular": "Luis Conductor", "numero": numero, "vence_mes": 12, "vence_anio": 2030, "cvv": "123",
             **cambios}
    return cliente.post("/api/tarjetas", json=datos, headers=cabeceras)


def reservar_con_tarjeta(cliente, escenario, numero=APROBADA, dia=0):
    tarjeta_id = tarjeta(cliente, escenario["cab_cliente"], numero).json()["id"]
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(dia, 10).isoformat(),
        "fin": proximo(dia, 12).isoformat(), "medio_pago": "tarjeta", "metodo_pago_id": tarjeta_id})
    assert r.status_code == 201, r.text
    return r.json()


def confirmar(cliente, escenario, reserva):
    return cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=escenario["cab_dueno"])


# ------------------------------------------------------------------ tarjetas (US-26)
def test_registrar_listar_y_eliminar_tarjeta(cliente, escenario):
    cab = escenario["cab_cliente"]
    r = tarjeta(cliente, cab)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["marca"] == "Visa" and t["ultimos4"] == "4242" and t["titular"] == "LUIS CONDUCTOR"
    # ni el número completo ni el CVV salen de la API
    assert "numero" not in t and "cvv" not in t

    assert [x["id"] for x in cliente.get("/api/tarjetas", headers=cab).json()] == [t["id"]]
    assert cliente.delete(f"/api/tarjetas/{t['id']}", headers=cab).status_code == 204
    assert cliente.get("/api/tarjetas", headers=cab).json() == []


def test_la_tarjeta_se_guarda_cifrada(cliente, escenario):
    from app.database import SessionLocal
    from app.models import MetodoPago

    tarjeta(cliente, escenario["cab_cliente"])
    with SessionLocal() as db:
        guardada = db.query(MetodoPago).one()
        assert "4242424242424242" not in guardada.numero_cifrado
        assert guardada.ultimos4 == "4242"


@pytest.mark.parametrize("cambios, motivo", [
    ({"numero": "4242 4242 4242 4241"}, "no es válido"),
    ({"vence_mes": 1, "vence_anio": 2024}, "vencida"),
    ({"cvv": "12a"}, "código de seguridad"),
])
def test_tarjetas_invalidas_se_rechazan(cliente, escenario, cambios, motivo):
    r = tarjeta(cliente, escenario["cab_cliente"], **cambios)
    assert r.status_code == 422
    assert motivo in r.json()["detail"]


def test_no_se_elimina_una_tarjeta_ajena(cliente, escenario):
    t = tarjeta(cliente, escenario["cab_cliente"]).json()
    cab_otro, _ = registrar(cliente, "arrendatario", "Marta Otra")
    assert cliente.delete(f"/api/tarjetas/{t['id']}", headers=cab_otro).status_code == 404


def test_no_se_reserva_con_una_tarjeta_que_no_es_propia(cliente, escenario):
    cab_otro, _ = registrar(cliente, "arrendatario", "Marta Otra")
    ajena = tarjeta(cliente, cab_otro).json()["id"]
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(0, 10).isoformat(),
        "fin": proximo(0, 12).isoformat(), "medio_pago": "tarjeta", "metodo_pago_id": ajena})
    assert r.status_code == 422


# ------------------------------------------------------------- cobro (US-27 · US-28)
def test_cobro_aprobado_al_confirmar_emite_comprobante(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario)
    r = confirmar(cliente, escenario, reserva)
    assert r.status_code == 200, r.text
    pago = r.json()["pago"]
    assert pago["estado"] == "pagado" and pago["medio"] == "tarjeta"
    assert pago["referencia"].startswith("SBX-") and pago["pagado_en"]
    assert pago["comprobante_numero"].startswith("PM-")


@pytest.mark.parametrize("numero, motivo", [
    (FONDOS_INSUFICIENTES, "Fondos insuficientes"),
    (RECHAZADA_POR_BANCO, "banco emisor"),
])
def test_cobro_rechazado_no_confirma_la_reserva(cliente, escenario, numero, motivo):
    reserva = reservar_con_tarjeta(cliente, escenario, numero)
    r = confirmar(cliente, escenario, reserva)
    assert r.status_code == 402
    assert motivo in r.json()["detail"]
    # la reserva sigue pendiente, sin pago ni código de acceso
    detalle = cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()
    assert detalle["estado"] == "solicitada" and detalle["pago"] is None and detalle["codigo"] is None


def test_comprobante_con_el_detalle_de_la_transaccion(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario)
    pago = confirmar(cliente, escenario, reserva).json()["pago"]

    for cabeceras in (escenario["cab_cliente"], escenario["cab_dueno"]):
        r = cliente.get(f"/api/pagos/{reserva['id']}/comprobante", headers=cabeceras)
        assert r.status_code == 200, r.text
        c = r.json()
        assert c["numero"] == pago["comprobante_numero"]
        assert c["monto"] == 12.0 and c["medio"] == "tarjeta" and c["referencia"] == pago["referencia"]
        assert c["estado_pago"] == "pagado" and c["cochera_titulo"] == escenario["cochera"]["titulo"]
        assert c["arrendador_nombre"] == "Rosa Dueña" and c["arrendatario_nombre"] == "Luis Conductor"
        assert c["emitido_en"]


def test_comprobante_permisos_y_ausencia(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario)
    # antes de confirmar no hay comprobante
    assert cliente.get(f"/api/pagos/{reserva['id']}/comprobante",
                       headers=escenario["cab_cliente"]).status_code == 404
    confirmar(cliente, escenario, reserva)
    cab_intruso, _ = registrar(cliente, "arrendatario", "Pedro Intruso")
    assert cliente.get(f"/api/pagos/{reserva['id']}/comprobante", headers=cab_intruso).status_code == 403


def test_pago_acordado_emite_comprobante_al_registrarse(cliente, escenario):
    r = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(1, 10).isoformat(),
        "fin": proximo(1, 11).isoformat()})
    reserva = r.json()
    confirmar(cliente, escenario, reserva)
    cliente.post(f"/api/pagos/{reserva['id']}/recibido", json={"medio": "efectivo"}, headers=escenario["cab_dueno"])
    c = cliente.get(f"/api/pagos/{reserva['id']}/comprobante", headers=escenario["cab_cliente"]).json()
    assert c["medio"] == "efectivo" and c["monto"] == 6.0 and c["referencia"] is None


# --------------------------------------------------------------- reembolso (US-29)
def test_cancelar_dentro_del_plazo_reembolsa_la_tarjeta(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario)
    confirmar(cliente, escenario, reserva)
    r = cliente.post(f"/api/reservas/{reserva['id']}/cancelar", headers=escenario["cab_cliente"])
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "cancelada"
    assert r.json()["pago"]["estado"] == "reembolsado" and r.json()["pago"]["reembolsado_en"]

    cancelacion = next(x for x in cliente.get("/api/auditoria", headers=escenario["cab_cliente"]).json()
                       if x["accion"] == "reserva_cancelada")
    assert cancelacion["detalle"]["con_devolucion"] is True
    assert cancelacion["detalle"]["referencia_reembolso"].startswith("SBX-R-")


def test_cancelar_fuera_del_plazo_no_reembolsa(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    confirmar(cliente, escenario, reserva)
    inicio = datetime.fromisoformat(reserva["inicio"])
    # falta 1 hora para el ingreso: menos que las HORAS_CANCELACION de la política
    monkeypatch.setattr("app.routers.reservas._ahora",
                        lambda: inicio - timedelta(hours=config.HORAS_CANCELACION - 1))

    detalle = cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()
    assert detalle["puede_cancelar"] is True and detalle["devolucion_si_cancela"] is False

    r = cliente.post(f"/api/reservas/{reserva['id']}/cancelar", headers=escenario["cab_cliente"])
    assert r.status_code == 200
    assert r.json()["estado"] == "cancelada" and r.json()["pago"]["estado"] == "pagado"


def test_no_se_cancela_una_reserva_que_ya_empezo(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    confirmar(cliente, escenario, reserva)
    inicio = datetime.fromisoformat(reserva["inicio"])
    monkeypatch.setattr("app.routers.reservas._ahora", lambda: inicio + timedelta(minutes=5))
    assert cliente.post(f"/api/reservas/{reserva['id']}/cancelar",
                        headers=escenario["cab_cliente"]).status_code == 409


# ------------------------------------------------------- estado de pagos (US-30)
def test_estado_de_pagos_del_arrendador(cliente, escenario):
    pagada = reservar_con_tarjeta(cliente, escenario, dia=0)
    confirmar(cliente, escenario, pagada)

    pendiente = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(2, 10).isoformat(),
        "fin": proximo(2, 11).isoformat()}).json()
    confirmar(cliente, escenario, pendiente)

    devuelta = reservar_con_tarjeta(cliente, escenario, dia=3)
    confirmar(cliente, escenario, devuelta)
    cliente.post(f"/api/reservas/{devuelta['id']}/cancelar", headers=escenario["cab_cliente"])

    resumen = cliente.get("/api/pagos/arrendador", headers=escenario["cab_dueno"]).json()
    assert resumen["total_pagado"] == 12.0
    assert resumen["total_pendiente"] == 6.0
    assert resumen["total_reembolsado"] == 12.0
    estados = {p["reserva_id"]: p["estado"] for p in resumen["pagos"]}
    assert estados == {pagada["id"]: "pagado", pendiente["id"]: "pendiente", devuelta["id"]: "reembolsado"}
    # solo el arrendador consulta sus pagos
    assert cliente.get("/api/pagos/arrendador", headers=escenario["cab_cliente"]).status_code == 403


# ------------------------------------------------------- pasarela simulada (R58)
def test_luhn_y_marca():
    assert pasarela.luhn_valido("4242424242424242")
    assert not pasarela.luhn_valido("4242424242424241")
    assert not pasarela.luhn_valido("4242")
    assert pasarela.marca_de("4242424242424242") == "Visa"
    assert pasarela.marca_de("5555555555554444") == "Mastercard"
    assert pasarela.marca_de("2221000000000009") == "Mastercard"
    assert pasarela.marca_de("378282246310005") == "American Express"
    assert pasarela.marca_de("36227206271667") == "Diners Club"
    assert pasarela.marca_de("6011111111111117") == "Tarjeta"


def test_vencimiento_de_la_tarjeta():
    ahora = datetime(2026, 6, 15, tzinfo=config.ZONA)
    assert pasarela.vencida(5, 2026, ahora)
    assert not pasarela.vencida(6, 2026, ahora)
    assert not pasarela.vencida(1, 2027, ahora)


def _metodo(numero, mes=12, anio=2030):
    return SimpleNamespace(numero_cifrado=cifrar(numero), vence_mes=mes, vence_anio=anio)


def test_cobro_de_la_pasarela():
    assert pasarela.cobrar(_metodo("4242424242424242"), Decimal("10")).ok
    assert pasarela.cobrar(_metodo("4000000000009995"), Decimal("10")).motivo == "Fondos insuficientes."
    assert "banco emisor" in pasarela.cobrar(_metodo("4000000000000002"), Decimal("10")).motivo
    assert "vencida" in pasarela.cobrar(_metodo("4242424242424242", 1, 2024), Decimal("10")).motivo
    assert "monto" in pasarela.cobrar(_metodo("4242424242424242"), Decimal("0")).motivo
    ilegible = SimpleNamespace(numero_cifrado="no-es-un-token", vence_mes=12, vence_anio=2030)
    assert "No se pudo leer" in pasarela.cobrar(ilegible, Decimal("10")).motivo


def test_reembolso_de_la_pasarela():
    resultado = pasarela.reembolsar("SBX-ABC", Decimal("12"))
    assert resultado.ok and resultado.referencia.startswith("SBX-R-")
