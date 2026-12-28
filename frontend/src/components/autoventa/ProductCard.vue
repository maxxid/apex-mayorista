<script setup>
import { computed, ref, watch } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'
import QuantityStepper from '@/components/autoventa/QuantityStepper.vue'

const props = defineProps({
  producto: { type: Object, required: true },
  cantidadUnidad: { type: Number, default: 0 },
  cantidadBulto: { type: Number, default: 0 },
  vista: { type: String, default: 'grilla' }, // grilla | lista
})

const emit = defineEmits(['set'])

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

const vendeUnidad = computed(() => props.producto.venta_unidad !== false)
const vendeBulto = computed(() => props.producto.venta_bulto !== false)
const esGrupo = computed(() => !!props.producto.grupo_bulto_id)
const factor = computed(() => Math.max(1, Number(props.producto.unidades_por_bulto) || 1))
const hayBulto = computed(() =>
  vendeBulto.value && !esGrupo.value && (factor.value > 1 || !vendeUnidad.value)
)
const muestraGrupo = computed(() => vendeBulto.value && esGrupo.value)

const unidadInicial = () => (!vendeUnidad.value && hayBulto.value ? 'bulto' : 'unidad')
const unidadSel = ref(unidadInicial())
const imgError = ref(false)
watch(
  () => [props.producto.id, props.producto.venta_unidad, props.producto.venta_bulto, factor.value],
  () => { unidadSel.value = unidadInicial(); imgError.value = false },
  { immediate: true }
)

const cantidadSel = computed(() =>
  unidadSel.value === 'bulto' ? props.cantidadBulto : props.cantidadUnidad
)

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

const controla = computed(() => props.producto.controla_stock !== false)
const disponible = computed(() => Number(props.producto.disponible))

const stockTexto = computed(() => {
  if (!controla.value) return 'Stock ∞'
  if (disponible.value <= 0) return 'Sin stock'
  return `Stock ${disponible.value.toLocaleString('es-AR', { maximumFractionDigits: 2 })}`
})

const stockClass = computed(() => {
  if (!controla.value) return 'text-slate-400'
  if (disponible.value <= 0) return 'text-red-600 dark:text-red-400 font-bold'
  if (disponible.value <= 10) return 'text-amber-600 dark:text-amber-400 font-bold'
  return 'text-slate-500 dark:text-slate-400'
})

const totalEnCarrito = computed(() => props.cantidadUnidad + props.cantidadBulto)
const tieneStock = computed(() => !controla.value || disponible.value > 0)

function set(unidad, cantidad) {
  if (unidad === 'unidad' && !vendeUnidad.value) return
  if (unidad === 'bulto' && !vendeBulto.value) return
  emit('set', { unidad, cantidad })
}
</script>

