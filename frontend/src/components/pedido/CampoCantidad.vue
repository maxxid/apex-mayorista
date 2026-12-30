<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'

// Cantidad que se escribe con el teclado del teléfono. Mientras se escribe manda
// el texto propio: con `:value="cantidad"` directo, cualquier redibujo de la
// pantalla volvía a poner el número anterior a mitad de la escritura.
const props = defineProps({
  valor: { type: Number, required: true },
  etiqueta: { type: String, required: true },
  // Guarda en cada pausa, sin esperar a salir del campo. En la lista no: ahí 15
  // unidades de un bulto combinable pasan a verse como 1 bulto y 3 sueltas.
  enVivo: { type: Boolean, default: false },
})
const emit = defineEmits(['cambiar'])

const campo = ref(null)
const texto = ref(null) // null: no se está escribiendo

const formato = (n) => (Number(n) || 0).toLocaleString('es-AR', { maximumFractionDigits: 2, useGrouping: false })

let pausa = null

function leer() {
  const escrito = (texto.value ?? '').trim()
  const n = Number(escrito.replace(',', '.'))
  return escrito && Number.isFinite(n) && n >= 0 ? n : null
}
function escribir(e) {
  texto.value = e.target.value
  clearTimeout(pausa)
  // Un 0 a medio escribir (0,5) no puede borrar el renglón.
  if (props.enVivo) pausa = setTimeout(() => {
    const n = leer()
    if (n > 0 && n !== props.valor) emit('cambiar', n)
  }, 700)
}
function guardar() {
  clearTimeout(pausa)
  const n = leer()
  texto.value = null
  if (n !== null && n !== props.valor) emit('cambiar', n)
}
function cancelar(e) {
  clearTimeout(pausa)
  texto.value = null
  e.target.blur()
}

watch(() => props.valor, () => {
  if (texto.value !== null || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  campo.value?.animate(
    [{ transform: 'scale(1.5)' }, { transform: 'scale(1)' }],
    { duration: 280, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' },
  )
})

// Se cerró la hoja con el número a medio confirmar: vale igual.
onBeforeUnmount(guardar)
</script>

<template>
  <input
    ref="campo"
    :value="texto ?? formato(valor)"
    type="text" inputmode="decimal" enterkeyhint="done" autocomplete="off" maxlength="8"
    :aria-label="etiqueta"
    class="campo"
    @focus="$event.target.select()"
    @input="escribir"
    @keydown.enter.prevent="$event.target.blur()"
    @keydown.esc.stop="cancelar"
    @blur="guardar"
  />
</template>

<style scoped>
/* 16px o más: con menos, el iPhone agranda toda la pantalla al tocarlo. */
.campo { @apply bg-transparent border-0 p-0 text-center text-[17px] font-extrabold tabular-nums rounded-lg; font-family: 'Plus Jakarta Sans', Inter, sans-serif; color: inherit; }
</style>
