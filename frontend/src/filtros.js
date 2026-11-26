// Lógica pura de los filtros de búsqueda (RF-13, RF-14 y RF-15).
// No usa React ni el DOM, para poder probarla con `npm test`.
import { HORAS_FIN, HORAS_INICIO, ZONA, fecha as fechaCorta, hhmm, isoLima, soles, sumarDias } from './utils.js'

// Rango del control deslizante. El extremo superior significa "sin tope".
export const PRECIO_MIN = 0
export const PRECIO_MAX = 30
export const PRECIO_PASO = 0.5

// Mismos topes que al publicar una cochera (largo ≤ 20 m, ancho ≤ 10 m).
export const LARGO_MAX = 20
export const ANCHO_MAX = 10

export const DURACION_MINIMA = 30 // minutos, igual que en el backend
export const DIAS_ADELANTE = 14

export const SIN_FILTROS = {
  precioMin: PRECIO_MIN, precioMax: PRECIO_MAX,
  tipo_vehiculo: '', largo: '', ancho: '', techada: '',
  fecha: '', hora: '', horaFin: '',
}

// Qué cocheras admite cada vehículo (espejo de ADMITE en el backend, solo para el texto de ayuda).
export const ADMITE = { moto: ['moto', 'auto', 'camioneta'], auto: ['auto', 'camioneta'], camioneta: ['camioneta'] }

export const aMinutos = (h) => {
  const [hh, mm] = String(h).slice(0, 5).split(':').map(Number)
  const total = hh * 60 + mm
  return total >= 23 * 60 + 59 ? 1440 : total
}

