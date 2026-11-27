import { useEffect, useRef } from 'react'
import { IconoCerrar } from './Iconos'

/** Diálogo accesible: se cierra con Escape o al tocar fuera, y devuelve el foco al cerrar. */
export default function Modal({ titulo, children, acciones, alCerrar, ocupado = false }) {
  const caja = useRef(null)

  useEffect(() => {
    const anterior = document.activeElement
    caja.current?.focus()
    const teclas = (e) => { if (e.key === 'Escape' && !ocupado) alCerrar() }
    document.addEventListener('keydown', teclas)
    return () => {
      document.removeEventListener('keydown', teclas)
      anterior?.focus?.()
    }
  }, [alCerrar, ocupado])

  return (
    <div className="modal-fondo" onMouseDown={(e) => { if (e.target === e.currentTarget && !ocupado) alCerrar() }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={titulo} tabIndex={-1} ref={caja}>
        <header className="modal-cabecera">
          <h2>{titulo}</h2>
          <button type="button" className="modal-cerrar" onClick={alCerrar} disabled={ocupado} aria-label="Cerrar"><IconoCerrar /></button>
        </header>
        <div className="modal-cuerpo">{children}</div>
        {acciones && <footer className="modal-acciones">{acciones}</footer>}
      </div>
    </div>
  )
}
