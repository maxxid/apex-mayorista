<template>
  <div class="max-w-3xl mx-auto pb-24">
    <div class="flex items-center gap-2 mb-2">
      <button type="button" class="w-9 h-9 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-500 flex items-center justify-center" @click="volver">
        <i class="fa-solid fa-arrow-left"></i>
      </button>
      <h1 class="text-lg font-bold text-slate-900 dark:text-white truncate">Nuevo pedido</h1>
      <span v-if="pedido" class="ml-auto text-[11px] text-slate-400 font-mono-data">{{ pedido.numero }}</span>
    </div>

    <!-- Selector de cliente -->
    <div v-if="!cliente" class="space-y-2">
      <input
        v-model="busquedaCliente"
        type="text"
        placeholder="Buscar por código, nombre o documento"
        class="w-full px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
      />
      <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800 max-h-[75vh] overflow-y-auto">
        <button
          v-for="c in clientesFiltrados"
          :key="c.id"
          type="button"
          class="w-full flex items-center gap-3 px-3 py-2.5 text-left active:bg-slate-50 dark:active:bg-slate-800"
          @click="elegirCliente(c)"
        >
          <span class="font-mono-data font-bold text-sm text-brand-600 dark:text-brand-400 w-14 shrink-0">{{ c.codigo_cliente }}</span>
          <span class="min-w-0 flex-1">
            <span class="block text-sm font-medium text-slate-800 dark:text-slate-100 truncate">{{ c.nombre }}</span>
            <span class="block text-[11px] text-slate-400 truncate">{{ c.zona_nombre || 'Sin zona' }} · {{ c.numero_documento || 'S/D' }}</span>
          </span>
          <i class="fa-solid fa-chevron-right text-slate-300 text-xs"></i>
        </button>
        <p v-if="!clientesFiltrados.length" class="px-3 py-8 text-center text-xs text-slate-400">Sin resultados.</p>
      </div>
    </div>

    <template v-else>
      <!-- Header sticky compacto -->
      <div class="sticky top-0 z-20 -mx-1 px-1 pb-1 bg-slate-50/95 dark:bg-slate-950/95 backdrop-blur">
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-1.5">
          <div class="flex items-center gap-2">
            <button type="button" class="w-7 h-7 rounded-lg text-slate-400 shrink-0" @click="cambiarCliente"><i class="fa-solid fa-arrow-left text-xs"></i></button>
            <span class="font-mono-data font-bold text-base text-brand-600 dark:text-brand-400">{{ cliente.codigo_cliente }}</span>
            <span class="text-sm font-bold text-slate-900 dark:text-white truncate flex-1">{{ cliente.nombre }}</span>
            <button type="button" class="w-8 h-8 rounded-xl bg-emerald-500 text-white flex items-center justify-center shrink-0" @click="abrirWa" title="WhatsApp">
              <i class="fa-brands fa-whatsapp"></i>
            </button>
          </div>
          <div class="flex items-center gap-2 text-[11px]">
            <span class="text-slate-500 dark:text-slate-400">Debe <strong class="text-slate-700 dark:text-slate-200 font-mono-data">{{ fc(cliente.saldo_cta_corriente) }}</strong></span>
            <span v-if="cliente.limite_credito > 0" class="text-slate-400">/ Lím <strong class="font-mono-data text-slate-600 dark:text-slate-300">{{ fc(cliente.limite_credito) }}</strong></span>
            <span v-if="cliente.limite_credito > 0" class="w-2.5 h-2.5 rounded-full" :class="semaforo"></span>
          </div>
          <div class="flex items-center gap-2 text-[11px] text-slate-400">
            <i class="fa-solid fa-location-dot"></i>
            <span class="truncate">{{ cliente.zona_nombre || 'Sin zona' }}<template v-if="diaVisita"> · Visita {{ diaVisita }}</template></span>
          </div>
          <div class="flex items-center gap-2">
            <select v-model="condicionPago" class="flex-1 px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200" @change="cambiarCondicion">
              <option value="ANTICIPADO">Anticipado</option>
              <option value="CONTRA_ENTREGA">Contra entrega</option>
              <option value="CUENTA_CORRIENTE">Cuenta corriente</option>
            </select>
            <button type="button" class="text-[11px] text-brand-600 font-semibold shrink-0" @click="cambiarCliente">Cambiar</button>
          </div>
        </div>

        <!-- Chips + buscador -->
        <div class="flex gap-1.5 overflow-x-auto py-2">
          <button
            v-for="ch in chips"
            :key="ch.key"
            type="button"
            class="shrink-0 px-3 py-1.5 rounded-full text-xs font-bold border transition"
            :class="chip === ch.key ? 'bg-brand-600 border-brand-600 text-white' : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
            @click="cambiarChip(ch.key)"
          >{{ ch.label }}<span v-if="ch.key === 'carrito'" class="ml-1">{{ itemsCarrito.length }}</span></button>
        </div>
        <input
          v-if="chip !== 'habitual'"
          v-model="searchProducto"
          type="text"
          placeholder="Buscar producto, marca o código"
          class="w-full mb-1 px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
          @keyup.enter="cargarCatalogo"
        />
      </div>

      <!-- Habitual -->
      <div v-if="chip === 'habitual'" class="space-y-2">
        <div v-if="!habitual.length && !cargandoHabitual" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 text-center">
          <p class="text-sm text-slate-500">Este cliente no tiene historial.</p>
          <button type="button" class="mt-2 text-brand-600 text-xs font-bold" @click="cambiarChip('todo')">Buscar en Todo</button>
        </div>
        <div
          v-for="p in habitual"
          :key="p.producto_id"
          class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-3"
        >
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">
                {{ p.producto_nombre }}
                <span v-if="ofertaDe(p.producto_id)" class="ml-1 text-[9px] font-bold text-amber-600 bg-amber-100 dark:bg-amber-900/40 px-1 py-0.5 rounded">PROMO</span>
              </p>
              <p class="text-[11px] text-slate-400 truncate">{{ [p.marca, p.rubro].filter(Boolean).join(' · ') }}</p>
            </div>
            <button type="button" class="text-slate-300 shrink-0" @click="abrirDetalle(p)"><i class="fa-solid fa-circle-info"></i></button>
          </div>
          <p class="text-[11px] text-slate-500 mt-1">
            <template v-if="vendeUnidadProducto(p)">u <strong class="font-mono-data">{{ fc(p.precio_unidad) }}</strong></template>
            <template v-if="vendeUnidadProducto(p) && vendeBultoProducto(p)"> · </template>
            <template v-if="vendeBultoProducto(p)">bulto x{{ p.unidades_por_bulto }} <strong class="font-mono-data">{{ fc(p.precio_bulto) }}</strong></template>
          </p>
          <p v-if="textoOferta(p)" class="text-[10px] font-bold text-amber-700 dark:text-amber-300 mt-0.5">🏷 {{ textoOferta(p) }}</p>
          <div class="flex items-center justify-between gap-2 mt-2">
            <span class="text-[11px]" :class="colorStock(p.disponible)">Stock {{ p.disponible == null ? '∞' : p.disponible }}</span>
            <div class="flex gap-1.5">
              <button v-if="vendeUnidadProducto(p)" type="button" class="flex-1 px-2.5 py-1.5 rounded-lg bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 text-xs font-bold" @click="agregar(p.producto_id, 'unidad')">+1u</button>
              <button v-if="vendeBultoProducto(p)" type="button" class="flex-1 px-2.5 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-bold" @click="agregar(p.producto_id, 'bulto')">+1 bulto</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Todo / Promos -->
      <div v-else class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2">
        <div
          v-for="p in productosGrid"
          :key="p.id"
          class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-2.5 flex flex-col"
        >
          <div class="flex items-start justify-between gap-1">
            <button type="button" class="text-left min-w-0 flex-1" @click="abrirDetalle(p)">
              <p class="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-tight line-clamp-2">{{ p.nombre }}</p>
              <p class="text-[10px] text-slate-400 truncate">{{ p.marca || p.categoria_nombre || '' }}</p>
            </button>
            <span v-if="ofertaDe(p.id)" class="text-[9px] font-bold text-amber-600 bg-amber-100 dark:bg-amber-900/40 px-1 py-0.5 rounded shrink-0">🏷</span>
          </div>
          <div class="mt-1.5 text-[11px] text-slate-600 dark:text-slate-300">
            <p v-if="vendeUnidadProducto(p)">u <strong class="font-mono-data">{{ fc(p.precio_unidad) }}</strong></p>
            <p
              v-if="vendeBultoProducto(p)"
              :class="vendeUnidadProducto(p) ? 'text-[10px] text-slate-400' : ''"
            >b×{{ p.unidades_por_bulto }} <strong class="font-mono-data">{{ fc(p.precio_bulto) }}</strong></p>
            <p v-if="textoOferta(p)" class="text-[10px] font-bold text-amber-700 dark:text-amber-300 mt-0.5">🏷 {{ textoOferta(p) }}</p>
          </div>
          <p class="text-[10px] mt-1" :class="colorStock(p.disponible)">Stock {{ p.disponible == null ? '∞' : p.disponible }}</p>
          <div class="mt-auto pt-1.5 flex gap-1">
            <button v-if="vendeUnidadProducto(p)" type="button" class="flex-1 py-1.5 rounded-lg bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 text-[11px] font-bold" @click="agregar(p.id, 'unidad')">+1u</button>
            <button v-if="vendeBultoProducto(p)" type="button" class="flex-1 py-1.5 rounded-lg bg-brand-600 text-white text-[11px] font-bold" @click="agregar(p.id, 'bulto')">+1b</button>
          </div>
        </div>
        <p v-if="!productosGrid.length" class="col-span-2 sm:col-span-3 lg:col-span-4 text-center text-xs text-slate-400 py-10">Sin productos.</p>
      </div>

      <!-- No compró -->
      <button type="button" class="w-full mt-3 py-2 rounded-xl border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-xs font-semibold bg-amber-50 dark:bg-amber-900/20" @click="showNoCompro = true">
        El cliente no compró hoy
      </button>

      <!-- Barra inferior fija -->
      <div class="fixed bottom-0 left-0 right-0 z-30 bg-white/95 dark:bg-slate-900/95 border-t border-slate-200 dark:border-slate-800 px-3 py-2">
        <div class="max-w-3xl mx-auto flex items-center gap-2">
          <button type="button" class="min-w-0 flex-1 text-left" @click="showCarrito = true">
            <span class="block text-[10px] text-slate-400 uppercase">🛒 {{ itemsCarrito.length }} ítems</span>
            <span class="block text-lg font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(pedido?.total) }}</span>
          </button>
          <button
            type="button"
            class="px-4 py-3 rounded-xl bg-emerald-600 text-white text-sm font-bold disabled:opacity-50"
            :disabled="!itemsCarrito.length || confirmando"
            @click="confirmarFlow"
          >
            <i :class="confirmando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-arrow-right'"></i>
            Confirmar
          </button>
        </div>
      </div>
    </template>

    <!-- Carrito bottom sheet -->
    <div v-if="showCarrito" class="fixed inset-0 z-40 bg-black/50 flex items-end justify-center" @click.self="showCarrito = false">
      <div class="w-full max-w-xl bg-white dark:bg-slate-900 rounded-t-2xl p-4 space-y-2 max-h-[80vh] overflow-y-auto">
        <div class="flex items-center justify-between">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Carrito</h2>
          <button type="button" class="text-slate-400" @click="showCarrito = false"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <div v-for="item in itemsCarrito" :key="item.id" class="flex items-center gap-2 py-1.5 border-b border-slate-100 dark:border-slate-800">
          <div class="min-w-0 flex-1">
            <p class="text-xs font-medium text-slate-800 dark:text-slate-100 truncate">
              {{ item.producto_nombre }}
              <span v-if="item.es_bonificacion" class="text-[9px] font-bold text-emerald-600">GRATIS</span>
            </p>
            <p class="text-[10px] text-slate-400">{{ item.cantidad }} {{ item.unidad_pedido === 'bulto' ? 'bulto(s)' : 'u.' }} × {{ fc(item.precio_unitario) }}</p>
            <p v-if="item.oferta_info" class="text-[10px] font-semibold text-amber-700 dark:text-amber-300">🏷 {{ item.oferta_info.split(' · oferta #')[0] }}</p>
          </div>
          <template v-if="!item.es_bonificacion">
            <button type="button" class="w-6 h-6 rounded bg-slate-100 dark:bg-slate-800 text-xs" @click="cambiarCantidad(item, item.cantidad - 1)">&minus;</button>
            <button type="button" class="w-6 h-6 rounded bg-slate-100 dark:bg-slate-800 text-xs" @click="cambiarCantidad(item, item.cantidad + 1)">+</button>
          </template>
          <span class="w-16 text-right text-xs font-mono-data font-bold">{{ fc(item.subtotal) }}</span>
          <button v-if="!item.es_bonificacion" type="button" class="w-6 h-6 text-rose-400" @click="quitar(item)"><i class="fa-solid fa-xmark text-xs"></i></button>
        </div>
        <p v-if="!itemsCarrito.length" class="text-center text-xs text-slate-400 py-6">Carrito vacío.</p>
        <p v-for="g in gruposCarrito" :key="g.grupo_id" class="text-[11px] rounded-lg bg-slate-50 dark:bg-slate-800 px-2 py-1.5 text-slate-600 dark:text-slate-300">
          <strong>{{ g.grupo_nombre }}</strong>: {{ g.unidades }} u.<template v-if="g.bultos"> · {{ g.bultos }} bulto(s) completo(s)</template>
          <template v-if="g.monto > 0"> · <span class="font-bold text-emerald-600 dark:text-emerald-400">−{{ fc(g.monto) }}</span></template>
          <template v-if="g.faltan"> · faltan {{ g.faltan }} u. para el próximo precio de bulto</template>
        </p>
        <div class="text-sm space-y-1 pt-1">
          <div class="flex justify-between text-slate-500"><span>Subtotal</span><span class="font-mono-data">{{ fc(pedido?.subtotal) }}</span></div>
          <div class="flex justify-between text-rose-500"><span>Descuento</span><span class="font-mono-data">−{{ fc(pedido?.descuento) }}</span></div>
          <div class="flex justify-between font-bold text-base"><span>Total</span><span class="font-mono-data">{{ fc(pedido?.total) }}</span></div>
        </div>
      </div>
    </div>

    <!-- Detalle producto -->
    <div v-if="showDetalle" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2" @click.self="showDetalle = false">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100 pr-2">{{ detalleProducto?.nombre || detalleProducto?.producto_nombre }}</h2>
          <button type="button" class="text-slate-400" @click="showDetalle = false"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <div class="text-xs text-slate-500 space-y-0.5">
          <p v-if="detalleProducto?.marca">{{ detalleProducto.marca }}</p>
          <p v-if="detalleProducto?.veces_pedido">Pedido {{ detalleProducto.veces_pedido }} vez/veces. Última: {{ detalleProducto.ultima_cantidad }} {{ detalleProducto.ultima_unidad }}.</p>
          <p>
            <template v-if="vendeUnidadProducto(detalleProducto)">u <strong class="font-mono-data">{{ fc(detalleProducto?.precio_unidad) }}</strong></template>
            <template v-if="vendeUnidadProducto(detalleProducto) && vendeBultoProducto(detalleProducto)"> · </template>
            <template v-if="vendeBultoProducto(detalleProducto)">bulto x{{ detalleProducto?.unidades_por_bulto }} <strong class="font-mono-data">{{ fc(detalleProducto?.precio_bulto) }}</strong></template>
          </p>
          <p v-if="textoOferta(detalleProducto)" class="text-[10px] font-bold text-amber-700 dark:text-amber-300 mt-0.5">🏷 {{ textoOferta(detalleProducto) }}</p>
          <p v-if="detalleProducto?.grupo_bulto_id">Combina con otros de {{ detalleProducto.grupo_bulto_nombre }}: cada {{ detalleProducto.grupo_bulto_unidades }} u. entra el precio de bulto.</p>
          <p :class="colorStock(detalleProducto?.disponible)">Disponible {{ detalleProducto?.disponible == null ? '∞' : detalleProducto?.disponible }}</p>
        </div>
        <div class="flex items-center gap-2">
          <div class="flex rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700">
            <button v-if="vendeUnidadProducto(detalleProducto)" type="button" class="px-2.5 py-1.5 text-xs font-bold" :class="detalleUnidad === 'unidad' ? 'bg-brand-600 text-white' : 'text-slate-500'" @click="detalleUnidad = 'unidad'">U</button>
            <button v-if="vendeBultoProducto(detalleProducto)" type="button" class="px-2.5 py-1.5 text-xs font-bold" :class="detalleUnidad === 'bulto' ? 'bg-brand-600 text-white' : 'text-slate-500'" @click="detalleUnidad = 'bulto'">B</button>
          </div>
          <button type="button" class="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-800" @click="detalleCantidad = Math.max(1, detalleCantidad - 1)">−</button>
          <span class="w-8 text-center font-mono-data font-bold text-sm">{{ detalleCantidad }}</span>
          <button type="button" class="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-800" @click="detalleCantidad++">+</button>
          <button type="button" class="ml-auto px-3 py-2 rounded-lg bg-brand-600 text-white text-xs font-bold" @click="agregarDesdeDetalle">Agregar</button>
        </div>
      </div>
    </div>

    <!-- WhatsApp -->
    <div v-if="showWa" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2" @click.self="showWa = false">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-2">
        <div class="flex items-center justify-between">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Enviar por WhatsApp</h2>
          <button type="button" class="text-slate-400" @click="showWa = false"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <p v-if="!cliente.telefono" class="text-xs text-amber-600 bg-amber-50 dark:bg-amber-900/20 rounded-lg p-2">
          Este cliente no tiene teléfono cargado.
        </p>
        <button type="button" class="w-full text-left px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-700 dark:text-slate-200" @click="enviarWa('habituales')">💬 Mis habituales con precios</button>
        <button type="button" class="w-full text-left px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-700 dark:text-slate-200" @click="enviarWa('saludo')">👋 Saludo rápido</button>
        <div v-if="ofertas.length" class="space-y-1">
          <p class="text-[11px] font-semibold text-slate-500">🏷 Una promo puntual</p>
          <select v-model="promoSeleccionada" class="w-full px-2 py-2 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200">
            <option value="">Elegir promo…</option>
            <option v-for="o in ofertas" :key="o.id" :value="o.id">{{ o.producto_nombre }} · {{ o.texto }}</option>
          </select>
          <button type="button" class="w-full py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold disabled:opacity-50" :disabled="!promoSeleccionada" @click="enviarWa('promo')">Enviar promo</button>
        </div>
        <p v-if="waMensajeError" class="text-[11px] text-amber-600">{{ waMensajeError }}</p>
      </div>
    </div>

    <!-- No compró -->
    <div v-if="showNoCompro" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">¿Por qué no compró?</h2>
        <select v-model="motivoNoCompra" class="w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
          <option value="sin_plata">Sin plata</option>
          <option value="sin_espacio">Sin espacio</option>
          <option value="precio_alto">Precio alto</option>
          <option value="cerrado">Cerrado</option>
          <option value="ausente">Ausente</option>
          <option value="otro">Otro</option>
        </select>
        <textarea v-model="motivoTexto" rows="2" placeholder="Detalle (opcional)" class="w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"></textarea>
        <div class="flex gap-2">
          <button type="button" class="flex-1 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-600 dark:text-slate-300" @click="showNoCompro = false">Cancelar</button>
          <button type="button" class="flex-1 py-2 rounded-lg bg-amber-600 text-white text-sm font-bold" @click="registrarNoCompro">Registrar</button>
        </div>
      </div>
    </div>

    <!-- Warnings -->
    <div v-if="showWarnings" class="fixed inset-0 z-40 bg-black/50 flex items-end sm:items-center justify-center p-2">
      <div class="w-full max-w-md bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
        <div class="flex items-center gap-2 text-amber-600"><i class="fa-solid fa-triangle-exclamation"></i><h2 class="font-bold text-sm">Revisar antes de confirmar</h2></div>
        <ul class="space-y-1.5 max-h-[40vh] overflow-y-auto">
          <li v-for="(w, i) in warnings" :key="i" class="text-xs text-slate-600 dark:text-slate-300 rounded-lg bg-amber-50 dark:bg-amber-900/20 p-2">{{ w }}</li>
        </ul>
        <div class="flex gap-2">
          <button type="button" class="flex-1 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-semibold text-slate-600 dark:text-slate-300" @click="showWarnings = false">Volver</button>
          <button type="button" class="flex-1 py-2 rounded-lg bg-emerald-600 text-white text-sm font-bold" :disabled="confirmando" @click="doConfirmar">Confirmar igual</button>
        </div>
      </div>
    </div>

    <!-- Éxito -->
    <div v-if="pedidoConfirmado" class="fixed inset-0 z-40 bg-black/50 flex items-center justify-center p-4">
      <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-2xl p-6 text-center space-y-3">
        <i class="fa-solid fa-circle-check text-4xl text-emerald-500"></i>
        <p class="font-bold text-slate-800 dark:text-slate-100">Pedido confirmado</p>
        <button type="button" class="px-4 py-2 rounded-lg bg-brand-600 text-white text-sm font-semibold" @click="nuevoPedido">Tomar otro pedido</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { useAuthStore } from '@/stores/auth'
