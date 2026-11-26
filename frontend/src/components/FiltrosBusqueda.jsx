import { IconoAuto, IconoCamioneta, IconoMoto } from './Iconos'
import {
  PRECIO_MAX, PRECIO_MIN, PRECIO_PASO, ajustarPrecio, ahoraLima, horasLlegada, horasSalida, sinTope, textoCompatibilidad,
  DIAS_ADELANTE, aMinutos, hayHorario, horarioCompleto,
} from '../filtros'
import { duracion, hhmm, soles, sumarDias } from '../utils'

const VEHICULOS = [
  { id: 'moto', nombre: 'Moto', Icono: IconoMoto },
  { id: 'auto', nombre: 'Auto', Icono: IconoAuto },
  { id: 'camioneta', nombre: 'Camioneta', Icono: IconoCamioneta },
]
const TECHOS = [
  { id: '', nombre: 'Indistinto' },
  { id: 'true', nombre: 'Techada' },
  { id: 'false', nombre: 'Descubierta' },
]

const pct = (v) => `${((v - PRECIO_MIN) / (PRECIO_MAX - PRECIO_MIN)) * 100}%`

/** Panel de filtros: precio (RF-13), horario (RF-14) y vehículo (RF-15). */
export default function FiltrosBusqueda({ filtros, errores, alCambiar, alLimpiar, hayActivos }) {
  const ahora = ahoraLima()
  const hoy = ahora.fecha
  const manana = sumarDias(hoy, 1)

  const cambiarPrecio = (cual) => (e) => alCambiar(ajustarPrecio(filtros, cual, e.target.value))

  // Al cambiar el día se descartan las horas que ya no sirven (p. ej. una llegada de hoy que ya pasó).
  const cambiarFecha = (fecha) => {
    const cambios = { fecha }
    if (filtros.hora && fecha && fecha === hoy && aMinutos(filtros.hora) <= ahora.minutos) {
      cambios.hora = ''
      cambios.horaFin = ''
    }
    alCambiar(cambios)
  }

  const minutos = horarioCompleto(filtros) && !errores.horario
    ? aMinutos(filtros.horaFin) - aMinutos(filtros.hora) : null

  return (
    <div className="filtros-panel" id="panel-filtros">
      {/* ---------------------------------------------------------- precio */}
      <fieldset className="filtro-grupo">
        <legend>Precio por hora</legend>
        <p className="precio-valores" aria-live="polite">
          <output>{soles(filtros.precioMin)}</output>
          <span aria-hidden="true">–</span>
          <output>{soles(filtros.precioMax)}{sinTope(filtros.precioMax) ? '+' : ''}</output>
        </p>
        <div className="rango-doble" style={{ '--desde': pct(filtros.precioMin), '--hasta': pct(filtros.precioMax) }}>
          <div className="rango-pista" />
          <input type="range" className="rango-mano" aria-label="Precio mínimo por hora"
            min={PRECIO_MIN} max={PRECIO_MAX} step={PRECIO_PASO} value={filtros.precioMin}
            aria-valuetext={soles(filtros.precioMin)}
            style={{ zIndex: filtros.precioMin > PRECIO_MAX / 2 ? 4 : 3 }}
            onChange={cambiarPrecio('precioMin')} />
          <input type="range" className="rango-mano" aria-label="Precio máximo por hora"
            min={PRECIO_MIN} max={PRECIO_MAX} step={PRECIO_PASO} value={filtros.precioMax}
            aria-valuetext={sinTope(filtros.precioMax) ? `${soles(PRECIO_MAX)} o más` : soles(filtros.precioMax)}
            style={{ zIndex: 3 }}
            onChange={cambiarPrecio('precioMax')} />
        </div>
        <div className="rango-extremos" aria-hidden="true"><span>{soles(PRECIO_MIN)}</span><span>{soles(PRECIO_MAX)}+</span></div>
        {errores.precio && <p className="mensaje-error" role="alert">{errores.precio}</p>}
      </fieldset>

      {/* ---------------------------------------------------------- vehículo */}
      <fieldset className="filtro-grupo">
        <legend>Mi vehículo</legend>
        <div className="vehiculos" role="radiogroup" aria-label="Tipo de vehículo">
          {VEHICULOS.map(({ id, nombre, Icono }) => (
            <button key={id} type="button" role="radio" aria-checked={filtros.tipo_vehiculo === id}
              className="vehiculo-opcion"
              onClick={() => alCambiar({ tipo_vehiculo: filtros.tipo_vehiculo === id ? '' : id })}>
              <Icono />
              <span>{nombre}</span>
            </button>
          ))}
        </div>
        <p className="ayuda">{textoCompatibilidad(filtros.tipo_vehiculo)}</p>

        <div className="medidas">
          <label className="campo">
            <span>Largo <em>(opcional)</em></span>
            <span className="con-unidad">
              <input inputMode="decimal" placeholder="Ej. 4.5" value={filtros.largo} aria-invalid={Boolean(errores.largo)}
                onChange={(e) => alCambiar({ largo: e.target.value })} />
              <b>m</b>
            </span>
          </label>
          <label className="campo">
            <span>Ancho <em>(opcional)</em></span>
            <span className="con-unidad">
              <input inputMode="decimal" placeholder="Ej. 1.9" value={filtros.ancho} aria-invalid={Boolean(errores.ancho)}
                onChange={(e) => alCambiar({ ancho: e.target.value })} />
              <b>m</b>
            </span>
          </label>
        </div>
        {errores.largo && <p className="mensaje-error" role="alert">{errores.largo}</p>}
        {errores.ancho && <p className="mensaje-error" role="alert">{errores.ancho}</p>}
        <p className="ayuda">Solo verás cocheras de al menos ese largo y ancho.</p>
      </fieldset>

      {/* ---------------------------------------------------------- techo */}
      <fieldset className="filtro-grupo">
        <legend>Techo</legend>
        <div className="segmentos" role="radiogroup" aria-label="Techo">
          {TECHOS.map((t) => (
            <button key={t.id} type="button" role="radio" aria-checked={filtros.techada === t.id}
              className="segmento" onClick={() => alCambiar({ techada: t.id })}>{t.nombre}</button>
          ))}
        </div>
      </fieldset>

      {/* ---------------------------------------------------------- horario */}
      <fieldset className="filtro-grupo">
        <legend>Disponibilidad horaria</legend>
        <div className="dia-rapido">
          <button type="button" className={`chip-filtro${filtros.fecha === hoy ? ' elegido' : ''}`}
            aria-pressed={filtros.fecha === hoy} onClick={() => cambiarFecha(hoy)}>Hoy</button>
          <button type="button" className={`chip-filtro${filtros.fecha === manana ? ' elegido' : ''}`}
            aria-pressed={filtros.fecha === manana} onClick={() => cambiarFecha(manana)}>Mañana</button>
          <input type="date" aria-label="Día" value={filtros.fecha} min={hoy} max={sumarDias(hoy, DIAS_ADELANTE)}
            onChange={(e) => cambiarFecha(e.target.value)} />
        </div>
        <div className="horas">
          <label className="campo">
            <span>Llegada</span>
            <select value={filtros.hora} onChange={(e) => alCambiar({ hora: e.target.value, horaFin: '' })}>
              <option value="">Hora</option>
              {horasLlegada(filtros.fecha, ahora).map((h) => <option key={h} value={h}>{hhmm(h)}</option>)}
            </select>
          </label>
          <label className="campo">
            <span>Salida</span>
            <select value={filtros.horaFin} disabled={!filtros.hora} onChange={(e) => alCambiar({ horaFin: e.target.value })}>
              <option value="">Hora</option>
              {horasSalida(filtros.hora).map((h) => <option key={h} value={h}>{hhmm(h)}</option>)}
            </select>
          </label>
        </div>
        {minutos != null && <p className="ayuda duracion-horario">Duración: <strong>{duracion(minutos)}</strong>. Solo cocheras libres en ese horario.</p>}
        {errores.horario && <p className="mensaje-error" role="alert">{errores.horario}</p>}
        {errores.aviso && <p className="ayuda">{errores.aviso}</p>}
        {hayHorario(filtros) && (
          <button type="button" className="boton boton-texto"
            onClick={() => alCambiar({ fecha: '', hora: '', horaFin: '' })}>Quitar horario</button>
        )}
      </fieldset>

      <div className="filtros-pie">
        <button type="button" className="boton boton-secundario" disabled={!hayActivos} onClick={alLimpiar}>Limpiar todos los filtros</button>
      </div>
    </div>
  )
}
