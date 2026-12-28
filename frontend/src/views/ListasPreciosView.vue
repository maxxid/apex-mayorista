<template>
  <div class="space-y-4">
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
      <div>
        <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">Listas de precios</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400">Los clientes sin lista propia usan la general. Si una lista no tiene un producto, vale el precio de la general.</p>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
        <h2 class="text-sm font-bold text-slate-800 dark:text-slate-100">Nueva lista</h2>
        <input
          v-model="nueva.nombre"
          placeholder="Nombre de la lista"
          class="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
        />
        <button
          type="button"
          class="w-full px-3 py-2 rounded-lg bg-brand-600 text-white text-sm font-semibold hover:bg-brand-700 transition disabled:opacity-50"
          :disabled="!nueva.nombre.trim() || guardando"
          @click="crearLista"
        >Crear lista</button>

        <div class="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-2">
          <h2 class="text-sm font-bold text-slate-800 dark:text-slate-100">Listas</h2>
          <button
            v-for="l in listas"
            :key="l.id"
            type="button"
            class="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg border text-left text-sm transition"
            :class="l.id === seleccionada ? 'border-brand-400 bg-brand-50 dark:bg-brand-900/20' : 'border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800'"
            @click="seleccionar(l)"
          >
            <span class="min-w-0 truncate text-slate-800 dark:text-slate-100">{{ l.nombre }}</span>
            <span class="flex items-center gap-1 shrink-0">
              <span v-if="l.es_default" class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700">general</span>
              <span v-if="!l.activo" class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-slate-200 text-slate-500">inactiva</span>
            </span>
          </button>
        </div>
      </div>

      <div class="lg:col-span-2 space-y-4">
        <div v-if="!listaSel" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 text-sm text-slate-500">
          Elegí una lista para actualizar precios.
        </div>

        <template v-else>
          <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
            <div class="flex flex-col sm:flex-row gap-2 sm:items-end">
              <label class="flex-1 text-xs font-semibold text-slate-600 dark:text-slate-300">
                Nombre
                <input
                  v-model="edicion.nombre"
                  class="mt-1 w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
                />
              </label>
              <button
                type="button"
                class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                @click="guardarLista"
              >Guardar nombre</button>
              <button
                v-if="!listaSel.es_default"
                type="button"
                class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                @click="toggleActiva"
              >{{ listaSel.activo ? 'Desactivar' : 'Activar' }}</button>
            </div>
          </div>

          <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
            <h2 class="text-sm font-bold text-slate-800 dark:text-slate-100">Aumento porcentual</h2>
            <div class="flex flex-wrap items-end gap-2">
              <label class="text-xs font-semibold text-slate-600 dark:text-slate-300">
                Aumento %
                <input
                  v-model.number="aumento.porcentaje"
                  type="number"
                  step="0.01"
                  class="mt-1 w-28 px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 text-right outline-none focus:border-brand-500"
                />
              </label>
              <label class="text-xs font-semibold text-slate-600 dark:text-slate-300">
                Redondeo
                <select
                  v-model.number="aumento.redondeo"
                  class="mt-1 block px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
                >
                  <option :value="2">Con centavos</option>
                  <option :value="0">A $1</option>
                  <option :value="-1">A $10</option>
                  <option :value="-2">A $100</option>
                </select>
              </label>
              <button
                type="button"
                class="px-3 py-2 rounded-lg bg-slate-800 text-white text-sm font-semibold hover:bg-slate-900 transition disabled:opacity-50"
                :disabled="previsualizando"
                @click="previsualizar"
              >{{ previsualizando ? 'Calculando…' : 'Vista previa' }}</button>
              <button
                v-if="preview.length"
                type="button"
                class="px-3 py-2 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition disabled:opacity-50"
                :disabled="aplicando"
                @click="aplicar"
              >{{ aplicando ? 'Aplicando…' : `Aplicar a ${preview.length}` }}</button>
            </div>

            <div v-if="preview.length" class="overflow-x-auto">
              <table class="w-full text-xs">
                <thead>
                  <tr class="text-slate-500 dark:text-slate-400 text-left">
                    <th class="py-1 pr-3">Producto</th>
                    <th class="py-1 px-3 text-right">Unidad (viejo → nuevo)</th>
                    <th class="py-1 pl-3 text-right">Bulto (viejo → nuevo)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="f in preview" :key="f.producto_id" class="border-t border-slate-100 dark:border-slate-800">
                    <td class="py-1 pr-3 text-slate-700 dark:text-slate-200 truncate max-w-[140px]">{{ f.nombre }}</td>
                    <td class="py-1 px-3 text-right font-mono-data text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {{ fc(f.precio_unidad_viejo) }} → <strong class="text-emerald-600 dark:text-emerald-400">{{ fc(f.precio_unidad_nuevo) }}</strong>
                    </td>
                    <td class="py-1 pl-3 text-right font-mono-data text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      <template v-if="f.precio_bulto_viejo != null">
                        {{ fc(f.precio_bulto_viejo) }} → <strong class="text-emerald-600 dark:text-emerald-400">{{ fc(f.precio_bulto_nuevo) }}</strong>
                      </template>
                      <span v-else class="text-slate-400">—</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-else class="text-xs text-slate-400">La vista previa es obligatoria antes de aplicar.</p>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()

