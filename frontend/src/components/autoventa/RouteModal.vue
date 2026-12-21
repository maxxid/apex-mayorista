<script setup>
import { ref } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  cargando: { type: Boolean, default: false },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['iniciar'])

const monto = ref(0)

const MONTOS_RAPIDOS = [0, 5000, 10000, 20000]

function iniciar() {
  if (props.cargando) return
  emit('iniciar', Number(monto.value) || 0)
}
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0"
    >
      <div v-if="open" class="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
        <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-3xl shadow-2xl p-5 space-y-4">
          <div class="text-center space-y-1.5">
            <span class="w-14 h-14 mx-auto rounded-full bg-brand-100 dark:bg-brand-900/40 text-brand-600 dark:text-brand-400 flex items-center justify-center">
              <i class="fa-solid fa-route text-2xl"></i>
            </span>
            <h2 class="font-display font-bold text-lg text-slate-900 dark:text-white">Iniciar ruta del día</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Se abre una caja flotante para cobrar en la calle. Al cierre se rinde contra la caja de la sucursal.
            </p>
          </div>

          <div class="space-y-2">
            <label class="block text-xs font-bold text-slate-600 dark:text-slate-300">
              Cambio inicial (efectivo que llevás)
            </label>
            <input
              v-model.number="monto"
              type="number"
              inputmode="decimal"
              step="1"
              min="0"
              placeholder="0"
              class="w-full px-4 py-3 text-right font-mono-data text-lg rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/30"
            />
            <div class="flex gap-1.5">
              <button
                v-for="m in MONTOS_RAPIDOS"
                :key="m"
                type="button"
                class="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-slate-800 text-[11px] font-bold font-mono-data text-slate-600 dark:text-slate-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 hover:text-brand-700 dark:hover:text-brand-300 transition-colors"
                @click="monto = m"
              >{{ fc(m) }}</button>
            </div>
          </div>

          <p
            v-if="!online"
            class="text-[11px] font-semibold text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-xl px-3 py-2 text-center"
          >
            <i class="fa-solid fa-plug-circle-xmark mr-1"></i>
            Sin conexión no se puede iniciar una ruta nueva. Conectate y prepará el modo offline antes de salir.
          </p>

          <button
            type="button"
            class="w-full py-3.5 rounded-2xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
            :disabled="cargando || !online"
            @click="iniciar"
          >
            <i v-if="cargando" class="fa-solid fa-circle-notch animate-spin mr-1.5"></i>
            <i v-else class="fa-solid fa-play mr-1.5"></i>
            Iniciar ruta
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
