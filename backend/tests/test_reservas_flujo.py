"""Flujo completo de reservas (RF-19 a RF-23): solicitud, validaciones, aceptación, rechazo y avisos.

Necesitan PostgreSQL (la base parkmatch_test). Corren con:  pytest tests/test_reservas_flujo.py
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app import config
from app.avisos import notificar
from app.database import SessionLocal
from app.models import Notificacion
from tests.conftest import proximo, registrar


def pedir(cliente, escenario, inicio, fin, **extra):
    return cliente.post("/api/reservas", headers=escenario["cab_cliente"], json={
        "cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(), "fin": fin.isoformat(), **extra})


def agregar_vehiculo(cliente, cabeceras, **datos):
    base = {"placa": "ABC-123", "tipo": "auto"}
    r = cliente.post("/api/perfil/vehiculos", headers=cabeceras, json={**base, **datos})
    assert r.status_code == 201, r.text
    return r.json()["vehiculos"][-1]["id"]


def avisos_de(usuario_id, tipo=None):
    with SessionLocal() as db:
        consulta = select(Notificacion).where(Notificacion.usuario_id == usuario_id).order_by(Notificacion.id)
        if tipo:
            consulta = consulta.where(Notificacion.tipo == tipo)
        return db.scalars(consulta).all()


# ----------------------------------------------------------- RF-21 · solicitud
def test_solicitud_valida_queda_pendiente_con_costo_del_servidor(cliente, escenario):
    inicio = proximo(0, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2, minutes=30))
    assert r.status_code == 201, r.text
    reserva = r.json()
    assert reserva["estado"] == "solicitada"
    assert reserva["costo_total"] == 15.0            # 2 h 30 min a S/ 6.00
    assert reserva["duracion_minutos"] == 150


def test_el_servidor_ignora_el_importe_que_diga_el_cliente(cliente, escenario):
    inicio = proximo(0, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2), costo_esperado=1.0)
    assert r.status_code == 409
    assert "15" not in r.json()["detail"] and "12.00" in r.json()["detail"]
    mias = cliente.get("/api/reservas/mias", headers=escenario["cab_cliente"]).json()
    assert mias == []                                 # no se guardó nada
    ok = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2), costo_esperado=12.0)
    assert ok.status_code == 201 and ok.json()["costo_total"] == 12.0


def test_no_se_puede_reservar_en_el_pasado(cliente, escenario):
    ahora = datetime.now(config.ZONA)
    r = pedir(cliente, escenario, ahora - timedelta(hours=3), ahora - timedelta(hours=1))
    assert r.status_code == 409 and "pasó" in r.json()["detail"]


def test_la_salida_debe_ser_posterior_a_la_llegada(cliente, escenario):
    inicio = proximo(0, 12)
    for fin in (inicio, inicio - timedelta(hours=1)):
        r = pedir(cliente, escenario, inicio, fin)
        assert r.status_code == 409 and "posterior" in r.json()["detail"]


def test_no_se_puede_reservar_fuera_del_horario_de_la_cochera(cliente, escenario):
    domingo = proximo(6, 10)                          # la cochera solo abre de lunes a viernes
    r = pedir(cliente, escenario, domingo, domingo + timedelta(hours=2))
    assert r.status_code == 409 and "no está disponible" in r.json()["detail"]
    tarde = proximo(0, 21)                            # cierra a las 22:00
    r = pedir(cliente, escenario, tarde, tarde + timedelta(hours=2))
    assert r.status_code == 409


def test_vehiculo_compatible_se_guarda_en_la_reserva(cliente, escenario):
    vid = agregar_vehiculo(cliente, escenario["cab_cliente"], largo_m=4.4, ancho_m=1.8)
    inicio = proximo(1, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1), vehiculo_id=vid)
    assert r.status_code == 201, r.text
    assert r.json()["vehiculo_id"] == vid and r.json()["vehiculo_placa"] == "ABC-123"


def test_vehiculo_de_otra_persona_se_rechaza(cliente, escenario):
    cab_otro, _ = registrar(cliente, "arrendatario", "Otro Conductor")
    ajeno = agregar_vehiculo(cliente, cab_otro, placa="XYZ-987")
    inicio = proximo(1, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1), vehiculo_id=ajeno)
    assert r.status_code == 422 and "no está registrado en tu cuenta" in r.json()["detail"]


def test_camioneta_no_cabe_en_cochera_de_auto(cliente, escenario):
    vid = agregar_vehiculo(cliente, escenario["cab_cliente"], placa="CAM-001", tipo="camioneta")
    inicio = proximo(1, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1), vehiculo_id=vid)
    assert r.status_code == 422 and "no cabe" in r.json()["detail"]


def test_vehiculo_mas_ancho_que_la_cochera_se_rechaza(cliente, escenario):
    vid = agregar_vehiculo(cliente, escenario["cab_cliente"], placa="ANC-777", largo_m=4.0, ancho_m=2.8)
    inicio = proximo(1, 10)
    r = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1), vehiculo_id=vid)
    assert r.status_code == 422 and "ancho" in r.json()["detail"]


def test_las_medidas_del_vehiculo_van_juntas(cliente, escenario):
    r = cliente.post("/api/perfil/vehiculos", headers=escenario["cab_cliente"],
                     json={"placa": "SOL-111", "tipo": "auto", "largo_m": 4.2})
    assert r.status_code == 422


def test_no_se_acepta_una_solicitud_que_choca_con_una_reserva_confirmada(cliente, escenario):
    inicio = proximo(2, 10)
    primera = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2)).json()
    assert cliente.post(f"/api/reservas/{primera['id']}/confirmar", headers=escenario["cab_dueno"]).status_code == 200
    cab_otro, _ = registrar(cliente, "arrendatario", "Maria Otra")
    r = cliente.post("/api/reservas", headers=cab_otro, json={
        "cochera_id": escenario["cochera"]["id"], "inicio": (inicio + timedelta(hours=1)).isoformat(),
        "fin": (inicio + timedelta(hours=3)).isoformat()})
    assert r.status_code == 409 and "ya está reservado" in r.json()["detail"]


def test_solo_los_arrendatarios_piden_reservas_y_el_dueno_no_reserva_lo_suyo(cliente, escenario):
    inicio = proximo(2, 14)
    cuerpo = {"cochera_id": escenario["cochera"]["id"], "inicio": inicio.isoformat(),
              "fin": (inicio + timedelta(hours=1)).isoformat()}
    assert cliente.post("/api/reservas", headers=escenario["cab_dueno"], json=cuerpo).status_code == 403
    assert cliente.post("/api/reservas", json=cuerpo).status_code == 401


# --------------------------------------------------------- RF-23 · cotización
def test_la_cotizacion_incluye_desglose_por_franja(cliente, escenario):
    inicio = proximo(0, 17)
    r = cliente.get(f"/api/cocheras/{escenario['cochera']['id']}/cotizar", params={
        "inicio": inicio.isoformat(), "fin": (inicio + timedelta(hours=2, minutes=30)).isoformat()})
    assert r.status_code == 200
    c = r.json()
    assert c["disponible"] and c["moneda"] == "PEN" and c["precio_hora_base"] == 6.0
    assert c["costo_total"] == 19.5                    # 1 h a 6.00 + 1 h 30 a 9.00
    assert [(l["desde"], l["hasta"], l["subtotal"]) for l in c["desglose"]] == [
        ("17:00", "18:00", 6.0), ("18:00", "19:30", 13.5)]
    assert round(sum(l["subtotal"] for l in c["desglose"]) + c["redondeo"], 2) == c["costo_total"]


def test_la_cotizacion_valida_el_vehiculo_del_usuario(cliente, escenario):
    vid = agregar_vehiculo(cliente, escenario["cab_cliente"], placa="CAM-002", tipo="camioneta")
    inicio = proximo(1, 10)
    r = cliente.get(f"/api/cocheras/{escenario['cochera']['id']}/cotizar", headers=escenario["cab_cliente"],
                    params={"inicio": inicio.isoformat(), "fin": (inicio + timedelta(hours=1)).isoformat(),
                            "vehiculo_id": vid})
    assert r.status_code == 200 and r.json()["disponible"] is False and "no cabe" in r.json()["motivo"]


# --------------------------------------------- RF-19 / RF-20 · avisos de reserva
def test_el_arrendador_recibe_un_aviso_completo_y_con_enlace_a_la_reserva(cliente, escenario):
    inicio = proximo(0, 10)
    reserva = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2, minutes=30)).json()
    avisos = avisos_de(escenario["dueno"]["id"], "solicitud")
    assert len(avisos) == 1
    aviso = avisos[0]
    for esperado in ("Luis Conductor", "Cochera techada en Miraflores", "10:00 a 12:30", "S/ 15.00", "por confirmar"):
        assert esperado in aviso.texto
    assert aviso.enlace == f"/reservas?reserva={reserva['id']}" and aviso.leida is False


def test_recargar_la_bandeja_no_duplica_notificaciones(cliente, escenario):
    inicio = proximo(0, 10)
    pedir(cliente, escenario, inicio, inicio + timedelta(hours=1))
    for _ in range(3):
        bandeja = cliente.get("/api/notificaciones", headers=escenario["cab_dueno"]).json()
        assert bandeja["sin_leer"] == 1 and len(bandeja["notificaciones"]) == 1


def test_aceptar_notifica_una_sola_vez_al_arrendatario(cliente, escenario):
    inicio = proximo(0, 10)
    reserva = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2)).json()
    r = cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=escenario["cab_dueno"])
    assert r.status_code == 200 and r.json()["estado"] == "confirmada"
    # repetir la acción no genera otro aviso
    assert cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=escenario["cab_dueno"]).status_code == 409
    avisos = avisos_de(escenario["conductor"]["id"], "reserva")
    assert len(avisos) == 1
    assert "confirmada" in avisos[0].texto and "S/ 12.00" in avisos[0].texto
    assert avisos[0].enlace == f"/reservas?reserva={reserva['id']}"


def test_rechazar_notifica_con_el_motivo(cliente, escenario):
    inicio = proximo(0, 10)
    reserva = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1)).json()
    r = cliente.post(f"/api/reservas/{reserva['id']}/rechazar", headers=escenario["cab_dueno"],
                     json={"motivo": "Esa hora la uso yo"})
    assert r.status_code == 200 and r.json()["estado"] == "rechazada"
    avisos = avisos_de(escenario["conductor"]["id"], "reserva")
    assert len(avisos) == 1 and "rechazada" in avisos[0].texto and "Esa hora la uso yo" in avisos[0].texto
    assert cliente.post(f"/api/reservas/{reserva['id']}/rechazar", headers=escenario["cab_dueno"],
                        json={}).status_code == 409
    assert len(avisos_de(escenario["conductor"]["id"], "reserva")) == 1


def test_aceptar_bloquea_el_horario_y_rechaza_las_solicitudes_que_se_cruzan(cliente, escenario):
    inicio = proximo(3, 10)
    primera = pedir(cliente, escenario, inicio, inicio + timedelta(hours=2)).json()
    cab_otro, otro = registrar(cliente, "arrendatario", "Maria Otra")
    segunda = cliente.post("/api/reservas", headers=cab_otro, json={
        "cochera_id": escenario["cochera"]["id"], "inicio": (inicio + timedelta(hours=1)).isoformat(),
        "fin": (inicio + timedelta(hours=3)).isoformat()}).json()
    assert cliente.post(f"/api/reservas/{primera['id']}/confirmar", headers=escenario["cab_dueno"]).status_code == 200
    assert cliente.get(f"/api/reservas/{segunda['id']}", headers=cab_otro).json()["estado"] == "rechazada"
    # la segunda persona ya no puede ser aceptada y fue avisada una sola vez
    assert cliente.post(f"/api/reservas/{segunda['id']}/confirmar", headers=escenario["cab_dueno"]).status_code == 409
    assert len(avisos_de(otro["id"], "reserva")) == 1


def test_solo_el_dueno_de_la_cochera_acepta_o_rechaza(cliente, escenario):
    inicio = proximo(0, 10)
    reserva = pedir(cliente, escenario, inicio, inicio + timedelta(hours=1)).json()
    cab_otro_dueno, _ = registrar(cliente, "arrendador", "Carlos Ajeno")
    assert cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=cab_otro_dueno).status_code == 403
    assert cliente.post(f"/api/reservas/{reserva['id']}/rechazar", headers=cab_otro_dueno, json={}).status_code == 403
    assert cliente.post(f"/api/reservas/{reserva['id']}/confirmar", headers=escenario["cab_cliente"]).status_code == 403
    assert cliente.get(f"/api/reservas/{reserva['id']}", headers=cab_otro_dueno).status_code == 403
    assert cliente.get("/api/reservas/recibidas", headers=cab_otro_dueno).json() == []


def test_el_arrendador_ve_el_detalle_completo_de_la_solicitud(cliente, escenario):
    vid = agregar_vehiculo(cliente, escenario["cab_cliente"])
    inicio = proximo(0, 10)
    pedir(cliente, escenario, inicio, inicio + timedelta(hours=2), vehiculo_id=vid)
    (fila,) = cliente.get("/api/reservas/recibidas", headers=escenario["cab_dueno"]).json()
    assert fila["arrendatario_nombre"] == "Luis Conductor" and fila["vehiculo_placa"] == "ABC-123"
    assert fila["duracion_minutos"] == 120 and fila["costo_total"] == 12.0 and fila["estado"] == "solicitada"


# ----------------------------------------------------- prevención de duplicados
def test_notificar_con_la_misma_referencia_no_crea_un_segundo_aviso(cliente, escenario):
    uid = escenario["conductor"]["id"]
    with SessionLocal() as db:
        primero = notificar(db, uid, "reserva", "Hola", "uno", referencia="reserva:99:confirmada")
        repetido = notificar(db, uid, "reserva", "Hola", "dos", referencia="reserva:99:confirmada")
        db.commit()
        assert primero is not None and repetido is None
    with SessionLocal() as db:
        # también entre transacciones distintas
        assert notificar(db, uid, "reserva", "Hola", "tres", referencia="reserva:99:confirmada") is None
        total = db.scalar(select(func.count()).select_from(Notificacion).where(Notificacion.referencia == "reserva:99:confirmada"))
        assert total == 1
