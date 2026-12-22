<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const props = defineProps({
  // { id, label, valor, texto, detalle }
  filas: { type: Array, default: () => [] },
  clickable: { type: Boolean, default: false },
})
const emit = defineEmits(['select'])

const visible = ref(false)
let timer = null
onMounted(() => { timer = setTimeout(() => { visible.value = true }, 60) })
onUnmounted(() => clearTimeout(timer))

const maximo = computed(() => Math.max(...props.filas.map((f) => f.valor || 0), 1))

function ancho(valor) {
  if (!visible.value || !valor) return '0%'
  return `${Math.max((valor / maximo.value) * 100, 1.5)}%`
}
</script>

<template>
  <TransitionGroup name="barras" tag="ul" class="relative space-y-1">
    <li v-for="(f, i) in filas" :key="f.id">
      <component
        :is="clickable ? 'button' : 'div'"
        :type="clickable ? 'button' : undefined"
        class="block w-full text-left rounded-lg px-2 py-2 -mx-2 transition-colors outline-none"
        :class="clickable ? 'hover:bg-slate-50 dark:hover:bg-slate-800/60 focus-visible:ring-2 focus-visible:ring-brand-500/50' : ''"
        style="width: calc(100% + 1rem)"
        @click="clickable && emit('select', f)"
      >
        <span class="flex items-baseline justify-between gap-3">
          <span class="text-sm font-medium text-slate-800 dark:text-slate-100 truncate">{{ f.label }}</span>
          <span class="text-sm font-semibold tabular-nums text-slate-900 dark:text-white whitespace-nowrap">{{ f.texto }}</span>
        </span>
        <span class="block h-2 mt-1.5 rounded-r bg-slate-100 dark:bg-slate-800">
          <span
            class="block h-full rounded-r bg-brand-600 dark:bg-brand-400 transition-[width] duration-500 ease-out-expo"
            :style="{ width: ancho(f.valor), transitionDelay: `${i * 40}ms` }"
          ></span>
        </span>
        <span v-if="f.detalle" class="block mt-1 text-xs text-slate-500 dark:text-slate-400">{{ f.detalle }}</span>
      </component>
    </li>
  </TransitionGroup>
</template>

<style scoped>
.barras-move,
.barras-enter-active,
.barras-leave-active {
  transition: transform 400ms cubic-bezier(0.16, 1, 0.3, 1), opacity 250ms ease;
}
.barras-enter-from,
.barras-leave-to {
  opacity: 0;
}
.barras-leave-active {
  position: absolute;
  width: 100%;
}
</style>
