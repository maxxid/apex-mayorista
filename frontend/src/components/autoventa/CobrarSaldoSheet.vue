<script setup>
import { computed, ref, watch } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'
import { useScrollLock } from '@/composables/useScrollLock'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'cobrado'])

const store = useAutoventaStore()
const toast = useToastStore()
useScrollLock(() => props.open)

const MEDIOS = [
  { key: 'efectivo', label: 'Efectivo', icon: 'fa-money-bill' },
  { key: 'transferencia', label: 'Transfer.', icon: 'fa-mobile-screen' },
  { key: 'debito', label: 'Débito', icon: 'fa-credit-card' },
  { key: 'credito', label: 'Crédito', icon: 'fa-credit-card' },
  { key: 'mercadopago_qr', label: 'QR / MP', icon: 'fa-qrcode' },
]

const monto = ref(0)
const medio = ref('efectivo')
const enviando = ref(false)
const errorMsg = ref('')

const round2 = (n) => Math.round((Number(n) || 0) * 100) / 100
const saldo = computed(() => round2(store.cliente?.saldo_cta_corriente || 0))
const montoNum = computed(() => round2(monto.value))
const excede = computed(() => montoNum.value > saldo.value + 0.005)
const restante = computed(() => round2(Math.max(0, saldo.value - montoNum.value)))
const valido = computed(() => props.online && montoNum.value > 0 && !excede.value)
const textoBoton = computed(() => montoNum.value > 0 ? `Cobrar ${fc(montoNum.value)}` : 'Cobrar')
const inicial = computed(() => (store.cliente?.nombre || '?').trim().charAt(0).toUpperCase())

watch(() => props.open, (abierto) => {
  if (!abierto) return
  monto.value = saldo.value
  medio.value = 'efectivo'
  errorMsg.value = ''
  enviando.value = false
})

function cobrarTodo() {
  monto.value = saldo.value
}

async function confirmar() {
  if (!valido.value || enviando.value) return
  enviando.value = true
  errorMsg.value = ''
  try {
    const data = await store.cobrarSaldo({ monto: montoNum.value, medio_pago: medio.value })
    toast.success(`Cobro registrado: ${fc(montoNum.value)} · saldo ${fc(data?.cobro?.saldo_nuevo ?? restante.value)}`)
    emit('cobrado', data)
    emit('close')
  } catch (e) {
    errorMsg.value = e?.data?.detail || e?.message || 'No se pudo registrar el cobro'
    toast.error(errorMsg.value)
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 translate-y-6"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0 translate-y-6"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-[65] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-sm bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl max-h-[92vh] flex flex-col">
          <div class="px-4 pt-4 pb-2 flex items-center gap-2">
            <i class="fa-solid fa-hand-holding-dollar text-emerald-600 dark:text-emerald-400"></i>
            <h2 class="font-display font-bold text-base flex-1">Cobrar saldo pendiente</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 pb-4 space-y-3 overflow-y-auto overscroll-contain">
            <div class="flex items-center gap-2.5 rounded-2xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-2.5">
              <span class="w-9 h-9 shrink-0 rounded-full bg-brand-100 dark:bg-brand-900/40 text-brand-700 dark:text-brand-300 flex items-center justify-center text-sm font-bold">
                {{ inicial }}
              </span>
              <span class="min-w-0 flex-1">
                <span class="block text-sm font-bold text-slate-900 dark:text-white truncate">{{ store.cliente?.nombre }}</span>
                <span class="block text-[10px] text-slate-500 dark:text-slate-400 truncate">
                  {{ store.cliente?.zona_nombre || store.cliente?.subzona_nombre || 'Sin zona' }}
                  <template v-if="store.cliente?.lista_precio_nombre"> · {{ store.cliente.lista_precio_nombre }}</template>
                </span>
              </span>
            </div>

            <div class="rounded-2xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-800 p-3 flex items-center justify-between">
              <span class="text-[10px] uppercase tracking-wider font-bold text-rose-500">Deuda actual</span>
              <span class="font-mono-data font-bold text-xl text-rose-600 dark:text-rose-400">{{ fc(saldo) }}</span>
            </div>

            <p v-if="!online" class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
              <i class="fa-solid fa-plug-circle-xmark mr-1"></i>
              Necesitás conexión para cobrar un saldo pendiente.
            </p>

            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Monto a cobrar</label>
                <button
                  type="button"
                  class="text-[11px] font-bold text-brand-600 dark:text-brand-400 hover:underline"
                  @click="cobrarTodo"
                >Cobrar todo ({{ fc(saldo) }})</button>
              </div>
              <div class="relative">
                <span class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 font-semibold">$</span>
                <input
                  v-model.number="monto"
                  type="number"
                  inputmode="decimal"
                  step="0.01"
                  min="0"
                  :max="saldo"
                  class="w-full pl-7 pr-3 py-2.5 text-lg font-mono-data font-bold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                />
              </div>
              <p v-if="excede" class="text-[11px] font-semibold text-rose-600 dark:text-rose-400 mt-1">
                El monto no puede superar la deuda ({{ fc(saldo) }}).
              </p>
              <div v-else-if="montoNum > 0" class="flex justify-between text-[11px] mt-1">
                <span class="text-slate-500 dark:text-slate-400">Queda debiendo</span>
                <span class="font-mono-data font-bold" :class="restante > 0 ? 'text-slate-700 dark:text-slate-200' : 'text-emerald-600 dark:text-emerald-400'">
                  {{ restante > 0 ? fc(restante) : 'Saldo saldado' }}
                </span>
              </div>
            </div>

            <div>
              <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">Medio de pago</label>
              <div class="grid grid-cols-3 gap-1.5">
                <button
                  v-for="m in MEDIOS"
                  :key="m.key"
                  type="button"
                  class="flex flex-col items-center gap-0.5 py-2 rounded-xl border text-[10px] font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :class="medio === m.key
                    ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300'
                    : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 hover:border-brand-300'"
                  @click="medio = m.key"
                >
                  <i class="fa-solid text-sm" :class="m.icon"></i>
                  {{ m.label }}
                </button>
              </div>
            </div>

            <p class="text-[10px] text-slate-400 leading-relaxed">
              El cobro entra a la caja de la ruta y se rinde junto con los demás cobros.
              Baja la deuda del cliente en el momento.
            </p>

            <p v-if="errorMsg" class="text-[11px] font-semibold text-rose-600 dark:text-rose-400">{{ errorMsg }}</p>
          </div>

          <div class="border-t border-slate-200 dark:border-slate-800 p-4 pt-3 pb-[calc(1rem+env(safe-area-inset-bottom))] flex gap-2">
            <button
              type="button"
              class="flex-1 py-3 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              :disabled="enviando"
              @click="emit('close')"
            >Cancelar</button>
            <button
              type="button"
              class="flex-1 py-3 rounded-2xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700 active:bg-emerald-800 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 flex items-center justify-center gap-2"
              :disabled="!valido || enviando"
              @click="confirmar"
            >
              <i v-if="enviando" class="fa-solid fa-circle-notch animate-spin"></i>
              <i v-else class="fa-solid fa-check"></i>
              {{ enviando ? 'Cobrando…' : textoBoton }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
