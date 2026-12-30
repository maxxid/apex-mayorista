<template>
  <div class="max-w-3xl mx-auto pb-24">
    <div class="flex items-center gap-2 mb-2">
      <button type="button" aria-label="Abrir menú" class="md:hidden w-11 h-11 shrink-0 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 flex items-center justify-center" @click="abrirMenu">
        <i class="fa-solid fa-bars text-lg"></i>
      </button>
      <button type="button" aria-label="Volver" class="hidden md:flex w-9 h-9 shrink-0 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-500 items-center justify-center" @click="volver">
        <i class="fa-solid fa-arrow-left"></i>
      </button>
      <h1 class="text-lg font-bold text-slate-900 dark:text-white truncate">Nuevo pedido</h1>
      <span v-if="pedido" class="ml-auto text-[11px] text-slate-400 font-mono-data">{{ pedido.numero }}</span>
    </div>

    <!-- Estado offline / preparación de cartera -->
    <div class="mb-2 space-y-1.5">
      <div v-if="!offline.online" role="status" class="flex items-start gap-2 rounded-xl border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/20 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
        <i class="fa-solid fa-plug-circle-xmark mt-0.5"></i>
        <span class="flex-1">Sin conexión: usás la cartera y los catálogos descargados. Los pedidos se guardan en el teléfono y se envían al volver la señal.</span>
      </div>
      <div class="flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-3 py-2">
        <i class="fa-solid fa-cloud-arrow-down text-brand-600 dark:text-brand-400 text-xs"></i>
        <span class="min-w-0 flex-1 text-[11px] text-slate-500 dark:text-slate-400 truncate">
          <template v-if="offline.preparandoOffline">{{ offline.offlineProgress || 'Preparando offline…' }}</template>
          <template v-else-if="offline.offlineMeta?.preparedAt">Offline listo: {{ offlinePreparadoTexto }}</template>
          <template v-else>Prepará la cartera y los catálogos para salir sin señal</template>
        </span>
        <button
          type="button"
          class="shrink-0 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-[11px] font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
          :disabled="!offline.online || offline.preparandoOffline"
          @click="prepararOffline"
        >
          <i :class="offline.preparandoOffline ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-download'"></i>
          {{ offline.preparandoOffline ? 'Preparando…' : (offline.offlineMeta?.preparedAt ? 'Actualizar' : 'Preparar offline') }}
        </button>
      </div>
      <div v-if="offline.pendientesCount" class="rounded-xl border border-amber-200 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-900/10 px-3 py-2 text-xs text-amber-900 dark:text-amber-100 space-y-1">
        <div class="flex items-center gap-2">
          <i class="fa-solid fa-clock-rotate-left text-amber-500"></i>
          <span class="min-w-0 flex-1 font-semibold">{{ offline.pendientesCount }} pendiente(s) de enviar</span>
          <button
            type="button"
            class="shrink-0 underline font-bold disabled:opacity-50"
            :disabled="!offline.online || offline.sincronizando"
            @click="sincronizarPendientes"
          >{{ offline.sincronizando ? 'Sincronizando…' : 'Sincronizar' }}</button>
        </div>
        <div v-for="op in offline.cola" :key="op.id" class="rounded-lg bg-white/60 dark:bg-slate-900/40 px-2 py-1.5">
          <div class="flex items-center gap-2">
            <span class="min-w-0 flex-1 truncate">
              {{ op.tipo === 'visita' ? 'Visita sin compra' : `Pedido ${op.numero_local}` }} · {{ op.cliente_nombre || 'Cliente' }}
            </span>
            <span v-if="op.tipo === 'pedido'" class="font-mono-data font-semibold">{{ fc(op.total) }}</span>
            <template v-if="op.estado === 'error'">
              <template v-if="confirmarDescarteId === op.id">
                <button type="button" class="text-rose-600 dark:text-rose-300 font-bold underline" @click="descartarPendiente(op.id)">Sí, descartar</button>
                <button type="button" class="underline" @click="confirmarDescarteId = null">No</button>
              </template>
              <button v-else type="button" class="text-rose-600 dark:text-rose-300 underline" @click="confirmarDescarteId = op.id">Descartar</button>
            </template>
          </div>
          <p v-if="op.estado === 'error' && op.error" class="text-[10px] text-rose-600 dark:text-rose-300 mt-0.5">{{ op.error }}</p>
        </div>
      </div>
    </div>

    <!-- Selector de cliente -->
    <div v-if="!cliente" class="space-y-2">
      <BuscadorPedido v-model="busquedaCliente" placeholder="Buscar por código, nombre, dirección, zona o documento" />
      <div class="flex items-center gap-2">
        <div class="relative flex-1 min-w-0">
          <select
            v-model="filtroZona"
            aria-label="Filtrar por zona"
            class="w-full h-11 appearance-none pl-3 pr-9 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 outline-none focus:border-brand-500"
          >
            <option value="">Todas las zonas</option>
            <option v-for="z in zonasClientes" :key="z.id" :value="z.id">{{ z.nombre }}</option>
            <option v-if="haySinZona" value="sin_zona">Sin zona</option>
          </select>
          <i class="fa-solid fa-chevron-down absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 text-[10px] pointer-events-none"></i>
        </div>
        <button
          v-if="visitaHoy"
          type="button"
          class="shrink-0 h-11 px-3 rounded-xl text-xs font-bold border transition"
          :class="soloHoy ? 'bg-brand-600 border-brand-600 text-white' : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
          :aria-pressed="soloHoy"
          @click="soloHoy = !soloHoy"
        >Visita de hoy ({{ visitaHoy }})</button>
      </div>
      <ClientesPorVisita
        class="max-h-[75vh]"
        :visitados="clientesPorVisita.visitados.length"
        :pendientes="clientesPorVisita.pendientes.length"
        :buscando="!!busquedaCliente.trim()"
        :cargando="cargandoClientes"
      >
        <template #default="{ grupo }">
          <button
            v-for="c in clientesPorVisita[grupo]"
            :key="c.id"
            type="button"
            class="w-full flex items-center gap-3 px-3 py-2.5 text-left border-b border-slate-100 dark:border-slate-800 last:border-b-0 active:bg-slate-50 dark:active:bg-slate-800"
            @click="elegirCliente(c)"
          >
            <span class="font-mono-data font-bold text-sm text-brand-600 dark:text-brand-400 w-14 shrink-0">{{ c.codigo_cliente }}</span>
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-medium text-slate-800 dark:text-slate-100 truncate">{{ c.nombre }}</span>
              <span class="block text-[11px] text-slate-400 truncate">{{ c.zona_nombre || 'Sin zona' }}<template v-if="c.direccion"> · {{ c.direccion }}</template></span>
              <span v-if="grupo === 'visitados'" class="block text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">{{ textoVisita(c) }}</span>
              <span v-if="sinTerminar[c.id]" class="block text-[11px] font-semibold text-amber-700 dark:text-amber-300">Pedido sin confirmar · {{ fc(sinTerminar[c.id].total) }}</span>
            </span>
            <i class="fa-solid fa-chevron-right text-slate-300 text-xs"></i>
          </button>
          <p v-if="!clientesPorVisita[grupo].length" class="px-3 py-8 text-center text-xs text-slate-400">{{ textoSinClientes(grupo) }}</p>
        </template>
      </ClientesPorVisita>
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

        <p v-if="avisoRetomado" class="mt-1.5 rounded-xl bg-amber-50 dark:bg-amber-900/20 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">{{ avisoRetomado }}</p>
        <div v-if="pendienteEntrega" class="mt-1.5 rounded-xl bg-sky-50 dark:bg-sky-900/20 px-3 py-2 text-xs text-sky-800 dark:text-sky-200 flex items-center gap-2">
          <span class="flex-1">Ya tiene el pedido {{ pendienteEntrega.numero }} sin entregar, por {{ fc(pendienteEntrega.total) }}.</span>
          <button v-if="pendienteEntrega.estado === 'CONFIRMADO' && !itemsCarrito.length" type="button" class="font-bold underline shrink-0" :disabled="guardando" @click="modificarPendiente">Modificarlo</button>
        </div>

        <!-- Chips + buscador -->
        <div class="flex items-center gap-1.5">
        <div class="flex gap-1.5 overflow-x-auto py-2 flex-1 min-w-0">
          <button
            v-for="ch in chips"
            :key="ch.key"
            type="button"
            class="shrink-0 px-3 py-1.5 rounded-full text-xs font-bold border transition"
            :class="chip === ch.key ? 'bg-brand-600 border-brand-600 text-white' : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
            @click="cambiarChip(ch.key)"
          >{{ ch.label }}<span v-if="ch.key === 'carrito'" class="ml-1">{{ itemsCarrito.length }}</span></button>
        </div>
          <button
            type="button"
            class="shrink-0 h-10 min-w-10 px-2.5 flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold text-slate-600 dark:text-slate-300"
            :aria-label="enLista ? 'Ver en grilla' : 'Ver en lista'"
            :title="enLista ? 'Ver en grilla' : 'Ver en lista'"
            @click="cambiarVista"
          ><i :class="enLista ? 'fa-solid fa-table-cells' : 'fa-solid fa-list'"></i><span class="hidden sm:inline">{{ enLista ? 'Grilla' : 'Lista' }}</span></button>
        </div>
        <BuscadorPedido v-if="chip !== 'habitual'" v-model="searchProducto" class="mb-1" placeholder="Buscar producto, marca o código" calculadora />
      </div>

      <!-- Habitual -->
      <div v-if="chip === 'habitual'" class="space-y-2">
        <div v-if="!habitual.length && !cargandoHabitual" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-6 text-center">
          <p class="text-sm text-slate-500">Este cliente no tiene historial.</p>
          <button type="button" class="mt-2 text-brand-600 text-xs font-bold" @click="cambiarChip('todo')">Buscar en Todo</button>
        </div>
        <template v-if="enLista">
          <ProductoFila
            v-for="p in habitualFilas"
            :key="p.id"
            v-bind="datosFila(p)"
            @agregar="(prod, unidad) => agregar(prod.id, unidad)"
            @restar="restar"
            @cantidad="escribirEnLista"
            @detalle="abrirDetalle"
          />
        </template>
        <template v-else>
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
        </template>
      </div>

      <!-- Todo / Promos en lista -->
      <div v-else-if="enLista" class="space-y-1.5">
        <ProductoFila
          v-for="p in productosGrid"
          :key="p.id"
          v-bind="datosFila(p)"
          @agregar="(prod, unidad) => agregar(prod.id, unidad)"
          @restar="restar"
          @cantidad="escribirEnLista"
          @detalle="abrirDetalle"
        />
        <p v-if="!productosGrid.length" class="text-center text-xs text-slate-400 py-10">{{ cargandoCatalogo ? 'Cargando productos…' : 'Sin productos.' }}</p>
      </div>

      <!-- Todo / Promos en grilla -->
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
        <p v-if="!productosGrid.length" class="col-span-2 sm:col-span-3 lg:col-span-4 text-center text-xs text-slate-400 py-10">{{ cargandoCatalogo ? 'Cargando productos…' : 'Sin productos.' }}</p>
      </div>

      <!-- No compró -->
      <button type="button" class="w-full mt-3 py-2 rounded-xl border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-xs font-semibold bg-amber-50 dark:bg-amber-900/20" @click="showNoCompro = true">
        El cliente no compró hoy
      </button>

      <!-- Barra inferior fija -->
      <div class="fixed bottom-0 left-0 right-0 z-30 bg-white/95 dark:bg-slate-900/95 border-t border-slate-200 dark:border-slate-800 px-3 py-2">
        <div class="max-w-3xl mx-auto flex items-center gap-2">
          <button type="button" class="min-w-0 flex-1 text-left" @click="showCarrito = true">
            <span class="block text-[10px] text-slate-400 uppercase">🛒 {{ itemsCarrito.length }} ítems · ver carrito<template v-if="guardando"> · guardando…</template></span>
            <span class="block text-lg font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(pedido?.total) }}</span>
          </button>
          <button
            type="button"
            class="px-4 py-3 rounded-xl bg-emerald-600 text-white text-sm font-bold disabled:opacity-50"
            :disabled="!itemsCarrito.length || confirmando || guardando"
            @click="confirmarFlow"
          >
            <i :class="confirmando ? 'fa-solid fa-circle-notch animate-spin' : (!offline.online ? 'fa-solid fa-cloud-arrow-down' : 'fa-solid fa-arrow-right')"></i>
            {{ !offline.online ? 'Guardar sin conexión' : 'Confirmar' }}
          </button>
        </div>
      </div>
    </template>

    <!-- Carrito -->
    <Transition name="hoja" :duration="{ enter: 300, leave: 200 }">
      <CarritoPedido
        v-if="showCarrito"
        :cliente-nombre="cliente?.nombre || ''"
        :pedido="pedido"
        :items="lineasCarrito"
        :grupos="gruposCarrito"
        :fecha="fechaEntrega"
        :hoy="hoyLocal()"
        :nota="nota"
        :condicion="condicionPago"
        :guardando="guardando"
        :confirmando="confirmando"
        :sin-conexion="!offline.online"
        @cerrar="showCarrito = false"
        @sumar="sumar"
        @cantidad="escribirCantidad"
        @quitar="quitar"
        @vaciar="vaciarCarrito"
        @confirmar="confirmarFlow"
        @fecha="fijarEntrega"
        @nota="escribirNota"
        @condicion="(c) => { condicionPago = c; cambiarCondicion() }"
      />
    </Transition>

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
          <input v-model.number="detalleCantidad" type="number" min="1" step="any" inputmode="decimal" aria-label="Cantidad" class="w-16 h-8 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-center font-mono-data font-bold text-sm text-slate-800 dark:text-slate-100" @focus="$event.target.select()" @keyup.enter="agregarDesdeDetalle" />
          <button type="button" class="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-800" @click="detalleCantidad = (Number(detalleCantidad) || 0) + 1">+</button>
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
        <p v-if="itemsCarrito.length" class="text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-900/20 rounded-lg p-2">El carrito tiene {{ fc(pedido?.total) }}. Al registrar se descarta.</p>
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
          <button type="button" class="flex-1 py-2 rounded-lg bg-amber-600 text-white text-sm font-bold disabled:opacity-50" :disabled="confirmando" @click="registrarNoCompro">Registrar</button>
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
        <i class="fa-solid text-4xl" :class="pedidoOffline ? 'fa-cloud-arrow-down text-amber-500' : 'fa-circle-check text-emerald-500'"></i>
        <p class="font-bold text-slate-800 dark:text-slate-100">{{ pedidoOffline ? 'Pedido guardado sin conexión' : `Pedido ${pedido?.numero} confirmado` }}</p>
        <p class="text-sm text-slate-500 dark:text-slate-400">{{ cliente?.nombre }} · {{ fc(pedido?.total) }}</p>
        <p v-if="pedidoOffline" class="text-xs text-amber-700 dark:text-amber-300">
          Número provisional {{ pedido?.numero }}. Se envía solo cuando vuelva la señal.
        </p>
        <button type="button" class="px-4 py-2 rounded-lg bg-brand-600 text-white text-sm font-semibold" @click="nuevoPedido">Tomar otro pedido</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, inject, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api, { esErrorDeRed } from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { useAuthStore } from '@/stores/auth'
