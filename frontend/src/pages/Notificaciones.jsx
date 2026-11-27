import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import AjustesPush from '../components/AjustesPush'
import { Error as MensajeError, Vacio } from '../components/Comunes'
import { FilaNotificacion } from '../components/Notificaciones'
import { aplicarEvento, bandejaVacia, marcarLeidaLocal, marcarTodasLocal, unirPagina } from '../notificaciones'
import { useTiempoReal } from '../tiempo-real'

const FILTROS = [
  { id: 'todas', texto: 'Todas', params: {} },
  { id: 'no_leidas', texto: 'Sin leer', params: { solo_no_leidas: true } },
  { id: 'mensajes', texto: 'Mensajes', params: { grupo: 'mensajes' } },
  { id: 'reservas', texto: 'Reservas', params: { grupo: 'reservas' } },
]
const POR_PAGINA = 20

/** Historial completo de notificaciones, con filtros, paginación y configuración del push. */
export default function PaginaNotificaciones() {
  const { escuchar } = useTiempoReal()
  const [filtro, setFiltro] = useState('todas')
  const [bandeja, setBandeja] = useState(null)
  const [cargandoMas, setCargandoMas] = useState(false)
  const [error, setError] = useState('')
  const params = FILTROS.find((f) => f.id === filtro).params

  const cargar = useCallback(() => {
    setError('')
    return api.notificaciones({ ...params, limite: POR_PAGINA }).then(setBandeja).catch((e) => setError(e.message))
  }, [params])

  useEffect(() => { setBandeja(null); cargar() }, [cargar])

  useEffect(() => escuchar((e) => {
    if (e.tipo === 'reconectado') cargar()
    else if (e.tipo === 'notificacion' || e.tipo === 'notificaciones_leidas') setBandeja((b) => (b ? aplicarEvento(b, e) : b))
  }), [escuchar, cargar])

  const cargarMas = async () => {
    const ultimo = bandeja.notificaciones[bandeja.notificaciones.length - 1]
    setCargandoMas(true)
    try {
      const pagina = await api.notificaciones({ ...params, limite: POR_PAGINA, antes_id: ultimo.id })
      setBandeja((b) => unirPagina(b, pagina))
    } catch (e) {
      setError(e.message)
    } finally {
      setCargandoMas(false)
    }
  }

  const abrir = (n) => {
    if (n.leida) return
    setBandeja((b) => marcarLeidaLocal(b, n.id))
    api.marcarLeida(n.id).catch(cargar)
  }

  const marcarTodas = () => {
    setBandeja((b) => marcarTodasLocal(b))
    api.marcarLeidas().catch(cargar)
  }

  const actual = bandeja ?? bandejaVacia

  return (
    <div className="pagina pagina-notificaciones">
      <div className="notif-cabecera">
        <h1>Notificaciones</h1>
        {actual.sin_leer > 0 && <button type="button" className="boton boton-secundario boton-chico" onClick={marcarTodas}>Marcar todas como leídas ({actual.sin_leer})</button>}
      </div>
      <nav className="pestanas" aria-label="Filtro">
        {FILTROS.map((f) => (
          <button key={f.id} className={`pestana${filtro === f.id ? ' activa' : ''}`} onClick={() => setFiltro(f.id)}>{f.texto}</button>
        ))}
      </nav>
      <MensajeError>{error}</MensajeError>
      {!bandeja ? (
        !error && <p className="cargando">Cargando…</p>
      ) : bandeja.notificaciones.length === 0 ? (
        <Vacio titulo={filtro === 'no_leidas' ? 'Estás al día' : 'Sin notificaciones'}>
          <p>{filtro === 'no_leidas' ? 'No tienes notificaciones sin leer.' : 'Cuando recibas mensajes o novedades de tus reservas, aparecerán aquí.'}</p>
        </Vacio>
      ) : (
        <>
          <ul className="notif-lista">
            {bandeja.notificaciones.map((n) => (
              <li key={n.id} className={n.leida ? '' : 'nueva'}><FilaNotificacion n={n} alAbrir={abrir} /></li>
            ))}
          </ul>
          {bandeja.hay_mas && (
            <button type="button" className="boton boton-secundario boton-ancho" onClick={cargarMas} disabled={cargandoMas}>
              {cargandoMas ? 'Cargando…' : 'Cargar más'}
            </button>
          )}
        </>
      )}
      <div className="bloque"><AjustesPush /></div>
    </div>
  )
}
