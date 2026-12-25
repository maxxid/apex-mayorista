<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">Repartos</h1>
      <p class="text-xs text-slate-500 dark:text-slate-400">Armá la hoja de ruta y mirá el consolidado de carga.</p>
    </div>

    <!-- Armado -->
    <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-3">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Fecha
          <input v-model="fecha" type="date" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" @change="cargarRepartos" />
        </label>
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Zona
          <select v-model="zonaId" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
            <option value="">Sin zona</option>
            <option v-for="z in zonas" :key="z.id" :value="z.id">{{ z.nombre }}</option>
          </select>
        </label>
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Repartidor
          <select v-model="repartidorId" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
            <option value="">Sin asignar</option>
            <option v-for="u in repartidores" :key="u.id" :value="u.id">{{ u.nombre }}</option>
          </select>
        </label>
        <div class="flex items-end gap-2">
          <button type="button" class="flex-1 px-3 py-2 rounded-lg bg-brand-600 text-white text-xs font-bold disabled:opacity-50" :disabled="!zonaId || armando" @click="armarAuto">
            <i class="fa-solid fa-wand-magic-sparkles mr-1"></i> Armar automático
          </button>
          <button type="button" class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="crearVacio">
            Vacío
          </button>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <!-- Lista de repartos -->
      <div class="space-y-2">
        <p class="text-xs font-bold uppercase tracking-wider text-slate-400">Repartos del día</p>
        <button
          v-for="r in repartos"
          :key="r.id"
          type="button"
          class="w-full text-left bg-white dark:bg-slate-900 rounded-xl border p-3 transition"
          :class="detalle?.id === r.id ? 'border-brand-400' : 'border-slate-200 dark:border-slate-800'"
          @click="seleccionar(r)"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-semibold text-slate-800 dark:text-slate-100">#{{ r.id }} · {{ r.zona_nombre || 'Sin zona' }}</span>
            <span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">{{ r.estado }}</span>
          </div>
          <p class="text-[11px] text-slate-400 mt-1">{{ r.paradas }} parada(s) · {{ r.repartidor_nombre || 'Sin repartidor' }}</p>
        </button>
        <p v-if="!repartos.length" class="text-xs text-slate-400 py-6 text-center">No hay repartos para la fecha.</p>
      </div>

      <!-- Detalle -->
      <div v-if="detalle" class="lg:col-span-2 space-y-3">
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Reparto #{{ detalle.id }}</span>
            <span class="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300">{{ detalle.estado }}</span>
            <div class="ml-auto flex flex-wrap gap-1.5">
              <button v-if="siguienteEstado" type="button" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold" @click="avanzar">
                Pasar a {{ siguienteEstado }} <i class="fa-solid fa-arrow-right ml-0.5"></i>
              </button>
              <button v-if="detalle.estado === 'EN_PREPARACION'" type="button" class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cambiarEstado('PLANIFICADO')">
                Volver a planificado
              </button>
            </div>
          </div>
          <label v-if="detalle.estado !== 'CERRADO'" class="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-slate-500">
            Repartidor
            <select :value="detalle.repartidor_id ?? ''" :disabled="asignando || (detalle.estado === 'EN_RUTA' && !!detalle.repartidor_id)" class="px-2 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 disabled:opacity-60" @change="asignarRepartidor($event.target)">
              <option value="">Sin asignar</option>
              <option v-if="detalle.repartidor_id && !repartidores.some(u => u.id === detalle.repartidor_id)" :value="detalle.repartidor_id">{{ detalle.repartidor_nombre }}</option>
              <option v-for="u in repartidores" :key="u.id" :value="u.id">{{ u.nombre }}</option>
            </select>
            <span v-if="!detalle.repartidor_id" class="text-amber-600 dark:text-amber-400">Sin repartidor, nadie lo ve en su Hoja de Ruta.</span>
          </label>
          <p v-if="detalle.estado === 'EN_RUTA'" class="text-xs text-slate-500 dark:text-slate-400">
            Se cierra al rendir la plata, desde
            <router-link to="/caja" class="font-semibold text-brand-600 dark:text-brand-300 underline">Arqueos y Caja</router-link>.
          </p>
          <div v-if="warnings.length" class="space-y-1">
            <p v-for="(w, i) in warnings" :key="i" class="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/20 rounded-lg p-2">{{ w }}</p>
          </div>
        </div>

        <!-- Paradas -->
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-bold text-slate-800 dark:text-slate-100">Paradas</p>
              <p v-if="textoRecorrido" class="text-[11px] text-slate-500 dark:text-slate-400">{{ textoRecorrido }}</p>
            </div>
            <button
              v-if="puedeOrdenar"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="ordenando"
              @click="ordenarRecorrido"
            ><i class="fa-solid fa-route mr-1"></i> Ordenar recorrido</button>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800">
            <div v-for="(p, idx) in detalle.pedidos" :key="p.pedido_id" class="px-3 py-2 flex items-center gap-2">
              <span class="w-6 h-6 rounded-full bg-slate-100 dark:bg-slate-800 text-[11px] font-bold flex items-center justify-center text-slate-600 dark:text-slate-300">{{ idx + 1 }}</span>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-medium text-slate-800 dark:text-slate-100 truncate">{{ p.cliente_nombre }}</p>
                <p v-if="p.origen_recorrido === 'UBICADO'" class="text-[11px] font-medium text-brand-600 dark:text-brand-300">Nuevo en el recorrido: ubicado por cercanía</p>
                <p v-else-if="p.origen_recorrido === 'SIN_DATO'" class="text-[11px] font-medium text-amber-600 dark:text-amber-400">Nuevo y sin ubicación: acomodalo a mano</p>
                <p class="text-[11px] text-slate-400 truncate">{{ p.numero }} · {{ p.direccion || 'Sin dirección' }}</p>
              </div>
              <span class="text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</span>
              <div class="flex flex-col">
                <button type="button" class="text-[10px] text-slate-400 hover:text-brand-600" :disabled="idx === 0" @click="mover(idx, -1)"><i class="fa-solid fa-chevron-up"></i></button>
                <button type="button" class="text-[10px] text-slate-400 hover:text-brand-600" :disabled="idx === detalle.pedidos.length - 1" @click="mover(idx, 1)"><i class="fa-solid fa-chevron-down"></i></button>
              </div>
              <button v-if="['PLANIFICADO','EN_PREPARACION'].includes(detalle.estado)" type="button" class="w-6 h-6 text-rose-400" @click="quitar(p.pedido_id)"><i class="fa-solid fa-xmark text-xs"></i></button>
            </div>
            <p v-if="!detalle.pedidos.length" class="px-3 py-6 text-center text-xs text-slate-400">Sin paradas. Agregá pedidos pendientes abajo.</p>
          </div>
        </div>

        <!-- Pendientes -->
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Pedidos pendientes</span>
            <button type="button" class="text-[11px] font-semibold text-brand-600 disabled:opacity-40" :disabled="!seleccionPendientes.length" @click="agregarPendientes">
              Agregar ({{ seleccionPendientes.length }})
            </button>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 max-h-64 overflow-y-auto">
            <label v-for="p in pendientes" :key="p.id" class="px-3 py-2 flex items-center gap-2">
              <input v-model="seleccionPendientes" type="checkbox" :value="p.id" class="rounded border-slate-300" />
              <span class="min-w-0 flex-1">
                <span class="block text-sm text-slate-800 dark:text-slate-100 truncate">{{ p.cliente_nombre }}</span>
                <span class="flex items-center gap-1.5 text-[11px] text-slate-400 min-w-0">
                  <span class="shrink-0">{{ p.numero }}</span>
                  <span
                    class="shrink-0 text-[9px] font-bold px-1 py-0.5 rounded"
                    :class="p.estado === 'PREPARADO'
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                      : p.estado === 'REPROGRAMADO'
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'"
                  >{{ p.estado }}</span>
                  <span class="truncate">· {{ p.direccion || 'Sin dirección' }}</span>
                </span>
              </span>
              <span class="text-xs font-mono-data text-slate-600 dark:text-slate-300">{{ fc(p.total) }}</span>
            </label>
            <p v-if="!pendientes.length" class="px-3 py-5 text-center text-xs text-slate-400">No hay pedidos pendientes para esta zona/día.</p>
          </div>
        </div>

        <!-- Consolidado -->
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex items-center gap-2">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Consolidado de carga</span>
            <select v-model="agrupamiento" class="ml-auto px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200" @change="cargarConsolidado">
              <option value="producto">Por producto</option>
              <option value="rubro">Por rubro</option>
              <option value="producto_lote">Por producto y lote</option>
            </select>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-slate-500 dark:text-slate-400 text-left border-b border-slate-100 dark:border-slate-800">
                  <th class="px-3 py-1.5">{{ agrupamiento === 'rubro' ? 'Rubro' : 'Producto' }}</th>
                  <th class="px-2 py-1.5 text-right">Unidades</th>
                  <th class="px-2 py-1.5 text-right">Bultos</th>
                  <th class="px-2 py-1.5 text-right">Stock</th>
                  <th class="px-3 py-1.5 text-right">Falta</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(f, i) in consolidado" :key="i" class="border-b border-slate-50 dark:border-slate-800/50">
                  <td class="px-3 py-1.5 text-slate-700 dark:text-slate-200">
                    <template v-if="agrupamiento === 'rubro'">{{ f.rubro }} <span class="text-slate-400">({{ f.productos?.length }} prod.)</span></template>
                    <template v-else>{{ f.producto_nombre }} <span v-if="f.lote_codigo" class="text-slate-400">· lote {{ f.lote_codigo }}</span></template>
                  </td>
                  <td class="px-2 py-1.5 text-right font-mono-data">{{ f.cantidad_unidades }}</td>
                  <td class="px-2 py-1.5 text-right font-mono-data">
                    <template v-if="agrupamiento !== 'rubro'">{{ f.cantidad_bultos }} b + {{ f.unidades_sueltas }} u</template>
                    <span v-else class="text-slate-400">—</span>
                  </td>
                  <td class="px-2 py-1.5 text-right font-mono-data text-slate-500">{{ f.stock_actual ?? '—' }}</td>
                  <td class="px-3 py-1.5 text-right font-mono-data" :class="f.faltante > 0 ? 'text-red-500 font-bold' : 'text-slate-400'">{{ f.faltante ?? 0 }}</td>
                </tr>
                <tr v-if="!consolidado.length"><td colspan="5" class="px-3 py-6 text-center text-slate-400">Sin datos.</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const toast = useToastStore()

