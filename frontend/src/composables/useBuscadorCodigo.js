import { nextTick, onUnmounted, ref } from 'vue'

// Botón calculadora de los buscadores de producto: enfoca el campo, selecciona
// lo escrito y abre el teclado numérico (inputmode="numeric") para tipear el
// código interno. Se apaga tocándolo de nuevo, al salir del campo o al cerrar
// el teclado.
// El botón necesita @mousedown.prevent: si le saca el foco al campo, el modo se
// apaga antes del click y el toque lo vuelve a encender.
export function useBuscadorCodigo() {
  const campo = ref(null)
  const modoNumerico = ref(false)
  let cambiandoModo = false
  let dejarDeVigilar = null

  // "Atrás" de Android cierra el teclado sin sacar el foco ni avisar: lo único
  // que cambia es el alto visible de la pantalla.
  function vigilarTeclado() {
    dejarDeVigilar?.()
    const vv = window.visualViewport
    if (!vv) return
    const alto = () => vv.height * vv.scale
    const ALTO_TECLADO = 120 // más que la barra del navegador, menos que un teclado
    let ancho = window.innerWidth
    let minimo = alto()
    let espera = null
    const alCambiar = () => {
      clearTimeout(espera)
      if (window.innerWidth !== ancho) { // giró el teléfono
        ancho = window.innerWidth
        minimo = alto()
        return
      }
      minimo = Math.min(minimo, alto())
      if (alto() - minimo < ALTO_TECLADO) return
      // Al pasar del teclado común al numérico puede cerrarse un instante.
      espera = setTimeout(() => {
        if (alto() - minimo >= ALTO_TECLADO) apagar()
      }, 250)
    }
    vv.addEventListener('resize', alCambiar)
    dejarDeVigilar = () => {
      clearTimeout(espera)
      vv.removeEventListener('resize', alCambiar)
      dejarDeVigilar = null
    }
  }

  async function buscarPorCodigo() {
    const el = campo.value
    if (!el) return
    cambiandoModo = true
    if (document.activeElement === el) el.blur()
    modoNumerico.value = true
    vigilarTeclado()
    await nextTick()
    el.focus()
    if (el.value) el.select()
    cambiandoModo = false
  }

  // Sale del campo: se cierra el teclado y el próximo toque abre el común.
  function apagar() {
    limpiarCampo()
    campo.value?.blur()
  }

  function alternarNumerico() {
    if (modoNumerico.value) apagar()
    else buscarPorCodigo()
  }

  function alSalirCampo() {
    if (cambiandoModo) return
    limpiarCampo()
  }

  function limpiarCampo() {
    modoNumerico.value = false
    dejarDeVigilar?.()
  }

  onUnmounted(() => dejarDeVigilar?.())

  return { campo, modoNumerico, alternarNumerico, alSalirCampo, limpiarCampo }
}
