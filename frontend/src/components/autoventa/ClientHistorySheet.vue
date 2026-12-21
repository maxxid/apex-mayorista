<script setup>
import { computed, ref, watch } from 'vue'
import api from '@/services/api'
import { useScrollLock } from '@/composables/useScrollLock'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close'])
useScrollLock(() => props.open)

const datos = ref(null)
const cargando = ref(false)
const errorMsg = ref('')
const aviso = ref('')
const expandidos = ref(new Set())

const esLocal = computed(() =>
  props.cliente?.offline === true || String(props.cliente?.id || '').startsWith('local-')
)
const clienteId = computed(() => Number(props.cliente?.id))
const pedidos = computed(() => Array.isArray(datos.value?.pedidos) ? datos.value.pedidos : [])
const resumen = computed(() => datos.value?.resumen || {})
const topProductos = computed(() => Array.isArray(datos.value?.top_productos) ? datos.value.top_productos : [])

const ESTADO_CLASES = {
  BORRADOR: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  ENTREGADO: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  CONFIRMADO: 'bg-brand-100 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300',
  PREPARADO: 'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
  EN_RUTA: 'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
  REPROGRAMADO: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  RECHAZADO: 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300',
  ANULADO: 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400',
}
const ESTADO_LABELS = {
  BORRADOR: 'Nuevo',
  ENTREGADO: 'Entregado',
  CONFIRMADO: 'Confirmado',
  PREPARADO: 'Preparado',
  EN_RUTA: 'En ruta',
  REPROGRAMADO: 'Reprogramado',
  RECHAZADO: 'Rechazado',
  ANULADO: 'Anulado',
}
const CONDICION_LABELS = {
  CONTRA_ENTREGA: 'Contra entrega',
  CUENTA_CORRIENTE: 'Cta. corriente',
  ANTICIPADO: 'Anticipado',
}

function estadoLabel(estado) {
  const k = String(estado || '').toUpperCase()
  return ESTADO_LABELS[k] || estado || '—'
}

function estadoClass(estado) {
  const k = String(estado || '').toUpperCase()
  return ESTADO_CLASES[k] || 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
}

function condicionLabel(valor) {
  const k = String(valor || '').toUpperCase()
  return CONDICION_LABELS[k] || valor || ''
}

function origenLabel(valor) {
  const v = String(valor || '').trim()
  if (!v) return ''
  if (v.toUpperCase() === 'AUTOVENTA') return 'Autoventa'
  if (v.toUpperCase() === 'PREVENTA') return 'Preventa'
  return v
}

function fmtCantidad(valor) {
  const n = Number(valor) || 0
  return Number.isInteger(n)
    ? String(n)
    : n.toLocaleString('es-AR', { maximumFractionDigits: 2 })
}

function fmtFecha(valor) {
  if (!valor) return '—'
  try {
    const d = new Date(valor)
    if (Number.isNaN(d.getTime())) return '—'
    return d.toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: '2-digit' })
  } catch {
    return '—'
  }
}

