<script setup>
import { ref } from 'vue'

defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const campo = ref(null)

function borrar() {
  emit('update:modelValue', '')
  campo.value?.focus()
}
</script>

<template>
  <div class="relative">
    <i class="fa-solid fa-magnifying-glass absolute left-3.5 top-1/2 -translate-y-1/2 text-sm text-slate-400 pointer-events-none"></i>
    <input
      ref="campo" :value="modelValue" type="text" inputmode="search" enterkeyhint="search" autocomplete="off"
      :placeholder="placeholder" :aria-label="placeholder"
      class="w-full h-11 pl-10 pr-11 text-base rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 placeholder:text-sm outline-none focus:border-brand-500"
      @input="emit('update:modelValue', $event.target.value)"
      @keydown.enter="$event.target.blur()"
    />
    <button
      v-if="modelValue" type="button" aria-label="Borrar búsqueda"
      class="absolute right-0 top-0 w-11 h-11 flex items-center justify-center text-slate-500 dark:text-slate-300"
      @click="borrar"
    ><span class="w-6 h-6 rounded-full bg-slate-200 dark:bg-slate-700 flex items-center justify-center"><i class="fa-solid fa-xmark text-xs"></i></span></button>
  </div>
</template>
