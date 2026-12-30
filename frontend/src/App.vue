<script setup>
import { ref, watch, onMounted, onUnmounted, computed, provide } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { useCajaStore } from '@/stores/caja'
import { useNotificacionesStore } from '@/stores/notificaciones'
import { useCalculadoraStore } from '@/stores/calculadora'
import { POS_HABILITADO, CALCULADORA_HABILITADA } from '@/config/features'
import { pageLoading, fallaCarga, reintentarCarga } from '@/router'
import router from '@/router'
import api from '@/services/api'
import TheSidebar from '@/components/layout/TheSidebar.vue'
import TheHeader from '@/components/layout/TheHeader.vue'
import TheFooter from '@/components/layout/TheFooter.vue'
import TheBottomNav from '@/components/layout/TheBottomNav.vue'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import ToastContainer from '@/components/layout/ToastContainer.vue'
import CommandPalette from '@/components/layout/CommandPalette.vue'
import OfflineIndicator from '@/components/layout/OfflineIndicator.vue'
import KeyboardShortcutsModal from '@/components/layout/KeyboardShortcutsModal.vue'
import CalculadoraFlotante from '@/components/caja/CalculadoraFlotante.vue'

const auth = useAuthStore()
const toast = useToastStore()
const cajaStore = useCajaStore()
const notificacionesStore = useNotificacionesStore()

const apiMode = ref('real')
const apiBaseUrl = ref('')
const apiLogs = ref([])
const commandPaletteOpen = ref(false)
const networkActive = ref(false)
const shortcutsModalOpen = ref(false)
const menuAbierto = ref(false)
const swUpdateDisponible = ref(false)
const rutasListas = ref(false)
const transicionPagina = ref({})
const esMovil = ref(typeof window !== 'undefined' ? window.matchMedia('(max-width: 767px)').matches : false)
let mediaQueryMovil = null
let networkTimeout = null
let lastTokenCheck = 0
let swRegistro = null
let recargandoPorActualizacion = false
let swFallbackTimer = null
let ultimoChequeoSw = 0

const TOKEN_RECHECK_MS = 5 * 60 * 1000
const SW_RECHECK_MS = 30 * 60 * 1000

const globalShortcuts = [
  { key: 'Ctrl+K', description: 'Abrir búsqueda global' },
  ...(POS_HABILITADO ? [{ key: 'F2', description: 'Ir al POS de Ventas' }] : []),
  { key: '?', description: 'Ver atajos de teclado' },
  { key: 'Esc', description: 'Cerrar modales / búsqueda' }
]

const TRANSICION_COMPLETA = {
  enterFromClass: 'opacity-0 translate-y-3 scale-[0.995]',
  enterToClass: 'opacity-100 translate-y-0 scale-100',
  leaveFromClass: 'opacity-100 translate-y-0 scale-100',
  leaveToClass: 'opacity-0 -translate-y-2 scale-[0.995]',
}
// Un transform en el contenedor desacomoda las vistas a pantalla completa (fixed).
const TRANSICION_OPACIDAD = {
  enterFromClass: 'opacity-0',
  enterToClass: 'opacity-100',
  leaveFromClass: 'opacity-100',
  leaveToClass: 'opacity-0',
}

const calculadoraStore = useCalculadoraStore()

const mostrarCalculadora = computed(() => {
  // Desactivada por ahora (faltan detalles); reactivar con CALCULADORA_HABILITADA.
  if (!CALCULADORA_HABILITADA) return false
  // Nunca en login / pantallas públicas ni antes de autenticarse.
  if (!auth.authenticated) return false
  const current = router.currentRoute.value
  if (current.meta?.guest) return false
  const alcance = calculadoraStore.alcance
  const ruta = current.name
  if (alcance === 'global') return true
  if (alcance === 'pos-productos') return ['pos', 'products'].includes(ruta)
  return false
})

// Las pantallas `bare` (Autoventa) van full-screen en mobile. Si la ruta pide
// `shellOnDesktop`, en escritorio se muestran dentro del shell (sidebar/header).
const usarShell = computed(() => {
  const r = router.currentRoute.value
  if (!r.meta?.bare) return true
  return Boolean(r.meta.shellOnDesktop) && !esMovil.value
})

// Las pantallas que lo piden usan todo el alto del celular: sin barra superior,
// con su propio botón para abrir el menú lateral.
const ocultarBarra = computed(() => esMovil.value && Boolean(router.currentRoute.value.meta?.sinBarraMovil))
provide('abrirMenu', () => { menuAbierto.value = true })

watch([() => router.currentRoute.value.fullPath, usarShell], () => {
  transicionPagina.value = usarShell.value ? TRANSICION_COMPLETA : TRANSICION_OPACIDAD
}, { immediate: true, flush: 'sync' })

