import { watch, onUnmounted } from 'vue'

// Botón "atrás" (Android / navegador) para sheets y modales apilados.
//
// Cada overlay abierto deja una entrada en el historial con la misma URL y una
// marca (__overlayHist = profundidad). Así "atrás" cierra el overlay de arriba
// (el último que se abrió) en vez de salir de la pantalla. Al cerrarlo con la
// X/backdrop se saca también esa entrada con history.back() para que el
// siguiente atrás siga el curso normal.
//
// La pila y el listener de popstate viven a nivel módulo para que componentes
// distintos (por ejemplo Autoventa y la ficha del cliente con sus sub-sheets)
// compartan el mismo orden: un solo "atrás" cierra el overlay más nuevo.
const OVERLAY_KEY = '__overlayHist'
let secuencia = 0
const pila = []        // overlays abiertos, del más antiguo (abajo) al más nuevo (arriba)
let profundidad = 0    // entradas de historial nuestras encima de la ruta actual
let ignorarPop = 0     // popstates que disparó nuestro propio history.back()
let syncPendiente = false
let listenerInstalado = false

function limpiarMarcaEstado() {
  if (typeof window === 'undefined') return
  try {
    const estado = window.history.state
    if (estado && OVERLAY_KEY in estado) {
      const copia = { ...estado }
      delete copia[OVERLAY_KEY]
      window.history.replaceState(copia, '')
    }
  } catch { /* historial no disponible */ }
}

function onPopState(event) {
  if (ignorarPop > 0) {
    ignorarPop -= 1
    if (ignorarPop === 0) programarSync()
    return
  }
  if (!pila.length) return
  const estado = event?.state
  const nueva = Math.max(0, Number((estado && estado[OVERLAY_KEY]) || 0))
  const objetivo = Math.min(nueva, pila.length - 1)
  while (pila.length > objetivo) {
    const entrada = pila.pop()
    try { entrada.cerrar() } catch { /* el overlay ya no está montado */ }
  }
  profundidad = Math.min(profundidad, Math.max(0, pila.length))
}

function instalarListener() {
  if (listenerInstalado || typeof window === 'undefined') return
  listenerInstalado = true
  window.addEventListener('popstate', onPopState)
}

function programarSync() {
  if (syncPendiente) return
  syncPendiente = true
  queueMicrotask(() => {
    syncPendiente = false
    sincronizarHistorial()
  })
}

function sincronizarHistorial() {
  if (typeof window === 'undefined') return
  // Si estamos esperando que el navegador procese un back() nuestro, no
  // empujamos entradas nuevas hasta que llegue su popstate: evita la carrera
  // back()+pushState() en el mismo tick (típico al cerrar un sheet y abrir
  // otro, p. ej. carrito → pantalla de éxito).
  if (ignorarPop > 0) return
  const deseada = pila.length
  if (deseada > profundidad) {
    while (profundidad < deseada) {
      profundidad += 1
      try {
        window.history.pushState(
          { ...(window.history.state || {}), [OVERLAY_KEY]: profundidad },
          ''
        )
      } catch { /* historial no disponible */ }
    }
  } else if (deseada < profundidad) {
    const faltan = profundidad - deseada
    profundidad = deseada
    for (let i = 0; i < faltan; i++) {
      ignorarPop += 1
      try { window.history.back() } catch { ignorarPop -= 1 }
    }
  }
  if (pila.length === 0 && ignorarPop === 0) limpiarMarcaEstado()
}

/**
 * Registra los overlays de un componente para el botón atrás.
 *
 * `fuente` debe devolver un array de `{ key, abierto, cerrar }` con los
 * overlays de ese componente; `cerrar` se llama cuando el usuario presiona
 * atrás con ese overlay arriba (debe cerrarlo, igual que la X).
 */
export function useOverlayHistory(fuente) {
  instalarListener()
  const registros = new Map() // key -> entrada en la pila global
  let previas = []

  function leerOpciones() {
    return (typeof fuente === 'function' ? fuente() : []) || []
  }

  function actualizar() {
    const abiertas = leerOpciones().filter(o => o.abierto)
    const claves = abiertas.map(o => o.key)
    const setClaves = new Set(claves)

    // Overlays de este componente que se cerraron
    for (const key of previas) {
      if (setClaves.has(key)) continue
      const entrada = registros.get(key)
      registros.delete(key)
      if (!entrada) continue
      const idx = pila.indexOf(entrada)
      if (idx !== -1) pila.splice(idx, 1)
    }
    // Overlays que se abrieron; si siguen abiertos se refresca el callback
    for (const opcion of abiertas) {
      const existente = registros.get(opcion.key)
      if (existente) {
        existente.cerrar = () => { opcion.cerrar() }
        continue
      }
      const entrada = { id: ++secuencia, cerrar: () => { opcion.cerrar() } }
      registros.set(opcion.key, entrada)
      pila.push(entrada)
    }
    previas = claves
    programarSync()
  }

  watch(
    () => leerOpciones().filter(o => o.abierto).map(o => o.key).join('|'),
    actualizar,
    { flush: 'sync', immediate: true }
  )

  onUnmounted(() => {
    for (const entrada of registros.values()) {
      const idx = pila.indexOf(entrada)
      if (idx !== -1) pila.splice(idx, 1)
    }
    registros.clear()
    previas = []
    // Si la pantalla se desmonta (cambio de ruta), no llamamos history.back():
    // podría pelear con la navegación en curso. Solo se limpia la marca.
    if (!pila.length) {
      profundidad = 0
      ignorarPop = 0
      limpiarMarcaEstado()
    } else {
      programarSync()
    }
  })
}