import { formatCurrency as fc } from '@/composables/useUtils'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()
const auth = useAuthStore()

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const chips = [
  { key: 'habitual', label: '🔥 Habitual' },
  { key: 'todo', label: '📋 Todo' },
  { key: 'promos', label: '🏷 Promos' },
  { key: 'carrito', label: '🛒 Carrito' },
]

const cliente = ref(null)
const clientes = ref([])
const busquedaCliente = ref('')
const pedido = ref(null)
const condicionPago = ref('CONTRA_ENTREGA')
const chip = ref('habitual')
const habitual = ref([])
const catalogo = ref([])
const ofertas = ref([])
const searchProducto = ref('')
const cargandoHabitual = ref(false)
const confirmando = ref(false)
const showCarrito = ref(false)
const showWa = ref(false)
const showDetalle = ref(false)
const showNoCompro = ref(false)
const showWarnings = ref(false)
const warnings = ref([])
const pedidoConfirmado = ref(false)
const detalleProducto = ref(null)
const detalleCantidad = ref(1)
const detalleUnidad = ref('unidad')
const promoSeleccionada = ref('')
const waMensajeError = ref('')
const motivoNoCompra = ref('sin_plata')
const motivoTexto = ref('')

const itemsCarrito = computed(() => pedido.value?.items || [])
const diaVisita = computed(() => cliente.value?.dia_visita != null ? DIAS[cliente.value.dia_visita] : '')

