<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { useProductosStore } from '@/stores/productos'
import { formatCurrency as fc, formatDateShort, parseFechaUTC } from '@/composables/useUtils'
import { colorDeCategoria } from '@/services/categorias'
import { esStockBajo, esAgotado } from '@/services/stock'
import api from '@/services/api'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'
import BaseToggle from '@/components/ui/BaseToggle.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseTable from '@/components/ui/BaseTable.vue'
import BaseCombobox from '@/components/ui/BaseCombobox.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ProductoProveedoresManager from '@/components/products/ProductoProveedoresManager.vue'
import ProductoLotesManager from '@/components/products/ProductoLotesManager.vue'
import ProductosEdicionRapida from '@/components/products/ProductosEdicionRapida.vue'

const auth = useAuthStore()
const toast = useToastStore()
const route = useRoute()
const router = useRouter()
const productosStore = useProductosStore()

// "Mostrar borrados": en vez de la grilla normal se lista la de productos con
// `activo = false`, que es la que no aparece en ninguna pantalla del sistema.
// Sirve para recuperar uno, o para ver qué producto estaba reteniendo un
// código de barras que no dejaba cargar uno nuevo.
const mostrarBorrados = ref(false)
const borrados = ref([])
const products = computed(() => (mostrarBorrados.value ? borrados.value : productosStore.productos))
const categories = computed(() => productosStore.categorias)
const ofertas = computed(() => productosStore.ofertas)

const ofertasConEstado = computed(() => {
  const now = new Date()
  return (ofertas.value || []).map(o => {
    const prod = products.value.find(p => p.id === o.producto_id)
    let estado = 'activa'
    if (!o.activo) estado = 'desactivada'
    else if (o.fecha_fin && parseFechaUTC(o.fecha_fin) < now) estado = 'vencida'
    return { ...o, estado, producto_nombre: prod ? prod.nombre : `Producto #${o.producto_id}` }
  })
})

const ofertasFiltradasGestion = computed(() => {
  if (ofertaTab.value === 'activas') return ofertasConEstado.value.filter(o => o.estado === 'activa')
  if (ofertaTab.value === 'vencidas') return ofertasConEstado.value.filter(o => o.estado === 'vencida')
  return ofertasConEstado.value.filter(o => o.estado === 'desactivada')
})

const ofertasDelProducto = computed(() => {
  if (!ofertasProductoTarget.value) return []
  return ofertasConEstado.value.filter(o => o.producto_id === ofertasProductoTarget.value.id)
})

// Color del puntito de la columna Categoría: el que está guardado en la base,
// y si no, el color por defecto del rubro.
function colorDeFila(row) {
  const cat = categories.value.find(c => c.id === row.categoria_id)
  return colorDeCategoria(cat || { nombre: row.categoria })
}

const searchInput = ref('')
const searchQuery = ref('')
const filterCategory = ref(null)
const filterProveedor = ref(null)
const filterMarca = ref(null)
const filterStockBajo = ref(false)
const filterPrecioDefasado = ref(false)
const syncing = ref(false)
const saving = ref(false)
const deleting = ref(false)
const lookingUp = ref(false)
const loading = ref(true)

// Los borrados no viven en el catálogo que usa el POS (ahí sólo entran los
// activos), así que se piden aparte, y sólo cuando se los pide: no hay que
// bajar 600 filas nadie las mira.
watch(mostrarBorrados, async (encendido) => {
  if (!encendido) return
  loading.value = true
  try {
    const data = await api.get('/api/productos?solo_activos=false&page_size=100000')
    borrados.value = Array.isArray(data?.data) ? data.data : []
  } catch {
    borrados.value = []
    toast.error('No se pudieron cargar los productos borrados')
  }
  loading.value = false
})

const showModal = ref(false)
const editingProduct = ref(null)
const activeTab = ref('datos')
const imagenArchivo = ref(null)
const imagenPreviewLocal = ref('')
const imagenInputRef = ref(null)
const imagenRota = ref(false)
// Cambio rápido de imagen desde la miniatura de la lista (sin abrir el modal).
const imagenRapidaInputRef = ref(null)
const imagenRapidaProducto = ref(null)
const subiendoImagenId = ref(null)
// Valores con los que se abrió el modal de edición: sirven para saber si el
// usuario tocó Precio Venta o el precio de lista, y no mandar un precio de
// lista viejo que pise el Precio Venta recién escrito.
const precioOriginal = ref({ venta: null, unidad: null })
const deleteTarget = ref(null)
const formError = ref('')
const highlightedIds = ref(new Set())
const showBarcodeHint = ref(false)

// View modal
const showViewModal = ref(false)
const viewProduct = ref(null)
const loadingView = ref(false)

const filterPendientes = ref(false)
const showOfertaModal = ref(false)
const editingOferta = ref(null)
const showOfertasGestion = ref(false)
const ofertaTab = ref('activas')
const showOfertasProducto = ref(false)
const ofertasProductoTarget = ref(null)
const deleteOfertaTarget = ref(null)
const savingOferta = ref(false)
const deletingOferta = ref(false)
const filterEnOferta = ref(false)
const filterSinStock = ref(false)
const filterSinCodigo = ref(false)
const filterPorVencer = ref(false)
const filterRevisionStock = ref(false)

let searchDebounceTimer = null
function onSearchInput() {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
  searchDebounceTimer = setTimeout(() => {
    searchQuery.value = searchInput.value
  }, 200)
}

function clearSearch() {
  searchInput.value = ''
  searchQuery.value = ''
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
}

const activeFilterCount = computed(() => {
  let n = 0
  if (filterCategory.value) n++
  if (filterProveedor.value) n++
  if (filterMarca.value) n++
  if (filterStockBajo.value) n++
  if (filterPrecioDefasado.value) n++
  if (filterEnOferta.value) n++
  if (filterSinStock.value) n++
  if (filterSinCodigo.value) n++
  if (filterPendientes.value) n++
  if (filterPorVencer.value) n++
  if (filterRevisionStock.value) n++
  return n
})

const hasSearch = computed(() => searchQuery.value.trim().length > 0)

function clearAllFilters() {
  filterCategory.value = null
  filterProveedor.value = null
  filterMarca.value = null
  filterStockBajo.value = false
  filterPrecioDefasado.value = false
  filterEnOferta.value = false
  filterSinStock.value = false
  filterSinCodigo.value = false
  filterPendientes.value = false
  filterPorVencer.value = false
  filterRevisionStock.value = false
  clearSearch()
}

const countStockBajo = computed(() => {
  try {
    return products.value.filter(p => esStockBajo(p)).length
  } catch { return 0 }
})

const countPrecioDefasado = computed(() => {
  try {
    return products.value.filter(p => p && Number(p.precio_venta) > 0 && Number(p.precio_costo) > 0 && Number(p.precio_venta) <= Number(p.precio_costo)).length
  } catch { return 0 }
})

const countEnOferta = computed(() => {
  try {
    const pids = new Set(ofertasConEstado.value.filter(o => o.estado === 'activa').map(o => o.producto_id))
    return products.value.filter(p => p && pids.has(p.id)).length
  } catch { return 0 }
})

const countSinStock = computed(() => {
  try {
    return products.value.filter(p => p && p.controla_stock !== false && Number(p.stock_actual) === 0).length
  } catch { return 0 }
})

const countSinCodigo = computed(() => {
  try {
    return products.value.filter(p => {
      if (!p) return false
      const cb = p.codigo_barras
      if (!cb || String(cb).trim() === '') return true
      const cbs = String(cb).toLowerCase()
      return cbs.startsWith('gen-') || cbs.startsWith('*manual*')
    }).length
  } catch { return 0 }
})

const countPendientes = computed(() => {
  try {
    return products.value.filter(p => {
      if (!p || !p.codigo_barras) return false
      const cbs = String(p.codigo_barras).toLowerCase()
      return cbs.startsWith('gen-') || cbs.startsWith('*manual*')
    }).length
  } catch { return 0 }
})

const countRevisionStock = computed(() => {
  try {
    return products.value.filter(p => p && p.flag_revision_stock).length
  } catch { return 0 }
})

const vencimientos = ref([])
const diasVencimientoFiltro = ref(30)

const vtoMap = computed(() => {
  const m = {}
  for (const l of vencimientos.value) {
    const pid = l.producto_id
    if (pid == null) continue
    if (!m[pid]) m[pid] = { fecha: null, dias: null, vencido: false, cantidad: 0 }
    const cur = m[pid]
    if (l.vencido) cur.vencido = true
    if (l.dias_para_vencer == null) continue
    if (cur.dias == null || l.dias_para_vencer < cur.dias) {
      cur.dias = l.dias_para_vencer
      cur.fecha = l.fecha_vencimiento
    }
    cur.cantidad += Number(l.cantidad_actual) || 0
  }
  return m
})

const vtoUrgencia = (dias, vencido) => {
  if (vencido || (dias != null && dias <= 0)) return 'danger'
  if (dias != null && dias <= 7) return 'warning'
  if (dias != null && dias <= 15) return 'amber'
  return 'info'
}

const countPorVencer = computed(() => {
  try { return Object.keys(vtoMap.value).length } catch { return 0 }
})

const showCatQuick = ref(false)
const newCatNombre = ref('')
const showProvQuick = ref(false)
const newProvNombre = ref('')
const newProvCelular = ref('')

const defaultOfertaForm = () => ({
  producto_id: null,
  tipo: 'porcentaje',
  valor: 10,
  requiere_cantidad: 2,
  fecha_inicio: null,
  fecha_fin: null,
  max_unidades: null,
  descripcion: ''
})
const ofertaForm = reactive(defaultOfertaForm())

const proveedores = ref([])
const sectores = ref([])
const showSectorQuick = ref(false)
const newSectorNombre = ref('')

const defaultForm = () => ({
  codigo_barras: '',
  codigo_interno: '',
  nombre: '',
  marca: '',
  precio_venta: 0,
  precio_costo: 0,
  precio_unidad: null,
  precio_bulto: null,
  imagen_url: null,
  unidades_por_bulto: 1,
  categoria_id: null,
  sector_id: null,
  stock_actual: 0,
  stock_minimo: 0,
  fecha_vencimiento: null,
  proveedor_id: null,
  observaciones: '',
  tipo_venta: 'unidad',
  controla_stock: true,
  venta_unidad: true,
  venta_bulto: true,
  grupo_etiqueta: '',
  etiqueta_propia: false,
})

const form = reactive(defaultForm())
const imagenPreview = computed(() => imagenPreviewLocal.value || form.imagen_url || '')
const margenForm = computed(() => {
  const venta = Number(form.precio_venta) || 0
  const costo = Number(form.precio_costo) || 0
  if (venta <= 0) return null
  const monto = Math.round((venta - costo) * 100) / 100
  return { monto, pct: Math.round(((venta - costo) / venta) * 100) }
})
const precioUnidadBase = computed(() => {
  const u = form.precio_unidad
  if (u === null || u === undefined || u === '') return Number(form.precio_venta) || 0
  return Number(u) || 0
})
const precioBultoUnidad = computed(() => {
  const pb = Number(form.precio_bulto)
  const u = Math.max(1, Number(form.unidades_por_bulto) || 1)
  if (form.precio_bulto === null || form.precio_bulto === '' || !Number.isFinite(pb) || pb <= 0) return null
  return Math.round((pb / u) * 100) / 100
})
const precioBultoSugerido = computed(() => {
  const u = Math.max(1, Number(form.unidades_por_bulto) || 1)
  return Math.round((Number(precioUnidadBase.value) || 0) * u * 100) / 100
})
const tipoVentaResumen = computed(() => {
  if (form.venta_unidad && form.venta_bulto) return 'Ambos'
  if (form.venta_unidad) return 'Solo unitaria'
  return 'Solo por bulto'
})

function setTipoVenta(tipo, activo) {
  if (!activo) {
    const otraActiva = tipo === 'unidad' ? form.venta_bulto : form.venta_unidad
    if (!otraActiva) {
      toast.info('Tiene que quedar activo al menos un tipo de venta')
      return
    }
  }
  if (tipo === 'unidad') form.venta_unidad = !!activo
  else form.venta_bulto = !!activo
}

function precioUnidadFila(row) {
  if (row?.tipo_venta === 'kilo') return row.precio_por_kilo ?? row.precio_venta
  return row?.precio_unidad ?? row?.precio_venta
}

function precioBultoFila(row) {
  const factor = Math.max(1, Number(row?.unidades_por_bulto) || 1)
  const pb = Number(row?.precio_bulto)
  if (row?.precio_bulto != null && Number.isFinite(pb) && pb > 0) return pb
  return (Number(row?.precio_unidad ?? row?.precio_venta) || 0) * factor
}

function limpiarImagenLocal() {
  if (imagenPreviewLocal.value) URL.revokeObjectURL(imagenPreviewLocal.value)
  imagenPreviewLocal.value = ''
  imagenArchivo.value = null
  if (imagenInputRef.value) imagenInputRef.value.value = ''
}

function onImagenSeleccionada(e) {
  const file = e.target.files?.[0]
  if (!file) return
  formError.value = ''
  if (!String(file.type || '').startsWith('image/')) {
    formError.value = 'Elegí un archivo de imagen (JPG, PNG, WebP o GIF)'
    if (imagenInputRef.value) imagenInputRef.value.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    formError.value = 'La imagen no puede superar 5 MB'
    if (imagenInputRef.value) imagenInputRef.value.value = ''
    return
  }
  limpiarImagenLocal()
  imagenArchivo.value = file
  imagenPreviewLocal.value = URL.createObjectURL(file)
  imagenRota.value = false
}

function onUrlImagenInput() {
  if (imagenArchivo.value) limpiarImagenLocal()
  imagenRota.value = false
}

function quitarImagen() {
  limpiarImagenLocal()
  form.imagen_url = null
  imagenRota.value = false
}

function iniciarCambioImagenRapida(row) {
  if (subiendoImagenId.value) return
  imagenRapidaProducto.value = row
  const input = imagenRapidaInputRef.value
  if (!input) return
  input.value = ''
  input.click()
}

