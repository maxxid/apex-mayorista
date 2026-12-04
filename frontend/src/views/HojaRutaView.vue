<template>
  <div class="space-y-3 max-w-xl mx-auto pb-6">
    <div>
      <h1 class="text-lg font-bold text-slate-900 dark:text-white">Mi hoja de ruta</h1>
      <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ fecha }}</p>
    </div>

    <div v-if="repartos.length > 1" class="flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="r in repartos"
        :key="r.id"
        type="button"
        class="shrink-0 px-3 py-1.5 rounded-lg text-xs font-semibold border"
        :class="detalle?.id === r.id ? 'bg-brand-600 border-brand-600 text-white' : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
        @click="seleccionar(r)"
      >#{{ r.id }} · {{ r.zona_nombre || 'Sin zona' }}</button>
    </div>

    <div v-if="detalle" class="space-y-2">
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 flex items-center justify-between">
        <div>
          <p class="text-sm font-bold text-slate-800 dark:text-slate-100">Reparto #{{ detalle.id }}</p>
          <p class="text-[11px] text-slate-400">{{ detalle.paradas }} parada(s) · {{ detalle.zona_nombre || 'Sin zona' }}</p>
        </div>
        <span class="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300">{{ detalle.estado }}</span>
      </div>

      <div
        v-for="(p, idx) in detalle.pedidos"
        :key="p.pedido_id"
        class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2"
      >
        <div class="flex items-start gap-2">
          <span class="w-7 h-7 rounded-full bg-brand-600 text-white text-xs font-bold flex items-center justify-center shrink-0">{{ idx + 1 }}</span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-bold text-slate-800 dark:text-slate-100 truncate">{{ p.cliente_nombre }}</p>
            <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ p.direccion || 'Sin dirección' }}</p>
            <a v-if="p.telefono" :href="`tel:${p.telefono}`" class="text-[11px] text-brand-600 font-semibold">{{ p.telefono }}</a>
          </div>
          <span class="text-sm font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</span>
        </div>
        <div class="flex items-center gap-2">
          <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{{ p.numero }}</span>
          <span class="text-[10px] text-slate-400">{{ condicionLabel(p.condicion_pago) }}</span>
          <button type="button" class="ml-auto px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold" @click="ir(p)">
            <i class="fa-solid fa-diamond-turn-right mr-1"></i> Ir
          </button>
          <button type="button" class="px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-500" @click="irWaze(p)">Waze</button>
        </div>
      </div>

      <p v-if="!detalle.pedidos.length" class="text-center text-xs text-slate-400 py-8">Este reparto no tiene paradas.</p>
    </div>

    <div v-else-if="!cargando" class="text-center text-sm text-slate-400 py-12">
      No tenés repartos asignados para hoy.
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()
const fecha = new Date().toISOString().slice(0, 10)
const repartos = ref([])
const detalle = ref(null)
const cargando = ref(false)

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

function condicionLabel(c) {
  return { ANTICIPADO: 'Anticipado', CONTRA_ENTREGA: 'Contra entrega', CUENTA_CORRIENTE: 'Cta. cte.' }[c] || '—'
}

function destino(p) {
  if (p.lat != null && p.lng != null) return `${p.lat},${p.lng}`
  return p.direccion || ''
}

function ir(p) {
  const dest = destino(p)
  if (!dest) { toast.warning('Este cliente no tiene dirección ni coordenadas'); return }
  window.open(`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}`, '_blank')
}

function irWaze(p) {
  const dest = destino(p)
  if (!dest) { toast.warning('Este cliente no tiene dirección ni coordenadas'); return }
  window.open(`https://waze.com/ul?q=${encodeURIComponent(dest)}&navigate=yes`, '_blank')
}

async function seleccionar(r) {
  try {
    const resp = await api.get(`/api/repartos/${r.id}`)
    detalle.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el reparto')
  }
}

onMounted(async () => {
  cargando.value = true
  try {
    const resp = await api.get('/api/repartos', { fecha })
    repartos.value = _lista(resp)
    if (repartos.value.length) await seleccionar(repartos.value[0])
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los repartos')
  } finally {
    cargando.value = false
  }
})
</script>
