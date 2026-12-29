<template>
  <div class="space-y-3 max-w-xl mx-auto pb-8">
    <div>
      <h1 class="text-lg font-bold text-slate-900 dark:text-white">Mi hoja de ruta</h1>
      <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ fechaLarga }}</p>
    </div>

    <div v-if="repartos.length > 1" class="flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="r in repartos"
        :key="r.id"
        type="button"
        class="shrink-0 px-3 py-1.5 rounded-lg text-xs font-semibold border"
        :class="detalle?.id === r.id ? 'bg-brand-600 border-brand-600 text-white' : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
        @click="seleccionar(r)"
      >#{{ r.id }} · {{ r.zona_nombre || 'Sin zona' }}<template v-if="diaDe(r) !== fecha"> · {{ diaCorto(r) }}</template></button>
    </div>

    <template v-if="detalle">
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-sm font-bold text-slate-800 dark:text-slate-100">Reparto #{{ detalle.id }}</p>
            <p class="text-xs text-slate-500 dark:text-slate-400">{{ hechas }} de {{ detalle.pedidos.length }} parada(s) · {{ detalle.zona_nombre || 'Sin zona' }}<template v-if="diaDe(detalle) !== fecha"> · del {{ diaCorto(detalle) }}</template></p>
          </div>
          <span class="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300">{{ ESTADO_REPARTO[detalle.estado] || detalle.estado }}</span>
        </div>
        <p v-if="['PLANIFICADO', 'EN_PREPARACION', 'CARGADO'].includes(detalle.estado)" class="text-xs text-amber-700 dark:text-amber-300">
          Todavía no salió. Para entregar, la oficina tiene que pasarlo a En ruta desde Repartos.
        </p>
        <div v-if="caja && caja.estado !== 'SIN_CAJA'" class="text-xs text-slate-500 dark:text-slate-400 flex flex-wrap gap-x-3">
          <span>Caja: <strong>{{ caja.estado === 'ABIERTA' ? 'abierta' : 'rendida' }}</strong></span>
          <span v-for="(monto, medio) in caja.totales_por_medio" :key="medio">{{ medioLabel(medio) }}: <strong>{{ fc(monto) }}</strong></span>
          <span>Total: <strong>{{ fc(caja.total) }}</strong></span>
        </div>
        <button
          v-if="detalle.estado === 'EN_RUTA'"
          type="button"
          class="w-full py-3 rounded-xl bg-slate-800 text-white text-xs font-bold disabled:opacity-50"
          :disabled="cerrando || hechas < detalle.pedidos.length"
          @click="pideCerrar = true"
        >
          <i :class="cerrando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-clipboard-check'"></i>
          {{ cerrando ? 'Rindiendo…' : hechas < detalle.pedidos.length ? `Para rendir faltan ${detalle.pedidos.length - hechas} parada(s)` : 'Cerrar reparto y rendir' }}
        </button>
        <div
          v-if="pideCerrar && detalle.estado === 'EN_RUTA' && hechas >= detalle.pedidos.length"
          class="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-3 space-y-2"
        >
          <p class="text-xs font-bold text-slate-800 dark:text-slate-100">¿Cerrar el reparto y rendir la caja?</p>
          <p class="text-[11px] text-slate-500 dark:text-slate-400">Se cierra la caja del reparto. Después no se pueden cargar más entregas ni cobros.</p>
          <div class="flex gap-2">
            <button
              type="button"
              class="flex-1 py-2.5 rounded-lg bg-slate-800 text-white text-xs font-bold disabled:opacity-50"
              :disabled="cerrando"
              @click="cerrarReparto"
            >
              <i :class="cerrando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-clipboard-check'"></i>
              {{ cerrando ? 'Rindiendo…' : 'Cerrar reparto y rendir' }}
            </button>
            <button
              type="button"
              class="px-3 py-2.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="cerrando"
              @click="pideCerrar = false"
            >Cancelar</button>
          </div>
        </div>
      </div>

      <p
        v-if="detalle.recorridos_aprendidos === 0 && detalle.estado === 'EN_RUTA' && detalle.pedidos.length > 1"
        class="rounded-2xl p-3 text-xs text-brand-800 dark:text-brand-200 bg-brand-50 dark:bg-brand-900/20"
      >
        <strong>Primera vez en esta zona.</strong> Entregá en el orden que te convenga y marcá cada entrega en el momento: la próxima vez la hoja sale ordenada así.
      </p>

      <div
        v-for="(p, idx) in detalle.pedidos"
        :key="p.pedido_id"
        class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2"
        :class="p.estado_entrega !== 'PENDIENTE' ? 'opacity-80' : ''"
      >
        <div class="flex items-start gap-2">
          <span class="w-7 h-7 rounded-full bg-brand-600 text-white text-xs font-bold flex items-center justify-center shrink-0">{{ idx + 1 }}</span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-bold text-slate-800 dark:text-slate-100 line-clamp-2">{{ p.cliente_nombre }}</p>
            <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ p.direccion || 'Sin dirección' }}</p>
            <a v-if="p.telefono" :href="`tel:${p.telefono}`" class="text-[11px] text-brand-600 font-semibold">{{ p.telefono }}</a>
            <p v-if="p.nota_pedido" class="mt-1 text-xs font-semibold text-amber-700 dark:text-amber-300 whitespace-pre-line"><i class="fa-regular fa-note-sticky mr-1"></i>{{ p.nota_pedido }}</p>
          </div>
          <div class="text-right shrink-0">
            <span class="block text-sm font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.estado_entrega === 'PENDIENTE' ? p.a_cobrar : p.cobrado) }}</span>
            <span class="block text-[10px] text-slate-500 dark:text-slate-400">{{ p.estado_entrega === 'PENDIENTE' ? (p.condicion_pago === 'CUENTA_CORRIENTE' ? 'a cuenta' : 'a cobrar') : 'cobrado' }}</span>
            <span class="text-[9px] font-bold px-1.5 py-0.5 rounded"
              :class="p.estado_entrega === 'PENDIENTE' ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700'">
              {{ ESTADO_ENTREGA[p.estado_entrega] || p.estado_entrega }}
            </span>
            <span v-if="ordenVisita[p.pedido_id]" class="block mt-0.5 text-[10px] text-slate-500 dark:text-slate-400">Visita {{ ordenVisita[p.pedido_id] }}</span>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{{ p.numero }}</span>
          <span class="text-xs text-slate-500 dark:text-slate-400">{{ condicionLabel(p.condicion_pago) }}</span>
          <span
            class="text-[10px] font-bold px-1.5 py-0.5 rounded"
            :class="p.remito_impreso
              ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
              : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'"
            :title="p.remito_impreso ? 'El ticket/remito ya salió impreso desde Pipeline' : 'El ticket/remito todavía no se imprimió'"
          >
            <i class="fa-solid fa-print mr-1"></i>{{ p.remito_impreso ? 'Remito impreso' : 'Remito sin imprimir' }}
          </span>
          <span v-if="p.anticipo > 0" class="text-xs font-semibold text-emerald-700 dark:text-emerald-300">Ya pagó {{ fc(p.anticipo) }}</span>
          <div class="ml-auto flex items-center gap-2">
            <button type="button" class="min-h-[40px] px-3 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-500" @click="ir(p)">
              <i class="fa-solid fa-diamond-turn-right"></i> Ir
            </button>
            <button
              v-if="p.estado_entrega === 'PENDIENTE' && detalle.estado === 'EN_RUTA'"
              type="button"
              class="min-h-[40px] px-4 rounded-lg bg-emerald-600 text-white text-xs font-bold"
              @click="abrirEntrega(p)"
            >
              <i class="fa-solid fa-box-open mr-1"></i> Entregar
            </button>
          </div>
        </div>
      </div>

      <p v-if="!detalle.pedidos.length" class="text-center text-xs text-slate-400 py-8">Este reparto no tiene paradas.</p>
    </template>

    <div v-else-if="!cargando" class="text-center text-sm text-slate-400 py-12">
      No tenés repartos en la calle ni asignados para hoy.
      <button type="button" class="block mx-auto mt-3 px-4 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cargar">Volver a buscar</button>
    </div>

    <!-- Modal de entrega -->
    <div v-if="showEntrega" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2 sm:p-4">
      <div class="w-full max-w-md max-h-[92vh] overflow-y-auto bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Confirmar entrega</h2>
          <button type="button" class="w-10 h-10 -m-2 text-slate-400 disabled:opacity-40" aria-label="Cerrar" :disabled="guardandoEntrega" @click="showEntrega = false"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <p class="text-[11px] text-slate-500">{{ entregaTarget?.cliente_nombre }} · {{ entregaTarget?.numero }}</p>

        <div class="space-y-1.5">
          <div v-for="item in entregaItems" :key="item.id" class="flex items-center gap-2">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-medium text-slate-700 dark:text-slate-200 line-clamp-2">
                {{ item.producto_nombre }}
                <span v-if="item.es_bonificacion" class="text-[9px] font-bold text-emerald-600">GRATIS</span>
              </p>
              <p class="text-xs text-slate-500 dark:text-slate-400">Lleva: {{ item.pendiente }} {{ item.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }}</p>
            </div>
            <input
              v-model.number="entregaCantidades[item.id]"
              type="number"
              inputmode="decimal"
              min="0"
              :max="item.pendiente"
              :aria-label="`Cantidad entregada de ${item.producto_nombre}`"
              @input="recalcularMonto"
              class="w-20 px-2 py-2 text-base text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
            />
          </div>
        </div>

        <div class="flex flex-wrap gap-1.5">
          <button type="button" class="px-3 py-2 rounded-lg text-xs font-bold" :class="modoEntrega === 'total' ? 'bg-brand-600 text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'" @click="marcarTotal">Todo entregado</button>
          <button type="button" class="px-3 py-2 rounded-lg text-xs font-bold bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-300" @click="marcarNada">Poner todo en 0</button>
        </div>

        <div class="flex items-center justify-between text-sm">
          <span class="text-slate-500">Total a entregar</span>
          <strong class="font-mono-data text-slate-800 dark:text-slate-100">{{ fc(entregaTotal) }}</strong>
        </div>
        <template v-if="anticipoUsado > 0">
          <div class="flex items-center justify-between text-sm text-emerald-700 dark:text-emerald-300">
            <span>Ya pagó</span><strong class="font-mono-data">-{{ fc(anticipoUsado) }}</strong>
          </div>
          <div class="flex items-center justify-between text-sm">
            <span class="text-slate-500">Falta cobrar</span><strong class="font-mono-data text-slate-800 dark:text-slate-100">{{ fc(aCobrar) }}</strong>
          </div>
        </template>
        <p v-if="esCuenta && aCobrar > 0" class="text-xs text-slate-600 dark:text-slate-300">Va a su cuenta corriente. Si paga algo ahora, anotalo acá.</p>
        <p v-else-if="entregaTarget?.condicion_pago === 'ANTICIPADO' && !entregaTarget.anticipo && aCobrar > 0" class="text-xs font-semibold text-amber-700 dark:text-amber-300">Figura como pago anticipado, pero no hay ningún pago registrado: cobralo o consultá a la oficina.</p>

        <div v-for="(cobro, i) in (aCobrar > 0 ? cobros : [])" :key="i" class="grid grid-cols-2 gap-2">
          <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
            Cobrado
            <input v-model.number="cobro.monto" type="number" inputmode="decimal" min="0" step="0.01" class="mt-1 w-full h-11 px-2 text-base text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" />
          </label>
          <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
            Medio
            <select v-model="cobro.medio" class="mt-1 w-full h-11 px-2 text-base rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
              <option value="efectivo">Efectivo</option>
              <option value="transferencia">Transferencia</option>
              <option value="cheque">Cheque</option>
            </select>
          </label>
        </div>
        <button v-if="aCobrar > 0" type="button" class="py-1 text-xs font-semibold text-brand-600 dark:text-brand-300" @click="dividirCobro">
          {{ cobros.length > 1 ? 'Cobrar con un solo medio' : 'Paga con dos medios' }}
        </button>
        <p v-if="entregaDeuda > 0" role="status" class="text-xs font-semibold rounded-lg p-2 text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/20">
          Quedan {{ fc(entregaDeuda) }} como deuda en la cuenta del cliente.
        </p>
        <p v-if="cobroDeMas" role="alert" class="text-xs font-semibold rounded-lg p-2 text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-900/20">
          Lo cobrado supera lo que falta cobrar.
        </p>

        <div class="space-y-1">
          <p class="text-[11px] font-semibold text-slate-500">Firma del cliente</p>
          <canvas
            ref="firmaCanvas"
            class="w-full h-28 rounded-lg border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 touch-none"
            @pointerdown="firmaInicio"
            @pointermove="firmaMueve"
            @pointerup="firmaFin"
            @pointerleave="firmaFin"
          ></canvas>
          <button type="button" class="py-1 text-xs text-slate-500 dark:text-slate-400" @click="limpiarFirma">Limpiar firma</button>
        </div>

        <label class="block text-[11px] font-semibold text-slate-500">
          Foto (opcional)
          <input type="file" accept="image/*" capture="environment" class="mt-1 block w-full text-xs" @change="leerFoto" />
        </label>

        <div
          v-if="pideSinEntrega"
          class="rounded-lg border p-2.5 space-y-2"
          :class="pideSinEntrega === 'RECHAZADO'
            ? 'border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-900/20'
            : 'border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-900/20'"
        >
          <p class="text-xs font-semibold" :class="pideSinEntrega === 'RECHAZADO' ? 'text-rose-700 dark:text-rose-300' : 'text-amber-800 dark:text-amber-200'">
            {{ pideSinEntrega === 'REPROGRAMADO'
              ? '¿Reprogramar? No se entrega ni se cobra nada: el pedido queda pendiente para otro reparto.'
              : '¿Marcar como rechazado? No se entrega ni se cobra nada y el pedido termina acá.' }}
          </p>
          <div class="flex gap-2">
            <button
              type="button"
              class="flex-1 py-2.5 rounded-lg text-white text-xs font-bold disabled:opacity-50"
              :class="pideSinEntrega === 'RECHAZADO' ? 'bg-rose-600' : 'bg-amber-600'"
              :disabled="guardandoEntrega"
              @click="confirmarSinEntrega"
            >{{ pideSinEntrega === 'RECHAZADO' ? 'Sí, rechazar' : 'Sí, reprogramar' }}</button>
            <button
              type="button"
              class="px-3 py-2.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="guardandoEntrega"
              @click="pideSinEntrega = null"
            >Cancelar</button>
          </div>
        </div>
        <div class="grid grid-cols-2 gap-2 pt-1">
          <button type="button" class="py-3 rounded-lg border border-rose-200 text-rose-600 text-xs font-bold disabled:opacity-50" :disabled="guardandoEntrega" @click="pedirSinEntrega('RECHAZADO')">Rechazado</button>
          <button type="button" class="py-3 rounded-lg border border-amber-200 text-amber-700 dark:text-amber-300 text-xs font-bold disabled:opacity-50" :disabled="guardandoEntrega" @click="pedirSinEntrega('REPROGRAMADO')">Reprogramar</button>
        </div>
        <div
          v-if="pideConfirmarDeuda && entregaDeuda > 0"
          class="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-900/20 p-2.5 space-y-2"
        >
          <p class="text-xs font-semibold text-amber-800 dark:text-amber-200">
            El cliente no paga todo: quedan {{ fc(entregaDeuda) }} como deuda en su cuenta. ¿Confirmar la entrega?
          </p>
          <div class="flex gap-2">
            <button
              type="button"
              class="flex-1 py-2.5 rounded-lg bg-emerald-600 text-white text-xs font-bold disabled:opacity-50"
              :disabled="guardandoEntrega"
              @click="confirmarEntrega(null)"
            >
              <i :class="guardandoEntrega ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>{{ guardandoEntrega ? 'Guardando…' : 'Sí, confirmar entrega' }}
            </button>
            <button
              type="button"
              class="px-3 py-2.5 rounded-lg border border-amber-200 dark:border-amber-900 text-xs font-semibold text-amber-800 dark:text-amber-200 disabled:opacity-50"
              :disabled="guardandoEntrega"
              @click="pideConfirmarDeuda = false"
            >Volver</button>
          </div>
        </div>
        <button
          type="button"
          class="w-full py-3 rounded-xl bg-emerald-600 text-white text-sm font-bold disabled:opacity-50"
          :disabled="guardandoEntrega || cobroDeMas || !algoEntregado"
          @click="intentarConfirmarEntrega"
        >
          <i :class="guardandoEntrega ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>
          {{ guardandoEntrega ? 'Guardando…' : algoEntregado ? 'Confirmar entrega' : 'Indicá qué entregaste' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, watch } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()
// Día argentino: después de las 21 el de UTC ya es mañana.
const fecha = new Date().toLocaleDateString('sv', { timeZone: 'America/Argentina/Buenos_Aires' })
const fechaLarga = new Date().toLocaleDateString('es-AR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'America/Argentina/Buenos_Aires' })
const ESTADO_REPARTO = { PLANIFICADO: 'Planificado', EN_PREPARACION: 'En preparación', CARGADO: 'Cargado', EN_RUTA: 'En ruta', CERRADO: 'Cerrado' }
const ESTADO_ENTREGA = { PENDIENTE: 'Pendiente', ENTREGADO: 'Entregado', PARCIAL: 'Parcial', RECHAZADO: 'Rechazado', REPROGRAMADO: 'Reprogramado' }
function diaDe(r) { return String(r?.fecha || '').slice(0, 10) }
function diaCorto(r) { return diaDe(r).split('-').reverse().slice(0, 2).join('/') }
const repartos = ref([])
const detalle = ref(null)
const caja = ref(null)
const cargando = ref(false)
const cerrando = ref(false)
const pideCerrar = ref(false)

const showEntrega = ref(false)
const entregaTarget = ref(null)
const entregaItems = ref([])
const entregaCantidades = reactive({})
const cobros = ref([])
const guardandoEntrega = ref(false)
const pideConfirmarDeuda = ref(false)
const pideSinEntrega = ref(null)
const firmaCanvas = ref(null)
const firmaData = ref(null)
const fotoData = ref(null)
const modoEntrega = ref('total')
let firmando = false
let firmado = false
let ubicacion = Promise.resolve({})

// Mismo criterio que el servidor (entrega_service): precio con descuentos aplicados.
const entregaTotal = computed(() => {
  const suma = entregaItems.value.reduce((s, i) => {
    const cantidad = Math.min(Math.max(Number(entregaCantidades[i.id] || 0), 0), i.pendiente)
    return s + cantidad * Number(i.precio_neto ?? i.precio_unitario ?? 0)
  }, 0)
  return Math.round((suma + Number.EPSILON) * 100) / 100
})
const esCuenta = computed(() => entregaTarget.value?.condicion_pago === 'CUENTA_CORRIENTE')
const algoEntregado = computed(() => entregaItems.value.some(i => Number(entregaCantidades[i.id] || 0) > 0))
const anticipoUsado = computed(() => Math.min(Number(entregaTarget.value?.anticipo || 0), entregaTotal.value))
const aCobrar = computed(() => Math.round((entregaTotal.value - anticipoUsado.value) * 100) / 100)
const cobrado = computed(() => aCobrar.value > 0 ? cobros.value.reduce((s, c) => s + Math.max(0, Number(c.monto || 0)), 0) : 0)
const entregaDiferencia = computed(() => aCobrar.value - cobrado.value)
const entregaDeuda = computed(() => entregaDiferencia.value > 0.02 ? entregaDiferencia.value : 0)
const hechas = computed(() => (detalle.value?.pedidos || []).filter(p => p.estado_entrega !== 'PENDIENTE').length)
const cobroDeMas = computed(() => entregaDiferencia.value < -0.02)
watch(entregaDeuda, (valor) => {
  if (valor <= 0) pideConfirmarDeuda.value = false
})

// En qué orden se fue visitando: es lo que aprende el recorrido de la zona.
const ordenVisita = computed(() => Object.fromEntries(
  (detalle.value?.pedidos || [])
    .filter(p => p.entregado_en && p.estado_entrega !== 'REPROGRAMADO')
    .sort((a, b) => a.entregado_en.localeCompare(b.entregado_en))
    .map((p, i) => [p.pedido_id, i + 1])
))

// Propone cobrar todo en efectivo; en cuenta corriente, nada.
function recalcularMonto() {
  cobros.value = [{ medio: cobros.value[0]?.medio || 'efectivo', monto: esCuenta.value ? 0 : aCobrar.value }]
}

function dividirCobro() {
  if (cobros.value.length > 1) { recalcularMonto(); return }
  const resta = Math.max(0, Math.round(entregaDiferencia.value * 100) / 100)
  cobros.value.push({ medio: cobros.value[0].medio === 'transferencia' ? 'efectivo' : 'transferencia', monto: resta })
}

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

function condicionLabel(c) {
  return { ANTICIPADO: 'Anticipado', CONTRA_ENTREGA: 'Contra entrega', CUENTA_CORRIENTE: 'Cta. cte.' }[c] || '—'
}
function medioLabel(m) {
  return { efectivo: 'Efectivo', transferencia: 'Transferencia', cheque: 'Cheque', debito: 'Débito', credito: 'Crédito' }[m] || m
}

function ir(p) {
  const dest = (p.lat != null && p.lng != null) ? `${p.lat},${p.lng}` : (p.direccion || '')
  if (!dest) { toast.warning('Sin dirección ni coordenadas'); return }
  window.open(`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(dest)}`, '_blank')
}

async function cargarCaja() {
  if (!detalle.value) return
  try {
    caja.value = _obj(await api.get(`/api/caja-reparto/reparto/${detalle.value.id}`))
  } catch { caja.value = null }
}

async function seleccionar(r) {
  pideCerrar.value = false
  pideConfirmarDeuda.value = false
  pideSinEntrega.value = null
  try {
    detalle.value = _obj(await api.get(`/api/repartos/${r.id}`))
    await cargarCaja()
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el reparto')
  }
}

function abrirEntrega(p) {
  entregaTarget.value = p
  entregaItems.value = p.items.map(i => ({ ...i, pendiente: Math.max(0, Number(i.cantidad) - Number(i.cantidad_entregada || 0)) }))
  for (const item of entregaItems.value) entregaCantidades[item.id] = item.pendiente
  cobros.value = []
  recalcularMonto()
  ubicacion = _geolocalizacion()
  firmaData.value = null
  fotoData.value = null
  pideConfirmarDeuda.value = false
  pideSinEntrega.value = null
  modoEntrega.value = 'total'
  showEntrega.value = true
  nextTick(prepararCanvas)
}

function prepararCanvas() {
  const canvas = firmaCanvas.value
  firmado = false
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  canvas.width = rect.width
  canvas.height = rect.height
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.lineWidth = 2
  ctx.lineCap = 'round'
  ctx.strokeStyle = '#111827'
}

function _pos(event) {
  const canvas = firmaCanvas.value
  const rect = canvas.getBoundingClientRect()
  return { x: event.clientX - rect.left, y: event.clientY - rect.top }
}

function firmaInicio(event) {
  firmando = true
  const { x, y } = _pos(event)
  const ctx = firmaCanvas.value.getContext('2d')
  ctx.beginPath()
  ctx.moveTo(x, y)
}

function firmaMueve(event) {
  if (!firmando) return
  const { x, y } = _pos(event)
  const ctx = firmaCanvas.value.getContext('2d')
  ctx.lineTo(x, y)
  ctx.stroke()
  firmado = true
}

function firmaFin() {
  firmando = false
  if (firmado && firmaCanvas.value) firmaData.value = firmaCanvas.value.toDataURL('image/png')
}

function limpiarFirma() {
  firmaData.value = null
  if (firmaCanvas.value) prepararCanvas()
}

function leerFoto(event) {
  const archivo = event.target.files?.[0]
  if (!archivo) { fotoData.value = null; return }
  // Achicada: una foto de celular entera tarda mucho en subir con poca señal.
  const url = URL.createObjectURL(archivo)
  const img = new Image()
  img.onload = () => {
    const escala = Math.min(1, 1280 / Math.max(img.width, img.height))
    const lienzo = document.createElement('canvas')
    lienzo.width = Math.round(img.width * escala)
    lienzo.height = Math.round(img.height * escala)
    lienzo.getContext('2d').drawImage(img, 0, 0, lienzo.width, lienzo.height)
    fotoData.value = lienzo.toDataURL('image/jpeg', 0.7)
    URL.revokeObjectURL(url)
  }
  img.onerror = () => { URL.revokeObjectURL(url); toast.warning('No se pudo leer la foto') }
  img.src = url
}

function marcarTotal() {
  modoEntrega.value = 'total'
  for (const item of entregaItems.value) entregaCantidades[item.id] = item.pendiente
  recalcularMonto()
}

function marcarNada() {
  modoEntrega.value = 'parcial'
  for (const item of entregaItems.value) entregaCantidades[item.id] = 0
  recalcularMonto()
}

function _geolocalizacion() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) { resolve({}); return }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => resolve({}),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    )
  })
}

