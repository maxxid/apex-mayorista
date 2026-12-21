<script setup>
import { computed, ref, watch } from 'vue'
import api from '@/services/api'
import { useScrollLock } from '@/composables/useScrollLock'
import { useAutoventaStore } from '@/stores/autoventa'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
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

const round2 = (n) => Math.round((Number(n) || 0) * 100) / 100

const desglose = ref(null)
const cargando = ref(false)
const errorCarga = ref('')
const aviso = ref('')
const monto = ref(0)
const medio = ref('efectivo')
const enviando = ref(false)
const errorMsg = ref('')

const esLocal = computed(() =>
  props.cliente?.offline === true || String(props.cliente?.id || '').startsWith('local-')
)
const clienteId = computed(() => Number(props.cliente?.id))
const inicial = computed(() => (props.cliente?.nombre || '?').trim().charAt(0).toUpperCase())

const saldo = computed(() => {
  if (desglose.value && desglose.value.saldo != null) return round2(desglose.value.saldo)
  return round2(props.cliente?.saldo_cta_corriente || 0)
})
const limite = computed(() => {
  if (desglose.value && desglose.value.limite_credito != null) return round2(desglose.value.limite_credito)
  return round2(props.cliente?.limite_credito || 0)
})
const usoPct = computed(() => {
  if (limite.value <= 0) return 0
  return Math.min(100, Math.max(0, Math.round((saldo.value / limite.value) * 100)))
})
const creditoBarClass = computed(() => {
  if (saldo.value > limite.value || usoPct.value >= 90) return 'bg-red-500'
  if (usoPct.value >= 50) return 'bg-amber-500'
  return 'bg-emerald-500'
})

const pedidos = computed(() => Array.isArray(desglose.value?.pedidos) ? desglose.value.pedidos : [])
const saldoSinPedidos = computed(() => round2(desglose.value?.saldo_sin_pedidos || 0))
const pagosAplicados = computed(() => round2(desglose.value?.pagos_aplicados || 0))

const montoNum = computed(() => round2(monto.value))
const excede = computed(() => montoNum.value > saldo.value + 0.005)
const restante = computed(() => round2(Math.max(0, saldo.value - montoNum.value)))
const puedeOperar = computed(() => props.online && !esLocal.value && !!store.ruta)
const valido = computed(() =>
  puedeOperar.value && saldo.value > 0 && montoNum.value > 0 && !excede.value
)

function fmtCantidad(valor) {
  const n = Number(valor) || 0
  return Number.isInteger(n)
    ? String(n)
    : n.toLocaleString('es-AR', { maximumFractionDigits: 2 })
}

function fmtFecha(valor) {
  if (!valor) return ''
  try {
    const d = new Date(valor)
    return d.toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: '2-digit' })
  } catch {
    return ''
  }
}

function resetFormulario() {
  medio.value = 'efectivo'
  errorMsg.value = ''
  enviando.value = false
}

async function cargarDesglose({ resetMonto = false } = {}) {
  errorCarga.value = ''
  aviso.value = ''
  if (!props.cliente) return
  if (esLocal.value) {
    desglose.value = null
    aviso.value = 'Cliente creado sin conexión: no se puede consultar el detalle de pedidos ni cobrar.'
    if (resetMonto) monto.value = 0
    return
  }
  if (!props.online) {
    desglose.value = null
    aviso.value = 'Sin conexión: no se puede consultar el detalle de pedidos ni cobrar.'
    if (resetMonto) monto.value = 0
    return
  }
  const id = clienteId.value
  if (!Number.isFinite(id) || id <= 0) {
    desglose.value = null
    aviso.value = 'No se pudo identificar al cliente.'
    if (resetMonto) monto.value = 0
    return
  }
  cargando.value = true
  try {
    const resp = await api.get(`/api/clientes/${id}/cuenta-corriente`)
    const data = resp?.data && !Array.isArray(resp.data) ? resp.data : resp
    if (data && typeof data === 'object' && !Array.isArray(data)) {
      desglose.value = data
      if (resetMonto) {
        const s = round2(data.saldo ?? props.cliente?.saldo_cta_corriente ?? 0)
        monto.value = s > 0 ? s : 0
      }
    }
  } catch (e) {
    errorCarga.value = e?.data?.detail || e?.message || 'No se pudo cargar el detalle de la deuda'
    if (resetMonto) monto.value = saldo.value > 0 ? saldo.value : 0
  } finally {
    cargando.value = false
  }
}

