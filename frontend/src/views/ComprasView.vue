<template>
  <div class="space-y-6">
    <div class="flex items-center justify-between">
      <div>
        <p class="text-sm text-slate-500 dark:text-slate-400">Órdenes de compra y stock</p>
      </div>
      <div class="flex items-center gap-2">
        <BaseButton variant="secondary" size="sm" :disabled="syncing" @click="syncData">
          <i :class="syncing ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-arrows-rotate'"></i>
          {{ syncing ? 'Sincronizando...' : 'Sincronizar' }}
        </BaseButton>
        <BaseButton v-if="auth.isEncargado" variant="primary" size="sm" @click="abrirModalNuevaCompra">
          <i class="fa-solid fa-plus"></i> Cargar Mercadería
          <span v-if="borradorInfo" class="ml-1 px-1.5 py-0.5 rounded-full bg-amber-400 text-amber-950 text-[9px] font-bold uppercase tracking-wide">Borrador</span>
        </BaseButton>
      </div>
    </div>

    <BaseCard padding="none">
      <BaseTable
        :columns="[
          { key: 'numero_orden', label: 'N° Orden' },
          { key: 'proveedor', label: 'Proveedor' },
          { key: 'total', label: 'Total', align: 'right' },
          { key: 'cantidad', label: 'Canti.', align: 'right' },
          { key: 'pendiente', label: 'Pendiente', align: 'right' },
          { key: 'estado', label: 'Estado', align: 'center' },
          { key: 'fecha', label: 'Fecha' },
          { key: 'comentarios', label: '', align: 'center', skeleton: false },
          { key: 'acciones', label: 'Acciones', align: 'center' }
        ]"
        :rows="compras"
        empty-title="Sin órdenes de compra"
        empty-text="No hay órdenes de compra registradas."
        empty-icon="fa-inbox"
      >
        <template #numero_orden="{ row }">
          <span class="text-xs font-bold text-slate-700 dark:text-slate-200">{{ row.numero_orden }}</span>
        </template>
        <template #proveedor="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.proveedor }}</span>
        </template>
        <template #total="{ row }">
          <span class="text-xs font-mono-data font-bold text-brand-600 dark:text-brand-300">{{ fc(row.total) }}</span>
        </template>
        <template #cantidad="{ row }">
          <span class="text-xs font-mono-data text-slate-700 dark:text-slate-200">{{ row.total_cantidad || 0 }}</span>
        </template>
        <template #pendiente="{ row }">
          <span class="text-xs font-mono-data font-bold" :class="row.total_pendiente > 0 ? 'text-amber-600' : 'text-slate-400'">
            {{ row.total_pendiente || 0 }}
          </span>
        </template>
        <template #estado="{ row }">
          <BaseBadge :variant="estadoBadgeVariant(row.estado)" size="xs">{{ row.estado }}</BaseBadge>
        </template>
        <template #fecha="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.fecha_hora }}</span>
        </template>
        <template #comentarios="{ row }">
          <button
            v-if="row.notas"
            class="text-brand-500 hover:text-brand-700 transition-colors p-1"
            title="Ver comentarios"
            @click="openVerComentario(row)"
          >
            <i class="fa-solid fa-comment-dots text-sm"></i>
          </button>
        </template>
        <template #acciones="{ row }">
          <div class="flex items-center justify-center gap-1">
            <button
              class="w-7 h-7 rounded-lg text-blue-400 hover:text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-950/30 transition-colors flex items-center justify-center"
              title="Ver detalle de la compra"
              @click="openDetailModal(row)"
            >
              <i class="fa-solid fa-eye text-[10px]"></i>
            </button>
            <a
              v-if="row.proveedor_telefono"
              :href="`https://wa.me/${row.proveedor_telefono.replace(/\D/g,'')}`"
              target="_blank"
              rel="noopener"
              class="inline-flex items-center justify-center w-7 h-7 rounded-full bg-emerald-500 hover:bg-emerald-600 text-white transition-colors"
              title="WhatsApp"
            >
              <i class="fa-brands fa-whatsapp text-sm"></i>
            </a>
            <BaseButton
              v-if="auth.isEncargado && (row.estado === 'pendiente' || row.estado === 'parcial')"
              variant="primary"
              size="xs"
              :disabled="receiving"
              @click="openReceiveModal(row)"
            >
              <i class="fa-solid fa-boxes-packing"></i> Recibir
            </BaseButton>
            <BaseButton
              v-else-if="row.estado === 'anulada'"
              variant="ghost"
              size="xs"
              disabled
            >
              <i class="fa-solid fa-ban"></i>
            </BaseButton>
            <span v-else-if="row.estado === 'recibida'" class="text-[10px] text-emerald-600 font-medium">Recibida</span>
          </div>
        </template>
      </BaseTable>
    </BaseCard>

    <BaseModal
      v-model="showModalCompra"
      title="Cargar Mercadería"
      size="3xl"
      :closeOnOverlay="false"
      :closeOnEsc="false"
    >
      <div
        v-if="borradorRestaurado"
        class="mb-3 px-3 py-2 rounded-xl border border-amber-300 dark:border-amber-700/60 bg-amber-50 dark:bg-amber-900/20 text-xs text-amber-800 dark:text-amber-200 flex items-center justify-between gap-2"
      >
        <span><i class="fa-solid fa-file-pen mr-1.5"></i>Borrador restaurado{{ borradorHora ? ` (guardado ${borradorHora})` : '' }}. Se guarda solo mientras cargás.</span>
        <span v-if="!confirmarDescarte">
          <button type="button" class="font-bold underline" @click="confirmarDescarte = true">Descartar</button>
        </span>
        <span v-else class="flex items-center gap-2">
          ¿Descartar borrador?
          <button type="button" class="font-bold underline" @click="descartarBorrador">Sí, descartar</button>
          <button type="button" class="font-bold underline" @click="confirmarDescarte = false">No</button>
        </span>
      </div>

      <!-- Proveedor + Notas -->
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div class="flex items-start gap-2">
          <BaseSelect
            label="Proveedor"
            required
            :error="errorProveedor"
            :model-value="nuevaCompra.proveedor_id"
            :options="proveedores"
            option-value="id"
            option-label="nombre"
            placeholder="Seleccionar proveedor"
            class="flex-1"
            @update:modelValue="onProveedorChange"
          />
          <BaseButton
            variant="ghost"
            size="sm"
            class="shrink-0 mt-6"
            aria-label="Nuevo proveedor"
            title="Crear un proveedor que no está en la lista"
            @click="showProvQuick = !showProvQuick"
          >
            <i class="fa-solid fa-plus"></i>
          </BaseButton>
        </div>
        <div class="md:col-span-2">
          <BaseInput
            v-model="nuevaCompra.notas"
            label="Notas"
            placeholder="Notas u observaciones (opcional)"
          />
        </div>
      </div>

      <!-- Alta rápida de proveedor: misma que usa Productos -->
      <div
        v-if="showProvQuick"
        class="mt-2 p-3 bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800/40 rounded-xl space-y-2"
      >
        <p class="text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
          Nuevo proveedor
        </p>
        <div class="flex flex-col sm:flex-row gap-2">
          <BaseInput
            v-model="newProvNombre"
            placeholder="Nombre del proveedor"
            size="sm"
            class="flex-1"
            @enter="quickCreateProveedor"
          />
          <BaseInput
            v-model="newProvCelular"
            placeholder="Celular (opcional)"
            type="tel"
            size="sm"
            class="flex-1"
            @enter="quickCreateProveedor"
          />
        </div>
        <div class="flex gap-2">
          <BaseButton variant="primary" size="xs" :loading="creandoProveedor" @click="quickCreateProveedor">
            Crear y seleccionar
          </BaseButton>
          <BaseButton variant="ghost" size="xs" @click="showProvQuick = false">
            <i class="fa-solid fa-xmark"></i> Cancelar
          </BaseButton>
        </div>
      </div>

      <!-- Pago de la mercadería con plata de la caja -->
      <div class="mt-3 border border-slate-200 dark:border-slate-700 rounded-xl p-3 space-y-2">
        <label class="flex items-start gap-2 cursor-pointer">
          <input
            v-model="nuevaCompra.pagar_con_caja"
            type="checkbox"
            class="mt-0.5 w-4 h-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            :disabled="!cajaAbierta"
          />
          <span class="text-xs">
            <span class="font-semibold text-slate-700 dark:text-slate-200">Pagarla con plata de la caja</span>
            <span class="block text-[11px] text-slate-500 dark:text-slate-400">
              <template v-if="cajaAbierta">
                Al confirmar se registra el egreso por {{ fc(totalCompra) }} y baja el esperado de la caja.
              </template>
              <template v-else>
                La caja está cerrada: la compra se guarda igual, pero el pago hay que cargarlo desde Caja.
              </template>
            </span>
          </span>
        </label>
        <div v-if="nuevaCompra.pagar_con_caja && cajaAbierta" class="flex items-center gap-2 pl-6">
          <label class="text-[11px] text-slate-500 dark:text-slate-400 shrink-0">Sale de</label>
          <BaseSelect
            v-model="nuevaCompra.medio_pago_caja"
            :options="mediosPagoCaja"
            size="sm"
            class="max-w-[220px]"
          />
        </div>
      </div>

      <!-- Pegar ticket del proveedor -->
      <div class="mt-3 border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden">
        <button
          type="button"
          class="w-full flex items-center justify-between px-3 py-2 bg-slate-50 dark:bg-slate-800/50 text-sm font-medium text-slate-700 dark:text-slate-200"
          @click="ticketOpen = !ticketOpen"
        >
          <span><i class="fa-solid fa-receipt mr-2 text-brand-600"></i>Pegar ticket del proveedor (IA)</span>
          <i :class="['fa-solid fa-chevron-down text-xs transition-transform', ticketOpen ? 'rotate-180' : '']"></i>
        </button>
        <div v-if="ticketOpen" class="p-3 space-y-2">
          <textarea
            v-model="ticketTexto"
            rows="6"
            class="w-full text-xs font-mono bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg px-3 py-2 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none"
            placeholder="Pegá acá el texto del ticket del proveedor..."
          ></textarea>
          <div class="flex items-center gap-2">
            <BaseButton variant="primary" size="sm" :loading="ticketParsing" @click="parsearTicket">
              <i :class="ticketParsing ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-wand-magic-sparkles'"></i>
              {{ ticketParsing ? 'Analizando...' : 'Analizar con IA' }}
            </BaseButton>
            <p class="text-[11px] text-slate-400">Los artículos se agregan a la lista de abajo para revisar.</p>
          </div>
          <div v-if="ticketNoReconocidos.length" class="mt-2 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-2 space-y-1">
            <p class="text-xs font-semibold text-amber-700 dark:text-amber-300">
              <i class="fa-solid fa-triangle-exclamation mr-1"></i>
              Líneas no reconocidas (cargalas a mano):
            </p>
            <ul class="text-xs text-amber-700 dark:text-amber-300 list-disc list-inside space-y-0.5">
              <li v-for="(l, i) in ticketNoReconocidos" :key="i">{{ l }}</li>
            </ul>
          </div>
        </div>
      </div>

      <!-- Barra de búsqueda + escáner -->
      <div class="relative mt-4">
        <div class="flex gap-2">
          <div class="relative flex-1">
            <i class="fa-solid fa-magnifying-glass absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
            <input
              ref="busquedaInputRef"
              v-model="busqueda"
              type="text"
              placeholder="Escaneá un código o buscá por nombre..."
              class="w-full pl-9 pr-3 py-2.5 text-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none transition"
              @input="onBusquedaInput"
              @keydown="onBusquedaKeydown"
              @focus="onBusquedaFocus"
              @blur="onBusquedaBlur"
            >
          </div>
          <BaseButton variant="secondary" @click="openScanner">
            <i class="fa-solid fa-camera"></i>
            <span class="hidden sm:inline ml-1">Escanear</span>
          </BaseButton>
        </div>

        <!-- Dropdown de resultados -->
        <div
          v-if="dropdownAbierto && resultados.length"
          class="absolute z-20 mt-1 w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl shadow-xl overflow-hidden"
        >
          <button
            v-for="(r, i) in resultados"
            :key="r.id"
            type="button"
            class="w-full px-4 py-2.5 text-left flex items-center justify-between gap-3 transition-colors"
            :class="i === indiceResaltado ? 'bg-brand-50 dark:bg-brand-900/30' : 'hover:bg-slate-50 dark:hover:bg-slate-800'"
            @mousedown.prevent="seleccionarResultado(r)"
            @mouseenter="indiceResaltado = i"
          >
            <div class="min-w-0">
              <p class="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">{{ r.nombre }}</p>
              <p class="text-[11px] text-slate-400 font-mono-data truncate">
                {{ r.codigo_barras }}<span v-if="r.marca"> · {{ r.marca }}</span>
              </p>
            </div>
            <div class="text-right shrink-0">
              <p class="text-xs font-mono-data font-bold text-slate-700 dark:text-slate-300">{{ fc(r.precio_venta || 0) }}</p>
              <p v-if="r.precio_costo" class="text-[10px] font-mono-data text-slate-400">Costo {{ fc(r.precio_costo) }}</p>
            </div>
          </button>
        </div>

        <!-- Sin resultados -->
        <div
          v-else-if="dropdownAbierto && busqueda.trim().length >= 2 && !resultados.length"
          class="absolute z-20 mt-1 w-full bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl shadow-xl p-4 text-center"
        >
          <p class="text-xs text-slate-400">Sin resultados para "<strong>{{ busqueda }}</strong>"</p>
          <p class="text-[11px] text-slate-400 mt-1">
            Presioná <kbd class="px-1.5 py-0.5 bg-slate-100 dark:bg-slate-800 rounded text-[10px] font-mono border border-slate-200 dark:border-slate-700">Enter</kbd>
            para crearlo como producto nuevo
          </p>
        </div>
      </div>

      <!-- Lista de ítems -->
      <div class="mt-4">
        <div class="flex items-center justify-between mb-2">
          <p class="text-[10px] font-bold text-slate-400 uppercase tracking-wide">
            Ítems <span v-if="nuevaCompra.items.length">({{ nuevaCompra.items.length }})</span>
          </p>
          <div class="flex items-center gap-2">
            <button
              v-if="nuevaCompra.items.length > 1"
              type="button"
              class="flex items-center gap-1 text-[10px] font-bold text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 uppercase tracking-wide transition"
              :title="`Orden: ${sortActual.label}. Clic para cambiar.`"
              @click="ciclarOrden"
            >
              <i :class="['fa-solid', sortActual.icon]"></i>
              {{ sortActual.label }}
            </button>
            <span v-if="nuevaCompra.items.length" class="text-sm font-mono-data font-bold text-slate-800 dark:text-slate-200">
              Total: {{ fc(totalCompra) }}
            </span>
            <span
              v-if="totalMargen"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-mono-data font-bold whitespace-nowrap"
              :class="totalMargen.ok
                ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-900/30 dark:text-emerald-300'
                : 'bg-rose-50 text-rose-600 dark:bg-rose-900/30 dark:text-rose-300'"
              title="Ganancia bruta de la compra (venta − costo), según los precios de venta cargados"
            >
              <i :class="['fa-solid text-[9px]', totalMargen.ok ? 'fa-arrow-trend-up' : 'fa-arrow-trend-down']"></i>
              Ganancia: {{ fcMargen(totalMargen.importe) }} ({{ totalMargen.pct }}%)
            </span>
          </div>
        </div>

        <div v-if="nuevaCompra.items.length" class="space-y-2 max-h-[340px] overflow-y-auto overscroll-contain pr-1">
          <TransitionGroup
            name="item-row"
            tag="div"
            enter-active-class="transition duration-200 ease-out-expo"
            enter-from-class="opacity-0 -translate-y-1"
            enter-to-class="opacity-100 translate-y-0"
            leave-active-class="transition duration-150 ease-in"
            leave-from-class="opacity-100"
            leave-to-class="opacity-0"
            move-class="transition duration-200 ease-out-expo"
          >
            <div
              v-for="(item, idx) in itemsOrdenados"
              :key="item._key"
              class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-xl overflow-hidden"
              @keydown="onItemKeydown($event)"
            >
              <!-- Fila principal: nombre + stepper + precio + subtotal + delete -->
              <div class="flex items-center gap-2 px-3 py-2">
                <div class="flex-1 min-w-0">
                  <p class="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">
                    {{ item.producto }}
                    <span
                      v-if="item._fuente"
                      class="inline-block ml-1 px-1 py-0.5 text-[8px] font-bold uppercase tracking-wide rounded bg-brand-100 text-brand-700 dark:bg-brand-900/40 dark:text-brand-300 align-middle"
                      :title="`Fuente: ${item._fuente}`"
                    >{{ item._fuente }}</span>
                  </p>
                  <p class="text-[10px] text-slate-400 font-mono-data truncate">
                    <template v-if="item.bulto">{{ unidadesDe(item) }} u · {{ fc(costoUnidad(item)) }} c/u</template>
                    <template v-else>{{ item.codigo_barras || '—' }}</template>
                  </p>
                </div>

                <!-- Stepper cantidad -->
                <div class="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    class="w-7 h-7 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 flex items-center justify-center text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 transition-colors"
                    @click="cambiarCantidad(item, -1)"
                  >−</button>
                  <input
                    :value="item.cantidad"
                    type="number"
                    min="1"
                    :data-qty-key="item._key"
                    class="w-14 text-center text-sm font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg py-1 outline-none focus:border-brand-500 transition"
                    @input="onCantidadInput(item, $event)"
                  >
                  <button
                    type="button"
                    class="w-7 h-7 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 flex items-center justify-center text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 transition-colors"
                    @click="cambiarCantidad(item, 1)"
                  >+</button>
                  <button
                    v-if="item.upb > 1"
                    type="button"
                    tabindex="-1"
                    class="w-[74px] h-7 rounded-lg border text-[10px] font-bold leading-tight transition-colors"
                    :class="item.bulto
                      ? 'bg-brand-50 border-brand-300 text-brand-700 dark:bg-brand-900/30 dark:border-brand-700 dark:text-brand-300'
                      : 'bg-white border-slate-200 text-slate-600 dark:bg-slate-900 dark:border-slate-700 dark:text-slate-300'"
                    :title="`Bulto de ${item.upb} unidades. Clic para cambiar entre bultos y unidades.`"
                    @click="alternarBulto(item)"
                  >{{ item.bulto ? `Bulto x${item.upb}` : 'Unidades' }}</button>
                </div>

                <!-- Precio -->
                <div class="w-24 shrink-0">
                  <input
                    v-model.number="item.precio"
                    type="number"
                    min="0"
                    step="0.01"
                    :placeholder="item.bulto ? '$ x bulto' : '$ x unid.'"
                    :title="item.bulto ? `Costo de cada bulto (${fc(costoUnidad(item))} por unidad)` : 'Costo de cada unidad'"
                    @input="item._modo = 'unitario'"
                    class="w-full text-right text-sm font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg px-2 py-1.5 outline-none focus:border-brand-500 transition"
                  >
                </div>

                <!-- Subtotal -->
                <div class="w-28 shrink-0">
                  <input
                    :value="subtotalMostrado(item)"
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="Subtotal"
                    title="Subtotal: si lo escribís, el precio unitario se calcula solo"
                    :class="item._modo === 'subtotal' ? 'border-brand-500' : 'border-slate-200 dark:border-slate-700'"
                    class="w-full text-right text-sm font-mono-data font-bold bg-white dark:bg-slate-900 border rounded-lg px-2 py-1.5 outline-none focus:border-brand-500 transition"
                    @input="onSubtotalInput(item, $event)"
                  >
                </div>

                <!-- Delete -->
                <button
                  type="button"
                  aria-label="Quitar ítem"
                  class="w-7 h-7 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-900/20 flex items-center justify-center transition shrink-0"
                  @click="quitarItem(item)"
                >
                  <i class="fa-solid fa-trash text-[10px]"></i>
                </button>
              </div>

              <!-- Fila 2: datos del producto (siempre visible, campos click-only) -->
              <div class="px-3 pb-2 pt-2 border-t border-slate-200/60 dark:border-slate-700/50">
                <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  <!-- Producto nuevo: nombre editable + lupa lookup -->
                  <div v-if="esNuevoProducto(item)" class="w-full flex items-center gap-1.5">
                    <label class="text-[9px] uppercase font-bold text-amber-500 shrink-0">Nombre</label>
                    <input
                      v-model="item.producto"
                      type="text"
                      tabindex="-1"
                      placeholder="Nombre del producto nuevo"
                      class="flex-1 min-w-0 px-2 py-1 text-[11px] bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 rounded-lg outline-none focus:border-amber-500 transition"
                    >
                    <button
                      v-if="item.codigo_barras && item.codigo_barras.length >= 8"
                      type="button"
                      tabindex="-1"
                      class="shrink-0 w-6 h-6 rounded-lg border border-amber-300 dark:border-amber-700 text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-900/30 flex items-center justify-center transition disabled:opacity-50"
                      :disabled="item._lookup"
                      title="Buscar en fuentes externas"
                      @click="lookupProducto(item)"
                    >
                      <i v-if="item._lookup" class="fa-solid fa-circle-notch fa-spin text-[10px]"></i>
                      <i v-else class="fa-solid fa-magnifying-glass text-[10px]"></i>
                    </button>
                  </div>

                  <!-- Vencimiento (todos) -->
                  <div class="flex items-center gap-1.5">
                    <label class="text-[9px] uppercase font-bold text-slate-400">Venc.</label>
                    <input
                      v-model="item.vencimiento"
                      type="date"
                      tabindex="-1"
                      class="px-2 py-1 text-[11px] bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg outline-none focus:border-brand-500 transition"
                    >
                  </div>

                  <!-- P. Venta editable (todos) -->
                  <div class="flex items-center gap-1.5">
                    <label class="text-[9px] uppercase font-bold" :class="esNuevoProducto(item) ? 'text-amber-500' : 'text-slate-400'">Venta x unid.</label>
                    <input
                      v-model.number="item.precio_venta"
                      type="number"
                      min="0"
                      step="0.01"
                      placeholder="0.00"
                      tabindex="-1"
                      class="w-20 px-2 py-1 text-[11px] font-mono-data bg-white dark:bg-slate-900 border rounded-lg outline-none focus:border-brand-500 transition"
                      :class="esNuevoProducto(item) ? 'border-amber-300 dark:border-amber-700 focus:border-amber-500' : 'border-slate-200 dark:border-slate-700'"
                    >
                    <!-- Margen unitario: verde si hay ganancia, rojo si se vende a pérdida -->
                    <span
                      v-if="margenItem(item)"
                      class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-mono-data font-bold whitespace-nowrap"
                      :class="margenItem(item).ok
                        ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-900/30 dark:text-emerald-300'
                        : 'bg-rose-50 text-rose-600 dark:bg-rose-900/30 dark:text-rose-300'"
                      :title="`Costo ${fc(costoUnidad(item))} · Venta ${fc(item.precio_venta)} · Ganancia por unidad ${fc(margenItem(item).importe)} · Total ${unidadesDe(item)} u: ${fc(margenItem(item).importe * unidadesDe(item))}`"
                    >
                      <i :class="['fa-solid text-[8px]', margenItem(item).ok ? 'fa-arrow-trend-up' : 'fa-arrow-trend-down']"></i>
                      {{ margenItem(item).pct }}%
                      <span class="font-normal opacity-80">{{ fcMargen(margenItem(item).importe) }}</span>
                    </span>
                  </div>

                  <!-- Sector (todos): reubicación al cargar la mercadería -->
                  <div class="flex items-center gap-1.5">
                    <label class="text-[9px] uppercase font-bold text-slate-400">Sector</label>
                    <select
                      v-model="item.sector_id"
                      tabindex="-1"
                      class="px-2 py-1 text-[11px] bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg outline-none focus:border-brand-500 transition"
                    >
                      <option :value="null">Sin sector</option>
                      <option v-for="s in sectores" :key="s.id" :value="s.id">{{ s.nombre }}</option>
                    </select>
                    <button
                      type="button"
                      tabindex="-1"
                      aria-label="Crear sector"
                      title="Crear sector"
                      class="shrink-0 w-5 h-5 rounded border border-slate-200 dark:border-slate-700 text-slate-400 hover:text-brand-600 hover:border-brand-400 flex items-center justify-center transition"
                      @click="abrirSectorQuick(item)"
                    >
                      <i class="fa-solid fa-plus text-[9px]"></i>
                    </button>
                  </div>

                  <!-- Producto nuevo: marca + categoría -->
                  <template v-if="esNuevoProducto(item)">
                    <div class="flex items-center gap-1.5">
                      <label class="text-[9px] uppercase font-bold text-amber-500">U. x bulto</label>
                      <input
                        :value="item.upb"
                        type="number"
                        min="1"
                        step="1"
                        tabindex="-1"
                        class="w-14 px-2 py-1 text-[11px] font-mono-data bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 rounded-lg outline-none focus:border-amber-500 transition"
                        @change="cambiarUpb(item, $event)"
                      >
                    </div>
                    <div class="flex items-center gap-1.5">
                      <label class="text-[9px] uppercase font-bold text-amber-500">Marca</label>
                      <input
                        v-model="item.marca"
                        type="text"
                        tabindex="-1"
                        placeholder="Opcional"
                        class="w-24 px-2 py-1 text-[11px] bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 rounded-lg outline-none focus:border-amber-500 transition"
                      >
                    </div>
                    <div class="flex items-center gap-1.5">
                      <label class="text-[9px] uppercase font-bold text-amber-500">Cat.</label>
                      <select
                        v-model="item.categoria_id"
                        tabindex="-1"
                        class="px-2 py-1 text-[11px] bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 rounded-lg outline-none focus:border-amber-500 transition"
                      >
                        <option :value="null">General</option>
                        <option v-for="cat in categorias" :key="cat.id" :value="cat.id">{{ cat.nombre }}</option>
                      </select>
                      <BaseBadge variant="warning" size="xs">Nuevo</BaseBadge>
                    </div>
                  </template>

                  <!-- Producto existente: info de contexto (marca, categoría, última compra) -->
                  <template v-else>
                    <span v-if="item.marca" class="text-[10px] text-slate-400">{{ item.marca }}</span>
                    <span v-if="item.marca" class="text-[10px] text-slate-300 dark:text-slate-600">·</span>
                    <span v-if="item._productoId && ultimoCompraCache[item._productoId] !== undefined" class="text-[10px] text-slate-400">
                      <template v-if="ultimoCompraCache[item._productoId]">
                        <i class="fa-solid fa-truck-field mr-0.5"></i>
                        Últ. compra: <span class="font-mono-data font-semibold">{{ fc(ultimoCompraCache[item._productoId].precio_unitario) }}</span> c/u
                        <span v-if="ultimoCompraCache[item._productoId].proveedor"> · {{ ultimoCompraCache[item._productoId].proveedor }}</span>
                      </template>
                      <span v-else class="text-slate-400/60">Sin compras registradas</span>
                    </span>
                    <span v-else-if="item._productoId" class="text-[10px] text-slate-400">
                      <i class="fa-solid fa-circle-notch fa-spin mr-0.5"></i>Cargando...
                    </span>
                  </template>
                </div>
              </div>
            </div>
          </TransitionGroup>

          <!-- Quick-create sector (se abre desde el "+" de la fila 2) -->
          <div
            v-if="showSectorQuick"
            class="mt-2 p-2 bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800/40 rounded-xl flex items-center gap-2"
          >
            <BaseInput
              id="nuevo-sector-compra"
              v-model="newSectorNombre"
              placeholder="Nombre del sector"
              size="sm"
              class="flex-1"
              @enter="quickCreateSector"
            />
            <BaseButton variant="primary" size="xs" @click="quickCreateSector">Crear</BaseButton>
            <BaseButton variant="ghost" size="xs" aria-label="Cerrar" @click="cerrarSectorQuick">
              <i class="fa-solid fa-xmark"></i>
            </BaseButton>
          </div>
        </div>

        <!-- Empty state -->
        <div v-else class="p-8 text-center border border-dashed border-slate-200 dark:border-slate-700 rounded-xl">
          <i class="fa-solid fa-box-open text-2xl text-slate-300 dark:text-slate-600 mb-2"></i>
          <p class="text-xs text-slate-400">Escaneá un código o buscá un producto para empezar</p>
        </div>
      </div>

      <!-- Escáner de cámara -->
      <BaseModal v-model="scannerOpen" title="Escáner de código de barras" size="md" :closeOnOverlay="false">
        <div class="space-y-3">
          <video
            ref="videoEl"
            class="w-full rounded-xl bg-black aspect-video"
            autoplay
            playsinline
            muted
          ></video>
          <p v-if="scannerError" class="text-xs text-red-500 flex items-center gap-1.5">
            <i class="fa-solid fa-circle-exclamation"></i>{{ scannerError }}
          </p>
          <p v-else class="text-xs text-slate-400 text-center">Apuntá al código de barras</p>
          <BaseButton variant="secondary" block @click="closeCamera">Cancelar</BaseButton>
        </div>
      </BaseModal>

      <template #footer>
        <div class="grid grid-cols-2 sm:flex gap-2">
          <BaseButton variant="secondary" class="flex-1" @click="showModalCompra = false">
            Cancelar
          </BaseButton>
          <BaseButton
            variant="secondary"
            class="flex-1"
            :disabled="saving || !hayContenidoBorrador"
            @click="guardarBorradorYCerrar"
          >
            <i class="fa-solid fa-floppy-disk"></i> Guardar borrador
          </BaseButton>
          <BaseButton
            variant="secondary"
            class="flex-1"
            :disabled="saving || !nuevaCompra.items.length"
            title="Deja anotado el pedido al proveedor. El stock y la deuda entran cuando lo recibas."
            @click="guardarCompra(false)"
          >
            <i class="fa-solid fa-clock"></i> Recibir después
          </BaseButton>
          <BaseButton
            variant="primary"
            class="flex-1"
            :disabled="saving || !nuevaCompra.items.length"
            @click="guardarCompra(true)"
          >
            <i :class="saving ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-boxes-packing'"></i>
            {{ saving ? 'Guardando...' : 'Guardar y Recibir' }}
          </BaseButton>
        </div>
      </template>
    </BaseModal>

    <BaseModal v-model="showReceiveModal" :title="'Recibir Mercadería — ' + receiveTarget?.numero_orden" size="2xl">
      <div class="space-y-5">
        <div class="p-3 bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800/40 rounded-xl text-xs text-brand-700 dark:text-brand-300 flex items-start gap-2">
          <i class="fa-solid fa-circle-info mt-0.5"></i>
          <span>Cada producto se ingresa como un <strong>lote</strong>. Si tiene vencimiento, completalo para que se aplique el despacho FEFO (los más viejos primero).</span>
        </div>

        <BaseTable
          :columns="[
            { key: 'producto', label: 'Producto' },
            { key: 'cantidad', label: 'Pedido', align: 'center', width: 'w-20' },
            { key: 'cantidad_recibida', label: 'Recibido', align: 'center', width: 'w-20' },
            { key: 'pendiente', label: 'Pendiente', align: 'center', width: 'w-20' },
            { key: 'recibir', label: 'Recibir (unid.)', align: 'center', width: 'w-28' },
            { key: 'vencimiento', label: 'Vencimiento', align: 'center', width: 'w-44' }
          ]"
          :rows="receiveTarget?.items || []"
          compact
        >
          <template #producto="{ row }">
            <span class="text-xs text-slate-700 dark:text-slate-200 font-medium">{{ row.producto }}</span>
            <span v-if="row.upb > 1" class="block text-[10px] text-slate-400">Bulto x{{ row.upb }} · recibís {{ enBultos(receiveCantidades[row.id], row.upb) }}</span>
          </template>
          <template #cantidad="{ row }">
            <span class="text-xs font-mono-data text-slate-700 dark:text-slate-200">{{ row.cantidad }}</span>
          </template>
          <template #cantidad_recibida="{ row }">
            <span class="text-xs font-mono-data text-slate-700 dark:text-slate-200">{{ row.cantidad_recibida || 0 }}</span>
          </template>
          <template #pendiente="{ row }">
            <span class="text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ row.cantidad - (row.cantidad_recibida || 0) }}</span>
          </template>
          <template #recibir="{ row }">
            <BaseInput
              :model-value="receiveCantidades[row.id]"
              type="number"
              placeholder="0"
              size="sm"
              input-class="w-20 text-center font-mono-data"
              @update:modelValue="receiveCantidades[row.id] = Number($event)"
            />
          </template>
          <template #vencimiento="{ row }">
            <BaseInput
              :model-value="receiveVencimientos[row.id] || ''"
              type="date"
              size="sm"
              input-class="text-center"
              @update:modelValue="receiveVencimientos[row.id] = $event"
            />
          </template>
        </BaseTable>

        <div class="flex gap-2 pt-2">
          <BaseButton variant="secondary" class="flex-1" @click="showReceiveModal = false">
            Cancelar
          </BaseButton>
          <BaseButton variant="primary" class="flex-1" :disabled="receiving" @click="confirmarRecepcion">
            <i :class="receiving ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>
            {{ receiving ? 'Confirmando...' : 'Confirmar Recepción' }}
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Modal Ver/Agregar Comentarios -->
    <BaseModal v-model="showVerComentario" :title="`Comentarios — ${verComentarioTarget?.numero_orden || ''}`" size="md">
      <div class="space-y-4">
        <div v-if="verComentarioTarget?.notas" class="bg-slate-50 dark:bg-slate-800 rounded-lg p-3 text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap max-h-48 overflow-y-auto border border-slate-200 dark:border-slate-700">
          {{ verComentarioTarget.notas }}
        </div>
        <p v-else class="text-sm text-slate-400 text-center py-4">Sin comentarios</p>
        <hr class="border-slate-200 dark:border-slate-700" />
        <div class="space-y-2">
          <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block">Agregar comentario</label>
          <textarea
            v-model="comentarioTexto"
            rows="3"
            placeholder="Escribí un comentario..."
            class="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none resize-none transition"
          ></textarea>
        </div>
        <div class="flex gap-2">
          <BaseButton variant="secondary" class="flex-1" @click="showVerComentario = false">Cerrar</BaseButton>
          <BaseButton variant="primary" class="flex-1" :disabled="savingComentario || !comentarioTexto.trim()" @click="guardarComentario">
            <i :class="savingComentario ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-paper-plane'"></i>
            {{ savingComentario ? 'Guardando...' : 'Agregar' }}
          </BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Modal Detalle de Compra -->
    <BaseModal v-model="showDetailModal" :title="`Detalle — ${detailCompra?.numero || ''}`" size="3xl">
      <div v-if="loadingDetail" class="flex items-center justify-center py-16">
        <i class="fa-solid fa-circle-notch animate-spin text-2xl text-brand-500"></i>
      </div>
      <div v-else-if="detailCompra" class="space-y-5">
        <!-- Header info -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Proveedor</div>
            <div class="text-sm font-medium text-slate-900 dark:text-white truncate">{{ detailCompra.proveedor_nombre || '—' }}</div>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Fecha</div>
            <div class="text-sm font-mono-data text-slate-700 dark:text-slate-300">{{ formatFecha(detailCompra.fecha) }}</div>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Estado</div>
            <BaseBadge :variant="estadoBadgeVariant(detailCompra.estado)" size="sm">{{ detailCompra.estado }}</BaseBadge>
          </div>
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3 border border-slate-100 dark:border-slate-800">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold mb-1">Total</div>
            <div class="text-sm font-mono-data font-bold text-brand-600">{{ fc(detailCompra.total) }}</div>
          </div>
        </div>

        <!-- Items -->
        <div>
          <h4 class="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-2">
            Productos ({{ detailCompra.items?.length || 0 }})
          </h4>
          <div class="overflow-x-auto -mx-5 px-5">
            <table class="w-full text-sm">
              <thead>
                <tr class="text-left text-xs border-b border-slate-200 dark:border-slate-700 text-slate-400">
                  <th class="py-2 pr-3 font-medium">Producto</th>
                  <th class="py-2 px-3 font-medium text-center">Ped.</th>
                  <th class="py-2 px-3 font-medium text-center">Rec.</th>
                  <th class="py-2 px-3 font-medium text-right">$ Unit.</th>
                  <th class="py-2 pl-3 font-medium text-right">Subtotal</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in detailCompra.items" :key="item.id"
                    class="border-b border-slate-100 dark:border-slate-800 last:border-0">
                  <td class="py-2 pr-3 text-slate-900 dark:text-white">{{ item.producto_nombre }}</td>
                  <td class="py-2 px-3 text-center font-mono-data text-slate-600 dark:text-slate-400">{{ item.cantidad }}</td>
                  <td class="py-2 px-3 text-center font-mono-data font-semibold"
                      :class="(item.cantidad_recibida || 0) >= item.cantidad ? 'text-emerald-600' : 'text-amber-600'">
                    {{ item.cantidad_recibida || 0 }}
                  </td>
                  <td class="py-2 px-3 text-right font-mono-data text-slate-600 dark:text-slate-400">{{ fc(item.precio_unitario) }}</td>
                  <td class="py-2 pl-3 text-right font-mono-data font-semibold text-slate-900 dark:text-white">{{ fc(item.subtotal) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- Totales -->
        <div class="flex justify-end">
          <div class="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-4 border border-slate-100 dark:border-slate-800 space-y-1.5 min-w-[220px]">
            <div class="flex justify-between text-sm text-slate-500 dark:text-slate-400">
              <span>Subtotal</span>
              <span class="font-mono-data">{{ fc(detailCompra.subtotal) }}</span>
            </div>
            <div class="flex justify-between text-sm text-slate-500 dark:text-slate-400">
              <span>IVA</span>
              <span class="font-mono-data">{{ fc(detailCompra.iva) }}</span>
            </div>
            <div class="flex justify-between text-sm font-bold text-slate-900 dark:text-white pt-1.5 border-t border-slate-200 dark:border-slate-700">
              <span>Total</span>
              <span class="font-mono-data text-brand-600">{{ fc(detailCompra.total) }}</span>
            </div>
          </div>
        </div>

        <!-- Notas -->
        <div v-if="detailCompra.notas" class="bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/40 rounded-xl p-3">
          <div class="text-[10px] uppercase tracking-wider text-amber-600 dark:text-amber-400 font-semibold mb-1">Notas</div>
          <div class="text-xs text-amber-800 dark:text-amber-300 whitespace-pre-wrap">{{ detailCompra.notas }}</div>
        </div>

        <!-- Deshacer -->
        <div v-if="auth.isEncargado && detailCompra.estado !== 'anulada'" class="border-t border-slate-200 dark:border-slate-700 pt-4">
          <BaseButton v-if="!confirmarAnular" variant="ghost" size="sm" @click="confirmarAnular = true">
            <i class="fa-solid fa-rotate-left"></i> {{ textoAnular.boton }}
          </BaseButton>
          <div v-else class="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-900/20 p-3 space-y-3">
            <p class="text-xs text-rose-800 dark:text-rose-200">{{ textoAnular.aviso }}</p>
            <div class="flex gap-2">
              <BaseButton variant="danger" size="sm" :loading="anulando" @click="anularCompra">{{ textoAnular.boton }}</BaseButton>
              <BaseButton variant="secondary" size="sm" :disabled="anulando" @click="confirmarAnular = false">Volver</BaseButton>
            </div>
          </div>
        </div>
      </div>
    </BaseModal>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, nextTick, watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { useCajaStore } from '@/stores/caja'
import api from '@/services/api'
import { formatCurrency as fc, formatDateShort, formatDateTime } from '@/composables/useUtils'
import { useBarcodeScanner } from '@/composables/useBarcodeScanner'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseTable from '@/components/ui/BaseTable.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'

const auth = useAuthStore()
const toast = useToastStore()
const cajaStore = useCajaStore()
const route = useRoute()
const router = useRouter()

const proveedores = ref([])
const productosCatalogo = ref([])
const categorias = ref([])
const sectores = ref([])
const showSectorQuick = ref(false)
const newSectorNombre = ref('')
const sectorQuickItem = ref(null)
let _itemCounter = 0

const compras = ref([])

const showModalCompra = ref(false)
const showReceiveModal = ref(false)
const syncing = ref(false)
const receiving = ref(false)
const saving = ref(false)
const receiveTarget = ref(null)
const receiveCantidades = reactive({})
const receiveVencimientos = reactive({})
const showVerComentario = ref(false)
const verComentarioTarget = ref(null)
const comentarioTexto = ref('')
const savingComentario = ref(false)

const showDetailModal = ref(false)
const detailCompra = ref(null)
const loadingDetail = ref(false)

const nuevaCompra = reactive({
  proveedor_id: null,
  notas: '',
  items: [],
  pagar_con_caja: false,
  medio_pago_caja: 'efectivo',
})
const errorProveedor = ref('')

// Alta rápida de proveedor sin salir de la compra: si el proveedor no está en
// la lista, obligar a ir a Proveedores a crearlo pierde la carga a medio hacer.
const showProvQuick = ref(false)
const newProvNombre = ref('')
const newProvCelular = ref('')
const creandoProveedor = ref(false)

const cajaAbierta = computed(() => !!cajaStore.abierta)

const mediosPagoCaja = [
  { value: 'efectivo', label: 'Efectivo (cajón)' },
  { value: 'debito', label: 'Débito' },
  { value: 'credito', label: 'Crédito' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'smartpoint', label: 'SmartPoint' },
  { value: 'mercadopago_qr', label: 'QR MercadoPago' },
  { value: 'mercadopago_pos', label: 'POS MercadoPago' },
  { value: 'qr_interop', label: 'QR BCRA' },
]

async function quickCreateProveedor() {
  const nombre = newProvNombre.value.trim()
  if (!nombre) {
    toast.warning('Escribí el nombre del proveedor')
    return
  }
  creandoProveedor.value = true
  try {
    const resp = await api.post('/api/proveedores', {
      nombre,
      telefono: newProvCelular.value.trim() || undefined,
    })
    // El backend devuelve el proveedor creado: se elige solo, que es el motivo
    // por el que se abrió el formulario.
    if (resp?.id) {
      await fetchProveedores()
      nuevaCompra.proveedor_id = resp.id
      errorProveedor.value = ''
    }
    newProvNombre.value = ''
    newProvCelular.value = ''
    showProvQuick.value = false
    toast.success(`Proveedor "${nombre}" creado`)
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo crear el proveedor')
  } finally {
    creandoProveedor.value = false
  }
}

const BORRADOR_KEY = 'compras_borrador_v1'
const borradorInfo = ref(false)
const borradorRestaurado = ref(false)
const borradorHora = ref('')
const confirmarDescarte = ref(false)
let _borradorTimer = null

const hayContenidoBorrador = computed(() =>
  nuevaCompra.items.length > 0 || !!nuevaCompra.proveedor_id || !!(nuevaCompra.notas || '').trim()
)

function leerBorrador() {
  try {
    const raw = localStorage.getItem(BORRADOR_KEY)
    if (!raw) return null
    const d = JSON.parse(raw)
    if (!d || !Array.isArray(d.items)) return null
    return d
  } catch {
    return null
  }
}

function escribirBorrador() {
  try {
    if (!hayContenidoBorrador.value) {
      localStorage.removeItem(BORRADOR_KEY)
      borradorInfo.value = false
      return
    }
    const guardadoEn = new Date().toISOString()
    localStorage.setItem(BORRADOR_KEY, JSON.stringify({
      proveedor_id: nuevaCompra.proveedor_id,
      notas: nuevaCompra.notas,
      items: nuevaCompra.items.map(i => ({ ...i, _lookup: false })),
      guardadoEn,
    }))
    borradorInfo.value = true
    borradorHora.value = new Date(guardadoEn).toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' })
  } catch {
    toast.error('No se pudo guardar el borrador en este navegador')
  }
}

function borrarBorrador() {
  clearTimeout(_borradorTimer)
  try { localStorage.removeItem(BORRADOR_KEY) } catch { }
  borradorInfo.value = false
  borradorRestaurado.value = false
  confirmarDescarte.value = false
  borradorHora.value = ''
}

function descartarBorrador() {
  borrarBorrador()
  nuevaCompra.proveedor_id = null
  nuevaCompra.notas = ''
  nuevaCompra.items = []
  nuevaCompra.pagar_con_caja = false
  toast.info('Borrador descartado')
}

function guardarBorradorYCerrar() {
  clearTimeout(_borradorTimer)
  escribirBorrador()
  toast.success(`Borrador guardado (${nuevaCompra.items.length} ítem${nuevaCompra.items.length === 1 ? '' : 's'})`)
  showModalCompra.value = false
}

watch(nuevaCompra, () => {
  if (!showModalCompra.value) return
  clearTimeout(_borradorTimer)
  _borradorTimer = setTimeout(escribirBorrador, 600)
}, { deep: true })

function redondear2(n) {
  return Math.round((Number(n) + Number.EPSILON) * 100) / 100
}

function subtotalMostrado(item) {
  if (item._modo === 'subtotal') return item._subtotal ?? ''
  const t = (Number(item.cantidad) || 0) * (Number(item.precio) || 0)
  return t ? redondear2(t) : ''
}

function recalcularPrecioDesdeSubtotal(item) {
  const cant = Number(item.cantidad) || 0
  const sub = Number(item._subtotal) || 0
  item.precio = cant > 0 ? sub / cant : 0
}

// La carga puede ser por bulto o por unidad; el servidor siempre trabaja en unidades.
function factorDe(item) {
  return item.bulto ? (Number(item.upb) || 1) : 1
}

function unidadesDe(item) {
  return redondear2((Number(item.cantidad) || 0) * factorDe(item))
}

function costoUnidad(item) {
  return (Number(item.precio) || 0) / factorDe(item)
}

function alternarBulto(item) {
  const costo = costoUnidad(item)
  item.bulto = !item.bulto
  if (item._modo !== 'subtotal') item.precio = redondear2(costo * factorDe(item))
}

function cambiarUpb(item, e) {
  item.upb = Math.max(1, Math.floor(Number(e.target.value) || 1))
  e.target.value = item.upb
  if (item.upb === 1) item.bulto = false
}

function enBultos(cantidad, upb) {
  const n = Number(cantidad) || 0
  const bultos = Math.floor(n / upb)
  const sueltas = redondear2(n - bultos * upb)
  return `${bultos} bulto${bultos === 1 ? '' : 's'}${sueltas ? ` + ${sueltas} u` : ''}`
}

function margenItem(item) {
  const costo = costoUnidad(item)
  const venta = Number(item.precio_venta) || 0
  if (costo <= 0 || venta <= 0) return null
  const importe = redondear2(venta - costo)
  return {
    importe,
    pct: Math.round((importe / venta) * 100),
    ok: importe >= 0,
  }
}

function fcMargen(n) {
  return `${n >= 0 ? '+' : '−'}${fc(Math.abs(n))}`
}

const totalMargen = computed(() => {
  let importe = 0
  let venta = 0
  for (const i of nuevaCompra.items) {
    const m = margenItem(i)
    if (!m) continue
    const cant = unidadesDe(i)
    importe += m.importe * cant
    venta += (Number(i.precio_venta) || 0) * cant
  }
  if (!venta) return null
  return { importe: redondear2(importe), pct: Math.round((importe / venta) * 100), ok: importe >= 0 }
})

function onSubtotalInput(item, e) {
  const v = e.target.value
  item._modo = 'subtotal'
  item._subtotal = v === '' ? '' : Number(v)
  recalcularPrecioDesdeSubtotal(item)
}

function onCantidadInput(item, e) {
  item.cantidad = Number(e.target.value) || 0
  if (item._modo === 'subtotal') recalcularPrecioDesdeSubtotal(item)
}

// --- Pegar ticket de proveedor y parsear con IA ---
const ticketOpen = ref(false)
const ticketTexto = ref('')
const ticketParsing = ref(false)
const ticketNoReconocidos = ref([])

async function parsearTicket() {
  const texto = ticketTexto.value.trim()
  if (!texto) {
    toast.warning('Pegá el texto del ticket primero')
    return
  }
  ticketParsing.value = true
  ticketNoReconocidos.value = []
  try {
    const res = await api.post('/api/ia/parsear-ticket', { texto })
    const items = res?.items || res?.data?.items || []
    const noRec = res?.no_reconocidos || res?.data?.no_reconocidos || []
    ticketNoReconocidos.value = noRec
    let agregados = 0
    for (const it of items) {
      const existente = nuevaCompra.items.find(
        (x) => it.codigo_barras && x.codigo_barras === it.codigo_barras
      )
      if (existente) {
        existente.bulto = false
        existente._modo = 'unitario'
        existente.cantidad = it.cantidad || existente.cantidad
        existente.precio = it.precio_unitario || existente.precio
      } else {
        const prod = productosCatalogo.value.find(
          (p) => it.codigo_barras && p.codigo_barras === it.codigo_barras
        )
        if (prod) {
          agregarItemDesdeProducto(prod)
          const ultimo = nuevaCompra.items[nuevaCompra.items.length - 1]
          if (ultimo) {
            if (ultimo.bulto) alternarBulto(ultimo)
            ultimo.cantidad = it.cantidad || ultimo.cantidad
            ultimo.precio = it.precio_unitario || ultimo.precio
          }
        } else {
          const item = _nuevoItem(it.nombre || '', it.codigo_barras || '', it.cantidad || 1, it.precio_unitario || 0)
          nuevaCompra.items.push(item)
        }
      }
      agregados++
    }
    if (agregados) toast.success(`${agregados} artículo(s) detectado(s)`)
    else toast.info('No se detectaron artículos')
  } catch (e) {
    toast.error(e?.response?.data?.detail || e?.message || 'No se pudo analizar el ticket')
  } finally {
    ticketParsing.value = false
  }
}

// --- Búsqueda de productos ---
const busqueda = ref('')
const resultados = ref([])
const dropdownAbierto = ref(false)
const indiceResaltado = ref(0)
const busquedaInputRef = ref(null)
let _debounceTimer = null

// --- Escáner de cámara ---
const { scannerOpen, scannerError, videoEl, openScanner, closeCamera } = useBarcodeScanner({
  continuous: false,
  onDetect: async (raw) => {
    const local = productosCatalogo.value.find(p => p.codigo_barras === raw)
    if (local) {
      agregarItemDesdeProducto(local)
      toast.success(`Agregado: ${local.nombre}`)
    } else {
      busqueda.value = raw
      buscarProductos(raw)
      if (!resultados.value.length) {
        crearProductoNuevoDesdeBusqueda()
        toast.warning('Código no encontrado. Completá los datos del producto nuevo.')
      }
    }
    nextTick(() => busquedaInputRef.value?.focus())
  },
})

function _nuevoItem(producto = '', codigo_barras = '', cantidad = 1, precio = 0) {
  _itemCounter++
  return {
    _key: `item-${_itemCounter}-${Date.now()}`,
    _productoId: null,
    _lookup: false,
    _fuente: null,
    producto,
    codigo_barras,
    cantidad,
    precio,
    _modo: 'unitario',
    _subtotal: '',
    bulto: false,
    upb: 1,
    marca: '',
    precio_venta: 0,
    vencimiento: '',
    categoria_id: null,
    sector_id: null,
  }
}

function esNuevoProducto(item) {
  if (!item) return false
  const nombre = (item.producto || '').trim().toLowerCase()
  const code = (item.codigo_barras || '').trim()
  const existe = productosCatalogo.value.some(p =>
    (code && p.codigo_barras === code) ||
    (nombre && p.nombre && p.nombre.toLowerCase() === nombre)
  )
  return !existe && (!!nombre || !!code)
}

const totalCompra = computed(() =>
  nuevaCompra.items.reduce((sum, i) => sum + ((Number(i.cantidad) || 0) * (Number(i.precio) || 0)), 0)
)

// --- Ordenamiento de ítems ---
const sortMode = ref('nuevos')
const sortOptions = [
  { key: 'nuevos', label: 'Últimos cargados', icon: 'fa-arrow-down-short-wide' },
  { key: 'antiguos', label: 'Primeros cargados', icon: 'fa-arrow-up-short-wide' },
  { key: 'az', label: 'Alfabético A-Z', icon: 'fa-arrow-down-a-z' },
  { key: 'za', label: 'Alfabético Z-A', icon: 'fa-arrow-up-z-a' },
  { key: 'precio', label: 'Precio', icon: 'fa-dollar-sign' },
]
const sortActual = computed(() => sortOptions.find(o => o.key === sortMode.value) || sortOptions[0])

const itemsOrdenados = computed(() => {
  const arr = [...nuevaCompra.items]
  switch (sortMode.value) {
    case 'antiguos': return arr
    case 'az': return arr.sort((a, b) => (a.producto || '').localeCompare(b.producto || '', 'es'))
    case 'za': return arr.sort((a, b) => (b.producto || '').localeCompare(a.producto || '', 'es'))
    case 'precio': return arr.sort((a, b) => (Number(b.precio) || 0) - (Number(a.precio) || 0))
    case 'nuevos':
    default: return arr.reverse()
  }
})

function ciclarOrden() {
  const i = sortOptions.findIndex(o => o.key === sortMode.value)
  sortMode.value = sortOptions[(i + 1) % sortOptions.length].key
}

onMounted(async () => {
  borradorInfo.value = !!leerBorrador()
  await Promise.all([fetchCompras(), fetchProveedores(), fetchProductosCatalogo(), fetchCategorias(), fetchSectores()])
  // Saber si la caja está abierta antes de ofrecer pagar la mercadería con ella.
  await cajaStore.fetchEstado()
  const detalleId = route.query.detalle
  if (detalleId) {
    const compra = compras.value.find(c => c.id === Number(detalleId))
    if (compra) openDetailModal(compra)
    router.replace({ query: {} })
  }
})

onUnmounted(() => {
  clearTimeout(_debounceTimer)
  clearTimeout(_borradorTimer)
  closeCamera()
})

async function fetchCompras() {
  try {
    const data = await api.get('/api/compras?page_size=200')
    if (Array.isArray(data)) {
      compras.value = data.map(c => {
        const items = (c.items || []).map(i => ({
          id: i.id,
          producto: i.producto_nombre || '',
          upb: i.unidades_por_bulto || 1,
          cantidad: i.cantidad || 0,
          cantidad_recibida: i.cantidad_recibida || 0,
          precio: i.precio_unitario || 0,
          subtotal: i.subtotal || 0,
        }))
        const total_cantidad = items.reduce((s, i) => s + i.cantidad, 0)
        const total_pendiente = items.reduce((s, i) => s + Math.max(0, i.cantidad - (i.cantidad_recibida || 0)), 0)
        return {
          id: c.id,
          numero_orden: c.numero,
          proveedor: c.proveedor_nombre || '',
          proveedor_telefono: c.proveedor_telefono || '',
          total: c.total || 0,
          estado: c.estado || '',
          fecha: c.fecha ? formatDateShort(c.fecha) : '',
          fecha_hora: c.fecha ? formatDateTime(c.fecha) : '',
          notas: c.notas || '',
          total_cantidad,
          total_pendiente,
          items,
        }
      })
    }
  } catch { /* fallback to mock */ }
}

async function fetchProveedores() {
  try {
    const data = await api.get('/api/proveedores?page_size=200')
    if (data && data.length) proveedores.value = data
  } catch { /* fallback to mock */ }
}

async function fetchProductosCatalogo() {
  try {
    const data = await api.get('/api/productos?page_size=100000')
    if (data && data.length) productosCatalogo.value = data
  } catch { /* fallback to mock */ }
}

async function fetchCategorias() {
  try {
    const data = await api.get('/api/categorias')
    if (data && data.length) categorias.value = data
  } catch { /* fallback to mock */ }
}

async function fetchSectores() {
  try {
    const data = await api.get('/api/sectores')
    if (Array.isArray(data)) sectores.value = data
  } catch { /* sin red: se queda con lo cargado */ }
}

async function quickCreateSector() {
  const nombre = newSectorNombre.value.trim()
  if (!nombre) return
  try {
    const resp = await api.post('/api/sectores', { nombre })
    if (resp && resp.id) {
      const ya_esta = sectores.value.some(s => s.id === resp.id)
      if (!ya_esta) sectores.value = [...sectores.value, resp]
      const destino = sectorQuickItem.value
      if (destino && nuevaCompra.items.includes(destino)) destino.sector_id = resp.id
      toast.success(`Sector "${resp.nombre}" creado`)
    }
  } catch (e) {
    toast.error(e.message || 'Error al crear sector')
  }
  cerrarSectorQuick()
}

function abrirSectorQuick(item) {
  sectorQuickItem.value = item
  showSectorQuick.value = true
  nextTick(() => document.getElementById('nuevo-sector-compra')?.focus())
}

function cerrarSectorQuick() {
  showSectorQuick.value = false
  sectorQuickItem.value = null
  newSectorNombre.value = ''
}

async function syncData() {
  syncing.value = true
  try {
  await Promise.all([fetchCompras(), fetchProveedores(), fetchProductosCatalogo(), fetchCategorias(), fetchSectores()])
    toast.success('Datos sincronizados')
  } catch {
    toast.warning('Error al sincronizar')
  } finally {
    syncing.value = false
  }
}

function estadoCompraClass(estado) {
  const map = {
    'pendiente': 'bg-amber-50 text-amber-700',
    'parcial': 'bg-blue-50 text-blue-700',
    'recibida': 'bg-emerald-50 text-emerald-700',
    'anulada': 'bg-rose-50 text-rose-700',
  }
  return map[estado] || 'bg-slate-50 text-slate-600'
}

function estadoBadgeVariant(estado) {
  const map = {
    'pendiente': 'warning',
    'parcial': 'info',
    'recibida': 'success',
    'anulada': 'danger',
  }
  return map[estado] || 'default'
}

function formatFecha(fechaStr) {
  return formatDateShort(fechaStr)
}

const confirmarAnular = ref(false)
const anulando = ref(false)

const textoAnular = computed(() => {
  const estado = detailCompra.value?.estado
  if (estado === 'parcial') {
    return {
      boton: 'Cancelar lo que falta',
      aviso: 'Lo que ya entró queda en stock y se le debe al proveedor. Lo que falta deja de esperarse.',
    }
  }
  if (estado === 'recibida') {
    return {
      boton: 'Anular compra',
      aviso: 'La mercadería sale del stock y deja de deberse. Solo se puede si no se vendió nada de esta compra y no tiene pagos.',
    }
  }
  return { boton: 'Anular pedido', aviso: 'El pedido queda anulado. No había entrado mercadería.' }
})

async function anularCompra() {
  anulando.value = true
  try {
    const resp = await api.putFull(`/api/compras/${detailCompra.value.id}/anular`)
    toast.success(resp?.message || 'Listo')
    showDetailModal.value = false
    await Promise.all([fetchCompras(), fetchProductosCatalogo()])
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'No se pudo anular')
  } finally {
    anulando.value = false
  }
}

async function openDetailModal(compra) {
  confirmarAnular.value = false
  loadingDetail.value = true
  detailCompra.value = null
  showDetailModal.value = true
  try {
    const data = await api.get(`/api/compras/${compra.id}`)
    if (data) detailCompra.value = data
  } catch (e) {
    toast.error('Error al cargar el detalle: ' + (e?.message || ''))
    showDetailModal.value = false
  } finally {
    loadingDetail.value = false
  }
}

function abrirModalNuevaCompra() {
  const borrador = leerBorrador()
  nuevaCompra.proveedor_id = borrador?.proveedor_id || null
  nuevaCompra.notas = borrador?.notas || ''
  nuevaCompra.items = borrador ? borrador.items.map(i => ({ ...i, _lookup: false })) : []
  borradorRestaurado.value = !!borrador
  confirmarDescarte.value = false
  borradorHora.value = borrador?.guardadoEn
    ? new Date(borrador.guardadoEn).toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' })
    : ''
  errorProveedor.value = ''
  busqueda.value = ''
  resultados.value = []
  dropdownAbierto.value = false
  showModalCompra.value = true
  nextTick(() => busquedaInputRef.value?.focus())
}

function onProveedorChange(val) {
  nuevaCompra.proveedor_id = Number(val)
  if (nuevaCompra.proveedor_id) errorProveedor.value = ''
}

// --- Búsqueda de productos ---
function onBusquedaInput() {
  clearTimeout(_debounceTimer)
  if (busqueda.value.trim().length < 2) {
    resultados.value = []
    dropdownAbierto.value = false
    return
  }
  _debounceTimer = setTimeout(() => buscarProductos(busqueda.value), 150)
}

const norm = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')

function buscarProductos(q) {
  const query = norm(q.trim())
  if (!query) { resultados.value = []; dropdownAbierto.value = false; return }
  const scored = []
  for (const p of productosCatalogo.value) {
    const nombre = norm(p.nombre)
    const barcode = norm(p.codigo_barras)
    let score = -1
    if (barcode === query) score = 0
    else if (nombre === query) score = 1
    else if (nombre.startsWith(query)) score = 2
    else if (nombre.includes(query) || barcode.includes(query)) score = 3
    if (score >= 0) scored.push({ p, score })
  }
  scored.sort((a, b) => a.score - b.score || a.p.nombre.localeCompare(b.p.nombre))
  resultados.value = scored.slice(0, 8).map(s => s.p)
  indiceResaltado.value = 0
  dropdownAbierto.value = true
}

function onBusquedaFocus() {
  if (busqueda.value.trim().length >= 2) buscarProductos(busqueda.value)
}

function onBusquedaBlur() {
  setTimeout(() => { dropdownAbierto.value = false }, 150)
}

function onBusquedaKeydown(e) {
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    indiceResaltado.value = Math.min(indiceResaltado.value + 1, resultados.value.length - 1)
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    indiceResaltado.value = Math.max(indiceResaltado.value - 1, 0)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    // Búsqueda síncrona: el escáner USB escribe y da Enter más rápido
    // que el debounce, así que forzamos la búsqueda antes de decidir.
    if (busqueda.value.trim().length >= 2) {
      buscarProductos(busqueda.value)
    }
    if (resultados.value.length) {
      seleccionarResultado(resultados.value[indiceResaltado.value])
    } else if (busqueda.value.trim()) {
      crearProductoNuevoDesdeBusqueda()
    }
  } else if (e.key === 'Escape') {
    dropdownAbierto.value = false
  }
}

