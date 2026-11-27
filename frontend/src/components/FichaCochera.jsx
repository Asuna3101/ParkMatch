import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { urlFoto } from '../api'
import { anteriorFoto, filasDePrecio, horarioSemanal, miembroDesde, siguienteFoto, vehiculosAdmitidos } from '../ficha'
import { TIPOS, soles } from '../utils'
import { Estrellas } from './Comunes'
import {
  IconoCalendario, IconoCerrar, IconoCheck, IconoFlecha, IconoRegla, IconoTecho,
  IconoTelefono, IconoVerificado,
} from './Iconos'

/** Galería con flechas, contador, miniaturas y vista ampliada (RF-16). */
export function Galeria({ fotos, titulo }) {
  const [indice, setIndice] = useState(0)
  const [ampliada, setAmpliada] = useState(false)
  const total = fotos.length
  const ir = useCallback((fn) => setIndice((i) => fn(i, total)), [total])

  useEffect(() => {
    if (!ampliada) return undefined
    const teclas = (e) => {
      if (e.key === 'Escape') setAmpliada(false)
      if (e.key === 'ArrowRight') ir(siguienteFoto)
      if (e.key === 'ArrowLeft') ir(anteriorFoto)
    }
    document.addEventListener('keydown', teclas)
    return () => document.removeEventListener('keydown', teclas)
  }, [ampliada, ir])

  if (!total) return <div className="galeria galeria-vacia">Esta cochera aún no tiene fotos.</div>

  return (
    <div className="galeria">
      <div className="galeria-escenario">
        <button type="button" className="galeria-foto" onClick={() => setAmpliada(true)} aria-label="Ampliar foto">
          <img src={fotos[indice]} alt={`${titulo}, foto ${indice + 1} de ${total}`} />
        </button>
        {total > 1 && (
          <>
            <button type="button" className="galeria-flecha izquierda" onClick={() => ir(anteriorFoto)} aria-label="Foto anterior"><IconoFlecha direccion="izquierda" /></button>
            <button type="button" className="galeria-flecha derecha" onClick={() => ir(siguienteFoto)} aria-label="Foto siguiente"><IconoFlecha /></button>
            <span className="galeria-contador" aria-hidden="true">{indice + 1} / {total}</span>
          </>
        )}
      </div>
      {total > 1 && (
        <div className="galeria-miniaturas">
          {fotos.map((f, i) => (
            <button key={f} type="button" className={i === indice ? 'activa' : ''} onClick={() => setIndice(i)} aria-label={`Ver foto ${i + 1}`}>
              <img src={f} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
      {ampliada && (
        <div className="visor" role="dialog" aria-modal="true" aria-label="Fotos de la cochera" onClick={() => setAmpliada(false)}>
          <button type="button" className="visor-cerrar" onClick={() => setAmpliada(false)} aria-label="Cerrar"><IconoCerrar /></button>
          {total > 1 && <button type="button" className="galeria-flecha izquierda" onClick={(e) => { e.stopPropagation(); ir(anteriorFoto) }} aria-label="Foto anterior"><IconoFlecha direccion="izquierda" /></button>}
          <img src={fotos[indice]} alt={`${titulo}, foto ${indice + 1}`} onClick={(e) => e.stopPropagation()} />
          {total > 1 && <button type="button" className="galeria-flecha derecha" onClick={(e) => { e.stopPropagation(); ir(siguienteFoto) }} aria-label="Foto siguiente"><IconoFlecha /></button>}
        </div>
      )}
    </div>
  )
}

/** Cuadrícula de características: tipo, dimensiones, cobertura y vehículos admitidos. */
export function Caracteristicas({ c }) {
  const admitidos = vehiculosAdmitidos(c.tipo_vehiculo).map((t) => TIPOS[t]).join(', ')
  return (
    <ul className="caracteristicas">
      <li><IconoRegla /><span><strong>{c.largo_m} × {c.ancho_m} m</strong><small>Largo × ancho</small></span></li>
      <li><IconoTecho /><span><strong>{c.techada ? 'Techada' : 'Descubierta'}</strong><small>Cobertura</small></span></li>
      <li><IconoCheck /><span><strong>Cochera para {TIPOS[c.tipo_vehiculo]?.toLowerCase()}</strong><small>Admite: {admitidos}</small></span></li>
    </ul>
  )
}

/** Precios por franja: tarifa base y tarifas diferenciadas. */
export function TablaPrecios({ precioBase, tarifas }) {
  return (
    <ul className="precios">
      {filasDePrecio(precioBase, tarifas).map((f) => (
        <li key={f.clave}><span>{f.etiqueta}</span><strong>{soles(f.precio)} <small>por hora</small></strong></li>
      ))}
    </ul>
  )
}

/** Disponibilidad semanal, con los siete días siempre visibles. */
export function HorariosSemana({ disponibilidad }) {
  return (
    <ul className="semana">
      {horarioSemanal(disponibilidad).map((d) => (
        <li key={d.dia} className={d.disponible ? '' : 'sin-horario'}>
          <span>{d.nombre}</span>
          <strong>{d.disponible ? d.tramos.join(' · ') : 'No disponible'}</strong>
        </li>
      ))}
    </ul>
  )
}

/** Tarjeta con quién alquila el espacio: reputación, verificación y antigüedad. */
export function TarjetaArrendador({ c, alContactar, puedeContactar }) {
  return (
    <section className="bloque arrendador" aria-labelledby="titulo-arrendador">
      <h2 id="titulo-arrendador">Sobre el arrendador</h2>
      <div className="arrendador-fila">
        <span className="avatar avatar-grande">
          {c.arrendador_foto ? <img src={urlFoto(c.arrendador_foto)} alt="" /> : c.arrendador_nombre.slice(0, 1).toUpperCase()}
        </span>
        <div>
          <p className="arrendador-nombre">
            <Link to={`/usuarios/${c.arrendador_id}`}>{c.arrendador_nombre}</Link>
            {c.arrendador_verificado && <span className="etiqueta etiqueta-ok"><IconoVerificado /> Identidad verificada</span>}
          </p>
          <p className="ayuda">
            <Estrellas valor={c.arrendador_calificacion ?? null} total={c.arrendador_total_calificaciones} />
          </p>
          {c.arrendador_miembro_desde && <p className="ayuda"><IconoCalendario /> {miembroDesde(c.arrendador_miembro_desde)}</p>}
          {c.arrendador_telefono && <p className="ayuda"><IconoTelefono /> {c.arrendador_telefono}</p>}
        </div>
      </div>
      {puedeContactar && <button type="button" className="boton boton-secundario" onClick={alContactar}>Contactar al arrendador</button>}
    </section>
  )
}