import { usePedidoNuevoStore, lineaDesdeProducto, recalcularPedidoLocal, claveListaCliente, codigoOffline, nuevaKey } from '@/stores/pedidoNuevo'
import { formatCurrency as fc } from '@/composables/useUtils'
import { confirmar } from '@/composables/useConfirmar'
import ProductoFila from '@/components/pedido/ProductoFila.vue'
import CarritoPedido from '@/components/pedido/CarritoPedido.vue'
import BuscadorPedido from '@/components/pedido/BuscadorPedido.vue'
import ClientesPorVisita from '@/components/ui/ClientesPorVisita.vue'
import { marcarVisita, masRecientePrimero, textoVisita, visitadoEstaSemana } from '@/utils/visitasSemana'
import { coincideProducto, priorizarCodigoInterno } from '@/utils/busquedaProductos'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()
const auth = useAuthStore()
const offline = usePedidoNuevoStore()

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
const soloHoy = ref(false)
const filtroZona = ref('')
const cargandoClientes = ref(false)
const cargandoCatalogo = ref(false)
const sinTerminar = ref({})
const pendienteEntrega = ref(null)
const avisoRetomado = ref('')
const fechaEntrega = ref(hoyLocal())
const nota = ref('')
const pendientes = ref(0)
const guardando = computed(() => pendientes.value > 0)
const modoLocal = ref(false)
const pedidoOffline = ref(false)
const numeroLocal = ref('')
const confirmarDescarteId = ref(null)