function seleccionarResultado(prod) {
  const item = agregarItemDesdeProducto(prod)
  busqueda.value = ''
  resultados.value = []
  dropdownAbierto.value = false
  if (item) focoEnProducto(item)
}

function crearProductoNuevoDesdeBusqueda() {
  const texto = busqueda.value.trim()
  if (!texto) return
  const esCodigo = /^\d{8,14}$/.test(texto)
  const item = _nuevoItem(esCodigo ? texto : texto, esCodigo ? texto : '')
  nuevaCompra.items.push(item)
  busqueda.value = ''
  resultados.value = []
  dropdownAbierto.value = false
  if (esCodigo) {
    // Producto nuevo con código: lookup en background, foco vuelve al
    // buscador para seguir escaneando mientras busca.
    lookupProducto(item)
    nextTick(() => busquedaInputRef.value?.focus())
  } else {
    // Sin código (nombre tipeado): entra al producto para completar datos.
    focoEnProducto(item)
  }
}

function focoEnProducto(item) {
  nextTick(() => {
    const el = document.querySelector(`[data-qty-key="${item._key}"]`)
    el?.focus()
    el?.select()
  })
}

// --- Items ---
function agregarItemDesdeProducto(prod) {
  const existente = nuevaCompra.items.find(i => i.codigo_barras && i.codigo_barras === prod.codigo_barras)
  if (existente) {
    existente.cantidad = (Number(existente.cantidad) || 0) + 1
    return existente
  }
  const item = _nuevoItem(prod.nombre, prod.codigo_barras || '')
  item._productoId = prod.id || null
  item.upb = Number(prod.unidades_por_bulto) || 1
  item.bulto = item.upb > 1
  item.precio = redondear2((prod.precio_costo || prod.precio_referencia || 0) * factorDe(item))
  item.precio_venta = prod.precio_unidad ?? prod.precio_venta ?? 0
  item._ventaOriginal = item.precio_venta
  item.marca = prod.marca || ''
  item.sector_id = prod.sector_id || null
  nuevaCompra.items.push(item)
  if (item._productoId) fetchUltimoCompra(item)
  return item
}

