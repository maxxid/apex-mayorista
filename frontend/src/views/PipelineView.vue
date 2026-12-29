<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc, formatDateShort as fd } from '@/composables/useUtils'
import { useScrollLock } from '@/composables/useScrollLock'
import { useAuthStore } from '@/stores/auth'

const toast = useToastStore()
const router = useRouter()

const columnas = ref([])
const resumen = ref({
  total: 0, abiertos: 0, monto_abierto: 0, atrasados: 0,
  en_ruta: 0, monto_en_ruta: 0, entregados: 0, monto_entregado: 0, anulados: 0,
})
const cargando = ref(true)
const actualizando = ref(false)

const filtro = ref('all')
const search = ref('')
const zonaId = ref('')
const zonas = ref([])

const FILTROS = [
  { key: 'all', label: 'Todos' },
  { key: 'mine', label: 'Míos' },
  { key: 'atrasados', label: 'Atrasados' },
  { key: 'colgados', label: 'Colgados' },
]

const ESTADO_META = {
  BORRADOR: {
    dot: 'bg-slate-400',
    badge: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
    header: 'text-slate-600 dark:text-slate-300',
  },
  CONFIRMADO: {
    dot: 'bg-sky-500',
    badge: 'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
    header: 'text-sky-700 dark:text-sky-300',
  },
  PREPARADO: {
    dot: 'bg-amber-500',
    badge: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
    header: 'text-amber-700 dark:text-amber-300',
  },
  EN_RUTA: {
    dot: 'bg-blue-600',
    badge: 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300',
    header: 'text-blue-700 dark:text-blue-300',
  },
  REPROGRAMADO: {
    dot: 'bg-violet-500',
    badge: 'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300',
    header: 'text-violet-700 dark:text-violet-300',
  },
  ENTREGADO: {
    dot: 'bg-emerald-500',
    badge: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
    header: 'text-emerald-700 dark:text-emerald-300',
  },
  RECHAZADO: {
    dot: 'bg-rose-500',
    badge: 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300',
    header: 'text-rose-700 dark:text-rose-300',
  },
  ANULADO: {
    dot: 'bg-slate-500',
    badge: 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400',
    header: 'text-slate-500 dark:text-slate-400',
  },
}

const TRANSICIONES = {
  BORRADOR: [
    { estado: 'CONFIRMADO', label: 'Confirmar pedido', icon: 'fa-check' },
    { estado: 'ANULADO', label: 'Descartar pedido', icon: 'fa-trash-can', danger: true },
  ],
  CONFIRMADO: [
    { estado: 'PREPARADO', label: 'Marcar preparado', icon: 'fa-box-open' },
    { estado: 'ANULADO', label: 'Descartar pedido', icon: 'fa-trash-can', danger: true },
  ],
  PREPARADO: [
    { estado: 'CONFIRMADO', label: 'Volver a confirmado', icon: 'fa-rotate-left' },
    { estado: 'ANULADO', label: 'Descartar pedido', icon: 'fa-trash-can', danger: true },
  ],
}

const ESTADO_LABELS = {
  BORRADOR: 'Nuevo',
  CONFIRMADO: 'Confirmado',
  PREPARADO: 'Preparado',
  EN_RUTA: 'En ruta',
  REPROGRAMADO: 'Reprogramado',
  ENTREGADO: 'Entregado',
  RECHAZADO: 'Rechazado',
  ANULADO: 'Anulado',
}

// Gesto táctil (y mouse en pantallas angostas): deslizar a la derecha confirma
// (o pasa a la siguiente etapa) y a la izquierda descarta. En el tablero ancho
// de escritorio sigue el arrastrar y soltar nativo entre columnas.
const SWIPE = {
  BORRADOR: {
    derecha: { estado: 'CONFIRMADO', label: 'Confirmar', icon: 'fa-check' },
    izquierda: { estado: 'ANULADO', label: 'Descartar', icon: 'fa-trash-can' },
  },
  CONFIRMADO: {
    derecha: { estado: 'PREPARADO', label: 'Preparar', icon: 'fa-box-open' },
    izquierda: { estado: 'ANULADO', label: 'Descartar', icon: 'fa-trash-can' },
  },
  PREPARADO: {
    izquierda: { estado: 'ANULADO', label: 'Descartar', icon: 'fa-trash-can' },
  },
}
const SWIPE_UMBRAL = 72
const SWIPE_MAX = 112

const ACCIONES_LOTE = {
  confirmar_todos: 'Confirmar todo',
  confirmar_con_stock: 'Confirmar solo stock disponible',
  descartar_todos: 'Descartar todo',
}

const PAGO_LABEL = {
  ANTICIPADO: 'Anticipado',
  CONTRA_ENTREGA: 'Contra entrega',
  CUENTA_CORRIENTE: 'Cuenta corriente',
}
const ORIGEN_LABEL = {
  PREVENTA: 'Preventa',
  AUTOVENTA: 'Autoventa',
  ONLINE: 'Online',
  TELEFONO: 'Teléfono',
  MOSTRADOR: 'Mostrador',
}
const REPARTO_ESTADO_LABEL = {
  PLANIFICADO: 'Planificado',
  EN_PREPARACION: 'En preparación',
  CARGADO: 'Cargado',
  EN_RUTA: 'En ruta',
  CERRADO: 'Cerrado',
}

// Estado de interacción
const arrastrando = ref(null)
const dragOver = ref(null)
const menuId = ref(null)
const menuColumna = ref(null)
const ejecutando = ref(false)

// Pantallas angostas (< 1024px): una columna por vez con pestañas, para que el
// swipe horizontal de las tarjetas no pelee con el scroll del tablero.
const esAngosto = ref(typeof window !== 'undefined' ? window.matchMedia('(max-width: 1023px)').matches : false)
const columnaActiva = ref('BORRADOR')
let mqAngosto = null

const ejecutandoLote = ref(false)
const loteColumna = ref(null)
const showDescartarLote = ref(false)
const loteTarget = ref(null)
const showResultadoLote = ref(false)
const resultadoLote = ref(null)
const marcandoRemito = ref(false)
const generandoPdf = ref(false)
const pdfColumna = ref(null)

// Swipe de tarjetas
const swipe = ref(null)
let suprimirClickHasta = 0

const showDetalle = ref(false)
const detalle = ref(null)
const cargandoDetalle = ref(false)

const showWarnings = ref(false)
const warnings = ref([])
const confirmPendiente = ref(null)

const showAnular = ref(false)
const anularTarget = ref(null)
const motivoAnular = ref('')

let searchTimer = null

function labelEstado(estado) {
  return ESTADO_LABELS[estado] || (estado ? String(estado).replace('_', ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase()) : '')
}

const columnasVisibles = computed(() => {
  if (!esAngosto.value) return columnas.value
  return columnas.value.filter(c => c.estado === columnaActiva.value)
})

function onMqAngosto(e) {
  esAngosto.value = e.matches
  swipe.value = null
}

watch(columnas, (cols) => {
  if (cols.length && !cols.some(c => c.estado === columnaActiva.value)) {
    columnaActiva.value = cols[0].estado
  }
})

// ── Overlays: bloqueo de scroll de fondo y botón atrás de Android ────────
// Mientras el detalle o un modal están abiertos no se scrollea la pantalla de
// atrás (el panel de detalle tiene su propio scroll con overscroll-contain).
const overlayAbierto = computed(() =>
  showDetalle.value || showWarnings.value || showAnular.value || showDescartarLote.value || showResultadoLote.value
)
useScrollLock(overlayAbierto)

// Cada overlay abierto deja una entrada en el historial (misma URL): el botón
// atrás de Android cierra primero el overlay de arriba (modal, o el detalle)
// en vez de irse de la pantalla. Al cerrar con la X/backdrop se saca también
// esa entrada para no ensuciar el historial.
const OVERLAY_ESTADO = '__pipelineOverlay'
const pilaOverlays = []
let ignorarPopstate = 0
let cerrandoDesdeAtras = false
let ignorarWatchOverlays = false

const overlaysVisibles = computed(() => [
  showDetalle.value && 'detalle',
  showWarnings.value && 'warnings',
  showAnular.value && 'anular',
  showDescartarLote.value && 'descartarLote',
  showResultadoLote.value && 'resultadoLote',
].filter(Boolean))

function cerrarOverlayUI(nombre) {
  if (nombre === 'detalle') {
    showDetalle.value = false
    detalle.value = null
  } else if (nombre === 'warnings') {
    showWarnings.value = false
    confirmPendiente.value = null
    warnings.value = []
  } else if (nombre === 'anular') {
    showAnular.value = false
    anularTarget.value = null
    motivoAnular.value = ''
  } else if (nombre === 'descartarLote') {
    showDescartarLote.value = false
    loteTarget.value = null
  } else if (nombre === 'resultadoLote') {
    showResultadoLote.value = false
  }
}