function onMediaQueryMovil(e) {
  esMovil.value = e.matches
}

function toggleApiMode(mode) {
  apiMode.value = mode
  toast.info(`Modo: ${mode === 'real' ? 'API FastAPI Real' : 'Simulador Offline'}`)
}

function handleNavigate() {}

function openCommandPalette() {
  commandPaletteOpen.value = true
}

function onKeydown(e) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    commandPaletteOpen.value = true
  }
  if (e.key === 'F2' && auth.authenticated && POS_HABILITADO) {
    e.preventDefault()
    router.push('/pos')
  }
  if (e.key === '?' && auth.authenticated) {
    e.preventDefault()
    shortcutsModalOpen.value = true
  }
}

function bumpNetwork() {
  networkActive.value = true
  clearTimeout(networkTimeout)
  networkTimeout = setTimeout(() => { networkActive.value = false }, 400)
}

function syncCatalogoSilently() {
  const lastSync = localStorage.getItem('catalogo_last_sync')
  const hour = 60 * 60 * 1000
  if (lastSync && Date.now() - Number(lastSync) < hour) return
  api.post('/api/catalogo/descargar').then(() => {
    localStorage.setItem('catalogo_last_sync', String(Date.now()))
  }).catch(() => {})
}

// El token vence a las 20 h; sin esto la app seguía "logueada" en memoria
// y todas las llamadas fallaban 401 en silencio hasta un hard refresh.
function onSessionExpired() {
  if (!auth.authenticated) return
  auth.logout()
  toast.warning('Sesión expirada, volvé a iniciar sesión')
  const redirect = router.currentRoute.value.fullPath
  router.push({ path: '/login', query: redirect === '/login' ? {} : { redirect } })
}

// Al volver a la pestaña (p. ej. después de un rato en otra), revalidamos
// el token contra el backend. Throttle de 5 min para no llamar en cada
// ida y vuelta chica.
async function revalidarTokenSilencioso() {
  if (!auth.authenticated) return
  const ahora = Date.now()
  if (ahora - lastTokenCheck < TOKEN_RECHECK_MS) return
  lastTokenCheck = ahora
  try {
    await api.get('/api/auth/me')
  } catch { /* el 401 ya dispara onSessionExpired vía api.js */ }
}

// Volvió la internet: se vuelve a preguntar licencia y token al servidor, así
// sale el modo offline y se ve si algo cambió mientras estuvimos caídos.
function onOnline() {
  auth.revalidar()
}

function onVisibilityChange() {
  if (document.visibilityState === 'visible') {
    revalidarTokenSilencioso()
    revisarActualizacionSw()
  }
}

// ── Service worker: aviso de versión nueva ──────────────────────────────
// El SW nuevo instala y queda esperando (no hace skipWaiting solo). Antes, al
// abrir la app después de un deploy, el SW se instalaba a los pocos segundos,
// tomaba el control y recargaba la página sola en medio de lo que se estaba
// haciendo. Ahora se muestra un aviso chico y la recarga ocurre solo si la
// persona toca "Actualizar" (o al próximo arranque, si la app estaba cerrada).
function mostrarAvisoActualizacion() {
  swUpdateDisponible.value = true
}

function aplicarActualizacion() {
  const waiting = swRegistro?.waiting
  swUpdateDisponible.value = false
  if (!waiting) {
    window.location.reload()
    return
  }
  recargandoPorActualizacion = true
  waiting.postMessage('SKIP_WAITING')
  // Red de seguridad: si no llega controllerchange, recargamos igual.
  swFallbackTimer = setTimeout(() => {
    if (recargandoPorActualizacion) window.location.reload()
  }, 2500)
}

function descartarActualizacion() {
  swUpdateDisponible.value = false
}

function revisarActualizacionSw() {
  if (!swRegistro) return
  if (swRegistro.waiting) mostrarAvisoActualizacion()
  const ahora = Date.now()
  if (ahora - ultimoChequeoSw < SW_RECHECK_MS) return
  ultimoChequeoSw = ahora
  swRegistro.update().catch(() => {})
}

function configurarServiceWorker() {
  if (!('serviceWorker' in navigator)) return
  const yaHabiaController = !!navigator.serviceWorker.controller
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (recargandoPorActualizacion) {
      recargandoPorActualizacion = false
      clearTimeout(swFallbackTimer)
      window.location.reload()
      return
    }
    // Otra pestaña activó la versión nueva: ofrecer recargar sin interrumpir.
    if (yaHabiaController) mostrarAvisoActualizacion()
  })
  navigator.serviceWorker.ready.then((reg) => {
    swRegistro = reg
    if (reg.waiting && navigator.serviceWorker.controller) mostrarAvisoActualizacion()
    reg.addEventListener('updatefound', () => {
      const nuevo = reg.installing
      if (!nuevo) return
      nuevo.addEventListener('statechange', () => {
        // "installed" con un SW ya controlando = versión nueva esperando.
        if (nuevo.state === 'installed' && navigator.serviceWorker.controller) {
          mostrarAvisoActualizacion()
        }
      })
    })
  })
}

