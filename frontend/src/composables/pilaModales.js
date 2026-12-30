// Ventanas abiertas, de la de abajo a la de arriba. Escape y Tab son solo de la de
// arriba, y la página vuelve a scrollear recién cuando se cierra la última.
const pila = []

function actualizarScroll() {
  document.body.classList.toggle('overflow-hidden', pila.length > 0)
}

export function apilar(id) {
  if (!pila.includes(id)) pila.push(id)
  actualizarScroll()
}

export function desapilar(id) {
  const i = pila.indexOf(id)
  if (i === -1) return
  pila.splice(i, 1)
  actualizarScroll()
}

export function esLaDeArriba(id) {
  return pila[pila.length - 1] === id
}
