<script setup>
import { ref, computed, watch } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'
import { useScrollLock } from '@/composables/useScrollLock'
import { formatCurrency as fc } from '@/composables/useUtils'
import QuantityStepper from '@/components/autoventa/QuantityStepper.vue'
import ClientBar from '@/components/autoventa/ClientBar.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'confirmar', 'elegir-cliente', 'cobrar-saldo', 'info-cliente'])

const store = useAutoventaStore()
useScrollLock(() => props.open)

const MEDIOS = [
  { key: 'efectivo', label: 'Efectivo', icon: 'fa-money-bill', condicion: 'CONTRA_ENTREGA' },
  { key: 'transferencia', label: 'Transfer.', icon: 'fa-mobile-screen', condicion: 'TRANSFERENCIA' },
  { key: 'debito', label: 'Débito', icon: 'fa-credit-card', condicion: 'DEBITO' },
  { key: 'credito', label: 'Crédito', icon: 'fa-credit-card', condicion: 'CREDITO' },
  { key: 'mercadopago_qr', label: 'QR / MP', icon: 'fa-qrcode', condicion: 'MERCADOPAGO_QR' },
  { key: 'mixto', label: 'Mixto', icon: 'fa-layer-group', condicion: 'CONTRA_ENTREGA' },
  { key: 'cta', label: 'Cta. cte.', icon: 'fa-file-invoice', condicion: 'CUENTA_CORRIENTE' },
]

const MEDIOS_COBRO = [
  { key: 'efectivo', label: 'Efectivo' },
  { key: 'transferencia', label: 'Transferencia' },
  { key: 'debito', label: 'Débito' },
  { key: 'credito', label: 'Crédito' },
  { key: 'mercadopago_qr', label: 'QR / MP' },
]

const medioSel = ref('efectivo')
const pagaCon = ref('')
const mixto = ref([{ medio: 'efectivo', monto: '' }])
const ctaConfirmado = ref(false)
const vaciarArmado = ref(false)
let vaciarTimer = null

const medioActual = computed(() => MEDIOS.find(m => m.key === medioSel.value))
const esEfectivo = computed(() => medioSel.value === 'efectivo')
const esMixto = computed(() => medioSel.value === 'mixto')
const esCta = computed(() => medioSel.value === 'cta')

const total = computed(() => store.total)
const esLocal = computed(() => String(store.cliente?.id || '').startsWith('local-'))
const guardarOffline = computed(() => !props.online || esLocal.value)

const saldo = computed(() => Number(store.cliente?.saldo_cta_corriente || 0))
const limite = computed(() => Number(store.cliente?.limite_credito || 0))
const excedeLimite = computed(() => limite.value > 0 && saldo.value + total.value > limite.value)

const pagaConNumero = computed(() => Number(pagaCon.value) || 0)
const vuelto = computed(() => Math.max(0, Math.round((pagaConNumero.value - total.value) * 100) / 100))

const sumaMixto = computed(() =>
  Math.round(mixto.value.reduce((s, r) => s + (Number(r.monto) || 0), 0) * 100) / 100
)
const diferenciaMixto = computed(() =>
  Math.round((sumaMixto.value - total.value) * 100) / 100
)

const cobros = computed(() => {
  if (esCta.value) return null
  if (esMixto.value) {
    return mixto.value
      .filter(r => Number(r.monto) > 0)
      .map(r => ({ medio_pago: r.medio, monto: Math.round(Number(r.monto) * 100) / 100 }))
  }
  return [{ medio_pago: medioSel.value, monto: total.value }]
})

const mixtoValido = computed(() =>
  !esMixto.value || (mixto.value.every(r => Number(r.monto) > 0) && Math.abs(diferenciaMixto.value) < 0.005)
)

const pagaValido = computed(() =>
  !esEfectivo.value || (pagaConNumero.value >= total.value - 0.005)
)

const ctaValido = computed(() => !esCta.value || !excedeLimite.value || ctaConfirmado.value)

const valido = computed(() =>
  total.value > 0 && mixtoValido.value && pagaValido.value && ctaValido.value
)

watch(() => props.open, (abierto) => {
  if (!abierto) return
  medioSel.value = 'efectivo'
  pagaCon.value = ''
  mixto.value = [{ medio: 'efectivo', monto: '' }]
  ctaConfirmado.value = false
  vaciarArmado.value = false
  clearTimeout(vaciarTimer)
})

