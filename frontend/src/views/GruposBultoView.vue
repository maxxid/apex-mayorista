<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()

const grupos = ref([])
const cargando = ref(false)
const grupoSel = ref(null)
const productos = ref([])
const cargandoProductos = ref(false)

const busqueda = ref('')
const resultados = ref([])
const buscando = ref(false)
const seleccionados = ref([])
const asignando = ref(false)

const showForm = ref(false)
const editando = ref(false)
const guardando = ref(false)
const form = ref({ nombre: '', unidades_por_bulto: 12, activo: true })
const errorForm = ref('')
const confirmarEliminar = ref(false)
let eliminarTimer = null

const idsAsignados = computed(() => new Set(productos.value.map(p => p.id)))
const resultadosDisponibles = computed(() =>
  resultados.value.filter(p => !idsAsignados.value.has(p.id))
)

async function cargarGrupos() {
  cargando.value = true
  try {
    grupos.value = await api.get('/api/grupos-bulto')
    if (grupoSel.value) {
      grupoSel.value = grupos.value.find(g => g.id === grupoSel.value.id) || null
    }
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los grupos')
  } finally {
    cargando.value = false
  }
}

async function seleccionar(g) {
  grupoSel.value = g
  busqueda.value = ''
  resultados.value = []
  seleccionados.value = []
  await cargarProductos()
}

async function cargarProductos() {
  if (!grupoSel.value) return
  cargandoProductos.value = true
  try {
    productos.value = await api.get(`/api/grupos-bulto/${grupoSel.value.id}/productos`, { page_size: 500 })
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los productos del grupo')
    productos.value = []
  } finally {
    cargandoProductos.value = false
  }
}

async function buscar() {
  if (!grupoSel.value) return
  buscando.value = true
  try {
    resultados.value = await api.get('/api/productos', {
      search: busqueda.value.trim() || undefined,
      solo_activos: true,
      page_size: 50,
    })
    seleccionados.value = []
  } catch (e) {
    toast.error(e?.message || 'No se pudieron buscar productos')
    resultados.value = []
  } finally {
    buscando.value = false
  }
}

function toggle(id) {
  const idx = seleccionados.value.indexOf(id)
  if (idx === -1) seleccionados.value.push(id)
  else seleccionados.value.splice(idx, 1)
}

async function asignar() {
  if (!grupoSel.value || !seleccionados.value.length) return
  asignando.value = true
  try {
    const resp = await api.post(`/api/grupos-bulto/${grupoSel.value.id}/productos`, {
      producto_ids: seleccionados.value,
    })
    toast.success(`${seleccionados.value.length} producto(s) asignados`)
    if (resp?.sin_descuento?.length) {
      toast.warning(`Sin precio de bulto más barato que la unidad, no van a descontar: ${resp.sin_descuento.join(', ')}`)
    }
    seleccionados.value = []
    await Promise.all([cargarProductos(), cargarGrupos()])
    await buscar()
  } catch (e) {
    toast.error(e?.message || 'No se pudieron asignar los productos')
  } finally {
    asignando.value = false
  }
}