const semaforo = computed(() => {
  const c = cliente.value
  if (!c || !c.limite_credito || c.limite_credito <= 0) return ''
  const ratio = (c.saldo_cta_corriente || 0) / c.limite_credito
  if (ratio > 0.9) return 'bg-red-500'
  if (ratio >= 0.5) return 'bg-amber-400'
  return 'bg-emerald-500'
})

const clientesFiltrados = computed(() => {
  const q = busquedaCliente.value.trim().toLowerCase()
  if (!q) return clientes.value
  return clientes.value.filter(c =>
    String(c.codigo_cliente || '').toLowerCase().includes(q) ||
    (c.nombre || '').toLowerCase().includes(q) ||
    String(c.numero_documento || '').toLowerCase().includes(q)
  )
})

const ofertaIds = computed(() => new Set(ofertas.value.map(o => o.producto_id)))
const productosGrid = computed(() => {
  let lista = catalogo.value
  if (chip.value === 'promos') lista = lista.filter(p => ofertaIds.value.has(p.id))
  const q = searchProducto.value.trim().toLowerCase()
  if (q) {
    lista = lista.filter(p =>
      (p.nombre || '').toLowerCase().includes(q) ||
      (p.marca || '').toLowerCase().includes(q) ||
      (p.codigo_barras || '').toLowerCase().includes(q)
    )
  }
  return lista
})

