import { ref } from 'vue'
import { FIRMA_TICKET, NEGOCIO_POR_DEFECTO } from '@/config/marca'

/**
 * Web Bluetooth + ESC/POS para impresora térmica portátil (58 mm, 32 caracteres).
 *
 * Restricciones reales del navegador:
 * - Solo Chrome (Android/desktop) en contexto seguro (HTTPS o localhost).
 * - `requestDevice` exige un gesto del usuario: por eso `connect()` debe
 *   llamarse desde un click. `reconectar()` es silencioso y usa los
 *   dispositivos ya autorizados (`getDevices`).
 *
 * Estado singleton: el toggle del header y la hoja de impresora comparten
 * exactamente la misma instancia.
 */

const CLAVE_ENABLED = 'apex-autoventa-impresora'
const CLAVE_DEVICE_ID = 'apex-autoventa-impresora-id'
const CLAVE_DEVICE_NAME = 'apex-autoventa-impresora-nombre'
const CLAVE_PENDIENTES = 'apex-autoventa-pendientes-imprimir'
const CLAVE_ANCHO = 'apex-autoventa-impresora-ancho'
const CLAVE_ACENTOS = 'apex-autoventa-impresora-acentos'

const SERVICE_UUIDS = [
  '000018f0-0000-1000-8000-00805f9b34fb',
  '49535343-fe7d-4ae5-8fa9-9fafd205e455',
  '0000ff00-0000-1000-8000-00805f9b34fb',
  '0000ffe0-0000-1000-8000-00805f9b34fb',
  'e7810a71-73ae-499d-8c15-faa9aef0c3f2',
  '0000fee7-0000-1000-8000-00805f9b34fb',
]

// Las características de escritura más comunes en impresoras ESC/POS BLE.
const PREFERRED_CHAR_UUIDS = [
  '00002af1',
  '0000ff02',
  '0000ffe1',
  '49535343-8841-43f4-a8d4-ecbe34729bb3',
  'bef8d6c9-9c21-4c9e-b632-bd58c1009f9f',
]

// 20 bytes = payload seguro para el MTU por defecto de BLE (23). Con chunks
// más grandes algunas impresoras baratas truncan o cortan la conexión.
const CHUNK_BYTES = 20
const CHUNK_DELAY_MS = 20
const MAX_PENDIENTES = 50

const CP850 = {
  'á': 0xA0, 'é': 0x82, 'í': 0xA1, 'ó': 0xA2, 'ú': 0xA3,
  'Á': 0xB5, 'É': 0x90, 'Í': 0xD6, 'Ó': 0xE0, 'Ú': 0xE9,
  'ñ': 0xA4, 'Ñ': 0xA5, '¿': 0xA8, '¡': 0xAD, '°': 0xF8, 'º': 0xA9,
}

// ── Estado singleton ───────────────────────────────────────────────────────
const supported = ref(typeof navigator !== 'undefined' && 'bluetooth' in navigator)
const connected = ref(false)
const connecting = ref(false)
const error = ref('')
const deviceName = ref(localStorage.getItem(CLAVE_DEVICE_NAME) || '')
const enabled = ref(localStorage.getItem(CLAVE_ENABLED) === 'true')
const ancho = ref(Number(localStorage.getItem(CLAVE_ANCHO)) || 32)
const acentos = ref(localStorage.getItem(CLAVE_ACENTOS) !== 'false')
const pendientes = ref(_leerPendientes())

let device = null
let characteristic = null

function _leerPendientes() {
  try {
    const data = JSON.parse(localStorage.getItem(CLAVE_PENDIENTES))
    return Array.isArray(data) ? data : []
  } catch { return [] }
}

function _guardarPendientes() {
  try { localStorage.setItem(CLAVE_PENDIENTES, JSON.stringify(pendientes.value)) } catch { /* noop */ }
}

// ── Utilidades de texto / dinero ──────────────────────────────────────────
export function quitarAcentos(texto) {
  return String(texto ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ñ/gi, 'n')
}