<template>
  <div
    class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden flex shadow-sm transition-all hover:border-brand-300 dark:hover:border-brand-700 hover:shadow-md active:scale-[0.99]"
    :class="vista === 'lista' ? 'flex-row items-center' : 'flex-col'"
  >
    <!-- Visual -->
    <div
      class="relative overflow-hidden shrink-0"
      :class="[tileColor, vista === 'lista' ? 'w-16 h-16 sm:w-20 sm:h-20 m-2 mr-0 rounded-xl' : 'h-28 sm:h-32']"
    >
      <img
        v-if="producto.imagen_url && !imgError"
        :src="producto.imagen_url"
        :alt="producto.nombre"
        loading="lazy"
        class="absolute inset-0 w-full h-full object-cover"
        @error="imgError = true"
      />
      <span
        v-else
        class="absolute inset-0 flex items-center justify-center leading-none select-none"
        :class="vista === 'lista' ? 'text-2xl' : 'text-3xl'"
      >{{ emoji }}</span>
      <span
        v-if="!tieneStock"
        class="absolute font-bold rounded bg-red-500 text-white"
        :class="vista === 'lista' ? 'top-1 left-1 text-[7px] px-1 py-0.5' : 'top-1.5 left-1.5 text-[9px] px-1.5 py-0.5'"
      >SIN STOCK</span>
      <span
        v-if="totalEnCarrito > 0"
        class="absolute px-1 flex items-center justify-center rounded-full bg-brand-600 text-white font-bold font-mono-data shadow"
        :class="vista === 'lista' ? 'top-1 right-1 min-w-[1.2rem] h-4 text-[9px]' : 'top-1.5 right-1.5 min-w-[1.4rem] h-5 text-[10px]'"
      >{{ totalEnCarrito }}</span>
      <span
        v-if="muestraGrupo"
        class="absolute font-bold rounded bg-white/80 dark:bg-slate-900/80 text-brand-700 dark:text-brand-300 backdrop-blur"
        :class="vista === 'lista' ? 'bottom-1 left-1 text-[7px] px-1 py-0.5' : 'bottom-1.5 left-1.5 text-[8px] px-1.5 py-0.5'"
      >MIXTO</span>
    </div>

    <div
      class="flex-1 min-w-0"
      :class="vista === 'lista' ? 'flex items-center gap-2 py-2 pr-2' : 'p-2 flex flex-col gap-1'"
    >
      <div class="min-w-0 flex-1 space-y-1">
        <div class="min-w-0">
          <p class="text-[11px] font-semibold text-slate-800 dark:text-slate-100 leading-tight line-clamp-2">
            {{ producto.nombre }}
          </p>
          <p class="text-[10px] text-slate-400 leading-tight truncate mt-0.5">
            {{ producto.marca || producto.categoria_nombre || '\u00A0' }}
          </p>
        </div>

        <!-- Precios: unidad y bulto según los tipos de venta habilitados -->
        <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-slate-600 dark:text-slate-300 min-w-0">
          <p v-if="vendeUnidad" class="text-[10px] leading-none whitespace-nowrap">
            u <strong class="font-mono-data text-[12px] text-slate-900 dark:text-white">{{ fc(producto.precio_unidad) }}</strong>
          </p>
          <p v-if="hayBulto" class="text-[10px] leading-none whitespace-nowrap">
            b×{{ factor }} <strong
              class="font-mono-data"
              :class="vendeUnidad ? 'text-[10px] text-slate-700 dark:text-slate-200' : 'text-[12px] text-slate-900 dark:text-white'"
            >{{ fc(producto.precio_bulto) }}</strong>
          </p>
          <p v-else-if="muestraGrupo" class="text-[9px] leading-tight text-brand-600 dark:text-brand-400 font-semibold truncate">
            Mixto {{ producto.grupo_bulto_nombre || '' }} · {{ producto.grupo_bulto_unidades || factor }} u.
          </p>
        </div>

        <p
          v-if="producto.ofertas?.length"
          class="text-[10px] leading-tight font-bold text-amber-700 dark:text-amber-300 truncate"
        ><i class="fa-solid fa-tag mr-1"></i>{{ producto.ofertas.map(o => o.texto).join(' · ') }}</p>

        <p class="text-[10px] leading-none" :class="stockClass">{{ stockTexto }}</p>
      </div>

      <div
        :class="vista === 'lista' ? 'shrink-0 flex flex-col items-end gap-1.5' : 'mt-auto pt-1 space-y-1.5'"
      >
        <!-- Selector de unidad: solo si se puede vender de las dos formas -->
        <div
          v-if="hayBulto && vendeUnidad"
          class="flex rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 text-[10px] font-bold"
          :class="vista === 'lista' ? 'w-24' : ''"
        >
          <button
            type="button"
            class="flex-1 py-1 transition-colors"
            :class="unidadSel === 'unidad' ? 'bg-brand-600 text-white' : 'text-slate-500 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-800'"
            @click="unidadSel = 'unidad'"
          >U</button>
          <button
            type="button"
            class="flex-1 py-1 transition-colors"
            :class="unidadSel === 'bulto' ? 'bg-brand-600 text-white' : 'text-slate-500 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-800'"
            @click="unidadSel = 'bulto'"
          >B×{{ factor }}</button>
        </div>

        <!-- Chips de ambas unidades -->
        <div v-if="cantidadUnidad > 0 && cantidadBulto > 0" class="flex gap-1 text-[9px] font-mono-data">
          <span v-if="cantidadUnidad > 0" class="px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">u: {{ cantidadUnidad }}</span>
          <span v-if="cantidadBulto > 0" class="px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">b: {{ cantidadBulto }}</span>
        </div>

        <!-- Stepper o Agregar -->
        <QuantityStepper
          v-if="cantidadSel > 0"
          :model-value="cantidadSel"
          size="sm"
          @update:model-value="set(unidadSel, $event)"
        />
        <button
          v-else
          type="button"
          class="h-8 rounded-xl bg-brand-600 text-white font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 flex items-center justify-center gap-1.5"
          :class="vista === 'lista' ? 'px-3 text-[11px] whitespace-nowrap' : 'w-full text-xs'"
          @click="set(unidadSel, 1)"
        >
          <i class="fa-solid fa-plus text-[10px]"></i>
          Agregar{{ hayBulto && unidadSel === 'bulto' ? ' bulto' : '' }}
        </button>
      </div>
    </div>
  </div>
</template>
