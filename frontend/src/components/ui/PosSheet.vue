<script setup>
import { nextTick, onUnmounted, ref, watch } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  titulo: { type: String, default: '' },
  alto: { type: String, default: 'auto' },
  volver: { type: Boolean, default: false },
  bloqueada: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'volver'])

const panel = ref(null)
const arrastre = ref(0)
let inicioY = null
let focoPrevio = null

function cerrar() {
  if (!props.bloqueada) emit('update:modelValue', false)
}

function alPresionar(e) {
  if (props.bloqueada || e.target.closest('button, input')) return
  inicioY = e.clientY
  e.currentTarget.setPointerCapture(e.pointerId)
}
function alMover(e) {
  if (inicioY !== null) arrastre.value = Math.max(0, e.clientY - inicioY)
}
function alSoltar() {
  if (arrastre.value > 90) cerrar()
  inicioY = null
  arrastre.value = 0
}

function alTeclear(e) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    cerrar()
    return
  }
  if (e.key !== 'Tab') return
  const focos = [...panel.value.querySelectorAll('button:not([disabled]), input, select, a[href], [tabindex="0"]')]
  if (!focos.length) return
  const borde = e.shiftKey ? focos[0] : focos[focos.length - 1]
  if (document.activeElement === borde || document.activeElement === panel.value) {
    e.preventDefault()
    ;(e.shiftKey ? focos[focos.length - 1] : focos[0]).focus()
  }
}

watch(() => props.modelValue, async abierta => {
  if (abierta) {
    focoPrevio = document.activeElement
    await nextTick()
    if (!panel.value?.contains(document.activeElement)) panel.value?.focus()
  } else if (focoPrevio?.isConnected && focoPrevio.tagName !== 'INPUT') {
    focoPrevio.focus({ preventScroll: true })
  }
}, { immediate: true })

onUnmounted(() => { focoPrevio = null })
</script>

<template>
  <Teleport to="body">
    <Transition name="hoja">
      <div v-if="modelValue" class="fixed inset-0 z-[48] flex items-end justify-center md:items-center md:p-6">
        <div class="hoja-fondo absolute inset-0 bg-slate-950/70 backdrop-blur-sm" @click="cerrar"></div>
        <section
          ref="panel"
          role="dialog"
          aria-modal="true"
          :aria-label="titulo"
          tabindex="-1"
          class="hoja-panel dark pos-glass relative flex w-full flex-col overflow-hidden rounded-t-[28px] text-slate-100 max-h-[92dvh] md:max-w-md md:rounded-[28px] md:max-h-[86dvh]"
          :class="alto === 'lleno' ? 'h-[92dvh] md:h-auto' : ''"
          :style="arrastre ? { transform: `translateY(${arrastre}px)`, transition: 'none' } : null"
          @keydown="alTeclear"
        >
          <header
            class="shrink-0 touch-none select-none border-b border-white/[0.06] px-4 pb-2"
            @pointerdown="alPresionar"
            @pointermove="alMover"
            @pointerup="alSoltar"
            @pointercancel="alSoltar"
          >
            <div class="md:hidden mx-auto mt-2 h-1 w-10 rounded-full bg-white/20"></div>
            <div class="flex items-center gap-2 h-12">
              <button v-if="volver" type="button" class="boton-icono -ml-2" aria-label="Volver" @click="emit('volver')">
                <i class="fa-solid fa-arrow-left"></i>
              </button>
              <h2 class="flex-1 min-w-0 truncate font-display text-[17px] font-bold text-white">{{ titulo }}</h2>
              <button v-if="!bloqueada" type="button" class="boton-icono -mr-2" aria-label="Cerrar" @click="cerrar">
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
          </header>
          <div class="flex-1 min-h-0 overflow-y-auto overscroll-contain flex flex-col pb-[env(safe-area-inset-bottom)]">
            <slot />
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.hoja-panel { background: rgba(15, 23, 42, 0.92); }
.boton-icono {
  @apply w-11 h-11 shrink-0 rounded-xl flex items-center justify-center text-slate-300 hover:text-white hover:bg-white/10 transition-colors;
}
.hoja-enter-active, .hoja-leave-active { transition: opacity 260ms; }
.hoja-leave-active { pointer-events: none; }
.hoja-enter-active .hoja-fondo, .hoja-leave-active .hoja-fondo { transition: opacity 260ms; }
.hoja-enter-active .hoja-panel { transition: transform 320ms cubic-bezier(0.16, 1, 0.3, 1), opacity 200ms; }
.hoja-leave-active .hoja-panel { transition: transform 200ms ease-in, opacity 200ms; }
.hoja-enter-from .hoja-fondo, .hoja-leave-to .hoja-fondo { opacity: 0; }
.hoja-enter-from .hoja-panel, .hoja-leave-to .hoja-panel { transform: translateY(100%); }
@media (min-width: 768px) {
  .hoja-enter-from .hoja-panel, .hoja-leave-to .hoja-panel { transform: translateY(16px) scale(0.98); opacity: 0; }
}
</style>
