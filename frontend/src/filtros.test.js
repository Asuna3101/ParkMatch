// Pruebas de la lógica de filtros. Se ejecutan con:  npm test   (usa el ejecutor de pruebas de Node, sin dependencias)
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  PRECIO_MAX, PRECIO_MIN, SIN_FILTROS, ajustarPrecio, construirParametros, contarFiltros, etiquetasFiltros,
  horasLlegada, horasSalida, leerMedida, mensajeSinResultados, textoCompatibilidad, textoPrecio, validarFiltros,
} from './filtros.js'

// Jueves 26/11/2026, 10:10 en Lima
const AHORA = { fecha: '2026-11-26', minutos: 10 * 60 + 10 }
const con = (cambios) => ({ ...SIN_FILTROS, ...cambios })

// ---------------------------------------------------------------- RF-13
test('el deslizador no deja que el mínimo supere al máximo', () => {
  const f = { precioMin: 5, precioMax: 10 }
  assert.deepEqual(ajustarPrecio(f, 'precioMin', 20), { precioMin: 10, precioMax: 10 })
  assert.deepEqual(ajustarPrecio(f, 'precioMax', 2), { precioMin: 5, precioMax: 5 })
  assert.deepEqual(ajustarPrecio(f, 'precioMin', 7.2), { precioMin: 7, precioMax: 10 }) // paso de 0.5
})

test('el deslizador respeta los límites y nunca deja el máximo en 0', () => {
  assert.equal(ajustarPrecio({ precioMin: 0, precioMax: 10 }, 'precioMax', -5).precioMax, 0.5)
  assert.equal(ajustarPrecio({ precioMin: 0, precioMax: 10 }, 'precioMax', 999).precioMax, PRECIO_MAX)
  assert.equal(ajustarPrecio({ precioMin: 3, precioMax: 10 }, 'precioMin', -1).precioMin, PRECIO_MIN)
  assert.deepEqual(ajustarPrecio({ precioMin: 3, precioMax: 10 }, 'precioMin', 'abc'), { precioMin: 3, precioMax: 10 })
})

test('textos de precio en soles', () => {
  assert.equal(textoPrecio(0, PRECIO_MAX), 'Cualquier precio')
  assert.equal(textoPrecio(5, PRECIO_MAX), 'Desde S/ 5.00')
  assert.equal(textoPrecio(0, 12.5), 'Hasta S/ 12.50')
  assert.equal(textoPrecio(5, 12.5), 'S/ 5.00 – S/ 12.50')
})

test('sin filtros no se envía ningún parámetro', () => {
  assert.deepEqual(construirParametros(SIN_FILTROS, AHORA), {})
})

test('el precio solo se envía en los extremos que se movieron', () => {
  assert.deepEqual(construirParametros(con({ precioMin: 4 }), AHORA), { precio_min: 4 })
  assert.deepEqual(construirParametros(con({ precioMax: 10 }), AHORA), { precio_max: 10 })
  assert.deepEqual(construirParametros(con({ precioMin: 4, precioMax: 10 }), AHORA), { precio_min: 4, precio_max: 10 })
})

test('un rango de precio invertido se detecta y no se envía', () => {
  const f = con({ precioMin: 12, precioMax: 5 })
  assert.match(validarFiltros(f, AHORA).precio, /mínimo no puede ser mayor/)
  assert.deepEqual(construirParametros(f, AHORA), {})
})

test('el precio se combina con los demás filtros', () => {
  const f = con({ precioMin: 3, precioMax: 9, tipo_vehiculo: 'auto', techada: 'true', largo: '4,5' })
  assert.deepEqual(construirParametros(f, AHORA),
    { precio_min: 3, precio_max: 9, tipo_vehiculo: 'auto', techada: 'true', largo_m: 4.5 })
})

// ---------------------------------------------------------------- RF-14
test('el horario se envía en hora de Lima solo si está completo y es válido', () => {
  const f = con({ fecha: '2026-11-27', hora: '10:00', horaFin: '12:30' })
  assert.deepEqual(construirParametros(f, AHORA), { inicio: '2026-11-27T10:00:00-05:00', fin: '2026-11-27T12:30:00-05:00' })
  const aMedias = con({ fecha: '2026-11-27', hora: '10:00' })
  assert.deepEqual(construirParametros(aMedias, AHORA), {})
  assert.match(validarFiltros(aMedias, AHORA).aviso, /Elige el día/)
})

