<script setup>
import { ref, computed, watch } from 'vue'
import { useScrollLock } from '@/composables/useScrollLock'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
  online: { type: Boolean, default: true },
  conCarrito: { type: Boolean, default: false },
  guardando: { type: Boolean, default: false },
})

const emit = defineEmits(['close', 'registrar'])

useScrollLock(() => props.open)

const MOTIVOS = [
  { key: 'sin_plata', label: 'Sin plata', icon: 'fa-money-bill' },
  { key: 'sin_stock', label: 'Sin stock', icon: 'fa-box-open' },
  { key: 'sin_espacio', label: 'Sin espacio', icon: 'fa-warehouse' },
  { key: 'precio_alto', label: 'Precio alto', icon: 'fa-tag' },
  { key: 'cerrado', label: 'Cerrado', icon: 'fa-store-slash' },
  { key: 'ausente', label: 'Ausente', icon: 'fa-user-slash' },
  { key: 'otro', label: 'Otro', icon: 'fa-ellipsis' },
]

const motivo = ref('sin_plata')
const detalle = ref('')

const esLocal = computed(() => String(props.cliente?.id || '').startsWith('local-'))
const guardarOffline = computed(() => !props.online || esLocal.value)

const detalleRequerido = computed(() => motivo.value === 'otro' && !detalle.value.trim())
const valido = computed(() => Boolean(motivo.value) && !detalleRequerido.value)

watch(() => props.open, (abierto) => {
  if (!abierto) return
  motivo.value = 'sin_plata'
  detalle.value = ''
})

function confirmar() {
  if (!valido.value || props.guardando) return
  emit('registrar', { motivo: motivo.value, detalle: detalle.value.trim() })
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
      <div
        v-if="open"
        class="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        @click.self="!guardando && emit('close')"
      >
        <div class="w-full sm:max-w-sm bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col max-h-[92vh] overflow-hidden">
          <!-- Encabezado -->
          <div class="p-5 pb-3 flex flex-col items-center text-center gap-2">
            <span class="w-14 h-14 rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-600 dark:text-amber-400 flex items-center justify-center">
              <i class="fa-solid fa-store-slash text-2xl"></i>
            </span>
            <h2 class="font-display font-bold text-lg text-slate-900 dark:text-white">Visita sin compra</h2>
            <p v-if="cliente" class="text-xs text-slate-500 dark:text-slate-400 leading-snug">
              <span class="font-bold text-slate-700 dark:text-slate-200">{{ cliente.nombre }}</span>
              <span class="block">Elegí el motivo para cerrar la visita.</span>
            </p>
          </div>

          <div class="px-5 pb-4 space-y-3 overflow-y-auto overscroll-contain">
            <p
              v-if="conCarrito"
              class="text-[11px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-xl px-2.5 py-2"
            >
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              Se descartan los productos del carrito. No se registra venta ni pedido.
            </p>

            <div>
              <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 px-1 mb-1.5">
                ¿Por qué no compró?
              </p>
              <div class="grid grid-cols-2 gap-1.5">
                <button
                  v-for="m in MOTIVOS"
                  :key="m.key"
                  type="button"
                  class="flex items-center gap-2 px-2.5 py-2 rounded-xl border text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-amber-500/40"
                  :class="motivo === m.key
                    ? 'border-amber-500 bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300'
                    : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:border-amber-300 dark:hover:border-amber-700'"
                  :aria-pressed="motivo === m.key"
                  @click="motivo = m.key"
                >
                  <i class="fa-solid text-[11px] opacity-80" :class="m.icon"></i>
                  {{ m.label }}
                </button>
              </div>
            </div>

            <div>
              <label class="block text-[10px] font-bold uppercase tracking-wide text-slate-400 px-1 mb-1.5">
                Detalle
                <span class="normal-case font-semibold text-slate-400">
                  {{ motivo === 'otro' ? '(obligatorio para Otro)' : '(opcional)' }}
                </span>
              </label>
              <input
                v-model="detalle"
                type="text"
                maxlength="140"
                :placeholder="motivo === 'otro' ? 'Contá brevemente qué pasó' : 'Ej: vuelve mañana, estaba cerrado…'"
                class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-amber-500 focus:ring-2 focus:ring-amber-500/20"
                @keydown.enter.prevent="confirmar"
              />
            </div>

            <p
              v-if="guardarOffline"
              class="text-[10px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1.5 text-center"
            >
              <i class="fa-solid fa-cloud-arrow-down mr-1"></i>
              Sin conexión: la visita se guarda con su hora real y se sincroniza al volver.
            </p>
          </div>

          <!-- Acciones -->
          <div class="border-t border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 px-5 py-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] grid grid-cols-[auto_1fr] gap-2">
            <button
              type="button"
              class="px-4 py-3 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="guardando"
              @click="emit('close')"
            >Cancelar</button>
            <button
              type="button"
              class="py-3 rounded-2xl bg-amber-500 text-white text-sm font-bold hover:bg-amber-600 active:bg-amber-700 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-amber-500/50 flex items-center justify-center gap-2"
              :disabled="!valido || guardando"
              @click="confirmar"
            >
              <i v-if="guardando" class="fa-solid fa-circle-notch animate-spin"></i>
              <i v-else class="fa-solid" :class="guardarOffline ? 'fa-cloud-arrow-down' : 'fa-check'"></i>
              {{ guardando ? 'Registrando…' : (guardarOffline ? 'Guardar visita offline' : 'Registrar visita') }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
