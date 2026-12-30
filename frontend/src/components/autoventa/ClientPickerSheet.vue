<script setup>
import { ref, reactive, computed, watch, nextTick } from 'vue'
import api from '@/services/api'
import { useScrollLock } from '@/composables/useScrollLock'
import { useAuthStore } from '@/stores/auth'
import { useAutoventaStore } from '@/stores/autoventa'
import { useToastStore } from '@/stores/toasts'
import ClientesPorVisita from '@/components/ui/ClientesPorVisita.vue'
import { textoVisita } from '@/utils/visitasSemana'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
  online: { type: Boolean, default: true },
  ultimoCobro: { type: Object, default: null },
  ultimaEdicion: { type: Object, default: null },
})

const emit = defineEmits(['close', 'seleccionar', 'info'])

const auth = useAuthStore()
const store = useAutoventaStore()
const toast = useToastStore()
useScrollLock(() => props.open)

const CATEGORIAS = [
  { value: 'kiosco', label: 'Kiosco' },
  { value: 'almacen', label: 'Almacén' },
  { value: 'supermercado', label: 'Supermercado' },
  { value: 'bar', label: 'Bar' },
  { value: 'otros', label: 'Otros' },
]

const PAGE_SIZE = 50

const busqueda = ref('')
const filtroZona = ref('')
const grupoVacio = () => ({ clientes: [], total: 0, pagina: 1, hayMas: false, cargandoMas: false })
const grupos = reactive({ visitados: grupoVacio(), pendientes: grupoVacio() })
const total = computed(() => grupos.visitados.total + grupos.pendientes.total)
const cargando = ref(false)
let pedidoActual = 0

const creando = ref(false)
const enviando = ref(false)
const zonas = ref([])
const subzonas = ref([])
const listas = ref([])
const form = ref({ nombre: '', telefono: '', direccion: '', zona_id: '', subzona_id: '', categoria_comercio: '', lista_precio_id: '' })
const errorForm = ref('')

let buscaTimer = null

// El alta de clientes exige admin/encargado o el permiso especial
// `gestionar_clientes`; el preventista sin permiso recibe 403.
const puedeCrear = computed(() => auth.isEncargado || auth.tienePermiso('gestionar_clientes'))

const listasDisponibles = computed(() => {
  const activas = (listas.value || []).filter(l => l.activo !== false)
  if (props.online) return activas
  const ids = (store.offlineMeta?.listas_disponibles || []).map(Number)
  if (!ids.length) return activas
  return activas.filter(l => ids.includes(Number(l.id)))
})

async function cargarZonas() {
  try {
    zonas.value = await store.obtenerZonas()
  } catch { /* noop */ }
}

async function cargarListas() {
  try {
    listas.value = await store.obtenerListas()
  } catch { /* noop */ }
}

function _params(key, page) {
  return {
    visitado: key === 'visitados',
    search: busqueda.value.trim(),
    zonaId: filtroZona.value === 'sin_zona' ? '' : filtroZona.value,
    sinZona: filtroZona.value === 'sin_zona',
    page,
    pageSize: PAGE_SIZE,
  }
}

async function cargarGrupo(key, page) {
  const resp = await store.buscarClientes(_params(key, page))
  const filas = Array.isArray(resp?.data) ? resp.data : []
  const totalResp = Number(resp?.total)
  return { filas, total: Number.isFinite(totalResp) ? totalResp : filas.length }
}

function aplicarGrupo(key, page, { filas, total: cuantos }) {
  const g = grupos[key]
  g.clientes = page === 1 ? filas : [...g.clientes, ...filas]
  g.pagina = page
  g.total = cuantos
  g.hayMas = filas.length > 0 && g.clientes.length < cuantos
}

async function cargarClientes() {
  const turno = ++pedidoActual
  cargando.value = true
  try {
    const [visitados, pendientes] = await Promise.all([cargarGrupo('visitados', 1), cargarGrupo('pendientes', 1)])
    if (turno !== pedidoActual) return
    aplicarGrupo('visitados', 1, visitados)
    aplicarGrupo('pendientes', 1, pendientes)
  } catch (e) {
    if (turno !== pedidoActual) return
    toast.error(e?.message || 'No se pudieron cargar los clientes')
    Object.assign(grupos, { visitados: grupoVacio(), pendientes: grupoVacio() })
  } finally {
    if (turno === pedidoActual) cargando.value = false
  }
}

async function cargarMas(key) {
  const g = grupos[key]
  if (!g.hayMas || g.cargandoMas || cargando.value) return
  const turno = pedidoActual
  g.cargandoMas = true
  try {
    const page = g.pagina + 1
    const datos = await cargarGrupo(key, page)
    if (turno === pedidoActual) aplicarGrupo(key, page, datos)
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar más clientes')
  } finally {
    g.cargandoMas = false
  }
}

