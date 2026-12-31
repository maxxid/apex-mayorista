<script setup>
import { computed, ref } from 'vue'
import { formatCurrency as fc } from '@/composables/useUtils'

// Un pedido de Despacho: tocarlo abre el detalle y deslizarlo lo mueve de solapa.
const props = defineProps({
  pedido: { type: Object, required: true },
  abierto: { type: Boolean, default: false },
  elegible: { type: Boolean, default: false },
  elegido: { type: Boolean, default: false },
  derecha: { type: Object, default: null }, // { label, icon }
  izquierda: { type: Object, default: null },
  marcas: { type: Array, default: () => [] }, // [{ texto, tono }]
  ocupado: { type: Boolean, default: false },
  mostrarUbicacion: { type: Boolean, default: false }, // botón chico a Google Maps (Por entregar)
})
const emit = defineEmits(['abrir', 'elegir', 'derecha', 'izquierda'])

const UMBRAL = 72
const MAXIMO = 112
const dx = ref(0)
let inicio = null
let eje = null
let sinClickHasta = 0

const TONOS = {
  aviso: 'border-amber-400/25 bg-amber-500/10 text-amber-200',
  bien: 'border-emerald-400/25 bg-emerald-500/10 text-emerald-200',
  neutro: 'border-white/10 bg-white/[0.05] text-slate-300',
}
const PAGO = { ANTICIPADO: 'Pago anticipado', CONTRA_ENTREGA: 'Paga al recibir', CUENTA_CORRIENTE: 'Cuenta corriente' }

