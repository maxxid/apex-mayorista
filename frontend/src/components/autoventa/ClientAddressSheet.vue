<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { useScrollLock } from '@/composables/useScrollLock'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
  puedeEditar: { type: Boolean, default: false },
})

const emit = defineEmits(['close', 'edit'])
useScrollLock(() => props.open)

const copiado = ref(false)
let copiarTimer = null

const direccion = computed(() => String(props.cliente?.direccion || '').trim())
const nombre = computed(() => String(props.cliente?.nombre || 'Cliente').trim())

const coords = computed(() => {
  const c = props.cliente
  if (!c || c.lat == null || c.lng == null) return null
  const lat = Number(c.lat)
  const lng = Number(c.lng)
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null
  return { lat, lng }
})

const coordsTexto = computed(() => {
  if (!coords.value) return ''
  return `${coords.value.lat.toFixed(6)}, ${coords.value.lng.toFixed(6)}`
})

const mapaUrl = computed(() => {
  const query = coords.value
    ? `${coords.value.lat},${coords.value.lng}`
    : direccion.value
  if (!query) return ''
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`
})

async function copiarDireccion() {
  if (!direccion.value) return
  let ok = false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(direccion.value)
      ok = true
    }
  } catch { /* probar fallback */ }
  if (!ok) {
    try {
      const ta = document.createElement('textarea')
      ta.value = direccion.value
      ta.setAttribute('readonly', '')
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      ok = document.execCommand('copy')
      document.body.removeChild(ta)
    } catch { ok = false }
  }
  if (ok) {
    copiado.value = true
    clearTimeout(copiarTimer)
    copiarTimer = setTimeout(() => { copiado.value = false }, 2200)
  }
}

watch(() => props.open, (abierto) => {
  if (abierto) {
    copiado.value = false
    clearTimeout(copiarTimer)
  }
})

onUnmounted(() => clearTimeout(copiarTimer))
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 translate-y-6"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0 translate-y-6"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-[75] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        role="dialog"
        aria-modal="true"
        aria-label="Dirección del cliente"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-sm max-h-[92vh] bg-white dark:bg-slate-900 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden">
          <header class="px-4 pt-4 pb-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
            <span class="w-9 h-9 shrink-0 rounded-xl bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 flex items-center justify-center">
              <i class="fa-solid fa-location-dot text-sm"></i>
            </span>
            <div class="min-w-0 flex-1">
              <h2 class="font-display font-bold text-base text-slate-900 dark:text-white">Dirección</h2>
              <p class="text-[10px] text-slate-500 dark:text-slate-400 truncate">{{ nombre }}</p>
            </div>
            <button
              v-if="puedeEditar"
              type="button"
              aria-label="Editar dirección del cliente"
              title="Editar dirección"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('edit')"
            >
              <i class="fa-solid fa-pen-to-square text-[11px]"></i>
            </button>
            <button
              type="button"
              aria-label="Cerrar dirección"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="p-4 space-y-3 overflow-y-auto overscroll-contain">
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-3.5">
              <p class="text-[9px] uppercase tracking-wider font-bold text-slate-400">Dirección cargada</p>
              <p v-if="direccion" class="text-sm font-semibold text-slate-900 dark:text-white leading-snug mt-1 break-words">
                {{ direccion }}
              </p>
              <p v-else class="text-sm font-semibold text-slate-400 mt-1">Sin dirección cargada</p>
              <div
                v-if="coords"
                class="flex items-center gap-1.5 mt-2 pt-2 border-t border-slate-200 dark:border-slate-800 text-[10px] text-slate-500 dark:text-slate-400 font-mono-data"
              >
                <i class="fa-solid fa-crosshairs text-[10px]"></i>
                <span>{{ coordsTexto }}</span>
              </div>
            </div>

            <div class="grid grid-cols-2 gap-2">
              <button
                type="button"
                class="min-h-[3.25rem] rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-2 text-xs font-bold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 flex flex-col items-center justify-center gap-1 disabled:opacity-45 disabled:cursor-not-allowed"
                :class="copiado
                  ? 'border-emerald-300 dark:border-emerald-800 text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-900/20'
                  : 'text-slate-600 dark:text-slate-300 hover:border-brand-300 dark:hover:border-brand-700 hover:text-brand-600 dark:hover:text-brand-400'"
                :disabled="!direccion"
                :title="direccion ? 'Copiar dirección' : 'Sin dirección para copiar'"
                :aria-label="direccion ? 'Copiar dirección' : 'Sin dirección para copiar'"
                @click="copiarDireccion"
              >
                <i class="fa-solid" :class="copiado ? 'fa-check' : 'fa-copy'"></i>
                <span>{{ copiado ? '¡Copiada!' : 'Copiar dirección' }}</span>
              </button>

              <a
                v-if="mapaUrl"
                :href="mapaUrl"
                target="_blank"
                rel="noopener"
                class="min-h-[3.25rem] rounded-2xl border border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-900/30 px-2.5 py-2 text-xs font-bold text-brand-700 dark:text-brand-300 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 flex flex-col items-center justify-center gap-1"
                title="Abrir ubicación en Google Maps"
                aria-label="Abrir ubicación en Google Maps"
              >
                <i class="fa-solid fa-map-location-dot"></i>
                <span>Abrir en Maps</span>
              </a>
              <button
                v-else
                type="button"
                disabled
                class="min-h-[3.25rem] rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-2 text-xs font-bold text-slate-400 opacity-50 flex flex-col items-center justify-center gap-1 cursor-not-allowed"
                title="Sin dirección ni ubicación GPS"
              >
                <i class="fa-solid fa-map-location-dot"></i>
                <span>Abrir en Maps</span>
              </button>
            </div>
          </div>

          <footer class="border-t border-slate-200 dark:border-slate-800 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:pb-3">
            <button
              type="button"
              class="w-full py-2.5 rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-bold hover:bg-slate-800 dark:hover:bg-white transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              Cerrar
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
