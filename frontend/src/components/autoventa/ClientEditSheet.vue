<script setup>
import { computed, reactive, ref, watch } from 'vue'
import api from '@/services/api'
import { useScrollLock } from '@/composables/useScrollLock'
import { useToastStore } from '@/stores/toasts'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
  seccion: { type: String, default: 'contacto' }, // basicos | contacto | visita | cuenta
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'guardado'])

const toast = useToastStore()
useScrollLock(() => props.open)

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const TIPOS_DOCUMENTO = ['DNI', 'CUIT', 'CUIL', 'Pasaporte']
const FRECUENCIAS = [
  { value: 'semanal', label: 'Semanal' },
  { value: 'quincenal', label: 'Quincenal' },
  { value: 'mensual', label: 'Mensual' },
  { value: 'a_pedido', label: 'A pedido' },
]
const CATEGORIAS = [
  { value: 'kiosco', label: 'Kiosco' },
  { value: 'almacen', label: 'Almacén' },
  { value: 'supermercado', label: 'Supermercado' },
  { value: 'bar', label: 'Bar' },
  { value: 'otros', label: 'Otros' },
]

const META = {
  basicos: { titulo: 'Datos del cliente', subtitulo: 'Nombre y documento', icon: 'fa-id-card', aria: 'Editar datos del cliente' },
  contacto: { titulo: 'Contacto', subtitulo: 'Teléfono, email y dirección', icon: 'fa-address-book', aria: 'Editar contacto del cliente' },
  visita: { titulo: 'Visita y datos', subtitulo: 'Zona, frecuencia, categoría y notas', icon: 'fa-route', aria: 'Editar visita y datos del cliente' },
  cuenta: { titulo: 'Lista y crédito', subtitulo: 'Lista de precios y límite de crédito', icon: 'fa-sliders', aria: 'Editar lista y crédito del cliente' },
}

const zonas = ref([])
const subzonas = ref([])
const listas = ref([])
const cargandoCatalogos = ref(false)
const guardando = ref(false)
const errorMsg = ref('')

const form = reactive({
  nombre: '',
  tipo_documento: 'DNI',
  numero_documento: '',
  telefono: '',
  email: '',
  direccion: '',
  zona_id: '',
  subzona_id: '',
  dia_visita: '',
  frecuencia: '',
  categoria_comercio: '',
  orden: '',
  notas: '',
  limite_credito: 0,
  lista_precio_id: '',
})

const meta = computed(() => META[props.seccion] || META.contacto)
const esLocal = computed(() =>
  props.cliente?.offline === true || String(props.cliente?.id || '').startsWith('local-')
)
const clienteId = computed(() => Number(props.cliente?.id))
const soloLectura = computed(() => esLocal.value || !props.online)
const tituloCliente = computed(() => props.cliente?.nombre || 'Cliente')

function _lista(resp) {
  if (Array.isArray(resp)) return resp
  if (Array.isArray(resp?.data)) return resp.data
  return []
}

const subzonasFiltradas = computed(() => {
  const zid = form.zona_id === '' || form.zona_id == null ? null : Number(form.zona_id)
  return subzonas.value.filter(s => s.activo !== false || Number(s.id) === Number(form.subzona_id))
    .filter(s => zid == null || Number(s.zona_id) === zid)
})

function onZonaChange() {
  const actual = subzonas.value.find(s => String(s.id) === String(form.subzona_id))
  if (actual && form.zona_id !== '' && Number(actual.zona_id) !== Number(form.zona_id)) {
    form.subzona_id = ''
  }
}

function inicializarFormulario() {
  const c = props.cliente || {}
  form.nombre = c.nombre || ''
  form.tipo_documento = c.tipo_documento || 'DNI'
  form.numero_documento = c.numero_documento || ''
  form.telefono = c.telefono || ''
  form.email = c.email || ''
  form.direccion = c.direccion || ''
  form.zona_id = c.zona_id ?? ''
  form.subzona_id = c.subzona_id ?? ''
  form.dia_visita = c.dia_visita ?? ''
  form.frecuencia = c.frecuencia || ''
  form.categoria_comercio = c.categoria_comercio || ''
  form.orden = c.orden ?? ''
  form.notas = c.notas || ''
  form.limite_credito = Number(c.limite_credito || 0)
  form.lista_precio_id = c.lista_precio_id ?? ''
  errorMsg.value = ''
}