const hoy = new Date()
const fecha = ref(hoy.toISOString().slice(0, 10))
const zonas = ref([])
const repartidores = ref([])
const zonaId = ref('')
const repartidorId = ref('')
const repartos = ref([])
const detalle = ref(null)
const pendientes = ref([])
const seleccionPendientes = ref([])
const consolidado = ref([])
const agrupamiento = ref('producto')
const warnings = ref([])
const armando = ref(false)
const asignando = ref(false)
const ordenando = ref(false)

const SIGUIENTE = { PLANIFICADO: 'EN_PREPARACION', EN_PREPARACION: 'CARGADO', CARGADO: 'EN_RUTA' }
const siguienteEstado = computed(() => detalle.value ? SIGUIENTE[detalle.value.estado] : null)

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

async function cargarCatalogos() {
  try {
    const [zs, us] = await Promise.all([
      api.get('/api/zonas', { solo_activas: true }).catch(() => []),
      api.get('/api/repartos/repartidores').catch(() => []),
    ])
    zonas.value = _lista(zs)
    repartidores.value = _lista(us)
  } catch { /* catálogos opcionales */ }
}

async function cargarRepartos() {
  try {
    const resp = await api.get('/api/repartos', { fecha: fecha.value })
    repartos.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los repartos')
  }
}

