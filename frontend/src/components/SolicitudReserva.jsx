import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, ErrorApi } from '../api'
import { desglosarCosto, motivoVehiculo, resumenDuracion, validarSolicitud } from '../reservas'
import { useTiempoReal } from '../tiempo-real'
import { HORAS_FIN, HORAS_INICIO, TIPOS, duracion, fecha as fechaCorta, hhmm, hoyLima, isoLima, soles, sumarDias } from '../utils'
import { Error as MensajeError, Estado } from './Comunes'
import { IconoCheck, IconoReloj } from './Iconos'
import Modal from './Modal'

const aHoraServidor = (h) => (h === '24:00' ? '23:59' : h)
const MEDIOS = { acordado: 'Acordado con el dueño (efectivo o billetera)', tarjeta: 'Tarjeta (pago simulado)' }

/** Desglose del cobro: tramos, subtotales y total en soles peruanos. */
export function DesgloseCosto({ lineas, total, redondeo = 0, minutos }) {
  return (
    <div className="desglose">
      <ul>
        {lineas.map((l) => (
          <li key={`${l.desde}-${l.hasta}`}>
            <span>{l.desde} a {l.hasta} <small>({duracion(l.minutos)} × {soles(l.precioHora)}/h)</small></span>
            <strong>{soles(l.subtotal)}</strong>
          </li>
        ))}
        {Math.abs(redondeo) >= 0.005 && <li><span>Ajuste por redondeo</span><strong>{soles(redondeo)}</strong></li>}
      </ul>
      <p className="desglose-total"><span>Total · {duracion(minutos)}</span><strong>{soles(total)}</strong></p>
    </div>
  )
}

