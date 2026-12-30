<template>
  <div class="space-y-3">
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-2">
      <BaseInput
        v-model="busqueda"
        type="search"
        placeholder="Buscar cliente o dirección"
        aria-label="Buscar cliente o dirección"
        class="col-span-2"
      />
      <BaseSelect v-model="zonaId" :options="opcionesZona" option-value="value" option-label="label" aria-label="Zona" />
      <BaseSelect v-model="dia" :options="opcionesDia" option-value="value" option-label="label" aria-label="Día de visita" />
    </div>

    <div class="flex items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
      <p aria-live="polite">
        <template v-if="cargando">Cargando clientes…</template>
        <template v-else>
          <strong class="text-slate-700 dark:text-slate-200">{{ conUbicacion.length }}</strong> en el mapa
        </template>
      </p>
      <button
        v-if="sinUbicacion.length"
        type="button"
        class="min-h-9 px-2 font-semibold text-amber-700 dark:text-amber-400 hover:underline"
        :aria-expanded="verFaltantes"
        @click="verFaltantes = !verFaltantes"
      >
        {{ sinUbicacion.length }} sin ubicación
        <i class="fa-solid text-[10px] ml-0.5" :class="verFaltantes ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
      </button>
    </div>

    <div
      v-if="verFaltantes && sinUbicacion.length"
      class="max-h-52 overflow-y-auto rounded-xl border border-amber-200 dark:border-amber-900/50 bg-white dark:bg-slate-900 divide-y divide-slate-100 dark:divide-slate-800"
    >
      <p class="px-3 py-2 text-xs text-slate-500 dark:text-slate-400">
        Para que aparezcan en el mapa, cargales la ubicación en la ficha del cliente.
      </p>
      <div v-for="c in sinUbicacion" :key="c.id" class="px-3 py-2 text-sm">
        <span class="font-medium text-slate-800 dark:text-slate-100">{{ c.nombre }}</span>
        <span class="block text-xs text-slate-400">{{ c.direccion || 'Sin dirección' }}</span>
      </div>
    </div>

    <!-- `isolate`: los z-index internos de Leaflet no tapan menús ni modales. -->
    <div class="relative isolate rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-700 h-[calc(100dvh-20rem)] min-h-[22rem]">
      <div ref="contenedor" class="mapa-clientes absolute inset-0" role="application" aria-label="Mapa de clientes"></div>

      <button
        type="button"
        class="absolute top-3 right-3 z-[1000] w-11 h-11 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-md text-brand-600 dark:text-brand-400 disabled:opacity-50"
        aria-label="Mostrar mi ubicación"
        title="Mostrar mi ubicación"
        :disabled="ubicando"
        @click="mostrarMiUbicacion"
      >
        <i class="fa-solid" :class="ubicando ? 'fa-circle-notch animate-spin' : 'fa-location-crosshairs'"></i>
      </button>

      <div
        v-if="aviso"
        class="absolute top-3 left-14 right-16 z-[1000] rounded-xl bg-white/95 dark:bg-slate-900/95 border border-slate-200 dark:border-slate-700 shadow px-3 py-2 text-xs text-slate-600 dark:text-slate-300"
        role="status"
      >
        {{ aviso }}
        <button v-if="error" type="button" class="ml-1 font-semibold text-brand-600 dark:text-brand-400" @click="cargar">Reintentar</button>
      </div>

      <section
        v-if="elegido"
        class="absolute bottom-3 left-3 right-3 sm:right-auto sm:w-96 z-[1000] rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-3"
        aria-label="Cliente elegido"
      >
        <div class="flex items-start gap-2">
          <span class="mt-1.5 w-3 h-3 rounded-full shrink-0" :style="{ background: colorDe(elegido) }"></span>
          <div class="min-w-0 flex-1">
            <h2 class="font-bold text-sm text-slate-900 dark:text-white break-words">{{ elegido.nombre }}</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400">
              {{ elegido.codigo_cliente }}<template v-if="elegido.zona_nombre"> · {{ elegido.zona_nombre }}</template><template v-if="elegido.dia_visita != null"> · {{ DIAS[elegido.dia_visita] }}</template>
            </p>
            <p v-if="elegido.direccion" class="text-xs text-slate-600 dark:text-slate-300 mt-0.5 break-words">{{ elegido.direccion }}</p>
          </div>
          <button type="button" class="-mt-1 -mr-1 w-10 h-10 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200" aria-label="Cerrar" @click="elegido = null">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
        <div class="flex gap-2 mt-3">
          <a :href="urlIr" target="_blank" rel="noopener" class="accion bg-brand-600 hover:bg-brand-700 text-white">
            <i class="fa-solid fa-diamond-turn-right"></i> Ir
          </a>
          <a v-if="urlWhatsapp" :href="urlWhatsapp" target="_blank" rel="noopener" class="accion accion-suave">
            <i class="fa-brands fa-whatsapp"></i> WhatsApp
          </a>
          <router-link :to="{ path: '/pedidos/nuevo', query: { cliente_id: elegido.id } }" class="accion accion-suave">
            <i class="fa-solid fa-clipboard-list"></i> Pedido
          </router-link>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const COLOR_SIN_ZONA = '#64748b'
