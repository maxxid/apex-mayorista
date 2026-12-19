<script setup>
import { computed } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  cliente: { type: Object, default: null },
  compact: { type: Boolean, default: false },
})

defineEmits(['elegir', 'cobrar-saldo', 'info'])

const PALETA = [
  'bg-brand-100 text-brand-700 dark:bg-brand-900/50 dark:text-brand-300',
  'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
  'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300',
  'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300',
]

const color = computed(() => PALETA[(props.cliente?.id || 0) % PALETA.length])
const inicial = computed(() => (props.cliente?.nombre || '?').trim().charAt(0).toUpperCase())

const saldo = computed(() => Number(props.cliente?.saldo_cta_corriente || 0))
const limite = computed(() => Number(props.cliente?.limite_credito || 0))
const usoCredito = computed(() => {
  if (!limite.value) return null
  const ratio = saldo.value / limite.value
  if (ratio > 0.9) return 'text-red-600 dark:text-red-400'
  if (ratio >= 0.5) return 'text-amber-600 dark:text-amber-400'
  return 'text-emerald-600 dark:text-emerald-400'
})
</script>

<template>
  <!-- Sin cliente -->
  <button
    v-if="!cliente"
    type="button"
    class="w-full flex items-center gap-2.5 rounded-2xl border-2 border-dashed border-brand-300 dark:border-brand-800 bg-brand-50/70 dark:bg-brand-900/20 px-3 py-2.5 text-brand-700 dark:text-brand-300 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 transition-colors hover:bg-brand-50 dark:hover:bg-brand-900/30"
    @click="$emit('elegir')"
  >
    <i class="fa-solid fa-user-plus text-sm"></i>
    <span class="min-w-0 flex-1 text-left text-xs font-bold truncate">Elegir cliente para vender con su lista de precios</span>
    <i class="fa-solid fa-chevron-right text-[10px] opacity-60"></i>
  </button>

  <!-- Con cliente -->
  <div v-else class="w-full flex items-stretch gap-1.5">
    <div
      class="min-w-0 flex-1 flex items-center gap-2.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 px-2.5 shadow-sm transition-colors hover:border-brand-300 dark:hover:border-brand-700"
      :class="compact ? 'py-1.5' : 'py-2'"
    >
      <button
        type="button"
        class="relative w-9 h-9 shrink-0 rounded-full flex items-center justify-center text-sm font-bold outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 hover:ring-2 hover:ring-brand-400/60 active:scale-95 transition"
        :class="color"
        :title="`Ver info de ${cliente.nombre || 'el cliente'}`"
        :aria-label="`Ver información de ${cliente.nombre || 'el cliente'}`"
        @click="$emit('info')"
      >
        {{ inicial }}
        <span class="pointer-events-none absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full bg-slate-800 dark:bg-slate-100 text-white dark:text-slate-900 flex items-center justify-center ring-2 ring-white dark:ring-slate-900 text-[7px]">
          <i class="fa-solid fa-info"></i>
        </span>
      </button>
      <button
        type="button"
        class="min-w-0 flex-1 text-left outline-none rounded-lg focus-visible:ring-2 focus-visible:ring-brand-500/40"
        title="Cambiar cliente"
        @click="$emit('elegir')"
      >
        <span class="flex items-center gap-1.5">
          <span class="text-sm font-bold text-slate-900 dark:text-white truncate">{{ cliente.nombre }}</span>
          <span v-if="cliente.codigo_cliente" class="shrink-0 text-[10px] font-mono-data text-slate-400">{{ cliente.codigo_cliente }}</span>
        </span>
        <span class="flex items-center gap-1 text-[10px] text-slate-500 dark:text-slate-400 truncate">
          <span class="truncate">{{ cliente.zona_nombre || cliente.subzona_nombre || 'Sin zona' }}</span>
          <span v-if="cliente.lista_precio_nombre" class="shrink-0">· {{ cliente.lista_precio_nombre }}</span>
          <span v-if="saldo > 0" class="shrink-0 font-semibold" :class="usoCredito || 'text-rose-600 dark:text-rose-400'">
            · Saldo {{ fc(saldo) }}
          </span>
        </span>
      </button>
      <button
        type="button"
        class="shrink-0 text-[11px] font-bold text-brand-600 dark:text-brand-400 bg-brand-50 dark:bg-brand-900/30 px-2 py-1 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-colors"
        @click="$emit('elegir')"
      >
        Cambiar
      </button>
    </div>
    <button
      v-if="saldo > 0"
      type="button"
      class="shrink-0 flex items-center gap-1 rounded-2xl bg-emerald-50 dark:bg-emerald-900/30 border border-emerald-200 dark:border-emerald-800 px-2.5 text-emerald-700 dark:text-emerald-300 text-[11px] font-bold hover:bg-emerald-100 dark:hover:bg-emerald-900/50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40 whitespace-nowrap"
      :title="`Cobrar saldo pendiente ${fc(saldo)}`"
      :aria-label="`Cobrar saldo pendiente ${fc(saldo)}`"
      @click="$emit('cobrar-saldo')"
    >
      <i class="fa-solid fa-hand-holding-dollar"></i>
      <span>{{ compact ? 'Cobrar' : 'Cobrar saldo' }}</span>
    </button>
  </div>
</template>
