<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'
import { apilar, desapilar, esLaDeArriba } from '@/composables/pilaModales'
import CampoCantidad from './CampoCantidad.vue'

const props = defineProps({
  clienteNombre: { type: String, default: '' },
  pedido: { type: Object, default: null },
  items: { type: Array, required: true },
  grupos: { type: Array, default: () => [] },
  fecha: { type: String, required: true },
  hoy: { type: String, required: true },
  nota: { type: String, default: '' },
  condicion: { type: String, required: true },
  guardando: { type: Boolean, default: false },
  confirmando: { type: Boolean, default: false },
  sinConexion: { type: Boolean, default: false },
})
const emit = defineEmits(['cerrar', 'sumar', 'cantidad', 'quitar', 'vaciar', 'confirmar', 'fecha', 'nota', 'condicion'])

const PILA = Symbol('carrito')
const panel = ref(null)
const cuantos = computed(() => new Set(props.items.filter(i => !i.es_bonificacion).map(i => i.producto_id)).size)

function sumarDias(dia, n) {
  const [a, m, d] = dia.split('-').map(Number)
  const f = new Date(a, m - 1, d + n)
  return `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`
}
const manana = computed(() => sumarDias(props.hoy, 1))
const eligiendoFecha = ref(false)
const otraFecha = computed(() => eligiendoFecha.value || (props.fecha !== props.hoy && props.fecha !== manana.value))
function elegirDia(dia) {
  eligiendoFecha.value = false
  emit('fecha', dia)
}

// Con el teclado abierto el navegador no achica lo que es `fixed`: sin esto el
// total y Confirmar quedarían tapados.
const visible = ref(null)
const teclado = ref(false)
function medir() {
  const v = window.visualViewport
  if (!v || v.scale > 1.01) return
  const abria = teclado.value
  teclado.value = window.innerHeight - v.height > 120
  visible.value = teclado.value ? { top: `${v.offsetTop}px`, height: `${v.height}px`, bottom: 'auto' } : null
  if (teclado.value && !abria) nextTick(() => {
    if (panel.value?.contains(document.activeElement)) document.activeElement.scrollIntoView({ block: 'center' })
  })
}
function alTeclear(e) {
  if (e.key === 'Escape' && esLaDeArriba(PILA)) emit('cerrar')
}

onMounted(() => {
  apilar(PILA)
  panel.value?.focus()
  window.addEventListener('keydown', alTeclear)
  window.visualViewport?.addEventListener('resize', medir)
  window.visualViewport?.addEventListener('scroll', medir)
})
onUnmounted(() => {
  desapilar(PILA)
  window.removeEventListener('keydown', alTeclear)
  window.visualViewport?.removeEventListener('resize', medir)
  window.visualViewport?.removeEventListener('scroll', medir)
})
</script>