const offlinePreparadoTexto = computed(() => {
  const ts = offline.offlineMeta?.preparedAt
  if (!ts) return ''
  try {
    return new Date(ts).toLocaleString('es-AR', {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    })
  } catch { return '' }
})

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

// 0 = lunes, igual que en la ficha del cliente.
const HOY = (new Date().getDay() + 6) % 7
const visitaHoy = computed(() => clientes.value.filter(c => c.dia_visita === HOY).length)
const clientesFiltrados = computed(() => {
  const q = busquedaCliente.value.trim().toLowerCase()
  const base = clientes.value.filter(c =>
    (!soloHoy.value || c.dia_visita === HOY) &&
    (!filtroZona.value || (filtroZona.value === 'sin_zona' ? c.zona_id == null : c.zona_id === filtroZona.value))
  )
  if (!q) return base
  return base.filter(c =>
    String(c.codigo_cliente || '').toLowerCase().includes(q) ||
    (c.nombre || '').toLowerCase().includes(q) ||
    (c.direccion || '').toLowerCase().includes(q) ||
    (c.zona_nombre || '').toLowerCase().includes(q) ||
    String(c.numero_documento || '').toLowerCase().includes(q)
  )
})

const zonasClientes = computed(() => {
  const mapa = new Map()
  for (const c of clientes.value) if (c.zona_id != null) mapa.set(c.zona_id, c.zona_nombre || 'Zona')
  return [...mapa].map(([id, nombre]) => ({ id, nombre })).sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'))
})
const haySinZona = computed(() => clientes.value.some(c => c.zona_id == null))
const clientesPorVisita = computed(() => {
  const visitados = [], pendientes = []
  for (const c of clientesFiltrados.value) (visitadoEstaSemana(c) ? visitados : pendientes).push(c)
  return { visitados: visitados.sort(masRecientePrimero), pendientes }
})
function textoSinClientes(grupo) {
  if (cargandoClientes.value) return 'Cargando clientes…'
  if (busquedaCliente.value.trim() || filtroZona.value || soloHoy.value) return 'No hay clientes que coincidan.'
  return grupo === 'visitados' ? 'Todavía no visitaste clientes esta semana.' : 'No quedan clientes sin visitar esta semana.'
}