async function onImagenRapidaSeleccionada(e) {
  const file = e.target.files?.[0]
  const row = imagenRapidaProducto.value
  if (imagenRapidaInputRef.value) imagenRapidaInputRef.value.value = ''
  if (!file || !row) {
    imagenRapidaProducto.value = null
    return
  }
  if (!String(file.type || '').startsWith('image/')) {
    toast.error('Elegí un archivo de imagen (JPG, PNG, WebP o GIF)')
    imagenRapidaProducto.value = null
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    toast.error('La imagen no puede superar 5 MB')
    imagenRapidaProducto.value = null
    return
  }
  subiendoImagenId.value = row.id
  try {
    const fd = new FormData()
    fd.append('archivo', file)
    const up = await api.postForm(`/api/productos/${row.id}/imagen`, fd)
    const url = up?.imagen_url || up?.data?.imagen_url || null
    if (url) {
      if (mostrarBorrados.value) {
        const idx = borrados.value.findIndex(p => p.id === row.id)
        if (idx !== -1) borrados.value[idx] = { ...borrados.value[idx], imagen_url: url }
      } else {
        productosStore.updateProductoLocal({ id: row.id, imagen_url: url })
      }
      if (viewProduct.value?.producto?.id === row.id) {
        viewProduct.value = {
          ...viewProduct.value,
          producto: { ...viewProduct.value.producto, imagen_url: url },
        }
      }
      toast.success(`Imagen de ${row.nombre} actualizada`)
    }
  } catch (err) {
    toast.error('No se pudo subir la imagen: ' + (err?.data?.detail || err?.message || 'error desconocido'))
  } finally {
    subiendoImagenId.value = null
    imagenRapidaProducto.value = null
  }
}

const tableColumns = [
  { key: 'image', label: '', width: 'w-10' },
  { key: 'nombre', label: 'Nombre' },
  { key: 'codigo_barras', label: 'Código' },
  { key: 'marca', label: 'Marca', width: 'w-28' },
  { key: 'precio_costo', label: 'Costo', align: 'right' },
  { key: 'precio_venta', label: 'Precio unit.', align: 'right' },
  { key: 'precio_bulto', label: 'Precio por bulto', align: 'right' },
  { key: 'stock_actual', label: 'Stock', align: 'right' },
  { key: 'vencimiento', label: 'Vto.', align: 'center', width: 'w-36' },
  { key: 'categoria', label: 'Categoría' },
  { key: 'acciones', label: '', align: 'right', width: 'w-24' }
]

// Helper to normalize string: lowercase + remove accents (tildes)
const normalizeStr = v => {
  if (v == null) return ''
  const s = String(v).toLowerCase()
  return s === 'null' || s === 'undefined' ? '' : s.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
}

// Marcas del catálogo con cuántos productos tiene cada una. Se agrupan sin
// mirar mayúsculas ni tildes: "Lays" y "lays" son la misma.
const SIN_MARCA = '__sin_marca__'
const claveMarca = p => normalizeStr(p?.marca).trim() || SIN_MARCA
const marcasOpciones = computed(() => {
  const grupos = new Map()
  for (const p of products.value) {
    if (!p) continue
    const value = claveMarca(p)
    const g = grupos.get(value) || { value, label: value === SIN_MARCA ? 'Sin marca' : String(p.marca).trim(), detalle: 0 }
    g.detalle++
    grupos.set(value, g)
  }
  return [...grupos.values()].sort((a, b) =>
    (a.value === SIN_MARCA) - (b.value === SIN_MARCA) || a.label.localeCompare(b.label, 'es'))
})
const marcasNombres = computed(() => marcasOpciones.value.filter(m => m.value !== SIN_MARCA).map(m => m.label))

// --- Edición rápida: la grilla entera editable ---
const edicionRapida = ref(false)
const edicionRef = ref(null)
const avisoPendientes = ref(false)
let responderAviso = null

function aplicarGuardados(filas) {
  for (const fila of filas) productosStore.updateProductoLocal(fila)
}

// Pregunta qué hacer si quedó algo sin guardar. Devuelve true si se puede salir.
function puedeSalirDeEdicion() {
  if (!edicionRapida.value || !edicionRef.value?.pendientes.length) return Promise.resolve(true)
  responderAviso?.(false)
  avisoPendientes.value = true
  return new Promise(resolve => { responderAviso = resolve })
}

async function cerrarAviso(accion) {
  let salir = accion === 'descartar'
  if (accion === 'descartar') edicionRef.value?.descartar()
  if (accion === 'guardar') salir = await edicionRef.value.guardar()
  avisoPendientes.value = false
  responderAviso?.(salir)
  responderAviso = null
}

async function salirDeEdicion() {
  if (await puedeSalirDeEdicion()) edicionRapida.value = false
}

async function alternarBorrados() {
  if (!(await puedeSalirDeEdicion())) return
  edicionRapida.value = false
  mostrarBorrados.value = !mostrarBorrados.value
}

onBeforeRouteLeave(async () => {
  if (!(await puedeSalirDeEdicion())) return false
  edicionRapida.value = false
})

const filteredProducts = computed(() => {
  try {
    let list = Array.isArray(products.value) ? products.value : []

    const safeStr = v => {
      if (v == null) return ''
      const s = String(v).toLowerCase()
      return s === 'null' || s === 'undefined' ? '' : s
    }

    if (filterCategory.value) {
      const catId = Number(filterCategory.value)
      list = list.filter(p => p && Number(p.categoria_id) === catId)
    }
    if (filterProveedor.value) {
      const provId = Number(filterProveedor.value)
      list = list.filter(p => p && Array.isArray(p.proveedor_ids) && p.proveedor_ids.some(id => Number(id) === provId))
    }
    if (filterMarca.value) {
      list = list.filter(p => p && claveMarca(p) === filterMarca.value)
    }
    if (filterStockBajo.value) {
      list = list.filter(p => esStockBajo(p))
    }
    if (filterPrecioDefasado.value) {
      list = list.filter(p => p && Number(p.precio_venta) > 0 && Number(p.precio_costo) > 0 && Number(p.precio_venta) <= Number(p.precio_costo))
    }
    if (filterEnOferta.value) {
      const pids = new Set(ofertasConEstado.value.filter(o => o.estado === 'activa').map(o => o.producto_id))
      list = list.filter(p => p && pids.has(p.id))
    }
    if (filterSinStock.value) {
      list = list.filter(p => p && p.controla_stock !== false && Number(p.stock_actual) === 0)
    }
    if (filterSinCodigo.value) {
      list = list.filter(p => {
        if (!p) return false
        const cb = p.codigo_barras
        return !cb || String(cb).trim() === '' || safeStr(cb).startsWith('gen-') || safeStr(cb).startsWith('*manual*')
      })
    }
    if (filterPendientes.value) {
      list = list.filter(p => {
        if (!p) return false
        const cb = p.codigo_barras
        if (!cb) return false
        const cbs = safeStr(cb)
        return cbs.startsWith('gen-') || cbs.startsWith('*manual*')
      })
    }
    if (filterPorVencer.value) {
      list = list.filter(p => p && vtoMap.value[p.id])
      list = [...list].sort((a, b) => {
        const va = vtoMap.value[a.id]
        const vb = vtoMap.value[b.id]
        if (!va) return 1
        if (!vb) return -1
        const da = va.vencido ? -1 : (va.dias ?? 9999)
        const db = vb.vencido ? -1 : (vb.dias ?? 9999)
        return da - db
      })
    }
    if (filterRevisionStock.value) {
      list = list.filter(p => p && p.flag_revision_stock)
    }
    if (hasSearch.value) {
      const q = normalizeStr(searchQuery.value).trim()
      if (q) {
        list = list.filter(p => {
          if (!p) return false
          return normalizeStr(p.nombre).includes(q)
              || normalizeStr(p.marca).includes(q)
              || normalizeStr(p.codigo_barras).includes(q)
              || normalizeStr(p.codigo_interno).includes(q)
              || normalizeStr(p.categoria_nombre).includes(q)
              || normalizeStr(p.observaciones).includes(q)
        })
      }
    }
    return list
  } catch (err) {
    console.error('[ProductsView] Error en filteredProducts, fallback a lista completa:', err)
    return Array.isArray(products.value) ? products.value : []
  }
})

const tableRows = computed(() => {
  try {
    return filteredProducts.value.map(p => {
      const oferta = ofertas.value.find(o => o && o.producto_id === p.id && o.activo)
      return { ...p, categoria: categoryName(p.categoria_id), _oferta: oferta || null, _vto: vtoMap.value[p.id] || null }
    })
  } catch (err) {
    console.error('[ProductsView] Error en tableRows, fallback a filteredProducts:', err)
    return filteredProducts.value
  }
})

function categoryName(catId) {
  const cat = categories.value.find(c => c.id === catId)
  return cat ? cat.nombre : '\u2014'
}

function fmtVto(vto) {
  if (!vto || !vto.fecha) return '—'
  try {
    const d = new Date(vto.fecha)
    const fecha = d.toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit' })
    if (vto.vencido) return `${fecha} · VTO!!`
    if (vto.dias != null && vto.dias <= 0) return `${fecha} · HOY`
    return `${fecha} · ${Number(vto.cantidad) || 0}u`
  } catch {
    return '—'
  }
}

async function fetchProductsData(checkPendientes = false) {
  loading.value = true
  try {
    const [res, alertas] = await Promise.all([
      productosStore.fetchAll(),
      api.get(`/api/lotes/alertas?dias=${diasVencimientoFiltro.value}`).catch(() => null)
    ])
    if (alertas) {
      vencimientos.value = [...(alertas.por_vencer || []), ...(alertas.vencidos || [])]
    }

    if (checkPendientes && Array.isArray(products.value)) {
      const pendientes = products.value.filter(p =>
        (p.codigo_barras && (p.codigo_barras.startsWith('*MANUAL*') || p.codigo_barras.startsWith('GEN-'))) ||
        (p.fuente === 'manual' && p.stock_actual === 0 && !p.precio_costo)
      )
      if (pendientes.length) {
        highlightedIds.value = new Set(pendientes.map(p => p.id))
        setTimeout(() => { highlightedIds.value = new Set() }, 3000)
      }
    }
  } catch (err) {
    console.error('[ProductsView] fetchProductsData error:', err)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await fetchProductsData(true)
  fetchProveedores()
  fetchSectores()
  abrirDesdeQuery()
  aplicarFiltrosDesdeQuery()
})
watch(() => route.path, async (path) => {
  if (path === '/products') {
    await fetchProductsData()
    abrirDesdeQuery()
    aplicarFiltrosDesdeQuery()
  }
})
watch(() => route.query.editar, abrirDesdeQuery)

// La campana de avisos manda ?stock=bajo: abre Productos con el filtro de
// bajo mínimo puesto, así el aviso lleva al lugar donde se arregla.
function aplicarFiltrosDesdeQuery() {
  filterStockBajo.value = route.query.stock === 'bajo'
}

// El dashboard manda ?editar=<id> cuando desplegás una categoría y tocás un
// producto, para corregir de una qué categoría tiene puesta. Espera a que los
// productos estén cargados: si no, no lo encuentra en la lista y no abre nada.
async function abrirDesdeQuery() {
  const id = Number(route.query.editar)
  if (!id) return
  if (editingProduct.value?.id === id && showModal.value) return
  let p = products.value.find(x => x.id === id)
  if (!p) {
    // La lista puede estar filtrada o paginada: el id puede no estar en memoria.
    p = await api.get(`/api/productos/${id}`).catch(() => null)
  }
  if (!p) {
    toast.error('No se encontró el producto')
    return
  }
  highlightedIds.value = new Set([id])
  openEditModal(p)
}

async function syncProducts() {
  syncing.value = true
  try {
    await productosStore.fetchAll()
    toast.success('Productos sincronizados')
  } catch (err) {
    console.error('[ProductsView] syncProducts error:', err)
    toast.info('Usando datos locales')
  } finally {
    syncing.value = false
  }
}

function openCreateModal(codigoBarras = null) {
  editingProduct.value = null
  activeTab.value = 'datos'
  precioOriginal.value = { venta: null, unidad: null }
  formError.value = ''
  limpiarImagenLocal()
  imagenRota.value = false
  Object.assign(form, defaultForm())
  if (codigoBarras) {
    form.codigo_barras = codigoBarras
  }
  showModal.value = true
}

function openEditModal(product) {
  editingProduct.value = product
  activeTab.value = 'datos'
  formError.value = ''
  showBarcodeHint.value = false
  // El codigo de un producto existente no se toca: `*MANUAL*` y `GEN-` son
  // marcadores que el POS y el cobro movil usan para saber que fue cargado a
  // mano. Antes se regeneraba un GEN-XXXX aqui con el numero de la lista
  // filtrada, que podia chocar con otro producto y dejar el guardado en 500.
  const barcode = product.codigo_barras
  if (!barcode || String(barcode).trim() === '') {
    showBarcodeHint.value = true
    setTimeout(() => { showBarcodeHint.value = false }, 5000)
  }
    Object.assign(form, {
    codigo_barras: barcode,
    codigo_interno: product.codigo_interno || '',
    nombre: product.nombre,
    marca: product.marca,
    precio_venta: product.tipo_venta === 'kilo' ? (product.precio_por_kilo || product.precio_venta) : product.precio_venta,
    precio_costo: product.precio_costo,
    precio_unidad: product.precio_unidad ?? product.precio_venta,
    precio_bulto: product.precio_bulto ?? null,
    imagen_url: product.imagen_url || null,
    unidades_por_bulto: product.unidades_por_bulto || 1,
    categoria_id: product.categoria_id,
    sector_id: product.sector_id || null,
    stock_actual: product.stock_actual,
    stock_minimo: product.stock_minimo || 0,
    fecha_vencimiento: product.fecha_vencimiento ? product.fecha_vencimiento.slice(0, 10) : null,
    proveedor_id: product.proveedor_id || null,
    observaciones: product.observaciones || '',
    tipo_venta: product.tipo_venta || 'unidad',
    controla_stock: product.controla_stock !== false,
    venta_unidad: product.venta_unidad !== false,
    venta_bulto: product.venta_bulto !== false,
    grupo_etiqueta: product.grupo_etiqueta || '',
    etiqueta_propia: !!product.etiqueta_propia,
  })
  precioOriginal.value = { venta: form.precio_venta, unidad: form.precio_unidad }
  limpiarImagenLocal()
  imagenRota.value = false
  showModal.value = true
}

function closeModal() {
  showModal.value = false
  editingProduct.value = null
  activeTab.value = 'datos'
  formError.value = ''
  showBarcodeHint.value = false
  limpiarImagenLocal()
  imagenRota.value = false
}

