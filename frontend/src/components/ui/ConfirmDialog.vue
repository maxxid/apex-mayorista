<script setup>
import { ref, watch, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { pedido, responder } from '@/composables/useConfirmar'
import { apilar, desapilar } from '@/composables/pilaModales'
import BaseButton from './BaseButton.vue'

const PILA = Symbol('confirmar')
const route = useRoute()
const panel = ref(null)
let focoPrevio = null

// En captura y sobre window: mientras está abierto, ni los atajos de la pantalla ni el
// lector de códigos reciben teclas, igual que con el confirm() del navegador.
function alTeclear(e) {
  e.stopImmediatePropagation()
  if (e.key === 'Escape') {
    e.preventDefault()
    responder(false)
    return
  }
  // Enter sostenido: abrió el diálogo y seguiría de largo aceptándolo.
  if (e.repeat && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault()
    return
  }
  const botones = [...(panel.value?.querySelectorAll('button') || [])]
  const actual = botones.indexOf(document.activeElement)
  if (e.key === 'Tab' && botones.length) {
    e.preventDefault()
    botones[(actual + (e.shiftKey ? -1 : 1) + botones.length) % botones.length].focus()
  } else if (actual === -1 && e.key !== 'Tab') {
    e.preventDefault()
  }
}

function enfocar() {
  panel.value?.querySelector(pedido.peligro ? '[data-cancelar]' : '[data-aceptar]')?.focus()
}

// El POS devuelve el foco solo al buscador: mientras se pregunta, se queda acá.
function alCambiarFoco(e) {
  if (panel.value && !panel.value.contains(e.target)) enfocar()
}

watch(() => pedido.abierto, abierto => {
  if (abierto) {
    focoPrevio = document.activeElement
    apilar(PILA)
    window.addEventListener('keydown', alTeclear, true)
    document.addEventListener('focusin', alCambiarFoco)
  } else {
    desapilar(PILA)
    window.removeEventListener('keydown', alTeclear, true)
    document.removeEventListener('focusin', alCambiarFoco)
    if (focoPrevio?.isConnected) focoPrevio.focus({ preventScroll: true })
    focoPrevio = null
  }
}, { flush: 'sync' })

// Con el diálogo ya dibujado. Mira también el título: dos preguntas seguidas no lo cierran.
watch(() => [pedido.abierto, pedido.titulo], () => { if (pedido.abierto) enfocar() }, { flush: 'post' })

watch(() => route.fullPath, () => { if (pedido.abierto) responder(false) })

onUnmounted(() => { if (pedido.abierto) responder(false) })
</script>

<template>
  <Teleport to="body">
    <Transition name="ventana">
      <div
        v-if="pedido.abierto"
        class="fixed inset-0 z-[95] flex items-end sm:items-center justify-center p-3 sm:p-6 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
      >
        <div class="absolute inset-0 bg-slate-950/50" @click="responder(false)"></div>
        <section
          ref="panel"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="confirmar-titulo"
          aria-describedby="confirmar-cuerpo"
          class="ventana-panel relative w-full max-w-md max-h-[85dvh] flex flex-col rounded-2xl bg-white dark:bg-slate-900 shadow-2xl"
        >
          <div id="confirmar-cuerpo" class="p-5 sm:p-6 overflow-y-auto">
            <h2 id="confirmar-titulo" class="text-lg font-semibold text-slate-900 dark:text-white break-words">{{ pedido.titulo }}</h2>
            <dl
              v-if="pedido.detalle.length"
              class="mt-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 divide-y divide-slate-200/70 dark:divide-slate-700/60 px-4"
            >
              <div v-for="(d, i) in pedido.detalle" :key="i" class="flex items-baseline justify-between gap-4 py-2.5 text-sm">
                <dt class="min-w-0 break-words font-medium text-slate-800 dark:text-slate-100">{{ d.etiqueta }}</dt>
                <dd v-if="d.valor" class="text-right text-slate-600 dark:text-slate-300">{{ d.valor }}</dd>
              </div>
            </dl>
            <p v-if="pedido.texto" class="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{{ pedido.texto }}</p>
          </div>
          <div class="shrink-0 flex flex-col-reverse sm:flex-row sm:justify-end gap-2 px-5 sm:px-6 pb-5 sm:pb-6">
            <BaseButton data-cancelar variant="secondary" @click="responder(false)">{{ pedido.cancelar }}</BaseButton>
            <BaseButton
              data-aceptar
              variant="primary"
              :class="pedido.peligro ? '!bg-red-600 hover:!bg-red-700 !shadow-none' : ''"
              @click="responder(true)"
            >{{ pedido.aceptar }}</BaseButton>
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>
