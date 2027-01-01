<template>
  <Teleport to="body">
    <div v-if="show" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm"
         @click.self="$emit('close')">
      <div class="bg-white rounded-2xl shadow-2xl max-w-sm w-full max-h-[90vh] overflow-y-auto">
        <div class="flex items-center justify-between p-4 border-b border-slate-100">
          <div>
            <h3 class="font-bold text-slate-900 text-sm">Ticket de Venta</h3>
            <p class="text-[10px] text-slate-400">Enter/Esc cerrar · P imprimir<span v-if="ticket.venta_id"> · F factura</span></p>
          </div>
          <div class="flex items-center gap-2">
            <button v-if="ticket.venta_id" @click="$emit('emitir-factura', ticket.venta_id)" class="px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1">
              <i class="fa-solid fa-file-invoice"></i> FE
            </button>
            <button @click="printTicket" class="px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1">
              <i class="fa-solid fa-print"></i> Imprimir
            </button>
            <button ref="closeBtn" aria-label="Cerrar" @click="$emit('close')" class="w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500/50 outline-none flex items-center justify-center transition">
              <i class="fa-solid fa-xmark text-xs"></i>
            </button>
          </div>
        </div>

        <!-- Ticket contenido (formato 80/58mm) -->
        <div id="thermal-ticket" class="p-4 font-mono text-[11px] leading-snug text-slate-900"
             :style="ticketStyle">
          <!-- Encabezado -->
          <div class="text-center border-b-2 border-slate-900 pb-2 mb-2">
            <p class="font-bold text-sm uppercase">{{ negocioNombre }}</p>
            <p class="text-[9px] text-slate-500">{{ ticket.sucursal || 'Sucursal Principal' }}</p>
            <p class="text-[9px] text-slate-400">{{ ticket.fecha }}</p>
            <p class="font-bold text-sm mt-1">TICKET #{{ ticket.numero }}</p>
          </div>

          <!-- Items -->
          <div class="space-y-0.5 mb-2">
            <div class="flex justify-between text-[9px] font-bold text-slate-400 border-b border-dotted border-slate-300 pb-0.5">
              <span class="flex-1">Producto</span>
              <span class="w-10 text-right">Cant</span>
              <span class="w-20 text-right">Precio</span>
              <span class="w-20 text-right">Subtotal</span>
            </div>
            <div v-for="(item, i) in ticket.items" :key="i" class="flex flex-wrap justify-end text-[10px]">
              <span class="w-full">
                {{ item.nombre }}
                <span v-if="item.oferta" class="text-[9px] text-orange-600 font-bold">[{{ item.oferta.tipo === 'porcentaje' ? item.oferta.valor + '% OFF' : item.oferta.tipo === 'monto_fijo' ? '$' + item.oferta.valor + ' OFF' : '2x1' }}]</span>
              </span>
              <span class="w-10 text-right">{{ item.por_kilo ? (item.peso || 0) + ' kg' : item.cantidad }}</span>
              <span class="w-20 text-right font-mono-data">{{ fcShort(item.por_kilo ? item.precio_unitario : (item._precio_neto || item.precio_unitario)) }}</span>
              <span class="w-20 text-right font-bold">{{ fcShort(itemSubtotal(item)) }}</span>
            </div>
          </div>

          <!-- Totales -->
          <div class="border-t border-slate-300 pt-1 space-y-0.5">
            <div class="flex justify-between text-[10px]" v-if="ticket.descuento">
              <span>Descuento</span>
              <span class="font-bold">- {{ fcShort(ticket.descuento) }}</span>
            </div>
            <div class="flex justify-between text-sm font-bold">
              <span>TOTAL</span>
              <span>{{ fcShort(ticket.total) }}</span>
            </div>
          </div>

          <!-- Método de pago y cliente -->
          <div class="border-t border-dotted border-slate-300 mt-2 pt-1 text-[10px] space-y-0.5">
            <div class="flex justify-between">
              <span>Medio de pago</span>
              <span class="font-bold capitalize">{{ ticket.medio_pago }}</span>
            </div>
            <div class="flex justify-between" v-if="ticket.cliente">
              <span>Cliente</span>
              <span class="font-bold">{{ ticket.cliente }}</span>
            </div>
          </div>

          <!-- Factura Electrónica -->
          <div class="border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5" v-if="ticket.factura">
            <div class="flex justify-between">
              <span>Factura Electrónica</span>
              <span class="font-bold">{{ ticket.factura }}</span>
            </div>
          </div>

          <div v-if="detallesTicket.length" class="border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5">
            <p v-for="d in detallesTicket" :key="d" class="font-semibold">{{ d }}</p>
          </div>

          <!-- Footer -->
          <div class="text-center text-[8px] text-slate-400 mt-3 pt-2 border-t border-slate-200">
            <p>Gracias por su compra</p>
            <p>{{ ticket.fecha }}</p>
            <p>{{ FIRMA_TICKET }}</p>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch, nextTick, onUnmounted } from 'vue'
import api from '@/services/api'
import { FIRMA_TICKET, NEGOCIO_POR_DEFECTO } from '@/config/marca'

const props = defineProps({
  show: Boolean,
  ticket: { type: Object, default: () => ({ items: [] }) }
})
const emit = defineEmits(['close', 'emitir-factura'])

