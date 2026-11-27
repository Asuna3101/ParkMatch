// Lógica pura del chat (RF-17): agrupación por día, mensajes pendientes, lectura y reconexión.
import { ZONA } from './utils.js'

export const MAX_MENSAJE = 1000

export const nuevoClienteId = () => `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`

/** Espera antes de reintentar la conexión: 1 s, 2 s, 4 s… hasta 15 s. */
export const esperaReintento = (intento) => Math.min(15000, 1000 * 2 ** Math.max(0, intento))

export const textoValido = (texto) => {
  const limpio = String(texto ?? '').trim()
  return limpio.length > 0 && limpio.length <= MAX_MENSAJE
}
export const caracteresRestantes = (texto) => MAX_MENSAJE - String(texto ?? '').length

const fmtClave = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA })
const fmtLargo = new Intl.DateTimeFormat('es-PE', { timeZone: ZONA, weekday: 'long', day: 'numeric', month: 'long' })

export const claveDia = (iso) => fmtClave.format(new Date(iso))

/** «Hoy», «Ayer» o «lunes, 3 de marzo». */
export const etiquetaDia = (iso, ahora = new Date()) => {
  const clave = claveDia(iso)
  if (clave === claveDia(ahora)) return 'Hoy'
  if (clave === claveDia(new Date(ahora.getTime() - 24 * 3600 * 1000))) return 'Ayer'
  const texto = fmtLargo.format(new Date(iso))
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

/** Agrupa los mensajes por día de Lima, conservando el orden. */
export const agruparPorDia = (mensajes, ahora = new Date()) =>
  mensajes.reduce((grupos, m) => {
    const clave = claveDia(m.enviado_en)
    const ultimo = grupos[grupos.length - 1]
    if (ultimo && ultimo.clave === clave) ultimo.mensajes.push(m)
    else grupos.push({ clave, etiqueta: etiquetaDia(m.enviado_en, ahora), mensajes: [m] })
    return grupos
  }, [])

/** Mensaje provisional que se muestra mientras el servidor confirma el envío. */
export const mensajePendiente = (clienteId, emisorId, texto, ahora = new Date()) => ({
  id: `local-${clienteId}`, cliente_id: clienteId, emisor_id: emisorId, texto,
  enviado_en: ahora.toISOString(), leido: false, estado: 'pendiente',
})

/**
 * Agrega un mensaje del servidor a la lista sin duplicarlo. Si coincide con uno provisional
 * (mismo cliente_id), lo reemplaza; si ya estaba por id, no hace nada.
 */
export const fusionarMensaje = (lista, mensaje, clienteId = null) => {
  if (lista.some((m) => m.id === mensaje.id)) return lista
  const i = clienteId ? lista.findIndex((m) => m.cliente_id === clienteId) : -1
  if (i >= 0) return lista.map((m, k) => (k === i ? mensaje : m))
  return [...lista, mensaje]
}

/** Combina el historial del servidor con los mensajes todavía provisionales o fallidos. */
export const conservarPendientes = (historial, actuales) => [
  ...historial,
  ...actuales.filter((m) => m.estado && !historial.some((h) => h.id === m.id)),
]

export const marcarFallido = (lista, clienteId) => lista.map((m) => (m.cliente_id === clienteId && m.estado ? { ...m, estado: 'fallido' } : m))
export const marcarReintento = (lista, clienteId) => lista.map((m) => (m.cliente_id === clienteId && m.estado ? { ...m, estado: 'pendiente' } : m))
export const quitarMensaje = (lista, clienteId) => lista.filter((m) => !(m.cliente_id === clienteId && m.estado))

/** Cuando alguien lee la conversación, lo que recibió pasa a «leído». */
export const marcarLeidosPor = (lista, lectorId) =>
  lista.map((m) => (m.emisor_id !== lectorId && !m.leido && !m.estado ? { ...m, leido: true } : m))

export const estadoMensaje = (m) => m.estado ?? (m.leido ? 'leido' : 'enviado')

/** ¿Hay mensajes recibidos sin leer en la lista? */
export const hayRecibidosSinLeer = (lista, usuarioId) => lista.some((m) => m.emisor_id !== usuarioId && !m.leido && !m.estado)