function cambiarCantidad(item, delta) {
  item.cantidad = Math.max(1, (Number(item.cantidad) || 0) + delta)
  if (item._modo === 'subtotal') recalcularPrecioDesdeSubtotal(item)
}

// --- Última compra (bajo demanda al expandir fila) ---
const ultimoCompraCache = reactive({})

async function fetchUltimoCompra(item) {
  if (!item._productoId || ultimoCompraCache[item._productoId] !== undefined) return
  ultimoCompraCache[item._productoId] = null
  try {
    const data = await api.get(`/api/productos/${item._productoId}/info-detallada`)
    if (data) {
      const ult = data.historial_compras?.[0] || null
      ultimoCompraCache[item._productoId] = ult
        ? { precio_unitario: ult.precio_unitario, proveedor: ult.proveedor, fecha: ult.fecha }
        : null
    }
  } catch { /* se queda en null */ }
}

async function lookupProducto(rawItem) {
  const code = (rawItem.codigo_barras || '').trim()
  if (!code || code.length < 8 || rawItem._lookup) return
  // Resolver el proxy reactivo: el objeto raw no dispara re-render.
  const item = nuevaCompra.items.find(i => i._key === rawItem._key) || rawItem
  item._lookup = true
  toast.info(`Buscando información de ${item.producto || code}...`)
  try {
    const resp = await api.post('/api/productos/lookup', { barcode: code })
    if (resp) {
      if (resp.nombre) item.producto = resp.nombre
      if (resp.marca) item.marca = resp.marca
      if (resp.precio_referencia) item.precio = resp.precio_referencia
      if (resp.precio_venta) item.precio_venta = resp.precio_venta
      if (resp.categoria) {
        const cat = categorias.value.find(c => c.nombre === resp.categoria)
        if (cat) item.categoria_id = cat.id
      }
      item._fuente = resp.fuente || 'externa'
      toast.success(`✓ ${resp.nombre || code} — encontrado en ${resp.fuente || 'fuente externa'}`)
    } else {
      item._fuente = null
      toast.info(`${code}: no encontrado en fuentes externas`)
    }
  } catch {
    item._fuente = null
    toast.info(`${code}: búsqueda sin resultados`)
  }
  item._lookup = false
}

