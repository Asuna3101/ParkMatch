// Lógica pura de las notificaciones dentro de la aplicación (RF-18 a RF-20). No depende de React.
import { ZONA } from './utils.js'

export const bandejaVacia = { sin_leer: 0, notificaciones: [], hay_mas: false }

export const GRUPOS = { mensaje: 'mensajes', solicitud: 'reservas', reserva: 'reservas', pago: 'reservas' }
export const grupoDe = (tipo) => GRUPOS[tipo] ?? 'otras'

export const ETIQUETAS_TIPO = {
  mensaje: 'Mensaje', solicitud: 'Solicitud', reserva: 'Reserva', pago: 'Pago', calificacion: 'Calificación',
  moderacion: 'Moderación', disputa: 'Disputa', verificacion: 'Verificación',
}

/** «7», «99+»: el contador nunca se desborda en la insignia. */
export const textoContador = (n) => (n > 99 ? '99+' : String(Math.max(0, n)))

const sinNegativo = (n) => Math.max(0, n)

/**
 * Aplica un evento del servidor a la bandeja. Una notificación que ya estaba (por ejemplo, la de un
 * chat que se actualiza con cada mensaje) se reemplaza y sube al principio sin contarse dos veces.
 */
export const aplicarEvento = (bandeja, evento) => {
  if (evento.tipo === 'notificacion') {
    const nueva = evento.notificacion
    const previa = bandeja.notificaciones.find((n) => n.id === nueva.id)
    const resto = bandeja.notificaciones.filter((n) => n.id !== nueva.id)
    const eraSinLeer = previa ? !previa.leida : false
    const esSinLeer = !nueva.leida
    return {
      ...bandeja,
      sin_leer: sinNegativo(bandeja.sin_leer + (esSinLeer ? 1 : 0) - (eraSinLeer ? 1 : 0)),
      notificaciones: [nueva, ...resto],
    }
  }
  if (evento.tipo === 'notificaciones_leidas') {
    if (evento.todas) return marcarTodasLocal(bandeja)
    const afecta = (n) => (evento.ids ? evento.ids.includes(n.id) : n.enlace === evento.enlace)
    const cambiadas = bandeja.notificaciones.filter((n) => !n.leida && afecta(n)).length
    return {
      ...bandeja,
      sin_leer: sinNegativo(bandeja.sin_leer - cambiadas),
      notificaciones: bandeja.notificaciones.map((n) => (afecta(n) ? { ...n, leida: true } : n)),
    }
  }
  return bandeja
}

export const marcarLeidaLocal = (bandeja, id) => aplicarEvento(bandeja, { tipo: 'notificaciones_leidas', ids: [id] })
export const marcarTodasLocal = (bandeja) => ({
  ...bandeja, sin_leer: 0, notificaciones: bandeja.notificaciones.map((n) => ({ ...n, leida: true })),
})

/** Agrega una página de notificaciones más antiguas sin repetir ninguna. */
export const unirPagina = (bandeja, pagina) => {
  const ids = new Set(bandeja.notificaciones.map((n) => n.id))
  return {
    sin_leer: pagina.sin_leer,
    hay_mas: pagina.hay_mas,
    notificaciones: [...bandeja.notificaciones, ...pagina.notificaciones.filter((n) => !ids.has(n.id))],
  }
}

const fmtFecha = new Intl.DateTimeFormat('es-PE', { timeZone: ZONA, day: 'numeric', month: 'short' })
const fmtDia = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA })

/** «Ahora», «hace 5 min», «hace 2 h», «Ayer» o «3 mar». */
export const tiempoRelativo = (iso, ahora = new Date()) => {
  if (!iso) return ''
  const momento = new Date(iso)
  const minutos = Math.floor((ahora - momento) / 60000)
  if (minutos < 1) return 'Ahora'
  if (minutos < 60) return `hace ${minutos} min`
  if (minutos < 360 && fmtDia.format(momento) === fmtDia.format(ahora)) return `hace ${Math.floor(minutos / 60)} h`
  if (fmtDia.format(momento) === fmtDia.format(new Date(ahora.getTime() - 86400000))) return 'Ayer'
  return fmtFecha.format(momento)
}

/** ¿Hay que mostrar un aviso del navegador? Solo si la pestaña no está a la vista y no hay push real. */
export const debeAvisarEnNavegador = ({ permiso, pestanaVisible, pushActivo }) =>
  permiso === 'granted' && !pestanaVisible && !pushActivo