function _encode(texto, conAcentos) {
  const fuente = conAcentos ? String(texto ?? '') : quitarAcentos(texto)
  const bytes = []
  for (const ch of fuente) {
    const code = ch.codePointAt(0)
    if (code < 128) bytes.push(code)
    else if (conAcentos && CP850[ch] != null) bytes.push(CP850[ch])
    else bytes.push(63) // '?'
  }
  return bytes
}

export function money(n) {
  return Number(n || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function _cantidad(n) {
  return Number(n || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })
}

function _fecha(iso) {
  const d = iso ? new Date(iso) : new Date()
  if (isNaN(d.getTime())) return ''
  const p = (x) => String(x).padStart(2, '0')
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export function medioLabel(medio) {
  const mapa = {
    efectivo: 'Efectivo',
    transferencia: 'Transferencia',
    debito: 'Débito',
    credito: 'Crédito',
    mercadopago_qr: 'QR MercadoPago',
    mercadopago_pos: 'MP Point',
    mixto: 'Pago mixto',
    cta_corriente: 'Cuenta corriente',
  }
  return mapa[(medio || '').toLowerCase()] || (medio || '—')
}

// ── Armado del ticket ─────────────────────────────────────────────────────
export function partirLineas(texto, ancho, maxLineas = 2) {
  const palabras = String(texto ?? '').trim().split(/\s+/)
  const lineas = []
  let actual = ''
  for (const palabra of palabras) {
    const candidata = actual ? `${actual} ${palabra}` : palabra
    if (candidata.length <= ancho) actual = candidata
    else {
      if (actual) lineas.push(actual)
      actual = palabra.slice(0, ancho)
    }
    if (lineas.length >= maxLineas) break
  }
  if (actual && lineas.length < maxLineas) lineas.push(actual)
  if (!lineas.length) lineas.push('')
  return lineas.slice(0, maxLineas)
}

function _padLine(izq, der, ancho) {
  let i = String(izq ?? '')
  const d = String(der ?? '')
  const maxIzq = ancho - d.length - 1
  if (i.length > maxIzq) i = i.slice(0, Math.max(0, maxIzq))
  const espacios = Math.max(1, ancho - i.length - d.length)
  return i + ' '.repeat(espacios) + d
}

export function detallesTicket(ticket) {
  const lista = (valores) => (Array.isArray(valores) ? valores : [])
    .map(v => String(v ?? '').trim()).filter(Boolean)
  return [
    ...lista(ticket?.ticket_aliases).map(v => `Alias: ${v}`),
    ...lista(ticket?.ticket_titulares).map(v => `Titular: ${v}`),
    ...lista(ticket?.ticket_telefonos).map(v => `Teléfono: ${v}`),
  ]
}

export function buildEscPos(ticket, { ancho: cols = 32, acentos: conAcentos = true } = {}) {
  const bytes = []
  const push = (...b) => bytes.push(...b)
  const text = (s) => bytes.push(..._encode(s, conAcentos))
  const center = () => push(0x1B, 0x61, 0x01)
  const left = () => push(0x1B, 0x61, 0x00)
  const bold = (on) => push(0x1B, 0x45, on ? 1 : 0)
  // Doble altura (mantiene el ancho de columna). El modo 2x2 reduce el ancho
  // a la mitad y hacía que las líneas de 32/48 columnas se corten en dos.
  const tall = (on) => push(0x1D, 0x21, on ? 0x01 : 0x00)
  // Fuente B: más chica. La impresora que no la tiene usa la normal, y entra igual.
  const letraChica = (on) => push(0x1B, 0x4D, on ? 1 : 0)
  const line = () => text('-'.repeat(cols) + '\n')

  push(0x1B, 0x40) // init
  if (conAcentos) push(0x1B, 0x74, 0x02) // ESC t 2: página de códigos CP850

  center()
  bold(true); tall(true)
  for (const l of partirLineas((ticket.negocio_nombre || 'VENTA').toUpperCase(), cols, 2)) text(`${l}\n`)
  tall(false); bold(false)
  if (ticket.negocio_direccion) text(`${String(ticket.negocio_direccion).slice(0, cols)}\n`)
  if (ticket.negocio_telefono) text(`Tel. ${String(ticket.negocio_telefono).slice(0, cols)}\n`)

  line()
  left()
  text(`Ticket interno  ${ticket.venta_numero || ''}\n`)
  text(`${_fecha(ticket.fecha)}\n`)
  if (ticket.cliente_nombre) {
    const cod = ticket.cliente_codigo ? ` (${ticket.cliente_codigo})` : ''
    text(partirLineas(`Cliente: ${ticket.cliente_nombre}${cod}`, cols, 2).join('\n') + '\n')
  }
  if (ticket.offline) {
    line()
    center()
    bold(true)
    text('*** PENDIENTE DE SINCRONIZAR ***\n')
    bold(false)
    left()
  }

  line()
  for (const it of ticket.items || []) {
    const nombreItem = it.bonificacion ? `${it.nombre} (sin cargo)` : it.nombre
    for (const l of partirLineas(nombreItem, cols, 2)) text(`${l}\n`)
    const unidad = it.unidad === 'bulto'
      ? (Number(it.unidades_por_bulto) > 1 ? `b x${_cantidad(it.unidades_por_bulto)}` : 'b')
      : 'u'
    const izq = `  ${_cantidad(it.cantidad)} ${unidad} x ${money(it.precio_unitario)}`
    text(_padLine(izq, money(it.subtotal), cols) + '\n')
  }

  line()
  text(_padLine('Subtotal', money(ticket.subtotal), cols) + '\n')
  if (Number(ticket.descuento) > 0) text(_padLine('Descuento', `-${money(ticket.descuento)}`, cols) + '\n')
  for (const d of ticket.descuento_detalle || []) {
    const monto = Number(d.monto) || 0
    if (monto <= 0) continue
    const nombre = d.tipo === 'oferta' ? `${d.nombre} ${d.texto}` : (d.grupo_nombre || d.grupo || 'Bulto')
    const bultos = d.bultos ? ` (${d.bultos} compl.)` : ''
    text(_padLine(`  ${nombre}${bultos}`, `-${money(monto)}`, cols) + '\n')
  }

  center(); bold(true); tall(true)
  text(_padLine('TOTAL', money(ticket.total), cols) + '\n')
  tall(false); bold(false); left()

  const total = Number(ticket.total) || 0
  const pagaCon = Number(ticket.paga_con)
  if (pagaCon > total) {
    text(_padLine(medioLabel(ticket.medio_pago), money(pagaCon), cols) + '\n')
    text(_padLine('Vuelto', money(pagaCon - total), cols) + '\n')
  } else {
    text(_padLine(medioLabel(ticket.medio_pago), money(total), cols) + '\n')
  }

  const detalles = detallesTicket(ticket)
  if (detalles.length) {
    line()
    for (const d of detalles) {
      for (const l of partirLineas(d, cols, 2)) text(`${l}\n`)
    }
  }

  line()
  center()
  text('¡Gracias por su compra!\n\n')
  letraChica(true)
  text(`${FIRMA_TICKET}\n`)
  letraChica(false)
  push(0x1B, 0x64, 0x03) // feed 3 líneas
  push(0x1D, 0x56, 0x00) // corte

  return Uint8Array.from(bytes)
}

const PAGO_REMITO = {
  ANTICIPADO: 'Pago anticipado',
  CONTRA_ENTREGA: 'Paga al recibir',
  CUENTA_CORRIENTE: 'Cuenta corriente',
}

function _fechaDia(iso) {
  const m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/)
  return m ? `${m[3]}/${m[2]}/${m[1]}` : ''
}

/**
 * Remito compacto para impresora térmica (58/80 mm).
 *
 * Usa los mismos datos que el PDF: si el pedido ya tiene entregas parciales,
 * imprime solo lo entregado (como `_items_boleta` en documentos_pdf.py). No
 * mueve el pedido: el estado lo maneja Despacho.
 */
export function buildRemitoEscPos(pedido, {
  ancho: cols = 32,
  acentos: conAcentos = true,
  negocio = {},
  fecha = new Date(),
} = {}) {
  const bytes = []
  const push = (...b) => bytes.push(...b)
  const text = (s) => bytes.push(..._encode(s, conAcentos))
  const center = () => push(0x1B, 0x61, 0x01)
  const left = () => push(0x1B, 0x61, 0x00)
  const bold = (on) => push(0x1B, 0x45, on ? 1 : 0)
  const tall = (on) => push(0x1D, 0x21, on ? 0x01 : 0x00)
  const letraChica = (on) => push(0x1B, 0x4D, on ? 1 : 0)
  const line = () => text('-'.repeat(cols) + '\n')
  const parrafo = (etiqueta, valor, maxLineas = 3) => {
    const limpio = String(valor ?? '').trim()
    if (!limpio) return
    for (const l of partirLineas(`${etiqueta}: ${limpio}`, cols, maxLineas)) text(`${l}\n`)
  }

  const nombreNegocio = String(negocio?.negocio_nombre || NEGOCIO_POR_DEFECTO).toUpperCase()
  push(0x1B, 0x40) // init
  if (conAcentos) push(0x1B, 0x74, 0x02) // ESC t 2: CP850

  center()
  bold(true); tall(true)
  for (const l of partirLineas(nombreNegocio, cols, 2)) text(`${l}\n`)
  tall(false); bold(false)
  if (negocio?.negocio_direccion) text(`${String(negocio.negocio_direccion).slice(0, cols)}\n`)
  if (negocio?.negocio_telefono) text(`Tel. ${String(negocio.negocio_telefono).slice(0, cols)}\n`)

  line()
  bold(true)
  text('REMITO / BOLETA DE ENTREGA\n')
  bold(false)
  text(`Pedido ${pedido.numero || '-'}\n`)
  text(`${_fecha(fecha)}\n`)
  line()
  left()

  parrafo('Cliente', pedido.cliente_nombre || 'Consumidor final', 2)
  parrafo('Dirección', pedido.cliente_direccion, 2)
  parrafo('Teléfono', pedido.cliente_telefono, 1)
  parrafo('Zona', pedido.cliente_zona_nombre, 1)
  const pago = PAGO_REMITO[String(pedido.condicion_pago || '').toUpperCase()]
  if (pago) parrafo('Pago', pago, 1)
  const entrega = _fechaDia(pedido.fecha_entrega)
  if (entrega) parrafo('Entrega', entrega, 1)
  parrafo('Vendedor', pedido.preventista_nombre, 1)
  parrafo('Observaciones', pedido.observaciones, 4)

  line()
  const items = Array.isArray(pedido.items) ? pedido.items : []
  const hayEntregas = items.some(i => Number(i.cantidad_entregada || 0) > 0)
  let bruto = 0
  let impresos = 0
  for (const it of items) {
    const entregada = Number(it.cantidad_entregada || 0)
    if (hayEntregas && entregada <= 0) continue
    const cantidad = hayEntregas ? entregada : Number(it.cantidad || 0)
    if (cantidad <= 0) continue
    const precio = Number(it.precio_unitario) || 0
    const subtotal = Math.round(cantidad * precio * 100) / 100
    bruto = Math.round((bruto + subtotal) * 100) / 100
    impresos += 1
    const nombre = `${it.producto_nombre || 'Producto'}${it.es_bonificacion ? ' (bonificación)' : ''}`
    for (const l of partirLineas(nombre, cols, 3)) text(`${l}\n`)
    const unidad = it.unidad_pedido === 'bulto' ? (cantidad === 1 ? 'bulto' : 'bultos') : 'u.'
    const izq = `  ${_cantidad(cantidad)} ${unidad} x ${money(precio)}`
    text(_padLine(izq, money(subtotal), cols) + '\n')
  }
  if (!impresos) text('Sin ítems para remitar\n')

  const descuento = Math.max(0, Number(pedido.descuento || 0))
  const total = Math.max(0, Math.round((bruto - descuento) * 100) / 100)
  line()
  if (descuento > 0) text(_padLine('Descuento', `-${money(descuento)}`, cols) + '\n')
  center(); bold(true); tall(true)
  text(_padLine('TOTAL', money(total), cols) + '\n')
  tall(false); bold(false); left()

  text('\nFirma cliente:\n')
  text('_'.repeat(cols) + '\n')
  text('Aclaración:\n')
  text('_'.repeat(cols) + '\n')

  center()
  letraChica(true)
  text(`${FIRMA_TICKET}\n`)
  letraChica(false)
  push(0x1B, 0x64, 0x03) // feed 3 líneas
  push(0x1D, 0x56, 0x00) // corte
  return Uint8Array.from(bytes)
}

// ── Conexión / escritura ──────────────────────────────────────────────────
async function _buscarCharacteristic(server) {
  const candidatos = []
  let services = []
  try { services = await server.getPrimaryServices() } catch { /* noop */ }
  for (const service of services) {
    let chars = []
    try { chars = await service.getCharacteristics() } catch { continue }
    for (const c of chars) {
      if (!c.properties || !(c.properties.write || c.properties.writeWithoutResponse)) continue
      const uuid = String(c.uuid || '').toLowerCase()
      const preferida = PREFERRED_CHAR_UUIDS.some(p => uuid.startsWith(p))
      candidatos.push({ c, score: preferida ? 2 : 1 })
    }
  }
  if (!candidatos.length) {
    throw new Error('La impresora no expone una característica de escritura')
  }
  candidatos.sort((a, b) => b.score - a.score)
  return candidatos[0].c
}

function _onDesconectado() {
  connected.value = false
  characteristic = null
}

async function _conectarDevice(d) {
  device = d
  deviceName.value = d.name || 'Impresora Bluetooth'
  try { localStorage.setItem(CLAVE_DEVICE_ID, d.id || '') } catch { /* noop */ }
  try { localStorage.setItem(CLAVE_DEVICE_NAME, deviceName.value) } catch { /* noop */ }
  d.removeEventListener?.('gattserverdisconnected', _onDesconectado)
  d.addEventListener?.('gattserverdisconnected', _onDesconectado)
  const server = await d.gatt.connect()
  characteristic = await _buscarCharacteristic(server)
  connected.value = true
  error.value = ''
  return true
}

/** Conexión con diálogo de emparejamiento. Llamar desde un click del usuario. */
async function connect() {
  if (!supported.value) {
    error.value = 'Este navegador no soporta Web Bluetooth (usá Chrome en Android)'
    throw new Error(error.value)
  }
  connecting.value = true
  error.value = ''
  try {
    let d = null
    const guardado = localStorage.getItem(CLAVE_DEVICE_ID)
    if (guardado && navigator.bluetooth.getDevices) {
      try {
        const autorizados = await navigator.bluetooth.getDevices()
        d = autorizados.find(x => x.id === guardado) || null
      } catch { /* noop */ }
    }
    if (!d) {
      // requestDevice exige gesto del usuario: si no lo hay, tira y lo
      // reportamos tal cual.
      d = await navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: SERVICE_UUIDS })
    }
    await _conectarDevice(d)
    return true
  } catch (e) {
    connected.value = false
    characteristic = null
    error.value = e?.message || 'No se pudo conectar'
    throw e
  } finally {
    connecting.value = false
  }
}

