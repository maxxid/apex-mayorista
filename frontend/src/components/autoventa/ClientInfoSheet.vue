<script setup>
import { computed, ref, watch } from 'vue'
import api from '@/services/api'
import { useScrollLock } from '@/composables/useScrollLock'
import { useOverlayHistory } from '@/composables/useOverlayHistory'
import { formatCurrency as fc } from '@/composables/useUtils'
import { useAuthStore } from '@/stores/auth'
import ClientAddressSheet from '@/components/autoventa/ClientAddressSheet.vue'
import ClientCuentaCorrienteSheet from '@/components/autoventa/ClientCuentaCorrienteSheet.vue'
import ClientEditSheet from '@/components/autoventa/ClientEditSheet.vue'
import ClientHistorySheet from '@/components/autoventa/ClientHistorySheet.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  cliente: { type: Object, default: null },
  online: { type: Boolean, default: true },
})

const emit = defineEmits(['close', 'cobrado', 'guardado'])

const auth = useAuthStore()
useScrollLock(() => props.open)

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const CATEGORIAS = {
  kiosco: 'Kiosco',
  almacen: 'Almacén',
  supermercado: 'Supermercado',
  bar: 'Bar',
  otros: 'Otros',
}
const FRECUENCIAS = {
  semanal: 'Semanal',
  quincenal: 'Quincenal',
  mensual: 'Mensual',
  a_pedido: 'A pedido',
}

const detalle = ref(null)
const cargando = ref(false)
const aviso = ref('')
const showDireccion = ref(false)
const showCuenta = ref(false)
const showEditar = ref(false)
const showHistorial = ref(false)
const seccionEdicion = ref('contacto')

const puedeEditar = computed(() => auth.isEncargado)
const clienteVista = computed(() => ({ ...(props.cliente || {}), ...(detalle.value || {}) }))
const esLocal = computed(() =>
  clienteVista.value.offline === true || String(clienteVista.value.id || '').startsWith('local-')
)

const inicial = computed(() => (clienteVista.value.nombre || '?').trim().charAt(0).toUpperCase())
const saldo = computed(() => Number(clienteVista.value.saldo_cta_corriente || 0))
const limite = computed(() => Number(clienteVista.value.limite_credito || 0))
const usoPct = computed(() => {
  if (limite.value <= 0) return 0
  return Math.min(100, Math.max(0, Math.round((saldo.value / limite.value) * 100)))
})
const creditoBarClass = computed(() => {
  if (saldo.value > limite.value || usoPct.value >= 90) return 'bg-red-500'
  if (usoPct.value >= 50) return 'bg-amber-500'
  return 'bg-emerald-500'
})

const telefono = computed(() => String(clienteVista.value.telefono || '').trim())
const direccion = computed(() => String(clienteVista.value.direccion || '').trim())
const email = computed(() => String(clienteVista.value.email || '').trim())
const notas = computed(() => String(clienteVista.value.notas || '').trim())
const telUrl = computed(() => telefono.value ? `tel:${telefono.value.replace(/\s+/g, '')}` : '')
const waUrl = computed(() => {
  const digitos = telefono.value.replace(/\D/g, '')
  return digitos ? `https://wa.me/${digitos}` : ''
})

const zonaTexto = computed(() => {
  const partes = [clienteVista.value.zona_nombre, clienteVista.value.subzona_nombre].filter(Boolean)
  return partes.length ? partes.join(' · ') : 'Sin zona'
})

const diaVisitaLabel = computed(() => {
  const d = clienteVista.value.dia_visita
  if (d === null || d === undefined || d === '') return 'Sin definir'
  return DIAS[Number(d)] || 'Sin definir'
})

const frecuenciaLabel = computed(() => {
  const f = String(clienteVista.value.frecuencia || '').trim().toLowerCase()
  if (!f) return ''
  return FRECUENCIAS[f] || clienteVista.value.frecuencia
})

const categoriaLabel = computed(() => {
  const c = String(clienteVista.value.categoria_comercio || '').trim().toLowerCase()
  if (!c) return ''
  return CATEGORIAS[c] || clienteVista.value.categoria_comercio
})

const documentoTexto = computed(() => {
  const tipo = String(clienteVista.value.tipo_documento || '').trim()
  const numero = String(clienteVista.value.numero_documento || '').trim()
  return [tipo, numero].filter(Boolean).join(' ')
})

