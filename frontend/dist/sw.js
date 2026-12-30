// El placeholder lo stampa scripts/postbuild.cjs en dist/ con el commit:
// así cada deploy cambia los bytes del SW y el browser lo instala solo
// (limpia los caches viejos en activate y deja de servir un index.html
// obsoleto que pedía chunks hasheados que ya no existen).
const CACHE_VERSION = 'apex-erp-65214c99'
const STATIC_CACHE = `${CACHE_VERSION}-static`
const DATA_CACHE = `${CACHE_VERSION}-data`

const STATIC_ASSETS = [
  '/app/',
  '/app/index.html',
  '/app/manifest.json',
  '/app/icons/icon-180.png',
  '/app/icons/icon-192.png',
  '/app/icons/icon-512.png'
]

const CACHEABLE_API_PATTERNS = [
  /\/api\/productos/,
  /\/api\/clientes/,
  /\/api\/categorias/,
  /\/api\/catalogo\/estado/,
  /\/api\/proveedores/,
  /\/api\/lotes/,
  /\/api\/config\/ajustes/,
]

// El estado de la caja queda FUERA de esta lista a propósito. Sin red, el
// service worker devuelve la última respuesta que le quedó guardada —la de
// cuando la caja estaba cerrada—, `fetchEstado` la toma como verdad, la pisa
// por encima del estado local (que sí sabe que la caja se abrió sin conexión),
// la vuelve a guardar y hasta reactiva el refresco: probado el 19/10, refrescar
// la página sin internet mostraba "CAJA CERRADA" con la caja abierta.
// Ese estado ya vive en `apex-caja-estado` (localStorage), que además sabe de
// cuándo es. Acá lo que tiene que pasar es que el pedido falle, el store guarde
// lo que sabe y el refresco se pause.

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(STATIC_ASSETS))
  )
  // Sin skipWaiting(): la versión nueva queda esperando y la app muestra el
  // aviso "Nueva versión disponible" en vez de recargarse sola a los pocos
  // segundos de abrirla (antes se perdía lo que se estaba haciendo). El botón
  // "Actualizar" manda SKIP_WAITING; si no hay ninguna app abierta, el
  // navegador activa la nueva versión solo al cerrar la última pestaña.
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k.startsWith('apex-erp-') && k !== STATIC_CACHE && k !== DATA_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  )
  self.clients.claim()
})

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)

  if (url.pathname.startsWith('/api/')) {
    if (event.request.method !== 'GET') return

    const isCacheable = CACHEABLE_API_PATTERNS.some((pattern) => pattern.test(url.pathname))

    if (isCacheable) {
      event.respondWith(
        caches.open(DATA_CACHE).then((cache) =>
          fetch(event.request)
            .then((response) => {
              if (response && response.status === 200) {
                const clone = response.clone()
                cache.put(event.request, clone)
              }
              return response
            })
            .catch(() => cache.match(event.request))
        )
      )
      return
    }
    return
  }

  if (event.request.method !== 'GET') return

  // Shell (navegación e index.html): network-first. Un deploy nuevo tiene
  // que llegar apenas se publique; si no, el index.html cacheado seguía
  // referenciando chunks hasheados borrados del server y la app se trababa.
  if (event.request.mode === 'navigate' || url.pathname === '/app/' || url.pathname === '/app/index.html') {
    event.respondWith(
      // no-cache: que el navegador no conteste con una página vieja guardada.
      fetch(event.request.url, { cache: 'no-cache', credentials: 'same-origin', redirect: 'manual' })
        .then((response) => {
          if (response && response.status === 200) {
            const clone = response.clone()
            caches.open(STATIC_CACHE).then((cache) => cache.put('/app/index.html', clone))
          }
          return response
        })
        .catch(() => caches.match('/app/index.html'))
    )
    return
  }

  // Assets hasheados (inmutables): cache-first con revalidación en background.
  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) {
        fetch(event.request)
          .then((response) => {
            if (response && response.status === 200) {
              const clone = response.clone()
              caches.open(STATIC_CACHE).then((cache) => cache.put(event.request, clone))
            }
          })
          .catch(() => {})
        return cached
      }

      return fetch(event.request).then((response) => {
        if (response && response.status === 200) {
          const clone = response.clone()
          caches.open(STATIC_CACHE).then((cache) => cache.put(event.request, clone))
        }
        return response
      })
    })
  )
})

// La app avisa cuando la persona toca "Actualizar" en el aviso de versión nueva.
self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting()
})