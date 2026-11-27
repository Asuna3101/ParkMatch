// Lógica pura de la ficha individual de una cochera (RF-16). No depende de React.
import { DIAS, hhmm } from './utils.js'

/** Qué tipos de vehículo caben en una cochera. Misma regla que ADMITE en el backend:
 *  en una cochera de camioneta cabe un auto; en una de auto cabe una moto. */
const CABE_EN = { moto: ['moto'], auto: ['moto', 'auto'], camioneta: ['moto', 'auto', 'camioneta'] }
export const vehiculosAdmitidos = (tipoCochera) => CABE_EN[tipoCochera] ?? []

/** Avanza o retrocede en la galería de forma circular. */
export const siguienteFoto = (indice, total) => (total ? (indice + 1) % total : 0)
export const anteriorFoto = (indice, total) => (total ? (indice - 1 + total) % total : 0)

const aMinutos = (h) => {
  const [hh, mm] = String(h).slice(0, 5).split(':').map(Number)
  return hh * 60 + mm
}

/** Une tramos contiguos del mismo día: 08–12 y 12–18 pasan a 08–18. */
const unir = (tramos) => {
  const ordenados = [...tramos].sort((a, b) => aMinutos(a.hora_inicio) - aMinutos(b.hora_inicio))
  return ordenados.reduce((acc, t) => {
    const ultimo = acc[acc.length - 1]
    if (ultimo && aMinutos(t.hora_inicio) <= aMinutos(ultimo.hora_fin)) {
      if (aMinutos(t.hora_fin) > aMinutos(ultimo.hora_fin)) ultimo.hora_fin = t.hora_fin
    } else {
      acc.push({ ...t })
    }
    return acc
  }, [])
}

/** Disponibilidad semanal lista para mostrar: siempre los 7 días, de lunes a domingo. */
export const horarioSemanal = (disponibilidad = []) =>
  DIAS.map((nombre, dia) => {
    const tramos = unir(disponibilidad.filter((d) => d.dia_semana === dia))
      .map((t) => `${hhmm(t.hora_inicio)} – ${hhmm(t.hora_fin)}`)
    return { dia, nombre, tramos, disponible: tramos.length > 0 }
  })

/** «Lun a vie · 08:00 – 22:00» cuando varios días comparten el mismo horario. */
export const resumenHorario = (disponibilidad = []) => {
  const semana = horarioSemanal(disponibilidad).filter((d) => d.disponible)
  if (!semana.length) return 'Sin horarios publicados'
  const mismo = semana.every((d) => d.tramos.join() === semana[0].tramos.join())
  if (mismo && semana.length === 7) return `Todos los días · ${semana[0].tramos.join(', ')}`
  if (mismo) return `${semana.length} días por semana · ${semana[0].tramos.join(', ')}`
  return `${semana.length} días por semana`
}

/** Filas de precio: la tarifa base y las franjas con precio distinto. */
export const filasDePrecio = (precioBase, tarifas = []) => [
  ...tarifas.map((t) => ({ clave: `${t.hora_inicio}-${t.hora_fin}`, etiqueta: `${hhmm(t.hora_inicio)} a ${hhmm(t.hora_fin)}`, precio: Number(t.precio_hora) })),
  { clave: 'base', etiqueta: tarifas.length ? 'Resto del día' : 'Cualquier hora', precio: Number(precioBase) },
]

const fmtMiembro = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', month: 'long', year: 'numeric' })
export const miembroDesde = (iso) => (iso ? `Miembro desde ${fmtMiembro.format(new Date(iso))}` : '')
