"""Motor de reservas, pagos, acceso y salida.

Requisitos 21, 22, 23, 24, 25, 26, 27, 28 y 53 · US-08, US-16, US-17, US-18, US-19.
Aquí vive la respuesta al riesgo R-01: que dos personas no puedan
reservar la misma cochera en el mismo horario.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .. import auditoria, config, pasarela, schemas, tarifas, textos
from ..avisos import despachar, notificar
from ..database import get_db
from ..deps import solo_arrendador, solo_arrendatario, usuario_actual
from ..disponibilidad import evaluar, hay_reserva_confirmada, motivo_vehiculo
from ..models import (CargoExceso, CodigoAcceso, Cochera, Comprobante, MetodoPago, Pago, Reserva, Usuario)
from ..security import nuevo_codigo
from ..ws import gestor

router = APIRouter(prefix="/api", tags=["Reservas y pagos"])

VIGENTES_CON_CODIGO = ("confirmada", "en_curso")

_CARGA = (
    selectinload(Reserva.cochera).selectinload(Cochera.ubicacion),
    selectinload(Reserva.cochera).selectinload(Cochera.fotos),
    selectinload(Reserva.cochera).selectinload(Cochera.arrendador),
    selectinload(Reserva.arrendatario),
    selectinload(Reserva.pago).selectinload(Pago.comprobante),
    selectinload(Reserva.codigo),
    selectinload(Reserva.metodo_pago),
    selectinload(Reserva.vehiculo),
    selectinload(Reserva.calificaciones),
    selectinload(Reserva.disputas),
    selectinload(Reserva.cargo_adicional),
)


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _reserva_o_404(db: Session, reserva_id: int) -> Reserva:
    reserva = db.scalar(select(Reserva).where(Reserva.id == reserva_id).options(*_CARGA)
                        .execution_options(populate_existing=True))
    if reserva is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No encontramos esa reserva.")
    return reserva


def _es_parte(reserva: Reserva, usuario: Usuario) -> bool:
    return usuario.id in (reserva.arrendatario_id, reserva.cochera.arrendador_id)


def _salida(r: Reserva, usuario: Usuario) -> schemas.ReservaSalida:
    c = r.cochera
    ahora = _ahora()
    es_arrendatario = usuario.id == r.arrendatario_id
    es_arrendador = usuario.id == c.arrendador_id

    pago = None
    if r.pago:
        pago = schemas.PagoSalida(
            id=r.pago.id, monto=float(r.pago.monto), estado=r.pago.estado, medio=r.pago.medio,
            referencia=r.pago.referencia, pagado_en=r.pago.pagado_en, reembolsado_en=r.pago.reembolsado_en,
            comprobante_id=r.pago.comprobante.id if r.pago.comprobante else None,
            comprobante_numero=r.pago.comprobante.numero if r.pago.comprobante else None,
        )

    cargo_adicional = None
    if r.cargo_adicional:
        ca = r.cargo_adicional
        cargo_adicional = schemas.CargoExcesoSalida(
            minutos=ca.minutos, cargo=float(ca.cargo), penalizacion=float(ca.penalizacion),
            monto=float(ca.monto), estado=ca.estado, medio=ca.medio, referencia=ca.referencia,
            motivo_rechazo=ca.motivo_rechazo, cobrado_en=ca.cobrado_en,
        )

    codigo = None
    if r.codigo and es_arrendatario:
        codigo = schemas.CodigoSalida(
            codigo=r.codigo.codigo, valido_desde=r.codigo.valido_desde, valido_hasta=r.codigo.valido_hasta,
            usado_en=r.codigo.usado_en, enlace=f"parkmatch://acceso/{r.codigo.codigo}",
        )

    otro_telefono = None
    if r.estado in VIGENTES_CON_CODIGO + ("finalizada",):
        otro = c.arrendador if es_arrendatario else r.arrendatario
        otro_telefono = otro.telefono if (es_arrendatario or es_arrendador) else None

    minutos_exceso, cargo_exceso, penalizacion = r.minutos_exceso or 0, r.cargo_exceso or 0, r.penalizacion or 0
    excedida = r.estado == "en_curso" and ahora > r.fin
    if excedida:   # el auto sigue dentro: se muestra lo que costaría salir ahora
        minutos_exceso, cargo_exceso, penalizacion = tarifas.calcular_exceso(r.fin, ahora, c.precio_hora)
    total_final = Decimal(r.costo_total) + Decimal(cargo_exceso) + Decimal(penalizacion)
    puede_cancelar = es_arrendatario and (
        r.estado == "solicitada"
        or (r.estado == "confirmada" and r.inicio > ahora)
    )
    devolucion = (r.estado == "confirmada" and r.inicio - ahora >= timedelta(hours=config.HORAS_CANCELACION))

    propia = next((x for x in r.calificaciones if x.autor_id == usuario.id), None)
    puede_calificar = (r.estado == "finalizada" and (es_arrendatario or es_arrendador)
                       and propia is None
                       and ahora - (r.salida_real or r.fin) <= timedelta(days=config.DIAS_PARA_CALIFICAR))

    return schemas.ReservaSalida(
        puede_calificar=puede_calificar, mi_calificacion=propia.estrellas if propia else None,
        disputa_abierta=any(d.estado == "abierta" for d in r.disputas),
        id=r.id, cochera_id=c.id, cochera_titulo=c.titulo,
        cochera_direccion=f"{c.ubicacion.direccion}, {c.ubicacion.distrito}",
        cochera_foto=c.fotos[0].url if c.fotos else None,
        arrendador_id=c.arrendador_id, arrendador_nombre=c.arrendador.nombre,
        arrendatario_id=r.arrendatario_id, arrendatario_nombre=r.arrendatario.nombre,
        arrendatario_verificado=r.arrendatario.verificacion == "verificado",
        otro_telefono=otro_telefono,
        inicio=r.inicio, fin=r.fin, estado=r.estado, costo_total=float(r.costo_total),
        duracion_minutos=int((r.fin - r.inicio).total_seconds() // 60),
        motivo_rechazo=r.motivo_rechazo,
        vehiculo_id=r.vehiculo_id,
        vehiculo_placa=r.vehiculo.placa if r.vehiculo else None,
        vehiculo_tipo=r.vehiculo.tipo if r.vehiculo else None,
        vehiculo_descripcion=r.vehiculo.descripcion if r.vehiculo else None,
        medio_pago=r.medio_pago,
        tarjeta=(f"{r.metodo_pago.marca} •••• {r.metodo_pago.ultimos4}" if r.metodo_pago else None),
        ingreso_real=r.ingreso_real, salida_real=r.salida_real,
        minutos_exceso=minutos_exceso, cargo_exceso=float(cargo_exceso),
        penalizacion=float(penalizacion), total_final=float(total_final), excedida=excedida,
        creado_en=r.creado_en, pago=pago, cargo_adicional=cargo_adicional, codigo=codigo,
        puede_cancelar=puede_cancelar, devolucion_si_cancela=devolucion,
    )


def _avisar(db: Session, usuario_id: int, tipo: str, titulo: str, texto: str,
            reserva_id: Optional[int] = None, hecho: Optional[str] = None) -> None:
    """Crea la notificación. Con reserva_id y hecho, el aviso enlaza a esa reserva y no se duplica."""
    notificar(db, usuario_id, tipo, titulo, texto,
              enlace=textos.enlace_reserva(reserva_id) if reserva_id else "/reservas",
              referencia=f"reserva:{reserva_id}:{hecho}" if reserva_id and hecho else None)


def _evento(usuario_id: int, evento: str, cochera_titulo: str) -> None:
    """Aviso instantáneo por WebSocket. Se envía solo después de guardar la transacción."""
    gestor.enviar_desde_hilo([usuario_id], {"tipo": "reserva", "evento": evento, "cochera": cochera_titulo})


def _numero_comprobante(db: Session) -> str:
    """Número correlativo del comprobante. Lo da una secuencia de PostgreSQL, así dos pagos
    simultáneos nunca reciben el mismo número (contar filas + 1 sí podía repetirlo)."""
    siguiente = db.scalar(text("SELECT nextval('comprobante_numero_seq')"))
    return f"PM-{siguiente:06d}"


def _cobrar_con_tarjeta(reserva: Reserva, monto: Decimal):
    """Cobro simulado con la tarjeta de la reserva. Devuelve el resultado de la pasarela."""
    if reserva.metodo_pago is None:   # la tarjeta se eliminó después de solicitar
        return pasarela.Resultado(False, motivo="La tarjeta de la reserva ya no está registrada.")
    return pasarela.cobrar(reserva.metodo_pago, monto)


def _avisar_pago_rechazado(db: Session, reserva: Reserva, motivo: str) -> None:
    """US-31: el arrendatario sabe al instante que su pago falló y cómo reintentar.

    Se guarda en una transacción propia, porque la confirmación se deshace."""
    _avisar(db, reserva.arrendatario_id, "pago", "Pago rechazado",
            textos.pago_rechazado(reserva.cochera.titulo, motivo), reserva.id)
    auditoria.registrar(db, None, "pago_rechazado", "reserva", reserva.id, motivo=motivo,
                        arrendatario_id=reserva.arrendatario_id)
    db.commit()
    _evento(reserva.arrendatario_id, "pago_rechazado", reserva.cochera.titulo)
    despachar(db)


def _rechazar_por_cruce(db: Session, pago: Pago) -> None:
    """Barrera 2: la base de datos detectó el cruce. Si la tarjeta ya se cobró, se devuelve el cobro."""
    db.rollback()
    if pago.estado == "pagado" and pago.medio == "tarjeta":
        pasarela.reembolsar(pago.referencia, pago.monto)
    raise HTTPException(status.HTTP_409_CONFLICT, "Ese horario ya está reservado por otra persona.")


# ------------------------------------------------------------- solicitar
@router.post("/reservas", response_model=schemas.ReservaSalida, status_code=status.HTTP_201_CREATED)
def solicitar(datos: schemas.ReservaEntrada, usuario: Usuario = Depends(solo_arrendatario),
              db: Session = Depends(get_db)):
    """El arrendatario pide un horario. Queda por confirmar hasta que el dueño lo acepte."""
    cochera = db.get(Cochera, datos.cochera_id)
    if cochera is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No encontramos esa cochera.")
    if cochera.arrendador_id == usuario.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "No puedes reservar tu propia cochera.")

    motivo, costo, _ = evaluar(db, cochera, datos.inicio, datos.fin)
    if motivo:
        raise HTTPException(status.HTTP_409_CONFLICT, motivo)
    # El importe lo fija siempre el servidor. Si la persona vio otro total, se le avisa.
    if datos.costo_esperado is not None and abs(Decimal(str(datos.costo_esperado)) - costo) > Decimal("0.005"):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"El precio cambió: el total correcto es {textos.soles(costo)}. Revísalo y vuelve a enviar.")
    if datos.vehiculo_id is not None:
        motivo_v = motivo_vehiculo(db, cochera, usuario, datos.vehiculo_id)
        if motivo_v:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, motivo_v)

    # No se permiten dos solicitudes pendientes del mismo usuario para horarios que se cruzan.
    duplicada = db.scalar(select(Reserva.id).where(
        Reserva.cochera_id == cochera.id, Reserva.arrendatario_id == usuario.id,
        Reserva.estado == "solicitada", Reserva.inicio < datos.fin, Reserva.fin > datos.inicio))
    if duplicada:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya enviaste una solicitud para ese horario.")

    metodo = None
    if datos.medio_pago == "tarjeta":
        metodo = db.scalar(select(MetodoPago).where(
            MetodoPago.id == datos.metodo_pago_id, MetodoPago.usuario_id == usuario.id))
        if metodo is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esa tarjeta no está registrada en tu cuenta.")

    reserva = Reserva(
        cochera_id=cochera.id, arrendatario_id=usuario.id, inicio=datos.inicio, fin=datos.fin,
        estado="solicitada", costo_total=costo, medio_pago=datos.medio_pago,
        metodo_pago_id=metodo.id if metodo else None, vehiculo_id=datos.vehiculo_id,
    )
    db.add(reserva)
    db.flush()
    auditoria.registrar(db, usuario.id, "reserva_solicitada", "reserva", reserva.id,
                        cochera_id=cochera.id, arrendador_id=cochera.arrendador_id,
                        arrendatario_id=usuario.id, medio_pago=datos.medio_pago, costo_total=float(costo))
    _avisar(db, cochera.arrendador_id, "solicitud", "Nueva solicitud de reserva",
            textos.solicitud_recibida(usuario.nombre, cochera.titulo, reserva.inicio, reserva.fin, costo),
            reserva.id, "solicitada")
    db.commit()
    _evento(cochera.arrendador_id, "solicitada", cochera.titulo)
    despachar(db)
    return _salida(_reserva_o_404(db, reserva.id), usuario)


@router.get("/reservas/mias", response_model=List[schemas.ReservaSalida])
def mis_reservas(usuario: Usuario = Depends(solo_arrendatario), db: Session = Depends(get_db)):
    reservas = db.scalars(select(Reserva).where(Reserva.arrendatario_id == usuario.id)
                          .options(*_CARGA).order_by(Reserva.inicio.desc())).all()
    return [_salida(r, usuario) for r in reservas]


@router.get("/reservas/recibidas", response_model=List[schemas.ReservaSalida])
def reservas_recibidas(usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    reservas = db.scalars(
        select(Reserva).join(Cochera, Cochera.id == Reserva.cochera_id)
        .where(Cochera.arrendador_id == usuario.id).options(*_CARGA)
        .order_by(Reserva.inicio.desc())
    ).all()
    return [_salida(r, usuario) for r in reservas]


# --------------------------------------------------------------- confirmar
@router.post("/reservas/{reserva_id}/confirmar", response_model=schemas.ReservaSalida)
def confirmar(reserva_id: int, usuario: Usuario = Depends(solo_arrendador),
              db: Session = Depends(get_db)):
    """El arrendador acepta la solicitud y el horario queda bloqueado (US-17).

    Dos barreras contra la doble reserva:
      1. Se bloquea la fila de la cochera (SELECT … FOR UPDATE).
      2. La restricción reserva_sin_solape de la base de datos rechaza el cruce.
    Si la reserva se pagó con tarjeta, el cobro se hace aquí: si el banco la
    rechaza, la reserva no se confirma.
    """
    previa = _reserva_o_404(db, reserva_id)
    if previa.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta solicitud no es de una de tus cocheras.")

    db.execute(select(Cochera.id).where(Cochera.id == previa.cochera_id).with_for_update())
    reserva = db.scalar(
        select(Reserva).where(Reserva.id == reserva_id)
        .with_for_update().execution_options(populate_existing=True)
    )

    if reserva.estado != "solicitada":
        estado = reserva.estado
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"La solicitud ya fue {estado}.")
    if reserva.inicio <= _ahora():
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "El horario de esta solicitud ya pasó.")
    if hay_reserva_confirmada(db, reserva.cochera_id, reserva.inicio, reserva.fin):
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ese horario ya está reservado por otra persona.")

    pago = Pago(reserva_id=reserva.id, monto=reserva.costo_total, estado="pendiente")
    if reserva.medio_pago == "tarjeta":
        reserva_con_tarjeta = _reserva_o_404(db, reserva.id)
        resultado = _cobrar_con_tarjeta(reserva_con_tarjeta, reserva.costo_total)
        if not resultado.ok:
            db.rollback()
            _avisar_pago_rechazado(db, reserva_con_tarjeta, resultado.motivo)
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                                f"El pago con tarjeta fue rechazado: {resultado.motivo}")
        pago.estado = "pagado"
        pago.medio = "tarjeta"
        pago.referencia = resultado.referencia
        pago.pagado_en = _ahora()

    reserva.estado = "confirmada"
    db.add(pago)
    try:
        db.flush()   # aquí la restricción reserva_sin_solape revisa el cruce (barrera 2)
    except IntegrityError:
        _rechazar_por_cruce(db, pago)
    if pago.estado == "pagado":   # cobro con tarjeta aprobado: el comprobante se emite en el acto (US-28)
        numero = _numero_comprobante(db)
        db.add(Comprobante(pago_id=pago.id, numero=numero, monto=pago.monto, medio="tarjeta"))
        _avisar(db, reserva.arrendatario_id, "pago", "Pago aprobado",
                textos.pago_aprobado(reserva.cochera.titulo, pago.monto, numero), reserva.id, "pago")
    db.add(CodigoAcceso(
        reserva_id=reserva.id,
        codigo=nuevo_codigo(8),
        valido_desde=reserva.inicio - timedelta(minutes=config.MINUTOS_ANTES_INGRESO),
        valido_hasta=reserva.fin,
    ))

    # Las demás solicitudes que se cruzan con este horario ya no pueden atenderse.
    cruzadas = db.scalars(select(Reserva).where(
        Reserva.cochera_id == reserva.cochera_id, Reserva.id != reserva.id,
        Reserva.estado == "solicitada", Reserva.inicio < reserva.fin, Reserva.fin > reserva.inicio,
    )).all()
    for otra in cruzadas:
        otra.estado = "rechazada"
        otra.motivo_rechazo = "El horario fue reservado por otra persona."
        _avisar(db, otra.arrendatario_id, "reserva", "Solicitud rechazada",
                textos.reserva_rechazada(reserva.cochera.titulo, otra.inicio, otra.fin,
                                         "el horario ya fue reservado por otra persona."),
                otra.id, "rechazada")
        auditoria.registrar(db, None, "reserva_rechazada_por_cruce", "reserva", otra.id,
                            reserva_confirmada=reserva.id, arrendador_id=usuario.id,
                            arrendatario_id=otra.arrendatario_id)

    auditoria.registrar(db, usuario.id, "reserva_confirmada", "reserva", reserva.id,
                        cochera_id=reserva.cochera_id, arrendador_id=usuario.id,
                        arrendatario_id=reserva.arrendatario_id, costo_total=float(reserva.costo_total),
                        medio_pago=reserva.medio_pago)
    _avisar(db, reserva.arrendatario_id, "reserva", "Reserva confirmada",
            textos.reserva_confirmada(reserva.cochera.titulo, reserva.inicio, reserva.fin, reserva.costo_total),
            reserva.id, "confirmada")
    try:
        db.commit()
    except IntegrityError:
        _rechazar_por_cruce(db, pago)

    _evento(reserva.arrendatario_id, "confirmada", reserva.cochera.titulo)
    despachar(db)
    for otra in cruzadas:
        _evento(otra.arrendatario_id, "rechazada", reserva.cochera.titulo)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


# ------------------------------------------------------ rechazar y cancelar
@router.post("/reservas/{reserva_id}/rechazar", response_model=schemas.ReservaSalida)
def rechazar(reserva_id: int, datos: schemas.RechazoEntrada,
             usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta solicitud no es de una de tus cocheras.")
    if reserva.estado != "solicitada":
        raise HTTPException(status.HTTP_409_CONFLICT, f"La solicitud ya fue {reserva.estado}.")
    reserva.estado = "rechazada"
    reserva.motivo_rechazo = (datos.motivo or "").strip() or None
    auditoria.registrar(db, usuario.id, "reserva_rechazada", "reserva", reserva.id,
                        arrendador_id=usuario.id, arrendatario_id=reserva.arrendatario_id)
    _avisar(db, reserva.arrendatario_id, "reserva", "Solicitud rechazada",
            textos.reserva_rechazada(reserva.cochera.titulo, reserva.inicio, reserva.fin, reserva.motivo_rechazo),
            reserva.id, "rechazada")
    db.commit()
    _evento(reserva.arrendatario_id, "rechazada", reserva.cochera.titulo)
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


@router.post("/reservas/{reserva_id}/cancelar", response_model=schemas.ReservaSalida)
def cancelar(reserva_id: int, usuario: Usuario = Depends(solo_arrendatario),
             db: Session = Depends(get_db)):
    """Cancela una solicitud o una reserva confirmada (requisito 53).

    Si la reserva está confirmada y se cancela con al menos HORAS_CANCELACION de
    anticipación, se devuelve el pago: en tarjeta, de inmediato; en pago
    acordado, queda como «por devolver» para que el dueño lo entregue.
    """
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.arrendatario_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es tuya.")
    if reserva.estado not in ("solicitada", "confirmada"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"La reserva ya fue {reserva.estado}.")
    if reserva.estado == "confirmada" and reserva.inicio <= _ahora():
        raise HTTPException(status.HTTP_409_CONFLICT, "La reserva ya empezó y no se puede cancelar.")

    estado_previo = reserva.estado
    devuelve = estado_previo == "confirmada" and reserva.inicio - _ahora() >= timedelta(hours=config.HORAS_CANCELACION)
    reembolso = None

    # Con pago registrado y dentro del plazo, se devuelve. Fuera de plazo, el pago se conserva.
    if reserva.pago and reserva.pago.estado == "pagado" and devuelve:
        if reserva.pago.medio == "tarjeta":
            reembolso = pasarela.reembolsar(reserva.pago.referencia, reserva.pago.monto).referencia
            reserva.pago.estado = "reembolsado"
            reserva.pago.reembolsado_en = _ahora()
        else:
            reserva.pago.estado = "por_devolver"

    # Un pago que nunca se hizo se elimina; el código de acceso deja de valer.
    if reserva.pago and reserva.pago.estado == "pendiente":
        db.delete(reserva.pago)
    if reserva.codigo is not None:
        db.delete(reserva.codigo)
    reserva.estado = "cancelada"
    auditoria.registrar(db, usuario.id, "reserva_cancelada", "reserva", reserva.id,
                        estado_previo=estado_previo, con_devolucion=devuelve,
                        arrendador_id=reserva.cochera.arrendador_id, arrendatario_id=usuario.id,
                        referencia_reembolso=reembolso)
    _avisar(db, reserva.cochera.arrendador_id, "reserva", "Reserva cancelada",
            textos.reserva_cancelada(usuario.nombre, reserva.cochera.titulo, reserva.inicio, reserva.fin),
            reserva.id, "cancelada")
    db.commit()
    _evento(reserva.cochera.arrendador_id, "cancelada", reserva.cochera.titulo)
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


# --------------------------------------------------------------------- pagos
@router.post("/pagos/{reserva_id}/recibido", response_model=schemas.ReservaSalida)
def marcar_pago_recibido(reserva_id: int, datos: schemas.PagoRecibidoEntrada,
                         usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    """El arrendador registra el pago acordado fuera de la app y se emite el comprobante."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es de una de tus cocheras.")
    if reserva.estado not in VIGENTES_CON_CODIGO + ("finalizada",) or reserva.pago is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se registra el pago de una reserva confirmada.")
    if reserva.pago.estado != "pendiente":
        raise HTTPException(status.HTTP_409_CONFLICT, "Este pago ya no está pendiente.")

    pago = reserva.pago
    pago.estado = "pagado"
    pago.medio = datos.medio
    pago.pagado_en = _ahora()
    pago.registrado_por = usuario.id
    db.flush()
    db.add(Comprobante(pago_id=pago.id, numero=_numero_comprobante(db), monto=pago.monto, medio=datos.medio))
    auditoria.registrar(db, usuario.id, "pago_recibido", "pago", pago.id,
                        reserva_id=reserva.id, monto=float(pago.monto), medio=datos.medio,
                        arrendador_id=usuario.id, arrendatario_id=reserva.arrendatario_id)
    _avisar(db, reserva.arrendatario_id, "pago", "Pago registrado",
            f"El dueño registró tu pago de S/ {float(pago.monto):.2f} en «{reserva.cochera.titulo}».",
            reserva.id, "pago")
    db.commit()
    _evento(reserva.arrendatario_id, "pago_recibido", reserva.cochera.titulo)
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