const gruposCarrito = computed(() => (pedido.value?.descuento_detalle || []).filter(d => d.grupo_id))

function textoOferta(p) {
  return (p?.ofertas || []).map(o => o.texto).join(' · ')
}

function ofertaDe(productoId) {
  return ofertas.value.find(o => o.producto_id === productoId)
}

function colorStock(valor) {
  if (valor == null) return 'text-slate-400'
  if (valor <= 0) return 'text-red-500 font-semibold'
  if (valor < 10) return 'text-amber-500 font-semibold'
  return 'text-slate-500 dark:text-slate-400'
}

function vendeUnidadProducto(p) {
  return p?.venta_unidad !== false
}

function vendeBultoProducto(p) {
  if (p?.venta_bulto === false) return false
  const factor = Number(p?.unidades_por_bulto) || 1
  return factor > 1 || !vendeUnidadProducto(p)
}

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

async function cargarClientes() {
  try {
    const resp = await api.get('/api/clientes', { order_by: 'codigo', page_size: 200 })
    clientes.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los clientes')
  }
}

async function elegirCliente(c) {
  cliente.value = c
  condicionPago.value = c.condicion_pago || 'CONTRA_ENTREGA'
  chip.value = 'habitual'
  habitual.value = []
  catalogo.value = []
  try {
    pedido.value = _obj(await api.post('/api/pedidos', {
      cliente_id: c.id,
      condicion_pago: condicionPago.value,
    }))
  } catch (e) {
    toast.error(e?.message || 'No se pudo crear el pedido')
  }
  await Promise.all([cargarHabitual(), cargarCatalogo(), cargarOfertas()])
}

