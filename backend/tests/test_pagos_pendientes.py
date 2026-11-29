"""Cierre del módulo de pagos: edición de tarjetas (US-26), cargo por exceso como transacción (US-19),
filtro por fecha del estado de pagos (US-30) y aviso del resultado del pago (US-31)."""
from datetime import datetime, timedelta

import pytest

from app import pasarela
from app.routers import reservas
from tests.conftest import proximo, registrar
from tests.test_pagos import APROBADA, FONDOS_INSUFICIENTES, confirmar, reservar_con_tarjeta, tarjeta


def _avisos(cliente, cabeceras, titulo):
    bandeja = cliente.get("/api/notificaciones", headers=cabeceras).json()["notificaciones"]
    return [a for a in bandeja if a["titulo"] == titulo]


def _a_las(monkeypatch, momento):
    monkeypatch.setattr(reservas, "_ahora", lambda: momento)


def _en_curso(cliente, escenario, monkeypatch, reserva):
    """Confirma la reserva y registra el ingreso con su código."""
    assert confirmar(cliente, escenario, reserva).status_code == 200
    codigo = cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()["codigo"]["codigo"]
    inicio = datetime.fromisoformat(reserva["inicio"])
    _a_las(monkeypatch, inicio - timedelta(minutes=10))
    r = cliente.post(f"/api/reservas/{reserva['id']}/ingreso", json={"codigo": codigo}, headers=escenario["cab_dueno"])
    assert r.status_code == 200, r.text
    return datetime.fromisoformat(reserva["fin"])


def _salida(cliente, escenario, reserva):
    r = cliente.post(f"/api/reservas/{reserva['id']}/salida", headers=escenario["cab_dueno"])
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------ editar tarjeta (US-26)
def test_editar_titular_y_vencimiento_de_la_tarjeta(cliente, escenario):
    cab = escenario["cab_cliente"]
    t = tarjeta(cliente, cab).json()
    r = cliente.patch(f"/api/tarjetas/{t['id']}", headers=cab,
                      json={"titular": "luis c. conductor", "vence_mes": 6, "vence_anio": 2031})
    assert r.status_code == 200, r.text
    editada = r.json()
    assert (editada["titular"], editada["vence_mes"], editada["vence_anio"]) == ("LUIS C. CONDUCTOR", 6, 2031)
    assert editada["ultimos4"] == t["ultimos4"] and editada["marca"] == t["marca"]   # el número no cambia
    assert cliente.get("/api/tarjetas", headers=cab).json()[0]["vence_anio"] == 2031


def test_no_se_edita_una_tarjeta_vencida_ni_ajena(cliente, escenario):
    t = tarjeta(cliente, escenario["cab_cliente"]).json()
    vencida = cliente.patch(f"/api/tarjetas/{t['id']}", headers=escenario["cab_cliente"],
                            json={"titular": "Luis", "vence_mes": 1, "vence_anio": 2024})
    assert vencida.status_code == 422 and "vencida" in vencida.json()["detail"]
    cab_otro, _ = registrar(cliente, "arrendatario", "Pedro Ajeno")
    ajena = cliente.patch(f"/api/tarjetas/{t['id']}", headers=cab_otro,
                          json={"titular": "Pedro", "vence_mes": 12, "vence_anio": 2031})
    assert ajena.status_code == 404


# ------------------------------------------------- resultado del pago (US-31)
def test_pago_aprobado_avisa_con_el_comprobante(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario)
    pago = confirmar(cliente, escenario, reserva).json()["pago"]
    aviso = _avisos(cliente, escenario["cab_cliente"], "Pago aprobado")
    assert len(aviso) == 1
    assert "S/ 12.00" in aviso[0]["texto"] and pago["comprobante_numero"] in aviso[0]["texto"]