@router.post("/pagos/{reserva_id}/devuelto", response_model=schemas.ReservaSalida)
def marcar_devuelto(reserva_id: int, usuario: Usuario = Depends(solo_arrendador),
                    db: Session = Depends(get_db)):
    """El arrendador confirma que devolvió en efectivo un pago que debía reintegrarse."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es de una de tus cocheras.")
    if reserva.pago is None or reserva.pago.estado != "por_devolver":
        raise HTTPException(status.HTTP_409_CONFLICT, "No hay un pago pendiente de devolver.")
    reserva.pago.estado = "reembolsado"
    reserva.pago.reembolsado_en = _ahora()
    auditoria.registrar(db, usuario.id, "pago_devuelto", "pago", reserva.pago.id,
                        reserva_id=reserva.id, monto=float(reserva.pago.monto))
    db.commit()
    return _salida(_reserva_o_404(db, reserva_id), usuario)


@router.get("/pagos/{reserva_id}/comprobante", response_model=schemas.ComprobanteSalida)
def ver_comprobante(reserva_id: int, usuario: Usuario = Depends(usuario_actual),
                    db: Session = Depends(get_db)):
    """Comprobante digital del pago de una reserva (requisito 52 · US-28). Lo ven solo las dos partes."""
    reserva = _reserva_o_404(db, reserva_id)
    if not _es_parte(reserva, usuario):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Este comprobante no te corresponde.")
    if reserva.pago is None or reserva.pago.comprobante is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta reserva todavía no tiene comprobante.")
    pago, comprobante, c = reserva.pago, reserva.pago.comprobante, reserva.cochera
    return schemas.ComprobanteSalida(
        id=comprobante.id, numero=comprobante.numero, emitido_en=comprobante.emitido_en,
        monto=float(comprobante.monto), medio=comprobante.medio, referencia=pago.referencia,
        estado_pago=pago.estado, reserva_id=reserva.id, cochera_titulo=c.titulo,
        cochera_direccion=f"{c.ubicacion.direccion}, {c.ubicacion.distrito}",
        inicio=reserva.inicio, fin=reserva.fin,
        arrendador_nombre=c.arrendador.nombre, arrendatario_nombre=reserva.arrendatario.nombre,
    )


# ------------------------------------------------------- acceso y salida
@router.get("/reservas/{reserva_id}/qr")
def codigo_qr(reserva_id: int, usuario: Usuario = Depends(solo_arrendatario), db: Session = Depends(get_db)):
    """Imagen PNG del código de acceso. Solo la ve el arrendatario y solo con reserva vigente (requisito 27)."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.arrendatario_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es tuya.")
    if reserva.codigo is None or reserva.estado not in VIGENTES_CON_CODIGO:
        raise HTTPException(status.HTTP_409_CONFLICT, "Aún no hay un código de acceso para esta reserva.")
    import io
    import qrcode
    imagen = qrcode.make(f"parkmatch://acceso/{reserva.codigo.codigo}")
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")



