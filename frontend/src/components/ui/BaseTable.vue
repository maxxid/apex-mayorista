<script setup>
import { ref, computed, watch, onUnmounted, TransitionGroup } from 'vue'
import BaseSkeleton from './BaseSkeleton.vue'
import EmptyState from './EmptyState.vue'

const props = defineProps({
  columns: { type: Array, required: true }, // { key, label, align?, width?, sortable?, primary?, mobile? }
  rows: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' }, // la carga falló: se muestra con "Reintentar"
  filtrado: { type: Boolean, default: false }, // hay filtros: sin filas no es "vacío", es "sin resultados"
  skeletonRows: { type: Number, default: 5 },
  emptyTitle: { type: String, default: 'Sin registros' },
  emptyText: { type: String, default: 'No hay datos para mostrar en este momento.' },
  emptyIcon: { type: String, default: 'fa-inbox' },
  striped: { type: Boolean, default: false },
  stickyHeader: { type: Boolean, default: true },
  compact: { type: Boolean, default: false },
  dense: { type: Boolean, default: false },
  maxHeight: { type: String, default: '' },
  rowClass: { type: Function, default: null },
  expandedRows: { type: Array, default: () => [] },
  rowKey: { type: String, default: 'id' },
  sortKey: { type: String, default: '' },
  sortDir: { type: String, default: 'asc' }
})

const emit = defineEmits(['sort', 'row-click', 'reintentar', 'limpiar-filtros'])

// Se dibuja solo la versión que se ve: con miles de productos, tener las dos
// (tarjetas y tabla) en el documento era el doble de trabajo.
const consultaCelular = window.matchMedia('(max-width: 639.98px)')
const celular = ref(consultaCelular.matches)
const alCambiarAncho = e => { celular.value = e.matches }
consultaCelular.addEventListener('change', alCambiarAncho)
onUnmounted(() => consultaCelular.removeEventListener('change', alCambiarAncho))

// Al recargar con filas a la vista se conservan: la silueta es para la primera carga.
const silueta = computed(() => props.loading && !props.rows.length)

// Mover cada fila obliga a medirlas todas: vale la pena en listas cortas y cuando
// cambian pocas. Al filtrar o paginar el resultado aparece directo.
const MAX_FILAS_ANIMADAS = 100
const MAX_CAMBIOS_ANIMADOS = 5
const claves = computed(() => props.rows.map((r, i) => r.id || i))
const listaCorta = computed(() => props.rows.length <= MAX_FILAS_ANIMADAS)
const animar = ref(false)
watch([claves, () => props.expandedRows.length, silueta], ([ahora, , cargando], [antes, , cargaba]) => {
  if (cargando || cargaba || !listaCorta.value || !ahora.length || !antes.length) {
    animar.value = false
    return
  }
  const previas = new Set(antes)
  const nuevas = ahora.filter(k => !previas.has(k)).length
  const quitadas = antes.length - (ahora.length - nuevas)
  animar.value = nuevas + quitadas <= MAX_CAMBIOS_ANIMADOS
})
const cuerpoTabla = computed(() => (listaCorta.value ? TransitionGroup : 'tbody'))
const cuerpoLista = computed(() => (listaCorta.value ? TransitionGroup : 'div'))
const atributosTransicion = computed(() => (listaCorta.value ? { name: 'fila', css: animar.value } : {}))

const aviso = computed(() => {
  if (props.error) return { icon: 'fa-triangle-exclamation', title: 'No se pudo cargar', text: props.error, accion: 'Reintentar', evento: 'reintentar' }
  if (props.filtrado) return { icon: 'fa-filter-circle-xmark', title: 'Sin resultados', text: 'Ningún registro coincide con la búsqueda o los filtros.', accion: 'Limpiar filtros', evento: 'limpiar-filtros' }
  return { icon: props.emptyIcon, title: props.emptyTitle, text: props.emptyText }
})

function ariaOrden(col) {
  if (!col.sortable) return undefined
  if (col.key !== props.sortKey) return 'none'
  return props.sortDir === 'desc' ? 'descending' : 'ascending'
}

function isExpanded(row) {
  const key = row[props.rowKey]
  return props.expandedRows.includes(key)
}

const primaryCol = computed(() => props.columns.find(c => c.primary) || props.columns[0])
const mobileCols = computed(() =>
  props.columns.filter(c => c.key !== primaryCol.value?.key && c.mobile !== false)
)
</script>