/** Reconexión silenciosa (sin diálogo): solo usa dispositivos ya autorizados. */
async function reconectar() {
  if (!supported.value || connected.value || connecting.value) return false
  const guardado = localStorage.getItem(CLAVE_DEVICE_ID)
  if (!guardado || !navigator.bluetooth.getDevices) return false
  try {
    const autorizados = await navigator.bluetooth.getDevices()
    const d = autorizados.find(x => x.id === guardado)
    if (!d) return false
    connecting.value = true
    await _conectarDevice(d)
    return true
  } catch {
    connected.value = false
    characteristic = null
    return false
  } finally {
    connecting.value = false
  }
}

async function disconnect() {
  try { device?.gatt?.disconnect() } catch { /* noop */ }
  connected.value = false
  characteristic = null
}

async function _escribir(bytes) {
  if (!characteristic) throw new Error('No hay impresora conectada')
  const props = characteristic.properties || {}
  const puedeSinResp = Boolean(props.writeWithoutResponse) && typeof characteristic.writeValueWithoutResponse === 'function'
  const puedeConResp = Boolean(props.write) && typeof characteristic.writeValue === 'function'
  if (!puedeSinResp && !puedeConResp) {
    throw new Error('La impresora no permite escribir datos')
  }
  for (let i = 0; i < bytes.length; i += CHUNK_BYTES) {
    const chunk = bytes.subarray(i, i + CHUNK_BYTES)
    if (puedeSinResp) {
      try {
        await characteristic.writeValueWithoutResponse(chunk)
      } catch (e) {
        if (!puedeConResp) throw e
        await characteristic.writeValue(chunk)
      }
    } else {
      await characteristic.writeValue(chunk)
    }
    await new Promise(r => setTimeout(r, CHUNK_DELAY_MS))
  }
}

