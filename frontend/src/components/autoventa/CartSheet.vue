<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'
import { useScrollLock } from '@/composables/useScrollLock'
import { formatCurrency as fc } from '@/composables/useUtils'
import QuantityStepper from '@/components/autoventa/QuantityStepper.vue'
import ClientBar from '@/components/autoventa/ClientBar.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'confirmar', 'elegir-cliente', 'cobrar-saldo', 'info-cliente', 'no-compra'])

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

// Total del pedido (entregado ahora + prometido) vs. importe a cobrar ahora
// (solo lo que el usuario pasó a "Entrega ahora").
const totalPedido = computed(() => store.total)
const total = computed(() => store.totalEntrega)
const hayPendiente = computed(() => store.hayPendiente)
const hayDiferenciaTotales = computed(() => Math.abs(totalPedido.value - total.value) > 0.005)
const lineasPedido = computed(() => store.carrito.filter(l => store.pendienteLinea(l) > 0))
const lineasEntrega = computed(() => store.carrito.filter(l => store.entregaLinea(l) > 0))
// Solo pedido: hay productos en el carrito pero ninguno pasa a "Entrega ahora".
// Se confirma el pedido sin venta, sin cobro y sin mover stock.
const esSoloPedido = computed(() => !lineasEntrega.value.length && lineasPedido.value.length > 0)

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
  esSoloPedido.value
    ? totalPedido.value > 0
    : (total.value > 0 && mixtoValido.value && pagaValido.value && ctaValido.value)
)

// ── Drag & drop: mantener presionado un producto y arrastrarlo entre
// "Pedido" (lo prometido) y "Entrega ahora" ────────────────────────────────
const scrollRef = ref(null)
const drag = reactive({ active: false, key: '', from: '', over: '', x: 0, y: 0, line: null })
let press = null
let dragTouchId = null
let dragScrollTimer = null
const LONG_PRESS_MS = 180

function _keyLinea(l) {
  return `${l.producto_id}:${l.unidad}`
}

function _puedeArrastrar(target) {
  return !target?.closest?.('button, input, select, textarea, a')
}

function _limpiarPress() {
  if (press?.timer) clearTimeout(press.timer)
  press = null
  dragTouchId = null
}

function _detenerAutoScroll() {
  if (dragScrollTimer) {
    clearInterval(dragScrollTimer)
    dragScrollTimer = null
  }
}

function _cancelarDrag() {
  _limpiarPress()
  _detenerAutoScroll()
  drag.active = false
  drag.key = ''
  drag.from = ''
  drag.over = ''
  drag.line = null
}

function _autoScroll() {
  if (!drag.active || !scrollRef.value) return
  const el = scrollRef.value
  const rect = el.getBoundingClientRect()
  const margen = 64
  if (drag.y > rect.bottom - margen) el.scrollTop += 14
  else if (drag.y < rect.top + margen) el.scrollTop -= 14
}

function _actualizarZona(x, y) {
  const el = document.elementFromPoint(x, y)
  const zona = el?.closest?.('[data-drop-zone]')
  drag.over = zona ? (zona.getAttribute('data-drop-zone') || '') : ''
}

function _activarDrag() {
  if (!press || press.active) return
  press.active = true
  drag.active = true
  drag.key = press.key
  drag.from = press.from
  drag.over = press.from
  drag.x = press.x
  drag.y = press.y
  drag.line = press.line
  _detenerAutoScroll()
  dragScrollTimer = setInterval(_autoScroll, 32)
  try { navigator.vibrate?.(12) } catch { /* opcional */ }
}

function _iniciarPress(clientX, clientY, line, from) {
  _limpiarPress()
  const p = {
    key: _keyLinea(line),
    from,
    line: { ...line },
    startX: clientX,
    startY: clientY,
    x: clientX,
    y: clientY,
    active: false,
    timer: null,
  }
  press = p
  p.timer = setTimeout(() => {
    if (press === p) _activarDrag()
  }, LONG_PRESS_MS)
}