function pedirSinEntrega(estado) {
  pideConfirmarDeuda.value = false
  pideSinEntrega.value = estado
}

async function confirmarSinEntrega() {
  const estado = pideSinEntrega.value
  if (!estado || guardandoEntrega.value) return
  pideSinEntrega.value = null
  await confirmarEntrega(estado)
}

function intentarConfirmarEntrega() {
  if (!entregaTarget.value || guardandoEntrega.value) return
  if (!esCuenta.value && entregaDeuda.value > 0) {
    pideSinEntrega.value = null
    pideConfirmarDeuda.value = true
    return
  }
  confirmarEntrega(null)
}

async function confirmarEntrega(forzado) {
  if (!entregaTarget.value || guardandoEntrega.value) return
  guardandoEntrega.value = true
  pideConfirmarDeuda.value = false
  pideSinEntrega.value = null
  const parada = entregaTarget.value.reparto_pedido_id
  try {
    const items = entregaItems.value.map(i => ({
      item_id: i.id,
      cantidad: Math.min(Math.max(Number(entregaCantidades[i.id] || 0), 0), i.pendiente),
    }))
    const todas = entregaItems.value.every(i => Number(entregaCantidades[i.id] || 0) >= i.pendiente - 1e-6)
    let estado = forzado
    if (!estado) estado = todas ? 'ENTREGADO' : 'PARCIAL'

    const payload = {
      reparto_pedido_id: entregaTarget.value.reparto_pedido_id,
      estado_entrega: estado,
      firma_data: firmaData.value,
      foto_data: fotoData.value,
      // La ubicación se pidió al abrir; si todavía no llegó, no se espera más.
      ...(await Promise.race([ubicacion, new Promise(r => setTimeout(() => r({}), 1500))])),
    }
    if (!forzado) {
      payload.items_entregados = items
      payload.cobros = aCobrar.value > 0
        ? cobros.value.filter(c => Number(c.monto) > 0).map(c => ({ medio_pago: c.medio, monto: Number(c.monto) }))
        : []
    }

    const resp = _obj(await api.post('/api/entregas', payload))
    if (resp.warnings?.length) {
      for (const w of resp.warnings) toast.warning(w)
    }
    toast.success(`${ESTADO_ENTREGA[estado]}${resp.venta_numero ? ' · Venta ' + resp.venta_numero : ''}`)
    showEntrega.value = false
    await seleccionar(detalle.value)
  } catch (e) {
    // Con mala señal puede haberse guardado sin que llegue la respuesta: se mira
    // antes de decir que falló, para que nadie la cargue dos veces.
    const reparto = await api.get(`/api/repartos/${detalle.value.id}`).then(_obj).catch(() => null)
    const guardada = reparto?.pedidos.find(p => p.reparto_pedido_id === parada && p.estado_entrega !== 'PENDIENTE')
    if (guardada) {
      detalle.value = reparto
      showEntrega.value = false
      cargarCaja()
      toast.success('La entrega ya estaba registrada')
    } else {
      toast.error(e?.message || 'No se pudo registrar la entrega. Lo que cargaste sigue acá: probá de nuevo.')
    }
  } finally {
    guardandoEntrega.value = false
  }
}