async function printTicket(ticket) {
  const bytes = buildEscPos(ticket, { ancho: ancho.value, acentos: acentos.value })
  await _escribir(bytes)
  return true
}

async function printRemito(pedido, negocio = {}) {
  const bytes = buildRemitoEscPos(pedido, { ancho: ancho.value, acentos: acentos.value, negocio })
  await _escribir(bytes)
  return true
}

async function testPrint() {
  const ticket = {
    negocio_nombre: 'PRUEBA DE IMPRESION',
    negocio_direccion: '',
    negocio_telefono: '',
    fecha: new Date().toISOString(),
    venta_numero: 'PRUEBA',
    cliente_nombre: '',
    cliente_codigo: null,
    items: [
      { nombre: 'Linea de prueba', cantidad: 2, unidad: 'unidad', unidades_por_bulto: null, precio_unitario: 100, subtotal: 200 },
      { nombre: 'Acentos: áéíóú ñ Ñ ¿?', cantidad: 1, unidad: 'bulto', unidades_por_bulto: 12, precio_unitario: 50, subtotal: 50 },
    ],
    subtotal: 250,
    descuento: 0,
    total: 250,
    medio_pago: 'efectivo',
  }
  return printTicket(ticket)
}

// ── Cola de impresión pendiente ───────────────────────────────────────────
function enqueue(ventaId, ticket) {
  if (!ventaId) return
  if (!pendientes.value.some(p => p.venta_id === ventaId)) {
    pendientes.value.push({ venta_id: ventaId, ticket, creado: Date.now() })
    if (pendientes.value.length > MAX_PENDIENTES) pendientes.value = pendientes.value.slice(-MAX_PENDIENTES)
    _guardarPendientes()
  }
}

