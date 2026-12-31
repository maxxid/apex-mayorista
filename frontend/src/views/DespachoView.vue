<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'
import { confirmar } from '@/composables/useConfirmar'
import { useOverlayHistory } from '@/composables/useOverlayHistory'
import { useBluetoothPrinter } from '@/composables/useBluetoothPrinter'
import PedidoTarjeta from '@/components/despacho/PedidoTarjeta.vue'
import EntregaHoja from '@/components/despacho/EntregaHoja.vue'
import PosSheet from '@/components/ui/PosSheet.vue'

const router = useRouter()
const auth = useAuthStore()
const toast = useToastStore()
const printer = useBluetoothPrinter()

const SOLAPAS = [
  { key: 'nuevos', label: 'Nuevos', labelLargo: 'Nuevos', estados: ['BORRADOR'], vacio: 'No hay pedidos sin confirmar.', ayuda: 'Los que confirmás al cargarlos van directo a Para armar.' },
  { key: 'armar', label: 'Armar', labelLargo: 'Para armar', estados: ['CONFIRMADO'], vacio: 'No hay nada para armar.', ayuda: 'Los pedidos confirmados aparecen acá.' },
  { key: 'entregar', label: 'Entregar', labelLargo: 'Por entregar', estados: ['PREPARADO', 'REPROGRAMADO'], vacio: 'No hay nada por entregar.', ayuda: 'Los pedidos armados aparecen acá.' },
  { key: 'mio', label: 'Entrego yo', labelLargo: 'Entrego yo', estados: [], vacio: 'No tenés pedidos para entregar.', ayuda: 'Los que tomás o te asignan aparecen acá.' },
]
const ESTADOS_SIN_SALIR = ['PLANIFICADO', 'EN_PREPARACION', 'CARGADO']
const TODAS = 'todas'
const MIO = 'mio'
const SIN_ZONA = 'sin_zona'

const pedidos = ref([])
const zonasCatalogo = ref([])
const misRepartos = ref([])
const hoy = ref('')
const cargando = ref(true)
const error = ref('')
const ocupado = ref(false)
const lugar = ref(null) // zona abierta: id, 'todas', 'sin_zona' o 'mio'
const solapa = ref('nuevos')
const abierto = ref(null)
const elegidos = reactive(new Set())
const aviso = ref(null) // { titulo, lineas }
const lista = ref(null) // mercadería a juntar
const entregando = ref(null)
const caidos = ref(null) // rechazados y anulados
const remito = ref(null) // pedidos a sacar: PDF o impresora Bluetooth
const remitoTrabajando = ref('') // 'pdf' | 'bt' mientras se genera o imprime
const negocio = ref({})
const hojaRuta = ref(null) // { pedidos, preview, error } para armar la mejor hoja de ruta
const hojaRepartidor = ref('')
const miRuta = ref(null) // { pedidos, preview, error } para ordenar mis paradas pendientes
const miRutaInicio = ref(null) // null = depósito de Ajustes; { lat, lng } = mi ubicación actual
const ubicandoMiRuta = ref(false)
const guardandoDeposito = ref(false)
const busquedaMio = ref('')
const puedePlanificarRuta = computed(() => ['admin', 'encargado'].includes(auth.currentUser?.rol))

useOverlayHistory(() => [
  { key: 'lugar', abierto: lugar.value !== null, cerrar: () => { lugar.value = null } },
  { key: 'lista', abierto: lista.value !== null, cerrar: () => { lista.value = null } },
  { key: 'caidos', abierto: caidos.value !== null, cerrar: () => { caidos.value = null } },
  { key: 'remito', abierto: remito.value !== null, cerrar: cerrarRemito },
  { key: 'hojaRuta', abierto: hojaRuta.value !== null, cerrar: cerrarHojaRuta },
  { key: 'miRuta', abierto: miRuta.value !== null, cerrar: cerrarMiRuta },
  { key: 'entrega', abierto: entregando.value !== null, cerrar: () => { entregando.value = null } },
])

// ── Datos ──────────────────────────────────────────────────────────────
let carga = 0
async function cargar(callado = false) {
  const esta = ++carga
  try {
    const r = await api.get('/api/despacho')
    if (esta !== carga) return
    const data = r?.data?.pedidos ? r.data : r
    pedidos.value = data.pedidos
    zonasCatalogo.value = data.zonas || []
    misRepartos.value = data.mis_repartos
    hoy.value = data.hoy
    error.value = ''
    const vivos = new Set(data.pedidos.map(p => p.id))
    for (const id of elegidos) if (!vivos.has(id)) elegidos.delete(id)
  } catch (e) {
    if (esta === carga && !callado) error.value = e?.status ? (e.message || 'No se pudieron cargar los pedidos.') : 'No hay conexión. Probá de nuevo cuando tengas señal.'
  } finally {
    if (esta === carga) cargando.value = false
  }
}

let refresco = null
function refrescar() {
  if (document.hidden || ocupado.value || entregando.value || cargando.value) return
  cargar(true)
}
async function cargarNegocio() {
  try {
    const datos = await api.get('/api/autoventa/ticket-config')
    if (datos) negocio.value = datos
  } catch { /* el remito usa el nombre por defecto */ }
}
onMounted(() => {
  cargar()
  cargarNegocio()
  refresco = setInterval(refrescar, 45000)
  document.addEventListener('visibilitychange', refrescar)
})
onUnmounted(() => {
  clearInterval(refresco)
  document.removeEventListener('visibilitychange', refrescar)
})

// ── Zonas y solapas ────────────────────────────────────────────────────
const zonaDe = p => p.cliente_zona_id ?? SIN_ZONA
const esMioEnCalle = p => Boolean(p.reparto?.mio && p.reparto.estado === 'EN_RUTA')
const esMioSinSalir = p => Boolean(p.reparto?.mio && ESTADOS_SIN_SALIR.includes(p.reparto.estado))
const esMio = p => esMioEnCalle(p) || esMioSinSalir(p)
const enSolapa = (p, key) => {
  if (key === 'mio') return esMio(p)
  if (key === 'entregar') return ['PREPARADO', 'REPROGRAMADO', 'EN_RUTA'].includes(p.estado) && !esMio(p)
  return SOLAPAS.find(s => s.key === key).estados.includes(p.estado)
}

const zonas = computed(() => {
  const mapa = new Map()
  for (const z of zonasCatalogo.value) mapa.set(z.id, { id: z.id, nombre: z.nombre || 'Zona', pedidos: [] })
  for (const p of pedidos.value) {
    const id = zonaDe(p)
    if (!mapa.has(id)) mapa.set(id, { id, nombre: p.cliente_zona_nombre || 'Sin zona', pedidos: [] })
    mapa.get(id).pedidos.push(p)
  }
  const orden = [...mapa.values()].sort((a, b) => (a.id === SIN_ZONA) - (b.id === SIN_ZONA) || a.nombre.localeCompare(b.nombre, 'es'))
  if (orden.length > 1) orden.unshift({ id: TODAS, nombre: 'Todas las zonas', pedidos: pedidos.value })
  return orden.map(z => ({ ...z, cuentas: SOLAPAS.map(s => z.pedidos.filter(p => enSolapa(p, s.key)).length) }))
})
// Cada zona conserva siempre su color. Sin violeta: es del minorista.
const COLORES_ZONA = ['14, 165, 233', '245, 158, 11', '244, 63, 94', '132, 204, 22', '249, 115, 22']
function colorZona(id) {
  if (id === TODAS) return '16, 185, 129'
  if (id === SIN_ZONA) return '148, 163, 184'
  return COLORES_ZONA[id % COLORES_ZONA.length]
}
const nombreLugar = computed(() => lugar.value === MIO ? 'Entrego yo' : zonas.value.find(z => z.id === lugar.value)?.nombre || 'Zona')
const delLugar = computed(() => {
  if (lugar.value === TODAS) return pedidos.value
  if (lugar.value === MIO) return pedidos.value.filter(esMio)
  return pedidos.value.filter(p => zonaDe(p) === lugar.value)
})
const cuenta = key => delLugar.value.filter(p => enSolapa(p, key)).length
const actual = computed(() => SOLAPAS.find(s => s.key === solapa.value))
const deLaSolapa = computed(() => lugar.value === MIO ? delLugar.value : delLugar.value.filter(p => enSolapa(p, solapa.value)))
const miosEnCalle = computed(() => deLaSolapa.value.filter(esMioEnCalle))
const miosSinSalir = computed(() => deLaSolapa.value.filter(esMioSinSalir))
const pedidosMio = computed(() => deLaSolapa.value.filter(esMio))
const enEntregoYo = computed(() => lugar.value !== null && (lugar.value === MIO || solapa.value === 'mio'))
const mostrarBuscadorMio = computed(() => enEntregoYo.value && pedidosMio.value.length > 0)
const mostrarPieMio = computed(() => enEntregoYo.value && pedidosMio.value.length > 0)