function cambiarCliente() {
  cliente.value = null
  pedido.value = null
  habitual.value = []
  catalogo.value = []
  busquedaCliente.value = ''
}

async function cargarHabitual() {
  if (!cliente.value) return
  cargandoHabitual.value = true
  try {
    habitual.value = _lista(await api.get(`/api/clientes/${cliente.value.id}/habitual`, { dias: 90 }))
  } catch { habitual.value = [] }
  finally { cargandoHabitual.value = false }
}

async function cargarCatalogo() {
  if (!cliente.value) return
  try {
    const params = { cliente_id: cliente.value.id }
    if (searchProducto.value.trim()) params.search = searchProducto.value.trim()
    catalogo.value = _lista(await api.get('/api/pedidos/catalogo', params))
  } catch (e) {
    toast.error(e?.message || 'No se pudo cargar el catálogo')
  }
}

async function cargarOfertas() {
  try { ofertas.value = _lista(await api.get('/api/ofertas/activas')) }
  catch { ofertas.value = [] }
}

function cambiarChip(key) {
  if (key === 'carrito') { showCarrito.value = true; return }
  chip.value = key
  if (key !== 'habitual' && !catalogo.value.length) cargarCatalogo()
}

async function agregar(productoId, unidad = 'unidad', cantidad = 1) {
  if (!pedido.value) return
  try {
    pedido.value = _obj(await api.post(`/api/pedidos/${pedido.value.id}/items`, {
      producto_id: productoId,
      cantidad,
      unidad_pedido: unidad,
    }))
  } catch (e) {
    toast.error(e?.message || 'No se pudo agregar')
  }
}