watch(() => router.currentRoute.value.fullPath, () => { menuAbierto.value = false })

// Con la app ya abierta no se tapa la pantalla: alcanza con avisar.
watch(fallaCarga, (motivo) => {
  if (!motivo || !rutasListas.value) return
  toast.warning(motivo === 'sin-red'
    ? 'Esa pantalla no está guardada en este equipo. Abrila cuando tengas señal.'
    : 'No se pudo abrir esa pantalla. Cerrá la app y volvé a abrirla.')
  fallaCarga.value = ''
})

watch(() => auth.authenticated, (val) => {
  if (val) {
    cajaStore.fetchEstado()
    notificacionesStore.fetch()
    syncCatalogoSilently()
  }
})

onMounted(async () => {
  mediaQueryMovil = window.matchMedia('(max-width: 767px)')
  esMovil.value = mediaQueryMovil.matches
  mediaQueryMovil.addEventListener('change', onMediaQueryMovil)
  window.addEventListener('keydown', onKeydown)
  // Hook global de red
  const origFetch = window.fetch
  window.fetch = async function (...args) {
    bumpNetwork()
    return origFetch.apply(this, args)
  }
  window.addEventListener('apex:session-expired', onSessionExpired)
  window.addEventListener('online', onOnline)
  document.addEventListener('visibilitychange', onVisibilityChange)
  configurarServiceWorker()
  await auth.ensureInitialized()
  try {
    await router.isReady()
  } catch (e) {
    // router.onError ya decidió: recargar o mostrar el aviso con "Reintentar".
    console.warn('No se pudo abrir la primera pantalla', e)
    return
  }
  rutasListas.value = true
  if (auth.authenticated) {
    cajaStore.fetchEstado()
    notificacionesStore.fetch()
    syncCatalogoSilently()
  }
})

onUnmounted(() => {
  if (mediaQueryMovil) mediaQueryMovil.removeEventListener('change', onMediaQueryMovil)
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('apex:session-expired', onSessionExpired)
  window.removeEventListener('online', onOnline)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  clearTimeout(networkTimeout)
  clearTimeout(swFallbackTimer)
})
</script>

