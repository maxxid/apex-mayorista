<template>
  <div class="space-y-3 pb-28 max-w-3xl mx-auto">
    <div class="flex items-center gap-2">
      <button type="button" class="w-9 h-9 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-500 flex items-center justify-center" @click="volver">
        <i class="fa-solid fa-arrow-left"></i>
      </button>
      <div class="min-w-0">
        <h1 class="text-lg font-bold text-slate-900 dark:text-white truncate">Nuevo pedido</h1>
        <p class="text-[11px] text-slate-500 dark:text-slate-400">
          {{ pedido ? pedido.numero : 'Elegí un cliente para empezar' }}
        </p>
      </div>
    </div>

    <!-- Selector de cliente -->
    <div v-if="!cliente" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
      <input
        v-model="busquedaCliente"
        type="text"
        placeholder="Buscar cliente por nombre o documento"
        class="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
      />
      <div class="max-h-[60vh] overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
        <button
          v-for="c in clientesFiltrados"
          :key="c.id"
          type="button"
          class="w-full flex items-center justify-between gap-2 py-2.5 text-left"
          @click="elegirCliente(c)"
        >
          <span class="min-w-0">
            <span class="block text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{{ c.nombre }}</span>
            <span class="block text-[11px] text-slate-400">{{ c.numero_documento || 'Sin documento' }} · {{ c.zona_nombre || 'Sin zona' }}</span>
          </span>
          <i class="fa-solid fa-chevron-right text-slate-300"></i>
        </button>
        <p v-if="!clientesFiltrados.length" class="py-6 text-center text-xs text-slate-400">Sin resultados.</p>
      </div>
    </div>

    <template v-else>
      <!-- Encabezado del cliente -->
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <p class="font-bold text-slate-900 dark:text-white truncate">{{ cliente.nombre }}</p>
            <p class="text-[11px] text-slate-400">{{ cliente.zona_nombre || 'Sin zona' }}</p>
          </div>
          <button type="button" class="text-[11px] text-brand-600 font-semibold shrink-0" @click="cambiarCliente">Cambiar</button>
        </div>
        <div class="grid grid-cols-2 gap-2 text-xs">
          <div class="rounded-lg bg-slate-50 dark:bg-slate-800/60 px-2 py-1.5">
            <span class="block text-[10px] text-slate-400 uppercase">Saldo cta. cte.</span>
            <span class="font-mono-data font-bold" :class="cliente.saldo_cta_corriente > 0 ? 'text-red-500' : 'text-slate-700 dark:text-slate-200'">{{ fc(cliente.saldo_cta_corriente) }}</span>
          </div>
          <div class="rounded-lg bg-slate-50 dark:bg-slate-800/60 px-2 py-1.5">
            <span class="block text-[10px] text-slate-400 uppercase">Límite crédito</span>
            <span class="font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ cliente.limite_credito > 0 ? fc(cliente.limite_credito) : 'Sin límite' }}</span>
          </div>
        </div>
        <label class="block text-[11px] font-semibold text-slate-500 dark:text-slate-400">
          Condición de pago
          <select
            v-model="condicionPago"
            class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none"
            @change="cambiarCondicion"
          >
            <option value="ANTICIPADO">Anticipado</option>
            <option value="CONTRA_ENTREGA">Contra entrega</option>
            <option value="CUENTA_CORRIENTE">Cuenta corriente</option>
          </select>
        </label>
      </div>

      <!-- Buscador de catálogo -->
      <div class="flex gap-2">
        <input
          v-model="search"
          type="text"
          placeholder="Buscar producto, marca, SKU o código"
          class="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
          @keyup.enter="cargarCatalogo"
        />
        <button type="button" class="px-3 py-2 rounded-lg bg-slate-800 text-white text-sm font-semibold" @click="cargarCatalogo">
          <i class="fa-solid fa-magnifying-glass"></i>
        </button>
      </div>

      <!-- Catálogo -->
      <div class="space-y-2">
        <div
          v-for="p in catalogo"
          :key="p.id"
          class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-3"
        >
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{{ p.nombre }}</p>
              <p class="text-[11px] text-slate-400 truncate">{{ [p.marca, p.categoria_nombre].filter(Boolean).join(' · ') }}</p>
            </div>
            <div class="text-right shrink-0">
              <p class="text-sm font-bold font-mono-data text-brand-600 dark:text-brand-400">{{ fc(p.precio_unidad) }}<span class="text-[9px] text-slate-400">/u</span></p>
              <p class="text-[10px] font-mono-data text-slate-500">{{ fc(p.precio_bulto) }} x {{ p.unidades_por_bulto }}</p>
            </div>
          </div>
          <div class="flex items-center justify-between gap-2 mt-2">
            <div class="text-xs">
              <span class="font-mono-data font-bold" :class="(p.disponible ?? 1) < 0 ? 'text-red-500' : 'text-slate-700 dark:text-slate-200'">
                {{ p.disponible == null ? '∞' : p.disponible }}
              </span>
              <span class="text-[10px] text-slate-400 ml-1">disp.</span>
              <span v-if="p.proyectado != null && p.proyectado > p.disponible" class="text-[10px] text-amber-500 ml-1">+{{ p.proyectado - p.disponible }} tránsito</span>
            </div>
            <div class="flex items-center gap-1.5">
              <div class="flex rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700">
                <button
                  type="button"
                  class="px-2 py-1 text-[11px] font-bold"
                  :class="unidadDe(p.id) === 'unidad' ? 'bg-brand-600 text-white' : 'bg-white dark:bg-slate-800 text-slate-500'"
                  @click="setUnidad(p.id, 'unidad')"
                >U</button>
                <button
                  v-if="p.unidades_por_bulto > 1"
                  type="button"
                  class="px-2 py-1 text-[11px] font-bold"
                  :class="unidadDe(p.id) === 'bulto' ? 'bg-brand-600 text-white' : 'bg-white dark:bg-slate-800 text-slate-500'"
                  @click="setUnidad(p.id, 'bulto')"
                >B</button>
              </div>
              <input
                :value="cantidadDe(p.id)"
                @input="setCantidad(p.id, $event.target.value)"
                type="number"
                min="1"
                step="1"
                class="w-12 px-1 py-1 text-xs text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none"
              />
              <button type="button" class="w-8 h-8 rounded-lg bg-brand-600 text-white flex items-center justify-center" @click="agregar(p)">
                <i class="fa-solid fa-plus text-xs"></i>
              </button>
            </div>
          </div>
        </div>
        <p v-if="!catalogo.length" class="text-center text-xs text-slate-400 py-6">Sin productos para mostrar.</p>
      </div>

      <!-- Carrito -->
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Carrito</span>
          <span class="text-[11px] text-slate-400">{{ pedido?.items?.length || 0 }} ítem(s)</span>
        </div>
        <div class="divide-y divide-slate-100 dark:divide-slate-800">
          <div
            v-for="item in pedido?.items || []"
            :key="item.id"
            class="px-3 py-2 flex items-center gap-2"
            :class="item.es_bonificacion ? 'bg-emerald-50 dark:bg-emerald-900/20' : ''"
          >
            <div class="min-w-0 flex-1">
              <p class="text-sm font-medium text-slate-800 dark:text-slate-100 truncate">
                {{ item.producto_nombre }}
                <span v-if="item.es_bonificacion" class="ml-1 text-[9px] font-bold text-emerald-600 bg-emerald-100 dark:bg-emerald-800/40 px-1 py-0.5 rounded">GRATIS</span>
              </p>
              <p class="text-[11px] text-slate-400">
                {{ item.cantidad }} {{ item.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }}
                × {{ fc(item.precio_unitario) }}
                <span v-if="item.descuento > 0" class="text-rose-500"> (−{{ fc(item.descuento) }})</span>
              </p>
            </div>
            <template v-if="!item.es_bonificacion">
              <div class="flex items-center gap-1">
                <button type="button" class="w-6 h-6 rounded bg-slate-100 dark:bg-slate-800 text-xs" @click="cambiarCantidad(item, item.cantidad - 1)">&minus;</button>
                <button type="button" class="w-6 h-6 rounded bg-slate-100 dark:bg-slate-800 text-xs" @click="cambiarCantidad(item, item.cantidad + 1)">+</button>
              </div>
            </template>
            <span class="w-16 text-right text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(item.subtotal) }}</span>
            <button type="button" class="w-6 h-6 rounded text-rose-400" @click="quitar(item)">
              <i class="fa-solid fa-xmark text-xs"></i>
            </button>
          </div>
          <p v-if="!pedido?.items?.length" class="px-3 py-6 text-center text-xs text-slate-400">El carrito está vacío.</p>
        </div>
        <div class="px-3 py-2 border-t border-slate-100 dark:border-slate-800 space-y-1 text-sm">
          <div class="flex justify-between text-slate-500"><span>Subtotal</span><span class="font-mono-data">{{ fc(pedido?.subtotal) }}</span></div>
          <div class="flex justify-between text-rose-500"><span>Descuento</span><span class="font-mono-data">−{{ fc(pedido?.descuento) }}</span></div>
          <div class="flex justify-between font-bold text-base text-slate-900 dark:text-white"><span>Total</span><span class="font-mono-data">{{ fc(pedido?.total) }}</span></div>
        </div>
      </div>

      <button type="button" class="w-full py-2.5 rounded-xl border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-sm font-semibold bg-amber-50 dark:bg-amber-900/20" @click="abrirNoCompro">
        El cliente no compró hoy
      </button>
    </template>

    <!-- Barra fija de confirmación -->
    <div v-if="cliente && !pedidoConfirmado" class="fixed bottom-0 left-0 right-0 z-20 bg-white/95 dark:bg-slate-900/95 border-t border-slate-200 dark:border-slate-800 px-3 py-2 flex items-center gap-2">
      <div class="min-w-0 flex-1">
        <p class="text-[10px] text-slate-400 uppercase">Total del pedido</p>
        <p class="text-lg font-mono-data font-bold text-slate-900 dark:text-white truncate">{{ fc(pedido?.total) }}</p>
      </div>
      <button
        type="button"
        class="px-4 py-3 rounded-xl bg-emerald-600 text-white text-sm font-bold disabled:opacity-50"
        :disabled="!pedido?.items?.length || confirmando"
        @click="confirmarFlow"
      >
        <i :class="confirmando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>
        {{ confirmando ? 'Confirmando…' : 'Confirmar' }}
      </button>
    </div>

    <!-- Modal warnings -->
    <div v-if="showWarnings" class="fixed inset-0 z-30 bg-black/50 flex items-end sm:items-center justify-center p-3">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <div class="flex items-center gap-2 text-amber-600">
          <i class="fa-solid fa-triangle-exclamation"></i>
          <h2 class="font-bold text-sm">Revisar antes de confirmar</h2>
        </div>
        <ul class="space-y-1.5 max-h-[40vh] overflow-y-auto">
          <li v-for="(w, i) in warnings" :key="i" class="text-xs text-slate-600 dark:text-slate-300 rounded-lg bg-amber-50 dark:bg-amber-900/20 p-2">{{ w }}</li>
        </ul>
        <div class="flex gap-2">
          <button type="button" class="flex-1 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-600 dark:text-slate-300" @click="showWarnings = false">Volver</button>
          <button type="button" class="flex-1 py-2 rounded-lg bg-emerald-600 text-white text-sm font-bold" :disabled="confirmando" @click="doConfirmar">Confirmar igual</button>
        </div>
      </div>
    </div>

    <!-- Modal no compró -->
    <div v-if="showNoCompro" class="fixed inset-0 z-30 bg-black/50 flex items-end sm:items-center justify-center p-3">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">¿Por qué no compró?</h2>
        <select v-model="motivoNoCompra" class="w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
          <option value="sin_plata">Sin plata</option>
          <option value="sin_espacio">Sin espacio</option>
          <option value="precio_alto">Precio alto</option>
          <option value="cerrado">Cerrado</option>
          <option value="ausente">Ausente</option>
          <option value="otro">Otro</option>
        </select>
        <textarea
          v-model="motivoTexto"
          rows="2"
          placeholder="Detalle (opcional)"
          class="w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
        ></textarea>
        <div class="flex gap-2">
          <button type="button" class="flex-1 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-600 dark:text-slate-300" @click="showNoCompro = false">Cancelar</button>
          <button type="button" class="flex-1 py-2 rounded-lg bg-amber-600 text-white text-sm font-bold" @click="registrarNoCompro">Registrar</button>
        </div>
      </div>
    </div>

    <!-- Éxito -->
    <div v-if="pedidoConfirmado" class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded-2xl p-6 text-center space-y-3">
      <i class="fa-solid fa-circle-check text-4xl text-emerald-500"></i>
      <p class="font-bold text-slate-800 dark:text-slate-100">Pedido confirmado</p>
      <button type="button" class="px-4 py-2 rounded-lg bg-brand-600 text-white text-sm font-semibold" @click="nuevoPedido">Tomar otro pedido</button>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const cliente = ref(null)