const ultimaVisitaLabel = computed(() => {
  const valor = clienteVista.value.ultima_visita
  if (!valor) return ''
  try {
    return new Date(valor).toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric' })
  } catch {
    return ''
  }
})

const mapaUrl = computed(() => {
  const c = clienteVista.value
  if (c.lat == null || c.lng == null) return ''
  const lat = Number(c.lat)
  const lng = Number(c.lng)
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return ''
  return `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`
})

async function cargarDetalle() {
  aviso.value = ''
  const c = props.cliente
  if (!c) return
  if (esLocal.value) {
    aviso.value = 'Cliente creado sin conexión: se sincroniza al volver.'
    return
  }
  if (!props.online) {
    aviso.value = 'Sin conexión: mostrando datos guardados.'
    return
  }
  const id = Number(c.id)
  if (!Number.isFinite(id) || id <= 0) return
  cargando.value = true
  try {
    const resp = await api.get(`/api/clientes/${id}`)
    const data = resp?.data && !Array.isArray(resp.data) ? resp.data : resp
    if (data && typeof data === 'object' && !Array.isArray(data)) {
      detalle.value = data
    }
  } catch {
    aviso.value = 'No se pudo actualizar: mostrando datos guardados.'
  } finally {
    cargando.value = false
  }
}

function reiniciarFicha() {
  detalle.value = null
  cargando.value = false
  showDireccion.value = false
  showCuenta.value = false
  showEditar.value = false
  showHistorial.value = false
  cargarDetalle()
}

watch(() => props.open, (abierto) => {
  if (abierto) reiniciarFicha()
}, { immediate: true })

watch(() => props.cliente?.id, (nuevo, viejo) => {
  if (props.open && nuevo !== viejo) reiniciarFicha()
})

function onCuentaCobrada(data) {
  const nuevo = Number(
    data?.saldo_nuevo ?? data?.cobro?.saldo_nuevo ?? data?.cliente?.saldo_cta_corriente
  )
  if (Number.isFinite(nuevo)) {
    detalle.value = { ...(detalle.value || {}), saldo_cta_corriente: nuevo }
  }
  emit('cobrado', data)
}

function abrirEdicion(seccion) {
  if (!puedeEditar.value) return
  seccionEdicion.value = seccion
  showEditar.value = true
}

function onClienteGuardado(data) {
  if (!data || typeof data !== 'object') return
  const { warnings, ...datos } = data
  detalle.value = { ...(detalle.value || {}), ...datos }
  emit('guardado', datos)
}

function onClickDireccion() {
  if (direccion.value || mapaUrl.value) {
    showDireccion.value = true
    return
  }
  abrirEdicion('contacto')
}

