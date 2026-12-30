<script setup>
import { computed } from 'vue'
import CampoCantidad from './CampoCantidad.vue'
import ProductoImagen from '@/components/ui/ProductoImagen.vue'

// Un renglón de la vista de lista de Nuevo Pedido y Autoventa, adaptado del POS 2 del
// minorista. Allá hay un solo precio; acá cada forma de venta tiene su tramo:
// tocarlo suma, y en lugar del botón queda la cantidad pedida.
const props = defineProps({
  producto: { type: Object, required: true },
  unidades: { type: Number, default: 0 },
  bultos: { type: Number, default: 0 },
  vendeUnidad: { type: Boolean, default: true },
  vendeBulto: { type: Boolean, default: false },
  promo: { type: String, default: '' },
  nota: { type: String, default: '' },
  conImagen: { type: Boolean, default: false },
  conDetalle: { type: Boolean, default: true },
})
const emit = defineEmits(['agregar', 'restar', 'cantidad', 'detalle'])

const numero = (n) => (Number(n) || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })
function plata(n) {
  const centavos = Math.round(n * 100) % 100 !== 0
  return n.toLocaleString('es-AR', { minimumFractionDigits: centavos ? 2 : 0, maximumFractionDigits: 2 })
}
// En 360px un precio de seis o siete cifras llegaría hasta el botón de restar.
function tamano(precio) {
  const largo = plata(precio).length
  return largo > 10 ? 'muy-largo' : largo > 7 ? 'largo' : ''
}

const tramos = computed(() => {
  const p = props.producto
  const salida = []
  if (props.vendeUnidad) {
    salida.push({ unidad: 'unidad', titulo: 'Unidad', sumar: '+1u', precio: Number(p.precio_unidad) || 0, cantidad: props.unidades, uno: 'una unidad' })
  }
  if (props.vendeBulto) {
    salida.push({ unidad: 'bulto', titulo: `Bulto ×${numero(p.unidades_por_bulto || 1)}`, sumar: '+1b', precio: Number(p.precio_bulto) || 0, cantidad: props.bultos, uno: 'un bulto' })
  }
  return salida
})

const enPedido = computed(() => props.unidades > 0 || props.bultos > 0)

const stock = computed(() => {
  const hay = props.producto.disponible
  if (hay == null) return { texto: 'Stock ∞', clase: 'text-slate-400' }
  const pedidas = props.unidades + props.bultos * (Number(props.producto.unidades_por_bulto) || 1)
  if (hay > 0 && pedidas > hay) return { texto: `Supera el stock (${numero(hay)})`, clase: 'text-red-600 dark:text-red-400 font-semibold' }
  if (hay <= 0) return { texto: `Stock ${numero(hay)}`, clase: 'text-red-600 dark:text-red-400 font-semibold' }
  return { texto: `Stock ${numero(hay)}`, clase: hay < 10 ? 'text-amber-600 dark:text-amber-400 font-semibold' : 'text-slate-500 dark:text-slate-400' }
})

function etiqueta(t) {
  return [
    `Agregar ${t.uno} de ${props.producto.nombre}`,
    t.precio ? `$${plata(t.precio)}` : 'sin precio',
    t.cantidad ? `${numero(t.cantidad)} en el pedido` : '',
  ].filter(Boolean).join(', ')
}
</script>

