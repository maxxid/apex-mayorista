<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { useToastStore } from '@/stores/toasts'
import { useProductosStore } from '@/stores/productos'
import api from '@/services/api'
import { colorDeCategoria } from '@/services/categorias'
import { formatCurrency as fc } from '@/composables/useUtils'
import { confirmar } from '@/composables/useConfirmar'
import { LINK_META, DEFAULT_BLOCKS, esLinkOculto, prepararBloques } from '@/config/navegacion'
import { POS_HABILITADO, CALCULADORA_HABILITADA } from '@/config/features'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseToggle from '@/components/ui/BaseToggle.vue'
import LaboratorioQr from '@/components/ajustes/LaboratorioQr.vue'

const toast = useToastStore()

const saving = ref(false)
const loading = ref(true)
const generando = ref(false)
const subiendo = ref(false)
const csrGenerado = ref(false)
const csrContent = ref('')
const claveContent = ref('')
const certInfo = ref(null)
const certUpload = ref('')
const showGuide = ref(false)
const certContent = ref('')
const claveGenerada = ref('')
const pemUpload = ref('')
const ticketExpanded = ref(false)
const depositoExpanded = ref(false)
const ubicandoDeposito = ref(false)
const afipExpanded = ref(false)
const facturacionExpanded = ref(false)
const bancariosExpanded = ref(false)
const mercadopagoExpanded = ref(false)
const qrInteropExpanded = ref(false)
const qrLaboratorioExpanded = ref(false)

// Laboratorio de QR: oculto a pedido del usuario. El componente, los endpoints
// y qr_interop_service.py siguen en el repo. Revertir a `true` para volver a
// mostrarlo (los QR generados por el propio ERP no son aceptados por las
// billeteras: ver notas de diagnostico).
const MOSTRAR_LABORATORIO_QR = false
const ventasExpanded = ref(false)
const denominacionesExpanded = ref(false)
const recargasExpanded = ref(false)
const cajaExpanded = ref(false)
const posExpanded = ref(false)
const iaExpanded = ref(false)
const iaProbando = ref(false)
const iaConfig = ref(null)
const iaKeyNueva = ref('')
const iaLimiteTexto = ref('')

const ESTADO_IA = computed(() => {
  const c = iaConfig.value
  if (!c) return { texto: 'Cargando…', clase: 'text-slate-400', icono: 'fa-solid fa-circle-notch animate-spin' }
  if (!c.plan_incluye_ia) return { texto: `Plan ${c.plan}: sin IA`, clase: 'text-violet-600 dark:text-violet-400', icono: 'fa-solid fa-lock' }
  if (c.configure_key) return { texto: 'Sin API key', clase: 'text-amber-500', icono: 'fa-solid fa-key' }
  if (!c.habilitada) return { texto: 'Deshabilitada', clase: 'text-slate-500', icono: 'fa-solid fa-circle-minus' }
  return { texto: 'Activa', clase: 'text-green-600 dark:text-green-400', icono: 'fa-solid fa-circle-check' }
})

const USO_IA = computed(() => {
  const c = iaConfig.value
  if (!c) return { llamadas: 0, limite: null, texto: '', pct: 0, sinLimite: true }
  const llamadas = c.uso_mes?.llamadas || 0
  const limite = c.limite_mes
  const sinLimite = !limite || limite <= 0
  return {
    llamadas,
    limite,
    sinLimite,
    pct: sinLimite ? 0 : Math.min(100, Math.round((llamadas / limite) * 100)),
    texto: sinLimite ? `${llamadas} / sin límite` : `${llamadas} / ${limite}`,
  }
})

async function loadIaConfig() {
  try {
    iaConfig.value = await api.get('/api/ia/config')
    const crudo = iaConfig.value.limite_configurado
    iaLimiteTexto.value = (crudo === null || crudo === undefined || crudo === '') ? '' : String(crudo)
  } catch {
    iaConfig.value = null
  }
}

function onIaProviderChange(valor) {
  iaConfig.value.provider = valor
  const p = iaConfig.value.proveedores.find(x => x.id === valor)
  if (p) {
    iaConfig.value.base_url = p.base_url
    iaConfig.value.modelo = p.modelo
  }
}

async function guardarIaConfig({ silencioso = false } = {}) {
  const cfg = iaConfig.value
  if (!cfg) return false
  saving.value = true
  try {
    const limite = iaLimiteTexto.value.trim()
    const cambios = {
      habilitada: cfg.habilitada,
      provider: cfg.provider,
      base_url: cfg.base_url,
      modelo: cfg.modelo,
      limite_mes: limite === '' ? null : Number(limite),
    }
    if (iaKeyNueva.value.trim()) cambios.api_key = iaKeyNueva.value.trim()
    iaConfig.value = { ...cfg, ...(await api.put('/api/ia/config', cambios)) }
    iaKeyNueva.value = ''
    if (!silencioso) toast.success('Configuración de IA guardada')
  } catch (e) {
    toast.error(e.message || 'No se pudo guardar la configuración de IA')
    saving.value = false
    return false
  }
  saving.value = false
  return true
}

async function borrarIaKey() {
  saving.value = true
  try {
    iaConfig.value = { ...iaConfig.value, ...(await api.put('/api/ia/config', { api_key: '' })) }
    toast.success('API key eliminada')
  } catch (e) {
    toast.error(e.message || 'No se pudo borrar la API key')
  }
  saving.value = false
}

async function probarIa() {
  if (!await guardarIaConfig({ silencioso: true })) return
  iaProbando.value = true
  try {
    const r = await api.post('/api/ia/probar')
    if (r.ok) toast.success(r.detalle)
    else toast.error(r.detalle)
    await loadIaConfig()
  } catch (e) {
    toast.error(e.status === 402
      ? (e.message || 'Tu plan no incluye IA. Actualizá la licencia para usarla.')
      : (e.message || 'No se pudo conectar con el proveedor'))
  }
  iaProbando.value = false
}

const MEDIOS_PAGO_POS = [
  { value: 'efectivo', label: 'Efectivo', icon: 'fa-money-bill-wave' },
  { value: 'transferencia', label: 'Transferencia', icon: 'fa-mobile-screen-button' },
  { value: 'mercadopago_qr', label: 'MercadoPago QR', icon: 'fa-brands fa-cc-mastercard' },
  { value: 'qr_interop', label: 'QR BCRA', icon: 'fa-wallet' },
  { value: 'mercadopago_pos', label: 'MercadoPago POS', icon: 'fa-solid fa-mobile-button' },
  { value: 'smartpoint', label: 'SmartPoint', icon: 'fa-solid fa-cash-register' },
  { value: 'cta_corriente', label: 'Cuenta Corriente', icon: 'fa-file-invoice-dollar' },
]

const posConfig = ref({
  showStatsPanel: false,
  productViewMode: 'grilla',
  enabledPaymentMethods: MEDIOS_PAGO_POS.map(m => m.value),
  calculadoraAlcance: 'pos-productos', // 'global' | 'pos-productos'
  calculadoraHistorial: 5 // 5 | 10
})

async function loadPosConfig() {
  try {
    const data = await api.get('/api/config/pos')
    if (data) {
      posConfig.value.showStatsPanel = data.showStatsPanel ?? false
      posConfig.value.productViewMode = data.productViewMode || 'grilla'
      if (Array.isArray(data.enabledPaymentMethods)) {
        posConfig.value.enabledPaymentMethods = data.enabledPaymentMethods
      }
      posConfig.value.calculadoraAlcance = data.calculadoraAlcance || 'pos-productos'
      posConfig.value.calculadoraHistorial = data.calculadoraHistorial ?? 5
    }
  } catch { }
}

async function savePosConfig() {
  saving.value = true
  try {
    await api.put('/api/config/pos', {
      showStatsPanel: posConfig.value.showStatsPanel,
      productViewMode: posConfig.value.productViewMode,
      enabledPaymentMethods: posConfig.value.enabledPaymentMethods,
      calculadoraAlcance: posConfig.value.calculadoraAlcance,
      calculadoraHistorial: posConfig.value.calculadoraHistorial
    })
    // Recargar para confirmar que se guardó en el servidor
    await loadPosConfig()
    toast.success('Configuración POS guardada')
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'No se pudo guardar la configuración')
  } finally {
    saving.value = false
  }
}

function togglePosPaymentMethod(method) {
  const idx = posConfig.value.enabledPaymentMethods.indexOf(method)
  if (idx >= 0) {
    posConfig.value.enabledPaymentMethods.splice(idx, 1)
  } else {
    posConfig.value.enabledPaymentMethods.push(method)
  }
}

// --- Personalización del menú lateral ---
const sidebarExpanded = ref(false)
const sidebarLoading = ref(false)
const sidebarSaving = ref(false)
const sidebarBlocks = ref([])

// Misma fuente que el sidebar: acá no se listan las pestañas ocultas del MVP.
const AVAILABLE_SIDEBAR_LINKS = Object.entries(LINK_META)
  .filter(([to]) => !esLinkOculto(to))
  .map(([to, meta]) => ({ to, label: meta.label }))

function defaultSidebarBlocks() {
  return prepararBloques(DEFAULT_BLOCKS)
}

async function loadSidebarConfig() {
  sidebarLoading.value = true
  try {
    const res = await api.get('/api/config/sidebar')
    const b = res?.blocks ?? res?.data?.blocks
    sidebarBlocks.value = prepararBloques(Array.isArray(b) && b.length ? b : DEFAULT_BLOCKS)
  } catch {
    sidebarBlocks.value = defaultSidebarBlocks()
  } finally {
    sidebarLoading.value = false
  }
}

function moveSidebarBlock(i, dir) {
  const j = i + dir
  if (j < 0 || j >= sidebarBlocks.value.length) return
  const arr = sidebarBlocks.value
  const tmp = arr[i]; arr[i] = arr[j]; arr[j] = tmp
}

function removeSidebarBlock(i) {
  sidebarBlocks.value.splice(i, 1)
}

function addSidebarSeparator() {
  sidebarBlocks.value.push({ type: 'separator' })
}

function addSidebarSubtitle() {
  sidebarBlocks.value.push({ type: 'subtitle', text: 'Sección' })
}

function addSidebarLink(to) {
  if (!to) return
  sidebarBlocks.value.push({ type: 'link', to })
}

async function saveSidebarConfig() {
  sidebarSaving.value = true
  try {
    await api.put('/api/config/sidebar', { blocks: sidebarBlocks.value })
    toast.success('Menú lateral guardado')
  } catch (e) {
    toast.error(e?.response?.data?.detail || e.message || 'No se pudo guardar el menú lateral')
  } finally {
    sidebarSaving.value = false
  }
}

function resetSidebarConfig() {
  sidebarBlocks.value = defaultSidebarBlocks()
}

// Cargar la config del sidebar al montar (para que el editor esté listo al expandir)
watch(sidebarExpanded, (v) => {
  if (v && !sidebarBlocks.value.length) loadSidebarConfig()
}, { immediate: false })

// Carga inicial diferida
onMounted(() => {
  // no cargar hasta que se expanda; pero precargar por si acaso
})

// --- Configuración de Caja ---
const cajaConfig = ref({
  caja_cierre_automatico: true,
  caja_cierre_automatico_hora: 6
})

async function loadCajaConfig() {
  try {
    const data = await api.get('/api/caja/config')
    if (data) {
      cajaConfig.value.caja_cierre_automatico = data.caja_cierre_automatico ?? true
      cajaConfig.value.caja_cierre_automatico_hora = data.caja_cierre_automatico_hora ?? 6
    }
  } catch { /* la card queda con el default */ }
}

async function saveCajaConfig() {
  saving.value = true
  try {
    await api.put('/api/caja/config', {
      caja_cierre_automatico: cajaConfig.value.caja_cierre_automatico,
      caja_cierre_automatico_hora: cajaConfig.value.caja_cierre_automatico_hora
    })
    toast.success('Configuración de caja guardada')
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'No se pudo guardar la configuración')
  } finally {
    saving.value = false
  }
}

// --- Servicio de recargas ---
const savingRecargas = ref(false)
const recargas = ref({ monto_base: 1000, adicional_pct: 10, medio_pago_carga: 'smartpoint', producto_id: null, genera_egreso: true })
const productosRecarga = ref([])

