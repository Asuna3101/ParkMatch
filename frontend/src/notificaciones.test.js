// Pruebas de las notificaciones y del helper de push (RF-18 a RF-20). Se ejecutan con: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  aplicarEvento, bandejaVacia, debeAvisarEnNavegador, grupoDe, marcarLeidaLocal, marcarTodasLocal, textoContador,
  tiempoRelativo, unirPagina,
} from './notificaciones.js'
import { estadoPush, urlBase64ToUint8Array } from './push.js'

const n = (id, extra = {}) => ({ id, tipo: 'mensaje', titulo: `t${id}`, texto: 'x', enlace: '/chat/1', leida: false, creado_en: '2030-01-10T17:00:00Z', ...extra })
const con = (...notificaciones) => ({ sin_leer: notificaciones.filter((x) => !x.leida).length, hay_mas: false, notificaciones })

test('una notificación nueva sube el contador y va primero', () => {
  const b = aplicarEvento(con(n(1, { tipo: 'reserva', enlace: '/reservas' })), { tipo: 'notificacion', notificacion: n(2) })
  assert.equal(b.sin_leer, 2)
  assert.deepEqual(b.notificaciones.map((x) => x.id), [2, 1])
})

test('la misma notificación recibida dos veces no se duplica ni se cuenta dos veces', () => {
  const evento = { tipo: 'notificacion', notificacion: n(5) }
  const b = aplicarEvento(aplicarEvento(bandejaVacia, evento), evento)
  assert.equal(b.notificaciones.length, 1)
  assert.equal(b.sin_leer, 1)
})

test('una notificación de chat que se actualiza se reemplaza y sube sin sumar al contador', () => {
  const inicial = con(n(1, { titulo: 'Mensaje de Luis' }), n(2, { tipo: 'reserva', enlace: '/reservas' }))
  const b = aplicarEvento(inicial, { tipo: 'notificacion', notificacion: n(2, { titulo: '3 mensajes nuevos' }) })
  assert.equal(b.sin_leer, 2)
  assert.deepEqual(b.notificaciones.map((x) => [x.id, x.titulo]), [[2, '3 mensajes nuevos'], [1, 'Mensaje de Luis']])
})

test('si una notificación ya leída se actualiza, vuelve a contar como pendiente', () => {
  const b = aplicarEvento(con(n(1, { leida: true })), { tipo: 'notificacion', notificacion: n(1) })
  assert.equal(b.sin_leer, 1)
})

test('marcar una como leída baja el contador una sola vez', () => {
  const inicial = con(n(1), n(2))
  const b = marcarLeidaLocal(inicial, 1)
  assert.equal(b.sin_leer, 1)
  assert.equal(marcarLeidaLocal(b, 1).sin_leer, 1)
  assert.equal(b.notificaciones.find((x) => x.id === 1).leida, true)
})

test('marcar todas como leídas deja el contador en cero', () => {
  const b = marcarTodasLocal(con(n(1), n(2), n(3)))
  assert.equal(b.sin_leer, 0)
  assert.ok(b.notificaciones.every((x) => x.leida))
  assert.equal(aplicarEvento(con(n(1)), { tipo: 'notificaciones_leidas', todas: true }).sin_leer, 0)
})

test('leer un chat en otra pestaña marca sus notificaciones por enlace', () => {
  const inicial = con(n(1, { enlace: '/chat/7' }), n(2, { enlace: '/chat/8' }))
  const b = aplicarEvento(inicial, { tipo: 'notificaciones_leidas', enlace: '/chat/7' })
  assert.equal(b.sin_leer, 1)
  assert.deepEqual(b.notificaciones.map((x) => x.leida), [true, false])
})

test('el contador nunca es negativo', () => {
  const b = aplicarEvento({ sin_leer: 0, hay_mas: false, notificaciones: [n(1)] }, { tipo: 'notificaciones_leidas', ids: [1] })
  assert.equal(b.sin_leer, 0)
})

test('los eventos ajenos no cambian la bandeja', () => {
  const b = con(n(1))
  assert.equal(aplicarEvento(b, { tipo: 'mensaje' }), b)
})

test('cargar más agrega las antiguas sin repetir', () => {
  const b = unirPagina(con(n(5), n(4)), { sin_leer: 3, hay_mas: true, notificaciones: [n(4), n(3), n(2)] })
  assert.deepEqual(b.notificaciones.map((x) => x.id), [5, 4, 3, 2])
  assert.equal(b.hay_mas, true)
  assert.equal(b.sin_leer, 3)
})

test('el texto del contador se acorta y los tipos se agrupan', () => {
  assert.equal(textoContador(7), '7')
  assert.equal(textoContador(100), '99+')
  assert.equal(textoContador(-2), '0')
  assert.deepEqual(['mensaje', 'solicitud', 'reserva', 'pago', 'calificacion'].map(grupoDe), ['mensajes', 'reservas', 'reservas', 'reservas', 'otras'])
})

test('el tiempo relativo se lee en español', () => {
  const ahora = new Date('2030-01-10T17:00:00Z')
  assert.equal(tiempoRelativo('2030-01-10T16:59:40Z', ahora), 'Ahora')
  assert.equal(tiempoRelativo('2030-01-10T16:45:00Z', ahora), 'hace 15 min')
  assert.equal(tiempoRelativo('2030-01-10T14:00:00Z', ahora), 'hace 3 h')
  assert.equal(tiempoRelativo('2030-01-09T15:00:00Z', ahora), 'Ayer')
  assert.match(tiempoRelativo('2030-01-02T15:00:00Z', ahora), /^2 ene\.?$/)
})

test('el aviso local del navegador solo sale con permiso, pestaña oculta y sin push real', () => {
  assert.equal(debeAvisarEnNavegador({ permiso: 'granted', pestanaVisible: false, pushActivo: false }), true)
  assert.equal(debeAvisarEnNavegador({ permiso: 'granted', pestanaVisible: true, pushActivo: false }), false)
  assert.equal(debeAvisarEnNavegador({ permiso: 'granted', pestanaVisible: false, pushActivo: true }), false)
  assert.equal(debeAvisarEnNavegador({ permiso: 'denied', pestanaVisible: false, pushActivo: false }), false)
  assert.equal(debeAvisarEnNavegador({ permiso: 'default', pestanaVisible: false, pushActivo: false }), false)
})

test('la clave VAPID se convierte a bytes', () => {
  const bytes = urlBase64ToUint8Array('AQID-_8')   // 01 02 03 fb ff
  assert.deepEqual([...bytes], [1, 2, 3, 251, 255])
})

test('el estado del push explica cada situación y distingue el push real de las alertas internas', () => {
  const base = { soportado: true, permiso: 'default', suscrito: false, servidor: true }
  assert.equal(estadoPush({ ...base, soportado: false }).codigo, 'no_soportado')
  assert.equal(estadoPush({ ...base, permiso: 'denied' }).codigo, 'bloqueado')
  assert.equal(estadoPush({ ...base, servidor: false }).codigo, 'servidor_sin_push')
  assert.equal(estadoPush(base).codigo, 'por_pedir')
  assert.equal(estadoPush(base).puedeActivar, true)
  assert.equal(estadoPush({ ...base, permiso: 'granted' }).codigo, 'inactivo')
  const activo = estadoPush({ ...base, permiso: 'granted', suscrito: true })
  assert.equal(activo.codigo, 'activo')
  assert.equal(activo.puedeDesactivar, true)
  assert.match(estadoPush({ ...base, permiso: 'denied' }).texto, /dentro de ParkMatch/)
})
