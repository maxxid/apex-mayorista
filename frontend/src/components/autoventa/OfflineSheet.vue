<script setup>
import { computed } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['close'])

const store = useAutoventaStore()
const toast = useToastStore()

const preparadoTexto = computed(() => {
  const ts = store.offlineMeta?.preparedAt
  if (!ts) return 'Todavía no se descargó'
  try {
    return new Date(ts).toLocaleString('es-AR', {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    })
  } catch { return '—' }
})

const errores = computed(() => store.cola.filter(o => o.estado === 'error').length)

function etiquetaOp(op) {
  if (op.tipo === 'cliente') return 'Cliente nuevo'
  if (op.tipo === 'visita') return 'Visita sin compra'
  return op.solo_pedido ? `Pedido ${op.numero_local || ''}` : `Venta ${op.numero_local || ''}`
}

async function preparar() {
  try {
    await store.prepararOffline()
  } catch { /* el store ya avisó */ }
}

async function sincronizar() {
  const { subidas, errores: fallas } = await store.sincronizarCola()
  if (!subidas && !fallas) toast.info('No hay nada para sincronizar')
}

async function reintentar() {
  await store.reintentarCola()
}

async function probar() {
  const ok = await store.probarConexion()
  if (ok) toast.success('Conexión restablecida')
  else toast.error('Seguimos sin conexión')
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
            <i class="fa-solid text-brand-600 dark:text-brand-400" :class="store.online ? 'fa-cloud' : 'fa-cloud-arrow-down'"></i>
            <h2 class="font-display font-bold text-base flex-1">Modo offline</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 pb-4 space-y-3 overflow-y-auto">
            <!-- Estado -->
            <div class="flex items-center gap-3 rounded-2xl border border-slate-200 dark:border-slate-800 p-3">
              <span
                class="w-9 h-9 rounded-full flex items-center justify-center shrink-0"
                :class="store.online ? 'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/40 dark:text-emerald-300' : 'bg-amber-100 text-amber-600 dark:bg-amber-900/40 dark:text-amber-300'"
              >
                <i class="fa-solid" :class="store.online ? 'fa-wifi' : 'fa-plug-circle-xmark'"></i>
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-bold text-slate-900 dark:text-white">
                  {{ store.online ? 'Con conexión' : 'Sin conexión' }}
                </p>
                <p class="text-[10px] text-slate-400">
                  {{ store.online ? 'Ventas, pedidos y visitas se registran en el servidor.' : 'Ventas, pedidos y visitas se guardan en el teléfono.' }}
                </p>
              </div>
              <button
                v-if="!store.online"
                type="button"
                class="shrink-0 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-[10px] font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                @click="probar"
              >Probar</button>
            </div>

            <!-- Preparar -->
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-download text-brand-600 dark:text-brand-400 text-sm"></i>
                <div class="min-w-0 flex-1">
                  <p class="text-xs font-bold text-slate-900 dark:text-white">Catálogo para vender sin señal</p>
                  <p class="text-[10px] text-slate-400">Última descarga: {{ preparadoTexto }}</p>
                </div>
              </div>
              <p v-if="store.preparandoOffline" class="text-[11px] text-brand-600 dark:text-brand-300 font-semibold">
                <i class="fa-solid fa-circle-notch animate-spin mr-1"></i>{{ store.offlineProgress }}
              </p>
              <button
                type="button"
                class="w-full py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                :disabled="!store.online || store.preparandoOffline"
                @click="preparar"
              >
                <i class="fa-solid fa-download mr-1"></i>
                {{ store.offlineListo ? 'Actualizar catálogo offline' : 'Preparar modo offline' }}
              </button>
              <p class="text-[10px] text-slate-400 leading-relaxed">
                Descarga clientes, zonas y los catálogos de cada lista de precios.
                Hacelo con Wi-Fi antes de salir a la calle.
              </p>
            </div>

            <!-- Cola -->
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
              <div class="flex items-center gap-2">
                <i class="fa-solid fa-clock-rotate-left text-amber-500 text-sm"></i>
                <p class="text-xs font-bold text-slate-900 dark:text-white flex-1">
                  Pendientes de sincronizar
                </p>
                <span class="text-[10px] font-mono-data text-slate-400">{{ store.cola.length }}</span>
              </div>

              <p v-if="!store.cola.length" class="text-[11px] text-slate-400">
                No hay ventas, pedidos, visitas ni clientes pendientes.
              </p>
              <div v-else class="space-y-1.5">
                <div
                  v-for="op in store.cola"
                  :key="op.id"
                  class="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 px-2.5 py-2"
                >
                  <div class="flex items-center gap-2">
                    <span class="text-[11px] font-bold text-slate-700 dark:text-slate-200">
                      {{ etiquetaOp(op) }}
                    </span>
                    <span
                      class="ml-auto text-[9px] font-bold px-1.5 py-0.5 rounded"
                      :class="op.estado === 'error'
                        ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300'
                        : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'"
                    >{{ op.estado === 'error' ? 'REVISAR' : 'PENDIENTE' }}</span>
                  </div>
                  <div class="flex items-center gap-2 text-[10px] text-slate-400">
                    <template v-if="op.tipo === 'visita'">
                      <span class="truncate">{{ op.cliente_nombre || `Cliente: ${op.payload?.cliente_id || ''}` }}</span>
                      <span v-if="op.motivo_no_compra" class="truncate">· {{ op.motivo_no_compra }}</span>
                    </template>
                    <template v-else>
                      <span v-if="op.ticket?.total || op.total">{{ fc(op.ticket?.total || op.total) }}</span>
                      <span v-if="op.payload?.nombre">{{ op.payload.nombre }}</span>
                      <span v-if="op.cliente_nombre" class="truncate">{{ op.cliente_nombre }}</span>
                      <span v-else-if="op.payload?.cliente_id" class="truncate">Cliente: {{ op.payload.cliente_id }}</span>
                    </template>
                  </div>
                  <p v-if="op.error" class="text-[10px] text-red-600 dark:text-red-400 mt-1">{{ op.error }}</p>
                </div>
              </div>

              <div class="flex gap-2 pt-1">
                <button
                  type="button"
                  class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                  :disabled="!store.online || store.sincronizando || !store.cola.length"
                  @click="sincronizar"
                >
                  <i v-if="store.sincronizando" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
                  <i v-else class="fa-solid fa-arrows-rotate mr-1"></i>
                  Sincronizar
                </button>
                <button
                  v-if="errores"
                  type="button"
                  class="px-3 py-2.5 rounded-xl bg-amber-500 text-white text-xs font-bold hover:bg-amber-600 transition-colors disabled:opacity-40"
                  :disabled="!store.online || store.sincronizando"
                  @click="reintentar"
                >Reintentar</button>
              </div>
              <p v-if="store.operacionesRutaPendientes" class="text-[10px] text-red-600 dark:text-red-400 font-semibold">
                No cierres la ruta hasta sincronizar {{ store.operacionesRutaPendientes }} operación(es) de venta, pedido o visita.
              </p>
            </div>

            <p class="text-[10px] text-slate-400 leading-relaxed">
              Las ventas y pedidos offline se registran con precios congelados y las visitas
              sin compra guardan su hora real; todo se sincroniza al volver la conexión.
              Si falta stock, se registran igual y quedan marcadas para revisión.
            </p>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
