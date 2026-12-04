<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between gap-3">
      <div>
        <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">Zonas</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400">Clientes por zona y reasignación masiva.</p>
      </div>
      <BaseButton variant="primary" size="sm" @click="abrirNueva">
        <i class="fa-solid fa-plus text-sm"></i>
        Nueva zona
      </BaseButton>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      <div
        v-for="z in zonas"
        :key="z.id"
        class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-2"
        :class="expandida === z.id ? 'sm:col-span-2 lg:col-span-3' : ''"
      >
        <div class="flex items-center gap-2">
          <span class="w-4 h-4 rounded-full border border-slate-200 shrink-0" :style="{ background: z.color || '#cbd5e1' }"></span>
          <span v-if="z.codigo" class="font-mono-data font-bold text-brand-600 dark:text-brand-400">{{ z.codigo }}</span>
          <span class="font-semibold text-slate-900 dark:text-white truncate">{{ z.nombre }}</span>
          <BaseBadge v-if="!z.activo" variant="default" size="xs">inactiva</BaseBadge>
          <div class="ml-auto flex items-center gap-1">
            <button
              type="button"
              class="px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
              @click="alternar(z.id)"
            >
              Clientes ({{ clientesDe(z.id).length }}) <i class="fa-solid" :class="expandida === z.id ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
            </button>
            <BaseButton variant="ghost" size="sm" icon-only title="Editar" @click="abrirEditar(z)">
              <i class="fa-solid fa-pen-to-square"></i>
            </BaseButton>
          </div>
        </div>

        <div class="flex flex-wrap gap-1">
          <span
            v-for="d in z.dias_reparto"
            :key="d"
            class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300"
          >{{ DIAS[d] }}</span>
          <span v-if="!z.dias_reparto.length" class="text-[11px] text-slate-400">Sin días asignados</span>
        </div>

        <div v-if="expandida === z.id" class="border-t border-slate-100 dark:border-slate-800 pt-2 space-y-2">
          <div class="flex flex-wrap items-center gap-2">
            <button type="button" class="text-[11px] font-semibold text-brand-600" @click="toggleTodos(z.id)">
              {{ todosSeleccionados(z.id) ? 'Deseleccionar todos' : 'Seleccionar todos' }}
            </button>
            <span class="text-[11px] text-slate-400">{{ seleccion.length }} seleccionado(s)</span>
          </div>

          <div v-if="clientesDe(z.id).length" class="divide-y divide-slate-100 dark:divide-slate-800 max-h-80 overflow-y-auto rounded-lg border border-slate-100 dark:border-slate-800">
            <label v-for="c in clientesDe(z.id)" :key="c.id" class="flex items-center gap-2 px-2 py-1.5">
              <input type="checkbox" class="rounded border-slate-300" :checked="seleccion.includes(c.id)" @change="toggleCliente(c.id)" />
              <span class="font-mono-data font-bold text-[11px] text-brand-600 dark:text-brand-400 w-14 shrink-0">{{ c.codigo_cliente }}</span>
              <span class="text-xs text-slate-800 dark:text-slate-100 truncate flex-1">{{ c.nombre }}</span>
              <span class="text-[10px] text-slate-400 shrink-0">{{ c.subzona_nombre || 'Sin subzona' }}</span>
            </label>
          </div>
          <p v-else class="text-[11px] text-slate-400 py-2">Esta zona no tiene clientes.</p>

          <div v-if="seleccion.length" class="flex flex-wrap items-end gap-2 bg-slate-50 dark:bg-slate-800/50 rounded-xl p-2">
            <label class="text-[11px] font-semibold text-slate-500">
              Mover a zona
              <select v-model="destinoZonaId" class="mt-1 block px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" @change="destinoSubzonaId = ''">
                <option value="">Elegir zona…</option>
                <option v-for="dest in zonas" :key="dest.id" :value="dest.id">{{ dest.codigo ? dest.codigo + ' · ' : '' }}{{ dest.nombre }}</option>
              </select>
            </label>
            <label v-if="destinoZonaId" class="text-[11px] font-semibold text-slate-500">
              Subzona
              <select v-model="destinoSubzonaId" class="mt-1 block px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
                <option value="">Sin subzona</option>
                <option v-for="s in destinoSubzonas" :key="s.id" :value="s.id">{{ s.codigo ? s.codigo + ' · ' : '' }}{{ s.nombre }}</option>
              </select>
            </label>
            <button
              type="button"
              class="px-3 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-bold disabled:opacity-50"
              :disabled="!destinoZonaId || moviendo"
              @click="moverSeleccionados"
            >
              <i :class="moviendo ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-arrow-right-arrow-left'"></i>
              Mover {{ seleccion.length }}
            </button>
          </div>
        </div>
      </div>

      <div v-if="!zonas.length" class="sm:col-span-2 lg:col-span-3 text-center text-sm text-slate-400 py-10">
        No hay zonas cargadas.
      </div>
    </div>

    <!-- Clientes sin zona -->
    <div v-if="clientesDe(null).length" class="bg-white dark:bg-slate-900 rounded-2xl border border-amber-200 dark:border-amber-800/50 p-4 space-y-2">
      <button type="button" class="flex items-center gap-2 w-full text-left" @click="alternar(null)">
        <span class="text-sm font-bold text-amber-700 dark:text-amber-300">Sin zona ({{ clientesDe(null).length }})</span>
        <i class="fa-solid text-amber-500" :class="expandida === null ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
      </button>
      <div v-if="expandida === null" class="space-y-2">
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="text-[11px] font-semibold text-brand-600" @click="toggleTodos(null)">
            {{ todosSeleccionados(null) ? 'Deseleccionar todos' : 'Seleccionar todos' }}
          </button>
          <span class="text-[11px] text-slate-400">{{ seleccion.length }} seleccionado(s)</span>
        </div>
        <div class="divide-y divide-slate-100 dark:divide-slate-800 max-h-80 overflow-y-auto rounded-lg border border-slate-100 dark:border-slate-800">
          <label v-for="c in clientesDe(null)" :key="c.id" class="flex items-center gap-2 px-2 py-1.5">
            <input type="checkbox" class="rounded border-slate-300" :checked="seleccion.includes(c.id)" @change="toggleCliente(c.id)" />
            <span class="font-mono-data font-bold text-[11px] text-brand-600 dark:text-brand-400 w-14 shrink-0">{{ c.codigo_cliente }}</span>
            <span class="text-xs text-slate-800 dark:text-slate-100 truncate flex-1">{{ c.nombre }}</span>
          </label>
        </div>
        <div v-if="seleccion.length" class="flex flex-wrap items-end gap-2 bg-slate-50 dark:bg-slate-800/50 rounded-xl p-2">
          <label class="text-[11px] font-semibold text-slate-500">
            Asignar a zona
            <select v-model="destinoZonaId" class="mt-1 block px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" @change="destinoSubzonaId = ''">
              <option value="">Elegir zona…</option>
              <option v-for="dest in zonas" :key="dest.id" :value="dest.id">{{ dest.codigo ? dest.codigo + ' · ' : '' }}{{ dest.nombre }}</option>
            </select>
          </label>
          <label v-if="destinoZonaId" class="text-[11px] font-semibold text-slate-500">
            Subzona
            <select v-model="destinoSubzonaId" class="mt-1 block px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
              <option value="">Sin subzona</option>
              <option v-for="s in destinoSubzonas" :key="s.id" :value="s.id">{{ s.codigo ? s.codigo + ' · ' : '' }}{{ s.nombre }}</option>
            </select>
          </label>
          <button
            type="button"
            class="px-3 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-bold disabled:opacity-50"
            :disabled="!destinoZonaId || moviendo"
            @click="moverSeleccionados"
          >
            <i :class="moviendo ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-arrow-right-arrow-left'"></i>
            Asignar {{ seleccion.length }}
          </button>
        </div>
      </div>
    </div>

    <BaseModal v-model="showModal" :title="editando ? 'Editar zona' : 'Nueva zona'" size="md">
      <form class="space-y-4" @submit.prevent="guardar">
        <div class="grid grid-cols-3 gap-2">
          <BaseInput v-model="form.codigo" label="Prefijo" placeholder="A" maxlength="3" required class="col-span-1" />
          <BaseInput v-model="form.nombre" label="Nombre" placeholder="Ej: Centro" required class="col-span-2" />
        </div>

        <div>
          <p class="text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Días de reparto</p>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="(label, i) in DIAS"
              :key="i"
              type="button"
              class="px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition"
              :class="form.dias_reparto.includes(i)
                ? 'bg-brand-600 border-brand-600 text-white'
                : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
              @click="toggleDia(i)"
            >{{ label }}</button>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <label class="text-xs font-semibold text-slate-600 dark:text-slate-300">Color</label>
          <input v-model="form.color" type="color" class="w-12 h-9 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent" />
          <button type="button" class="text-xs text-slate-400 hover:text-slate-600" @click="form.color = '#3b82f6'">Usar azul</button>
        </div>

        <label class="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
          <input v-model="form.activo" type="checkbox" class="rounded border-slate-300" />
          Activa
        </label>

        <div v-if="editando" class="border-t border-slate-100 dark:border-slate-800 pt-3 space-y-2">
          <p class="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">Subzonas</p>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="s in subzonasDeEditando"
              :key="s.id"
              type="button"
              class="px-2 py-1 rounded-lg text-[11px] font-semibold border"
              :class="s.activo ? 'bg-brand-50 dark:bg-brand-900/30 border-brand-200 dark:border-brand-800 text-brand-700 dark:text-brand-300' : 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-400'"
              @click="toggleSubzona(s)"
            >{{ s.codigo }} · {{ s.nombre }}</button>
            <span v-if="!subzonasDeEditando.length" class="text-[11px] text-slate-400">Sin subzonas.</span>
          </div>
          <div class="grid grid-cols-3 gap-2">
            <input v-model="nuevaSub.codigo" maxlength="3" placeholder="a" class="px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" />
            <input v-model="nuevaSub.nombre" placeholder="Nombre subzona" class="col-span-2 px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" />
          </div>
          <button type="button" class="w-full py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="agregarSubzona">Agregar subzona</button>
        </div>

        <div class="flex justify-end gap-3 pt-1">
          <BaseButton type="button" variant="secondary" @click="showModal = false">Cancelar</BaseButton>
          <BaseButton type="submit" variant="primary" :loading="guardando" :disabled="guardando || !form.nombre.trim() || !form.codigo.trim()">
            <i class="fa-solid fa-check"></i>
            {{ editando ? 'Guardar cambios' : 'Crear zona' }}
          </BaseButton>
        </div>
      </form>
    </BaseModal>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'