test('valida los horarios con mensajes claros', () => {
  const v = (c) => validarFiltros(con({ fecha: '2026-11-27', hora: '10:00', horaFin: '12:00', ...c }), AHORA).horario
  assert.equal(v({}), '')
  assert.match(v({ fecha: '2026-11-25' }), /día elegido ya pasó/)
  assert.match(v({ fecha: '2026-12-20' }), /hasta 14 días/)
  assert.match(v({ horaFin: '10:00' }), /posterior a la llegada/)
  assert.match(v({ horaFin: '09:00' }), /posterior a la llegada/)
  assert.match(v({ hora: '10:00', horaFin: '10:15' }), /mínima es de 30 minutos/)
  assert.match(v({ fecha: '2026-11-26', hora: '10:00', horaFin: '12:00' }), /llegada ya pasó/)
  assert.equal(v({ fecha: '2026-11-26', hora: '10:30', horaFin: '12:00' }), '')
})

test('hoy solo se ofrecen horas de llegada futuras y la salida es posterior a la llegada', () => {
  const hoy = horasLlegada('2026-11-26', AHORA)
  assert.equal(hoy[0], '10:30')
  assert.equal(horasLlegada('2026-11-27', AHORA)[0], '00:00')
  const salidas = horasSalida('10:00')
  assert.equal(salidas[0], '10:30')
  assert.equal(salidas.at(-1), '23:59')
  assert.deepEqual(horasSalida(''), [])
})

// ---------------------------------------------------------------- RF-15
test('lee medidas con punto o coma', () => {
  assert.equal(leerMedida('4,5'), 4.5)
  assert.equal(leerMedida(' 2.25 '), 2.25)
  assert.equal(leerMedida(''), null)
  assert.ok(Number.isNaN(leerMedida('abc')))
  assert.ok(Number.isNaN(leerMedida('-3')))
})

test('valida largo y ancho del vehículo', () => {
  const e = (c) => validarFiltros(con(c), AHORA)
  assert.equal(e({ largo: '4.5', ancho: '1.9' }).largo, '')
  assert.match(e({ largo: '0' }).largo, /mayor que 0/)
  assert.match(e({ largo: '21' }).largo, /máximo es 20 m/)
  assert.match(e({ ancho: '11' }).ancho, /máximo es 10 m/)
  assert.match(e({ ancho: 'x' }).ancho, /en metros/)
  // una medida inválida no se envía, la válida sí
  assert.deepEqual(construirParametros(con({ largo: '4.5', ancho: '99' }), AHORA), { largo_m: 4.5 })
})

test('textos de compatibilidad según el vehículo', () => {
  assert.match(textoCompatibilidad('moto'), /moto, auto y camioneta/)
  assert.match(textoCompatibilidad('auto'), /auto y camioneta/)
  assert.match(textoCompatibilidad('camioneta'), /solo|camioneta\.$/)
})

// ------------------------------------------------------------ resumen
test('cuenta y describe los filtros activos', () => {
  assert.equal(contarFiltros(SIN_FILTROS), 0)
  const f = con({ precioMin: 3, tipo_vehiculo: 'auto', largo: '4.5', ancho: '1.8', techada: 'false' })
  assert.equal(contarFiltros(f), 4)
  const claves = etiquetasFiltros(f).map((x) => x.clave)
  assert.deepEqual(claves, ['precio', 'tipo', 'medidas', 'techo'])
  // quitar una etiqueta restablece solo ese grupo
  const quitarPrecio = etiquetasFiltros(f)[0].quitar
  assert.equal(contarFiltros({ ...f, ...quitarPrecio }), 3)
})

test('mensajes cuando no hay cocheras', () => {
  assert.match(mensajeSinResultados(SIN_FILTROS, AHORA), /en esta zona/)
  assert.match(mensajeSinResultados(con({ precioMax: 2 }), AHORA), /cumple todos tus filtros/)
  assert.match(mensajeSinResultados(con({ largo: '6' }), AHORA), /espacio suficiente/)
  const h = con({ fecha: '2026-11-27', hora: '10:00', horaFin: '12:00' })
  assert.match(mensajeSinResultados(h, AHORA), /No hay cocheras libres .* de 10:00 a 12:00/)
})