function onVaciar() {
  if (!store.carrito.length) return
  if (vaciarArmado.value) {
    store.vaciar()
    vaciarArmado.value = false
    return
  }
  vaciarArmado.value = true
  clearTimeout(vaciarTimer)
  vaciarTimer = setTimeout(() => { vaciarArmado.value = false }, 3000)
}

function agregarFila() {
  mixto.value.push({ medio: 'transferencia', monto: '' })
}

function quitarFila(i) {
  if (mixto.value.length > 1) mixto.value.splice(i, 1)
  else mixto.value[i] = { medio: 'efectivo', monto: '' }
}

function confirmar() {
  if (!valido.value || store.ventaEnCurso) return
  emit('confirmar', {
    condicion_pago: medioActual.value.condicion,
    cobros: cobros.value,
    pagaCon: esEfectivo.value ? pagaConNumero.value : null,
  })
}
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-250 ease-out-expo"
      enter-from-class="translate-y-full"
      leave-active-class="transition duration-200 ease-in"
      leave-to-class="translate-y-full"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-50 bg-slate-50 dark:bg-slate-950 flex flex-col"
      >
        <!-- Header -->
        <div class="bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 pt-[env(safe-area-inset-top)]">
          <div class="h-14 px-3 flex items-center gap-2 max-w-md mx-auto w-full">
            <button
              type="button"
              aria-label="Volver al catálogo"
              class="w-9 h-9 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-arrow-left"></i>
            </button>
            <h2 class="font-display font-bold text-base">Carrito</h2>
            <button
              type="button"
              class="ml-auto text-[11px] font-bold px-2.5 py-1.5 rounded-lg transition-colors outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
              :class="vaciarArmado
                ? 'bg-red-600 text-white'
                : 'text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20'"
              :disabled="!store.carrito.length"
              @click="onVaciar"
            >
              {{ vaciarArmado ? '¿Seguro?' : 'Vaciar' }}
            </button>
          </div>
          <div class="px-3 pb-2 max-w-md mx-auto w-full">
            <ClientBar :cliente="store.cliente" compact @elegir="emit('elegir-cliente')" @cobrar-saldo="emit('cobrar-saldo')" @info="emit('info-cliente')" />
          </div>
          <p v-if="!online" class="px-3 pb-2 max-w-md mx-auto w-full">
            <span class="block text-[10px] font-bold text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1.5">
              Sin conexión: la venta se guarda y se sincroniza al volver.
            </span>
          </p>
        </div>

        <!-- Contenido -->
        <div class="flex-1 overflow-y-auto overscroll-contain max-w-md mx-auto w-full">
          <!-- Líneas -->
          <div class="p-3 space-y-2">
            <p v-if="!store.carrito.length" class="text-center text-xs text-slate-400 py-10">
              El carrito está vacío.
            </p>

            <div
              v-for="l in store.carrito"
              :key="`${l.producto_id}:${l.unidad}`"
              class="flex items-center gap-2.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-2"
            >
              <div class="w-12 h-12 shrink-0 rounded-xl bg-brand-50 dark:bg-brand-900/30 flex items-center justify-center text-xl">🛒</div>
              <div class="min-w-0 flex-1">
                <p class="text-xs font-bold text-slate-900 dark:text-white leading-tight line-clamp-1">{{ l.nombre }}</p>
                <p class="text-[10px] text-slate-500 dark:text-slate-400">
                  <template v-if="l.unidad === 'bulto'">bulto <span v-if="l.unidades_por_bulto > 1">×{{ l.unidades_por_bulto }} u</span></template>
                  <template v-else>unidad</template>
                  · {{ fc(l.precio_unitario) }}
                </p>
                <p class="text-[11px] font-mono-data font-bold text-slate-900 dark:text-white mt-0.5">
                  {{ fc(l.cantidad * l.precio_unitario) }}
                </p>
              </div>
              <div class="flex flex-col items-end gap-1">
                <QuantityStepper
                  :model-value="l.cantidad"
                  size="sm"
                  @update:model-value="store.setCantidad(l, l.unidad, $event)"
                />
                <button
                  type="button"
                  aria-label="Quitar del carrito"
                  class="text-[10px] text-red-500 dark:text-red-400 hover:text-red-600 px-1"
                  @click="store.setCantidad(l, l.unidad, 0)"
                >
                  <i class="fa-solid fa-trash-can"></i> Quitar
                </button>
              </div>
            </div>
          </div>

          <!-- Totales / bultos -->
          <div class="px-3 pb-2">
            <div class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-3 space-y-1.5">
              <div
                v-for="g in store.detalleBulto"
                :key="g.grupo_id"
                class="rounded-xl bg-slate-50 dark:bg-slate-950 px-2.5 py-2"
              >
                <p class="text-[11px] font-bold text-slate-700 dark:text-slate-200">
                  Bulto {{ g.grupo_nombre }}: {{ g.unidades }} u.
                  <span v-if="g.bultos" class="text-emerald-600 dark:text-emerald-400">· {{ g.bultos }} completo(s)</span>
                </p>
                <p v-if="g.faltan" class="text-[10px] text-slate-400">
                  Faltan {{ g.faltan }} u. para el próximo precio bulto.
                </p>
                <p v-if="g.monto > 0" class="text-[10px] font-bold text-emerald-600 dark:text-emerald-400">
                  Descuento aplicado: -{{ fc(g.monto) }}
                </p>
              </div>
              <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
                <span>Subtotal</span>
                <span class="font-mono-data">{{ fc(store.subtotal) }}</span>
              </div>
              <div v-if="store.descuentoBulto > 0" class="flex justify-between text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                <span>Descuento bulto mixto</span>
                <span class="font-mono-data">-{{ fc(store.descuentoBulto) }}</span>
              </div>
              <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white border-t border-slate-200 dark:border-slate-700 pt-1.5">
                <span>Total</span>
                <span class="font-mono-data">{{ fc(total) }}</span>
              </div>
            </div>
          </div>

          <!-- Pago -->
          <div class="px-3 pb-4 space-y-2">
            <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 px-1">Pago</p>
            <div class="grid grid-cols-3 gap-1.5">
              <button
                v-for="m in MEDIOS"
                :key="m.key"
                type="button"
                class="flex flex-col items-center gap-0.5 py-2 rounded-xl border text-[10px] font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                :class="medioSel === m.key
                  ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300'
                  : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 hover:border-brand-300'"
                @click="medioSel = m.key"
              >
                <i class="fa-solid text-sm" :class="m.icon"></i>
                {{ m.label }}
              </button>
            </div>

            <!-- Efectivo: paga con / vuelto -->
            <div v-if="esEfectivo" class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div class="flex items-center gap-2">
                <label class="text-xs font-bold text-slate-600 dark:text-slate-300 shrink-0">Paga con</label>
                <input
                  v-model="pagaCon"
                  type="number"
                  inputmode="decimal"
                  step="0.01"
                  min="0"
                  placeholder="0,00"
                  class="flex-1 min-w-0 px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-right font-mono-data outline-none focus:border-brand-500"
                />
              </div>
              <div class="flex gap-1.5">
                <button
                  v-for="(monto, i) in [total, 5000, 10000, 20000]"
                  :key="i"
                  type="button"
                  class="flex-1 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-[10px] font-bold font-mono-data text-slate-600 dark:text-slate-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 hover:text-brand-700 dark:hover:text-brand-300 transition-colors"
                  @click="pagaCon = Number(monto)"
                >{{ fc(monto) }}</button>
              </div>
              <div
                v-if="pagaConNumero > 0"
                class="flex items-center justify-between text-sm"
              >
                <span class="text-xs font-bold" :class="pagaValido ? 'text-slate-500 dark:text-slate-400' : 'text-red-600'">
                  {{ pagaValido ? 'Vuelto' : 'Le falta plata al cliente' }}
                </span>
                <span
                  class="font-mono-data font-bold"
                  :class="pagaValido ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600'"
                >{{ fc(vuelto) }}</span>
              </div>
            </div>

            <!-- Mixto -->
            <div v-else-if="esMixto" class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div
                v-for="(fila, i) in mixto"
                :key="i"
                class="flex gap-1.5"
              >
                <select
                  v-model="fila.medio"
                  class="w-28 shrink-0 px-2 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
                >
                  <option v-for="m in MEDIOS_COBRO" :key="m.key" :value="m.key">{{ m.label }}</option>
                </select>
                <input
                  v-model="fila.monto"
                  type="number"
                  inputmode="decimal"
                  step="0.01"
                  min="0"
                  placeholder="0,00"
                  class="flex-1 min-w-0 px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-right font-mono-data outline-none focus:border-brand-500"
                />
                <button
                  type="button"
                  aria-label="Quitar fila"
                  class="w-8 rounded-xl text-slate-400 hover:text-red-500 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  @click="quitarFila(i)"
                ><i class="fa-solid fa-xmark"></i></button>
              </div>
              <button
                type="button"
                class="text-[11px] font-bold text-brand-600 dark:text-brand-400 hover:underline"
                @click="agregarFila"
              ><i class="fa-solid fa-plus mr-1"></i> Agregar medio</button>
              <p
                class="text-[11px] font-bold"
                :class="Math.abs(diferenciaMixto) < 0.005 ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'"
              >
                {{ Math.abs(diferenciaMixto) < 0.005
                  ? 'Cuadra con el total'
                  : (diferenciaMixto > 0 ? `Sobra ${fc(diferenciaMixto)}` : `Falta ${fc(Math.abs(diferenciaMixto))}`) }}
              </p>
            </div>

            <!-- Cuenta corriente -->
            <div v-else-if="esCta" class="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-3 space-y-1.5">
              <div class="flex justify-between text-xs">
                <span class="text-slate-500 dark:text-slate-400">Saldo actual</span>
                <span class="font-mono-data font-bold">{{ fc(saldo) }}</span>
              </div>
              <div class="flex justify-between text-xs">
                <span class="text-slate-500 dark:text-slate-400">Límite</span>
                <span class="font-mono-data font-bold">{{ limite > 0 ? fc(limite) : 'Sin límite' }}</span>
              </div>
              <div class="flex justify-between text-sm">
                <span class="font-bold">Saldo resultante</span>
                <span class="font-mono-data font-bold" :class="excedeLimite ? 'text-red-600 dark:text-red-400' : 'text-slate-900 dark:text-white'">
                  {{ fc(saldo + total) }}
                </span>
              </div>
              <label
                v-if="excedeLimite"
                class="flex items-start gap-2 text-[11px] text-red-700 dark:text-red-300 bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-800 rounded-xl p-2 cursor-pointer"
              >
                <input v-model="ctaConfirmado" type="checkbox" class="mt-0.5 accent-brand-600" />
                <span>Supera el límite de crédito del cliente. Confirmar de todos modos.</span>
              </label>
              <p v-else class="text-[10px] text-slate-400">No se registra cobro: suma al saldo del cliente.</p>
            </div>
          </div>
        </div>

        <!-- Barra de confirmación -->
        <div class="border-t border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur px-3 py-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
          <div class="max-w-md mx-auto w-full space-y-1.5">
            <p v-if="guardarOffline" class="text-[10px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1 text-center">
              <i class="fa-solid fa-cloud-arrow-down mr-1"></i>
              Se guarda en el teléfono y se sincroniza al volver la conexión.
            </p>
            <div class="flex items-center gap-3">
              <div class="min-w-0">
                <span class="block text-[10px] text-slate-400 uppercase font-bold">Total</span>
                <span class="block text-xl font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(total) }}</span>
              </div>
              <button
                type="button"
                class="flex-1 min-w-0 py-3.5 rounded-2xl text-white text-sm font-bold transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 flex items-center justify-center gap-2"
                :class="guardarOffline ? 'bg-amber-600 hover:bg-amber-700 active:bg-amber-800 focus-visible:ring-amber-500/50' : 'bg-emerald-600 hover:bg-emerald-700 active:bg-emerald-800 focus-visible:ring-emerald-500/50'"
                :disabled="!valido || store.ventaEnCurso"
                @click="confirmar"
              >
                <i v-if="store.ventaEnCurso" class="fa-solid fa-circle-notch animate-spin"></i>
                <i v-else class="fa-solid" :class="guardarOffline ? 'fa-cloud-arrow-down' : 'fa-check'"></i>
                {{ guardarOffline ? 'Guardar venta offline' : 'Confirmar venta' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
