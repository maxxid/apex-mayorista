<script setup>
import { computed, ref, watch } from 'vue'

// Dos listas de clientes con solapa: se abre una por vez. Los títulos quedan
// siempre a la vista y solo se desplaza la lista abierta.
const props = defineProps({
  visitados: { type: Number, default: 0 },
  pendientes: { type: Number, default: 0 },
  buscando: { type: Boolean, default: false },
  cargando: { type: Boolean, default: false },
})
const emit = defineEmits(['scroll'])

const elegido = ref('pendientes')
const grupos = computed(() => [
  { key: 'visitados', titulo: 'Visitados esta semana', icono: 'fa-circle-check', total: props.visitados },
  { key: 'pendientes', titulo: 'Sin visitar', icono: 'fa-clock', total: props.pendientes },
])

// Al buscar, si lo que se busca está solo en la otra lista, se muestra esa.
const abierto = computed(() => {
  const actual = grupos.value.find(g => g.key === elegido.value)
  if (!actual) return ''
  if (props.buscando && !props.cargando && !actual.total) {
    return grupos.value.find(g => g.total)?.key || actual.key
  }
  return actual.key
})

watch(() => props.buscando, (busca) => {
  if (busca && !elegido.value) elegido.value = 'pendientes'
})

function alternar(key) {
  elegido.value = abierto.value === key ? '' : key
}
</script>

<template>
  <div class="flex flex-col gap-2 min-h-0">
    <section
      v-for="g in grupos"
      :key="g.key"
      class="flex flex-col rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden"
      :class="abierto === g.key ? 'min-h-0' : 'shrink-0'"
    >
      <h3 class="shrink-0">
        <button
          type="button"
          class="w-full min-h-[44px] px-3 flex items-center gap-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500/50"
          :aria-expanded="abierto === g.key"
          :aria-controls="`clientes-${g.key}`"
          @click="alternar(g.key)"
        >
          <i class="fa-solid text-sm" :class="[g.icono, g.key === 'visitados' ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400']"></i>
          <span class="flex-1 text-sm font-bold text-slate-800 dark:text-slate-100">{{ g.titulo }}</span>
          <span class="text-xs font-mono-data font-bold text-slate-500 dark:text-slate-400">{{ g.total }}</span>
          <i class="fa-solid fa-chevron-down text-xs text-slate-400 transition-transform" :class="abierto === g.key && 'rotate-180'"></i>
        </button>
      </h3>
      <div
        v-if="abierto === g.key"
        :id="`clientes-${g.key}`"
        class="min-h-0 overflow-y-auto overscroll-contain border-t border-slate-100 dark:border-slate-800"
        @scroll.passive="emit('scroll', $event, g.key)"
      >
        <slot :grupo="g.key" />
      </div>
    </section>
  </div>
</template>