async function crearVacio() {
  try {
    const resp = await api.post('/api/repartos', {
      fecha: fecha.value,
      zona_id: zonaId.value ? Number(zonaId.value) : null,
      repartidor_id: repartidorId.value ? Number(repartidorId.value) : null,
    })
    const r = _obj(resp)
    await cargarRepartos()
    await seleccionar(r)
  } catch (e) {
    toast.error(e?.message || 'No se pudo crear el reparto')
  }
}

async function armarAuto() {
  if (!zonaId.value) return
  armando.value = true
  try {
    const resp = await api.post('/api/repartos', {
      fecha: fecha.value,
      zona_id: Number(zonaId.value),
      repartidor_id: repartidorId.value ? Number(repartidorId.value) : null,
      armar_por_zona: true,
    })
    const r = _obj(resp)
    await cargarRepartos()
    await seleccionar(r)
    toast.success(`${r.paradas} pedido(s) en la hoja de ruta`)
  } catch (e) {
    toast.error(e?.message || 'No se pudo armar el reparto')
  } finally {
    armando.value = false
  }
}

async function seleccionar(r) {
  warnings.value = []
  try {
    const resp = await api.get(`/api/repartos/${r.id}`)
    detalle.value = _obj(resp)
    seleccionPendientes.value = []
    await Promise.all([cargarConsolidado(), cargarPendientes()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el reparto')
  }
}

async function cargarConsolidado() {
  if (!detalle.value) return
  try {
    const resp = await api.get(`/api/repartos/${detalle.value.id}/consolidado`, { agrupar_por: agrupamiento.value })
    consolidado.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo calcular el consolidado')
  }
}

async function cargarPendientes() {
  const zid = detalle.value?.zona_id || (zonaId.value ? Number(zonaId.value) : null)
  if (!zid) { pendientes.value = []; return }
  try {
    const resp = await api.get('/api/repartos/pendientes', { fecha: fecha.value, zona_id: zid })
    pendientes.value = _lista(resp)
  } catch { pendientes.value = [] }
}

async function agregarPendientes() {
  if (!seleccionPendientes.value.length) return
  try {
    const resp = await api.post(`/api/repartos/${detalle.value.id}/pedidos`, { pedido_ids: seleccionPendientes.value })
    detalle.value = _obj(resp)
    seleccionPendientes.value = []
    await Promise.all([cargarConsolidado(), cargarPendientes()])
    await cargarRepartos()
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudieron agregar los pedidos')
  }
}

async function quitar(pedidoId) {
  try {
    const resp = await api.delete(`/api/repartos/${detalle.value.id}/pedidos/${pedidoId}`)
    detalle.value = _obj(resp)
    await Promise.all([cargarConsolidado(), cargarPendientes()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo quitar')
  }
}

async function mover(idx, delta) {
  const paradas = [...detalle.value.pedidos]
  const j = idx + delta
  if (j < 0 || j >= paradas.length) return
  ;[paradas[idx], paradas[j]] = [paradas[j], paradas[idx]]
  const orden = {}
  paradas.forEach((p, i) => { orden[p.pedido_id] = i + 1 })
  try {
    const resp = await api.put(`/api/repartos/${detalle.value.id}/orden`, { orden })
    detalle.value = _obj(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo reordenar')
  }
}

const puedeOrdenar = computed(() =>
  detalle.value?.recorridos_aprendidos > 0
  && detalle.value.pedidos.length > 1
  && !['EN_RUTA', 'CERRADO'].includes(detalle.value.estado))
const textoRecorrido = computed(() => {
  const n = detalle.value?.recorridos_aprendidos
  if (n == null || !detalle.value.pedidos.length) return ''
  if (!n) return 'Primera vez en esta zona: se aprende del orden en que entregue el repartidor.'
  return `Recorrido aprendido ${n === 1 ? 'del último reparto' : `de los últimos ${n} repartos`} de la zona.`
})

async function ordenarRecorrido() {
  ordenando.value = true
  try {
    detalle.value = _obj(await api.post(`/api/repartos/${detalle.value.id}/ordenar-recorrido`, {}))
    toast.success('Paradas ordenadas según el recorrido de la zona')
  } catch (e) {
    toast.error(e?.message || 'No se pudo ordenar el recorrido')
  } finally {
    ordenando.value = false
  }
}

async function cambiarEstado(estado) {
  try {
    const resp = await api.post(`/api/repartos/${detalle.value.id}/estado`, { estado })
    const data = _obj(resp)
    detalle.value = data.reparto
    warnings.value = data.warnings || []
    await cargarRepartos()
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo cambiar el estado')
  }
}

function avanzar() {
  if (!siguienteEstado.value) return
  if (siguienteEstado.value === 'EN_RUTA' && !detalle.value.repartidor_id
    && !confirm('Este reparto no tiene repartidor: nadie lo va a ver en su Hoja de Ruta. ¿Sacarlo igual?')) return
  cambiarEstado(siguienteEstado.value)
}

async function asignarRepartidor(select) {
  asignando.value = true
  try {
    const resp = await api.put(`/api/repartos/${detalle.value.id}/repartidor`, {
      repartidor_id: select.value ? Number(select.value) : null,
    })
    detalle.value = _obj(resp)
    toast.success('Repartidor actualizado')
    await cargarRepartos()
  } catch (e) {
    select.value = detalle.value.repartidor_id ?? ''
    toast.error(e?.data?.detail || 'No se pudo asignar el repartidor')
  } finally {
    asignando.value = false
  }
}

onMounted(async () => {
  await cargarCatalogos()
  await cargarRepartos()
})
</script>
