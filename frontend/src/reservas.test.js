// Pruebas del flujo de reserva y de la tarifa (RF-21, RF-23). Se ejecutan con: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  aMinutos, ahoraLima, dentroDeHorario, desglosarCosto, diaSemana, grupoDe, GRUPOS_ARRENDATARIO,
  minutosEntre, motivoVehiculo, resumenDuracion, validarSolicitud,
} from './reservas.js'

const AHORA = { fecha: '2030-01-07', hora: '09:00' }            // lunes 7 de enero de 2030
const lunAViern = [0, 1, 2, 3, 4].map((d) => ({ dia_semana: d, hora_inicio: '08:00:00', hora_fin: '22:00:00' }))
const cochera = { tipo_vehiculo: 'auto', largo_m: '5.00', ancho_m: '2.50', disponibilidad: lunAViern }
const pedido = (cambios = {}) => ({ fecha: '2030-01-08', hora: '10:00', horaFin: '12:00', cochera, ahora: AHORA, ...cambios })

test('las horas se convierten a minutos y el final del día vale 24 h', () => {
  assert.equal(aMinutos('10:30'), 630)
  assert.equal(aMinutos('23:59'), 1440)
  assert.equal(aMinutos('24:00'), 1440)
  assert.equal(minutosEntre('10:00', '12:30'), 150)
})

test('el día de la semana empieza en lunes como el servidor', () => {
  assert.equal(diaSemana('2030-01-07'), 0)
  assert.equal(diaSemana('2030-01-13'), 6)
})

test('ahoraLima devuelve la fecha y hora de Lima, no las del navegador', () => {
  assert.deepEqual(ahoraLima(new Date('2030-01-08T03:30:00Z')), { fecha: '2030-01-07', hora: '22:30' })
  assert.deepEqual(ahoraLima(new Date('2030-01-08T05:00:00Z')), { fecha: '2030-01-08', hora: '00:00' })
})

test('una solicitud correcta no tiene errores', () => {
  assert.deepEqual(validarSolicitud(pedido()), [])
})

test('falta algún dato del horario', () => {
  assert.deepEqual(validarSolicitud(pedido({ horaFin: '' })), ['Elige el día, la hora de llegada y la de salida.'])
})

test('no se permiten fechas ni horas pasadas', () => {
  assert.ok(validarSolicitud(pedido({ fecha: '2030-01-06' })).includes('El horario elegido ya pasó.'))
  assert.ok(validarSolicitud(pedido({ fecha: '2030-01-07', hora: '08:00', horaFin: '10:00' })).includes('El horario elegido ya pasó.'))
  assert.deepEqual(validarSolicitud(pedido({ fecha: '2030-01-07', hora: '09:00', horaFin: '10:00' })), [])
})

test('la salida debe ser posterior a la llegada', () => {
  assert.ok(validarSolicitud(pedido({ hora: '12:00', horaFin: '12:00' })).includes('La hora de salida debe ser posterior a la de llegada.'))
  assert.ok(validarSolicitud(pedido({ hora: '12:00', horaFin: '10:00' })).includes('La hora de salida debe ser posterior a la de llegada.'))
})

test('la reserva mínima es de 30 minutos', () => {
  assert.ok(validarSolicitud(pedido({ horaFin: '10:00', hora: '09:45' })).some((e) => e.includes('mínima')))
  assert.deepEqual(validarSolicitud(pedido({ hora: '10:00', horaFin: '10:30' })), [])
})

test('no se reserva fuera del horario de la cochera', () => {
  assert.ok(validarSolicitud(pedido({ fecha: '2030-01-12' })).includes('La cochera no está disponible en ese horario.')) // sábado
  assert.ok(validarSolicitud(pedido({ hora: '21:00', horaFin: '23:00' })).includes('La cochera no está disponible en ese horario.'))
  assert.equal(dentroDeHorario(lunAViern, '2030-01-08', '08:00', '22:00'), true)
})

