// Descuentos del carrito: bulto combinado y ofertas.
// Es la misma cuenta que hacen app/services/bulto_service.py y
// app/services/promo_service.py. Hace falta acá para mostrar el total al
// instante y para vender sin señal. Si cambia una regla, cambiarla en los dos
// lados (tests/test_flujo_precios.py compara los resultados).

export function round2(valor) {
  return Math.floor((Number(valor) || 0) * 100 + 0.5 + 1e-7) / 100
}

export function calcularBulto(lineas) {
  const grupos = new Map()
  const descuentos = lineas.map(() => 0)
  lineas.forEach((l, indice) => {
    if (!l.grupo_bulto_id || !l.grupo_bulto_unidades) return
    const qty = l.unidad === 'bulto'
      ? (Number(l.cantidad) || 0) * (Number(l.unidades_por_bulto) || 1)
      : (Number(l.cantidad) || 0)
    if (!(qty > 0)) return
    const key = String(l.grupo_bulto_id)
    if (!grupos.has(key)) {
      grupos.set(key, {
        grupo_id: l.grupo_bulto_id,
        grupo_nombre: l.grupo_bulto_nombre || 'Bulto',
        unidades_grupo: Number(l.grupo_bulto_unidades) || 1,
        total: 0,
        items: [],
      })
    }
    const g = grupos.get(key)
    const pu = l.precio_unidad != null ? Number(l.precio_unidad) : Number(l.precio_unitario) || 0
    const pbu = l.precio_bulto_unidad != null ? Number(l.precio_bulto_unidad) : null
    g.items.push({ indice, qty, precioUnidad: Number(pu) || 0, precioBultoUnidad: pbu })
    g.total += qty
  })

  let descuento = 0
  const detalle = []
  for (const g of grupos.values()) {
    const n = g.unidades_grupo
    if (n <= 0 || g.total <= 0) continue
    const bultos = Math.floor(g.total / n)
    const unidadesBulto = bultos * n
    let monto = 0
    for (const it of g.items) {
      const asignado = Math.min(it.qty, (unidadesBulto * it.qty) / g.total)
      const ahorroUnit = it.precioBultoUnidad != null && it.precioBultoUnidad < it.precioUnidad
        ? it.precioUnidad - it.precioBultoUnidad
        : 0
      const ahorro = asignado * ahorroUnit
      descuentos[it.indice] = round2(ahorro)
      monto += ahorro
    }
    descuento += monto
    detalle.push({
      grupo_id: g.grupo_id,
      grupo_nombre: g.grupo_nombre,
      unidades: round2(g.total),
      unidades_por_bulto: n,
      bultos,
      unidades_bulto: round2(unidadesBulto),
      faltan: round2((n - (g.total % n)) % n),
      monto: round2(monto),
    })
  }
  return { descuento: round2(descuento), detalle, descuentos }
}

function vigente(oferta, ahora) {
  return !oferta.fecha_fin || new Date(oferta.fecha_fin).getTime() > ahora
}

function evaluar(oferta, medida, neto) {
  const minimo = Math.max(1, Number(oferta.requiere_cantidad) || 1)
  if (medida < minimo || neto <= 0) return { descuento: 0, gratis: 0, beneficio: 0 }
  const alcanza = oferta.restantes != null ? Math.min(medida, Number(oferta.restantes)) : medida
  const veces = Math.floor(alcanza / minimo + 1e-9)
  const valor = Number(oferta.valor) || 0
  let descuento = 0
  let gratis = 0
  if (oferta.tipo === 'porcentaje') descuento = neto * alcanza / medida * valor / 100
  else if (oferta.tipo === 'monto_fijo') descuento = valor * veces
  else if (oferta.tipo === '2x1') descuento = neto * veces / medida
  else if (oferta.tipo === 'bonificacion') gratis = Math.trunc(valor) * veces
  descuento = round2(Math.min(neto, Math.max(0, descuento)))
  return { descuento, gratis, beneficio: descuento + gratis * neto / medida }
}

export function calcularOfertas(lineas, descuentosBulto = [], ahora = Date.now()) {
  const porProducto = new Map()
  lineas.forEach((l, i) => {
    const cantidad = Number(l.cantidad) || 0
    if (!(cantidad > 0)) return
    const enBulto = l.unidad === 'bulto' && l.venta_unidad !== false
    const g = porProducto.get(l.producto_id) || { linea: l, medida: 0, neto: 0 }
    g.medida += cantidad * (enBulto ? (Number(l.unidades_por_bulto) || 1) : 1)
    g.neto += round2(cantidad * (Number(l.precio_unitario) || 0)) - (descuentosBulto[i] || 0)
    porProducto.set(l.producto_id, g)
  })

  let descuento = 0
  const detalle = []
  const bonificaciones = []
  for (const [productoId, g] of porProducto) {
    let mejor = null
    for (const oferta of g.linea.ofertas || []) {
      if (!vigente(oferta, ahora)) continue
      const r = evaluar(oferta, g.medida, g.neto)
      if (r.beneficio > (mejor?.beneficio || 0) + 1e-9) mejor = { ...r, oferta }
    }
    if (!mejor) continue
    descuento = round2(descuento + mejor.descuento)
    if (mejor.gratis > 0) {
      bonificaciones.push({
        producto_id: productoId,
        nombre: g.linea.nombre,
        unidad: g.linea.venta_unidad === false ? 'bulto' : 'unidad',
        cantidad: mejor.gratis,
        info: `${mejor.oferta.texto} · oferta #${mejor.oferta.id}`,
      })
    }
    detalle.push({
      tipo: 'oferta',
      oferta_id: mejor.oferta.id,
      producto_id: productoId,
      nombre: g.linea.nombre || 'Producto',
      texto: mejor.oferta.texto,
      gratis: mejor.gratis,
      monto: mejor.descuento,
    })
  }
  return { descuento, detalle, bonificaciones }
}

export function calcularDescuentos(lineas, ahora = Date.now()) {
  const bulto = calcularBulto(lineas)
  const ofertas = calcularOfertas(lineas, bulto.descuentos, ahora)
  return {
    descuento: round2(bulto.descuento + ofertas.descuento),
    detalleBulto: bulto.detalle,
    detalleOfertas: ofertas.detalle,
    detalle: [...bulto.detalle, ...ofertas.detalle],
    bonificaciones: ofertas.bonificaciones,
  }
}