@router.post("/reservas/{reserva_id}/ingreso", response_model=schemas.ReservaSalida)
def registrar_ingreso(reserva_id: int, datos: schemas.ValidarCodigoEntrada,
                      usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    """El arrendador escanea o escribe el código del arrendatario (requisito 27)."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es de una de tus cocheras.")
    if reserva.estado != "confirmada" or reserva.codigo is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta reserva no está lista para el ingreso.")
    ahora = _ahora()
    if reserva.codigo.usado_en is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Este código ya fue usado.")
    if ahora < reserva.codigo.valido_desde:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "El código todavía no es válido. Se activa 30 minutos antes del horario.")
    if ahora > reserva.codigo.valido_hasta:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "El horario de esta reserva ya terminó: el código dejó de ser válido.")
    if reserva.codigo.codigo != datos.codigo:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El código no corresponde a esta reserva.")

    reserva.codigo.usado_en = ahora
    reserva.ingreso_real = ahora
    reserva.estado = "en_curso"
    auditoria.registrar(db, usuario.id, "ingreso_registrado", "reserva", reserva.id,
                        arrendador_id=usuario.id, arrendatario_id=reserva.arrendatario_id)
    _avisar(db, reserva.arrendatario_id, "reserva", "Ingreso registrado",
            f"Registramos tu ingreso a «{reserva.cochera.titulo}». Que tengas buen día.",
            reserva.id, "ingreso")
    db.commit()
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


@router.post("/reservas/{reserva_id}/salida", response_model=schemas.ReservaSalida)
def registrar_salida(reserva_id: int, usuario: Usuario = Depends(solo_arrendador),
                     db: Session = Depends(get_db)):
    """Cierra la reserva. Si el auto se quedó más tiempo, calcula el cargo y la penalización (US-19)."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es de una de tus cocheras.")
    if reserva.estado != "en_curso":
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se cierra una reserva en curso.")

    ahora = _ahora()
    minutos, cargo, penalizacion = tarifas.calcular_exceso(reserva.fin, ahora, reserva.cochera.precio_hora)
    reserva.salida_real = ahora
    reserva.minutos_exceso = minutos
    reserva.cargo_exceso = cargo
    reserva.penalizacion = penalizacion
    reserva.estado = "finalizada"
    auditoria.registrar(db, usuario.id, "salida_registrada", "reserva", reserva.id,
                        minutos_exceso=minutos, cargo=float(cargo), penalizacion=float(penalizacion),
                        arrendador_id=usuario.id, arrendatario_id=reserva.arrendatario_id)
    if minutos:
        adicional = _registrar_cargo_exceso(db, reserva, minutos, cargo, penalizacion, ahora)
        _avisar(db, reserva.arrendatario_id, "pago", "Tiempo adicional",
                textos.cargo_exceso(minutos, adicional.monto, adicional.estado, adicional.motivo_rechazo),
                reserva.id, "salida")
    db.commit()
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


