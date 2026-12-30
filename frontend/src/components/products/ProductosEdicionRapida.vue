<script setup>
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'
import BaseButton from '@/components/ui/BaseButton.vue'

const props = defineProps({
  filas: { type: Array, default: () => [] }, // lo que se ve con los filtros puestos
  productos: { type: Array, default: () => [] }, // catálogo entero
  categorias: { type: Array, default: () => [] },
  marcas: { type: Array, default: () => [] }
})
const emit = defineEmits(['guardado', 'salir'])
const toast = useToastStore()

const POR_TANDA = 100
const COLUMNAS = [
  { key: 'nombre', label: 'Nombre', ancho: 'min-w-[12rem]' },
  { key: 'codigo_barras', label: 'Código', ancho: 'min-w-[7.5rem]' },
  { key: 'codigo_interno', label: 'Cód. interno', ancho: 'min-w-[6.5rem]' },
  { key: 'marca', label: 'Marca', ancho: 'min-w-[6.5rem]' },
  { key: 'precio_costo', label: 'Costo', num: true, ancho: 'min-w-[5.5rem]' },
  { key: 'precio_unidad', label: 'Precio unit.', num: true, ancho: 'min-w-[5.5rem]' },
  { key: 'precio_bulto', label: 'Precio bulto', num: true, ancho: 'min-w-[6.5rem]' },
  { key: 'unidades_por_bulto', label: 'Unid./bulto', num: true, ancho: 'min-w-[5rem]' },
  { key: 'stock_actual', label: 'Stock', num: true, ancho: 'min-w-[4.5rem]' },
  { key: 'categoria_id', label: 'Categoría', ancho: 'min-w-[8rem]' }
]
const COLUMNA = Object.fromEntries(COLUMNAS.map(c => [c.key, c]))

const raiz = ref(null)
const limite = ref(POR_TANDA)
const guardando = ref(false)
// Lo escrito y todavía no guardado: { [id]: { [campo]: texto } }
const borrador = reactive({})
// Stock que se veía cuando se empezó a tocar la celda: { [id]: número }
const stockVisto = reactive({})
const errores = reactive({})

// El orden queda como estaba al entrar: guardar no hace saltar las filas.
const orden = new Map()
const filasOrdenadas = computed(() => {
  for (const f of props.filas) if (!orden.has(f.id)) orden.set(f.id, orden.size)
  return [...props.filas].sort((a, b) => orden.get(a.id) - orden.get(b.id))
})
const visibles = computed(() => filasOrdenadas.value.slice(0, limite.value))
const porId = computed(() => new Map(props.productos.map(p => [p.id, p])))

// "1.500,50", "1500,5" y "1.500" se leen como los escribe la gente acá.
function leerNumero(texto) {
  const t = String(texto).replace(/[$\s]/g, '')
  if (!t) return null
  let n = t
  if (t.includes(',')) n = t.replace(/\./g, '').replace(',', '.')
  else if (/^[1-9]\d{0,2}(\.\d{3})+$/.test(t)) n = t.replace(/\./g, '')
  return /^\d*\.?\d+$|^\d+\.$/.test(n) ? Number(n) : NaN
}

function original(p, campo) {
  if (campo === 'precio_unidad') {
    return p.tipo_venta === 'kilo' ? (p.precio_por_kilo ?? p.precio_venta) : (p.precio_unidad ?? p.precio_venta)
  }
  if (campo === 'unidades_por_bulto') return Math.max(1, Number(p.unidades_por_bulto) || 1)
  if (campo === 'stock_actual' && p.id in stockVisto) return stockVisto[p.id]
  return p[campo]
}

function aTexto(valor, campo) {
  if (valor == null) return ''
  return COLUMNA[campo].num ? String(Math.round(Number(valor) * 1000) / 1000).replace('.', ',') : String(valor)
}

function texto(p, campo) {
  return borrador[p.id]?.[campo] ?? aTexto(original(p, campo), campo)
}