<template>
  <div class="w-full" :aria-busy="loading || undefined">
    <!-- Mobile (<sm): lista de tarjetas -->
    <component
      :is="cuerpoLista"
      v-if="celular"
      v-bind="listaCorta ? { tag: 'div', ...atributosTransicion } : {}"
      class="relative rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden bg-white dark:bg-slate-900 shadow-sm divide-y divide-slate-100 dark:divide-slate-800 transition-opacity"
      :class="{ 'datos-listos': !silueta, 'opacity-60': loading && !silueta }"
    >
      <template v-if="silueta">
        <div v-for="n in skeletonRows" :key="`silueta-${n}`" class="p-4 space-y-2">
          <BaseSkeleton class="h-4 w-3/4" />
          <BaseSkeleton class="h-3 w-1/2" />
        </div>
      </template>
      <template v-else-if="rows.length">
        <div
          v-for="(row, rIdx) in rows"
          :key="row.id || rIdx"
          class="p-4 active:bg-slate-50 dark:active:bg-slate-800/60"
          :class="rowClass ? rowClass(row) : ''"
          @click="emit('row-click', row)"
        >
          <div class="flex items-baseline justify-between gap-3">
            <div class="min-w-0 font-medium text-sm text-slate-900 dark:text-white">
              <slot :name="primaryCol.key" :row="row" :value="row[primaryCol.key]">
                {{ row[primaryCol.key] }}
              </slot>
            </div>
          </div>
          <dl v-if="mobileCols.length" class="mt-2 space-y-1">
            <div v-for="col in mobileCols" :key="col.key" class="flex items-baseline justify-between gap-3 text-xs">
              <dt class="text-slate-500 dark:text-slate-400 shrink-0">{{ col.label }}</dt>
              <dd class="text-slate-700 dark:text-slate-300 text-right min-w-0">
                <slot :name="col.key" :row="row" :value="row[col.key]">
                  {{ row[col.key] }}
                </slot>
              </dd>
            </div>
          </dl>
          <div
            v-if="$slots.detail && isExpanded(row)"
            class="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800"
          >
            <slot name="detail" :row="row" />
          </div>
        </div>
      </template>
      <div v-else key="aviso" class="py-12" :role="error ? 'alert' : undefined">
        <EmptyState :icon="aviso.icon" :title="aviso.title" :text="aviso.text" :action-text="aviso.accion" compact @action="emit(aviso.evento)" />
      </div>
    </component>

    <!-- Desktop (>=sm): tabla -->
    <div
      v-else
      class="rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden bg-white dark:bg-slate-900 shadow-sm"
      :class="{ 'overflow-y-auto': maxHeight }"
      :style="maxHeight ? { maxHeight } : {}"
    >
      <table class="w-full text-sm text-left">
        <thead
          class="bg-slate-50/80 dark:bg-slate-800/80 text-xs uppercase text-slate-500 dark:text-slate-400 font-semibold tracking-wide"
          :class="{ 'sticky top-0 z-10 backdrop-blur-sm': stickyHeader }"
        >
          <tr>
            <th
              v-for="col in columns"
              :key="col.key"
              class="select-none"
              :aria-sort="ariaOrden(col)"
              :class="[
                compact ? 'px-3 py-2' : dense ? 'px-3 py-3' : 'px-4 py-3',
                col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left',
                col.width ? col.width : '',
                col.sortable ? 'hover:bg-slate-100 dark:hover:bg-slate-700/50 transition-colors' : ''
              ]"
            >
              <component
                :is="col.sortable ? 'button' : 'span'"
                :type="col.sortable ? 'button' : undefined"
                class="flex items-center gap-1"
                :class="{ 'justify-end': col.align === 'right', 'justify-center': col.align === 'center', 'w-full uppercase font-semibold tracking-wide rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500': col.sortable }"
                @click="col.sortable ? emit('sort', col.key) : null"
              >
                <slot :name="'header-' + col.key">{{ col.label }}</slot>
                <i
                  v-if="col.sortable"
                  class="fa-solid text-[10px]"
                  :class="col.key === sortKey
                    ? [sortDir === 'desc' ? 'fa-sort-down' : 'fa-sort-up', 'text-brand-500']
                    : ['fa-sort', 'text-slate-300 dark:text-slate-600']"
                ></i>
              </component>
            </th>
          </tr>
        </thead>
        <component
          :is="cuerpoTabla"
          v-bind="listaCorta ? { tag: 'tbody', ...atributosTransicion } : {}"
          class="divide-y divide-slate-100 dark:divide-slate-800 transition-opacity"
          :class="{ 'datos-listos': !silueta, 'opacity-60': loading && !silueta }"
        >
          <template v-if="silueta">
            <tr v-for="n in skeletonRows" :key="`silueta-${n}`">
              <td
                v-for="(col, idx) in columns"
                :key="col.key"
                :class="[compact || dense ? 'px-3' : 'px-4', compact ? 'py-2.5' : 'py-3.5']"
              >
                <BaseSkeleton class="h-4" :class="idx === 0 ? 'w-3/4' : idx === columns.length - 1 ? 'w-1/2 ml-auto' : 'w-full'" />
              </td>
            </tr>
          </template>
          <template v-else-if="rows.length">
            <template
              v-for="(row, rIdx) in rows"
              :key="row.id || rIdx"
            >
              <tr
                class="group"
                :class="[
                  striped && rIdx % 2 === 1 ? 'bg-slate-50/50 dark:bg-slate-800/30' : 'bg-white dark:bg-slate-900',
                  'hover:bg-slate-50 dark:hover:bg-slate-800/60',
                  rowClass ? rowClass(row) : ''
                ]"
                @click="emit('row-click', row)"
              >
                <td
                  v-for="col in columns"
                  :key="col.key"
                  class="text-slate-700 dark:text-slate-300"
                  :class="[
                    compact || dense ? 'px-3' : 'px-4',
                    compact ? 'py-2.5' : 'py-3.5',
                    col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left'
                  ]"
                >
                  <slot :name="col.key" :row="row" :value="row[col.key]">
                    {{ row[col.key] }}
                  </slot>
                </td>
              </tr>
              <tr
                v-if="$slots.detail && isExpanded(row)"
                :key="`detail-${row[rowKey]}`"
                class="bg-slate-50 dark:bg-slate-800/40"
              >
                <td :colspan="columns.length" class="p-0">
                  <div class="p-4 border-t border-slate-100 dark:border-slate-800">
                    <slot name="detail" :row="row" />
                  </div>
                </td>
              </tr>
            </template>
          </template>
          <template v-else>
            <tr key="aviso">
              <td :colspan="columns.length" class="py-12" :role="error ? 'alert' : undefined">
                <EmptyState
                  :icon="aviso.icon"
                  :title="aviso.title"
                  :text="aviso.text"
                  :action-text="aviso.accion"
                  compact
                  @action="emit(aviso.evento)"
                />
              </td>
            </tr>
          </template>
        </component>
      </table>
    </div>
  </div>
</template>
