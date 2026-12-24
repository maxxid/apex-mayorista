<script setup>
import { ref, computed, nextTick } from 'vue'

// Lista desplegable en la que se puede escribir para filtrar.
const props = defineProps({
  modelValue: { type: [String, Number], default: null },
  options: { type: Array, default: () => [] }, // { value, label, detalle? }
  placeholder: { type: String, default: 'Todos' },
  ariaLabel: { type: String, default: '' }
})
const emit = defineEmits(['update:modelValue'])

const uid = `combo-${Math.random().toString(36).slice(2, 9)}`
const abierto = ref(false)
const texto = ref('')
const activo = ref(0)
const inputRef = ref(null)
const listaRef = ref(null)

const normalizar = v => String(v ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')

const seleccionada = computed(() => props.options.find(o => o.value === props.modelValue) || null)
const visibles = computed(() => {
  const q = normalizar(texto.value).trim()
  if (q) return props.options.filter(o => normalizar(o.label).includes(q))
  return [{ value: null, label: props.placeholder }, ...props.options]
})

function abrir() {
  if (abierto.value) return
  texto.value = ''
  abierto.value = true
  activo.value = Math.max(0, visibles.value.findIndex(o => o.value === props.modelValue))
  mostrarActivo()
}

function cerrar() {
  abierto.value = false
  texto.value = ''
}

function elegir(opcion) {
  if (!opcion) return
  emit('update:modelValue', opcion.value)
  cerrar()
}

function limpiar() {
  emit('update:modelValue', null)
  cerrar()
  inputRef.value?.focus()
}

async function mostrarActivo() {
  await nextTick()
  listaRef.value?.children[activo.value]?.scrollIntoView({ block: 'nearest' })
}

function onInput(e) {
  abierto.value = true
  texto.value = e.target.value
  activo.value = 0
}

function onKeydown(e) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!abierto.value) return abrir()
    const n = visibles.value.length
    if (!n) return
    activo.value = (activo.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
    mostrarActivo()
  } else if (e.key === 'Enter' && abierto.value) {
    e.preventDefault()
    elegir(visibles.value[activo.value])
  } else if (e.key === 'Escape' && abierto.value) {
    e.stopPropagation()
    cerrar()
  }
}
</script>

<template>
  <div class="relative">
    <input
      ref="inputRef"
      type="text"
      role="combobox"
      autocomplete="off"
      aria-autocomplete="list"
      :aria-label="ariaLabel || placeholder"
      :aria-expanded="abierto"
      :aria-controls="`${uid}-lista`"
      :aria-activedescendant="abierto && visibles.length ? `${uid}-${activo}` : undefined"
      :value="abierto ? texto : (seleccionada?.label || '')"
      :placeholder="abierto && seleccionada ? seleccionada.label : placeholder"
      class="w-full rounded-lg border border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600 bg-white dark:bg-slate-900 pl-3.5 pr-10 py-2.5 text-[16px] md:text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-900 dark:placeholder:text-slate-100 focus:placeholder:text-slate-400 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 transition"
      @focus="abrir"
      @click="abrir"
      @blur="cerrar"
      @input="onInput"
      @keydown="onKeydown"
    />
    <button
      v-if="seleccionada"
      type="button"
      tabindex="-1"
      :aria-label="`Quitar ${seleccionada.label}`"
      class="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
      @mousedown.prevent
      @click="limpiar"
    >
      <i class="fa-solid fa-xmark text-[11px]"></i>
    </button>
    <i v-else class="fa-solid fa-chevron-down pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-[10px] text-slate-400"></i>
    <ul
      v-show="abierto"
      :id="`${uid}-lista`"
      ref="listaRef"
      role="listbox"
      :aria-label="ariaLabel || placeholder"
      class="absolute z-40 mt-1 w-full min-w-[14rem] max-h-72 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg py-1"
      @mousedown.prevent
    >
      <li
        v-for="(o, i) in visibles"
        :id="`${uid}-${i}`"
        :key="o.value ?? '__todos__'"
        role="option"
        :aria-selected="o.value === modelValue"
        class="flex items-center justify-between gap-3 px-3.5 py-2 text-sm cursor-pointer text-slate-700 dark:text-slate-200"
        :class="[i === activo ? 'bg-slate-100 dark:bg-slate-800' : '', o.value === modelValue ? 'font-semibold' : '']"
        @mouseenter="activo = i"
        @click="elegir(o)"
      >
        <span class="truncate">{{ o.label }}</span>
        <span v-if="o.detalle != null" class="text-xs text-slate-400 tabular-nums">{{ o.detalle }}</span>
      </li>
      <li v-if="!visibles.length" class="px-3.5 py-2 text-sm text-slate-500">Sin coincidencias</li>
    </ul>
  </div>
</template>
