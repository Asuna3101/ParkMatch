// Notificaciones push reales del navegador (RF-18 a RF-20).
//
// Diferencia importante:
//   · Push real: el servidor la entrega al navegador por su servicio de push y se ve aunque la
//     pestaña de ParkMatch esté cerrada. Necesita permiso, service worker y claves VAPID en el servidor.
//   · Alerta interna: la campana y los avisos dentro de ParkMatch. Funcionan siempre, sin permiso.

/** La clave pública VAPID llega en base64 URL-safe; el navegador la necesita como bytes. */
export const urlBase64ToUint8Array = (base64) => {
  const relleno = '='.repeat((4 - (base64.length % 4)) % 4)
  const binario = atob((base64 + relleno).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(binario, (c) => c.charCodeAt(0))
}

/** Estado que se le explica a la persona, a partir de lo que soporta el navegador y el servidor. */
export const estadoPush = ({ soportado, permiso, suscrito, servidor }) => {
  if (!soportado) {
    return { codigo: 'no_soportado', texto: 'Tu navegador no admite notificaciones push. Seguirás viendo los avisos dentro de ParkMatch.', puedeActivar: false, puedeDesactivar: false }
  }
  if (permiso === 'denied') {
    return { codigo: 'bloqueado', texto: 'Bloqueaste las notificaciones en el navegador. Para activarlas, permítelas en la configuración del sitio. Mientras tanto verás los avisos dentro de ParkMatch.', puedeActivar: false, puedeDesactivar: false }
  }
  if (!servidor) {
    return { codigo: 'servidor_sin_push', texto: 'El servidor todavía no tiene activado el envío de notificaciones push. Verás los avisos dentro de ParkMatch.', puedeActivar: false, puedeDesactivar: false }
  }
  if (permiso === 'granted' && suscrito) {
    return { codigo: 'activo', texto: 'Notificaciones push activas: te avisaremos de mensajes y reservas aunque ParkMatch esté cerrado.', puedeActivar: false, puedeDesactivar: true }
  }
  return { codigo: permiso === 'granted' ? 'inactivo' : 'por_pedir', texto: 'Activa las notificaciones push para enterarte de mensajes y reservas aunque ParkMatch esté cerrado.', puedeActivar: true, puedeDesactivar: false }
}

export const soportaPush = () =>
  typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

const registrar = () => navigator.serviceWorker.register('/sw.js', { scope: '/' })

/** Lee el estado actual: soporte, permiso, si este navegador ya está suscrito y si el servidor envía push. */
export async function leerEstado(api) {
  const soportado = soportaPush()
  if (!soportado) return { soportado, permiso: 'default', suscrito: false, servidor: false, clave: null }
  const config = await api.pushConfig().catch(() => ({ habilitado: false, clave_publica: null }))
  let suscrito = false
  if (Notification.permission === 'granted') {
    const registro = await registrar().catch(() => null)
    suscrito = Boolean(registro && (await registro.pushManager.getSubscription()))
  }
  return { soportado, permiso: Notification.permission, suscrito, servidor: config.habilitado, clave: config.clave_publica }
}

/** Pide permiso (siempre tras un clic), crea la suscripción y la guarda en el servidor. */
export async function activarPush(api, clave) {
  const permiso = await Notification.requestPermission()
  if (permiso !== 'granted') return { ok: false, permiso }
  const registro = await registrar()
  await navigator.serviceWorker.ready
  const suscripcion = (await registro.pushManager.getSubscription())
    ?? (await registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(clave) }))
  const { endpoint, keys } = suscripcion.toJSON()
  await api.suscribirPush({ endpoint, keys })
  return { ok: true, permiso }
}

export async function desactivarPush(api) {
  const registro = await navigator.serviceWorker.getRegistration('/')
  const suscripcion = await registro?.pushManager.getSubscription()
  if (suscripcion) {
    await api.bajaPush(suscripcion.endpoint).catch(() => {})
    await suscripcion.unsubscribe()
  }
}

/** Aviso local del navegador (no es push real: solo funciona con ParkMatch abierto en otra pestaña). */
export function avisoLocal(notificacion, alAbrir) {
  const aviso = new Notification(notificacion.titulo, { body: notificacion.texto, icon: '/icono.png', tag: notificacion.enlace || `n${notificacion.id}` })
  aviso.onclick = () => { window.focus(); alAbrir(notificacion.enlace || '/'); aviso.close() }
}