const closeBtn = ref(null)
const negocio = ref({})
const negocioNombre = computed(() => negocio.value.negocio_nombre || NEGOCIO_POR_DEFECTO)
const detallesTicket = computed(() => {
  const lista = (valores) => (Array.isArray(valores) ? valores : [])
    .map(v => String(v ?? '').trim()).filter(Boolean)
  const n = negocio.value
  return [
    ...lista(n.ticket_aliases).map(v => `Alias: ${v}`),
    ...lista(n.ticket_titulares).map(v => `Titular: ${v}`),
    ...lista(n.ticket_telefonos).map(v => `Teléfono: ${v}`),
  ]
})

async function cargarNegocio() {
  try {
    const datos = await api.get('/api/autoventa/ticket-config')
    if (datos) negocio.value = datos
  } catch (e) {
    console.warn('No se pudo leer el nombre del negocio para el ticket', e)
  }
}
let abiertoEn = 0
const MS_IGNORAR_TECLAS = 300

function onKeydown(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return
  const key = e.key
  const el = document.activeElement
  const reciente = Date.now() - abiertoEn < MS_IGNORAR_TECLAS

  if (key === 'Escape') {
    e.preventDefault()
    if (!e.repeat) emit('close')
    return
  }
  if (key === 'Enter') {
    if (el && el.tagName === 'BUTTON' && el !== closeBtn.value && !reciente) return
    e.preventDefault()
    if (!reciente && !e.repeat) emit('close')
    return
  }
  if (reciente || e.repeat) return
  if (el && ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) return
  const k = String(key).toLowerCase()
  if (k === 'p') {
    e.preventDefault()
    printTicket()
  } else if (k === 'f' && props.ticket.venta_id) {
    e.preventDefault()
    emit('emitir-factura', props.ticket.venta_id)
  }
}

watch(() => props.show, (visible) => {
  if (visible) {
    cargarNegocio()
    abiertoEn = Date.now()
    document.addEventListener('keydown', onKeydown)
    nextTick(() => closeBtn.value?.focus())
  } else {
    document.removeEventListener('keydown', onKeydown)
  }
}, { immediate: true })

onUnmounted(() => document.removeEventListener('keydown', onKeydown))

function itemSubtotal(item) {
  if (item.subtotal != null) return item.subtotal
  if (item.por_kilo) {
    if (item._importe != null && item._importe > 0) return item._importe
    return (item.precio_unitario || 0) * (item.peso || 0)
  }
  return (item._precio_neto || item.precio_unitario || 0) * (item.cantidad || 0)
}

const ticketWidth = computed(() => {
  try {
    const saved = JSON.parse(localStorage.getItem('apex_lookup_settings'))
    return saved?.ticketWidth || 80
  } catch { return 80 }
})

const ticketStyle = computed(() => ({
  width: '100%',
  maxWidth: ticketWidth.value + 'mm',
  margin: '0 auto',
  fontFamily: "'Courier New', monospace"
}))

function fcShort(v) {
  if (v == null) return '$0'
  return '$' + Number(v).toLocaleString('es-AR', { minimumFractionDigits: 2 })
}

function printTicket() {
  const el = document.getElementById('thermal-ticket')
  if (!el) return
  const win = window.open('', '_blank', 'width=300,height=600')
  win.document.write(`
    <!DOCTYPE html><html><head><meta charset="UTF-8"><title>Ticket</title>
    <style>
      * { margin:0; padding:0; box-sizing:border-box; }
      body {
        font-family:'Courier New',monospace;
        font-size:11px;
        width:${ticketWidth.value}mm;
        margin:0 auto;
        padding:4mm;
        color:#000;
        background:#fff;
      }
      .text-center { text-align:center; }
      .border-b-2 { border-bottom:2px solid #000; }
      .border-b { border-bottom:1px dashed #999; }
      .border-dotted { border-bottom:1px dotted #999; }
      .border-t { border-top:1px solid #999; }
      .border-t-2 { border-top:2px solid #000; }
      .pb-2 { padding-bottom:2px; }
      .mb-2 { margin-bottom:2px; }
      .mt-1 { margin-top:1px; }
      .mt-2 { margin-top:2px; }
      .mt-3 { margin-top:3px; }
      .pt-1 { padding-top:1px; }
      .pt-2 { padding-top:2px; }
      .space-y-0\\.5 > * + * { margin-top:0.5px; }
      .flex { display:flex; }
      .flex-wrap { flex-wrap:wrap; }
      .justify-end { justify-content:flex-end; }
      .w-full { width:100%; }
      .uppercase { text-transform:uppercase; }
      .capitalize { text-transform:capitalize; }
      .flex-col { flex-direction:column; }
      .items-center { align-items:center; }
      .justify-between { justify-content:space-between; }
      .font-bold { font-weight:bold; }
      .text-\\[9px\\] { font-size:9px; }
      .text-\\[10px\\] { font-size:10px; }
      .text-\\[11px\\] { font-size:11px; }
      .text-\\[8px\\] { font-size:8px; }
      .text-sm { font-size:11px; }
      .text-orange-600 { color:#ea580c; }
      .text-slate-400 { color:#94a3b8; }
      .text-slate-500 { color:#64748b; }
      .text-slate-900 { color:#0f172a; }
      .w-10 { width:10mm; }
      .w-20 { width:20mm; }
      .flex-1 { flex:1; }
      .truncate { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .text-right { text-align:right; }
      .font-mono { font-family:'Courier New',monospace; }
      .font-mono-data { font-family:'Courier New',monospace; }
      .pb-0\\.5 { padding-bottom:0.5px; }
      @page { size:${ticketWidth.value}mm auto; margin:0; }
      @media print {
        body { width:${ticketWidth.value}mm; }
        button { display:none; }
      }
    </style></head><body>${el.innerHTML}</body></html>
  `)
  win.document.close()
  setTimeout(() => win.print(), 300)
}
</script>