function openViewModal(product) {
  loadingView.value = true
  viewProduct.value = null
  showViewModal.value = true
  api.get(`/api/productos/${product.id}/info-detallada`)
    .then(resp => {
      if (resp) {
        viewProduct.value = resp
      }
    })
    .catch(e => {
      toast.error('Error al cargar el detalle: ' + (e?.message || ''))
      showViewModal.value = false
    })
    .finally(() => {
      loadingView.value = false
    })
}

function closeViewModal() {
  showViewModal.value = false
  viewProduct.value = null
}

function verCompra(compraId) {
  if (!compraId) return
  closeViewModal()
  router.push({ path: '/compras', query: { detalle: compraId } })
}

const margen = computed(() => {
  if (!viewProduct.value) return 0
  return (viewProduct.value.producto.precio_venta || 0) - (viewProduct.value.producto.precio_costo || 0)
})

const margenPct = computed(() => {
  if (!viewProduct.value || !viewProduct.value.producto.precio_venta) return 0
  const pvp = viewProduct.value.producto.precio_venta
  const costo = viewProduct.value.producto.precio_costo
  if (!pvp) return 0
  return Math.round(((pvp - costo) / pvp) * 100)
})

function formatNumber(val) {
  if (val == null) return '—'
  return Number(val).toLocaleString('es-AR', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

// --- Revisión de stock (bandera por déficit) ---
const revisionTarget = ref(null)
const revisionStockReal = ref('')
const resolvingRevision = ref(false)

function openRevisionModal(product) {
  revisionTarget.value = product
  revisionStockReal.value = product.stock_actual
  resolvingRevision.value = false
}

async function resolverRevision() {
  if (!revisionTarget.value) return
  resolvingRevision.value = true
  try {
    const stockReal = revisionStockReal.value === '' || revisionStockReal.value === null
      ? null
      : parseFloat(String(revisionStockReal.value).replace(',', '.'))
    await api.post(`/api/productos/revision-stock/${revisionTarget.value.id}/resolver`, { stock_real: stockReal })
    toast.success('Revisión resuelta')
    revisionTarget.value = null
    await fetchProductsData(true)
  } catch (e) {
    toast.error(e.data?.detail || e.message || 'Error al resolver revisión')
  } finally {
    resolvingRevision.value = false
  }
}

async function lookupBarcode() {
  const code = form.codigo_barras?.trim()
  if (!code || code.length < 8) return
  lookingUp.value = true
  try {
    const resp = await api.post('/api/productos/lookup', { barcode: code })
    if (resp) {
      form.nombre = resp.nombre || form.nombre
      form.marca = resp.marca || form.marca
      form.precio_costo = resp.precio_referencia || form.precio_costo
      form.categoria_id = categories.value.find(c => c.nombre === resp.categoria)?.id || form.categoria_id
      toast.success(`Encontrado en ${resp.fuente || 'fuente externa'}`)
    } else {
      toast.info('Producto no encontrado en fuentes externas')
    }
  } catch {
    toast.info('Búsqueda sin resultados')
  }
  lookingUp.value = false
}

function formularioImagenUrl(valor) {
  const limpio = typeof valor === 'string' ? valor.trim() : ''
  return limpio || null
}

function mismaCifra(a, b) {
  const vacioA = a === null || a === undefined || a === ''
  const vacioB = b === null || b === undefined || b === ''
  if (vacioA && vacioB) return true
  if (vacioA || vacioB) return false
  return Number(a) === Number(b)
}

async function saveProduct() {
  formError.value = ''
  if (!form.nombre || !form.categoria_id) {
    formError.value = 'Completá los campos obligatorios'
    return
  }
  if (!form.venta_unidad && !form.venta_bulto) {
    formError.value = 'Elegí al menos un tipo de venta: unitaria o por bulto'
    return
  }

  saving.value = true
  try {
    const payload = { ...form }
    payload.codigo_interno = String(form.codigo_interno || '').trim() || null
    const esEdicion = !!editingProduct.value
    // BaseSelect emite string (o '' al elegir "Sin sector"): normalizar a int|null.
    payload.sector_id = form.sector_id === '' ? null : form.sector_id
    payload.controla_stock = form.controla_stock !== false
    payload.venta_unidad = form.venta_unidad !== false
    payload.venta_bulto = form.venta_bulto !== false
    const unidadVacia = payload.precio_unidad === null || payload.precio_unidad === '' || payload.precio_unidad === undefined
    const ventaCambio = esEdicion
      ? !mismaCifra(form.precio_venta, precioOriginal.value.venta)
      : false
    const unidadCambio = esEdicion
      ? !mismaCifra(form.precio_unidad, precioOriginal.value.unidad)
      : false
    // El precio de lista "espejaba" al Precio Venta (eran iguales): si el
    // usuario cambia solo el Precio Venta, el de lista lo acompaña. Si era un
    // precio de lista distinto (override), se respeta lo que escribió.
    const unidadEspejabaVenta = mismaCifra(precioOriginal.value.unidad, precioOriginal.value.venta)
    if (unidadVacia || (esEdicion && ventaCambio && !unidadCambio && unidadEspejabaVenta)) {
      payload.precio_unidad = form.precio_venta
    }
    if (payload.precio_bulto === '' || payload.precio_bulto === undefined) {
      payload.precio_bulto = null
    }
    payload.imagen_url = formularioImagenUrl(payload.imagen_url)
    payload.unidades_por_bulto = Math.max(1, Number(form.unidades_por_bulto) || 1)
    if (form.tipo_venta === 'kilo') {
      payload.precio_por_kilo = form.precio_venta
      payload.precio_venta = null
    }
    let productoId = null
    if (editingProduct.value) {
      const resp = await api.put(`/api/productos/${editingProduct.value.id}`, payload)
      productoId = editingProduct.value.id

      const idx = products.value.findIndex(p => p.id === editingProduct.value.id)
      if (idx !== -1) {
        products.value[idx] = { ...products.value[idx], ...resp }
      }
      toast.success('Producto actualizado')
    } else {
      const resp = await api.post('/api/productos', payload)
      productoId = resp.id
      products.value.push({ id: resp.id, ...payload })
      toast.success('Producto creado')
    }

    const oldProveedorId = editingProduct.value?.proveedor_id || null
    if (productoId && form.proveedor_id !== oldProveedorId) {
      try {
        if (form.proveedor_id) {
          await api.post(`/api/productos/${productoId}/proveedores`, { proveedor_id: form.proveedor_id })
        }
      } catch (e) {
        toast.error('Producto guardado, pero no se pudo asociar el proveedor: ' + (e.message || 'error desconocido'))
      }
    }

    let imagenError = null
    if (productoId && imagenArchivo.value) {
      try {
        const fd = new FormData()
        fd.append('archivo', imagenArchivo.value)
        const up = await api.postForm(`/api/productos/${productoId}/imagen`, fd)
        const url = up?.imagen_url || up?.data?.imagen_url || null
        if (url) {
          form.imagen_url = url
          const idxImg = products.value.findIndex(p => p.id === productoId)
          if (idxImg !== -1) products.value[idxImg] = { ...products.value[idxImg], imagen_url: url }
        }
      } catch (e) {
        imagenError = e?.data?.detail || e?.message || 'error desconocido'
      }
    }

    closeModal()
    productosStore.refreshProductos()
    if (imagenError) toast.error(`Producto guardado, pero no se pudo subir la imagen: ${imagenError}`)
  } catch (e) {
    formError.value = e.message || 'Error al guardar'
  }
  saving.value = false
}

function confirmDelete(product) {
  deleteTarget.value = product
}

async function executeDelete() {
  if (!deleteTarget.value) return

  deleting.value = true
  try {
    try {
      await api.delete(`/api/productos/${deleteTarget.value.id}`)
    } catch { /* local fallback */ }

    products.value = products.value.filter(p => p.id !== deleteTarget.value.id)
    toast.success('Producto eliminado')
    productosStore.refreshProductos()
  } catch {
    toast.error('Error al eliminar')
  }
  deleteTarget.value = null
  deleting.value = false
}

function openCreateOfertaModal(productoId = null) {
  editingOferta.value = null
  Object.assign(ofertaForm, defaultOfertaForm())
  if (productoId) ofertaForm.producto_id = productoId
  showOfertaModal.value = true
}

// Crea una oferta sugerida para un producto con lote próximo a vencer.
// Pre-carga descuento y vigencia según los días al vencimiento, y la cantidad
// máxima con el stock del lote. Muestra el margen resultante para no vender
// a pérdida.
function openOfertaDesdeVencimiento(row) {
  if (!row) return
  const vto = row._vto
  const dias = vto?.vencido ? 0 : (vto?.dias ?? 30)
  let pct = 10
  if (vto?.vencido || dias <= 0) pct = 50
  else if (dias <= 7) pct = 40
  else if (dias <= 14) pct = 25
  else if (dias <= 21) pct = 15
  else pct = 10

  editingOferta.value = null
  Object.assign(ofertaForm, defaultOfertaForm())
  ofertaForm.producto_id = row.id
  ofertaForm.tipo = 'porcentaje'
  ofertaForm.valor = pct
  ofertaForm.requiere_cantidad = 1
  if (vto?.fecha) {
    try {
      const d = new Date(vto.fecha)
      // fecha_fin = vencimiento del lote (fin del día)
      const yyyy = d.getFullYear()
      const mm = String(d.getMonth() + 1).padStart(2, '0')
      const dd = String(d.getDate()).padStart(2, '0')
      ofertaForm.fecha_fin = `${yyyy}-${mm}-${dd}T23:59`
    } catch { /* ignore */ }
  }
  if (vto?.cantidad) ofertaForm.max_unidades = Math.max(1, Math.round(Number(vto.cantidad)))
  showOfertaModal.value = true
  toast.info(`Sugerencia: ${pct}% OFF (ajustá si querés)`)
}

function openEditOfertaModal(oferta) {
  editingOferta.value = oferta
  Object.assign(ofertaForm, {
    producto_id: oferta.producto_id,
    tipo: oferta.tipo,
    valor: oferta.valor,
    requiere_cantidad: oferta.requiere_cantidad,
    fecha_inicio: aFechaLocal(oferta.fecha_inicio),
    fecha_fin: aFechaLocal(oferta.fecha_fin),
    max_unidades: oferta.max_unidades,
    descripcion: oferta.descripcion || ''
  })
  showOfertaModal.value = true
}

function closeOfertaModal() {
  showOfertaModal.value = false
  editingOferta.value = null
}

function abrirOfertasProducto(product) {
  ofertasProductoTarget.value = product
  showOfertasProducto.value = true
}

async function toggleOfertaActiva(oferta) {
  try {
    await api.put(`/api/ofertas/${oferta.id}`, { activo: !oferta.activo })
    toast.success(oferta.activo ? 'Oferta desactivada' : 'Oferta activada')
    productosStore.refreshOfertas()
  } catch (e) {
    toast.error(e.message || 'Error al cambiar estado')
  }
}

async function duplicarOferta(oferta) {
  try {
    const payload = {
      producto_id: oferta.producto_id,
      tipo: oferta.tipo,
      valor: oferta.valor,
      requiere_cantidad: oferta.requiere_cantidad,
      fecha_inicio: null,
      fecha_fin: null,
      max_unidades: oferta.max_unidades,
      descripcion: oferta.descripcion || '',
      activo: false
    }
    const resp = await api.post('/api/ofertas', payload)
    toast.success('Oferta duplicada, queda desactivada hasta que la actives')
    await productosStore.refreshOfertas()
    const nueva = (productosStore.ofertas || []).find(o => o.id === resp.id)
    if (nueva) openEditOfertaModal(nueva)
  } catch (e) {
    toast.error(e.message || 'Error al duplicar')
  }
}

async function saveOferta() {
  if (!ofertaForm.producto_id) {
    toast.error('Seleccioná un producto')
    return
  }
  savingOferta.value = true
  try {
    const payload = {
      ...ofertaForm,
      fecha_inicio: aFechaUTC(ofertaForm.fecha_inicio),
      fecha_fin: aFechaUTC(ofertaForm.fecha_fin),
      max_unidades: ofertaForm.max_unidades || null
    }
    if (editingOferta.value) {
      await api.put(`/api/ofertas/${editingOferta.value.id}`, payload)
      toast.success('Oferta actualizada')
    } else {
      await api.post('/api/ofertas', payload)
      toast.success('Oferta creada')
    }
    closeOfertaModal()
    productosStore.refreshOfertas()
  } catch (e) {
    toast.error(e.message || 'Error al guardar oferta')
  }
  savingOferta.value = false
}

function confirmDeleteOferta(oferta) {
  deleteOfertaTarget.value = oferta
}

async function executeDeleteOferta() {
  if (!deleteOfertaTarget.value) return
  deletingOferta.value = true
  try {
    await api.delete(`/api/ofertas/${deleteOfertaTarget.value.id}`)
    toast.success('Oferta eliminada')
    productosStore.refreshOfertas()
  } catch {
    toast.error('Error al eliminar oferta')
  }
  deleteOfertaTarget.value = null
  deletingOferta.value = false
}

// El servidor guarda las fechas en UTC y el campo del formulario trabaja en la
// hora del dispositivo.
function aFechaLocal(iso) {
  if (!iso) return null
  const d = parseFechaUTC(iso)
  if (isNaN(d)) return null
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

function aFechaUTC(local) {
  if (!local) return null
  const d = new Date(local)
  return isNaN(d) ? null : d.toISOString()
}

function usoOferta(o) {
  return o.max_unidades ? `${o.unidades_vendidas} de ${o.max_unidades} u.` : `${o.unidades_vendidas} u.`
}

const OFERTA_AYUDA = {
  porcentaje: { valor: 'Porcentaje (%)', cantidad: 'Desde cuántas unidades' },
  monto_fijo: { valor: 'Descuento ($)', cantidad: 'Por cada cuántas unidades' },
  '2x1': { cantidad: 'Cada cuántas, una gratis' },
  bonificacion: { valor: 'Unidades sin cargo', cantidad: 'Por cada cuántas compradas' },
}

// La oferta explicada con palabras, para no equivocarse al cargarla.
const ofertaEnPalabras = computed(() => {
  const n = Math.max(1, Number(ofertaForm.requiere_cantidad) || 1)
  const v = Number(ofertaForm.valor) || 0
  if (ofertaForm.tipo === 'porcentaje') return `Llevando ${n} o más unidades, ${v}% menos en todas.`
  if (ofertaForm.tipo === 'monto_fijo') return n === 1 ? `${fc(v)} menos en cada unidad.` : `${fc(v)} menos por cada ${n} unidades que lleve.`
  if (ofertaForm.tipo === '2x1') return n < 2 ? 'La cantidad tiene que ser 2 o más.' : `Lleva ${n}, paga ${n - 1}.`
  return `Por cada ${n} que compra, lleva ${Math.trunc(v)} sin cargo.`
})

const ofertaMargen = computed(() => {
  const p = products.value.find(x => x.id === ofertaForm.producto_id)
  if (!p) return null
  const precioVenta = Number(p.precio_venta) || 0
  const costo = Number(p.precio_costo) || 0
  const req = Math.max(1, Number(ofertaForm.requiere_cantidad) || 1)
  let precioOferta = precioVenta
  if (ofertaForm.tipo === 'porcentaje') precioOferta = precioVenta * (1 - (Number(ofertaForm.valor) || 0) / 100)
  else if (ofertaForm.tipo === 'monto_fijo') precioOferta = precioVenta - (Number(ofertaForm.valor) || 0) / req
  else if (ofertaForm.tipo === '2x1') precioOferta = precioVenta * (1 - 1 / req)
  else if (ofertaForm.tipo === 'bonificacion') precioOferta = precioVenta * req / (req + Math.trunc(Number(ofertaForm.valor) || 0))
  precioOferta = Math.round(precioOferta * 100) / 100
  const margen = Math.round((precioOferta - costo) * 100) / 100
  const margenPct = precioOferta > 0 ? Math.round((margen / precioOferta) * 100) : 0
  return { precioOferta, costo, margen, margenPct, ok: margen >= 0 }
})

async function quickCreateCategoria() {
  const nombre = newCatNombre.value.trim()
  if (!nombre) return
  try {
    const resp = await api.post('/api/categorias', { nombre })
    if (resp && resp.id) {
      categories.value.push({ id: resp.id, nombre: resp.nombre })
      form.categoria_id = resp.id
      toast.success(`Categoría "${nombre}" creada`)
    }
  } catch (e) {
    toast.error(e.message || 'Error al crear categoría')
  }
  newCatNombre.value = ''
  showCatQuick.value = false
}

async function quickCreateProveedor() {
  const nombre = newProvNombre.value.trim()
  if (!nombre) return
  try {
    const resp = await api.post('/api/proveedores', { nombre, telefono: newProvCelular.value.trim() || undefined })
    if (resp && resp.id) {
      proveedores.value.push({ id: resp.id, nombre: resp.nombre })
      form.proveedor_id = resp.id
      toast.success(`Proveedor "${nombre}" creado`)
    }
  } catch (e) {
    toast.error(e.message || 'Error al crear proveedor')
  }
  newProvNombre.value = ''
  newProvCelular.value = ''
  showProvQuick.value = false
}

async function fetchProveedores() {
  try {
    const data = await api.get('/api/proveedores?page_size=100000')
    proveedores.value = Array.isArray(data) ? data : []
  } catch (e) {
    toast.error('No se pudieron cargar los proveedores')
    proveedores.value = []
  }
}

async function fetchSectores() {
  try {
    const data = await api.get('/api/sectores')
    if (Array.isArray(data)) sectores.value = data
  } catch {
    sectores.value = []
  }
}

async function quickCreateSector() {
  const nombre = newSectorNombre.value.trim()
  if (!nombre) return
  try {
    const resp = await api.post('/api/sectores', { nombre })
    if (resp && resp.id) {
      if (!sectores.value.some(s => s.id === resp.id)) sectores.value = [...sectores.value, resp]
      form.sector_id = resp.id
      toast.success(`Sector "${resp.nombre}" creado`)
    }
  } catch (e) {
    toast.error(e.message || 'Error al crear sector')
  }
  newSectorNombre.value = ''
  showSectorQuick.value = false
}

async function copiarCodigo(code) {
  try {
    await navigator.clipboard.writeText(String(code))
    toast.success('Código copiado')
  } catch {
    toast.error('No se pudo copiar')
  }
}

function formatFecha(fechaStr) {
  return formatDateShort(fechaStr)
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex items-center justify-between">
      <div>
        <p class="text-sm text-slate-500 dark:text-slate-400">Catálogo de productos</p>
      </div>
      <div class="flex items-center gap-3">
        <BaseButton variant="secondary" size="sm" :loading="syncing" @click="syncProducts">
          <i :class="syncing ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-arrows-rotate'"></i>
          {{ syncing ? 'Sincronizando...' : 'Sincronizar' }}
        </BaseButton>
        <span v-if="auth.isEncargado && !mostrarBorrados" class="hidden sm:block">
          <BaseButton
            variant="secondary"
            size="sm"
            :disabled="loading"
            :aria-pressed="edicionRapida"
            @click="edicionRapida ? salirDeEdicion() : (edicionRapida = true)"
          >
            <i class="fa-solid fa-table-cells"></i> {{ edicionRapida ? 'Terminar edición' : 'Edición rápida' }}
          </BaseButton>
        </span>
        <BaseButton variant="primary" size="sm" @click="openCreateModal(searchQuery || null)">
          <i class="fa-solid fa-plus"></i> Nuevo Producto
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="showOfertasGestion = true">
          <i class="fa-solid fa-tags"></i> Gestionar ofertas
        </BaseButton>
        <BaseButton variant="primary" size="sm" @click="openCreateOfertaModal()">
          <i class="fa-solid fa-tag"></i> Nueva Oferta
        </BaseButton>
      </div>
    </div>

    <!-- Filters -->
    <div class="flex flex-col sm:flex-row gap-3">
      <div class="relative flex-1">
        <BaseInput
          v-model="searchInput"
          placeholder="Buscar por nombre, código, marca, categoría u observaciones..."
          input-class="pl-10"
          @input="onSearchInput"
        >
          <template #prefix>
            <i class="fa-solid fa-magnifying-glass text-slate-400"></i>
          </template>
        </BaseInput>
        <button
          v-if="searchInput"
          type="button"
          aria-label="Limpiar búsqueda"
          class="absolute right-3 top-1/2 -translate-y-1/2 w-6 h-6 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          @click="clearSearch"
        >
          <i class="fa-solid fa-xmark text-[10px]"></i>
        </button>
      </div>
      <BaseSelect
        v-model="filterCategory"
        :options="[{ value: null, label: 'Todas las categorías' }, ...categories.map(c => ({ value: c.id, label: c.nombre }))]"
        option-value="value"
        option-label="label"
        class="sm:w-56"
      />
      <BaseCombobox
        v-model="filterMarca"
        :options="marcasOpciones"
        placeholder="Todas las marcas"
        aria-label="Filtrar por marca"
        class="sm:w-56"
      />
      <BaseSelect
        v-model="filterProveedor"
        :options="[{ value: null, label: 'Todos los proveedores' }, ...proveedores.map(p => ({ value: p.id, label: p.nombre }))]"
        option-value="value"
        option-label="label"
        class="sm:w-56"
      />
    </div>

    <!-- Quick filter toggles -->
    <div class="flex flex-wrap items-center gap-2">
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterStockBajo
          ? 'bg-red-600 text-white border-red-600 shadow-sm shadow-red-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterStockBajo = !filterStockBajo"
      >
        <i class="fa-solid fa-triangle-exclamation"></i> Bajo stock
        <span
          v-if="countStockBajo > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterStockBajo ? 'bg-white/20 text-white' : 'bg-red-100 text-red-600 dark:bg-red-900/40 dark:text-red-300'"
        >{{ countStockBajo }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterPrecioDefasado
          ? 'bg-amber-500 text-white border-amber-500 shadow-sm shadow-amber-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterPrecioDefasado = !filterPrecioDefasado"
      >
        <i class="fa-solid fa-dollar-sign"></i> Precio ≤ costo
        <span
          v-if="countPrecioDefasado > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterPrecioDefasado ? 'bg-white/20 text-white' : 'bg-amber-100 text-amber-600 dark:bg-amber-900/40 dark:text-amber-300'"
        >{{ countPrecioDefasado }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterEnOferta
          ? 'bg-orange-500 text-white border-orange-500 shadow-sm shadow-orange-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterEnOferta = !filterEnOferta"
      >
        <i class="fa-solid fa-tag"></i> En oferta
        <span
          v-if="countEnOferta > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterEnOferta ? 'bg-white/20 text-white' : 'bg-orange-100 text-orange-600 dark:bg-orange-900/40 dark:text-orange-300'"
        >{{ countEnOferta }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterSinStock
          ? 'bg-slate-700 text-white border-slate-700 shadow-sm shadow-slate-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterSinStock = !filterSinStock"
      >
        <i class="fa-solid fa-circle-xmark"></i> Sin stock
        <span
          v-if="countSinStock > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterSinStock ? 'bg-white/20 text-white' : 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200'"
        >{{ countSinStock }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterSinCodigo
          ? 'bg-slate-700 text-white border-slate-700 shadow-sm shadow-slate-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterSinCodigo = !filterSinCodigo"
      >
        <i class="fa-solid fa-barcode"></i> Sin código
        <span
          v-if="countSinCodigo > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterSinCodigo ? 'bg-white/20 text-white' : 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200'"
        >{{ countSinCodigo }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterPorVencer
          ? 'bg-amber-500 text-white border-amber-500 shadow-sm shadow-amber-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterPorVencer = !filterPorVencer"
      >
        <i class="fa-solid fa-hourglass-half"></i> Por vencer <span class="text-[9px] opacity-70">{{ diasVencimientoFiltro }}d</span>
        <span
          v-if="countPorVencer > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterPorVencer ? 'bg-white/20 text-white' : 'bg-amber-100 text-amber-600 dark:bg-amber-900/40 dark:text-amber-300'"
        >{{ countPorVencer }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterPendientes
          ? 'bg-blue-600 text-white border-blue-600 shadow-sm shadow-blue-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        @click="filterPendientes = !filterPendientes"
      >
        <i class="fa-solid fa-clock"></i> Pendientes
        <span
          v-if="countPendientes > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterPendientes ? 'bg-white/20 text-white' : 'bg-blue-100 text-blue-600 dark:bg-blue-900/40 dark:text-blue-300'"
        >{{ countPendientes }}</span>
      </button>
      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="filterRevisionStock
          ? 'bg-rose-600 text-white border-rose-600 shadow-sm shadow-rose-500/20'
          : 'bg-white dark:bg-slate-900 text-rose-600 dark:text-rose-400 border-rose-200 dark:border-rose-900 hover:border-rose-300 dark:hover:border-rose-700'"
        @click="filterRevisionStock = !filterRevisionStock"
      >
        <i class="fa-solid fa-flag"></i> A revisar
        <span
          v-if="countRevisionStock > 0"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full"
          :class="filterRevisionStock ? 'bg-white/20 text-white' : 'bg-rose-100 text-rose-600 dark:bg-rose-900/40 dark:text-rose-300'"
        >{{ countRevisionStock }}</span>
      </button>

      <button
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border flex items-center gap-1.5"
        :class="mostrarBorrados
          ? 'bg-rose-600 text-white border-rose-600 shadow-sm shadow-rose-500/20'
          : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
        title="Muestra los productos que borraste: no aparecen en el POS ni en ninguna lista. Sirve para recuperarlos o para ver cuál retenía un código de barras"
        @click="alternarBorrados"
      >
        <i class="fa-solid fa-trash"></i> Borrados
        <span
          v-if="mostrarBorrados && borrados.length"
          class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-white/20 text-white"
        >{{ borrados.length }}</span>
      </button>

      <button
        v-if="activeFilterCount > 0 || hasSearch"
        type="button"
        class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 flex items-center gap-1.5 text-slate-500 dark:text-slate-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 ml-auto"
        title="Limpiar todos los filtros"
        @click="clearAllFilters"
      >
        <i class="fa-solid fa-filter-circle-xmark"></i>
        Limpiar filtros
        <span class="ml-1 px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-red-100 text-red-600 dark:bg-red-900/40 dark:text-red-300">
          {{ activeFilterCount + (hasSearch ? 1 : 0) }}
        </span>
      </button>
    </div>

    <!-- Products table -->
    <ProductosEdicionRapida
      v-if="edicionRapida"
      ref="edicionRef"
      :filas="filteredProducts"
      :productos="products"
      :categorias="categories"
      :marcas="marcasNombres"
      @guardado="aplicarGuardados"
      @salir="salirDeEdicion"
    />
    <BaseModal
      :model-value="avisoPendientes"
      title="Hay cambios sin guardar"
      @update:model-value="cerrarAviso('seguir')"
    >
      <p class="text-sm text-slate-600 dark:text-slate-300">
        Cambiaste {{ edicionRef?.pendientes.length || 0 }} producto{{ edicionRef?.pendientes.length === 1 ? '' : 's' }} y todavía no se guardó.
      </p>
      <template #footer>
        <div class="flex flex-wrap justify-end gap-2">
          <BaseButton variant="ghost" size="sm" @click="cerrarAviso('seguir')">Seguir editando</BaseButton>
          <BaseButton variant="secondary" size="sm" @click="cerrarAviso('descartar')">Descartar cambios</BaseButton>
          <BaseButton variant="primary" size="sm" :loading="edicionRef?.guardando" @click="cerrarAviso('guardar')">Guardar y salir</BaseButton>
        </div>
      </template>
    </BaseModal>
    <BaseTable
      v-if="!edicionRapida"
      dense
      :columns="tableColumns"
      :rows="tableRows"
      :loading="loading"
      :row-class="row => highlightedIds.has(row.id) ? 'bg-amber-100/40 dark:bg-amber-900/20' : ''"
      empty-title="No se encontraron productos"
      empty-text="Probá limpiar los filtros o ajustá la búsqueda."
      empty-icon="fa-box-open"
    >
      <template #image="{ row }">
        <button
          type="button"
          class="relative w-8 h-8 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 flex items-center justify-center group outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 hover:border-brand-400 dark:hover:border-brand-600 transition-colors"
          :title="subiendoImagenId === row.id ? 'Subiendo imagen…' : 'Cambiar imagen'"
          :aria-label="`Cambiar imagen de ${row.nombre}`"
          :disabled="subiendoImagenId === row.id"
          @click.stop="iniciarCambioImagenRapida(row)"
        >
          <img
            v-if="row.imagen_url"
            :src="row.imagen_url"
            :alt="row.nombre"
            loading="lazy"
            class="w-full h-full object-cover"
          />
          <i v-else class="fa-solid fa-box text-[10px] text-slate-400 dark:text-slate-500"></i>
          <span
            v-if="subiendoImagenId === row.id"
            class="absolute inset-0 bg-white/75 dark:bg-slate-900/75 flex items-center justify-center"
          >
            <i class="fa-solid fa-circle-notch animate-spin text-[10px] text-brand-600 dark:text-brand-400"></i>
          </span>
          <span
            v-else
            class="absolute inset-0 hidden group-hover:flex items-center justify-center bg-slate-900/50 text-white"
          >
            <i class="fa-solid fa-camera text-[10px]"></i>
          </span>
        </button>
      </template>
      <template #nombre="{ row }">
        <div class="flex items-center gap-1.5 min-w-0">
          <div class="min-h-[2.5em] flex items-center">
            <p class="text-xs font-bold text-slate-900 dark:text-white line-clamp-2 max-w-[260px] break-words">{{ row.nombre }}</p>
          </div>
          <i
            class="fa-solid fa-tag text-[10px] shrink-0 cursor-pointer transition"
            :class="row._oferta ? 'text-orange-500 hover:text-orange-600' : 'text-slate-300 dark:text-slate-600 hover:text-slate-500'"
            title="Ofertas del producto"
            @click.stop="abrirOfertasProducto(row)"
          ></i>
          <span
            v-if="row.activo === false"
            class="shrink-0 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide rounded bg-rose-100 text-rose-600 dark:bg-rose-900/40 dark:text-rose-300"
            title="Producto borrado: no aparece en el POS ni en ninguna lista"
          >Borrado</span>
        </div>
      </template>
      <template #codigo_barras="{ row }">
        <div class="flex items-center gap-1">
          <span class="text-xs font-mono-data text-slate-500 dark:text-slate-400" :title="row.codigo_barras">
            {{ row.codigo_barras ? '\u2026' + String(row.codigo_barras).slice(-5) : '\u2014' }}
          </span>
          <button
            v-if="row.codigo_barras"
            type="button"
            class="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition"
            title="Copiar código completo"
            @click.stop="copiarCodigo(row.codigo_barras)"
          >
            <i class="fa-solid fa-copy text-[9px]"></i>
          </button>
        </div>
      </template>
      <template #marca="{ row }">
        <div class="min-h-[2.5em] flex items-center">
          <span class="text-xs text-slate-600 dark:text-slate-300 line-clamp-2 break-words">{{ row.marca || '\u2014' }}</span>
        </div>
      </template>
      <template #precio_costo="{ row }">
        <span class="text-xs font-mono-data text-slate-600 dark:text-slate-300 whitespace-nowrap">{{ fc(row.precio_costo) }}</span>
      </template>
      <template #precio_venta="{ row }">
        <span
          class="text-xs font-mono-data font-bold whitespace-nowrap"
          :class="row.venta_unidad === false ? 'text-slate-400 dark:text-slate-500' : 'text-brand-600 dark:text-brand-400'"
          :title="row.venta_unidad === false ? 'Venta unitaria desactivada' : ''"
        >
          {{ fc(precioUnidadFila(row)) }}
          <span v-if="row.tipo_venta === 'kilo'" class="text-[9px] text-amber-500">/kg</span>
        </span>
      </template>
      <template #precio_bulto="{ row }">
        <span
          v-if="row.venta_bulto === false"
          class="text-[10px] font-semibold text-slate-400 dark:text-slate-500 whitespace-nowrap"
          title="Venta por bulto desactivada"
        >No</span>
        <span v-else class="text-xs font-mono-data font-bold text-slate-900 dark:text-white whitespace-nowrap">
          {{ fc(precioBultoFila(row)) }}
          <span class="text-[9px] font-semibold text-slate-400">x{{ Math.max(1, Number(row.unidades_por_bulto) || 1) }}</span>
        </span>
      </template>
      <template #stock_actual="{ row }">
        <div class="flex items-center justify-end gap-1.5">
          <BaseBadge
            v-if="row.controla_stock === false"
            variant="default"
            size="xs"
            title="No controla stock: venderlo no descuenta lotes ni genera alertas"
          >
            <i class="fa-solid fa-ban mr-0.5 text-[8px]"></i> s/ctrl
          </BaseBadge>
          <BaseBadge
            v-else
            :variant="row.stock_actual <= 5 ? 'danger' : 'default'"
            size="xs"
          >
            {{ row.stock_actual }}
          </BaseBadge>
          <BaseBadge
            v-if="row.flag_revision_stock && row.controla_stock !== false"
            variant="danger"
            size="xs"
            title="Se vendió por encima del stock registrado en lotes. Conteo/corrección pendiente."
          >
            <i class="fa-solid fa-flag mr-0.5 text-[8px]"></i>
            Déficit {{ row.deficit_stock }}
          </BaseBadge>
        </div>
      </template>
      <template #vencimiento="{ row }">
        <div v-if="row._vto" class="flex items-center justify-center">
          <BaseBadge
            :variant="vtoUrgencia(row._vto.dias, row._vto.vencido)"
            size="xs"
            :dot="true"
            title="Lote por vencer"
          >
            <span class="font-mono-data font-bold leading-tight">
              {{ fmtVto(row._vto) }}
            </span>
          </BaseBadge>
        </div>
        <span v-else class="text-slate-300 dark:text-slate-600 text-xs">—</span>
      </template>
        <template #categoria="{ row }">
          <span class="flex items-center gap-1.5 min-w-0">
            <span
              class="w-2 h-2 rounded-full shrink-0"
              :style="{ backgroundColor: colorDeFila(row) }"
            ></span>
            <span class="text-xs text-slate-500 dark:text-slate-400 truncate">{{ row.categoria }}</span>
          </span>
        </template>
      <template #acciones="{ row }">
        <div class="flex items-center justify-end gap-1">
          <button
            type="button"
            aria-label="Ver detalle"
            class="w-7 h-7 rounded-lg text-blue-400 hover:text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-900/20 flex items-center justify-center transition"
            title="Ver detalle del producto"
            @click="openViewModal(row)"
          >
            <i class="fa-solid fa-eye text-[10px]"></i>
          </button>
          <button
            v-if="row.flag_revision_stock"
            type="button"
            aria-label="Resolver revisión de stock"
            class="w-7 h-7 rounded-lg text-rose-500 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-900/20 flex items-center justify-center transition"
            title="Contó y corrigió el stock: marcar revisión resuelta"
            @click="openRevisionModal(row)"
          >
            <i class="fa-solid fa-flag text-[10px]"></i>
          </button>
          <button
            v-if="row._vto"
            type="button"
            aria-label="Crear oferta por vencimiento"
            class="w-7 h-7 rounded-lg text-amber-500 hover:text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-900/20 flex items-center justify-center transition"
            title="Crear oferta para liquidar este producto por vencimiento"
            @click="openOfertaDesdeVencimiento(row)"
          >
            <i class="fa-solid fa-tag text-[10px]"></i>
          </button>
          <button
            v-if="row._oferta"
            type="button"
            aria-label="Editar oferta"
            class="w-7 h-7 rounded-lg text-orange-400 hover:text-orange-600 hover:bg-orange-50 dark:hover:bg-orange-900/20 flex items-center justify-center transition"
            @click="openEditOfertaModal(row._oferta)"
          >
            <i class="fa-solid fa-tag text-[10px]"></i>
          </button>
          <button
            type="button"
            aria-label="Editar"
            class="w-7 h-7 rounded-lg text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 flex items-center justify-center transition"
            @click="openEditModal(row)"
          >
            <i class="fa-solid fa-pen text-[10px]"></i>
          </button>
          <button
            type="button"
            aria-label="Eliminar"
            class="w-7 h-7 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-900/20 flex items-center justify-center transition"
            @click="confirmDelete(row)"
          >
            <i class="fa-solid fa-trash text-[10px]"></i>
          </button>
        </div>
      </template>
    </BaseTable>

    <div class="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 font-medium px-1 pt-1">
      <div class="flex items-center gap-3">
        <span>
          <span class="font-bold text-slate-900 dark:text-white">{{ filteredProducts.length }}</span>
          de <span class="font-semibold">{{ products.length }}</span> producto{{ products.length !== 1 ? 's' : '' }}
        </span>
        <span
          v-if="activeFilterCount > 0 || hasSearch"
          class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 text-[10px] font-semibold"
        >
          <i class="fa-solid fa-filter text-[9px]"></i>
          {{ activeFilterCount + (hasSearch ? 1 : 0) }} filtro{{ (activeFilterCount + (hasSearch ? 1 : 0)) !== 1 ? 's' : '' }} activo{{ (activeFilterCount + (hasSearch ? 1 : 0)) !== 1 ? 's' : '' }}
        </span>
      </div>
      <button
        v-if="activeFilterCount > 0 || hasSearch"
        type="button"
        class="text-brand-600 dark:text-brand-400 hover:underline flex items-center gap-1 transition"
        @click="clearAllFilters"
      >
        <i class="fa-solid fa-filter-circle-xmark"></i>
        Limpiar
      </button>
    </div>

    <!-- Create/Edit Modal -->
    <BaseModal v-model="showModal" :title="editingProduct ? 'Editar Producto' : 'Nuevo Producto'" size="3xl" :padding="false">
      <div class="bg-slate-50/70 dark:bg-slate-950/40">
        <!-- Pestañas (solo edición) -->
        <div v-if="editingProduct" class="sticky top-0 z-20 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-3 sm:px-6 pt-3">
          <div class="flex gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" role="tablist" aria-label="Secciones del producto">
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'datos'"
              class="shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-t-xl text-xs font-bold border-b-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="activeTab === 'datos'
                ? 'border-brand-600 text-brand-700 dark:text-brand-300 bg-brand-50/70 dark:bg-brand-900/20'
                : 'border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'"
              @click="activeTab = 'datos'"
            >
              <i class="fa-solid fa-pen-to-square text-[11px]"></i> Datos generales
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'proveedores'"
              class="shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-t-xl text-xs font-bold border-b-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="activeTab === 'proveedores'
                ? 'border-brand-600 text-brand-700 dark:text-brand-300 bg-brand-50/70 dark:bg-brand-900/20'
                : 'border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'"
              @click="activeTab = 'proveedores'"
            >
              <i class="fa-solid fa-truck-field text-[11px]"></i> Proveedores
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'lotes'"
              class="shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-t-xl text-xs font-bold border-b-2 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :class="activeTab === 'lotes'
                ? 'border-brand-600 text-brand-700 dark:text-brand-300 bg-brand-50/70 dark:bg-brand-900/20'
                : 'border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'"
              @click="activeTab = 'lotes'"
            >
              <i class="fa-solid fa-boxes-packing text-[11px]"></i> Lotes
            </button>
          </div>
        </div>

        <div class="p-4 sm:p-6">
          <form class="space-y-5" @submit.prevent="saveProduct">
            <div v-show="!editingProduct || activeTab === 'datos'" class="space-y-4 sm:space-y-5">
              <!-- Identidad + imagen -->
              <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm space-y-4">
                <div class="flex flex-col sm:flex-row gap-4">
                  <div class="flex sm:flex-col items-center sm:items-stretch gap-3 sm:w-28 shrink-0">
                    <input
                      ref="imagenInputRef"
                      type="file"
                      accept="image/jpeg,image/png,image/webp,image/gif"
                      class="hidden"
                      @change="onImagenSeleccionada"
                    />
                    <button
                      type="button"
                      class="relative w-20 h-20 sm:w-28 sm:h-28 rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 group outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 shrink-0"
                      title="Cambiar imagen"
                      @click="imagenInputRef?.click()"
                    >
                      <img
                        v-if="imagenPreview && !imagenRota"
                        :src="imagenPreview"
                        alt="Vista previa"
                        class="w-full h-full object-cover"
                        @error="imagenRota = true"
                      />
                      <span v-else class="absolute inset-0 flex flex-col items-center justify-center gap-1 text-slate-400 dark:text-slate-500">
                        <i class="fa-solid fa-image text-2xl"></i>
                        <span class="text-[9px] font-semibold">Sin imagen</span>
                      </span>
                      <span class="absolute inset-0 hidden group-hover:flex items-center justify-center bg-slate-950/45 text-white transition-colors">
                        <span class="flex flex-col items-center gap-1 text-[10px] font-bold">
                          <i class="fa-solid fa-camera"></i>Cambiar
                        </span>
                      </span>
                    </button>
                    <div class="flex sm:flex-col gap-1.5 sm:w-full">
                      <button
                        type="button"
                        class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-[11px] font-bold text-slate-600 dark:text-slate-300 hover:border-brand-300 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
                        @click="imagenInputRef?.click()"
                      >
                        <i class="fa-solid fa-upload text-[10px]"></i>{{ imagenPreview ? 'Cambiar' : 'Subir' }}
                      </button>
                      <button
                        v-if="imagenPreview"
                        type="button"
                        class="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-rose-200 dark:border-rose-900 text-[11px] font-bold text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20 transition-colors"
                        @click="quitarImagen"
                      >
                        <i class="fa-solid fa-trash-can text-[10px]"></i>Quitar
                      </button>
                    </div>
                  </div>
                  <div class="flex-1 min-w-0 space-y-3">
                    <BaseInput v-model="form.nombre" label="Nombre del producto" placeholder="Ej: Papas clásicas 100 g" required />
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div class="flex items-end gap-2">
                        <div class="flex-1 min-w-0">
                          <BaseInput
                            v-model="form.codigo_barras"
                            label="Código de barras"
                            placeholder="779..."
                            input-class="font-mono-data"
                            :disabled="lookingUp"
                            :loading="lookingUp"
                            @enter="lookupBarcode"
                          />
                        </div>
                        <BaseButton
                          type="button"
                          variant="secondary"
                          size="md"
                          class="shrink-0"
                          :disabled="lookingUp"
                          title="Buscar en fuentes externas"
                          aria-label="Buscar código de barras"
                          @click="lookupBarcode"
                        >
                          <i class="fa-solid fa-magnifying-glass"></i>
                        </BaseButton>
                      </div>
                      <BaseInput v-model="form.marca" label="Marca" placeholder="Marca (opcional)" />
                    </div>
                    <p v-if="showBarcodeHint" class="text-[10px] text-brand-600 dark:text-brand-400 font-semibold flex items-center gap-1">
                      <i class="fa-solid fa-circle-info"></i> Código genérico. Si el producto tiene código real, reemplazalo acá.
                    </p>
                    <BaseInput
                      v-model="form.codigo_interno"
                      label="Código interno"
                      placeholder="Ej: 11107"
                      input-class="font-mono-data"
                      :input-attrs="{ maxlength: 50 }"
                    >
                      <template #hint>
                        <span class="text-[10px] text-slate-400">Opcional. Los preventistas lo usan para buscar el producto con el botón calculadora del buscador de pedidos.</span>
                      </template>
                    </BaseInput>
                  </div>
                </div>
                <div class="pt-3 border-t border-slate-100 dark:border-slate-800">
                  <BaseInput
                    v-model="form.imagen_url"
                    label="URL de imagen (opcional)"
                    placeholder="https://..."
                    @input="onUrlImagenInput"
                  >
                    <template #prefix><i class="fa-solid fa-link text-[11px]"></i></template>
                    <template #hint>
                      <span class="text-[10px] text-slate-400">JPG, PNG, WebP o GIF hasta 5 MB. Si subís un archivo, se guarda en el servidor y se reutiliza si otro producto usa la misma imagen.</span>
                    </template>
                  </BaseInput>
                </div>
              </section>

              <div class="grid grid-cols-1 md:grid-cols-12 gap-4 md:gap-5 items-start">
                <!-- Columna principal -->
                <div class="md:col-span-7 space-y-4 md:space-y-5">
                  <!-- Precios -->
                  <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm space-y-4">
                    <header class="flex items-start justify-between gap-3">
                      <div>
                        <h4 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                          <i class="fa-solid fa-tag text-brand-500 text-xs"></i> Precios
                        </h4>
                        <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">Precios finales con IVA incluido.</p>
                      </div>
                      <span
                        v-if="margenForm"
                        class="shrink-0 px-2 py-1 rounded-lg text-[10px] font-bold font-mono-data whitespace-nowrap"
                        :class="margenForm.pct >= 0
                          ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'
                          : 'bg-rose-50 text-rose-700 dark:bg-rose-900/30 dark:text-rose-300'"
                      >
                        Margen {{ fc(margenForm.monto) }} · {{ margenForm.pct }}%
                      </span>
                    </header>

                    <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/30 p-3 space-y-3">
                      <div class="flex items-start justify-between gap-2">
                        <div class="min-w-0">
                          <h5 class="text-xs font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                            <i class="fa-solid fa-store text-brand-500 text-[11px]"></i> Tipos de venta
                          </h5>
                          <p class="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">
                            Ambos vienen activos por defecto. Si apagás uno, el catálogo solo ofrece el otro.
                          </p>
                        </div>
                        <span class="shrink-0 px-2 py-1 rounded-lg bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 text-[10px] font-bold whitespace-nowrap">
                          {{ tipoVentaResumen }}
                        </span>
                      </div>
                      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <div class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
                          <BaseToggle
                            :model-value="form.venta_unidad"
                            label="Venta unitaria"
                            description="Por unidad suelta."
                            @update:model-value="setTipoVenta('unidad', $event)"
                          />
                        </div>
                        <div class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3">
                          <BaseToggle
                            :model-value="form.venta_bulto"
                            label="Venta por bulto"
                            :description="`Bulto completo de ${Math.max(1, Number(form.unidades_por_bulto) || 1)} unidad(es).`"
                            @update:model-value="setTipoVenta('bulto', $event)"
                          />
                        </div>
                      </div>
                    </div>

                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <BaseInput
                        v-model.number="form.precio_costo"
                        label="Precio de costo"
                        type="number"
                        step="0.01"
                        min="0"
                        required
                        input-class="font-mono-data text-right"
                      >
                        <template #prefix><span class="text-slate-400 font-semibold">$</span></template>
                      </BaseInput>
                      <BaseInput
                        v-model.number="form.precio_venta"
                        :label="form.tipo_venta === 'kilo' ? 'Precio por kg' : 'Precio de venta'"
                        type="number"
                        step="0.01"
                        min="0"
                        required
                        input-class="font-mono-data text-right"
                      >
                        <template #prefix><span class="text-slate-400 font-semibold">$</span></template>
                      </BaseInput>
                    </div>

                    <div class="pt-3 border-t border-slate-100 dark:border-slate-800 space-y-3">
                      <div class="flex items-center justify-between gap-2">
                        <h5 class="text-xs font-bold text-slate-700 dark:text-slate-200">Precios por lista</h5>
                        <span class="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Lista general</span>
                      </div>
                      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <BaseInput
                          v-model.number="form.precio_unidad"
                          label="Precio unitario de lista"
                          type="number"
                          step="0.01"
                          min="0"
                          :disabled="!form.venta_unidad"
                          input-class="font-mono-data text-right"
                        >
                          <template #prefix><span class="text-slate-400 font-semibold">$</span></template>
                          <template #hint>
                            <span class="text-[10px]" :class="!form.venta_unidad ? 'text-slate-400' : 'text-slate-400'">
                              <template v-if="!form.venta_unidad">Venta unitaria desactivada.</template>
                              <template v-else>
                                Vacío = usa el precio de venta<span v-if="Number(form.precio_venta) > 0"> ({{ fc(form.precio_venta) }})</span>
                              </template>
                            </span>
                          </template>
                        </BaseInput>
                        <BaseInput
                          v-model.number="form.unidades_por_bulto"
                          label="Unidades por bulto"
                          type="number"
                          step="1"
                          min="1"
                          :disabled="!form.venta_bulto"
                          input-class="font-mono-data text-right"
                        >
                          <template v-if="!form.venta_bulto" #hint>
                            <span class="text-[10px] text-slate-400">Venta por bulto desactivada.</span>
                          </template>
                        </BaseInput>
                      </div>
                      <BaseInput
                        v-model.number="form.precio_bulto"
                        label="Precio del bulto (total)"
                        type="number"
                        step="0.01"
                        min="0"
                        placeholder="0.00"
                        :disabled="!form.venta_bulto"
                        input-class="font-mono-data text-right"
                      >
                        <template #prefix><span class="text-slate-400 font-semibold">$</span></template>
                        <template #hint>
                          <span class="text-[10px] text-slate-500 dark:text-slate-400">
                            <template v-if="!form.venta_bulto">Venta por bulto desactivada.</template>
                            <template v-else>
                              Cargá el precio del <strong>bulto completo</strong>, no el de cada unidad.
                            </template>
                          </span>
                        </template>
                      </BaseInput>
                      <div v-if="form.venta_bulto" class="rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-800 px-3 py-2.5 flex items-start gap-2 text-[11px] text-slate-600 dark:text-slate-300">
                        <i class="fa-solid fa-calculator text-brand-500 mt-0.5"></i>
                        <span v-if="precioBultoUnidad != null">
                          Un bulto de <strong>{{ Math.max(1, Number(form.unidades_por_bulto) || 1) }}</strong> u. a
                          <strong class="font-mono-data">{{ fc(form.precio_bulto) }}</strong> equivale a
                          <strong class="font-mono-data text-brand-600 dark:text-brand-400">{{ fc(precioBultoUnidad) }}</strong> por unidad.
                        </span>
                        <span v-else>
                          Sin precio de bulto cargado: se calcula
                          <strong class="font-mono-data">{{ fc(precioUnidadBase) }}</strong> ×
                          <strong>{{ Math.max(1, Number(form.unidades_por_bulto) || 1) }}</strong> u. =
                          <strong class="font-mono-data">{{ fc(precioBultoSugerido) }}</strong>.
                        </span>
                      </div>
                    </div>
                  </section>
                </div>

                <!-- Columna lateral -->
                <div class="md:col-span-5 space-y-4 md:space-y-5">
                  <!-- Stock -->
                  <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm space-y-4">
                    <header>
                      <h4 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                        <i class="fa-solid fa-boxes-stacked text-brand-500 text-xs"></i> Stock y control
                      </h4>
                    </header>
                    <div class="grid grid-cols-2 gap-3">
                      <BaseInput
                        v-model.number="form.stock_actual"
                        :label="editingProduct ? 'Stock actual' : 'Stock inicial'"
                        type="number"
                        min="0"
                        :required="!editingProduct"
                        :disabled="!!editingProduct"
                        input-class="font-mono-data text-right"
                      >
                        <template v-if="editingProduct" #hint>
                          <span class="text-[10px] text-emerald-600 dark:text-emerald-400">Desde lotes; editalo en la pestaña Lotes.</span>
                        </template>
                      </BaseInput>
                      <BaseInput
                        v-model.number="form.stock_minimo"
                        label="Stock mínimo"
                        type="number"
                        min="0"
                        input-class="font-mono-data text-right"
                      >
                        <template #hint><span class="text-[10px] text-slate-400">0 = sin alerta</span></template>
                      </BaseInput>
                    </div>
                    <div class="rounded-xl border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/30 p-3">
                      <BaseToggle
                        v-model="form.controla_stock"
                        label="Controlar stock"
                        description="Desactivalo para fraccionados: no descuenta lotes ni genera alertas."
                      />
                    </div>
                  </section>

                  <!-- Clasificación -->
                  <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm space-y-4">
                    <header>
                      <h4 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                        <i class="fa-solid fa-sitemap text-brand-500 text-xs"></i> Clasificación
                      </h4>
                    </header>
                    <div>
                      <label class="block mb-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300">Unidad de medida</label>
                      <div class="grid grid-cols-2 gap-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 p-1">
                        <button
                          type="button"
                          class="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                          :class="form.tipo_venta !== 'kilo'
                            ? 'bg-white dark:bg-slate-700 text-brand-700 dark:text-brand-300 shadow-sm'
                            : 'text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'"
                          @click="form.tipo_venta = 'unidad'"
                        >
                          <i class="fa-solid fa-cube text-[10px]"></i> Por unidad
                        </button>
                        <button
                          type="button"
                          class="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                          :class="form.tipo_venta === 'kilo'
                            ? 'bg-white dark:bg-slate-700 text-brand-700 dark:text-brand-300 shadow-sm'
                            : 'text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'"
                          @click="form.tipo_venta = 'kilo'"
                        >
                          <i class="fa-solid fa-weight-hanging text-[10px]"></i> Por kilo
                        </button>
                      </div>
                    </div>

                    <div class="space-y-3">
                      <div class="flex items-end gap-2">
                        <div class="flex-1 min-w-0">
                          <BaseSelect
                            v-model="form.categoria_id"
                            label="Categoría"
                            :options="categories.map(c => ({ value: c.id, label: c.nombre }))"
                            option-value="value"
                            option-label="label"
                            required
                          />
                        </div>
                        <BaseButton
                          type="button"
                          variant="secondary"
                          size="md"
                          class="shrink-0"
                          aria-label="Nueva categoría"
                          title="Crear categoría"
                          @click="showCatQuick = !showCatQuick"
                        ><i class="fa-solid fa-plus"></i></BaseButton>
                      </div>
                      <div v-if="showCatQuick" class="p-3 bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800/40 rounded-xl flex items-center gap-2">
                        <BaseInput v-model="newCatNombre" placeholder="Nombre de la categoría" size="sm" class="flex-1" @enter="quickCreateCategoria" />
                        <BaseButton type="button" variant="primary" size="xs" @click="quickCreateCategoria">Crear</BaseButton>
                        <BaseButton type="button" variant="ghost" size="xs" aria-label="Cerrar" @click="showCatQuick = false"><i class="fa-solid fa-xmark"></i></BaseButton>
                      </div>

                      <div class="flex items-end gap-2">
                        <div class="flex-1 min-w-0">
                          <BaseSelect
                            v-model="form.sector_id"
                            label="Sector"
                            :options="[{ value: null, label: 'Sin sector' }, ...sectores.map(s => ({ value: s.id, label: s.nombre }))]"
                            option-value="value"
                            option-label="label"
                            placeholder=""
                          />
                        </div>
                        <BaseButton
                          type="button"
                          variant="secondary"
                          size="md"
                          class="shrink-0"
                          aria-label="Nuevo sector"
                          title="Crear sector"
                          @click="showSectorQuick = !showSectorQuick"
                        ><i class="fa-solid fa-plus"></i></BaseButton>
                      </div>
                      <div v-if="showSectorQuick" class="p-3 bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800/40 rounded-xl flex items-center gap-2">
                        <BaseInput v-model="newSectorNombre" placeholder="Nombre del sector" size="sm" class="flex-1" @enter="quickCreateSector" />
                        <BaseButton type="button" variant="primary" size="xs" @click="quickCreateSector">Crear</BaseButton>
                        <BaseButton type="button" variant="ghost" size="xs" aria-label="Cerrar" @click="showSectorQuick = false"><i class="fa-solid fa-xmark"></i></BaseButton>
                      </div>

                      <template v-if="!editingProduct">
                        <div class="flex items-end gap-2">
                          <div class="flex-1 min-w-0">
                            <BaseSelect
                              v-model="form.proveedor_id"
                              label="Proveedor"
                              :options="[{ value: null, label: 'Sin proveedor' }, ...proveedores.map(p => ({ value: p.id, label: p.nombre }))]"
                              option-value="value"
                              option-label="label"
                            />
                          </div>
                          <BaseButton
                            type="button"
                            variant="secondary"
                            size="md"
                            class="shrink-0"
                            aria-label="Nuevo proveedor"
                            title="Crear proveedor"
                            @click="showProvQuick = !showProvQuick"
                          ><i class="fa-solid fa-plus"></i></BaseButton>
                        </div>
                        <div v-if="showProvQuick" class="p-3 bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800/40 rounded-xl space-y-2">
                          <BaseInput v-model="newProvNombre" placeholder="Nombre del proveedor" size="sm" />
                          <BaseInput v-model="newProvCelular" placeholder="Celular (opcional)" type="tel" size="sm" />
                          <div class="flex items-center gap-2">
                            <BaseButton type="button" variant="primary" size="xs" @click="quickCreateProveedor">Crear proveedor</BaseButton>
                            <BaseButton type="button" variant="ghost" size="xs" aria-label="Cerrar" @click="showProvQuick = false"><i class="fa-solid fa-xmark"></i></BaseButton>
                          </div>
                        </div>
                      </template>
                    </div>
                  </section>

                  <!-- Etiqueta y notas -->
                  <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm space-y-4">
                    <header>
                      <h4 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                        <i class="fa-solid fa-note-sticky text-brand-500 text-xs"></i> Etiqueta y notas
                      </h4>
                    </header>
                    <BaseInput v-model="form.grupo_etiqueta" label="Grupo de etiqueta" placeholder="Ej: Ades 1 L (opcional)">
                      <template #hint>
                        <span class="text-[10px] text-slate-400">Las variantes del mismo grupo (sabores, colores) comparten una etiqueta de precio.</span>
                      </template>
                    </BaseInput>
                    <BaseToggle
                      v-if="form.grupo_etiqueta"
                      v-model="form.etiqueta_propia"
                      label="Etiqueta propia"
                      description="Imprimir con su propia etiqueta aunque tenga grupo."
                    />
                    <div class="grid grid-cols-1 gap-3">
                      <BaseInput v-model="form.fecha_vencimiento" label="Fecha de vencimiento (opcional)" type="date" />
                      <div>
                        <label class="block mb-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300">Observaciones (opcional)</label>
                        <textarea
                          v-model="form.observaciones"
                          rows="2"
                          placeholder="Notas internas sobre este producto..."
                          class="w-full px-3.5 py-2.5 text-[16px] md:text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none transition resize-none"
                        ></textarea>
                      </div>
                    </div>
                  </section>
                </div>
              </div>
            </div>

            <!-- Proveedores -->
            <div v-if="editingProduct && activeTab === 'proveedores'" class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm">
              <div class="mb-4 flex items-start gap-2.5">
                <span class="w-8 h-8 rounded-lg bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 flex items-center justify-center shrink-0">
                  <i class="fa-solid fa-truck-field text-sm"></i>
                </span>
                <div>
                  <h4 class="text-sm font-bold text-slate-900 dark:text-white">Proveedores del producto</h4>
                  <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">Asociá proveedores, costos y plazos. Los cambios se guardan al instante.</p>
                </div>
              </div>
              <ProductoProveedoresManager :producto-id="editingProduct.id" :proveedores="proveedores" />
            </div>

            <!-- Lotes -->
            <div v-if="editingProduct && activeTab === 'lotes'" class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 shadow-sm">
              <div class="mb-4 flex items-start gap-2.5">
                <span class="w-8 h-8 rounded-lg bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 flex items-center justify-center shrink-0">
                  <i class="fa-solid fa-boxes-packing text-sm"></i>
                </span>
                <div>
                  <h4 class="text-sm font-bold text-slate-900 dark:text-white">Lotes y vencimientos</h4>
                  <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">Stock real por lote y fechas de vencimiento. Los cambios se guardan al instante.</p>
                </div>
              </div>
              <ProductoLotesManager :producto-id="editingProduct.id" :revision-pendiente="!!editingProduct.flag_revision_stock" />
            </div>

            <div v-if="formError" class="p-3 bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-300 rounded-xl border border-red-100 dark:border-red-800/50 text-xs font-medium flex items-center gap-2">
              <i class="fa-solid fa-triangle-exclamation"></i>{{ formError }}
            </div>
          </form>
        </div>
      </div>

      <template #footer>
        <div v-if="editingProduct && activeTab !== 'datos'" class="flex items-center gap-3">
          <BaseButton type="button" variant="secondary" class="flex-1" @click="activeTab = 'datos'">Volver a datos</BaseButton>
          <BaseButton type="button" variant="primary" class="flex-1" @click="closeModal">Cerrar</BaseButton>
        </div>
        <div v-else class="flex items-center gap-3">
          <BaseButton type="button" variant="secondary" class="flex-1" @click="closeModal">Cancelar</BaseButton>
          <BaseButton type="button" variant="primary" :loading="saving" class="flex-1" @click.prevent="saveProduct">
            <i :class="saving ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-floppy-disk'"></i>
            {{ saving ? 'Guardando...' : (editingProduct ? 'Guardar cambios' : 'Crear producto') }}
          </BaseButton>
        </div>
      </template>
    </BaseModal>

    <!-- Gestion de ofertas modal -->
    <BaseModal v-model="showOfertasGestion" title="Gestionar ofertas" size="lg">
      <div class="space-y-4">
        <div class="flex gap-2">
          <button
            v-for="tab in ['activas','vencidas','desactivadas']"
            :key="tab"
            type="button"
            class="px-3 py-1.5 rounded-lg text-xs font-semibold transition border"
            :class="ofertaTab === tab
              ? 'bg-brand-600 text-white border-brand-600'
              : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'"
            @click="ofertaTab = tab"
          >
            {{ tab.charAt(0).toUpperCase() + tab.slice(1) }}
            <span class="ml-1 opacity-70">({{ ofertasConEstado.filter(o => o.estado === (tab === 'activas' ? 'activa' : tab === 'vencidas' ? 'vencida' : 'desactivada')).length }})</span>
          </button>
        </div>
        <div v-if="ofertasFiltradasGestion.length" class="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
          <table class="w-full text-xs">
            <thead class="bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400 uppercase text-[10px]">
              <tr>
                <th class="px-3 py-2 text-left">Producto</th>
                <th class="px-3 py-2 text-left">Oferta</th>
                <th class="px-3 py-2 text-right">Vendidas</th>
                <th class="px-3 py-2 text-left">Vigencia</th>
                <th class="px-3 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
              <tr v-for="o in ofertasFiltradasGestion" :key="o.id" class="hover:bg-slate-50 dark:hover:bg-slate-800/60">
                <td class="px-3 py-2 font-medium text-slate-900 dark:text-white">{{ o.producto_nombre }}</td>
                <td class="px-3 py-2 font-semibold text-slate-700 dark:text-slate-200">{{ o.texto }}</td>
                <td class="px-3 py-2 text-right font-mono-data">{{ usoOferta(o) }}</td>
                <td class="px-3 py-2 text-slate-500 dark:text-slate-400">
                  {{ o.fecha_inicio ? formatDateShort(o.fecha_inicio) : '—' }} → {{ o.fecha_fin ? formatDateShort(o.fecha_fin) : '∞' }}
                </td>
                <td class="px-3 py-2 text-right">
                  <button type="button" class="text-slate-400 hover:text-brand-600 mr-2" title="Editar" @click="openEditOfertaModal(o); showOfertasGestion = false">
                    <i class="fa-solid fa-pen text-[10px]"></i>
                  </button>
                  <button type="button" class="text-slate-400 hover:text-rose-600" title="Eliminar" @click="confirmDeleteOferta(o)">
                    <i class="fa-solid fa-trash text-[10px]"></i>
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="py-8 text-center text-xs text-slate-400">No hay ofertas en esta categoría.</div>
      </div>
      <template #footer>
        <BaseButton variant="secondary" class="w-full" @click="showOfertasGestion = false">Cerrar</BaseButton>
      </template>
    </BaseModal>

    <!-- Ofertas del producto modal -->
    <BaseModal v-model="showOfertasProducto" :title="`Ofertas de ${ofertasProductoTarget?.nombre || ''}`" size="lg">
      <div class="space-y-4">
        <div class="flex items-center justify-between">
          <p class="text-xs text-slate-500 dark:text-slate-400">Un producto puede tener varias ofertas. Activá, desactivá, duplicá o editá cada una.</p>
          <BaseButton variant="primary" size="xs" @click="openCreateOfertaModal(ofertasProductoTarget?.id); showOfertasProducto = false">
            <i class="fa-solid fa-plus"></i> Nueva oferta
          </BaseButton>
        </div>
        <div v-if="ofertasDelProducto.length" class="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
          <table class="w-full text-xs">
            <thead class="bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400 uppercase text-[10px]">
              <tr>
                <th class="px-3 py-2 text-left">#</th>
                <th class="px-3 py-2 text-left">Oferta</th>
                <th class="px-3 py-2 text-right">Vendidas</th>
                <th class="px-3 py-2 text-left">Vigencia</th>
                <th class="px-3 py-2 text-center">Estado</th>
                <th class="px-3 py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
              <tr v-for="o in ofertasDelProducto" :key="o.id" class="hover:bg-slate-50 dark:hover:bg-slate-800/60">
                <td class="px-3 py-2 font-mono-data text-slate-500 dark:text-slate-400">{{ o.id }}</td>
                <td class="px-3 py-2 font-semibold text-slate-700 dark:text-slate-200">{{ o.texto }}</td>
                <td class="px-3 py-2 text-right font-mono-data whitespace-nowrap">{{ usoOferta(o) }}</td>
                <td class="px-3 py-2 text-slate-500 dark:text-slate-400 whitespace-nowrap">
                  {{ o.fecha_inicio ? formatDateShort(o.fecha_inicio) : '—' }} → {{ o.fecha_fin ? formatDateShort(o.fecha_fin) : '∞' }}
                </td>
                <td class="px-3 py-2 text-center">
                  <BaseBadge :variant="o.estado === 'activa' ? 'success' : 'default'" size="xs">{{ { activa: 'Activa', vencida: 'Vencida', desactivada: 'Inactiva' }[o.estado] }}</BaseBadge>
                </td>
                <td class="px-3 py-2 text-right whitespace-nowrap">
                  <button type="button" class="text-slate-400 hover:text-emerald-600 mr-2" :title="o.activo ? 'Desactivar' : 'Activar'" @click="toggleOfertaActiva(o)">
                    <i :class="o.activo ? 'fa-solid fa-toggle-on' : 'fa-solid fa-toggle-off'" class="text-[11px]"></i>
                  </button>
                  <button type="button" class="text-slate-400 hover:text-brand-600 mr-2" title="Duplicar" @click="duplicarOferta(o)">
                    <i class="fa-solid fa-copy text-[10px]"></i>
                  </button>
                  <button type="button" class="text-slate-400 hover:text-brand-600 mr-2" title="Editar" @click="openEditOfertaModal(o); showOfertasProducto = false">
                    <i class="fa-solid fa-pen text-[10px]"></i>
                  </button>
                  <button type="button" class="text-slate-400 hover:text-rose-600" title="Eliminar" @click="confirmDeleteOferta(o)">
                    <i class="fa-solid fa-trash text-[10px]"></i>
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="py-8 text-center text-xs text-slate-400">Este producto no tiene ofertas. Creá una nueva.</div>
      </div>
      <template #footer>
        <BaseButton variant="secondary" class="w-full" @click="showOfertasProducto = false">Cerrar</BaseButton>
      </template>
    </BaseModal>

    <!-- Delete confirmation modal -->
    <BaseModal v-model="deleteTarget" title="Eliminar Producto" size="sm" :close-on-overlay="true">
      <div class="text-center">
        <div class="w-12 h-12 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center mx-auto mb-3">
          <i class="fa-solid fa-triangle-exclamation text-red-500 text-xl"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-950 dark:text-white font-display mb-1">Eliminar Producto</h3>
        <p class="text-sm text-slate-500 dark:text-slate-400 mb-5">
          ¿Estás seguro de eliminar <strong class="text-slate-900 dark:text-slate-100">{{ deleteTarget?.nombre }}</strong>? Esta acción no se puede deshacer.
        </p>
        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="deleteTarget = null">Cancelar</BaseButton>
          <BaseButton variant="danger" :loading="deleting" class="flex-1" @click="executeDelete">
            <i :class="deleting ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-trash'"></i>
            {{ deleting ? 'Eliminando...' : 'Eliminar' }}
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Revisión de stock Modal -->
    <BaseModal v-model="revisionTarget" title="Resolver revisión de stock" size="sm" :close-on-overlay="true">
      <div class="text-center">
        <div class="w-12 h-12 rounded-2xl bg-rose-50 dark:bg-rose-900/20 flex items-center justify-center mx-auto mb-3">
          <i class="fa-solid fa-flag text-rose-500 text-xl"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-950 dark:text-white font-display mb-1">{{ revisionTarget?.nombre }}</h3>
        <p class="text-sm text-slate-500 dark:text-slate-400 mb-1">
          Se vendió por encima del stock registrado en lotes
          <template v-if="revisionTarget?.deficit_stock"> (déficit: <strong class="text-rose-600 dark:text-rose-400">{{ revisionTarget?.deficit_stock }}</strong> u.)</template>.
        </p>
        <p class="text-xs text-slate-400 dark:text-slate-500 mb-4">Realizá el conteo físico y cargá lo que encontrás para corregir el stock.</p>
        <form class="space-y-4" @submit.prevent="resolverRevision">
          <BaseInput
            v-model="revisionStockReal"
            label="Stock físico real (conteo)"
            type="number"
            step="0.01"
            min="0"
            placeholder="u."
            hint="Si lo dejás vacío, solo se limpia la bandera sin ajustar stock."
          />
          <div class="flex items-center gap-3">
            <BaseButton variant="secondary" class="flex-1" type="button" @click="revisionTarget = null">Cancelar</BaseButton>
            <BaseButton variant="danger" class="flex-1" type="submit" :loading="resolvingRevision">
              <i :class="resolvingRevision ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-check'"></i>
              {{ resolvingRevision ? 'Resolviendo...' : 'Resolver revisión' }}
            </BaseButton>
          </div>
        </form>
      </div>
    </BaseModal>

    <!-- Oferta Modal -->
    <BaseModal v-model="showOfertaModal" :title="editingOferta ? 'Editar Oferta' : 'Nueva Oferta'" size="md">
      <form class="space-y-4" @submit.prevent="saveOferta">
        <BaseSelect
          v-model="ofertaForm.producto_id"
          label="Producto"
          :options="products.map(p => ({ value: p.id, label: p.nombre }))"
          option-value="value"
          option-label="label"
          required
        />

        <BaseSelect
          v-model="ofertaForm.tipo"
          label="Tipo de Oferta"
          :options="[
            { value: 'porcentaje', label: 'Porcentaje (%)' },
            { value: 'monto_fijo', label: 'Monto Fijo ($)' },
            { value: '2x1', label: '2x1, 3x2… (una gratis)' },
            { value: 'bonificacion', label: 'Bonificación (10 + 1 sin cargo)' }
          ]"
          option-value="value"
          option-label="label"
          required
        />

        <div v-if="ofertaForm.tipo !== '2x1'" class="grid grid-cols-2 gap-4">
          <BaseInput
            v-model.number="ofertaForm.valor"
            :label="OFERTA_AYUDA[ofertaForm.tipo].valor"
            type="number"
            :step="ofertaForm.tipo === 'bonificacion' ? 1 : 0.01"
            min="0"
            required
            input-class="font-mono-data text-right"
          />
          <BaseInput
            v-model.number="ofertaForm.requiere_cantidad"
            :label="OFERTA_AYUDA[ofertaForm.tipo].cantidad"
            type="number"
            min="1"
            required
            input-class="font-mono-data text-right"
          />
        </div>

        <div v-else class="grid grid-cols-2 gap-4">
          <BaseInput
            v-model.number="ofertaForm.requiere_cantidad"
            :label="OFERTA_AYUDA['2x1'].cantidad"
            type="number"
            min="2"
            required
            input-class="font-mono-data text-right"
            placeholder="2"
          />
        </div>
        <p class="text-xs text-slate-600 dark:text-slate-300">
          <strong>{{ ofertaEnPalabras }}</strong>
          Un bulto cuenta por las unidades que trae. Vale en Nuevo Pedido y en Autoventa, y se suma al precio de bulto.
        </p>

        <div class="grid grid-cols-2 gap-4">
          <BaseInput
            v-model="ofertaForm.fecha_inicio"
            label="Fecha Inicio"
            type="datetime-local"
          />
          <BaseInput
            v-model="ofertaForm.fecha_fin"
            label="Fecha Fin (opcional)"
            type="datetime-local"
          />
        </div>

        <BaseInput
          v-model.number="ofertaForm.max_unidades"
          label="Máx. Unidades en Oferta (opcional)"
          type="number"
          min="1"
          input-class="font-mono-data text-right"
        />

        <BaseInput
          v-model="ofertaForm.descripcion"
          label="Descripción (opcional)"
          placeholder="Ej: Liquidación de stock, Promoción especial..."
        />

        <!-- Preview de margen (ayuda a no vender a pérdida) -->
        <div v-if="ofertaMargen" class="p-3 rounded-xl border text-xs space-y-1"
             :class="ofertaMargen.ok ? 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800/40' : 'bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-800/40'">
          <div class="flex justify-between">
            <span class="text-slate-500 dark:text-slate-400">Precio por unidad con la oferta</span>
            <span class="font-mono-data font-bold" :class="ofertaMargen.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'">{{ fc(ofertaMargen.precioOferta) }}</span>
          </div>
          <div class="flex justify-between">
            <span class="text-slate-500 dark:text-slate-400">Costo</span>
            <span class="font-mono-data">{{ fc(ofertaMargen.costo) }}</span>
          </div>
          <div class="flex justify-between font-semibold">
            <span>Margen</span>
            <span class="font-mono-data" :class="ofertaMargen.ok ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'">
              {{ ofertaMargen.margen >= 0 ? '+' : '' }}{{ fc(ofertaMargen.margen) }} ({{ ofertaMargen.margenPct }}%)
            </span>
          </div>
          <p v-if="!ofertaMargen.ok" class="text-rose-600 dark:text-rose-400 font-semibold mt-1">
            ⚠️ La oferta queda por debajo del costo.
          </p>
        </div>
      </form>

      <template #footer>
        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="closeOfertaModal">Cancelar</BaseButton>
          <BaseButton variant="primary" type="submit" :loading="savingOferta" class="flex-1" @click.prevent="saveOferta">
            <i :class="savingOferta ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-tag'"></i>
            {{ savingOferta ? 'Guardando...' : (editingOferta ? 'Actualizar' : 'Crear Oferta') }}
          </BaseButton>
        </div>
      </template>
    </BaseModal>

    <!-- Delete Oferta Modal -->
    <BaseModal v-model="deleteOfertaTarget" title="Eliminar Oferta" size="sm" :close-on-overlay="true">
      <div class="text-center">
        <div class="w-12 h-12 rounded-2xl bg-orange-50 dark:bg-orange-900/20 flex items-center justify-center mx-auto mb-3">
          <i class="fa-solid fa-tag text-orange-500 text-xl"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-950 dark:text-white font-display mb-1">Eliminar Oferta</h3>
        <p class="text-sm text-slate-500 dark:text-slate-400 mb-5">
          ¿Estás seguro de eliminar esta oferta? Esta acción no se puede deshacer.
        </p>
        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="deleteOfertaTarget = null">Cancelar</BaseButton>
          <BaseButton variant="danger" :loading="deletingOferta" class="flex-1" @click="executeDeleteOferta">
            <i :class="deletingOferta ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-trash'"></i>
            {{ deletingOferta ? 'Eliminando...' : 'Eliminar' }}
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Ver Producto Modal -->
    <BaseModal v-model="showViewModal" title="Detalle del Producto" size="4xl">
      <div v-if="viewProduct" class="space-y-4">
        <!-- Header: identidad del producto -->
        <div class="flex items-start gap-4">
          <img
            v-if="viewProduct.producto.imagen_url"
            :src="viewProduct.producto.imagen_url"
            :alt="viewProduct.producto.nombre"
            class="w-16 h-16 rounded-xl object-cover border border-slate-200 dark:border-slate-700 flex-shrink-0"
          />
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <h3 class="text-base font-semibold text-slate-900 dark:text-white leading-tight">{{ viewProduct.producto.nombre }}</h3>
              <span v-if="viewProduct.producto.marca" class="text-xs text-slate-500 dark:text-slate-400">{{ viewProduct.producto.marca }}</span>
            </div>
            <div class="flex items-center gap-2 mt-1.5 flex-wrap">
              <span v-if="viewProduct.producto.codigo_barras" class="font-mono-data text-[11px] text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">{{ viewProduct.producto.codigo_barras }}</span>
              <span v-if="viewProduct.producto.codigo_interno" class="font-mono-data text-[11px] text-brand-700 dark:text-brand-300 bg-brand-50 dark:bg-brand-900/30 px-2 py-0.5 rounded" title="Código interno">Cód. int. {{ viewProduct.producto.codigo_interno }}</span>
              <BaseBadge v-if="viewProduct.producto.tipo_venta" variant="default" size="xs">{{ viewProduct.producto.tipo_venta }}</BaseBadge>
              <BaseBadge v-if="viewProduct.producto.controla_stock === false" variant="default" size="xs" title="No controla stock">s/ctrl stock</BaseBadge>
              <BaseBadge v-else-if="esStockBajo(viewProduct.producto)" variant="danger" size="xs">Stock bajo</BaseBadge>
              <BaseBadge v-else-if="esAgotado(viewProduct.producto)" variant="danger" size="xs">Sin stock</BaseBadge>
            </div>
          </div>
        </div>

        <!-- KPIs compactos -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Stock</div>
            <div class="font-mono-data font-bold text-lg" :class="esStockBajo(viewProduct.producto) || esAgotado(viewProduct.producto) ? 'text-rose-600' : 'text-slate-900 dark:text-white'">
              {{ formatNumber(viewProduct.producto.stock_actual) }}
            </div>
            <div class="text-[11px] text-slate-400 mt-0.5">Mín: {{ formatNumber(viewProduct.producto.stock_minimo) }}</div>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Precio Venta</div>
            <div class="font-mono-data font-bold text-lg text-emerald-600 dark:text-emerald-400">{{ fc(viewProduct.producto.precio_venta) }}</div>
            <div class="text-[11px] text-slate-400 mt-0.5">Costo: {{ fc(viewProduct.producto.precio_costo) }}</div>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Margen</div>
            <div class="font-mono-data font-bold text-lg" :class="margen >= 0 ? 'text-emerald-600' : 'text-rose-600'">
              {{ margen >= 0 ? '+' : '' }}{{ fc(margen) }}
            </div>
            <div class="text-[11px] text-slate-400 mt-0.5">{{ margenPct }}%</div>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Total Vendido</div>
            <div class="font-mono-data font-bold text-lg text-slate-900 dark:text-white">{{ formatNumber(viewProduct.historial_ventas.total_vendido) }}</div>
            <div class="text-[11px] text-slate-400 mt-0.5">Prom: {{ formatNumber(viewProduct.historial_ventas.promedio_semanal) }}/sem</div>
          </div>
        </div>

        <!-- Historiales lado a lado -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <!-- Compras -->
          <div class="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
            <div class="flex items-center gap-2 px-4 py-2.5 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700">
              <i class="fa-solid fa-truck text-indigo-500 text-xs"></i>
              <span class="text-xs font-semibold text-slate-700 dark:text-slate-300">Compras</span>
              <span class="text-[11px] text-slate-400 ml-auto">{{ viewProduct.historial_compras.length }} regist.</span>
            </div>
            <div v-if="viewProduct.historial_compras.length" class="max-h-64 overflow-y-auto">
              <table class="w-full text-xs">
                <thead class="sticky top-0 bg-white dark:bg-slate-900 z-10">
                  <tr class="text-left text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-100 dark:border-slate-800">
                    <th class="px-3 py-2 font-medium">Fecha</th>
                    <th class="px-3 py-2 font-medium">Proveedor</th>
                    <th class="px-3 py-2 font-medium">N°</th>
                    <th class="px-3 py-2 font-medium text-right">Cant.</th>
                    <th class="px-3 py-2 font-medium text-right">$/u</th>
                    <th class="px-3 py-2 font-medium text-right">Subt.</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="c in viewProduct.historial_compras"
                    :key="c.compra_id || (c.fecha + c.numero_orden)"
                    class="border-b border-slate-50 dark:border-slate-800/50 last:border-0 hover:bg-indigo-50/60 dark:hover:bg-indigo-950/20 transition-colors cursor-pointer"
                    title="Ver detalle de la compra"
                    @click="verCompra(c.compra_id)"
                  >
                    <td class="px-3 py-2 font-mono-data text-slate-500 dark:text-slate-400 whitespace-nowrap">{{ formatFecha(c.fecha) }}</td>
                    <td class="px-3 py-2 text-slate-700 dark:text-slate-300 break-words">{{ c.proveedor }}</td>
                    <td class="px-3 py-2 font-mono-data text-[10px] text-indigo-600 dark:text-indigo-400 whitespace-nowrap">{{ c.numero_orden }}</td>
                    <td class="px-3 py-2 font-mono-data text-slate-600 dark:text-slate-400 text-right">{{ c.cantidad }}</td>
                    <td class="px-3 py-2 font-mono-data text-slate-600 dark:text-slate-400 text-right">{{ fc(c.precio_unitario) }}</td>
                    <td class="px-3 py-2 font-mono-data font-semibold text-slate-900 dark:text-white text-right">{{ fc(c.subtotal) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="px-4 py-8 text-center text-xs text-slate-400">Sin compras registradas</div>
          </div>

          <!-- Ventas -->
          <div class="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
            <div class="flex items-center gap-2 px-4 py-2.5 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700">
              <i class="fa-solid fa-chart-line text-emerald-500 text-xs"></i>
              <span class="text-xs font-semibold text-slate-700 dark:text-slate-300">Ventas</span>
              <span class="text-[11px] text-slate-400 ml-auto">
                {{ viewProduct.historial_ventas.total_vendido > 0 ? `Últimas ${viewProduct.historial_ventas.detalle?.length || 0}` : 'Sin ventas' }}
              </span>
            </div>
            <div v-if="viewProduct.historial_ventas.detalle?.length" class="max-h-64 overflow-y-auto">
              <table class="w-full text-xs">
                <thead class="sticky top-0 bg-white dark:bg-slate-900 z-10">
                  <tr class="text-left text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-100 dark:border-slate-800">
                    <th class="px-3 py-2 font-medium">Fecha</th>
                    <th class="px-3 py-2 font-medium">Venta</th>
                    <th class="px-3 py-2 font-medium text-right">Cant.</th>
                    <th class="px-3 py-2 font-medium text-right">$/u</th>
                    <th class="px-3 py-2 font-medium text-right">Subt.</th>
                    <th class="px-3 py-2 font-medium">Pago</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="v in viewProduct.historial_ventas.detalle" :key="v.venta_id" class="border-b border-slate-50 dark:border-slate-800/50 last:border-0">
                    <td class="px-3 py-2 font-mono-data text-slate-500 dark:text-slate-400 whitespace-nowrap">{{ formatFecha(v.fecha) }}</td>
                    <td class="px-3 py-2 font-mono-data text-[10px] text-slate-500 dark:text-slate-400 whitespace-nowrap">{{ v.numero }}</td>
                    <td class="px-3 py-2 font-mono-data text-slate-600 dark:text-slate-400 text-right">{{ v.cantidad }}</td>
                    <td class="px-3 py-2 font-mono-data text-slate-600 dark:text-slate-400 text-right">{{ fc(v.precio_unitario) }}</td>
                    <td class="px-3 py-2 font-mono-data font-semibold text-slate-900 dark:text-white text-right">{{ fc(v.subtotal) }}</td>
                    <td class="px-3 py-2 text-[10px] text-slate-400 whitespace-nowrap">{{ v.medio_pago || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="px-4 py-8 text-center text-xs text-slate-400">Sin ventas registradas</div>
          </div>
        </div>

        <!-- Proveedores asociados -->
        <div v-if="viewProduct.proveedores.length" class="border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
          <div class="flex items-center gap-2 px-4 py-2.5 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-700">
            <i class="fa-solid fa-handshake text-brand-500 text-xs"></i>
            <span class="text-xs font-semibold text-slate-700 dark:text-slate-300">Proveedores</span>
            <span class="text-[11px] text-slate-400 ml-auto">{{ viewProduct.proveedores.length }}</span>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800/60">
            <div v-for="p in viewProduct.proveedores" :key="p.id" class="flex items-center gap-3 px-4 py-2.5 text-xs">
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="font-medium text-slate-900 dark:text-white">{{ p.nombre }}</span>
                  <BaseBadge v-if="p.es_principal" variant="warning" size="xs">Principal</BaseBadge>
                  <BaseBadge v-else-if="!p.activo" variant="default" size="xs">Inactivo</BaseBadge>
                </div>
                <div class="text-slate-500 dark:text-slate-400 flex flex-wrap gap-x-4 gap-y-0.5 mt-1">
                  <span v-if="p.codigo_proveedor" class="font-mono-data"><i class="fa-solid fa-hashtag mr-1 text-[9px]"></i>{{ p.codigo_proveedor }}</span>
                  <span v-if="p.costo" class="font-mono-data"><i class="fa-solid fa-dollar-sign mr-1 text-[9px]"></i>{{ fc(p.costo) }}</span>
                  <span v-if="p.plazo_entrega_dias"><i class="fa-solid fa-truck mr-1 text-[9px]"></i>{{ p.plazo_entrega_dias }} días</span>
                </div>
              </div>
              <span class="text-slate-400 font-mono-data whitespace-nowrap">{{ p.cuit || '' }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-else class="flex items-center justify-center py-12 text-slate-400">
        <i class="fa-solid fa-circle-notch animate-spin mr-2"></i> Cargando...
      </div>
    </BaseModal>

    <!-- Cambio rápido de imagen desde la miniatura de la tabla -->
    <input
      ref="imagenRapidaInputRef"
      type="file"
      accept="image/jpeg,image/png,image/webp,image/gif"
      class="hidden"
      @change="onImagenRapidaSeleccionada"
    />
  </div>
</template>


