import { createRouter, createWebHistory } from 'vue-router'
import { ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { POS_HABILITADO } from '@/config/features'

export const pageLoading = ref(false)
// '' | 'sin-red' | 'version': por qué no se pudo abrir una pantalla.
export const fallaCarga = ref('')
const FLAG_RECARGA = 'apex-reload-post-deploy'
let loadTimer = null

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { guest: true } },
  { path: '/dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
  { path: '/pos', name: 'pos', component: () => import('@/views/POSView.vue') },
  { path: '/autoventa', name: 'autoventa', component: () => import('@/views/AutoventaView.vue'), meta: { bare: true, mobile: true, shellOnDesktop: true, roles: ['admin', 'preventista'] } },
  { path: '/cobrar', name: 'cobrar', component: () => import('@/views/CobroMovilView.vue'), meta: { bare: true, mobile: true } },
  { path: '/products', name: 'products', component: () => import('@/views/ProductsView.vue') },
  { path: '/grupos-bulto', name: 'grupos-bulto', component: () => import('@/views/GruposBultoView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/etiquetas-precios', name: 'etiquetas-precios', component: () => import('@/views/EtiquetasPreciosView.vue') },
  { path: '/listas-precios', name: 'listas-precios', component: () => import('@/views/ListasPreciosView.vue'), meta: { roles: ['admin'] } },
  { path: '/zonas', name: 'zonas', component: () => import('@/views/ZonasView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/pipeline', name: 'pipeline', component: () => import('@/views/PipelineView.vue'), meta: { roles: ['admin', 'encargado', 'preventista', 'administrativo'] } },
  { path: '/pedidos/nuevo', name: 'pedido-nuevo', component: () => import('@/views/PedidoNuevoView.vue'), meta: { sinBarraMovil: true, roles: ['admin', 'encargado', 'preventista', 'administrativo'] } },
  { path: '/despacho', name: 'despacho', component: () => import('@/views/DespachoView.vue'), meta: { bare: true, mobile: true, shellOnDesktop: true, roles: ['admin', 'encargado', 'preventista', 'repartidor'] } },
  { path: '/pedidos/colgados', name: 'pedidos-colgados', component: () => import('@/views/PedidosColgadosView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/repartos', name: 'repartos', component: () => import('@/views/RepartosView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/hoja-ruta', name: 'hoja-ruta', component: () => import('@/views/HojaRutaView.vue'), meta: { roles: ['admin', 'encargado', 'repartidor'] } },
  { path: '/recategorizar', name: 'recategorizar', component: () => import('@/views/RecategorizarView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/caja', name: 'caja', component: () => import('@/views/CajaView.vue'), meta: { roles: ['admin', 'encargado', 'cajero'] } },
  { path: '/ventas', name: 'ventas', component: () => import('@/views/VentasView.vue') },
  { path: '/calendario', name: 'calendario', component: () => import('@/views/CalendarioView.vue') },
  { path: '/compras', name: 'compras', component: () => import('@/views/ComprasView.vue'), meta: { roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/cargar-mercaderia', name: 'cargar-mercaderia', component: () => import('@/views/ComprasMovilView.vue'), meta: { bare: true, mobile: true, roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/control-stock', name: 'control-stock', component: () => import('@/views/ControlStockMovilView.vue'), meta: { bare: true, mobile: true, roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/sectores', name: 'sectores', component: () => import('@/views/SectoresMovilView.vue'), meta: { bare: true, mobile: true, roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/precios-online', name: 'precios-online', component: () => import('@/views/PreciosOnlineView.vue'), meta: { roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/proveedores', name: 'proveedores', component: () => import('@/views/ProveedoresView.vue'), meta: { roles: ['admin', 'encargado', 'repositor'] } },
  { path: '/clientes', name: 'clientes', component: () => import('@/views/ClientesView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/mapa', name: 'mapa', component: () => import('@/views/MapaClientesView.vue'), meta: { roles: ['admin', 'encargado', 'preventista'] } },
  { path: '/reportes', name: 'reportes', component: () => import('@/views/ReportesView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/usuarios', name: 'usuarios', component: () => import('@/views/UsuariosView.vue'), meta: { roles: ['admin'] } },
  { path: '/licencias', name: 'licencias', component: () => import('@/views/LicenciasView.vue'), meta: { roles: ['admin'] } },
  { path: '/auditoria', name: 'auditoria', component: () => import('@/views/AuditoriaView.vue'), meta: { roles: ['admin'] } },
  { path: '/backups', name: 'backups', component: () => import('@/views/BackupsView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/facturacion', name: 'facturacion', component: () => import('@/views/FacturacionView.vue'), meta: { roles: ['admin', 'encargado'] } },
  { path: '/ajustes', name: 'ajustes', component: () => import('@/views/AjustesView.vue'), meta: { roles: ['admin'] } },
]

const router = createRouter({
  history: createWebHistory('/app/'),
  routes
})

router.beforeEach(async (to, from) => {
  const auth = useAuthStore()

  if (auth.initializing || !auth.licenseChecked) await auth.ensureInitialized()

  if (!auth.authenticated && !to.meta.guest) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (auth.authenticated && to.meta.guest) {
    return '/dashboard'
  }
  if (to.meta.roles && auth.currentUser) {
    const userRole = auth.currentUser.rol
    if (!to.meta.roles.includes(userRole)) {
      return '/dashboard'
    }
  }
  // Al entrar, el repartidor va directo a lo suyo.
  if (to.path === '/dashboard' && auth.currentUser?.rol === 'repartidor' && (!from.name || from.name === 'login')) {
    return '/hoja-ruta'
  }
  // POS desactivado en el MVP mayorista (ver config/features.js).
  if (to.path === '/pos' && !POS_HABILITADO) {
    return '/dashboard'
  }

  if (from.name && to.name !== from.name) {
    // Solo si tarda: en una página ya descargada la barra sería un parpadeo.
    clearTimeout(loadTimer)
    loadTimer = setTimeout(() => { pageLoading.value = true }, 150)
  }
  return
})

router.afterEach((to, from, failure) => {
  clearTimeout(loadTimer)
  pageLoading.value = false
  // Navegación exitosa: si veníamos de un reload post-deploy, liberar el
  // flag para que la próxima actualización también pueda recuperarse.
  if (!failure) {
    sessionStorage.removeItem(FLAG_RECARGA)
    fallaCarga.value = ''
  }
})

// Con wifi pero sin internet, navigator.onLine dice que hay red: se pregunta al
// servidor. Alcanza con que conteste, no importa qué.
async function hayServidor() {
  if (!navigator.onLine) return false
  try {
    await fetch('/api/licencia/estado', { cache: 'no-store' })
    return true
  } catch {
    return false
  }
}

async function recargarSinCopiaVieja(ruta) {
  const url = `/app${ruta || '/'}`
  try {
    await fetch(url, { cache: 'reload' })
  } catch (e) {
    console.warn('No se pudo refrescar la página antes de recargar', e)
  }
  window.location.assign(url)
}

// Botón "Reintentar": tira los archivos guardados de la app y la baja de nuevo.
// No toca las ventas pendientes ni los datos offline (IndexedDB, localStorage y
// los caches "-data").
export async function reintentarCarga() {
  sessionStorage.removeItem(FLAG_RECARGA)
  if ('caches' in window && (await hayServidor())) {
    try {
      const claves = await caches.keys()
      await Promise.all(claves.filter(k => k.startsWith('apex-erp-') && k.endsWith('-static')).map(k => caches.delete(k)))
    } catch (e) {
      console.warn('No se pudieron borrar los archivos guardados', e)
    }
  }
  await recargarSinCopiaVieja(window.location.pathname.replace(/^\/app/, '') + window.location.search)
}

// Si un chunk lazy ya no existe (deploy nuevo con el index.html viejo
// cacheado), recargamos una sola vez para levantar el shell actualizado. Si
// tampoco alcanza, se avisa: antes quedaba en "Verificando..." para siempre.
router.onError(async (error, to) => {
  clearTimeout(loadTimer)
  pageLoading.value = false
  const msg = String(error?.message || error || '')
  const esChunkPerdido = /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS/i.test(msg)
  if (!esChunkPerdido) return
  if (!(await hayServidor())) {
    fallaCarga.value = 'sin-red'
    return
  }
  if (sessionStorage.getItem(FLAG_RECARGA)) {
    fallaCarga.value = 'version'
    return
  }
  sessionStorage.setItem(FLAG_RECARGA, '1')
  recargarSinCopiaVieja(to?.fullPath)
})

export default router

