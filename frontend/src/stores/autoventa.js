import { defineStore } from 'pinia'
import { ref, reactive, computed } from 'vue'
import api, { esErrorDeRed } from '@/services/api'
import { NEGOCIO_POR_DEFECTO } from '@/config/marca'
import { useToastStore } from '@/stores/toasts'
import { offlineGet, offlineSet, offlineDel } from '@/services/offlineDb'
import { inicioSemana, marcarVisita, masRecientePrimero, visitadoEstaSemana } from '@/utils/visitasSemana'
import { calcularDescuentos, round2 as _round2 } from '@/utils/promos'
import { coincideProducto, priorizarCodigoInterno } from '@/utils/busquedaProductos'

const CLAVE_CARRITO = 'apex-autoventa-carrito'
const CLAVE_COLA = 'apex-autoventa-cola'
const CLAVE_MAPA_CLIENTES = 'apex-autoventa-clientes-map'
const CLAVE_NEGOCIO = 'apex-autoventa-negocio'
const CLAVE_SINCRONIZADAS = 'apex-autoventa-sincronizadas'
// Venta que se está mandando: si la app se cierra antes de la respuesta, al
// volver se manda de nuevo con la misma clave (el servidor no la duplica).
const CLAVE_INTENTO = 'apex-autoventa-intento'
const CLAVE_COBRO = 'apex-autoventa-cobro-intento'
const PAGE_SIZE = 40

// El servidor no contestó o se está reiniciando: hay que reintentar, no es un
// rechazo de la operación.
function esFallaTemporal(e) {
  return esErrorDeRed(e) || [502, 503, 504].includes(e?.status)
}

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

