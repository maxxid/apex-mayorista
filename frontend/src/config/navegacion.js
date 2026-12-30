// Configuración central del menú de navegación (sidebar, bottom nav y editor de Ajustes).
// La configuración persistida solo guarda la referencia (path `to`) y el orden;
// icono/etiqueta/roles/muted se resuelven acá para no duplicar datos.
import { POS_HABILITADO } from './features'

export const LINK_META = {
  '/dashboard': { icon: 'fa-chart-pie', label: 'Dashboard' },
  '/pos': { icon: 'fa-cash-register', label: 'POS de Ventas' },
  '/autoventa': { icon: 'fa-truck-fast', label: 'Autoventa', roles: ['admin', 'preventista'] },
  '/pedidos/nuevo': { icon: 'fa-clipboard-list', label: 'Nuevo Pedido', roles: ['admin', 'encargado', 'preventista', 'administrativo'] },
  '/despacho': { icon: 'fa-boxes-packing', label: 'Despacho', roles: ['admin', 'encargado', 'preventista', 'repartidor'] },
  '/pipeline': { icon: 'fa-table-columns', label: 'Pipeline', roles: ['admin', 'encargado', 'preventista', 'administrativo'] },
  '/products': { icon: 'fa-boxes-stacked', label: 'Productos' },
  '/grupos-bulto': { icon: 'fa-layer-group', label: 'Grupos de Bulto', roles: ['admin', 'encargado'] },
  '/listas-precios': { icon: 'fa-list', label: 'Listas de Precios', roles: ['admin'] },
  '/zonas': { icon: 'fa-map-location-dot', label: 'Zonas', roles: ['admin', 'encargado'] },
  '/pedidos/colgados': { icon: 'fa-hourglass-half', label: 'Pedidos Colgados', roles: ['admin', 'encargado'] },
  '/repartos': { icon: 'fa-route', label: 'Repartos', roles: ['admin', 'encargado'] },
  '/hoja-ruta': { icon: 'fa-truck-fast', label: 'Hoja de Ruta', roles: ['admin', 'encargado', 'repartidor'] },
  '/caja': { icon: 'fa-vault', label: 'Arqueos y Caja', roles: ['admin', 'encargado', 'cajero'] },
  '/ventas': { icon: 'fa-receipt', label: 'Ventas' },
  '/calendario': { icon: 'fa-calendar', label: 'Calendario' },
  '/compras': { icon: 'fa-truck-ramp-box', label: 'Compras / Stock', roles: ['admin', 'encargado', 'repositor'] },
  '/proveedores': { icon: 'fa-industry', label: 'Proveedores', roles: ['admin', 'encargado', 'repositor'] },
  '/clientes': { icon: 'fa-address-book', label: 'Clientes y Ctas. Ctes', roles: ['admin', 'encargado'] },
  '/mapa': { icon: 'fa-map', label: 'Mapa de Clientes', roles: ['admin', 'encargado', 'preventista'] },
  '/backups': { icon: 'fa-cloud-arrow-up', label: 'Respaldos', roles: ['admin', 'encargado'], muted: true },
  '/facturacion': { icon: 'fa-file-invoice', label: 'Facturación', roles: ['admin', 'encargado'] },
  '/usuarios': { icon: 'fa-users-gear', label: 'Usuarios', roles: ['admin'], muted: true },
  '/reportes': { icon: 'fa-chart-line', label: 'Reportes', roles: ['admin', 'encargado'] },
  '/recategorizar': { icon: 'fa-wand-magic-sparkles', label: 'Recategorizar', roles: ['admin', 'encargado'], muted: true },
  '/licencias': { icon: 'fa-key', label: 'Licencias', roles: ['admin'], muted: true },
  '/ajustes': { icon: 'fa-sliders', label: 'Ajustes', roles: ['admin'], muted: true },
  '/auditoria': { icon: 'fa-shield-halved', label: 'Auditoría', roles: ['admin'], muted: true },
  '/etiquetas-precios': { icon: 'fa-tag', label: 'Etiquetas' },
  '/precios-online': { icon: 'fa-globe', label: 'Precios Online', roles: ['admin', 'encargado', 'repositor'] },
  '/cobrar': { icon: 'fa-mobile-screen', label: 'Cobro Móvil' },
  '/cargar-mercaderia': { icon: 'fa-box-open', label: 'Cargar Mercadería' },
  '/control-stock': { icon: 'fa-clipboard-list', label: 'Control Stock' },
  '/sectores': { icon: 'fa-location-dot', label: 'Sectores', roles: ['admin', 'encargado', 'repositor'] },
}

