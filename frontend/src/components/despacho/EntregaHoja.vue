<script setup>
import { computed, reactive, ref, watch } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'
import { confirmar } from '@/composables/useConfirmar'
import PosSheet from '@/components/ui/PosSheet.vue'

// Entrega y cobro de un pedido. Usa la misma API y los mismos cálculos que Hoja de Ruta.
const props = defineProps({ pedido: { type: Object, default: null } })
const emit = defineEmits(['cerrar', 'listo', 'fallo'])

const MEDIOS = [
  { valor: 'efectivo', label: 'Efectivo', icon: 'fa-money-bill-wave' },
  { valor: 'transferencia', label: 'Transferencia', icon: 'fa-building-columns' },
  { valor: 'cheque', label: 'Cheque', icon: 'fa-money-check' },
  { valor: '', label: 'No paga', icon: 'fa-clock' },
]

const toast = useToastStore()
const cantidades = reactive({})
const medio = ref('efectivo')
const monto = ref(0)
const segundo = ref(null) // { medio, monto } si paga con dos medios
const guardando = ref(false)
const noSePudo = ref(false)
let ubicacion = Promise.resolve({})

const r2 = n => Math.round((Number(n) + Number.EPSILON) * 100) / 100
const items = computed(() => (props.pedido?.items || []).filter(i => i.pendiente > 0))
const cantidadDe = i => Math.min(Math.max(Number(cantidades[i.id]) || 0, 0), i.pendiente)
const total = computed(() => r2(items.value.reduce((s, i) => s + cantidadDe(i) * Number(i.precio_neto), 0)))
const pagado = computed(() => Math.min(Number(props.pedido?.anticipo || 0), total.value))
const aCobrar = computed(() => r2(total.value - pagado.value))
const cobros = computed(() => {
  if (!medio.value || aCobrar.value <= 0) return []
  return [{ medio_pago: medio.value, monto: r2(monto.value || 0) }, ...(segundo.value ? [{ medio_pago: segundo.value.medio, monto: r2(segundo.value.monto || 0) }] : [])]
    .filter(c => c.monto > 0)
})
const diferencia = computed(() => r2(aCobrar.value - cobros.value.reduce((s, c) => s + c.monto, 0)))
const deuda = computed(() => diferencia.value > 0.02 ? diferencia.value : 0)
const deMas = computed(() => diferencia.value < -0.02)
const algo = computed(() => items.value.some(i => cantidadDe(i) > 0))
const completo = computed(() => items.value.every(i => cantidadDe(i) >= i.pendiente - 1e-6))
const esCuenta = computed(() => props.pedido?.condicion_pago === 'CUENTA_CORRIENTE')

watch(() => props.pedido, p => {
  if (!p) return
  for (const i of p.items) cantidades[i.id] = i.pendiente
  noSePudo.value = false
  segundo.value = null
  medio.value = esCuenta.value ? '' : 'efectivo'
  monto.value = aCobrar.value
  ubicacion = pedirUbicacion()
}, { immediate: true })
watch(aCobrar, v => { monto.value = v; segundo.value = null })

function elegirMedio(v) {
  medio.value = v
  segundo.value = null
  monto.value = aCobrar.value
}
function dividir() {
  if (segundo.value) { elegirMedio(medio.value); return }
  segundo.value = { medio: medio.value === 'transferencia' ? 'efectivo' : 'transferencia', monto: Math.max(0, diferencia.value) }
}
function cambiar(i, delta) {
  cantidades[i.id] = Math.min(i.pendiente, Math.max(0, r2(cantidadDe(i) + delta)))
}

function pedirUbicacion() {
  return new Promise(resolve => {
    if (!navigator.geolocation) { resolve({}); return }
    navigator.geolocation.getCurrentPosition(
      p => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => resolve({}),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    )
  })
}

