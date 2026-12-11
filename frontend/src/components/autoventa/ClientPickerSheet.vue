<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const props = defineProps({
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['close', 'seleccionar'])

const auth = useAuthStore()
const toast = useToastStore()

const CATEGORIAS = [
  { value: 'kiosco', label: 'Kiosco' },
  { value: 'almacen', label: 'Almacén' },
  { value: 'supermercado', label: 'Supermercado' },
  { value: 'bar', label: 'Bar' },
  { value: 'otros', label: 'Otros' },
]

const busqueda = ref('')
const filtroZona = ref('')
const clientes = ref([])
const cargando = ref(false)

const creando = ref(false)
const enviando = ref(false)
const zonas = ref([])
const subzonas = ref([])
const form = ref({ nombre: '', telefono: '', direccion: '', zona_id: '', subzona_id: '', categoria_comercio: '' })
const errorForm = ref('')

// El alta de clientes exige admin/encargado o el permiso especial
// `gestionar_clientes`; el preventista sin permiso recibe 403.
const puedeCrear = computed(() => auth.isEncargado)

const zonasFiltro = computed(() => {
  const counts = new Map()
  const nombres = new Map()
  let sinZona = 0
  for (const z of zonas.value) nombres.set(z.id, z.nombre)
  for (const c of clientes.value) {
    if (c.zona_id == null) { sinZona++; continue }
    counts.set(c.zona_id, (counts.get(c.zona_id) || 0) + 1)
    if (!nombres.has(c.zona_id)) nombres.set(c.zona_id, c.zona_nombre || `Zona ${c.zona_id}`)
  }
  return {
    zonas: [...nombres.entries()]
      .map(([id, nombre]) => ({ id, nombre, n: counts.get(id) || 0 }))
      .sort((a, b) => String(a.nombre).localeCompare(String(b.nombre))),
    sinZona,
  }
})

const filtrados = computed(() => {
  let base = clientes.value
  if (filtroZona.value === 'sin_zona') {
    base = base.filter(c => c.zona_id == null)
  } else if (filtroZona.value) {
    base = base.filter(c => String(c.zona_id) === String(filtroZona.value))
  }
  const q = busqueda.value.trim().toLowerCase()
  if (!q) return base
  return base.filter(c =>
    String(c.nombre || '').toLowerCase().includes(q) ||
    String(c.codigo_cliente || '').toLowerCase().includes(q) ||
    String(c.numero_documento || '').includes(q)
  )
})

async function cargarZonas() {
  try {
    const data = await api.get('/api/zonas', { solo_activas: true })
    zonas.value = Array.isArray(data) ? data : data?.data || []
  } catch { /* noop */ }
}

async function cargarClientes() {
  cargando.value = true
  try {
    // La cartera completa, igual que la pantalla de Zonas: el filtro de zona
    // se resuelve en el cliente sin volver a pegarle al backend.
    clientes.value = await api.get('/api/clientes', { order_by: 'codigo', page_size: 1000 })
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los clientes')
  } finally {
    cargando.value = false
  }
}

watch(() => props.open, async (abierto) => {
  if (!abierto) return
  busqueda.value = ''
  filtroZona.value = ''
  creando.value = false
  errorForm.value = ''
  await Promise.all([
    cargarClientes(),
    zonas.value.length ? Promise.resolve() : cargarZonas(),
  ])
})

function elegir(c) {
  emit('seleccionar', c)
  emit('close')
}

function abrirForm() {
  creando.value = true
  errorForm.value = ''
  if (!zonas.value.length) cargarZonas()
}

async function onZonaChange() {
  form.value.subzona_id = ''
  subzonas.value = []
  if (!form.value.zona_id) return
  try {
    const data = await api.get('/api/subzonas', { zona_id: form.value.zona_id, solo_activas: true })
    subzonas.value = Array.isArray(data) ? data : data?.data || []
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
    const creado = await api.post('/api/clientes', {
      nombre: form.value.nombre.trim(),
      telefono: form.value.telefono.trim() || null,
      direccion: form.value.direccion.trim() || null,
      zona_id: form.value.zona_id || null,
      subzona_id: form.value.subzona_id || null,
      categoria_comercio: form.value.categoria_comercio || null,
    })
    toast.success(`Cliente ${creado.nombre} creado`)
    form.value = { nombre: '', telefono: '', direccion: '', zona_id: '', subzona_id: '', categoria_comercio: '' }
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
            </div>
            <div class="pb-3">
              <div class="relative">
                <i class="fa-solid fa-magnifying-glass absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
                <input
                  v-model="busqueda"
                  type="text"
                  enterkeyhint="search"
                  autocomplete="off"
                  placeholder="Nombre, código o documento"
                  class="w-full pl-9 pr-9 py-2.5 text-sm rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/30"
                />
                <button
                  v-if="busqueda"
                  type="button"
                  aria-label="Limpiar"
                  class="absolute right-2 top-1/2 -translate-y-1/2 w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800"
                  @click="busqueda = ''"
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
                >
                  <option value="">Todas las zonas ({{ clientes.length }})</option>
                  <option v-for="z in zonasFiltro.zonas" :key="z.id" :value="String(z.id)">
                    {{ z.nombre }}{{ z.n ? ` (${z.n})` : '' }}
                  </option>
                  <option v-if="zonasFiltro.sinZona" value="sin_zona">Sin zona ({{ zonasFiltro.sinZona }})</option>
                </select>
                <i class="fa-solid fa-chevron-down absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 text-[10px] pointer-events-none"></i>
              </div>
            </div>
          </div>

          <!-- Lista -->
          <div class="flex-1 overflow-y-auto px-3 pb-4 space-y-1.5">
            <div v-if="cargando" class="space-y-1.5">
              <div v-for="i in 6" :key="i" class="h-12 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
            </div>

            <template v-else>
              <button
                v-for="c in filtrados"
                :key="c.id"
                type="button"
                class="w-full flex items-center gap-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 px-3 py-2.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 transition-colors hover:border-brand-300 dark:hover:border-brand-700 active:bg-slate-50 dark:active:bg-slate-800"
                @click="elegir(c)"
              >
                <span class="w-8 h-8 shrink-0 rounded-full bg-brand-100 dark:bg-brand-900/40 text-brand-700 dark:text-brand-300 flex items-center justify-center text-xs font-bold">
                  {{ (c.nombre || '?').trim().charAt(0).toUpperCase() }}
                </span>
                <span class="min-w-0 flex-1">
                  <span class="flex items-center gap-1.5">
                    <span class="text-sm font-bold truncate text-slate-900 dark:text-white">{{ c.nombre }}</span>
                    <span class="shrink-0 text-[10px] font-mono-data text-slate-400">{{ c.codigo_cliente }}</span>
                  </span>
                  <span class="block text-[10px] text-slate-500 dark:text-slate-400 truncate">
                    {{ c.zona_nombre || c.subzona_nombre || 'Sin zona' }}
                    <span v-if="c.lista_precio_nombre"> · {{ c.lista_precio_nombre }}</span>
                    <span v-if="Number(c.saldo_cta_corriente) > 0"> · Saldo {{ fc(c.saldo_cta_corriente) }}</span>
                  </span>
                </span>
                <i class="fa-solid fa-chevron-right text-[10px] text-slate-300"></i>
              </button>

              <p v-if="!filtrados.length" class="text-center text-xs text-slate-400 py-8">
                No hay clientes que coincidan.
              </p>
            </template>
          </div>

          <!-- Footer: alta de cliente -->
          <div class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
            <template v-if="!creando">
              <button
                v-if="puedeCrear"
                type="button"
                class="w-full py-2.5 rounded-xl border-2 border-dashed border-brand-300 dark:border-brand-800 text-brand-700 dark:text-brand-300 text-xs font-bold hover:bg-brand-50 dark:hover:bg-brand-900/20 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                @click="abrirForm"
              >
                <i class="fa-solid fa-user-plus mr-1"></i> Nuevo cliente
              </button>
              <p v-else class="text-[10px] text-center text-slate-400">
                Solo un admin o encargado puede dar de alta clientes.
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
                  @change="onZonaChange"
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
                v-model="form.categoria_comercio"
                class="w-full px-2 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 outline-none focus:border-brand-500"
              >
                <option value="">Categoría de comercio</option>
                <option v-for="c in CATEGORIAS" :key="c.value" :value="c.value">{{ c.label }}</option>
              </select>

              <p v-if="errorForm" class="text-[11px] text-red-600 dark:text-red-400 font-semibold">{{ errorForm }}</p>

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