const productos = computed(() => props.pedido.items.length)
const aCobrar = computed(() => Number(props.pedido.a_cobrar))
const mapa = computed(() => {
  const p = props.pedido
  const destino = p.cliente_lat != null && p.cliente_lng != null ? `${p.cliente_lat},${p.cliente_lng}` : p.cliente_direccion
  return destino ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(destino)}` : ''
})

function cantidad(i) {
  const n = Number(i.cantidad).toLocaleString('es-AR', { maximumFractionDigits: 2 })
  return i.unidad_pedido === 'bulto' ? `${n} ${Number(i.cantidad) === 1 ? 'bulto' : 'bultos'}` : `${n} u.`
}

function alPresionar(e) {
  if (props.ocupado || !(props.derecha || props.izquierda)) return
  if (e.pointerType === 'mouse' && e.button !== 0) return
  inicio = { x: e.clientX, y: e.clientY, id: e.pointerId }
  eje = null
}
function alMover(e) {
  if (!inicio || inicio.id !== e.pointerId) return
  const x = e.clientX - inicio.x
  const y = e.clientY - inicio.y
  if (!eje) {
    if (Math.abs(x) < 8 && Math.abs(y) < 8) return
    eje = Math.abs(x) >= Math.abs(y) * 1.15 ? 'x' : 'y'
    if (eje === 'x') try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* puntero sintético */ }
  }
  if (eje !== 'x') return
  const antes = Math.abs(dx.value) >= UMBRAL
  dx.value = (x > 0 ? props.derecha : props.izquierda) ? Math.max(-MAXIMO, Math.min(MAXIMO, x)) : 0
  if (!antes && Math.abs(dx.value) >= UMBRAL) try { navigator.vibrate?.(12) } catch { /* sin vibración */ }
}
function alSoltar(e) {
  if (!inicio || inicio.id !== e.pointerId) return
  const x = dx.value
  if (eje === 'x') sinClickHasta = Date.now() + 350
  cancelar()
  if (x >= UMBRAL) emit('derecha')
  else if (x <= -UMBRAL) emit('izquierda')
}
function cancelar() {
  inicio = null
  dx.value = 0
}
function alTocar() {
  if (Date.now() >= sinClickHasta) emit('abrir')
}
</script>

<template>
  <article class="tarjeta relative overflow-hidden rounded-2xl border" :class="abierto || elegido ? 'border-brand-400/60' : 'border-white/10'">
    <div v-if="dx" class="absolute inset-0 flex items-center justify-between px-5 text-sm font-bold" :class="dx > 0 ? 'bg-emerald-600/80 text-white' : 'bg-slate-700 text-white'" aria-hidden="true">
      <span v-if="dx > 0"><i class="fa-solid mr-2" :class="derecha.icon"></i>{{ derecha.label }}</span>
      <span v-else class="ml-auto">{{ izquierda.label }}<i class="fa-solid ml-2" :class="izquierda.icon"></i></span>
    </div>

    <div class="cara relative" :class="{ 'en-mano': dx }" :style="dx ? { transform: `translateX(${dx}px)` } : null">
      <div class="flex items-stretch touch-pan-y select-none" @pointerdown="alPresionar" @pointermove="alMover" @pointerup="alSoltar" @pointercancel="cancelar">
        <label v-if="elegible" class="w-12 shrink-0 flex items-center justify-center cursor-pointer">
          <input type="checkbox" class="w-5 h-5 rounded accent-emerald-500" :checked="elegido" :aria-label="`Elegir el pedido de ${pedido.cliente_nombre}`" @change="emit('elegir')">
        </label>
        <button type="button" class="tocar flex-1 min-w-0 flex items-center gap-3 py-3 pr-3 text-left" :class="elegible ? '' : 'pl-3.5'" :aria-expanded="abierto" @click="alTocar">
          <span class="flex-1 min-w-0">
            <span class="block text-[15px] leading-snug font-semibold text-slate-100 break-words">{{ pedido.cliente_nombre || 'Sin cliente' }}</span>
            <span class="block mt-0.5 text-xs text-slate-400 truncate">{{ productos }} {{ productos === 1 ? 'producto' : 'productos' }}<template v-if="pedido.cliente_direccion"> · {{ pedido.cliente_direccion }}</template></span>
            <span v-if="marcas.length" class="mt-1.5 flex flex-wrap gap-1.5">
              <span v-for="m in marcas" :key="m.texto" class="rounded-full border px-2 py-0.5 text-[11px] font-semibold" :class="TONOS[m.tono]">{{ m.texto }}</span>
            </span>
          </span>
          <span class="shrink-0 font-display text-[17px] font-extrabold tabular-nums tracking-tight !text-white">{{ fc(pedido.por_entregar) }}</span>
          <i class="fa-solid fa-chevron-down shrink-0 text-xs text-slate-400 transition-transform duration-200" :class="abierto && 'rotate-180'"></i>
        </button>
        <a
          v-if="mostrarUbicacion && mapa"
          :href="mapa"
          target="_blank"
          rel="noopener"
          class="ubicacion"
          :aria-label="`Ver ubicación de entrega de ${pedido.cliente_nombre || 'este cliente'}`"
          title="Ver ubicación de entrega"
          @click.stop
        ><i class="fa-solid fa-location-dot"></i></a>
      </div>

      <div class="detalle" :class="{ 'detalle-abierto': abierto }">
        <div class="overflow-hidden" :inert="!abierto">
          <div class="border-t border-white/[0.07] px-3.5 pt-1 pb-3.5">
            <ul>
              <li v-for="i in pedido.items" :key="i.id" class="flex items-baseline gap-3 py-2 border-b border-white/[0.06]">
                <span class="w-[4.75rem] shrink-0 font-mono-data text-xs font-bold tabular-nums text-emerald-300">{{ cantidad(i) }}</span>
                <span class="flex-1 min-w-0 text-sm text-slate-100 break-words">
                  {{ i.producto_nombre }}
                  <span v-if="i.es_bonificacion" class="ml-1 text-xs font-semibold text-emerald-300">Gratis</span>
                  <span v-if="i.cantidad_entregada > 0" class="block text-xs text-amber-300">Ya se entregaron {{ i.cantidad_entregada }}</span>
                </span>
                <span class="shrink-0 font-mono-data text-xs tabular-nums text-slate-300">{{ fc(i.subtotal) }}</span>
              </li>
            </ul>
            <dl class="pt-2.5 space-y-1 text-sm">
              <div v-if="pedido.descuento > 0" class="flex justify-between text-emerald-300"><dt>Descuento</dt><dd class="font-mono-data">-{{ fc(pedido.descuento) }}</dd></div>
              <div v-if="pedido.anticipo > 0" class="flex justify-between text-emerald-300"><dt>Ya pagó</dt><dd class="font-mono-data">{{ fc(pedido.anticipo) }}</dd></div>
              <div class="flex justify-between font-semibold text-white"><dt>{{ PAGO[pedido.condicion_pago] || 'A cobrar' }}</dt><dd class="font-mono-data">{{ fc(aCobrar) }}</dd></div>
            </dl>
            <p v-if="pedido.observaciones" class="mt-2.5 rounded-xl border border-amber-400/25 bg-amber-500/10 px-3 py-2 text-sm text-amber-100 whitespace-pre-line">{{ pedido.observaciones }}</p>
            <p class="mt-2.5 text-xs text-slate-400">{{ pedido.numero }}<template v-if="pedido.preventista_nombre"> · Lo tomó {{ pedido.preventista_nombre }}</template></p>
            <div class="mt-3 flex flex-wrap gap-2">
              <a v-if="pedido.cliente_telefono" :href="`tel:${pedido.cliente_telefono}`" class="pos-btn-ghost h-11 px-3.5 text-sm"><i class="fa-solid fa-phone"></i>Llamar</a>
              <a v-if="mapa" :href="mapa" target="_blank" rel="noopener" class="pos-btn-ghost w-11 h-11 px-0 text-sm" aria-label="Cómo llegar" title="Cómo llegar"><i class="fa-solid fa-diamond-turn-right" aria-hidden="true"></i></a>
              <slot name="acciones" />
            </div>
          </div>
        </div>
      </div>
      <slot />
    </div>
  </article>
</template>

<style scoped>
.tarjeta { box-shadow: 0 10px 24px -18px rgba(0, 0, 0, 0.85), inset 0 1px 0 rgba(255, 255, 255, 0.04); transition: border-color 160ms; }
.cara { background-color: #0d1526; transition: transform 200ms cubic-bezier(0.16, 1, 0.3, 1); }
.cara.en-mano { transition: none; }
.tocar:active { background-color: rgba(255, 255, 255, 0.04); }
.tocar:focus-visible { outline: 2px solid #34d399; outline-offset: -3px; border-radius: 1rem; }
.ubicacion { @apply w-10 shrink-0 flex items-center justify-center text-emerald-300; border-left: 1px solid rgba(255, 255, 255, 0.07); font-size: 15px; }
.ubicacion:active { background-color: rgba(255, 255, 255, 0.06); }
.ubicacion:focus-visible { outline: 2px solid #34d399; outline-offset: -3px; }
.detalle { display: grid; grid-template-rows: 0fr; transition: grid-template-rows 240ms cubic-bezier(0.16, 1, 0.3, 1); }
.detalle-abierto { grid-template-rows: 1fr; }
@media (hover: hover) { .tarjeta:hover { border-color: rgba(52, 211, 153, 0.35); } }
@media (prefers-reduced-motion: reduce) { .cara, .detalle, .tarjeta { transition: none; } }
</style>