// El botón atrás cierra primero el sub-sheet abierto (dirección, cuenta
// corriente, historial o edición) y después la ficha; comparte la pila con
// AutoventaView para respetar el orden en que se abrieron.
useOverlayHistory(() => [
  { key: 'info-direccion', abierto: showDireccion.value, cerrar: () => { showDireccion.value = false } },
  { key: 'info-cuenta', abierto: showCuenta.value, cerrar: () => { showCuenta.value = false } },
  { key: 'info-editar', abierto: showEditar.value, cerrar: () => { showEditar.value = false } },
  { key: 'info-historial', abierto: showHistorial.value, cerrar: () => { showHistorial.value = false } },
])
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
        class="fixed inset-0 z-[70] bg-slate-950/70 backdrop-blur-sm flex items-end sm:items-center sm:justify-center"
        role="dialog"
        aria-modal="true"
        aria-label="Información del cliente"
        @click.self="emit('close')"
      >
        <div class="w-full sm:max-w-md max-h-[92vh] bg-slate-100 dark:bg-slate-950 rounded-t-3xl sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden">
          <!-- Encabezado -->
          <header class="bg-white dark:bg-slate-900 px-4 pt-4 pb-3 border-b border-slate-200 dark:border-slate-800 flex items-start gap-3">
            <span class="w-12 h-12 shrink-0 rounded-full bg-brand-100 dark:bg-brand-900/50 text-brand-700 dark:text-brand-300 flex items-center justify-center text-lg font-bold">
              {{ inicial }}
            </span>
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5">
                <h2 class="font-display font-bold text-base text-slate-900 dark:text-white truncate">
                  {{ clienteVista.nombre || 'Cliente' }}
                </h2>
                <span
                  v-if="clienteVista.activo === false"
                  class="shrink-0 px-1.5 py-0.5 rounded bg-rose-100 dark:bg-rose-900/40 text-rose-600 dark:text-rose-300 text-[9px] font-bold"
                >Inactivo</span>
              </div>
              <div class="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                <span v-if="clienteVista.codigo_cliente" class="font-mono-data font-bold text-brand-600 dark:text-brand-400">
                  {{ clienteVista.codigo_cliente }}
                </span>
                <span v-if="categoriaLabel" class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-semibold text-slate-600 dark:text-slate-300">
                  {{ categoriaLabel }}
                </span>
                <span class="truncate">{{ zonaTexto }}</span>
              </div>
            </div>
            <button
              v-if="puedeEditar"
              type="button"
              aria-label="Editar datos del cliente"
              title="Editar nombre y documento"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="abrirEdicion('basicos')"
            >
              <i class="fa-solid fa-pen-to-square text-[11px]"></i>
            </button>
            <button
              type="button"
              aria-label="Cerrar información del cliente"
              class="w-8 h-8 shrink-0 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              <i class="fa-solid fa-xmark"></i>
            </button>
          </header>

          <div class="p-3 sm:p-4 space-y-3 overflow-y-auto overscroll-contain flex-1">
            <p v-if="cargando" class="text-[10px] font-semibold text-slate-500 dark:text-slate-400">
              <i class="fa-solid fa-circle-notch animate-spin mr-1"></i>Actualizando datos del cliente…
            </p>
            <p
              v-if="aviso"
              class="rounded-xl bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 px-3 py-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300"
            >
              <i class="fa-solid fa-circle-info mr-1"></i>{{ aviso }}
            </p>

            <!-- Deuda / crédito y lista -->
            <div class="grid grid-cols-2 gap-2">
              <button
                type="button"
                class="rounded-2xl border p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 transition-colors hover:brightness-[0.98] active:scale-[0.99]"
                :class="saldo > 0
                  ? 'bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-800'
                  : 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800'"
                :title="saldo > 0 ? 'Ver detalle de deuda y cobrar' : 'Ver cuenta corriente'"
                :aria-label="`Ver cuenta corriente de ${clienteVista.nombre || 'el cliente'}`"
                @click="showCuenta = true"
              >
                <div class="flex items-center justify-between gap-1">
                  <p class="text-[9px] uppercase tracking-wider font-bold" :class="saldo > 0 ? 'text-rose-500' : 'text-emerald-600 dark:text-emerald-400'">
                    Cuenta corriente
                  </p>
                  <i class="fa-solid fa-chevron-right text-[9px]" :class="saldo > 0 ? 'text-rose-300' : 'text-emerald-400/70'"></i>
                </div>
                <p class="font-mono-data font-bold text-lg leading-tight mt-0.5" :class="saldo > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'">
                  {{ fc(saldo) }}
                </p>
                <template v-if="limite > 0">
                  <div class="mt-1.5 h-1.5 rounded-full bg-white/80 dark:bg-slate-800 overflow-hidden">
                    <div class="h-full rounded-full transition-all" :class="creditoBarClass" :style="{ width: `${usoPct}%` }"></div>
                  </div>
                  <p class="text-[10px] mt-1 text-slate-500 dark:text-slate-400">
                    Límite {{ fc(limite) }} · {{ usoPct }}%
                  </p>
                </template>
                <p v-else class="text-[10px] mt-1 text-slate-500 dark:text-slate-400">
                  {{ saldo > 0 ? 'Sin límite cargado' : 'Sin deuda' }}
                </p>
                <p class="text-[9px] font-bold mt-1.5" :class="saldo > 0 ? 'text-rose-500' : 'text-emerald-600 dark:text-emerald-400'">
                  {{ saldo > 0 ? 'Ver detalle y cobrar' : 'Ver detalle' }}
                </p>
              </button>

              <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3">
                <div class="flex items-start justify-between gap-1">
                  <p class="text-[9px] uppercase tracking-wider font-bold text-slate-400">Lista de precios</p>
                  <button
                    v-if="puedeEditar"
                    type="button"
                    aria-label="Editar lista y crédito"
                    title="Editar lista de precios y límite de crédito"
                    class="-mt-1 -mr-1 w-6 h-6 shrink-0 rounded-lg text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                    @click="abrirEdicion('cuenta')"
                  >
                    <i class="fa-solid fa-pen-to-square text-[10px]"></i>
                  </button>
                </div>
                <p class="text-sm font-bold text-slate-900 dark:text-white leading-tight mt-1">
                  {{ clienteVista.lista_precio_nombre || 'Lista general' }}
                </p>
                <p class="text-[10px] text-slate-500 dark:text-slate-400 mt-1">
                  {{ diaVisitaLabel }}<template v-if="frecuenciaLabel"> · {{ frecuenciaLabel }}</template>
                </p>
              </div>
            </div>

            <!-- Contacto -->
            <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2.5">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-[10px] uppercase tracking-wider font-bold text-slate-400">Contacto</h3>
                <button
                  v-if="puedeEditar"
                  type="button"
                  aria-label="Editar contacto"
                  title="Editar teléfono, email y dirección"
                  class="-mr-1 w-7 h-7 shrink-0 rounded-lg text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  @click="abrirEdicion('contacto')"
                >
                  <i class="fa-solid fa-pen-to-square text-[11px]"></i>
                </button>
              </div>

              <div class="flex items-center justify-between gap-2">
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Teléfono</p>
                  <p v-if="telefono" class="text-xs font-semibold font-mono-data text-slate-800 dark:text-slate-100 truncate">{{ telefono }}</p>
                  <p v-else class="text-xs text-slate-400">Sin cargar</p>
                </div>
                <div v-if="telefono" class="flex items-center gap-1.5 shrink-0">
                  <a
                    v-if="telUrl"
                    :href="telUrl"
                    class="w-8 h-8 rounded-xl flex items-center justify-center bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                    :title="`Llamar a ${clienteVista.nombre || 'el cliente'}`"
                    :aria-label="`Llamar a ${clienteVista.nombre || 'el cliente'}`"
                  >
                    <i class="fa-solid fa-phone text-[11px]"></i>
                  </a>
                  <a
                    v-if="waUrl"
                    :href="waUrl"
                    target="_blank"
                    rel="noopener"
                    class="w-8 h-8 rounded-xl flex items-center justify-center bg-emerald-50 dark:bg-emerald-900/30 text-emerald-600 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40"
                    :title="`Enviar WhatsApp a ${clienteVista.nombre || 'el cliente'}`"
                    :aria-label="`Enviar WhatsApp a ${clienteVista.nombre || 'el cliente'}`"
                  >
                    <i class="fa-brands fa-whatsapp text-sm"></i>
                  </a>
                </div>
              </div>

              <button
                type="button"
                class="w-full flex items-center gap-2 rounded-xl -mx-1 px-1 py-1 text-left outline-none hover:bg-slate-50 dark:hover:bg-slate-800/60 focus-visible:ring-2 focus-visible:ring-brand-500/40 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
                :disabled="!direccion && !mapaUrl && !puedeEditar"
                :title="direccion ? 'Ver dirección, copiar o abrir en Maps' : (mapaUrl ? 'Ver ubicación en el mapa' : 'Agregar dirección')"
                aria-label="Ver dirección del cliente"
                @click="onClickDireccion"
              >
                <i class="fa-solid fa-location-dot text-slate-400 text-[11px] shrink-0"></i>
                <span class="min-w-0 flex-1">
                  <span class="block text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Dirección</span>
                  <span
                    class="block text-xs leading-snug"
                    :class="direccion || mapaUrl ? 'text-slate-700 dark:text-slate-200' : 'text-slate-400'"
                  >{{ direccion || (mapaUrl ? 'Ubicación GPS cargada' : 'Sin dirección cargada') }}</span>
                </span>
                <i v-if="direccion || mapaUrl || puedeEditar" class="fa-solid fa-chevron-right text-[9px] text-slate-300 shrink-0"></i>
              </button>

              <div class="flex items-start gap-2">
                <i class="fa-solid fa-envelope text-slate-400 text-[11px] mt-0.5"></i>
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Email</p>
                  <p v-if="email" class="text-xs text-slate-700 dark:text-slate-200 break-all">{{ email }}</p>
                  <p v-else class="text-xs text-slate-400">Sin cargar</p>
                </div>
              </div>
            </section>

            <!-- Visita y datos -->
            <section class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 space-y-2.5">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-[10px] uppercase tracking-wider font-bold text-slate-400">Visita y datos</h3>
                <button
                  v-if="puedeEditar"
                  type="button"
                  aria-label="Editar visita y datos"
                  title="Editar zona, frecuencia, categoría y notas"
                  class="-mr-1 w-7 h-7 shrink-0 rounded-lg text-slate-400 hover:text-brand-600 dark:hover:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30 flex items-center justify-center transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
                  @click="abrirEdicion('visita')"
                >
                  <i class="fa-solid fa-pen-to-square text-[11px]"></i>
                </button>
              </div>

              <div class="grid grid-cols-2 gap-x-3 gap-y-2.5">
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Zona / Subzona</p>
                  <p class="text-xs font-semibold text-slate-800 dark:text-slate-100">{{ zonaTexto }}</p>
                </div>
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Día de visita</p>
                  <p class="text-xs font-semibold text-slate-800 dark:text-slate-100">{{ diaVisitaLabel }}</p>
                </div>
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Frecuencia</p>
                  <p class="text-xs font-semibold text-slate-800 dark:text-slate-100">{{ frecuenciaLabel || '—' }}</p>
                </div>
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Categoría</p>
                  <p class="text-xs font-semibold text-slate-800 dark:text-slate-100">{{ categoriaLabel || '—' }}</p>
                </div>
                <div v-if="documentoTexto" class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Documento</p>
                  <p class="text-xs font-semibold font-mono-data text-slate-800 dark:text-slate-100">{{ documentoTexto }}</p>
                </div>
                <div class="min-w-0">
                  <p class="text-[9px] uppercase tracking-wider text-slate-400 font-semibold">Código</p>
                  <p class="text-xs font-semibold font-mono-data text-slate-800 dark:text-slate-100">{{ clienteVista.codigo_cliente || '—' }}</p>
                </div>
              </div>

              <div
                v-if="ultimaVisitaLabel"
                class="flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-100 dark:border-slate-800"
              >
                <i class="fa-regular fa-clock"></i>
                Última visita:
                <span class="font-semibold text-slate-700 dark:text-slate-200">{{ ultimaVisitaLabel }}</span>
              </div>

              <div
                v-if="notas"
                class="rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800/40 px-2.5 py-2 text-[11px] text-amber-800 dark:text-amber-200 leading-snug"
              >
                <i class="fa-solid fa-note-sticky mr-1"></i>{{ notas }}
              </div>
              <p v-else class="text-[11px] text-slate-400">Sin notas cargadas.</p>

            </section>
          </div>

          <footer class="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:pb-3 flex gap-2">
            <button
              type="button"
              aria-label="Ver historial de pedidos del cliente"
              class="flex-1 py-2.5 rounded-xl bg-brand-600 text-white text-xs font-bold hover:bg-brand-700 active:bg-brand-800 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 flex items-center justify-center gap-1.5"
              @click="showHistorial = true"
            >
              <i class="fa-solid fa-clock-rotate-left"></i>
              Historial
            </button>
            <button
              type="button"
              class="flex-1 py-2.5 rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-bold hover:bg-slate-800 dark:hover:bg-white transition-colors outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="emit('close')"
            >
              Cerrar
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>

  <ClientAddressSheet
    :open="showDireccion"
    :cliente="clienteVista"
    :puede-editar="puedeEditar"
    @close="showDireccion = false"
    @edit="abrirEdicion('contacto')"
  />

  <ClientCuentaCorrienteSheet
    :open="showCuenta"
    :cliente="clienteVista"
    :online="online"
    @close="showCuenta = false"
    @cobrado="onCuentaCobrada"
  />

  <ClientEditSheet
    :open="showEditar"
    :cliente="clienteVista"
    :seccion="seccionEdicion"
    :online="online"
    @close="showEditar = false"
    @guardado="onClienteGuardado"
  />

  <ClientHistorySheet
    :open="showHistorial"
    :cliente="clienteVista"
    :online="online"
    @close="showHistorial = false"
  />
</template>
