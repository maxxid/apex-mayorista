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
  const catalogoTotal = ref(0)
  const catalogoPagina = ref(1)
  const catalogoHayMas = ref(false)
  const cargandoCatalogo = ref(false)
  const cargandoMasCatalogo = ref(false)
  const categorias = ref([])
  const marcas = ref([])
  const habituales = ref([])

  // ── Navegación del catálogo (server-side) ──────────────────────────────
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
    catalogoTotal.value = 0
    catalogoPagina.value = 1
    catalogoHayMas.value = false
    categorias.value = []
    marcas.value = []
    habituales.value = []
    guardarCarrito(null)
    return data
  }

  // ── Cliente / catálogo ────────────────────────────────────────────────
  function _catParams(page) {
    const params = {
      cliente_id: cliente.value.id,
      page,
      page_size: 40,
      orden: orden.value,
    }
    if (busqueda.value.trim()) params.search = busqueda.value.trim()
    if (categoriaActiva.value !== 'todo' && categoriaActiva.value !== 'habituales') {
      params.categoria_id = Number(categoriaActiva.value)
    }
    if (filtros.marca) params.marca = filtros.marca
    if (filtros.soloStock) params.solo_stock = true
    if (filtros.stockBajo) params.stock_bajo = true
    return params
  }

  async function cargarCatalogo({ reset = true } = {}) {
    if (!cliente.value) return
    if (reset) {
      cargandoCatalogo.value = true
      catalogoPagina.value = 1
    } else {
      if (!catalogoHayMas.value || cargandoMasCatalogo.value) return
      cargandoMasCatalogo.value = true
    }
    const page = reset ? 1 : catalogoPagina.value + 1
    try {
      const resp = await api.getFull('/api/pedidos/catalogo', _catParams(page))
      const filas = Array.isArray(resp?.data) ? resp.data : []
      catalogo.value = reset ? filas : [...catalogo.value, ...filas]
      catalogoPagina.value = page
      catalogoTotal.value = Number(resp?.total) || catalogo.value.length
      catalogoHayMas.value = catalogo.value.length < catalogoTotal.value
    } catch (e) {
      toast.error(e?.message || 'No se pudo cargar el catálogo')
      if (reset) {
        catalogo.value = []
        catalogoTotal.value = 0
        catalogoHayMas.value = false
      }
    } finally {
      cargandoCatalogo.value = false
      cargandoMasCatalogo.value = false
    }
  }

  function cargarMasCatalogo() {
    return cargarCatalogo({ reset: false })
  }

  async function cargarCategorias() {
    try {
      const data = await api.get('/api/categorias')
      categorias.value = Array.isArray(data) ? data : []
    } catch {
      categorias.value = []
    }
  }

  async function cargarMarcas() {
    if (!cliente.value) { marcas.value = []; return }
    try {
      const data = await api.get('/api/pedidos/catalogo/marcas', { cliente_id: cliente.value.id })
      marcas.value = Array.isArray(data) ? data : []
    } catch {
      marcas.value = []
    }
  }

  async function cargarHabituales() {
    if (!cliente.value) { habituales.value = []; return }
    try {
      const data = await api.get(`/api/clientes/${cliente.value.id}/habitual`, { dias: 90 })
      habituales.value = Array.isArray(data) ? data : []
    } catch {
      habituales.value = []
    }
  }

  async function seleccionarCliente(c) {
    cliente.value = c
    busqueda.value = ''
    categoriaActiva.value = 'todo'
    orden.value = 'nombre_asc'
    filtros.soloStock = false
    filtros.stockBajo = false
    filtros.marca = ''
    await Promise.all([
      cargarCategorias(),
      cargarMarcas(),
      cargarCatalogo({ reset: true }),
      cargarHabituales(),
    ])
    await repreciar()
  }

  function limpiarCliente() {
    cliente.value = null
    catalogo.value = []
    catalogoTotal.value = 0
    catalogoPagina.value = 1
    catalogoHayMas.value = false
    categorias.value = []
    marcas.value = []
    habituales.value = []
    carrito.value = []
    busqueda.value = ''
    categoriaActiva.value = 'todo'
    orden.value = 'nombre_asc'
    filtros.soloStock = false
    filtros.stockBajo = false
    filtros.marca = ''
    persistirCarrito()
  }

  // Al cambiar de cliente se reprecian solo los productos del carrito, sin
  // depender de que estén en la página visible del catálogo.
  async function repreciar() {
    if (!carrito.value.length || !cliente.value) return
    const ids = [...new Set(carrito.value.map(l => l.producto_id))]
    try {
      const filas = await api.get('/api/pedidos/catalogo/precios', {
        cliente_id: cliente.value.id,
        producto_ids: ids.join(','),
      })
      const porId = new Map((Array.isArray(filas) ? filas : []).map(p => [p.id, p]))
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
    } catch (e) {
      toast.error(e?.message || 'No se pudieron actualizar los precios')
    }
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
    cliente, catalogo, catalogoTotal, catalogoPagina, catalogoHayMas,
    cargandoCatalogo, cargandoMasCatalogo, categorias, marcas, habituales,
    busqueda, categoriaActiva, filtros, orden, hayFiltros,
    carrito, itemsCount, subtotal,
    ventaEnCurso, idempotencyKey, resultadoVenta,
    cargarRuta, iniciarRuta, cerrarRuta,
    seleccionarCliente, limpiarCliente,
    cargarCatalogo, cargarMasCatalogo, cargarCategorias, cargarMarcas, repreciar,
    cantidadDe, setCantidad, cambiar, vaciar,
    confirmarVenta, cancelarIntento, limpiarResultado,
    ticketDe, persistirCarrito,
  }
})