<template>
  <div class="fixed inset-0 z-40">
    <div class="fondo absolute inset-0 bg-slate-950/60" @click="emit('cerrar')"></div>
    <div class="fixed inset-0 flex items-end sm:items-center justify-center sm:p-6 pointer-events-none" :style="visible">
      <section ref="panel" role="dialog" aria-modal="true" aria-label="Carrito" tabindex="-1" class="panel">
        <header class="shrink-0 flex items-center gap-1 pl-4 pr-2 h-14 border-b border-slate-100 dark:border-slate-800">
          <div class="min-w-0 flex-1">
            <h2 class="text-base font-bold leading-tight">Carrito<span v-if="cuantos" class="ml-1.5 text-sm font-semibold text-slate-500 dark:text-slate-400">{{ cuantos }} {{ cuantos === 1 ? 'producto' : 'productos' }}</span></h2>
            <p class="text-xs text-slate-500 dark:text-slate-400 truncate">{{ clienteNombre }}</p>
          </div>
          <button v-if="cuantos" type="button" class="icono text-rose-600 dark:text-rose-400" aria-label="Vaciar carrito" title="Vaciar carrito" :disabled="confirmando" @click="emit('vaciar')"><i class="fa-solid fa-trash-can"></i></button>
          <button type="button" class="icono text-slate-500 dark:text-slate-300" aria-label="Cerrar carrito" @click="emit('cerrar')"><i class="fa-solid fa-xmark text-lg"></i></button>
        </header>

        <div class="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4">
          <div v-if="!items.length" class="py-12 text-center">
            <p class="text-sm font-semibold text-slate-700 dark:text-slate-200">El carrito está vacío</p>
            <button type="button" class="mt-4 h-11 px-5 rounded-xl bg-brand-700 text-white text-sm font-bold" @click="emit('cerrar')">Agregar productos</button>
          </div>
          <TransitionGroup v-else tag="ul" name="linea" class="relative">
            <li v-for="item in items" :key="item.id" class="w-full py-3 border-b border-slate-100 dark:border-slate-800">
              <div class="flex items-start justify-between gap-3">
                <p class="min-w-0 text-sm font-semibold leading-snug break-words">{{ item.producto_nombre }}</p>
                <span class="shrink-0 text-sm font-bold tabular-nums whitespace-nowrap">{{ item.es_bonificacion ? 'Gratis' : fc(item.subtotal) }}</span>
              </div>
              <div class="mt-1.5 flex items-center justify-between gap-3">
                <div class="min-w-0 text-xs text-slate-500 dark:text-slate-400">
                  <p v-if="item.es_bonificacion">{{ item.cantidad }} {{ item.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }} de regalo</p>
                  <p v-else>{{ fc(item.precio_unitario) }} por {{ item.unidad_pedido === 'bulto' ? 'bulto' : 'unidad' }}</p>
                  <p v-if="item.oferta_info" class="font-semibold text-amber-700 dark:text-amber-300"><i class="fa-solid fa-tag text-[10px]"></i> {{ item.oferta_info.split(' · oferta #')[0] }}</p>
                </div>
                <div v-if="!item.es_bonificacion" class="shrink-0 flex items-center rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800">
                  <button
                    type="button" class="paso" :class="{ 'text-rose-600 dark:text-rose-400': item.visible <= 1 }"
                    :aria-label="item.visible <= 1 ? `Quitar ${item.producto_nombre}` : `Restar uno de ${item.producto_nombre}`"
                    @click="item.visible <= 1 ? emit('quitar', item) : emit('sumar', item, -1)"
                  ><i class="text-sm" :class="item.visible <= 1 ? 'fa-solid fa-trash-can' : 'fa-solid fa-minus'"></i></button>
                  <CampoCantidad en-vivo class="w-14 h-11" :valor="item.visible" :etiqueta="`Cantidad de ${item.producto_nombre}`" @cambiar="(n) => emit('cantidad', item, n)" />
                  <button type="button" class="paso" :aria-label="`Sumar uno de ${item.producto_nombre}`" @click="emit('sumar', item, 1)"><i class="fa-solid fa-plus text-sm"></i></button>
                </div>
              </div>
            </li>
          </TransitionGroup>

          <p v-for="g in grupos" :key="g.grupo_id" class="mt-2 text-xs rounded-xl bg-slate-50 dark:bg-slate-800 px-3 py-2 text-slate-600 dark:text-slate-300">
            <strong>{{ g.grupo_nombre }}</strong>: {{ g.unidades }} u.<template v-if="g.bultos"> · {{ g.bultos }} bulto(s) completo(s)</template>
            <template v-if="g.monto > 0"> · <span class="font-bold text-emerald-700 dark:text-emerald-400">−{{ fc(g.monto) }}</span></template>
            <template v-if="g.faltan"> · faltan {{ g.faltan }} u. para el próximo precio de bulto</template>
          </p>

          <div v-if="items.length" class="py-4 space-y-4">
            <div role="group" aria-labelledby="carrito-entrega">
              <p id="carrito-entrega" class="rotulo">Entrega</p>
              <div class="grid grid-cols-3 gap-1.5">
                <button type="button" class="dia" :class="{ elegido: !otraFecha && fecha === hoy }" :aria-pressed="!otraFecha && fecha === hoy" @click="elegirDia(hoy)">Hoy</button>
                <button type="button" class="dia" :class="{ elegido: !otraFecha && fecha === manana }" :aria-pressed="!otraFecha && fecha === manana" @click="elegirDia(manana)">Mañana</button>
                <button type="button" class="dia" :class="{ elegido: otraFecha }" :aria-pressed="otraFecha" @click="eligiendoFecha = true">Otro día</button>
              </div>
              <input v-if="otraFecha" :value="fecha" type="date" :min="hoy" aria-label="Fecha de entrega" class="entrada mt-1.5 h-11" @change="emit('fecha', $event.target.value)" />
            </div>
            <label class="block"><span class="rotulo">Pago</span>
              <select :value="condicion" class="entrada h-11" @change="emit('condicion', $event.target.value)">
                <option value="ANTICIPADO">Anticipado</option>
                <option value="CONTRA_ENTREGA">Contra entrega</option>
                <option value="CUENTA_CORRIENTE">Cuenta corriente</option>
              </select>
            </label>
            <label class="block"><span class="rotulo">Nota para depósito y reparto</span>
              <textarea :value="nota" rows="2" maxlength="300" placeholder="Ej.: entregar después de las 17" class="entrada py-2" @input="emit('nota', $event.target.value, false)" @change="emit('nota', $event.target.value, true)"></textarea>
            </label>
          </div>
        </div>

        <footer v-if="items.length" class="shrink-0 border-t border-slate-200 dark:border-slate-800 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <div v-if="pedido?.descuento > 0 && !teclado" class="mb-1 text-sm text-slate-500 dark:text-slate-400">
            <p class="flex justify-between"><span>Subtotal</span><span class="tabular-nums">{{ fc(pedido.subtotal) }}</span></p>
            <p class="flex justify-between text-emerald-700 dark:text-emerald-400"><span>Descuento</span><span class="tabular-nums">−{{ fc(pedido.descuento) }}</span></p>
          </div>
          <div class="flex items-center gap-3">
            <p class="min-w-0 flex-1">
              <span class="block text-xs text-slate-500 dark:text-slate-400">{{ guardando ? 'Guardando…' : 'Total' }}</span>
              <span class="block text-xl font-extrabold tabular-nums whitespace-nowrap">{{ fc(pedido?.total) }}</span>
            </p>
            <button type="button" class="h-12 px-5 rounded-xl bg-brand-700 text-white text-sm font-bold disabled:opacity-50 whitespace-nowrap" :disabled="!cuantos || confirmando" @click="emit('confirmar')">
              <i v-if="confirmando" class="fa-solid fa-circle-notch animate-spin mr-1"></i>{{ sinConexion ? 'Guardar sin conexión' : 'Confirmar' }}
            </button>
          </div>
        </footer>
      </section>
    </div>
  </div>