watch(overlaysVisibles, (abiertos) => {
  if (ignorarWatchOverlays) return
  if (abiertos.length > pilaOverlays.length) {
    for (let i = pilaOverlays.length; i < abiertos.length; i++) {
      pilaOverlays.push(abiertos[i])
      try {
        window.history.pushState(
          { ...(window.history.state || {}), [OVERLAY_ESTADO]: pilaOverlays.length },
          ''
        )
      } catch { /* historial no disponible */ }
    }
  } else if (abiertos.length < pilaOverlays.length) {
    const removidos = pilaOverlays.length - abiertos.length
    pilaOverlays.length = abiertos.length
    if (!cerrandoDesdeAtras) {
      for (let i = 0; i < removidos; i++) {
        ignorarPopstate += 1
        try { window.history.back() } catch { ignorarPopstate -= 1 }
      }
    }
  }
}, { flush: 'sync' })

function onPopStatePipeline() {
  if (ignorarPopstate > 0) {
    ignorarPopstate -= 1
    return
  }
  if (!pilaOverlays.length) return
  const nombre = pilaOverlays[pilaOverlays.length - 1]
  cerrandoDesdeAtras = true
  try {
    cerrarOverlayUI(nombre)
  } finally {
    cerrandoDesdeAtras = false
  }
}

// Navegación a otra pantalla desde un overlay: se cierran todos sin tocar el
// historial; quien navega reemplaza la entrada del overlay (ver irAHojaRuta).
function cerrarOverlaysParaNavegar() {
  ignorarWatchOverlays = true
  try {
    for (const nombre of ['resultadoLote', 'descartarLote', 'anular', 'warnings', 'detalle']) {
      cerrarOverlayUI(nombre)
    }
  } finally {
    pilaOverlays.length = 0
    ignorarWatchOverlays = false
  }
  // Limpia la marca del overlay del estado actual para que la navegación que
  // viene (router.replace) no la arrastre a la pantalla siguiente.
  try {
    const estado = { ...(window.history.state || {}) }
    delete estado[OVERLAY_ESTADO]
    window.history.replaceState(estado, '')
  } catch { /* historial no disponible */ }
}

function meta(estado) {
  return ESTADO_META[estado] || ESTADO_META.BORRADOR
}

function movimientos(estado) {
  return TRANSICIONES[estado] || []
}

function puedeMover(actual, destino) {
  return movimientos(actual).some(m => m.estado === destino)
}

function pagosLabel(v) {
  return PAGO_LABEL[v] || v || '—'
}

function origenLabel(v) {
  return ORIGEN_LABEL[v] || v || '—'
}

function labelRepartoEstado(v) {
  return REPARTO_ESTADO_LABEL[v] || v || ''
}

function hoyAr() {
  return new Date().toLocaleDateString('sv', { timeZone: 'America/Argentina/Buenos_Aires' })
}

