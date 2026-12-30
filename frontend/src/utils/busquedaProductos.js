// Búsqueda local de productos en catálogos de pedidos (online y offline).
// El código interno (ej. 11107) se busca igual que nombre, marca o código de barras.
export function coincideProducto(p, consulta) {
  const q = String(consulta || '').trim().toLowerCase()
  if (!q) return true
  return [p?.nombre, p?.marca, p?.codigo_barras, p?.codigo_interno, p?.sku]
    .some(v => String(v ?? '').toLowerCase().includes(q))
}

// Si lo escrito coincide (exacto o por prefijo) con un código interno, esos
// productos van primero. El resto conserva el orden recibido.
export function priorizarCodigoInterno(productos, consulta) {
  const q = String(consulta || '').trim().toLowerCase()
  if (!q || !Array.isArray(productos)) return productos
  const peso = (p) => {
    const codigo = String(p?.codigo_interno ?? '').trim().toLowerCase()
    if (!codigo) return 2
    if (codigo === q) return 0
    if (codigo.startsWith(q)) return 1
    return 2
  }
  return [...productos].sort((a, b) => peso(a) - peso(b))
}