const PAGINA = 1000

const toast = useToastStore()
const contenedor = ref(null)
const clientes = shallowRef([])
const zonas = shallowRef([])
const busqueda = ref('')
const zonaId = ref('')
const dia = ref('')
const cargando = ref(true)
const error = ref('')
const fondoCaido = ref(false)
const ubicando = ref(false)
const verFaltantes = ref(false)
const elegido = shallowRef(null)

let mapa = null
let capaClientes = null
let capaPosicion = null
let observador = null
let marcadores = new Map()

const opcionesZona = computed(() => [
  { value: '', label: 'Todas las zonas' },
  ...zonas.value.map(z => ({ value: String(z.id), label: z.nombre })),
  { value: 'sin', label: 'Sin zona' },
])
const opcionesDia = [
  { value: '', label: 'Todos los días' },
  ...DIAS.map((label, i) => ({ value: String(i), label })),
]

const _texto = (v) => String(v || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

const filtrados = computed(() => {
  const palabras = _texto(busqueda.value).split(/\s+/).filter(Boolean)
  return clientes.value.filter(c => {
    if (zonaId.value === 'sin' ? c.zona_id != null : (zonaId.value && String(c.zona_id) !== String(zonaId.value))) return false
    if (dia.value !== '' && String(c.dia_visita) !== String(dia.value)) return false
    const texto = _texto(`${c.nombre} ${c.codigo_cliente} ${c.direccion || ''}`)
    return palabras.every(p => texto.includes(p))
  })
})
const conUbicacion = computed(() => filtrados.value.filter(c => c.lat != null && c.lng != null))
const sinUbicacion = computed(() => filtrados.value.filter(c => c.lat == null || c.lng == null))

const colores = computed(() => new Map(zonas.value.map(z => [z.id, z.color])))
const colorDe = (c) => colores.value.get(c.zona_id) || COLOR_SIN_ZONA

const aviso = computed(() => {
  if (error.value) return error.value
  if (cargando.value) return ''
  if (!conUbicacion.value.length) {
    return clientes.value.length ? 'Ningún cliente con ubicación coincide con los filtros.' : 'Todavía no hay clientes cargados.'
  }
  return fondoCaido.value ? 'No se pudo cargar el fondo del mapa. Los clientes se ven igual.' : ''
})

const urlIr = computed(() => elegido.value
  ? `https://www.google.com/maps/dir/?api=1&destination=${elegido.value.lat},${elegido.value.lng}`
  : '')
const urlWhatsapp = computed(() => {
  const digitos = String(elegido.value?.telefono || '').replace(/\D/g, '')
  return digitos ? `https://wa.me/${digitos}` : ''
})

function _estilo(c) {
  const activo = elegido.value?.id === c.id
  return { radius: activo ? 13 : 9, color: activo ? '#0f172a' : '#ffffff', weight: activo ? 3 : 2, fillColor: colorDe(c), fillOpacity: 1 }
}

function dibujar() {
  if (!mapa) return
  capaClientes.clearLayers()
  marcadores = new Map()
  for (const c of conUbicacion.value) {
    // Como nodo y no como string: Leaflet interpreta los strings como HTML.
    const etiqueta = document.createElement('span')
    etiqueta.textContent = c.nombre
    // Sin burbujeo: el clic llegaría también al mapa, que cierra la ficha.
    const marcador = L.circleMarker([c.lat, c.lng], { ..._estilo(c), bubblingMouseEvents: false })
      .bindTooltip(etiqueta, { direction: 'top', offset: [0, -8] })
      .on('click', () => { elegido.value = c })
    marcadores.set(c.id, marcador)
    capaClientes.addLayer(marcador)
  }
  if (elegido.value && !marcadores.has(elegido.value.id)) elegido.value = null
}

function encuadrar() {
  const puntos = conUbicacion.value.map(c => [c.lat, c.lng])
  if (mapa && puntos.length) mapa.fitBounds(puntos, { padding: [40, 40], maxZoom: 16 })
}

async function cargar() {
  cargando.value = true
  error.value = ''
  try {
    const pedirClientes = async () => {
      let lista = []
      for (let page = 1; ; page++) {
        const resp = await api.getFull('/api/clientes', { page, page_size: PAGINA })
        lista = lista.concat(resp?.data || [])
        if (!resp?.data?.length || lista.length >= (resp?.total || 0)) return lista
      }
    }
    const [lista, listaZonas] = await Promise.all([pedirClientes(), api.get('/api/zonas', { solo_activas: true })])
    zonas.value = Array.isArray(listaZonas) ? listaZonas : []
    clientes.value = lista
  } catch (e) {
    error.value = e?.message || 'No se pudieron cargar los clientes.'
  } finally {
    cargando.value = false
  }
}

function mostrarMiUbicacion() {
  if (!navigator.geolocation) {
    toast.warning('Este dispositivo no permite obtener la ubicación')
    return
  }
  ubicando.value = true
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      ubicando.value = false
      if (!mapa) return
      const punto = [coords.latitude, coords.longitude]
      capaPosicion.clearLayers()
      L.circle(punto, { radius: coords.accuracy, color: '#2563eb', weight: 1, fillOpacity: 0.1, interactive: false }).addTo(capaPosicion)
      L.circleMarker(punto, { radius: 7, color: '#ffffff', weight: 3, fillColor: '#2563eb', fillOpacity: 1, interactive: false }).addTo(capaPosicion)
      mapa.setView(punto, Math.max(mapa.getZoom(), 15))
    },
    (e) => {
      ubicando.value = false
      toast.warning(e.code === 1 ? 'Permití el acceso a la ubicación en el navegador' : 'No se pudo obtener tu ubicación')
    },
    { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 }
  )
}

