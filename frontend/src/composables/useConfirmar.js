import { reactive } from 'vue'

// Reemplaza al confirm() del navegador. Lo dibuja ConfirmDialog, montado una sola vez en App.
export const pedido = reactive({
  abierto: false,
  titulo: '',
  texto: '',
  detalle: [], // [{ etiqueta, valor }]
  aceptar: 'Aceptar',
  cancelar: 'Cancelar',
  peligro: false, // borra o pierde algo: botón rojo y el foco arranca en cancelar
})

let resolver = null

export function responder(valor) {
  pedido.abierto = false
  const r = resolver
  resolver = null
  r?.(valor)
}

/** Devuelve una promesa: true si se aceptó, false si se canceló. */
export function confirmar(opciones) {
  responder(false)
  Object.assign(pedido, {
    texto: '', detalle: [], aceptar: 'Aceptar', cancelar: 'Cancelar', peligro: false,
    ...opciones,
    abierto: true,
  })
  return new Promise(r => { resolver = r })
}