async function cambiarCantidad(item, cantidad) {
  if (cantidad <= 0) { await quitar(item); return }
  try {
    pedido.value = _obj(await api.put(`/api/pedidos/items/${item.id}`, { cantidad }))
  } catch (e) {
    toast.error(e?.message || 'No se pudo actualizar')
  }
}

async function quitar(item) {
  try { pedido.value = _obj(await api.delete(`/api/pedidos/items/${item.id}`)) }
  catch (e) { toast.error(e?.message || 'No se pudo quitar') }
}

function abrirDetalle(p) {
  detalleProducto.value = p
  detalleCantidad.value = 1
  detalleUnidad.value = vendeUnidadProducto(p) ? 'unidad' : 'bulto'
  showDetalle.value = true
}

function agregarDesdeDetalle() {
  const id = detalleProducto.value?.id || detalleProducto.value?.producto_id
  if (!id) return
  agregar(id, detalleUnidad.value, detalleCantidad.value)
  showDetalle.value = false
}

async function cambiarCondicion() {
  if (!pedido.value) return
  try {
    pedido.value = _obj(await api.put(`/api/pedidos/${pedido.value.id}`, { condicion_pago: condicionPago.value }))
  } catch (e) { toast.error(e?.message || 'No se pudo cambiar la condición') }
}