const MEDIOS_CARGA = [
  { value: 'smartpoint', label: 'Smart Point' },
  { value: 'mercadopago_qr', label: 'MercadoPago QR' },
  { value: 'mercadopago_pos', label: 'MercadoPago POS' },
  { value: 'qr_interop', label: 'QR BCRA (Interoperable)' },
  { value: 'debito', label: 'Débito' },
  { value: 'credito', label: 'Crédito' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'efectivo', label: 'Efectivo' },
]
const mediosCarga = computed(() => MEDIOS_CARGA)
const productosSinStock = computed(() => productosRecarga.value)
const recargaPrecioUnitario = computed(() => {
  const base = recargas.value.monto_base || 0
  const pct = recargas.value.adicional_pct || 0
  return Math.round(base * (1 + pct / 100) * 100) / 100
})

async function loadRecargas() {
  try {
    const [cfg, prods] = await Promise.all([
      api.get('/api/recargas/config'),
      api.get('/api/productos?page_size=500').catch(() => null),
    ])
    if (cfg) {
      recargas.value = {
        monto_base: cfg.monto_base ?? 1000,
        adicional_pct: cfg.adicional_pct ?? 10,
        medio_pago_carga: cfg.medio_pago_carga || 'smartpoint',
        producto_id: cfg.producto_id ?? null,
        genera_egreso: cfg.genera_egreso ?? true,
      }
    }
    const lista = prods?.data || prods || []
    if (Array.isArray(lista)) {
      productosRecarga.value = lista
        .filter(p => p.controla_stock === false)
        .map(p => ({ id: p.id, nombre: p.nombre, precio_venta: p.precio_venta }))
    }
  } catch { /* la card queda con los defaults */ }
}

async function saveRecargas() {
  savingRecargas.value = true
  try {
    const data = await api.put('/api/recargas/config', {
      monto_base: recargas.value.monto_base,
      adicional_pct: recargas.value.adicional_pct,
      medio_pago_carga: recargas.value.medio_pago_carga,
      producto_id: recargas.value.producto_id,
      genera_egreso: recargas.value.genera_egreso,
    })
    if (data) {
      recargas.value = { ...recargas.value, ...data }
    }
    toast.success('Configuración de recargas guardada')
  } catch (e) {
    toast.error(e?.response?.data?.detail || 'No se pudo guardar la configuración')
  } finally {
    savingRecargas.value = false
  }
}

const denominaciones = ref([])
const denominacionesEliminadas = ref([])
const guardandoDenoms = ref(false)
const cargandoDenoms = ref(false)

// Carritos del POS por defecto ("Mostrador", "Mesa 1", ...). Se guardan como
// JSON en la config pos_carritos_default y el POS los respeta por nombre.
const carritosDefault = ref([])
const nombreCarritoDefault = ref('')
const carritosDefaultExpanded = ref(false)

const TIPOS_DENOM = [
  { value: 'billete', label: 'Billete' },
  { value: 'moneda', label: 'Moneda' },
]

// MercadoPago store/POS creation
const creandoStore = ref(false)
const creandoCaja = ref(false)
const storeCreado = ref(false)
const cajaCreada = ref(false)
const mpStoreId = ref('')
const mpCajaId = ref('')
const qrFijoUrl = ref('')
const storeForm = ref({
  nombre: '',
  external_id: 'SUC001',
  street_number: '',
  street_name: '',
  city_name: 'San Salvador de Jujuy',
  state_name: 'Jujuy',
  latitude: -34.6037,
  longitude: -58.3816,
  reference: ''
})
const cajaForm = ref({
  nombre: '',
  external_id: 'CAJA001',
  external_store_id: ''
})

const config = ref({
    afip_mode: 'testing',
    facturacion_provider: 's360',
    afip_cuit: '',
    afip_pto_vta: '1',
    afip_cert: '',
    facturacion_s360_token: '',
    banco_nombre: '',
    banco_titular: '',
    banco_alias: '',
    pos_carritos_default: '',
    ticket_nombre: '',
    ticket_alias_1: '',
    ticket_alias_2: '',
    ticket_alias_3: '',
    ticket_titular_1: '',
    ticket_titular_2: '',
    ticket_titular_3: '',
    ticket_telefono_1: '',
    ticket_telefono_2: '',
    ticket_telefono_3: '',
    deposito_lat: '',
    deposito_lng: '',
    empresa_nombre: '',
  empresa_domicilio: '',
  empresa_condicion_iva: 'responsable_inscripto',
  empresa_ingresos_brutos: '',
  empresa_fecha_inicio: '',
  mercadopago_enabled: 'false',
  mercadopago_access_token: '',
  mercadopago_user_id: '',
  mercadopago_store_id: '',
  mercadopago_external_store_id: '',
  mercadopago_external_pos_id: '',
  mercadopago_pos_id_qr: '',
  mercadopago_pos_id_smart: '',
  mercadopago_mode: 'sandbox',
  mercadopago_qr_fijo_url: '',
  mercadopago_qr_fijo_modo: 'dinamico',
  mercadopago_webhook_secret: '',
  qr_interop_cuit: '',
  qr_interop_cuenta: '',
  qr_interop_nombre: '',
  qr_interop_ciudad: '',
  qr_interop_mcc: '9700',
  avisos_lectura: 'usuario',
  avisos_granularidad: 'tipo',
  stock_aviso_enabled: 'false',
  stock_aviso_hora: '09:00',
  telegram_bot_token: '',
  telegram_chat_id: '',
  telegram_bot_interactivo: 'false',
  telegram_alertas_proactivas: 'false',
  alerta_resumen_diario: 'true',
})

const facturaAuto = ref({
  efectivo: false,
  debito: false,
  credito: false,
  transferencia: false,
  cta_corriente: false,
  mercadopago_qr: true,
  mercadopago_pos: true,
})

async function loadConfig() {
  loading.value = true
  try {
    const data = await api.get('/api/config/ajustes')
    if (data) {
      for (const key of Object.keys(config.value)) {
        if (data[key]) config.value[key] = data[key].valor || ''
      }
      try {
        const lista = JSON.parse(config.value.pos_carritos_default || '[]')
        carritosDefault.value = (Array.isArray(lista) ? lista : []).map(n => String(n).trim()).filter(Boolean)
      } catch {
        carritosDefault.value = []
      }
      const medios = ['efectivo', 'debito', 'credito', 'transferencia', 'cta_corriente', 'mercadopago_qr', 'mercadopago_pos']
      for (const medio of medios) {
        const configKey = `factura_auto_${medio}`
        if (data[configKey]) {
          facturaAuto.value[medio] = data[configKey].valor === 'true'
        }
      }
    }
    await loadCertInfo()
  } catch {
    toast.warning('No se pudieron cargar ajustes')
  }
  loading.value = false
}

async function loadCertInfo() {
  try {
    const resp = await api.get('/api/facturacion/afip/certificado-info')
    certInfo.value = (resp && resp !== null) ? resp : null
  } catch {
    certInfo.value = null
  }
  try {
    const pemResp = await api.get('/api/facturacion/afip/certificado-pem')
    if (pemResp && pemResp.cert_pem) {
      certUpload.value = pemResp.cert_pem
      certContent.value = pemResp.cert_pem
    }
  } catch {
    // no saved cert
  }
  try {
    const csrResp = await api.get('/api/facturacion/afip/csr-guardado')
    if (csrResp && csrResp.csr_pem) {
      csrContent.value = csrResp.csr_pem
      csrGenerado.value = true
    }
  } catch {
    // no saved CSR
  }
}

const AFIP_BASIC_KEYS = ['afip_mode', 'facturacion_provider', 'afip_cuit', 'afip_pto_vta']
const BANCOS_KEYS = ['banco_nombre', 'banco_titular', 'banco_alias']
const TICKET_KEYS = [
  'ticket_nombre',
  'ticket_alias_1', 'ticket_alias_2', 'ticket_alias_3',
  'ticket_titular_1', 'ticket_titular_2', 'ticket_titular_3',
  'ticket_telefono_1', 'ticket_telefono_2', 'ticket_telefono_3',
]
const DEPOSITO_KEYS = ['deposito_lat', 'deposito_lng']
const EMISOR_KEYS = ['empresa_nombre', 'empresa_domicilio', 'empresa_condicion_iva', 'empresa_ingresos_brutos', 'empresa_fecha_inicio']
const AFIP_ALL_KEYS = [...AFIP_BASIC_KEYS, ...EMISOR_KEYS]

const descs = {
  afip_mode: 'Entorno AFIP: testing | production',
  facturacion_provider: 'Proveedor: s360 (recomendado) o afip (directo)',
  afip_cuit: 'CUIT del emisor (11 dígitos sin guiones)',
  afip_pto_vta: 'Número de punto de venta habilitado en AFIP',
  afip_cert: 'Certificado X.509 (.crt) en formato PEM',
  banco_nombre: 'Nombre del banco para transferencias',
  banco_titular: 'Nombre del titular de la cuenta',
  banco_alias: 'Alias de CBU/Alias para transferencias',
  avisos_lectura: 'Avisos: quién marca la lectura. usuario = cada uno tiene la suya; global = lo que lee uno vale para todos',
  avisos_granularidad: 'Avisos: cómo llega el stock bajo. tipo = un aviso por día; producto = un aviso por producto',
  stock_aviso_enabled: 'Enviar el aviso de stock bajo por Telegram todos los días a la hora configurada',
  stock_aviso_hora: 'Hora (Argentina) a la que se manda el aviso de stock bajo por Telegram',
  telegram_bot_token: 'Token del bot de Telegram (lo da @BotFather, va después de "bot")',
  telegram_chat_id: 'Chat ID o ID del canal donde se manda el aviso (lo da @userinfobot)',
  alerta_resumen_diario: 'Manda todos los días a la noche un "todo bien" con el estado de los respaldos. Es la prueba de que las alertas andan',
  ticket_nombre: 'Nombre comercial que sale arriba del ticket',
  ticket_alias_1: 'Alias para transferencias que sale en el ticket (opcional)',
  ticket_alias_2: 'Segundo alias para transferencias (opcional)',
  ticket_alias_3: 'Tercer alias para transferencias (opcional)',
  ticket_titular_1: 'Titular de la cuenta que sale en el ticket (opcional)',
  ticket_titular_2: 'Segundo titular (opcional)',
  ticket_titular_3: 'Tercer titular (opcional)',
  ticket_telefono_1: 'Teléfono de contacto que sale en el ticket (opcional)',
  ticket_telefono_2: 'Segundo teléfono (opcional)',
  ticket_telefono_3: 'Tercer teléfono (opcional)',
  deposito_lat: 'Latitud del depósito: punto de partida de las hojas de ruta',
  deposito_lng: 'Longitud del depósito: punto de partida de las hojas de ruta',
  empresa_nombre: 'Razón Social para facturas electrónicas',
  empresa_domicilio: 'Domicilio comercial para facturas',
  empresa_condicion_iva: 'Condición frente al IVA: responsable_inscripto, monotributista, exento',
  empresa_ingresos_brutos: 'Número de Ingresos Brutos (o "Exento")',
  empresa_fecha_inicio: 'Fecha de inicio de actividades (YYYY-MM-DD)',
  mercadopago_enabled: 'Habilitar cobros con QR de MercadoPago',
  mercadopago_access_token: 'Access Token de MercadoPago (del portal de desarrolladores)',
  mercadopago_pos_id_qr: 'ID del POS para QR (genera códigos QR dinámicos)',
  mercadopago_pos_id_smart: 'ID del Smart Point (dispositivo físico)',
  mercadopago_mode: 'Entorno: sandbox (pruebas) o prod (producción)',
  mercadopago_qr_fijo_url: 'URL o código base64 del QR fijo (imagen para imprimir)',
  mercadopago_qr_fijo_modo: 'Modo QR: dinamico (solo QR en pantalla) o hibrido (QR fijo + dinámico)',
  mercadopago_webhook_secret: 'Clave secreta para validar webhooks de MercadoPago',
  qr_interop_cuit: 'CUIT/CUIL del comercio (11 dígitos, obligatorio en el QR interoperable)',
  qr_interop_cuenta: 'CBU (22) o CVU (23), o alias de la cuenta donde llega el pago',
  qr_interop_nombre: 'Nombre corto del comercio que se muestra en el QR (máx. 25 caracteres)',
  qr_interop_ciudad: 'Ciudad del comercio (opcional, máx. 15 caracteres)',
  qr_interop_mcc: 'Código de categoría del comercio (MCC, 4 dígitos). "9700" es el valor estándar de los QRs de transferencia',
  factura_auto_efectivo: 'Emitir factura electrónica automáticamente al cobrar en efectivo',
  factura_auto_debito: 'Emitir factura electrónica automáticamente al cobrar con débito',
  factura_auto_credito: 'Emitir factura electrónica automáticamente al cobrar con crédito',
  factura_auto_transferencia: 'Emitir factura electrónica automáticamente al cobrar con transferencia',
  factura_auto_cta_corriente: 'Emitir factura electrónica automáticamente al cobrar a cuenta corriente',
  factura_auto_mercadopago_qr: 'Emitir factura electrónica automáticamente al cobrar con MercadoPago QR',
  factura_auto_mercadopago_pos: 'Emitir factura electrónica automáticamente al cobrar con MercadoPago POS',
}