async function quitar(p) {
  if (!grupoSel.value) return
  try {
    await api.delete(`/api/grupos-bulto/${grupoSel.value.id}/productos/${p.id}`)
    toast.success('Producto quitado del grupo')
    await Promise.all([cargarProductos(), cargarGrupos()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo quitar el producto')
  }
}

function abrirNuevo() {
  editando.value = false
  errorForm.value = ''
  form.value = { nombre: '', unidades_por_bulto: 12, activo: true }
  showForm.value = true
}

function abrirEditar(g) {
  editando.value = true
  errorForm.value = ''
  form.value = { nombre: g.nombre, unidades_por_bulto: g.unidades_por_bulto, activo: g.activo }
  showForm.value = true
}

async function guardar() {
  if (!form.value.nombre.trim()) {
    errorForm.value = 'El nombre es obligatorio'
    return
  }
  const unidades = Number(form.value.unidades_por_bulto)
  if (!(unidades >= 1)) {
    errorForm.value = 'El tamaño del bulto debe ser 1 o más'
    return
  }
  guardando.value = true
  errorForm.value = ''
  try {
    if (editando.value && grupoSel.value) {
      await api.put(`/api/grupos-bulto/${grupoSel.value.id}`, {
        nombre: form.value.nombre.trim(),
        unidades_por_bulto: unidades,
        activo: form.value.activo,
      })
      toast.success('Grupo actualizado')
    } else {
      const creado = await api.post('/api/grupos-bulto', {
        nombre: form.value.nombre.trim(),
        unidades_por_bulto: unidades,
        activo: form.value.activo,
      })
      toast.success('Grupo creado')
      showForm.value = false
      await cargarGrupos()
      const g = grupos.value.find(x => x.id === creado.id)
      if (g) await seleccionar(g)
      return
    }
    showForm.value = false
    await cargarGrupos()
  } catch (e) {
    errorForm.value = e?.message || 'No se pudo guardar el grupo'
  } finally {
    guardando.value = false
  }
}

async function eliminar() {
  if (!grupoSel.value) return
  if (!confirmarEliminar.value) {
    confirmarEliminar.value = true
    clearTimeout(eliminarTimer)
    eliminarTimer = setTimeout(() => { confirmarEliminar.value = false }, 3500)
    return
  }
  try {
    await api.delete(`/api/grupos-bulto/${grupoSel.value.id}`)
    toast.success('Grupo eliminado')
    grupoSel.value = null
    productos.value = []
    confirmarEliminar.value = false
    await cargarGrupos()
  } catch (e) {
    toast.error(e?.message || 'No se pudo eliminar el grupo')
    confirmarEliminar.value = false
  }
}

onMounted(cargarGrupos)
</script>

<template>
  <div class="max-w-5xl mx-auto space-y-4">
    <div class="flex items-start gap-3">
      <div class="min-w-0 flex-1">
        <h1 class="font-display font-bold text-xl text-slate-900 dark:text-white">Grupos de bulto</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400">
          Los productos del mismo grupo combinan unidades para completar un bulto mixto.
        </p>
      </div>
      <button
        type="button"
        class="shrink-0 px-3 py-2 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 transition-colors"
        @click="abrirNuevo"
      >
        <i class="fa-solid fa-plus mr-1"></i> Nuevo grupo
      </button>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-3">
      <!-- Grupos -->
      <div class="lg:col-span-1 space-y-1.5">
        <div v-if="cargando" class="space-y-1.5">
          <div v-for="i in 4" :key="i" class="h-14 rounded-xl bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
        </div>
        <template v-else>
          <button
            v-for="g in grupos"
            :key="g.id"
            type="button"
            class="w-full text-left rounded-xl border px-3 py-2.5 transition-colors"
            :class="grupoSel?.id === g.id
              ? 'border-brand-500 bg-brand-50 dark:bg-brand-900/30'
              : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-brand-300'"
            @click="seleccionar(g)"
          >
            <div class="flex items-center gap-2">
              <span class="text-sm font-bold text-slate-900 dark:text-white truncate">{{ g.nombre }}</span>
              <span v-if="!g.activo" class="text-[9px] font-bold px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-slate-500">INACTIVO</span>
              <span class="ml-auto text-[10px] font-mono-data text-slate-400">{{ g.unidades_por_bulto }} u.</span>
            </div>
            <p class="text-[10px] text-slate-400 mt-0.5">{{ g.cantidad_productos }} producto(s)</p>
          </button>
          <p v-if="!grupos.length" class="text-xs text-slate-400 text-center py-6">
            Todavía no hay grupos.
          </p>
        </template>
      </div>

      <!-- Detalle -->
      <div class="lg:col-span-2">
        <div v-if="!grupoSel" class="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center">
          <p class="text-sm font-bold text-slate-600 dark:text-slate-300">Elegí un grupo</p>
          <p class="text-xs text-slate-400 mt-1">O creá uno nuevo para agrupar alfajores, papas, etc.</p>
        </div>

        <div v-else class="space-y-3">
          <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
            <div class="flex items-center gap-2">
              <div class="min-w-0 flex-1">
                <h2 class="text-sm font-bold text-slate-900 dark:text-white">{{ grupoSel.nombre }}</h2>
                <p class="text-[10px] text-slate-400">Bulto de {{ grupoSel.unidades_por_bulto }} unidades</p>
              </div>
              <button type="button" class="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-[11px] font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800" @click="abrirEditar(grupoSel)">
                <i class="fa-solid fa-pen mr-1"></i> Editar
              </button>
              <button
                type="button"
                class="px-2.5 py-1.5 rounded-lg text-[11px] font-bold transition-colors"
                :class="confirmarEliminar ? 'bg-red-600 text-white' : 'text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20'"
                @click="eliminar"
              >
                {{ confirmarEliminar ? '¿Confirmar?' : 'Eliminar' }}
              </button>
            </div>
          </div>

          <!-- Asignados -->
          <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
            <div class="flex items-center gap-2 mb-2">
              <p class="text-xs font-bold text-slate-700 dark:text-slate-200 flex-1">
                Productos del grupo
              </p>
              <span class="text-[10px] font-mono-data text-slate-400">{{ productos.length }}</span>
            </div>
            <div v-if="cargandoProductos" class="space-y-1">
              <div v-for="i in 3" :key="i" class="h-10 rounded-lg bg-slate-200/70 dark:bg-slate-800/70 animate-pulse"></div>
            </div>
            <div v-else-if="!productos.length" class="text-[11px] text-slate-400 py-3">
              No hay productos asignados.
            </div>
            <div v-else class="space-y-1">
              <div
                v-for="p in productos"
                :key="p.id"
                class="flex items-center gap-2 rounded-lg bg-slate-50 dark:bg-slate-950 px-2.5 py-1.5"
              >
                <div class="min-w-0 flex-1">
                  <p class="text-[11px] font-semibold text-slate-800 dark:text-slate-100 truncate">{{ p.nombre }}</p>
                  <p class="text-[9px] text-slate-400">{{ p.codigo_barras }} · Stock {{ p.stock_actual }}</p>
                </div>
                <button
                  type="button"
                  class="w-7 h-7 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/20"
                  aria-label="Quitar del grupo"
                  @click="quitar(p)"
                ><i class="fa-solid fa-xmark"></i></button>
              </div>
            </div>
          </div>

          <!-- Agregar -->
          <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
            <p class="text-xs font-bold text-slate-700 dark:text-slate-200 mb-2">Agregar productos</p>
            <div class="flex gap-2">
              <input
                v-model="busqueda"
                type="text"
                placeholder="Buscar por nombre o código"
                class="flex-1 min-w-0 px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 outline-none focus:border-brand-500"
                @keyup.enter="buscar"
              />
              <button
                type="button"
                class="px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-800 text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors"
                :disabled="buscando"
                @click="buscar"
              >
                <i v-if="buscando" class="fa-solid fa-circle-notch animate-spin"></i>
                <i v-else class="fa-solid fa-magnifying-glass"></i>
              </button>
            </div>

            <div v-if="resultadosDisponibles.length" class="mt-2 max-h-64 overflow-y-auto space-y-1">
              <label
                v-for="p in resultadosDisponibles"
                :key="p.id"
                class="flex items-center gap-2 rounded-lg px-2.5 py-1.5 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
              >
                <input
                  type="checkbox"
                  class="accent-brand-600"
                  :checked="seleccionados.includes(p.id)"
                  @change="toggle(p.id)"
                />
                <div class="min-w-0 flex-1">
                  <p class="text-[11px] font-semibold text-slate-800 dark:text-slate-100 truncate">{{ p.nombre }}</p>
                  <p class="text-[9px] text-slate-400">
                    {{ p.codigo_barras }}
                    <span v-if="p.grupo_bulto_nombre" class="text-amber-600 dark:text-amber-400">· En {p.grupo_bulto_nombre}</span>
                    <span v-else>· Sin grupo</span>
                    · Stock {{ p.stock_actual }}
                  </p>
                </div>
                <span class="text-[10px] font-mono-data text-slate-400">{{ fc(p.precio_venta) }}</span>
              </label>
            </div>
            <p v-else-if="busqueda || resultados.length" class="text-[11px] text-slate-400 mt-2">
              No hay productos disponibles para agregar.
            </p>

            <button
              v-if="seleccionados.length"
              type="button"
              class="w-full mt-2 py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 transition-colors disabled:opacity-50"
              :disabled="asignando"
              @click="asignar"
            >
              <i v-if="asignando" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
              Asignar {{ seleccionados.length }} producto(s)
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal grupo -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        leave-active-class="transition duration-150 ease-in"
        leave-to-class="opacity-0"
      >
        <div v-if="showForm" class="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4" @click.self="showForm = false">
          <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-3xl shadow-2xl p-5 space-y-3">
            <div class="flex items-center gap-2">
              <h2 class="font-display font-bold text-base flex-1">{{ editando ? 'Editar grupo' : 'Nuevo grupo' }}</h2>
              <button type="button" aria-label="Cerrar" class="w-8 h-8 rounded-lg text-slate-400 hover:text-slate-600" @click="showForm = false">
                <i class="fa-solid fa-xmark"></i>
              </button>
            </div>
            <label class="block text-xs font-bold text-slate-600 dark:text-slate-300">Nombre</label>
            <input
              v-model="form.nombre"
              type="text"
              placeholder="Alfajores, Papas, ..."
              class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 outline-none focus:border-brand-500"
            />
            <label class="block text-xs font-bold text-slate-600 dark:text-slate-300">Unidades por bulto</label>
            <input
              v-model.number="form.unidades_por_bulto"
              type="number"
              min="1"
              class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 outline-none focus:border-brand-500"
            />
            <label class="flex items-center gap-2 text-xs font-semibold text-slate-600 dark:text-slate-300">
              <input v-model="form.activo" type="checkbox" class="accent-brand-600" />
              Activo
            </label>
            <p v-if="errorForm" class="text-[11px] text-red-600 dark:text-red-400">{{ errorForm }}</p>
            <button
              type="button"
              class="w-full py-3 rounded-2xl bg-brand-600 text-white text-sm font-bold hover:bg-brand-700 transition-colors disabled:opacity-50"
              :disabled="guardando"
              @click="guardar"
            >
              <i v-if="guardando" class="fa-solid fa-circle-notch animate-spin mr-1"></i>
              Guardar
            </button>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>