const fmtAhora = new Intl.DateTimeFormat('en-CA', {
  timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

/** Fecha (AAAA-MM-DD) y minutos del día en Lima. */
export function ahoraLima(momento = new Date()) {
  const p = Object.fromEntries(fmtAhora.formatToParts(momento).map((x) => [x.type, x.value]))
  return { fecha: `${p.year}-${p.month}-${p.day}`, minutos: Number(p.hour) * 60 + Number(p.minute) }
}

// ------------------------------------------------------------------- precio
const redondear = (n) => Math.round(n / PRECIO_PASO) * PRECIO_PASO

/**
 * Mueve uno de los dos extremos del deslizador sin dejar que se crucen.
 * `cual` es 'precioMin' o 'precioMax'. Devuelve { precioMin, precioMax }.
 */
export function ajustarPrecio({ precioMin, precioMax }, cual, valor) {
  const v = redondear(Math.min(PRECIO_MAX, Math.max(PRECIO_MIN, Number(valor))))
  if (Number.isNaN(v)) return { precioMin, precioMax }
  // El máximo nunca baja de un paso: el backend exige precio_max > 0.
  if (cual === 'precioMin') return { precioMin: Math.min(v, precioMax), precioMax }
  return { precioMin, precioMax: Math.max(v, precioMin, PRECIO_PASO) }
}

export const sinTope = (precioMax) => precioMax >= PRECIO_MAX

export function textoPrecio(min, max) {
  const sinMin = min <= PRECIO_MIN
  if (sinMin && sinTope(max)) return 'Cualquier precio'
  if (sinTope(max)) return `Desde ${soles(min)}`
  if (sinMin) return `Hasta ${soles(max)}`
  return `${soles(min)} – ${soles(max)}`
}

// ------------------------------------------------------------------ medidas
/** "4,5" o "4.5" → 4.5. Vacío → null. Texto inválido → NaN. */
export function leerMedida(texto) {
  const t = String(texto ?? '').trim().replace(',', '.')
  if (t === '') return null
  return /^\d+(\.\d{1,2})?$/.test(t) ? Number(t) : NaN
}

function errorMedida(texto, nombre, tope) {
  const n = leerMedida(texto)
  if (n === null) return ''
  if (Number.isNaN(n)) return `Escribe el ${nombre} en metros, por ejemplo 4.5.`
  if (n <= 0) return `El ${nombre} debe ser mayor que 0.`
  if (n > tope) return `El ${nombre} máximo es ${tope} m.`
  return ''
}

// ------------------------------------------------------------------ horario
export const hayHorario = (f) => Boolean(f.fecha || f.hora || f.horaFin)
export const horarioCompleto = (f) => Boolean(f.fecha && f.hora && f.horaFin)

/** Horas de llegada posibles: si el día es hoy, solo las que todavía no pasaron. */
export function horasLlegada(fecha, ahora = ahoraLima()) {
  return fecha && fecha === ahora.fecha ? HORAS_INICIO.filter((h) => aMinutos(h) > ahora.minutos) : HORAS_INICIO
}

export const horasSalida = (hora) => (hora ? HORAS_FIN.filter((h) => aMinutos(h) > aMinutos(hora)) : [])

/**
 * Valida los filtros. Cada campo es un mensaje de error ('' si está bien).
 * `aviso` no es un error: indica que el horario está a medias y por eso no se aplica.
 */
export function validarFiltros(f, ahora = ahoraLima()) {
  const e = { precio: '', largo: '', ancho: '', horario: '', aviso: '' }
  if (f.precioMin > f.precioMax) e.precio = 'El precio mínimo no puede ser mayor que el máximo.'
  e.largo = errorMedida(f.largo, 'largo', LARGO_MAX)
  e.ancho = errorMedida(f.ancho, 'ancho', ANCHO_MAX)

  if (hayHorario(f) && !horarioCompleto(f)) {
    e.aviso = 'Elige el día, la llegada y la salida para filtrar por horario.'
  } else if (horarioCompleto(f)) {
    if (f.fecha < ahora.fecha) e.horario = 'El día elegido ya pasó.'
    else if (f.fecha > sumarDias(ahora.fecha, DIAS_ADELANTE)) e.horario = `Solo puedes buscar hasta ${DIAS_ADELANTE} días adelante.`
    else if (aMinutos(f.horaFin) <= aMinutos(f.hora)) e.horario = 'La salida debe ser posterior a la llegada.'
    else if (f.fecha === ahora.fecha && aMinutos(f.hora) <= ahora.minutos) e.horario = 'La hora de llegada ya pasó.'
    else if (aMinutos(f.horaFin) - aMinutos(f.hora) < DURACION_MINIMA) e.horario = `La reserva mínima es de ${DURACION_MINIMA} minutos.`
  }
  return e
}

export const primerError = (e) => e.precio || e.horario || e.largo || e.ancho || ''

/** Parámetros para /api/cocheras/buscar. Los grupos inválidos o incompletos no se envían. */
export function construirParametros(f, ahora = ahoraLima()) {
  const e = validarFiltros(f, ahora)
  const p = {}
  if (!e.precio) {
    if (f.precioMin > PRECIO_MIN) p.precio_min = f.precioMin
    if (!sinTope(f.precioMax)) p.precio_max = f.precioMax
  }
  if (f.tipo_vehiculo) p.tipo_vehiculo = f.tipo_vehiculo
  if (f.techada !== '') p.techada = f.techada
  if (leerMedida(f.largo) !== null && !e.largo) p.largo_m = leerMedida(f.largo)
  if (leerMedida(f.ancho) !== null && !e.ancho) p.ancho_m = leerMedida(f.ancho)
  if (horarioCompleto(f) && !e.horario) {
    p.inicio = isoLima(f.fecha, f.hora)
    p.fin = isoLima(f.fecha, f.horaFin)
  }
  return p
}

// ------------------------------------------------------------------ resumen
const hayPrecio = (f) => f.precioMin > PRECIO_MIN || !sinTope(f.precioMax)
const hayMedidas = (f) => f.largo.trim() !== '' || f.ancho.trim() !== ''

/** Cantidad de grupos de filtros activos (precio, vehículo, medidas, techo, horario). */
export const contarFiltros = (f) =>
  [hayPrecio(f), f.tipo_vehiculo, hayMedidas(f), f.techada !== '', hayHorario(f)].filter(Boolean).length

export const hayFiltros = (f) => contarFiltros(f) > 0

const NOMBRE_TIPO = { moto: 'Moto', auto: 'Auto', camioneta: 'Camioneta' }

/** Etiquetas de los filtros activos; `quitar` es lo que hay que cambiar para eliminar cada una. */
export function etiquetasFiltros(f) {
  const t = []
  if (hayPrecio(f)) t.push({ clave: 'precio', texto: textoPrecio(f.precioMin, f.precioMax), quitar: { precioMin: PRECIO_MIN, precioMax: PRECIO_MAX } })
  if (f.tipo_vehiculo) t.push({ clave: 'tipo', texto: NOMBRE_TIPO[f.tipo_vehiculo], quitar: { tipo_vehiculo: '' } })
  if (hayMedidas(f)) {
    const partes = []
    if (f.largo.trim()) partes.push(`largo ${f.largo.trim()} m`)
    if (f.ancho.trim()) partes.push(`ancho ${f.ancho.trim()} m`)
    t.push({ clave: 'medidas', texto: `Vehículo: ${partes.join(' × ')}`, quitar: { largo: '', ancho: '' } })
  }
  if (f.techada !== '') t.push({ clave: 'techo', texto: f.techada === 'true' ? 'Techada' : 'Descubierta', quitar: { techada: '' } })
  if (hayHorario(f)) {
    const texto = horarioCompleto(f)
      ? `${fechaCorta(isoLima(f.fecha, '12:00'))} · ${hhmm(f.hora)} a ${hhmm(f.horaFin)}`
      : 'Horario incompleto'
    t.push({ clave: 'horario', texto, quitar: { fecha: '', hora: '', horaFin: '' } })
  }
  return t
}

/** Texto cuando la búsqueda no devuelve cocheras, según lo que esté filtrado. */
export function mensajeSinResultados(f, ahora = ahoraLima()) {
  const e = validarFiltros(f, ahora)
  if (horarioCompleto(f) && !e.horario) {
    return `No hay cocheras libres el ${fechaCorta(isoLima(f.fecha, '12:00'))} de ${hhmm(f.hora)} a ${hhmm(f.horaFin)}. Prueba otro horario o quita algún filtro.`
  }
  if (hayMedidas(f) && !e.largo && !e.ancho) {
    return 'Ninguna cochera de esta zona tiene espacio suficiente para esas medidas. Prueba con otras medidas o quita algún filtro.'
  }
  if (hayFiltros(f)) return 'Ninguna cochera de esta zona cumple todos tus filtros. Amplía el rango de precio o quita algún filtro.'
  return 'No hay cocheras en esta zona. Aleja el mapa o prueba otra zona.'
}

/** Ayuda bajo el selector de vehículo: en qué cocheras cabe. */
export function textoCompatibilidad(tipo) {
  if (!tipo) return 'Elige tu vehículo para ver solo las cocheras donde cabe.'
  const tipos = ADMITE[tipo].map((x) => NOMBRE_TIPO[x].toLowerCase())
  return `Verás cocheras para ${tipos.join(', ').replace(/, ([^,]*)$/, ' y $1')}.`
}
