import { onUnmounted, watch } from 'vue'

// Bloqueo de scroll de fondo para sheets/modales de Autoventa.
// Cuenta bloqueos activos para que, si hay un submodal encima de otro
// (ficha -> dirección/cuenta/historial/edición), el fondo recién se libere
// cuando se cierra el último. Bloquea html/body (scroll de ventana en mobile)
// y los contenedores scrolleables del shell (desktop).
let lockCount = 0
let saved = null

function activarBloqueo() {
  if (typeof document === 'undefined' || typeof window === 'undefined') return
  if (saved) return
  const body = document.body
  const html = document.documentElement
  const scrollables = Array.from(
    document.querySelectorAll('#app .overflow-y-auto, #app .overflow-auto')
  ).map(el => ({
    el,
    overflowY: el.style.overflowY,
    overflowX: el.style.overflowX,
    overscrollBehavior: el.style.overscrollBehavior,
  }))
  saved = {
    scrollY: window.scrollY || 0,
    body: {
      overflow: body.style.overflow,
      overscrollBehavior: body.style.overscrollBehavior,
    },
    html: {
      overflow: html.style.overflow,
      overscrollBehavior: html.style.overscrollBehavior,
    },
    scrollables,
  }
  body.style.overflow = 'hidden'
  body.style.overscrollBehavior = 'none'
  html.style.overflow = 'hidden'
  html.style.overscrollBehavior = 'none'
  for (const item of scrollables) {
    item.el.style.overflowY = 'hidden'
    item.el.style.overflowX = 'hidden'
    item.el.style.overscrollBehavior = 'none'
  }
}

function liberarBloqueo() {
  if (!saved) return
  const prev = saved
  saved = null
  if (typeof document === 'undefined' || typeof window === 'undefined') return
  document.body.style.overflow = prev.body.overflow
  document.body.style.overscrollBehavior = prev.body.overscrollBehavior
  document.documentElement.style.overflow = prev.html.overflow
  document.documentElement.style.overscrollBehavior = prev.html.overscrollBehavior
  for (const item of prev.scrollables) {
    if (!item.el) continue
    item.el.style.overflowY = item.overflowY
    item.el.style.overflowX = item.overflowX
    item.el.style.overscrollBehavior = item.overscrollBehavior
  }
  if (Math.abs((window.scrollY || 0) - prev.scrollY) > 1) {
    window.scrollTo(0, prev.scrollY)
  }
}

export function useScrollLock(source) {
  let held = false

  function update(value) {
    const locked = !!value
    if (locked === held) return
    held = locked
    if (locked) {
      lockCount += 1
      if (lockCount === 1) activarBloqueo()
    } else {
      lockCount = Math.max(0, lockCount - 1)
      if (lockCount === 0) liberarBloqueo()
    }
  }

  watch(source, update, { immediate: true })

  onUnmounted(() => {
    if (!held) return
    held = false
    lockCount = Math.max(0, lockCount - 1)
    if (lockCount === 0) liberarBloqueo()
  })
}