def _registrar_cargo_exceso(db: Session, reserva: Reserva, minutos: int, cargo: Decimal,
                            penalizacion: Decimal, ahora: datetime) -> CargoExceso:
    """US-19: el exceso queda como transacción del arrendatario.

    Si la reserva se pagó con tarjeta, se cobra a esa misma tarjeta; si no, o si el banco
    la rechaza, queda pendiente hasta que el arrendador registre el pago."""
    registro = CargoExceso(reserva_id=reserva.id, minutos=minutos, cargo=cargo,
                           penalizacion=penalizacion, monto=cargo + penalizacion, estado="pendiente")
    if reserva.medio_pago == "tarjeta":
        resultado = _cobrar_con_tarjeta(reserva, registro.monto)
        if resultado.ok:
            registro.estado, registro.medio = "pagado", "tarjeta"
            registro.referencia, registro.cobrado_en = resultado.referencia, ahora
        else:
            registro.motivo_rechazo = resultado.motivo
    db.add(registro)
    db.flush()
    auditoria.registrar(db, None, "cargo_exceso", "reserva", reserva.id, monto=float(registro.monto),
                        estado=registro.estado, medio=registro.medio, motivo=registro.motivo_rechazo,
                        arrendatario_id=reserva.arrendatario_id)
    return registro


