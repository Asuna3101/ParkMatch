import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, urlFoto } from '../api'
import { useAuth } from '../auth'
import {
  MAX_MENSAJE, agruparPorDia, caracteresRestantes, conservarPendientes, estadoMensaje, fusionarMensaje,
  hayRecibidosSinLeer, marcarFallido, marcarLeidosPor, marcarReintento, mensajePendiente, nuevoClienteId,
  quitarMensaje, textoValido,
} from '../chat'
import { Error as MensajeError, Vacio } from '../components/Comunes'
import { IconoEnviar } from '../components/Iconos'
import { useTiempoReal } from '../tiempo-real'
import { hora, iniciales } from '../utils'

const ESPERA_CONFIRMACION = 6000   // si el servidor no confirma en 6 s, el mensaje se marca como no enviado

const Avatar = ({ nombre, foto }) => (
  <span className="avatar">{foto ? <img src={urlFoto(foto)} alt="" /> : iniciales(nombre)}</span>
)

const Estado = ({ m, alReintentar, alDescartar }) => {
  const estado = estadoMensaje(m)
  if (estado === 'pendiente') return <small className="msg-estado">Enviando…</small>
  if (estado === 'fallido') {
    return (
      <small className="msg-estado msg-fallido">
        No enviado · <button type="button" onClick={alReintentar}>Reintentar</button> · <button type="button" onClick={alDescartar}>Descartar</button>
      </small>
    )
  }
  return <small className="msg-estado" aria-label={estado === 'leido' ? 'Leído' : 'Enviado'}>{hora(m.enviado_en)} {estado === 'leido' ? '✓✓' : '✓'}</small>
}