const MP_KEYS = ['mercadopago_enabled', 'mercadopago_access_token', 'mercadopago_user_id', 'mercadopago_store_id', 'mercadopago_external_store_id', 'mercadopago_external_pos_id', 'mercadopago_pos_id_qr', 'mercadopago_pos_id_smart', 'mercadopago_mode', 'mercadopago_qr_fijo_url', 'mercadopago_qr_fijo_modo', 'mercadopago_webhook_secret']

const QR_INTEROP_KEYS = ['qr_interop_cuit', 'qr_interop_cuenta', 'qr_interop_nombre', 'qr_interop_ciudad', 'qr_interop_mcc']

const VENTAS_KEYS = ['factura_auto_efectivo', 'factura_auto_debito', 'factura_auto_credito', 'factura_auto_transferencia', 'factura_auto_cta_corriente', 'factura_auto_mercadopago_qr', 'factura_auto_mercadopago_pos']

async function saveConfig(keys = null) {
  saving.value = true
  try {
    if (keys && keys === VENTAS_KEYS) {
      for (const [key, value] of Object.entries(facturaAuto.value)) {
        const configKey = `factura_auto_${key}`
        await api.put('/api/config/ajustes', { clave: configKey, valor: String(value), descripcion: descs[configKey] || '' })
      }
    } else {
      const entries = keys
        ? Object.entries(config.value).filter(([k]) => keys.includes(k))
        : Object.entries(config.value)
      for (const [clave, valor] of entries) {
        await api.put('/api/config/ajustes', { clave, valor, descripcion: descs[clave] || '' })
      }
    }
    toast.success('Configuración guardada')
  } catch {
    toast.error('Error al guardar configuración')
  }
  saving.value = false
}

const enlaceDeposito = computed(() => {
  const lat = Number(String(config.value.deposito_lat || '').replace(',', '.'))
  const lng = Number(String(config.value.deposito_lng || '').replace(',', '.'))
  if (!String(config.value.deposito_lat || '').trim() || !String(config.value.deposito_lng || '').trim()) return ''
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) return ''
  return `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`
})

function usarMiUbicacionDeposito() {
  if (!navigator.geolocation) {
    toast.warning('Este dispositivo no permite compartir la ubicación')
    return
  }
  ubicandoDeposito.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      config.value.deposito_lat = pos.coords.latitude.toFixed(6)
      config.value.deposito_lng = pos.coords.longitude.toFixed(6)
      ubicandoDeposito.value = false
      toast.info('Ubicación tomada. Guardá los cambios para usarla en las hojas de ruta.')
    },
    () => {
      ubicandoDeposito.value = false
      toast.error('No se pudo obtener la ubicación')
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
  )
}

async function guardarDeposito() {
  const latTexto = String(config.value.deposito_lat || '').trim().replace(',', '.')
  const lngTexto = String(config.value.deposito_lng || '').trim().replace(',', '.')
  if (!latTexto && !lngTexto) {
    await saveConfig(DEPOSITO_KEYS)
    return
  }
  const lat = Number(latTexto)
  const lng = Number(lngTexto)
  if (!latTexto || !lngTexto || !Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
    toast.warning('Completá latitud y longitud válidas, o dejá las dos vacías para no usar depósito')
    return
  }
  config.value.deposito_lat = String(lat)
  config.value.deposito_lng = String(lng)
  await saveConfig(DEPOSITO_KEYS)
}

const probando = ref(false)

// Manda un mensaje de prueba al canal, sin esperar a la hora del aviso.
async function probarEnvio() {
  probando.value = true
  try {
    const resp = await api.post('/api/avisos/probar', {})
    if (resp?.ok === false) toast.error(resp?.message || resp?.data?.detalle || 'No se pudo enviar el mensaje')
    else toast.success('Mensaje de prueba enviado a Telegram')
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo enviar el mensaje')
  }
  probando.value = false
}

function agregarCarritoDefault() {
  const nombre = nombreCarritoDefault.value.trim().slice(0, 40)
  if (!nombre) return
  if (carritosDefault.value.includes(nombre)) {
    toast.warning(`"${nombre}" ya esta en la lista`)
    return
  }
  carritosDefault.value.push(nombre)
  nombreCarritoDefault.value = ''
}

function quitarCarritoDefault(nombre) {
  carritosDefault.value = carritosDefault.value.filter(n => n !== nombre)
}

async function saveCarritosDefault() {
  saving.value = true
  try {
    await api.put('/api/config/ajustes', {
      clave: 'pos_carritos_default',
      valor: JSON.stringify(carritosDefault.value),
      descripcion: 'Lista de carritos por defecto del POS (JSON)',
    })
    config.value.pos_carritos_default = JSON.stringify(carritosDefault.value)
    toast.success('Carritos por defecto guardados')
  } catch {
    toast.error('Error al guardar la configuración')
  }
  saving.value = false
}

async function loadDenominaciones() {
  cargandoDenoms.value = true
  try {
    const resp = await api.get('/api/denominaciones?incluir_inactivas=true')
    denominaciones.value = (resp || []).map(d => ({ ...d }))
    denominacionesEliminadas.value = []
  } catch {
    toast.warning('No se pudieron cargar las denominaciones')
  }
  cargandoDenoms.value = false
}

function agregarDenominacion() {
  const ultimo = denominaciones.value[denominaciones.value.length - 1]
  denominaciones.value.push({
    id: null,
    valor: null,
    tipo: ultimo ? ultimo.tipo : 'moneda',
    activo: true,
  })
}

function quitarDenominacion(d) {
  if (d.id) denominacionesEliminadas.value.push(d.id)
  denominaciones.value = denominaciones.value.filter(x => x !== d)
}

function cambiarTipoDenominacion(d, tipo) {
  d.tipo = tipo
}

function formatearDenominacion(valor) {
  const n = Number(valor)
  return n > 0 ? '$ ' + n.toLocaleString('es-AR') : '—'
}

async function guardarDenominaciones() {
  const lista = denominaciones.value
  if (lista.length === 0) {
    toast.warning('Debe haber al menos una denominación')
    return
  }
  if (lista.some(d => !(Number(d.valor) > 0))) {
    toast.warning('Todas las denominaciones necesitan un valor mayor a 0')
    return
  }
  const valores = lista.map(d => Number(d.valor))
  if (new Set(valores).size !== valores.length) {
    toast.warning('No puede haber dos denominaciones con el mismo valor')
    return
  }
  guardandoDenoms.value = true
  try {
    for (const id of denominacionesEliminadas.value) {
      await api.delete(`/api/denominaciones/${id}`)
    }
    for (const d of lista) {
      const body = { valor: Number(d.valor), tipo: d.tipo, activo: !!d.activo }
      if (d.id) await api.put(`/api/denominaciones/${d.id}`, body)
      else await api.post('/api/denominaciones', body)
    }
    toast.success('Denominaciones guardadas')
    await loadDenominaciones()
  } catch (e) {
    toast.error(e?.message || 'Error al guardar las denominaciones')
    await loadDenominaciones()
  }
  guardandoDenoms.value = false
}

async function restaurarDefaultsDenominaciones() {
  if (!await confirmar({
    titulo: '¿Restaurar la lista original de billetes y monedas?',
    texto: 'Se reemplaza la lista actual y no se puede deshacer.',
    aceptar: 'Restaurar lista',
    peligro: true,
  })) return
  guardandoDenoms.value = true
  try {
    await api.post('/api/denominaciones/restaurar-defaults')
    toast.success('Denominaciones restauradas')
    await loadDenominaciones()
  } catch {
    toast.error('Error al restaurar las denominaciones')
  }
  guardandoDenoms.value = false
}

async function crearSucursalMp() {
  if (!storeForm.value.nombre) {
    toast.warning('Ingresá un nombre para la sucursal')
    return
  }
  if (!storeForm.value.external_id) {
    toast.warning('Ingresá un ID externo para la sucursal')
    return
  }
  creandoStore.value = true
  try {
    const resp = await api.post('/api/pagos/mercadopago/crear-sucursal', storeForm.value)
    if (resp && resp.success) {
      mpStoreId.value = resp.store_id
      storeCreado.value = true
      cajaForm.value.external_store_id = storeForm.value.external_id
      config.value.mercadopago_store_id = String(resp.store_id)
      config.value.mercadopago_external_store_id = storeForm.value.external_id
      await saveConfig(['mercadopago_store_id', 'mercadopago_external_store_id'])
      toast.success(`Sucursal creada! ID: ${resp.store_id}`)
    }
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Error al crear sucursal')
  }
  creandoStore.value = false
}

async function crearCajaMp() {
  if (!mpStoreId.value) {
    toast.warning('Primero tenés que crear una sucursal')
    return
  }
  if (!cajaForm.value.nombre) {
    toast.warning('Ingresá un nombre para la caja')
    return
  }
  if (!cajaForm.value.external_id) {
    toast.warning('Ingresá un ID externo para la caja')
    return
  }
  creandoCaja.value = true
  try {
    const resp = await api.post('/api/pagos/mercadopago/crear-caja', {
      nombre: cajaForm.value.nombre,
      external_id: cajaForm.value.external_id,
      external_store_id: storeForm.value.external_id,
      fixed_amount: true,
      category: 621102
    })
    if (resp && resp.success) {
      mpCajaId.value = resp.pos_id
      qrFijoUrl.value = resp.qr_image_url || ''
      config.value.mercadopago_pos_id_qr = String(resp.pos_id)
      config.value.mercadopago_external_pos_id = cajaForm.value.external_id
      config.value.mercadopago_qr_fijo_url = resp.qr_image_url || ''
      cajaCreada.value = true
      await saveConfig(['mercadopago_pos_id_qr', 'mercadopago_external_pos_id', 'mercadopago_qr_fijo_url'])
      toast.success(`Caja creada! POS ID: ${resp.pos_id}`)
    }
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Error al crear caja')
  }
  creandoCaja.value = false
}

async function generarCsr() {
  if (!config.value.afip_cuit || config.value.afip_cuit.length !== 11) {
    toast.warning('Ingresá un CUIT de 11 dígitos primero')
    return
  }
  generando.value = true
  try {
    const resp = await api.post('/api/facturacion/afip/generar-csr', {
      cuit: config.value.afip_cuit,
      pto_vta: parseInt(config.value.afip_pto_vta) || 1,
      razon_social: '',
    })
    csrContent.value = resp.csr_pem
    csrGenerado.value = true
    claveGenerada.value = resp.clave_pem || ''
    if (claveGenerada.value) {
      descargarTexto(claveGenerada.value, `afip_key_${config.value.afip_cuit}.key`)
      toast.success('CSR generado. Se descargó la clave privada .key: guardala en lugar seguro.')
    } else {
      toast.success('CSR generado. Descargalo y subilo a ARCA.')
    }
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Error al generar CSR')
  }
  generando.value = false
}

