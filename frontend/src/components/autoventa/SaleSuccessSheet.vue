<script setup>
import { computed } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  resultado: { type: Object, default: null },
  medioLabel: { type: String, default: '' },
  pagaCon: { type: Number, default: null },
  vuelto: { type: Number, default: null },
  imprimiendo: { type: Boolean, default: false },
  impresora: { type: Object, default: () => ({ enabled: false, connected: false, connecting: false }) },
  pendientes: { type: Number, default: 0 },
})

const emit = defineEmits(['nueva', 'imprimir', 'ver-ticket', 'conectar', 'despues', 'imprimir-pendientes'])

const venta = computed(() => props.resultado?.venta || null)
const ticket = computed(() => props.resultado?.ticket || null)
const pedido = computed(() => props.resultado?.pedido || null)
const warnings = computed(() => props.resultado?.warnings || [])
const esOffline = computed(() => Boolean(props.resultado?.offline))
const esEfectivo = computed(() => (ticket.value?.medio_pago || '') === 'efectivo')
const mostrarVuelto = computed(() => esEfectivo.value && props.vuelto != null && props.vuelto > 0)
// Solo pedido: se registró el pedido sin entrega ni cobro (no hay venta ni ticket).
const esSoloPedido = computed(() => Boolean(props.resultado?.solo_pedido) || (!venta.value && Boolean(pedido.value)))
const esParcial = computed(() => !esSoloPedido.value && pedido.value?.estado === 'REPROGRAMADO')
const pendientePedido = computed(() => {
  const totalPedido = Number(pedido.value?.total_pedido)
  const entregado = Number(pedido.value?.total_entregado ?? ticket.value?.total)
  if (!Number.isFinite(totalPedido) || !Number.isFinite(entregado)) return 0
  return Math.max(0, Math.round((totalPedido - entregado) * 100) / 100)
})
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0"
    >
      <div v-if="open" class="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center">
        <div class="w-full sm:max-w-sm bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] space-y-4">
          <!-- Check -->
          <div class="flex flex-col items-center text-center gap-2">
            <span
              class="w-16 h-16 rounded-full flex items-center justify-center"
              :class="esOffline
                ? 'bg-amber-100 dark:bg-amber-900/40 text-amber-600 dark:text-amber-400'
                : 'bg-emerald-100 dark:bg-emerald-900/40 text-emerald-600 dark:text-emerald-400'"
            >
              <i class="fa-solid text-3xl" :class="esOffline ? 'fa-cloud-arrow-down' : (esSoloPedido ? 'fa-clipboard-check' : 'fa-check')"></i>
            </span>
            <h2 class="font-display font-bold text-lg text-slate-900 dark:text-white">
              {{ esSoloPedido
                ? (esOffline ? 'Pedido guardado offline' : 'Pedido registrado')
                : (esOffline
                    ? (esParcial ? 'Entrega parcial guardada offline' : 'Venta guardada offline')
                    : (esParcial ? 'Entrega parcial registrada' : 'Venta registrada')) }}
            </h2>
            <p v-if="venta" class="text-xs text-slate-500 dark:text-slate-400">
              Venta <span class="font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ venta.numero }}</span>
              <template v-if="!esOffline && pedido?.numero">
                · Pedido <span class="font-mono-data">{{ pedido.numero }}</span>
              </template>
            </p>
            <p v-else-if="pedido" class="text-xs text-slate-500 dark:text-slate-400">
              <template v-if="!esOffline && pedido.numero">
                Pedido <span class="font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ pedido.numero }}</span>
              </template>
              <template v-else>Solo pedido · sin entrega ni cobro</template>
            </p>
            <p
              v-if="esParcial"
              class="text-[11px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-xl px-2.5 py-1.5"
            >
              <i class="fa-solid fa-clock-rotate-left mr-1"></i>
              Lo que no se entregó quedó prometido en el pedido<template v-if="pendientePedido > 0"> por {{ fc(pendientePedido) }}</template>.
            </p>
            <p
              v-if="esSoloPedido"
              class="text-[11px] font-semibold text-brand-700 dark:text-brand-300 bg-brand-50 dark:bg-brand-900/30 border border-brand-200 dark:border-brand-800 rounded-xl px-2.5 py-1.5"
            >
              <i class="fa-solid fa-clock-rotate-left mr-1"></i>
              Quedó pendiente para el próximo reparto. No se entregó ni se cobró nada ahora.
            </p>
            <p v-if="esOffline" class="text-[10px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1">
              Se sincroniza al volver la conexión. El número real se asigna en ese momento.
            </p>
          </div>

          <!-- Totales -->
          <div v-if="ticket" class="rounded-2xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-3 space-y-1.5">
            <div class="flex justify-between text-sm">
              <span class="text-slate-500 dark:text-slate-400">{{ esParcial ? 'Total entregado' : 'Total' }}</span>
              <span class="font-mono-data font-bold text-lg text-slate-900 dark:text-white">{{ fc(ticket.total) }}</span>
            </div>
            <div class="flex justify-between text-xs">
              <span class="text-slate-500 dark:text-slate-400">Pago</span>
              <span class="font-bold text-slate-700 dark:text-slate-200">{{ medioLabel || ticket.medio_pago }}</span>
            </div>
            <div v-if="mostrarVuelto" class="flex justify-between text-xs">
              <span class="text-slate-500 dark:text-slate-400">Vuelto</span>
              <span class="font-mono-data font-bold text-emerald-600 dark:text-emerald-400">{{ fc(vuelto) }}</span>
            </div>
          </div>
          <div v-else-if="esSoloPedido && pedido" class="rounded-2xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-3 space-y-1.5">
            <div class="flex justify-between text-sm">
              <span class="text-slate-500 dark:text-slate-400">Total pedido</span>
              <span class="font-mono-data font-bold text-lg text-slate-900 dark:text-white">{{ fc(Number(pedido.total_pedido) || 0) }}</span>
            </div>
            <div class="flex justify-between text-xs">
              <span class="text-slate-500 dark:text-slate-400">Entrega ahora</span>
              <span class="font-bold text-amber-600 dark:text-amber-400">Sin entrega</span>
            </div>
            <div class="flex justify-between text-xs">
              <span class="text-slate-500 dark:text-slate-400">Cobro</span>
              <span class="font-bold text-slate-700 dark:text-slate-200">Sin cobro</span>
            </div>
          </div>

          <!-- Warnings de stock -->
          <div v-if="warnings.length" class="rounded-2xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 p-3">
            <p class="text-[10px] font-bold uppercase tracking-wide text-amber-700 dark:text-amber-300 mb-1">
              Se vendió con faltante de stock
            </p>
            <ul class="text-[11px] text-amber-800 dark:text-amber-200 space-y-0.5 list-disc list-inside">
              <li v-for="(w, i) in warnings" :key="i">{{ w }}</li>
            </ul>
          </div>

          <!-- Impresión (solo pedidos con venta/ticket) -->
          <div v-if="impresora.enabled && !esSoloPedido" class="space-y-2">
            <button
              type="button"
              class="w-full py-3 rounded-2xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 flex items-center justify-center gap-2"
              :disabled="imprimiendo || impresora.connecting"
              @click="emit('imprimir')"
            >
              <i v-if="imprimiendo || impresora.connecting" class="fa-solid fa-circle-notch animate-spin"></i>
              <i v-else class="fa-solid fa-print"></i>
              {{ impresora.connected ? 'Imprimir ticket' : 'Conectar e imprimir' }}
            </button>
            <button
              v-if="!impresora.connected"
              type="button"
              class="w-full py-2.5 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              @click="emit('despues')"
            >
              Imprimir después (queda en cola{{ pendientes ? `: ${pendientes + 1}` : '' }})
            </button>
          </div>

          <!-- Acciones -->
          <div class="grid gap-2" :class="esSoloPedido ? 'grid-cols-1' : 'grid-cols-2'">
            <button
              v-if="!esSoloPedido"
              type="button"
              class="py-3 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('ver-ticket')"
            >
              <i class="fa-solid fa-receipt mr-1"></i> Ver ticket
            </button>
            <button
              type="button"
              class="py-3 rounded-2xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700 active:bg-emerald-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50"
              @click="emit('nueva')"
            >
              <i class="fa-solid fa-plus mr-1"></i> {{ esSoloPedido ? 'Seguir vendiendo' : 'Nueva venta' }}
            </button>
          </div>

          <button
            v-if="pendientes > 0 && !esSoloPedido"
            type="button"
            class="w-full text-center text-[11px] font-bold text-amber-700 dark:text-amber-300 hover:underline"
            @click="emit('imprimir-pendientes')"
          >
            <i class="fa-solid fa-clock-rotate-left mr-1"></i>
            Imprimir {{ pendientes }} ticket(s) pendiente(s)
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