@router.post("/pagos/{reserva_id}/exceso/recibido", response_model=schemas.ReservaSalida)
def marcar_exceso_recibido(reserva_id: int, datos: schemas.PagoRecibidoEntrada,
                           usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    """El arrendador registra que cobró fuera de la app el cargo por salida tardía (US-19)."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.cochera.arrendador_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no es de una de tus cocheras.")
    cargo = reserva.cargo_adicional
    if cargo is None or cargo.estado != "pendiente":
        raise HTTPException(status.HTTP_409_CONFLICT, "No hay un cargo adicional pendiente de pago.")
    cargo.estado, cargo.medio, cargo.cobrado_en, cargo.registrado_por = "pagado", datos.medio, _ahora(), usuario.id
    auditoria.registrar(db, usuario.id, "cargo_exceso_recibido", "reserva", reserva.id,
                        monto=float(cargo.monto), medio=datos.medio, arrendatario_id=reserva.arrendatario_id)
    _avisar(db, reserva.arrendatario_id, "pago", "Cargo adicional pagado",
            f"El dueño registró tu pago de {textos.soles(cargo.monto)} por el tiempo adicional "
            f"en «{reserva.cochera.titulo}».", reserva.id, "exceso_pagado")
    db.commit()
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


@router.patch("/reservas/{reserva_id}/medio-pago", response_model=schemas.ReservaSalida)
def cambiar_medio_pago(reserva_id: int, datos: schemas.MedioPagoEntrada,
                       usuario: Usuario = Depends(solo_arrendatario), db: Session = Depends(get_db)):
    """US-31: tras un pago rechazado, el arrendatario elige otra tarjeta y la solicitud sigue en pie."""
    reserva = _reserva_o_404(db, reserva_id)
    if reserva.arrendatario_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta solicitud no es tuya.")
    if reserva.estado != "solicitada":
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se cambia el medio de pago de una solicitud pendiente.")
    metodo = None
    if datos.medio_pago == "tarjeta":
        metodo = db.scalar(select(MetodoPago).where(
            MetodoPago.id == datos.metodo_pago_id, MetodoPago.usuario_id == usuario.id))
        if metodo is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Elige una de tus tarjetas registradas.")
    reserva.medio_pago = datos.medio_pago
    reserva.metodo_pago_id = metodo.id if metodo else None
    auditoria.registrar(db, usuario.id, "medio_pago_cambiado", "reserva", reserva.id,
                        medio_pago=datos.medio_pago, metodo_pago_id=reserva.metodo_pago_id)
    _avisar(db, reserva.cochera.arrendador_id, "reserva", "Medio de pago actualizado",
            f"{usuario.nombre} cambió el medio de pago de su solicitud en «{reserva.cochera.titulo}». "
            "Ya puedes aceptarla de nuevo.", reserva.id)
    db.commit()
    despachar(db)
    return _salida(_reserva_o_404(db, reserva_id), usuario)


def avisar_tiempo_excedido(db: Session, ahora: Optional[datetime] = None) -> int:
    """Detecta las reservas en curso que ya pasaron su hora de salida y avisa a ambas partes (US-19).

    La referencia «reserva:ID:exceso» hace que cada persona reciba un solo aviso por reserva,
    aunque la revisión se repita cada minuto. Devuelve cuántas reservas excedidas encontró.
    """
    ahora = ahora or _ahora()
    excedidas = db.scalars(select(Reserva).where(Reserva.estado == "en_curso", Reserva.fin < ahora)
                           .options(*_CARGA)).all()
    for r in excedidas:
        _avisar(db, r.arrendatario_id, "reserva", "Tiempo excedido",
                textos.tiempo_excedido_arrendatario(r.cochera.titulo, r.fin), r.id, "exceso")
        _avisar(db, r.cochera.arrendador_id, "reserva", "Salida pendiente",
                textos.tiempo_excedido_arrendador(r.arrendatario.nombre, r.cochera.titulo, r.fin), r.id, "exceso")
    if excedidas:
        db.commit()
        despachar(db)
    return len(excedidas)


# -------------------------------------------------------------- lectura
@router.get("/reservas/{reserva_id}", response_model=schemas.ReservaSalida)
def detalle_reserva(reserva_id: int, usuario: Usuario = Depends(usuario_actual),
                    db: Session = Depends(get_db)):
    reserva = _reserva_o_404(db, reserva_id)
    if not _es_parte(reserva, usuario):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta reserva no te corresponde.")
    return _salida(reserva, usuario)


@router.get("/pagos/arrendador", response_model=schemas.ResumenPagos)
def pagos_arrendador(desde: Optional[date] = Query(None, description="Desde esta fecha (inclusive)"),
                     hasta: Optional[date] = Query(None, description="Hasta esta fecha (inclusive)"),
                     usuario: Usuario = Depends(solo_arrendador), db: Session = Depends(get_db)):
    """Estado de pagos de las reservas de sus cocheras (US-30), filtrable por la fecha de la reserva."""
    if desde and hasta and desde > hasta:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "La fecha inicial no puede ser posterior a la final.")
    consulta = (select(Reserva).join(Cochera, Cochera.id == Reserva.cochera_id)
                .where(Cochera.arrendador_id == usuario.id, Reserva.pago.has()))
    if desde:   # las fechas se interpretan en la hora de Lima
        consulta = consulta.where(Reserva.inicio >= datetime.combine(desde, time.min, tzinfo=config.ZONA))
    if hasta:
        consulta = consulta.where(
            Reserva.inicio < datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=config.ZONA))
    reservas = db.scalars(consulta.options(*_CARGA).order_by(Reserva.inicio.desc())).all()
    filas, pagado, pendiente, reembolsado = [], 0.0, 0.0, 0.0
    for r in reservas:
        p = r.pago
        monto = float(p.monto)
        if p.estado == "pagado":
            pagado += monto
        elif p.estado == "pendiente":
            pendiente += monto
        elif p.estado in ("reembolsado", "por_devolver"):
            reembolsado += monto if p.estado == "reembolsado" else 0
        ca = r.cargo_adicional
        if ca:   # el cargo por salida tardía también es dinero del arrendador
            if ca.estado == "pagado":
                pagado += float(ca.monto)
            else:
                pendiente += float(ca.monto)
        filas.append(schemas.PagoArrendador(
            reserva_id=r.id, cochera_id=r.cochera_id, cochera_titulo=r.cochera.titulo,
            arrendatario_nombre=r.arrendatario.nombre, inicio=r.inicio, fin=r.fin,
            estado_reserva=r.estado, monto=monto, estado=p.estado, medio=p.medio,
            pagado_en=p.pagado_en, reembolsado_en=p.reembolsado_en,
            comprobante_id=p.comprobante.id if p.comprobante else None,
            comprobante_numero=p.comprobante.numero if p.comprobante else None,
            exceso_monto=float(ca.monto) if ca else None, exceso_estado=ca.estado if ca else None,
        ))
    return schemas.ResumenPagos(pagos=filas, total_pagado=round(pagado, 2),
                                total_pendiente=round(pendiente, 2), total_reembolsado=round(reembolsado, 2))


# ----------------------------------------------------------------- auditoría
@router.get("/auditoria", response_model=List[schemas.AuditoriaSalida])
def ver_auditoria(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Registro de actividad: el administrador ve todo; cada usuario, lo que le concierne (requisito 57)."""
    from ..models import LogAuditoria

    consulta = select(LogAuditoria)
    if usuario.rol != "administrador":
        # El filtro va en la consulta: si se filtrara después de traer los últimos N registros
        # de todo el sistema, cada persona dejaría de ver su historial al crecer la actividad.
        propio = str(usuario.id)
        consulta = consulta.where(or_(
            LogAuditoria.usuario_id == usuario.id,
            LogAuditoria.detalle["arrendador_id"].astext == propio,
            LogAuditoria.detalle["arrendatario_id"].astext == propio,
        ))
    consulta = consulta.order_by(LogAuditoria.creado_en.desc(), LogAuditoria.id.desc()).limit(100)
    registros = db.scalars(consulta.options(selectinload(LogAuditoria.usuario))).all()
    return [schemas.AuditoriaSalida(
        id=r.id, accion=r.accion, entidad=r.entidad, entidad_id=r.entidad_id,
        usuario_nombre=r.usuario.nombre if r.usuario else None, detalle=r.detalle or {}, creado_en=r.creado_en,
    ) for r in registros]
