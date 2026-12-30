<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAutoventaStore } from '@/stores/autoventa'
import { useUserPreferencesStore } from '@/stores/userPreferences'
import { useToastStore } from '@/stores/toasts'
import { useBluetoothPrinter, medioLabel } from '@/composables/useBluetoothPrinter'
import { formatCurrency as fc, formatCurrencyShort } from '@/composables/useUtils'
import { useOverlayHistory } from '@/composables/useOverlayHistory'
import { useBuscadorCodigo } from '@/composables/useBuscadorCodigo'
import { priorizarCodigoInterno } from '@/utils/busquedaProductos'
import { dotColor } from '@/utils/colorCategoria'
import ClientBar from '@/components/autoventa/ClientBar.vue'
import ClientPickerSheet from '@/components/autoventa/ClientPickerSheet.vue'
import ClientInfoSheet from '@/components/autoventa/ClientInfoSheet.vue'
import ProductosPorCategoria from '@/components/ui/ProductosPorCategoria.vue'
import ProductCard from '@/components/autoventa/ProductCard.vue'
import ProductoFila from '@/components/pedido/ProductoFila.vue'
import CartSheet from '@/components/autoventa/CartSheet.vue'
import PrinterSheet from '@/components/autoventa/PrinterSheet.vue'
import TicketPreview from '@/components/autoventa/TicketPreview.vue'
import SaleSuccessSheet from '@/components/autoventa/SaleSuccessSheet.vue'
import NoCompraSheet from '@/components/autoventa/NoCompraSheet.vue'
import CajaSheet from '@/components/autoventa/CajaSheet.vue'
import CobrarSaldoSheet from '@/components/autoventa/CobrarSaldoSheet.vue'
import RouteModal from '@/components/autoventa/RouteModal.vue'
import FilterSortSheet from '@/components/autoventa/FilterSortSheet.vue'
import OfflineSheet from '@/components/autoventa/OfflineSheet.vue'

const router = useRouter()
const store = useAutoventaStore()
const prefs = useUserPreferencesStore()
const toast = useToastStore()
const printer = useBluetoothPrinter()
const {
  campo: campoBusqueda,
  modoNumerico: modoBusquedaNumerica,
  alternarNumerico: alternarBusquedaCodigo,
  alSalirCampo: alSalirBusqueda,
  limpiarCampo: limpiarModoBusqueda,
} = useBuscadorCodigo()

// Vista del catálogo (lista/grilla): preferencia guardada en el usuario.
const vistaProductos = computed(() => prefs.prefs.autoventa_vista === 'lista' ? 'lista' : 'grilla')
function toggleVistaProductos() {
  prefs.setVistaAutoventa(vistaProductos.value === 'grilla' ? 'lista' : 'grilla')
}

// ── Conectividad / offline (estado en el store) ──────────────────────────
const rootEl = ref(null)
const headerEl = ref(null)
const finLista = ref(null)
// Alto del encabezado fijo (solo en celular): debajo queda el título de la solapa.
const altoFijo = ref(0)
let medidor = null

function medirEncabezado() {
  const el = headerEl.value
  altoFijo.value = el && getComputedStyle(el).position === 'sticky' ? el.offsetHeight : 0
}

onMounted(() => {
  // Con `capture` llega el scroll de la ventana y el de cualquier contenedor.
  window.addEventListener('scroll', onScrollVentana, { passive: true, capture: true })
  medidor = new ResizeObserver(medirEncabezado)
  medidor.observe(headerEl.value)
})
onUnmounted(() => {
  medidor?.disconnect()
  window.removeEventListener('scroll', onScrollVentana, { capture: true })
  clearTimeout(buscaTimer)
})

// ── Sheets / modales ─────────────────────────────────────────────────────
const showCliente = ref(false)
const showClienteInfo = ref(false)
const clienteInfo = ref(null)
const ultimoCobroCliente = ref(null)
const ultimaEdicionCliente = ref(null)
const showCarrito = ref(false)
const showImpresora = ref(false)
const showTicket = ref(false)
const showFiltros = ref(false)
const showCaja = ref(false)
const showCobrarSaldo = ref(false)
const showExito = ref(false)
const showOffline = ref(false)
const showStockConfirm = ref(false)
const showReintentar = ref(false)
const showNoCompra = ref(false)
const registrandoNoCompra = ref(false)
const menuAbierto = ref(false)

const warningsStock = ref([])
const errorVentaMsg = ref('')
const imprimiendo = ref(false)
const iniciandoRuta = ref(false)

// Último pago confirmado, para el reintento tras 409 o timeout.
const ultimoPago = ref(null)

// Datos de la pantalla de éxito.
const exito = computed(() => {
  const res = store.resultadoVenta
  if (!res) return null
  const total = Number(res.venta?.total) || 0
  const pagaCon = ultimoPago.value?.pagaCon ?? res.ticket?.paga_con ?? null
  const vuelto = pagaCon != null && pagaCon > total
    ? Math.round((pagaCon - total) * 100) / 100
    : null
  return {
    res,
    medio: medioLabel(res.ticket?.medio_pago),
    pagaCon: pagaCon != null && pagaCon > total ? pagaCon : null,
    vuelto,
  }
})

const impresoraUI = computed(() => ({
  enabled: printer.enabled.value,
  connected: printer.connected.value,
  connecting: printer.connecting.value,
}))

const pendientesCount = computed(() => printer.pendientes.value.length)

// ── Catálogo: solapas + lista (server-side) ─────────────────────────────
const buscando = computed(() => Boolean(store.busqueda.trim()))
const seccion = computed(() => buscando.value ? '' : store.categoriaActiva)
const esHabituales = computed(() => seccion.value === 'habituales')
const filtraProductos = computed(() =>
  store.filtros.soloStock || store.filtros.stockBajo || Boolean(store.filtros.marca)
)

const secciones = computed(() => {
  const items = []
  if (store.habituales.length) {
    items.push({ key: 'habituales', label: 'Habituales del cliente', n: store.habituales.length, icono: 'fa-fire text-amber-500' })
  }
  for (const c of store.categorias) {
    // Solo categorías con productos activos.
    if (Number(c.cantidad_productos || 0) <= 0) continue
    items.push({ key: String(c.id), label: c.nombre, n: c.cantidad_productos, dot: dotColor(c.nombre) })
  }
  items.push({ key: 'todo', label: 'Todos los productos', n: store.catalogoCompleto, icono: 'fa-boxes-stacked text-slate-400' })
  // Con filtros puestos la cantidad de la categoría no es la que se va a ver:
  // se muestra solo la de la solapa abierta.
  return items.map(i => {
    if (i.key === seccion.value && !cargandoLista.value) return { ...i, n: resultadoCount.value }
    return filtraProductos.value ? { ...i, n: null } : i
  })
})

