<script setup>
import { useBuscadorCodigo } from '@/composables/useBuscadorCodigo'

defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  // Muestra el botón con ícono de calculadora para buscar por código interno
  // con el teclado numérico (solo en el buscador de productos, no en clientes).
  calculadora: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])
const { campo, modoNumerico, alternarNumerico, alSalirCampo, limpiarCampo } = useBuscadorCodigo()

function borrar() {
  emit('update:modelValue', '')
  limpiarCampo()
  campo.value?.focus()
}
</script>

<template>
  <div class="flex items-center gap-2">
    <div class="relative flex-1 min-w-0">
      <i class="fa-solid fa-magnifying-glass absolute left-3.5 top-1/2 -translate-y-1/2 text-sm text-slate-400 pointer-events-none"></i>
      <input
        ref="campo" :value="modelValue" type="text"
        :inputmode="modoNumerico ? 'numeric' : 'search'"
        :pattern="modoNumerico ? '[0-9]*' : undefined"
        enterkeyhint="search" autocomplete="off"
        :placeholder="placeholder" :aria-label="placeholder"
        class="w-full h-11 pl-10 pr-11 text-base rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 placeholder:text-sm outline-none focus:border-brand-500"
        @input="emit('update:modelValue', $event.target.value)"
        @keydown.enter="$event.target.blur()"
        @blur="alSalirCampo"
      />
      <button
        v-if="modelValue" type="button" aria-label="Borrar búsqueda"
        class="absolute right-0 top-0 w-11 h-11 flex items-center justify-center text-slate-500 dark:text-slate-300"
        @click="borrar"
      ><span class="w-6 h-6 rounded-full bg-slate-200 dark:bg-slate-700 flex items-center justify-center"><i class="fa-solid fa-xmark text-xs"></i></span></button>
    </div>
    <button
      v-if="calculadora"
      type="button"
      aria-label="Buscar por código interno"
      title="Buscar por código interno (teclado numérico)"
      :aria-pressed="modoNumerico"
      class="shrink-0 w-11 h-11 rounded-xl border flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
      :class="modoNumerico
        ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300'
        : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-300 hover:text-slate-700 dark:hover:text-white'"
      @mousedown.prevent
      @click="alternarNumerico"
    >
      <i class="fa-solid fa-calculator"></i>
    </button>
  </div>
</template>
