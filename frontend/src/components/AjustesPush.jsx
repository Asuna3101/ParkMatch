import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { activarPush, desactivarPush, estadoPush, leerEstado } from '../push'
import { useTiempoReal } from '../tiempo-real'
import { IconoCampana } from './Iconos'

/**
 * Permiso y suscripción a las notificaciones push del navegador. Explica la diferencia con las
 * alertas internas de ParkMatch, que funcionan siempre aunque no se conceda el permiso.
 */
export default function AjustesPush({ compacto = false }) {
  const { avisar } = useTiempoReal()
  const [estado, setEstado] = useState(null)
  const [trabajando, setTrabajando] = useState(false)

  const refrescar = useCallback(() => leerEstado(api).then(setEstado).catch(() => setEstado({ soportado: false })), [])
  useEffect(() => { refrescar() }, [refrescar])

  if (!estado) return null
  const info = estadoPush(estado)

  const activar = async () => {
    setTrabajando(true)
    try {
      const r = await activarPush(api, estado.clave)
      avisar(r.ok ? 'Notificaciones push activadas.' : 'No se activaron las notificaciones push: el permiso no fue concedido.', r.ok ? 'ok' : 'error')
    } catch {
      avisar('No pudimos activar las notificaciones push. Inténtalo de nuevo.', 'error')
    } finally {
      await refrescar()
      setTrabajando(false)
    }
  }

  const desactivar = async () => {
    setTrabajando(true)
    try {
      await desactivarPush(api)
      avisar('Notificaciones push desactivadas en este navegador.')
    } finally {
      await refrescar()
      setTrabajando(false)
    }
  }

  return (
    <section className={`ajustes-push${compacto ? ' compacto' : ''}`} aria-labelledby="titulo-push">
      <h3 id="titulo-push"><IconoCampana /> Notificaciones del navegador (push)</h3>
      <p className={`ayuda${info.codigo === 'activo' ? ' ayuda-ok' : ''}`}>{info.texto}</p>
      {info.puedeActivar && <button type="button" className="boton boton-primario boton-chico" onClick={activar} disabled={trabajando}>{trabajando ? 'Activando…' : 'Activar notificaciones push'}</button>}
      {info.puedeDesactivar && <button type="button" className="boton boton-texto" onClick={desactivar} disabled={trabajando}>Desactivar en este navegador</button>}
      {!compacto && (
        <p className="ayuda">
          <strong>Alertas dentro de ParkMatch:</strong> la campana y los avisos en pantalla funcionan siempre, con o sin push.
          <strong> Push:</strong> llegan al navegador aunque ParkMatch esté cerrado y necesitan tu permiso.
        </p>
      )}
    </section>
  )
}