function revisar(p, campo) {
  const escrito = borrador[p.id]?.[campo]
  if (escrito === undefined) return { cambio: false }
  const previo = original(p, campo)
  if (!COLUMNA[campo].num) {
    const limpio = escrito.trim()
    if (limpio === aTexto(previo, campo).trim()) return { cambio: false }
    if (campo === 'nombre' && !limpio) return { cambio: true, error: 'El nombre no puede quedar vacío' }
    return { cambio: true, valor: campo === 'categoria_id' ? Number(limpio) : limpio }
  }
  let valor = leerNumero(escrito)
  if (Number.isNaN(valor)) return { cambio: true, error: 'Tiene que ser un número, sin signo menos' }
  if (valor === null) {
    if (previo == null || campo === 'precio_bulto') return { cambio: previo != null, valor: null }
    if (campo === 'precio_costo' || campo === 'precio_unidad') valor = 0
    else return { cambio: true, error: 'Falta la cantidad' }
  }
  if (campo === 'unidades_por_bulto' && (!Number.isInteger(valor) || valor < 1)) {
    return { cambio: true, error: 'Tiene que ser un número entero, 1 o más' }
  }
  return { cambio: previo == null || Math.abs(Number(previo) - valor) > 0.0005, valor }
}

const pendientes = computed(() => {
  const lista = []
  for (const clave of Object.keys(borrador)) {
    const p = porId.value.get(Number(clave))
    if (!p) continue
    const campos = {}
    let error = ''
    let hay = false
    for (const campo of Object.keys(borrador[clave])) {
      const r = revisar(p, campo)
      if (!r.cambio) continue
      hay = true
      if (r.error) error = `${COLUMNA[campo].label}: ${r.error}`
      else campos[campo] = r.valor
    }
    if (hay) lista.push({ id: p.id, nombre: p.nombre, campos, error })
  }
  return lista
})
const idsVisibles = computed(() => new Set(visibles.value.map(f => f.id)))
const ocultos = computed(() => pendientes.value.filter(x => !idsVisibles.value.has(x.id)).length)
const conError = computed(() => pendientes.value.filter(x => x.error || errores[x.id]).length)

function errorDeFila(id) {
  return pendientes.value.find(x => x.id === id)?.error || errores[id] || ''
}

function deshabilitada(p, campo) {
  if (campo === 'stock_actual') return p.controla_stock === false
  if (campo === 'precio_bulto') return p.venta_bulto === false
  return false
}

function motivo(p, campo) {
  if (!deshabilitada(p, campo)) return undefined
  return campo === 'stock_actual' ? 'No controla stock' : 'Venta por bulto desactivada'
}

function pista(p, campo) {
  if (campo !== 'precio_bulto' || deshabilitada(p, campo)) return ''
  const unidad = leerNumero(texto(p, 'precio_unidad')) || 0
  const factor = leerNumero(texto(p, 'unidades_por_bulto')) || 1
  return fc(unidad * factor)
}

function escribir(p, campo, valor) {
  if (campo === 'stock_actual' && !(p.id in stockVisto)) stockVisto[p.id] = Number(p.stock_actual) || 0
  if (!borrador[p.id]) borrador[p.id] = {}
  borrador[p.id][campo] = valor
  delete errores[p.id]
}

function olvidar(id, campo) {
  if (borrador[id]) {
    delete borrador[id][campo]
    if (!Object.keys(borrador[id]).length) delete borrador[id]
  }
  if (campo === 'stock_actual') delete stockVisto[id]
}

// Al salir de la celda se muestra el número tal como se entendió.
function alSalir(p, campo) {
  if (borrador[p.id]?.[campo] === undefined) return
  const r = revisar(p, campo)
  if (!r.cambio) olvidar(p.id, campo)
  else if (!r.error && COLUMNA[campo].num) borrador[p.id][campo] = aTexto(r.valor, campo)
}

async function mover(p, campo, paso) {
  let i = visibles.value.findIndex(f => f.id === p.id) + paso
  if (i >= visibles.value.length && visibles.value.length < filasOrdenadas.value.length) {
    limite.value += POR_TANDA
    await nextTick()
  }
  while (visibles.value[i] && deshabilitada(visibles.value[i], campo)) i += paso
  const destino = visibles.value[i]
  if (destino) raiz.value?.querySelector(`[data-celda="${destino.id}-${campo}"]`)?.focus()
}

function onTecla(e, p, campo) {
  if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return
  if (e.key === 'Enter') {
    e.preventDefault()
    mover(p, campo, e.shiftKey ? -1 : 1)
  } else if (e.key === 'Escape') {
    e.preventDefault()
    olvidar(p.id, campo)
    delete errores[p.id]
    nextTick(() => e.target.select?.())
  } else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && campo !== 'marca' && campo !== 'categoria_id') {
    e.preventDefault()
    mover(p, campo, e.key === 'ArrowDown' ? 1 : -1)
  }
}

