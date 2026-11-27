// Pruebas de la lógica del chat (RF-17). Se ejecutan con: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  agruparPorDia, caracteresRestantes, conservarPendientes, esperaReintento, estadoMensaje, etiquetaDia,
  fusionarMensaje, hayRecibidosSinLeer, marcarFallido, marcarLeidosPor, marcarReintento, mensajePendiente,
  nuevoClienteId, quitarMensaje, textoValido,
} from './chat.js'

const msg = (id, emisor, iso, extra = {}) => ({ id, emisor_id: emisor, texto: `m${id}`, enviado_en: iso, leido: false, ...extra })
const AHORA = new Date('2030-01-10T17:00:00Z')   // 12:00 en Lima

test('valida los mensajes: no vacíos y de hasta 1000 caracteres', () => {
  assert.equal(textoValido('Hola'), true)
  assert.equal(textoValido('   '), false)
  assert.equal(textoValido(''), false)
  assert.equal(textoValido('x'.repeat(1000)), true)
  assert.equal(textoValido('x'.repeat(1001)), false)
  assert.equal(caracteresRestantes('hola'), 996)
})

test('la espera de reconexión crece y tiene tope', () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5, 9].map(esperaReintento), [1000, 2000, 4000, 8000, 15000, 15000, 15000])
})

test('los identificadores del cliente son distintos y válidos para el servidor', () => {
  const a = nuevoClienteId()
  assert.notEqual(a, nuevoClienteId())
  assert.match(a, /^[A-Za-z0-9_-]{1,40}$/)
})

test('agrupa por día de Lima y etiqueta Hoy y Ayer', () => {
  const grupos = agruparPorDia([
    msg(1, 1, '2030-01-08T15:00:00Z'),
    msg(2, 2, '2030-01-09T15:00:00Z'),
    msg(3, 1, '2030-01-10T14:00:00Z'),
    msg(4, 2, '2030-01-10T16:00:00Z'),
  ], AHORA)
  assert.deepEqual(grupos.map((g) => [g.etiqueta, g.mensajes.length]), [['Martes, 8 de enero', 1], ['Ayer', 1], ['Hoy', 2]])
})

test('un mensaje enviado de noche cae en el día de Lima, no en el de UTC', () => {
  // 02:30 UTC del día 10 son las 21:30 del día 9 en Lima
  assert.equal(etiquetaDia('2030-01-10T02:30:00Z', AHORA), 'Ayer')
})

test('el mensaje provisional se reemplaza por el del servidor sin duplicarse', () => {
  const cid = 'c-abc'
  const provisional = mensajePendiente(cid, 1, 'Hola', AHORA)
  assert.equal(estadoMensaje(provisional), 'pendiente')
  const lista = fusionarMensaje([provisional], msg(10, 1, '2030-01-10T17:00:01Z'), cid)
  assert.equal(lista.length, 1)
  assert.equal(lista[0].id, 10)
  assert.equal(estadoMensaje(lista[0]), 'enviado')
})

test('un mensaje que ya está por id no se agrega otra vez', () => {
  const base = [msg(5, 2, '2030-01-10T17:00:00Z')]
  assert.equal(fusionarMensaje(base, msg(5, 2, '2030-01-10T17:00:00Z')).length, 1)
  assert.equal(fusionarMensaje(base, msg(6, 2, '2030-01-10T17:01:00Z')).length, 2)
})

test('un mensaje fallido se puede reintentar o descartar', () => {
  const lista = [mensajePendiente('c1', 1, 'a', AHORA), mensajePendiente('c2', 1, 'b', AHORA)]
  const fallida = marcarFallido(lista, 'c1')
  assert.deepEqual(fallida.map(estadoMensaje), ['fallido', 'pendiente'])
  assert.equal(estadoMensaje(marcarReintento(fallida, 'c1')[0]), 'pendiente')
  assert.equal(quitarMensaje(fallida, 'c1').length, 1)
})

test('al recargar el historial se conservan los mensajes aún no confirmados', () => {
  const historial = [msg(1, 2, '2030-01-10T16:00:00Z')]
  const actuales = [msg(1, 2, '2030-01-10T16:00:00Z'), mensajePendiente('c1', 1, 'sin enviar', AHORA)]
  const unidos = conservarPendientes(historial, actuales)
  assert.deepEqual(unidos.map((m) => m.id), [1, 'local-c1'])
})

test('cuando el otro lee, solo lo que él recibió pasa a leído', () => {
  const lista = [msg(1, 1, 'x'), msg(2, 2, 'x'), mensajePendiente('c', 1, 'p', AHORA)]
  const nueva = marcarLeidosPor(lista, 2)      // leyó el usuario 2: se marcan los del usuario 1
  assert.deepEqual(nueva.map((m) => m.leido), [true, false, false])
  assert.equal(estadoMensaje(nueva[0]), 'leido')
})

test('detecta si hay mensajes recibidos sin leer', () => {
  assert.equal(hayRecibidosSinLeer([msg(1, 2, 'x')], 1), true)
  assert.equal(hayRecibidosSinLeer([msg(1, 1, 'x')], 1), false)
  assert.equal(hayRecibidosSinLeer([msg(1, 2, 'x', { leido: true })], 1), false)
})