const clientes = ref([])
const busquedaCliente = ref('')
const pedido = ref(null)
const condicionPago = ref('CONTRA_ENTREGA')
const catalogo = ref([])
const search = ref('')
const confirmando = ref(false)
const showWarnings = ref(false)
const warnings = ref([])
const showNoCompro = ref(false)
const motivoNoCompra = ref('sin_plata')
const motivoTexto = ref('')
const pedidoConfirmado = ref(false)

const unidades = reactive({})
const cantidades = reactive({})

const clientesFiltrados = computed(() => {
  const q = busquedaCliente.value.trim().toLowerCase()
  if (!q) return clientes.value
  return clientes.value.filter(c =>
    (c.nombre || '').toLowerCase().includes(q) ||
    String(c.numero_documento || '').toLowerCase().includes(q)
  )
})

function _lista(resp) {
  return Array.isArray(resp) ? resp : (resp?.data || [])
}
function _obj(resp) {
  return resp?.data && !Array.isArray(resp.data) ? resp.data : resp
}

function unidadDe(id) { return unidades[id] || 'unidad' }
function setUnidad(id, u) { unidades[id] = u }
function cantidadDe(id) {
  if (cantidades[id] == null) cantidades[id] = 1
  return cantidades[id]
}
function setCantidad(id, valor) {
  const numero = Number(valor)
  cantidades[id] = Number.isFinite(numero) && numero > 0 ? numero : 1
}