function onItemKeydown(e) {
  if (e.key === 'Enter') {
    e.preventDefault()
    busqueda.value = ''
    resultados.value = []
    dropdownAbierto.value = false
    nextTick(() => busquedaInputRef.value?.focus())
    return
  }
  if (e.key === 'Tab') {
    const row = e.currentTarget
    const fields = Array.from(row.querySelectorAll('input, select'))
    if (fields.length < 2) return
    e.preventDefault()
    const current = fields.indexOf(document.activeElement)
    let next
    if (e.shiftKey) {
      next = current <= 0 ? fields.length - 1 : current - 1
    } else {
      next = current >= fields.length - 1 ? 0 : current + 1
    }
    fields[next].focus()
  }
}

function quitarItem(item) {
  const i = nuevaCompra.items.findIndex(x => x._key === item._key)
  if (i !== -1) nuevaCompra.items.splice(i, 1)
}

async function guardarCompra(recibir) {
  errorProveedor.value = ''
  if (!nuevaCompra.proveedor_id) {
    errorProveedor.value = 'Seleccioná un proveedor'
    return
  }
  if (!nuevaCompra.items.length) {
    toast.warning('Agregá al menos un ítem')
    return
  }
  const sinCantidad = nuevaCompra.items.filter(i => !(Number(i.cantidad) > 0))
  if (sinCantidad.length) {
    toast.warning(`Falta la cantidad de: ${sinCantidad.map(i => i.producto).join(', ')}`)
    return
  }
  const sinPrecio = nuevaCompra.items.filter(i => !i.precio)
  if (sinPrecio.length) {
    toast.warning(`Ítems sin precio: ${sinPrecio.map(i => i.producto).join(', ')}`)
  }
  saving.value = true
  try {
    const payload = {
      proveedor_id: nuevaCompra.proveedor_id,
      notas: nuevaCompra.notas,
      recibir_directo: recibir,
      pagar_con_caja: !!nuevaCompra.pagar_con_caja && cajaAbierta.value,
      medio_pago_caja: nuevaCompra.medio_pago_caja || 'efectivo',
      items: nuevaCompra.items.map(i => ({
        producto_id: i._productoId || null,
        producto: i.producto,
        codigo_barras: i.codigo_barras || '',
        cantidad: unidadesDe(i),
        precio: costoUnidad(i),
        unidades_por_bulto: i.upb || 1,
        marca: i.marca || '',
        precio_venta: i.precio_venta || 0,
        // Solo si se tocó en esta carga: un borrador viejo no pisa un precio nuevo.
        cambiar_precio_venta: !!i._productoId && Number(i.precio_venta) > 0
          && i._ventaOriginal !== undefined && Number(i.precio_venta) !== Number(i._ventaOriginal),
        categoria_id: i.categoria_id || null,
        sector_id: i.sector_id || null,
        vencimiento: i.vencimiento || null,
      })),
    }
    const resp = await api.postFull('/api/compras', payload)
    toast.success(resp?.message || (recibir ? 'Mercadería cargada y recibida' : 'Pedido guardado'))
    borrarBorrador()
    showModalCompra.value = false
    await fetchCompras()
    await fetchProductosCatalogo()
    // Si se pagó con la caja, el saldo cambió: refrescarlo sin recargar.
    if (payload.pagar_con_caja) await cajaStore.fetchEstado()
  } catch (e) {
    toast.error(e.message || 'Error al guardar compra')
  } finally {
    saving.value = false
  }
}