const categoriaActivaLabel = computed(() => {
  if (buscando.value) return 'Búsqueda'
  return secciones.value.find(i => i.key === seccion.value)?.label || 'Todo'
})

const lista = computed(() => {
  if (!esHabituales.value) return priorizarCodigoInterno(store.catalogo, store.busqueda)

  // Habituales es una lista acotada (productos que el cliente ya compró):
  // se filtra localmente sin depender de la paginación del catálogo.
  let base = store.habituales.map(h => ({
    id: h.producto_id,
    nombre: h.producto_nombre,
    codigo_interno: h.codigo_interno,
    marca: h.marca,
    imagen_url: h.imagen_url,
    ofertas: h.ofertas || [],
    categoria_nombre: h.rubro,
    unidades_por_bulto: h.unidades_por_bulto,
    precio_unidad: h.precio_unidad,
    precio_bulto: h.precio_bulto,
    precio_bulto_unidad: h.precio_bulto_unidad,
    grupo_bulto_id: h.grupo_bulto_id,
    grupo_bulto_nombre: h.grupo_bulto_nombre,
    grupo_bulto_unidades: h.grupo_bulto_unidades,
    disponible: h.disponible,
    controla_stock: h.disponible != null,
    venta_unidad: h.venta_unidad !== false,
    venta_bulto: h.venta_bulto !== false,
  }))

  if (store.filtros.soloStock) {
    base = base.filter(p => p.controla_stock === false || (Number(p.disponible) || 0) > 0)
  }
  if (store.filtros.stockBajo) {
    base = base.filter(p => p.controla_stock !== false && (Number(p.disponible) || 0) > 0 && (Number(p.disponible) || 0) <= 10)
  }
  if (store.filtros.marca) {
    base = base.filter(p => (p.marca || '') === store.filtros.marca)
  }

  const orden = store.orden
  if (orden === 'nombre_desc') base = [...base].sort((a, b) => String(b.nombre).localeCompare(String(a.nombre)))
  else if (orden === 'precio_asc') base = [...base].sort((a, b) => (a.precio_unidad || 0) - (b.precio_unidad || 0))
  else if (orden === 'precio_desc') base = [...base].sort((a, b) => (b.precio_unidad || 0) - (a.precio_unidad || 0))
  else if (orden === 'stock_desc') base = [...base].sort((a, b) => (Number(b.disponible) ?? -1) - (Number(a.disponible) ?? -1))
  else base = [...base].sort((a, b) => String(a.nombre).localeCompare(String(b.nombre)))

  return base
})

const resultadoCount = computed(() => {
  if (esHabituales.value) return lista.value.length
  return buscando.value || seccion.value ? store.catalogoTotal : (store.catalogoCompleto ?? 0)
})

function cargarSeccion() {
  if (buscando.value || (seccion.value && !esHabituales.value)) store.cargarCatalogo({ reset: true })
}

function setCategoria(key) {
  store.categoriaActiva = key
  cargarSeccion()
}

function cerrarFiltros() {
  showFiltros.value = false
  // Con todo cerrado, el resultado del filtro se ve en "Todos los productos".
  if (!buscando.value && !seccion.value && filtraProductos.value) {
    store.categoriaActiva = 'todo'
    // Al cerrar el sheet, useOverlayHistory hace back() y el navegador repone el
    // scroll anterior: el salto va después.
    setTimeout(() => rootEl.value?.querySelector('[data-seccion="todo"]')?.scrollIntoView({ block: 'start' }), 250)
  }
  cargarSeccion()
}

function limpiarTodo() {
  store.busqueda = ''
  store.categoriaActiva = store.seccionInicial()
  store.filtros.soloStock = false
  store.filtros.stockBajo = false
  store.filtros.marca = ''
  store.orden = 'nombre_asc'
}

// La búsqueda pega al backend con debounce: nunca filtra solo lo visible.
let buscaTimer = null
const esperandoBusqueda = ref(false)
const cargandoLista = computed(() =>
  !esHabituales.value && (store.cargandoCatalogo || esperandoBusqueda.value)
)
watch(() => store.busqueda.trim(), () => {
  clearTimeout(buscaTimer)
  esperandoBusqueda.value = true
  // El mejor resultado es el primero: tiene que verse sin desplazar.
  if (buscando.value) rootEl.value?.scrollIntoView({ block: 'start' })
  buscaTimer = setTimeout(() => {
    esperandoBusqueda.value = false
    cargarSeccion()
  }, buscando.value ? 300 : 0)
})

function onScrollVentana() {
  if (!store.cliente || esHabituales.value || !finLista.value) return
  if (store.cargandoCatalogo || store.cargandoMasCatalogo || !store.catalogoHayMas) return
  // Debajo de la solapa abierta quedan las otras: cuenta el fin de la lista, no el de la página.
  if (finLista.value.getBoundingClientRect().top <= window.innerHeight + 700) store.cargarMasCatalogo()
}

// ── Acciones ─────────────────────────────────────────────────────────────
onMounted(async () => {
  prefs.cargar()
  store.initOffline()
  const teniaCliente = Boolean(store.cliente)
  await store.cargarRuta()
  if (store.ruta && store.cliente && !teniaCliente) {
    // Volvió un carrito guardado: se retoma con su cliente y sus precios.
    await store.seleccionarCliente(store.cliente)
  } else if (store.ruta) {
    // Mostrar catálogo aunque todavía no se eligió cliente (lista general).
    await Promise.all([
      store.cargarCategorias(),
      store.cargarMarcas(),
      store.cargarCatalogo({ reset: true }),
    ])
  }
})

function volver() {
  router.push('/dashboard')
}

async function onIniciarRuta(monto) {
  iniciandoRuta.value = true
  try {
    await store.iniciarRuta(monto)
    toast.success('Ruta iniciada')
    await Promise.all([
      store.cargarCategorias(),
      store.cargarMarcas(),
      store.cargarCatalogo({ reset: true }),
    ])
  } catch (e) {
    toast.error(e?.message || 'No se pudo iniciar la ruta')
  } finally {
    iniciandoRuta.value = false
  }
}

async function onSeleccionarCliente(c) {
  await store.seleccionarCliente(c)
}

function abrirInfoCliente(c = null) {
  const objetivo = c || store.cliente
  if (!objetivo) return
  clienteInfo.value = objetivo
  showClienteInfo.value = true
}