async function cerrarReparto() {
  if (!detalle.value || cerrando.value) return
  if (hechas.value < detalle.value.pedidos.length) { pideCerrar.value = false; return }
  cerrando.value = true
  try {
    const resumen = _obj(await api.post(`/api/caja-reparto/reparto/${detalle.value.id}/cerrar`, {}))
    pideCerrar.value = false
    toast.success(`Caja cerrada. Total rendido: ${fc(resumen.total)}`)
    await seleccionar(detalle.value)
  } catch (e) {
    toast.error(e?.message || 'No se pudo cerrar la caja')
  } finally {
    cerrando.value = false
  }
}

// Los de hoy y los que ya salieron y siguen abiertos, sean del día que sean.
async function cargar() {
  cargando.value = true
  try {
    const [deHoy, abiertos] = await Promise.all([
      api.get('/api/repartos', { fecha }),
      api.get('/api/repartos', { sin_terminar: true }),
    ])
    const lista = _lista(deHoy)
    const ids = new Set(lista.map(r => r.id))
    lista.push(..._lista(abiertos).filter(r => !ids.has(r.id) && ['CARGADO', 'EN_RUTA'].includes(r.estado)))
    repartos.value = lista.sort((a, b) => (b.estado === 'EN_RUTA') - (a.estado === 'EN_RUTA'))
    if (lista.length) await seleccionar(lista[0])
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los repartos')
  } finally {
    cargando.value = false
  }
}

onMounted(cargar)
</script>