function _moverPress(clientX, clientY) {
  if (!press) return false
  const dx = clientX - press.startX
  const dy = clientY - press.startY
  if (!press.active) {
    if (Math.hypot(dx, dy) > 10) {
      _limpiarPress()
      return false
    }
    return false
  }
  press.x = clientX
  press.y = clientY
  drag.x = clientX
  drag.y = clientY
  _actualizarZona(clientX, clientY)
  return true
}

function _soltarPress() {
  const wasActive = Boolean(press?.active && drag.active)
  const from = drag.from
  const over = drag.over
  const line = drag.line
  _cancelarDrag()
  if (wasActive && line && over && over !== from) {
    store.moverLineaEntrega(line, over === 'entrega')
  }
}

function onTouchStart(e, line, from) {
  if (!props.open || e.touches.length !== 1 || !_puedeArrastrar(e.target)) return
  const t = e.touches[0]
  dragTouchId = t.identifier
  _iniciarPress(t.clientX, t.clientY, line, from)
}

function onMouseDown(e, line, from) {
  if (!props.open || e.button !== 0 || !_puedeArrastrar(e.target)) return
  e.preventDefault()
  _iniciarPress(e.clientX, e.clientY, line, from)
}

function onWindowTouchMove(e) {
  if (!press) return
  const t = Array.from(e.touches || []).find(x => x.identifier === dragTouchId) || e.touches?.[0]
  if (!t) return
  const active = Boolean(press?.active)
  _moverPress(t.clientX, t.clientY)
  if (active) {
    if (e.cancelable) e.preventDefault()
  }
}

function onWindowTouchEnd(e) {
  if (!press) return
  const t = Array.from(e.changedTouches || []).find(x => x.identifier === dragTouchId)
  if (press.active) {
    _soltarPress()
    return
  }
  if (t || dragTouchId == null) _cancelarDrag()
}

function onWindowMouseMove(e) {
  if (!press) return
  if (press.active) e.preventDefault()
  _moverPress(e.clientX, e.clientY)
}

function onWindowMouseUp() {
  if (!press) return
  if (press.active) _soltarPress()
  else _cancelarDrag()
}

onMounted(() => {
  window.addEventListener('touchmove', onWindowTouchMove, { passive: false })
  window.addEventListener('touchend', onWindowTouchEnd)
  window.addEventListener('touchcancel', onWindowTouchEnd)
  window.addEventListener('mousemove', onWindowMouseMove)
  window.addEventListener('mouseup', onWindowMouseUp)
})

onUnmounted(() => {
  _cancelarDrag()
  window.removeEventListener('touchmove', onWindowTouchMove)
  window.removeEventListener('touchend', onWindowTouchEnd)
  window.removeEventListener('touchcancel', onWindowTouchEnd)
  window.removeEventListener('mousemove', onWindowMouseMove)
  window.removeEventListener('mouseup', onWindowMouseUp)
  clearTimeout(vaciarTimer)
})