const toast = useToastStore()
const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

const zonas = ref([])
const subzonas = ref([])
const clientes = ref([])
const showModal = ref(false)
const editando = ref(null)
const guardando = ref(false)
const nuevaSub = reactive({ codigo: '', nombre: '' })

const expandida = ref(undefined)
const seleccion = ref([])
const destinoZonaId = ref('')
const destinoSubzonaId = ref('')
const moviendo = ref(false)

const form = reactive({ codigo: '', nombre: '', dias_reparto: [], color: '#3b82f6', activo: true })
const subzonasDeEditando = computed(() =>
  subzonas.value.filter(s => s.zona_id === editando.value?.id)
)
const destinoSubzonas = computed(() => {
  const zid = destinoZonaId.value ? Number(destinoZonaId.value) : null
  return subzonas.value.filter(s => s.activo !== false && (zid == null || s.zona_id === zid))
})

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }

function clientesDe(zonaId) {
  const objetivo = zonaId ?? null
  return clientes.value.filter(c => (c.zona_id ?? null) === objetivo)
}

function alternar(zonaId) {
  const objetivo = zonaId ?? null
  expandida.value = expandida.value === objetivo ? undefined : objetivo
  seleccion.value = []
  destinoZonaId.value = ''
  destinoSubzonaId.value = ''
}