function dequeue(ventaId) {
  pendientes.value = pendientes.value.filter(p => p.venta_id !== ventaId)
  _guardarPendientes()
}

async function printPending() {
  const resultados = []
  for (const item of [...pendientes.value]) {
    try {
      if (!item.ticket) {
        resultados.push({ venta_id: item.venta_id, ok: false, error: 'Sin datos de ticket' })
        continue
      }
      await printTicket(item.ticket)
      dequeue(item.venta_id)
      resultados.push({ venta_id: item.venta_id, ok: true })
    } catch (e) {
      resultados.push({ venta_id: item.venta_id, ok: false, error: e?.message || 'error' })
      break
    }
  }
  return resultados
}

// ── Preferencias ──────────────────────────────────────────────────────────
function setEnabled(v) {
  enabled.value = Boolean(v)
  try { localStorage.setItem(CLAVE_ENABLED, enabled.value ? 'true' : 'false') } catch { /* noop */ }
}

function setAncho(v) {
  ancho.value = Number(v) === 48 ? 48 : 32
  try { localStorage.setItem(CLAVE_ANCHO, String(ancho.value)) } catch { /* noop */ }
}

function setAcentos(v) {
  acentos.value = Boolean(v)
  try { localStorage.setItem(CLAVE_ACENTOS, acentos.value ? 'true' : 'false') } catch { /* noop */ }
}

export function useBluetoothPrinter() {
  return {
    supported, connected, connecting, error, deviceName,
    enabled, ancho, acentos, pendientes,
    connect, reconectar, disconnect,
    printTicket, printRemito, testPrint, printPending,
    enqueue, dequeue,
    setEnabled, setAncho, setAcentos,
  }
}