function reiniciarModal() {
  desglose.value = null
  errorCarga.value = ''
  aviso.value = ''
  monto.value = 0
  resetFormulario()
  cargarDesglose({ resetMonto: true })
}

watch(() => props.open, (abierto) => {
  if (abierto) reiniciarModal()
}, { immediate: true })

watch(() => props.cliente?.id, (nuevo, viejo) => {
  if (props.open && nuevo !== viejo) reiniciarModal()
})

function cobrarTodo() {
  monto.value = saldo.value
}

async function confirmarCobro() {
  if (!valido.value || enviando.value) return
  enviando.value = true
  errorMsg.value = ''
  try {
    const data = await store.cobrarSaldo({
      monto: montoNum.value,
      medio_pago: medio.value,
      clienteId: clienteId.value,
      saldoActual: saldo.value,
    })
    const nuevo = Number(
      data?.cobro?.saldo_nuevo ?? data?.cliente?.saldo_cta_corriente ?? Math.max(0, saldo.value - montoNum.value)
    )
    toast.success(`Cobro registrado: ${fc(montoNum.value)} · saldo ${fc(nuevo)}`)
    emit('cobrado', {
      ...(data || {}),
      cliente_id: clienteId.value,
      saldo_nuevo: nuevo,
    })
    await cargarDesglose({ resetMonto: true })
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
        class="fixed inset-0 z-[75] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        role="dialog"
        aria-modal="true"
        aria-label="Cuenta corriente del cliente"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-md max-h-[92vh] bg-slate-100 dark:bg-slate-950 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden">
          <!-- Encabezado -->
          <header class="bg-white dark:bg-slate-900 px-4 pt-4 pb-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
            <span class="w-9 h-9 shrink-0 rounded-xl bg-rose-50 dark:bg-rose-900/30 text-rose-600 dark:text-rose-300 flex items-center justify-center">
              <i class="fa-solid fa-file-invoice-dollar text-sm"></i>
            </span>
            <div class="min-w-0 flex-1">
              <h2 class="font-display font-bold text-base text-slate-900 dark:text-white leading-tight">Cuenta corriente</h2>
              <p class="text-[10px] text-slate-500 dark:text-slate-400 truncate">{{ cliente?.nombre }}</p>
            </div>
            <button
              type="button"
              aria-label="Cerrar cuenta corriente"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="p-3 sm:p-4 space-y-3 overflow-y-auto overscroll-contain flex-1">
            <p
              v-if="aviso"
              class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300"
            >
              <i class="fa-solid fa-circle-info mr-1"></i>{{ aviso }}
            </p>

            <!-- Resumen de deuda -->
            <div
              class="rounded-2xl border p-3"
              :class="saldo > 0
                ? 'bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-800'
                : 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800'"
            >
              <div class="flex items-start justify-between gap-2">
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider font-bold" :class="saldo > 0 ? 'text-rose-500' : 'text-emerald-600 dark:text-emerald-400'">
                    Deuda total
                  </p>
                  <p class="font-mono-data font-bold text-2xl leading-tight mt-0.5" :class="saldo > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'">
                    {{ fc(saldo) }}
                  </p>
                  <p v-if="limite > 0" class="text-[10px] mt-1 text-slate-500 dark:text-slate-400">
                    Límite {{ fc(limite) }} · {{ usoPct }}% usado
                  </p>
                  <p v-else class="text-[10px] mt-1 text-slate-500 dark:text-slate-400">
                    {{ saldo > 0 ? 'Sin límite de crédito cargado' : 'Sin deuda pendiente' }}
                  </p>
                </div>
                <span class="w-9 h-9 shrink-0 rounded-full flex items-center justify-center" :class="saldo > 0 ? 'bg-rose-100 dark:bg-rose-900/40 text-rose-600 dark:text-rose-300' : 'bg-emerald-100 dark:bg-emerald-900/40 text-emerald-600 dark:text-emerald-300'">
                  <i class="fa-solid fa-hand-holding-dollar text-sm"></i>
                </span>
              </div>
              <div v-if="limite > 0" class="mt-2 h-1.5 rounded-full bg-white/80 dark:bg-slate-800 overflow-hidden">
                <div class="h-full rounded-full transition-all" :class="creditoBarClass" :style="{ width: `${usoPct}%` }"></div>
              </div>
            </div>

            <!-- Error de carga -->
            <div
              v-if="errorCarga"
              class="rounded-2xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-900/20 p-3 space-y-2"
            >
              <p class="text-[11px] font-semibold text-rose-600 dark:text-rose-300">
                <i class="fa-solid fa-triangle-exclamation mr-1"></i>{{ errorCarga }}
              </p>
              <button
                type="button"
                class="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-[11px] font-bold hover:bg-rose-700 transition-colors"
                @click="cargarDesglose({ resetMonto: true })"
              >Reintentar</button>
            </div>

            <!-- Desglose por pedidos -->
            <div v-if="!aviso" class="space-y-2">
              <div class="flex items-center justify-between gap-2 px-0.5">
                <h3 class="text-[10px] uppercase tracking-wider font-bold text-slate-500 dark:text-slate-400">
                  Deuda por pedidos
                  <span v-if="desglose && pedidos.length" class="text-slate-400 font-mono-data">· {{ pedidos.length }}</span>
                </h3>
                <span v-if="pagosAplicados > 0" class="text-[9px] text-emerald-600 dark:text-emerald-400 font-semibold whitespace-nowrap">
                  Aplicado {{ fc(pagosAplicados) }}
                </span>
              </div>

              <p v-if="cargando" class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 text-[11px] text-slate-500 dark:text-slate-400">
                <i class="fa-solid fa-circle-notch animate-spin mr-1"></i>Calculando deuda por pedidos…
              </p>

              <template v-else-if="desglose">
                <div
                  v-for="p in pedidos"
                  :key="`${p.tipo_documento}-${p.numero}`"
                  class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2"
                >
                  <div class="flex items-start justify-between gap-2">
                    <div class="min-w-0">
                      <p class="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5 flex-wrap">
                        <span class="font-mono-data text-brand-600 dark:text-brand-400">{{ p.numero }}</span>
                        <span class="text-[8px] uppercase tracking-wide px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 font-bold">
                          {{ p.tipo_documento === 'PEDIDO' ? 'Pedido' : 'Venta' }}
                        </span>
                      </p>
                      <p class="text-[10px] text-slate-400 mt-0.5">
                        {{ fmtFecha(p.fecha) }}<template v-if="p.origen"> · {{ p.origen }}</template>
                      </p>
                    </div>
                    <div class="text-right shrink-0">
                      <p class="text-[9px] uppercase tracking-wider font-bold text-slate-400">Pendiente</p>
                      <p class="text-xs font-mono-data font-bold text-rose-600 dark:text-rose-400">{{ fc(p.pendiente) }}</p>
                      <p v-if="Number(p.pagado) > 0" class="text-[9px] text-emerald-600 dark:text-emerald-400">
                        Pagado {{ fc(p.pagado) }}
                      </p>
                    </div>
                  </div>

                  <div class="border-t border-slate-100 dark:border-slate-800 pt-2 space-y-1.5">
                    <div
                      v-for="(it, idx) in p.items"
                      :key="`${p.numero}-${idx}`"
                      class="flex items-start justify-between gap-2 text-[11px]"
                    >
                      <div class="min-w-0">
                        <p class="font-semibold text-slate-700 dark:text-slate-200 leading-snug break-words">
                          {{ it.producto_nombre }}
                        </p>
                        <p class="text-[10px] text-slate-400 leading-tight">
                          {{ fmtCantidad(it.cantidad) }} {{ it.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }} × {{ fc(it.precio_unitario) }}
                          <span v-if="it.es_bonificacion" class="ml-1 text-emerald-600 dark:text-emerald-400 font-semibold">Bonificado</span>
                          <span v-if="Number(it.descuento) > 0" class="ml-1 text-amber-600 dark:text-amber-400">Desc. {{ fc(it.descuento) }}</span>
                        </p>
                      </div>
                      <span class="shrink-0 font-mono-data text-slate-600 dark:text-slate-300">{{ fc(it.subtotal) }}</span>
                    </div>
                  </div>

                  <div class="flex items-center justify-between gap-2 text-[10px] text-slate-500 dark:text-slate-400 border-t border-slate-100 dark:border-slate-800 pt-1.5">
                    <span>
                      Total {{ fc(p.total) }}<template v-if="Number(p.descuento) > 0"> · Desc. {{ fc(p.descuento) }}</template>
                    </span>
                    <span class="font-bold text-rose-600 dark:text-rose-400 whitespace-nowrap">Pendiente {{ fc(p.pendiente) }}</span>
                  </div>
                </div>

                <div
                  v-if="saldoSinPedidos > 0"
                  class="rounded-2xl border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/20 p-3 flex items-center justify-between gap-2"
                >
                  <div class="min-w-0">
                    <p class="text-[10px] uppercase tracking-wider font-bold text-amber-700 dark:text-amber-300">Saldo anterior / sin pedidos</p>
                    <p class="text-[10px] text-amber-700/80 dark:text-amber-300/80 leading-snug mt-0.5">Diferencia de saldo inicial o ajustes.</p>
                  </div>
                  <span class="shrink-0 font-mono-data font-bold text-amber-700 dark:text-amber-300">{{ fc(saldoSinPedidos) }}</span>
                </div>

                <p
                  v-if="!pedidos.length && saldoSinPedidos <= 0 && saldo <= 0"
                  class="rounded-2xl border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-900/20 p-3 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 text-center"
                >
                  <i class="fa-solid fa-circle-check mr-1"></i>No hay deuda pendiente.
                </p>

                <p v-if="pagosAplicados > 0" class="text-[9px] text-slate-400 leading-relaxed px-0.5">
                  Los pagos se imputan primero a los pedidos más antiguos.
                </p>
              </template>
            </div>

            <!-- Cobro -->
            <div
              v-if="saldo > 0"
              class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-3"
            >
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                  <i class="fa-solid fa-money-bill-transfer text-emerald-500 text-[11px]"></i> Saldar deuda
                </h3>
                <span v-if="puedeOperar" class="text-[9px] font-bold uppercase tracking-wide text-emerald-600 dark:text-emerald-400">Caja de la ruta</span>
              </div>

              <p v-if="!online || esLocal" class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                <i class="fa-solid fa-plug-circle-xmark mr-1"></i>Necesitás conexión para saldar la deuda.
              </p>
              <p v-else-if="!store.ruta" class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                <i class="fa-solid fa-triangle-exclamation mr-1"></i>Iniciá una ruta para cobrar el saldo.
              </p>

              <template v-else>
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
                      :disabled="enviando"
                      class="w-full pl-7 pr-3 py-2.5 text-lg font-mono-data font-bold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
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
                      :disabled="enviando"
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
              </template>
            </div>
          </div>

          <footer class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:pb-3 flex gap-2">
            <button
              type="button"
              class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="enviando"
              @click="emit('close')"
            >Cerrar</button>
            <button
              v-if="saldo > 0 && puedeOperar"
              type="button"
              class="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 active:bg-emerald-800 transition-colors disabled:opacity-40 disabled:cursor-not-allowed outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/50 flex items-center justify-center gap-1.5"
              :disabled="!valido || enviando"
              @click="confirmarCobro"
            >
              <i v-if="enviando" class="fa-solid fa-circle-notch animate-spin"></i>
              <i v-else class="fa-solid fa-check"></i>
              {{ enviando ? 'Cobrando…' : (montoNum > 0 ? `Cobrar ${fc(montoNum)}` : 'Cobrar') }}
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
