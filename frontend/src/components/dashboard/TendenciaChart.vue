<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { formatCurrency as fc, formatCurrencyShort as fcCorto } from '@/composables/useUtils'

const props = defineProps({
  // { fecha, label, tomado, facturado }
  puntos: { type: Array, default: () => [] },
  series: { type: Array, required: true },
})

const ANCHO_TOOLTIP = 282
const MARGEN = { arriba: 12, derecha: 14, abajo: 26, izquierda: 58 }

const caja = ref(null)
const ancho = ref(600)
const activo = ref(null)
const verTabla = ref(false)
const revelado = ref(false)
let observer = null
let timer = null

function revelar() {
  clearTimeout(timer)
  revelado.value = false
  timer = setTimeout(() => { revelado.value = true }, 60)
}

onMounted(() => {
  observer = new ResizeObserver(([e]) => { if (e.contentRect.width) ancho.value = e.contentRect.width })
  observer.observe(caja.value)
  revelar()
})
onUnmounted(() => {
  observer?.disconnect()
  clearTimeout(timer)
})

// Solo se redibuja al cambiar el rango; un refresco del mismo rango no reanima.
watch(() => `${props.puntos[0]?.fecha}|${props.puntos.length}`, () => {
  activo.value = null
  revelar()
})

const plotAncho = computed(() => Math.max(ancho.value - MARGEN.izquierda - MARGEN.derecha, 10))
const alto = computed(() => (ancho.value < 500 ? 230 : 310))
const plotAlto = computed(() => alto.value - MARGEN.arriba - MARGEN.abajo)

const ticks = computed(() => {
  const max = Math.max(...props.puntos.flatMap((p) => props.series.map((s) => p[s.key] || 0)), 0)
  if (!max) return [0]
  const bruto = max / 4
  const magnitud = 10 ** Math.floor(Math.log10(bruto))
  const paso = [1, 2, 2.5, 5, 10].map((n) => n * magnitud).find((n) => n >= bruto)
  const salida = []
  for (let v = 0; v < max + paso; v += paso) salida.push(v)
  return salida
})
const tope = computed(() => ticks.value.at(-1) || 1)

function x(i) {
  const n = props.puntos.length
  return MARGEN.izquierda + (n > 1 ? (i / (n - 1)) * plotAncho.value : plotAncho.value / 2)
}
function y(v) {
  return MARGEN.arriba + plotAlto.value - ((v || 0) / tope.value) * plotAlto.value
}
function linea(key) {
  return props.puntos.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join('')
}
function area(key) {
  const base = MARGEN.arriba + plotAlto.value
  return `${linea(key)}L${x(props.puntos.length - 1).toFixed(1)},${base}L${x(0).toFixed(1)},${base}Z`
}

const etiquetas = computed(() => {
  const n = props.puntos.length
  const cada = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotAncho.value / 72))))
  return props.puntos
    .map((p, i) => ({ i, texto: n > 7 ? p.label.split(' ')[1] : p.label }))
    .filter(({ i }) => (n - 1 - i) % cada === 0)
})

function mover(e) {
  const n = props.puntos.length
  if (!n) return
  const px = e.clientX - caja.value.getBoundingClientRect().left - MARGEN.izquierda
  activo.value = Math.min(n - 1, Math.max(0, Math.round((px / plotAncho.value) * (n - 1))))
}
function teclado(e) {
  const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
  if (!paso) return
  e.preventDefault()
  const n = props.puntos.length
  activo.value = Math.min(n - 1, Math.max(0, (activo.value ?? n - 1) + (activo.value === null ? 0 : paso)))
}

const tooltip = computed(() => {
  if (activo.value === null || !props.puntos[activo.value]) return null
  const px = x(activo.value)
  const limite = Math.max(ancho.value - ANCHO_TOOLTIP, 0)
  return {
    punto: props.puntos[activo.value],
    estilo: px > ancho.value / 2
      ? { right: `${Math.min(ancho.value - px + 12, limite)}px` }
      : { left: `${Math.min(px + 12, limite)}px` },
  }
})
</script>

