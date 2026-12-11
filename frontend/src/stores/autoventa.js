import { defineStore } from 'pinia'
import { ref, reactive, computed } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'

const CLAVE_CARRITO = 'apex-autoventa-carrito'

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

function nuevaKey() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID()
  return `av-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

function leerCarrito() {
  try { return JSON.parse(localStorage.getItem(CLAVE_CARRITO)) || null } catch { return null }
}
function guardarCarrito(data) {
  try {
    if (!data) localStorage.removeItem(CLAVE_CARRITO)
    else localStorage.setItem(CLAVE_CARRITO, JSON.stringify(data))
  } catch { /* noop */ }
}

export function lineKey(productoId, unidad) {
  return `${productoId}:${unidad === 'bulto' ? 'b' : 'u'}`
}

export const useAutoventaStore = defineStore('autoventa', () => {
  const toast = useToastStore()

  // ── Ruta / caja flotante ────────────────────────────────────────────────
  const ruta = ref(null)
  const cargandoRuta = ref(true)

  // ── Cliente / catálogo ─────────────────────────────────────────────────
  const cliente = ref(null)
  const catalogo = ref([])
  const cargandoCatalogo = ref(false)
  const habituales = ref([])

  // ── Navegación del catálogo ────────────────────────────────────────────
  const busqueda = ref('')
  const categoriaActiva = ref('todo')
  const filtros = reactive({ soloStock: false, stockBajo: false, marca: '' })
  const orden = ref('nombre_asc')
  const hayFiltros = computed(() =>
    filtros.soloStock || filtros.stockBajo || Boolean(filtros.marca) || orden.value !== 'nombre_asc'
  )

  // ── Carrito local (no hay endpoint de carrito: se envía al confirmar) ──
  const carrito = ref([])

  // ── Venta ──────────────────────────────────────────────────────────────
  const ventaEnCurso = ref(false)
  const idempotencyKey = ref('')
  const resultadoVenta = ref(null)

  const itemsCount = computed(() =>
    carrito.value.reduce((n, l) => n + (Number(l.cantidad) || 0), 0)
  )
  const subtotal = computed(() =>
    Math.round(carrito.value.reduce((s, l) => s + (Number(l.cantidad) || 0) * (Number(l.precio_unitario) || 0), 0) * 100) / 100
  )

  // ── Persistencia del carrito ───────────────────────────────────────────
  function persistirCarrito() {
    if (!ruta.value) { guardarCarrito(null); return }
    guardarCarrito({
      routeId: ruta.value.reparto_id,
      clientId: cliente.value?.id ?? null,
      items: carrito.value,
      savedAt: Date.now(),
    })
  }

  function restaurarCarrito() {
    const data = leerCarrito()
    if (!data || !ruta.value) return
    if (data.routeId !== ruta.value.reparto_id) { guardarCarrito(null); return }
    if (data.clientId && cliente.value && data.clientId !== cliente.value.id) { guardarCarrito(null); return }
    carrito.value = Array.isArray(data.items) ? data.items : []
  }

  // ── Ruta ───────────────────────────────────────────────────────────────
  async function cargarRuta() {
    cargandoRuta.value = true
    try {
      const data = await api.get('/api/autoventa/ruta')
      ruta.value = data || null
      if (ruta.value) restaurarCarrito()
    } catch (e) {
      toast.error(e?.message || 'No se pudo consultar la ruta')
    } finally {
      cargandoRuta.value = false
    }
  }

  async function iniciarRuta(montoInicial) {
    const data = _obj(await api.post('/api/autoventa/ruta/iniciar', { monto_inicial: Number(montoInicial) || 0 }))
    ruta.value = data
    restaurarCarrito()
    return data
  }

  async function cerrarRuta() {
    const data = _obj(await api.post('/api/autoventa/ruta/cerrar'))
    ruta.value = null
    carrito.value = []
    cliente.value = null
    catalogo.value = []
    habituales.value = []
    guardarCarrito(null)
    return data
  }

  // ── Cliente / catálogo ────────────────────────────────────────────────
  async function seleccionarCliente(c) {
    cliente.value = c
    busqueda.value = ''
    categoriaActiva.value = 'todo'
    cargandoCatalogo.value = true
    try {
      const [cat, hab] = await Promise.all([
        api.get('/api/pedidos/catalogo', { cliente_id: c.id }).catch(() => []),
        api.get(`/api/clientes/${c.id}/habitual`, { dias: 90 }).catch(() => []),
      ])
      catalogo.value = _lista(cat)
      habituales.value = _lista(hab)
      repreciar()
    } catch (e) {
      toast.error(e?.message || 'No se pudo cargar el catálogo')
    } finally {
      cargandoCatalogo.value = false
    }
  }

  function limpiarCliente() {
    cliente.value = null
    catalogo.value = []
    habituales.value = []
    carrito.value = []
    busqueda.value = ''
    categoriaActiva.value = 'todo'
    persistirCarrito()
  }

  // Al cambiar de cliente: se recarga el catálogo y se reprecian las líneas.
  function repreciar() {
    if (!carrito.value.length) return
    const porId = new Map(catalogo.value.map(p => [p.id, p]))
    const nuevos = []
    for (const linea of carrito.value) {
      const p = porId.get(linea.producto_id)
      if (!p) continue
      const precio = linea.unidad === 'bulto' ? p.precio_bulto : p.precio_unidad
      nuevos.push({
        ...linea,
        nombre: p.nombre,
        marca: p.marca,
        categoria_nombre: p.categoria_nombre,
        unidades_por_bulto: p.unidades_por_bulto,
        precio_unitario: Number(precio) || 0,
        disponible: p.disponible,
        controla_stock: p.controla_stock,
      })
    }
    const faltantes = carrito.value.length - nuevos.length
    carrito.value = nuevos
    persistirCarrito()
    if (faltantes > 0) toast.warning(`Se quitaron ${faltantes} producto(s) que ya no están disponibles para el nuevo cliente`)
    else if (nuevos.length) toast.info('Precios actualizados para el nuevo cliente')
  }

  // ── Carrito ────────────────────────────────────────────────────────────
  function cantidadDe(productoId, unidad) {
    const linea = carrito.value.find(l => l.producto_id === productoId && l.unidad === unidad)
    return linea ? linea.cantidad : 0
  }

  function setCantidad(prod, unidad, cantidad) {
    const key = lineKey(prod.id ?? prod.producto_id, unidad)
    const idx = carrito.value.findIndex(l => lineKey(l.producto_id, l.unidad) === key)
    const cant = Math.max(0, Math.round((Number(cantidad) || 0) * 100) / 100)
    if (idx === -1 && cant <= 0) return
    if (cant <= 0) {
      carrito.value.splice(idx, 1)
    } else if (idx === -1) {
      const precio = unidad === 'bulto' ? prod.precio_bulto : prod.precio_unidad
      carrito.value.push({
        producto_id: prod.id ?? prod.producto_id,
        nombre: prod.nombre ?? prod.producto_nombre,
        marca: prod.marca,
        categoria_nombre: prod.categoria_nombre ?? prod.rubro,
        unidad,
        cantidad: cant,
        precio_unitario: Number(precio) || 0,
        unidades_por_bulto: prod.unidades_por_bulto || 1,
        disponible: prod.disponible,
        controla_stock: prod.controla_stock,
      })
    } else {
      carrito.value[idx].cantidad = cant
    }
    persistirCarrito()
  }

  function cambiar(prod, unidad, delta) {
    setCantidad(prod, unidad, cantidadDe(prod.id ?? prod.producto_id, unidad) + delta)
  }

  function vaciar() {
    carrito.value = []
    persistirCarrito()
  }

  // ── Venta ─────────────────────────────────────────────────────────────
  function armarItems() {
    return carrito.value.map(l => ({
      producto_id: l.producto_id,
      cantidad: l.cantidad,
      unidad_pedido: l.unidad,
    }))
  }

  async function confirmarVenta({ condicion_pago, cobros, lat = null, lng = null, forzar_stock = false }) {
    if (!cliente.value) throw new Error('Elegí un cliente primero')
    if (!carrito.value.length) throw new Error('El carrito está vacío')
    if (!ruta.value) throw new Error('Iniciá una ruta primero')
    if (!idempotencyKey.value) idempotencyKey.value = nuevaKey()

    const payload = {
      cliente_id: cliente.value.id,
      items: armarItems(),
      condicion_pago,
      cobros: cobros && cobros.length ? cobros : null,
      lat,
      lng,
      idempotency_key: idempotencyKey.value,
      forzar_stock,
    }
    const resultado = await api.post('/api/autoventa', payload)
    idempotencyKey.value = ''
    carrito.value = []
    persistirCarrito()
    resultadoVenta.value = resultado
    return resultado
  }

  function cancelarIntento() {
    idempotencyKey.value = ''
  }

  function limpiarResultado() {
    resultadoVenta.value = null
  }

  // Recuperar el ticket de una venta ya registrada (reimpresión / cola).
  async function ticketDe(ventaId) {
    return _obj(await api.get(`/api/autoventa/${ventaId}/ticket`))
  }

  return {
    ruta, cargandoRuta,
    cliente, catalogo, cargandoCatalogo, habituales,
    busqueda, categoriaActiva, filtros, orden, hayFiltros,
    carrito, itemsCount, subtotal,
    ventaEnCurso, idempotencyKey, resultadoVenta,
    cargarRuta, iniciarRuta, cerrarRuta,
    seleccionarCliente, limpiarCliente,
    cantidadDe, setCantidad, cambiar, vaciar,
    confirmarVenta, cancelarIntento, limpiarResultado,
    ticketDe, persistirCarrito,
  }
})