function descartar() {
  for (const objeto of [borrador, stockVisto, errores]) {
    for (const k of Object.keys(objeto)) delete objeto[k]
  }
}

// Devuelve true si no quedó nada sin guardar.
async function guardar() {
  if (guardando.value) return false
  if (!pendientes.value.length) return true
  const invalidos = pendientes.value.filter(x => x.error)
  const lote = pendientes.value.filter(x => !x.error)
  // Lo que se siga escribiendo mientras se guarda no se tiene que perder.
  const enviado = new Map(lote.map(x => [x.id, { ...borrador[x.id] }]))
  let guardados = 0
  const fallos = invalidos.map(x => `${x.nombre}: ${x.error}`)
  guardando.value = true
  try {
    for (let i = 0; i < lote.length; i += 50) {
      const filas = lote.slice(i, i + 50).map(({ id, campos }) => {
        const { stock_actual, ...resto } = campos
        return stock_actual === undefined
          ? { id, ...resto }
          : { id, ...resto, stock_nuevo: stock_actual, stock_visto: stockVisto[id] }
      })
      const r = await api.post('/api/productos/edicion-rapida', { filas })
      emit('guardado', r.guardados)
      for (const g of r.guardados) {
        for (const [campo, valor] of Object.entries(enviado.get(g.id) || {})) {
          if (borrador[g.id]?.[campo] === valor) olvidar(g.id, campo)
          else if (campo === 'stock_actual') stockVisto[g.id] = g.stock_actual
        }
      }
      for (const e of r.errores) {
        errores[e.id] = e.detalle
        fallos.push(`${porId.value.get(e.id)?.nombre || 'Producto'}: ${e.detalle}`)
        if (e.stock_actual !== undefined) {
          stockVisto[e.id] = e.stock_actual
          emit('guardado', [{ id: e.id, stock_actual: e.stock_actual }])
        }
      }
      guardados += r.guardados.length
    }
  } catch (e) {
    fallos.push(e.message || 'No se pudo guardar')
  } finally {
    guardando.value = false
  }
  if (guardados) toast.success(`${guardados} producto${guardados === 1 ? '' : 's'} guardado${guardados === 1 ? '' : 's'}`)
  if (fallos.length) {
    toast.error(fallos.length === 1 ? fallos[0] : `${fallos.length} sin guardar. ${fallos[0]}`)
  }
  return !fallos.length && !pendientes.value.length
}

function onTeclaGlobal(e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    guardar()
  }
}
function onCerrarPestana(e) {
  if (pendientes.value.length) e.preventDefault()
}

onMounted(async () => {
  document.addEventListener('keydown', onTeclaGlobal)
  window.addEventListener('beforeunload', onCerrarPestana)
  await nextTick()
  raiz.value?.querySelector('[data-celda]')?.focus()
})
onUnmounted(() => {
  document.removeEventListener('keydown', onTeclaGlobal)
  window.removeEventListener('beforeunload', onCerrarPestana)
})

defineExpose({ pendientes, guardando, guardar, descartar })
</script>