watch(conUbicacion, () => { dibujar(); encuadrar() })
watch(elegido, (nuevo, anterior) => {
  for (const c of [anterior, nuevo]) {
    if (c) marcadores.get(c.id)?.setStyle(_estilo(c)).setRadius(_estilo(c).radius)
  }
  if (nuevo) {
    marcadores.get(nuevo.id)?.bringToFront()
    // La ficha ocupa la parte de abajo: el punto elegido tiene que quedar a la vista.
    mapa?.panInside([nuevo.lat, nuevo.lng], { paddingTopLeft: [60, 60], paddingBottomRight: [60, 200] })
  }
})

onMounted(() => {
  mapa = L.map(contenedor.value, { center: [-24.19, -65.3], zoom: 12 })
  mapa.attributionControl.setPrefix(false)
  const fondo = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>',
  }).addTo(mapa)
  fondo.on('tileerror', () => { fondoCaido.value = true })
  fondo.on('tileload', () => { fondoCaido.value = false })
  capaPosicion = L.layerGroup().addTo(mapa)
  capaClientes = L.layerGroup().addTo(mapa)
  mapa.on('click', () => { elegido.value = null })
  // La transición de página y el menú lateral cambian el tamaño ya montado.
  observador = new ResizeObserver(() => mapa?.invalidateSize())
  observador.observe(contenedor.value)
  cargar()
})

onBeforeUnmount(() => {
  observador?.disconnect()
  mapa?.remove()
  mapa = null
})
</script>

<style scoped>
.accion {
  @apply flex-1 min-h-11 px-2 rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors;
}
.accion-suave {
  @apply bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700;
}
.mapa-clientes {
  font-family: inherit;
}
:global(.dark .mapa-clientes .leaflet-tile-pane) {
  filter: invert(1) hue-rotate(180deg) brightness(0.9) contrast(0.9);
}
</style>