const normalizarBusqueda = texto => String(texto || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
const busquedaMioActiva = computed(() => normalizarBusqueda(busquedaMio.value).trim())
const textoPedidoMio = p => normalizarBusqueda([
  p.cliente_nombre, p.numero, p.cliente_direccion, p.observaciones,
  ...(p.items || []).map(i => i.producto_nombre),
].filter(Boolean).join(' '))
const coincideBusquedaMio = p => !busquedaMioActiva.value || textoPedidoMio(p).includes(busquedaMioActiva.value)
const miosEnCalleVisibles = computed(() => miosEnCalle.value.filter(coincideBusquedaMio))
const miosSinSalirVisibles = computed(() => miosSinSalir.value.filter(coincideBusquedaMio))
const totalVisiblesMio = computed(() => miosEnCalleVisibles.value.length + miosSinSalirVisibles.value.length)
const sinResultadosMio = computed(() => Boolean(busquedaMioActiva.value) && !totalVisiblesMio.value)
const libres = computed(() => deLaSolapa.value.filter(p => !p.reparto && p.estado !== 'EN_RUTA'))
const ajenos = computed(() => deLaSolapa.value.filter(p => !esMio(p) && !libres.value.includes(p)))

const todosMiosEnCalle = computed(() => pedidos.value.filter(esMioEnCalle))
const todosMiosSinSalir = computed(() => pedidos.value.filter(esMioSinSalir))
const cobrado = computed(() => misRepartos.value.reduce((s, r) => s + r.caja.total, 0))
const hechas = computed(() => misRepartos.value.flatMap(r => r.hechas))
const textoMio = computed(() => {
  const partes = []
  const n = todosMiosEnCalle.value.length
  if (n) partes.push(`Te ${n === 1 ? 'falta' : 'faltan'} ${n}`)
  if (todosMiosSinSalir.value.length) partes.push(`${todosMiosSinSalir.value.length} en hoja de ruta`)
  if (!n && !todosMiosSinSalir.value.length) partes.push('Terminaste')
  if (misRepartos.value.length || cobrado.value) partes.push(`Cobraste ${fc(cobrado.value)}`)
  return partes.join(' · ')
})

function abrirLugar(id) {
  lugar.value = id
  abierto.value = null
  aviso.value = null
  busquedaMio.value = ''
  elegidos.clear()
  if (id === MIO) { solapa.value = 'mio'; return }
  // Entra donde hay trabajo.
  solapa.value = (SOLAPAS.find(s => s.key !== 'nuevos' && cuenta(s.key)) || SOLAPAS.find(s => cuenta(s.key)) || SOLAPAS[1]).key
}
function abrirSolapa(key) {
  solapa.value = key
  abierto.value = null
  aviso.value = null
  busquedaMio.value = ''
  elegidos.clear()
}

const dia = iso => iso.split('-').reverse().slice(0, 2).join('/')
const esFuturo = p => Boolean(p.dia_entrega && p.dia_entrega > hoy.value)
function marcas(p) {
  const m = []
  if (p.cargandose) m.push({ texto: 'Se está cargando', tono: 'neutro' })
  if (p.estado === 'REPROGRAMADO') m.push({ texto: 'Volver a llevar', tono: 'aviso' })
  if (esFuturo(p)) m.push({ texto: `Para el ${dia(p.dia_entrega)}`, tono: 'neutro' })
  else if (p.dia_pedido && p.dia_pedido < hoy.value) m.push({ texto: `Del ${dia(p.dia_pedido)}`, tono: 'aviso' })
  if (p.reparto && !esMio(p)) {
    if (p.reparto.estado === 'EN_RUTA') m.push({ texto: `Lo lleva ${p.reparto.repartidor_nombre || 'otra persona'}`, tono: 'bien' })
    else if (p.reparto.repartidor_nombre) m.push({ texto: `Lo lleva ${p.reparto.repartidor_nombre} · sin salir`, tono: 'neutro' })
    else m.push({ texto: `En hoja de ruta #${p.reparto.id} · sin asignar`, tono: 'neutro' })
  }
  if (esMioSinSalir(p)) m.push({ texto: `En tu hoja de ruta #${p.reparto.id} · sin salir`, tono: 'neutro' })
  if (lugar.value === TODAS || lugar.value === MIO) m.push({ texto: p.cliente_zona_nombre || 'Sin zona', tono: 'neutro' })
  return m
}

// Los botones masivos toman lo elegido o toda la solapa, salvo lo que es para
// otro día y lo que alguien está cargando ahora.
const marcados = computed(() => libres.value.filter(p => elegidos.has(p.id)))
const paraMasivo = computed(() => marcados.value.length ? marcados.value : libres.value.filter(p => !esFuturo(p) && !p.cargandose))
const cuantos = computed(() => {
  const n = paraMasivo.value.length
  if (marcados.value.length) return n === 1 ? '1 elegido' : `${n} elegidos`
  return n === libres.value.length && n > 1 ? `todos (${n})` : `${n}`
})
function elegir(id) {
  elegidos.has(id) ? elegidos.delete(id) : elegidos.add(id)
}

// ── Acciones ───────────────────────────────────────────────────────────
const ids = ps => ps.map(p => p.id)
async function hacer(ruta, cuerpo, exito) {
  if (ocupado.value) return null
  ocupado.value = true
  aviso.value = null
  try {
    const r = await api.post(`/api/despacho/${ruta}`, cuerpo)
    const data = r?.data?.hechos != null ? r.data : r
    if (data.hechos) toast.success(exito(data.hechos))
    const lineas = [...(data.omitidos || []).map(o => `${o.numero || 'Pedido'}: ${o.motivo}`), ...(data.avisos || [])]
    if (lineas.length) aviso.value = { titulo: data.omitidos?.length ? (data.hechos ? 'Algunos no pasaron' : 'No pasó ninguno') : 'Para tener en cuenta', lineas }
    elegidos.clear()
    abierto.value = null
    return data
  } catch (e) {
    toast.error(e?.message || 'No se pudo hacer. Probá de nuevo.')
    return null
  } finally {
    await cargar(true)
    ocupado.value = false
  }
}
const plural = (n, uno, varios) => n === 1 ? `1 pedido ${uno}` : `${n} pedidos ${varios}`

const confirmarPedidos = (ps, conStock = false) => hacer('confirmar', { pedido_ids: ids(ps), solo_con_stock: conStock }, n => plural(n, 'pasó a Para armar', 'pasaron a Para armar'))
const armar = ps => hacer('armar', { pedido_ids: ids(ps) }, n => plural(n, 'pasó a Por entregar', 'pasaron a Por entregar'))
const desarmar = p => hacer('desarmar', { pedido_ids: [p.id] }, () => 'Volvió a Para armar')
const llevar = ps => hacer('llevar', { pedido_ids: ids(ps) }, n => plural(n, 'a tu nombre. Ya podés salir.', 'a tu nombre. Ya podés salir.'))
const soltar = ps => hacer('soltar', { pedido_ids: ids(ps) }, n => plural(n, 'quedó libre', 'quedaron libres'))

async function descartar(p) {
  const ok = await confirmar({
    titulo: `¿Descartar el pedido de ${p.cliente_nombre || 'este cliente'}?`,
    texto: `Son ${fc(p.total)}. No se puede deshacer.`, aceptar: 'Descartar', peligro: true,
  })
  if (ok) hacer(`${p.id}/descartar`, {}, () => 'Pedido descartado')
}

const AVANCE = {
  nuevos: { label: 'Confirmar', icon: 'fa-check', accion: confirmarPedidos },
  armar: { label: 'Armado', icon: 'fa-box-open', accion: armar },
  entregar: { label: 'Lo llevo yo', icon: 'fa-truck-fast', accion: llevar },
}
const avance = computed(() => AVANCE[solapa.value])
function retroceso(p) {
  if (p.estado === 'PREPARADO') return { label: 'A Para armar', icon: 'fa-rotate-left', accion: desarmar }
  if (p.estado === 'REPROGRAMADO') return null
  return { label: 'Descartar', icon: 'fa-trash-can', accion: descartar, soloIcono: true }
}

const puedeModificar = p => ['BORRADOR', 'CONFIRMADO'].includes(p.estado) && !p.reparto &&
  (['admin', 'encargado'].includes(auth.currentUser?.rol) || (auth.currentUser?.rol === 'preventista' && p.preventista_id === auth.currentUser?.id))
const puedeLiberar = p => ['admin', 'encargado'].includes(auth.currentUser?.rol) &&
  ['EN_RUTA', 'PLANIFICADO', 'EN_PREPARACION'].includes(p.reparto?.estado)
const puedeSalirReparto = p => {
  if (!['PLANIFICADO', 'EN_PREPARACION', 'CARGADO'].includes(p.reparto?.estado)) return false
  return ['admin', 'encargado'].includes(auth.currentUser?.rol) || Boolean(p.reparto?.mio)
}
const salirReparto = p => hacer(`reparto/${p.reparto.id}/salir`, {}, n => plural(n, 'salió a la calle', 'salieron a la calle'))
async function modificar(p) {
  ocupado.value = true
  try {
    if (p.estado === 'CONFIRMADO') await api.post(`/api/pedidos/${p.id}/reabrir`)
    router.push({ path: '/pedidos/nuevo', query: { pedido_id: p.id } })
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el pedido')
  } finally {
    ocupado.value = false
  }
}

async function verMercaderiaDe(ps) {
  if (ocupado.value || !ps?.length) return
  ocupado.value = true
  try {
    const r = await api.post('/api/despacho/mercaderia', { pedido_ids: ids(ps) })
    lista.value = Array.isArray(r) ? r : r.data
  } catch (e) {
    toast.error(e?.message || 'No se pudo armar la lista')
  } finally {
    ocupado.value = false
  }
}
const verMercaderia = () => verMercaderiaDe(paraMasivo.value)
const verMercaderiaMio = () => verMercaderiaDe(pedidosMio.value)
async function verCaidos() {
  if (ocupado.value) return
  ocupado.value = true
  try {
    caidos.value = await api.get('/api/despacho/caidos')
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar')
  } finally {
    ocupado.value = false
  }
}
const porRubro = computed(() => {
  const mapa = new Map()
  for (const f of lista.value || []) mapa.set(f.rubro, [...(mapa.get(f.rubro) || []), f])
  return [...mapa]
})
const numero = n => Number(n).toLocaleString('es-AR', { maximumFractionDigits: 2 })
function cantidadLista(f) {
  if (!f.cantidad_bultos) return `${numero(f.cantidad_unidades)} u.`
  const bultos = `${f.cantidad_bultos} ${f.cantidad_bultos === 1 ? 'bulto' : 'bultos'}`
  return f.unidades_sueltas ? `${bultos} + ${numero(f.unidades_sueltas)} u.` : bultos
}

const tituloRemito = computed(() => {
  const ps = remito.value || []
  if (!ps.length) return 'Remito'
  if (ps.length > 1) return `Remitos (${ps.length})`
  return `Remito · ${ps[0].cliente_nombre || ps[0].numero || 'pedido'}`
})

function cerrarRemito() {
  if (!ocupado.value) remito.value = null
}
function abrirRemito(ps) {
  if (ocupado.value || !ps?.length) return
  remito.value = ps
}

async function generarPdfRemitos(ps) {
  if (ocupado.value || !ps?.length) return false
  ocupado.value = true
  try {
    const blob = await api.request('POST', '/api/despacho/remitos', { pedido_ids: ids(ps) }, null, { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const a = Object.assign(document.createElement('a'), { href: url, download: `remitos_${hoy.value}.pdf` })
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    return true
  } catch {
    toast.error('No se pudo generar el PDF')
    return false
  } finally {
    ocupado.value = false
  }
}

async function sacarRemitoPdf() {
  if (ocupado.value) return
  remitoTrabajando.value = 'pdf'
  try {
    if (await generarPdfRemitos(remito.value || [])) remito.value = null
  } finally {
    remitoTrabajando.value = ''
  }
}

async function imprimirRemitosBt() {
  const ps = remito.value || []
  if (ocupado.value || !ps.length) return
  if (!printer.supported.value) {
    toast.error('Este navegador no soporta impresora Bluetooth. Usá PDF.')
    return
  }
  ocupado.value = true
  remitoTrabajando.value = 'bt'
  let hechos = 0
  try {
    // Conectar directo desde el click: el diálogo de Web Bluetooth necesita
    // el gesto del usuario (no hacer otra espera antes de requestDevice).
    if (!printer.connected.value) await printer.connect()
    for (const p of ps) {
      await printer.printRemito(p, negocio.value)
      hechos += 1
      if (hechos < ps.length) await new Promise(r => setTimeout(r, 250))
    }
    try {
      await api.post('/api/despacho/remitos/impresos', { pedido_ids: ids(ps) })
    } catch { /* ya salió impreso; el PDF también lo marca */ }
    toast.success(ps.length === 1 ? 'Remito enviado a la impresora' : `${ps.length} remitos enviados a la impresora`)
    remito.value = null
  } catch (e) {
    const motivo = e?.name === 'NotFoundError' ? 'No se eligió ninguna impresora' : (e?.message || 'No se pudo imprimir')
    if (hechos) toast.warning(`Se imprimieron ${hechos} de ${ps.length}. ${motivo}`)
    else toast.error(`No se pudo imprimir: ${motivo}`)
  } finally {
    if (hechos) await cargar(true)
    ocupado.value = false
    remitoTrabajando.value = ''
  }
}

function cerrarHojaRuta() {
  if (!ocupado.value) {
    hojaRuta.value = null
    hojaRepartidor.value = ''
  }
}

function abrirHojaRuta(ps) {
  if (ocupado.value || !ps?.length || !puedePlanificarRuta.value) return
  hojaRepartidor.value = ''
  hojaRuta.value = { pedidos: ps, preview: null, error: '' }
  cargarPreviewHojaRuta()
}

async function cargarPreviewHojaRuta() {
  const actual = hojaRuta.value
  if (!actual || ocupado.value) return
  ocupado.value = true
  actual.error = ''
  actual.preview = null
  try {
    const preview = await api.post('/api/despacho/hoja-ruta/preview', { pedido_ids: ids(actual.pedidos) })
    if (hojaRuta.value === actual) actual.preview = preview
  } catch (e) {
    if (hojaRuta.value === actual) actual.error = e?.message || 'No se pudo calcular la hoja de ruta'
  } finally {
    ocupado.value = false
  }
}

function textoMetodoRuta(p) {
  if (!p) return ''
  if (p.metodo === 'APRENDIDO') {
    const n = Number(p.recorridos) || 0
    return n > 0
      ? `Recorrido aprendido ${n === 1 ? 'del último reparto' : `de los últimos ${n} repartos`} de la zona.`
      : 'Recorrido aprendido de la zona.'
  }
  if (p.metodo === 'CERCANIA') return p.con_deposito ? 'Paradas ordenadas por cercanía desde el depósito.' : 'Paradas ordenadas por cercanía.'
  return 'Sin ubicaciones cargadas: se respeta el orden de los pedidos.'
}

function textoDistanciaRuta(p, origen = 'el depósito') {
  if (!p || !(Number(p.distancia_km) > 0)) return ''
  return p.con_deposito
    ? `Distancia aproximada desde ${origen} hasta la última parada: ${p.distancia_km} km`
    : `Distancia aproximada entre paradas: ${p.distancia_km} km`
}

async function crearHojaRuta() {
  const actual = hojaRuta.value
  if (!actual?.preview || ocupado.value) return
  ocupado.value = true
  try {
    const resp = await api.post('/api/despacho/hoja-ruta', {
      pedido_ids: ids(actual.pedidos),
      repartidor_id: hojaRepartidor.value ? Number(hojaRepartidor.value) : null,
    })
    const data = resp?.reparto_id != null ? resp : (resp?.data || resp)
    const repartoId = data?.reparto_id
    toast.success(`Hoja de ruta #${repartoId} armada con ${data?.paradas || actual.preview.paradas_count} parada(s)`)
    hojaRuta.value = null
    hojaRepartidor.value = ''
    await cargar(true)
  } catch (e) {
    toast.error(e?.message || 'No se pudo armar la hoja de ruta')
  } finally {
    ocupado.value = false
  }
}

const ESTADO_REPARTO = { PLANIFICADO: 'Sin salir', EN_PREPARACION: 'En preparación', CARGADO: 'Cargado', EN_RUTA: 'En la calle' }

function cerrarMiRuta() {
  if (!ocupado.value) miRuta.value = null
}

function abrirMiRuta() {
  if (ocupado.value || !pedidosMio.value.length) return
  miRutaInicio.value = null
  ubicandoMiRuta.value = false
  miRuta.value = { pedidos: [...pedidosMio.value], preview: null, error: '' }
  cargarPreviewMiRuta()
}

const hayDeposito = computed(() => Boolean(miRuta.value?.preview?.deposito_configurado))
const esAdmin = computed(() => auth.currentUser?.rol === 'admin')
const inicioRutaTexto = computed(() => {
  if (miRutaInicio.value) return `Mi ubicación (${miRutaInicio.value.lat}, ${miRutaInicio.value.lng})`
  if (miRuta.value?.preview) {
    return hayDeposito.value
      ? 'Depósito configurado en Ajustes'
      : 'Sin depósito configurado: se mide entre paradas'
  }
  return 'Depósito configurado en Ajustes'
})

function cuerpoRecorridoMio(ps) {
  const cuerpo = { pedido_ids: ids(ps) }
  if (miRutaInicio.value) {
    cuerpo.inicio_lat = miRutaInicio.value.lat
    cuerpo.inicio_lng = miRutaInicio.value.lng
  }
  return cuerpo
}

function usarMiUbicacionRuta() {
  if (ocupado.value || ubicandoMiRuta.value) return
  if (!navigator.geolocation) {
    toast.warning('Este dispositivo no permite compartir la ubicación')
    return
  }
  ubicandoMiRuta.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      ubicandoMiRuta.value = false
      miRutaInicio.value = {
        lat: Number(pos.coords.latitude.toFixed(6)),
        lng: Number(pos.coords.longitude.toFixed(6)),
      }
      cargarPreviewMiRuta()
    },
    () => {
      ubicandoMiRuta.value = false
      toast.error('No se pudo obtener la ubicación')
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
  )
}

function usarDepositoRuta() {
  if (ocupado.value || ubicandoMiRuta.value || !miRutaInicio.value) return
  miRutaInicio.value = null
  cargarPreviewMiRuta()
}

async function guardarDepositoRuta() {
  if (!esAdmin.value || !miRutaInicio.value || ocupado.value || ubicandoMiRuta.value || guardandoDeposito.value) return
  guardandoDeposito.value = true
  try {
    const { lat, lng } = miRutaInicio.value
    await api.put('/api/config/ajustes', { clave: 'deposito_lat', valor: String(lat), descripcion: '' })
    await api.put('/api/config/ajustes', { clave: 'deposito_lng', valor: String(lng), descripcion: '' })
    toast.success('Depósito guardado')
    miRutaInicio.value = null
    cargarPreviewMiRuta()
  } catch (e) {
    toast.error(e?.message || 'No se pudo guardar el depósito')
  } finally {
    guardandoDeposito.value = false
  }
}

async function cargarPreviewMiRuta() {
  const actual = miRuta.value
  if (!actual || ocupado.value) return
  ocupado.value = true
  actual.error = ''
  actual.preview = null
  try {
    const preview = await api.post('/api/despacho/recorrido/preview', cuerpoRecorridoMio(actual.pedidos))
    if (miRuta.value === actual) actual.preview = preview
  } catch (e) {
    if (miRuta.value === actual) actual.error = e?.message || 'No se pudo calcular la mejor ruta'
  } finally {
    ocupado.value = false
  }
}

async function aplicarMiRuta() {
  const actual = miRuta.value
  if (!actual?.preview || ocupado.value || ubicandoMiRuta.value) return
  ocupado.value = true
  try {
    const resp = await api.post('/api/despacho/recorrido/aplicar', cuerpoRecorridoMio(actual.pedidos))
    const data = resp?.cambiado != null ? resp : (resp?.data || resp)
    toast.success(data?.cambiado ? 'Recorrido ordenado' : 'Las paradas ya estaban en el mejor orden')
    miRuta.value = null
    await cargar(true)
  } catch (e) {
    toast.error(e?.message || 'No se pudo ordenar el recorrido')
  } finally {
    ocupado.value = false
  }
}

async function alEntregar({ pedido, estado }) {
  entregando.value = null
  toast.success({ ENTREGADO: 'Entregado. Ya está en Ventas.', PARCIAL: 'Entregado en parte. El resto vuelve a Por entregar.', RECHAZADO: 'Anotado como rechazado.', REPROGRAMADO: 'Vuelve a Por entregar.' }[estado])
  if (abierto.value === pedido.id) abierto.value = null
  await cargar(true)
}
async function alFallar({ pedido, error: e }) {
  await cargar(true)
  const sigue = pedidos.value.find(p => p.id === pedido.id && esMioEnCalle(p))
  if (sigue || !e?.status) {
    toast.error(e?.status ? e.message : 'No se pudo confirmar por falta de señal. Lo que cargaste sigue acá.')
  } else {
    entregando.value = null
    toast.success('La entrega ya estaba registrada')
  }
}

async function rendir() {
  const ok = await confirmar({
    titulo: cobrado.value ? 'Rendir la caja' : 'Terminar el reparto',
    texto: cobrado.value ? `Entregás ${fc(cobrado.value)} a la caja central.` : 'No hay nada cobrado para rendir.',
    aceptar: cobrado.value ? 'Rendir' : 'Terminar',
  })
  if (!ok || ocupado.value) return
  ocupado.value = true
  try {
    for (const r of misRepartos.value) await api.post(`/api/caja-reparto/reparto/${r.id}/cerrar`, {})
    toast.success('Listo, quedó rendido')
    lugar.value = null
  } catch (e) {
    toast.error(e?.message || 'No se pudo rendir la caja')
  } finally {
    await cargar(true)
    ocupado.value = false
  }
}
const MEDIO = { efectivo: 'Efectivo', transferencia: 'Transferencia', cheque: 'Cheque' }
const totales = computed(() => {
  const t = {}
  for (const r of misRepartos.value) for (const [m, v] of Object.entries(r.caja.totales_por_medio)) t[m] = (t[m] || 0) + v
  return Object.entries(t)
})
const ENTREGA = { ENTREGADO: 'Entregado', PARCIAL: 'En parte', RECHAZADO: 'Rechazado', REPROGRAMADO: 'Volver a llevar' }
</script>

<template>
  <div class="despacho dark fixed inset-x-0 top-0 z-[45] flex flex-col text-slate-100 md:relative md:z-auto md:rounded-3xl md:overflow-hidden md:border md:border-white/10">
    <header class="shrink-0 border-b border-white/[0.07] bg-slate-950/70 backdrop-blur-xl pt-[env(safe-area-inset-top)]">
      <div class="mx-auto max-w-3xl w-full flex items-center gap-1 h-14 px-2">
        <button type="button" class="icono" :class="lugar === null && 'md:!hidden'" :aria-label="lugar === null ? 'Volver al inicio' : 'Volver a las zonas'" @click="lugar === null ? router.push('/dashboard') : lugar = null"><i class="fa-solid fa-arrow-left"></i></button>
        <h1 class="flex-1 min-w-0 truncate px-1.5 md:px-2.5 font-display text-lg font-extrabold !text-white">{{ lugar === null ? 'Despacho' : nombreLugar }}</h1>
        <button type="button" class="icono" aria-label="Actualizar" :disabled="ocupado" @click="cargar()"><i class="fa-solid fa-rotate" :class="ocupado && 'fa-spin'"></i></button>
      </div>
      <nav v-if="lugar !== null && lugar !== MIO" class="mx-auto max-w-3xl w-full grid grid-cols-4 gap-1 px-3 pb-2.5" aria-label="Estado de los pedidos">
        <button v-for="s in SOLAPAS" :key="s.key" type="button" class="pos-chip min-h-[44px] justify-center !gap-1 px-0.5 text-[11px] font-bold" :class="solapa === s.key && 'pos-chip-activo'" :aria-current="solapa === s.key ? 'page' : undefined" :aria-label="s.labelLargo" :title="s.labelLargo" @click="abrirSolapa(s.key)">
          {{ s.label }}<span class="font-mono-data text-[11px] tabular-nums" :class="solapa === s.key ? 'text-white' : 'text-slate-400'">{{ cuenta(s.key) }}</span>
        </button>
      </nav>
    </header>

    <main class="flex-1 min-h-0 overflow-y-auto overscroll-contain">
      <div class="mx-auto max-w-3xl w-full px-3 py-3 space-y-2">
        <div v-if="error" role="alert" class="rounded-2xl border border-red-400/25 bg-red-500/10 p-4 text-sm text-red-200">
          <p>{{ error }}</p>
          <button type="button" class="pos-btn-ghost mt-3 h-11 px-4 text-sm" @click="cargar()">Reintentar</button>
        </div>
        <template v-if="cargando">
          <div v-for="i in 4" :key="i" class="h-[76px] rounded-2xl bg-white/[0.04] animate-pulse"></div>
        </template>

        <!-- Zonas -->
        <template v-else-if="lugar === null">
          <button v-if="misRepartos.length || todosMiosSinSalir.length" type="button" class="zona zona-mia" @click="abrirLugar(MIO)">
            <span class="flex-1 min-w-0">
              <span class="block font-display text-base font-extrabold !text-white">Entrego yo</span>
              <span class="block mt-0.5 text-sm text-emerald-50">{{ textoMio }}</span>
            </span>
            <i class="fa-solid fa-chevron-right text-xs"></i>
          </button>
          <button v-for="z in zonas" :key="z.id" type="button" class="zona zona-color" :style="{ '--zona': colorZona(z.id) }" @click="abrirLugar(z.id)">
            <span class="flex-1 min-w-0">
              <span class="block font-display text-base font-extrabold !text-white truncate">{{ z.nombre }}</span>
              <span class="mt-1.5 grid grid-cols-4 gap-1.5">
                <span v-for="(s, i) in SOLAPAS" :key="s.key" class="block min-w-0">
                  <span class="block font-mono-data text-xl leading-none font-bold tabular-nums" :class="z.cuentas[i] ? 'text-white' : 'text-slate-400'">{{ z.cuentas[i] }}</span>
                  <span class="block mt-1 text-[11px] text-slate-300 truncate">{{ s.label }}</span>
                </span>
              </span>
            </span>
            <i class="fa-solid fa-chevron-right text-xs text-slate-400"></i>
          </button>
          <button v-if="!error" type="button" class="h-11 px-1 text-sm font-semibold text-slate-400 hover:text-white" @click="verCaidos">Rechazados y anulados</button>
          <div v-if="!pedidos.length && !error" class="py-10 text-center">
            <p class="font-semibold text-slate-200">No hay pedidos pendientes</p>
            <p class="mt-1 text-sm text-slate-400">Los que cargues aparecen acá, por zona.</p>
            <button v-if="auth.currentUser?.rol !== 'repartidor'" type="button" class="pos-btn-primary mt-4 h-12 px-5 text-sm" @click="router.push('/pedidos/nuevo')">Cargar un pedido</button>
          </div>
        </template>

        <!-- Pedidos -->
        <template v-else>
          <div v-if="aviso" role="status" class="flex items-start gap-2 rounded-2xl border border-amber-400/25 bg-amber-500/10 pl-4 py-2 pr-1 text-sm text-amber-100">
            <div class="flex-1 min-w-0 py-1.5">
              <p class="font-bold">{{ aviso.titulo }}</p>
              <p v-for="l in aviso.lineas" :key="l" class="mt-1">{{ l }}</p>
            </div>
            <button type="button" class="icono" aria-label="Cerrar aviso" @click="aviso = null"><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div v-if="mostrarBuscadorMio" class="sticky top-0 z-10 -mx-3 px-3 py-2 bg-[#05070f]/95 backdrop-blur">
            <div class="relative">
              <i class="fa-solid fa-magnifying-glass pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-xs text-slate-400" aria-hidden="true"></i>
              <input
                v-model="busquedaMio"
                type="search"
                inputmode="search"
                enterkeyhint="search"
                placeholder="Buscar cliente, pedido o dirección"
                aria-label="Buscar en Entrego yo"
                class="pos-input h-11 w-full pl-9 pr-11 text-base md:text-sm"
              >
              <button v-if="busquedaMio" type="button" class="absolute right-1 top-1/2 -translate-y-1/2 w-11 h-11 flex items-center justify-center text-slate-400 active:text-white" aria-label="Limpiar búsqueda" @click="busquedaMio = ''">
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
            <p v-if="busquedaMioActiva" class="mt-1 px-1 text-[11px] text-slate-400">{{ totalVisiblesMio }} de {{ pedidosMio.length }} pedido(s)</p>
          </div>

          <template v-if="miosEnCalleVisibles.length">
            <h2 class="titulo">En la calle</h2>
            <PedidoTarjeta v-for="p in miosEnCalleVisibles" :key="p.id" :pedido="p" :abierto="abierto === p.id" :marcas="marcas(p)" :ocupado="ocupado" :mostrar-ubicacion="true" @abrir="abierto = abierto === p.id ? null : p.id">
              <template #acciones>
                <button type="button" class="pos-btn-ghost h-11 px-3.5 text-sm" @click="abrirRemito([p])"><i class="fa-solid fa-print"></i>Remito</button>
                <button type="button" class="pos-btn-ghost h-11 px-3.5 text-sm" :disabled="ocupado" @click="soltar([p])">No lo llevo</button>
              </template>
              <div class="px-3 pb-3"><button type="button" class="pos-btn-success w-full h-12 text-sm" @click="entregando = p"><i class="fa-solid fa-box-open"></i>Entregar y cobrar</button></div>
            </PedidoTarjeta>
          </template>

          <template v-if="miosSinSalirVisibles.length">
            <h2 class="titulo">Sin salir</h2>
            <PedidoTarjeta v-for="p in miosSinSalirVisibles" :key="p.id" :pedido="p" :abierto="abierto === p.id" :marcas="marcas(p)" :ocupado="ocupado" @abrir="abierto = abierto === p.id ? null : p.id">
              <template #acciones>
                <button type="button" class="pos-btn-ghost h-11 px-3.5 text-sm" :disabled="ocupado" @click="abrirRemito([p])"><i class="fa-solid fa-print"></i>Remito</button>
              </template>
              <div class="px-3 pb-3"><button type="button" class="pos-btn-primary w-full h-12 text-sm" :disabled="ocupado" @click="salirReparto(p)"><i class="fa-solid fa-truck-fast"></i>Salir a entregar</button></div>
            </PedidoTarjeta>
          </template>

          <section v-if="lugar === MIO && misRepartos.length" class="rounded-2xl border border-white/10 bg-slate-900/60 p-4">
            <div class="flex items-baseline justify-between gap-3">
              <h2 class="text-sm font-semibold text-slate-300">Cobraste</h2>
              <p class="font-display text-2xl font-extrabold tabular-nums !text-white">{{ fc(cobrado) }}</p>
            </div>
            <p v-for="[m, v] in totales" :key="m" class="mt-1 flex justify-between text-sm text-slate-400"><span>{{ MEDIO[m] || m }}</span><span class="font-mono-data">{{ fc(v) }}</span></p>
            <ul v-if="hechas.length" class="mt-3 border-t border-white/[0.07]">
              <li v-for="h in hechas" :key="`${h.pedido_id}-${h.numero}-${h.estado_entrega}`" class="flex items-baseline gap-3 py-2 border-b border-white/[0.06] text-sm">
                <span class="flex-1 min-w-0 truncate text-slate-100">{{ h.cliente_nombre }}</span>
                <span class="text-xs text-slate-400">{{ ENTREGA[h.estado_entrega] }}</span>
                <span class="font-mono-data text-slate-300">{{ fc(h.cobrado) }}</span>
              </li>
            </ul>
            <button v-if="!miosEnCalle.length" type="button" class="pos-btn-success mt-4 w-full h-14 text-base" :disabled="ocupado" @click="rendir">{{ cobrado ? 'Rendir la caja' : 'Terminar el reparto' }}</button>
            <p v-else class="mt-3 text-sm text-slate-400">Vas a poder rendir cuando termines de entregar.</p>
            <button v-if="todosMiosEnCalle.length > 1" type="button" class="pos-btn-ghost mt-3 w-full h-11 text-sm" :disabled="ocupado" @click="soltar(todosMiosEnCalle)">No los llevo: devolver los {{ todosMiosEnCalle.length }}</button>
          </section>

          <h2 v-if="solapa === 'entregar' && libres.length" class="titulo">Sin tomar</h2>
          <PedidoTarjeta
            v-for="p in libres" :key="p.id" :pedido="p" :abierto="abierto === p.id" :marcas="marcas(p)" :ocupado="ocupado"
            :mostrar-ubicacion="solapa === 'entregar'"
            elegible :elegido="elegidos.has(p.id)" :derecha="avance" :izquierda="retroceso(p)"
            @abrir="abierto = abierto === p.id ? null : p.id" @elegir="elegir(p.id)"
            @derecha="avance.accion([p])" @izquierda="retroceso(p).accion(p)"
          >
            <template #acciones>
              <button v-if="puedeModificar(p)" type="button" class="pos-btn-ghost w-11 h-11 px-0 text-sm" :disabled="ocupado" aria-label="Modificar" title="Modificar" @click="modificar(p)"><i class="fa-solid fa-pen" aria-hidden="true"></i></button>
              <button v-if="solapa !== 'nuevos'" type="button" class="pos-btn-ghost h-11 px-3.5 text-sm" :disabled="ocupado" @click="abrirRemito([p])"><i class="fa-solid fa-print"></i>Remito</button>
              <button v-if="retroceso(p)" type="button" class="pos-btn-ghost h-11 text-sm" :class="retroceso(p).soloIcono ? 'w-11 px-0' : 'px-3.5'" :disabled="ocupado" :aria-label="retroceso(p).label" :title="retroceso(p).label" @click="retroceso(p).accion(p)"><i class="fa-solid" :class="retroceso(p).icon" aria-hidden="true"></i><span v-if="!retroceso(p).soloIcono">{{ retroceso(p).label }}</span></button>
              <button type="button" class="pos-btn-primary h-11 px-4 text-sm" :disabled="ocupado" @click="avance.accion([p])"><i class="fa-solid" :class="avance.icon"></i>{{ avance.label }}</button>
            </template>
          </PedidoTarjeta>

          <template v-if="ajenos.length">
            <h2 class="titulo">Los llevan otros</h2>
            <PedidoTarjeta v-for="p in ajenos" :key="p.id" :pedido="p" :abierto="abierto === p.id" :marcas="marcas(p)" :mostrar-ubicacion="solapa === 'entregar'" @abrir="abierto = abierto === p.id ? null : p.id">
              <template v-if="puedeLiberar(p) || puedeSalirReparto(p)" #acciones>
                <button v-if="puedeSalirReparto(p)" type="button" class="pos-btn-primary h-11 px-4 text-sm" :disabled="ocupado" @click="salirReparto(p)"><i class="fa-solid fa-truck-fast"></i>Salir</button>
                <button v-if="puedeLiberar(p)" type="button" class="pos-btn-ghost h-11 px-3.5 text-sm" :disabled="ocupado" @click="soltar([p])">Liberar</button>
              </template>
            </PedidoTarjeta>
          </template>

          <div v-if="sinResultadosMio" class="py-10 text-center">
            <p class="font-semibold text-slate-200">Sin resultados</p>
            <p class="mt-1 text-sm text-slate-400">Ningún pedido coincide con «{{ busquedaMio }}».</p>
            <button type="button" class="pos-btn-ghost mt-4 h-11 px-4 text-sm" @click="busquedaMio = ''">Limpiar búsqueda</button>
          </div>

          <div v-if="!deLaSolapa.length && lugar !== MIO" class="py-14 text-center">
            <p class="font-semibold text-slate-200">{{ actual.vacio }}</p>
            <p class="mt-1 text-sm text-slate-400">{{ actual.ayuda }}</p>
          </div>
        </template>
      </div>
    </main>

    <footer v-if="lugar !== null && lugar !== MIO && libres.length" class="shrink-0 border-t border-white/[0.07] bg-slate-950/85 backdrop-blur-xl pb-[env(safe-area-inset-bottom)]">
      <div class="mx-auto max-w-3xl w-full px-3 py-3 space-y-2">
        <div class="flex gap-2">
          <button v-if="solapa === 'nuevos'" type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !paraMasivo.length" @click="confirmarPedidos(paraMasivo, true)">Solo los que tienen stock</button>
          <template v-else>
            <button type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !paraMasivo.length" @click="verMercaderia"><i class="fa-solid fa-list-check"></i>Mercadería</button>
            <button type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !paraMasivo.length" @click="abrirRemito(paraMasivo)"><i class="fa-solid fa-print"></i>Remitos</button>
            <button v-if="solapa === 'entregar' && puedePlanificarRuta" type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !paraMasivo.length" @click="abrirHojaRuta(paraMasivo)"><i class="fa-solid fa-route"></i>Mejor ruta</button>
          </template>
        </div>
        <button type="button" class="pos-btn-primary w-full h-14 text-base" :disabled="ocupado || !paraMasivo.length" @click="avance.accion(paraMasivo)">
          <i class="fa-solid" :class="avance.icon"></i>{{ { nuevos: 'Confirmar', armar: 'Ya armé', entregar: 'Los llevo yo:' }[solapa] }} {{ cuantos }}
        </button>
      </div>
    </footer>
    <footer v-else-if="mostrarPieMio" class="shrink-0 border-t border-white/[0.07] bg-slate-950/85 backdrop-blur-xl pb-[env(safe-area-inset-bottom)]">
      <div class="mx-auto max-w-3xl w-full px-3 py-3">
        <div class="flex gap-2">
          <button type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !pedidosMio.length" @click="verMercaderiaMio"><i class="fa-solid fa-list-check"></i>Mercadería</button>
          <button type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !pedidosMio.length" @click="abrirRemito(pedidosMio)"><i class="fa-solid fa-print"></i>Remitos</button>
          <button type="button" class="pos-btn-ghost flex-1 h-11 text-sm" :disabled="ocupado || !pedidosMio.length" @click="abrirMiRuta"><i class="fa-solid fa-route"></i>Mejor ruta</button>
        </div>
      </div>
    </footer>

    <PosSheet :model-value="lista !== null" titulo="Mercadería para juntar" @update:model-value="lista = null">
      <div class="px-4 pb-5">
        <section v-for="[rubro, filas] in porRubro" :key="rubro">
          <h3 class="titulo pt-4">{{ rubro }}</h3>
          <p v-for="f in filas" :key="f.producto_id" class="flex items-baseline gap-3 py-2.5 border-b border-white/[0.06]">
            <span class="flex-1 min-w-0 text-sm text-slate-100">{{ f.producto_nombre }}<span v-if="f.faltante" class="block text-xs font-semibold text-rose-300">Faltan {{ numero(f.faltante) }} u. en stock</span></span>
            <span class="shrink-0 font-mono-data text-sm font-bold text-white">{{ cantidadLista(f) }}</span>
          </p>
        </section>
      </div>
    </PosSheet>
    <PosSheet :model-value="caidos !== null" titulo="Rechazados y anulados" @update:model-value="caidos = null">
      <div class="px-4 pt-2 pb-5">
        <p v-if="!caidos?.length" class="py-8 text-center text-sm text-slate-400">Ninguno en los últimos 7 días.</p>
        <div v-for="p in caidos" :key="p.id" class="py-2.5 border-b border-white/[0.06]">
          <p class="flex items-baseline gap-3 text-sm"><span class="flex-1 min-w-0 truncate font-semibold text-slate-100">{{ p.cliente_nombre || 'Sin cliente' }}</span><span class="font-mono-data text-slate-300">{{ fc(p.total) }}</span></p>
          <p class="mt-0.5 text-xs text-slate-400">{{ p.estado === 'ANULADO' ? 'Anulado' : 'Rechazado' }} el {{ dia(p.dia) }} · {{ p.numero }}</p>
          <p v-if="p.observaciones" class="mt-0.5 text-xs text-slate-400 whitespace-pre-line">{{ p.observaciones }}</p>
        </div>
      </div>
    </PosSheet>
    <PosSheet :model-value="remito !== null" :titulo="tituloRemito" :bloqueada="ocupado" @update:model-value="cerrarRemito">
      <div class="px-4 pt-1 pb-5 space-y-3">
        <p class="text-sm text-slate-400">
          <template v-if="remito?.length > 1">{{ remito.length }} pedidos seleccionados. </template>
          Elegí cómo sacar {{ remito?.length > 1 ? 'los remitos' : 'el remito' }}.
        </p>
        <button type="button" class="pos-btn-primary w-full h-14 text-base" :disabled="ocupado" @click="sacarRemitoPdf">
          <i class="fa-solid" :class="remitoTrabajando === 'pdf' ? 'fa-circle-notch fa-spin' : 'fa-file-pdf'"></i>PDF
        </button>
        <button type="button" class="pos-btn-ghost w-full h-14 text-base" :disabled="ocupado || !printer.supported.value" @click="imprimirRemitosBt">
          <i class="fa-solid" :class="remitoTrabajando === 'bt' ? 'fa-circle-notch fa-spin' : 'fa-print'"></i>Impresora BT
        </button>
        <p v-if="!printer.supported.value" class="text-center text-xs text-amber-200/80">
          Este navegador no soporta impresora Bluetooth. Usá PDF desde Chrome en Android.
        </p>
      </div>
    </PosSheet>
    <PosSheet :model-value="hojaRuta !== null" titulo="Mejor hoja de ruta" :bloqueada="ocupado" @update:model-value="cerrarHojaRuta">
      <div class="px-4 pt-1 pb-5 space-y-3">
        <div v-if="!hojaRuta?.preview && !hojaRuta?.error" class="py-8 text-center text-sm text-slate-400">
          <i class="fa-solid fa-circle-notch fa-spin mr-2"></i>Calculando el mejor orden...
        </div>
        <template v-else-if="hojaRuta?.error">
          <p class="rounded-xl border border-rose-400/25 bg-rose-500/10 p-3 text-sm text-rose-200">{{ hojaRuta.error }}</p>
          <button type="button" class="pos-btn-ghost w-full h-12 text-sm" :disabled="ocupado" @click="cargarPreviewHojaRuta">Reintentar</button>
        </template>
        <template v-else-if="hojaRuta?.preview">
          <p class="text-sm text-slate-400">
            {{ hojaRuta.preview.paradas_count }} parada(s) · {{ hojaRuta.preview.pedidos_count }} pedido(s)
          </p>
          <div class="rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2.5 text-xs text-slate-300 space-y-1">
            <p><i class="fa-solid fa-route mr-1.5 text-emerald-300"></i>{{ textoMetodoRuta(hojaRuta.preview) }}</p>
            <p v-if="textoDistanciaRuta(hojaRuta.preview)" class="text-slate-400">{{ textoDistanciaRuta(hojaRuta.preview) }}</p>
            <p v-if="hojaRuta.preview.con_deposito" class="text-slate-400">Sale del depósito y termina en la última parada.</p>
            <p v-else class="text-slate-400">Sin depósito configurado: podés cargarlo en Ajustes para arrancar desde ahí.</p>
            <p v-if="hojaRuta.preview.sin_ubicacion" class="text-amber-200">
              {{ hojaRuta.preview.sin_ubicacion }} parada(s) sin ubicación: quedan al final.
            </p>
          </div>
          <ol class="space-y-1.5 max-h-[46dvh] overflow-y-auto overscroll-contain pr-1">
            <li v-for="p in hojaRuta.preview.paradas" :key="p.cliente_id" class="flex items-start gap-2.5 rounded-xl border border-white/[0.07] bg-slate-900/60 px-3 py-2.5">
              <span class="mt-0.5 w-6 h-6 shrink-0 rounded-full bg-brand-600 text-white text-[11px] font-bold flex items-center justify-center">{{ p.orden }}</span>
              <span class="min-w-0 flex-1">
                <span class="block text-sm font-semibold text-slate-100 break-words">{{ p.cliente_nombre }}<template v-if="p.pedidos_count > 1"> · {{ p.pedidos_count }} pedidos</template></span>
                <span class="block text-xs text-slate-400 truncate">{{ p.direccion || 'Sin dirección' }}</span>
                <span v-if="!p.con_ubicacion" class="text-[11px] text-amber-300">Sin ubicación</span>
              </span>
              <span class="shrink-0 text-xs font-mono-data text-slate-300">{{ fc(p.total) }}</span>
            </li>
          </ol>
          <label v-if="hojaRuta.preview.repartidores?.length" class="block text-xs font-semibold text-slate-400">
            Repartidor (opcional)
            <select v-model="hojaRepartidor" class="pos-input !bg-slate-900 h-11 px-3 mt-1 text-sm">
              <option value="">Sin asignar</option>
              <option v-for="u in hojaRuta.preview.repartidores" :key="u.id" :value="u.id">{{ u.nombre }}</option>
            </select>
          </label>
          <button type="button" class="pos-btn-primary w-full h-14 text-base" :disabled="ocupado" @click="crearHojaRuta">
            <i class="fa-solid" :class="ocupado ? 'fa-circle-notch fa-spin' : 'fa-route'"></i>Armar hoja de ruta
          </button>
          <p class="text-center text-[11px] text-slate-500">Queda en «Los llevan otros» y se hace salir desde «Entrego yo», sin pasar por Repartos.</p>
        </template>
      </div>
    </PosSheet>
    <PosSheet :model-value="miRuta !== null" titulo="Mejor ruta" :bloqueada="ocupado" @update:model-value="cerrarMiRuta">
      <div class="px-4 pt-1 pb-5 space-y-3">
        <div class="rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2.5 space-y-2">
          <div class="min-w-0">
            <p class="text-xs font-semibold text-slate-300">Punto de partida</p>
            <p class="mt-0.5 text-[11px] text-slate-400">{{ inicioRutaTexto }}</p>
          </div>
          <button v-if="!miRutaInicio" type="button" class="pos-btn-ghost w-full h-11 px-3 text-xs" :disabled="ocupado || ubicandoMiRuta" @click="usarMiUbicacionRuta">
            <i class="fa-solid" :class="ubicandoMiRuta ? 'fa-circle-notch fa-spin' : 'fa-location-crosshairs'"></i>{{ ubicandoMiRuta ? 'Ubicando...' : 'Usar mi ubicación' }}
          </button>
          <div v-else class="flex gap-2">
            <button type="button" class="pos-btn-ghost flex-1 min-w-0 h-11 px-2 text-xs" :disabled="ocupado || ubicandoMiRuta" @click="usarMiUbicacionRuta">
              <i class="fa-solid" :class="ubicandoMiRuta ? 'fa-circle-notch fa-spin' : 'fa-location-crosshairs'"></i>{{ ubicandoMiRuta ? 'Ubicando...' : 'Actualizar ubicación' }}
            </button>
            <button type="button" class="pos-btn-ghost flex-1 min-w-0 h-11 px-2 text-xs" :disabled="ocupado || ubicandoMiRuta" @click="usarDepositoRuta">
              <i class="fa-solid fa-warehouse"></i>{{ hayDeposito ? 'Usar depósito' : 'Quitar ubicación' }}
            </button>
          </div>
          <button v-if="miRutaInicio && esAdmin" type="button" class="pos-btn-ghost w-full h-11 px-3 text-xs" :disabled="ocupado || ubicandoMiRuta || guardandoDeposito" @click="guardarDepositoRuta">
            <i class="fa-solid" :class="guardandoDeposito ? 'fa-circle-notch fa-spin' : 'fa-floppy-disk'"></i>{{ guardandoDeposito ? 'Guardando...' : 'Guardar como depósito' }}
          </button>
        </div>
        <div v-if="!miRuta?.preview && !miRuta?.error" class="py-8 text-center text-sm text-slate-400">
          <i class="fa-solid fa-circle-notch fa-spin mr-2"></i>Calculando el mejor orden...
        </div>
        <template v-else-if="miRuta?.error">
          <p class="rounded-xl border border-rose-400/25 bg-rose-500/10 p-3 text-sm text-rose-200">{{ miRuta.error }}</p>
          <button type="button" class="pos-btn-ghost w-full h-12 text-sm" :disabled="ocupado" @click="cargarPreviewMiRuta">Reintentar</button>
        </template>
        <template v-else-if="miRuta?.preview">
          <p class="text-sm text-slate-400">
            {{ miRuta.preview.paradas_count }} parada(s) · {{ miRuta.preview.pedidos_count }} pedido(s)
          </p>
          <template v-for="r in miRuta.preview.repartos" :key="r.reparto_id">
            <div class="flex items-center justify-between gap-2 pt-1">
              <p class="text-sm font-bold text-slate-100">Reparto #{{ r.reparto_id }}</p>
              <span class="rounded-full border border-white/10 bg-white/[0.05] px-2 py-0.5 text-[11px] font-semibold text-slate-300">{{ ESTADO_REPARTO[r.estado] || r.estado }}</span>
            </div>
            <div class="rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2.5 text-xs text-slate-300 space-y-1">
              <p><i class="fa-solid fa-route mr-1.5 text-emerald-300"></i>{{ textoMetodoRuta(r) }}</p>
              <p v-if="textoDistanciaRuta(r, miRutaInicio ? 'tu ubicación' : 'el depósito')" class="text-slate-400">{{ textoDistanciaRuta(r, miRutaInicio ? 'tu ubicación' : 'el depósito') }}</p>
              <p v-if="r.con_deposito" class="text-slate-400">{{ miRutaInicio ? 'Sale de tu ubicación y termina en la última parada.' : 'Sale del depósito y termina en la última parada.' }}</p>
              <p v-else class="text-slate-400">Sin depósito configurado: podés cargarlo en Ajustes para arrancar desde ahí.</p>
              <p v-if="r.sin_ubicacion" class="text-amber-200">{{ r.sin_ubicacion }} parada(s) sin ubicación: quedan al final.</p>
            </div>
            <ol class="space-y-1.5 max-h-[34dvh] overflow-y-auto overscroll-contain pr-1">
              <li v-for="p in r.paradas" :key="p.cliente_id" class="flex items-start gap-2.5 rounded-xl border border-white/[0.07] bg-slate-900/60 px-3 py-2.5">
                <span class="mt-0.5 w-6 h-6 shrink-0 rounded-full bg-brand-600 text-white text-[11px] font-bold flex items-center justify-center">{{ p.orden }}</span>
                <span class="min-w-0 flex-1">
                  <span class="block text-sm font-semibold text-slate-100 break-words">{{ p.cliente_nombre }}<template v-if="p.pedidos_count > 1"> · {{ p.pedidos_count }} pedidos</template></span>
                  <span class="block text-xs text-slate-400 truncate">{{ p.direccion || 'Sin dirección' }}</span>
                  <span v-if="!p.con_ubicacion" class="text-[11px] text-amber-300">Sin ubicación</span>
                </span>
                <span class="shrink-0 text-xs font-mono-data text-slate-300">{{ fc(p.total) }}</span>
              </li>
            </ol>
          </template>
          <button type="button" class="pos-btn-primary w-full h-14 text-base" :disabled="ocupado || ubicandoMiRuta" @click="aplicarMiRuta">
            <i class="fa-solid" :class="ocupado ? 'fa-circle-notch fa-spin' : 'fa-route'"></i>Aplicar orden
          </button>
          <p class="text-center text-[11px] text-slate-500">Reordena las paradas pendientes de tus repartos. Las ya visitadas no se mueven.</p>
        </template>
      </div>
    </PosSheet>
    <EntregaHoja :pedido="entregando" @cerrar="entregando = null" @listo="alEntregar" @fallo="alFallar" />
  </div>
</template>

<style scoped>
.despacho {
  height: 100dvh;
  background-color: #05070f;
  background-image:
    radial-gradient(ellipse 60% 42% at 10% -5%, rgba(5, 150, 105, 0.2), transparent 65%),
    radial-gradient(ellipse 55% 45% at 96% 102%, rgba(13, 148, 136, 0.15), transparent 65%);
}
@media (min-width: 768px) { .despacho { height: calc(100dvh - 9.5rem); min-height: 560px; } }
.icono { @apply w-11 h-11 shrink-0 rounded-xl flex items-center justify-center text-slate-300 active:bg-white/10; }
.titulo { @apply pt-2 px-1 font-sans text-sm font-bold text-slate-300; letter-spacing: 0; }
.zona {
  @apply w-full flex items-center gap-3 rounded-2xl border border-white/10 bg-slate-900/60 px-4 py-3.5 text-left;
  box-shadow: 0 10px 24px -18px rgba(0, 0, 0, 0.85), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  transition: transform 160ms cubic-bezier(0.16, 1, 0.3, 1), border-color 160ms;
}
.zona:active { transform: scale(0.99); }
.zona-color {
  border-color: rgba(var(--zona), 0.28);
  background-image: linear-gradient(120deg, rgba(var(--zona), 0.34) 0%, rgba(var(--zona), 0.12) 48%, rgba(var(--zona), 0.02) 100%);
}
.zona-mia { border-color: transparent; background-image: linear-gradient(135deg, #059669 0%, #047857 55%, #0f766e 100%); }
.icono:focus-visible, .zona:focus-visible, .pos-chip:focus-visible { outline: none; box-shadow: 0 0 0 2px #05070f, 0 0 0 4px #34d399; }
@media (hover: hover) {
  .icono:hover { @apply bg-white/[0.08] text-white; }
  .zona:hover { border-color: rgba(52, 211, 153, 0.4); }
  .zona-color:hover { border-color: rgba(var(--zona), 0.6); }
}
.pos-input[type='search']::-webkit-search-cancel-button { -webkit-appearance: none; appearance: none; }
@media (prefers-reduced-motion: reduce) { .zona { transition: none; } .zona:active { transform: none; } }
</style>
