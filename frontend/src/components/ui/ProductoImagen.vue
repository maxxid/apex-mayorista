<script setup>
import { computed, ref, watch } from 'vue'

// Foto del producto; si no tiene o no carga, un dibujo según la categoría.
// El tamaño y el redondeado los pone quien la usa.
const props = defineProps({
  producto: { type: Object, required: true },
})

const TILE_COLORS = [
  'bg-indigo-100 dark:bg-indigo-900/40 text-indigo-500 dark:text-indigo-300',
  'bg-emerald-100 dark:bg-emerald-900/40 text-emerald-500 dark:text-emerald-300',
  'bg-amber-100 dark:bg-amber-900/40 text-amber-500 dark:text-amber-300',
  'bg-sky-100 dark:bg-sky-900/40 text-sky-500 dark:text-sky-300',
  'bg-rose-100 dark:bg-rose-900/40 text-rose-500 dark:text-rose-300',
  'bg-violet-100 dark:bg-violet-900/40 text-violet-500 dark:text-violet-300',
  'bg-teal-100 dark:bg-teal-900/40 text-teal-500 dark:text-teal-300',
  'bg-orange-100 dark:bg-orange-900/40 text-orange-500 dark:text-orange-300',
]

const EMOJIS = [
  ['gase', '🥤'], ['beb', '🥤'], ['agua', '💧'], ['cerve', '🍺'],
  ['lact', '🥛'], ['ques', '🧀'], ['pan', '🥐'], ['galle', '🍪'],
  ['dulc', '🍫'], ['golos', '🍬'], ['alfaj', '🍫'], ['snack', '🍿'],
  ['fide', '🍝'], ['arroz', '🍚'], ['aceit', '🫒'], ['conserv', '🥫'],
  ['congel', '🧊'], ['lamimp', '🧽'], ['limpi', '🧽'], ['deterg', '🧴'],
  ['perfu', '🧴'], ['jabon', '🧼'], ['carn', '🥩'], ['verd', '🥬'],
  ['fruta', '🍎'], ['anim', '🐾'], ['tabac', '🚬'], ['papel', '🧻'],
]

const imgError = ref(false)
watch(() => props.producto.imagen_url, () => { imgError.value = false })

const tileColor = computed(() => {
  const clave = props.producto.categoria_nombre || props.producto.marca || props.producto.nombre || ''
  let hash = 0
  for (const ch of String(clave)) hash = (hash * 31 + ch.codePointAt(0)) % 997
  return TILE_COLORS[hash % TILE_COLORS.length]
})

const emoji = computed(() => {
  const n = `${props.producto.categoria_nombre || ''} ${props.producto.nombre || ''}`.toLowerCase()
  for (const [k, e] of EMOJIS) if (n.includes(k)) return e
  return '📦'
})
</script>

<template>
  <div class="relative overflow-hidden" :class="tileColor">
    <img
      v-if="producto.imagen_url && !imgError"
      :src="producto.imagen_url"
      :alt="producto.nombre"
      loading="lazy"
      class="absolute inset-0 w-full h-full object-cover"
      @error="imgError = true"
    />
    <span v-else class="absolute inset-0 flex items-center justify-center leading-none select-none" aria-hidden="true">{{ emoji }}</span>
    <slot />
  </div>
</template>