function abrirWa() {
  waMensajeError.value = ''
  promoSeleccionada.value = ''
  showWa.value = true
}

async function enviarWa(tipo) {
  waMensajeError.value = ''
  try {
    let resp
    const pid = auth.currentUser?.id
    if (tipo === 'habituales') {
      resp = await api.get(`/api/clientes/${cliente.value.id}/wa/habituales`, { preventista_id: pid })
    } else if (tipo === 'saludo') {
      resp = await api.get(`/api/clientes/${cliente.value.id}/wa/saludo`, { preventista_id: pid })
    } else {
      if (!promoSeleccionada.value) return
      resp = await api.get(`/api/clientes/${cliente.value.id}/wa/promo/${promoSeleccionada.value}`, { preventista_id: pid })
    }
    const data = _obj(resp)
    if (!data?.url) {
      waMensajeError.value = cliente.value.telefono ? 'No se pudo normalizar el teléfono.' : 'Este cliente no tiene teléfono cargado.'
      return
    }
    window.open(data.url, '_blank')
    showWa.value = false
  } catch (e) {
    waMensajeError.value = e?.data?.detail || 'No se pudo armar el mensaje'
  }
}

function _ubicacion() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) { resolve({}); return }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => resolve({}),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    )
  })
}

async function confirmarFlow() {
  if (!pedido.value) return
  confirmando.value = true
  try {
    const resp = await api.get(`/api/pedidos/${pedido.value.id}/previsualizar`)
    warnings.value = _obj(resp)?.warnings || []
    if (warnings.value.length) showWarnings.value = true
    else await doConfirmar()
  } catch (e) {
    toast.error(e?.message || 'No se pudo previsualizar')
  } finally { confirmando.value = false }
}

