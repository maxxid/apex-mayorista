<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc, formatDateShort as fd } from '@/composables/useUtils'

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
    { estado: 'ANULADO', label: 'Anular pedido', icon: 'fa-ban', danger: true },
  ],
  CONFIRMADO: [
    { estado: 'PREPARADO', label: 'Marcar preparado', icon: 'fa-box-open' },
    { estado: 'ANULADO', label: 'Anular pedido', icon: 'fa-ban', danger: true },
  ],
  PREPARADO: [
    { estado: 'CONFIRMADO', label: 'Volver a confirmado', icon: 'fa-rotate-left' },
    { estado: 'ANULADO', label: 'Anular pedido', icon: 'fa-ban', danger: true },
  ],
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

// Estado de interacción
const arrastrando = ref(null)
const dragOver = ref(null)
const menuId = ref(null)
const ejecutando = ref(false)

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
  return ESTADO_META[estado] ? estado.replace('_', ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase()) : estado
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

async function cargar(silencioso = false) {
  if (silencioso) actualizando.value = true
  else cargando.value = true
  try {
    const params = { filtro: filtro.value }
    if (zonaId.value) params.zona_id = zonaId.value
    if (search.value.trim()) params.search = search.value.trim()
    const resp = await api.get('/api/pedidos/pipeline', params)
    const data = _data(resp)
    columnas.value = data?.columnas || []
    resumen.value = { ...resumen.value, ...(data?.resumen || {}) }
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo cargar el pipeline')
  } finally {
    cargando.value = false
    actualizando.value = false
  }
}

async function cargarZonas() {
  try {
    const r = await api.get('/api/zonas', { solo_activas: true })
    zonas.value = Array.isArray(r) ? r : (r?.data || [])
  } catch { /* el filtro de zona es opcional */ }
}

function cerrarMenu() {
  menuId.value = null
}

function toggleMenu(e, id) {
  e.stopPropagation()
  menuId.value = menuId.value === id ? null : id
}

function onDragStart(e, pedido, estado) {
  if (!movimientos(estado).length) {
    e.preventDefault()
    return
  }
  arrastrando.value = { pedido, estado }
  menuId.value = null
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

async function intentarMover(pedido, destino) {
  if (!pedido || pedido.estado === destino) return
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

function irAHojaRuta() {
  cerrarDetalle()
  router.push('/hoja-ruta')
}

const movimientosDetalle = computed(() => detalle.value ? movimientos(detalle.value.estado) : [])
const mostrarLinkHojaRuta = computed(() =>
  detalle.value && ['EN_RUTA', 'REPROGRAMADO', 'ENTREGADO', 'RECHAZADO'].includes(detalle.value.estado)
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
  cargarZonas()
  cargar()
})

onUnmounted(() => {
  clearTimeout(searchTimer)
  document.removeEventListener('click', cerrarMenu)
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
          Arrastrá un pedido para cambiar de etapa o usá el menú de la tarjeta.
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
      <div v-for="i in 4" :key="i" class="w-[280px] shrink-0 space-y-2">
        <div class="h-10 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
        <div v-for="j in 2" :key="j" class="h-28 rounded-2xl bg-slate-200/60 dark:bg-slate-800/60 animate-pulse"></div>
      </div>
    </div>

    <!-- Tablero -->
    <div
      v-else
      class="flex gap-3 overflow-x-auto pb-4 -mx-1 px-1 snap-x scroll-smooth"
    >
      <section
        v-for="col in columnas"
        :key="col.estado"
        class="w-[282px] sm:w-[296px] shrink-0 snap-start rounded-2xl border bg-slate-100/70 dark:bg-slate-900/50 p-2.5 transition-all"
        :class="dragOver === col.estado
          ? (arrastrando && puedeMover(arrastrando.estado, col.estado)
            ? 'border-brand-500 ring-2 ring-brand-500/30 bg-brand-50/50 dark:bg-brand-900/10'
            : 'border-rose-400 ring-2 ring-rose-400/20')
          : 'border-slate-200/80 dark:border-slate-800'"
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
        </header>
        <p v-if="col.total > 0" class="px-1 -mt-1 mb-2 text-[10px] font-mono-data text-slate-400">
          {{ fc(col.total) }}
        </p>

        <!-- Cards -->
        <div class="space-y-2 min-h-[70px]">
          <p v-if="!col.pedidos.length" class="text-[11px] text-slate-400 text-center py-6 rounded-xl border border-dashed border-slate-200 dark:border-slate-800">
            Sin pedidos
          </p>

          <article
            v-for="p in col.pedidos"
            :key="p.id"
            class="relative rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 shadow-sm transition-all hover:border-brand-300 dark:hover:border-brand-700 hover:shadow-md"
            :class="[
              movimientos(p.estado).length ? 'cursor-grab active:cursor-grabbing' : 'cursor-pointer',
              arrastrando?.pedido?.id === p.id ? 'opacity-50 scale-[0.98]' : '',
            ]"
            :draggable="movimientos(p.estado).length > 0"
            @click="abrirDetalle(p)"
            @dragstart="onDragStart($event, p, p.estado)"
            @dragend="onDragEnd"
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
      </section>
    </div>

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

            <div v-else class="flex-1 overflow-y-auto p-4 space-y-4">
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

    <!-- Modal anular -->
    <Teleport to="body">
      <div v-if="showAnular" class="fixed inset-0 z-[60] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="cerrarAnular">
        <div class="w-full max-w-sm rounded-3xl bg-white dark:bg-slate-900 shadow-2xl p-5 space-y-3">
          <div class="flex items-center gap-2">
            <h2 class="font-bold text-sm text-slate-900 dark:text-white flex-1">Anular pedido</h2>
            <button type="button" aria-label="Cerrar" class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600" @click="cerrarAnular">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400">
            Se anula <b class="font-mono-data text-slate-700 dark:text-slate-200">{{ anularTarget?.numero }}</b> de {{ anularTarget?.cliente_nombre }}. El comprometido de stock se libera.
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
              Anular pedido
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