function actualizarCliente(id, datos) {
  for (const g of Object.values(grupos)) {
    const idx = g.clientes.findIndex(c => String(c.id) === String(id))
    if (idx !== -1) g.clientes[idx] = { ...g.clientes[idx], ...datos }
  }
}

function programarBusqueda() {
  clearTimeout(buscaTimer)
  buscaTimer = setTimeout(cargarClientes, 300)
}

function limpiarBusqueda() {
  busqueda.value = ''
  clearTimeout(buscaTimer)
  cargarClientes()
}

function onZonaChange() {
  clearTimeout(buscaTimer)
  cargarClientes()
}

function onListaScroll(e, key) {
  const el = e.target
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 200) cargarMas(key)
}

watch(() => props.open, async (abierto) => {
  if (!abierto) return
  clearTimeout(buscaTimer)
  busqueda.value = ''
  filtroZona.value = ''
  creando.value = false
  errorForm.value = ''
  await Promise.all([
    cargarClientes(),
    zonas.value.length ? Promise.resolve() : cargarZonas(),
    listas.value.length ? Promise.resolve() : cargarListas(),
  ])
})

function elegir(c) {
  emit('seleccionar', c)
  emit('close')
}

function verInfo(c) {
  emit('info', c)
}

watch(() => props.ultimoCobro, (cobro) => {
  if (!cobro?.id) return
  actualizarCliente(cobro.id, {
    saldo_cta_corriente: Number(cobro.saldo_cta_corriente ?? cobro.saldo ?? 0),
  })
})

watch(() => props.ultimaEdicion, (cambio) => {
  if (!cambio?.id) return
  const { warnings, ts, ...datos } = cambio
  actualizarCliente(cambio.id, datos)
})

function abrirForm() {
  creando.value = true
  errorForm.value = ''
  if (!zonas.value.length) cargarZonas()
  if (!listas.value.length) {
    cargarListas().then(() => {
      const disponibles = listasDisponibles.value
      const def = disponibles.find(l => l.es_default) || disponibles[0]
      if (!form.value.lista_precio_id) form.value.lista_precio_id = def?.id ?? ''
    })
  } else {
    const disponibles = listasDisponibles.value
    const def = disponibles.find(l => l.es_default) || disponibles[0]
    if (!form.value.lista_precio_id) form.value.lista_precio_id = def?.id ?? ''
  }
}

async function onZonaFormChange() {
  form.value.subzona_id = ''
  subzonas.value = []
  if (!form.value.zona_id || !props.online) return
  try {
    const data = await api.get('/api/subzonas', { zona_id: form.value.zona_id, solo_activas: true })
    subzonas.value = Array.isArray(data) ? data : []
  } catch { /* noop */ }
}