def test_pago_rechazado_avisa_y_se_puede_reintentar_con_otra_tarjeta(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario, FONDOS_INSUFICIENTES)
    assert confirmar(cliente, escenario, reserva).status_code == 402

    # el arrendatario recibe el aviso aunque la confirmación se haya deshecho
    aviso = _avisos(cliente, escenario["cab_cliente"], "Pago rechazado")
    assert len(aviso) == 1
    assert "Fondos insuficientes" in aviso[0]["texto"] and "elige otra tarjeta" in aviso[0]["texto"]
    assert not _avisos(cliente, escenario["cab_cliente"], "Pago aprobado")

    # reintento: cambia la tarjeta de la solicitud y el dueño la acepta
    nueva = tarjeta(cliente, escenario["cab_cliente"], APROBADA).json()
    r = cliente.patch(f"/api/reservas/{reserva['id']}/medio-pago", headers=escenario["cab_cliente"],
                      json={"medio_pago": "tarjeta", "metodo_pago_id": nueva["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["tarjeta"].endswith(nueva["ultimos4"])
    assert _avisos(cliente, escenario["cab_dueno"], "Medio de pago actualizado")

    r = confirmar(cliente, escenario, reserva)
    assert r.status_code == 200 and r.json()["pago"]["estado"] == "pagado"
    assert len(_avisos(cliente, escenario["cab_cliente"], "Pago aprobado")) == 1


def test_cambio_de_medio_de_pago_solo_en_solicitudes_propias(cliente, escenario):
    reserva = reservar_con_tarjeta(cliente, escenario, FONDOS_INSUFICIENTES)
    url = f"/api/reservas/{reserva['id']}/medio-pago"

    cab_otro, _ = registrar(cliente, "arrendatario", "Pedro Ajeno")
    ajena = tarjeta(cliente, cab_otro).json()
    # no puede usar una tarjeta que no es suya
    assert cliente.patch(url, headers=escenario["cab_cliente"],
                         json={"medio_pago": "tarjeta", "metodo_pago_id": ajena["id"]}).status_code == 422
    # otra persona no puede tocar la solicitud
    assert cliente.patch(url, headers=cab_otro, json={"medio_pago": "acordado"}).status_code == 403

    # pasar a pago acordado también es un reintento válido; una vez confirmada ya no se cambia
    assert cliente.patch(url, headers=escenario["cab_cliente"], json={"medio_pago": "acordado"}).status_code == 200
    assert confirmar(cliente, escenario, reserva).status_code == 200
    assert cliente.patch(url, headers=escenario["cab_cliente"], json={"medio_pago": "acordado"}).status_code == 409


# ------------------------------------------- cargo por exceso como transacción (US-19)
def test_salida_tarde_con_tarjeta_cobra_el_exceso(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    fin = _en_curso(cliente, escenario, monkeypatch, reserva)
    _a_las(monkeypatch, fin + timedelta(minutes=30))
    salida = _salida(cliente, escenario, reserva)

    cargo = salida["cargo_adicional"]
    assert (cargo["minutos"], cargo["cargo"], cargo["penalizacion"], cargo["monto"]) == (30, 3.0, 0.3, 3.3)
    assert cargo["estado"] == "pagado" and cargo["medio"] == "tarjeta" and cargo["referencia"]

    # el arrendatario lo ve en su reserva y recibe el aviso del cobro
    propia = cliente.get(f"/api/reservas/{reserva['id']}", headers=escenario["cab_cliente"]).json()
    assert propia["cargo_adicional"]["estado"] == "pagado"
    aviso = _avisos(cliente, escenario["cab_cliente"], "Tiempo adicional")
    assert "S/ 3.30" in aviso[0]["texto"] and "cobrado a tu tarjeta" in aviso[0]["texto"]

    # y el arrendador lo suma a lo cobrado
    resumen = cliente.get("/api/pagos/arrendador", headers=escenario["cab_dueno"]).json()
    assert resumen["total_pagado"] == 15.3
    fila = resumen["pagos"][0]
    assert (fila["exceso_monto"], fila["exceso_estado"]) == (3.3, "pagado")


def test_exceso_rechazado_queda_pendiente_y_el_dueno_lo_registra(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    fin = _en_curso(cliente, escenario, monkeypatch, reserva)
    _a_las(monkeypatch, fin + timedelta(minutes=30))
    monkeypatch.setattr(reservas.pasarela, "cobrar",
                        lambda metodo, monto: pasarela.Resultado(False, motivo="Fondos insuficientes."))
    cargo = _salida(cliente, escenario, reserva)["cargo_adicional"]
    assert cargo["estado"] == "pendiente" and cargo["motivo_rechazo"] == "Fondos insuficientes."
    assert "queda pendiente" in _avisos(cliente, escenario["cab_cliente"], "Tiempo adicional")[0]["texto"]
    assert cliente.get("/api/pagos/arrendador", headers=escenario["cab_dueno"]).json()["total_pendiente"] == 3.3

    url = f"/api/pagos/{reserva['id']}/exceso/recibido"
    assert cliente.post(url, json={"medio": "efectivo"}, headers=escenario["cab_cliente"]).status_code == 403
    r = cliente.post(url, json={"medio": "efectivo"}, headers=escenario["cab_dueno"])
    assert r.status_code == 200, r.text
    assert r.json()["cargo_adicional"]["estado"] == "pagado" and r.json()["cargo_adicional"]["medio"] == "efectivo"
    assert _avisos(cliente, escenario["cab_cliente"], "Cargo adicional pagado")
    assert cliente.post(url, json={"medio": "efectivo"}, headers=escenario["cab_dueno"]).status_code == 409


def test_salida_tarde_con_pago_acordado_deja_el_cargo_pendiente(cliente, escenario, monkeypatch):
    reserva = cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": proximo(0, 10).isoformat(),
        "fin": proximo(0, 12).isoformat()}).json()
    fin = _en_curso(cliente, escenario, monkeypatch, reserva)
    _a_las(monkeypatch, fin + timedelta(minutes=10))
    cargo = _salida(cliente, escenario, reserva)["cargo_adicional"]
    assert cargo["estado"] == "pendiente" and cargo["medio"] is None and cargo["motivo_rechazo"] is None
    assert cargo["monto"] == 1.1   # 10 min a S/ 6 la hora = S/ 1.00 + 10 %


def test_salida_a_tiempo_no_genera_cargo(cliente, escenario, monkeypatch):
    reserva = reservar_con_tarjeta(cliente, escenario)
    fin = _en_curso(cliente, escenario, monkeypatch, reserva)
    _a_las(monkeypatch, fin - timedelta(minutes=5))
    assert _salida(cliente, escenario, reserva)["cargo_adicional"] is None
    url = f"/api/pagos/{reserva['id']}/exceso/recibido"
    assert cliente.post(url, json={"medio": "efectivo"}, headers=escenario["cab_dueno"]).status_code == 409


# ------------------------------------------------- filtro por fecha (US-30)
def test_estado_de_pagos_filtrado_por_fecha(cliente, escenario):
    reservas_hechas = []
    for dia in (0, 3):
        r = reservar_con_tarjeta(cliente, escenario, dia=dia)
        confirmar(cliente, escenario, r)
        reservas_hechas.append(r)
    # ordenadas por fecha, sea cual sea el día en que corra la prueba
    primera, segunda = sorted(reservas_hechas, key=lambda r: r["inicio"])
    dia1 = datetime.fromisoformat(primera["inicio"]).date()
    dia2 = datetime.fromisoformat(segunda["inicio"]).date()

    def ids(**filtro):
        r = cliente.get("/api/pagos/arrendador", headers=escenario["cab_dueno"], params=filtro)
        assert r.status_code == 200, r.text
        return {p["reserva_id"] for p in r.json()["pagos"]}, r.json()["total_pagado"]

    assert ids() == ({primera["id"], segunda["id"]}, 24.0)
    assert ids(desde=dia1, hasta=dia1) == ({primera["id"]}, 12.0)      # un solo día, ambos extremos incluidos
    assert ids(desde=dia2) == ({segunda["id"]}, 12.0)
    assert ids(hasta=dia2 - timedelta(days=1)) == ({primera["id"]}, 12.0)
    assert ids(desde=dia2 + timedelta(days=1)) == (set(), 0.0)

    invertido = cliente.get("/api/pagos/arrendador", headers=escenario["cab_dueno"],
                            params={"desde": dia2, "hasta": dia1})
    assert invertido.status_code == 422
