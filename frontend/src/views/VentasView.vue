<script setup>
import { ref, computed, onMounted } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import api from '@/services/api'
import { formatCurrency as fc, formatDateTime } from '@/composables/useUtils'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'
import BaseTable from '@/components/ui/BaseTable.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import TicketModal from '@/components/layout/TicketModal.vue'
import FacturaDetalleModal from '@/components/layout/FacturaDetalleModal.vue'

const auth = useAuthStore()
const toast = useToastStore()

const filtroFecha = ref('')
const filtroFechaHasta = ref('')
const filtroEstado = ref('')
const filtroMedioPago = ref('')
const filtroFactura = ref('')
const filtroSearch = ref('')
const expandedRows = ref([])
const syncing = ref(false)
const anullingId = ref(null)
const confirmingId = ref(null)
const loading = ref(true)
const anularTarget = ref(null)
const confirmTarget = ref(null)
// Corrección del medio de pago de una venta ya cobrada: qué venta se está
// corrigiendo, cuál es el medio propuesto y si está viajando el pedido.
const correccionTarget = ref(null)
const medioPropuesto = ref('')
const corrigiendo = ref(false)
const showTicket = ref(false)
const ticketData = ref({ items: [], numero: '', fecha: '', total: 0, descuento: 0, medio_pago: '', cliente: '', sucursal: '' })

const sales = ref([])
const facturasMap = ref({})
const facturandoId = ref(null)
const showFacturaDetalle = ref(false)
const detalleFactura = ref(null)
const detalleVenta = ref(null)

const tableColumns = [
  { key: 'expand', label: '', width: 'w-10' },
  { key: 'id', label: 'Ticket' },
  { key: 'fecha', label: 'Fecha' },
  { key: 'cliente_nombre', label: 'Cliente' },
  { key: 'medio_pago', label: 'Medio de Pago' },
  { key: 'descuento', label: 'Descuento', align: 'right' },
  { key: 'total', label: 'Total', align: 'right' },
  { key: 'estado', label: 'Estado' },
  { key: 'factura', label: 'Factura' },
  { key: 'acciones', label: '', align: 'right' }
]

const estadoOptions = [
  { value: '', label: 'Todos' },
  { value: 'confirmada', label: 'Completadas' },
  { value: 'pendiente', label: 'Pendientes' },
  { value: 'anulada', label: 'Anuladas' },
]

// Los mismos medios que el backend acepta para una venta, cuenta digital
// incluida. Sirve para el filtro de la lista y para corregir el medio de pago
// de una venta ya cobrada (los digitales no estaban ni en el filtro).
const MEDIOS_CORRECCION = [
  { value: 'efectivo', label: 'Efectivo' },
  { value: 'debito', label: 'Débito' },
  { value: 'credito', label: 'Crédito' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'mercadopago_qr', label: 'MercadoPago QR' },
  { value: 'qr_interop', label: 'QR BCRA' },
  { value: 'mercadopago_pos', label: 'MercadoPago POS' },
  { value: 'smartpoint', label: 'SmartPoint' },
  { value: 'cta_corriente', label: 'Cuenta Corriente' },
]

const medioPagoOptions = [
  { value: '', label: 'Todos' },
  ...MEDIOS_CORRECCION,
]

const facturaOptions = [
  { value: '', label: 'Todas' },
  { value: 'sin_factura', label: 'Sin Factura' },
  { value: 'pendiente', label: 'Pendiente' },
  { value: 'emitida', label: 'Emitida' },
]

const hasActiveFilters = computed(() => {
  return filtroFecha.value || filtroFechaHasta.value || filtroEstado.value || filtroMedioPago.value || filtroFactura.value || filtroSearch.value
})

function clearFilters() {
  filtroFecha.value = ''
  filtroFechaHasta.value = ''
  filtroEstado.value = ''
  filtroMedioPago.value = ''
  filtroFactura.value = ''
  filtroSearch.value = ''
}