async function entregar() {
  if (deuda.value && !esCuenta.value) {
    const ok = await confirmar({
      titulo: 'No paga todo', texto: `Quedan ${fc(deuda.value)} como deuda en la cuenta de ${props.pedido.cliente_nombre}.`,
      aceptar: 'Entregar igual', cancelar: 'Volver',
    })
    if (!ok) return
  }
  guardar(completo.value ? 'ENTREGADO' : 'PARCIAL', {
    items_entregados: items.value.map(i => ({ item_id: i.id, cantidad: cantidadDe(i) })),
    cobros: cobros.value,
  })
}
async function rechazar() {
  const ok = await confirmar({
    titulo: '¿El cliente no lo quiere?', texto: 'No se entrega ni se cobra nada, y el pedido termina acá.',
    aceptar: 'Sí, lo rechazó', peligro: true,
  })
  if (ok) guardar('RECHAZADO')
}

async function guardar(estado, extra = {}) {
  if (guardando.value) return
  guardando.value = true
  const pedido = props.pedido
  try {
    const lugar = await Promise.race([ubicacion, new Promise(r => setTimeout(() => r({}), 1500))])
    const resp = await api.post('/api/entregas', {
      reparto_pedido_id: pedido.reparto.reparto_pedido_id, estado_entrega: estado, ...lugar, ...extra,
    })
    for (const w of (resp?.data?.warnings || resp?.warnings || [])) toast.warning(w)
    emit('listo', { pedido, estado })
  } catch (e) {
    // Puede haberse guardado sin que llegue la respuesta: la pantalla lo revisa antes de avisar.
    emit('fallo', { pedido, error: e })
  } finally {
    guardando.value = false
  }
}
</script>

