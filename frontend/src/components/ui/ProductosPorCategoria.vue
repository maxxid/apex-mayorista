<script setup>
import { nextTick, ref } from 'vue'

// Productos en solapas (habituales, categorías, todos): se abre una por vez.
// El título de la abierta queda fijo al desplazar, para cerrarla desde cualquier punto.
const props = defineProps({
  secciones: { type: Array, required: true }, // [{ key, label, n, icono, dot }]
  abierta: { type: String, default: '' },
  topFijo: { type: Number, default: 0 },
})
const emit = defineEmits(['alternar'])

const raiz = ref(null)

async function alternar(key) {
  emit('alternar', props.abierta === key ? '' : key)
  await nextTick()
  // Al cerrarse la anterior todo se corre: la tocada tiene que quedar a la vista.
  raiz.value?.querySelector(`[data-seccion="${key}"]`)?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <div ref="raiz" class="space-y-2">
    <section
      v-for="s in secciones"
      :key="s.key"
      :data-seccion="s.key"
      :style="{ scrollMarginTop: `${topFijo + 8}px` }"
    >
      <h3
        :class="abierta === s.key ? 'sticky z-20 bg-slate-50 dark:bg-slate-950 pb-2' : ''"
        :style="abierta === s.key ? { top: `${topFijo}px` } : null"
      >
        <button
          type="button"
          class="w-full min-h-[48px] px-3 flex items-center gap-2.5 text-left rounded-2xl border bg-white dark:bg-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500/50"
          :class="abierta === s.key
            ? 'border-brand-500 shadow-sm'
            : 'border-slate-200 dark:border-slate-800'"
          :aria-expanded="abierta === s.key"
          :aria-controls="`productos-${s.key}`"
          @click="alternar(s.key)"
        >
          <span class="w-4 shrink-0 flex justify-center">
            <i v-if="s.icono" class="fa-solid text-sm" :class="s.icono"></i>
            <span v-else class="w-2.5 h-2.5 rounded-full" :class="s.dot"></span>
          </span>
          <span class="flex-1 min-w-0 truncate text-sm font-bold text-slate-800 dark:text-slate-100">{{ s.label }}</span>
          <span v-if="s.n != null" class="text-xs font-mono-data font-bold text-slate-500 dark:text-slate-400">{{ s.n }}</span>
          <i class="fa-solid fa-chevron-down text-xs text-slate-400 transition-transform" :class="abierta === s.key && 'rotate-180'"></i>
        </button>
      </h3>
      <div v-if="abierta === s.key" :id="`productos-${s.key}`" class="pb-2">
        <slot :seccion="s.key" />
      </div>
    </section>
  </div>
</template>