function descargarTexto(contenido, nombre) {
  const blob = new Blob([contenido], { type: 'text/plain' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  a.click()
  URL.revokeObjectURL(url)
}

function descargarCsr() {
  descargarTexto(csrContent.value.replace(/\\n/g, '\n'), `afip_csr_${config.value.afip_cuit}.csr`)
}

function descargarKey() {
  if (!claveGenerada.value) {
    toast.warning('La clave privada no se guarda en el servidor. Generá un CSR nuevo para descargarla.')
    return
  }
  descargarTexto(claveGenerada.value, `afip_key_${config.value.afip_cuit}.key`)
  toast.success('Clave privada descargada')
}

async function subirCertificado() {
  if (!certUpload.value.trim()) {
    toast.warning('Pegá el contenido del certificado .crt')
    return
  }
  subiendo.value = true
  try {
    const resp = await api.post('/api/facturacion/afip/subir-certificado', {
      cert_pem: certUpload.value,
    })
    certInfo.value = resp
    certContent.value = certUpload.value
    certUpload.value = ''
    toast.success(resp.message || resp.mensaje || 'Certificado guardado')
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Error al subir certificado')
  }
  subiendo.value = false
}

function cargarCsrDesdeArchivo(event) {
  const file = event.target.files[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = async (e) => {
    const content = e.target.result
    csrContent.value = content.replace(/\n/g, '\\n')
    csrGenerado.value = true
    try {
      await api.post('/api/facturacion/afip/cargar-csr', { csr_pem: content })
    } catch {
      // guardar igual en memoria aunque falle el sync
    }
    toast.success('CSR cargado. Ahora subilo a ARCA para obtener el certificado.')
  }
  reader.readAsText(file)
}

function cargarCertDesdeArchivo(event) {
  const file = event.target.files[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = (e) => {
    certUpload.value = e.target.result
    toast.success('Certificado cargado. Click en Guardar para guardarlo.')
  }
  reader.readAsText(file)
}

function cargarPemDesdeArchivo(event) {
  const file = event.target.files[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = async (e) => {
    pemUpload.value = e.target.result
    try {
      await api.post('/api/facturacion/afip/subir-pem', { contenido: e.target.result })
      toast.success('Archivo .pem guardado')
      await loadCertInfo()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Error al guardar .pem')
    }
  }
  reader.readAsText(file)
}

function copiarCsr() {
  navigator.clipboard.writeText(csrContent.value.replace(/\\n/g, '\n'))
  toast.success('CSR copiado al portapapeles')
}

function displayCsr() {
  return csrContent.value.replace(/\\n/g, '\n')
}

// Colores por rubro (se ven en Productos y en Recategorizar)
const productosStore = useProductosStore()
const categoriasColores = ref([])
const coloresNuevos = reactive({})
const guardandoColor = ref(null)

async function cargarCategoriasColores() {
  try {
    const data = await api.get('/api/categorias?page_size=500')
    categoriasColores.value = Array.isArray(data) ? data : (data?.data || [])
  } catch {
    categoriasColores.value = []
  }
}

function elegirColor(cat, valor) {
  coloresNuevos[cat.id] = valor
}

async function guardarColor(cat) {
  guardandoColor.value = cat.id
  try {
    const resp = await api.put(`/api/categorias/${cat.id}`, { color: coloresNuevos[cat.id] })
    cat.color = resp?.data?.color ?? coloresNuevos[cat.id]
    delete coloresNuevos[cat.id]
    // Las otras pantallas leen el color del store: si ya está cargado hay que
    // actualizarlo ahí, si no se queda con el anterior hasta el próximo reload.
    const enStore = productosStore.categorias.find(c => c.id === cat.id)
    if (enStore) enStore.color = cat.color
    toast.success(`Color de ${cat.nombre} guardado`)
  } catch (e) {
    toast.error(e?.message || 'No se pudo guardar el color')
  } finally {
    guardandoColor.value = null
  }
}

onMounted(async () => {
  await loadConfig()
  await loadDenominaciones()
  await loadRecargas()
  await loadCajaConfig()
  await loadPosConfig()
  await loadIaConfig()
  await cargarCategoriasColores()
})
</script>

<template>
  <div class="space-y-5">
    <div>
      <p class="text-sm text-slate-500 dark:text-slate-400">Configuración del sistema y AFIP</p>
    </div>

    <!-- Personalización del menú lateral -->
    <BaseCard>
      <button class="w-full text-left" @click="sidebarExpanded = !sidebarExpanded; if (sidebarExpanded && !sidebarBlocks.length) loadSidebarConfig()">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-bars-staggered text-brand-600"></i>
            Personalización del menú lateral
          </h3>
          <div class="flex items-center gap-3">
            <span class="text-xs text-slate-500">{{ sidebarBlocks.length }} elementos</span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', sidebarExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="sidebarExpanded" class="mt-4 space-y-3">
        <p class="text-xs text-slate-500 dark:text-slate-400">
          Reordená los elementos del menú, agregá separadores y subtítulos. El cambio es general para todos los usuarios.
          Cuando el menú está minimizado, al pasar el cursor por encima se despliega para ver los títulos.
        </p>

        <div v-if="sidebarLoading" class="text-xs text-slate-400 py-4 text-center">
          <i class="fa-solid fa-circle-notch animate-spin mr-2"></i>Cargando…
        </div>

        <div v-else class="space-y-1">
          <div
            v-for="(block, idx) in sidebarBlocks"
            :key="idx"
            class="flex items-center gap-2 p-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
          >
            <div class="flex flex-col gap-0.5">
              <button type="button" class="text-slate-400 hover:text-slate-700 dark:hover:text-white text-[10px] leading-none" @click="moveSidebarBlock(idx, -1)" :disabled="idx === 0">
                <i class="fa-solid fa-chevron-up"></i>
              </button>
              <button type="button" class="text-slate-400 hover:text-slate-700 dark:hover:text-white text-[10px] leading-none" @click="moveSidebarBlock(idx, 1)" :disabled="idx === sidebarBlocks.length - 1">
                <i class="fa-solid fa-chevron-down"></i>
              </button>
            </div>

            <div class="flex-1 min-w-0">
              <template v-if="block.type === 'link'">
                <span class="text-sm text-slate-700 dark:text-slate-200">
                  <i class="fa-solid fa-link text-slate-400 mr-2 text-xs"></i>
                  {{ AVAILABLE_SIDEBAR_LINKS.find(l => l.to === block.to)?.label || block.to }}
                </span>
              </template>
              <template v-else-if="block.type === 'separator'">
                <span class="text-xs text-slate-400 italic">— separador —</span>
              </template>
              <template v-else-if="block.type === 'subtitle'">
                <input
                  v-model="block.text"
                  type="text"
                  class="w-full text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300 bg-transparent border-b border-slate-300 dark:border-slate-600 focus:outline-none focus:border-brand-500"
                  placeholder="Título de sección"
                />
              </template>
            </div>

            <button type="button" class="text-rose-400 hover:text-rose-600 text-xs px-2" @click="removeSidebarBlock(idx)" title="Quitar">
              <i class="fa-solid fa-xmark"></i>
            </button>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2 pt-2">
          <select
            class="text-xs rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 px-2 py-1.5"
            @change="addSidebarLink($event.target.value); $event.target.value = ''"
          >
            <option value="">+ Agregar link…</option>
            <option v-for="l in AVAILABLE_SIDEBAR_LINKS" :key="l.to" :value="l.to">{{ l.label }}</option>
          </select>
          <BaseButton size="sm" variant="secondary" @click="addSidebarSeparator">
            <i class="fa-solid fa-minus"></i> Separador
          </BaseButton>
          <BaseButton size="sm" variant="secondary" @click="addSidebarSubtitle">
            <i class="fa-solid fa-heading"></i> Subtítulo
          </BaseButton>
          <BaseButton size="sm" variant="ghost" @click="resetSidebarConfig">
            <i class="fa-solid fa-rotate-left"></i> Restaurar
          </BaseButton>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="sidebarSaving" @click="saveSidebarConfig">
            <i class="fa-solid fa-floppy-disk"></i> Guardar menú
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican al recargar la página</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" :aria-expanded="ticketExpanded" @click="ticketExpanded = !ticketExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-receipt text-brand-600"></i>
            Ticket
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', ticketExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="ticketExpanded" class="mt-4 space-y-4 max-w-lg">
        <BaseInput
          v-model="config.ticket_nombre"
          label="Nombre del negocio"
          placeholder="Ej: Distribuidora San Martín"
          hint="Sale arriba de cada ticket. Si lo dejás vacío se usa la razón social."
          :input-attrs="{ maxlength: 60 }"
        />
        <div class="space-y-3">
          <div>
            <p class="text-xs font-semibold text-slate-700 dark:text-slate-300">Detalles para transferencias y contacto</p>
            <p class="mt-0.5 text-[11px] text-slate-400">Todos opcionales. Salen al pie del ticket antes de la firma; podés cargar hasta 3 de cada uno.</p>
          </div>
          <div>
            <p class="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Alias</p>
            <div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <BaseInput v-model="config.ticket_alias_1" label="Alias 1" placeholder="Ej: mi.negocio" :input-attrs="{ maxlength: 60 }" />
              <BaseInput v-model="config.ticket_alias_2" label="Alias 2" placeholder="Opcional" :input-attrs="{ maxlength: 60 }" />
              <BaseInput v-model="config.ticket_alias_3" label="Alias 3" placeholder="Opcional" :input-attrs="{ maxlength: 60 }" />
            </div>
          </div>
          <div>
            <p class="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Titular</p>
            <div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <BaseInput v-model="config.ticket_titular_1" label="Titular 1" placeholder="Ej: Juan Pérez" :input-attrs="{ maxlength: 60 }" />
              <BaseInput v-model="config.ticket_titular_2" label="Titular 2" placeholder="Opcional" :input-attrs="{ maxlength: 60 }" />
              <BaseInput v-model="config.ticket_titular_3" label="Titular 3" placeholder="Opcional" :input-attrs="{ maxlength: 60 }" />
            </div>
          </div>
          <div>
            <p class="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Teléfono</p>
            <div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <BaseInput v-model="config.ticket_telefono_1" label="Teléfono 1" placeholder="Ej: 388 400-0000" :input-attrs="{ maxlength: 40 }" />
              <BaseInput v-model="config.ticket_telefono_2" label="Teléfono 2" placeholder="Opcional" :input-attrs="{ maxlength: 40 }" />
              <BaseInput v-model="config.ticket_telefono_3" label="Teléfono 3" placeholder="Opcional" :input-attrs="{ maxlength: 40 }" />
            </div>
          </div>
        </div>
        <BaseButton variant="primary" :loading="saving" @click="saveConfig(TICKET_KEYS)">
          <i class="fa-solid fa-floppy-disk"></i> Guardar
        </BaseButton>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" :aria-expanded="depositoExpanded" @click="depositoExpanded = !depositoExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-warehouse text-brand-600"></i>
            Depósito / punto de partida de reparto
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', depositoExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="depositoExpanded" class="mt-4 space-y-4 max-w-lg">
        <p class="text-xs text-slate-500 dark:text-slate-400">
          Las hojas de ruta nuevas arrancan desde estas coordenadas y terminan en el último cliente. Si las dejás vacías, el orden se calcula sin punto de partida.
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <BaseInput
            v-model="config.deposito_lat"
            label="Latitud"
            placeholder="-24.185000"
            :input-attrs="{ inputmode: 'decimal', autocomplete: 'off' }"
          />
          <BaseInput
            v-model="config.deposito_lng"
            label="Longitud"
            placeholder="-65.299000"
            :input-attrs="{ inputmode: 'decimal', autocomplete: 'off' }"
          />
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <BaseButton variant="secondary" :loading="ubicandoDeposito" @click="usarMiUbicacionDeposito">
            <i class="fa-solid fa-location-crosshairs"></i> Usar mi ubicación
          </BaseButton>
          <BaseButton variant="primary" :loading="saving" @click="guardarDeposito">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <a
            v-if="enlaceDeposito"
            :href="enlaceDeposito"
            target="_blank"
            rel="noopener"
            class="text-xs font-semibold text-brand-600 dark:text-brand-400 hover:underline px-2 py-2"
          >Ver en Google Maps</a>
        </div>
        <p v-if="enlaceDeposito" class="text-[11px] text-slate-400">Revisá en el mapa que el pin corresponda al depósito antes de guardar.</p>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="afipExpanded = !afipExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-regular fa-file-lines text-brand-600"></i>
            Factura Electrónica AFIP / ARCA
          </h3>
          <div class="flex items-center gap-3">
            <span v-if="certInfo" class="text-xs text-green-600 dark:text-green-400">
              <i class="fa-solid fa-check-circle mr-1"></i>{{ certInfo.subject }} — {{ certInfo.valido_hasta }}
            </span>
            <span v-else class="text-xs text-amber-500">
              <i class="fa-solid fa-circle-xmark mr-1"></i>No configurado
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', afipExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="afipExpanded" class="mt-4 space-y-4">
        <div class="space-y-4 max-w-lg">
          <BaseSelect
            v-model="config.afip_mode"
            label="Entorno"
            :options="[
              { value: 'testing', label: 'Testing (Homologación)' },
              { value: 'production', label: 'Producción' }
            ]"
            option-value="value"
            option-label="label"
          />

          <BaseSelect
            v-model="config.facturacion_provider"
            label="Proveedor"
            :options="[
              { value: 's360', label: 'Sistemas360 (recomendado - sin certs)' },
              { value: 'afip', label: 'AFIP directo (requiere cert de producción)' }
            ]"
            option-value="value"
            option-label="label"
          />

          <BaseInput v-model="config.afip_cuit" label="CUIT" placeholder="20123456789" maxlength="11" hint="11 dígitos sin guiones" />

          <BaseInput v-model="config.afip_pto_vta" label="Punto de Venta" placeholder="1" maxlength="4" hint="Número habilitado en AFIP" />

          <div class="flex items-center gap-3 pt-2">
            <BaseButton variant="primary" :loading="saving" @click="saveConfig(AFIP_BASIC_KEYS)">
              <i class="fa-solid fa-floppy-disk"></i> Guardar
            </BaseButton>
            <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
          </div>
        </div>

        <hr class="border-slate-200 dark:border-slate-700" />

        <div v-if="!csrGenerado">
          <p class="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">Clave RSA y CSR</p>
          <div class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3 mb-3">
            <p class="text-xs text-amber-700 dark:text-amber-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              <strong>Importante:</strong> Al generar se descargan el CSR y la clave privada (.key). Guardala en lugar seguro: el servidor no la conserva. Si la perdés, revocá el certificado en AFIP y generá uno nuevo.
            </p>
          </div>
          <div class="flex gap-3 flex-wrap">
            <BaseButton variant="secondary" :loading="generando" @click="generarCsr">
              <i class="fa-solid fa-wand-magic-sparkles"></i> Generar CSR
            </BaseButton>
            <label class="cursor-pointer inline-flex items-center gap-2 px-4 py-2 border border-slate-300 dark:border-slate-600 rounded text-sm text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800">
              <i class="fa-solid fa-upload"></i> Cargar CSR existente
              <input type="file" accept=".csr,.pem,.txt" class="hidden" @change="cargarCsrDesdeArchivo" />
            </label>
          </div>
        </div>

        <div v-if="csrGenerado">
          <div v-if="claveGenerada" class="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded p-3 mb-3 space-y-2">
            <p class="text-xs text-red-700 dark:text-red-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              <strong>Antes de continuar, guardá la clave privada (.key)</strong> — sin ella no vas a poder facturar. El servidor no la conserva.
            </p>
            <BaseButton variant="danger" @click="descargarKey">
              <i class="fa-solid fa-key"></i> Descargar .key
            </BaseButton>
          </div>
          <div v-else class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3 mb-3">
            <p class="text-xs text-amber-700 dark:text-amber-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              <strong>La clave privada no está en el servidor:</strong> se descargó al generar el CSR y no se guarda acá. Si no la tenés, generá un CSR nuevo y descargala de nuevo.
            </p>
          </div>

          <div class="flex items-start justify-between mb-2">
            <p class="text-xs font-semibold text-slate-700 dark:text-slate-300">CSR</p>
            <button class="text-[10px] text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 underline" @click="csrGenerado = false; claveGenerada = ''">
              Generar nuevo
            </button>
          </div>
          <p class="text-[11px] text-slate-500 dark:text-slate-400 mb-2">
            Subí este CSR a ARCA. Cuando te devuelvan el certificado .crt, cargalo abajo.
          </p>
          <div class="bg-slate-100 dark:bg-slate-800 rounded p-3 mb-3">
            <pre class="text-[10px] text-slate-600 dark:text-slate-300 whitespace-pre-wrap break-all font-mono">{{ displayCsr() }}</pre>
          </div>
          <div class="flex gap-2 mb-4">
            <BaseButton variant="secondary" @click="copiarCsr">
              <i class="fa-regular fa-copy"></i> Copiar
            </BaseButton>
            <BaseButton variant="secondary" @click="descargarCsr">
              <i class="fa-solid fa-download"></i> Descargar .csr
            </BaseButton>
          </div>

          <hr class="border-slate-200 dark:border-slate-700 mb-4" />

          <p class="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">Certificado de ARCA</p>
          <div class="flex items-center gap-3 mb-3">
            <label class="cursor-pointer inline-flex items-center gap-2 px-3 py-1.5 border border-slate-300 dark:border-slate-600 rounded text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800">
              <i class="fa-solid fa-upload"></i> Cargar .crt
              <input type="file" accept=".crt,.pem,.txt" class="hidden" @change="cargarCertDesdeArchivo" />
            </label>
            <label class="cursor-pointer inline-flex items-center gap-2 px-3 py-1.5 border border-slate-300 dark:border-slate-600 rounded text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800">
              <i class="fa-solid fa-file-code"></i> Cargar .pem
              <input type="file" accept=".pem,.txt" class="hidden" @change="cargarPemDesdeArchivo" />
            </label>
            <label class="cursor-pointer inline-flex items-center gap-2 px-3 py-1.5 border border-slate-300 dark:border-slate-600 rounded text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800">
              <i class="fa-solid fa-file-lines"></i> Cargar .csr
              <input type="file" accept=".csr,.pem,.txt" class="hidden" @change="cargarCsrDesdeArchivo" />
            </label>
          </div>
          <textarea
            v-model="certUpload"
            class="w-full border border-slate-300 dark:border-slate-600 rounded px-3 py-2 text-xs font-mono bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-brand-500"
            rows="5"
            placeholder="-----BEGIN CERTIFICATE-----&#10;...&#10;-----END CERTIFICATE-----"
          />
          <div class="mt-3">
            <BaseButton variant="primary" :loading="subiendo" @click="subirCertificado">
              <i class="fa-solid fa-floppy-disk"></i> Guardar Certificado
            </BaseButton>
          </div>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="facturacionExpanded = !facturacionExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-file-invoice text-brand-600"></i>
            Datos de Facturación
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', facturacionExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="facturacionExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3 mb-4">
          <p class="text-xs text-amber-700 dark:text-amber-300">
            <i class="fa-solid fa-triangle-exclamation mr-1"></i>
            <strong>Temporal:</strong> Estos datos se completarán automáticamente desde ARCA en el futuro.
          </p>
        </div>

        <BaseInput v-model="config.empresa_nombre" label="Razón Social" placeholder="Nombre de la empresa" />

        <BaseInput v-model="config.empresa_domicilio" label="Domicilio Comercial" placeholder="Dirección fiscal completa" />

        <BaseSelect
          v-model="config.empresa_condicion_iva"
          label="Condición frente al IVA"
          :options="[
            { value: 'responsable_inscripto', label: 'Responsable Inscripto' },
            { value: 'monotributista', label: 'Monotributista' },
            { value: 'exento', label: 'Exento' }
          ]"
          option-value="value"
          option-label="label"
        />

        <BaseInput v-model="config.empresa_ingresos_brutos" label="Ingresos Brutos" placeholder="1234567 o 'Exento'" />

        <BaseInput v-model="config.empresa_fecha_inicio" label="Fecha de Inicio de Actividades" type="date" />

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveConfig(EMISOR_KEYS)">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="showGuide = !showGuide">
        <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <i class="fa-solid fa-circle-info text-sky-600"></i>
          Guía paso a paso para obtener certificado AFIP / ARCA
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', showGuide ? 'rotate-180' : '']"></i>
        </h3>
      </button>

      <div v-if="showGuide" class="mt-4 text-xs text-slate-600 dark:text-slate-400 space-y-4">
        <div>
          <p class="font-semibold text-slate-700 dark:text-slate-300 mb-1">Paso 1: Generar CSR</p>
          <p>Expandí la sección <strong>"Factura Electrónica AFIP / ARCA"</strong> arriba, completá CUIT y Pto. Venta, guardá, y click en <strong>"Generar CSR"</strong>. Se descargan el CSR y la clave privada (.key): guardá el .key en tu computadora, el servidor no la conserva.</p>
        </div>
        <div>
          <p class="font-semibold text-slate-700 dark:text-slate-300 mb-1">Paso 2: Subir CSR a ARCA</p>
          <ul class="list-disc list-inside space-y-0.5">
            <li>Ingresá a <a href="https://auth.afip.gob.ar/contribuyente_/login.xhtml" target="_blank" class="text-brand-600 underline">auth.afip.gob.ar</a></li>
            <li>Ir a <strong>Administración de Certificados</strong> (WSASS)</li>
            <li>Crear un nuevo certificado</li>
            <li>Pegar el contenido del archivo <code class="bg-slate-200 dark:bg-slate-700 px-1 rounded">.csr</code> descargado</li>
            <li>Seleccionar servicio: <strong>WSFEV1</strong></li>
            <li>Confirmar y descargar el <code>.crt</code></li>
          </ul>
        </div>
        <div>
          <p class="font-semibold text-slate-700 dark:text-slate-300 mb-1">Paso 3: Volver al sistema</p>
          <p>En la misma sección expandida, cargá o pegá el <code>.crt</code> y guardá. La clave privada no se sube al sistema: si facturás directo con AFIP, el equipo técnico debe dejar tu <code>.key</code> en el servidor (variable <code>AFIP_KEY</code>); con Sistemas360 no hace falta.</p>
        </div>
        <div class="border-t border-slate-200 dark:border-slate-700 pt-2">
          <p class="text-[10px] text-slate-400"><i class="fa-solid fa-triangle-exclamation text-amber-500 mr-1"></i> Guardá la clave privada en un lugar seguro. Sin ella no se puede usar el certificado.</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="bancariosExpanded = !bancariosExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-building-columns text-brand-600"></i>
            Datos Bancarios para Transferencias
          </h3>
          <div class="flex items-center gap-3">
            <span v-if="config.banco_nombre" class="text-xs text-green-600 dark:text-green-400">
              <i class="fa-solid fa-check-circle mr-1"></i>{{ config.banco_nombre }}
            </span>
            <span v-else class="text-xs text-amber-500">
              <i class="fa-solid fa-circle-xmark mr-1"></i>No configurado
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', bancariosExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="bancariosExpanded" class="mt-4 space-y-4 max-w-lg">
        <BaseInput v-model="config.banco_nombre" label="Banco" placeholder="Banco Francés, Galicia, etc." />

        <BaseInput v-model="config.banco_titular" label="Titular" placeholder="Nombre completo del titular" />

        <BaseInput v-model="config.banco_alias" label="Alias" placeholder="alias.cbutransferencia" />

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveConfig(BANCOS_KEYS)">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading && POS_HABILITADO">
      <button class="w-full text-left" @click="carritosDefaultExpanded = !carritosDefaultExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-cash-register text-emerald-600"></i>
            Carritos del POS
          </h3>
          <div class="flex items-center gap-3">
            <span v-if="carritosDefault.length" class="text-xs text-slate-500 dark:text-slate-400">{{ carritosDefault.length }} carrito(s)</span>
            <span v-else class="text-xs text-amber-500">
              <i class="fa-solid fa-circle-xmark mr-1"></i>No configurado
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', carritosDefaultExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="carritosDefaultExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded p-3 mb-1">
          <p class="text-xs text-emerald-700 dark:text-emerald-300">
            <i class="fa-solid fa-circle-info mr-1"></i>
            Estos carritos quedan <strong>siempre abiertos</strong> en el POS: si alguien los borra o renombra, se vuelven a crear al recargar. Ejemplos: Mostrador, Mesa 1, Mesa 2...
          </p>
        </div>

        <div class="space-y-1.5">
          <div
            v-for="nombre in carritosDefault"
            :key="nombre"
            class="flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/50 text-sm text-slate-700 dark:text-slate-200"
          >
            <i class="fa-solid fa-receipt text-emerald-500 text-xs"></i>
            <span class="flex-1 truncate">{{ nombre }}</span>
            <button
              type="button"
              class="shrink-0 w-6 h-6 rounded flex items-center justify-center text-slate-300 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 transition"
              title="Quitar de la lista"
              @click="quitarCarritoDefault(nombre)"
            >
              <i class="fa-solid fa-xmark text-[10px]"></i>
            </button>
          </div>
          <p v-if="!carritosDefault.length" class="text-xs text-slate-400 italic">Sin carritos por defecto. Agregá los que quieras siempre abiertos.</p>
        </div>

        <div class="flex gap-2">
          <input
            v-model="nombreCarritoDefault"
            type="text"
            maxlength="40"
            placeholder="Mostrador, Mesa 1..."
            class="flex-1 min-w-0 text-sm rounded-lg border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand-500/40"
            @keyup.enter="agregarCarritoDefault"
          />
          <BaseButton variant="secondary" :disabled="!nombreCarritoDefault.trim()" @click="agregarCarritoDefault">
            <i class="fa-solid fa-plus"></i> Agregar
          </BaseButton>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveCarritosDefault">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Se aplican al recargar el POS</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="mercadopagoExpanded = !mercadopagoExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-brands fa-cc-mastercard text-brand-600"></i>
            MercadoPago (QR y Smart Point)
          </h3>
          <div class="flex items-center gap-3">
            <span v-if="config.mercadopago_enabled === 'true' && config.mercadopago_access_token" class="text-xs text-green-600 dark:text-green-400">
              <i class="fa-solid fa-check-circle mr-1"></i>Configurado
            </span>
            <span v-else class="text-xs text-amber-500">
              <i class="fa-solid fa-circle-xmark mr-1"></i>No configurado
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', mercadopagoExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="mercadopagoExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded p-3 mb-4">
          <p class="text-xs text-blue-700 dark:text-blue-300">
            <i class="fa-solid fa-circle-info mr-1"></i>
            Configurá tu Access Token y luego usá los botones de abajo para crear automáticamente la sucursal, caja y QR fijo de MercadoPago.
          </p>
        </div>

        <BaseSelect
          v-model="config.mercadopago_enabled"
          label="Habilitar MercadoPago"
          :options="[
            { value: 'false', label: 'Deshabilitado' },
            { value: 'true', label: 'Habilitado' }
          ]"
          option-value="value"
          option-label="label"
        />

        <BaseSelect
          v-model="config.mercadopago_mode"
          label="Entorno"
          :options="[
            { value: 'sandbox', label: 'Sandbox (Pruebas)' },
            { value: 'prod', label: 'Producción' }
          ]"
          option-value="value"
          option-label="label"
        />

        <BaseInput v-model="config.mercadopago_access_token" label="Access Token" type="password" placeholder="APP_USR-..." hint="Lo encontrás en: MercadoPago Dev → Tus integraciones → Credenciales" />

        <hr class="border-slate-200 dark:border-slate-700" />

        <div class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded p-3">
          <p class="text-xs text-emerald-700 dark:text-emerald-300">
            <i class="fa-solid fa-wand-magic-sparkles mr-1"></i>
            <strong>Crear sucursal y caja automáticamente</strong> — Completá los datos abajo y hacemos todo desde acá.
          </p>
        </div>

        <details class="border border-slate-200 dark:border-slate-700 rounded-lg">
          <summary class="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800">
            <i class="fa-solid fa-store mr-2"></i>Crear Sucursal
          </summary>
          <div class="p-4 space-y-3 border-t border-slate-200 dark:border-slate-700">
            <BaseInput v-model="storeForm.nombre" label="Nombre de la sucursal" placeholder="Ej: Mi Tienda Central" />
            <BaseInput v-model="storeForm.external_id" label="ID Externo" placeholder="Ej: SUC001" hint="Identificador único para tu sistema" />
            <BaseInput v-model="storeForm.street_name" label="Calle" placeholder="Nombre de la calle" />
            <div class="grid grid-cols-2 gap-3">
              <BaseInput v-model="storeForm.street_number" label="Número" placeholder="123" />
              <BaseInput v-model="storeForm.city_name" label="Ciudad" placeholder="Ciudad" />
            </div>
            <div class="grid grid-cols-2 gap-3">
              <BaseSelect
                v-model="storeForm.state_name"
                label="Provincia"
                :options="[
                  { value: 'Buenos Aires', label: 'Buenos Aires' },
                  { value: 'Capital Federal', label: 'Capital Federal' },
                  { value: 'Catamarca', label: 'Catamarca' },
                  { value: 'Chaco', label: 'Chaco' },
                  { value: 'Chubut', label: 'Chubut' },
                  { value: 'Corrientes', label: 'Corrientes' },
                  { value: 'Córdoba', label: 'Córdoba' },
                  { value: 'Entre Ríos', label: 'Entre Ríos' },
                  { value: 'Formosa', label: 'Formosa' },
                  { value: 'Jujuy', label: 'Jujuy' },
                  { value: 'La Pampa', label: 'La Pampa' },
                  { value: 'La Rioja', label: 'La Rioja' },
                  { value: 'Mendoza', label: 'Mendoza' },
                  { value: 'Misiones', label: 'Misiones' },
                  { value: 'Neuquén', label: 'Neuquén' },
                  { value: 'Río Negro', label: 'Río Negro' },
                  { value: 'Salta', label: 'Salta' },
                  { value: 'San Juan', label: 'San Juan' },
                  { value: 'San Luis', label: 'San Luis' },
                  { value: 'Santa Cruz', label: 'Santa Cruz' },
                  { value: 'Santa Fe', label: 'Santa Fe' },
                  { value: 'Santiago del Estero', label: 'Santiago del Estero' },
                  { value: 'Tierra del Fuego', label: 'Tierra del Fuego' },
                  { value: 'Tucumán', label: 'Tucumán' }
                ]"
                option-value="value"
                option-label="label"
              />
              <BaseInput v-model="storeForm.reference" label="Referencia" placeholder="Cerca de..." />
            </div>
            <BaseButton variant="primary" :loading="creandoStore" :disabled="storeCreado" @click="crearSucursalMp">
              <i class="fa-solid fa-plus mr-1"></i> {{ storeCreado ? 'Sucursal Creada' : 'Crear Sucursal' }}
            </BaseButton>
            <div v-if="storeCreado" class="text-xs text-emerald-600 dark:text-emerald-400">
              <i class="fa-solid fa-check-circle mr-1"></i>Sucursal ID: {{ mpStoreId }}
            </div>
          </div>
        </details>

        <details class="border border-slate-200 dark:border-slate-700 rounded-lg" :class="{ 'opacity-50': !storeCreado }">
          <summary class="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800" :class="{ 'pointer-events-none': !storeCreado }">
            <i class="fa-solid fa-desktop mr-2"></i>Crear Caja (POS)
          </summary>
          <div class="p-4 space-y-3 border-t border-slate-200 dark:border-slate-700">
            <BaseInput v-model="cajaForm.nombre" label="Nombre de la caja" placeholder="Ej: Caja Principal" />
            <BaseInput v-model="cajaForm.external_id" label="ID Externo" placeholder="Ej: CAJA001" hint="Identificador único para tu sistema" />
            <div class="bg-slate-100 dark:bg-slate-800 rounded p-2 text-xs text-slate-600 dark:text-slate-400">
              <i class="fa-solid fa-info-circle mr-1"></i>
              La caja se asociará a la sucursal: <strong>{{ storeForm.nombre || 'Sin nombre' }}</strong> (ID: {{ mpStoreId || 'Sin crear' }})
            </div>
            <BaseButton variant="primary" :loading="creandoCaja" :disabled="cajaCreada || !storeCreado" @click="crearCajaMp">
              <i class="fa-solid fa-plus mr-1"></i> {{ cajaCreada ? 'Caja Creada' : 'Crear Caja' }}
            </BaseButton>
            <div v-if="cajaCreada" class="space-y-2">
              <div class="text-xs text-emerald-600 dark:text-emerald-400">
                <i class="fa-solid fa-check-circle mr-1"></i>Caja POS ID: {{ mpCajaId }}
              </div>
              <div v-if="qrFijoUrl" class="bg-white dark:bg-slate-900 rounded p-2 inline-block">
                <p class="text-[10px] text-slate-500 mb-1">QR Fijo:</p>
                <img :src="qrFijoUrl" alt="QR Fijo" class="w-24 h-24" />
              </div>
            </div>
          </div>
        </details>

        <hr class="border-slate-200 dark:border-slate-700" />

        <div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded p-3 mb-3">
          <p class="text-xs text-blue-700 dark:text-blue-300">
            <i class="fa-solid fa-info-circle mr-1"></i>
            <strong>Creado desde MercadoPago:</strong> Completá estos datos si ya tenés la caja creada en el portal de MercadoPago.
          </p>
        </div>

        <BaseInput v-model="config.mercadopago_user_id" label="User ID" placeholder="Ej: 3517052704" hint="Tu ID de usuario en MercadoPago (9 dígitos)" />

        <BaseInput v-model="config.mercadopago_external_pos_id" label="External POS ID" placeholder="Ej: CAJA001" hint="El external_id que asignaste a la caja en MercadoPago" />

        <BaseInput v-model="config.mercadopago_pos_id_qr" label="POS ID (QR)" placeholder="Completá manualmente o crealo desde aquí" hint="ID numérico del POS para QR en MercadoPago" />

        <BaseSelect
          v-model="config.mercadopago_qr_fijo_modo"
          label="Modo QR"
          :options="[
            { value: 'dinamico', label: 'Dinámico (QR en pantalla)' },
            { value: 'hibrido', label: 'Híbrido (QR fijo + dinámico)' }
          ]"
          option-value="value"
          option-label="label"
        />

        <div v-if="config.mercadopago_qr_fijo_modo === 'hibrido'" class="space-y-3">
          <div class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3">
            <p class="text-xs text-amber-700 dark:text-amber-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              <strong>Modo Híbrido:</strong> El QR fijo se obtiene al crear la caja (arriba). Imprimilo y pegalo en el mostrador. El QR dinámico se muestra en pantalla al cobrar.
            </p>
          </div>
          <div v-if="qrFijoUrl" class="bg-white dark:bg-slate-900 rounded p-3 inline-block">
            <p class="text-[10px] text-slate-500 mb-2">QR Fijo (descargado de MercadoPago):</p>
            <img :src="qrFijoUrl" alt="QR Fijo" class="w-32 h-32" />
          </div>
          <BaseInput v-model="config.mercadopago_qr_fijo_url" label="QR Fijo (URL)" type="textarea" placeholder="Se completa automáticamente o pegá otra URL" hint="URL de la imagen del QR fijo" />
        </div>

        <BaseInput v-model="config.mercadopago_pos_id_smart" label="POS ID (Smart Point)" placeholder="Para cobrar con dispositivo físico" hint="ID del Smart Point en MercadoPago" />

        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-3">
          <p class="text-xs font-semibold text-slate-600 dark:text-slate-300 mb-2">
            <i class="fa-solid fa-shield-halved mr-1"></i>Seguridad Webhook
          </p>
          <div class="flex items-center gap-2">
            <BaseInput
              v-model="config.mercadopago_webhook_secret"
              label="Webhook Secret"
              type="password"
              placeholder="Clave secreta de MP para validar webhooks"
              hint="Opcional. Encontrás esta clave en el portal de MP Developer > Webhooks"
              class="flex-1"
            />
            <button
              v-if="config.mercadopago_webhook_secret"
              type="button"
              class="mt-6 px-3 py-2 text-red-500 hover:text-red-700 dark:hover:text-red-400 transition-colors"
              title="Borrar clave"
              @click="config.mercadopago_webhook_secret = ''"
            >
              <i class="fa-solid fa-trash-can"></i>
            </button>
          </div>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveConfig(MP_KEYS)">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="qrInteropExpanded = !qrInteropExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-qrcode text-brand-600"></i>
            QR Interoperable (todas las billeteras)
          </h3>
          <div class="flex items-center gap-3">
            <span v-if="config.qr_interop_cuit && config.qr_interop_cuenta" class="text-xs text-green-600 dark:text-green-400">
              <i class="fa-solid fa-check-circle mr-1"></i>Configurado
            </span>
            <span v-else class="text-xs text-amber-500">
              <i class="fa-solid fa-circle-xmark mr-1"></i>No configurado
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', qrInteropExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="qrInteropExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded p-3">
          <p class="text-xs text-blue-700 dark:text-blue-300">
            <i class="fa-solid fa-circle-info mr-1"></i>
            Este QR sigue el estándar EMVCo QRCPS v1.0 (BCRA Com. "A" 6425).
            Cualquier billetera interoperable (Brubank, Personal Pay, MODO, MercadoPago, etc.)
            puede pagarlo: el importe llega por transferencia inmediata a la CBU/CVU que cargués.
            La venta se cierra cuando confirmás manualmente el pago.
          </p>
        </div>

        <BaseInput v-model="config.qr_interop_cuit" label="CUIT/CUIL del comercio *" placeholder="Ej: 20111222333" hint="Debe tener 11 dígitos" />

        <BaseInput v-model="config.qr_interop_cuenta" label="CBU, CVU o alias *" placeholder="Ej: 0000073100000000001234 o maxi@casillas" hint="Cuenta a la que llega el pago. No importa el banco: si la billetera del cliente no es interoperable, no podrá pagarlo." />

        <BaseInput v-model="config.qr_interop_nombre" label="Nombre del comercio *" placeholder="Ej: MI NEGOCIO" hint="Se muestra en el QR. Sin acentos, máx. 25 caracteres" />

        <BaseInput v-model="config.qr_interop_ciudad" label="Ciudad (opcional)" placeholder="Ej: MAR DEL PLATA" hint="Máx. 15 caracteres" />

        <BaseInput v-model="config.qr_interop_mcc" label="MCC (código de categoría) (opcional)" placeholder="Ej: 9700" hint="4 dígitos. Default 9700: comercio sin categoría específica" />

        <div class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded p-3">
          <p class="text-xs text-amber-700 dark:text-amber-300">
            <i class="fa-solid fa-triangle-exclamation mr-1"></i>
            Probá el primer pago con un monto bajo. El QR cobra a través de transferencia
            (sin señalar automáticamente la venta en el sistema: confirmás a mano al ver el ingreso).
          </p>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveConfig(QR_INTEROP_KEYS)">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading && MOSTRAR_LABORATORIO_QR">
      <button class="w-full text-left" @click="qrLaboratorioExpanded = !qrLaboratorioExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-flask text-violet-600"></i>
            Laboratorio de QR
          </h3>
          <div class="flex items-center gap-3">
            <span class="text-xs text-slate-400">Probar billeteras sin deployar</span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', qrLaboratorioExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="qrLaboratorioExpanded" class="mt-4">
        <LaboratorioQr
          :cuit="config.qr_interop_cuit"
          :cuenta="config.qr_interop_cuenta"
          :nombre="config.qr_interop_nombre"
          :ciudad="config.qr_interop_ciudad"
          :mcc="config.qr_interop_mcc"
        />
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="ventasExpanded = !ventasExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-receipt text-brand-600"></i>
            Factura Electrónica Automática por Medio de Pago
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', ventasExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="ventasExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4">
          <p class="text-xs text-slate-600 dark:text-slate-400 mb-4">
            Activá o desactivá la emisión automática de facturas electrónicas para cada medio de pago.
            Cuando está <strong>OFF</strong>, la factura se emite manualmente desde el ticket.
          </p>

          <div class="space-y-4">
            <BaseToggle
              v-model="facturaAuto.efectivo"
              label="Efectivo"
              description="Factura automática al cobrar en efectivo"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.debito"
              label="Débito"
              description="Factura automática al cobrar con tarjeta de débito"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.credito"
              label="Crédito"
              description="Factura automática al cobrar con tarjeta de crédito"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.transferencia"
              label="Transferencia"
              description="Factura automática al cobrar por transferencia bancaria"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.cta_corriente"
              label="Cuenta Corriente"
              description="Factura automática al cobrar a cuenta corriente"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.mercadopago_qr"
              label="MercadoPago QR"
              description="Factura automática al cobrar con QR de MercadoPago"
              size="sm"
            />
            <BaseToggle
              v-model="facturaAuto.mercadopago_pos"
              label="MercadoPago POS"
              description="Factura automática al cobrar con Smart Point de MercadoPago"
              size="sm"
            />
          </div>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveConfig(VENTAS_KEYS)">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button 
        type="button" 
        class="w-full text-left" 
        @click.prevent.stop="recargasExpanded = !recargasExpanded"
      >
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-mobile-screen-button text-brand-600"></i>
            Servicio de Recargas
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', recargasExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="recargasExpanded" class="mt-4 space-y-4">
        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4">
          <p class="text-xs text-slate-600 dark:text-slate-400">
            Configurá las recargas de saldo (SUBE, etc.): cuánto se carga por unidad, el adicional que cobra el
            negocio y <strong>de qué cuenta sale el dinero</strong>. Al confirmar la venta, el monto cargado se
            registra como <strong>egreso real de caja</strong> de esa cuenta y el adicional queda como ganancia.
          </p>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-lg">
          <div>
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">
              Monto base por unidad
            </label>
            <div class="relative">
              <span class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400">$</span>
              <input
                v-model.number="recargas.monto_base"
                type="number"
                min="1"
                step="100"
                class="w-full pl-7 pr-3 py-2 text-sm font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none"
              >
            </div>
            <p class="text-[10px] text-slate-400 mt-1">Solo se admiten múltiplos de este monto.</p>
          </div>

          <div>
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">
              Adicional (%)
            </label>
            <div class="relative">
              <input
                v-model.number="recargas.adicional_pct"
                type="number"
                min="0"
                max="100"
                step="1"
                class="w-full pr-8 py-2 text-sm font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none"
              >
              <span class="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">%</span>
            </div>
            <p class="text-[10px] text-slate-400 mt-1">
              El cliente paga {{ fc(recargaPrecioUnitario) }} por unidad.
            </p>
          </div>
        </div>

        <div class="max-w-lg">
          <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">
            Cuenta de salida (de dónde sale el dinero para cargar)
          </label>
          <select
            v-model="recargas.medio_pago_carga"
            :disabled="!recargas.genera_egreso"
            class="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <option v-for="m in mediosCarga" :key="m.value" :value="m.value">{{ m.label }}</option>
          </select>
          <p class="text-[10px] text-slate-400 mt-1">
            {{ recargas.genera_egreso ? 'Se registra un egreso de caja por el monto cargado con este medio de pago.' : 'Sin egreso en caja: la cuenta de salida no se usa.' }}
          </p>
        </div>

        <div class="max-w-lg">
          <BaseToggle
            v-model="recargas.genera_egreso"
            label="Genera egreso en cierre de caja"
            description="Al confirmar la venta de una recarga, se registra un egreso real por el monto cargado. Desactivá esto si la recarga no debe afectar el cierre de caja."
            size="sm"
          />
        </div>

        <div class="max-w-lg">
          <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">
            Producto que representa la recarga
          </label>
          <select
            v-model.number="recargas.producto_id"
            class="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none"
          >
            <option :value="null">— Sin configurar —</option>
            <option v-for="p in productosSinStock" :key="p.id" :value="p.id">
              {{ p.nombre }} ({{ fc(p.precio_venta) }})
            </option>
          </select>
          <p class="text-[10px] text-slate-400 mt-1">
            Solo productos sin control de stock. Al elegirlo queda marcado como servicio de recarga.
          </p>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="savingRecargas" @click="saveRecargas">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente en el POS</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="denominacionesExpanded = !denominacionesExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-money-bill-wave text-brand-600"></i>
            Denominaciones de Efectivo
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', denominacionesExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="denominacionesExpanded" class="mt-4 space-y-4">
        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4">
          <p class="text-xs text-slate-600 dark:text-slate-400">
            Definí las denominaciones que aparecen en el <strong>contador de efectivo</strong> de caja
            (apertura, cierre por método y arqueo). Podés cambiar el valor, el tipo,
            habilitar o deshabilitar, y agregar nuevas.
          </p>
        </div>

        <div v-if="cargandoDenoms" class="flex items-center gap-2 text-xs text-slate-500 py-2">
          <i class="fa-solid fa-spinner fa-spin"></i> Cargando denominaciones...
        </div>

        <div v-else class="space-y-2">
          <div class="hidden sm:grid grid-cols-[1fr_120px_1fr_36px] gap-3 px-3">
            <span class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Valor</span>
            <span class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Tipo</span>
            <span class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">Estado</span>
            <span></span>
          </div>

          <div
            v-for="(d, i) in denominaciones"
            :key="d.id ?? 'nuevo' + i"
            class="grid grid-cols-1 sm:grid-cols-[1fr_120px_1fr_36px] gap-3 items-center border border-slate-200 dark:border-slate-700 rounded-lg p-3 bg-white dark:bg-slate-900"
            :class="{ 'opacity-50': !d.activo }"
          >
            <div class="flex items-center gap-2">
              <input
                v-model.number="d.valor"
                type="number"
                min="0"
                step="1"
                inputmode="numeric"
                placeholder="0"
                class="w-[120px] shrink-0 px-2.5 py-1.5 text-sm text-right font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none transition"
              />
              <span class="text-[11px] text-slate-400 font-mono-data">{{ formatearDenominacion(d.valor) }}</span>
            </div>

            <BaseSelect
              :model-value="d.tipo"
              :options="TIPOS_DENOM"
              :placeholder="''"
              size="sm"
              @update:model-value="cambiarTipoDenominacion(d, $event)"
            />

            <BaseToggle v-model="d.activo" :label="d.activo ? 'Habilitada' : 'Deshabilitada'" size="sm" />

            <BaseButton
              variant="ghost"
              size="xs"
              icon-only
              aria-label="Quitar denominación"
              @click="quitarDenominacion(d)"
            >
              <i class="fa-solid fa-trash text-red-500"></i>
            </BaseButton>
          </div>

          <p v-if="denominaciones.length === 0" class="text-xs text-slate-500 py-2">
            No hay denominaciones cargadas. Agregá al menos una.
          </p>
        </div>

        <div class="flex items-center gap-3">
          <BaseButton variant="secondary" size="sm" :disabled="cargandoDenoms" @click="agregarDenominacion">
            <i class="fa-solid fa-plus"></i> Agregar denominación
          </BaseButton>
          <BaseButton variant="ghost" size="sm" :loading="guardandoDenoms" @click="restaurarDefaultsDenominaciones">
            <i class="fa-solid fa-rotate-left"></i> Restaurar por defecto
          </BaseButton>
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="guardandoDenoms" :disabled="cargandoDenoms" @click="guardarDenominaciones">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Las denominaciones deshabilitadas no aparecen en el contador</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading">
      <button class="w-full text-left" @click="cajaExpanded = !cajaExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-lock text-emerald-600"></i>
            Caja
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', cajaExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="cajaExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4">
          <p class="text-xs text-slate-600 dark:text-slate-400">
            Controla el comportamiento del <strong>cierre automático de caja por cambio de día</strong>.
            Cuando está <strong>activado</strong> (por defecto), si la caja queda abierta al finalizar la jornada,
            el sistema la cierra automáticamente al día siguiente con el monto calculado.
            El operador debe <strong>conciliar</strong> esa sesión desde el Historial de Caja.
          </p>
          <p class="text-xs text-amber-600 dark:text-amber-400 mt-2">
            <i class="fa-solid fa-triangle-exclamation mr-1"></i>
            <strong>Desactivar solo si entendés el impacto:</strong> la caja del día anterior quedará abierta
            y no se podrán abrir nuevas sesiones hasta cerrarla manualmente.
          </p>
        </div>

        <div class="space-y-4">
          <BaseToggle
            v-model="cajaConfig.caja_cierre_automatico"
            label="Cierre automático por cambio de día"
            description="Cierra la caja automáticamente si quedó abierta del día anterior"
            size="sm"
          />

          <BaseSelect
            v-model="cajaConfig.caja_cierre_automatico_hora"
            label="Hora de cambio de día (zona Argentina)"
            description="El día comercial va desde esta hora hasta la misma hora del día siguiente. Default 06:00 para respetar horarios nocturnos."
            :options="Array.from({length: 24}, (_, i) => ({ value: i, label: String(i).padStart(2, '0') + ':00' }))"
            option-value="value"
            option-label="label"
            size="sm"
            :disabled="!cajaConfig.caja_cierre_automatico"
          />
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="saveCajaConfig">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican inmediatamente</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading && POS_HABILITADO">
      <button class="w-full text-left" @click="posExpanded = !posExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-cash-register text-brand-600"></i>
            POS — Preferencias Visuales
          </h3>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', posExpanded ? 'rotate-180' : '']"></i>
        </div>
      </button>

      <div v-if="posExpanded" class="mt-4 space-y-4 max-w-lg">
        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4">
          <p class="text-xs text-slate-600 dark:text-slate-400">
            Configura el comportamiento por defecto del <strong>POS de Ventas</strong>.
            Estos valores se usan al abrir el POS, pero el usuario puede cambiarlos en el momento
            (se guardan en el navegador).
          </p>
        </div>

        <div class="space-y-4">
          <BaseToggle
            v-model="posConfig.showStatsPanel"
            label="Panel lateral derecho (mini dashboard)"
            description="Muestra el panel de estadísticas a la derecha al abrir el POS. Por defecto viene cerrado"
            size="sm"
          />

          <BaseSelect
            v-model="posConfig.productViewMode"
            label="Vista de productos por defecto"
            description="Cómo se muestran los productos en el catálogo"
            :options="[
              { value: 'grilla', label: 'Grilla (tarjetas)' },
              { value: 'lista', label: 'Lista (compacta)' }
            ]"
            option-value="value"
            option-label="label"
            size="sm"
          />
        </div>

        <div class="space-y-4">
          <h4 class="text-sm font-bold text-slate-900 dark:text-white mb-2">Medios de pago habilitados</h4>
          <p class="text-xs text-slate-500 dark:text-slate-400">Desmarcá los que no querés que aparezcan en el POS</p>
          <div class="grid grid-cols-2 sm:grid-cols-3 gap-2">
            <label v-for="m in MEDIOS_PAGO_POS" :key="m.value" class="flex items-center gap-2 px-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg cursor-pointer hover:border-brand-300 dark:hover:border-brand-600 transition">
              <input
                type="checkbox"
                :checked="posConfig.enabledPaymentMethods.includes(m.value)"
                @change="togglePosPaymentMethod(m.value)"
                class="w-4 h-4 text-brand-600 border-slate-300 rounded focus:ring-brand-500"
              />
              <i :class="m.icon + ' text-sm text-slate-400'" style="width: 1rem;"></i>
              <span class="text-sm text-slate-700 dark:text-slate-300">{{ m.label }}</span>
            </label>
          </div>
        </div>

        <div v-if="CALCULADORA_HABILITADA" class="space-y-4">
          <h4 class="text-sm font-bold text-slate-900 dark:text-white mb-2">Calculadora Flotante</h4>
          <p class="text-xs text-slate-500 dark:text-slate-400">Configurá dónde aparece y cuánto historial guarda</p>

          <BaseSelect
            v-model="posConfig.calculadoraAlcance"
            label="Dónde se muestra la calculadora"
            description="Global = en todas las vistas; POS y Productos = solo en esas pestañas"
            :options="[
              { value: 'global', label: 'Global (todas las vistas)' },
              { value: 'pos-productos', label: 'Solo POS y Productos' }
            ]"
            option-value="value"
            option-label="label"
            size="sm"
          />

          <BaseSelect
            v-model="posConfig.calculadoraHistorial"
            label="Historial de operaciones"
            description="Cuántas operaciones recordar en el historial"
            :options="[
              { value: 5, label: '5 operaciones' },
              { value: 10, label: '10 operaciones' }
            ]"
            option-value="value"
            option-label="label"
            size="sm"
          />
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="savePosConfig">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <p class="text-[11px] text-slate-400">Los cambios se aplican al recargar el POS</p>
        </div>
      </div>
    </BaseCard>

    <BaseCard v-if="!loading && iaConfig">
      <button class="w-full text-left" @click="iaExpanded = !iaExpanded">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <i class="fa-solid fa-wand-magic-sparkles text-brand-600"></i>
            Inteligencia Artificial
          </h3>
          <div class="flex items-center gap-3">
            <span class="text-xs flex items-center gap-1" :class="ESTADO_IA.clase">
              <i :class="ESTADO_IA.icono"></i>{{ ESTADO_IA.texto }}
            </span>
            <i :class="['fa-solid fa-chevron-down text-xs transition-transform', iaExpanded ? 'rotate-180' : '']"></i>
          </div>
        </div>
      </button>

      <div v-if="iaExpanded" class="mt-4 space-y-4 max-w-lg">
        <div v-if="!iaConfig.plan_incluye_ia" class="bg-violet-50 dark:bg-violet-900/20 border border-violet-200 dark:border-violet-800 rounded-lg p-4">
          <p class="text-xs text-violet-700 dark:text-violet-300">
            <i class="fa-solid fa-lock mr-1"></i>
            Tu plan <strong>{{ iaConfig.plan }}</strong> no incluye IA. Podés guardar la configuración,
            pero no se va a usar hasta que actives una licencia Pro o Enterprise.
          </p>
        </div>

        <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-lg p-4 space-y-2">
          <div class="flex items-center justify-between text-xs">
            <span class="text-slate-600 dark:text-slate-400 font-semibold">Uso del mes</span>
            <span class="font-mono-data text-slate-700 dark:text-slate-300">{{ USO_IA.texto }} llamadas</span>
          </div>
          <div class="h-2 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
            <div
              class="h-full rounded-full transition-all"
              :class="USO_IA.pct > 80 ? 'bg-amber-500' : 'bg-brand-500'"
              :style="{ width: USO_IA.pct + '%' }"
            ></div>
          </div>
          <p v-if="!USO_IA.sinLimite && USO_IA.pct >= 80" class="text-[11px] text-amber-600 dark:text-amber-400">
            <i class="fa-solid fa-triangle-exclamation mr-1"></i>Cerca del límite mensual del plan.
          </p>
        </div>

        <div class="space-y-4">
          <BaseToggle
            v-model="iaConfig.habilitada"
            label="Habilitar IA"
            description="Usa IA en las features que la soporten (categorización de productos, etc.)"
            size="sm"
            :disabled="iaConfig.configure_key"
          />

          <BaseSelect
            :model-value="iaConfig.provider"
            @update:modelValue="onIaProviderChange"
            label="Proveedor"
            description="Todos hablan la API compatible con OpenAI"
            :options="iaConfig.proveedores.map(p => ({ value: p.id, label: p.nombre }))"
            option-value="value"
            option-label="label"
            size="sm"
          />

          <div>
            <BaseInput
              v-model="iaKeyNueva"
              label="API key"
              type="password"
              :placeholder="iaConfig.api_key_enmascarada ? 'Dejar vacío para mantener la actual' : 'Pegá tu API key'"
              :hint="iaConfig.api_key_enmascarada
                ? `Guardada: ${iaConfig.api_key_enmascarada} (origen: ${iaConfig.api_key_origen})`
                : 'Write-only: una vez guardada solo se muestra enmascarada'"
              size="sm"
            />
            <button
              v-if="iaConfig.api_key_origen === 'cliente'"
              type="button"
              class="mt-1 text-[11px] text-rose-500 hover:underline"
              @click="borrarIaKey"
            >
              Borrar la API key guardada
            </button>
          </div>

          <BaseInput
            v-model="iaConfig.base_url"
            label="URL base"
            placeholder="https://api.groq.com/openai/v1"
            hint="Vacío = la del proveedor seleccionado"
            size="sm"
          />

          <BaseInput
            v-model="iaConfig.modelo"
            label="Modelo"
            placeholder="openai/gpt-oss-120b"
            hint="Vacío = el modelo por defecto del proveedor"
            size="sm"
          />

          <BaseInput
            v-model="iaLimiteTexto"
            label="Límite mensual de llamadas"
            type="number"
            placeholder="1000 (por defecto)"
            hint="Vacío = 1000 por defecto · 0 = sin límite · la licencia puede fijar uno menor"
            size="sm"
          />
        </div>

        <div class="flex items-center gap-3 pt-2">
          <BaseButton variant="primary" :loading="saving" @click="guardarIaConfig()">
            <i class="fa-solid fa-floppy-disk"></i> Guardar
          </BaseButton>
          <BaseButton variant="secondary" :loading="iaProbando" @click="probarIa">
            <i class="fa-solid fa-plug"></i> Guardar y probar conexión
          </BaseButton>
        </div>
        <p class="text-[11px] text-slate-400">
          La key es write-only: nunca se vuelve a mostrar completa ni sale del servidor.
        </p>
      </div>
    </BaseCard>

    <!-- Colores por rubro -->
    <BaseCard v-if="!loading">
      <div class="flex items-center justify-between gap-3">
        <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <i class="fa-solid fa-palette text-brand-600"></i>
          Categorías y colores
        </h3>
        <span class="text-[11px] text-slate-400">{{ categoriasColores.length }} categoría(s)</span>
      </div>

      <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">
        El color se muestra en la columna Categoría de Productos y junto a la categoría
        actual en Recategorizar. Si no se guarda ninguno, se usa el color por defecto del rubro.
      </p>

      <div class="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="cat in categoriasColores"
          :key="cat.id"
          class="flex items-center gap-3 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
        >
          <input
            type="color"
            class="w-8 h-8 shrink-0 rounded cursor-pointer border-0 bg-transparent p-0"
            :value="coloresNuevos[cat.id] || colorDeCategoria(cat)"
            @input="elegirColor(cat, $event.target.value)"
          />
          <div class="min-w-0 flex-1">
            <div class="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
              {{ cat.nombre }}
            </div>
            <div class="text-[10px] text-slate-400 truncate">
              {{ colorDeCategoria(cat) }}<span v-if="!cat.color"> · por defecto</span>
            </div>
          </div>
          <BaseButton
            v-if="coloresNuevos[cat.id]"
            variant="primary"
            size="xs"
            :loading="guardandoColor === cat.id"
            @click="guardarColor(cat)"
          >
            Guardar
          </BaseButton>
        </div>
      </div>
    </BaseCard>

    <!-- Avisos (campana del header) -->
    <BaseCard v-if="!loading">
      <div class="flex items-center justify-between gap-3">
        <h3 class="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <i class="fa-solid fa-bell text-brand-600"></i>
          Avisos
        </h3>
      </div>

      <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">
        La campana del header junta lo que necesita atención: stock bajo (con el proveedor
        de la última compra y los precios de compra y venta), caja abierta, lotes por
        vencer y licencia por vencer.
      </p>

      <div class="mt-4 grid gap-4 sm:grid-cols-2">
        <BaseSelect
          v-model="config.avisos_lectura"
          label="Lectura de los avisos"
          :options="[
            { value: 'usuario', label: 'Cada usuario tiene los suyos' },
            { value: 'global', label: 'Compartida: lo que lee uno vale para todos' },
          ]"
        />
        <BaseSelect
          v-model="config.avisos_granularidad"
          label="Stock bajo"
          :options="[
            { value: 'tipo', label: 'Un aviso por día, con el listado adentro' },
            { value: 'producto', label: 'Un aviso por producto (para ir tildando)' },
          ]"
        />
      </div>

      <hr class="my-5 border-slate-100 dark:border-slate-800" />

      <h4 class="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-2">
        <i class="fa-brands fa-telegram text-[#229ED9]"></i>
        Aviso por Telegram
      </h4>
      <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">
        Todos los días, a la hora que elijas, manda al canal el listado de productos bajo
        mínimo con el proveedor de la última compra y los precios. Para armarlo: creá un bot
        con <span class="font-semibold">@BotFather</span> (te da el token) y pasale el bot a
        tu canal; el chat ID del canal lo da <span class="font-semibold">@userinfobot</span>.
        El mismo bot avisa si los respaldos se rompen o se dejan de hacer, y manda el resumen
        diario de respaldos.
      </p>

      <div class="mt-4 grid gap-4 sm:grid-cols-2 max-w-2xl">
        <BaseSelect
          v-model="config.stock_aviso_enabled"
          label="Aviso automático"
          :options="[
            { value: 'false', label: 'Apagado' },
            { value: 'true', label: 'Encendido' },
          ]"
        />
        <BaseInput
          v-model="config.stock_aviso_hora"
          label="Hora (Argentina)"
          type="time"
        />
        <BaseInput
          v-model="config.telegram_bot_token"
          label="Token del bot"
          type="password"
          placeholder="123456789:ABCdefGHI..."
        />
        <BaseInput
          v-model="config.telegram_chat_id"
          label="Chat ID o canal"
          placeholder="-1001234567890"
          hint="Empieza con -100 para los canales"
        />
        <BaseSelect
          v-model="config.telegram_bot_interactivo"
          label="Bot interactivo (Telegram)"
          :options="[
            { value: 'false', label: 'Apagado' },
            { value: 'true', label: 'Encendido' },
          ]"
        />
        <BaseSelect
          v-model="config.telegram_alertas_proactivas"
          label="Alertas proactivas (Telegram)"
          :options="[
            { value: 'false', label: 'Apagadas' },
            { value: 'true', label: 'Encendidas' },
          ]"
        />
        <BaseSelect
          v-model="config.alerta_resumen_diario"
          label="Resumen diario de respaldos"
          :options="[
            { value: 'true', label: 'Encendido' },
            { value: 'false', label: 'Apagado' },
          ]"
        />
      </div>

      <div class="mt-4 flex flex-wrap items-center justify-end gap-2">
        <BaseButton
          variant="secondary"
          :loading="probando"
          @click="probarEnvio"
        >
          Probar envío
        </BaseButton>
        <BaseButton
          variant="primary"
          :loading="saving"
          @click="saveConfig(['avisos_lectura', 'avisos_granularidad', 'stock_aviso_enabled', 'stock_aviso_hora', 'telegram_bot_token', 'telegram_chat_id', 'telegram_bot_interactivo', 'telegram_alertas_proactivas', 'alerta_resumen_diario'])"
        >
          Guardar
        </BaseButton>
      </div>
    </BaseCard>
  </div>
</template>
