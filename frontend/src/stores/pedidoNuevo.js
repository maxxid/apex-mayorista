import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import api, { esErrorDeRed } from '@/services/api'
import { offlineGet, offlineSet } from '@/services/offlineDb'
import { round2, calcularBulto, calcularOfertas } from '@/utils/promos'

const CLAVE_COLA = 'apex-pedido-nuevo-cola'
const CLAVE_BORRADORES = 'apex-pedido-nuevo-borradores'
const PREFIJO_OFFLINE = 'pdn'

// Helpers de carrito local (offline). Se exportan también para poder testear
// la cuenta sin levantar el navegador.
export function nuevaKey() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID()
  return `pn-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export function codigoOffline() {
  return `OFF-${nuevaKey().slice(0, 5).toUpperCase()}`
}

export function claveListaCliente(cliente) {
  return cliente?.lista_precio_id != null ? String(cliente.lista_precio_id) : 'default'
}

export function lineaDesdeProducto(prod, unidadPedido = 'unidad', cantidad = 1, opciones = {}) {
  if (!prod) return null
  const id = prod.id ?? prod.producto_id
  if (id == null) return null
  const upb = Number(prod.unidades_por_bulto) || 1
  const ventaUnidad = prod.venta_unidad !== false
  const ventaBulto = prod.venta_bulto !== false
  let unidad = unidadPedido === 'bulto' ? 'bulto' : 'unidad'
  let cant = Number(cantidad) || 0
  if (!(cant > 0)) return null
  if (unidad === 'bulto' && !ventaBulto) {
    if (!ventaUnidad) return null
    cant *= upb
    unidad = 'unidad'
  } else if (unidad === 'unidad' && !ventaUnidad) {
    if (!ventaBulto) return null
    cant = cant / upb
    unidad = 'bulto'
  }
  if (unidad === 'bulto' && ventaBulto && prod.grupo_bulto_id) {
    cant *= upb
    unidad = 'unidad'
  }
  const precioLista = unidad === 'bulto' ? Number(prod.precio_bulto) : Number(prod.precio_unidad)
  const precio = opciones.precio_unitario != null
    ? Number(opciones.precio_unitario) || 0
    : (Number(precioLista) || 0)
  const nombre = prod.nombre ?? prod.producto_nombre ?? 'Producto'
  return {
    id: opciones.id ?? `loc-${id}-${unidad}`,
    producto_id: Number(id),
    producto_nombre: nombre,
    nombre,
    unidad,
    unidad_pedido: unidad,
    cantidad: round2(cant),
    precio_unitario: precio,
    precio_unidad: Number(prod.precio_unidad ?? prod.precio_unitario ?? precio) || 0,
    precio_bulto: prod.precio_bulto != null ? Number(prod.precio_bulto) : null,
    precio_bulto_unidad: prod.precio_bulto_unidad != null ? Number(prod.precio_bulto_unidad) : null,
    unidades_por_bulto: upb,
    venta_unidad: ventaUnidad,
    venta_bulto: ventaBulto,
    grupo_bulto_id: ventaBulto ? (prod.grupo_bulto_id ?? null) : null,
    grupo_bulto_nombre: ventaBulto ? (prod.grupo_bulto_nombre ?? null) : null,
    grupo_bulto_unidades: ventaBulto ? (prod.grupo_bulto_unidades ?? null) : null,
    ofertas: Array.isArray(prod.ofertas) ? prod.ofertas : [],
    es_bonificacion: false,
    descuento: 0,
    subtotal: round2(cant * precio),
    oferta_info: null,
  }
}

/**
 * Recalcula un pedido local con las mismas reglas que el servidor
 * (`bulto_service` + `promo_service`): bulto combinado, ofertas, descuentos
 * por línea y bonificaciones. Devuelve el mismo objeto mutado.
 */
export function recalcularPedidoLocal(pedido) {
  if (!pedido) return pedido
  const lineas = (pedido.items || [])
    .filter(i => !i.es_bonificacion)
    .map(i => ({
      ...i,
      producto_id: Number(i.producto_id),
      nombre: i.nombre || i.producto_nombre || 'Producto',
      unidad: i.unidad || i.unidad_pedido || 'unidad',
      cantidad: Number(i.cantidad) || 0,
      precio_unitario: Number(i.precio_unitario) || 0,
      precio_unidad: Number(i.precio_unidad ?? i.precio_unitario) || 0,
      unidades_por_bulto: Number(i.unidades_por_bulto) || 1,
      venta_unidad: i.venta_unidad !== false,
      grupo_bulto_id: i.grupo_bulto_id ?? null,
      grupo_bulto_unidades: i.grupo_bulto_unidades ?? null,
      ofertas: Array.isArray(i.ofertas) ? i.ofertas : [],
    }))
  const bulto = calcularBulto(lineas)
  const ofertas = calcularOfertas(lineas, bulto.descuentos)

  const detallePorProducto = new Map()
  for (const d of ofertas.detalle || []) detallePorProducto.set(String(d.producto_id), d)

  const porProducto = new Map()
  lineas.forEach((linea, idx) => {
    const bruto = round2(linea.cantidad * linea.precio_unitario)
    const neto = round2(bruto - (bulto.descuentos[idx] || 0))
    const key = String(linea.producto_id)
    if (!porProducto.has(key)) porProducto.set(key, [])
    porProducto.get(key).push({ linea, idx, bruto, neto })
  })

  const promoPorLinea = new Map()
  for (const [key, grupo] of porProducto) {
    const detalle = detallePorProducto.get(key)
    if (!detalle) continue
    const totalNeto = grupo.reduce((s, g) => s + g.neto, 0)
    const monto = Number(detalle.monto) || 0
    let restante = monto
    const info = `${detalle.texto} · oferta #${detalle.oferta_id}`
    grupo.forEach((g, i) => {
      const parte = i === grupo.length - 1
        ? round2(restante)
        : round2(totalNeto > 0 ? monto * g.neto / totalNeto : 0)
      restante = round2(restante - parte)
      promoPorLinea.set(g.idx, parte)
      g.linea.oferta_info = info
    })
  }

  lineas.forEach((linea, idx) => {
    linea.descuento = round2((bulto.descuentos[idx] || 0) + (promoPorLinea.get(idx) || 0))
    linea.subtotal = round2(round2(linea.cantidad * linea.precio_unitario) - linea.descuento)
    linea.unidad_pedido = linea.unidad
  })

  const bonus = (ofertas.bonificaciones || []).map((b, i) => {
    const ref = lineas.find(l => l.producto_id === b.producto_id) || {}
    return {
      id: `bon-${b.producto_id}-${b.unidad}-${i}`,
      producto_id: b.producto_id,
      producto_nombre: b.nombre || ref.nombre || 'Producto',
      nombre: b.nombre || ref.nombre || 'Producto',
      unidad: b.unidad,
      unidad_pedido: b.unidad,
      cantidad: b.cantidad,
      precio_unitario: 0,
      precio_unidad: 0,
      precio_bulto: null,
      precio_bulto_unidad: null,
      unidades_por_bulto: ref.unidades_por_bulto || 1,
      venta_unidad: ref.venta_unidad !== false,
      venta_bulto: ref.venta_bulto !== false,
      grupo_bulto_id: null,
      grupo_bulto_nombre: null,
      grupo_bulto_unidades: null,
      ofertas: [],
      es_bonificacion: true,
      descuento: 0,
      subtotal: 0,
      oferta_info: b.info || '',
    }
  })

  pedido.items = [...lineas, ...bonus]
  pedido.subtotal = round2(lineas.reduce((s, l) => s + round2(l.cantidad * l.precio_unitario), 0))
  pedido.descuento = round2(bulto.descuento + ofertas.descuento)
  pedido.total = round2(pedido.subtotal - pedido.descuento)
  pedido.descuento_detalle = [...(bulto.detalle || []), ...(ofertas.detalle || [])]
  return pedido
}

