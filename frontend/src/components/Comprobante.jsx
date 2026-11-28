import { useEffect, useState } from 'react'
import { api } from '../api'
import { fechaHora, rango, soles } from '../utils'
import { Error, Estado } from './Comunes'
import Modal from './Modal'

const MEDIOS = { tarjeta: 'Tarjeta', efectivo: 'Efectivo', billetera: 'Billetera digital' }

/** Botón que abre el comprobante de pago de una reserva (US-28). */
export function BotonComprobante({ reservaId, children = 'Ver comprobante' }) {
  const [abierto, setAbierto] = useState(false)
  return (
    <>
      <button type="button" className="boton boton-texto" onClick={() => setAbierto(true)}>{children}</button>
      {abierto && <VerComprobante reservaId={reservaId} alCerrar={() => setAbierto(false)} />}
    </>
  )
}

function VerComprobante({ reservaId, alCerrar }) {
  const [c, setC] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.comprobante(reservaId).then(setC).catch((e) => setError(e.message))
  }, [reservaId])

  return (
    <Modal titulo="Comprobante de pago" alCerrar={alCerrar}
      acciones={(
        <>
          <button className="boton boton-texto" onClick={alCerrar}>Cerrar</button>
          {c && <button className="boton boton-primario" onClick={() => window.print()}>Imprimir o guardar PDF</button>}
        </>
      )}>
      <Error>{error}</Error>
      {!c && !error && <p className="ayuda">Cargando el comprobante…</p>}
      {c && (
        <div className="comprobante">
          <dl className="detalle-reserva">
            <div><dt>Número</dt><dd><strong>{c.numero}</strong></dd></div>
            <div><dt>Emitido</dt><dd>{fechaHora(c.emitido_en)}</dd></div>
            <div><dt>Cochera</dt><dd>{c.cochera_titulo} · {c.cochera_direccion}</dd></div>
            <div><dt>Horario</dt><dd>{rango(c.inicio, c.fin)}</dd></div>
            <div><dt>Arrendador</dt><dd>{c.arrendador_nombre}</dd></div>
            <div><dt>Arrendatario</dt><dd>{c.arrendatario_nombre}</dd></div>
            <div><dt>Medio de pago</dt><dd>{MEDIOS[c.medio] || c.medio}{c.referencia && ` · Operación ${c.referencia}`}</dd></div>
            <div><dt>Monto</dt><dd><strong>{soles(c.monto)}</strong></dd></div>
            <div><dt>Estado del pago</dt><dd><Estado estado={c.estado_pago} /></dd></div>
          </dl>
          <p className="ayuda">Pago registrado en la pasarela simulada de ParkMatch (modo de prueba). Este documento no tiene valor tributario.</p>
        </div>
      )}
    </Modal>
  )
}