function onInfoClienteCobrado(data) {
  const id = data?.cliente_id ?? clienteInfo.value?.id
  const saldo = Number(
    data?.saldo_nuevo ?? data?.cobro?.saldo_nuevo ?? data?.cliente?.saldo_cta_corriente
  )
  if (clienteInfo.value && String(clienteInfo.value.id) === String(id) && Number.isFinite(saldo)) {
    clienteInfo.value = { ...clienteInfo.value, saldo_cta_corriente: saldo }
  }
  if (id != null && Number.isFinite(saldo)) {
    ultimoCobroCliente.value = {
      id,
      saldo_cta_corriente: saldo,
      ts: Date.now(),
    }
  }
}

function onInfoClienteGuardado(data) {
  if (!data || typeof data !== 'object') return
  const { warnings, ts, ...datos } = data
  const id = datos.id ?? clienteInfo.value?.id
  if (id == null) return
  if (clienteInfo.value && String(clienteInfo.value.id) === String(id)) {
    clienteInfo.value = { ...clienteInfo.value, ...datos, id }
  }
  if (store.cliente && String(store.cliente.id) === String(id)) {
    store.cliente = { ...store.cliente, ...datos, id }
  }
  ultimaEdicionCliente.value = { ...datos, id, ts: Date.now() }
}

function abrirCobroSaldo() {
  if (!store.cliente) return
  if (String(store.cliente.id || '').startsWith('local-')) {
    toast.info('El cliente es offline: cuando se sincronice podés cobrar su saldo')
    return
  }
  if (!(Number(store.cliente.saldo_cta_corriente) > 0)) {
    toast.info('Este cliente no tiene saldo pendiente')
    return
  }
  if (!store.online) {
    toast.warning('Necesitás conexión para cobrar un saldo pendiente')
    return
  }
  showCobrarSaldo.value = true
}

function onSet(prod, { unidad, cantidad }) {
  if (!store.cliente) {
    toast.info('Elegí un cliente para agregar productos')
    showCliente.value = true
    return
  }
  store.setCantidad(prod, unidad, cantidad)
}

// ── Vista de lista: misma fila que Nuevo Pedido, con la imagen ───────────
const factorDe = (p) => Math.max(1, Number(p.unidades_por_bulto) || 1)
const vendeUnidad = (p) => p.venta_unidad !== false
const vendeBulto = (p) => p.venta_bulto !== false && (factorDe(p) > 1 || !vendeUnidad(p))
// Los bultos que se combinan se guardan como unidades sueltas (ver setCantidad).
const seCombina = (p) => Boolean(p.grupo_bulto_id) && vendeBulto(p)
const r2 = (n) => Math.round((Number(n) || 0) * 100) / 100

function cantidadesFila(p) {
  const unidades = store.cantidadDe(p.id, 'unidad')
  const bultos = store.cantidadDe(p.id, 'bulto')
  if (!seCombina(p)) return { unidades, bultos }
  if (!vendeUnidad(p)) return { unidades: 0, bultos: r2(unidades / factorDe(p)) }
  const completos = Math.floor(unidades / factorDe(p))
  return { unidades: r2(unidades - completos * factorDe(p)), bultos: completos }
}

function datosFila(p) {
  return {
    producto: p,
    ...cantidadesFila(p),
    vendeUnidad: vendeUnidad(p),
    vendeBulto: vendeBulto(p),
    promo: (p.ofertas || []).map(o => o.texto).join(' · '),
    nota: p.grupo_bulto_id && p.venta_bulto !== false ? `Mixto ${p.grupo_bulto_nombre || ''} · ${p.grupo_bulto_unidades || factorDe(p)} u.` : '',
    conImagen: true,
    conDetalle: false,
  }
}

function fijarEnFila(p, unidad, cantidad) {
  if (!seCombina(p)) return onSet(p, { unidad, cantidad })
  const actual = { ...cantidadesFila(p), [unidad === 'bulto' ? 'bultos' : 'unidades']: cantidad }
  onSet(p, { unidad: 'bulto', cantidad: actual.bultos + actual.unidades / factorDe(p) })
}

function sumarEnFila(p, unidad, delta) {
  const { unidades, bultos } = cantidadesFila(p)
  fijarEnFila(p, unidad, Math.max(0, r2((unidad === 'bulto' ? bultos : unidades) + delta)))
}

function limpiarBusqueda() {
  store.busqueda = ''
  limpiarModoBusqueda()
}

function irAlCarrito() {
  if (!store.cliente || !store.carrito.length) return
  showCarrito.value = true
}

function capturarCoords() {
  return new Promise(resolve => {
    if (!navigator.geolocation) return resolve({ lat: null, lng: null })
    const timeout = setTimeout(() => resolve({ lat: null, lng: null }), 5000)
    navigator.geolocation.getCurrentPosition(
      pos => { clearTimeout(timeout); resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }) },
      () => { clearTimeout(timeout); resolve({ lat: null, lng: null }) },
      { timeout: 4500, maximumAge: 60000 }
    )
  })
}

async function onConfirmarVenta({ condicion_pago, cobros, pagaCon }) {
  ultimoPago.value = { condicion_pago, cobros, pagaCon }
  store.ventaEnCurso = true
  const coords = store.online ? await capturarCoords() : { lat: null, lng: null }
  ultimoPago.value = { condicion_pago, cobros, pagaCon, ...coords }
  try {
    await store.confirmarVenta({ condicion_pago, cobros, lat: coords.lat, lng: coords.lng, pagaCon })
    showCarrito.value = false
    showExito.value = true
    autoImprimir()
  } catch (e) {
    if (e?.status === 409 && e.data?.detail?.requiere_confirmacion) {
      warningsStock.value = e.data.detail.warnings || []
      showStockConfirm.value = true
    } else if (e?.status === 0 || e?.red) {
      errorVentaMsg.value = 'No sabemos si la venta se registró: se perdió la conexión con el servidor.'
      showReintentar.value = true
    } else {
      toast.error(e?.message || 'No se pudo registrar la venta')
    }
  } finally {
    store.ventaEnCurso = false
  }
}

async function confirmarIgual() {
  showStockConfirm.value = false
  if (!ultimoPago.value) return
  store.ventaEnCurso = true
  try {
    await store.confirmarVenta({ ...ultimoPago.value, forzar_stock: true })
    showCarrito.value = false
    showExito.value = true
    autoImprimir()
  } catch (e) {
    if (e?.status === 0 || e?.red) {
      errorVentaMsg.value = 'No sabemos si la venta se registró: se perdió la conexión con el servidor.'
      showReintentar.value = true
    } else {
      toast.error(e?.message || 'No se pudo registrar la venta')
    }
  } finally {
    store.ventaEnCurso = false
  }
}

