<script setup>
import { ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { apilar, desapilar, esLaDeArriba } from '@/composables/pilaModales'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  size: { type: String, default: 'md' }, // sm, md, lg, xl, 2xl, 3xl, 4xl, full
  showClose: { type: Boolean, default: true },
  closeOnOverlay: { type: Boolean, default: true },
  closeOnEsc: { type: Boolean, default: true },
  persistent: { type: Boolean, default: false },
  padding: { type: Boolean, default: true },
  hideFooter: { type: Boolean, default: false },
  fullMobile: { type: Boolean, default: false } // pantalla completa en el celular
})

const emit = defineEmits(['update:modelValue', 'close', 'open'])

const modalRef = ref(null)
const overlayRef = ref(null)
const PILA = Symbol('ventana')
let focoPrevio = null

const sizeClasses = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
  '2xl': 'max-w-2xl',
  '3xl': 'max-w-3xl',
  '4xl': 'max-w-4xl',
  full: 'max-w-full mx-4'
}[props.size]

function close() {
  if (props.persistent) return
  emit('update:modelValue', false)
  emit('close')
}

function onOverlayClick(e) {
  if (props.closeOnOverlay && e.target === overlayRef.value) close()
}

function onKeydown(e) {
  if (!esLaDeArriba(PILA)) return
  if (props.closeOnEsc && e.key === 'Escape') {
    e.stopPropagation()
    close()
  }
  if (e.key === 'Tab' && modalRef.value) {
    trapFocus(e)
  }
}

function trapFocus(e) {
  const focusable = modalRef.value.querySelectorAll(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
  )
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault()
    first.focus()
  }
}

watch(() => props.modelValue, async (val) => {
  if (val) {
    focoPrevio = document.activeElement
    apilar(PILA)
    emit('open')
    await nextTick()
    // Si la pantalla ya puso el foco en un campo de adentro, se respeta.
    if (modalRef.value?.contains(document.activeElement)) return
    const focusable = modalRef.value?.querySelector(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    )
    focusable?.focus()
  } else {
    desapilar(PILA)
    // Vuelve a donde estaba, salvo que la pantalla ya lo haya movido. A un campo de
    // texto no: en el celular abriría el teclado.
    const suelto = document.activeElement === document.body || modalRef.value?.contains(document.activeElement)
    if (suelto && focoPrevio?.isConnected && focoPrevio.tagName !== 'INPUT') focoPrevio.focus({ preventScroll: true })
    focoPrevio = null
  }
}, { immediate: true })

onMounted(() => document.addEventListener('keydown', onKeydown))
onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
  desapilar(PILA)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="ventana">
      <div
        v-if="modelValue"
        ref="overlayRef"
        class="fixed inset-0 z-[90] bg-slate-950/40 dark:bg-black/60 backdrop-blur-sm"
        aria-modal="true"
        role="dialog"
        :aria-label="title || undefined"
        @click="onOverlayClick"
      >
        <div
          class="flex items-center justify-center sm:min-h-screen sm:px-4 sm:py-6"
          :class="fullMobile ? '' : 'min-h-screen px-3 py-4'"
        >
          <div
            ref="modalRef"
            class="ventana-panel w-full bg-white dark:bg-slate-900 shadow-2xl border-slate-200/80 dark:border-slate-700/80 outline-none flex flex-col sm:h-auto sm:border sm:rounded-2xl sm:max-h-[calc(100vh-3rem)]"
            :class="[sizeClasses, fullMobile ? 'h-[100dvh]' : 'border rounded-2xl max-h-[calc(100dvh-2rem)]']"
            @click.stop
          >
            <div
              v-if="title || showClose"
              class="flex items-center justify-between px-4 sm:px-6 py-3 sm:py-4 border-b border-slate-100 dark:border-slate-800 shrink-0"
            >
              <h3
                v-if="title"
                class="text-lg font-semibold text-slate-900 dark:text-white"
              >
                {{ title }}
              </h3>
              <button
                v-if="showClose"
                type="button"
                aria-label="Cerrar"
                class="ml-auto w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                @click="close"
              >
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
            <div
              :class="padding ? 'p-4 sm:p-6' : ''"
              class="overflow-y-auto flex-1 min-h-0"
            >
              <slot />
            </div>
            <div
              v-if="$slots.footer && !hideFooter"
              class="px-4 sm:px-6 py-3 sm:py-4 border-t border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/30 shrink-0 sm:rounded-b-2xl"
              :class="fullMobile ? 'pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:pb-4' : 'rounded-b-2xl'"
            >
              <slot name="footer" />
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