async function guardar() {
  if (!form.value.nombre.trim()) {
    errorForm.value = 'El nombre es obligatorio'
    return
  }
  enviando.value = true
  errorForm.value = ''
  try {
    const zona = zonas.value.find(z => String(z.id) === String(form.value.zona_id))
    const sub = subzonas.value.find(s => String(s.id) === String(form.value.subzona_id))
    const lista = listas.value.find(l => String(l.id) === String(form.value.lista_precio_id))
    const creado = await store.crearCliente({
      nombre: form.value.nombre.trim(),
      telefono: form.value.telefono.trim() || null,
      direccion: form.value.direccion.trim() || null,
      zona_id: form.value.zona_id || null,
      subzona_id: form.value.subzona_id || null,
      categoria_comercio: form.value.categoria_comercio || null,
      lista_precio_id: form.value.lista_precio_id || null,
    }, {
      zona_nombre: zona?.nombre || null,
      subzona_nombre: sub?.nombre || null,
      lista_precio_nombre: lista?.nombre || null,
    })
    if (creado.offline) toast.info('Cliente guardado offline: se sincroniza al volver la conexión')
    else toast.success(`Cliente ${creado.nombre} creado`)
    form.value = { nombre: '', telefono: '', direccion: '', zona_id: '', subzona_id: '', categoria_comercio: '', lista_precio_id: '' }
    creando.value = false
    await nextTick()
    elegir(creado)
  } catch (e) {
    errorForm.value = e?.message || 'No se pudo crear el cliente'
  } finally {
    enviando.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0"
    >
      <div v-if="open" class="fixed inset-0 z-[60] bg-slate-950/70 backdrop-blur-sm flex justify-center">
        <div class="w-full max-w-md h-full sm:h-[94vh] sm:my-[3vh] bg-slate-50 dark:bg-slate-950 flex flex-col sm:rounded-3xl overflow-hidden shadow-2xl">
          <!-- Header -->
          <div class="px-3 pt-[env(safe-area-inset-top)]">
            <div class="h-14 flex items-center gap-2">
              <button
                type="button"
                aria-label="Cerrar"
                class="w-9 h-9 rounded-lg flex items-center justify-center text-slate-500 dark:text-slate-400 hover:bg-slate-200/70 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                @click="emit('close')"
              >
                <i class="fa-solid fa-arrow-left"></i>
              </button>
              <h2 class="font-display font-bold text-base">Elegir cliente</h2>
              <span class="ml-auto text-[10px] font-mono-data text-slate-400">{{ total }} cliente(s)</span>
            </div>
            <div class="pb-2">
              <div class="relative">
                <i class="fa-solid fa-magnifying-glass absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
                <input
                  v-model="busqueda"
                  type="text"
                  enterkeyhint="search"
                  autocomplete="off"
                  placeholder="Nombre, código, documento o teléfono"
                  class="w-full pl-9 pr-9 py-2.5 text-sm rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/30"
                  @input="programarBusqueda"
                />
                <button
                  v-if="busqueda"
                  type="button"
                  aria-label="Limpiar"
                  class="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800"
                  @click="limpiarBusqueda"
                ><i class="fa-solid fa-xmark"></i></button>
              </div>
            </div>
            <div class="pb-3">
              <div class="relative">
                <i class="fa-solid fa-map-location-dot absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
                <select
                  v-model="filtroZona"
                  aria-label="Filtrar por zona"
                  class="w-full appearance-none pl-9 pr-9 py-2.5 text-sm rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/30"
                  @change="onZonaChange"
                >
                  <option value="">Todas las zonas</option>
                  <option v-for="z in zonas" :key="z.id" :value="String(z.id)">{{ z.nombre }}</option>
                  <option value="sin_zona">Sin zona</option>
                </select>
                <i class="fa-solid fa-chevron-down absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 text-[10px] pointer-events-none"></i>
              </div>
            </div>
          </div>

          <!-- Visitados esta semana / sin visitar -->
          <div v-if="cargando && !total" class="flex-1 px-3 space-y-1.5">
            <div v-for="i in 6" :key="i" class="h-12 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
          </div>
          <ClientesPorVisita
            v-else
            class="flex-1 px-3 pb-3"
            :visitados="grupos.visitados.total"
            :pendientes="grupos.pendientes.total"
            :buscando="!!busqueda.trim()"
            :cargando="cargando"
            @scroll="onListaScroll"
          >
            <template #default="{ grupo }">
              <div
                v-for="c in grupos[grupo].clientes"
                :key="c.id"
                class="w-full flex items-center gap-2.5 px-3 py-2.5 border-b border-slate-100 dark:border-slate-800 last:border-b-0"
              >
                <button
                  type="button"
                  class="relative w-8 h-8 shrink-0 rounded-full bg-brand-100 dark:bg-brand-900/40 text-brand-700 dark:text-brand-300 flex items-center justify-center text-xs font-bold outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 hover:ring-2 hover:ring-brand-400/60 active:scale-95 transition"
                  :title="`Ver info de ${c.nombre || 'el cliente'}`"
                  :aria-label="`Ver información de ${c.nombre || 'el cliente'}`"
                  @click.stop="verInfo(c)"
                >
                  {{ (c.nombre || '?').trim().charAt(0).toUpperCase() }}
                  <span class="pointer-events-none absolute -bottom-0.5 -right-0.5 w-3.5 h-3.5 rounded-full bg-slate-800 dark:bg-slate-100 text-white dark:text-slate-900 flex items-center justify-center ring-2 ring-white dark:ring-slate-900 text-[6px]">
                    <i class="fa-solid fa-info"></i>
                  </span>
                </button>
                <button
                  type="button"
                  class="min-w-0 flex-1 text-left outline-none rounded-lg focus-visible:ring-2 focus-visible:ring-brand-500/40 active:opacity-80"
                  :title="`Elegir ${c.nombre || 'cliente'}`"
                  @click="elegir(c)"
                >
                  <span class="flex items-center gap-1.5">
                    <span class="text-sm font-bold truncate text-slate-900 dark:text-white">{{ c.nombre }}</span>
                    <span class="shrink-0 text-[10px] font-mono-data text-slate-400">{{ c.codigo_cliente }}</span>
                  </span>
                  <span class="block text-[10px] text-slate-500 dark:text-slate-400 truncate">
                    {{ c.zona_nombre || c.subzona_nombre || 'Sin zona' }}
                    <span v-if="grupo === 'visitados' && textoVisita(c)" class="font-semibold text-emerald-700 dark:text-emerald-400"> · {{ textoVisita(c) }}</span>
                    <span v-if="c.lista_precio_nombre"> · {{ c.lista_precio_nombre }}</span>
                    <span v-if="Number(c.saldo_cta_corriente) > 0"> · Saldo {{ fc(c.saldo_cta_corriente) }}</span>
                  </span>
                </button>
                <i class="fa-solid fa-chevron-right text-[10px] text-slate-300 pointer-events-none"></i>
              </div>

              <div v-if="grupos[grupo].hayMas" class="p-2">
                <button
                  type="button"
                  class="w-full min-h-[44px] rounded-xl border border-slate-200 dark:border-slate-700 text-[11px] font-bold text-slate-500 dark:text-slate-400 disabled:opacity-50"
                  :disabled="grupos[grupo].cargandoMas"
                  @click="cargarMas(grupo)"
                >
                  <i v-if="grupos[grupo].cargandoMas" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
                  {{ grupos[grupo].cargandoMas ? 'Cargando…' : `Cargar más (${grupos[grupo].clientes.length} de ${grupos[grupo].total})` }}
                </button>
              </div>
              <p v-if="!grupos[grupo].clientes.length" class="px-3 py-8 text-center text-xs text-slate-400">
                {{ busqueda.trim() || filtroZona ? 'No hay clientes que coincidan.' : grupo === 'visitados' ? 'Todavía no visitaste clientes esta semana.' : 'No quedan clientes sin visitar esta semana.' }}
              </p>
            </template>
          </ClientesPorVisita>

          <!-- Footer: alta de cliente -->
          <div class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
            <template v-if="!creando">
              <p v-if="!online" class="text-[10px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-2 py-1.5 mb-2 text-center">
                Sin conexión: los clientes nuevos se guardan y se sincronizan al volver.
              </p>
              <button
                v-if="puedeCrear"
                type="button"
                class="w-full py-2.5 rounded-xl border-2 border-dashed border-brand-300 dark:border-brand-800 text-brand-700 dark:text-brand-300 text-xs font-bold hover:bg-brand-50 dark:hover:bg-brand-900/20 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                @click="abrirForm"
              >
                <i class="fa-solid fa-user-plus mr-1"></i> Nuevo cliente
              </button>
              <p v-else class="text-[10px] text-center text-slate-400">
                Para dar de alta clientes te falta el permiso. Pedíselo al administrador.
              </p>
            </template>

            <form v-else class="space-y-2" @submit.prevent="guardar">
              <p class="text-xs font-bold text-slate-700 dark:text-slate-200">Nuevo cliente</p>
              <input
                v-model="form.nombre"
                type="text"
                placeholder="Nombre del negocio *"
                class="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
              />
              <div class="grid grid-cols-2 gap-2">
                <input
                  v-model="form.telefono"
                  type="tel"
                  inputmode="tel"
                  placeholder="Teléfono (área + nro)"
                  class="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
                />
                <input
                  v-model="form.direccion"
                  type="text"
                  placeholder="Dirección"
                  class="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
                />
              </div>
              <div class="grid grid-cols-2 gap-2">
                <select
                  v-model="form.zona_id"
                  class="w-full px-2 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
                  @change="onZonaFormChange"
                >
                  <option value="">Zona</option>
                  <option v-for="z in zonas" :key="z.id" :value="z.id">{{ z.nombre }}</option>
                </select>
                <select
                  v-model="form.subzona_id"
                  :disabled="!subzonas.length"
                  class="w-full px-2 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500 disabled:opacity-50"
                >
                  <option value="">Subzona</option>
                  <option v-for="s in subzonas" :key="s.id" :value="s.id">{{ s.nombre }}</option>
                </select>
              </div>
              <select
                v-model="form.lista_precio_id"
                class="w-full px-2 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
              >
                <option value="">Lista de precios (default)</option>
                <option v-for="l in listasDisponibles" :key="l.id" :value="l.id">{{ l.nombre }}</option>
              </select>
              <p v-if="!listasDisponibles.length" class="text-[10px] text-amber-600 dark:text-amber-400">
                No hay listas de precios disponibles offline. Prepará el modo offline o conectate.
              </p>
              <select
                v-model="form.categoria_comercio"
                class="w-full px-2 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
              >
                <option value="">Categoría de comercio</option>
                <option v-for="c in CATEGORIAS" :key="c.value" :value="c.value">{{ c.label }}</option>
              </select>

              <p v-if="errorForm" class="text-[11px] text-red-600 dark:text-red-400 font-semibold">{{ errorForm }}</p>
              <p v-if="!online" class="text-[10px] text-amber-700 dark:text-amber-300">
                Se guarda offline y se sincroniza al volver la conexión.
              </p>

              <div class="flex gap-2 pt-1">
                <button
                  type="button"
                  class="px-4 py-2.5 rounded-xl text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  @click="creando = false"
                >Cancelar</button>
                <button
                  type="submit"
                  class="flex-1 py-2.5 rounded-xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 transition-colors disabled:opacity-50 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  :disabled="enviando"
                >
                  <i v-if="enviando" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
                  Crear y elegir
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