function openReceiveModal(compra) {
  receiveTarget.value = compra
  Object.keys(receiveCantidades).forEach(k => delete receiveCantidades[k])
  Object.keys(receiveVencimientos).forEach(k => delete receiveVencimientos[k])
  compra.items.forEach(item => {
    receiveCantidades[item.id] = item.cantidad - (item.cantidad_recibida || 0)
  })
  showReceiveModal.value = true
}

async function confirmarRecepcion() {
  if (!receiveTarget.value) return
  const tieneCantidad = Object.values(receiveCantidades).some(v => v > 0)
  if (!tieneCantidad) {
    toast.warning('Ingresá al menos una cantidad a recibir')
    return
  }
  receiving.value = true
  try {
    const payload = {
      cantidades: { ...receiveCantidades },
      vencimientos: { ...receiveVencimientos },
    }
    const resp = await api.putFull(`/api/compras/${receiveTarget.value.id}/recibir`, payload)
    toast.success(resp?.message || 'Recepción registrada')
    showReceiveModal.value = false
    await fetchCompras()
  } catch (e) {
    toast.error(e?.data?.detail || e?.message || 'Error al confirmar recepción')
  } finally {
    receiving.value = false
  }
}

function openVerComentario(row) {
  verComentarioTarget.value = row
  comentarioTexto.value = ''
  showVerComentario.value = true
}

async function guardarComentario() {
  if (!comentarioTexto.value.trim() || !verComentarioTarget.value) return
  savingComentario.value = true
  try {
    const resp = await api.post(`/api/compras/${verComentarioTarget.value.id}/comentario`, { texto: comentarioTexto.value.trim() })
    if (resp && resp.notas) {
      verComentarioTarget.value.notas = resp.notas
      const compra = compras.value.find(c => c.id === verComentarioTarget.value.id)
      if (compra) compra.notas = resp.notas
    }
    comentarioTexto.value = ''
    toast.success('Comentario agregado')
  } catch {
    toast.error('Error al guardar comentario')
  } finally {
    savingComentario.value = false
  }
}
</script>
