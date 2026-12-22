<script setup>
import AnimatedNumber from '@/components/ui/AnimatedNumber.vue'

defineProps({
  label: { type: String, required: true },
  value: { type: Number, default: 0 },
  prefix: { type: String, default: '' },
  suffix: { type: String, default: '' },
  detalle: { type: String, default: '' },
  variacion: { type: Number, default: null },
  comparado: { type: String, default: '' },
  icon: { type: String, default: '' },
  loading: { type: Boolean, default: false },
})
</script>

<template>
  <div class="card-elevated p-4 sm:p-5 h-full">
    <div class="flex items-center gap-2 text-slate-500 dark:text-slate-400">
      <i v-if="icon" :class="`fa-solid ${icon}`" class="text-xs text-brand-500 dark:text-brand-400"></i>
      <p class="text-xs font-semibold truncate">{{ label }}</p>
    </div>
    <div v-if="loading" class="skeleton w-24 h-7 rounded-md mt-2"></div>
    <p v-else class="mt-1.5 text-lg sm:text-2xl font-bold text-slate-900 dark:text-white whitespace-nowrap">
      <AnimatedNumber :value="value" :prefix="prefix" :suffix="suffix" />
    </p>
    <p v-if="!loading && detalle" class="mt-1 text-xs text-slate-500 dark:text-slate-400">{{ detalle.replaceAll('$ ', '$\u00a0') }}</p>
    <p v-if="!loading && variacion !== null" class="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
      <span
        class="font-semibold whitespace-nowrap"
        :class="variacion > 0 ? 'text-emerald-700 dark:text-emerald-400' : variacion < 0 ? 'text-red-600 dark:text-red-400' : ''"
      >
        <i class="fa-solid text-[10px]" :class="variacion > 0 ? 'fa-arrow-up' : variacion < 0 ? 'fa-arrow-down' : 'fa-equals'"></i>
        {{ Math.abs(variacion).toLocaleString('es-AR') }}%
      </span>
      {{ comparado }}
    </p>
  </div>
</template>