function volverDelStock() {
  showStockConfirm.value = false
  store.cancelarIntento()
  showCarrito.value = true
}

async function reintentarVenta() {
  showReintentar.value = false
  if (!ultimoPago.value) return
  store.ventaEnCurso = true
  try {
    await store.confirmarVenta({ ...ultimoPago.value })
    showCarrito.value = false
    showExito.value = true
    autoImprimir()
  } catch (e) {
    if (e?.status === 409 && e.data?.detail?.requiere_confirmacion) {
      warningsStock.value = e.data.detail.warnings || []
      showStockConfirm.value = true
    } else if (e?.status === 0 || e?.red) {
      errorVentaMsg.value = 'Sigue sin haber conexión. La venta podría estar registrada; probá de nuevo más tarde.'
      showReintentar.value = true
    } else {
      toast.error(e?.message || 'No se pudo registrar la venta')
    }
  } finally {
    store.ventaEnCurso = false
  }
}

function cancelarReintento() {
  showReintentar.value = false
  store.cancelarIntento()
}

async function nuevaVenta() {
  showExito.value = false
  showTicket.value = false
  store.limpiarResultado()
  ultimoPago.value = null
  await store.limpiarCliente()
  window.scrollTo({ top: 0 })
}

// ── Visita sin compra (cierra la visita desde Autoventa) ─────────────────
function abrirNoCompra() {
  if (!store.cliente || !store.ruta) return
  showCarrito.value = false
  showNoCompra.value = true
}

async function onRegistrarNoCompra({ motivo, detalle }) {
  if (registrandoNoCompra.value || !store.cliente) return
  registrandoNoCompra.value = true
  // También offline: si el teléfono tiene GPS la visita encolada guarda las coordenadas.
  const coords = await capturarCoords()
  try {
    const res = await store.registrarVisitaNoCompra({
      motivo,
      detalle,
      lat: coords.lat,
      lng: coords.lng,
    })
    showNoCompra.value = false
    showCarrito.value = false
    store.cancelarIntento()
    store.limpiarResultado()
    ultimoPago.value = null
    if (res?.offline) {
      toast.warning('Visita sin compra guardada offline; se sincroniza al volver')
    } else {
      toast.success('Visita sin compra registrada')
    }
    await store.limpiarCliente()
    showCliente.value = true
  } catch (e) {
    toast.error(e?.message || 'No se pudo registrar la visita sin compra')
  } finally {
    registrandoNoCompra.value = false
  }
}

// ── Impresión ────────────────────────────────────────────────────────────
function ticketParaImprimir() {
  const ticket = store.resultadoVenta?.ticket
  const ventaId = store.resultadoVenta?.venta?.id || store.resultadoVenta?.venta?.numero
  if (!ticket || !ventaId) return null
  const pagaCon = exito.value?.pagaCon
  return { data: { ...ticket, ...(pagaCon != null ? { paga_con: pagaCon } : {}) }, ventaId }
}

async function _enviarImpresion(t, ventaId) {
  await printer.printTicket(t)
  printer.dequeue(ventaId)
  toast.success('Ticket enviado a la impresora')
}

async function autoImprimir() {
  if (!printer.enabled.value) return
  const t = ticketParaImprimir()
  if (!t) return
  imprimiendo.value = true
  try {
    if (printer.connected.value) {
      await _enviarImpresion(t.data, t.ventaId)
    } else {
      const ok = await printer.reconectar()
      if (ok) {
        await _enviarImpresion(t.data, t.ventaId)
      } else {
        printer.enqueue(t.ventaId, t.data)
        toast.info('Impresora no conectada: el ticket quedó en cola')
      }
    }
  } catch (e) {
    printer.enqueue(t.ventaId, t.data)
    toast.error(`No se pudo imprimir: ${e?.message || 'error'}. Quedó en cola.`)
  } finally {
    imprimiendo.value = false
  }
}

async function imprimirManual() {
  const t = ticketParaImprimir()
  if (!t) return
  imprimiendo.value = true
  try {
    if (!printer.connected.value) await printer.connect()
    await _enviarImpresion(t.data, t.ventaId)
    return true
  } catch (e) {
    printer.enqueue(t.ventaId, t.data)
    toast.error(`No se pudo imprimir: ${e?.message || 'error'}. Quedó en cola.`)
    return false
  } finally {
    imprimiendo.value = false
  }
}

async function imprimirDespues() {
  const t = ticketParaImprimir()
  if (t) {
    printer.enqueue(t.ventaId, t.data)
    toast.info(`Ticket en cola (${pendientesCount.value} pendiente(s))`)
  }
}

async function onImprimirPendientes() {
  const resultados = await printer.printPending()
  const ok = resultados.filter(r => r.ok).length
  const fail = resultados.filter(r => !r.ok).length
  if (ok) toast.success(`${ok} ticket(s) impreso(s)`)
  if (fail) toast.warning(`${fail} quedó sin imprimir`)
}

function cerrarSesionMenu() {
  menuAbierto.value = false
}

// Botón atrás de Android: cierra el sheet/modal de arriba (carrito, clientes,
// ficha, filtros, éxito, etc.) en vez de salirse de Autoventa. La ficha del
// cliente registra sus propios sub-sheets en el mismo historial compartido.
useOverlayHistory(() => [
  { key: 'carrito', abierto: showCarrito.value, cerrar: () => { showCarrito.value = false } },
  { key: 'clientes', abierto: showCliente.value, cerrar: () => { showCliente.value = false } },
  { key: 'filtros', abierto: showFiltros.value, cerrar: () => cerrarFiltros() },
  { key: 'info', abierto: showClienteInfo.value, cerrar: () => { showClienteInfo.value = false } },
  { key: 'noCompra', abierto: showNoCompra.value, cerrar: () => { if (!registrandoNoCompra.value) showNoCompra.value = false } },
  { key: 'impresora', abierto: showImpresora.value, cerrar: () => { showImpresora.value = false } },
  { key: 'offline', abierto: showOffline.value, cerrar: () => { showOffline.value = false } },
  { key: 'caja', abierto: showCaja.value, cerrar: () => { showCaja.value = false } },
  { key: 'cobrarSaldo', abierto: showCobrarSaldo.value, cerrar: () => { showCobrarSaldo.value = false } },
  { key: 'exito', abierto: showExito.value, cerrar: () => { nuevaVenta() } },
  { key: 'ticket', abierto: showTicket.value, cerrar: () => { showTicket.value = false } },
  { key: 'stockConfirm', abierto: showStockConfirm.value, cerrar: () => volverDelStock() },
  { key: 'reintentar', abierto: showReintentar.value, cerrar: () => cancelarReintento() },
])
</script>

