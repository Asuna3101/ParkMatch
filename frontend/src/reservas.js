// Lógica pura del flujo de reserva (RF-21 y RF-23). No depende de React ni del servidor.
// El servidor es la fuente definitiva del importe: aquí solo se estima para dar respuesta inmediata.
import { vehiculosAdmitidos } from './ficha.js'
import { ZONA, duracion, hhmm, sumarDias } from './utils.js'

export const MINUTOS_MINIMOS = 30
export const DIAS_ANTICIPACION = 14

/** «10:30» → 630. El final del día (24:00 o 23:59) vale 1440, igual que en el servidor. */
export const aMinutos = (hora) => {
  const [h, m] = String(hora).slice(0, 5).split(':').map(Number)
  const minutos = h * 60 + m
  return minutos >= 1439 ? 1440 : minutos
}

export const minutosEntre = (hora, horaFin) => aMinutos(horaFin) - aMinutos(hora)

/** Día de la semana de una fecha AAAA-MM-DD, con 0 = lunes como en el servidor. */
export const diaSemana = (fecha) => (new Date(`${fecha}T12:00:00Z`).getUTCDay() + 6) % 7

/** Fecha y hora actuales en Lima. */
export const ahoraLima = (instante = new Date()) => {
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(instante).map((p) => [p.type, p.value]))
  return { fecha: `${partes.year}-${partes.month}-${partes.day}`, hora: `${partes.hour}:${partes.minute}` }
}

/** ¿El horario cae por completo dentro de la disponibilidad semanal del arrendador? */
export const dentroDeHorario = (disponibilidad, fecha, hora, horaFin) => {
  const dia = diaSemana(fecha)
  const desde = aMinutos(hora)
  const hasta = aMinutos(horaFin)
  const tramos = disponibilidad
    .filter((d) => d.dia_semana === dia)
    .map((d) => [aMinutos(d.hora_inicio), aMinutos(d.hora_fin)])
    .sort((a, b) => a[0] - b[0])
    .reduce((acc, [i, f]) => {
      const ultimo = acc[acc.length - 1]
      if (ultimo && i <= ultimo[1]) ultimo[1] = Math.max(ultimo[1], f)
      else acc.push([i, f])
      return acc
    }, [])
  return tramos.some(([i, f]) => i <= desde && hasta <= f)
}

/** Motivo por el que el vehículo no cabe en la cochera, o null si es compatible. */
export const motivoVehiculo = (cochera, vehiculo) => {
  if (!vehiculo) return null
  if (!vehiculosAdmitidos(cochera.tipo_vehiculo).includes(vehiculo.tipo)) {
    return `Tu ${vehiculo.tipo} no cabe en una cochera para ${cochera.tipo_vehiculo}.`
  }
  if (vehiculo.largo_m != null && Number(vehiculo.largo_m) > Number(cochera.largo_m)) {
    return `Tu vehículo mide ${vehiculo.largo_m} m de largo y la cochera solo ${cochera.largo_m} m.`
  }
  if (vehiculo.ancho_m != null && Number(vehiculo.ancho_m) > Number(cochera.ancho_m)) {
    return `Tu vehículo mide ${vehiculo.ancho_m} m de ancho y la cochera solo ${cochera.ancho_m} m.`
  }
  return null
}

/** Todas las validaciones que se pueden hacer sin el servidor. Devuelve la lista de problemas. */
export const validarSolicitud = ({ fecha, hora, horaFin, cochera, vehiculo = null, ahora = ahoraLima() }) => {
  if (!fecha || !hora || !horaFin) return ['Elige el día, la hora de llegada y la de salida.']
  const errores = []
  const duracionMin = minutosEntre(hora, horaFin)
  if (fecha < ahora.fecha || (fecha === ahora.fecha && aMinutos(hora) < aMinutos(ahora.hora))) {
    errores.push('El horario elegido ya pasó.')
  }
  if (fecha > sumarDias(ahora.fecha, DIAS_ANTICIPACION)) {
    errores.push(`Solo puedes reservar con hasta ${DIAS_ANTICIPACION} días de anticipación.`)
  }
  if (duracionMin <= 0) errores.push('La hora de salida debe ser posterior a la de llegada.')
  else if (duracionMin < MINUTOS_MINIMOS) errores.push(`La reserva mínima es de ${MINUTOS_MINIMOS} minutos.`)
  if (duracionMin > 0 && !dentroDeHorario(cochera.disponibilidad, fecha, hora, horaFin)) {
    errores.push('La cochera no está disponible en ese horario.')
  }
  const incompatible = motivoVehiculo(cochera, vehiculo)
  if (incompatible) errores.push(incompatible)
  return errores
}

const aCentimos = (precio) => Math.round(Number(precio) * 100)

/** Mitad hacia arriba, igual que ROUND_HALF_UP del servidor: minutos × céntimos / 60. */
const centimosDe = (minutos, precioCentimos) => Math.floor((2 * minutos * precioCentimos + 60) / 120)

/**
 * Estimación del cobro por tramos (RF-23): cada minuto se cobra con la tarifa de la franja donde cae
 * y el resto con el precio base. Devuelve { lineas, total } con importes en soles.
 */
export const desglosarCosto = (hora, horaFin, precioBase, tarifas = []) => {
  const desde = aMinutos(hora)
  const hasta = aMinutos(horaFin)
  if (hasta <= desde) return { lineas: [], total: 0, minutos: 0 }
  const franjas = tarifas.map((t) => [aMinutos(t.hora_inicio), aMinutos(t.hora_fin), aCentimos(t.precio_hora)])
  const cortes = [...new Set([desde, hasta, ...franjas.flatMap(([i, f]) => [i, f]).filter((c) => c > desde && c < hasta)])].sort((a, b) => a - b)

  const lineas = []
  for (let k = 0; k < cortes.length - 1; k += 1) {
    const [a, b] = [cortes[k], cortes[k + 1]]
    const precio = (franjas.find(([i, f]) => i <= a && b <= f) ?? [0, 0, aCentimos(precioBase)])[2]
    const previa = lineas[lineas.length - 1]
    if (previa && previa.precio === precio) { previa.hasta = b; previa.minutos += b - a } else lineas.push({ desde: a, hasta: b, minutos: b - a, precio })
  }
  const formato = (m) => (m >= 1440 ? '24:00' : `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`)
  const numerador = lineas.reduce((n, l) => n + l.minutos * l.precio, 0)
  return {
    minutos: hasta - desde,
    total: centimosDe(1, numerador) / 100,   // un solo redondeo sobre el total, como calcular_costo
    lineas: lineas.map((l) => ({
      desde: formato(l.desde), hasta: formato(l.hasta), minutos: l.minutos,
      precioHora: l.precio / 100, subtotal: centimosDe(l.minutos, l.precio) / 100,
    })),
  }
}

/** «2 h 30 min · 10:00 a 12:30» */
export const resumenDuracion = (hora, horaFin) => `${duracion(minutosEntre(hora, horaFin))} · ${hhmm(hora)} a ${hhmm(horaFin)}`

/** Solicitudes del arrendatario por pestaña: las vivas y el historial. */
export const GRUPOS_ARRENDATARIO = [
  { id: 'activas', texto: 'Activas', incluye: ['solicitada', 'confirmada', 'en_curso'] },
  { id: 'historial', texto: 'Historial', incluye: ['finalizada', 'rechazada', 'cancelada'] },
]
export const grupoDe = (grupos, estado) => grupos.find((g) => g.incluye.includes(estado))?.id