const filteredSales = computed(() => {
  let result = sales.value

  if (filtroFecha.value) {
    const desde = filtroFecha.value
    const hasta = filtroFechaHasta.value
    result = result.filter(s => {
      if (!s.fecha) return false
      const fecha = s.fecha.substring(0, 10)
      if (hasta) {
        return fecha >= desde && fecha <= hasta
      }
      return fecha.startsWith(desde)
    })
  }

  if (filtroEstado.value) {
    result = result.filter(s => s.estado === filtroEstado.value)
  }

  if (filtroMedioPago.value) {
    result = result.filter(s => s.medio_pago === filtroMedioPago.value)
  }

  if (filtroFactura.value) {
    if (filtroFactura.value === 'sin_factura') {
      result = result.filter(s => !facturasMap.value[s.id])
    } else if (filtroFactura.value === 'pendiente') {
      result = result.filter(s => facturasMap.value[s.id] && facturasMap.value[s.id].estado !== 'emitida')
    } else if (filtroFactura.value === 'emitida') {
      result = result.filter(s => facturasMap.value[s.id] && facturasMap.value[s.id].estado === 'emitida')
    }
  }

  if (filtroSearch.value) {
    const q = filtroSearch.value.toLowerCase()
    result = result.filter(s =>
      (s.numero || '').toLowerCase().includes(q) ||
      (s.cliente_nombre || '').toLowerCase().includes(q) ||
      (s.medio_pago || '').toLowerCase().includes(q) ||
      String(s.total).includes(q) ||
      String(s.id).includes(q)
    )
  }

  return result
})

const tableRows = computed(() => filteredSales.value)

onMounted(async () => {
  await fetchVentas()
  await fetchEmisorConfig()
})

async function fetchVentas() {
  loading.value = true
  try {
    const data = await api.get('/api/ventas')
    if (data && data.length) sales.value = data
    await fetchFacturas()
  } catch { /* fallback to mock */ }
  loading.value = false
}

async function fetchFacturas() {
  try {
    const facturas = await api.get('/api/facturacion/facturas')
    if (facturas && facturas.length) {
      facturasMap.value = {}
      for (const f of facturas) {
        facturasMap.value[f.venta_id] = f
      }
    }
  } catch { /* silently ignore */ }
}

async function emitirFactura(ventaId) {
  facturandoId.value = ventaId
  try {
    const res = await api.post(`/api/facturacion/facturas/${ventaId}/emitir`, {})
    if (res && res.estado === 'rechazada') {
      facturasMap.value[ventaId] = res
      toast.error(`Factura rechazada: ${res.error_message || 'verificar cert/key AFIP'}`)
    } else if (res && res.id) {
      facturasMap.value[ventaId] = res
      toast.success(res.cae ? `Factura emitida CAE: ${res.cae}` : 'Factura pendiente')
    }
    await fetchEmisorConfig()
    abrirDetalleFactura(ventaId)
  } catch (e) {
    toast.error(e?.message || 'Error al emitir factura')
  } finally {
    facturandoId.value = null
  }
}

const emisorConfig = ref({})
async function fetchEmisorConfig() {
  try {
    const data = await api.get('/api/config/ajustes')
    if (data) {
      emisorConfig.value = {
        nombre: data.empresa_nombre?.valor || '',
        domicilio: data.empresa_domicilio?.valor || '',
        condicion_iva: data.empresa_condicion_iva?.valor || 'responsable_inscripto',
        ingresos_brutos: data.empresa_ingresos_brutos?.valor || '',
        fecha_inicio: data.empresa_fecha_inicio?.valor || '',
        cuit: data.afip_cuit?.valor || ''
      }
    }
  } catch { /* ignore */ }
}

async function abrirDetalleFactura(ventaId) {
  const venta = sales.value.find(s => s.id === ventaId)
  const factura = facturasMap.value[ventaId]
  if (!venta) return
  detalleVenta.value = venta
  detalleFactura.value = factura
  if (!emisorConfig.value.cuit) {
    await fetchEmisorConfig()
  }
  showFacturaDetalle.value = true
}

function verTicket(row) {
  ticketData.value = {
    items: (row.items || []).map(i => ({ ...i, nombre: i.producto_nombre || i.nombre || 'Producto' })),
    numero: row.numero || `#${row.id}`,
    fecha: row.fecha ? formatDateTime(row.fecha) : '',
    total: row.total || 0,
    descuento: row.descuento || 0,
    medio_pago: row.medio_pago || '',
    cliente: row.cliente_nombre || '',
    sucursal: 'Sucursal Principal'
  }
  showTicket.value = true
}

function verFactura(ventaId) {
  abrirDetalleFactura(ventaId)
}