<template>
  <PosSheet :model-value="Boolean(pedido)" :titulo="pedido?.cliente_nombre || 'Entrega'" :bloqueada="guardando" @update:model-value="emit('cerrar')">
    <div v-if="pedido" class="flex-1 px-4 pt-3 pb-4 space-y-4">
      <ul>
        <li v-for="i in items" :key="i.id" class="flex items-center gap-3 py-2 border-b border-white/[0.06]">
          <span class="flex-1 min-w-0">
            <span class="block text-sm font-semibold leading-snug text-slate-100">{{ i.producto_nombre }}<span v-if="i.es_bonificacion" class="ml-1 text-xs text-emerald-300">Gratis</span></span>
            <span class="block text-xs" :class="cantidadDe(i) < i.pendiente ? 'text-amber-300' : 'text-slate-400'">{{ cantidadDe(i) < i.pendiente ? `De ${i.pendiente}` : 'Todo' }} · {{ i.unidad_pedido === 'bulto' ? 'bultos' : 'unidades' }}</span>
          </span>
          <span class="flex items-center shrink-0 rounded-xl border border-white/10 bg-white/[0.06]">
            <button type="button" class="paso" :aria-label="`Entregar uno menos de ${i.producto_nombre}`" @click="cambiar(i, -1)"><i class="fa-solid fa-minus text-sm"></i></button>
            <input v-model.number="cantidades[i.id]" type="number" inputmode="decimal" min="0" :max="i.pendiente" :aria-label="`Cantidad entregada de ${i.producto_nombre}`" class="w-12 h-11 bg-transparent text-center text-[16px] font-bold font-mono-data text-white" @focus="$event.target.select()" @blur="cantidades[i.id] = cantidadDe(i)">
            <button type="button" class="paso" :aria-label="`Entregar uno más de ${i.producto_nombre}`" @click="cambiar(i, 1)"><i class="fa-solid fa-plus text-sm"></i></button>
          </span>
        </li>
      </ul>

      <div class="text-center">
        <p class="text-[11px] font-bold uppercase tracking-[0.18em] text-slate-400">A cobrar</p>
        <p class="mt-1 font-display text-[38px] leading-none font-extrabold tabular-nums tracking-tight !text-white">{{ fc(aCobrar) }}</p>
        <p v-if="pagado > 0" class="mt-1.5 text-sm text-emerald-300">Ya pagó {{ fc(pagado) }}</p>
      </div>

      <template v-if="aCobrar > 0">
        <div class="grid grid-cols-4 gap-2" role="group" aria-label="Cómo paga">
          <button v-for="m in MEDIOS" :key="m.valor" type="button" class="medio" :class="{ 'medio-activo': medio === m.valor }" :aria-pressed="medio === m.valor" @click="elegirMedio(m.valor)">
            <i class="fa-solid text-base" :class="m.icon"></i>{{ m.label }}
          </button>
        </div>
        <div v-if="medio" class="space-y-2">
          <label class="flex items-center gap-3 text-sm text-slate-300">
            <span class="flex-1">{{ segundo ? MEDIOS.find(m => m.valor === medio).label : 'Recibís' }}</span>
            <input v-model.number="monto" type="number" inputmode="decimal" min="0" step="0.01" class="pos-input !w-40 h-12 px-3 text-right text-[16px] font-bold font-mono-data" @focus="$event.target.select()">
          </label>
          <label v-if="segundo" class="flex items-center gap-3 text-sm text-slate-300">
            <span class="flex-1">{{ MEDIOS.find(m => m.valor === segundo.medio).label }}</span>
            <input v-model.number="segundo.monto" type="number" inputmode="decimal" min="0" step="0.01" class="pos-input !w-40 h-12 px-3 text-right text-[16px] font-bold font-mono-data" @focus="$event.target.select()">
          </label>
          <button type="button" class="h-11 text-sm font-semibold text-emerald-300" @click="dividir">{{ segundo ? 'Cobrar con un solo medio' : 'Paga con dos medios' }}</button>
        </div>
      </template>
      <p v-if="deuda" class="rounded-xl border border-amber-400/25 bg-amber-500/10 px-3 py-2.5 text-sm text-amber-100">{{ fc(deuda) }} {{ esCuenta ? 'van a su cuenta corriente.' : 'quedan como deuda en su cuenta.' }}</p>
      <p v-if="deMas" role="alert" class="rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-200">Lo cobrado supera lo que hay que cobrar.</p>

      <div v-if="noSePudo" class="grid grid-cols-2 gap-2">
        <button type="button" class="pos-btn-ghost h-12 text-sm" :disabled="guardando" @click="guardar('REPROGRAMADO')">Volver a llevar</button>
        <button type="button" class="pos-btn-ghost h-12 text-sm !text-rose-200" :disabled="guardando" @click="rechazar">Lo rechazó</button>
      </div>
    </div>
    <div class="sticky bottom-0 shrink-0 flex gap-2 px-4 pt-3 pb-4 border-t border-white/[0.07] bg-slate-900/95">
      <button type="button" class="pos-btn-ghost h-14 px-4 text-sm" :aria-expanded="noSePudo" :disabled="guardando" @click="noSePudo = !noSePudo">No se pudo</button>
      <button type="button" class="pos-btn-success flex-1 h-14 text-base" :disabled="guardando || !algo || deMas" @click="entregar">
        <i v-if="guardando" class="fa-solid fa-circle-notch fa-spin"></i>{{ guardando ? 'Guardando…' : completo ? 'Entregado' : 'Entregar una parte' }}
      </button>
    </div>
  </PosSheet>
</template>

<style scoped>
.paso { @apply w-11 h-11 shrink-0 flex items-center justify-center rounded-xl text-slate-300 active:bg-white/10; }
.medio { @apply min-h-[64px] px-0.5 flex flex-col items-center justify-center gap-1.5 rounded-2xl border border-white/10 bg-white/[0.04] text-[11px] font-semibold text-slate-300; transition: transform 160ms, background-color 160ms, border-color 160ms; }
.medio:active { transform: scale(0.97); }
.medio-activo { @apply border-brand-400 bg-emerald-500/20 text-white; }
input[type='number'] { appearance: textfield; -moz-appearance: textfield; }
input[type='number']::-webkit-inner-spin-button { display: none; }
@media (prefers-reduced-motion: reduce) { .medio { transition: none; } }
</style>