<template>
  <article class="fila" :class="{ 'en-pedido': enPedido }">
    <div class="cabecera">
      <ProductoImagen v-if="conImagen" :producto="producto" class="imagen" />
      <component
        :is="conDetalle ? 'button' : 'div'"
        v-bind="conDetalle ? { type: 'button', 'aria-label': `Ver detalle de ${producto.nombre}`, onClick: () => emit('detalle', producto) } : {}"
        class="info"
      >
        <span class="block text-[13px] leading-[1.3] font-semibold text-slate-800 dark:text-slate-100 break-words">{{ producto.nombre }}</span>
        <span class="mt-0.5 flex flex-wrap gap-x-2 text-[11px] leading-4">
          <span v-if="producto.marca || producto.categoria_nombre || producto.rubro" class="text-slate-500 dark:text-slate-400">{{ producto.marca || producto.categoria_nombre || producto.rubro }}</span>
          <span :class="stock.clase">{{ stock.texto }}</span>
          <span v-if="promo" class="font-semibold text-amber-700 dark:text-amber-300"><i class="fa-solid fa-tag text-[9px]"></i> {{ promo }}</span>
          <span v-if="nota" class="font-semibold text-brand-700 dark:text-brand-300">{{ nota }}</span>
        </span>
      </component>
    </div>

    <div class="tramos" :class="{ unico: tramos.length === 1 }">
      <div v-for="t in tramos" :key="t.unidad" class="tramo" :class="[t.unidad, { activo: t.cantidad > 0 }]" :data-tramo="t.unidad">
        <button type="button" class="sumar" :aria-label="etiqueta(t)" @click="emit('agregar', producto, t.unidad)">
          <span class="min-w-0">
            <span class="titulo">{{ t.titulo }}</span>
            <span v-if="t.precio" class="precio" :class="tamano(t.precio)"><small>$</small>{{ plata(t.precio) }}</span>
            <span v-else class="block text-[12px] font-semibold opacity-80">Sin precio</span>
          </span>
          <span v-if="!t.cantidad" class="mas" aria-hidden="true">{{ t.sumar }}</span>
        </button>
        <!-- Tocar el precio suma; tocar el número abre el teclado para escribirlo. -->
        <span v-if="t.cantidad > 0" class="pedido">
          <button
            type="button" class="restar"
            :aria-label="t.cantidad <= 1 ? `Quitar ${producto.nombre} por ${t.unidad}` : `Restar ${t.uno} de ${producto.nombre}`"
            @click="emit('restar', producto, t.unidad)"
          ><i class="text-xs" :class="t.cantidad <= 1 ? 'fa-solid fa-trash-can' : 'fa-solid fa-minus'"></i></button>
          <CampoCantidad
            class="contador" :valor="t.cantidad"
            :etiqueta="`Cantidad de ${producto.nombre} por ${t.unidad}`"
            @cambiar="(n) => emit('cantidad', producto, t.unidad, n)"
          />
        </span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.fila {
  @apply rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2 sm:flex sm:items-stretch sm:gap-3;
  transition: border-color 200ms, box-shadow 200ms;
}
.fila.en-pedido {
  @apply border-brand-400 dark:border-brand-500/70;
  box-shadow: 0 12px 26px -18px rgba(5, 150, 105, 0.7);
}
.cabecera { @apply flex items-center gap-1.5 sm:flex-1 sm:min-w-0; }
.imagen { @apply shrink-0 w-14 h-14 rounded-xl text-2xl; }
.info { @apply block flex-1 min-w-0 px-1.5 py-1 text-left rounded-lg; }
.tramos { @apply mt-1.5 grid grid-cols-2 gap-1.5 sm:mt-0 sm:w-[21rem] sm:shrink-0; }
.tramos.unico { @apply grid-cols-1; }

.tramo {
  @apply relative h-[52px] rounded-xl border border-slate-200 dark:border-white/10 bg-slate-50 dark:bg-white/[0.05] text-slate-800 dark:text-slate-100;
  transition: transform 160ms cubic-bezier(0.16, 1, 0.3, 1), border-color 200ms, box-shadow 200ms;
}
.tramo:has(.sumar:active) { transform: scale(0.96); }
.tramo.activo {
  @apply border-transparent text-white;
  background-image: linear-gradient(135deg, #059669 0%, #047857 55%, #0f766e 100%);
  box-shadow: 0 8px 18px -10px rgba(5, 150, 105, 0.9), inset 0 1px 0 rgba(255, 255, 255, 0.2);
}
.sumar { @apply w-full h-full flex items-center justify-between gap-1 pl-2.5 pr-2 text-left rounded-[inherit]; }
.titulo { @apply block text-[10px] leading-3 font-semibold text-slate-500 dark:text-slate-400 whitespace-nowrap; }
.activo .titulo { @apply text-white/90; }
.precio { @apply block mt-0.5 text-[15px] leading-none font-extrabold whitespace-nowrap tabular-nums; font-family: 'Plus Jakarta Sans', Inter, sans-serif; letter-spacing: -0.02em; }
.precio.largo { font-size: 12px; }
.precio.muy-largo { font-size: 10.5px; }
.precio small { font-size: 0.72em; margin-right: 0.12em; }
.mas {
  @apply shrink-0 h-8 min-w-[2.5rem] px-1.5 flex items-center justify-center rounded-lg text-[12px] font-bold;
  transition: transform 180ms;
}
.unidad .mas { @apply bg-brand-100 text-brand-800 dark:bg-brand-900/60 dark:text-brand-200; }
.bulto .mas { @apply bg-brand-700 text-white; }

.pedido { @apply absolute inset-y-0 right-0 flex items-center pointer-events-none; }
.restar { @apply pointer-events-auto w-10 h-full flex items-center justify-center rounded-xl active:bg-white/20; }
.contador { @apply pointer-events-auto w-11 h-10 mr-1 bg-white/15; }

@media (hover: hover) {
  .tramo:not(.activo):hover { @apply border-brand-400; }
  .tramo:not(.activo):hover .mas { transform: scale(1.05); }
  .restar:hover { background-color: rgba(255, 255, 255, 0.12); }
}
@media (prefers-reduced-motion: reduce) {
  .fila, .tramo, .mas { transition: none; }
  .tramo:has(.sumar:active) { transform: none; }
}
</style>