watch(() => props.open, (abierto) => {
  if (!abierto) {
    _cancelarDrag()
    return
  }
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
  if (esSoloPedido.value) {
    emit('confirmar', {
      condicion_pago: 'CONTRA_ENTREGA',
      cobros: null,
      pagaCon: null,
      solo_pedido: true,
    })
    return
  }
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
        :class="{ 'select-none': drag.active }"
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
              class="ml-auto text-[11px] font-bold px-2.5 py-1.5 rounded-lg text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-900/20 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-amber-500/40 whitespace-nowrap"
              @click="emit('no-compra')"
            >
              <i class="fa-solid fa-store-slash mr-1"></i>No compró
            </button>
            <button
              type="button"
              class="text-[11px] font-bold px-2.5 py-1.5 rounded-lg transition-colors outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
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
              Sin conexión: se guarda en el teléfono y se sincroniza al volver.
            </span>
          </p>
        </div>

        <!-- Contenido -->
        <div ref="scrollRef" class="flex-1 overflow-y-auto overscroll-contain max-w-md mx-auto w-full">
          <!-- Líneas: Pedido (lo prometido) + separador + Entrega ahora -->
          <div class="p-3">
            <div v-if="store.carrito.length" class="flex items-center justify-between gap-2 mb-1.5 px-1">
              <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400">
                Pedido
                <span v-if="esSoloPedido" class="normal-case font-semibold text-amber-600 dark:text-amber-400">· sin entrega hoy</span>
                <span v-else-if="hayPendiente" class="normal-case font-semibold text-slate-400">· lo prometido queda acá</span>
              </p>
              <button
                v-if="!drag.active"
                type="button"
                class="text-[10px] font-bold text-brand-600 dark:text-brand-400 hover:underline flex items-center gap-1"
                @click="lineasPedido.length ? store.entregarTodo() : store.volverTodoPedido()"
              >
                <template v-if="lineasPedido.length">Entregar todo <i class="fa-solid fa-arrow-down text-[9px]"></i></template>
                <template v-else>Volver todo a pedido <i class="fa-solid fa-arrow-up text-[9px]"></i></template>
              </button>
            </div>

            <div
              data-drop-zone="pedido"
              class="rounded-2xl transition-all p-0.5 -m-0.5 space-y-2"
              :class="drag.active && drag.over === 'pedido' && drag.from !== 'pedido'
                ? 'ring-2 ring-brand-400 bg-brand-50/70 dark:bg-brand-900/20'
                : ''"
            >
              <p v-if="!store.carrito.length" class="text-center text-xs text-slate-400 py-10">
                El carrito está vacío.
              </p>
              <p
                v-else-if="!lineasPedido.length"
                class="text-center text-[11px] text-slate-400 bg-white/60 dark:bg-slate-900/40 border border-dashed border-slate-200 dark:border-slate-700 rounded-2xl py-4 px-3"
              >
                Todo se entrega ahora. Arrastrá un producto acá si querés dejarlo prometido.
              </p>

              <div
                v-for="l in lineasPedido"
                :key="`pedido:${l.producto_id}:${l.unidad}`"
                class="flex items-center gap-2.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-2 select-none transition-all"
                :class="drag.active && drag.key === _keyLinea(l) ? 'opacity-40' : ''"
                @touchstart="onTouchStart($event, l, 'pedido')"
                @mousedown="onMouseDown($event, l, 'pedido')"
                @contextmenu.prevent
              >
                <i class="fa-solid fa-grip-lines text-[10px] text-slate-300 dark:text-slate-600 shrink-0 pointer-events-none"></i>
                <div class="w-10 h-10 shrink-0 rounded-xl bg-brand-50 dark:bg-brand-900/30 flex items-center justify-center text-xl pointer-events-none">📦</div>
                <div class="min-w-0 flex-1 pointer-events-none">
                  <p class="text-xs font-bold text-slate-900 dark:text-white leading-tight line-clamp-1">{{ l.nombre }}</p>
                  <p class="text-[10px] text-slate-500 dark:text-slate-400">
                    <template v-if="l.unidad === 'bulto'">bulto <span v-if="l.unidades_por_bulto > 1">×{{ l.unidades_por_bulto }} u</span></template>
                    <template v-else>unidad</template>
                    · {{ fc(l.precio_unitario) }}
                  </p>
                  <p class="text-[11px] font-mono-data font-bold text-slate-900 dark:text-white mt-0.5">
                    {{ fc(store.pendienteLinea(l) * l.precio_unitario) }}
                  </p>
                </div>
                <div class="flex flex-col items-end gap-1 shrink-0">
                  <QuantityStepper
                    :model-value="store.pendienteLinea(l)"
                    size="sm"
                    @update:model-value="store.setCantidadPendiente(l, $event)"
                  />
                  <div class="flex items-center gap-1.5">
                    <button
                      type="button"
                      aria-label="Entregar ahora"
                      class="text-[10px] font-bold text-emerald-600 dark:text-emerald-400 hover:text-emerald-700 dark:hover:text-emerald-300 px-1 whitespace-nowrap"
                      @click.stop="store.moverLineaEntrega(l, true)"
                    >
                      <i class="fa-solid fa-arrow-down"></i> Entregar
                    </button>
                    <button
                      type="button"
                      aria-label="Quitar del pedido"
                      class="text-[10px] text-red-500 dark:text-red-400 hover:text-red-600 px-1 whitespace-nowrap"
                      @click.stop="store.setCantidadPendiente(l, 0)"
                    >
                      <i class="fa-solid fa-trash-can"></i> Quitar
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Separador Entrega ahora -->
            <div class="flex items-center gap-2 py-2.5">
              <div class="h-px flex-1 bg-slate-200 dark:bg-slate-700"></div>
              <span class="text-[10px] font-bold uppercase tracking-[0.18em] text-emerald-600 dark:text-emerald-400 whitespace-nowrap">
                Entrega ahora
              </span>
              <div class="h-px flex-1 bg-slate-200 dark:bg-slate-700"></div>
            </div>
            <p class="text-[10px] text-slate-400 text-center -mt-1.5 pb-1.5 leading-snug">
              Mantené presionado un producto y arrastralo acá. Si entregás solo una parte, ajustá la cantidad en Entrega ahora y el resto queda prometido.
            </p>

            <div
              data-drop-zone="entrega"
              class="rounded-2xl transition-all p-0.5 -m-0.5 space-y-2 min-h-[3.5rem]"
              :class="drag.active && drag.over === 'entrega' && drag.from !== 'entrega'
                ? 'ring-2 ring-emerald-400 bg-emerald-50/70 dark:bg-emerald-900/20'
                : ''"
            >
              <p
                v-if="!lineasEntrega.length"
                class="text-center text-[11px] text-slate-400 bg-white/60 dark:bg-slate-900/40 border border-dashed border-slate-200 dark:border-slate-700 rounded-2xl py-4 px-3"
              >
                Arrastrá productos acá para entregarlos ahora.
                <template v-if="store.carrito.length">
                  Si no pasás ninguno, se confirma <span class="font-semibold text-slate-500 dark:text-slate-300">solo como pedido</span>.
                </template>
              </p>

              <div
                v-for="l in lineasEntrega"
                :key="`entrega:${l.producto_id}:${l.unidad}`"
                class="flex items-center gap-2.5 rounded-2xl bg-white dark:bg-slate-900 border border-emerald-200 dark:border-emerald-800/70 p-2 select-none transition-all"
                :class="drag.active && drag.key === _keyLinea(l) ? 'opacity-40' : ''"
                @touchstart="onTouchStart($event, l, 'entrega')"
                @mousedown="onMouseDown($event, l, 'entrega')"
                @contextmenu.prevent
              >
                <i class="fa-solid fa-grip-lines text-[10px] text-emerald-300 dark:text-emerald-700 shrink-0 pointer-events-none"></i>
                <div class="w-10 h-10 shrink-0 rounded-xl bg-emerald-50 dark:bg-emerald-900/30 flex items-center justify-center text-xl pointer-events-none">📦</div>
                <div class="min-w-0 flex-1 pointer-events-none">
                  <p class="text-xs font-bold text-slate-900 dark:text-white leading-tight line-clamp-1">{{ l.nombre }}</p>
                  <p class="text-[10px] text-slate-500 dark:text-slate-400">
                    <template v-if="l.unidad === 'bulto'">bulto <span v-if="l.unidades_por_bulto > 1">×{{ l.unidades_por_bulto }} u</span></template>
                    <template v-else>unidad</template>
                    · {{ fc(l.precio_unitario) }}
                  </p>
                  <p class="text-[11px] font-mono-data font-bold text-emerald-700 dark:text-emerald-300 mt-0.5">
                    {{ fc(store.entregaLinea(l) * l.precio_unitario) }}
                  </p>
                </div>
                <div class="flex flex-col items-end gap-1 shrink-0">
                  <QuantityStepper
                    :model-value="store.entregaLinea(l)"
                    size="sm"
                    @update:model-value="store.setCantidadEntrega(l, $event)"
                  />
                  <button
                    type="button"
                    aria-label="Volver al pedido"
                    class="text-[10px] text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 px-1"
                    @click.stop="store.moverLineaEntrega(l, false)"
                  >
                    <i class="fa-solid fa-arrow-up"></i> A pedido
                  </button>
                </div>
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
              <div
                v-for="o in store.detalleOfertas"
                :key="`oferta:${o.producto_id}`"
                class="rounded-xl bg-amber-50 dark:bg-amber-900/20 px-2.5 py-2"
              >
                <p class="text-[11px] font-bold text-slate-700 dark:text-slate-200">
                  <i class="fa-solid fa-tag text-amber-500 mr-1"></i>{{ o.nombre }}: {{ o.texto }}
                </p>
                <p class="text-[10px] font-bold text-emerald-600 dark:text-emerald-400">
                  {{ o.gratis ? `Lleva ${o.gratis} sin cargo` : `Descuento aplicado: -${fc(o.monto)}` }}
                </p>
              </div>
              <template v-if="esSoloPedido">
                <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
                  <span>Subtotal pedido</span>
                  <span class="font-mono-data">{{ fc(store.subtotal) }}</span>
                </div>
                <div v-if="store.descuentoBulto > 0" class="flex justify-between text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                  <span>Descuentos</span>
                  <span class="font-mono-data">-{{ fc(store.descuentoBulto) }}</span>
                </div>
                <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white border-t border-slate-200 dark:border-slate-700 pt-1.5">
                  <span>Total del pedido</span>
                  <span class="font-mono-data">{{ fc(totalPedido) }}</span>
                </div>
                <p class="text-[10px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1 leading-snug">
                  <i class="fa-solid fa-clock-rotate-left mr-1"></i>
                  No se entrega ni se cobra nada ahora. Queda pendiente para el próximo reparto.
                </p>
              </template>
              <template v-else-if="hayPendiente">
                <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
                  <span>Subtotal pedido</span>
                  <span class="font-mono-data">{{ fc(store.subtotal) }}</span>
                </div>
                <div v-if="store.descuentoBulto > 0" class="flex justify-between text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                  <span>Descuentos del pedido</span>
                  <span class="font-mono-data">-{{ fc(store.descuentoBulto) }}</span>
                </div>
                <div class="flex justify-between text-xs text-slate-600 dark:text-slate-300">
                  <span class="font-semibold">Total pedido</span>
                  <span class="font-mono-data">{{ fc(totalPedido) }}</span>
                </div>
                <div class="border-t border-slate-200 dark:border-slate-700 pt-1.5 space-y-1">
                  <p class="text-[10px] font-bold uppercase tracking-wide text-emerald-600 dark:text-emerald-400">
                    Entrega ahora
                  </p>
                  <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
                    <span>Subtotal entregado</span>
                    <span class="font-mono-data">{{ fc(store.subtotalEntrega) }}</span>
                  </div>
                  <div v-if="store.descuentoBultoEntrega > 0" class="flex justify-between text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                    <span>Descuentos de lo entregado</span>
                    <span class="font-mono-data">-{{ fc(store.descuentoBultoEntrega) }}</span>
                  </div>
                  <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white">
                    <span>Total a cobrar ahora</span>
                    <span class="font-mono-data text-emerald-600 dark:text-emerald-400">{{ fc(total) }}</span>
                  </div>
                </div>
                <p class="text-[9px] text-slate-400 text-right leading-snug">
                  Los descuentos se recalculan sobre lo que se entrega ahora.
                </p>
              </template>
              <template v-else>
                <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
                  <span>Subtotal</span>
                  <span class="font-mono-data">{{ fc(store.subtotal) }}</span>
                </div>
                <div v-if="store.descuentoBulto > 0" class="flex justify-between text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                  <span>Descuentos</span>
                  <span class="font-mono-data">-{{ fc(store.descuentoBulto) }}</span>
                </div>
                <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white border-t border-slate-200 dark:border-slate-700 pt-1.5">
                  <span>Total</span>
                  <span class="font-mono-data">{{ fc(total) }}</span>
                </div>
              </template>
            </div>
          </div>

          <!-- Pago (solo cuando se entrega algo ahora) -->
          <div v-if="!esSoloPedido" class="px-3 pb-4 space-y-2">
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

              <div v-if="hayDiferenciaTotales" class="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  class="py-1.5 px-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/40 transition-colors text-left"
                  @click="pagaCon = total"
                >
                  <span class="block text-[9px] font-bold uppercase tracking-wide opacity-80">Total entregado</span>
                  <span class="block text-[11px] font-mono-data font-bold">{{ fc(total) }}</span>
                </button>
                <button
                  type="button"
                  class="py-1.5 px-2 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 hover:text-brand-700 dark:hover:text-brand-300 transition-colors text-left"
                  @click="pagaCon = totalPedido"
                >
                  <span class="block text-[9px] font-bold uppercase tracking-wide opacity-70">Total pedido</span>
                  <span class="block text-[11px] font-mono-data font-bold">{{ fc(totalPedido) }}</span>
                </button>
              </div>
              <button
                v-else
                type="button"
                class="w-full py-1.5 px-3 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 hover:text-brand-700 dark:hover:text-brand-300 transition-colors flex items-center justify-between"
                @click="pagaCon = total"
              >
                <span class="text-[10px] font-bold uppercase tracking-wide">Total</span>
                <span class="text-[11px] font-mono-data font-bold">{{ fc(total) }}</span>
              </button>

              <div class="grid grid-cols-3 gap-1.5">
                <button
                  v-for="monto in [5000, 10000, 20000]"
                  :key="monto"
                  type="button"
                  class="py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-[10px] font-bold font-mono-data text-slate-600 dark:text-slate-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 hover:text-brand-700 dark:hover:text-brand-300 transition-colors"
                  @click="pagaCon = monto"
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
              <p v-else class="text-[10px] text-slate-400">No se registra cobro: suma al saldo del cliente por lo entregado ahora.</p>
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
            <p v-if="esSoloPedido" class="text-[10px] font-semibold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1 text-center">
              <i class="fa-solid fa-clock-rotate-left mr-1"></i>
              Solo pedido: no se entrega ni se cobra ahora.
            </p>
            <div class="flex items-center gap-3">
              <div class="min-w-0">
                <span class="block text-[10px] text-slate-400 uppercase font-bold">{{ esSoloPedido ? 'Total pedido' : (hayPendiente ? 'A cobrar ahora' : 'Total') }}</span>
                <span class="block text-xl font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(esSoloPedido ? totalPedido : total) }}</span>
                <span v-if="hayPendiente && !esSoloPedido" class="block text-[10px] text-slate-400 font-mono-data">Pedido {{ fc(totalPedido) }}</span>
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
                {{ guardarOffline
                  ? (esSoloPedido ? 'Guardar pedido offline' : (hayPendiente ? 'Guardar parcial offline' : 'Guardar venta offline'))
                  : (esSoloPedido ? 'Confirmar pedido' : (hayPendiente ? 'Confirmar parcial' : 'Confirmar venta')) }}
              </button>
            </div>
          </div>
        </div>

        <!-- Fantasma del producto mientras se arrastra -->
        <div
          v-if="drag.active && drag.line"
          class="fixed z-[70] pointer-events-none w-56 max-w-[70vw] rounded-2xl bg-white dark:bg-slate-900 border border-brand-300 dark:border-brand-700 shadow-2xl px-3 py-2"
          :style="{ left: `${drag.x}px`, top: `${drag.y}px`, transform: 'translate(-50%, -50%) rotate(-1deg)' }"
        >
          <p class="text-xs font-bold text-slate-900 dark:text-white truncate">{{ drag.line.nombre }}</p>
          <p class="text-[10px] text-slate-400 mt-0.5">Soltá en {{ drag.over === 'entrega' ? 'Entrega ahora' : (drag.over === 'pedido' ? 'Pedido' : 'una zona') }}</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