function toggleCliente(id) {
  const idx = seleccion.value.indexOf(id)
  if (idx === -1) seleccion.value.push(id)
  else seleccion.value.splice(idx, 1)
}

function todosSeleccionados(zonaId) {
  const lista = clientesDe(zonaId)
  return lista.length > 0 && lista.every(c => seleccion.value.includes(c.id))
}

function toggleTodos(zonaId) {
  const lista = clientesDe(zonaId)
  if (todosSeleccionados(zonaId)) {
    const ids = new Set(lista.map(c => c.id))
    seleccion.value = seleccion.value.filter(id => !ids.has(id))
  } else {
    const actuales = new Set(seleccion.value)
    for (const c of lista) actuales.add(c.id)
    seleccion.value = [...actuales]
  }
}

async function moverSeleccionados() {
  if (!seleccion.value.length) return
  if (!destinoZonaId.value) { toast.warning('Elegí la zona de destino'); return }
  moviendo.value = true
  try {
    const resp = await api.post('/api/clientes/reasignar', {
      cliente_ids: [...seleccion.value],
      zona_id: Number(destinoZonaId.value),
      subzona_id: destinoSubzonaId.value ? Number(destinoSubzonaId.value) : null,
      renumerar: true,
    })
    toast.success(`${resp?.afectados ?? seleccion.value.length} cliente(s) movidos`)
    seleccion.value = []
    destinoZonaId.value = ''
    destinoSubzonaId.value = ''
    await cargarClientes()
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudieron mover los clientes')
  } finally {
    moviendo.value = false
  }
}