test('no se reserva con más de 14 días de anticipación', () => {
  assert.ok(validarSolicitud(pedido({ fecha: '2030-01-22' })).some((e) => e.includes('14 días')))
  assert.ok(!validarSolicitud(pedido({ fecha: '2030-01-21' })).some((e) => e.includes('14 días')))
})

test('el vehículo debe caber en la cochera por tipo y por medidas', () => {
  assert.equal(motivoVehiculo(cochera, { tipo: 'auto' }), null)
  assert.equal(motivoVehiculo(cochera, { tipo: 'moto' }), null)
  assert.match(motivoVehiculo(cochera, { tipo: 'camioneta' }), /no cabe/)
  assert.match(motivoVehiculo(cochera, { tipo: 'auto', largo_m: 5.4, ancho_m: 1.8 }), /largo/)
  assert.match(motivoVehiculo(cochera, { tipo: 'auto', largo_m: 4.5, ancho_m: 2.6 }), /ancho/)
  assert.equal(motivoVehiculo(cochera, { tipo: 'auto', largo_m: 5, ancho_m: 2.5 }), null)
  assert.ok(validarSolicitud(pedido({ vehiculo: { tipo: 'camioneta' } })).some((e) => e.includes('no cabe')))
})

test('ejemplo de la especificación: S/ 6.00 por 2 h 30 min cuesta S/ 15.00', () => {
  const r = desglosarCosto('10:00', '12:30', 6, [])
  assert.equal(r.total, 15)
  assert.equal(r.minutos, 150)
  assert.deepEqual(r.lineas, [{ desde: '10:00', hasta: '12:30', minutos: 150, precioHora: 6, subtotal: 15 }])
})

test('el desglose separa las franjas con tarifa distinta', () => {
  const tarifas = [{ hora_inicio: '18:00:00', hora_fin: '22:00:00', precio_hora: '9.00' }]
  const r = desglosarCosto('17:00', '19:30', '6.00', tarifas)
  assert.equal(r.total, 19.5)
  assert.deepEqual(r.lineas.map((l) => [l.desde, l.hasta, l.minutos, l.precioHora, l.subtotal]), [
    ['17:00', '18:00', 60, 6, 6], ['18:00', '19:30', 90, 9, 13.5]])
})

test('el redondeo es al centavo y la mitad sube', () => {
  assert.equal(desglosarCosto('10:00', '10:40', 7, []).total, 4.67)
  assert.equal(desglosarCosto('10:00', '10:30', 0.15, []).total, 0.08)
})

test('el horario invertido no tiene costo y el cambio de horario actualiza el importe', () => {
  assert.deepEqual(desglosarCosto('12:00', '10:00', 6, []), { lineas: [], total: 0, minutos: 0 })
  assert.equal(desglosarCosto('10:00', '11:00', 6, []).total, 6)
  assert.equal(desglosarCosto('10:00', '13:00', 6, []).total, 18)
})

test('el final del día se muestra como 24:00', () => {
  assert.equal(desglosarCosto('22:00', '23:59', 6, []).lineas[0].hasta, '24:00')
  assert.equal(desglosarCosto('22:00', '24:00', 6, []).total, 12)
})

test('el resumen de duración se lee en español', () => {
  assert.equal(resumenDuracion('10:00', '12:30'), '2 h 30 min · 10:00 a 12:30')
})

test('las solicitudes se agrupan en activas e historial', () => {
  assert.equal(grupoDe(GRUPOS_ARRENDATARIO, 'solicitada'), 'activas')
  assert.equal(grupoDe(GRUPOS_ARRENDATARIO, 'en_curso'), 'activas')
  assert.equal(grupoDe(GRUPOS_ARRENDATARIO, 'rechazada'), 'historial')
  assert.equal(grupoDe(GRUPOS_ARRENDATARIO, 'finalizada'), 'historial')
})
