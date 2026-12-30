<template>
  <div class="space-y-4 max-w-3xl mx-auto">
    <div class="flex items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900 dark:text-white">Pedidos colgados</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400">Confirmados hace más de N días sin entregar.</p>
      </div>
      <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
        Días
        <input
          v-model.number="dias"
          type="number"
          min="1"
          class="ml-1 w-16 px-2 py-1.5 text-sm text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
          @change="cargar"
        />
      </label>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <button type="button" class="px-3 py-2 rounded-lg bg-slate-800 text-white text-xs font-semibold" @click="cargar">
        <i class="fa-solid fa-rotate"></i> Actualizar
      </button>
      <button type="button" class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="alternarTodos">
        {{ todosSeleccionados ? 'Deseleccionar' : 'Seleccionar todos' }}
      </button>
      <button
        type="button"
        class="px-3 py-2 rounded-lg bg-red-600 text-white text-xs font-bold disabled:opacity-50"
        :disabled="!seleccionados.length || anulando"
        @click="anularSeleccionados"
      >
        <i :class="anulando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-ban'"></i>
        Anular seleccionados ({{ seleccionados.length }})
      </button>
    </div>

    <div class="space-y-2">
      <label
        v-for="p in pedidos"
        :key="p.id"
        class="flex items-center gap-3 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-3"
      >
        <input v-model="seleccionados" type="checkbox" :value="p.id" class="rounded border-slate-300" />
        <div class="min-w-0 flex-1">
          <p class="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">
            {{ p.numero }} · {{ p.cliente_nombre || 'Sin cliente' }}
          </p>
          <p class="text-[11px] text-slate-400">
            {{ fechaCorta(p.fecha_pedido) }} · {{ p.estado }}
          </p>
        </div>
        <span class="text-sm font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</span>
      </label>
      <p v-if="!pedidos.length" class="text-center text-sm text-slate-400 py-10">No hay pedidos colgados.</p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { confirmar } from '@/composables/useConfirmar'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()
const dias = ref(7)
const pedidos = ref([])
const seleccionados = ref([])
const anulando = ref(false)

const todosSeleccionados = computed(() =>
  pedidos.value.length > 0 && seleccionados.value.length === pedidos.value.length
)

function _lista(resp) {
  return Array.isArray(resp) ? resp : (resp?.data || [])
}

function fechaCorta(iso) {
  if (!iso) return '—'
  return String(iso).slice(0, 10)
}

async function cargar() {
  try {
    const resp = await api.get('/api/pedidos/colgados', { dias: dias.value })
    pedidos.value = _lista(resp)
    seleccionados.value = []
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los pedidos')
  }
}

function alternarTodos() {
  seleccionados.value = todosSeleccionados.value ? [] : pedidos.value.map(p => p.id)
}

async function anularSeleccionados() {
  if (!seleccionados.value.length) return
  if (!await confirmar({
    titulo: seleccionados.value.length === 1 ? '¿Anular el pedido seleccionado?' : `¿Anular ${seleccionados.value.length} pedidos?`,
    texto: 'Se libera el stock comprometido.',
    aceptar: 'Anular pedidos',
    peligro: true,
  })) return
  anulando.value = true
  try {
    const resp = await api.post('/api/pedidos/colgados/anular', {
      ids: seleccionados.value,
      motivo: 'vencido por antigüedad',
    })
    toast.success(`${resp?.anulados ?? seleccionados.value.length} pedido(s) anulados`)
    await cargar()
  } catch (e) {
    toast.error(e?.message || 'No se pudieron anular')
  } finally {
    anulando.value = false
  }
}

onMounted(cargar)
</script>