function togglePedido(id) {
  const next = new Set(expandidos.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandidos.value = next
}

async function cargarHistorial() {
  errorMsg.value = ''
  aviso.value = ''
  datos.value = null
  expandidos.value = new Set()
  if (!props.cliente) return
  if (esLocal.value) {
    aviso.value = 'Cliente creado sin conexión: el historial se podrá ver cuando se sincronice.'
    return
  }
  if (!props.online) {
    aviso.value = 'Sin conexión: no se puede cargar el historial de pedidos.'
    return
  }
  const id = clienteId.value
  if (!Number.isFinite(id) || id <= 0) {
    aviso.value = 'No se pudo identificar al cliente.'
    return
  }
  cargando.value = true
  try {
    const resp = await api.get(`/api/clientes/${id}/historial`, { limite: 50 })
    const data = resp?.data && !Array.isArray(resp.data) ? resp.data : resp
    if (data && typeof data === 'object' && !Array.isArray(data)) {
      datos.value = data
      const primero = Array.isArray(data.pedidos) && data.pedidos.length ? data.pedidos[0].id : null
      if (primero != null) expandidos.value = new Set([primero])
    }
  } catch (e) {
    errorMsg.value = e?.data?.detail || e?.message || 'No se pudo cargar el historial'
  } finally {
    cargando.value = false
  }
}

watch(() => props.open, (abierto) => {
  if (abierto) cargarHistorial()
}, { immediate: true })

watch(() => props.cliente?.id, (nuevo, viejo) => {
  if (props.open && nuevo !== viejo) cargarHistorial()
})
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 translate-y-6"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0 translate-y-6"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-[75] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        role="dialog"
        aria-modal="true"
        aria-label="Historial del cliente"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-md max-h-[92vh] bg-slate-100 dark:bg-slate-950 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden">
          <!-- Encabezado -->
          <header class="bg-white dark:bg-slate-900 px-4 pt-4 pb-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
            <span class="w-9 h-9 shrink-0 rounded-xl bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 flex items-center justify-center">
              <i class="fa-solid fa-clock-rotate-left text-sm"></i>
            </span>
            <div class="min-w-0 flex-1">
              <h2 class="font-display font-bold text-base text-slate-900 dark:text-white leading-tight">Historial</h2>
              <p class="text-[10px] text-slate-500 dark:text-slate-400 truncate">{{ cliente?.nombre }}</p>
            </div>
            <button
              type="button"
              aria-label="Cerrar historial"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="p-3 sm:p-4 space-y-3 overflow-y-auto overscroll-contain flex-1">
            <p
              v-if="aviso"
              class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300"
            >
              <i class="fa-solid fa-circle-info mr-1"></i>{{ aviso }}
            </p>

            <p v-if="cargando" class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-center text-[11px] text-slate-500 dark:text-slate-400">
              <i class="fa-solid fa-circle-notch animate-spin mr-1"></i>Cargando historial de pedidos…
            </p>

            <div
              v-if="errorMsg"
              class="rounded-2xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-900/20 p-3 space-y-2"
            >
              <p class="text-[11px] font-semibold text-rose-600 dark:text-rose-300">
                <i class="fa-solid fa-triangle-exclamation mr-1"></i>{{ errorMsg }}
              </p>
              <button
                type="button"
                class="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-[11px] font-bold hover:bg-rose-700 transition-colors"
                @click="cargarHistorial"
              >Reintentar</button>
            </div>

            <template v-if="datos">
              <!-- Resumen -->
              <div class="grid grid-cols-2 gap-2">
                <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
                  <p class="text-[9px] uppercase tracking-wider font-bold text-slate-400">Pedidos</p>
                  <p class="font-mono-data font-bold text-lg leading-tight text-slate-900 dark:text-white mt-0.5">{{ resumen.pedidos ?? 0 }}</p>
                  <p class="text-[10px] text-slate-400 mt-0.5">No anulados</p>
                </div>
                <div class="rounded-2xl border border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-900/20 p-3">
                  <p class="text-[9px] uppercase tracking-wider font-bold text-brand-500">Importe total</p>
                  <p class="font-mono-data font-bold text-lg leading-tight text-brand-700 dark:text-brand-300 mt-0.5">{{ fc(resumen.importe_total || 0) }}</p>
                  <p class="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">Promedio {{ fc(resumen.ticket_promedio || 0) }}</p>
                </div>
                <div class="col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2 min-w-0">
                    <i class="fa-regular fa-calendar text-slate-400 text-xs"></i>
                    <span class="text-[10px] uppercase tracking-wider font-bold text-slate-400">Último pedido</span>
                  </div>
                  <span class="text-xs font-bold font-mono-data text-slate-800 dark:text-slate-100">{{ fmtFecha(resumen.ultimo_pedido) }}</span>
                </div>
              </div>

              <!-- Productos más pedidos -->
              <section v-if="topProductos.length" class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2">
                <h3 class="text-[10px] uppercase tracking-wider font-bold text-slate-400">Más pedidos</h3>
                <div class="space-y-1.5">
                  <div
                    v-for="(tp, idx) in topProductos"
                    :key="tp.producto_id"
                    class="flex items-center gap-2"
                  >
                    <span class="w-5 h-5 shrink-0 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 text-[10px] font-bold flex items-center justify-center">{{ idx + 1 }}</span>
                    <span class="min-w-0 flex-1 text-xs font-semibold text-slate-700 dark:text-slate-200 truncate">{{ tp.producto_nombre }}</span>
                    <span class="shrink-0 text-[10px] text-slate-400 whitespace-nowrap">
                      {{ tp.pedidos }} pedido{{ tp.pedidos === 1 ? '' : 's' }} · <strong class="font-mono-data text-slate-600 dark:text-slate-300">{{ fc(tp.importe) }}</strong>
                    </span>
                  </div>
                </div>
              </section>

              <!-- Pedidos -->
              <div class="space-y-2">
                <div class="flex items-center justify-between gap-2 px-0.5">
                  <h3 class="text-[10px] uppercase tracking-wider font-bold text-slate-500 dark:text-slate-400">
                    Pedidos
                    <span class="text-slate-400 font-mono-data">· {{ datos.total_historial ?? pedidos.length }}</span>
                  </h3>
                </div>

                <p
                  v-if="!pedidos.length"
                  class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-center text-[11px] text-slate-500 dark:text-slate-400"
                >
                  <i class="fa-solid fa-receipt mr-1"></i>Sin pedidos registrados.
                </p>

                <div
                  v-for="p in pedidos"
                  :key="p.id"
                  class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden"
                >
                  <button
                    type="button"
                    class="w-full flex items-start gap-2.5 p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    :aria-expanded="expandidos.has(p.id)"
                    @click="togglePedido(p.id)"
                  >
                    <div class="min-w-0 flex-1">
                      <p class="flex items-center gap-1.5 flex-wrap">
                        <span class="font-mono-data text-xs font-bold text-brand-600 dark:text-brand-400">{{ p.numero }}</span>
                        <span class="text-[8px] uppercase tracking-wide px-1.5 py-0.5 rounded font-bold" :class="estadoClass(p.estado)">
                          {{ estadoLabel(p.estado) }}
                        </span>
                      </p>
                      <p class="text-[10px] text-slate-500 dark:text-slate-400 mt-1">
                        <i class="fa-regular fa-calendar mr-1"></i>{{ fmtFecha(p.fecha_pedido || p.fecha) }}<template v-if="p.fecha_entrega"> · entrega {{ fmtFecha(p.fecha_entrega) }}</template>
                      </p>
                      <p class="text-[10px] text-slate-400 mt-0.5 truncate">
                        <template v-if="origenLabel(p.origen)">{{ origenLabel(p.origen) }}</template>
                        <template v-if="origenLabel(p.origen) && condicionLabel(p.condicion_pago)"> · </template>
                        <template v-if="condicionLabel(p.condicion_pago)">{{ condicionLabel(p.condicion_pago) }}</template>
                        · {{ (p.items || []).length }} ítem{{ (p.items || []).length === 1 ? '' : 's' }}
                      </p>
                    </div>
                    <div class="text-right shrink-0">
                      <p class="font-mono-data font-bold text-sm text-slate-900 dark:text-white">{{ fc(p.total) }}</p>
                      <i class="fa-solid fa-chevron-down text-[9px] text-slate-300 transition-transform inline-block mt-1.5" :class="{ 'rotate-180': expandidos.has(p.id) }"></i>
                    </div>
                  </button>

                  <div v-if="expandidos.has(p.id)" class="border-t border-slate-100 dark:border-slate-800 px-3 py-2.5 space-y-2">
                    <div class="space-y-1.5">
                      <div
                        v-for="(it, idx) in p.items"
                        :key="`${p.id}-${idx}`"
                        class="flex items-start justify-between gap-2 text-[11px]"
                      >
                        <div class="min-w-0">
                          <p class="font-semibold text-slate-700 dark:text-slate-200 leading-snug break-words">
                            {{ it.producto_nombre }}
                            <span v-if="it.es_bonificacion" class="ml-1 text-[8px] uppercase font-bold text-emerald-600 dark:text-emerald-400">Bonificado</span>
                          </p>
                          <p class="text-[10px] text-slate-400 leading-tight">
                            {{ fmtCantidad(it.cantidad) }} {{ it.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }} × {{ fc(it.precio_unitario) }}
                            <span v-if="Number(it.descuento) > 0" class="ml-1 text-amber-600 dark:text-amber-400">Desc. {{ fc(it.descuento) }}</span>
                          </p>
                        </div>
                        <span class="shrink-0 font-mono-data text-slate-600 dark:text-slate-300">{{ fc(it.subtotal) }}</span>
                      </div>
                    </div>
                    <div class="border-t border-slate-100 dark:border-slate-800 pt-1.5 space-y-0.5 text-[10px]">
                      <div class="flex justify-between text-slate-500 dark:text-slate-400">
                        <span>Subtotal</span>
                        <span class="font-mono-data">{{ fc(p.subtotal) }}</span>
                      </div>
                      <div v-if="Number(p.descuento) > 0" class="flex justify-between text-emerald-600 dark:text-emerald-400">
                        <span>Descuento</span>
                        <span class="font-mono-data">-{{ fc(p.descuento) }}</span>
                      </div>
                      <div class="flex justify-between text-[11px] font-bold text-slate-900 dark:text-white">
                        <span>Total</span>
                        <span class="font-mono-data">{{ fc(p.total) }}</span>
                      </div>
                    </div>
                  </div>
                </div>

                <p v-if="datos.hay_mas" class="text-center text-[10px] text-slate-400 pt-1">
                  Mostrando los últimos {{ pedidos.length }} pedidos de {{ datos.total_historial }}.
                </p>
              </div>
            </template>
          </div>

          <footer class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:pb-3">
            <button
              type="button"
              class="w-full py-2.5 rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-bold hover:bg-slate-800 dark:hover:bg-white transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              Cerrar
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