function diaRelativo(dia) {
  if (!dia) return ''
  const hoy = hoyAr()
  if (dia === hoy) return 'Hoy'
  const d = new Date(`${dia}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  if (dia === d.toISOString().slice(0, 10)) return 'Mañana'
  return ''
}

function textoEntrega(p) {
  const dia = p.fecha_entrega_dia || (p.fecha_entrega ? String(p.fecha_entrega).slice(0, 10) : null)
  if (!dia) return 'Sin fecha'
  return diaRelativo(dia) || fd(dia)
}

function esHoyEntrega(p) {
  const dia = p.fecha_entrega_dia || (p.fecha_entrega ? String(p.fecha_entrega).slice(0, 10) : null)
  return dia && dia === hoyAr()
}

function mensajeNoPermitido(actual, nuevo) {
  if (nuevo === 'EN_RUTA') return 'El paso a En ruta se gestiona desde Repartos u Hoja de Ruta.'
  if (['ENTREGADO', 'RECHAZADO', 'REPROGRAMADO'].includes(nuevo)) {
    return `El paso a ${labelEstado(nuevo)} se gestiona desde Repartos u Hoja de Ruta.`
  }
  if (['ENTREGADO', 'RECHAZADO', 'ANULADO'].includes(actual)) {
    return `El pedido ya está ${labelEstado(actual)} y no se puede mover.`
  }
  return 'Ese movimiento no está permitido en el pipeline.'
}

function _data(resp) {
  return resp && Array.isArray(resp.columnas) ? resp : (resp?.data || resp)
}

let cargaActual = 0

async function cargar(silencioso = false, sinAvisar = false) {
  const carga = ++cargaActual
  if (silencioso) actualizando.value = true
  else cargando.value = true
  try {
    const params = { filtro: filtro.value }
    if (zonaId.value) params.zona_id = zonaId.value
    if (search.value.trim()) params.search = search.value.trim()
    const resp = await api.get('/api/pedidos/pipeline', params)
    if (carga !== cargaActual) return // ya se pidió otra más nueva
    const data = _data(resp)
    columnas.value = data?.columnas || []
    resumen.value = { ...resumen.value, ...(data?.resumen || {}) }
  } catch (e) {
    if (carga === cargaActual && !sinAvisar) {
      toast.error(e?.data?.detail || e?.message || 'No se pudo cargar el pipeline')
    }
  } finally {
    if (carga === cargaActual) {
      cargando.value = false
      actualizando.value = false
    }
  }
}

// Los pedidos entran desde la calle: el tablero se actualiza solo mientras
// nadie lo está usando.
let refresco = null
function refrescarSolo() {
  if (document.hidden || cargando.value || actualizando.value) return
  if (ejecutando.value || ejecutandoLote.value || generandoPdf.value) return
  if (overlayAbierto.value || menuId.value || menuColumna.value || arrastrando.value || swipe.value) return
  cargar(true, true)
}

async function cargarZonas() {
  try {
    const r = await api.get('/api/zonas', { solo_activas: true })
    zonas.value = Array.isArray(r) ? r : (r?.data || [])
  } catch { /* el filtro de zona es opcional */ }
}

function cerrarMenu() {
  menuId.value = null
  menuColumna.value = null
}

function toggleMenu(e, id) {
  e.stopPropagation()
  menuColumna.value = null
  menuId.value = menuId.value === id ? null : id
}

function toggleMenuColumna(e, estado) {
  e.stopPropagation()
  menuId.value = null
  menuColumna.value = menuColumna.value === estado ? null : estado
}

function onDragStart(e, pedido, estado) {
  if (!movimientos(estado).length || esAngosto.value) {
    e.preventDefault()
    return
  }
  arrastrando.value = { pedido, estado }
  swipe.value = null
  menuId.value = null
  menuColumna.value = null
  try {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(pedido.id))
  } catch { /* algunos navegadores viejos */ }
}

function onDragEnd() {
  arrastrando.value = null
  dragOver.value = null
}

function onDragOver(e, estado) {
  if (!arrastrando.value) return
  e.preventDefault()
  dragOver.value = estado
  try { e.dataTransfer.dropEffect = 'move' } catch { /* noop */ }
}

function onDragLeave(estado) {
  if (dragOver.value === estado) dragOver.value = null
}

function onDrop(e, estado) {
  e.preventDefault()
  const drag = arrastrando.value
  arrastrando.value = null
  dragOver.value = null
  if (!drag || drag.estado === estado) return
  intentarMover(drag.pedido, estado)
}

// ── Swipe de tarjetas ───────────────────────────────────────────────────
function swipeAccion(estado, direccion) {
  return (SWIPE[estado] || {})[direccion] || null
}

function swipeHabilitadoCard(p) {
  return Boolean(swipeAccion(p.estado, 'derecha') || swipeAccion(p.estado, 'izquierda'))
}

function onSwipeStart(e, p) {
  if (ejecutando.value || ejecutandoLote.value || generandoPdf.value) return
  if (!swipeHabilitadoCard(p)) return
  if (e.pointerType === 'mouse') {
    if (e.button !== 0) return
    // En el tablero ancho el mouse usa arrastrar y soltar entre columnas.
    if (!esAngosto.value) return
  }
  if (e.target?.closest?.('button')) return
  menuId.value = null
  menuColumna.value = null
  swipe.value = {
    id: p.id,
    pedido: p,
    startX: e.clientX,
    startY: e.clientY,
    dx: 0,
    axis: null,
    pointerId: e.pointerId,
    umbral: false,
  }
}

function onSwipeMove(e, p) {
  const s = swipe.value
  if (!s || s.id !== p.id || s.pointerId !== e.pointerId) return
  const dx = e.clientX - s.startX
  const dy = e.clientY - s.startY
  if (!s.axis) {
    if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return
    s.axis = Math.abs(dx) >= Math.abs(dy) * 1.15 ? 'x' : 'y'
    if (s.axis === 'x') {
      try { e.currentTarget?.setPointerCapture?.(e.pointerId) } catch { /* puntero sintético */ }
    }
  }
  if (s.axis !== 'x') return
  if (e.cancelable) e.preventDefault()
  const accion = swipeAccion(p.estado, dx > 0 ? 'derecha' : 'izquierda')
  if (!accion) {
    s.dx = 0
    return
  }
  s.dx = Math.max(-SWIPE_MAX, Math.min(SWIPE_MAX, dx))
  const paso = Math.abs(s.dx) >= SWIPE_UMBRAL
  if (paso && !s.umbral) {
    try { navigator.vibrate?.(12) } catch { /* sin vibración */ }
  }
  s.umbral = paso
}

function onSwipeEnd(e, p) {
  const s = swipe.value
  if (!s || s.id !== p.id || s.pointerId !== e.pointerId) return
  const { dx, axis } = s
  swipe.value = null
  if (axis !== 'x') return
  suprimirClickHasta = Date.now() + 350
  if (Math.abs(dx) < SWIPE_UMBRAL) return
  const accion = swipeAccion(p.estado, dx > 0 ? 'derecha' : 'izquierda')
  if (!accion) return
  intentarMover(p, accion.estado)
}

function onSwipeCancel(e, p) {
  const s = swipe.value
  if (!s || s.id !== p.id) return
  swipe.value = null
}

function swipeStyle(p) {
  const s = swipe.value
  if (!s || s.id !== p.id || s.axis !== 'x') return null
  return { transform: `translateX(${s.dx}px)`, transition: 'none' }
}

function onCardClick(p) {
  if (Date.now() < suprimirClickHasta) return
  abrirDetalle(p)
}

// ── Acciones en lote de la columna Nuevos ───────────────────────────────
function pedirDescartarLote(col) {
  if (ejecutandoLote.value || generandoPdf.value) return
  cerrarMenu()
  loteTarget.value = col
  showDescartarLote.value = true
}

// ── PDF de pedidos confirmados ──────────────────────────────────────────
// Los tickets de todos los pedidos de la columna Confirmado en un PDF (con o
// sin página de resumen). Al generarlo, el backend los pasa a Preparado.
function _errorPdf(e) {
  const detalle = e?.data?.detail
  if (typeof detalle === 'string') {
    try {
      const parsed = JSON.parse(detalle)
      if (parsed?.detail) return String(parsed.detail)
    } catch { /* texto plano */ }
    return detalle
  }
  return e?.message || 'No se pudo generar el PDF'
}

function _descargarPdf(blob, nombre) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = nombre
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => window.URL.revokeObjectURL(url), 1000)
}

// Con `reimprimir` son los ya preparados: se vuelve a bajar el papel y no
// cambian de estado (por si falló la descarga o se perdió el remito).
async function generarPdfConfirmados(col, incluirResumen = false, reimprimir = false) {
  if (generandoPdf.value || ejecutando.value || ejecutandoLote.value) return
  cerrarMenu()
  const ids = (col?.pedidos || []).map(p => p.id)
  if (!ids.length) return
  generandoPdf.value = true
  pdfColumna.value = col?.estado || null
  try {
    const blob = await api.request(
      'POST',
      '/api/pedidos/pipeline/pdf',
      { pedido_ids: ids, incluir_resumen: !!incluirResumen, reimprimir },
      null,
      { responseType: 'blob' },
    )
    const ahora = new Date()
    const dos = (n) => String(n).padStart(2, '0')
    const marca = `${ahora.getFullYear()}${dos(ahora.getMonth() + 1)}${dos(ahora.getDate())}_${dos(ahora.getHours())}${dos(ahora.getMinutes())}`
    const base = reimprimir ? 'pedidos_preparados' : 'pedidos_confirmados'
    const nombre = `${incluirResumen ? `${base}_resumen` : base}_${marca}.pdf`
    _descargarPdf(blob, nombre)
    const incluidos = Number(blob.cabeceras?.get('X-Pedidos-Incluidos') || ids.length)
    const omitidos = Number(blob.cabeceras?.get('X-Pedidos-Omitidos') || 0)
    await cargar(true)
    if (showDetalle.value && detalle.value?.id) {
      await abrirDetalle({ id: detalle.value.id }, true)
    }
    toast.success(
      `${incluirResumen ? 'PDF con resumen generado' : 'PDF generado'} · ${incluidos} pedido(s) ${reimprimir ? 'impresos de nuevo' : 'pasaron a Preparado'}`
    )
    if (omitidos) toast.info(`${omitidos} pedido(s) cambiaron mientras tanto y no están en el PDF`)
  } catch (e) {
    // El pedido puede haber quedado preparado aunque el archivo no haya llegado.
    toast.error(`${_errorPdf(e)}. Si los pedidos ya figuran en Preparado, volvé a imprimirlos desde ahí.`)
    cargar(true, true)
  } finally {
    generandoPdf.value = false
    pdfColumna.value = null
  }
}

function cerrarDescartarLote() {
  showDescartarLote.value = false
  loteTarget.value = null
}

async function confirmarDescartarLote() {
  const col = loteTarget.value
  showDescartarLote.value = false
  loteTarget.value = null
  if (col) await ejecutarLote('descartar_todos', col)
}

async function ejecutarLote(accion, col) {
  if (ejecutandoLote.value || generandoPdf.value) return
  cerrarMenu()
  const ids = (col?.pedidos || []).map(p => p.id)
  if (!ids.length) return
  ejecutandoLote.value = true
  loteColumna.value = col?.estado || null
  try {
    const resp = await api.post('/api/pedidos/pipeline/lote', { accion, pedido_ids: ids })
    const data = (resp && !Array.isArray(resp) && typeof resp === 'object' && 'confirmados' in resp)
      ? resp
      : (resp?.data || resp || {})
    await cargar(true)
    if (showDetalle.value && detalle.value?.id) {
      await abrirDetalle({ id: detalle.value.id }, true)
    }
    const titulo = ACCIONES_LOTE[accion] || 'Acción en lote'
    const partes = []
    if (Number(data.confirmados) > 0) partes.push(`${data.confirmados} confirmado(s)`)
    if (Number(data.descartados) > 0) partes.push(`${data.descartados} descartado(s)`)
    if ((data.omitidos || []).length) partes.push(`${data.omitidos.length} omitido(s)`)
    const resumen = partes.join(' · ') || 'Sin cambios'
    if ((data.omitidos || []).length || (data.con_warnings || []).length) {
      resultadoLote.value = {
        titulo,
        resumen,
        omitidos: data.omitidos || [],
        con_warnings: data.con_warnings || [],
      }
      showResultadoLote.value = true
    } else if (Number(data.confirmados) || Number(data.descartados)) {
      toast.success(`${titulo}: ${resumen}`)
    }
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo aplicar la acción en lote')
  } finally {
    ejecutandoLote.value = false
    loteColumna.value = null
  }
}

async function toggleRemitoImpreso(p) {
  if (!p || marcandoRemito.value) return
  marcandoRemito.value = true
  const nuevo = !p.remito_impreso
  try {
    const resp = await api.post(`/api/pedidos/${p.id}/remito-impreso`, { impreso: nuevo })
    const data = resp?.pedido || resp?.data?.pedido || resp?.data || resp
    const valor = Boolean(data?.remito_impreso ?? nuevo)
    if (detalle.value && detalle.value.id === p.id) {
      detalle.value = { ...detalle.value, remito_impreso: valor }
    }
    toast.success(valor ? `Pedido ${p.numero}: remito impreso` : `Pedido ${p.numero}: remito pendiente`)
    await cargar(true)
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo actualizar el remito')
  } finally {
    marcandoRemito.value = false
  }
}

async function intentarMover(pedido, destino) {
  if (!pedido || pedido.estado === destino) return
  if (ejecutando.value || ejecutandoLote.value || generandoPdf.value) return
  cerrarMenu()
  if (!puedeMover(pedido.estado, destino)) {
    toast.info(mensajeNoPermitido(pedido.estado, destino))
    return
  }
  if (destino === 'ANULADO') {
    anularTarget.value = pedido
    motivoAnular.value = ''
    showAnular.value = true
    return
  }
  if (pedido.estado === 'BORRADOR' && destino === 'CONFIRMADO') {
    await previsualizarYConfirmar(pedido)
    return
  }
  await cambiarEstado(pedido, destino)
}

async function previsualizarYConfirmar(pedido) {
  try {
    const resp = await api.get(`/api/pedidos/${pedido.id}/previsualizar`)
    const ws = resp?.warnings || []
    if (ws.length) {
      confirmPendiente.value = pedido
      warnings.value = ws
      showWarnings.value = true
      return
    }
    await cambiarEstado(pedido, 'CONFIRMADO')
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo previsualizar el pedido')
  }
}

async function confirmarConWarnings() {
  const pedido = confirmPendiente.value
  showWarnings.value = false
  confirmPendiente.value = null
  warnings.value = []
  if (pedido) await cambiarEstado(pedido, 'CONFIRMADO')
}

function cerrarWarnings() {
  showWarnings.value = false
  confirmPendiente.value = null
  warnings.value = []
}

async function cambiarEstado(pedido, estado, motivo = null) {
  if (ejecutando.value) return
  ejecutando.value = true
  try {
    const resp = await api.post(`/api/pedidos/${pedido.id}/estado`, { estado, motivo })
    const nuevo = resp?.pedido?.estado || estado
    toast.success(`Pedido ${pedido.numero}: ${labelEstado(nuevo)}`)
    showAnular.value = false
    anularTarget.value = null
    motivoAnular.value = ''
    await cargar(true)
    if (showDetalle.value && detalle.value?.id === pedido.id) {
      await abrirDetalle({ id: pedido.id }, true)
    }
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo mover el pedido')
  } finally {
    ejecutando.value = false
  }
}

async function abrirDetalle(pedido, silencioso = false) {
  cerrarMenu()
  showDetalle.value = true
  if (!silencioso) {
    detalle.value = null
    cargandoDetalle.value = true
  }
  try {
    const resp = await api.get(`/api/pedidos/${pedido.id}`)
    detalle.value = resp?.pedido || resp?.data?.pedido || resp
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo cargar el pedido')
    if (!silencioso) showDetalle.value = false
  } finally {
    cargandoDetalle.value = false
  }
}

// ── Pago antes de la entrega ─────────────────────────────────────────────
const authStore = useAuthStore()
const pago = ref(null)
const guardandoPago = ref(false)
const puedeRegistrarPago = computed(() =>
  ['admin', 'encargado'].includes(authStore.currentUser?.rol)
  && ['CONFIRMADO', 'PREPARADO', 'EN_RUTA', 'REPROGRAMADO'].includes(detalle.value?.estado)
  && Number(detalle.value?.a_cobrar) > 0
)
watch(() => detalle.value?.id, () => { pago.value = null })

async function registrarPago() {
  if (guardandoPago.value) return
  guardandoPago.value = true
  const id = detalle.value.id
  try {
    const resp = await api.post(`/api/pedidos/${id}/pago`, { monto: Number(pago.value.monto), medio_pago: pago.value.medio })
    if (detalle.value?.id === id) detalle.value = { ...detalle.value, anticipo: resp.anticipo, a_cobrar: resp.a_cobrar }
    pago.value = null
    toast.success('Pago registrado en caja')
  } catch (e) {
    toast.error(e?.message || 'No se pudo registrar el pago')
  } finally {
    guardandoPago.value = false
  }
}

function cerrarDetalle() {
  showDetalle.value = false
  detalle.value = null
}

function cerrarAnular() {
  showAnular.value = false
  anularTarget.value = null
  motivoAnular.value = ''
}

async function confirmarAnular() {
  if (!anularTarget.value) return
  await cambiarEstado(anularTarget.value, 'ANULADO', motivoAnular.value.trim() || null)
}

function abrirNuevoPedido(clienteId = null) {
  const query = clienteId ? { cliente_id: clienteId } : {}
  router.push({ path: '/pedidos/nuevo', query })
}

// Un pedido confirmado vuelve a Nuevos mientras se corrige; se confirma de nuevo
// desde la pantalla de carga.
async function modificarPedido(pedido) {
  ejecutando.value = true
  try {
    if (pedido.estado === 'CONFIRMADO') await api.post(`/api/pedidos/${pedido.id}/reabrir`)
    const conEntradaOverlay = pilaOverlays.length > 0
    cerrarOverlaysParaNavegar()
    const destino = { path: '/pedidos/nuevo', query: { pedido_id: pedido.id } }
    if (conEntradaOverlay) router.replace(destino)
    else router.push(destino)
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el pedido')
  } finally {
    ejecutando.value = false
  }
}

function irAHojaRuta() {
  // El detalle dejó una entrada propia en el historial (misma URL). Al
  // navegar se reemplaza esa entrada para que "atrás" desde Hoja de Ruta
  // vuelva directo a Pipeline.
  const conEntradaOverlay = pilaOverlays.length > 0
  cerrarOverlaysParaNavegar()
  if (conEntradaOverlay) router.replace('/hoja-ruta')
  else router.push('/hoja-ruta')
}

function irARepartos() {
  // Mismo criterio que irAHojaRuta: el detalle abierto no deja una entrada
  // extra en el historial al saltar a Repartos.
  const conEntradaOverlay = pilaOverlays.length > 0
  cerrarOverlaysParaNavegar()
  if (conEntradaOverlay) router.replace('/repartos')
  else router.push('/repartos')
}

const movimientosDetalle = computed(() => detalle.value ? movimientos(detalle.value.estado) : [])
const mostrarLinkHojaRuta = computed(() =>
  detalle.value && ['EN_RUTA', 'REPROGRAMADO', 'ENTREGADO', 'RECHAZADO'].includes(detalle.value.estado)
)
const puedeVerRepartos = computed(() =>
  ['admin', 'encargado'].includes(authStore.currentUser?.rol)
)
const whatsappLink = computed(() => {
  const raw = detalle.value?.cliente_telefono
  if (!raw) return null
  const digits = String(raw).replace(/\D/g, '')
  if (!digits) return null
  const full = digits.startsWith('54') ? digits : `549${digits}`
  return `https://wa.me/${full}`
})

