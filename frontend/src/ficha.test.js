// Pruebas de la lógica de la ficha de cochera (RF-16). Se ejecutan con: npm test
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  anteriorFoto, filasDePrecio, horarioSemanal, miembroDesde, resumenHorario, siguienteFoto, vehiculosAdmitidos,
} from './ficha.js'

test('la galería avanza y retrocede de forma circular', () => {
  assert.equal(siguienteFoto(2, 3), 0)
  assert.equal(siguienteFoto(0, 3), 1)
  assert.equal(anteriorFoto(0, 3), 2)
  assert.equal(anteriorFoto(2, 3), 1)
})

test('la galería sin fotos no produce índices inválidos', () => {
  assert.equal(siguienteFoto(0, 0), 0)
  assert.equal(anteriorFoto(0, 0), 0)
})

test('en una cochera de camioneta caben todos; en una de moto, solo motos', () => {
  assert.deepEqual(vehiculosAdmitidos('camioneta'), ['moto', 'auto', 'camioneta'])
  assert.deepEqual(vehiculosAdmitidos('auto'), ['moto', 'auto'])
  assert.deepEqual(vehiculosAdmitidos('moto'), ['moto'])
  assert.deepEqual(vehiculosAdmitidos('otro'), [])
})

test('el horario semanal muestra siempre los siete días y une tramos contiguos', () => {
  const semana = horarioSemanal([
    { dia_semana: 0, hora_inicio: '08:00:00', hora_fin: '12:00:00' },
    { dia_semana: 0, hora_inicio: '12:00:00', hora_fin: '18:00:00' },
    { dia_semana: 2, hora_inicio: '09:00:00', hora_fin: '23:59:00' },
  ])
  assert.equal(semana.length, 7)
  assert.deepEqual(semana[0].tramos, ['08:00 – 18:00'])
  assert.equal(semana[1].disponible, false)
  assert.deepEqual(semana[2].tramos, ['09:00 – 24:00'])
  assert.equal(semana[6].nombre, 'Domingo')
})

test('el resumen de horario describe cuántos días y qué horas', () => {
  const lunesAViernes = [0, 1, 2, 3, 4].map((d) => ({ dia_semana: d, hora_inicio: '08:00:00', hora_fin: '22:00:00' }))
  assert.equal(resumenHorario(lunesAViernes), '5 días por semana · 08:00 – 22:00')
  assert.equal(resumenHorario([]), 'Sin horarios publicados')
})

test('las filas de precio incluyen las franjas y el resto del día', () => {
  const filas = filasDePrecio('6.00', [{ hora_inicio: '18:00:00', hora_fin: '22:00:00', precio_hora: '9.00' }])
  assert.equal(filas.length, 2)
  assert.equal(filas[0].etiqueta, '18:00 a 22:00')
  assert.equal(filas[0].precio, 9)
  assert.deepEqual([filas[1].etiqueta, filas[1].precio], ['Resto del día', 6])
  assert.equal(filasDePrecio(6, [])[0].etiqueta, 'Cualquier hora')
})

test('la antigüedad del arrendador se muestra en español y en hora de Lima', () => {
  assert.match(miembroDesde('2026-03-15T12:00:00Z'), /^Miembro desde marzo de 2026$/)
  assert.equal(miembroDesde(null), '')
})