async function doConfirmar() {
  confirmando.value = true
  try {
    const coords = await _ubicacion()
    const resp = _obj(await api.post(`/api/pedidos/${pedido.value.id}/confirmar`, coords))
    pedido.value = resp?.pedido || pedido.value
    showWarnings.value = false
    showCarrito.value = false
    pedidoConfirmado.value = true
    toast.success(`Pedido ${pedido.value.numero} confirmado`)
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo confirmar el pedido')
  } finally { confirmando.value = false }
}

async function registrarNoCompro() {
  try {
    const coords = await _ubicacion()
    await api.post('/api/pedidos/visitas', {
      cliente_id: cliente.value.id,
      resultado: 'NO_COMPRO',
      motivo_no_compra: [motivoNoCompra.value, motivoTexto.value].filter(Boolean).join(': '),
      ...coords,
    })
    if (pedido.value) { try { await api.post(`/api/pedidos/${pedido.value.id}/anular`, { motivo: 'no compró' }) } catch { /* noop */ } }
    toast.success('Visita registrada')
    showNoCompro.value = false
    router.push('/clientes')
  } catch (e) {
    toast.error(e?.message || 'No se pudo registrar la visita')
  }
}

function nuevoPedido() {
  pedidoConfirmado.value = false
  cliente.value = null
  pedido.value = null
  habitual.value = []
  catalogo.value = []
  cargarClientes()
}

function volver() { router.back() }

onMounted(async () => {
  const clienteId = route.query.cliente_id
  if (clienteId) {
    try {
      const c = _obj(await api.get(`/api/clientes/${clienteId}`))
      await cargarOfertas()
      await elegirCliente(c)
      return
    } catch { toast.warning('No se pudo cargar el cliente indicado') }
  }
  await Promise.all([cargarClientes(), cargarOfertas()])
})
</script>