watch(filtro, () => cargar())
watch(zonaId, () => cargar())
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => cargar(), 300)
})

onMounted(() => {
  document.addEventListener('click', cerrarMenu)
  window.addEventListener('popstate', onPopStatePipeline)
  mqAngosto = window.matchMedia('(max-width: 1023px)')
  esAngosto.value = mqAngosto.matches
  mqAngosto.addEventListener('change', onMqAngosto)
  cargarZonas()
  cargar()
  refresco = setInterval(refrescarSolo, 60000)
  document.addEventListener('visibilitychange', refrescarSolo)
})

onUnmounted(() => {
  clearTimeout(searchTimer)
  clearInterval(refresco)
  document.removeEventListener('visibilitychange', refrescarSolo)
  document.removeEventListener('click', cerrarMenu)
  window.removeEventListener('popstate', onPopStatePipeline)
  pilaOverlays.length = 0
  mqAngosto?.removeEventListener('change', onMqAngosto)
})
</script>

<template>
  <div class="max-w-[1600px] mx-auto space-y-4 pb-6">
    <!-- Encabezado -->
    <div class="flex flex-col sm:flex-row sm:items-end gap-3">
      <div class="min-w-0 flex-1">
        <p class="text-[10px] font-bold uppercase tracking-[0.18em] text-brand-600 dark:text-brand-400">
          Ventas · Pedidos
        </p>
        <h1 class="font-display font-extrabold text-2xl sm:text-3xl text-slate-900 dark:text-white tracking-tight">
          Pipeline
        </h1>
        <p class="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          <template v-if="esAngosto">
            Deslizá una tarjeta a la <b>derecha</b> para confirmar o preparar y a la <b>izquierda</b> para descartar.
          </template>
          <template v-else>
            Arrastrá un pedido entre columnas o usá el menú de la tarjeta. En táctil, deslizá a la derecha para avanzar y a la izquierda para descartar.
          </template>
        </p>
      </div>
      <div class="flex items-center gap-2 shrink-0">
        <button
          type="button"
          class="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:border-brand-300 transition-colors disabled:opacity-50"
          :disabled="actualizando"
          @click="cargar(true)"
        >
          <i class="fa-solid fa-rotate" :class="actualizando ? 'animate-spin' : ''"></i>
          <span class="hidden sm:inline ml-1">Actualizar</span>
        </button>
        <button
          type="button"
          class="px-3.5 py-2 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 transition-colors"
          @click="abrirNuevoPedido()"
        >
          <i class="fa-solid fa-plus mr-1"></i> Nuevo pedido
        </button>
      </div>
    </div>

    <!-- KPIs bento -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5">
        <div class="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <span class="w-2 h-2 rounded-full bg-sky-500"></span> Pedidos abiertos
        </div>
        <p class="mt-1 text-2xl font-bold font-mono-data text-slate-900 dark:text-white leading-none">
          {{ resumen.abiertos }}
        </p>
        <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400 font-mono-data">
          {{ fc(resumen.monto_abierto) }}
        </p>
      </div>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5">
        <div class="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <span class="w-2 h-2 rounded-full bg-rose-500"></span> Atrasados
        </div>
        <p class="mt-1 text-2xl font-bold font-mono-data leading-none" :class="resumen.atrasados > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-slate-900 dark:text-white'">
          {{ resumen.atrasados }}
        </p>
        <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">Con entrega vencida</p>
      </div>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5">
        <div class="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <span class="w-2 h-2 rounded-full bg-blue-600"></span> En ruta
        </div>
        <p class="mt-1 text-2xl font-bold font-mono-data text-slate-900 dark:text-white leading-none">
          {{ resumen.en_ruta }}
        </p>
        <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400 font-mono-data">
          {{ fc(resumen.monto_en_ruta) }}
        </p>
      </div>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5">
        <div class="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <span class="w-2 h-2 rounded-full bg-emerald-500"></span> Entregados
        </div>
        <p class="mt-1 text-2xl font-bold font-mono-data text-emerald-600 dark:text-emerald-400 leading-none">
          {{ resumen.entregados }}
        </p>
        <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400 font-mono-data">
          {{ fc(resumen.monto_entregado) }}
        </p>
      </div>
    </div>

    <!-- Toolbar -->
    <div class="flex flex-col lg:flex-row lg:items-center gap-2.5">
      <div class="inline-flex items-center gap-0.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-1 overflow-x-auto max-w-full">
        <button
          v-for="f in FILTROS"
          :key="f.key"
          type="button"
          class="px-3 py-1.5 rounded-lg text-xs font-bold whitespace-nowrap transition-colors"
          :class="filtro === f.key
            ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm'
            : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'"
          @click="filtro = f.key"
        >
          {{ f.label }}
        </button>
      </div>

      <div class="flex items-center gap-2 flex-1 min-w-0">
        <div class="relative flex-1 min-w-0 sm:max-w-xs">
          <i class="fa-solid fa-magnifying-glass absolute left-3 top-1/2 -translate-y-1/2 text-xs text-slate-400"></i>
          <input
            v-model="search"
            type="search"
            placeholder="Buscar pedido o cliente…"
            class="w-full pl-8 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
          />
        </div>
        <select
          v-model="zonaId"
          class="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 outline-none focus:border-brand-500"
        >
          <option value="">Todas las zonas</option>
          <option v-for="z in zonas" :key="z.id" :value="z.id">{{ z.nombre }}</option>
        </select>
      </div>

      <p class="text-[11px] text-slate-400 lg:ml-auto shrink-0">
        <b class="font-mono-data text-slate-600 dark:text-slate-300">{{ resumen.total }}</b> pedido(s)
      </p>
    </div>

    <!-- Skeleton -->
    <div v-if="cargando" class="flex gap-3 overflow-hidden">
      <div v-for="i in 4" :key="i" class="w-[280px] shrink-0 space-y-2" :class="esAngosto && i > 1 ? 'hidden' : ''">
        <div class="h-10 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
        <div v-for="j in 2" :key="j" class="h-28 rounded-2xl bg-slate-200/60 dark:bg-slate-800/60 animate-pulse"></div>
      </div>
    </div>

    <template v-else>
      <!-- Selector de columna (pantallas angostas): una columna por vez -->
      <div class="lg:hidden -mx-1 px-1 flex gap-1.5 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        <button
          v-for="col in columnas"
          :key="col.estado"
          type="button"
          class="shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border text-[11px] font-bold transition-colors"
          :class="columnaActiva === col.estado
            ? 'bg-white dark:bg-slate-800 border-brand-300 dark:border-brand-700 text-slate-900 dark:text-white shadow-sm'
            : 'bg-slate-100/70 dark:bg-slate-900/50 border-slate-200/80 dark:border-slate-800 text-slate-500 dark:text-slate-400'"
          @click="columnaActiva = col.estado"
        >
          <span class="w-2 h-2 rounded-full" :class="meta(col.estado).dot"></span>
          {{ col.label }}
          <span class="font-mono-data text-[10px] px-1.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">{{ col.cantidad }}</span>
        </button>
      </div>

      <!-- Tablero -->
      <div :class="esAngosto ? 'pb-4' : 'flex gap-3 overflow-x-auto pb-4 -mx-1 px-1 snap-x scroll-smooth'">
        <section
          v-for="col in columnasVisibles"
          :key="col.estado"
          class="relative rounded-2xl border bg-slate-100/70 dark:bg-slate-900/50 p-2.5 transition-all"
          :class="[
            esAngosto ? 'w-full overflow-x-clip' : 'w-[282px] sm:w-[296px] shrink-0 snap-start',
            dragOver === col.estado
              ? (arrastrando && puedeMover(arrastrando.estado, col.estado)
                ? 'border-brand-500 ring-2 ring-brand-500/30 bg-brand-50/50 dark:bg-brand-900/10'
                : 'border-rose-400 ring-2 ring-rose-400/20')
              : 'border-slate-200/80 dark:border-slate-800',
          ]"
          @dragover="onDragOver($event, col.estado)"
          @dragleave="onDragLeave(col.estado)"
          @drop="onDrop($event, col.estado)"
        >
          <!-- Header de columna -->
          <header class="flex items-center gap-2 px-1 py-1.5 mb-2">
            <span class="w-2.5 h-2.5 rounded-full shrink-0" :class="meta(col.estado).dot"></span>
            <h2 class="text-xs font-extrabold uppercase tracking-wide truncate" :class="meta(col.estado).header">
              {{ col.label }}
            </h2>
            <span class="ml-auto text-[10px] font-bold font-mono-data px-1.5 py-0.5 rounded-full bg-white/80 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
              {{ col.cantidad }}
            </span>
            <button
              v-if="col.estado === 'BORRADOR' && col.pedidos.length"
              type="button"
              class="-mr-1 w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-white dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="ejecutando || ejecutandoLote || generandoPdf"
              aria-label="Opciones de pedidos nuevos"
              title="Acciones para todos los pedidos nuevos"
              @click="toggleMenuColumna($event, col.estado)"
            >
              <i class="fa-solid text-xs" :class="ejecutandoLote && loteColumna === col.estado ? 'fa-circle-notch animate-spin' : 'fa-ellipsis-vertical'"></i>
            </button>
            <button
              v-else-if="col.estado === 'CONFIRMADO' && col.pedidos.length"
              type="button"
              class="-mr-1 w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-white dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="ejecutando || ejecutandoLote || generandoPdf"
              aria-label="Opciones de pedidos confirmados"
              title="Generar el PDF de todos los pedidos confirmados"
              @click="toggleMenuColumna($event, col.estado)"
            >
              <i class="fa-solid text-xs" :class="generandoPdf && pdfColumna === col.estado ? 'fa-circle-notch animate-spin' : 'fa-ellipsis-vertical'"></i>
            </button>
            <button
              v-else-if="col.estado === 'PREPARADO' && col.pedidos.length"
              type="button"
              class="-mr-1 w-7 h-7 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-white dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="ejecutando || ejecutandoLote || generandoPdf"
              aria-label="Opciones de pedidos preparados"
              title="Volver a imprimir los pedidos preparados"
              @click="toggleMenuColumna($event, col.estado)"
            >
              <i class="fa-solid text-xs" :class="generandoPdf && pdfColumna === col.estado ? 'fa-circle-notch animate-spin' : 'fa-ellipsis-vertical'"></i>
            </button>
          </header>

          <!-- Menú de acciones de la columna (Nuevos / Confirmado) -->
          <div
            v-if="menuColumna === col.estado"
            class="absolute right-2 top-10 z-30 w-64 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl py-1"
            @click.stop
          >
            <template v-if="col.estado === 'BORRADOR'">
              <button
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="ejecutarLote('confirmar_todos', col)"
              >
                <i class="fa-solid fa-check-double w-3.5 text-center text-emerald-600 dark:text-emerald-400"></i> Confirmar todo
              </button>
              <button
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="ejecutarLote('confirmar_con_stock', col)"
              >
                <i class="fa-solid fa-boxes-stacked w-3.5 text-center text-sky-600 dark:text-sky-400"></i> Confirmar solo stock disponible
              </button>
              <hr class="border-slate-100 dark:border-slate-800 my-1" />
              <button
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="pedirDescartarLote(col)"
              >
                <i class="fa-solid fa-trash-can w-3.5 text-center"></i> Descartar todo
              </button>
            </template>
            <template v-else-if="col.estado === 'CONFIRMADO'">
              <button
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="generarPdfConfirmados(col, false)"
              >
                <i class="fa-solid fa-file-pdf w-3.5 text-center text-rose-600 dark:text-rose-400"></i> PDF pedidos
              </button>
              <button
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="generarPdfConfirmados(col, true)"
              >
                <i class="fa-solid fa-file-pdf w-3.5 text-center text-rose-600 dark:text-rose-400"></i> PDF pedidos + resumen
              </button>
            </template>
            <template v-else-if="col.estado === 'PREPARADO'">
              <button
                v-for="conResumen in [false, true]"
                :key="String(conResumen)"
                type="button"
                class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                :disabled="ejecutando || ejecutandoLote || generandoPdf"
                @click="generarPdfConfirmados(col, conResumen, true)"
              >
                <i class="fa-solid fa-print w-3.5 text-center text-rose-600 dark:text-rose-400"></i>
                Volver a imprimir{{ conResumen ? ' + resumen' : '' }}
              </button>
            </template>
          </div>

          <p v-if="col.total > 0" class="px-1 -mt-1 mb-2 text-[10px] font-mono-data text-slate-400">
            {{ fc(col.total) }}
          </p>

          <p v-if="col.cantidad > col.pedidos.length" class="px-1 mb-2 text-[10px] leading-snug text-slate-500 dark:text-slate-400">
            Se ven los últimos {{ col.pedidos.length }}. Usá el buscador para encontrar otro.
          </p>

          <!-- Cards -->
          <div class="space-y-2 min-h-[70px]">
            <p v-if="!col.pedidos.length" class="text-[11px] text-slate-400 text-center py-6 rounded-xl border border-dashed border-slate-200 dark:border-slate-800">
              Sin pedidos
            </p>

            <div
              v-for="p in col.pedidos"
              :key="p.id"
              class="relative rounded-2xl"
              :class="swipe && swipe.id === p.id && swipe.axis === 'x' ? 'overflow-hidden' : ''"
            >
              <!-- Fondo de la acción al deslizar -->
              <div
                v-if="swipe && swipe.id === p.id && swipe.axis === 'x' && swipeAccion(p.estado, swipe.dx >= 0 ? 'derecha' : 'izquierda')"
                class="absolute inset-0 rounded-2xl flex items-center px-4 text-white text-xs font-bold"
                :class="swipe.dx >= 0 ? 'bg-emerald-500 justify-start' : 'bg-rose-600 justify-end'"
                :style="{ opacity: Math.min(1, Math.abs(swipe.dx) / SWIPE_UMBRAL) }"
              >
                <span v-if="swipe.dx >= 0" class="inline-flex items-center gap-1.5">
                  <i class="fa-solid" :class="swipeAccion(p.estado, 'derecha')?.icon"></i>
                  {{ swipeAccion(p.estado, 'derecha')?.label }}
                </span>
                <span v-else class="inline-flex items-center gap-1.5">
                  {{ swipeAccion(p.estado, 'izquierda')?.label }}
                  <i class="fa-solid" :class="swipeAccion(p.estado, 'izquierda')?.icon"></i>
                </span>
              </div>

              <article
                class="relative rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 shadow-sm transition-all hover:border-brand-300 dark:hover:border-brand-700 hover:shadow-md"
                :class="[
                  movimientos(p.estado).length && !esAngosto ? 'cursor-grab active:cursor-grabbing' : 'cursor-pointer',
                  swipeHabilitadoCard(p) ? 'touch-pan-y' : '',
                  esAngosto && swipeHabilitadoCard(p) ? 'select-none' : '',
                  arrastrando?.pedido?.id === p.id ? 'opacity-50 scale-[0.98]' : '',
                ]"
                :style="swipeStyle(p)"
                :draggable="!esAngosto && movimientos(p.estado).length > 0"
                @click="onCardClick(p)"
                @dragstart="onDragStart($event, p, p.estado)"
                @dragend="onDragEnd"
                @pointerdown="onSwipeStart($event, p)"
                @pointermove="onSwipeMove($event, p)"
                @pointerup="onSwipeEnd($event, p)"
                @pointercancel="onSwipeCancel($event, p)"
              >
                <div class="flex items-center gap-1.5">
                  <span class="font-mono-data text-[11px] font-bold text-brand-600 dark:text-brand-400">{{ p.numero }}</span>
                  <span
                    v-if="p.vencido"
                    class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300"
                  >ATRASADO</span>
                  <span
                    v-else-if="esHoyEntrega(p) && p.abierto"
                    class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300"
                  >HOY</span>
                  <span
                    v-if="p.remito_impreso"
                    class="inline-flex items-center gap-1 text-[9px] font-bold px-1.5 py-0.5 rounded bg-teal-100 text-teal-700 dark:bg-teal-900/40 dark:text-teal-300"
                    title="Remito impreso"
                  ><i class="fa-solid fa-print"></i> IMPRESO</span>
                  <button
                    v-if="movimientos(p.estado).length"
                    type="button"
                    class="ml-auto w-6 h-6 rounded-lg flex items-center justify-center text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                    aria-label="Mover pedido"
                    @click="toggleMenu($event, p.id)"
                  >
                    <i class="fa-solid fa-ellipsis-vertical text-xs"></i>
                  </button>
                </div>

                <p class="mt-1.5 text-sm font-bold text-slate-900 dark:text-white leading-snug line-clamp-2">
                  {{ p.cliente_nombre || 'Sin cliente' }}
                </p>
                <p class="text-[10px] text-slate-400 truncate mt-0.5">
                  <i class="fa-solid fa-location-dot mr-0.5"></i>{{ p.cliente_zona_nombre || 'Sin zona' }}
                  <template v-if="p.preventista_nombre"> · {{ p.preventista_nombre }}</template>
                </p>

                <div class="mt-2.5 flex items-center justify-between gap-2">
                  <span class="text-[11px] text-slate-500 dark:text-slate-400 whitespace-nowrap">
                    <i class="fa-regular fa-calendar mr-0.5"></i>{{ textoEntrega(p) }}
                  </span>
                  <span class="text-sm font-bold font-mono-data text-slate-900 dark:text-white">{{ fc(p.total) }}</span>
                </div>
                <div class="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-400">
                  <span>{{ p.items_count }} ítem(s)</span>
                  <span class="px-1.5 py-0.5 rounded bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                    {{ pagosLabel(p.condicion_pago) }}
                  </span>
                </div>

                <!-- Menú de movimientos -->
                <div
                  v-if="menuId === p.id"
                  class="absolute right-2 top-8 z-30 w-48 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl py-1"
                  @click.stop
                >
                  <button
                    v-for="m in movimientos(p.estado)"
                    :key="m.estado"
                    type="button"
                    class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold transition-colors"
                    :class="m.danger
                      ? 'text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20'
                      : 'text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800'"
                    @click="intentarMover(p, m.estado)"
                  >
                    <i class="fa-solid w-3.5 text-center" :class="m.icon"></i>{{ m.label }}
                  </button>
                  <hr class="border-slate-100 dark:border-slate-800 my-1" />
                  <button
                    type="button"
                    class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs font-semibold text-slate-500 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800"
                    @click="abrirDetalle(p)"
                  >
                    <i class="fa-solid fa-eye w-3.5 text-center"></i> Ver detalle
                  </button>
                </div>
              </article>
            </div>
          </div>
        </section>
      </div>
    </template>

    <!-- Panel de detalle -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        leave-active-class="transition duration-150 ease-in"
        leave-to-class="opacity-0"
      >
        <div v-if="showDetalle" class="fixed inset-0 z-50 flex justify-end" @click.self="cerrarDetalle">
          <div class="absolute inset-0 bg-slate-950/50 backdrop-blur-[2px]" @click="cerrarDetalle"></div>
          <aside class="relative z-10 w-full sm:max-w-md h-full bg-white dark:bg-slate-900 sm:border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col">
            <div class="flex items-center gap-2 px-4 py-3 border-b border-slate-200 dark:border-slate-800 shrink-0">
              <div class="min-w-0 flex-1">
                <p class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Pedido</p>
                <p class="font-mono-data font-bold text-lg text-slate-900 dark:text-white leading-tight">
                  {{ detalle?.numero || '…' }}
                </p>
              </div>
              <button
                type="button"
                aria-label="Cerrar"
                class="w-9 h-9 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center justify-center"
                @click="cerrarDetalle"
              >
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>

            <div v-if="cargandoDetalle || !detalle" class="p-4 space-y-3">
              <div v-for="i in 5" :key="i" class="h-12 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
            </div>

            <div v-else class="flex-1 overflow-y-auto overscroll-contain p-4 space-y-4">
              <!-- Cliente + estado -->
              <div>
                <div class="flex items-start gap-2">
                  <div class="min-w-0 flex-1">
                    <h2 class="text-base font-bold text-slate-900 dark:text-white">{{ detalle.cliente_nombre || 'Sin cliente' }}</h2>
                    <p class="text-[11px] text-slate-400 mt-0.5">
                      {{ detalle.cliente_zona_nombre || 'Sin zona' }}
                      <template v-if="detalle.cliente_direccion"> · {{ detalle.cliente_direccion }}</template>
                    </p>
                  </div>
                  <span class="shrink-0 text-[10px] font-bold px-2 py-1 rounded-lg" :class="meta(detalle.estado).badge">
                    {{ labelEstado(detalle.estado) }}
                  </span>
                </div>
                <div v-if="detalle.cliente_telefono || whatsappLink" class="flex flex-wrap items-center gap-2 mt-2">
                  <span v-if="detalle.cliente_telefono" class="text-xs text-slate-600 dark:text-slate-300">
                    <i class="fa-solid fa-phone mr-1 text-slate-400"></i>{{ detalle.cliente_telefono }}
                  </span>
                  <a
                    v-if="whatsappLink"
                    :href="whatsappLink"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 text-[11px] font-bold hover:bg-emerald-100 transition-colors"
                  >
                    <i class="fa-brands fa-whatsapp"></i> WhatsApp
                  </a>
                </div>
              </div>

              <!-- Reparto activo: en qué hoja de ruta está cargado el pedido -->
              <button
                v-if="detalle.reparto_activo && puedeVerRepartos"
                type="button"
                class="w-full flex items-center justify-between gap-2 rounded-xl border border-brand-200 dark:border-brand-900 bg-brand-50 dark:bg-brand-900/20 px-3 py-2.5 text-left transition-colors hover:bg-brand-100/70 dark:hover:bg-brand-900/30 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                @click="irARepartos"
              >
                <span class="min-w-0">
                  <span class="block text-xs font-bold text-brand-700 dark:text-brand-300">
                    <i class="fa-solid fa-route mr-1"></i>En reparto #{{ detalle.reparto_activo.id }} ({{ labelRepartoEstado(detalle.reparto_activo.estado) }})
                  </span>
                  <span class="block text-[11px] text-brand-600/80 dark:text-brand-300/80 truncate">
                    {{ detalle.reparto_activo.zona_nombre || 'Sin zona' }} · Ver en Repartos
                  </span>
                </span>
                <i class="fa-solid fa-chevron-right text-[10px] text-brand-500 shrink-0"></i>
              </button>
              <div
                v-else-if="detalle.reparto_activo"
                class="w-full rounded-xl border border-brand-200 dark:border-brand-900 bg-brand-50 dark:bg-brand-900/20 px-3 py-2.5"
              >
                <p class="text-xs font-bold text-brand-700 dark:text-brand-300">
                  <i class="fa-solid fa-route mr-1"></i>En reparto #{{ detalle.reparto_activo.id }} ({{ labelRepartoEstado(detalle.reparto_activo.estado) }})
                </p>
                <p class="text-[11px] text-brand-600/80 dark:text-brand-300/80">
                  {{ detalle.reparto_activo.zona_nombre || 'Sin zona' }} · Se gestiona en Repartos
                </p>
              </div>

              <!-- Datos -->
              <div class="grid grid-cols-2 gap-2 text-xs">
                <div class="rounded-xl bg-slate-50 dark:bg-slate-950 p-2.5">
                  <p class="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Fecha pedido</p>
                  <p class="mt-0.5 font-semibold text-slate-700 dark:text-slate-200">{{ fd(detalle.fecha_pedido) }}</p>
                </div>
                <div class="rounded-xl bg-slate-50 dark:bg-slate-950 p-2.5">
                  <p class="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Entrega</p>
                  <p class="mt-0.5 font-semibold" :class="detalle.vencido ? 'text-rose-600 dark:text-rose-400' : 'text-slate-700 dark:text-slate-200'">
                    {{ textoEntrega(detalle) }}
                  </p>
                </div>
                <div class="rounded-xl bg-slate-50 dark:bg-slate-950 p-2.5">
                  <p class="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Preventista</p>
                  <p class="mt-0.5 font-semibold text-slate-700 dark:text-slate-200 truncate">{{ detalle.preventista_nombre || '—' }}</p>
                </div>
                <div class="rounded-xl bg-slate-50 dark:bg-slate-950 p-2.5">
                  <p class="text-[10px] uppercase tracking-wide text-slate-400 font-semibold">Pago</p>
                  <p class="mt-0.5 font-semibold text-slate-700 dark:text-slate-200">{{ pagosLabel(detalle.condicion_pago) }}</p>
                </div>
              </div>

              <div v-if="Number(detalle.anticipo) > 0 || puedeRegistrarPago" class="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-2 text-xs">
                <div class="flex items-center justify-between gap-2">
                  <span class="text-slate-600 dark:text-slate-300">
                    <strong v-if="Number(detalle.anticipo) > 0" class="block text-emerald-700 dark:text-emerald-300">Ya pagó {{ fc(detalle.anticipo) }}</strong>
                    {{ Number(detalle.a_cobrar) > 0 ? `Falta cobrar ${fc(detalle.a_cobrar)}` : 'No hay nada que cobrar al entregar' }}
                  </span>
                  <button v-if="puedeRegistrarPago && !pago" type="button" class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 font-bold text-slate-700 dark:text-slate-200" @click="pago = { monto: detalle.a_cobrar, medio: 'transferencia' }">
                    Registrar pago
                  </button>
                </div>
                <form v-if="pago" class="space-y-2" @submit.prevent="registrarPago">
                  <div class="grid grid-cols-2 gap-2">
                    <label class="text-slate-500 dark:text-slate-400">Monto
                      <input v-model.number="pago.monto" type="number" inputmode="decimal" min="0.01" step="0.01" required class="mt-1 w-full h-10 px-2 text-sm text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" />
                    </label>
                    <label class="text-slate-500 dark:text-slate-400">Medio
                      <select v-model="pago.medio" class="mt-1 w-full h-10 px-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
                        <option value="transferencia">Transferencia</option>
                        <option value="efectivo">Efectivo</option>
                        <option value="debito">Débito</option>
                        <option value="credito">Crédito</option>
                      </select>
                    </label>
                  </div>
                  <div class="flex gap-2">
                    <button type="submit" class="flex-1 py-2.5 rounded-lg bg-emerald-600 text-white font-bold disabled:opacity-50" :disabled="guardandoPago">{{ guardandoPago ? 'Guardando…' : 'Guardar en caja' }}</button>
                    <button type="button" class="px-3 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300" @click="pago = null">Cancelar</button>
                  </div>
                </form>
              </div>

              <!-- Estado del remito (se marca al imprimirlo, individual o en lote) -->
              <button
                v-if="detalle.estado !== 'ANULADO'"
                type="button"
                class="w-full flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-xs font-bold transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                :class="detalle.remito_impreso
                  ? 'border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300'
                  : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800'"
                :disabled="marcandoRemito"
                @click="toggleRemitoImpreso(detalle)"
              >
                <span class="inline-flex items-center gap-2">
                  <i class="fa-solid fa-print"></i>
                  Remito {{ detalle.remito_impreso ? 'impreso' : 'sin imprimir' }}
                </span>
                <span class="text-[10px] font-semibold opacity-75">
                  {{ marcandoRemito ? 'Guardando…' : (detalle.remito_impreso ? 'Tocar para desmarcar' : 'Marcar como impreso') }}
                </span>
              </button>

              <p v-if="detalle.observaciones" class="text-xs text-slate-600 dark:text-slate-300 rounded-xl bg-slate-50 dark:bg-slate-950 p-3 whitespace-pre-line">
                <i class="fa-regular fa-note-sticky mr-1 text-slate-400"></i>{{ detalle.observaciones }}
              </p>

              <!-- Ítems -->
              <div>
                <h3 class="text-xs font-bold text-slate-700 dark:text-slate-200 mb-1.5">
                  Productos <span class="text-slate-400 font-normal">({{ detalle.items?.length || 0 }})</span>
                </h3>
                <div class="rounded-xl border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800">
                  <div v-for="it in detalle.items || []" :key="it.id" class="flex items-start gap-2 p-2.5">
                    <div class="min-w-0 flex-1">
                      <p class="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                        {{ it.producto_nombre }}
                        <span v-if="it.es_bonificacion" class="text-[9px] font-bold px-1 py-0.5 rounded bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300">BONIF.</span>
                      </p>
                      <p class="text-[10px] text-slate-400 font-mono-data">
                        {{ it.cantidad }} {{ it.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }} × {{ fc(it.precio_unitario) }}
                      </p>
                    </div>
                    <span class="text-xs font-mono-data font-bold text-slate-800 dark:text-slate-100 shrink-0">{{ fc(it.subtotal) }}</span>
                  </div>
                  <p v-if="!(detalle.items || []).length" class="text-[11px] text-slate-400 text-center py-4">
                    El pedido no tiene ítems cargados.
                  </p>
                </div>
                <div class="mt-2 rounded-xl bg-slate-50 dark:bg-slate-950 p-3 space-y-1 text-xs">
                  <div class="flex justify-between text-slate-500">
                    <span>Subtotal</span><span class="font-mono-data">{{ fc(detalle.subtotal) }}</span>
                  </div>
                  <div v-if="Number(detalle.descuento) > 0" class="flex justify-between text-emerald-600 dark:text-emerald-400">
                    <span>Descuento</span><span class="font-mono-data">-{{ fc(detalle.descuento) }}</span>
                  </div>
                  <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white border-t border-slate-200 dark:border-slate-800 pt-1">
                    <span>Total</span><span class="font-mono-data">{{ fc(detalle.total) }}</span>
                  </div>
                </div>
              </div>
            </div>

            <!-- Acciones -->
            <div v-if="detalle && !cargandoDetalle" class="p-4 border-t border-slate-200 dark:border-slate-800 space-y-2 shrink-0 bg-white dark:bg-slate-900">
              <div v-if="movimientosDetalle.length" class="grid grid-cols-1 gap-1.5">
                <button
                  v-for="m in movimientosDetalle"
                  :key="m.estado"
                  type="button"
                  class="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl text-xs font-bold transition-colors disabled:opacity-50"
                  :class="m.danger
                    ? 'border border-rose-200 dark:border-rose-900 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20'
                    : 'bg-brand-600 text-white hover:bg-brand-700'"
                  :disabled="ejecutando"
                  @click="intentarMover(detalle, m.estado)"
                >
                  <i class="fa-solid" :class="m.icon"></i>{{ m.label }}
                </button>
              </div>
              <button
                v-if="['CONFIRMADO', 'PREPARADO', 'EN_RUTA'].includes(detalle.estado)"
                type="button"
                class="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-50"
                :disabled="ejecutando || generandoPdf"
                @click="generarPdfConfirmados({ estado: detalle.estado, pedidos: [detalle] }, false, detalle.estado !== 'CONFIRMADO')"
              >
                <i class="fa-solid" :class="generandoPdf ? 'fa-circle-notch animate-spin' : 'fa-print'"></i>
                {{ detalle.estado === 'CONFIRMADO' ? 'Imprimir y pasar a Preparado' : 'Volver a imprimir el remito' }}
              </button>
              <button
                v-if="detalle.estado === 'BORRADOR' || detalle.estado === 'CONFIRMADO'"
                type="button"
                class="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl border border-brand-300 dark:border-brand-700 text-brand-700 dark:text-brand-300 text-xs font-bold hover:bg-brand-50 dark:hover:bg-brand-900/20 transition-colors disabled:opacity-50"
                :disabled="ejecutando"
                @click="modificarPedido(detalle)"
              >
                <i class="fa-solid fa-pen"></i>{{ detalle.estado === 'BORRADOR' ? 'Seguir cargando' : 'Modificar pedido' }}
              </button>
              <button
                v-if="mostrarLinkHojaRuta"
                type="button"
                class="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-slate-800 text-white text-xs font-bold hover:bg-slate-900 transition-colors"
                @click="irAHojaRuta"
              >
                <i class="fa-solid fa-route"></i> Ir a Hoja de Ruta
              </button>
              <p v-if="detalle.estado === 'EN_RUTA' || detalle.estado === 'REPROGRAMADO'" class="text-[10px] text-center text-slate-400">
                La entrega y el cobro se registran en Hoja de Ruta.
              </p>
              <button
                v-if="detalle.cliente_id"
                type="button"
                class="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                @click="abrirNuevoPedido(detalle.cliente_id)"
              >
                <i class="fa-solid fa-plus"></i> Nuevo pedido para este cliente
              </button>
            </div>
          </aside>
        </div>
      </Transition>
    </Teleport>

    <!-- Modal confirmar con warnings -->
    <Teleport to="body">
      <div v-if="showWarnings" class="fixed inset-0 z-[60] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="cerrarWarnings">
        <div class="w-full max-w-md rounded-3xl bg-white dark:bg-slate-900 shadow-2xl p-5 space-y-3">
          <div class="flex items-center gap-2 text-amber-600 dark:text-amber-400">
            <i class="fa-solid fa-triangle-exclamation"></i>
            <h2 class="font-bold text-sm">Revisar antes de confirmar</h2>
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400">
            Pedido <b class="font-mono-data text-slate-700 dark:text-slate-200">{{ confirmPendiente?.numero }}</b> de {{ confirmPendiente?.cliente_nombre }}.
          </p>
          <ul class="space-y-1.5 max-h-[40vh] overflow-y-auto">
            <li v-for="(w, i) in warnings" :key="i" class="text-xs text-slate-600 dark:text-slate-300 rounded-lg bg-amber-50 dark:bg-amber-900/20 p-2">
              {{ w }}
            </li>
          </ul>
          <div class="flex gap-2">
            <button type="button" class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cerrarWarnings">
              Volver
            </button>
            <button type="button" class="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 disabled:opacity-50" :disabled="ejecutando" @click="confirmarConWarnings">
              Confirmar igual
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Modal descartar pedido -->
    <Teleport to="body">
      <div v-if="showAnular" class="fixed inset-0 z-[60] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="cerrarAnular">
        <div class="w-full max-w-sm rounded-3xl bg-white dark:bg-slate-900 shadow-2xl p-5 space-y-3">
          <div class="flex items-center gap-2">
            <h2 class="font-bold text-sm text-slate-900 dark:text-white flex-1">Descartar pedido</h2>
            <button type="button" aria-label="Cerrar" class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600" @click="cerrarAnular">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400">
            Se descarta <b class="font-mono-data text-slate-700 dark:text-slate-200">{{ anularTarget?.numero }}</b> de {{ anularTarget?.cliente_nombre }}. Pasa a <b>Anulado</b> y el comprometido de stock se libera.
          </p>
          <label class="block text-xs font-bold text-slate-600 dark:text-slate-300">Motivo (opcional)</label>
          <input
            v-model="motivoAnular"
            type="text"
            placeholder="Ej.: cliente canceló, sin stock…"
            class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 outline-none focus:border-brand-500"
            @keyup.enter="confirmarAnular"
          />
          <div class="flex gap-2 pt-1">
            <button type="button" class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cerrarAnular">
              Cancelar
            </button>
            <button type="button" class="flex-1 py-2.5 rounded-xl bg-rose-600 text-white text-xs font-bold hover:bg-rose-700 disabled:opacity-50" :disabled="ejecutando" @click="confirmarAnular">
              Descartar pedido
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Modal descartar todos los pedidos nuevos -->
    <Teleport to="body">
      <div v-if="showDescartarLote" class="fixed inset-0 z-[60] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="cerrarDescartarLote">
        <div class="w-full max-w-sm rounded-3xl bg-white dark:bg-slate-900 shadow-2xl p-5 space-y-3">
          <div class="flex items-center gap-2">
            <h2 class="font-bold text-sm text-slate-900 dark:text-white flex-1">Descartar todos los pedidos nuevos</h2>
            <button type="button" aria-label="Cerrar" class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600" @click="cerrarDescartarLote">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400">
            Se van a descartar <b class="font-mono-data text-slate-700 dark:text-slate-200">{{ loteTarget?.pedidos?.length || 0 }}</b>
            pedido(s) de <b>Nuevos</b> ({{ fc(loteTarget?.total || 0) }}). Pasan a <b>Anulado</b> y se libera el stock comprometido.
          </p>
          <div class="flex gap-2 pt-1">
            <button type="button" class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cerrarDescartarLote">
              Cancelar
            </button>
            <button type="button" class="flex-1 py-2.5 rounded-xl bg-rose-600 text-white text-xs font-bold hover:bg-rose-700 disabled:opacity-50" :disabled="ejecutandoLote" @click="confirmarDescartarLote">
              Descartar todo
            </button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Modal resultado de acción en lote -->
    <Teleport to="body">
      <div v-if="showResultadoLote" class="fixed inset-0 z-[60] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="showResultadoLote = false">
        <div class="w-full max-w-md rounded-3xl bg-white dark:bg-slate-900 shadow-2xl p-5 space-y-3">
          <div class="flex items-center gap-2">
            <h2 class="font-bold text-sm text-slate-900 dark:text-white flex-1">{{ resultadoLote?.titulo }}</h2>
            <button type="button" aria-label="Cerrar" class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600" @click="showResultadoLote = false">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </div>
          <p class="text-xs font-semibold text-slate-600 dark:text-slate-300">{{ resultadoLote?.resumen }}</p>

          <div v-if="resultadoLote?.omitidos?.length" class="space-y-1.5">
            <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400">Omitidos</p>
            <div class="space-y-1.5 max-h-[30vh] overflow-y-auto pr-1">
              <div
                v-for="o in resultadoLote.omitidos"
                :key="`o-${o.pedido_id}`"
                class="text-xs rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/60 px-2.5 py-2 text-amber-800 dark:text-amber-200"
              >
                <b class="font-mono-data">{{ o.numero || `#${o.pedido_id}` }}</b>
                <span class="block text-[11px] leading-snug mt-0.5">{{ o.motivo }}</span>
              </div>
            </div>
          </div>

          <div v-if="resultadoLote?.con_warnings?.length" class="space-y-1.5">
            <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400">Confirmados con avisos</p>
            <div class="space-y-1.5 max-h-[30vh] overflow-y-auto pr-1">
              <div
                v-for="w in resultadoLote.con_warnings"
                :key="`w-${w.pedido_id}`"
                class="text-xs rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 px-2.5 py-2 text-slate-600 dark:text-slate-300"
              >
                <b class="font-mono-data text-slate-800 dark:text-slate-100">{{ w.numero }}</b>
                <ul class="mt-1 space-y-0.5 list-disc list-inside text-[11px] text-amber-700 dark:text-amber-300">
                  <li v-for="(m, i) in w.warnings" :key="i">{{ m }}</li>
                </ul>
              </div>
            </div>
          </div>

          <button type="button" class="w-full py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700" @click="showResultadoLote = false">
            Entendido
          </button>
        </div>
      </div>
    </Teleport>
  </div>
</template>
