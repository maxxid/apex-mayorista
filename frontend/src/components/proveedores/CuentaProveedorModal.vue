<template>
  <BaseModal
    :model-value="!!proveedor"
    :title="`Cuenta — ${proveedor?.nombre || ''}`"
    size="2xl"
    @update:model-value="$emit('cerrar')"
  >
    <div v-if="cargando && !cuenta" class="py-12 text-center text-sm text-slate-500 dark:text-slate-400">
      <i class="fa-solid fa-circle-notch animate-spin"></i> Cargando...
    </div>
    <div v-else-if="cuenta" class="space-y-5">
      <div class="flex flex-wrap items-end justify-between gap-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
        <div>
          <p class="text-xs text-slate-500 dark:text-slate-400">{{ cuenta.saldo < 0 ? 'Saldo a favor nuestro' : 'Le debemos' }}</p>
          <p class="text-2xl font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(Math.abs(cuenta.saldo)) }}</p>
          <p v-if="cuenta.pagado_a_cuenta > 0" class="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Ya descuenta {{ fc(cuenta.pagado_a_cuenta) }} pagados a cuenta, sin asignar a una compra.
          </p>
        </div>
        <div v-if="puedeEditar && !formulario" class="flex gap-2">
          <BaseButton variant="secondary" size="sm" @click="abrir('deuda')">Cargar deuda anterior</BaseButton>
          <BaseButton variant="primary" size="sm" @click="abrir('pago')">Registrar pago</BaseButton>
        </div>
      </div>

      <form
        v-if="formulario"
        novalidate
        class="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-3"
        @submit.prevent="guardar"
      >
        <h4 class="text-sm font-semibold text-slate-800 dark:text-slate-100">
          {{ formulario === 'pago' ? 'Registrar pago' : 'Cargar deuda anterior' }}
        </h4>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <BaseSelect
            v-if="formulario === 'pago'"
            v-model="form.deuda_id"
            label="Qué estás pagando"
            :options="opcionesDeuda"
            placeholder=""
            @update:model-value="ponerSaldo"
          />
          <BaseInput v-model="form.monto" label="Monto" type="number" required />
          <template v-if="formulario === 'pago'">
            <BaseSelect v-model="form.origen" label="De dónde sale la plata" :options="origenes" placeholder="" />
            <BaseSelect v-model="form.medio_pago" label="Medio de pago" :options="medios" placeholder="" />
            <BaseInput v-model="form.comprobante_nro" label="N° de recibo o factura (opcional)" />
          </template>
          <BaseInput v-else v-model="form.detalle" label="Detalle" placeholder="Ej.: saldo anterior" />
        </div>
        <p v-if="formulario === 'pago'" class="text-xs text-slate-500 dark:text-slate-400">
          {{ form.origen === 'caja'
            ? 'Queda como egreso de la caja abierta.'
            : 'Baja la deuda sin tocar la caja: usalo si pagaste con plata que no salió de ahí.' }}
          <template v-if="!caja.abierta"> La caja está cerrada, por eso no se puede elegir.</template>
        </p>
        <p v-if="error" class="text-xs text-rose-600 dark:text-rose-400" role="alert">{{ error }}</p>
        <div class="flex gap-2">
          <BaseButton type="submit" variant="primary" size="sm" :loading="guardando">Guardar</BaseButton>
          <BaseButton type="button" variant="secondary" size="sm" :disabled="guardando" @click="formulario = ''">Cancelar</BaseButton>
        </div>
      </form>

      <section>
        <h4 class="text-sm font-semibold text-slate-700 dark:text-slate-200 mb-2">Pendiente de pago</h4>
        <p v-if="!deudas.length" class="text-sm text-slate-500 dark:text-slate-400">No hay compras sin pagar.</p>
        <ul v-else class="divide-y divide-slate-100 dark:divide-slate-800">
          <li v-for="d in deudas" :key="d.id" class="flex items-center justify-between gap-3 py-2 text-sm">
            <span class="min-w-0 text-slate-700 dark:text-slate-200">
              {{ d.detalle || 'Deuda' }}
              <span class="block text-xs text-slate-500 dark:text-slate-400">
                {{ formatDateShort(d.fecha_emision) }}<template v-if="d.pagada > 0"> · pagado {{ fc(d.pagada) }} de {{ fc(d.monto_original) }}</template>
              </span>
            </span>
            <span class="font-mono-data font-semibold text-slate-900 dark:text-white">{{ fc(d.saldo) }}</span>
          </li>
        </ul>
      </section>

      <section>
        <h4 class="text-sm font-semibold text-slate-700 dark:text-slate-200 mb-2">Pagos</h4>
        <p v-if="!pagos.length" class="text-sm text-slate-500 dark:text-slate-400">Todavía no hay pagos.</p>
        <ul v-else class="divide-y divide-slate-100 dark:divide-slate-800">
          <li v-for="p in pagos" :key="p.id" class="flex items-center justify-between gap-3 py-2 text-sm">
            <span class="min-w-0 text-slate-700 dark:text-slate-200" :class="p.anulado && 'line-through opacity-60'">
              {{ p.descripcion || (p.deuda_id ? 'Pago' : 'Pago a cuenta') }}
              <span class="block text-xs text-slate-500 dark:text-slate-400">
                {{ formatDateTime(p.fecha) }} · {{ nombreMedio(p.medio_pago) }} · {{ p.afecta_arqueo ? 'de la caja' : 'fuera de la caja' }}<template v-if="p.comprobante_nro"> · {{ p.comprobante_nro }}</template>
              </span>
            </span>
            <span class="flex items-center gap-2 shrink-0">
              <span class="font-mono-data font-semibold text-slate-900 dark:text-white" :class="p.anulado && 'line-through opacity-60'">{{ fc(p.monto) }}</span>
              <span v-if="p.anulado" class="text-xs text-slate-500">Anulado</span>
              <template v-else-if="puedeEditar">
                <BaseButton v-if="anulandoId !== p.id" variant="ghost" size="xs" @click="anulandoId = p.id">Anular</BaseButton>
                <template v-else>
                  <BaseButton variant="danger" size="xs" :loading="guardando" @click="anular(p)">Anular pago</BaseButton>
                  <BaseButton variant="secondary" size="xs" @click="anulandoId = null">No</BaseButton>
                </template>
              </template>
            </span>
          </li>
        </ul>
      </section>
    </div>
    <p v-else class="py-8 text-center text-sm text-rose-600">{{ error || 'No se pudo cargar la cuenta.' }}</p>
  </BaseModal>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { useCajaStore } from '@/stores/caja'
