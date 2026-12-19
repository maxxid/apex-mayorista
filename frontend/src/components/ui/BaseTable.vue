<script setup>
import { computed } from 'vue'
import BaseSkeleton from './BaseSkeleton.vue'
import EmptyState from './EmptyState.vue'

const props = defineProps({
  columns: { type: Array, required: true }, // { key, label, align?, width?, sortable?, primary?, mobile? }
  rows: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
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

const emit = defineEmits(['sort', 'row-click'])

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
  <div class="w-full">
    <!-- Mobile (<sm): lista de tarjetas -->
    <div class="sm:hidden rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden bg-white dark:bg-slate-900 shadow-sm divide-y divide-slate-100 dark:divide-slate-800">
      <template v-if="loading">
        <div v-for="n in skeletonRows" :key="n" class="p-4 space-y-2">
          <BaseSkeleton class="h-4 w-3/4" />
          <BaseSkeleton class="h-3 w-1/2" />
        </div>
      </template>
      <template v-else-if="rows.length">
        <div
          v-for="(row, rIdx) in rows"
          :key="row.id || rIdx"
          class="p-4 transition-colors active:bg-slate-50 dark:active:bg-slate-800/60"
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
      <div v-else class="py-12">
        <EmptyState :icon="emptyIcon" :title="emptyTitle" :text="emptyText" compact />
      </div>
    </div>

    <!-- Desktop (>=sm): tabla -->
    <div
      class="hidden sm:block rounded-xl border border-slate-200 dark:border-slate-700 overflow-x-auto bg-white dark:bg-slate-900 shadow-sm"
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
              :class="[
                compact ? 'px-3 py-2' : dense ? 'px-3 py-3' : 'px-4 py-3',
                col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left',
                col.width ? col.width : '',
                col.sortable ? 'cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-700/50 transition-colors' : ''
              ]"
              @click="col.sortable ? emit('sort', col.key) : null"
            >
              <span class="flex items-center gap-1" :class="{ 'justify-end': col.align === 'right', 'justify-center': col.align === 'center' }">
                <slot :name="'header-' + col.key">{{ col.label }}</slot>
                <i
                  v-if="col.sortable"
                  class="fa-solid text-[10px]"
                  :class="col.key === sortKey
                    ? [sortDir === 'desc' ? 'fa-sort-down' : 'fa-sort-up', 'text-brand-500']
                    : ['fa-sort', 'text-slate-300 dark:text-slate-600']"
                ></i>
              </span>
            </th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
          <template v-if="loading">
            <tr v-for="n in skeletonRows" :key="n">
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
                class="group transition-colors duration-150"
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
              <Transition
                v-if="$slots.detail && isExpanded(row)"
                enter-active-class="transition-all duration-250 ease-out-expo"
                enter-from-class="opacity-0 -translate-y-2"
                enter-to-class="opacity-100 translate-y-0"
                leave-active-class="transition-all duration-200 ease-in"
                leave-from-class="opacity-100 translate-y-0"
                leave-to-class="opacity-0 -translate-y-2"
              >
                <tr :key="`detail-${row[rowKey]}`" class="bg-slate-50/70 dark:bg-slate-800/40">
                  <td :colspan="columns.length" class="p-0">
                    <div class="p-4 border-t border-slate-100 dark:border-slate-800">
                      <slot name="detail" :row="row" />
                    </div>
                  </td>
                </tr>
              </Transition>
            </template>
          </template>
          <template v-else>
            <tr>
              <td :colspan="columns.length" class="py-12">
                <EmptyState
                  :icon="emptyIcon"
                  :title="emptyTitle"
                  :text="emptyText"
                  compact
                />
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </div>
</template>