/** Flujo de reserva (RF-21): horario, vehículo, pago, resumen y envío de la solicitud. */
export default function SolicitudReserva({ cochera: c }) {
  const navegar = useNavigate()
  const { avisar } = useTiempoReal()
  const [form, setForm] = useState(() => ({ fecha: hoyLima(), hora: '', horaFin: '', vehiculo: '', medio: 'acordado', tarjeta: '' }))
  const [vehiculos, setVehiculos] = useState([])
  const [tarjetas, setTarjetas] = useState([])
  const [cotizacion, setCotizacion] = useState(null)
  const [cargandoCotizacion, setCargandoCotizacion] = useState(false)
  const [revisando, setRevisando] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [enviada, setEnviada] = useState(null)
  const [version, setVersion] = useState(0)   // sube cuando hay que volver a cotizar con el precio vigente

  useEffect(() => {
    api.perfil().then((p) => {
      setVehiculos(p.vehiculos)
      if (p.vehiculos.length === 1) setForm((f) => ({ ...f, vehiculo: String(p.vehiculos[0].id) }))
    }).catch(() => {})
    api.tarjetas().then(setTarjetas).catch(() => {})
  }, [])

  const vehiculo = vehiculos.find((v) => String(v.id) === form.vehiculo) ?? null
  const horasFin = useMemo(() => (form.hora ? HORAS_FIN.filter((h) => h > form.hora) : HORAS_FIN), [form.hora])
  const completo = Boolean(form.fecha && form.hora && form.horaFin)
  const problemas = useMemo(
    () => (completo ? validarSolicitud({ fecha: form.fecha, hora: form.hora, horaFin: form.horaFin, cochera: c, vehiculo }) : []),
    [completo, form.fecha, form.hora, form.horaFin, c, vehiculo])
  const estimacion = useMemo(
    () => (completo ? desglosarCosto(form.hora, form.horaFin, c.precio_hora, c.tarifas) : null),
    [completo, form.hora, form.horaFin, c.precio_hora, c.tarifas])

  // El servidor confirma el importe y la disponibilidad cada vez que cambia el horario o el vehículo.
  useEffect(() => {
    setCotizacion(null)
    if (!completo || problemas.length) return undefined
    let vigente = true
    setCargandoCotizacion(true)
    const espera = setTimeout(() => {
      api.cotizar(c.id, isoLima(form.fecha, form.hora), isoLima(form.fecha, aHoraServidor(form.horaFin)), form.vehiculo || null)
        .then((r) => { if (vigente) setCotizacion(r) })
        .catch((e) => { if (vigente) setCotizacion({ disponible: false, motivo: e.message }) })
        .finally(() => { if (vigente) setCargandoCotizacion(false) })
    }, 250)
    return () => { vigente = false; clearTimeout(espera) }
  }, [c.id, completo, problemas.length, form.fecha, form.hora, form.horaFin, form.vehiculo, version])  // eslint-disable-line react-hooks/exhaustive-deps

  const cambiar = (campos) => { setError(''); setForm((f) => ({ ...f, ...campos })) }
  const motivoTarjeta = form.medio === 'tarjeta' && !form.tarjeta ? 'Elige la tarjeta con la que vas a pagar.' : ''
  const motivoVehiculoAviso = vehiculo ? motivoVehiculo(c, vehiculo) : null
  const puedeRevisar = completo && !problemas.length && cotizacion?.disponible && !motivoTarjeta

  const abrirResumen = (e) => {
    e.preventDefault()
    if (!puedeRevisar) return setError(problemas[0] || cotizacion?.motivo || motivoTarjeta || 'Completa el horario.')
    setError('')
    setRevisando(true)
  }

  const enviar = async () => {
    setEnviando(true)
    setError('')
    try {
      const r = await api.solicitar(c.id, isoLima(form.fecha, form.hora), isoLima(form.fecha, aHoraServidor(form.horaFin)), form.medio,
        form.medio === 'tarjeta' ? Number(form.tarjeta) : null, vehiculo ? vehiculo.id : null, cotizacion.costo_total)
      setRevisando(false)
      setEnviada(r)
      avisar('Solicitud enviada. Te avisaremos cuando el dueño la responda.')
    } catch (err) {
      setRevisando(false)
      setError(err instanceof ErrorApi ? err.message : 'No pudimos enviar la solicitud.')
      setCotizacion(null)
      setVersion((v) => v + 1)
    } finally {
      setEnviando(false)
    }
  }

  if (enviada) {
    return (
      <div className="solicitud-enviada" role="status">
        <span className="solicitud-icono"><IconoCheck /></span>
        <h3>¡Solicitud enviada!</h3>
        <p>{fechaCorta(enviada.inicio)} · {resumenDuracion(form.hora, form.horaFin)}</p>
        <p>Estado: <Estado estado={enviada.estado} /></p>
        <p className="ayuda"><IconoReloj /> Estás a la espera de la respuesta de {c.arrendador_nombre}. El horario se bloquea solo cuando la acepta.</p>
        <button type="button" className="boton boton-primario boton-ancho" onClick={() => navegar(`/reservas?reserva=${enviada.id}`)}>Ver mi solicitud</button>
        <button type="button" className="boton boton-texto boton-ancho" onClick={() => { setEnviada(null); setForm((f) => ({ ...f, hora: '', horaFin: '' })) }}>Pedir otro horario</button>
      </div>
    )
  }

  const lineas = cotizacion?.desglose?.length
    ? cotizacion.desglose.map((l) => ({ ...l, precioHora: l.precio_hora }))
    : estimacion?.lineas ?? []

  return (
    <>
      <form onSubmit={abrirResumen} noValidate className="formulario-reserva">
        <label className="campo">
          <span>Día</span>
          <input type="date" value={form.fecha} min={hoyLima()} max={sumarDias(hoyLima(), 14)}
            onChange={(e) => cambiar({ fecha: e.target.value, horaFin: '' })} />
        </label>
        <div className="fila-campos">
          <label className="campo">
            <span>Llegada</span>
            <select value={form.hora} onChange={(e) => cambiar({ hora: e.target.value, horaFin: '' })}>
              <option value="">Elige</option>
              {HORAS_INICIO.map((h) => <option key={h} value={h}>{hhmm(h)}</option>)}
            </select>
          </label>
          <label className="campo">
            <span>Salida</span>
            <select value={form.horaFin} onChange={(e) => cambiar({ horaFin: e.target.value })} disabled={!form.hora}>
              <option value="">Elige</option>
              {horasFin.map((h) => <option key={h} value={h}>{hhmm(h)}</option>)}
            </select>
          </label>
        </div>

        <label className="campo">
          <span>Tu vehículo {vehiculos.length === 0 && <em>(opcional)</em>}</span>
          {vehiculos.length > 0 ? (
            <select value={form.vehiculo} onChange={(e) => cambiar({ vehiculo: e.target.value })}>
              <option value="">Sin indicar</option>
              {vehiculos.map((v) => <option key={v.id} value={v.id}>{v.placa} · {TIPOS[v.tipo]}{v.descripcion ? ` · ${v.descripcion}` : ''}</option>)}
            </select>
          ) : (
            <span className="ayuda">Registra tu vehículo en <Link to="/perfil">tu perfil</Link> para comprobar que cabe.</span>
          )}
        </label>
        {motivoVehiculoAviso && <p className="ayuda ayuda-alerta" role="alert">{motivoVehiculoAviso}</p>}

        {problemas.filter((p) => p !== motivoVehiculoAviso).map((p) => <p key={p} className="ayuda ayuda-alerta" role="alert">{p}</p>)}

        {completo && !problemas.length && (
          <div className="cotizacion-caja" aria-live="polite">
            {cargandoCotizacion && !cotizacion ? <p className="ayuda">Calculando el total…</p> : null}
            {cotizacion && !cotizacion.disponible && <p className="ayuda ayuda-alerta">{cotizacion.motivo}</p>}
            {(cotizacion?.disponible || (cargandoCotizacion && estimacion)) && estimacion && (
              <DesgloseCosto lineas={lineas} total={cotizacion?.disponible ? cotizacion.costo_total : estimacion.total}
                redondeo={cotizacion?.redondeo ?? 0} minutos={estimacion.minutos} />
            )}
          </div>
        )}

        <fieldset className="medio-pago">
          <legend>¿Cómo pagas?</legend>
          {Object.entries(MEDIOS).map(([valor, texto]) => (
            <label key={valor} className="casilla">
              <input type="radio" name="medio" value={valor} checked={form.medio === valor} onChange={() => cambiar({ medio: valor })} />
              <span>{texto}</span>
            </label>
          ))}
          {form.medio === 'tarjeta' && (
            tarjetas.length ? (
              <select value={form.tarjeta} onChange={(e) => cambiar({ tarjeta: e.target.value })} aria-label="Tarjeta">
                <option value="">Elige una tarjeta</option>
                {tarjetas.map((t) => <option key={t.id} value={t.id}>{t.marca} •••• {t.ultimos4} · {t.titular}</option>)}
              </select>
            ) : (
              <p className="ayuda">No tienes tarjetas guardadas. <Link to="/reservas">Agrégala en Mis reservas</Link>.</p>
            )
          )}
        </fieldset>

        <MensajeError>{error}</MensajeError>
        <button className="boton boton-primario boton-ancho" disabled={!puedeRevisar}>Revisar solicitud</button>
        <p className="ayuda">Antes de enviar verás un resumen. El dueño confirma la solicitud y el horario se bloquea solo cuando la acepta.</p>
      </form>

      {revisando && cotizacion && (
        <Modal titulo="Resumen de tu solicitud" alCerrar={() => setRevisando(false)} ocupado={enviando}
          acciones={(
            <>
              <button type="button" className="boton boton-texto" onClick={() => setRevisando(false)} disabled={enviando}>Volver</button>
              <button type="button" className="boton boton-primario" onClick={enviar} disabled={enviando}>{enviando ? 'Enviando…' : 'Confirmar y enviar'}</button>
            </>
          )}>
          <dl className="resumen-lista">
            <div><dt>Cochera</dt><dd>{c.titulo}</dd></div>
            <div><dt>Dirección</dt><dd>{c.ubicacion.direccion}, {c.ubicacion.distrito}</dd></div>
            <div><dt>Fecha</dt><dd>{fechaCorta(isoLima(form.fecha, form.hora))}</dd></div>
            <div><dt>Horario</dt><dd>{resumenDuracion(form.hora, form.horaFin)}</dd></div>
            <div><dt>Vehículo</dt><dd>{vehiculo ? `${vehiculo.placa} · ${TIPOS[vehiculo.tipo]}` : 'Sin indicar'}</dd></div>
            <div><dt>Pago</dt><dd>{MEDIOS[form.medio]}</dd></div>
          </dl>
          <DesgloseCosto lineas={cotizacion.desglose.map((l) => ({ ...l, precioHora: l.precio_hora }))} total={cotizacion.costo_total}
            redondeo={cotizacion.redondeo} minutos={cotizacion.minutos} />
          <p className="ayuda">Quedará como <strong>por confirmar</strong> hasta que {c.arrendador_nombre} la responda.</p>
        </Modal>
      )}
    </>
  )
}
