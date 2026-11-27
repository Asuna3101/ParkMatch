import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { aplicarEvento, bandejaVacia, debeAvisarEnNavegador, ETIQUETAS_TIPO, grupoDe, marcarLeidaLocal, marcarTodasLocal, textoContador, tiempoRelativo } from '../notificaciones'
import { avisoLocal, leerEstado } from '../push'
import { useTiempoReal } from '../tiempo-real'
import AjustesPush from './AjustesPush'
import { IconoAviso, IconoCampana, IconoMensaje, IconoSolicitud } from './Iconos'

export const IconoTipo = ({ tipo }) => {
  const grupo = grupoDe(tipo)
  if (grupo === 'mensajes') return <IconoMensaje />
  if (grupo === 'reservas') return <IconoSolicitud />
  return <IconoAviso />
}

/** Una fila de notificación: icono, título, texto, hora y punto de «sin leer». */
export function FilaNotificacion({ n, alAbrir }) {
  const contenido = (
    <>
      <span className={`notif-icono notif-${grupoDe(n.tipo)}`}><IconoTipo tipo={n.tipo} /></span>
      <span className="notif-texto">
        <strong>{n.titulo}</strong>
        <span>{n.texto}</span>
        <small>{ETIQUETAS_TIPO[n.tipo] ?? 'Aviso'} · {tiempoRelativo(n.creado_en)}</small>
      </span>
      {!n.leida && <span className="notif-punto" aria-label="Sin leer" />}
    </>
  )
  return n.enlace
    ? <Link to={n.enlace} className="notif-fila" onClick={() => alAbrir(n)}>{contenido}</Link>
    : <button type="button" className="notif-fila" onClick={() => alAbrir(n)}>{contenido}</button>
}

/** Campana con la bandeja de alertas internas y el acceso a las notificaciones push (RF-18 a RF-20). */
export default function Notificaciones() {
  const { escuchar, avisar } = useTiempoReal()
  const navegar = useNavigate()
  const [bandeja, setBandeja] = useState(bandejaVacia)
  const [abierta, setAbierta] = useState(false)
  const caja = useRef(null)
  const pushActivo = useRef(false)

  const cargar = useCallback(() => api.notificaciones({ limite: 20 }).then(setBandeja).catch(() => {}), [])

  useEffect(() => { cargar() }, [cargar])
  useEffect(() => { leerEstado(api).then((e) => { pushActivo.current = e.suscrito }).catch(() => {}) }, [])

  // Las notificaciones llegan, y se marcan como leídas, por WebSocket (también desde otras pestañas).
  useEffect(() => escuchar((e) => {
    if (e.tipo === 'reconectado') { cargar(); return }
    if (e.tipo !== 'notificacion' && e.tipo !== 'notificaciones_leidas') return
    setBandeja((b) => aplicarEvento(b, e))
    if (e.tipo !== 'notificacion') return
    // Si ya estás viendo esa conversación o reserva, no hace falta avisarte otra vez.
    if (!document.hidden && e.notificacion.enlace === window.location.pathname) return
    avisar(e.notificacion.titulo)
    if (debeAvisarEnNavegador({ permiso: typeof Notification === 'undefined' ? 'denied' : Notification.permission, pestanaVisible: !document.hidden, pushActivo: pushActivo.current })) {
      avisoLocal(e.notificacion, navegar)
    }
  }), [escuchar, avisar, cargar, navegar])

  useEffect(() => {
    if (!abierta) return undefined
    const fuera = (e) => { if (!caja.current?.contains(e.target)) setAbierta(false) }
    const escape = (e) => { if (e.key === 'Escape') setAbierta(false) }
    document.addEventListener('mousedown', fuera)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', fuera)
      document.removeEventListener('keydown', escape)
    }
  }, [abierta])

  const abrirNotificacion = (n) => {
    setAbierta(false)
    if (n.leida) return
    setBandeja((b) => marcarLeidaLocal(b, n.id))
    api.marcarLeida(n.id).catch(cargar)
  }

  const marcarTodas = () => {
    setBandeja(marcarTodasLocal)
    api.marcarLeidas().catch(cargar)
  }

  return (
    <div className="campana" ref={caja}>
      <button className="campana-boton" onClick={() => setAbierta((a) => !a)} aria-expanded={abierta}
        aria-label={`Notificaciones${bandeja.sin_leer ? `, ${bandeja.sin_leer} sin leer` : ''}`}>
        <IconoCampana />
        {bandeja.sin_leer > 0 && <span className="contador">{textoContador(bandeja.sin_leer)}</span>}
      </button>
      {abierta && (
        <div className="campana-panel">
          <header>
            <h2>Notificaciones</h2>
            {bandeja.sin_leer > 0 && <button type="button" className="boton boton-texto" onClick={marcarTodas}>Marcar todas como leídas</button>}
          </header>
          {bandeja.notificaciones.length === 0 ? (
            <p className="vacio-chico">No tienes notificaciones todavía. Aquí verás mensajes y novedades de tus reservas.</p>
          ) : (
            <ul>
              {bandeja.notificaciones.map((n) => (
                <li key={n.id} className={n.leida ? '' : 'nueva'}><FilaNotificacion n={n} alAbrir={abrirNotificacion} /></li>
              ))}
            </ul>
          )}
          <footer className="campana-pie">
            <Link to="/notificaciones" onClick={() => setAbierta(false)}>Ver todas y configurar</Link>
            <AjustesPush compacto />
          </footer>
        </div>
      )}
    </div>
  )
}