function leerLocal(clave, fallback) {
  try {
    const raw = localStorage.getItem(clave)
    return raw ? JSON.parse(raw) : fallback
  } catch { return fallback }
}

function guardarLocal(clave, valor) {
  try { localStorage.setItem(clave, JSON.stringify(valor)); return true } catch { return false }
}

function _obj(resp) {
  return resp?.data && !Array.isArray(resp.data) ? resp.data : resp
}

let listenersRegistrados = false

export const usePedidoNuevoStore = defineStore('pedidoNuevo', () => {
  const online = ref(typeof navigator !== 'undefined' ? navigator.onLine : true)
  const uid = ref(null)
  const cola = ref([])
  const borradores = ref({})
  const sincronizando = ref(false)
  const preparandoOffline = ref(false)
  const offlineProgress = ref('')
  const offlineMeta = ref(null)

  const pendientesCount = computed(() => cola.value.length)
  const errores = computed(() => cola.value.filter(o => o.estado === 'error'))
  const primerError = computed(() => errores.value[0] || null)

  const _key = (base) => `${base}:${uid.value ?? 'anon'}`
  const _keyClientes = () => `${PREFIJO_OFFLINE}:clientes:${uid.value ?? 'anon'}`
  const _keyOfertas = () => `${PREFIJO_OFFLINE}:ofertas:${uid.value ?? 'anon'}`
  const _keyMeta = () => `${PREFIJO_OFFLINE}:meta:${uid.value ?? 'anon'}`
  const _keyCatalogo = (claveLista) => `${PREFIJO_OFFLINE}:catalogo:${claveLista}`
  const _keyHabitual = (clienteId) => `${PREFIJO_OFFLINE}:habitual:${uid.value ?? 'anon'}:${clienteId}`

  function _avisar() {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('apex-pedido-nuevo-updated'))
    }
  }

  function _guardarCola() {
    guardarLocal(_key(CLAVE_COLA), cola.value)
  }

  function _guardarBorradores() {
    guardarLocal(_key(CLAVE_BORRADORES), borradores.value)
  }

  function cargarLocal() {
    cola.value = leerLocal(_key(CLAVE_COLA), [])
    if (!Array.isArray(cola.value)) cola.value = []
    borradores.value = leerLocal(_key(CLAVE_BORRADORES), {})
    if (!borradores.value || typeof borradores.value !== 'object') borradores.value = {}
  }

  function registrarListeners() {
    if (listenersRegistrados || typeof window === 'undefined') return
    listenersRegistrados = true
    window.addEventListener('online', () => {
      online.value = true
      sincronizarCola()
    })
    window.addEventListener('offline', () => { online.value = false })
  }

  function marcarSinRed() {
    online.value = false
  }

  function init(nuevoUid) {
    if (nuevoUid == null) return
    const id = String(nuevoUid)
    if (uid.value !== id) {
      uid.value = id
      cargarLocal()
      cargarMetaOffline()
    }
    registrarListeners()
    if (online.value && cola.value.some(o => o.estado !== 'error')) sincronizarCola()
  }

  // ── Cachés offline ──────────────────────────────────────────────────────
  async function cachearClientes(clientes) {
    await offlineSet(_keyClientes(), { rows: clientes || [], updatedAt: Date.now() })
  }

  async function leerClientesCache() {
    const cache = await offlineGet(_keyClientes())
    return Array.isArray(cache?.rows) ? cache.rows : []
  }

  async function cachearCatalogo(claveLista, rows) {
    await offlineSet(_keyCatalogo(claveLista), { rows: rows || [], updatedAt: Date.now() })
  }

  async function leerCatalogoCache(claveLista) {
    let cache = await offlineGet(_keyCatalogo(claveLista))
    if (!cache?.rows?.length && claveLista !== 'default') {
      cache = await offlineGet(_keyCatalogo('default'))
    }
    return cache || null
  }

  async function cachearHabitual(clienteId, rows) {
    await offlineSet(_keyHabitual(clienteId), { rows: rows || [], updatedAt: Date.now() })
  }

  async function leerHabitualCache(clienteId) {
    const cache = await offlineGet(_keyHabitual(clienteId))
    return Array.isArray(cache?.rows) ? cache.rows : []
  }

  async function cachearOfertas(rows) {
    await offlineSet(_keyOfertas(), { rows: rows || [], updatedAt: Date.now() })
  }

  async function leerOfertasCache() {
    const cache = await offlineGet(_keyOfertas())
    return Array.isArray(cache?.rows) ? cache.rows : []
  }

  async function cargarMetaOffline() {
    const meta = await offlineGet(_keyMeta())
    offlineMeta.value = meta || null
  }

  async function _fetchAllClientes() {
    const out = []
    let page = 1
    while (page <= 20) {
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
    while (page <= 50) {
      const params = { page, page_size: 200, orden: 'nombre_asc' }
      if (clienteId != null) params.cliente_id = clienteId
      const resp = await api.getFull('/api/pedidos/catalogo', params)
      const filas = Array.isArray(resp?.data) ? resp.data : []
      out.push(...filas)
      const total = Number(resp?.total) || out.length
      if (!filas.length || out.length >= total) break
      page++
    }
    return out
  }

  async function prepararOffline() {
    if (preparandoOffline.value) return null
    if (!online.value) throw new Error('Necesitás conexión para preparar el modo offline.')
    preparandoOffline.value = true
    offlineProgress.value = 'Descargando cartera…'
    try {
      const clientes = await _fetchAllClientes()
      await cachearClientes(clientes)
      offlineProgress.value = 'Descargando ofertas…'
      let ofertasData = []
      try { ofertasData = await api.get('/api/ofertas/activas') || [] } catch { ofertasData = [] }
      await cachearOfertas(Array.isArray(ofertasData) ? ofertasData : [])
      const porLista = new Map()
      for (const c of clientes) {
        const clave = claveListaCliente(c)
        if (!porLista.has(clave)) porLista.set(clave, c)
      }
      if (!porLista.size) porLista.set('default', { id: null, lista_precio_nombre: 'General' })
      let listas = 0
      for (const [clave, c] of porLista) {
        offlineProgress.value = `Descargando catálogo ${c.lista_precio_nombre || (clave === 'default' ? 'general' : clave)}…`
        const filas = await _fetchAllCatalogo(c.id)
        await cachearCatalogo(clave, filas)
        listas++
      }
      const meta = { preparedAt: Date.now(), clientes: clientes.length, listas }
      await offlineSet(_keyMeta(), meta)
      offlineMeta.value = meta
      return meta
    } catch (e) {
      if (esErrorDeRed(e)) online.value = false
      throw e
    } finally {
      preparandoOffline.value = false
      offlineProgress.value = ''
    }
  }

  // ── Borradores locales (pedido sin confirmar) ──────────────────────────
  function guardarBorrador(clienteId, data) {
    if (clienteId == null || !data) return
    borradores.value = { ...borradores.value, [String(clienteId)]: data }
    _guardarBorradores()
  }

  function leerBorrador(clienteId) {
    if (clienteId == null) return null
    return borradores.value[String(clienteId)] || null
  }

  function borrarBorrador(clienteId) {
    if (clienteId == null || !(String(clienteId) in borradores.value)) return
    const copia = { ...borradores.value }
    delete copia[String(clienteId)]
    borradores.value = copia
    _guardarBorradores()
  }

  // ── Cola de pedidos/visitas para sincronizar ────────────────────────────
  function encolarPedido(data) {
    const op = {
      id: `op-${nuevaKey()}`,
      tipo: 'pedido',
      idempotency_key: data.idempotency_key,
      numero_local: data.numero_local,
      payload: data.payload,
      cliente_nombre: data.cliente_nombre || '',
      total: Number(data.total) || 0,
      creado: data.creado || new Date().toISOString(),
      estado: 'pendiente',
      error: '',
    }
    cola.value = [...cola.value, op]
    _guardarCola()
    _avisar()
    return op
  }

  function encolarVisita(payload, meta = {}) {
    const op = {
      id: `op-${nuevaKey()}`,
      tipo: 'visita',
      idempotency_key: payload.idempotency_key,
      payload,
      cliente_nombre: meta.cliente_nombre || '',
      motivo_no_compra: payload.motivo_no_compra || '',
      anular_pedido_id: meta.anular_pedido_id || null,
      total: 0,
      creado: payload.fecha || new Date().toISOString(),
      estado: 'pendiente',
      error: '',
    }
    cola.value = [...cola.value, op]
    _guardarCola()
    _avisar()
    return op
  }

  function descartar(opId) {
    cola.value = cola.value.filter(o => o.id !== opId)
    _guardarCola()
    _avisar()
  }

  async function _sincronizarOp(op, avisos) {
    if (op.tipo === 'pedido') {
      const data = _obj(await api.post('/api/pedidos/offline', {
        ...op.payload,
        idempotency_key: op.idempotency_key,
      }))
      if (!data?.pedido?.id) throw new Error('El servidor no devolvió el pedido')
      if (Array.isArray(data.warnings) && data.warnings.length) {
        for (const w of data.warnings) avisos.push(`Pedido ${data.pedido.numero}: ${w}`)
      }
      return data
    }
    if (op.tipo === 'visita') {
      await api.post('/api/pedidos/visitas', {
        ...op.payload,
        idempotency_key: op.idempotency_key,
      })
      if (op.anular_pedido_id) {
        try {
          await api.post(`/api/pedidos/${op.anular_pedido_id}/anular`, { motivo: 'no compró' })
        } catch { /* el borrador pudo haber cambiado de estado */ }
      }
      return true
    }
    throw new Error('Operación offline desconocida')
  }

  async function sincronizarCola({ forzar = false } = {}) {
    if (sincronizando.value || !online.value || !uid.value || !cola.value.length) {
      return { subidas: 0, fallidas: 0, errores: [], avisos: [] }
    }
    sincronizando.value = true
    const erroresSalida = []
    const avisos = []
    let subidas = 0
    const vistas = new Set()
    try {
      while (true) {
        const op = cola.value.find(o => !vistas.has(o.id) && (forzar || o.estado !== 'error'))
        if (!op) break
        vistas.add(op.id)
        try {
          await _sincronizarOp(op, avisos)
          cola.value = cola.value.filter(o => o.id !== op.id)
          subidas++
          _guardarCola()
        } catch (e) {
          if (esErrorDeRed(e)) {
            online.value = false
            break
          }
          if (e?.status === 401) break
          op.estado = 'error'
          op.error = e?.message || 'No se pudo sincronizar'
          _guardarCola()
          erroresSalida.push({ id: op.id, tipo: op.tipo, mensaje: op.error })
        }
      }
    } finally {
      sincronizando.value = false
      if (subidas > 0) _guardarCola()
      _avisar()
    }
    return { subidas, fallidas: erroresSalida.length, errores: erroresSalida, avisos }
  }

  return {
    online,
    uid,
    cola,
    borradores,
    sincronizando,
    preparandoOffline,
    offlineProgress,
    offlineMeta,
    pendientesCount,
    errores,
    primerError,
    init,
    marcarSinRed,
    cachearClientes,
    leerClientesCache,
    cachearCatalogo,
    leerCatalogoCache,
    cachearHabitual,
    leerHabitualCache,
    cachearOfertas,
    leerOfertasCache,
    cargarMetaOffline,
    prepararOffline,
    guardarBorrador,
    leerBorrador,
    borrarBorrador,
    encolarPedido,
    encolarVisita,
    descartar,
    sincronizarCola,
  }
})