<template>
  <div class="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 transition-colors duration-300">
    <ToastContainer />
    <OfflineIndicator />
    <ConfirmDialog />
    <CommandPalette v-model="commandPaletteOpen" @help="shortcutsModalOpen = true" />
    <KeyboardShortcutsModal v-model="shortcutsModalOpen" :global-shortcuts="globalShortcuts" />

    <Transition
      enter-active-class="transition duration-300 ease-out-expo"
      enter-from-class="opacity-0 -translate-y-1"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 -translate-y-1"
    >
      <div v-if="pageLoading" class="fixed top-0 left-0 right-0 z-[100] h-0.5 bg-brand-100 dark:bg-brand-900/30 overflow-hidden">
        <div class="h-full bg-brand-600 animate-loading-bar rounded-full"></div>
      </div>
    </Transition>

    <Transition
      enter-active-class="transition duration-300 ease-out-expo"
      enter-from-class="opacity-0 scale-[0.98]"
      enter-to-class="opacity-100 scale-100"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100 scale-100"
      leave-to-class="opacity-0 scale-[0.98]"
      mode="out-in"
    >
      <!-- Loading inicial mientras verifica licencia -->
      <div v-if="auth.initializing || !rutasListas" key="loading" class="fixed inset-0 bg-slate-950 z-50 flex items-center justify-center">
        <div v-if="fallaCarga" role="alert" class="flex flex-col items-center gap-4 px-6 max-w-xs text-center">
          <i :class="['fa-solid text-brand-500 text-4xl', fallaCarga === 'sin-red' ? 'fa-wifi' : 'fa-arrows-rotate']"></i>
          <p class="text-white font-bold">{{ fallaCarga === 'sin-red' ? 'Sin señal' : 'Hay que actualizar la app' }}</p>
          <p class="text-slate-400 text-sm">
            {{ fallaCarga === 'sin-red'
              ? 'Esta pantalla no está guardada en este equipo. Probá de nuevo cuando tengas señal.'
              : 'Quedó una versión vieja guardada en este equipo. Lo que tengas pendiente de enviar no se borra.' }}
          </p>
          <button
            type="button"
            class="min-h-[44px] px-6 rounded-xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
            @click="reintentarCarga"
          >{{ fallaCarga === 'sin-red' ? 'Reintentar' : 'Actualizar' }}</button>
        </div>
        <div v-else class="flex flex-col items-center gap-4">
          <i class="fa-solid fa-cubes-stacked text-brand-500 text-4xl animate-pulse"></i>
          <span class="text-slate-400 text-sm">Verificando...</span>
        </div>
      </div>

      <div v-else-if="!auth.authenticated" key="login" class="fixed inset-0 bg-slate-950 z-50 overflow-y-auto">
        <div class="min-h-full flex items-center justify-center p-4 py-8">
          <router-view v-slot="{ Component }">
            <component :is="Component" />
          </router-view>
        </div>
      </div>

      <!-- <Transition> admite un solo hijo. Con `contents` el div no genera caja: no
           altera el layout ni pasa a ser el contenedor de lo que es `fixed`. -->
      <div v-else key="app" class="contents">
        <div v-if="!usarShell" class="flex-1 flex flex-col w-full min-h-screen">
          <router-view v-slot="{ Component, route }">
            <Transition
              name="page"
              mode="out-in"
              v-bind="transicionPagina"
              enter-active-class="transition duration-250 ease-out-expo"
              leave-active-class="transition duration-150 ease-in"
            >
              <div :key="route.fullPath">
                <component :is="Component" />
              </div>
            </Transition>
          </router-view>
        </div>
        <div v-else class="flex-1 flex w-full min-h-screen">
          <TheSidebar
            :mobile-open="menuAbierto"
            @navigate="handleNavigate"
            @close-mobile="menuAbierto = false"
          />
          <!-- Sin barra móvil la pantalla fija su propio encabezado: `clip` no corta el sticky. -->
          <main class="flex-1 flex flex-col min-w-0" :class="ocultarBarra ? 'overflow-clip' : 'overflow-hidden'">
            <TheHeader
              v-if="!ocultarBarra"
              :api-mode="apiMode"
              :network-active="networkActive"
              @toggle-api-mode="toggleApiMode"
              @open-command-palette="openCommandPalette"
              @toggle-menu="menuAbierto = !menuAbierto"
            />
            <div class="flex-1 relative scroll-smooth" :class="ocultarBarra ? '' : 'overflow-y-auto'">
              <div class="p-4 md:p-6 lg:p-8 pt-2 pb-24 md:pb-8">
              <router-view v-slot="{ Component, route }">
                <Transition
                  name="page"
                  mode="out-in"
                  v-bind="transicionPagina"
                  enter-active-class="transition duration-250 ease-out-expo"
                  leave-active-class="transition duration-150 ease-in"
                >
                  <div :key="route.fullPath">
                    <component :is="Component" />
                  </div>
                </Transition>
              </router-view>
              </div>
            </div>
            <div class="hidden md:block">
              <TheFooter :api-mode="apiMode" :api-base-url="apiBaseUrl" :logs="apiLogs" />
            </div>
          </main>
        </div>
      </div>
    </Transition>

    <TheBottomNav v-if="!$route.meta.bare" />

    <!-- Calculadora Flotante - Condicional según settings -->
    <CalculadoraFlotante v-if="mostrarCalculadora" />

    <!-- Aviso de versión nueva del service worker (no recarga sola) -->
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 translate-y-2"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0 translate-y-2"
    >
      <div
        v-if="swUpdateDisponible"
        role="status"
        class="fixed bottom-[calc(1rem+env(safe-area-inset-bottom))] left-1/2 -translate-x-1/2 z-[150] flex items-center gap-2 pl-3.5 pr-2 py-2 rounded-2xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xl border border-white/10 dark:border-slate-900/10 max-w-[calc(100vw-1.5rem)]"
      >
        <i class="fa-solid fa-arrows-rotate text-[11px] opacity-70"></i>
        <span class="text-xs font-bold whitespace-nowrap">Nueva versión disponible</span>
        <button
          type="button"
          class="px-2.5 py-1.5 rounded-xl bg-brand-600 text-white text-[11px] font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 whitespace-nowrap"
          @click="aplicarActualizacion"
        >Actualizar</button>
        <button
          type="button"
          aria-label="Descartar aviso de actualización"
          class="w-7 h-7 rounded-xl flex items-center justify-center opacity-60 hover:opacity-100 hover:bg-white/10 dark:hover:bg-slate-900/10 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50"
          @click="descartarActualizacion"
        >
          <i class="fa-solid fa-xmark text-[11px]"></i>
        </button>
      </div>
    </Transition>
  </div>
</template>
