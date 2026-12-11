<script setup>
import { computed } from 'vue'
import { useAutoventaStore } from '@/stores/autoventa'

const props = defineProps({
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['close'])

const store = useAutoventaStore()

const ORDENES = [
  { key: 'nombre_asc', label: 'Nombre A → Z' },
  { key: 'nombre_desc', label: 'Nombre Z → A' },
  { key: 'precio_asc', label: 'Precio: menor a mayor' },
  { key: 'precio_desc', label: 'Precio: mayor a menor' },
  { key: 'stock_desc', label: 'Mayor stock primero' },
]

const marcas = computed(() => {
  const set = new Map()
  for (const p of store.catalogo) {
    const m = (p.marca || '').trim()
    if (m) set.set(m, (set.get(m) || 0) + 1)
  }
  return [...set.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([nombre]) => nombre)
})

const hayActivos = computed(() =>
  store.filtros.soloStock || store.filtros.stockBajo || Boolean(store.filtros.marca)
)

function limpiar() {
  store.filtros.soloStock = false
  store.filtros.stockBajo = false
  store.filtros.marca = ''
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
        <div class="w-full sm:max-w-md bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl max-h-[85vh] flex flex-col">
          <div class="px-4 pt-4 pb-2 flex items-center gap-2">
            <i class="fa-solid fa-sliders text-brand-600 dark:text-brand-400"></i>
            <h2 class="font-display font-bold text-base flex-1">Filtrar y ordenar</h2>
            <button
              type="button"
              aria-label="Cerrar"
              class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            ><i class="fa-solid fa-xmark"></i></button>
          </div>

          <div class="px-4 pb-4 space-y-4 overflow-y-auto">
            <!-- Orden -->
            <div>
              <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1.5">Ordenar por</p>
              <div class="space-y-1">
                <button
                  v-for="o in ORDENES"
                  :key="o.key"
                  type="button"
                  class="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl border text-xs font-semibold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :class="store.orden === o.key
                    ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300'
                    : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-brand-300'"
                  @click="store.orden = o.key"
                >
                  <i class="fa-solid text-[10px]" :class="store.orden === o.key ? 'fa-circle-dot text-brand-500' : 'fa-circle text-slate-300 dark:text-slate-600'"></i>
                  {{ o.label }}
                </button>
              </div>
            </div>

            <!-- Filtros -->
            <div>
              <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1.5">Filtros</p>
              <div class="space-y-1">
                <button
                  type="button"
                  class="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  @click="store.filtros.soloStock = !store.filtros.soloStock"
                >
                  <span
                    class="w-4 h-4 rounded flex items-center justify-center text-[9px] transition-colors"
                    :class="store.filtros.soloStock ? 'bg-brand-600 text-white' : 'border border-slate-300 dark:border-slate-600'"
                  ><i v-if="store.filtros.soloStock" class="fa-solid fa-check"></i></span>
                  Solo con stock
                </button>
                <button
                  type="button"
                  class="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  @click="store.filtros.stockBajo = !store.filtros.stockBajo"
                >
                  <span
                    class="w-4 h-4 rounded flex items-center justify-center text-[9px] transition-colors"
                    :class="store.filtros.stockBajo ? 'bg-brand-600 text-white' : 'border border-slate-300 dark:border-slate-600'"
                  ><i v-if="store.filtros.stockBajo" class="fa-solid fa-check"></i></span>
                  Stock bajo (10 o menos)
                </button>
              </div>
            </div>

            <!-- Marca -->
            <div v-if="marcas.length">
              <p class="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1.5">Marca</p>
              <select
                v-model="store.filtros.marca"
                class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 outline-none focus:border-brand-500"
              >
                <option value="">Todas las marcas</option>
                <option v-for="m in marcas" :key="m" :value="m">{{ m }}</option>
              </select>
            </div>

            <button
              v-if="hayActivos"
              type="button"
              class="w-full py-2 rounded-xl text-[11px] font-bold text-slate-500 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              @click="limpiar"
            >Limpiar filtros</button>
          </div>

          <div class="p-4 pt-0 pb-[calc(1rem+env(safe-area-inset-bottom))]">
            <button
              type="button"
              class="w-full py-3 rounded-2xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
              @click="emit('close')"
            >Listo</button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
