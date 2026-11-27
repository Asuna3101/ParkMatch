/* ParkMatch · service worker de las notificaciones push (RF-18 a RF-20).
 * Solo atiende «push» y «notificationclick»: no guarda páginas en caché. */

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (evento) => evento.waitUntil(self.clients.claim()))

self.addEventListener('push', (evento) => {
  let datos = {}
  try { datos = evento.data ? evento.data.json() : {} } catch { datos = { texto: evento.data ? evento.data.text() : '' } }

  evento.waitUntil((async () => {
    const ventanas = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    // Si ParkMatch está a la vista, la campana y los avisos internos ya lo muestran: no se duplica.
    if (ventanas.some((v) => v.visibilityState === 'visible')) return
    await self.registration.showNotification(datos.titulo || 'ParkMatch', {
      body: datos.texto || '',
      icon: '/icono.png',
      badge: '/icono.png',
      tag: datos.tag || `n${datos.id || ''}`,   // misma etiqueta = reemplaza la anterior (sin duplicados)
      renotify: true,
      data: { enlace: datos.enlace || '/' },
    })
  })())
})

self.addEventListener('notificationclick', (evento) => {
  evento.notification.close()
  const destino = new URL(evento.notification.data?.enlace || '/', self.location.origin).href
  evento.waitUntil((async () => {
    const ventanas = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const propia = ventanas.find((v) => v.url.startsWith(self.location.origin))
    if (propia) {
      await propia.focus()
      if ('navigate' in propia) await propia.navigate(destino)
      return
    }
    await self.clients.openWindow(destino)
  })())
})
