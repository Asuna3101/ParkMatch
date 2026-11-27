"""Reglas puras de RF-21 y RF-23: desglose de tarifa, compatibilidad de vehículo y textos de aviso.

No usan la base de datos, así que corren en cualquier computadora.
"""
from datetime import datetime, time
from decimal import Decimal
from types import SimpleNamespace as NS

from app import compatibilidad, config, tarifas, textos

LUNES = datetime(2030, 1, 7, tzinfo=config.ZONA)   # 7 de enero de 2030 es lunes


def a_las(hora, minuto=0):
    return LUNES.replace(hour=hora, minute=minuto)


def franja(ini, fin, precio):
    return NS(hora_inicio=time(ini), hora_fin=time(fin), precio_hora=Decimal(precio))


# ------------------------------------------------------------------ tarifa
def test_ejemplo_de_la_especificacion_2h30_a_6_soles_son_15():
    assert tarifas.calcular_costo(a_las(10), a_las(12, 30), Decimal("6.00"), []) == Decimal("15.00")
    lineas = tarifas.desglosar_costo(a_las(10), a_las(12, 30), Decimal("6.00"), [])
    assert len(lineas) == 1
    assert (lineas[0]["desde"], lineas[0]["hasta"], lineas[0]["minutos"]) == ("10:00", "12:30", 150)
    assert lineas[0]["subtotal"] == Decimal("15.00")


def test_el_desglose_separa_la_franja_nocturna():
    base = Decimal("6.00")
    franjas = [franja(18, 22, "9.00")]
    lineas = tarifas.desglosar_costo(a_las(17), a_las(19, 30), base, franjas)
    assert [(l["desde"], l["hasta"], l["minutos"], l["precio_hora"]) for l in lineas] == [
        ("17:00", "18:00", 60, Decimal("6.00")), ("18:00", "19:30", 90, Decimal("9.00"))]
    assert [l["subtotal"] for l in lineas] == [Decimal("6.00"), Decimal("13.50")]
    assert tarifas.calcular_costo(a_las(17), a_las(19, 30), base, franjas) == Decimal("19.50")


def test_la_suma_del_desglose_coincide_con_el_costo_definitivo():
    base = Decimal("6.00")
    franjas = [franja(18, 22, "9.00")]
    for ini, fin in [((8, 0), (9, 0)), ((17, 30), (22, 0)), ((10, 0), (14, 30)), ((19, 0), (21, 30))]:
        inicio, final = a_las(*ini), a_las(*fin)
        lineas = tarifas.desglosar_costo(inicio, final, base, franjas)
        total = tarifas.calcular_costo(inicio, final, base, franjas)
        assert sum(l["subtotal"] for l in lineas) == total
        assert sum(l["minutos"] for l in lineas) == int((final - inicio).total_seconds() // 60)


def test_el_redondeo_es_al_centavo_hacia_arriba_en_la_mitad():
    # 7.00 por hora durante 40 minutos = 4.6666… → 4.67
    assert tarifas.calcular_costo(a_las(10), a_las(10, 40), Decimal("7.00"), []) == Decimal("4.67")
    # 0.15 por hora durante 30 minutos = 0.075 → 0.08 (mitad hacia arriba)
    assert tarifas.calcular_costo(a_las(10), a_las(10, 30), Decimal("0.15"), []) == Decimal("0.08")


def test_tramos_contiguos_con_el_mismo_precio_se_unen():
    lineas = tarifas.desglosar_costo(a_las(17), a_las(20), Decimal("6.00"), [franja(18, 20, "6.00")])
    assert len(lineas) == 1 and lineas[0]["minutos"] == 180


def test_un_horario_invertido_no_tiene_desglose():
    assert tarifas.desglosar_costo(a_las(12), a_las(10), Decimal("6.00"), []) == []
    assert tarifas.desglosar_costo(a_las(12), a_las(12), Decimal("6.00"), []) == []


def test_el_final_del_dia_se_muestra_como_24_00():
    lineas = tarifas.desglosar_costo(a_las(22), LUNES.replace(hour=23, minute=59), Decimal("6.00"), [])
    assert lineas[0]["hasta"] == "24:00" and lineas[0]["minutos"] == 120


# ----------------------------------------------------------- compatibilidad
def test_el_auto_cabe_en_cochera_de_auto_y_de_camioneta_pero_no_de_moto():
    ok = compatibilidad.motivo_incompatible
    assert ok("auto", Decimal("5"), Decimal("2.5"), "auto") is None
    assert ok("camioneta", Decimal("5"), Decimal("2.5"), "auto") is None
    assert ok("moto", Decimal("2"), Decimal("1"), "auto") is not None


def test_la_camioneta_solo_cabe_en_cochera_de_camioneta():
    assert compatibilidad.motivo_incompatible("auto", Decimal("5"), Decimal("2.5"), "camioneta")
    assert compatibilidad.motivo_incompatible("camioneta", Decimal("6"), Decimal("3"), "camioneta") is None


def test_si_hay_medidas_del_vehiculo_deben_caber():
    motivo = compatibilidad.motivo_incompatible("auto", Decimal("4.5"), Decimal("2.2"), "auto",
                                                Decimal("4.8"), Decimal("1.8"))
    assert "largo" in motivo
    motivo = compatibilidad.motivo_incompatible("auto", Decimal("5"), Decimal("2.0"), "auto",
                                                Decimal("4.5"), Decimal("2.2"))
    assert "ancho" in motivo
    assert compatibilidad.motivo_incompatible("auto", Decimal("5"), Decimal("2.5"), "auto",
                                              Decimal("5"), Decimal("2.5")) is None   # justo


def test_sin_medidas_solo_se_comprueba_el_tipo():
    assert compatibilidad.motivo_incompatible("auto", Decimal("1"), Decimal("1"), "auto", None, None) is None


# ------------------------------------------------------------------- textos
def test_fecha_corta_y_horario_en_espanol_y_hora_de_lima():
    assert textos.fecha_corta(a_las(10)) == "lun 7 ene"
    assert textos.horario(a_las(10), a_las(12, 30)) == "lun 7 ene, 10:00 a 12:30"
    assert textos.horario(a_las(22), LUNES.replace(hour=23, minute=59)).endswith("22:00 a 24:00")


def test_el_aviso_de_solicitud_trae_nombre_cochera_fecha_horas_importe_y_estado():
    texto = textos.solicitud_recibida("Luis Conductor", "Cochera techada", a_las(10), a_las(12, 30), Decimal("15"))
    for esperado in ("Luis Conductor", "Cochera techada", "lun 7 ene", "10:00 a 12:30", "S/ 15.00", "por confirmar"):
        assert esperado in texto
    assert len(texto) <= 300


def test_los_avisos_de_confirmacion_y_rechazo_informan_el_estado():
    assert "confirmada" in textos.reserva_confirmada("Cochera", a_las(10), a_las(11), Decimal("6"))
    rechazo = textos.reserva_rechazada("Cochera", a_las(10), a_las(11), "Ya no está disponible")
    assert "rechazada" in rechazo and "Ya no está disponible" in rechazo
    assert "Motivo" not in textos.reserva_rechazada("Cochera", a_las(10), a_las(11))


def test_el_enlace_lleva_directo_a_la_reserva():
    assert textos.enlace_reserva(42) == "/reservas?reserva=42"