async function cargarCatalogos() {
  if (props.seccion !== 'visita' && props.seccion !== 'cuenta') return
  if (zonas.value.length && subzonas.value.length && listas.value.length) return
  cargandoCatalogos.value = true
  try {
    const [z, s, l] = await Promise.all([
      api.get('/api/zonas').catch(() => []),
      api.get('/api/subzonas').catch(() => []),
      api.get('/api/listas-precios').catch(() => []),
    ])
    zonas.value = _lista(z)
    subzonas.value = _lista(s)
    listas.value = _lista(l).filter(item => item.activo !== false || Number(item.id) === Number(form.lista_precio_id))
  } catch { /* catálogos opcionales */ } finally {
    cargandoCatalogos.value = false
  }
}

function iniciar() {
  inicializarFormulario()
  guardando.value = false
  cargarCatalogos()
}

watch(() => props.open, (abierto) => {
  if (abierto) iniciar()
}, { immediate: true })

watch(() => props.seccion, (nueva, vieja) => {
  if (props.open && nueva !== vieja) {
    errorMsg.value = ''
    guardando.value = false
    iniciar()
  }
})

function _numOrNull(valor) {
  if (valor === '' || valor === null || valor === undefined) return null
  const n = Number(valor)
  return Number.isFinite(n) ? n : null
}

function _strOrNull(valor) {
  if (valor === null || valor === undefined) return null
  const s = String(valor).trim()
  return s || null
}

function armarPayload() {
  if (props.seccion === 'basicos') {
    return {
      nombre: form.nombre.trim(),
      tipo_documento: form.tipo_documento || 'DNI',
      numero_documento: _strOrNull(form.numero_documento),
    }
  }
  if (props.seccion === 'contacto') {
    return {
      telefono: _strOrNull(form.telefono),
      email: _strOrNull(form.email),
      direccion: _strOrNull(form.direccion),
    }
  }
  if (props.seccion === 'visita') {
    return {
      zona_id: _numOrNull(form.zona_id),
      subzona_id: _numOrNull(form.subzona_id),
      dia_visita: _numOrNull(form.dia_visita),
      frecuencia: _strOrNull(form.frecuencia),
      categoria_comercio: _strOrNull(form.categoria_comercio),
      orden: _numOrNull(form.orden),
      notas: _strOrNull(form.notas),
    }
  }
  return {
    limite_credito: Number(form.limite_credito) || 0,
    lista_precio_id: _numOrNull(form.lista_precio_id),
  }
}