import { formatCurrency as fc, formatDateShort, formatDateTime } from '@/composables/useUtils'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseModal from '@/components/ui/BaseModal.vue'

const props = defineProps({
  proveedor: { type: Object, default: null },
  puedeEditar: { type: Boolean, default: false },
})
const emit = defineEmits(['cerrar', 'cambio'])

const toast = useToastStore()
const caja = useCajaStore()

const cuenta = ref(null)
const deudas = ref([])
const pagos = ref([])
const cargando = ref(false)
const guardando = ref(false)
const formulario = ref('')
const error = ref('')
const anulandoId = ref(null)
const form = reactive({ deuda_id: 0, monto: '', origen: 'caja', medio_pago: 'efectivo', comprobante_nro: '', detalle: '' })

const medios = [
  { value: 'efectivo', label: 'Efectivo' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'debito', label: 'Débito' },
  { value: 'credito', label: 'Crédito' },
  { value: 'mercadopago_qr', label: 'QR MercadoPago' },
  { value: 'mercadopago_pos', label: 'POS MercadoPago' },
  { value: 'smartpoint', label: 'SmartPoint' },
  { value: 'qr_interop', label: 'QR BCRA' },
]
const nombreMedio = v => medios.find(m => m.value === v)?.label || v

const origenes = computed(() => [
  ...(caja.abierta ? [{ value: 'caja', label: 'De la caja de hoy' }] : []),
  { value: 'afuera', label: 'De otro lado (banco, plata propia)' },
])

const opcionesDeuda = computed(() => [
  ...deudas.value.map(d => ({ value: d.id, label: `${d.detalle || 'Deuda'} · falta ${fc(d.saldo)}` })),
  { value: 0, label: 'A cuenta (sin elegir compra)' },
])

const base = computed(() => `/api/proveedores/${props.proveedor?.id}`)

async function cargar() {
  cargando.value = true
  error.value = ''
  try {
    const [c, d, p] = await Promise.all([
      api.get(`${base.value}/estado-cuenta`),
      api.get(`${base.value}/deudas`),
      api.get(`${base.value}/pagos?solo_activos=false`),
      caja.fetchEstado(),
    ])
    cuenta.value = c
    deudas.value = Array.isArray(d) ? d : []
    pagos.value = Array.isArray(p) ? p : []
  } catch (e) {
    error.value = e?.data?.detail || e?.message || 'No se pudo cargar la cuenta.'
  } finally {
    cargando.value = false
  }
}

watch(() => props.proveedor?.id, (id) => {
  cuenta.value = null
  formulario.value = ''
  anulandoId.value = null
  if (id) cargar()
})

function abrir(tipo) {
  error.value = ''
  Object.assign(form, {
    deuda_id: deudas.value[0]?.id || 0, monto: '', comprobante_nro: '', detalle: '',
    origen: caja.abierta ? 'caja' : 'afuera', medio_pago: 'efectivo',
  })
  formulario.value = tipo
  if (tipo === 'pago') ponerSaldo(form.deuda_id)
}

function ponerSaldo(id) {
  form.monto = deudas.value.find(d => d.id === Number(id))?.saldo || ''
}

async function guardar() {
  const monto = Number(form.monto)
  if (!(monto > 0)) {
    error.value = 'Escribí un monto mayor a 0.'
    return
  }
  guardando.value = true
  error.value = ''
  try {
    if (formulario.value === 'pago') {
      await api.post(`${base.value}/pagos`, {
        monto,
        medio_pago: form.medio_pago,
        deuda_id: Number(form.deuda_id) || null,
        comprobante_nro: form.comprobante_nro || '',
        afecta_arqueo: form.origen === 'caja',
      })
      toast.success('Pago registrado')
    } else {
      await api.post(`${base.value}/deudas`, { monto, detalle: form.detalle || 'Saldo anterior' })
      toast.success('Deuda cargada')
    }
    formulario.value = ''
    await cargar()
    emit('cambio')
  } catch (e) {
    error.value = e?.data?.detail || e?.message || 'No se pudo guardar.'
  } finally {
    guardando.value = false
  }
}

async function anular(pago) {
  guardando.value = true
  try {
    await api.post(`${base.value}/pagos/${pago.id}/anular`, { motivo: '' })
    toast.success('Pago anulado')
    anulandoId.value = null
    await cargar()
    emit('cambio')
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo anular el pago')
  } finally {
    guardando.value = false
  }
}
</script>