function nuevaKey() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID()
  return `av-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

function leerJSON(clave, fallback) {
  try {
    const raw = localStorage.getItem(clave)
    return raw ? JSON.parse(raw) : fallback
  } catch { return fallback }
}
function guardarJSON(clave, valor) {
  try {
    localStorage.setItem(clave, JSON.stringify(valor))
    return true
  } catch { return false }
}
function borrarJSON(clave) {
  try { localStorage.removeItem(clave) } catch { /* noop */ }
}

function leerCarrito() { return leerJSON(CLAVE_CARRITO, null) }
function guardarCarrito(data) {
  if (!data) borrarJSON(CLAVE_CARRITO)
  else guardarJSON(CLAVE_CARRITO, data)
}

function codigoOffline() {
  return `OFF-${nuevaKey().slice(0, 5).toUpperCase()}`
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
  const catalogoCompleto = ref(null) // total sin búsqueda, filtros ni categoría
  const catalogoPagina = ref(1)
  const catalogoHayMas = ref(false)
  const cargandoCatalogo = ref(false)
  const cargandoMasCatalogo = ref(false)
  const categorias = ref([])
  const marcas = ref([])
  const listas = ref([])
  const habituales = ref([])

  // ── Navegación del catálogo (server-side, local si offline) ────────────
  const busqueda = ref('')
  // Solapa abierta: '' (ninguna), 'habituales', 'todo' o el id de una categoría.
  const categoriaActiva = ref('')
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

  // ── Offline ────────────────────────────────────────────────────────────
  const online = ref(typeof navigator !== 'undefined' ? navigator.onLine : true)
  const cola = ref(leerJSON(CLAVE_COLA, []))
  const mapaClientes = ref(leerJSON(CLAVE_MAPA_CLIENTES, {}))
  const negocio = ref(leerJSON(CLAVE_NEGOCIO, null))
  const sincronizadas = ref(leerJSON(CLAVE_SINCRONIZADAS, []))
  const offlineMeta = ref(null)
  const preparandoOffline = ref(false)
  const offlineProgress = ref('')
  const sincronizando = ref(false)
  // Cobros guardados en el teléfono que todavía no están en la caja del servidor.
  const cobrosSinSincronizar = computed(() => _round2(
    cola.value.reduce((s, o) => s + (o.payload?.cobros || []).reduce((t, c) => t + (Number(c.monto) || 0), 0), 0)
  ))
  let offlineInit = false
  let retryTimer = null

  const itemsCount = computed(() =>
    carrito.value.reduce((n, l) => n + (Number(l.cantidad) || 0), 0)
  )
  const subtotal = computed(() =>
    Math.round(carrito.value.reduce((s, l) => s + (Number(l.cantidad) || 0) * (Number(l.precio_unitario) || 0), 0) * 100) / 100
  )
  // `descuentoBulto` es el descuento total del pedido: bulto combinado + ofertas.
  const calculoBulto = computed(() => calcularDescuentos(carrito.value))
  const descuentoBulto = computed(() => calculoBulto.value.descuento)
  const detalleBulto = computed(() => calculoBulto.value.detalleBulto)
  const detalleOfertas = computed(() => calculoBulto.value.detalleOfertas)
  const total = computed(() => Math.max(0, _round2(subtotal.value - descuentoBulto.value)))

  // Entrega parcial: cada línea guarda la cantidad total pedida y, además,
  // cuánto se entrega ahora (`cantidadEntrega`). Lo que no se entrega queda
  // prometido en el pedido.
  function _entregaLinea(l) {
    const totalLinea = Number(l?.cantidad) || 0
    if (!l || l.cantidadEntrega === null || l.cantidadEntrega === undefined) return 0
    const valor = Number(l.cantidadEntrega)
    if (!Number.isFinite(valor)) return 0
    return Math.min(totalLinea, Math.max(0, valor))
  }
  function _pendienteLinea(l) {
    return Math.max(0, (Number(l?.cantidad) || 0) - _entregaLinea(l))
  }
  function pendienteLinea(line) { return _pendienteLinea(line) }
  function entregaLinea(line) { return _entregaLinea(line) }
  const hayPendiente = computed(() => carrito.value.some(l => _pendienteLinea(l) > 0))

  const entregaLineas = computed(() =>
    carrito.value
      .map(l => ({ ...l, cantidad: _entregaLinea(l) }))
      .filter(l => (Number(l.cantidad) || 0) > 0)
  )
  const subtotalEntrega = computed(() =>
    _round2(carrito.value.reduce((s, l) => s + _entregaLinea(l) * (Number(l.precio_unitario) || 0), 0))
  )
  const calculoBultoEntrega = computed(() => calcularDescuentos(entregaLineas.value))
  const descuentoBultoEntrega = computed(() => calculoBultoEntrega.value.descuento)
  const detalleBultoEntrega = computed(() => calculoBultoEntrega.value.detalle)
  const totalEntrega = computed(() => Math.max(0, _round2(subtotalEntrega.value - descuentoBultoEntrega.value)))
  // Unidades sin cargo: las del pedido completo y cuántas salen ahora.
  const bonificaciones = computed(() => calculoBulto.value.bonificaciones.map(b => {
    const ahora = calculoBultoEntrega.value.bonificaciones.find(e => e.producto_id === b.producto_id)
    return { ...b, cantidad_entregada: Math.min(b.cantidad, ahora?.cantidad || 0) }
  }))
  const hayEntregaAhora = computed(() => entregaLineas.value.length > 0)
  // Solo pedido: hay productos en el carrito pero nada pasa a "Entrega ahora".
  const esSoloPedido = computed(() => carrito.value.length > 0 && !hayEntregaAhora.value)

  const pendientesCount = computed(() => cola.value.length)
  const ventasPendientes = computed(() => cola.value.filter(o => o.tipo === 'venta').length)
  const visitasPendientes = computed(() => cola.value.filter(o => o.tipo === 'visita').length)
  const operacionesRutaPendientes = computed(() => ventasPendientes.value + visitasPendientes.value)
  const offlineListo = computed(() => Boolean(offlineMeta.value?.preparedAt))
  const esClienteLocal = computed(() => String(cliente.value?.id || '').startsWith('local-'))

  function _guardarCola() {
    if (!guardarJSON(CLAVE_COLA, cola.value)) {
      toast.error('El teléfono no tiene espacio para guardar lo pendiente. No cierres la app hasta sincronizar.')
    }
  }
  function _guardarMapa() { guardarJSON(CLAVE_MAPA_CLIENTES, mapaClientes.value) }
  function _marcarSinRed() {
    online.value = false
  }

  // ── Persistencia del carrito ───────────────────────────────────────────
  function persistirCarrito() {
    if (!ruta.value) { guardarCarrito(null); return }
    guardarCarrito({
      routeId: ruta.value.reparto_id,
      clientId: cliente.value?.id ?? null,
      cliente: cliente.value,
      items: carrito.value,
      savedAt: Date.now(),
    })
  }

  function restaurarCarrito() {
    if (ruta.value && carrito.value.length) { persistirCarrito(); return }
    const data = leerCarrito()
    if (!data || !ruta.value) return
    if (data.routeId !== ruta.value.reparto_id) { guardarCarrito(null); return }
    if (data.clientId && cliente.value && data.clientId !== cliente.value.id) { guardarCarrito(null); return }
    carrito.value = Array.isArray(data.items)
      ? data.items.map(l => {
          const totalLinea = Number(l.cantidad) || 0
          // Carritos guardados antes de la entrega parcial no tienen el campo:
          // se asume que todo se entrega ahora (comportamiento anterior).
          const tieneEntrega = Object.prototype.hasOwnProperty.call(l, 'cantidadEntrega')
          return {
            ...l,
            cantidadEntrega: tieneEntrega
              ? Math.min(totalLinea, Math.max(0, Number(l.cantidadEntrega) || 0))
              : totalLinea,
          }
        })
      : []
    // El carrito vuelve con su cliente: así no se le vende a otro por error.
    if (carrito.value.length && !cliente.value && data.cliente) cliente.value = data.cliente
  }

  // ── Inicialización offline ─────────────────────────────────────────────
  function _recuperarIntento() {
    const intento = leerJSON(CLAVE_INTENTO, null)
    if (!intento) return
    borrarJSON(CLAVE_INTENTO)
    guardarCarrito(null)
    cola.value.push(intento)
    _guardarCola()
    toast.info(`La venta de ${intento.cliente_nombre || 'un cliente'} había quedado a medio enviar: se manda ahora`)
  }

  function initOffline() {
    if (typeof window === 'undefined') return
    if (offlineInit) { sincronizarCola(); return }
    offlineInit = true
    _recuperarIntento()
    window.addEventListener('online', () => {
      online.value = true
      sincronizarCola()
    })
    window.addEventListener('offline', () => { online.value = false })
    cargarMetaOffline()
    if (online.value) sincronizarCola()
    // Si un fetch falló pero el navegador sigue "online" (servidor caído),
    // no hay evento `online` para recuperar el estado: se reintenta solo.
    if (!retryTimer) {
      retryTimer = setInterval(async () => {
        if (online.value) return
        try {
          await api.get('/health')
          online.value = true
          sincronizarCola()
        } catch { /* sigue offline */ }
      }, 30000)
    }
  }

  async function probarConexion() {
    try {
      await api.get('/health')
      online.value = true
      await sincronizarCola()
      return true
    } catch {
      online.value = false
      return false
    }
  }

  async function cargarMetaOffline() {
    try {
      const meta = await offlineGet('meta')
      if (meta) offlineMeta.value = meta
      const neg = await offlineGet('negocio')
      if (neg) negocio.value = neg
      const ls = await offlineGet('listas')
      if (ls) listas.value = ls
    } catch { /* noop */ }
  }

  // ── Ruta ───────────────────────────────────────────────────────────────
  async function cargarRuta() {
    cargandoRuta.value = true
    try {
      const data = await api.get('/api/autoventa/ruta')
      ruta.value = data || null
      if (ruta.value) {
        await offlineSet('ruta', ruta.value)
        restaurarCarrito()
      } else {
        await offlineDel('ruta')
      }
    } catch (e) {
      if (esErrorDeRed(e)) {
        _marcarSinRed()
        const cache = await offlineGet('ruta')
        if (cache) {
          ruta.value = cache
          restaurarCarrito()
        } else {
          ruta.value = null
        }
      } else {
        toast.error(e?.message || 'No se pudo consultar la ruta')
      }
    } finally {
      cargandoRuta.value = false
    }
  }

  async function iniciarRuta(montoInicial) {
    const data = _obj(await api.post('/api/autoventa/ruta/iniciar', { monto_inicial: Number(montoInicial) || 0 }))
    online.value = true
    ruta.value = data
    await offlineSet('ruta', data)
    restaurarCarrito()
    // Lo que no pudo entrar porque la ruta anterior estaba cerrada va a esta.
    reintentarCola()
    return data
  }

  async function cerrarRuta() {
    if (!online.value) {
      throw new Error('Necesitás conexión para cerrar la ruta y rendir la caja.')
    }
    if (cola.value.some(o => o.tipo === 'venta' || o.tipo === 'visita')) {
      throw new Error(
        `Tenés ${ventaPendienteTexto()} sin sincronizar. Conectate, sincronizá y después cerrá la ruta.`
      )
    }
    const data = _obj(await api.post('/api/autoventa/ruta/cerrar'))
    ruta.value = null
    await offlineDel('ruta')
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

  function ventaPendienteTexto() {
    const ventas = cola.value.filter(o => o.tipo === 'venta').length
    const visitas = cola.value.filter(o => o.tipo === 'visita').length
    const partes = []
    if (ventas) partes.push(`${ventas} operación${ventas === 1 ? '' : 'es'} de venta/pedido`)
    if (visitas) partes.push(`${visitas} visita${visitas === 1 ? '' : 's'} sin compra`)
    return partes.join(' y ') || '0 operaciones'
  }

  // ── Clientes offline ───────────────────────────────────────────────────
  function _clienteDesdeOp(op) {
    const p = op.payload || {}
    return {
      id: op.local_id,
      nombre: p.nombre,
      telefono: p.telefono,
      direccion: p.direccion,
      zona_id: p.zona_id ?? null,
      zona_nombre: op.zona_nombre || null,
      subzona_id: p.subzona_id ?? null,
      subzona_nombre: op.subzona_nombre || null,
      lista_precio_id: p.lista_precio_id ?? null,
      lista_precio_nombre: op.lista_precio_nombre || null,
      categoria_comercio: p.categoria_comercio || null,
      codigo_cliente: op.codigo_local || 'OFF',
      saldo_cta_corriente: 0,
      limite_credito: 0,
      activo: true,
      offline: true,
    }
  }

  function _filtrarClientesLocales(clientes, { search = '', zonaId = '', sinZona = false, visitado = null } = {}) {
    const q = String(search || '').trim().toLowerCase()
    return clientes.filter(c => {
      if (sinZona && c.zona_id != null) return false
      if (!sinZona && zonaId && String(c.zona_id) !== String(zonaId)) return false
      if (visitado !== null && visitadoEstaSemana(c) !== visitado) return false
      if (!q) return true
      return [c.nombre, c.codigo_cliente, c.numero_documento, c.telefono]
        .some(v => String(v || '').toLowerCase().includes(q))
    })
  }

  // `visitado`: true = visitados esta semana, false = sin visitar, null = todos.
  async function buscarClientes({ search = '', zonaId = '', sinZona = false, visitado = null, page = 1, pageSize = 50 } = {}) {
    const locales = cola.value
      .filter(o => o.tipo === 'cliente')
      .map(_clienteDesdeOp)

    if (online.value) {
      try {
        const params = { order_by: 'codigo', page, page_size: pageSize }
        if (search) params.search = search
        if (sinZona) params.sin_zona = true
        else if (zonaId) params.zona_id = Number(zonaId)
        if (visitado !== null) {
          params.visitado = visitado
          params.visitado_desde = inicioSemana().toISOString()
          if (visitado) params.order_by = 'visita'
        }
        const resp = await api.getFull('/api/clientes', params)
        if (page === 1 && locales.length) {
          const extra = _filtrarClientesLocales(locales, { search, zonaId, sinZona, visitado })
          resp.data = [...extra, ...(resp.data || [])]
          resp.total = (Number(resp.total) || 0) + extra.length
        }
        return resp
      } catch (e) {
        if (!esErrorDeRed(e)) throw e
        _marcarSinRed()
      }
    }

    const cache = (await offlineGet('clientes')) || []
    const todos = [...locales, ...cache]
    const vistos = new Set()
    const unicos = todos.filter(c => {
      const key = String(c.id)
      if (vistos.has(key)) return false
      vistos.add(key)
      return true
    })
    const filtrados = _filtrarClientesLocales(unicos, { search, zonaId, sinZona, visitado })
    if (visitado) filtrados.sort(masRecientePrimero)
    const start = (Math.max(1, page) - 1) * pageSize
    return {
      data: filtrados.slice(start, start + pageSize),
      total: filtrados.length,
      page,
      page_size: pageSize,
      offline: true,
    }
  }

  async function crearCliente(payload, nombres = {}) {
    if (online.value) {
      try {
        return await api.post('/api/clientes', payload)
      } catch (e) {
        if (!esErrorDeRed(e)) throw e
        _marcarSinRed()
      }
    }
    return crearClienteOffline(payload, nombres)
  }

  function crearClienteOffline(payload, nombres = {}) {
    const localId = `local-${nuevaKey()}`
    const clave = nuevaKey()
    let listaId = payload.lista_precio_id || null
    if (!listaId) {
      const disponibles = offlineMeta.value?.listas_disponibles || []
      const def = listas.value.find(l => l.es_default)
      if (def && (!disponibles.length || disponibles.includes(def.id))) listaId = def.id
      else if (disponibles.length) listaId = disponibles[0]
      else if (listas.value.length) listaId = (def || listas.value[0]).id
    }
    const op = {
      id: `op-${nuevaKey()}`,
      tipo: 'cliente',
      local_id: localId,
      codigo_local: codigoOffline(),
      zona_nombre: nombres.zona_nombre || null,
      subzona_nombre: nombres.subzona_nombre || null,
      lista_precio_nombre: nombres.lista_precio_nombre || null,
      payload: { ...payload, lista_precio_id: listaId, idempotency_key: clave },
      estado: 'pendiente',
      error: '',
      creado: new Date().toISOString(),
    }
    cola.value.push(op)
    _guardarCola()
    return _clienteDesdeOp(op)
  }

  async function obtenerZonas() {
    if (online.value) {
      try {
        const data = await api.get('/api/zonas', { solo_activas: true })
        const zonas = Array.isArray(data) ? data : []
        await offlineSet('zonas', zonas)
        return zonas
      } catch (e) {
        if (!esErrorDeRed(e)) throw e
        _marcarSinRed()
      }
    }
    return (await offlineGet('zonas')) || []
  }

  async function obtenerListas() {
    if (online.value) {
      try {
        const data = await api.get('/api/listas-precios')
        const arr = Array.isArray(data) ? data : []
        listas.value = arr
        await offlineSet('listas', arr)
        return arr
      } catch (e) {
        if (!esErrorDeRed(e)) return listas.value
        _marcarSinRed()
      }
    }
    const cache = await offlineGet('listas')
    if (cache?.length) listas.value = cache
    return listas.value
  }

  // ── Catálogo ───────────────────────────────────────────────────────────
  function _listKey(c = cliente.value) {
    return c?.lista_precio_id == null ? 'default' : String(c.lista_precio_id)
  }

  async function _cacheCatalogoActual() {
    const cache = await offlineGet(`catalogo:${_listKey()}`)
    return cache
  }

  // Al buscar se busca en todo el catálogo, no solo en la solapa abierta.
  function _categoriaFiltro() {
    if (busqueda.value.trim() || ['', 'todo', 'habituales'].includes(categoriaActiva.value)) return null
    return Number(categoriaActiva.value)
  }

  function _anotarCompleto() {
    if (busqueda.value.trim() || _categoriaFiltro() != null) return
    if (filtros.marca || filtros.soloStock || filtros.stockBajo) return
    catalogoCompleto.value = catalogoTotal.value
  }

  function _catParams(page) {
    const params = {
      page,
      page_size: PAGE_SIZE,
      orden: orden.value,
    }
    // Sin cliente, el backend devuelve los precios de la lista general.
    if (cliente.value?.id != null) params.cliente_id = cliente.value.id
    if (busqueda.value.trim()) params.search = busqueda.value.trim()
    const categoriaId = _categoriaFiltro()
    if (categoriaId != null) params.categoria_id = categoriaId
    if (filtros.marca) params.marca = filtros.marca
    if (filtros.soloStock) params.solo_stock = true
    if (filtros.stockBajo) params.stock_bajo = true
    return params
  }

  function _filtrarCatalogoLocal(rows) {
    let base = rows || []
    const categoriaId = _categoriaFiltro()
    if (categoriaId != null) base = base.filter(p => Number(p.categoria_id) === categoriaId)
    if (filtros.marca) base = base.filter(p => (p.marca || '') === filtros.marca)
    if (filtros.soloStock) {
      base = base.filter(p => p.controla_stock === false || (Number(p.disponible) || 0) > 0)
    }
    if (filtros.stockBajo) {
      base = base.filter(p => p.controla_stock !== false && (Number(p.disponible) || 0) > 0 && (Number(p.disponible) || 0) <= 10)
    }
    const q = busqueda.value.trim()
    if (q) base = base.filter(p => coincideProducto(p, q))
    const ordenActual = orden.value
    if (ordenActual === 'nombre_desc') base = [...base].sort((a, b) => String(b.nombre).localeCompare(String(a.nombre)))
    else if (ordenActual === 'precio_asc') base = [...base].sort((a, b) => (a.precio_unidad || 0) - (b.precio_unidad || 0))
    else if (ordenActual === 'precio_desc') base = [...base].sort((a, b) => (b.precio_unidad || 0) - (a.precio_unidad || 0))
    else if (ordenActual === 'stock_desc') base = [...base].sort((a, b) => (Number(b.disponible) ?? -1) - (Number(a.disponible) ?? -1))
    else base = [...base].sort((a, b) => String(a.nombre).localeCompare(String(b.nombre)))
    return priorizarCodigoInterno(base, q)
  }

  // Si se cambia de solapa o de búsqueda, la respuesta anterior se descarta.
  let pedidoCatalogo = 0

  async function _cargarCatalogoOffline(reset, turno) {
    if (reset) cargandoCatalogo.value = true
    else cargandoMasCatalogo.value = true
    try {
      const cache = await _cacheCatalogoActual()
      if (turno !== pedidoCatalogo) return
      if (!cache?.rows?.length) {
        catalogo.value = []
        catalogoTotal.value = 0
        catalogoPagina.value = 1
        catalogoHayMas.value = false
        if (reset) toast.warning('No hay catálogo offline para este cliente. Conectate y prepará el modo offline.')
        return
      }
      const filtrados = _filtrarCatalogoLocal(cache.rows)
      if (reset) {
        catalogo.value = filtrados.slice(0, PAGE_SIZE)
        catalogoPagina.value = 1
      } else {
        const start = catalogo.value.length
        catalogo.value = [...catalogo.value, ...filtrados.slice(start, start + PAGE_SIZE)]
        catalogoPagina.value += 1
      }
      catalogoTotal.value = filtrados.length
      _anotarCompleto()
      catalogoHayMas.value = catalogo.value.length < filtrados.length
    } finally {
      if (turno === pedidoCatalogo) {
        cargandoCatalogo.value = false
        cargandoMasCatalogo.value = false
      }
    }
  }

  async function cargarCatalogo({ reset = true } = {}) {
    if (!reset && (!catalogoHayMas.value || cargandoMasCatalogo.value)) return
    const turno = ++pedidoCatalogo
    if (!online.value || esClienteLocal.value) {
      return _cargarCatalogoOffline(reset, turno)
    }
    if (reset) {
      cargandoCatalogo.value = true
      cargandoMasCatalogo.value = false
      catalogoPagina.value = 1
    } else {
      cargandoMasCatalogo.value = true
    }
    const page = reset ? 1 : catalogoPagina.value + 1
    try {
      const resp = await api.getFull('/api/pedidos/catalogo', _catParams(page))
      if (turno !== pedidoCatalogo) return
      const filas = Array.isArray(resp?.data) ? resp.data : []
      catalogo.value = reset ? filas : [...catalogo.value, ...filas]
      catalogoPagina.value = page
      catalogoTotal.value = Number(resp?.total) || catalogo.value.length
      _anotarCompleto()
      catalogoHayMas.value = catalogo.value.length < catalogoTotal.value
    } catch (e) {
      if (turno !== pedidoCatalogo) return
      if (esErrorDeRed(e)) {
        _marcarSinRed()
        await _cargarCatalogoOffline(reset, turno)
      } else {
        toast.error(e?.message || 'No se pudo cargar el catálogo')
        if (reset) {
          catalogo.value = []
          catalogoTotal.value = 0
          catalogoHayMas.value = false
        }
      }
    } finally {
      if (turno === pedidoCatalogo) {
        cargandoCatalogo.value = false
        cargandoMasCatalogo.value = false
      }
    }
  }

  function cargarMasCatalogo() {
    return cargarCatalogo({ reset: false })
  }

  async function cargarCategorias() {
    if (online.value) {
      try {
        const data = await api.get('/api/categorias')
        categorias.value = Array.isArray(data) ? data : []
        await offlineSet('categorias', categorias.value)
        return
      } catch (e) {
        if (!esErrorDeRed(e)) { categorias.value = []; return }
        _marcarSinRed()
      }
    }
    const cache = await offlineGet('categorias')
    if (cache?.length) { categorias.value = cache; return }
    const cat = await _cacheCatalogoActual()
    const mapa = new Map()
    for (const p of cat?.rows || []) {
      if (p.categoria_id == null) continue
      if (!mapa.has(p.categoria_id)) {
        mapa.set(p.categoria_id, {
          id: p.categoria_id,
          nombre: p.categoria_nombre || 'Otros',
          color: p.categoria_color || null,
          cantidad_productos: 0,
        })
      }
      mapa.get(p.categoria_id).cantidad_productos += 1
    }
    categorias.value = [...mapa.values()].sort((a, b) => String(a.nombre).localeCompare(String(b.nombre)))
  }

  async function cargarMarcas() {
    if (online.value && !esClienteLocal.value) {
      try {
        const params = cliente.value?.id != null ? { cliente_id: cliente.value.id } : {}
        const data = await api.get('/api/pedidos/catalogo/marcas', params)
        marcas.value = Array.isArray(data) ? data : []
        return
      } catch (e) {
        if (!esErrorDeRed(e)) { marcas.value = []; return }
        _marcarSinRed()
      }
    }
    const cache = await _cacheCatalogoActual()
    const set = new Set()
    for (const p of cache?.rows || []) if (p.marca) set.add(p.marca)
    marcas.value = [...set].sort((a, b) => String(a).localeCompare(String(b)))
  }

  async function cargarHabituales() {
    if (!cliente.value || !online.value || esClienteLocal.value) { habituales.value = []; return }
    try {
      const data = await api.get(`/api/clientes/${cliente.value.id}/habitual`, { dias: 90 })
      habituales.value = Array.isArray(data) ? data : []
    } catch {
      habituales.value = []
    }
  }

  // Lo que el cliente ya compra es lo primero que se ofrece.
  function seccionInicial() {
    return habituales.value.length ? 'habituales' : ''
  }

  async function seleccionarCliente(c) {
    cliente.value = c
    habituales.value = []
    busqueda.value = ''
    categoriaActiva.value = ''
    orden.value = 'nombre_asc'
    filtros.soloStock = false
    filtros.stockBajo = false
    filtros.marca = ''
    await Promise.all([
      cargarCategorias(),
      cargarMarcas(),
      cargarCatalogo({ reset: true }),
      cargarHabituales().then(() => {
        if (!categoriaActiva.value) categoriaActiva.value = seccionInicial()
      }),
    ])
    await repreciar()
  }

  async function limpiarCliente() {
    cliente.value = null
    habituales.value = []
    carrito.value = []
    busqueda.value = ''
    categoriaActiva.value = ''
    orden.value = 'nombre_asc'
    filtros.soloStock = false
    filtros.stockBajo = false
    filtros.marca = ''
    persistirCarrito()
    // Volver a mostrar el catálogo con la lista general (sin cliente).
    await Promise.all([
      cargarCategorias(),
      cargarMarcas(),
      cargarCatalogo({ reset: true }),
    ])
  }

  function _repreciarConFilas(filas) {
    const porId = new Map((filas || []).map(p => [p.id, p]))
    const nuevos = []
    for (const linea of carrito.value) {
      const p = porId.get(linea.producto_id)
      if (!p) continue
      let unidad = linea.unidad
      let cantidad = linea.cantidad
      let entrega = _entregaLinea(linea)
      const vendeUnidad = p.venta_unidad !== false
      const vendeBulto = p.venta_bulto !== false
      if (unidad === 'bulto' && !vendeBulto) {
        if (!vendeUnidad) continue
        const factor = Number(p.unidades_por_bulto) || 1
        cantidad = (Number(cantidad) || 0) * factor
        entrega = entrega * factor
        unidad = 'unidad'
      } else if (unidad === 'unidad' && !vendeUnidad) {
        if (!vendeBulto) continue
        const factor = Number(p.unidades_por_bulto) || 1
        cantidad = factor > 0 ? (Number(cantidad) || 0) / factor : 0
        entrega = factor > 0 ? entrega / factor : 0
        unidad = 'bulto'
      }
      if (p.grupo_bulto_id && vendeBulto && unidad === 'bulto') {
        const factor = Number(p.unidades_por_bulto) || 1
        cantidad = (Number(cantidad) || 0) * factor
        entrega = entrega * factor
        unidad = 'unidad'
      }
      entrega = Math.min(Number(cantidad) || 0, Math.max(0, entrega))
      const precio = unidad === 'bulto' ? p.precio_bulto : p.precio_unidad
      nuevos.push({
        ...linea,
        nombre: p.nombre,
        marca: p.marca,
        categoria_nombre: p.categoria_nombre,
        unidad,
        cantidad,
        cantidadEntrega: entrega,
        unidades_por_bulto: p.unidades_por_bulto,
        precio_unitario: Number(precio) || 0,
        precio_unidad: Number(p.precio_unidad) || 0,
        precio_bulto: p.precio_bulto != null ? Number(p.precio_bulto) : null,
        precio_bulto_unidad: p.precio_bulto_unidad != null ? Number(p.precio_bulto_unidad) : null,
        grupo_bulto_id: vendeBulto ? (p.grupo_bulto_id ?? null) : null,
        grupo_bulto_nombre: vendeBulto ? (p.grupo_bulto_nombre ?? null) : null,
        grupo_bulto_unidades: vendeBulto ? (p.grupo_bulto_unidades ?? null) : null,
        disponible: p.disponible,
        controla_stock: p.controla_stock,
        venta_unidad: p.venta_unidad,
        ofertas: p.ofertas || [],
      })
    }
    const faltantes = carrito.value.length - nuevos.length
    carrito.value = nuevos
    persistirCarrito()
    return faltantes
  }

  async function repreciar() {
    if (!carrito.value.length || !cliente.value) return
    if (!online.value || esClienteLocal.value) {
      const cache = await _cacheCatalogoActual()
      if (!cache?.rows?.length) {
        toast.warning('Sin catálogo descargado: el carrito queda con los precios que tenía')
        return
      }
      const faltantes = _repreciarConFilas(cache.rows)
      if (faltantes > 0) toast.warning(`Se quitaron ${faltantes} producto(s) que no están en el catálogo offline`)
      return
    }
    const ids = [...new Set(carrito.value.map(l => l.producto_id))]
    try {
      const filas = await api.get('/api/pedidos/catalogo/precios', {
        cliente_id: cliente.value.id,
        producto_ids: ids.join(','),
      })
      const faltantes = _repreciarConFilas(Array.isArray(filas) ? filas : [])
      if (faltantes > 0) toast.warning(`Se quitaron ${faltantes} producto(s) que ya no están disponibles para el nuevo cliente`)
      else if (carrito.value.length) toast.info('Precios actualizados para este cliente')
    } catch (e) {
      if (esErrorDeRed(e)) {
        _marcarSinRed()
        await repreciar()
      } else {
        toast.error(e?.message || 'No se pudieron actualizar los precios')
      }
    }
  }

  // ── Carrito ────────────────────────────────────────────────────────────
  function cantidadDe(productoId, unidad) {
    const linea = carrito.value.find(l => l.producto_id === productoId && l.unidad === unidad)
    return linea ? linea.cantidad : 0
  }

  function setCantidad(prod, unidad, cantidad) {
    if (unidad === 'unidad' && prod.venta_unidad === false) return
    if (unidad === 'bulto' && prod.venta_bulto === false) return
    const vendeBulto = prod.venta_bulto !== false
    if (prod.grupo_bulto_id && vendeBulto && unidad === 'bulto') {
      cantidad = (Number(cantidad) || 0) * (Number(prod.unidades_por_bulto) || 1)
      unidad = 'unidad'
    }
    const key = lineKey(prod.id ?? prod.producto_id, unidad)
    const idx = carrito.value.findIndex(l => lineKey(l.producto_id, l.unidad) === key)
    const cant = Math.max(0, Math.round((Number(cantidad) || 0) * 100) / 100)
    if (idx === -1 && cant <= 0) return
    if (cant <= 0) {
      carrito.value.splice(idx, 1)
    } else if (idx === -1) {
      const precio = unidad === 'bulto' ? prod.precio_bulto : prod.precio_unidad
      if (!(Number(precio) > 0)) {
        toast.warning(`${prod.nombre ?? prod.producto_nombre} no tiene precio cargado`)
        return
      }
      carrito.value.push({
        producto_id: prod.id ?? prod.producto_id,
        nombre: prod.nombre ?? prod.producto_nombre,
        marca: prod.marca,
        categoria_nombre: prod.categoria_nombre ?? prod.rubro,
        unidad,
        cantidad: cant,
        cantidadEntrega: 0,
        precio_unitario: Number(precio) || 0,
        precio_unidad: Number(prod.precio_unidad) || Number(precio) || 0,
        precio_bulto: prod.precio_bulto != null ? Number(prod.precio_bulto) : null,
        precio_bulto_unidad: prod.precio_bulto_unidad != null ? Number(prod.precio_bulto_unidad) : null,
        grupo_bulto_id: vendeBulto ? (prod.grupo_bulto_id ?? null) : null,
        grupo_bulto_nombre: vendeBulto ? (prod.grupo_bulto_nombre ?? null) : null,
        grupo_bulto_unidades: vendeBulto ? (prod.grupo_bulto_unidades ?? null) : null,
        unidades_por_bulto: prod.unidades_por_bulto || 1,
        disponible: prod.disponible,
        controla_stock: prod.controla_stock,
        venta_unidad: prod.venta_unidad,
        ofertas: prod.ofertas || [],
      })
    } else {
      carrito.value[idx].cantidad = cant
      carrito.value[idx].cantidadEntrega = Math.min(
        _entregaLinea(carrito.value[idx]),
        cant
      )
    }
    persistirCarrito()
  }

  function _buscarLinea(line) {
    const key = lineKey(line.producto_id, line.unidad)
    return carrito.value.find(l => lineKey(l.producto_id, l.unidad) === key) || null
  }

  function setCantidadPendiente(line, cantidad) {
    const l = _buscarLinea(line)
    if (!l) return
    const entrega = _entregaLinea(l)
    const pendiente = Math.max(0, _round2(cantidad))
    const totalLinea = _round2(pendiente + entrega)
    const idx = carrito.value.indexOf(l)
    if (totalLinea <= 0) {
      if (idx !== -1) carrito.value.splice(idx, 1)
    } else {
      l.cantidad = totalLinea
      l.cantidadEntrega = Math.min(entrega, totalLinea)
    }
    persistirCarrito()
  }

  function setCantidadEntrega(line, cantidad) {
    const l = _buscarLinea(line)
    if (!l) return
    const totalLinea = Number(l.cantidad) || 0
    const entregada = Math.max(0, _round2(cantidad))
    if (entregada > totalLinea) {
      // Ya estaba todo entregado y se suma cantidad: crece el pedido y lo
      // entregado juntos, sin dejar un pendiente artificial.
      l.cantidad = entregada
      l.cantidadEntrega = entregada
    } else {
      // Dentro del total pedido, mueve unidades entre prometido y entregado.
      l.cantidadEntrega = Math.min(totalLinea, entregada)
    }
    persistirCarrito()
  }

  function moverLineaEntrega(line, entregar) {
    const l = _buscarLinea(line)
    if (!l) return
    l.cantidadEntrega = entregar ? (Number(l.cantidad) || 0) : 0
    persistirCarrito()
  }

  function entregarTodo() {
    for (const l of carrito.value) l.cantidadEntrega = Number(l.cantidad) || 0
    persistirCarrito()
  }

  function volverTodoPedido() {
    for (const l of carrito.value) l.cantidadEntrega = 0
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
      cantidad_entregada: _entregaLinea(l),
      unidad_pedido: l.unidad,
      precio_unitario: Number(l.precio_unitario) || 0,
    }))
  }

  function _medioDeVenta(condicion, cobros) {
    if (String(condicion || '').toUpperCase() === 'CUENTA_CORRIENTE') return 'cta_corriente'
    const medios = [...new Set((cobros || []).map(c => c.medio_pago).filter(Boolean))]
    if (medios.length === 1) return medios[0]
    if (medios.length > 1) return 'mixto'
    return 'efectivo'
  }

  function _ticketProvisional(payload, pagaCon) {
    const base = negocio.value || {}
    const subtotal = subtotalEntrega.value
    const descuento = descuentoBultoEntrega.value
    const total = totalEntrega.value
    const ticket = {
      negocio_nombre: base.negocio_nombre || NEGOCIO_POR_DEFECTO,
      negocio_direccion: base.negocio_direccion || '',
      negocio_telefono: base.negocio_telefono || '',
      ticket_aliases: base.ticket_aliases || [],
      ticket_titulares: base.ticket_titulares || [],
      ticket_telefonos: base.ticket_telefonos || [],
      fecha: new Date().toISOString(),
      venta_numero: payload.numero_local || codigoOffline(),
      pedido_numero: '',
      cliente_nombre: cliente.value?.nombre || 'Consumidor Final',
      cliente_codigo: cliente.value?.codigo_cliente || '',
      items: entregaLineas.value.map(l => ({
        nombre: l.nombre,
        cantidad: Number(l.cantidad) || 0,
        unidad: l.unidad,
        unidades_por_bulto: l.unidad === 'bulto' ? l.unidades_por_bulto : null,
        precio_unitario: Number(l.precio_unitario) || 0,
        subtotal: _round2((Number(l.cantidad) || 0) * (Number(l.precio_unitario) || 0)),
      })).concat(bonificaciones.value.filter(b => b.cantidad_entregada > 0).map(b => ({
        nombre: b.nombre,
        cantidad: b.cantidad_entregada,
        unidad: b.unidad,
        unidades_por_bulto: null,
        precio_unitario: 0,
        subtotal: 0,
        bonificacion: true,
      }))),
      subtotal,
      descuento,
      descuento_detalle: calculoBultoEntrega.value.detalle,
      total,
      medio_pago: _medioDeVenta(payload.condicion_pago, payload.cobros),
      offline: true,
    }
    if (pagaCon != null && Number(pagaCon) > total) ticket.paga_con = Number(pagaCon)
    return ticket
  }

  function _armarOpVenta(payload, { pagaCon = null, fechaVisita = null } = {}) {
    const numeroLocal = codigoOffline()
    const totalPedido = total.value
    const soloPedido = !entregaLineas.value.length
    // Hora real de la visita en el teléfono: la usa la visita COMPRO al sincronizar.
    const fecha = fechaVisita || new Date().toISOString()
    const payloadFinal = soloPedido
      ? {
          ...payload,
          numero_local: numeroLocal,
          offline_sync: true,
          forzar_stock: true,
          condicion_pago: 'CONTRA_ENTREGA',
          cobros: null,
          descuento_bulto: 0,
          descuento_detalle: [],
          fecha_visita: fecha,
        }
      : {
          ...payload,
          numero_local: numeroLocal,
          offline_sync: true,
          forzar_stock: true,
          fecha_visita: fecha,
        }
    const ticket = soloPedido
      ? null
      : _ticketProvisional({ ...payloadFinal, numero_local: numeroLocal }, pagaCon)
    const op = {
      id: `op-${nuevaKey()}`,
      tipo: 'venta',
      numero_local: numeroLocal,
      payload: payloadFinal,
      ticket,
      cliente_nombre: cliente.value?.nombre || '',
      total: soloPedido ? totalPedido : ticket.total,
      total_pedido: totalPedido,
      solo_pedido: soloPedido,
      paga_con: soloPedido ? null : pagaCon,
      estado: 'pendiente',
      error: '',
      creado: fecha,
      venta_id: null,
      pedido_id: null,
      numero_real: null,
      pedido_numero: null,
      ticket_real: null,
      warnings: [],
    }
    return op
  }

  // Baja del catálogo guardado lo que se entrega, para que la próxima venta
  // sin señal muestre lo que de verdad queda.
  async function _descontarStockLocal(items) {
    const salen = new Map()
    for (const it of items) {
      const factor = it.unidad === 'bulto' ? Number(it.unidades_por_bulto) || 1 : 1
      const u = (Number(it.cantidad) || 0) * factor
      salen.set(it.producto_id, (salen.get(it.producto_id) || 0) + u)
    }
    const bajar = (p) => {
      if (p.controla_stock !== false && p.disponible != null && salen.has(p.id)) {
        p.disponible = _round2(Number(p.disponible) - salen.get(p.id))
      }
    }
    catalogo.value.forEach(bajar)
    const claves = new Set([
      'default', ...(offlineMeta.value?.listas || []), ...(offlineMeta.value?.listas_disponibles || []),
    ].map(String))
    for (const clave of claves) {
      const cache = await offlineGet(`catalogo:${clave}`)
      if (!cache?.rows) continue
      cache.rows.forEach(bajar)
      await offlineSet(`catalogo:${clave}`, cache)
    }
  }

  function _encolarVenta(payload, opciones = {}) {
    const op = _armarOpVenta(payload, opciones)
    const { ticket, solo_pedido: soloPedido, numero_local: numeroLocal, total_pedido: totalPedido } = op
    const esParcial = hayPendiente.value
    const regalos = bonificaciones.value.map(b => ({
      producto_id: b.producto_id,
      cantidad: b.cantidad_entregada,
      unidad: b.unidad,
      unidades_por_bulto: carrito.value.find(l => l.producto_id === b.producto_id)?.unidades_por_bulto,
    }))
    _descontarStockLocal([...entregaLineas.value, ...regalos]).catch(() => { /* solo informativo */ })
    cola.value.push(op)
    _guardarCola()
    if (soloPedido) {
      return {
        offline: true,
        solo_pedido: true,
        venta: null,
        pedido: {
          id: null,
          numero: '',
          estado: 'CONFIRMADO',
          total_pedido: totalPedido,
          total_entregado: 0,
        },
        ticket: null,
        warnings: [],
      }
    }
    return {
      offline: true,
      solo_pedido: false,
      venta: { id: null, numero: numeroLocal, total: ticket.total },
      pedido: {
        id: null,
        numero: '',
        estado: esParcial ? 'REPROGRAMADO' : 'ENTREGADO',
        total_pedido: totalPedido,
        total_entregado: ticket.total,
      },
      ticket,
      warnings: [],
    }
  }

  async function confirmarVenta({ condicion_pago, cobros, lat = null, lng = null, forzar_stock = false, pagaCon = null } = {}) {
    if (!cliente.value) throw new Error('Elegí un cliente primero')
    if (!carrito.value.length) throw new Error('El carrito está vacío')
    if (!ruta.value) throw new Error('Iniciá una ruta primero')
    const soloPedido = !entregaLineas.value.length
    if (!soloPedido && !(totalEntrega.value > 0)) throw new Error('El total a entregar es inválido')
    if (!idempotencyKey.value) idempotencyKey.value = nuevaKey()
    const fechaVisita = new Date().toISOString()

    const payload = {
      cliente_id: cliente.value.id,
      items: armarItems(),
      condicion_pago: soloPedido ? 'CONTRA_ENTREGA' : condicion_pago,
      cobros: soloPedido ? null : (cobros && cobros.length ? cobros : null),
      lat,
      lng,
      idempotency_key: idempotencyKey.value,
      forzar_stock,
      reparto_id: ruta.value.reparto_id,
      descuento_bulto: descuentoBultoEntrega.value,
      descuento_detalle: calculoBultoEntrega.value.detalle,
      descuento_pedido: descuentoBulto.value,
      descuento_pedido_detalle: calculoBulto.value.detalle,
      bonificaciones: bonificaciones.value,
    }

    const cerrarVenta = (resultado) => {
      marcarVisita(payload.cliente_id, fechaVisita)
      idempotencyKey.value = ''
      carrito.value = []
      persistirCarrito()
      resultadoVenta.value = resultado
      return resultado
    }

    if (!online.value || esClienteLocal.value) {
      const guardada = cerrarVenta(_encolarVenta(payload, { pagaCon, fechaVisita }))
      if (online.value) sincronizarCola()
      return guardada
    }

    guardarJSON(CLAVE_INTENTO, _armarOpVenta(payload, { pagaCon, fechaVisita }))
    try {
      const resultado = await api.post('/api/autoventa', payload)
      borrarJSON(CLAVE_INTENTO)
      if (resultado.caja && ruta.value) {
        ruta.value = { ...ruta.value, reparto_id: resultado.caja.reparto_id, caja: resultado.caja }
        offlineSet('ruta', { ...ruta.value })
      }
      const base = {
        negocio_nombre: resultado.ticket?.negocio_nombre,
        negocio_direccion: resultado.ticket?.negocio_direccion,
        negocio_telefono: resultado.ticket?.negocio_telefono,
        ticket_aliases: resultado.ticket?.ticket_aliases,
        ticket_titulares: resultado.ticket?.ticket_titulares,
        ticket_telefonos: resultado.ticket?.ticket_telefonos,
      }
      if (base.negocio_nombre) {
        negocio.value = base
        guardarJSON(CLAVE_NEGOCIO, base)
        offlineSet('negocio', base)
      }
      return cerrarVenta(resultado)
    } catch (e) {
      if (esFallaTemporal(e)) {
        _marcarSinRed()
        const guardada = cerrarVenta(_encolarVenta(payload, { pagaCon, fechaVisita }))
        borrarJSON(CLAVE_INTENTO)
        return guardada
      }
      // El servidor la rechazó: no quedó nada registrado.
      borrarJSON(CLAVE_INTENTO)
      // La rindieron desde la oficina: hay que abrir otra para seguir.
      if (/ruta/i.test(e?.message || '')) await cargarRuta()
      // Cambió un precio o venció una oferta con el carrito armado: se traen
      // los valores nuevos para que el total vuelva a coincidir.
      if (/cobros suman|precio cargado/.test(e?.message || '')) await repreciar()
      throw e
    }
  }

  // ── Visita sin compra (Autoventa) ──────────────────────────────────────
  // Se registra en /api/pedidos/visitas con la hora real de la visita y una
  // clave de idempotencia. Offline se encola y se sincroniza al volver.
  function _encolarVisita(payload) {
    marcarVisita(payload.cliente_id, payload.fecha)
    const op = {
      id: `op-${nuevaKey()}`,
      tipo: 'visita',
      payload,
      cliente_nombre: cliente.value?.nombre || '',
      motivo_no_compra: payload.motivo_no_compra || '',
      estado: 'pendiente',
      error: '',
      creado: payload.fecha || new Date().toISOString(),
    }
    cola.value.push(op)
    _guardarCola()
    return { offline: true, visita: null, pendiente: true }
  }

  async function registrarVisitaNoCompra({ motivo, detalle = '', lat = null, lng = null } = {}) {
    if (!ruta.value) throw new Error('Iniciá una ruta primero')
    if (!cliente.value) throw new Error('Elegí un cliente primero')
    const motivoLimpio = String(motivo || '').trim()
    if (!motivoLimpio) throw new Error('Elegí un motivo')
    const payload = {
      cliente_id: cliente.value.id,
      // Cerrado o ausente no es lo mismo que "no quiso comprar".
      resultado: { cerrado: 'CERRADO', ausente: 'AUSENTE' }[motivoLimpio] || 'NO_COMPRO',
      motivo_no_compra: [motivoLimpio, String(detalle || '').trim()].filter(Boolean).join(': '),
      lat,
      lng,
      fecha: new Date().toISOString(),
      idempotency_key: nuevaKey(),
      reparto_id: ruta.value.reparto_id,
    }
    if (!online.value || esClienteLocal.value) {
      const guardada = _encolarVisita(payload)
      if (online.value) sincronizarCola()
      return guardada
    }
    try {
      const data = _obj(await api.post('/api/pedidos/visitas', payload))
      marcarVisita(payload.cliente_id, payload.fecha)
      return { offline: false, visita: data, pendiente: false }
    } catch (e) {
      if (esFallaTemporal(e)) {
        _marcarSinRed()
        return _encolarVisita(payload)
      }
      throw e
    }
  }

  // ── Cobro de saldo pendiente (cuenta corriente) en la ruta ─────────────
  // Online: baja la deuda en el servidor y suma el cobro a la caja de la ruta.
  async function cobrarSaldo({ monto, medio_pago = 'efectivo', clienteId = null, saldoActual = null }) {
    const objetivoId = clienteId ?? cliente.value?.id
    if (objetivoId == null) throw new Error('Elegí un cliente primero')
    if (!ruta.value) throw new Error('Iniciá una ruta primero')
    if (!online.value) throw new Error('Necesitás conexión para cobrar un saldo pendiente.')
    const esSeleccionado = cliente.value && String(cliente.value.id) === String(objetivoId)
    const saldoBase = saldoActual != null
      ? saldoActual
      : (esSeleccionado ? cliente.value?.saldo_cta_corriente : null)
    if (saldoBase == null) throw new Error('No se encontró el saldo del cliente')
    const montoNum = _round2(monto)
    if (!(montoNum > 0)) throw new Error('Ingresá un monto válido')
    const saldo = _round2(saldoBase || 0)
    if (montoNum > saldo + 0.005) throw new Error('El monto no puede superar el saldo pendiente')

    // Si se corta sin respuesta, el mismo cobro se repite con la misma clave:
    // el servidor lo reconoce y no descuenta dos veces.
    const firma = `${objetivoId}|${montoNum}|${medio_pago}|${ruta.value.reparto_id}`
    const previo = leerJSON(CLAVE_COBRO, null)
    const clave = previo?.firma === firma ? previo.clave : nuevaKey()
    guardarJSON(CLAVE_COBRO, { firma, clave })

    let data
    try {
      data = _obj(await api.post('/api/autoventa/cobro-saldo', {
        cliente_id: objetivoId,
        monto: montoNum,
        medio_pago,
        idempotency_key: clave,
        reparto_id: ruta.value.reparto_id,
      }))
    } catch (e) {
      if (esFallaTemporal(e)) {
        _marcarSinRed()
        throw new Error('Se cortó la conexión y no sabemos si el cobro entró. Cuando vuelva, tocá Cobrar otra vez con el mismo monto y medio: no se cobra dos veces.')
      }
      borrarJSON(CLAVE_COBRO)
      throw e
    }
    borrarJSON(CLAVE_COBRO)

    const nuevoSaldo = Number(
      data?.cobro?.saldo_nuevo ?? data?.cliente?.saldo_cta_corriente ?? (saldo - montoNum)
    )
    if (esSeleccionado) {
      cliente.value = { ...cliente.value, saldo_cta_corriente: nuevoSaldo }
    }
    if (data?.caja) {
      ruta.value = { ...ruta.value, caja: data.caja }
      await offlineSet('ruta', ruta.value)
    }
    try {
      const cache = await offlineGet('clientes')
      if (Array.isArray(cache) && cache.length) {
        const idx = cache.findIndex(c => String(c.id) === String(objetivoId))
        if (idx !== -1) {
          cache[idx] = { ...cache[idx], saldo_cta_corriente: nuevoSaldo }
          await offlineSet('clientes', cache)
        }
      }
    } catch { /* el cache offline es opcional */ }
    return data
  }

  // ── Preparar modo offline ──────────────────────────────────────────────
  async function _fetchAllClientes() {
    const out = []
    let page = 1
    while (true) {
      const resp = await api.getFull('/api/clientes', { order_by: 'codigo', page, page_size: 1000 })
      const filas = Array.isArray(resp?.data) ? resp.data : []
      out.push(...filas)
      const total = Number(resp?.total) || out.length
      if (!filas.length || out.length >= total) break
      page++
    }
    return out
  }

  async function _fetchAllCatalogo(clienteId) {
    const out = []
    let page = 1
    while (true) {
      const resp = await api.getFull('/api/pedidos/catalogo', {
        cliente_id: clienteId,
        page,
        page_size: 200,
        orden: 'nombre_asc',
      })
      const filas = Array.isArray(resp?.data) ? resp.data : []
      out.push(...filas)
      const total = Number(resp?.total) || out.length
      if (!filas.length || out.length >= total) break
      page++
    }
    return out
  }

  async function prepararOffline() {
    if (preparandoOffline.value) return
    preparandoOffline.value = true
    offlineProgress.value = 'Conectando…'
    try {
      if (!online.value) throw new Error('Necesitás conexión para preparar el modo offline.')
      const [clientes, zonas, cats, neg, listasData] = await Promise.all([
        _fetchAllClientes(),
        api.get('/api/zonas', { solo_activas: true }).catch(() => []),
        api.get('/api/categorias').catch(() => []),
        api.get('/api/autoventa/ticket-config').catch(() => null),
        api.get('/api/listas-precios').catch(() => []),
      ])
      await offlineSet('clientes', clientes)
      await offlineSet('zonas', Array.isArray(zonas) ? zonas : [])
      await offlineSet('categorias', Array.isArray(cats) ? cats : [])
      if (Array.isArray(listasData)) {
        listas.value = listasData
        await offlineSet('listas', listasData)
      }
      if (neg) {
        negocio.value = neg
        guardarJSON(CLAVE_NEGOCIO, neg)
        await offlineSet('negocio', neg)
      }

      const listaDefault = (listasData || []).find(l => l.es_default) || null
      const listasPorClave = new Map()
      for (const c of clientes) {
        const key = c.lista_precio_id == null ? 'default' : String(c.lista_precio_id)
        if (!listasPorClave.has(key)) listasPorClave.set(key, c)
      }
      const listasOk = []
      const disponibles = new Set()
      for (const [key, c] of listasPorClave) {
        offlineProgress.value = `Catálogo ${c.lista_precio_nombre || key}…`
        const filas = await _fetchAllCatalogo(c.id)
        const cache = { rows: filas, updatedAt: Date.now(), cliente_id: c.id }
        await offlineSet(`catalogo:${key}`, cache)
        listasOk.push(key)
        if (key === 'default') {
          if (listaDefault) {
            disponibles.add(listaDefault.id)
            await offlineSet(`catalogo:${listaDefault.id}`, cache)
          }
        } else {
          disponibles.add(Number(key))
          if (listaDefault && Number(key) === listaDefault.id) {
            await offlineSet('catalogo:default', cache)
          }
        }
      }
      if (listaDefault) disponibles.add(listaDefault.id)
      if (ruta.value) await offlineSet('ruta', ruta.value)
      const meta = {
        preparedAt: Date.now(),
        clientes: clientes.length,
        listas: listasOk,
        listas_disponibles: [...disponibles],
      }
      await offlineSet('meta', meta)
      offlineMeta.value = meta
      toast.success(`Modo offline listo: ${clientes.length} cliente(s) y ${listasOk.length} catálogo(s)`)
    } catch (e) {
      if (esErrorDeRed(e)) _marcarSinRed()
      toast.error(e?.message || 'No se pudo preparar el modo offline')
      throw e
    } finally {
      preparandoOffline.value = false
      offlineProgress.value = ''
    }
  }

  // ── Sincronización ─────────────────────────────────────────────────────
  function _resolverClienteId(id) {
    if (!String(id || '').startsWith('local-')) return id
    return mapaClientes.value[id] || null
  }

  async function _sincronizarCliente(op) {
    const clienteCreado = await api.post('/api/clientes', op.payload)
    mapaClientes.value[op.local_id] = clienteCreado.id
    _guardarMapa()
    cola.value = cola.value.filter(o => o.id !== op.id)
    _guardarCola()
    const cache = (await offlineGet('clientes')) || []
    if (!cache.some(c => c.id === clienteCreado.id)) {
      await offlineSet('clientes', [...cache, clienteCreado])
    }
    return clienteCreado
  }

  async function _sincronizarVenta(op) {
    const clienteId = _resolverClienteId(op.payload.cliente_id)
    if (clienteId == null) {
      throw new Error('El cliente offline todavía no se creó en el servidor')
    }
    const payload = {
      ...op.payload,
      cliente_id: clienteId,
      offline_sync: true,
      forzar_stock: true,
    }
    const resultado = await api.post('/api/autoventa', payload)
    const soloPedido = Boolean(resultado.solo_pedido) || !resultado.venta
    op.venta_id = resultado.venta?.id || null
    op.pedido_id = resultado.pedido?.id || null
    op.pedido_numero = resultado.pedido?.numero || null
    op.numero_real = resultado.venta?.numero || resultado.pedido?.numero || null
    op.ticket_real = resultado.ticket || null
    op.warnings = resultado.warnings || []
    if (op.warnings.length) {
      const etiqueta = soloPedido ? `Pedido ${op.numero_local}` : `Venta ${op.numero_local}`
      toast.warning(`${etiqueta}: quedó con ${op.warnings.length} faltante(s) de stock`)
    }
    sincronizadas.value = [
      {
        numero_local: op.numero_local,
        venta_id: op.venta_id,
        venta_numero: resultado.venta?.numero || null,
        pedido_id: op.pedido_id,
        pedido_numero: op.pedido_numero,
        solo_pedido: soloPedido,
        total: op.ticket?.total ?? op.total ?? resultado.pedido?.total_pedido ?? 0,
        fecha: new Date().toISOString(),
        ticket: op.ticket_real,
      },
      ...sincronizadas.value,
    ].slice(0, 30)
    guardarJSON(CLAVE_SINCRONIZADAS, sincronizadas.value)
    cola.value = cola.value.filter(o => o.id !== op.id)
    _guardarCola()
    return resultado
  }

  async function _sincronizarVisita(op) {
    const clienteId = _resolverClienteId(op.payload.cliente_id)
    if (clienteId == null) {
      throw new Error('El cliente offline todavía no se creó en el servidor')
    }
    const payload = {
      ...op.payload,
      cliente_id: clienteId,
    }
    const data = _obj(await api.post('/api/pedidos/visitas', payload))
    sincronizadas.value = [
      {
        tipo: 'visita',
        numero_local: '',
        cliente_nombre: op.cliente_nombre || '',
        motivo_no_compra: op.motivo_no_compra || '',
        visita_id: data?.id || null,
        resultado: data?.resultado || 'NO_COMPRO',
        fecha: op.creado || new Date().toISOString(),
      },
      ...sincronizadas.value,
    ].slice(0, 30)
    guardarJSON(CLAVE_SINCRONIZADAS, sincronizadas.value)
    cola.value = cola.value.filter(o => o.id !== op.id)
    _guardarCola()
    return data
  }

  async function sincronizarCola() {
    if (sincronizando.value || !online.value || !cola.value.length) return { subidas: 0, errores: 0 }
    sincronizando.value = true
    let subidas = 0
    let errores = 0
    try {
      // Se busca de nuevo en cada vuelta: puede entrar otra venta mientras sube.
      const vistas = new Set()
      while (true) {
        const op = cola.value.find(o => o.estado !== 'error' && !vistas.has(o.id))
        if (!op) break
        vistas.add(op.id)
        try {
          if (op.tipo === 'cliente') {
            await _sincronizarCliente(op)
            subidas++
          } else if (op.tipo === 'venta') {
            await _sincronizarVenta(op)
            subidas++
          } else if (op.tipo === 'visita') {
            await _sincronizarVisita(op)
            subidas++
          }
        } catch (e) {
          if (esFallaTemporal(e)) {
            _marcarSinRed()
            break
          }
          // Venció la sesión: queda pendiente y sube al volver a entrar.
          if (e?.status === 401) break
          if (op.tipo === 'cliente' && (e.status === 409 || e.status === 400) && op.payload.numero_documento) {
            // El cliente ya existía (por documento): reusarlo.
            try {
              const resp = await api.getFull('/api/clientes', {
                search: op.payload.numero_documento,
                page: 1,
                page_size: 10,
              })
              const existente = (resp?.data || []).find(
                c => String(c.numero_documento) === String(op.payload.numero_documento)
              )
              if (existente) {
                mapaClientes.value[op.local_id] = existente.id
                _guardarMapa()
                cola.value = cola.value.filter(o => o.id !== op.id)
                _guardarCola()
                subidas++
                continue
              }
            } catch { /* noop */ }
          }
          op.estado = 'error'
          op.error = e?.message || 'Error al sincronizar'
          _guardarCola()
          errores++
        }
      }
      if (subidas > 0) {
        try { await cargarRuta() } catch { /* noop */ }
        toast.success(`${subidas} operación(es) offline sincronizada(s)`)
      }
      if (errores > 0) {
        toast.warning(`${errores} operación(es) quedaron para revisar`)
      }
    } finally {
      sincronizando.value = false
    }
    return { subidas, errores }
  }

  // ── Otros ──────────────────────────────────────────────────────────────
  function cancelarIntento() {
    idempotencyKey.value = ''
  }

  function limpiarResultado() {
    resultadoVenta.value = null
  }

  async function ticketDe(ventaId) {
    return _obj(await api.get(`/api/autoventa/${ventaId}/ticket`))
  }

  async function reintentarCola() {
    cola.value.forEach(o => {
      if (o.estado === 'error') {
        o.estado = 'pendiente'
        o.error = ''
      }
    })
    _guardarCola()
    return sincronizarCola()
  }

  return {
    ruta, cargandoRuta,
    cliente, catalogo, catalogoTotal, catalogoPagina, catalogoHayMas,
    cargandoCatalogo, cargandoMasCatalogo, categorias, marcas, listas, habituales,
    busqueda, categoriaActiva, seccionInicial, catalogoCompleto, filtros, orden, hayFiltros,
    carrito, itemsCount, subtotal, descuentoBulto, detalleBulto, detalleOfertas, bonificaciones, total,
    entregaLineas, subtotalEntrega, descuentoBultoEntrega, detalleBultoEntrega, totalEntrega,
    hayPendiente,
    esSoloPedido, hayEntregaAhora,
    ventaEnCurso, idempotencyKey, resultadoVenta,
    online, cola, negocio, sincronizadas, offlineMeta, preparandoOffline, offlineProgress,
    cobrosSinSincronizar, sincronizando, pendientesCount, ventasPendientes, visitasPendientes,
    operacionesRutaPendientes, offlineListo, esClienteLocal,
    initOffline, prepararOffline, sincronizarCola, reintentarCola, probarConexion,
    buscarClientes, crearCliente, crearClienteOffline, obtenerZonas, obtenerListas,
    cargarRuta, iniciarRuta, cerrarRuta,
    seleccionarCliente, limpiarCliente,
    cargarCatalogo, cargarMasCatalogo, cargarCategorias, cargarMarcas, repreciar,
    cantidadDe, setCantidad, cambiar, vaciar,
    pendienteLinea, entregaLinea, setCantidadPendiente, setCantidadEntrega,
    moverLineaEntrega, entregarTodo, volverTodoPedido,
    confirmarVenta, cobrarSaldo, cancelarIntento, limpiarResultado,
    registrarVisitaNoCompra,
    ticketDe, persistirCarrito,
  }
})