<template>
  <div ref="raiz" class="rounded-xl border border-brand-300 dark:border-brand-700 bg-white dark:bg-slate-900 shadow-sm overflow-hidden">
    <datalist id="edicion-rapida-marcas">
      <option v-for="m in marcas" :key="m" :value="m"></option>
    </datalist>

    <div class="overflow-auto max-h-[max(18rem,calc(100dvh-23.5rem))] scroll-pt-12">
      <table class="w-full text-xs text-left">
        <thead class="sticky top-0 z-10 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
          <tr>
            <th
              v-for="c in COLUMNAS"
              :key="c.key"
              scope="col"
              class="px-2 py-3 font-semibold whitespace-nowrap"
              :class="[c.ancho, c.num ? 'text-right' : '']"
            >{{ c.label }}</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
          <tr v-for="p in visibles" :key="p.id" class="align-top focus-within:bg-brand-50/60 dark:focus-within:bg-brand-900/10">
            <td v-for="c in COLUMNAS" :key="c.key" class="px-1 py-1">
              <select
                v-if="c.key === 'categoria_id'"
                :value="texto(p, c.key)"
                :data-celda="`${p.id}-${c.key}`"
                :aria-label="`${c.label} de ${p.nombre}`"
                class="celda"
                :class="{ 'celda-cambio': revisar(p, c.key).cambio }"
                @change="escribir(p, c.key, $event.target.value)"
                @blur="alSalir(p, c.key)"
                @keydown="onTecla($event, p, c.key)"
              >
                <option value="" disabled>Sin categoría</option>
                <option v-for="cat in categorias" :key="cat.id" :value="String(cat.id)">{{ cat.nombre }}</option>
              </select>
              <input
                v-else
                type="text"
                autocomplete="off"
                :value="deshabilitada(p, c.key) ? '' : texto(p, c.key)"
                :data-celda="deshabilitada(p, c.key) ? undefined : `${p.id}-${c.key}`"
                :aria-label="`${c.label} de ${p.nombre}`"
                :aria-invalid="!!revisar(p, c.key).error"
                :inputmode="c.num ? 'decimal' : undefined"
                :list="c.key === 'marca' ? 'edicion-rapida-marcas' : undefined"
                :maxlength="c.key === 'nombre' ? 200 : (['codigo_barras', 'codigo_interno'].includes(c.key) ? 50 : undefined)"
                :disabled="deshabilitada(p, c.key)"
                :title="motivo(p, c.key)"
                :placeholder="deshabilitada(p, c.key) ? '—' : pista(p, c.key)"
                class="celda"
                :class="{
                  'text-right tabular-nums': c.num,
                  'celda-cambio': revisar(p, c.key).cambio && !revisar(p, c.key).error,
                  'celda-error': revisar(p, c.key).error
                }"
                @focus="$event.target.select()"
                @input="escribir(p, c.key, $event.target.value)"
                @blur="alSalir(p, c.key)"
                @keydown="onTecla($event, p, c.key)"
              />
              <p v-if="c.key === 'nombre' && errorDeFila(p.id)" role="alert" class="px-2 pt-1 text-[11px] font-medium text-red-600 dark:text-red-400">
                <i class="fa-solid fa-circle-exclamation mr-1"></i>{{ errorDeFila(p.id) }}
              </p>
            </td>
          </tr>
          <tr v-if="!visibles.length">
            <td :colspan="COLUMNAS.length" class="px-4 py-10 text-center text-slate-500">No hay productos con estos filtros.</td>
          </tr>
        </tbody>
      </table>
      <div v-if="visibles.length < filasOrdenadas.length" class="p-3 text-center">
        <BaseButton variant="ghost" size="sm" @click="limite += POR_TANDA">
          Mostrar más ({{ filasOrdenadas.length - visibles.length }} restantes)
        </BaseButton>
      </div>
    </div>

    <div class="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-t border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60">
      <p class="text-xs text-slate-600 dark:text-slate-300" aria-live="polite">
        <template v-if="pendientes.length">
          <strong class="text-slate-900 dark:text-white">{{ pendientes.length }} producto{{ pendientes.length === 1 ? '' : 's' }} sin guardar</strong>
          <span v-if="ocultos"> · {{ ocultos }} fuera de la vista</span>
          <span v-if="conError" class="text-red-600 dark:text-red-400"> · {{ conError }} con error</span>
        </template>
        <template v-else>Tab: campo siguiente · Enter: fila de abajo · Esc: deshacer celda · Ctrl+S: guardar</template>
      </p>
      <div class="flex items-center gap-2">
        <BaseButton v-if="pendientes.length" variant="ghost" size="sm" :disabled="guardando" @click="descartar">Descartar</BaseButton>
        <BaseButton variant="secondary" size="sm" :disabled="guardando" @click="emit('salir')">Terminar</BaseButton>
        <BaseButton variant="primary" size="sm" :loading="guardando" :disabled="!pendientes.length" @click="guardar">
          <i class="fa-solid fa-floppy-disk"></i> Guardar cambios
        </BaseButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.celda {
  @apply w-full rounded-md border border-transparent bg-transparent px-2 py-1.5 text-xs text-slate-900 dark:text-slate-100 outline-none transition-colors placeholder:text-slate-400;
}
.celda:hover:not(:disabled) { @apply border-slate-300 dark:border-slate-600; }
.celda:focus { @apply border-brand-500 bg-white dark:bg-slate-900 ring-2 ring-brand-500/20; }
.celda:disabled { @apply cursor-not-allowed; }
.celda option { @apply bg-white dark:bg-slate-900; }
.celda-cambio { @apply border-amber-400 dark:border-amber-600 bg-amber-50 dark:bg-amber-900/20 font-semibold; }
.celda-error { @apply border-red-500 bg-red-50 dark:bg-red-900/20; }
</style>
