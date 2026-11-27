import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, urlFoto } from '../api'
import { useAuth } from '../auth'
import { Error, Estrellas, Resenas } from '../components/Comunes'
import { Caracteristicas, Galeria, HorariosSemana, TablaPrecios, TarjetaArrendador } from '../components/FichaCochera'
import { IconoUbicacion } from '../components/Iconos'
import { MapaPunto } from '../components/Mapa'
import SolicitudReserva from '../components/SolicitudReserva'
import { rango, soles } from '../utils'

const MOTIVOS = {
  informacion_falsa: 'Información falsa', fotos_enganosas: 'Fotos engañosas', precio_abusivo: 'Precio abusivo',
  inseguro: 'Lugar inseguro', contenido_inapropiado: 'Contenido inapropiado', otro: 'Otro motivo',
}

/** Reportar el anuncio al equipo de moderación (US-23). */
function Reportar({ cocheraId }) {
  const [abierto, setAbierto] = useState(false)
  const [motivo, setMotivo] = useState('informacion_falsa')
  const [detalle, setDetalle] = useState('')
  const [estado, setEstado] = useState({ error: '', listo: '' })

  const enviar = async (e) => {
    e.preventDefault()
    try {
      const r = await api.reportar(cocheraId, motivo, detalle || null)
      setEstado({ error: '', listo: r.mensaje })
    } catch (err) {
      setEstado({ error: err.message, listo: '' })
    }
  }

  if (estado.listo) return <p className="ayuda">{estado.listo}</p>
  if (!abierto) return <button className="boton boton-texto" onClick={() => setAbierto(true)}>Reportar este anuncio</button>
  return (
    <form className="bloque" onSubmit={enviar}>
      <h2>Reportar anuncio</h2>
      <label className="campo">
        <span>Motivo</span>
        <select value={motivo} onChange={(e) => setMotivo(e.target.value)}>
          {Object.entries(MOTIVOS).map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </label>
      <label className="campo">
        <span>Detalle (opcional)</span>
        <textarea rows={3} maxLength={600} value={detalle} onChange={(e) => setDetalle(e.target.value)} />
      </label>
      <Error>{estado.error}</Error>
      <div className="fila-botones">
        <button className="boton boton-primario">Enviar reporte</button>
        <button type="button" className="boton boton-texto" onClick={() => setAbierto(false)}>Cancelar</button>
      </div>
    </form>
  )
}

/** Ficha pública de una cochera: fotos, horarios, precio, mapa y reserva (US-09 a US-18). */
export default function CocheraDetalle() {
  const { id } = useParams()
  const { usuario, esArrendatario, esArrendador, esAdmin } = useAuth()
  const navegar = useNavigate()
  const [c, setC] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.cochera(id).then(setC).catch((e) => setError(e.message))
  }, [id])

  const escribir = async () => {
    try {
      const conversacion = await api.abrirConversacion(c.id)
      navegar(`/chat/${conversacion.id}`)
    } catch (err) {
      setError(err.message)
    }
  }

  if (!c) return error ? <Error>{error}</Error> : <p className="cargando">Cargando…</p>

  const fotos = c.fotos.map(urlFoto)
  const esDueno = usuario?.id === c.arrendador_id
  const puedeReservar = Boolean(usuario) && esArrendatario && !esDueno

  return (
    <div className="ficha">
      <div className="ficha-principal">
        <Galeria fotos={fotos} titulo={c.titulo} />

        <header className="ficha-cabecera">
          <h1>{c.titulo}</h1>
          <p className="tarjeta-lugar"><IconoUbicacion /> {c.ubicacion.direccion}, {c.ubicacion.distrito}</p>
          {c.ubicacion.referencia && <p className="ayuda">Referencia: {c.ubicacion.referencia}</p>}
          <p><Estrellas valor={c.calificacion} total={c.total_calificaciones} /></p>
        </header>

        <Caracteristicas c={c} />

        <section className="bloque">
          <h2>Descripción</h2>
          <p className="texto">{c.descripcion}</p>
        </section>

        <section className="bloque">
          <h2>Precios</h2>
          <TablaPrecios precioBase={c.precio_hora} tarifas={c.tarifas} />
        </section>

        <section className="bloque">
          <h2>Horarios disponibles</h2>
          <HorariosSemana disponibilidad={c.disponibilidad} />
          {c.ocupado.length > 0 && (
            <>
              <h3>Próximos horarios ya reservados</h3>
              <ul className="lista-simple">
                {c.ocupado.map((o) => <li key={o.inicio}>{rango(o.inicio, o.fin)}</li>)}
              </ul>
            </>
          )}
        </section>

        <section className="bloque">
          <h2>Ubicación</h2>
          <MapaPunto punto={{ lat: c.ubicacion.latitud, lng: c.ubicacion.longitud }} alto={240} />
        </section>

        <section className="bloque">
          <h2>Calificaciones y reseñas</h2>
          {c.total_calificaciones === 0
            ? <p className="ayuda">Esta cochera todavía no tiene reseñas. Las publican quienes ya la usaron.</p>
            : <>
                <p><Estrellas valor={c.calificacion} total={c.total_calificaciones} /></p>
                <Resenas resenas={c.resenas} />
              </>}
        </section>

        <TarjetaArrendador c={c} puedeContactar={Boolean(usuario) && !esDueno && esArrendatario} alContactar={escribir} />

        {usuario && !esDueno && <Reportar cocheraId={c.id} />}
      </div>

      <aside className="ficha-lateral">
        <div className="tarjeta-reserva" id="reservar">
          <p className="precio-grande"><strong>{soles(c.precio_hora)}</strong> <span>por hora</span></p>
          <p className="ayuda">
            Arrendador: <Link to={`/usuarios/${c.arrendador_id}`}>{c.arrendador_nombre}</Link>
            {c.arrendador_verificado && <span className="etiqueta etiqueta-ok">Verificado</span>}
          </p>
          {c.suspendida && (
            <p className="ayuda ayuda-alerta">Anuncio suspendido por moderación: {c.motivo_suspension}</p>
          )}

          {esDueno ? (
            <Link to={`/cocheras/${c.id}/editar`} className="boton boton-secundario boton-ancho">Editar mi cochera</Link>
          ) : !usuario ? (
            <>
              <p>Ingresa para reservar o escribirle al dueño.</p>
              <Link to="/ingresar" state={{ desde: `/cocheras/${c.id}` }} className="boton boton-primario boton-ancho">Ingresar para reservar</Link>
            </>
          ) : esArrendador || esAdmin ? (
            <p className="ayuda">{esAdmin ? 'Las cuentas de administración' : 'Las cuentas de arrendador'} no reservan cocheras.</p>
          ) : (
            <SolicitudReserva cochera={c} />
          )}

          {esArrendatario && !esDueno && (
            <button className="boton boton-texto boton-ancho" onClick={escribir}>Escribirle al dueño</button>
          )}
        </div>
      </aside>

      {puedeReservar && (
        <div className="barra-movil" role="region" aria-label="Acciones rápidas">
          <p><strong>{soles(c.precio_hora)}</strong> <small>por hora</small></p>
          <button type="button" className="boton boton-secundario" onClick={escribir}>Contactar</button>
          <a href="#reservar" className="boton boton-primario">Reservar</a>
        </div>
      )}
    </div>
  )
}
