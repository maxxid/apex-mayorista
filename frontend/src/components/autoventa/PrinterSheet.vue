<script setup>
import { computed, watch } from 'vue'
import { useBluetoothPrinter } from '@/composables/useBluetoothPrinter'
import { useToastStore } from '@/stores/toasts'

const props = defineProps({
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['close'])

const toast = useToastStore()
const printer = useBluetoothPrinter()

const pendientesCount = computed(() => printer.pendientes.value.length)

const estadoTexto = computed(() => {
  if (!printer.supported.value) return 'Este navegador no soporta Web Bluetooth'
  if (printer.connecting.value) return 'Conectando…'
  if (printer.connected.value) return `Conectada: ${printer.deviceName.value || 'impresora'}`
  if (printer.enabled.value) return 'Activada, sin conectar'
  return 'Desactivada'
})

const estadoIcono = computed(() => {
  if (!printer.supported.value) return 'fa-circle-exclamation text-amber-500'
  if (printer.connecting.value) return 'fa-circle-notch animate-spin text-brand-500'
  if (printer.connected.value) return 'fa-circle-check text-emerald-500'
  return 'fa-circle-xmark text-slate-400'
})

async function flushPendientes() {
  if (!printer.connected.value || !printer.pendientes.value.length) return 0
  const resultados = await printer.printPending()
  const ok = resultados.filter(r => r.ok).length
  const fail = resultados.filter(r => !r.ok).length
  if (ok) toast.success(`${ok} ticket(s) pendiente(s) impreso(s)`)
  if (fail) toast.warning(`${fail} ticket(s) pendiente(s) no se pudieron imprimir`)
  return ok
}

watch(() => props.open, async (abierto) => {
  if (abierto && printer.enabled.value && !printer.connected.value) {
    const ok = await printer.reconectar()
    if (ok) await flushPendientes()
  }
})

async function onConnect() {
  try {
    await printer.connect()
    // Conectar desde esta hoja implica que se quiere imprimir al confirmar ventas.
    printer.setEnabled(true)
    toast.success(`Impresora conectada: ${printer.deviceName.value}`)
    await flushPendientes()
  } catch (e) {
    toast.error(e?.message || 'No se pudo conectar la impresora')
  }
}

async function onTest() {
  try {
    await printer.testPrint()
    toast.success('Impresión de prueba enviada')
  } catch (e) {
    toast.error(e?.message || 'No se pudo imprimir la prueba')
  }
}

async function onPendientes() {
  const resultados = await printer.printPending()
  const ok = resultados.filter(r => r.ok).length
  const fail = resultados.filter(r => !r.ok).length
  if (ok) toast.success(`${ok} ticket(s) impreso(s)`)
  if (fail) toast.warning(`${fail} quedó sin imprimir`)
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
        <div class="w-full sm:max-w-md bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl max-h-[92vh] flex flex-col">
          <div class="px-4 pt-4 pb-2 flex items-center gap-2">
            <i class="fa-solid fa-print text-brand-600 dark:text-brand-400"></i>
            <h2 class="font-display font-bold text-base flex-1">Impresora portátil</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 pb-4 space-y-3 overflow-y-auto">
            <!-- Toggle principal -->
            <div class="flex items-center gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 p-3">
              <i class="fa-solid fa-bluetooth text-lg" :class="printer.enabled.value ? 'text-brand-600 dark:text-brand-400' : 'text-slate-300 dark:text-slate-600'"></i>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-bold text-slate-900 dark:text-white">Impresora Bluetooth</p>
                <p class="text-[10px] text-slate-400">Se usa al confirmar cada venta</p>
              </div>
              <button
                type="button"
                role="switch"
                :aria-checked="printer.enabled.value"
                class="w-11 h-6 rounded-full transition-colors relative shrink-0 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                :class="printer.enabled.value ? 'bg-brand-600' : 'bg-slate-300 dark:bg-slate-700'"
                @click="printer.setEnabled(!printer.enabled.value)"
              >
                <span
                  class="absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform"
                  :class="printer.enabled.value ? 'translate-x-5' : ''"
                ></span>
              </button>
            </div>

            <!-- Estado / conexión -->
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid text-sm" :class="estadoIcono"></i>
                <p class="text-xs font-bold text-slate-700 dark:text-slate-200 truncate">{{ estadoTexto }}</p>
              </div>
              <p v-if="printer.error.value && !printer.connected.value" class="text-[10px] text-red-600 dark:text-red-400">
                {{ printer.error.value }}
              </p>
              <div class="flex gap-2">
                <button
                  v-if="!printer.connected.value"
                  type="button"
                  class="flex-1 py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :disabled="!printer.supported.value || printer.connecting.value"
                  @click="onConnect"
                >
                  <i v-if="printer.connecting.value" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
                  <i v-else class="fa-solid fa-bluetooth mr-1"></i>
                  Conectar impresora
                </button>
                <button
                  v-else
                  type="button"
                  class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  @click="printer.disconnect()"
                >Desconectar</button>
                <button
                  type="button"
                  class="px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :disabled="!printer.connected.value"
                  @click="onTest"
                >Prueba</button>
              </div>
            </div>

            <!-- Pendientes -->
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-3 flex items-center gap-3">
              <span
                class="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold shrink-0"
                :class="pendientesCount > 0 ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300' : 'bg-slate-100 text-slate-400 dark:bg-slate-800'"
              >{{ pendientesCount }}</span>
              <div class="min-w-0 flex-1">
                <p class="text-xs font-bold text-slate-900 dark:text-white">Tickets pendientes</p>
                <p class="text-[10px] text-slate-400">Ventas que no pudieron imprimirse</p>
              </div>
              <button
                type="button"
                class="shrink-0 px-3 py-2 rounded-xl bg-brand-600 text-white text-[11px] font-bold hover:bg-brand-700 transition-colors disabled:opacity-40 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                :disabled="!pendientesCount || !printer.connected.value"
                @click="onPendientes"
              >Imprimir</button>
            </div>

            <!-- Preferencias -->
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-3">
              <div>
                <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1.5">Ancho de papel</p>
                <div class="flex gap-1.5">
                  <button
                    v-for="w in [32, 48]"
                    :key="w"
                    type="button"
                    class="flex-1 py-2 rounded-xl border text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                    :class="printer.ancho.value === w
                      ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300'
                      : 'border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400'"
                    @click="printer.setAncho(w)"
                  >{{ w }} car. ({{ w === 32 ? '58mm' : '80mm' }})</button>
                </div>
              </div>
              <div class="flex items-center gap-3">
                <div class="min-w-0 flex-1">
                  <p class="text-xs font-bold text-slate-700 dark:text-slate-200">Acentos y ñ</p>
                  <p class="text-[10px] text-slate-400">Desactivalo si salen caracteres raros</p>
                </div>
                <button
                  type="button"
                  role="switch"
                  :aria-checked="printer.acentos.value"
                  class="w-11 h-6 rounded-full transition-colors relative shrink-0 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :class="printer.acentos.value ? 'bg-brand-600' : 'bg-slate-300 dark:bg-slate-700'"
                  @click="printer.setAcentos(!printer.acentos.value)"
                >
                  <span
                    class="absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform"
                    :class="printer.acentos.value ? 'translate-x-5' : ''"
                  ></span>
                </button>
              </div>
            </div>

            <p class="text-[10px] text-slate-400 leading-relaxed">
              Requiere Chrome en Android, la app abierta por HTTPS, Bluetooth encendido y la impresora
              en modo emparejamiento. Si no aparece, tocá “Conectar impresora” y elegila de la lista.
              Al conectar se imprimen los tickets que hayan quedado en cola.
            </p>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
