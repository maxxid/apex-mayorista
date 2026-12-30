import { ref } from 'vue'

// Visitas de la semana en curso (lunes a domingo, hora del teléfono).
// `ultima_visita` viene del servidor; además cada venta, pedido o "no compró"
// se anota en el equipo, para que sin señal el cliente pase igual a "Visitados".
const CLAVE = 'apex-visitas-semana'

function leer() {
  try {
    const datos = JSON.parse(localStorage.getItem(CLAVE) || '{}')
    return datos && typeof datos === 'object' && !Array.isArray(datos) ? datos : {}
  } catch {
    return {}
  }
}

const marcas = ref(leer())

export function inicioSemana(hoy = new Date()) {
  const d = new Date(hoy)
  d.setHours(0, 0, 0, 0)
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
  return d
}

export function marcarVisita(clienteId, fecha = new Date().toISOString()) {
  if (clienteId == null) return
  const desde = inicioSemana().getTime()
  const vigentes = Object.entries(marcas.value).filter(([, f]) => new Date(f).getTime() >= desde)
  marcas.value = { ...Object.fromEntries(vigentes), [clienteId]: fecha }
  try {
    localStorage.setItem(CLAVE, JSON.stringify(marcas.value))
  } catch (e) {
    console.warn('No se pudo guardar la visita en el equipo', e)
  }
}

export function ultimaVisitaMs(c) {
  const fechas = [c?.ultima_visita, marcas.value[c?.id]].filter(Boolean).map(f => new Date(f).getTime())
  return Math.max(0, ...fechas.filter(Number.isFinite))
}

export function visitadoEstaSemana(c) {
  return ultimaVisitaMs(c) >= inicioSemana().getTime()
}

export function masRecientePrimero(a, b) {
  return ultimaVisitaMs(b) - ultimaVisitaMs(a)
}

export function textoVisita(c) {
  const ms = ultimaVisitaMs(c)
  if (!ms) return ''
  const hoy = new Date()
  hoy.setHours(0, 0, 0, 0)
  if (ms >= hoy.getTime()) return 'Visitado hoy'
  return `Visitado el ${new Date(ms).toLocaleDateString('es-AR', { weekday: 'long' })}`
}