</template>

<style scoped>
.panel { @apply pointer-events-auto w-full max-w-xl max-h-[92%] flex flex-col rounded-t-3xl sm:rounded-3xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-2xl outline-none; }
.icono { @apply w-11 h-11 shrink-0 flex items-center justify-center rounded-xl active:bg-slate-100 dark:active:bg-slate-800 disabled:opacity-50; }
.paso { @apply w-11 h-11 shrink-0 flex items-center justify-center rounded-xl active:bg-slate-200 dark:active:bg-slate-700; }
.rotulo { @apply block mb-1.5 text-xs font-semibold text-slate-600 dark:text-slate-300; }
.entrada { @apply block w-full px-3 text-base rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100; }
.dia { @apply h-11 rounded-xl border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-700 dark:text-slate-200; }
.dia.elegido { @apply bg-brand-700 border-brand-700 text-white; }
.linea-move { transition: transform 240ms cubic-bezier(0.16, 1, 0.3, 1); }
.linea-leave-active { position: absolute; transition: transform 180ms ease-in, opacity 180ms; }
.linea-leave-to { opacity: 0; transform: translateX(-30%); }
.hoja-enter-active .panel { transition: transform 300ms cubic-bezier(0.16, 1, 0.3, 1); }
.hoja-leave-active .panel { transition: transform 180ms ease-in; }
.hoja-enter-active .fondo, .hoja-leave-active .fondo { transition: opacity 200ms; }
.hoja-enter-from .panel, .hoja-leave-to .panel { transform: translateY(100%); }
.hoja-enter-from .fondo, .hoja-leave-to .fondo { opacity: 0; }
@media (prefers-reduced-motion: reduce) {
  .linea-move, .linea-leave-active, .panel, .fondo { transition: none !important; }
}
</style>