const ofertaIds = computed(() => new Set(ofertas.value.map(o => o.producto_id)))
const productosGrid = computed(() => {
  let lista = catalogo.value
  if (chip.value === 'promos') lista = lista.filter(p => ofertaIds.value.has(p.id))
  const q = searchProducto.value.trim()
  if (q) {
    lista = lista.filter(p => coincideProducto(p, q))
    lista = priorizarCodigoInterno(lista, q)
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

// ── Vista de lista ─────────────────────────────────────────────────────
const CLAVE_VISTA = 'apex-pedido-vista'
function leerVista() {
  try { return localStorage.getItem(CLAVE_VISTA) === 'lista' } catch { return false }
}
const enLista = ref(leerVista())
function cambiarVista() {
  enLista.value = !enLista.value
  try { localStorage.setItem(CLAVE_VISTA, enLista.value ? 'lista' : 'grilla') } catch { /* sin almacenamiento */ }
}

const habitualFilas = computed(() => habitual.value.map(p => ({ ...p, id: p.producto_id, nombre: p.producto_nombre })))

// Los toques que todavía no contestó el servidor: la cantidad se ve al instante.
const enCamino = ref({})
function anotar(productoId, unidad, delta) {
  const clave = `${productoId}|${unidad}`
  enCamino.value[clave] = (enCamino.value[clave] || 0) + delta
  return () => { enCamino.value[clave] -= delta }
}

function productoDe(id) {
  return catalogo.value.find(p => p.id === id) || habitual.value.find(p => p.producto_id === id) || null
}

// Los bultos que se combinan se guardan como unidades sueltas (ver agregar_item).
function seCombina(p) { return !!p?.grupo_bulto_id && vendeBultoProducto(p) }
function enLinea(p, unidad, cantidad) {
  return unidad === 'bulto' && seCombina(p)
    ? ['unidad', cantidad * (Number(p.unidades_por_bulto) || 1)]
    : [unidad, cantidad]
}

// Lo que muestra el carrito: cada renglón con los toques que están en camino.
const lineasCarrito = computed(() => itemsCarrito.value
  .map(i => ({
    ...i,
    visible: i.es_bonificacion ? 0 : r2((Number(i.cantidad) || 0) + (enCamino.value[`${i.producto_id}|${i.unidad_pedido}`] || 0)),
  }))
  .filter(i => i.es_bonificacion || i.visible > 0))

const cantidadesPorLinea = computed(() => {
  const suma = { ...enCamino.value }
  for (const i of itemsCarrito.value) {
    if (i.es_bonificacion) continue
    const clave = `${i.producto_id}|${i.unidad_pedido}`
    suma[clave] = (suma[clave] || 0) + (Number(i.cantidad) || 0)
  }
  return suma
})

function cantidadesDe(p) {
  const unidades = Math.max(0, r2(cantidadesPorLinea.value[`${p.id}|unidad`]))
  const bultos = Math.max(0, r2(cantidadesPorLinea.value[`${p.id}|bulto`]))
  if (!seCombina(p)) return { unidades, bultos }
  // Se guardó todo en unidades: se muestra como bultos completos más sueltas.
  const factor = Number(p.unidades_por_bulto) || 1
  if (!vendeUnidadProducto(p)) return { unidades: 0, bultos: r2(bultos + unidades / factor) }
  const completos = Math.floor(unidades / factor)
  return { unidades: r2(unidades - completos * factor), bultos: r2(bultos + completos) }
}

function datosFila(p) {
  return {
    producto: p,
    ...cantidadesDe(p),
    vendeUnidad: vendeUnidadProducto(p),
    vendeBulto: vendeBultoProducto(p),
    promo: textoOferta(p),
  }
}

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

// Se entrega en el día salvo que se elija otra fecha; una ya vencida pasa a hoy.
function entregaVigente(fecha) {
  const dia = String(fecha || '').slice(0, 10)
  const hoy = hoyLocal()
  return dia > hoy ? dia : hoy
}

function hoyLocal() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

// Los cambios se mandan de a uno y en orden: con toques rápidos, dos pedidos al
// servidor a la vez se pisaban la cantidad.
let cola = Promise.resolve()
function enFila(tarea, mensajeError) {
  pendientes.value++
  const turno = cola.then(tarea).then(() => true, (e) => {
    toast.error(e?.message || mensajeError)
    return false
  })
  cola = turno.finally(() => { pendientes.value-- })
  return turno
}

async function cargarClientes() {
  cargandoClientes.value = true
  try {
    if (offline.online) {
      try {
        const params = { order_by: 'codigo', page_size: 1000 }
        let lista = []
        for (let page = 1; page <= 20; page++) {
          const resp = await api.getFull('/api/clientes', { ...params, page })
          lista = lista.concat(resp?.data || [])
          if (!resp?.data?.length || lista.length >= (resp?.total || 0)) break
        }
        clientes.value = lista
        await offline.cachearClientes(lista)
      } catch (e) {
        if (!esErrorDeRed(e)) throw e
        offline.marcarSinRed()
        const cache = await offline.leerClientesCache()
        clientes.value = cache
        if (!cache.length) toast.warning('Sin conexión y sin cartera descargada. Conectate y tocá "Preparar offline".')
      }
    } else {
      const cache = await offline.leerClientesCache()
      clientes.value = cache
      if (!cache.length) toast.warning('Sin conexión y sin cartera descargada. Conectate y tocá "Preparar offline".')
    }
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los clientes')
  } finally { cargandoClientes.value = false }
  await cargarSinTerminar()
}

function esMio(p) { return p.preventista_id === auth.currentUser?.id }

function borradoresLocalesMapa() {
  const mapa = {}
  for (const [clienteId, draft] of Object.entries(offline.borradores || {})) {
    const p = draft?.pedido
    if (p && Array.isArray(p.items) && p.items.some(i => !i.es_bonificacion) && (Number(p.total) || 0) > 0) {
      mapa[clienteId] = { ...p, id: p.id || null, cliente_id: Number(clienteId) }
    }
  }
  return mapa
}

async function cargarSinTerminar() {
  if (!offline.online) {
    sinTerminar.value = borradoresLocalesMapa()
    return
  }
  try {
    const mapa = {}
    for (const p of _lista(await api.get('/api/pedidos', { estado: 'BORRADOR', page_size: 200 }))) {
      if (esMio(p) && p.total > 0 && !mapa[p.cliente_id]) mapa[p.cliente_id] = p
    }
    for (const [clienteId, p] of Object.entries(borradoresLocalesMapa())) {
      if (!mapa[clienteId]) mapa[clienteId] = p
    }
    sinTerminar.value = mapa
  } catch (e) {
    if (esErrorDeRed(e)) offline.marcarSinRed()
    sinTerminar.value = borradoresLocalesMapa()
  }
}

function r2(valor) {
  return Math.round(((Number(valor) || 0) + Number.EPSILON) * 100) / 100
}

function tomarPedido(p) {
  pedido.value = p
  if (p?.condicion_pago) condicionPago.value = p.condicion_pago
  fechaEntrega.value = entregaVigente(p?.fecha_entrega)
  nota.value = p?.observaciones || ''
}

function limpiarPedido() {
  pedido.value = null
  pendienteEntrega.value = null
  avisoRetomado.value = ''
  fechaEntrega.value = hoyLocal()
  nota.value = ''
  habitual.value = []
  catalogo.value = []
  searchProducto.value = ''
  modoLocal.value = false
  numeroLocal.value = ''
  pedidoOffline.value = false
}

function claveCatalogoDe(c) {
  return claveListaCliente(c)
}

function guardarBorradorLocal() {
  if (cliente.value?.id == null || !pedido.value || !modoLocal.value) return
  offline.guardarBorrador(cliente.value.id, {
    cliente_id: cliente.value.id,
    numero_local: pedido.value.numero_local || numeroLocal.value,
    pedido: JSON.parse(JSON.stringify(pedido.value)),
    savedAt: Date.now(),
  })
}

function borrarBorradorLocal() {
  if (cliente.value?.id != null) offline.borrarBorrador(cliente.value.id)
}

function crearPedidoLocalVacio() {
  const num = numeroLocal.value || codigoOffline()
  numeroLocal.value = num
  pedido.value = {
    id: null,
    server_id: null,
    numero_local: num,
    numero: num,
    es_local: true,
    cliente_id: cliente.value?.id,
    condicion_pago: condicionPago.value,
    fecha_entrega: fechaEntrega.value || null,
    observaciones: nota.value || null,
    items: [],
    subtotal: 0,
    descuento: 0,
    total: 0,
    descuento_detalle: [],
  }
}

function pasarALocal() {
  if (modoLocal.value) return
  modoLocal.value = true
  const base = pedido.value
  const num = numeroLocal.value || codigoOffline()
  numeroLocal.value = num
  if (!base) return
  const lineas = []
  for (const it of base.items || []) {
    if (it.es_bonificacion) continue
    const prod = catalogo.value.find(p => p.id === it.producto_id) || {}
    const linea = lineaDesdeProducto(
      { ...prod, id: it.producto_id, nombre: it.producto_nombre || prod.nombre || 'Producto' },
      it.unidad_pedido || 'unidad',
      Number(it.cantidad) || 0,
      { precio_unitario: it.precio_unitario, id: it.id },
    )
    if (linea) lineas.push(linea)
  }
  pedido.value = {
    ...base,
    id: null,
    server_id: base.id || null,
    numero_local: num,
    numero: num,
    es_local: true,
    items: lineas,
  }
  recalcularPedidoLocal(pedido.value)
  guardarBorradorLocal()
}

function asegurarPedidoLocal() {
  if (modoLocal.value && pedido.value?.es_local) return pedido.value
  if (pedido.value && !pedido.value.es_local) {
    pasarALocal()
    return pedido.value
  }
  modoLocal.value = true
  crearPedidoLocalVacio()
  return pedido.value
}

function agregarLocal(productoId, unidad, cantidad) {
  const prod = catalogo.value.find(p => p.id === productoId)
  if (!prod) {
    toast.warning('Producto no disponible sin conexión')
    return false
  }
  const nueva = lineaDesdeProducto(prod, unidad, cantidad)
  if (!nueva) return false
  if (!(Number(nueva.precio_unitario) > 0)) {
    toast.warning(`${prod.nombre} no tiene precio cargado`)
    return false
  }
  const p = asegurarPedidoLocal()
  const existente = p.items.find(i => !i.es_bonificacion && i.producto_id === productoId && i.unidad === nueva.unidad)
  if (existente) existente.cantidad = r2(Number(existente.cantidad) + Number(nueva.cantidad))
  else p.items.push(nueva)
  recalcularPedidoLocal(p)
  guardarBorradorLocal()
  return true
}

function fijarCantidadLocal(itemId, calcular) {
  const p = pedido.value
  if (!p || !modoLocal.value) return false
  const idx = p.items.findIndex(i => i.id === itemId && !i.es_bonificacion)
  if (idx === -1) return false
  const actual = p.items[idx]
  const cantidad = calcular(Number(actual.cantidad))
  if (cantidad > 0) actual.cantidad = r2(cantidad)
  else p.items.splice(idx, 1)
  recalcularPedidoLocal(p)
  guardarBorradorLocal()
  return true
}

function guardarDatosLocal(datos) {
  if (!pedido.value) return
  if ('condicion_pago' in datos) {
    pedido.value.condicion_pago = datos.condicion_pago
    if (datos.condicion_pago) condicionPago.value = datos.condicion_pago
  }
  if ('fecha_entrega' in datos) {
    pedido.value.fecha_entrega = datos.fecha_entrega || null
    fechaEntrega.value = entregaVigente(datos.fecha_entrega)
  }
  if ('observaciones' in datos) {
    pedido.value.observaciones = datos.observaciones || null
    nota.value = datos.observaciones || ''
  }
  guardarBorradorLocal()
}

function retomarPedidoLocal(c, draft = null) {
  modoLocal.value = true
  const p = draft?.pedido
  if (!p) return
  const num = draft?.numero_local || p.numero_local || codigoOffline()
  numeroLocal.value = num
  pedido.value = recalcularPedidoLocal({
    ...p,
    id: null,
    numero_local: num,
    numero: num,
    es_local: true,
  })
  if (pedido.value.condicion_pago) condicionPago.value = pedido.value.condicion_pago
  fechaEntrega.value = entregaVigente(pedido.value.fecha_entrega)
  nota.value = pedido.value.observaciones || ''
  avisoRetomado.value = 'Seguís un pedido guardado en el teléfono. Se envía al confirmar y recuperar la señal.'
}

// El pedido no se crea al elegir el cliente sino con el primer producto: así
// mirar la ficha no deja pedidos vacíos en Nuevos.
async function elegirCliente(c, abierto = null) {
  await cola
  limpiarPedido()
  cliente.value = c
  condicionPago.value = c.condicion_pago || 'CONTRA_ENTREGA'
  chip.value = 'habitual'
  await Promise.all([retomarPedido(c, abierto), cargarHabitual(), cargarCatalogo(), cargarOfertas()])
}

async function retomarPedido(c, abierto) {
  if (!abierto) {
    const draft = offline.leerBorrador(c.id)
    if (draft?.pedido?.items?.length) {
      retomarPedidoLocal(c, draft)
      return
    }
  }
  if (!offline.online) {
    retomarPedidoLocal(c, offline.leerBorrador(c.id))
    return
  }
  try {
    const previos = _lista(await api.get('/api/pedidos', { cliente_id: c.id, page_size: 50 }))
    if (cliente.value?.id !== c.id) return
    const elegido = abierto || previos.find(p => p.estado === 'BORRADOR' && esMio(p))
    pendienteEntrega.value = previos.find(p =>
      ['CONFIRMADO', 'PREPARADO', 'EN_RUTA', 'REPROGRAMADO'].includes(p.estado) && p.id !== elegido?.id) || null
    if (!elegido) return
    const completo = abierto || _obj(await api.get(`/api/pedidos/${elegido.id}`))
    if (cliente.value?.id !== c.id || pedido.value) return
    tomarPedido(completo)
    if (completo.items?.length) {
      const dia = new Date(`${completo.fecha_pedido}`.replace(/(Z|[+-]\d\d:\d\d)?$/, m => m || 'Z'))
      const deHoy = dia.toDateString() === new Date().toDateString()
      avisoRetomado.value = `Seguís el pedido ${completo.numero}, que todavía no está confirmado.`
        + (deHoy ? '' : ` Es del ${dia.toLocaleDateString('es-AR')}: mantiene los precios de ese día.`)
    }
  } catch (e) {
    if (esErrorDeRed(e)) {
      offline.marcarSinRed()
      retomarPedidoLocal(c, offline.leerBorrador(c.id))
      return
    }
    toast.error(e?.message || 'No se pudieron revisar los pedidos de este cliente')
  }
}

async function modificarPendiente() {
  const p = pendienteEntrega.value
  if (!p) return
  await enFila(async () => {
    try {
      const abierto = _obj(await api.post(`/api/pedidos/${p.id}/reabrir`))
      tomarPedido(abierto)
      pendienteEntrega.value = null
      avisoRetomado.value = `Estás modificando el pedido ${abierto.numero}. Confirmalo de nuevo al terminar.`
    } catch (e) {
      if (esErrorDeRed(e)) offline.marcarSinRed()
      throw e
    }
  }, 'No se pudo abrir el pedido')
}

async function cambiarCliente() {
  await cola
  if (itemsCarrito.value.length) {
    if (modoLocal.value) toast.info('El pedido quedó guardado en el teléfono sin confirmar')
    else toast.info(`El pedido ${pedido.value.numero} quedó guardado sin confirmar`)
  }
  cliente.value = null
  limpiarPedido()
  busquedaCliente.value = ''
  if (clientes.value.length) cargarSinTerminar()
  else cargarClientes()
}

async function cargarHabitual() {
  const c = cliente.value
  if (!c) return
  cargandoHabitual.value = true
  try {
    if (!offline.online) {
      habitual.value = await offline.leerHabitualCache(c.id)
      return
    }
    try {
      const filas = _lista(await api.get(`/api/clientes/${c.id}/habitual`, { dias: 90 }))
      if (cliente.value?.id !== c.id) return
      habitual.value = filas
      await offline.cachearHabitual(c.id, filas)
    } catch (e) {
      if (!esErrorDeRed(e)) { habitual.value = []; return }
      offline.marcarSinRed()
      habitual.value = await offline.leerHabitualCache(c.id)
    }
  } finally { cargandoHabitual.value = false }
}

async function cargarCatalogo() {
  const c = cliente.value
  if (!c) return
  cargandoCatalogo.value = true
  const clave = claveCatalogoDe(c)
  try {
    if (!offline.online) {
      const cache = await offline.leerCatalogoCache(clave)
      if (cliente.value?.id !== c.id) return
      catalogo.value = cache?.rows || []
      if (!catalogo.value.length) toast.warning('Sin catálogo descargado para este cliente. Conectate y prepará offline.')
      return
    }
    try {
      // El servidor entrega hasta 200 por vez; se busca sobre el catálogo entero.
      let lista = []
      for (let page = 1; page <= 50; page++) {
        const resp = await api.getFull('/api/pedidos/catalogo', { cliente_id: c.id, page, page_size: 200 })
        lista = lista.concat(resp?.data || [])
        if (cliente.value?.id !== c.id) return
        if (!resp?.data?.length || lista.length >= (resp?.total || 0)) break
      }
      catalogo.value = lista
      await offline.cachearCatalogo(clave, lista)
    } catch (e) {
      if (!esErrorDeRed(e)) {
        toast.error(e?.message || 'No se pudo cargar el catálogo')
        return
      }
      offline.marcarSinRed()
      const cache = await offline.leerCatalogoCache(clave)
      if (cliente.value?.id !== c.id) return
      catalogo.value = cache?.rows || []
      if (!catalogo.value.length) toast.warning('Sin catálogo descargado para este cliente. Conectate y prepará offline.')
    }
  } finally { cargandoCatalogo.value = false }
}

async function cargarOfertas() {
  if (!offline.online) {
    ofertas.value = await offline.leerOfertasCache()
    return
  }
  try {
    const filas = _lista(await api.get('/api/ofertas/activas'))
    ofertas.value = filas
    await offline.cachearOfertas(filas)
  } catch (e) {
    if (esErrorDeRed(e)) {
      offline.marcarSinRed()
      ofertas.value = await offline.leerOfertasCache()
    } else {
      ofertas.value = []
    }
  }
}

function cambiarChip(key) {
  if (key === 'carrito') { showCarrito.value = true; return }
  chip.value = key
  if (key !== 'habitual' && !catalogo.value.length) cargarCatalogo()
}

function agregar(productoId, unidad = 'unidad', cantidad = 1) {
  const c = cliente.value
  if (!c) return Promise.resolve()
  if (modoLocal.value || !offline.online) {
    agregarLocal(productoId, unidad, cantidad)
    return Promise.resolve()
  }
  const liberar = anotar(productoId, ...enLinea(productoDe(productoId), unidad, cantidad))
  return enFila(async () => {
    try {
      if (!pedido.value) {
        tomarPedido(_obj(await api.post('/api/pedidos', { cliente_id: c.id, condicion_pago: condicionPago.value, fecha_entrega: fechaEntrega.value })))
      }
      pedido.value = _obj(await api.post(`/api/pedidos/${pedido.value.id}/items`, {
        producto_id: productoId,
        cantidad,
        unidad_pedido: unidad,
      }))
    } catch (e) {
      if (!esErrorDeRed(e)) throw e
      offline.marcarSinRed()
      pasarALocal()
      agregarLocal(productoId, unidad, cantidad)
    } finally { liberar() }
  }, 'No se pudo agregar')
}

// `buscar` encuentra el renglón al llegar el turno: si recién se agregó, al
// tocar todavía no existe.
function _fijarCantidad(buscar, calcular, liberar = () => {}) {
  if (modoLocal.value || !offline.online) {
    liberar()
    fijarCantidadLocal(buscar()?.id, calcular)
    return Promise.resolve(true)
  }
  return enFila(async () => {
    let itemId = null
    try {
      // Se calcula al llegar el turno, sobre la última cantidad guardada.
      const actual = buscar()
      if (!actual) return
      itemId = actual.id
      const cantidad = calcular(Number(actual.cantidad))
      pedido.value = _obj(cantidad > 0
        ? await api.put(`/api/pedidos/items/${itemId}`, { cantidad })
        : await api.delete(`/api/pedidos/items/${itemId}`))
    } catch (e) {
      if (!esErrorDeRed(e)) throw e
      offline.marcarSinRed()
      pasarALocal()
      fijarCantidadLocal(buscar()?.id ?? itemId, calcular)
    } finally { liberar() }
  }, 'No se pudo actualizar')
}

const _porId = (id) => () => itemsCarrito.value.find(i => i.id === id)
function _anotarSiHayRed(productoId, linea, delta) {
  return modoLocal.value || !offline.online ? undefined : anotar(productoId, linea, delta)
}
function sumar(item, delta) {
  return _fijarCantidad(_porId(item.id), (n) => r2(n + delta), _anotarSiHayRed(item.producto_id, item.unidad_pedido, delta))
}
function quitar(item) {
  return _fijarCantidad(_porId(item.id), () => 0, _anotarSiHayRed(item.producto_id, item.unidad_pedido, -item.visible))
}
function escribirCantidad(item, cantidad) {
  return cantidad > 0 ? sumar(item, r2(cantidad - item.visible)) : quitar(item)
}

async function vaciarCarrito() {
  const cuantos = new Set(itemsCarrito.value.filter(i => !i.es_bonificacion).map(i => i.producto_id)).size
  if (!cuantos) return
  const ok = await confirmar({
    titulo: '¿Vaciar el carrito?',
    texto: `Se ${cuantos === 1 ? 'quita el producto' : `quitan los ${cuantos} productos`} del pedido de ${cliente.value?.nombre}.`,
    aceptar: 'Vaciar', cancelar: 'Volver', peligro: true,
  })
  if (!ok || !pedido.value) return
  const vaciarLocal = () => {
    pedido.value.items = []
    recalcularPedidoLocal(pedido.value)
    guardarBorradorLocal()
  }
  if (modoLocal.value || !offline.online) {
    asegurarPedidoLocal()
    vaciarLocal()
    return
  }
  await enFila(async () => {
    try {
      pedido.value = _obj(await api.put(`/api/pedidos/${pedido.value.id}`, { items: [] }))
    } catch (e) {
      if (!esErrorDeRed(e)) throw e
      offline.marcarSinRed()
      pasarALocal()
      vaciarLocal()
    }
  }, 'No se pudo vaciar el carrito')
}

function visibleEnLista(p, unidad) { return cantidadesDe(p)[unidad === 'bulto' ? 'bultos' : 'unidades'] }
function restar(p, unidad) {
  // Con "medio bulto" cargado, restar quita lo que hay y no más.
  return cambiarEnLista(p, unidad, -Math.min(1, visibleEnLista(p, unidad)))
}
function escribirEnLista(p, unidad, cantidad) {
  return cambiarEnLista(p, unidad, r2(cantidad - visibleEnLista(p, unidad)))
}
function cambiarEnLista(p, unidad, cambio) {
  if (!cambio) return
  const [linea, delta] = enLinea(p, unidad, cambio)
  const buscar = () => itemsCarrito.value.filter(i => !i.es_bonificacion && i.producto_id === p.id && i.unidad_pedido === linea).pop()
  return _fijarCantidad(buscar, (n) => r2(n + delta), _anotarSiHayRed(p.id, linea, delta))
}

function fijarEntrega(fecha) {
  fechaEntrega.value = entregaVigente(fecha)
  return guardarDatos({ fecha_entrega: fechaEntrega.value })
}
function escribirNota(texto, guardar) {
  nota.value = texto
  if (guardar) guardarDatos({ observaciones: texto })
}

function guardarDatos(datos) {
  if (modoLocal.value || !offline.online) {
    guardarDatosLocal(datos)
    return Promise.resolve()
  }
  return enFila(async () => {
    try {
      if (pedido.value) pedido.value = _obj(await api.put(`/api/pedidos/${pedido.value.id}`, datos))
    } catch (e) {
      if (!esErrorDeRed(e)) throw e
      offline.marcarSinRed()
      pasarALocal()
      guardarDatosLocal(datos)
    }
  }, 'No se pudo guardar')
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
  if (!(Number(detalleCantidad.value) > 0)) { toast.error('Ingresá una cantidad mayor a 0'); return }
  agregar(id, detalleUnidad.value, Number(detalleCantidad.value))
  showDetalle.value = false
}

function cambiarCondicion() { return guardarDatos({ condicion_pago: condicionPago.value }) }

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

function armarPayloadOffline(key, coords = {}) {
  const p = pedido.value
  const items = (p.items || [])
    .filter(i => !i.es_bonificacion)
    .map(i => ({
      producto_id: Number(i.producto_id),
      cantidad: Number(i.cantidad),
      unidad_pedido: i.unidad_pedido || i.unidad || 'unidad',
      precio_unitario: Number(i.precio_unitario) || 0,
    }))
  const payload = {
    idempotency_key: key,
    cliente_id: cliente.value.id,
    items,
    condicion_pago: condicionPago.value || p.condicion_pago || null,
    observaciones: String(p.observaciones || nota.value || '').trim() || null,
    fecha_entrega: fechaEntrega.value || null,
    lat: coords.lat ?? null,
    lng: coords.lng ?? null,
    fecha_visita: new Date().toISOString(),
  }
  if (p.server_id) payload.pedido_id = p.server_id
  return payload
}

async function doConfirmarLocal() {
  if (!pedido.value || !cliente.value) return
  const key = nuevaKey()
  const coords = await _ubicacion()
  const payload = armarPayloadOffline(key, coords)
  const numero = pedido.value.numero_local || numeroLocal.value || codigoOffline()
  numeroLocal.value = numero
  if (offline.online) {
    try {
      const resp = _obj(await api.post('/api/pedidos/offline', payload))
      const ped = resp?.pedido
      if (!ped?.id) throw new Error('El servidor no devolvió el pedido')
      marcarVisita(payload.cliente_id, payload.fecha_visita)
      pedido.value = ped
      borrarBorradorLocal()
      modoLocal.value = false
      showWarnings.value = false
      showCarrito.value = false
      pedidoOffline.value = false
      pedidoConfirmado.value = true
      if (Array.isArray(resp.warnings) && resp.warnings.length) toast.warning(resp.warnings[0])
      toast.success(`Pedido ${ped.numero} confirmado`)
      return
    } catch (e) {
      if (!esErrorDeRed(e)) {
        toast.error(e?.message || 'No se pudo confirmar el pedido')
        return
      }
      offline.marcarSinRed()
    }
  }
  marcarVisita(payload.cliente_id, payload.fecha_visita)
  offline.encolarPedido({
    idempotency_key: key,
    numero_local: numero,
    payload,
    cliente_nombre: cliente.value?.nombre || '',
    total: pedido.value.total,
    creado: new Date().toISOString(),
  })
  borrarBorradorLocal()
  pedido.value = { ...pedido.value, numero, numero_local: numero, es_local: true }
  modoLocal.value = false
  showWarnings.value = false
  showCarrito.value = false
  pedidoOffline.value = true
  pedidoConfirmado.value = true
  toast.success('Pedido guardado sin conexión: se envía al volver la señal')
}

async function confirmarFlow() {
  await cola
  if (!pedido.value || confirmando.value || !itemsCarrito.value.length) return
  // Pedido de otro día o abierto desde ayer: la entrega que se ve es la que se guarda.
  fechaEntrega.value = entregaVigente(fechaEntrega.value)
  if (String(pedido.value.fecha_entrega || '').slice(0, 10) !== fechaEntrega.value
    && await fijarEntrega(fechaEntrega.value) === false) return
  if (modoLocal.value || !offline.online) {
    confirmando.value = true
    try { await doConfirmarLocal() } finally { confirmando.value = false }
    return
  }
  confirmando.value = true
  try {
    const resp = await api.get(`/api/pedidos/${pedido.value.id}/previsualizar`)
    warnings.value = _obj(resp)?.warnings || []
    if (warnings.value.length) showWarnings.value = true
    else await doConfirmar()
  } catch (e) {
    if (esErrorDeRed(e)) {
      offline.marcarSinRed()
      pasarALocal()
      await doConfirmarLocal()
    } else {
      toast.error(e?.message || 'No se pudo previsualizar')
    }
  } finally { confirmando.value = false }
}

async function doConfirmar() {
  confirmando.value = true
  try {
    const coords = await _ubicacion()
    const resp = _obj(await api.post(`/api/pedidos/${pedido.value.id}/confirmar`, coords))
    pedido.value = resp?.pedido || pedido.value
    marcarVisita(cliente.value?.id)
    showWarnings.value = false
    showCarrito.value = false
    pedidoOffline.value = false
    pedidoConfirmado.value = true
    toast.success(`Pedido ${pedido.value.numero} confirmado`)
  } catch (e) {
    toast.error(e?.message || 'No se pudo confirmar el pedido')
  } finally { confirmando.value = false }
}

async function registrarNoCompro() {
  await cola
  if (confirmando.value || !cliente.value) return
  confirmando.value = true
  try {
    const coords = await _ubicacion()
    const payload = {
      cliente_id: cliente.value.id,
      resultado: { cerrado: 'CERRADO', ausente: 'AUSENTE' }[motivoNoCompra.value] || 'NO_COMPRO',
      motivo_no_compra: [motivoNoCompra.value, motivoTexto.value].filter(Boolean).join(': '),
      ...coords,
      fecha: new Date().toISOString(),
      idempotency_key: nuevaKey(),
    }
    const pedidoServerId = pedido.value?.server_id || (!modoLocal.value && pedido.value?.id) || null
    const mensajeOffline = 'Visita guardada sin conexión: se envía al volver la señal'
    if (modoLocal.value || !offline.online) {
      offline.encolarVisita(payload, { cliente_nombre: cliente.value.nombre, anular_pedido_id: pedidoServerId })
      if (modoLocal.value || pedido.value?.es_local) borrarBorradorLocal()
      if (offline.online) offline.sincronizarCola()
      toast.success(offline.online ? 'Visita registrada' : mensajeOffline)
    } else {
      try {
        await api.post('/api/pedidos/visitas', payload)
        if (pedido.value?.id) {
          try { await api.post(`/api/pedidos/${pedido.value.id}/anular`, { motivo: 'no compró' }) } catch { /* noop */ }
        }
        toast.success('Visita registrada')
      } catch (e) {
        if (!esErrorDeRed(e)) throw e
        offline.marcarSinRed()
        offline.encolarVisita(payload, { cliente_nombre: cliente.value.nombre, anular_pedido_id: pedidoServerId })
        toast.success(mensajeOffline)
      }
    }
    marcarVisita(payload.cliente_id, payload.fecha)
    showNoCompro.value = false
    motivoNoCompra.value = 'sin_plata'
    motivoTexto.value = ''
    nuevoPedido()
  } catch (e) {
    toast.error(e?.message || 'No se pudo registrar la visita')
  } finally { confirmando.value = false }
}

async function prepararOffline() {
  if (!offline.online || offline.preparandoOffline) return
  try {
    const meta = await offline.prepararOffline()
    if (meta) toast.success(`Modo offline listo: ${meta.clientes} cliente(s), ${meta.listas} catálogo(s)`)
    await cargarSinTerminar()
  } catch (e) {
    toast.error(e?.message || 'No se pudo preparar el modo offline')
  }
}

async function sincronizarPendientes() {
  if (!offline.online || offline.sincronizando) return
  const res = await offline.sincronizarCola({ forzar: true })
  if (res.subidas) toast.success(`${res.subidas} operación(es) sincronizada(s)`)
  else if (res.errores?.length) toast.error(`No se pudo sincronizar: ${res.errores[0].mensaje}`)
  else if (res.fallidas) toast.warning('Quedaron operaciones sin enviar.')
  if (res.avisos?.length) toast.warning(res.avisos[0])
  await cargarSinTerminar()
}

function descartarPendiente(opId) {
  offline.descartar(opId)
  confirmarDescarteId.value = null
  toast.info('Pendiente descartado')
}

function nuevoPedido() {
  pedidoConfirmado.value = false
  pedidoOffline.value = false
  cliente.value = null
  limpiarPedido()
  busquedaCliente.value = ''
  cargarClientes()
}

function volver() { router.back() }
const abrirMenu = inject('abrirMenu', () => {})

onMounted(async () => {
  offline.init(auth.currentUser?.id)
  const { cliente_id: clienteId, pedido_id: pedidoId } = route.query
  if (clienteId || pedidoId) {
    try {
      if (pedidoId || offline.online) {
        try {
          const abierto = pedidoId ? _obj(await api.get(`/api/pedidos/${pedidoId}`)) : null
          if (abierto && abierto.estado !== 'BORRADOR') throw new Error(`El pedido ${abierto.numero} ya no se puede modificar`)
          const c = _obj(await api.get(`/api/clientes/${abierto?.cliente_id || clienteId}`))
          await elegirCliente(c, abierto)
          return
        } catch (e) {
          if (!esErrorDeRed(e) || !clienteId) throw e
          offline.marcarSinRed()
        }
      }
      if (clienteId && !offline.online) {
        const todos = await offline.leerClientesCache()
        const c = todos.find(x => String(x.id) === String(clienteId))
        if (!c) throw new Error('El cliente no está descargado para trabajar sin conexión')
        await elegirCliente(c, null)
        return
      }
    } catch (e) { toast.warning(e?.message || 'No se pudo cargar el cliente indicado') }
  }
  await cargarClientes()
})
</script>