/** Mensajes entre arrendador y arrendatario de una cochera (RF-17). Tiempo real por WebSocket. */
export default function Chat() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { usuario } = useAuth()
  const { escuchar, enviar, contarSinLeer, estado: estadoConexion, reconectar } = useTiempoReal()
  const [conversaciones, setConversaciones] = useState(null)
  const [mensajes, setMensajes] = useState([])
  const [cargandoHilo, setCargandoHilo] = useState(false)
  const [texto, setTexto] = useState('')
  const [error, setError] = useState('')
  const fin = useRef(null)
  const zona = useRef(null)
  const cercaDelFinal = useRef(true)
  const activa = conversaciones?.find((c) => String(c.id) === String(id))

  const cargarLista = useCallback(
    () => api.conversaciones().then(setConversaciones).catch((e) => setError(e.message)), [])

  const cargarHilo = useCallback(() => {
    if (!id) return Promise.resolve()
    return api.mensajes(id)
      .then((historial) => { setMensajes((actuales) => conservarPendientes(historial, actuales)); contarSinLeer() })
      .catch((e) => setError(e.message))
  }, [id, contarSinLeer])

  useEffect(() => { cargarLista() }, [cargarLista])

  useEffect(() => {
    if (!id) return
    setMensajes([])
    setError('')
    setCargandoHilo(true)
    cargarHilo().finally(() => setCargandoHilo(false))
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => escuchar((evento) => {
    if (evento.tipo === 'reconectado') { cargarLista(); cargarHilo(); return }
    if (evento.tipo === 'lectura') {
      if (String(evento.conversacion_id) === String(id)) setMensajes((l) => marcarLeidosPor(l, evento.lector_id))
      cargarLista()
      return
    }
    if (evento.tipo !== 'mensaje') return
    cargarLista()
    if (String(evento.mensaje.conversacion_id) === String(id)) {
      setMensajes((l) => fusionarMensaje(l, evento.mensaje, evento.cliente_id))
    }
  }), [escuchar, id, cargarLista, cargarHilo])

  // Si llegan mensajes mientras el chat está abierto y visible, se marcan como leídos.
  useEffect(() => {
    if (!id || !usuario || document.hidden || !hayRecibidosSinLeer(mensajes, usuario.id)) return
    setMensajes((l) => marcarLeidosPor(l, usuario.id))
    if (!enviar({ tipo: 'leer', conversacion_id: Number(id) })) api.marcarConversacionLeida(id).catch(() => {})
    const t = setTimeout(() => { contarSinLeer(); cargarLista() }, 600)
    return () => clearTimeout(t)
  }, [mensajes, id, usuario, enviar, contarSinLeer, cargarLista])

  // Desplazamiento automático: solo si la persona ya estaba abajo o el último mensaje es suyo.
  useEffect(() => {
    const ultimo = mensajes[mensajes.length - 1]
    if (cercaDelFinal.current || ultimo?.emisor_id === usuario?.id) fin.current?.scrollIntoView({ behavior: 'smooth' })
  }, [mensajes, usuario?.id])

  const alDesplazar = () => {
    const z = zona.current
    if (z) cercaDelFinal.current = z.scrollHeight - z.scrollTop - z.clientHeight < 80
  }

  const porHttp = async (conversacionId, contenido, clienteId) => {
    try {
      const nuevo = await api.enviarMensaje(conversacionId, contenido, clienteId)
      setMensajes((l) => fusionarMensaje(l, nuevo, clienteId))
    } catch (err) {
      setMensajes((l) => marcarFallido(l, clienteId))
      setError(err.message)
    }
  }

  const despachar = (conversacionId, contenido, clienteId) => {
    // Por WebSocket si está conectado; si no, por HTTP. Sin confirmación a tiempo, queda como «no enviado».
    if (enviar({ tipo: 'mensaje', conversacion_id: conversacionId, texto: contenido, cliente_id: clienteId })) {
      setTimeout(() => setMensajes((l) => marcarFallido(l, clienteId)), ESPERA_CONFIRMACION)
    } else {
      porHttp(conversacionId, contenido, clienteId)
    }
  }

  const enviarMensaje = (e) => {
    e?.preventDefault()
    if (!activa || !textoValido(texto)) return
    const contenido = texto.trim()
    const clienteId = nuevoClienteId()
    cercaDelFinal.current = true
    setTexto('')
    setError('')
    setMensajes((l) => [...l, mensajePendiente(clienteId, usuario.id, contenido)])
    despachar(activa.id, contenido, clienteId)
  }

  const reintentar = (m) => {
    setError('')
    setMensajes((l) => marcarReintento(l, m.cliente_id))
    porHttp(activa.id, m.texto, m.cliente_id)
  }

  const alTeclear = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) enviarMensaje(e)
  }

  if (!conversaciones) return error ? <MensajeError>{error}</MensajeError> : <p className="cargando">Cargando…</p>

  const grupos = agruparPorDia(mensajes)
  const restantes = caracteresRestantes(texto)

  return (
    <div className={`chat${id ? ' chat-abierto' : ''}`}>
      <aside className="chat-lista">
        <h1>Mensajes</h1>
        {conversaciones.length === 0 ? (
          <Vacio titulo="Sin conversaciones">
            <p>Escribe al dueño desde la ficha de una cochera para empezar.</p>
          </Vacio>
        ) : (
          <ul>
            {conversaciones.map((c) => (
              <li key={c.id}>
                <Link to={`/chat/${c.id}`} className={`fila-chat${String(c.id) === String(id) ? ' activa' : ''}${c.sin_leer ? ' con-pendientes' : ''}`}>
                  <Avatar nombre={c.otro_nombre} foto={c.otro_foto} />
                  <span className="fila-chat-texto">
                    <strong>{c.otro_nombre}</strong>
                    <small>{c.cochera_titulo}</small>
                    <span className="ultimo">{c.ultimo_mensaje || 'Sin mensajes todavía'}</span>
                  </span>
                  <span className="fila-chat-meta">
                    {c.ultimo_mensaje && c.ultimo_en && <small>{hora(c.ultimo_en)}</small>}
                    {c.sin_leer > 0 && <span className="contador" aria-label={`${c.sin_leer} sin leer`}>{c.sin_leer}</span>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <section className="chat-hilo">
        {estadoConexion !== 'conectado' && (
          <div className="chat-conexion" role="status">
            <span>{estadoConexion === 'conectando' ? 'Conectando…' : 'Sin conexión en tiempo real. Reintentando…'} Tus mensajes se enviarán igual.</span>
            <button type="button" className="boton boton-texto" onClick={reconectar}>Reintentar</button>
          </div>
        )}
        {!activa ? (
          <div className="chat-vacio"><p>Elige una conversación para leer y responder.</p></div>
        ) : (
          <>
            <header className="chat-cabecera">
              <button className="boton boton-texto chat-volver" onClick={() => navegar('/chat')}>← Volver</button>
              <Avatar nombre={activa.otro_nombre} foto={activa.otro_foto} />
              <div>
                <strong>{activa.otro_nombre}</strong>
                <small>Sobre: <Link to={`/cocheras/${activa.cochera_id}`}>{activa.cochera_titulo}</Link></small>
              </div>
            </header>
            <div className="chat-mensajes" ref={zona} onScroll={alDesplazar}>
              {cargandoHilo && <p className="cargando">Cargando mensajes…</p>}
              {!cargandoHilo && mensajes.length === 0 && (
                <p className="chat-vacio">Aún no hay mensajes. Saluda a {activa.otro_nombre} para coordinar el alquiler.</p>
              )}
              {grupos.map((g) => (
                <div key={g.clave} className="chat-dia">
                  <p className="chat-dia-etiqueta"><span>{g.etiqueta}</span></p>
                  {g.mensajes.map((m) => (
                    <div key={m.id} className={`burbuja${m.emisor_id === usuario.id ? ' propia' : ''}${m.estado === 'fallido' ? ' fallida' : ''}`}>
                      <p>{m.texto}</p>
                      {m.emisor_id === usuario.id
                        ? <Estado m={m} alReintentar={() => reintentar(m)} alDescartar={() => setMensajes((l) => quitarMensaje(l, m.cliente_id))} />
                        : <small className="msg-estado">{hora(m.enviado_en)}</small>}
                    </div>
                  ))}
                </div>
              ))}
              <div ref={fin} />
            </div>
            <MensajeError>{error}</MensajeError>
            <form className="chat-enviar" onSubmit={enviarMensaje}>
              <textarea rows={1} value={texto} onChange={(e) => setTexto(e.target.value)} onKeyDown={alTeclear}
                placeholder="Escribe un mensaje" maxLength={MAX_MENSAJE} aria-label="Mensaje" />
              {restantes < 100 && <small className="chat-contador" aria-live="polite">{restantes}</small>}
              <button className="boton boton-primario boton-icono" aria-label="Enviar" disabled={!textoValido(texto)}><IconoEnviar /></button>
            </form>
          </>
        )}
      </section>
    </div>
  )
}
