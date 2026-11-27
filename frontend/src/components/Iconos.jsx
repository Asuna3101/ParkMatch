// Iconos en SVG, sin dependencias externas.
const base = { width: 22, height: 22, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
  strokeWidth: 1.9, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true }

export const IconoBuscar = () => (
  <svg {...base}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.600-3.600" /></svg>
)
export const IconoCochera = () => (
  <svg {...base}><path d="M3 21V9l9-6 9 6v12" /><path d="M7 21v-8h10v8" /><path d="M7 17h10" /></svg>
)
export const IconoReservas = () => (
  <svg {...base}><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 10h18" /></svg>
)
export const IconoChat = () => (
  <svg {...base}><path d="M21 12a8 8 0 0 1-11.800 7L4 20l1.100-4.400A8 8 0 1 1 21 12Z" /></svg>
)
export const IconoUbicacion = () => (
  <svg {...base} width="16" height="16"><path d="M12 21s7-6.200 7-11.500A7 7 0 0 0 5 9.500C5 14.800 12 21 12 21Z" /><circle cx="12" cy="9.500" r="2.500" /></svg>
)
export const IconoMira = () => (
  <svg {...base} width="18" height="18"><circle cx="12" cy="12" r="7" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3" /></svg>
)
export const IconoEnviar = () => (
  <svg {...base} width="20" height="20"><path d="M4 12 20 4l-6 16-3-7-7-1Z" /></svg>
)
export const IconoCampana = () => (
  <svg {...base}><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.300 21a1.940 1.940 0 0 0 3.400 0" /></svg>
)
export const IconoEscudo = () => (
  <svg {...base}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" /></svg>
)
export const IconoMoto = () => (
  <svg {...base} width="34" height="34"><circle cx="5.500" cy="16.500" r="3" /><circle cx="18.500" cy="16.500" r="3" /><path d="M5.500 16.500 9 10h5.500l2 3.500h2" /><path d="m14.500 10-1-3H11" /><path d="M9 16.500h5.500l-1.500-3" /></svg>
)
export const IconoAuto = () => (
  <svg {...base} width="34" height="34"><path d="M5 17H3.500v-4.500L5.800 8A2 2 0 0 1 7.600 7h8.800a2 2 0 0 1 1.800 1l2.300 4.500V17H19" /><path d="M3.500 12.500h17" /><circle cx="7.500" cy="17" r="2" /><circle cx="16.500" cy="17" r="2" /><path d="M9.500 17h5" /></svg>
)
export const IconoCamioneta = () => (
  <svg {...base} width="34" height="34"><path d="M2.500 17v-6h8V7.500h4.200l3 4.500h3.300v5H20" /><path d="M2.500 17H4.500" /><circle cx="7" cy="17.500" r="2" /><circle cx="17" cy="17.500" r="2" /><path d="M9 17.500h6" /></svg>
)
export const IconoFiltros = () => (
  <svg {...base} width="18" height="18"><path d="M4 6h16M7 12h10M10 18h4" /></svg>
)
export const IconoCerrar = () => (
  <svg {...base} width="14" height="14" strokeWidth="2.400"><path d="m6 6 12 12M18 6 6 18" /></svg>
)

// ---- ficha de cochera (RF-16)
export const IconoFlecha = ({ direccion = 'derecha' }) => (
  <svg {...base} width="20" height="20"><path d={direccion === 'derecha' ? 'm9 5 7 7-7 7' : 'm15 5-7 7 7 7'} /></svg>
)
export const IconoReloj = () => (
  <svg {...base} width="18" height="18"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
)
export const IconoRegla = () => (
  <svg {...base} width="18" height="18"><path d="m3 17 4 4L21 7l-4-4Z" /><path d="m7 13 2 2M10 10l2 2M13 7l2 2" /></svg>
)
export const IconoTecho = () => (
  <svg {...base} width="18" height="18"><path d="m3 11 9-7 9 7" /><path d="M5 10v10h14V10" /></svg>
)
export const IconoCheck = () => (
  <svg {...base} width="16" height="16" strokeWidth="2.400"><path d="m5 12 5 5L20 7" /></svg>
)
export const IconoVerificado = () => (
  <svg {...base} width="16" height="16"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" /><path d="m8.500 12 2.500 2.500 4.500-5" /></svg>
)
export const IconoCalendario = () => (
  <svg {...base} width="18" height="18"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 10h18" /></svg>
)
export const IconoTelefono = () => (
  <svg {...base} width="16" height="16"><path d="M5 4h4l2 5-2.500 1.500a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2Z" /></svg>
)

// ---- notificaciones (RF-18 a RF-20)
export const IconoMensaje = () => (
  <svg {...base} width="18" height="18"><path d="M21 12a8 8 0 0 1-11.800 7L4 20l1.100-4.400A8 8 0 1 1 21 12Z" /></svg>
)
export const IconoSolicitud = () => (
  <svg {...base} width="18" height="18"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 10h18M12 13v4M10 15h4" /></svg>
)
export const IconoAviso = () => (
  <svg {...base} width="18" height="18"><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.500v.01" /></svg>
)