// Menú agrupado por flujo de trabajo (no por frecuencia supuesta): primero lo
// que se usa para vender, despachar y cobrar; al final lo administrativo.
// Todos los links de LINK_META están acá una sola vez: los ocultos del MVP los
// filtra `prepararBloques`, y reactivar una pestaña es quitarla de HIDDEN_MVP_LINKS.
export const DEFAULT_BLOCKS = [
  { type: 'link', to: '/dashboard' },
  { type: 'link', to: '/pos' },

  { type: 'subtitle', text: 'Comercial' },
  { type: 'link', to: '/autoventa' },
  { type: 'link', to: '/pedidos/nuevo' },
  { type: 'link', to: '/despacho' },
  { type: 'link', to: '/pipeline' },
  { type: 'link', to: '/pedidos/colgados' },
  { type: 'link', to: '/calendario' },
  { type: 'link', to: '/clientes' },
  { type: 'link', to: '/mapa' },

  { type: 'subtitle', text: 'Reparto' },
  { type: 'link', to: '/repartos' },
  { type: 'link', to: '/hoja-ruta' },
  { type: 'link', to: '/zonas' },

  { type: 'subtitle', text: 'Catálogo y stock' },
  { type: 'link', to: '/products' },
  { type: 'link', to: '/grupos-bulto' },
  { type: 'link', to: '/recategorizar' },
  { type: 'link', to: '/listas-precios' },
  { type: 'link', to: '/etiquetas-precios' },
  { type: 'link', to: '/precios-online' },
  { type: 'link', to: '/compras' },
  { type: 'link', to: '/proveedores' },

  { type: 'subtitle', text: 'Caja y facturación' },
  { type: 'link', to: '/caja' },
  { type: 'link', to: '/ventas' },
  { type: 'link', to: '/facturacion' },

  { type: 'subtitle', text: 'Administración' },
  { type: 'link', to: '/reportes' },
  { type: 'link', to: '/usuarios' },
  { type: 'link', to: '/backups' },
  { type: 'link', to: '/auditoria' },
  { type: 'link', to: '/licencias' },
  { type: 'link', to: '/ajustes' },

  { type: 'subtitle', text: 'Vista Móvil' },
  { type: 'link', to: '/cobrar' },
  { type: 'link', to: '/cargar-mercaderia' },
  { type: 'link', to: '/control-stock' },
  { type: 'link', to: '/sectores' },
]

// Pestañas heredadas del ERP minorista que no se muestran en el MVP mayorista.
// Las rutas siguen existiendo: para recuperar una pestaña alcanza con quitarla de acá.
export const HIDDEN_MVP_LINKS = [
  ...(POS_HABILITADO ? [] : ['/pos']),
  '/calendario',
  '/recategorizar',
  '/etiquetas-precios',
  '/precios-online',
  '/cobrar',
  '/cargar-mercaderia',
  '/control-stock',
  '/sectores',
]

const HIDDEN_SET = new Set(HIDDEN_MVP_LINKS)

export function esLinkOculto(to) {
  return HIDDEN_SET.has(to)
}

export function linkMeta(to) {
  return LINK_META[to] || null
}

// Devuelve una copia de los bloques lista para mostrar:
// - descarta links ocultos, desconocidos o no permitidos por el callback
// - quita separadores sueltos y subtítulos que quedaron sin links debajo
export function prepararBloques(blocks, permitido = null) {
  const base = Array.isArray(blocks) && blocks.length ? blocks : DEFAULT_BLOCKS
  const filtrados = []
  for (const block of base) {
    if (block.type === 'link') {
      const meta = linkMeta(block.to)
      if (!meta || esLinkOculto(block.to)) continue
      if (permitido && !permitido(block.to, meta)) continue
      filtrados.push({ ...block })
    } else {
      filtrados.push({ ...block })
    }
  }

  // Subtítulo sin ningún link visible antes del próximo separador/subtítulo.
  const conContenido = []
  for (let i = 0; i < filtrados.length; i++) {
    const block = filtrados[i]
    if (block.type === 'subtitle') {
      let tieneLink = false
      for (let j = i + 1; j < filtrados.length; j++) {
        const next = filtrados[j]
        if (next.type === 'separator' || next.type === 'subtitle') break
        if (next.type === 'link') { tieneLink = true; break }
      }
      if (!tieneLink) continue
    }
    conContenido.push(block)
  }

  // Separadores al principio, al final o repetidos.
  const salida = []
  for (const block of conContenido) {
    if (block.type === 'separator') {
      if (!salida.length) continue
      if (salida[salida.length - 1].type === 'separator') continue
    }
    salida.push(block)
  }
  while (salida.length && salida[salida.length - 1].type === 'separator') salida.pop()
  return salida
}