async function cargarClientes() {
  try {
    clientes.value = _lista(await api.get('/api/clientes', { page_size: 1000, order_by: 'codigo' }))
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los clientes')
  }
}

async function cargar() {
  try {
    const [data, subs] = await Promise.all([
      api.get('/api/zonas'),
      api.get('/api/subzonas').catch(() => []),
    ])
    zonas.value = _lista(data)
    subzonas.value = _lista(subs)
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar las zonas')
  }
  await cargarClientes()
}

function abrirNueva() {
  editando.value = null
  Object.assign(form, { codigo: '', nombre: '', dias_reparto: [], color: '#3b82f6', activo: true })
  showModal.value = true
}

function abrirEditar(zona) {
  editando.value = zona
  Object.assign(form, {
    codigo: zona.codigo || '',
    nombre: zona.nombre,
    dias_reparto: [...(zona.dias_reparto || [])],
    color: zona.color || '#3b82f6',
    activo: zona.activo !== false,
  })
  nuevaSub.codigo = ''
  nuevaSub.nombre = ''
  showModal.value = true
}

async function agregarSubzona() {
  if (!editando.value || !nuevaSub.nombre.trim()) return
  try {
    const sub = await api.post('/api/subzonas', {
      zona_id: editando.value.id,
      codigo: nuevaSub.codigo || null,
      nombre: nuevaSub.nombre.trim(),
    })
    subzonas.value.push(sub)
    nuevaSub.codigo = ''
    nuevaSub.nombre = ''
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo agregar la subzona')
  }
}

async function toggleSubzona(sub) {
  try {
    const resp = await api.post(`/api/subzonas/${sub.id}/${sub.activo ? 'desactivar' : 'activar'}`, {})
    Object.assign(sub, resp)
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo cambiar la subzona')
  }
}

function toggleDia(dia) {
  const idx = form.dias_reparto.indexOf(dia)
  if (idx === -1) form.dias_reparto.push(dia)
  else form.dias_reparto.splice(idx, 1)
}

async function guardar() {
  const payload = {
    codigo: form.codigo || null,
    nombre: form.nombre.trim(),
    dias_reparto: [...form.dias_reparto].sort((a, b) => a - b),
    color: form.color || null,
    activo: form.activo,
  }
  guardando.value = true
  try {
    if (editando.value) {
      const actualizada = await api.put(`/api/zonas/${editando.value.id}`, payload)
      const idx = zonas.value.findIndex(z => z.id === editando.value.id)
      if (idx !== -1) zonas.value[idx] = actualizada
      toast.success('Zona actualizada')
    } else {
      const nueva = await api.post('/api/zonas', payload)
      zonas.value.push(nueva)
      toast.success('Zona creada')
    }
    showModal.value = false
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo guardar la zona')
  } finally {
    guardando.value = false
  }
}

onMounted(cargar)
</script>