async function cargarClientes() {
  try {
    const resp = await api.get('/api/clientes', { page_size: 200 })
    clientes.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los clientes')
  }
}

async function elegirCliente(c) {
  cliente.value = c
  condicionPago.value = c.condicion_pago || 'CONTRA_ENTREGA'
  await crearBorrador()
  await cargarCatalogo()
}

function cambiarCliente() {
  cliente.value = null
  pedido.value = null
  catalogo.value = []
}

async function crearBorrador() {
  try {
    const resp = await api.post('/api/pedidos', {
      cliente_id: cliente.value.id,
      condicion_pago: condicionPago.value,
    })
    pedido.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo crear el pedido')
  }
}

async function cargarCatalogo() {
  if (!cliente.value) return
  try {
    const params = { cliente_id: cliente.value.id }
    if (search.value.trim()) params.search = search.value.trim()
    const resp = await api.get('/api/pedidos/catalogo', params)
    catalogo.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo cargar el catálogo')
  }
}

async function agregar(producto) {
  if (!pedido.value) await crearBorrador()
  const cantidad = Number(cantidadDe(producto.id)) || 1
  try {
    const resp = await api.post(`/api/pedidos/${pedido.value.id}/items`, {
      producto_id: producto.id,
      cantidad,
      unidad_pedido: unidadDe(producto.id),
    })
    pedido.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo agregar el producto')
  }
}