<template>
  <div ref="rootEl" class="min-h-screen md:min-h-0 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex flex-col">
    <!-- ═══ HEADER ═══ -->
    <header ref="headerEl" class="sticky top-0 z-30 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 pt-[env(safe-area-inset-top)] shadow-sm md:static md:mb-4 md:rounded-2xl md:border md:pt-0 md:shadow-sm md:backdrop-blur-none">
      <div class="max-w-3xl md:max-w-6xl mx-auto w-full px-3 md:px-4">
        <!-- Cabecera desktop (misma familia visual que Pipeline) -->
        <div class="hidden md:flex items-end justify-between gap-4 pt-4 pb-3 border-b border-slate-100 dark:border-slate-800 mb-3">
          <div class="min-w-0">
            <p class="text-[10px] font-bold uppercase tracking-[0.18em] text-brand-600 dark:text-brand-400">
              Ventas · Calle
            </p>
            <h1 class="font-display font-extrabold text-2xl lg:text-3xl text-slate-900 dark:text-white tracking-tight leading-tight">
              Autoventa
            </h1>
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Vendé desde la camioneta: cliente, catálogo, carrito y cobro en una sola pantalla.
            </p>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span
              class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border text-[11px] font-bold"
              :class="store.online
                ? 'border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300'
                : 'border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300'"
            >
              <span class="w-1.5 h-1.5 rounded-full" :class="store.online ? 'bg-emerald-500' : 'bg-amber-500'"></span>
              {{ store.online ? 'Online' : 'Offline' }}
            </span>
            <span
              v-if="store.ruta"
              class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 text-[11px] font-bold"
            >
              <i class="fa-solid fa-route text-[10px]"></i> Ruta activa
            </span>
          </div>
        </div>

        <div class="h-14 flex items-center gap-2">
          <button
            type="button"
            aria-label="Volver al panel"
            class="w-9 h-9 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 shrink-0 md:hidden"
            @click="volver"
          >
            <i class="fa-solid fa-arrow-left"></i>
          </button>
          <h1 class="font-display font-bold text-base truncate md:hidden">Autoventa</h1>

          <!-- Caja -->
          <button
            v-if="store.ruta"
            type="button"
            class="shrink-0 flex items-center gap-1 px-2 py-1.5 rounded-lg bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
            title="Caja de la ruta"
            @click="showCaja = true"
          >
            <i class="fa-solid fa-vault text-[11px]"></i>
            <span class="text-[11px] font-mono-data font-bold">{{ formatCurrencyShort(store.ruta.caja?.total || 0) }}</span>
          </button>

          <div class="ml-auto flex items-center gap-1 shrink-0">
            <!-- Offline / cola -->
            <button
              v-if="!store.online || store.pendientesCount"
              type="button"
              aria-label="Modo offline"
              class="relative w-9 h-9 rounded-lg flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="store.online
                ? 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/30'
                : 'text-amber-700 dark:text-amber-300 bg-amber-100 dark:bg-amber-900/50'"
              @click="showOffline = true"
            >
              <i class="fa-solid" :class="store.online ? 'fa-cloud' : 'fa-plug-circle-xmark'"></i>
              <span
                v-if="store.pendientesCount"
                class="absolute -top-0.5 -right-0.5 min-w-[1rem] h-4 px-0.5 flex items-center justify-center rounded-full bg-amber-500 text-white text-[9px] font-bold"
              >{{ store.pendientesCount }}</span>
            </button>

            <!-- Impresora -->
            <button
              type="button"
              aria-label="Impresora Bluetooth"
              class="relative w-9 h-9 rounded-lg flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="printer.connected.value
                ? 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-900/30'
                : printer.enabled.value ? 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-900/30' : 'text-slate-400 dark:text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800'"
              @click="showImpresora = true"
            >
              <i class="fa-solid fa-print"></i>
              <span
                v-if="pendientesCount > 0"
                class="absolute -top-0.5 -right-0.5 min-w-[1rem] h-4 px-0.5 flex items-center justify-center rounded-full bg-amber-500 text-white text-[9px] font-bold"
              >{{ pendientesCount }}</span>
            </button>

            <!-- Carrito -->
            <button
              type="button"
              aria-label="Abrir carrito"
              class="relative w-9 h-9 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 disabled:opacity-40"
              :disabled="!store.cliente"
              @click="showCarrito = true"
            >
              <i class="fa-solid fa-cart-shopping"></i>
              <span
                v-if="store.itemsCount > 0"
                class="absolute -top-0.5 -right-0.5 min-w-[1rem] h-4 px-0.5 flex items-center justify-center rounded-full bg-brand-600 text-white text-[9px] font-bold"
              >{{ store.itemsCount }}</span>
            </button>

            <!-- Menú -->
            <div class="relative">
              <button
                type="button"
                aria-label="Más opciones"
                class="w-9 h-9 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                @click="menuAbierto = !menuAbierto"
              >
                <i class="fa-solid fa-ellipsis-vertical"></i>
              </button>
              <div
                v-if="menuAbierto"
                class="fixed inset-0 z-30"
                @click="cerrarSesionMenu"
              ></div>
              <div
                v-if="menuAbierto"
                class="absolute right-0 top-10 z-40 w-56 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl py-1 overflow-hidden"
              >
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5"
                  @click="showCaja = true; cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-vault text-slate-400 w-4"></i> Caja de la ruta
                </button>
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5"
                  @click="showCliente = true; cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-user text-slate-400 w-4"></i> Cambiar cliente
                </button>
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-900/20 flex items-center gap-2.5 disabled:opacity-40 disabled:hover:bg-transparent"
                  :disabled="!store.cliente || !store.ruta"
                  @click="showNoCompra = true; cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-store-slash text-amber-500 w-4"></i> Visita sin compra
                </button>
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5"
                  @click="showOffline = true; cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-cloud-arrow-down text-slate-400 w-4"></i>
                  Modo offline
                  <span v-if="store.pendientesCount" class="ml-auto text-[10px] font-mono-data bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 rounded px-1">{{ store.pendientesCount }}</span>
                </button>
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 disabled:opacity-40"
                  :disabled="!pendientesCount"
                  @click="onImprimirPendientes(); cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-clock-rotate-left text-slate-400 w-4"></i>
                  Imprimir pendientes
                  <span v-if="pendientesCount" class="ml-auto text-[10px] font-mono-data bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 rounded px-1">{{ pendientesCount }}</span>
                </button>
                <button
                  type="button"
                  class="w-full text-left px-3 py-2.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5"
                  @click="showImpresora = true; cerrarSesionMenu()"
                >
                  <i class="fa-solid fa-bluetooth text-slate-400 w-4"></i> Impresora
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Buscador + Cliente (siempre visibles) -->
        <div class="pb-2 md:pb-3 md:grid md:grid-cols-[1fr_1.1fr] md:gap-3 md:items-stretch">
          <div class="flex items-center gap-1.5">
            <div class="relative flex-1 min-w-0">
              <i class="fa-solid fa-magnifying-glass absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
              <input
                ref="campoBusqueda"
                v-model="store.busqueda"
                type="text"
                :inputmode="modoBusquedaNumerica ? 'numeric' : 'search'"
                :pattern="modoBusquedaNumerica ? '[0-9]*' : undefined"
                enterkeyhint="search"
                autocomplete="off"
                placeholder="Buscar producto, marca o código"
                class="w-full h-full pl-10 pr-10 py-3 text-sm rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-100/80 dark:bg-slate-800 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-brand-500 focus:bg-white dark:focus:bg-slate-900 focus:ring-2 focus:ring-brand-500/30 transition-colors"
                @blur="alSalirBusqueda"
              />
              <button
                v-if="store.busqueda"
                type="button"
                aria-label="Limpiar búsqueda"
                class="absolute right-2 top-1/2 -translate-y-1/2 w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-200/60 dark:hover:bg-slate-700 transition-colors"
                @click="limpiarBusqueda"
              ><i class="fa-solid fa-xmark"></i></button>
            </div>
            <button
              type="button"
              aria-label="Buscar por código interno"
              title="Buscar por código interno (teclado numérico)"
              :aria-pressed="modoBusquedaNumerica"
              class="shrink-0 w-11 self-stretch min-h-[44px] rounded-2xl border flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="modoBusquedaNumerica
                ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300'
                : 'border-slate-200 dark:border-slate-700 bg-slate-100/80 dark:bg-slate-800 text-slate-500 dark:text-slate-300 hover:text-slate-700 dark:hover:text-white'"
              @mousedown.prevent
              @click="alternarBusquedaCodigo"
            >
              <i class="fa-solid fa-calculator"></i>
            </button>
          </div>
          <div class="mt-2 md:mt-0">
            <ClientBar class="md:h-full" :cliente="store.cliente" @elegir="showCliente = true" @cobrar-saldo="abrirCobroSaldo" @info="abrirInfoCliente()" />
          </div>
        </div>

        <!-- Offline -->
        <p v-if="!store.online" class="pb-2">
          <span class="block text-[10px] font-bold text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-xl px-2 py-1.5 text-center">
            <i class="fa-solid fa-plug-circle-xmark mr-1"></i> Sin conexión: ventas, pedidos y visitas se guardan y se sincronizan al volver
          </span>
        </p>
      </div>
    </header>

    <!-- ═══ CONTENIDO ═══ -->
    <main class="flex-1 max-w-3xl md:max-w-6xl mx-auto w-full px-3 pt-3 pb-36 md:px-0 md:pt-0 md:pb-6">
      <!-- Cargando ruta -->
      <div v-if="store.cargandoRuta" class="text-center py-16 space-y-3">
        <i class="fa-solid fa-circle-notch animate-spin text-brand-600 text-2xl"></i>
        <p class="text-xs text-slate-400">Cargando ruta…</p>
      </div>

      <!-- Sin ruta: estado bloqueado -->
      <div v-else-if="!store.ruta" class="text-center py-16 space-y-3">
        <span class="w-16 h-16 mx-auto rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-2xl">🚐</span>
        <p class="text-sm font-bold text-slate-700 dark:text-slate-200">No hay ruta activa</p>
        <p class="text-xs text-slate-400">Iniciá la ruta del día para poder vender.</p>
      </div>

      <template v-else>
        <button
          v-if="store.ruta.de_otro_dia"
          type="button"
          class="w-full mb-3 flex items-center gap-2 text-left rounded-2xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/30 px-3 py-2.5 text-xs font-semibold text-amber-800 dark:text-amber-200 outline-none focus-visible:ring-2 focus-visible:ring-amber-500/40"
          @click="showCaja = true"
        >
          <i class="fa-solid fa-triangle-exclamation"></i>
          <span class="flex-1">Esta ruta es de otro día y no se rindió. Cerrala antes de empezar la de hoy.</span>
          <span class="shrink-0 font-bold underline">Ver caja</span>
        </button>

        <!-- Aviso sin cliente: se muestra el catálogo con la lista general -->
        <p
          v-if="!store.cliente"
          class="mb-3 flex items-start gap-2 rounded-2xl border border-brand-200/80 dark:border-brand-900/50 bg-brand-50/70 dark:bg-brand-900/20 px-3 py-2 text-[11px] font-semibold text-brand-800 dark:text-brand-200"
        >
          <i class="fa-solid fa-circle-info mt-0.5"></i>
          <span>Mostrando precios de la lista general y stock disponible. Elegí un cliente para aplicar su lista y poder agregar productos.</span>
        </p>

        <!-- Bento resumen desktop -->
        <div v-if="store.ruta" class="hidden md:grid grid-cols-3 gap-3 mb-4">
          <button
            type="button"
            class="text-left rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 hover:border-brand-300 dark:hover:border-brand-700 transition-colors"
            @click="showCaja = true"
          >
            <p class="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full bg-emerald-500"></span> Caja de la ruta
            </p>
            <p class="mt-1 text-xl font-bold font-mono-data text-slate-900 dark:text-white leading-none">
              {{ fc(store.ruta?.caja?.total || 0) }}
            </p>
            <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">Cobrado en esta ruta</p>
          </button>
          <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5">
            <p class="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full bg-sky-500"></span> Catálogo
            </p>
            <p class="mt-1 text-xl font-bold font-mono-data text-slate-900 dark:text-white leading-none">
              {{ resultadoCount }}
            </p>
            <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400 truncate">
              productos · {{ categoriaActivaLabel }}
            </p>
          </div>
          <button
            type="button"
            class="text-left rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 hover:border-brand-300 dark:hover:border-brand-700 transition-colors disabled:opacity-50"
            :disabled="!store.cliente"
            @click="irAlCarrito"
          >
            <p class="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full bg-brand-500"></span> Carrito
            </p>
            <p class="mt-1 text-xl font-bold font-mono-data text-slate-900 dark:text-white leading-none">
              {{ fc(store.total) }}
            </p>
            <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
              {{ store.itemsCount }} ítem(s)
              <span v-if="store.descuentoBulto > 0" class="text-emerald-600 dark:text-emerald-400 font-semibold">
                · descuentos -{{ fc(store.descuentoBulto) }}
              </span>
            </p>
            <p v-if="store.hayPendiente && store.hayEntregaAhora" class="mt-0.5 text-[11px] font-bold text-emerald-600 dark:text-emerald-400">
              A entregar ahora: {{ fc(store.totalEntrega) }}
            </p>
            <p v-else-if="store.carrito.length && !store.hayEntregaAhora" class="mt-0.5 text-[11px] font-bold text-amber-600 dark:text-amber-400">
              Solo pedido · sin entrega ahora
            </p>
          </button>
        </div>

        <!-- Barra de filtros -->
        <div class="flex items-center gap-2 mb-3">
          <button
            type="button"
            class="flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
            :class="store.hayFiltros
              ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300'
              : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:border-brand-300'"
            @click="showFiltros = true"
          >
            <i class="fa-solid fa-sliders text-[11px]"></i>
            Filtrar y ordenar
            <span v-if="store.hayFiltros" class="w-1.5 h-1.5 rounded-full bg-brand-500"></span>
          </button>
          <button
            type="button"
            :title="vistaProductos === 'grilla' ? 'Ver productos en lista' : 'Ver productos en grilla'"
            :aria-label="vistaProductos === 'grilla' ? 'Ver productos en lista' : 'Ver productos en grilla'"
            class="flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:border-brand-300 dark:hover:border-brand-700 text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
            @click="toggleVistaProductos"
          >
            <i class="fa-solid" :class="vistaProductos === 'grilla' ? 'fa-list' : 'fa-table-cells'" aria-hidden="true"></i>
            {{ vistaProductos === 'grilla' ? 'Lista' : 'Grilla' }}
          </button>
          <span v-if="(buscando || seccion) && !cargandoLista" class="text-[11px] text-slate-400 ml-auto font-mono-data">
            <template v-if="esHabituales">{{ lista.length }} prod.</template>
            <template v-else>
              {{ store.catalogo.length }}<template v-if="store.catalogoTotal > store.catalogo.length"> de {{ store.catalogoTotal }}</template> prod.
            </template>
          </span>
        </div>

        <!-- Al buscar: resultados de todo el catálogo. Sin buscar: solapas. -->
        <component
          :is="buscando ? 'div' : ProductosPorCategoria"
          v-bind="buscando ? {} : { secciones, abierta: seccion, topFijo: altoFijo, onAlternar: setCategoria }"
        >
          <div
            v-if="cargandoLista"
            :class="vistaProductos === 'lista'
              ? 'space-y-1.5'
              : 'grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2 md:gap-3'"
          >
            <div
              v-for="i in 6"
              :key="i"
              class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden"
              :class="vistaProductos === 'lista' ? 'flex items-center gap-2 p-2' : ''"
            >
              <div
                class="bg-slate-200/70 dark:bg-slate-800 animate-pulse"
                :class="vistaProductos === 'lista' ? 'w-14 h-14 rounded-xl shrink-0' : 'aspect-square'"
              ></div>
              <div :class="vistaProductos === 'lista' ? 'flex-1 space-y-1.5' : 'p-2 space-y-1.5'">
                <div class="h-3 rounded bg-slate-200/70 dark:bg-slate-800 animate-pulse"></div>
                <div class="h-3 w-2/3 rounded bg-slate-200/70 dark:bg-slate-800 animate-pulse"></div>
              </div>
            </div>
          </div>

          <template v-else>
            <div v-if="lista.length && vistaProductos === 'lista'" class="space-y-1.5">
              <ProductoFila
                v-for="p in lista"
                :key="p.id"
                v-bind="datosFila(p)"
                @agregar="(prod, unidad) => sumarEnFila(prod, unidad, 1)"
                @restar="(prod, unidad) => sumarEnFila(prod, unidad, -1)"
                @cantidad="fijarEnFila"
              />
            </div>
            <div v-else-if="lista.length" class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2 md:gap-3">
              <ProductCard
                v-for="p in lista"
                :key="p.id"
                :producto="p"
                :cantidad-unidad="store.cantidadDe(p.id, 'unidad')"
                :cantidad-bulto="store.cantidadDe(p.id, 'bulto')"
                @set="onSet(p, $event)"
              />
            </div>
            <div v-else class="text-center py-16 space-y-3">
              <span class="w-16 h-16 mx-auto rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-2xl">🔍</span>
              <p class="text-sm font-bold text-slate-700 dark:text-slate-200">Sin resultados</p>
              <p class="text-xs text-slate-400">Probá con otro término o limpiá los filtros.</p>
              <button
                type="button"
                class="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                @click="limpiarTodo"
              >Limpiar</button>
            </div>

            <div v-if="!esHabituales && lista.length && store.catalogoHayMas" ref="finLista" class="mt-3">
              <button
                type="button"
                class="w-full py-3 rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 text-xs font-bold hover:border-brand-300 dark:hover:border-brand-700 transition-colors disabled:opacity-50"
                :disabled="store.cargandoMasCatalogo"
                @click="store.cargarMasCatalogo()"
              >
                <i v-if="store.cargandoMasCatalogo" class="fa-solid fa-circle-notch animate-spin mr-1.5"></i>
                <i v-else class="fa-solid fa-chevron-down mr-1.5"></i>
                {{ store.cargandoMasCatalogo ? 'Cargando…' : 'Cargar más productos' }}
              </button>
            </div>
            <p
              v-else-if="!esHabituales && lista.length && !store.catalogoHayMas"
              class="text-center text-[10px] text-slate-400 mt-3"
            >{{ resultadoCount }} producto(s) en total</p>
          </template>
        </component>
      </template>
    </main>

    <!-- ═══ BARRA INFERIOR ═══ -->
    <div
      v-if="store.cliente && store.ruta"
      class="fixed bottom-0 inset-x-0 z-30 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-t border-slate-200 dark:border-slate-800 px-3 py-2.5 pb-[calc(0.625rem+env(safe-area-inset-bottom))] md:sticky md:bottom-0 md:inset-x-auto md:z-20 md:mx-auto md:mb-2 md:w-full md:max-w-6xl md:rounded-2xl md:border md:shadow-lg md:px-4 md:py-3 md:pb-3"
    >
      <div class="max-w-3xl md:max-w-none mx-auto w-full flex items-center gap-3">
        <button
          type="button"
          class="min-w-0 flex-1 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 rounded-lg"
          @click="irAlCarrito"
        >
          <span class="block text-[10px] font-bold uppercase tracking-wide text-slate-400">
            <i class="fa-solid fa-cart-shopping mr-1"></i>{{ store.itemsCount }} ítem(s)
            <span v-if="store.descuentoBulto > 0" class="text-emerald-600 dark:text-emerald-400 normal-case">· descuentos -{{ fc(store.descuentoBulto) }}</span>
          </span>
          <span class="block whitespace-nowrap text-base sm:text-lg font-mono-data font-bold text-slate-900 dark:text-white leading-tight">{{ fc(store.total) }}</span>
          <span v-if="store.hayPendiente && store.hayEntregaAhora" class="block text-[10px] font-bold text-emerald-600 dark:text-emerald-400 leading-tight">
            A entregar ahora: {{ fc(store.totalEntrega) }}
          </span>
          <span v-else-if="store.carrito.length && !store.hayEntregaAhora" class="block text-[10px] font-bold text-amber-600 dark:text-amber-400 leading-tight">
            Solo pedido · sin entrega ahora
          </span>
        </button>
        <button
          type="button"
          class="shrink-0 px-3 py-3 rounded-2xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 text-sm font-bold hover:bg-amber-100 dark:hover:bg-amber-900/50 active:bg-amber-200 dark:active:bg-amber-900 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-amber-500/40 flex items-center gap-1.5"
          @click="showNoCompra = true"
        >
          <i class="hidden sm:inline fa-solid fa-store-slash text-xs"></i>
          No compró
        </button>
        <button
          type="button"
          class="shrink-0 px-4 sm:px-5 py-3 rounded-2xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700 active:bg-emerald-800 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 flex items-center gap-2"
          :disabled="!store.carrito.length"
          @click="irAlCarrito"
        >
          Continuar
          <i class="fa-solid fa-arrow-right text-xs"></i>
        </button>
      </div>
    </div>

    <!-- ═══ MODALES ═══ -->
    <RouteModal
      :open="!store.ruta && !store.cargandoRuta"
      :cargando="iniciandoRuta"
      :online="store.online"
      @iniciar="onIniciarRuta"
    />

    <ClientPickerSheet
      :open="showCliente"
      :online="store.online"
      :ultimo-cobro="ultimoCobroCliente"
      :ultima-edicion="ultimaEdicionCliente"
      @close="showCliente = false"
      @seleccionar="onSeleccionarCliente"
      @info="abrirInfoCliente"
    />

    <ClientInfoSheet
      :open="showClienteInfo"
      :cliente="clienteInfo"
      :online="store.online"
      @close="showClienteInfo = false"
      @cobrado="onInfoClienteCobrado"
      @guardado="onInfoClienteGuardado"
    />

    <FilterSortSheet :open="showFiltros" @close="cerrarFiltros" />

    <CartSheet
      :open="showCarrito"
      :online="store.online"
      @close="showCarrito = false"
      @confirmar="onConfirmarVenta"
      @elegir-cliente="showCliente = true"
      @cobrar-saldo="abrirCobroSaldo"
      @info-cliente="abrirInfoCliente(store.cliente)"
      @no-compra="abrirNoCompra"
    />

    <NoCompraSheet
      :open="showNoCompra"
      :cliente="store.cliente"
      :online="store.online"
      :con-carrito="store.carrito.length > 0"
      :guardando="registrandoNoCompra"
      @close="showNoCompra = false"
      @registrar="onRegistrarNoCompra"
    />

    <PrinterSheet :open="showImpresora" @close="showImpresora = false" />

    <OfflineSheet :open="showOffline" @close="showOffline = false" />

    <CajaSheet :open="showCaja" @close="showCaja = false" @cerrada="showCaja = false" />

    <CobrarSaldoSheet
      :open="showCobrarSaldo"
      :online="store.online"
      @close="showCobrarSaldo = false"
    />

    <TicketPreview
      :open="showTicket"
      :ticket="store.resultadoVenta?.ticket || null"
      @close="showTicket = false"
      @imprimir="imprimirManual"
    />

    <SaleSuccessSheet
      :open="showExito"
      :resultado="store.resultadoVenta"
      :medio-label="exito?.medio || ''"
      :paga-con="exito?.pagaCon ?? null"
      :vuelto="exito?.vuelto ?? null"
      :imprimiendo="imprimiendo"
      :impresora="impresoraUI"
      :pendientes="pendientesCount"
      @nueva="nuevaVenta"
      @imprimir="imprimirManual"
      @ver-ticket="showTicket = true"
      @despues="imprimirDespues"
      @imprimir-pendientes="onImprimirPendientes"
    />

    <!-- 409: confirmar venta con faltante -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        leave-active-class="transition duration-150 ease-in"
        leave-to-class="opacity-0"
      >
        <div v-if="showStockConfirm" class="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-3xl shadow-2xl p-5 space-y-3">
            <div class="flex items-center gap-2.5">
              <span class="w-10 h-10 rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
                <i class="fa-solid fa-triangle-exclamation"></i>
              </span>
              <h2 class="font-display font-bold text-base">Stock insuficiente</h2>
            </div>
            <ul class="text-xs text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-2xl p-3 space-y-1 list-disc list-inside">
              <li v-for="(w, i) in warningsStock" :key="i">{{ w }}</li>
            </ul>
            <div class="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                class="py-3 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                @click="volverDelStock"
              >Volver</button>
              <button
                type="button"
                class="py-3 rounded-2xl bg-amber-500 text-white text-sm font-bold hover:bg-amber-600 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-amber-500/50"
                @click="confirmarIgual"
              >Confirmar igual</button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>

    <!-- Timeout / sin red al confirmar -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        leave-active-class="transition duration-150 ease-in"
        leave-to-class="opacity-0"
      >
        <div v-if="showReintentar" class="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-3xl shadow-2xl p-5 space-y-3">
            <div class="flex items-center gap-2.5">
              <span class="w-10 h-10 rounded-full bg-sky-100 dark:bg-sky-900/40 text-sky-600 dark:text-sky-400 flex items-center justify-center shrink-0">
                <i class="fa-solid fa-wifi"></i>
              </span>
              <h2 class="font-display font-bold text-base">Conexión interrumpida</h2>
            </div>
            <p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">{{ errorVentaMsg }}</p>
            <div class="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                class="py-3 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                @click="cancelarReintento"
              >Cancelar</button>
              <button
                type="button"
                class="py-3 rounded-2xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
                @click="reintentarVenta"
              ><i class="fa-solid fa-rotate-right mr-1"></i> Reintentar</button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>
