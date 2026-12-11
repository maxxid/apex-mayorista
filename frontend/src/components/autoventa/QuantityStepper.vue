<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Number, default: 0 },
  min: { type: Number, default: 0 },
  size: { type: String, default: 'md' }, // sm | md
})

const emit = defineEmits(['update:modelValue'])

const sizeClass = computed(() => props.size === 'sm'
  ? { wrap: 'h-8', btn: 'w-8 h-8 text-sm', num: 'min-w-[2rem] text-[13px]' }
  : { wrap: 'h-10', btn: 'w-10 h-10 text-base', num: 'min-w-[2.5rem] text-sm' })

const fmt = computed(() =>
  Number(props.modelValue || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })
)

function set(v) {
  const n = Math.max(props.min, Math.round((Number(v) || 0) * 100) / 100)
  emit('update:modelValue', n)
}
</script>

<template>
  <div
    class="inline-flex items-stretch overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
    :class="sizeClass.wrap"
  >
    <button
      type="button"
      aria-label="Quitar uno"
      class="flex items-center justify-center font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-30 disabled:hover:bg-transparent transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
      :class="sizeClass.btn"
      :disabled="modelValue <= min"
      @click="set(modelValue - 1)"
    >
      <i class="fa-solid fa-minus text-[11px]"></i>
    </button>
    <span
      class="flex items-center justify-center font-mono-data font-bold text-slate-900 dark:text-white select-none"
      :class="sizeClass.num"
    >{{ fmt }}</span>
    <button
      type="button"
      aria-label="Agregar uno"
      class="flex items-center justify-center font-bold text-white bg-brand-600 hover:bg-brand-700 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
      :class="sizeClass.btn"
      @click="set(modelValue + 1)"
    >
      <i class="fa-solid fa-plus text-[11px]"></i>
    </button>
  </div>
</template>
