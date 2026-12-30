import { nextTick, ref } from 'vue'

// Botón calculadora de los buscadores de producto: enfoca el campo, selecciona
// lo escrito y abre el teclado numérico (inputmode="numeric") para tipear el
// código interno. Al salir del campo vuelve al modo búsqueda normal.
export function useBuscadorCodigo() {
  const campo = ref(null)
  const modoNumerico = ref(false)
  let cambiandoModo = false

  async function buscarPorCodigo() {
    const el = campo.value
    if (!el) return
    cambiandoModo = true
    if (document.activeElement === el) el.blur()
    modoNumerico.value = true
    await nextTick()
    el.focus()
    if (el.value) el.select()
    cambiandoModo = false
  }

  function alSalirCampo() {
    if (cambiandoModo) return
    modoNumerico.value = false
  }

  function limpiarCampo() {
    modoNumerico.value = false
  }

  return { campo, modoNumerico, buscarPorCodigo, alSalirCampo, limpiarCampo }
}
