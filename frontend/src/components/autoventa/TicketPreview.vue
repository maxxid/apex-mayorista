<script setup>
import { computed } from 'vue'
import { detallesTicket, medioLabel, partirLineas } from '@/composables/useBluetoothPrinter'
import { FIRMA_TICKET } from '@/config/marca'

const props = defineProps({
  open: { type: Boolean, default: false },
  ticket: { type: Object, default: null },
})

const emit = defineEmits(['close', 'imprimir'])

function money(n) {
  return Number(n || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function cant(n) {
  return Number(n || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })
}

function fecha(iso) {
  const d = iso ? new Date(iso) : new Date()
  if (isNaN(d.getTime())) return ''
  const p = (x) => String(x).padStart(2, '0')
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`
}

const texto = computed(() => {
  const t = props.ticket
  if (!t) return ''
  const W = 32
  const out = []
  const line = () => out.push('-'.repeat(W))
  const center = (s) => {
    const str = String(s ?? '')
    const pad = Math.max(0, Math.floor((W - str.length) / 2))
    out.push(' '.repeat(pad) + str)
  }
  const pad = (izq, der) => {
    let i = String(izq ?? '')
    const d = String(der ?? '')
    const maxIzq = W - d.length - 1
    if (i.length > maxIzq) i = i.slice(0, Math.max(0, maxIzq))
    out.push(i + ' '.repeat(Math.max(1, W - i.length - d.length)) + d)
  }

  partirLineas(String(t.negocio_nombre || 'VENTA').toUpperCase(), W, 2).forEach(center)
  if (t.negocio_direccion) center(t.negocio_direccion)
  if (t.negocio_telefono) center(`Tel. ${t.negocio_telefono}`)
  line()
  out.push(`Ticket interno  ${t.venta_numero || ''}`)
  out.push(fecha(t.fecha))
  if (t.cliente_nombre) {
    const cod = t.cliente_codigo ? ` (${t.cliente_codigo})` : ''
    out.push(`Cliente: ${t.cliente_nombre}${cod}`.slice(0, W))
  }
  if (t.offline) {
    line()
    center('*** PENDIENTE DE SINCRONIZAR ***')
  }
  line()
  for (const it of t.items || []) {
    out.push(String(it.nombre).slice(0, W))
    const unidad = it.unidad === 'bulto'
      ? (Number(it.unidades_por_bulto) > 1 ? `b x${cant(it.unidades_por_bulto)}` : 'b')
      : 'u'
    pad(`  ${cant(it.cantidad)} ${unidad} x ${money(it.precio_unitario)}`, money(it.subtotal))
  }
  line()
  pad('Subtotal', money(t.subtotal))
  if (Number(t.descuento) > 0) pad('Descuento', `-${money(t.descuento)}`)
  pad('TOTAL', money(t.total))
  const total = Number(t.total) || 0
  const pagaCon = Number(t.paga_con)
  if (pagaCon > total) {
    pad(medioLabel(t.medio_pago), money(pagaCon))
    pad('Vuelto', money(pagaCon - total))
  } else {
    pad(medioLabel(t.medio_pago), money(total))
  }
  const detalles = detallesTicket(t)
  if (detalles.length) {
    line()
    for (const d of detalles) {
      for (const l of partirLineas(d, W, 2)) out.push(l)
    }
  }
  line()
  center('¡Gracias por su compra!')
  return out.join('\n')
})

// Fallback para impresoras USB/red o PDF: usa el diálogo de impresión del
// sistema con el mismo texto del ticket (no requiere Bluetooth).
function imprimirSistema() {
  const w = window.open('', '_blank', 'width=340,height=640')
  if (!w) return
  const seguro = String(texto.value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>Ticket</title>
<style>
  @page { size: 58mm auto; margin: 2mm; }
  body { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; line-height: 1.25; margin: 0; padding: 4mm; white-space: pre-wrap; }
  @media screen { body { width: 58mm; margin: 0 auto; background: #fff; color: #000; } }
  .firma { width: 32ch; margin-top: 1em; text-align: center; }
  .firma small { font-size: 8px; }
</style></head><body>${seguro}<div class="firma"><small>${FIRMA_TICKET}</small></div></body></html>`
  w.document.open()
  w.document.write(html)
  w.document.close()
  setTimeout(() => {
    try { w.focus(); w.print() } catch { /* el usuario puede imprimir manualmente */ }
  }, 250)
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
      <div v-if="open" class="fixed inset-0 z-[60] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center" @click.self="emit('close')">
        <div class="w-full sm:max-w-sm bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl max-h-[92vh] flex flex-col">
          <div class="px-4 pt-4 pb-2 flex items-center gap-2">
            <i class="fa-solid fa-receipt text-brand-600 dark:text-brand-400"></i>
            <h2 class="font-display font-bold text-base flex-1">Ticket</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 overflow-y-auto">
            <div class="mx-auto bg-white text-slate-900 rounded-lg p-3 shadow-inner" style="max-width: 20rem;">
              <div class="overflow-x-auto">
                <div class="w-fit">
                  <pre class="font-mono text-[11px] leading-snug whitespace-pre">{{ texto }}</pre>
                  <p class="mt-3 text-center font-mono text-[8px]">{{ FIRMA_TICKET }}</p>
                </div>
              </div>
            </div>
            <p class="text-center text-[10px] text-slate-400 py-2">Vista previa del ticket térmico</p>
          </div>

          <div class="p-4 pt-2 pb-[calc(1rem+env(safe-area-inset-bottom))] grid grid-cols-3 gap-2">
            <button
              type="button"
              class="py-3 px-2 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs sm:text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              @click="emit('close')"
            >Cerrar</button>
            <button
              type="button"
              title="Impresora térmica Bluetooth (ESC/POS)"
              class="py-3 px-2 rounded-2xl bg-brand-600 text-white text-xs sm:text-sm font-bold hover:bg-brand-700 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
              @click="emit('imprimir')"
            >
              <i class="fa-solid fa-bluetooth mr-1"></i>Bluetooth
            </button>
            <button
              type="button"
              title="Diálogo de impresión del sistema (USB, red o PDF)"
              class="py-3 px-2 rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs sm:text-sm font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="imprimirSistema"
            >
              <i class="fa-solid fa-print mr-1"></i>Sistema
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