const listas = ref([])
const seleccionada = ref(null)
const nueva = reactive({ nombre: '' })
const edicion = reactive({ nombre: '' })
const aumento = reactive({ porcentaje: 10, redondeo: 2 })
const preview = ref([])
const guardando = ref(false)
const previsualizando = ref(false)
const aplicando = ref(false)

// Lo que se aplica es siempre lo que se vio: si cambia el % o el redondeo hay
// que volver a pedir la vista previa.
watch(() => [aumento.porcentaje, aumento.redondeo], () => { preview.value = [] })

const listaSel = computed(() => listas.value.find(l => l.id === seleccionada.value) || null)

async function cargar() {
  try {
    const data = await api.get('/api/listas-precios')
    listas.value = Array.isArray(data) ? data : (data?.data || [])
    if (!seleccionada.value && listas.value.length) seleccionar(listas.value[0])
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar las listas')
  }
}

function seleccionar(lista) {
  seleccionada.value = lista.id
  edicion.nombre = lista.nombre
  preview.value = []
}

async function crearLista() {
  const nombre = nueva.nombre.trim()
  if (!nombre) return
  guardando.value = true
  try {
    const lista = await api.post('/api/listas-precios', { nombre })
    lista.activo = lista.activo !== false
    listas.value.push(lista)
    nueva.nombre = ''
    seleccionar(lista)
    toast.success('Lista creada')
  } catch (e) {
    toast.error(e?.message || 'No se pudo crear la lista')
  } finally {
    guardando.value = false
  }
}

async function guardarLista() {
  if (!listaSel.value) return
  try {
    const lista = await api.put(`/api/listas-precios/${listaSel.value.id}`, { nombre: edicion.nombre.trim() })
    Object.assign(listaSel.value, lista)
    toast.success('Lista actualizada')
  } catch (e) {
    toast.error(e?.message || 'No se pudo actualizar')
  }
}

async function toggleActiva() {
  if (!listaSel.value) return
  try {
    const lista = await api.put(`/api/listas-precios/${listaSel.value.id}`, { activo: !listaSel.value.activo })
    Object.assign(listaSel.value, lista)
  } catch (e) {
    toast.error(e?.message || 'No se pudo cambiar el estado')
  }
}

async function previsualizar() {
  if (!listaSel.value) return
  previsualizando.value = true
  try {
    const resp = await api.post(`/api/listas-precios/${listaSel.value.id}/aumento/preview`, {
      porcentaje: Number(aumento.porcentaje) || 0,
      redondeo: Number(aumento.redondeo) || 0,
    })
    preview.value = resp?.filas || []
    if (!preview.value.length) toast.info('La lista no tiene precios cargados')
  } catch (e) {
    toast.error(e?.message || 'No se pudo calcular la vista previa')
  } finally {
    previsualizando.value = false
  }
}

async function aplicar() {
  if (!listaSel.value || !preview.value.length) return
  aplicando.value = true
  try {
    const resp = await api.post(`/api/listas-precios/${listaSel.value.id}/aumento`, {
      porcentaje: Number(aumento.porcentaje) || 0,
      redondeo: Number(aumento.redondeo) || 0,
    })
    toast.success(`${resp?.afectados ?? preview.value.length} precio(s) actualizados`)
    preview.value = []
  } catch (e) {
    toast.error(e?.message || 'No se pudo aplicar el aumento')
  } finally {
    aplicando.value = false
  }
}

cargar()
</script>
