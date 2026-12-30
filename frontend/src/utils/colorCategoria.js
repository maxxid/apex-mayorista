const COLORES = ['bg-brand-500', 'bg-emerald-500', 'bg-amber-500', 'bg-sky-500', 'bg-rose-500', 'bg-violet-500', 'bg-teal-500', 'bg-orange-500']

// Mismo color para la misma categoría en Autoventa y Nuevo Pedido.
export function dotColor(nombre) {
  let hash = 0
  for (const ch of String(nombre)) hash = (hash * 31 + ch.codePointAt(0)) % 997
  return COLORES[hash % COLORES.length]
}