async function syncData() {
  syncing.value = true
  try {
    await fetchVentas()
    toast.success('Datos sincronizados')
  } catch {
    toast.warning('Error al sincronizar')
  } finally {
    syncing.value = false
  }
}

const exportando = ref(false)
async function exportarExcel() {
  exportando.value = true
  try {
    const params = {}
    if (filtroFecha.value) params.fecha_desde = filtroFecha.value
    if (filtroFechaHasta.value) params.fecha_hasta = filtroFechaHasta.value
    if (filtroEstado.value) params.estado = filtroEstado.value
    const blob = await api.request('GET', '/api/ventas/exportar', null, params, { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `ventas_${filtroFecha.value || 'todas'}_${filtroFechaHasta.value || ''}.xlsx`.replace(/_+$/, '')
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    toast.success('Exportación descargada')
  } catch (e) {
    toast.error(e?.message || 'No se pudo exportar')
  } finally {
    exportando.value = false
  }
}

function toggleRow(id) {
  const idx = expandedRows.value.indexOf(id)
  if (idx >= 0) {
    expandedRows.value.splice(idx, 1)
  } else {
    expandedRows.value.push(id)
  }
}

function estadoVariant(estado) {
  // El backend devuelve `confirmada | pendiente | anulada`.
  const map = {
    confirmada: 'success',
    pendiente: 'warning',
    anulada: 'danger'
  }
  return map[estado] || 'default'
}

function confirmAnular(sale) {
  anularTarget.value = sale
}

async function executeAnular() {
  if (!anularTarget.value) return
  anullingId.value = anularTarget.value.id
  try {
    const res = await api.put(`/api/ventas/${anularTarget.value.id}/anular`, {})
    const sale = sales.value.find(s => s.id === anularTarget.value.id)
    if (sale) sale.estado = res?.estado || 'anulada'
    toast.info(`Venta #${anularTarget.value.id} anulada`)
    await fetchVentas()
  } catch (e) {
    toast.error(e?.response?.data?.detail || e?.message || 'No se pudo anular la venta')
  } finally {
    anullingId.value = null
    anularTarget.value = null
  }
}

// Corregir el medio de pago de una venta que ya se cobró (la cliente dijo
// SmartPoint, no pudo y terminó en transferencia). El backend mueve los
// ingresos que esa venta dejó en caja al medio nuevo, marca la venta con
// `modificada_en` y deja el evento en pendientes de Auditoría.
function abrirCorreccion(row) {
  correccionTarget.value = row
  medioPropuesto.value = ''
}

async function ejecutarCorreccion() {
  const venta = correccionTarget.value
  if (!venta || !medioPropuesto.value) return
  corrigiendo.value = true
  try {
    await api.put(`/api/ventas/${venta.id}/medio-pago`, { medio_pago: medioPropuesto.value })
    const nuevo = MEDIOS_CORRECCION.find(m => m.value === medioPropuesto.value)
    toast.success(`Venta #${venta.id}: medio de pago corregido a ${nuevo?.label || medioPropuesto.value}`)
    correccionTarget.value = null
    await fetchVentas()
  } catch (e) {
    toast.error(e?.response?.data?.detail || e?.message || 'No se pudo corregir el medio de pago')
  } finally {
    corrigiendo.value = false
  }
}

function confirmPendiente(sale) {
  confirmTarget.value = sale
}

async function executeConfirm() {
  if (!confirmTarget.value) return
  confirmingId.value = confirmTarget.value.id
  try {
    const res = await api.put(`/api/ventas/${confirmTarget.value.id}/confirmar`, {
      medio_pago: 'efectivo',
      efectivo_pagado: 0,
      descuento: 0
    })
    const sale = sales.value.find(s => s.id === confirmTarget.value.id)
    if (sale) sale.estado = res?.estado || 'confirmada'
    toast.success(`Venta #${confirmTarget.value.id} confirmada`)
    await fetchVentas()
  } catch (e) {
    toast.error(e?.response?.data?.detail || e?.message || 'Error al confirmar la venta')
  } finally {
    confirmingId.value = null
    confirmTarget.value = null
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="encabezado-vista">
      <div>
        <p class="text-sm text-slate-500 dark:text-slate-400">Historial de ventas</p>
      </div>
      <div class="encabezado-acciones">
        <BaseButton variant="secondary" size="sm" :loading="syncing" @click="syncData">
          <i :class="syncing ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-arrows-rotate'"></i>
          {{ syncing ? 'Sincronizando...' : 'Sincronizar' }}
        </BaseButton>
        <BaseButton variant="primary" size="sm" :loading="exportando" @click="exportarExcel">
          <i :class="exportando ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-file-excel'"></i>
          {{ exportando ? 'Exportando...' : 'Exportar Excel' }}
        </BaseButton>
        <BaseButton v-if="hasActiveFilters" variant="ghost" size="sm" @click="clearFilters">
          <i class="fa-solid fa-times mr-1"></i> Limpiar Filtros
        </BaseButton>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <div class="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl">
        <button
          v-for="est in estadoOptions"
          :key="est.value"
          type="button"
          class="px-3 py-1.5 rounded-lg text-[11px] font-semibold transition-all"
          :class="filtroEstado === est.value ? 'bg-white dark:bg-slate-700 text-brand-600 shadow-sm' : 'text-slate-500 hover:text-slate-700 dark:text-slate-400'"
          @click="filtroEstado = est.value"
        >
          {{ est.label }}
        </button>
      </div>

      <select
        v-model="filtroMedioPago"
        class="px-3 py-1.5 text-xs border border-slate-200 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-900 focus:border-brand-500 focus:ring-1 focus:ring-brand-500/20 w-36"
      >
        <option value="">Medio de Pago</option>
        <option value="efectivo">Efectivo</option>
        <option value="debito">Débito</option>
        <option value="credito">Crédito</option>
        <option value="transferencia">Transferencia</option>
        <option value="cta_corriente">Cta. Cte.</option>
      </select>

      <select
        v-model="filtroFactura"
        class="px-3 py-1.5 text-xs border border-slate-200 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-900 focus:border-brand-500 focus:ring-1 focus:ring-brand-500/20 w-36"
      >
        <option value="">Factura</option>
        <option value="sin_factura">Sin Factura</option>
        <option value="pendiente">Pendiente</option>
        <option value="emitida">Emitida</option>
      </select>

      <div class="relative flex-1 min-w-[200px] max-w-xs">
        <i class="fa-solid fa-search absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-xs"></i>
        <input
          v-model="filtroSearch"
          type="text"
          placeholder="Buscar ticket, cliente..."
          class="pl-8 pr-3 py-1.5 text-xs w-full border border-slate-200 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-900 focus:border-brand-500 focus:ring-1 focus:ring-brand-500/20"
        >
      </div>

      <div class="flex w-full items-center gap-2 sm:ml-auto sm:w-auto">
        <span class="text-[10px] text-slate-400">Desde</span>
        <input
          v-model="filtroFecha"
          type="date"
          class="min-w-0 flex-1 sm:flex-none px-2 py-1.5 text-xs border border-slate-200 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-900 focus:border-brand-500"
        >
        <span class="text-[10px] text-slate-400">Hasta</span>
        <input
          v-model="filtroFechaHasta"
          type="date"
          class="min-w-0 flex-1 sm:flex-none px-2 py-1.5 text-xs border border-slate-200 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-900 focus:border-brand-500"
        >
      </div>
    </div>

    <BaseCard padding="none">
      <BaseTable
        :columns="tableColumns"
        :rows="tableRows"
        :loading="loading"
        :expanded-rows="expandedRows"
        empty-title="Sin ventas"
        empty-text="No hay ventas para mostrar en este período."
        empty-icon="fa-receipt"
      >
        <template #expand="{ row }">
          <button
            type="button"
            class="w-6 h-6 rounded-lg flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
            @click.stop="toggleRow(row.id)"
          >
            <i class="fa-solid text-[10px]" :class="expandedRows.includes(row.id) ? 'fa-chevron-down' : 'fa-chevron-right'"></i>
          </button>
        </template>
        <template #id="{ row }">
          <span class="text-xs font-bold text-slate-700 dark:text-slate-200">#{{ row.id }}</span>
        </template>
        <template #fecha="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-400">{{ formatDateTime(row.fecha) }}</span>
        </template>
        <template #cliente_nombre="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.cliente_nombre || row.comprador_cuit || '2014' }}</span>
        </template>
        <template #medio_pago="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300 capitalize">{{ row.medio_pago || '—' }}</span>
          <span
            v-if="row.modificada_en"
            class="ml-1.5 inline-flex items-center px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
            title="Medio de pago corregido después de cobrada. Quién lo hizo y cuándo: Auditoría."
          >
            corregida
          </span>
        </template>
        <template #descuento="{ row }">
          <span class="text-xs font-mono-data text-red-500">{{ row.descuento > 0 ? fc(row.descuento) : '—' }}</span>
        </template>
        <template #total="{ row }">
          <span class="text-xs font-mono-data font-bold text-slate-800 dark:text-slate-100">{{ fc(row.total) }}</span>
        </template>
        <template #estado="{ row }">
          <BaseBadge :variant="estadoVariant(row.estado)" size="xs">{{ row.estado }}</BaseBadge>
        </template>
        <template #factura="{ row }">
          <div v-if="facturasMap[row.id]">
            <button
              type="button"
              :disabled="facturandoId === row.id"
              class="px-2 py-1 bg-green-50 dark:bg-green-900/20 hover:bg-green-100 dark:hover:bg-green-900/30 text-green-700 dark:text-green-300 rounded-lg text-[10px] font-bold transition disabled:opacity-50"
              @click.stop="verFactura(row.id)"
            >
              <i :class="facturasMap[row.id].estado === 'emitida' ? 'fa-solid fa-file-signature' : (facturasMap[row.id].estado === 'rechazada' ? 'fa-solid fa-triangle-exclamation' : 'fa-solid fa-clock')" class="mr-1"></i>
              {{ facturasMap[row.id].estado === 'emitida' ? (facturasMap[row.id].cae ? `CAE: ${facturasMap[row.id].cae.substring(0,8)}...` : 'Ver') : facturasMap[row.id].estado }}
            </button>
          </div>
          <button
            v-else-if="row.estado === 'confirmada'"
            type="button"
            :disabled="facturandoId === row.id"
            class="px-2 py-1 bg-emerald-50 dark:bg-emerald-900/20 hover:bg-emerald-100 dark:hover:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 rounded-lg text-[10px] font-bold transition disabled:opacity-50"
            @click.stop="emitirFactura(row.id)"
          >
            <i :class="facturandoId === row.id ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-file-export'" class="mr-1"></i>
            {{ facturandoId === row.id ? '...' : 'EMITIR' }}
          </button>
          <span v-else class="text-[10px] text-slate-400">—</span>
        </template>
        <template #acciones="{ row }">
          <div class="flex items-center justify-end gap-1">
            <button
              v-if="row.estado === 'confirmada' && !facturasMap[row.id]"
              type="button"
              :disabled="facturandoId === row.id"
              class="px-2 py-1 bg-emerald-50 dark:bg-emerald-900/20 hover:bg-emerald-100 dark:hover:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 rounded-lg text-[10px] font-bold transition disabled:opacity-50"
              @click.stop="emitirFactura(row.id)"
            >
              <i :class="facturandoId === row.id ? 'fa-solid fa-circle-notch fa-spin' : 'fa-regular fa-file-lines'" class="mr-1"></i>
              {{ facturandoId === row.id ? 'Facturando...' : 'Facturar' }}
            </button>
            <button
              v-if="row.estado === 'pendiente'"
              type="button"
              :disabled="confirmingId === row.id"
              class="px-2 py-1 bg-emerald-50 dark:bg-emerald-900/20 hover:bg-emerald-100 dark:hover:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 rounded-lg text-[10px] font-bold transition disabled:opacity-50"
              @click.stop="confirmPendiente(row)"
            >
              <i :class="[confirmingId === row.id ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-check', 'mr-1']"></i>
              {{ confirmingId === row.id ? 'Confirmando...' : 'Confirmar' }}
            </button>
            <button
              type="button"
              class="px-2 py-1 bg-brand-50 dark:bg-brand-900/20 hover:bg-brand-100 dark:hover:bg-brand-900/30 text-brand-700 dark:text-brand-300 rounded-lg text-[10px] font-bold transition"
              @click.stop="toggleRow(row.id)"
            >
              <i class="fa-solid fa-eye mr-1"></i> Ver
            </button>
            <button
              type="button"
              class="px-2 py-1 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-600 dark:text-slate-300 rounded-lg text-[10px] font-bold transition"
              @click.stop="verTicket(row)"
            >
              <i class="fa-solid fa-receipt mr-1"></i> Ticket
            </button>
            <!-- Corregir el medio de pago de una venta cobrada: es el caso de
                 la cliente que dijo SmartPoint y terminó en transferencia.
                 Deja la marca "corregida" en la fila. -->
            <button
              v-if="row.estado === 'confirmada'"
              type="button"
              class="px-2 py-1 bg-blue-50 dark:bg-blue-900/20 hover:bg-blue-100 dark:hover:bg-blue-900/30 text-blue-700 dark:text-blue-300 rounded-lg text-[10px] font-bold transition"
              @click.stop="abrirCorreccion(row)"
            >
              <i class="fa-solid fa-money-bill-transfer mr-1"></i> Corregir medio
            </button>
            <!-- Sin botón "Editar" (volver a cargar los ítems y rehacer la
                 venta) a propósito: su flujo anula la venta en cuanto se abre
                 y eso es el ítem B de PENDIENTES (cambio de mercadería), que el
                 dueño decidió dejar planificado. -->
            <button
              v-if="row.estado === 'confirmada'"
              type="button"
              :disabled="anullingId === row.id"
              class="px-2 py-1 bg-red-50 dark:bg-red-900/20 hover:bg-red-100 dark:hover:bg-red-900/30 text-red-600 dark:text-red-300 rounded-lg text-[10px] font-bold transition disabled:opacity-50"
              @click.stop="confirmAnular(row)"
            >
              <i :class="[anullingId === row.id ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-ban', 'mr-1']"></i>
              {{ anullingId === row.id ? 'Anulando...' : 'Anular' }}
            </button>
          </div>
        </template>
        <template #detail="{ row }">
          <p class="text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase mb-2">Detalle de Productos</p>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-left">
                  <th class="py-1.5 text-[10px] font-bold text-slate-400 uppercase">Producto</th>
                  <th class="py-1.5 text-[10px] font-bold text-slate-400 uppercase text-center">Cant.</th>
                  <th class="py-1.5 text-[10px] font-bold text-slate-400 uppercase text-right">Precio</th>
                  <th class="py-1.5 text-[10px] font-bold text-slate-400 uppercase text-right">Subtotal</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 dark:divide-slate-800">
                <tr v-for="(item, idx) in row.items" :key="idx">
                  <td class="py-1.5 text-slate-700 dark:text-slate-200">
                    {{ item.producto_nombre || item.nombre || '—' }}
                    <span v-if="item.oferta_info" class="ml-1 text-[9px] text-orange-500 font-bold">[{{ item.oferta_info }}]</span>
                  </td>
                  <td class="py-1.5 text-slate-600 dark:text-slate-400 text-center">{{ item.cantidad }}</td>
                  <td class="py-1.5 text-slate-600 dark:text-slate-400 text-right font-mono-data">{{ fc(item.precio_unitario) }}</td>
                  <td class="py-1.5 text-slate-800 dark:text-slate-100 text-right font-mono-data font-bold">{{ fc(item.subtotal) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="flex flex-wrap items-center gap-4 sm:gap-6 pt-3 border-t border-slate-200 dark:border-slate-700 mt-3">
            <div class="flex items-center gap-2">
              <span class="text-[10px] font-bold text-slate-400 uppercase">Total</span>
              <span class="text-sm font-mono-data font-bold text-brand-700 dark:text-brand-400">{{ fc(row.total) }}</span>
            </div>
            <div v-if="row.descuento > 0" class="flex items-center gap-2">
              <span class="text-[10px] font-bold text-slate-400 uppercase">Descuento</span>
              <span class="text-sm font-mono-data font-bold text-red-600 dark:text-red-400">{{ fc(row.descuento) }}</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-[10px] font-bold text-slate-400 uppercase">Medio de Pago</span>
              <span class="text-xs font-bold text-slate-700 dark:text-slate-200 capitalize">{{ row.medio_pago || '—' }}</span>
            </div>
          </div>
        </template>
      </BaseTable>
    </BaseCard>

    <BaseModal v-model="anularTarget" title="Anular Venta" size="sm">
      <div class="text-center">
        <div class="w-12 h-12 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center mx-auto mb-3">
          <i class="fa-solid fa-triangle-exclamation text-red-500 text-xl"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-950 dark:text-white font-display mb-1">Anular Venta</h3>
        <p class="text-sm text-slate-500 dark:text-slate-400 mb-5">
          ¿Estás seguro de anular la venta <strong class="text-slate-900 dark:text-slate-100">#{{ anularTarget?.id }}</strong>? Esta acción no se puede deshacer.
        </p>
        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="anularTarget = null">Cancelar</BaseButton>
          <BaseButton variant="danger" :loading="anullingId === anularTarget?.id" class="flex-1" @click="executeAnular">
            <i class="fa-solid fa-ban"></i> Anular
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <BaseModal v-model="confirmTarget" title="Confirmar Venta" size="sm">
      <div class="text-center">
        <div class="w-12 h-12 rounded-2xl bg-emerald-50 dark:bg-emerald-900/20 flex items-center justify-center mx-auto mb-3">
          <i class="fa-solid fa-check text-emerald-500 text-xl"></i>
        </div>
        <h3 class="text-lg font-bold text-slate-950 dark:text-white font-display mb-1">Confirmar Venta</h3>
        <p class="text-sm text-slate-500 dark:text-slate-400 mb-2">
          La venta <strong class="text-slate-900 dark:text-slate-100">#{{ confirmTarget?.id }}</strong> quedó pendiente. ¿Confirmarla ahora?
        </p>
        <p class="text-xs text-amber-600 dark:text-amber-400 mb-5">
          Descontará el stock registrado en lotes y dejará marcado el déficit si se vendió por encima.
        </p>
        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="confirmTarget = null">Cancelar</BaseButton>
          <BaseButton variant="primary" :loading="confirmingId === confirmTarget?.id" class="flex-1" @click="executeConfirm">
            <i class="fa-solid fa-check"></i> Confirmar
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <BaseModal v-model="correccionTarget" title="Corregir medio de pago" size="sm">
      <div v-if="correccionTarget">
        <div class="flex items-center gap-3 mb-5">
          <div class="w-10 h-10 rounded-xl bg-blue-50 dark:bg-blue-900/30 flex items-center justify-center text-blue-600 dark:text-blue-300 shrink-0">
            <i class="fa-solid fa-money-bill-transfer"></i>
          </div>
          <div class="text-xs text-slate-600 dark:text-slate-300 leading-5">
            Venta <strong class="text-slate-900 dark:text-white">#{{ correccionTarget.id }}</strong>
            · {{ fc(correccionTarget.total) }}<br />
            Pagó con <strong class="capitalize text-slate-900 dark:text-white">{{ correccionTarget.medio_pago }}</strong>
          </div>
        </div>

        <p class="text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase mb-2">Pasó a pagar con</p>
        <div class="grid grid-cols-3 gap-2 mb-4">
          <button
            v-for="medio in MEDIOS_CORRECCION"
            :key="medio.value"
            type="button"
            class="px-2 py-2 rounded-lg text-xs font-semibold transition border"
            :class="medioPropuesto === medio.value
              ? 'bg-blue-600 border-blue-600 text-white'
              : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-blue-400'"
            @click="medioPropuesto = medio.value"
          >
            {{ medio.label }}
          </button>
        </div>

        <p class="text-[11px] text-slate-500 dark:text-slate-400 mb-5">
          El dinero queda anotado en caja bajo ese medio y la venta se marca como
          corregida. El cambio queda en <strong>Auditoría</strong> como pendiente
          de revisión. No se toca la mercadería ni el stock.
        </p>

        <div class="flex gap-3">
          <BaseButton variant="secondary" class="flex-1" @click="correccionTarget = null">Cancelar</BaseButton>
          <BaseButton
            variant="primary"
            class="flex-1"
            :disabled="!medioPropuesto"
            :loading="corrigiendo"
            @click="ejecutarCorreccion"
          >
            <i class="fa-solid fa-check"></i> Corregir
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <TicketModal :show="showTicket" :ticket="ticketData" @close="showTicket = false" />

    <FacturaDetalleModal
      :show="showFacturaDetalle"
      :factura="detalleFactura"
      :venta="detalleVenta"
      :emisor="emisorConfig"
      @close="showFacturaDetalle = false"
      @reemitir="emitirFactura(detalleVenta?.id)"
    />
  </div>
</template>