<template>
  <div>
    <div class="flex items-center justify-between gap-3 mb-3">
      <ul class="flex flex-wrap gap-x-4 gap-y-1">
        <li v-for="s in series" :key="s.key" class="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
          <span class="w-3.5 h-0.5 rounded-full" :class="s.fondo"></span>
          {{ s.label }}
        </li>
      </ul>
      <button
        type="button"
        class="text-xs font-semibold text-slate-500 dark:text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors whitespace-nowrap"
        :aria-pressed="verTabla"
        @click="verTabla = !verTabla"
      >
        {{ verTabla ? 'Ver gráfico' : 'Ver tabla' }}
      </button>
    </div>

    <div v-show="!verTabla" ref="caja" class="relative">
      <svg
        :width="ancho"
        :height="alto"
        class="block touch-pan-y outline-none rounded-lg focus-visible:ring-2 focus-visible:ring-brand-500/50"
        role="img"
        tabindex="0"
        :aria-label="`Evolución diaria: ${series.map((s) => s.label).join(' y ')}. Usá las flechas para recorrer los días.`"
        @pointermove="mover"
        @pointerdown="mover"
        @pointerleave="activo = null"
        @blur="activo = null"
        @keydown="teclado"
      >
        <g v-for="t in ticks" :key="t">
          <line
            :x1="MARGEN.izquierda" :x2="ancho - MARGEN.derecha" :y1="y(t)" :y2="y(t)"
            class="stroke-slate-200 dark:stroke-slate-800" stroke-width="1"
          />
          <text :x="MARGEN.izquierda - 8" :y="y(t) + 4" text-anchor="end" class="fill-slate-500 dark:fill-slate-400 text-[11px] tabular-nums">{{ fcCorto(t) }}</text>
        </g>
        <text
          v-for="e in etiquetas" :key="e.i"
          :x="x(e.i)" :y="alto - 6"
          :text-anchor="e.i === puntos.length - 1 ? 'end' : 'middle'"
          class="fill-slate-500 dark:fill-slate-400 text-[11px]"
        >{{ e.texto }}</text>

        <g class="revelar" :class="{ 'revelar--listo': revelado }">
          <path v-if="puntos.length > 1" :d="area(series[0].key)" :class="series[0].relleno" opacity="0.1" />
          <path
            v-for="s in series" :key="s.key"
            :d="linea(s.key)" fill="none" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" :class="s.trazo"
          />
        </g>

        <g v-if="tooltip">
          <line
            :x1="x(activo)" :x2="x(activo)" :y1="MARGEN.arriba" :y2="MARGEN.arriba + plotAlto"
            class="stroke-slate-400 dark:stroke-slate-500" stroke-width="1"
          />
          <circle
            v-for="s in series" :key="s.key"
            :cx="x(activo)" :cy="y(tooltip.punto[s.key])" r="5"
            class="stroke-white dark:stroke-slate-900" stroke-width="2" :class="s.relleno"
          />
        </g>
      </svg>
      <Transition name="tip">
        <div
          v-if="tooltip"
          class="absolute top-2 pointer-events-none rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 shadow-lg px-3 py-2 text-xs whitespace-nowrap"
          :style="tooltip.estilo"
        >
          <p class="font-semibold text-slate-900 dark:text-white mb-1">{{ tooltip.punto.label }}</p>
          <p v-for="s in series" :key="s.key" class="flex items-center gap-2 text-slate-600 dark:text-slate-300">
            <span class="w-2.5 h-0.5 rounded-full" :class="s.fondo"></span>
            {{ s.label }}
            <strong class="ml-auto pl-3 tabular-nums text-slate-900 dark:text-white">{{ fc(tooltip.punto[s.key]) }}</strong>
          </p>
        </div>
      </Transition>
    </div>

    <div v-if="verTabla" class="overflow-auto max-h-[310px]">
      <table class="w-full text-sm">
        <thead class="sticky top-0 bg-white dark:bg-slate-900 text-xs text-slate-500 dark:text-slate-400">
          <tr>
            <th class="text-left font-semibold py-1.5">Día</th>
            <th v-for="s in series" :key="s.key" class="text-right font-semibold py-1.5 pl-3">{{ s.label }}</th>
          </tr>
        </thead>
        <tbody class="tabular-nums text-slate-800 dark:text-slate-100">
          <tr v-for="p in puntos" :key="p.fecha" class="border-t border-slate-100 dark:border-slate-800">
            <td class="py-1.5 whitespace-nowrap">{{ p.label }}</td>
            <td v-for="s in series" :key="s.key" class="py-1.5 pl-3 text-right whitespace-nowrap">{{ fc(p[s.key]) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.revelar {
  clip-path: inset(0 100% 0 0);
}
.revelar--listo {
  clip-path: inset(0 0 0 0);
  transition: clip-path 900ms cubic-bezier(0.16, 1, 0.3, 1);
}
.tip-enter-active,
.tip-leave-active {
  transition: opacity 120ms ease;
}
.tip-enter-from,
.tip-leave-to {
  opacity: 0;
}
</style>