async function guardar() {
  errorMsg.value = ''
  if (soloLectura.value) {
    errorMsg.value = esLocal.value
      ? 'Cliente creado sin conexión: se sincroniza al volver.'
      : 'Necesitás conexión para editar los datos del cliente.'
    return
  }
  if (props.seccion === 'basicos' && !form.nombre.trim()) {
    errorMsg.value = 'El nombre es obligatorio'
    return
  }
  const id = clienteId.value
  if (!Number.isFinite(id) || id <= 0) {
    errorMsg.value = 'No se pudo identificar al cliente'
    return
  }
  guardando.value = true
  try {
    const payload = armarPayload()
    const resp = await api.put(`/api/clientes/${id}`, payload)
    const data = resp?.data && !Array.isArray(resp.data) ? resp.data : resp
    const guardado = data && typeof data === 'object' && !Array.isArray(data) ? data : {}
    const warnings = Array.isArray(guardado.warnings) ? guardado.warnings : []
    if (warnings.length) {
      warnings.forEach(w => toast.info(w))
    } else {
      toast.success('Cliente actualizado')
    }
    const actualizado = guardado.id
      ? guardado
      : { ...(props.cliente || {}), ...payload, id }
    emit('guardado', actualizado)
    emit('close')
  } catch (e) {
    errorMsg.value = e?.data?.detail || e?.message || 'No se pudo guardar el cliente'
    toast.error(errorMsg.value)
  } finally {
    guardando.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 translate-y-6"
      leave-active-class="transition duration-150 ease-in"
      leave-to-class="opacity-0 translate-y-6"
    >
      <div
        v-if="open"
        class="fixed inset-0 z-[80] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        role="dialog"
        aria-modal="true"
        :aria-label="meta.aria"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-md max-h-[92vh] bg-slate-100 dark:bg-slate-950 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden">
          <header class="bg-white dark:bg-slate-900 px-4 pt-4 pb-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
            <span class="w-9 h-9 shrink-0 rounded-xl bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 flex items-center justify-center">
              <i class="fa-solid text-sm" :class="meta.icon"></i>
            </span>
            <div class="min-w-0 flex-1">
              <h2 class="font-display font-bold text-base text-slate-900 dark:text-white leading-tight">{{ meta.titulo }}</h2>
              <p class="text-[10px] text-slate-500 dark:text-slate-400 truncate">{{ tituloCliente }} · {{ meta.subtitulo }}</p>
            </div>
            <button
              type="button"
              :aria-label="`Cerrar ${meta.titulo.toLowerCase()}`"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="p-4 space-y-3 overflow-y-auto overscroll-contain flex-1">
            <p
              v-if="soloLectura"
              class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300"
            >
              <i class="fa-solid fa-circle-info mr-1"></i>
              {{ esLocal ? 'Cliente creado sin conexión: se sincroniza al volver.' : 'Necesitás conexión para editar los datos del cliente.' }}
            </p>

            <!-- Datos básicos -->
            <template v-if="seccion === 'basicos'">
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Nombre *</label>
                <input
                  v-model="form.nombre"
                  type="text"
                  :disabled="soloLectura || guardando"
                  placeholder="Nombre o razón social"
                  class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                />
              </div>
              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Tipo doc.</label>
                  <select
                    v-model="form.tipo_documento"
                    :disabled="soloLectura || guardando"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                  >
                    <option v-for="t in TIPOS_DOCUMENTO" :key="t" :value="t">{{ t }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Número doc.</label>
                  <input
                    v-model="form.numero_documento"
                    type="text"
                    :disabled="soloLectura || guardando"
                    placeholder="Opcional"
                    class="w-full px-3 py-2.5 text-sm font-mono-data rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                  />
                </div>
              </div>
            </template>

            <!-- Contacto -->
            <template v-else-if="seccion === 'contacto'">
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Teléfono</label>
                <input
                  v-model="form.telefono"
                  type="tel"
                  inputmode="tel"
                  :disabled="soloLectura || guardando"
                  placeholder="Ej: 3885123456 o +5493885123456"
                  class="w-full px-3 py-2.5 text-sm font-mono-data rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                />
                <p class="text-[10px] text-slate-400 mt-1">Código de área y número; se normaliza a formato internacional.</p>
              </div>
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Email</label>
                <input
                  v-model="form.email"
                  type="email"
                  inputmode="email"
                  :disabled="soloLectura || guardando"
                  placeholder="Opcional"
                  class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                />
              </div>
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Dirección</label>
                <textarea
                  v-model="form.direccion"
                  rows="2"
                  :disabled="soloLectura || guardando"
                  placeholder="Calle, número, localidad..."
                  class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60 resize-none"
                ></textarea>
                <p class="text-[10px] text-slate-400 mt-1">Se usa para copiar la dirección y abrir Google Maps desde la ficha.</p>
              </div>
            </template>

            <!-- Visita y datos -->
            <template v-else-if="seccion === 'visita'">
              <p v-if="cargandoCatalogos" class="text-[11px] text-slate-400">
                <i class="fa-solid fa-circle-notch animate-spin mr-1"></i>Cargando zonas y subzonas…
              </p>
              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Zona</label>
                  <select
                    v-model="form.zona_id"
                    :disabled="soloLectura || guardando"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                    @change="onZonaChange"
                  >
                    <option value="">Sin zona</option>
                    <option v-for="z in zonas" :key="z.id" :value="z.id">{{ z.codigo ? `${z.codigo} · ${z.nombre}` : z.nombre }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Subzona</label>
                  <select
                    v-model="form.subzona_id"
                    :disabled="soloLectura || guardando || !subzonasFiltradas.length"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                  >
                    <option value="">Sin subzona</option>
                    <option v-for="s in subzonasFiltradas" :key="s.id" :value="s.id">{{ s.codigo ? `${s.codigo} · ${s.nombre}` : s.nombre }}</option>
                  </select>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Día de visita</label>
                  <select
                    v-model="form.dia_visita"
                    :disabled="soloLectura || guardando"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                  >
                    <option value="">Sin definir</option>
                    <option v-for="(d, i) in DIAS" :key="i" :value="i">{{ d }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Frecuencia</label>
                  <select
                    v-model="form.frecuencia"
                    :disabled="soloLectura || guardando"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                  >
                    <option value="">Sin definir</option>
                    <option v-for="f in FRECUENCIAS" :key="f.value" :value="f.value">{{ f.label }}</option>
                  </select>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Categoría</label>
                  <select
                    v-model="form.categoria_comercio"
                    :disabled="soloLectura || guardando"
                    class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                  >
                    <option value="">Sin definir</option>
                    <option v-for="c in CATEGORIAS" :key="c.value" :value="c.value">{{ c.label }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Orden en zona</label>
                  <input
                    v-model="form.orden"
                    type="number"
                    min="1"
                    :disabled="soloLectura || guardando"
                    placeholder="Opcional"
                    class="w-full px-3 py-2.5 text-sm font-mono-data rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                  />
                </div>
              </div>

              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Notas</label>
                <textarea
                  v-model="form.notas"
                  rows="3"
                  :disabled="soloLectura || guardando"
                  placeholder="Notas internas sobre el cliente..."
                  class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder:text-slate-400 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60 resize-none"
                ></textarea>
              </div>
            </template>

            <!-- Lista y crédito -->
            <template v-else>
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Límite de crédito</label>
                <div class="relative">
                  <span class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 font-semibold">$</span>
                  <input
                    v-model.number="form.limite_credito"
                    type="number"
                    inputmode="decimal"
                    step="0.01"
                    min="0"
                    :disabled="soloLectura || guardando"
                    class="w-full pl-7 pr-3 py-2.5 text-base font-mono-data font-bold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 disabled:opacity-60"
                  />
                </div>
                <p class="text-[10px] text-slate-400 mt-1">0 = sin límite de crédito.</p>
              </div>
              <div>
                <label class="block text-[10px] uppercase tracking-wider text-slate-400 font-bold mb-1">Lista de precios</label>
                <select
                  v-model="form.lista_precio_id"
                  :disabled="soloLectura || guardando"
                  class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white outline-none focus:border-brand-500 disabled:opacity-60"
                >
                  <option value="">Lista general (predeterminada)</option>
                  <option v-for="l in listas" :key="l.id" :value="l.id">{{ l.nombre }}</option>
                </select>
                <p class="text-[10px] text-slate-400 mt-1">Define los precios que se usan al venderle.</p>
              </div>
            </template>

            <p v-if="errorMsg" class="rounded-xl bg-rose-50 dark:bg-rose-900/20 border border-rose-200 dark:border-rose-800 px-3 py-2 text-[11px] font-semibold text-rose-600 dark:text-rose-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>{{ errorMsg }}
            </p>
          </div>

          <footer class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:pb-3 flex gap-2">
            <button
              type="button"
              class="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 text-xs font-bold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              :disabled="guardando"
              @click="emit('close')"
            >Cancelar</button>
            <button
              type="button"
              class="flex-1 py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors disabled:opacity-40 disabled:cursor-not-allowed outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 flex items-center justify-center gap-1.5"
              :disabled="guardando || soloLectura"
              @click="guardar"
            >
              <i v-if="guardando" class="fa-solid fa-circle-notch animate-spin"></i>
              <i v-else class="fa-solid fa-floppy-disk"></i>
              {{ guardando ? 'Guardando…' : 'Guardar cambios' }}
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
