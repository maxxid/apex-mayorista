<script setup>
import { computed, ref, watch } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc, formatDateTime } from '@/composables/useUtils'
import { medioLabel } from '@/composables/useBluetoothPrinter'

const props = defineProps({
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['close', 'cerrada'])

const store = useAutoventaStore()
const toast = useToastStore()

const armado = ref(false)
const cerrando = ref(false)
let timer = null

const caja = computed(() => store.ruta?.caja || null)
const abierta = computed(() => (caja.value?.estado || '') === 'ABIERTA')
const medios = computed(() => Object.entries(caja.value?.totales_por_medio || {}).filter(([, v]) => Number(v) > 0))

watch(() => props.open, (abierto) => {
  if (abierto) {
    armado.value = false
    clearTimeout(timer)
  }
})

async function cerrarRuta() {
  if (!abierta.value || cerrando.value) return
  if (!armado.value) {
    armado.value = true
    clearTimeout(timer)
    timer = setTimeout(() => { armado.value = false }, 3500)
    return
  }
  clearTimeout(timer)
  armado.value = false
  cerrando.value = true
  try {
    const resumen = await store.cerrarRuta()
    toast.success(`Ruta cerrada y rendida: ${fc(resumen?.total || 0)}`)
    emit('cerrada')
    emit('close')
  } catch (e) {
    toast.error(e?.message || 'No se pudo cerrar la ruta')
  } finally {
    cerrando.value = false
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
      <div v-if="open" class="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-end sm:items-center sm:justify-center" @click.self="emit('close')">
        <div class="w-full sm:max-w-sm bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl max-h-[92vh] flex flex-col">
          <div class="px-4 pt-4 pb-2 flex items-center gap-2">
            <i class="fa-solid fa-vault text-brand-600 dark:text-brand-400"></i>
            <h2 class="font-display font-bold text-base flex-1">Caja de la ruta</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 pb-4 space-y-3 overflow-y-auto">
            <div class="flex items-center gap-2">
              <span
                class="text-[10px] font-bold px-2 py-0.5 rounded-full"
                :class="abierta ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-slate-800'"
              >{{ caja?.estado || 'SIN_CAJA' }}</span>
              <span v-if="caja?.cerrado_at" class="text-[10px] text-slate-400">{{ formatDateTime(caja.cerrado_at) }}</span>
            </div>

            <div class="rounded-2xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div class="flex justify-between text-xs">
                <span class="text-slate-500 dark:text-slate-400">Cambio inicial</span>
                <span class="font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(caja?.monto_inicial || 0) }}</span>
              </div>
              <div class="border-t border-dashed border-slate-200 dark:border-slate-700"></div>
              <div v-for="[medio, monto] in medios" :key="medio" class="flex justify-between text-xs">
                <span class="text-slate-500 dark:text-slate-400">{{ medioLabel(medio) }}</span>
                <span class="font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(monto) }}</span>
              </div>
              <p v-if="!medios.length" class="text-[11px] text-slate-400">Todavía no hay cobros registrados.</p>
              <div class="border-t border-slate-200 dark:border-slate-700"></div>
              <div class="flex justify-between">
                <span class="text-xs font-bold text-slate-700 dark:text-slate-200">Total cobrado</span>
                <span class="font-mono-data font-bold text-lg text-emerald-600 dark:text-emerald-400">{{ fc(caja?.total || 0) }}</span>
              </div>
              <div v-if="store.cobrosSinSincronizar > 0" class="flex justify-between text-xs text-amber-700 dark:text-amber-300">
                <span>Además, sin sincronizar</span>
                <span class="font-mono-data font-bold">{{ fc(store.cobrosSinSincronizar) }}</span>
              </div>
            </div>

            <p class="text-[10px] text-slate-400 leading-relaxed">
              Al cerrar, los cobros se rinden contra la caja de la sucursal.
              El cambio inicial no se cuenta como ingreso.
            </p>
          </div>

          <div class="p-4 pt-0 pb-[calc(1rem+env(safe-area-inset-bottom))]">
            <p v-if="!store.online || store.operacionesRutaPendientes" class="text-[10px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1.5 mb-2 text-center">
              No se puede cerrar la ruta:
              {{ !store.online ? 'sin conexión' : `${store.operacionesRutaPendientes} operación(es) sin sincronizar` }}.
            </p>
            <button
              type="button"
              class="w-full py-3.5 rounded-2xl text-sm font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-red-500/50"
              :class="armado ? 'bg-red-600 text-white' : 'bg-red-50 dark:bg-red-900/30 text-red-600 dark:text-red-300 border border-red-200 dark:border-red-800 hover:bg-red-100 dark:hover:bg-red-900/50'"
              :disabled="!abierta || !store.online || cerrando || store.operacionesRutaPendientes > 0"
              @click="cerrarRuta"
            >
              <i class="fa-solid fa-lock mr-1.5"></i>
              {{ armado ? '¿Confirmar cierre de ruta?' : 'Cerrar ruta y rendir' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
