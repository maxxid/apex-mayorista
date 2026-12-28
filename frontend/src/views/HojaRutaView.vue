<template>
  <div class="space-y-3 max-w-xl mx-auto pb-8">
    <div>
      <h1 class="text-lg font-bold text-slate-900 dark:text-white">Mi hoja de ruta</h1>
      <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ fecha }}</p>
    </div>

    <div v-if="repartos.length > 1" class="flex gap-2 overflow-x-auto pb-1">
      <button
        v-for="r in repartos"
        :key="r.id"
        type="button"
        class="shrink-0 px-3 py-1.5 rounded-lg text-xs font-semibold border"
        :class="detalle?.id === r.id ? 'bg-brand-600 border-brand-600 text-white' : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
        @click="seleccionar(r)"
      >#{{ r.id }} · {{ r.zona_nombre || 'Sin zona' }}</button>
    </div>

    <template v-if="detalle">
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-sm font-bold text-slate-800 dark:text-slate-100">Reparto #{{ detalle.id }}</p>
            <p class="text-[11px] text-slate-400">{{ detalle.paradas }} parada(s) · {{ detalle.zona_nombre || 'Sin zona' }}</p>
          </div>
          <span class="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300">{{ detalle.estado }}</span>
        </div>
        <div v-if="caja" class="text-[11px] text-slate-500 dark:text-slate-400 flex flex-wrap gap-x-3">
          <span>Caja reparto: <strong>{{ caja.estado }}</strong></span>
          <span v-for="(monto, medio) in caja.totales_por_medio" :key="medio">{{ medioLabel(medio) }}: <strong>{{ fc(monto) }}</strong></span>
          <span>Total: <strong>{{ fc(caja.total) }}</strong></span>
        </div>
        <button
          v-if="detalle.estado === 'EN_RUTA'"
          type="button"
          class="w-full py-2 rounded-xl bg-slate-800 text-white text-xs font-bold disabled:opacity-50"
          :disabled="cerrando"
          @click="cerrarReparto"
        >
          <i :class="cerrando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-clipboard-check'"></i>
          {{ cerrando ? 'Rindiendo…' : 'Cerrar reparto y rendir' }}
        </button>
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
            <p class="text-sm font-bold text-slate-800 dark:text-slate-100 truncate">{{ p.cliente_nombre }}</p>
            <p class="text-[11px] text-slate-500 dark:text-slate-400">{{ p.direccion || 'Sin dirección' }}</p>
            <a v-if="p.telefono" :href="`tel:${p.telefono}`" class="text-[11px] text-brand-600 font-semibold">{{ p.telefono }}</a>
            <p v-if="p.nota_pedido" class="mt-1 text-xs font-semibold text-amber-700 dark:text-amber-300 whitespace-pre-line"><i class="fa-regular fa-note-sticky mr-1"></i>{{ p.nota_pedido }}</p>
          </div>
          <div class="text-right shrink-0">
            <span class="block text-sm font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</span>
            <span class="text-[9px] font-bold px-1.5 py-0.5 rounded"
              :class="p.estado_entrega === 'PENDIENTE' ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700'">
              {{ p.estado_entrega }}
            </span>
            <span v-if="ordenVisita[p.pedido_id]" class="block mt-0.5 text-[10px] text-slate-500 dark:text-slate-400">Visita {{ ordenVisita[p.pedido_id] }}</span>
          </div>
        </div>
        <div class="flex items-center gap-2">
          <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{{ p.numero }}</span>
          <span class="text-[10px] text-slate-400">{{ condicionLabel(p.condicion_pago) }}</span>
          <button type="button" class="ml-auto px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-500" @click="ir(p)">
            <i class="fa-solid fa-diamond-turn-right"></i> Ir
          </button>
          <button
            v-if="p.estado_entrega === 'PENDIENTE' && detalle.estado === 'EN_RUTA'"
            type="button"
            class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold"
            @click="abrirEntrega(p)"
          >
            <i class="fa-solid fa-box-open mr-1"></i> Entregar
          </button>
        </div>
      </div>

      <p v-if="!detalle.pedidos.length" class="text-center text-xs text-slate-400 py-8">Este reparto no tiene paradas.</p>
    </template>

    <div v-else-if="!cargando" class="text-center text-sm text-slate-400 py-12">
      No tenés repartos asignados para hoy.
    </div>

    <!-- Modal de entrega -->
    <div v-if="showEntrega" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2 sm:p-4">
      <div class="w-full max-w-md max-h-[92vh] overflow-y-auto bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Confirmar entrega</h2>
          <button type="button" class="text-slate-400" @click="showEntrega = false"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <p class="text-[11px] text-slate-500">{{ entregaTarget?.cliente_nombre }} · {{ entregaTarget?.numero }}</p>

        <div class="space-y-1.5">
          <div v-for="item in entregaItems" :key="item.id" class="flex items-center gap-2">
            <div class="min-w-0 flex-1">
              <p class="text-xs font-medium text-slate-700 dark:text-slate-200 truncate">
                {{ item.producto_nombre }}
                <span v-if="item.es_bonificacion" class="text-[9px] font-bold text-emerald-600">GRATIS</span>
              </p>
              <p class="text-[10px] text-slate-400">Pedido: {{ item.pendiente }} {{ item.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }}</p>
            </div>
            <input
              v-model.number="entregaCantidades[item.id]"
              type="number"
              min="0"
              :max="item.pendiente"
              :aria-label="`Cantidad entregada de ${item.producto_nombre}`"
              @input="recalcularMonto"
              class="w-16 px-2 py-1 text-xs text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
            />
          </div>
        </div>

        <div class="flex flex-wrap gap-1.5">
          <button type="button" class="px-2.5 py-1.5 rounded-lg text-[11px] font-bold" :class="modoEntrega === 'total' ? 'bg-brand-600 text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-500'" @click="marcarTotal">Todo entregado</button>
          <button type="button" class="px-2.5 py-1.5 rounded-lg text-[11px] font-bold bg-slate-100 dark:bg-slate-800 text-slate-500" @click="marcarNada">Faltantes 0</button>
        </div>

        <div class="flex items-center justify-between text-sm">
          <span class="text-slate-500">Total a entregar</span>
          <strong class="font-mono-data text-slate-800 dark:text-slate-100">{{ fc(entregaTotal) }}</strong>
        </div>

        <div v-if="cobraEnPuerta" class="grid grid-cols-2 gap-2">
          <label class="text-[11px] font-semibold text-slate-500">
            Cobrado
            <input v-model.number="entregaMonto" type="number" min="0" class="mt-1 w-full px-2 py-1.5 text-sm text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" />
          </label>
          <label class="text-[11px] font-semibold text-slate-500">
            Medio
            <select v-model="entregaMedio" class="mt-1 w-full px-2 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
              <option value="efectivo">Efectivo</option>
              <option value="transferencia">Transferencia</option>
              <option value="cheque">Cheque</option>
            </select>
          </label>
        </div>
        <p v-else-if="entregaTarget?.condicion_pago === 'ANTICIPADO'" class="text-[11px] text-emerald-600">Pedido ya pagado: no se cobra en la calle.</p>
        <p v-else class="text-[11px] text-amber-600">Va a cuenta corriente: no se cobra en la calle.</p>
        <p v-if="entregaDeuda > 0" role="status" class="text-xs font-semibold rounded-lg p-2 text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/20">
          Quedan {{ fc(entregaDeuda) }} como deuda en la cuenta del cliente.
        </p>
        <p v-if="cobroDeMas" role="alert" class="text-xs font-semibold rounded-lg p-2 text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-900/20">
          Lo cobrado supera el total a entregar.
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
          <button type="button" class="text-[10px] text-slate-400" @click="limpiarFirma">Limpiar firma</button>
        </div>

        <label class="block text-[11px] font-semibold text-slate-500">
          Foto (opcional)
          <input type="file" accept="image/*" capture="environment" class="mt-1 block w-full text-xs" @change="leerFoto" />
        </label>

        <div class="grid grid-cols-2 gap-2 pt-1">
          <button type="button" class="py-2 rounded-lg border border-rose-200 text-rose-600 text-xs font-bold disabled:opacity-50" :disabled="guardandoEntrega" @click="sinEntrega('RECHAZADO')">Rechazado</button>
          <button type="button" class="py-2 rounded-lg border border-amber-200 text-amber-700 text-xs font-bold disabled:opacity-50" :disabled="guardandoEntrega" @click="sinEntrega('REPROGRAMADO')">Reprogramar</button>
        </div>
        <button type="button" class="w-full py-3 rounded-xl bg-emerald-600 text-white text-sm font-bold disabled:opacity-50" :disabled="guardandoEntrega || cobroDeMas" @click="confirmarEntrega(null)">
          <i :class="guardandoEntrega ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>
          {{ guardandoEntrega ? 'Guardando…' : 'Confirmar entrega' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()
const fecha = new Date().toISOString().slice(0, 10)
const repartos = ref([])
const detalle = ref(null)
const caja = ref(null)
const cargando = ref(false)
const cerrando = ref(false)

const showEntrega = ref(false)
const entregaTarget = ref(null)
const entregaItems = ref([])
const entregaCantidades = reactive({})
const entregaMonto = ref(0)
const entregaMedio = ref('efectivo')
const guardandoEntrega = ref(false)
const firmaCanvas = ref(null)
const firmaData = ref(null)
const fotoData = ref(null)
const modoEntrega = ref('total')
let firmando = false

// Mismo criterio que el servidor (entrega_service): precio con descuentos aplicados.
const entregaTotal = computed(() => {
  const suma = entregaItems.value.reduce((s, i) => {
    const cantidad = Math.min(Math.max(Number(entregaCantidades[i.id] || 0), 0), i.pendiente)
    return s + cantidad * Number(i.precio_neto ?? i.precio_unitario ?? 0)
  }, 0)
  return Math.round((suma + Number.EPSILON) * 100) / 100
})
const cobraEnPuerta = computed(() => !['CUENTA_CORRIENTE', 'ANTICIPADO'].includes(entregaTarget.value?.condicion_pago))
const entregaDiferencia = computed(() => cobraEnPuerta.value ? entregaTotal.value - Number(entregaMonto.value || 0) : 0)
const entregaDeuda = computed(() => entregaDiferencia.value > 0.02 ? entregaDiferencia.value : 0)
const cobroDeMas = computed(() => entregaDiferencia.value < -0.02)

// En qué orden se fue visitando: es lo que aprende el recorrido de la zona.
const ordenVisita = computed(() => Object.fromEntries(
  (detalle.value?.pedidos || [])
    .filter(p => p.entregado_en && p.estado_entrega !== 'REPROGRAMADO')
    .sort((a, b) => a.entregado_en.localeCompare(b.entregado_en))
    .map((p, i) => [p.pedido_id, i + 1])
))

function recalcularMonto() { entregaMonto.value = entregaTotal.value }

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
  recalcularMonto()
  entregaMedio.value = 'efectivo'
  firmaData.value = null
  fotoData.value = null
  modoEntrega.value = 'total'
  showEntrega.value = true
  nextTick(prepararCanvas)
}

function prepararCanvas() {
  const canvas = firmaCanvas.value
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
}

function firmaFin() {
  firmando = false
  if (firmaCanvas.value) firmaData.value = firmaCanvas.value.toDataURL('image/png')
}

function limpiarFirma() {
  firmaData.value = null
  if (firmaCanvas.value) prepararCanvas()
}

function leerFoto(event) {
  const archivo = event.target.files?.[0]
  if (!archivo) { fotoData.value = null; return }
  const lector = new FileReader()
  lector.onload = () => { fotoData.value = lector.result }
  lector.readAsDataURL(archivo)
}

function marcarTotal() {
  modoEntrega.value = 'total'
  for (const item of entregaItems.value) entregaCantidades[item.id] = item.pendiente
  recalcularMonto()
}

function marcarNada() {
  modoEntrega.value = 'parcial'
  for (const item of entregaItems.value) entregaCantidades[item.id] = 0
  entregaMonto.value = 0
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

function sinEntrega(estado) {
  const pregunta = estado === 'REPROGRAMADO'
    ? '¿Reprogramar? No se entrega ni se cobra nada: el pedido queda pendiente para otro reparto.'
    : '¿Marcar como rechazado? No se entrega ni se cobra nada y el pedido termina acá.'
  if (confirm(pregunta)) confirmarEntrega(estado)
}

async function confirmarEntrega(forzado) {
  if (!entregaTarget.value || guardandoEntrega.value) return
  if (!forzado && entregaDeuda.value > 0
    && !confirm(`El cliente no paga todo: quedan ${fc(entregaDeuda.value)} como deuda en su cuenta. ¿Confirmar la entrega?`)) return
  guardandoEntrega.value = true
  try {
    const items = entregaItems.value.map(i => ({
      item_id: i.id,
      cantidad: Math.min(Number(entregaCantidades[i.id] || 0), i.pendiente),
    }))
    const todas = entregaItems.value.every(i => Number(entregaCantidades[i.id] || 0) >= i.pendiente - 1e-6)
    let estado = forzado
    if (!estado) estado = todas ? 'ENTREGADO' : 'PARCIAL'

    const payload = {
      reparto_pedido_id: entregaTarget.value.reparto_pedido_id,
      estado_entrega: estado,
      firma_data: firmaData.value,
      foto_data: fotoData.value,
      ...(await _geolocalizacion()),
    }
    if (!forzado) {
      payload.items_entregados = items
      const monto = cobraEnPuerta.value ? Number(entregaMonto.value || 0) : 0
      payload.cobros = monto > 0 ? [{ medio_pago: entregaMedio.value, monto }] : []
    }

    const resp = _obj(await api.post('/api/entregas', payload))
    if (resp.warnings?.length) {
      for (const w of resp.warnings) toast.warning(w)
    }
    toast.success(`Entrega ${estado}${resp.venta_numero ? ' · Venta ' + resp.venta_numero : ''}`)
    showEntrega.value = false
    await seleccionar(detalle.value)
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo registrar la entrega')
  } finally {
    guardandoEntrega.value = false
  }
}

async function cerrarReparto() {
  if (!detalle.value) return
  if (!confirm('¿Cerrar el reparto y rendir la caja?')) return
  cerrando.value = true
  try {
    const resumen = _obj(await api.post(`/api/caja-reparto/reparto/${detalle.value.id}/cerrar`, {}))
    toast.success(`Caja cerrada. Total rendido: ${fc(resumen.total)}`)
    await seleccionar(detalle.value)
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo cerrar la caja')
  } finally {
    cerrando.value = false
  }
}

onMounted(async () => {
  cargando.value = true
  try {
    repartos.value = _lista(await api.get('/api/repartos', { fecha }))
    if (repartos.value.length) await seleccionar(repartos.value[0])
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los repartos')
  } finally {
    cargando.value = false
  }
})
</script>