async function cambiarCantidad(item, cantidad) {
  if (cantidad <= 0) { await quitar(item); return }
  try {
    const resp = await api.put(`/api/pedidos/items/${item.id}`, { cantidad })
    pedido.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo actualizar')
  }
}

async function quitar(item) {
  try {
    const resp = await api.delete(`/api/pedidos/items/${item.id}`)
    pedido.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo quitar el ítem')
  }
}

async function cambiarCondicion() {
  if (!pedido.value) return
  try {
    const resp = await api.put(`/api/pedidos/${pedido.value.id}`, { condicion_pago: condicionPago.value })
    pedido.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo cambiar la condición')
  }
}

function _ubicacion() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) { resolve({}); return }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => resolve({}),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    )
  })
}

async function confirmarFlow() {
  if (!pedido.value) return
  confirmando.value = true
  try {
    const resp = await api.get(`/api/pedidos/${pedido.value.id}/previsualizar`)
    warnings.value = _obj(resp)?.warnings || []
    if (warnings.value.length) {
      showWarnings.value = true
    } else {
      await doConfirmar()
    }
  } catch (e) {
    toast.error(e?.message || 'No se pudo previsualizar')
  } finally {
    confirmando.value = false
  }
}

async function doConfirmar() {
  confirmando.value = true
  try {
    const coords = await _ubicacion()
    const resp = await api.post(`/api/pedidos/${pedido.value.id}/confirmar`, coords)
    pedido.value = _obj(resp)?.pedido || pedido.value
    showWarnings.value = false
    pedidoConfirmado.value = true
    toast.success(`Pedido ${pedido.value.numero} confirmado`)
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo confirmar el pedido')
  } finally {
    confirmando.value = false
  }
}

function abrirNoCompro() {
  motivoNoCompra.value = 'sin_plata'
  motivoTexto.value = ''
  showNoCompro.value = true
}

async function registrarNoCompro() {
  try {
    const coords = await _ubicacion()
    await api.post('/api/pedidos/visitas', {
      cliente_id: cliente.value.id,
      resultado: 'NO_COMPRO',
      motivo_no_compra: [motivoNoCompra.value, motivoTexto.value].filter(Boolean).join(': '),
      ...coords,
    })
    toast.success('Visita registrada')
    showNoCompro.value = false
    if (pedido.value) {
      try { await api.post(`/api/pedidos/${pedido.value.id}/anular`, { motivo: 'no compró' }) } catch { /* ya no aplica */ }
    }
    router.push('/clientes')
  } catch (e) {
    toast.error(e?.message || 'No se pudo registrar la visita')
  }
}

function nuevoPedido() {
  pedidoConfirmado.value = false
  pedido.value = null
  cliente.value = null
  catalogo.value = []
  cargarClientes()
}

function volver() {
  router.back()
}

onMounted(async () => {
  const clienteId = route.query.cliente_id
  if (clienteId) {
    try {
      const resp = await api.get(`/api/clientes/${clienteId}`)
      const c = _obj(resp)
      await elegirCliente(c)
      return
    } catch {
      toast.warning('No se pudo cargar el cliente indicado')
    }
  }
  await cargarClientes()
})
</script>
