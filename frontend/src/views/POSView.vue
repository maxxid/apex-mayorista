<template>
  <div class="space-y-5">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div>
        <p class="text-sm text-slate-500 dark:text-slate-400">Punto de Venta rápido</p>
      </div>
      <div class="flex items-center gap-3">
        <BaseButton
          v-if="recargaHabilitada"
          variant="secondary"
          size="sm"
          title="Cargar saldo / recargas"
          @click="abrirModalRecarga"
        >
          <i class="fa-solid fa-mobile-screen-button mr-1"></i> Recarga
        </BaseButton>
        <button
          type="button"
          class="w-9 h-9 rounded-xl flex items-center justify-center border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          :title="showStatsPanel ? 'Ocultar panel lateral' : 'Mostrar panel lateral'"
          @click="toggleStatsPanel"
        >
          <i :class="showStatsPanel ? 'fa-solid fa-chevron-right' : 'fa-solid fa-chevron-left'" class="text-sm"></i>
        </button>
        <BaseBadge variant="default" size="sm">
          <i class="fa-solid fa-user mr-1"></i>
          {{ auth.currentUser?.nombre || auth.currentUser?.username }}
        </BaseBadge>
        <BaseBadge :variant="chipCaja.variant" size="sm" :dot="true" :title="chipCaja.titulo || undefined">
          {{ chipCaja.texto }}
        </BaseBadge>
        <button
          v-if="carritoStore.cantidadCarritos > 1"
          type="button"
          class="relative w-9 h-9 rounded-xl flex items-center justify-center border border-slate-200 dark:border-slate-700 text-brand-600 dark:text-brand-400 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition-colors"
          title="Cambiar de carrito"
          @click="showCarritoMenu = !showCarritoMenu"
        >
          <i class="fa-solid fa-layer-group text-sm"></i>
          <span class="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-brand-500 text-white text-[8px] font-bold flex items-center justify-center">{{ carritoStore.cantidadCarritos }}</span>
        </button>
      </div>
    </div>

    <!-- Tickets sospechosos banner -->
    <Transition
      enter-active-class="transition duration-300 ease-out-expo"
      enter-from-class="opacity-0 -translate-y-2"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 -translate-y-2"
    >
      <div
        v-if="hasSuspicious && showSusWarning"
        class="p-3 rounded-2xl border bg-amber-50 dark:bg-amber-900/20 border-amber-200 dark:border-amber-800/50 flex items-center gap-3"
      >
        <div class="w-10 h-10 rounded-xl bg-amber-100 dark:bg-amber-800/40 flex items-center justify-center text-amber-600 dark:text-amber-300 shrink-0">
          <i class="fa-solid fa-clock-rotate-left text-lg"></i>
        </div>
        <div class="flex-1">
          <p class="text-sm font-bold text-amber-800 dark:text-amber-200">{{ carritoStore.sospechosos.length }} carrito(s) abierto(s) hace más de 2 horas</p>
          <p class="text-xs text-amber-600 dark:text-amber-300">Posible fraude. Revisá el carrito y confirmalo o descartalo desde el selector de carritos.</p>
        </div>
        <button type="button" class="shrink-0 w-7 h-7 rounded-lg flex items-center justify-center text-amber-400 hover:text-amber-600 hover:bg-amber-100 dark:hover:bg-amber-800/40 transition" @click="showSusWarning = false">
          <i class="fa-solid fa-xmark"></i>
        </button>
      </div>
    </Transition>

    <!-- Caja cerrada banner -->
    <Transition
      enter-active-class="transition duration-300 ease-out-expo"
      enter-from-class="opacity-0 -translate-y-2"
      enter-to-class="opacity-100 translate-y-0"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100 translate-y-0"
      leave-to-class="opacity-0 -translate-y-2"
    >
      <div
        v-if="!cajaStore.abierta"
        class="p-4 rounded-2xl border bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800/50 flex items-center gap-4"
      >
        <div class="w-12 h-12 rounded-xl bg-red-100 dark:bg-red-800/40 flex items-center justify-center text-red-600 dark:text-red-300 shrink-0">
          <i class="fa-solid fa-lock text-xl"></i>
        </div>
        <div class="flex-1">
          <p class="text-sm font-bold text-red-800 dark:text-red-200">La caja está cerrada</p>
          <p class="text-xs text-red-600 dark:text-red-300">Abrila desde acá para poder confirmar ventas.</p>
        </div>
        <BaseButton variant="primary" size="sm" @click="abrirCajaDesdePos()">Abrir caja</BaseButton>
      </div>
    </Transition>

    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6">
      <!-- COLUMN 1: Product Catalog (5 cols) -->
      <div :class="showStatsPanel ? 'xl:col-span-5' : 'xl:col-span-8'" class="space-y-4">
        <BaseCard padding="md">
          <BaseInput
            ref="barcodeInput"
            v-model="posLookupCode"
            label="Buscar producto"
            placeholder="Escanear o buscar por nombre, marca o código..."
            input-class="font-mono-data"
            size="lg"
          @input="handlePOSInput"
          @enter="handleUnifiedEnter()"
          @keydown="handleBuscadorKeydown"
          >
            <template #label>
              Buscar producto
              <span class="relative inline-flex align-middle">
                <button
                  ref="barcodeHelpBtn"
                  type="button"
                  class="ml-1 w-4 h-4 rounded-full bg-slate-200 dark:bg-slate-700 text-[10px] font-bold leading-none text-slate-500 dark:text-slate-300 hover:bg-brand-500 hover:text-white transition-colors cursor-help"
                  @mouseenter="openBarcodeHelp"
                  @mouseleave="closeBarcodeHelp"
                  @focus="openBarcodeHelp"
                  @blur="closeBarcodeHelp"
                  @click.stop
                >
                  ?
                </button>
                <Teleport to="body">
                  <div
                    v-show="showBarcodeHelp && barcodeHelpPos.left !== null"
                    :style="{ top: barcodeHelpPos.top + 'px', left: barcodeHelpPos.left + 'px' }"
                    class="fixed z-[100] w-[240px] bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl shadow-lg p-3 text-slate-600 dark:text-slate-300 text-xs leading-relaxed pointer-events-none"
                  >
                    <p class="font-semibold text-slate-800 dark:text-slate-100 mb-1.5"><i class="fa-solid fa-barcode mr-1 text-brand-500"></i>Uso del campo</p>
                    <ul class="space-y-1 list-none">
                      <li><i class="fa-solid fa-wand-magic-sparkles text-emerald-500 mr-1"></i>Escaneá un código: se agrega solo al carrito.</li>
                      <li><i class="fa-solid fa-bolt text-amber-500 mr-1"></i>Si no existe, se busca online y podés crearlo.</li>
                      <li><i class="fa-solid fa-plus text-brand-500 mr-1"></i>Alta rápida: <code class="font-mono bg-slate-100 dark:bg-slate-700 px-1 rounded">*Nombre*Precio</code> + Enter.</li>
                      <li><i class="fa-solid fa-rotate-right text-slate-400 mr-1"></i>Lo escaneado queda en "Escaneos Recientes".</li>
                      <li><i class="fa-solid fa-keyboard text-slate-400 mr-1"></i>Tab: pasa al medio de pago (←→ elige, Enter va a Confirmar).</li>
                    </ul>
                  </div>
                </Teleport>
              </span>
            </template>
            <template #prefix>
              <i class="fa-solid fa-barcode text-slate-400"></i>
            </template>
            <template #suffix>
              <button
                type="button"
                :aria-label="scannerOpen ? 'Detener escáner' : 'Escanear con cámara'"
                class="w-8 h-8 rounded-lg flex items-center justify-center transition-colors"
                :class="scannerOpen ? 'text-brand-600 dark:text-brand-400 bg-brand-50 dark:bg-brand-900/30' : 'text-slate-400 hover:text-brand-500'"
                @click="scannerOpen ? closeCamera() : openScanner()"
              >
                <i :class="scannerOpen ? 'fa-solid fa-camera-rotate' : 'fa-solid fa-camera'"></i>
              </button>
            </template>
          </BaseInput>

          <!-- Escáner de cámara inline: se ve el carrito mientras escaneás -->
          <div v-if="scannerOpen" class="relative mt-3 rounded-xl overflow-hidden bg-black aspect-[4/3] sm:aspect-video">
            <video ref="videoEl" class="w-full h-full object-cover" autoplay muted playsinline></video>
            <div v-if="detectedFlash" class="absolute inset-0 bg-emerald-400/30 ring-4 ring-inset ring-emerald-400 pointer-events-none"></div>
          </div>
          <div v-else-if="scannerError" class="mt-3 text-amber-600 text-xs">{{ scannerError }}</div>

          <!-- Lookup result -->
          <Transition
            enter-active-class="transition duration-200 ease-out-expo"
            enter-from-class="opacity-0 translate-y-1"
            enter-to-class="opacity-100 translate-y-0"
            leave-active-class="transition duration-150 ease-in"
            leave-from-class="opacity-100 translate-y-0"
            leave-to-class="opacity-0 translate-y-1"
          >
            <div v-if="lookupProduct._loading || lookupProduct._searchingExternal || lookupProduct.id || lookupProduct._searched || lookupProduct._manualEntry" class="mt-3">
              <!-- Loading local -->
              <div v-if="lookupProduct._loading" class="flex items-center justify-center py-6">
                <i class="fa-solid fa-circle-notch fa-spin text-brand-500 text-xl"></i>
                <span class="ml-2 text-sm text-slate-500 dark:text-slate-400">Buscando en base local...</span>
              </div>
              <!-- Searching external with spinning border -->
              <div v-else-if="lookupProduct._searchingExternal" class="lookup-external-searching relative p-[2px] rounded-xl overflow-hidden">
                <div class="absolute inset-0 bg-gradient-to-r from-orange-500 via-amber-400 to-orange-600 animate-spin-slow"></div>
                <div class="relative bg-slate-900 rounded-[10px] p-4">
                  <div class="flex items-center gap-3 mb-3">
                    <div class="w-10 h-10 rounded-lg bg-orange-500/20 flex items-center justify-center text-orange-400 shrink-0">
                      <i class="fa-solid fa-globe text-lg animate-pulse"></i>
                    </div>
                    <div class="flex-1 min-w-0">
                      <p class="text-sm font-bold text-white truncate">Buscando en fuentes externas...</p>
                      <p class="text-xs text-slate-400">{{ lookupProduct._barcode || '' }}</p>
                    </div>
                    <i class="fa-solid fa-circle-notch fa-spin text-orange-400 text-xl"></i>
                  </div>
                  <div class="flex flex-wrap gap-2">
                    <BaseBadge variant="warning" size="xs">
                      <i class="fa-solid fa-magnifying-glass mr-1"></i> Carrefour
                    </BaseBadge>
                    <BaseBadge variant="warning" size="xs">
                      <i class="fa-solid fa-magnifying-glass mr-1"></i> Vea
                    </BaseBadge>
                    <BaseBadge variant="warning" size="xs">
                      <i class="fa-solid fa-magnifying-glass mr-1"></i> Disco
                    </BaseBadge>
                  </div>
                  <p class="text-[10px] text-slate-500 mt-2">Podés seguir escaneando mientras tanto</p>
                </div>
              </div>
              <!-- Found externally or locally -->
              <div v-else-if="lookupProduct.id" class="p-3 bg-brand-50 dark:bg-brand-900/20 border border-brand-100 dark:border-brand-800/40 rounded-xl">
                <div class="flex items-start justify-between">
                  <div class="flex items-start gap-3">
                    <div class="w-12 h-12 rounded-xl bg-brand-100 dark:bg-brand-800/40 flex items-center justify-center text-brand-600 dark:text-brand-300 shrink-0">
                      <i class="fa-solid fa-box text-lg"></i>
                    </div>
                    <div class="flex-1 min-w-0">
                      <p class="text-sm font-bold text-slate-900 dark:text-white truncate">{{ lookupProduct.nombre }}</p>
                      <p class="text-xs text-slate-500 dark:text-slate-400">{{ lookupProduct.marca }}</p>
                      <div class="flex items-center gap-3 mt-1.5">
                        <span class="text-sm font-bold font-mono-data text-brand-600 dark:text-brand-400">{{ fc(lookupProduct.precio_venta) }}</span>
                        <BaseBadge variant="default" size="xs">Stock: {{ lookupProduct.stock_actual }}</BaseBadge>
                      </div>
                    </div>
                  </div>
                  <button type="button" class="w-7 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800 transition" @click="closeLookupPanel">
                    <i class="fa-solid fa-xmark text-sm"></i>
                  </button>
                </div>
                <div class="flex items-center gap-2 mt-3">
                  <div class="relative">
                    <input
                      v-model.number="lookupProduct._qty"
                      type="number"
                      min="1"
                      placeholder="1"
                      class="w-16 pl-6 pr-2 py-1.5 text-sm text-center font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                    >
                    <span class="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-slate-400">u.</span>
                  </div>
                  <div class="relative flex-1">
                    <span class="absolute left-2 top-1/2 -translate-y-1/2 text-sm text-slate-400">$</span>
                    <input
                      v-model.number="lookupProduct._price"
                      type="number"
                      step="0.01"
                      placeholder="0.00"
                      class="w-full pl-6 pr-2 py-1.5 text-sm text-center font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                    >
                  </div>
                  <BaseButton size="sm" @click="addFoundToCart">
                    <i class="fa-solid fa-plus mr-1"></i> {{ lookupProduct.codigo_barras }}
                  </BaseButton>
                </div>
              </div>
              <!-- Manual entry (not found externally) -->
              <div v-else-if="lookupProduct._manualEntry" class="p-3 bg-red-50 dark:bg-red-900/20 border-2 border-red-400 dark:border-red-600 rounded-xl">
                <div class="flex items-center justify-between mb-3">
                  <div class="flex items-center gap-2">
                    <i class="fa-solid fa-circle-xmark text-red-500"></i>
                    <p class="text-xs font-bold text-red-700 dark:text-red-300">No encontrado en fuentes externas</p>
                  </div>
                  <button type="button" class="w-7 h-7 rounded-lg flex items-center justify-center text-red-400 hover:text-red-600 hover:bg-red-100 dark:hover:bg-red-900/40 transition" @click="closeLookupPanel">
                    <i class="fa-solid fa-xmark text-sm"></i>
                  </button>
                </div>
                <p class="text-[10px] text-red-600 dark:text-red-400 mb-3">Ingresá los datos manualmente. Se guardará como <strong>*MANUAL*</strong> para revisión posterior.</p>
                <div class="space-y-2">
                  <BaseInput
                    v-model="lookupProduct._manualNombre"
                    placeholder="Nombre del producto"
                    size="sm"
                    input-class="text-sm"
                  />
                  <div class="grid grid-cols-2 gap-2">
                    <div class="relative">
                      <span class="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-slate-400 z-10">$</span>
                      <BaseInput
                        v-model.number="lookupProduct._manualPrecio"
                        type="number"
                        step="0.01"
                        min="0"
                        placeholder="Precio"
                        size="sm"
                        input-class="text-sm font-mono-data text-right pl-6"
                      />
                    </div>
                    <div class="relative">
                      <span class="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-slate-400 z-10">u.</span>
                      <BaseInput
                        v-model.number="lookupProduct._manualQty"
                        type="number"
                        min="1"
                        placeholder="Cantidad"
                        size="sm"
                        input-class="text-sm font-mono-data text-right pl-6"
                      />
                    </div>
                  </div>
                  <BaseButton size="sm" block @click="addManualToCart">
                    <i class="fa-solid fa-plus mr-1"></i> Agregar al carrito
                  </BaseButton>
                  <BaseButton size="sm" variant="secondary" block @click="createBarcode = lookupProduct._barcode; showCreateModal = true">
                    <i class="fa-solid fa-box mr-1"></i> Crear producto
                  </BaseButton>
                </div>
              </div>
              <!-- Not found (simple error) -->
              <div v-else-if="lookupProduct._searched" class="p-3 bg-red-50 dark:bg-red-900/20 border border-red-100 dark:border-red-800/40 rounded-xl text-xs text-red-600 dark:text-red-300 font-medium text-center flex items-center justify-center gap-2">
                <i class="fa-solid fa-circle-xmark"></i>
                Producto no encontrado
              </div>
            </div>
          </Transition>
        </BaseCard>

         <!-- Category chips -->
        <div class="flex flex-wrap gap-2">
          <button
            type="button"
            class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border"
            :class="!selectedPOSCategory && !filterPorKilo
              ? 'bg-brand-600 text-white border-brand-600 shadow-sm shadow-brand-500/20'
              : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
            @click="selectedPOSCategory = null; filterPorKilo = false"
          >
            Todos
          </button>
          <button
            type="button"
            class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border"
            :class="filterPorKilo
              ? 'bg-amber-500 text-white border-amber-500 shadow-sm shadow-amber-500/20'
              : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
            @click="filterPorKilo = !filterPorKilo; selectedPOSCategory = null"
          >
            KG
          </button>
          <button
            v-for="cat in categories"
            :key="cat.id"
            type="button"
            class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 border"
            :class="selectedPOSCategory === cat.id
              ? 'bg-brand-600 text-white border-brand-600 shadow-sm shadow-brand-500/20'
              : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600'"
            @click="selectedPOSCategory = cat.id"
          >
            {{ cat.nombre }}
          </button>
          <button
            type="button"
            :title="posVistaProductos === 'grilla' ? 'Ver en lista' : 'Ver en grilla'"
            class="px-3 py-1.5 ml-auto rounded-lg text-xs font-semibold transition-all duration-200 border bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-brand-300 dark:hover:border-brand-600 hover:text-brand-600 dark:hover:text-brand-400"
            @click="toggleProductViewMode"
          >
            <i :class="posVistaProductos === 'grilla' ? 'fa-solid fa-list' : 'fa-solid fa-table-cells'" class="mr-1"></i>
            {{ posVistaProductos === 'grilla' ? 'Lista' : 'Grilla' }}
          </button>
        </div>

        <!-- Product grid -->
        <div
          :class="posVistaProductos === 'grilla'
            ? 'grid grid-cols-2 sm:grid-cols-3 gap-3 max-h-[520px] overflow-y-auto pr-1'
            : 'grid grid-cols-1 gap-2 max-h-[520px] overflow-y-auto pr-1'"
        >
          <TransitionGroup
            enter-active-class="transition duration-200 ease-out-expo"
            enter-from-class="opacity-0 scale-95"
            enter-to-class="opacity-100 scale-100"
            leave-active-class="transition duration-150 ease-in"
            leave-from-class="opacity-100 scale-100"
            leave-to-class="opacity-0 scale-95"
            move-class="transition duration-200 ease-out-expo"
          >
            <button
              v-for="p in filteredPOSProducts"
              :key="p.id"
              type="button"
              :title="p.nombre"
              class="group relative text-left bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-3 rounded-xl shadow-sm transition-all duration-200 ease-out-expo hover:shadow-md hover:border-brand-300 dark:hover:border-brand-700 hover:-translate-y-0.5 active:scale-[0.98] focus-visible:ring-2 focus-visible:ring-brand-500/40"
              @click="addToCart(p)"
            >
              <div :class="posVistaProductos === 'lista' ? 'flex items-center gap-3' : ''">
                <div class="w-9 h-9 rounded-lg bg-brand-50 dark:bg-brand-900/30 flex items-center justify-center text-brand-600 dark:text-brand-400 shrink-0 group-hover:scale-105 transition-transform">
                  <i class="fa-solid fa-box text-xs"></i>
                </div>
                <p class="text-xs font-bold text-slate-900 dark:text-white truncate leading-tight" :class="posVistaProductos === 'lista' ? 'flex-1' : ''">
                  {{ p.nombre }}
                  <span v-if="p.marca" class="text-[10px] font-normal text-slate-400 dark:text-slate-500 block truncate">{{ p.marca }}</span>
                </p>
                <div :class="posVistaProductos === 'lista'
                  ? 'flex items-center gap-3 shrink-0'
                  : 'flex items-center justify-between gap-3 mt-2'">
                  <span class="text-sm font-bold font-mono-data text-brand-600 dark:text-brand-400">
                    {{ fc(p.tipo_venta === 'kilo' ? p.precio_por_kilo : (p.precio_unidad ?? p.precio_venta)) }}
                    <span v-if="p.tipo_venta === 'kilo'" class="text-[9px] text-amber-500">/kg</span>
                  </span>
                  <BaseBadge
                    v-if="p.controla_stock === false"
                    variant="default"
                    size="xs"
                    title="Sin control de stock"
                  >
                    s/ctrl
                  </BaseBadge>
                  <BaseBadge
                    v-else
                    :variant="p.stock_actual <= 5 ? 'danger' : 'default'"
                    size="xs"
                  >
                    {{ p.stock_actual }} u
                  </BaseBadge>
                </div>
              </div>
            </button>
          </TransitionGroup>
          <div v-if="!filteredPOSProducts.length" class="col-span-full">
            <EmptyState icon="fa-box-open" title="Sin productos" text="No hay productos que coincidan con tu búsqueda." compact />
          </div>
        </div>
      </div>

      <!-- COLUMN 2: Cart (4 cols) -->
      <div class="xl:col-span-4 space-y-4">
        <BaseCard padding="none" :overflow="false">
          <div class="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center gap-2 relative">
            <i class="fa-solid fa-cash-register text-brand-500"></i>
            <input
              v-if="editandoNombre"
              ref="nombreCarritoRef"
              v-model="nombreEditado"
              type="text"
              maxlength="40"
              class="flex-1 min-w-0 text-sm font-bold text-slate-900 dark:text-white bg-brand-50 dark:bg-brand-900/20 border border-brand-300 dark:border-brand-700 rounded-lg px-2 py-0.5 focus:outline-none focus:ring-2 focus:ring-brand-500/40"
              @keyup.enter="confirmarRenombre"
              @keyup.esc="editandoNombre = false"
              @blur="confirmarRenombre"
            />
            <button
              v-else
              class="flex items-center gap-1.5 min-w-0 text-sm font-bold text-slate-900 dark:text-white hover:text-brand-600 dark:hover:text-brand-400 transition-colors group"
              title="Renombrar carrito"
              @click="empezarRenombre"
            >
              <span class="truncate">{{ carritoStore.activo.nombre }}</span>
              <i class="fa-solid fa-pen text-[9px] text-slate-300 group-hover:text-brand-500 shrink-0"></i>
            </button>
            <BaseBadge variant="default" size="xs" class="ml-auto shrink-0">{{ cart.items.length }} productos</BaseBadge>
            <div v-if="carritoStore.cantidadCarritos > 1" class="flex items-center gap-0.5 shrink-0">
              <button
                type="button"
                class="w-6 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
                title="Carrito anterior"
                @click="moverCarrito(-1)"
              >
                <i class="fa-solid fa-chevron-left text-[10px]"></i>
              </button>
              <button
                type="button"
                class="w-6 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
                title="Carrito siguiente"
                @click="moverCarrito(1)"
              >
                <i class="fa-solid fa-chevron-right text-[10px]"></i>
              </button>
            </div>
            <button
              type="button"
              class="shrink-0 w-7 h-7 rounded-lg flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
              title="Cambiar de carrito"
              @click="showCarritoMenu = !showCarritoMenu"
            >
              <i class="fa-solid fa-chevron-down text-[10px]" :class="showCarritoMenu ? 'rotate-180' : ''"></i>
            </button>

            <!-- Panel de carritos -->
            <div
              v-if="showCarritoMenu"
              class="absolute right-3 top-full mt-1 z-30 w-72 rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 shadow-xl p-2"
            >
              <p class="text-[10px] font-bold text-slate-400 uppercase mb-1.5 px-1">Carritos abiertos</p>
              <div class="space-y-1 max-h-56 overflow-y-auto">
                <div
                  v-for="c in carritoStore.carritos"
                  :key="c.id"
                  class="flex items-center gap-2 px-2 py-1.5 rounded-lg text-[11px] transition group"
                  :class="[
                    c.id === carritoStore.activoId
                      ? 'bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800'
                      : 'hover:bg-slate-50 dark:hover:bg-slate-700/50 border border-transparent',
                    carritoStore.sospechosos.some(s => s.id === c.id) ? 'border-amber-300 dark:border-amber-700' : ''
                  ]"
                >
                  <button class="flex-1 flex items-center gap-2 text-left min-w-0" @click="activarCarrito(c.id)">
                    <i
                      class="shrink-0 text-[10px]"
                      :class="c.id === carritoStore.activoId ? 'fa-solid fa-circle-check text-brand-500' : 'fa-regular fa-circle text-slate-300'"
                    ></i>
                    <span class="font-semibold text-slate-700 dark:text-slate-200 truncate">{{ c.nombre }}</span>
                    <span v-if="c.items.length" class="text-[9px] text-slate-400 shrink-0">{{ c.items.length }}</span>
                    <span class="text-[9px] text-slate-400 shrink-0 hidden sm:inline">{{ carritoStore.antiguedad(c.creado) }}</span>
                    <span v-if="c.items.length" class="text-slate-800 dark:text-slate-200 font-bold font-mono-data ml-auto shrink-0">{{ fc(c.total) }}</span>
                  </button>
                  <button
                    v-if="c.items.length"
                    class="shrink-0 w-5 h-5 rounded flex items-center justify-center text-slate-300 hover:text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-900/20 transition"
                    title="Cerrar y vaciar este carrito"
                    @click.stop="cerrarCarrito(c.id)"
                  >
                    <i class="fa-solid fa-check text-[9px]"></i>
                  </button>
                  <button
                    v-if="carritoStore.cantidadCarritos > 1"
                    class="shrink-0 w-5 h-5 rounded flex items-center justify-center text-slate-300 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 transition"
                    title="Eliminar carrito"
                    @click.stop="eliminarCarrito(c.id)"
                  >
                    <i class="fa-solid fa-xmark text-[10px]"></i>
                  </button>
                </div>
              </div>
              <div class="flex gap-1.5 mt-2 pt-2 border-t border-slate-100 dark:border-slate-700">
                <input
                  v-model="nombreNuevo"
                  type="text"
                  maxlength="40"
                  placeholder="Mesa 2, Mostrador..."
                  class="flex-1 min-w-0 text-xs rounded-lg border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 px-2 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-500/40"
                  @keyup.enter="crearCarrito"
                />
                <button
                  type="button"
                  class="shrink-0 px-2.5 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed"
                  :disabled="carritoStore.cantidadCarritos >= 12"
                  title="Abrir un carrito nuevo"
                  @click="crearCarrito"
                >
                  <i class="fa-solid fa-plus"></i>
                </button>
              </div>
            </div>
          </div>

          <div class="max-h-[340px] overflow-y-auto">
            <TransitionGroup
              tag="div"
              class="divide-y divide-slate-50 dark:divide-slate-800/70"
              enter-active-class="transition duration-250 ease-out-expo"
              enter-from-class="opacity-0 -translate-x-3"
              enter-to-class="opacity-100 translate-x-0"
              leave-active-class="transition duration-200 ease-in"
              leave-from-class="opacity-100 translate-x-0"
              leave-to-class="opacity-0 translate-x-3"
              move-class="transition duration-200 ease-out-expo"
            >
              <div
                v-for="(item, idx) in cart.items"
                :key="`${item.producto_id}-${item.precio_unitario}`"
                class="p-3 flex items-center gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
              >
                <div class="w-10 h-10 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-500 dark:text-slate-400 shrink-0">
                  <i class="fa-solid fa-box text-xs"></i>
                </div>
                <div class="flex-1 min-w-0">
                  <div class="flex items-start justify-between gap-2">
                    <div>
                      <p class="text-xs font-bold text-slate-900 dark:text-white truncate">{{ item.nombre }}</p>
                      <p v-if="item._recarga" class="text-[10px] text-emerald-600 dark:text-emerald-400 font-semibold">
                        Carga {{ fc(item._recarga.monto_cargado) }} + adicional {{ fc(item._recarga.adicional) }}
                      </p>
                      <p v-else class="text-[10px] text-slate-400 dark:text-slate-500 font-mono-data">{{ item.codigo_barras }}</p>
                    </div>
                    <span class="text-sm font-bold font-mono-data text-brand-600 dark:text-brand-400 shrink-0">{{ fc(totalLinea(item)) }}</span>
                  </div>
                  <!-- Toggle kilo/unidad para productos tipo ambos -->
                  <div v-if="item.tipo_venta === 'ambos'" class="flex items-center gap-2 mt-1">
                    <button
                      type="button"
                      :class="['text-[10px] px-2 py-0.5 rounded-full font-bold transition', item.por_kilo ? 'bg-brand-100 dark:bg-brand-900/40 text-brand-600 dark:text-brand-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400']"
                      @click="togglePorKilo(idx)"
                    >KILO</button>
                    <button
                      type="button"
                      :class="['text-[10px] px-2 py-0.5 rounded-full font-bold transition', !item.por_kilo ? 'bg-brand-100 dark:bg-brand-900/40 text-brand-600 dark:text-brand-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400']"
                      @click="togglePorKilo(idx)"
                    >UNIDAD</button>
                  </div>
                  <!-- Peso e importe para venta por kilo -->
                  <div v-if="item.por_kilo" class="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1.5">
                    <span class="text-[10px] text-slate-400">Peso:</span>
                    <input
                      type="number"
                      min="0.001"
                      step="0.001"
                      :value="item.peso"
                      @input="e => updateCartPeso(idx, e.target.value)"
                      class="w-[72px] px-2 py-1 text-xs font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg text-right focus:border-brand-500 outline-none"
                      placeholder="0,000"
                    />
                    <span class="text-[10px] text-slate-400">kg</span>
                    <span class="text-[10px] text-slate-300 dark:text-slate-600">|</span>
                    <span class="text-[10px] text-slate-400">Importe:</span>
                    <span class="text-[10px] text-slate-400">$</span>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      :value="item._importe != null ? item._importe : ''"
                      @input="e => updateCartImporte(idx, e.target.value)"
                      class="w-[80px] px-2 py-1 text-xs font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg text-right focus:border-brand-500 outline-none"
                      placeholder="0,00"
                    />
                    <span class="text-[10px] text-slate-400">lista {{ fc(item.precio_kilo) }}/kg</span>
                  </div>
                  <!-- Cantidad para venta por unidad -->
                  <div v-if="!item.por_kilo" class="flex items-center gap-2 mt-1.5">
                    <button
                      type="button"
                      aria-label="Disminuir cantidad"
                      class="w-6 h-6 rounded-md bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 text-xs flex items-center justify-center transition active:scale-95"
                      :disabled="!!item._recarga"
                      :class="item._recarga ? 'opacity-40 cursor-not-allowed' : ''"
                      @click="updateCartQty(idx, item.cantidad - 1)"
                    >&minus;</button>
                    <span class="text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200 w-10 text-center">{{ item.cantidad }}{{ item.unidad_pedido === 'bulto' ? 'b.' : 'u.' }}</span>
                    <button
                      type="button"
                      aria-label="Aumentar cantidad"
                      class="w-6 h-6 rounded-md bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 text-xs flex items-center justify-center transition active:scale-95"
                      @click="updateCartQty(idx, item.cantidad + 1)"
                    >+</button>
                    <BaseBadge v-if="item.oferta" size="xs" variant="warning" class="ml-1">{{ item.oferta.tipo === 'porcentaje' ? item.oferta.valor + '%' : item.oferta.tipo === 'monto_fijo' ? '$' + item.oferta.valor : '2x1' }}</BaseBadge>
                    <BaseBadge v-if="item._revision" size="xs" variant="danger" class="ml-1" title="Se vende por encima del stock registrado en lotes. Revisar.">A revisar</BaseBadge>
                    <button
                      v-if="!item._recarga && Number(item.unidades_por_bulto) > 1"
                      type="button"
                      :class="['text-[10px] px-2 py-0.5 rounded-full font-bold transition', item.unidad_pedido === 'bulto' ? 'bg-brand-100 dark:bg-brand-900/40 text-brand-600 dark:text-brand-400' : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400']"
                      @click="toggleUnidadPedido(idx)"
                    >{{ item.unidad_pedido === 'bulto' ? 'BULTO' : 'UNIDAD' }}</button>
                    <span v-if="item.unidad_pedido === 'bulto'" class="text-[10px] text-slate-400">
                      = {{ item.cantidad * (Number(item.unidades_por_bulto) || 1) }} u
                    </span>
                  </div>
                  <!-- Oferta badge para kilo (afuera del div de cantidad) -->
                  <div v-if="item.por_kilo && item.oferta" class="flex items-center gap-2 mt-1">
                    <BaseBadge size="xs" variant="warning">{{ item.oferta.tipo === 'porcentaje' ? item.oferta.valor + '%' : item.oferta.tipo === 'monto_fijo' ? '$' + item.oferta.valor : '2x1' }}</BaseBadge>
                  </div>
                </div>
                <button
                  type="button"
                  aria-label="Eliminar producto"
                  class="w-7 h-7 rounded-lg text-rose-400 hover:text-rose-600 dark:hover:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-900/20 flex items-center justify-center transition flex-shrink-0"
                  @click="removeFromCart(idx)"
                >
                  <i class="fa-solid fa-trash text-[10px]"></i>
                </button>
              </div>
            </TransitionGroup>

            <div v-if="!cart.items.length" class="p-8 text-center">
              <div class="w-16 h-16 rounded-2xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center mx-auto mb-3">
                <i class="fa-solid fa-basket-shopping text-slate-300 dark:text-slate-600 text-2xl"></i>
              </div>
              <p class="text-sm text-slate-500 dark:text-slate-400 font-semibold">Carrito vacío</p>
              <p class="text-xs text-slate-400 dark:text-slate-500 mt-1">Escaneá o seleccioná productos</p>
            </div>
          </div>
        </BaseCard>

        <!-- Summary -->
        <BaseCard padding="md" class="space-y-4">
          <div class="flex justify-between text-sm">
            <span class="text-slate-500 dark:text-slate-400">Subtotal</span>
            <span class="font-mono-data font-bold text-slate-800 dark:text-slate-200">{{ fc(cart.subtotal) }}</span>
          </div>

          <div class="flex items-center justify-between">
            <span class="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase">Descuento</span>
            <div class="flex items-center gap-2">
              <input
                v-model.number="cart.descuento"
                type="number"
                step="0.01"
                min="0"
                placeholder="0"
                class="w-24 px-2 py-1.5 text-xs text-right font-mono-data bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                @input="recalcCart"
              >
              <span class="text-[10px] text-slate-400 dark:text-slate-500">$</span>
            </div>
          </div>

          <div v-if="mostrarPagoMixto" class="flex items-center gap-2">
            <div class="flex items-center gap-1 shrink-0">
              <i class="fa-solid fa-money-bill-wave text-emerald-500 text-xs"></i>
              <span class="text-sm font-semibold text-slate-500 dark:text-slate-400">Paga en efectivo</span>
            </div>
            <div class="relative flex-1 min-w-0">
              <span class="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 text-xs font-bold">$</span>
              <input
                v-model="cart.efectivo_pagado"
                type="text"
                inputmode="decimal"
                placeholder="0"
                class="w-full pl-6 pr-2 py-1.5 text-xs font-bold font-mono-data bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-900 dark:text-white focus:border-emerald-500 dark:focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 outline-none transition-all"
                @input="cart.efectivo_pagado = String(cart.efectivo_pagado).replace(/[^\d.,]/g, '')"
              >
            </div>
            <span v-if="efectivoPagadoNum > 0" class="text-sm font-semibold text-emerald-600 dark:text-emerald-400 shrink-0 text-right leading-tight">
              Resto: <span class="font-mono-data font-bold">{{ fc(restoMedio) }}</span>
            </span>
          </div>

          <hr class="border-slate-100 dark:border-slate-800">

          <div class="flex justify-between items-end">
            <span class="text-sm font-bold text-slate-900 dark:text-white">Total</span>
            <span class="text-2xl font-bold font-mono-data text-brand-600 dark:text-brand-400">{{ fc(cart.total) }}</span>
          </div>

          <!-- Payment method segmented -->
          <div ref="pagoSection" tabindex="0" class="rounded-xl outline-none focus-visible:ring-2 focus-visible:ring-brand-500/50 focus-visible:ring-offset-2" @keydown="handlePagoKeydown">
            <label class="text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase block mb-2">
              Medio de Pago
              <span class="text-slate-300 dark:text-slate-600 ml-2 font-normal">Atajos: 1-{{ mediosPago.length }}, ←→, Enter/Tab = ir a Confirmar</span>
            </label>
            <div class="grid gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl" :class="columnasMediosPago">
              <button
                v-for="(medio, idx) in mediosPago"
                :key="medio.value"
                type="button"
                tabindex="-1"
                class="flex flex-col items-center gap-1 py-2 px-1 rounded-lg text-[10px] font-semibold transition-all duration-200 outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 min-w-0"
                :class="cart.medio_pago === medio.value
                  ? 'bg-white dark:bg-slate-700 text-brand-600 dark:text-brand-400 shadow-sm'
                  : 'text-slate-500 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-slate-700/50'"
                @click="cart.medio_pago = medio.value"
              >
                <i :class="`fa-solid ${medio.icon}`"></i>
                <span class="w-full truncate leading-tight" :title="medio.label">{{ medio.label }}</span>
                <span class="hidden sm:inline text-[9px] font-normal text-slate-400 dark:text-slate-500">{{ idx + 1 }}</span>
              </button>
            </div>
          </div>

          <div v-if="cart.medio_pago === 'efectivo' && cart.total > 0" class="rounded-xl border-2 border-emerald-200 dark:border-emerald-800/60 bg-emerald-50 dark:bg-emerald-950/30 p-4 transition-all duration-300">
            <div class="flex items-center justify-between mb-3">
              <span class="text-[10px] font-bold text-emerald-700 dark:text-emerald-300 uppercase tracking-wider">
                <i class="fa-solid fa-money-bill-wave mr-1"></i>Recibo con
              </span>
              <span class="text-[10px] text-emerald-600/70 dark:text-emerald-400/60 font-medium" v-if="vuelto > 0">
                Cambio: <span class="font-mono-data font-bold">{{ fc(vuelto) }}</span>
              </span>
              <span v-else-if="falta > 0" class="text-[10px] text-red-500 font-medium">
                <i class="fa-solid fa-circle-exclamation mr-0.5"></i>Faltan {{ fc(falta) }}
              </span>
              <span v-else class="text-[10px] text-emerald-500 font-medium">Monto exacto</span>
            </div>

            <div class="flex gap-2">
              <div class="relative flex-1">
                <span class="absolute left-3 top-1/2 -translate-y-1/2 text-emerald-600 dark:text-emerald-400 text-sm font-bold">$</span>
                <input
                  v-model="cart.recibido"
                  type="text"
                  inputmode="decimal"
                  placeholder="0"
                  class="w-full pl-7 pr-3 py-2.5 text-lg font-bold font-mono-data bg-white dark:bg-slate-900 border border-emerald-300 dark:border-emerald-700 rounded-xl text-emerald-900 dark:text-white focus:border-emerald-500 dark:focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 outline-none transition-all"
                  @input="cart.recibido = String(cart.recibido).replace(/[^\d.,]/g, '')"
                >
              </div>
            </div>

            <div class="flex flex-wrap gap-1.5 mt-3">
              <button
                v-for="s in sugerenciasRecibido()"
                :key="s"
                type="button"
                class="px-2.5 py-1 text-[10px] font-semibold rounded-lg bg-white dark:bg-slate-800 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/40 transition-colors"
                @click="autoCompletarRecibido(s)"
              >
                {{ fc(s) }}
              </button>
              <button
                v-if="cart.recibido"
                type="button"
                class="px-2.5 py-1 text-[10px] font-semibold rounded-lg bg-transparent border border-red-300 dark:border-red-800 text-red-500 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 transition-colors ml-auto"
                @click="vaciarRecibido"
              >
                <i class="fa-solid fa-rotate-left mr-0.5"></i>Limpiar
              </button>
            </div>
          </div>

          <div v-if="cart.medio_pago === 'transferencia' && (bankConfig.banco_nombre || bankConfig.banco_alias)" class="p-3 bg-sky-50 dark:bg-sky-900/20 border border-sky-200 dark:border-sky-800 rounded-xl">
            <p class="text-[10px] font-bold text-sky-700 dark:text-sky-300 mb-2">
              <i class="fa-solid fa-building-columns mr-1"></i>Datos para Transferencia
            </p>
            <div class="space-y-1 text-[10px] text-slate-600 dark:text-slate-300">
              <p v-if="bankConfig.banco_nombre"><span class="font-semibold">Banco:</span> {{ bankConfig.banco_nombre }}</p>
              <p v-if="bankConfig.banco_titular"><span class="font-semibold">Titular:</span> {{ bankConfig.banco_titular }}</p>
              <p v-if="bankConfig.banco_alias"><span class="font-semibold">Alias:</span> {{ bankConfig.banco_alias }}</p>
            </div>
          </div>

          <BaseSelect
            v-model="cart.cliente_id"
            label="Cliente"
            placeholder=""
            :options="[{ value: '', label: 'Consumidor Final' }, ...clientes.map(c => ({ value: c.id, label: c.nombre }))]"
            option-value="value"
            option-label="label"
            size="sm"
          />

          <div class="flex items-center gap-2">
            <BaseInput
              v-model="cart.comprador_cuit"
              label="CUIT/CUIL comprador"
              placeholder="XX-XXXXXXXX-X"
              size="sm"
              class="flex-1"
            />
            <p v-if="cart.comprador_cuit" class="text-[10px] text-green-600 dark:text-green-400 mt-5">
              <i class="fa-solid fa-check-circle mr-0.5"></i>
              Factura con datos
            </p>
          </div>

          <BaseButton
            variant="primary"
            block
            size="lg"
            :loading="confirmando"
            :disabled="!cart.items.length"
            ref="confirmBtn"
            class="!bg-emerald-600 hover:!bg-emerald-700 !shadow-emerald-500/20 focus-visible:!ring-2 focus-visible:!ring-emerald-500/60 focus-visible:!ring-offset-2"
            @click="confirmarVenta"
            @keydown="handleConfirmKeydown"
          >
            <i :class="confirmando ? 'fa-solid fa-circle-notch fa-spin' : 'fa-solid fa-check-circle'"></i>
            {{ confirmando ? 'Procesando...' : 'Confirmar Venta' }}
          </BaseButton>

          <div class="flex items-center gap-2 pt-1">
            <button
              v-if="cart.items.length"
              type="button"
              class="flex-1 text-rose-500 hover:text-rose-600 dark:hover:text-rose-400 text-xs font-semibold transition text-center py-1.5 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-900/10"
              @click="cerrarCarritoActual"
            >
              <i class="fa-solid fa-trash mr-1"></i> Vaciar
            </button>
            <button
              v-if="carritoStore.cantidadCarritos > 1"
              type="button"
              class="flex-1 text-slate-500 hover:text-brand-600 dark:hover:text-brand-400 text-xs font-semibold transition text-center py-1.5 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700/40"
              @click="crearCarrito()"
            >
              <i class="fa-solid fa-plus mr-1"></i> Otro carrito
            </button>
          </div>
        </BaseCard>
      </div>

      <!-- COLUMN 3: Stats & history (3 cols) -->
      <div v-show="showStatsPanel" class="xl:col-span-3 space-y-4">
        <div class="grid grid-cols-2 gap-3">
          <KpiCard label="Ventas Hoy" :value="stats.ventas_hoy" prefix="$" icon="fa-sack-dollar" icon-color="success" :sublabel="`${stats.tickets_hoy} tickets`" />
          <KpiCard label="Ticket Prom." :value="stats.ticket_promedio" prefix="$" icon="fa-receipt" icon-color="brand" />
          <KpiCard label="Efectivo" :value="stats.efectivo" prefix="$" icon="fa-money-bill-wave" icon-color="info" />
          <KpiCard label="Cajón" :value="stats.saldo_caja" prefix="$" icon="fa-vault" icon-color="success" />
          <KpiCard label="Cuentas digitales" :value="stats.saldo_cuentas" prefix="$" icon="fa-mobile-screen" icon-color="brand" />
        </div>

        <BaseCard padding="none">
          <div class="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
            <h3 class="text-sm font-bold text-slate-900 dark:text-white">Últimas Transacciones</h3>
            <BaseBadge variant="default" size="xs">Hoy</BaseBadge>
          </div>
          <div class="max-h-[300px] overflow-y-auto divide-y divide-slate-50 dark:divide-slate-800/70">
            <TransitionGroup
              enter-active-class="transition duration-250 ease-out-expo"
              enter-from-class="opacity-0 -translate-x-2"
              enter-to-class="opacity-100 translate-x-0"
              leave-active-class="transition duration-150 ease-in"
              leave-from-class="opacity-100 translate-x-0"
              leave-to-class="opacity-0 translate-x-2"
            >
              <div
                v-for="t in recentTransactions"
                :key="t.id"
                class="p-3 flex items-center gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
              >
                <div
                  class="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
                  :class="t.medio_pago === 'efectivo' ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-600 dark:text-emerald-400' : 'bg-blue-50 dark:bg-blue-900/20 text-blue-600 dark:text-blue-400'"
                >
                  <i :class="t.medio_pago === 'efectivo' ? 'fa-solid fa-money-bill-wave' : 'fa-solid fa-credit-card'" class="text-xs"></i>
                </div>
                <div class="flex-1 min-w-0">
                  <p class="text-xs font-bold text-slate-800 dark:text-slate-100 truncate">{{ t.cliente || 'Consumidor Final' }}</p>
                  <p class="text-[10px] text-slate-400 dark:text-slate-500">{{ t.hora }} · {{ t.itemCount || t.items?.length || 0 }} productos</p>
                </div>
                <span class="text-xs font-bold font-mono-data text-slate-800 dark:text-slate-200">{{ fc(t.total) }}</span>
                <div class="flex items-center gap-1">
                  <button
                    class="w-6 h-6 rounded flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
                    title="Ver detalle"
                    @click="viewSaleInfo(t)"
                  >
                    <i class="fa-solid fa-eye text-[10px]"></i>
                  </button>
                  <button
                    v-if="!facturaEmitida[t.id]"
                    class="w-6 h-6 rounded flex items-center justify-center text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-900/20 transition"
                    :class="emitiendoFactura[t.id] ? 'cursor-wait' : ''"
                    title="Emitir Factura"
                    :disabled="emitiendoFactura[t.id]"
                    @click="emitirFactura(t)"
                  >
                    <i :class="emitiendoFactura[t.id] ? 'fa-solid fa-circle-notch fa-spin text-[10px]' : 'fa-solid fa-file-invoice text-[10px]'"></i>
                  </button>
                  <button
                    v-else
                    class="w-6 h-6 rounded flex items-center justify-center text-emerald-500 cursor-default"
                    title="Factura emitida"
                  >
                    <i class="fa-solid fa-check-circle text-[10px]"></i>
                  </button>
                  <button
                    class="w-6 h-6 rounded flex items-center justify-center text-slate-400 hover:text-brand-600 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition"
                    title="Reabrir ticket"
                    @click="reopenTicket(t)"
                  >
                    <i class="fa-solid fa-receipt text-[10px]"></i>
                  </button>
                  <button
                    v-if="Date.now() - t.createdAt < 60000"
                    class="w-6 h-6 rounded flex items-center justify-center text-slate-400 hover:text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-900/20 transition"
                    title="Editar venta"
                    @click="editSale(t)"
                  >
                    <i class="fa-solid fa-pen text-[10px]"></i>
                  </button>
                </div>
              </div>
            </TransitionGroup>
            <p v-if="!recentTransactions.length" class="text-xs text-slate-400 dark:text-slate-500 text-center py-6">Sin transacciones hoy</p>
          </div>
        </BaseCard>

        <BaseCard v-if="lookupBadges.length" padding="md">
          <p class="text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase mb-2">Escaneos Recientes</p>
          <div class="flex flex-wrap gap-1.5">
            <span
              v-for="(b, bi) in lookupBadges"
              :key="bi"
              class="px-2 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-[10px] font-mono-data font-bold text-slate-600 dark:text-slate-300"
            >{{ b }}</span>
          </div>
        </BaseCard>
      </div>
    </div>
  </div>
  <!-- Missing product dialog -->
  <BaseModal v-model="showMissingDialog" title="Producto no encontrado" size="sm" :close-on-esc="true" @close="showMissingDialog = false">
    <div class="text-center">
      <div class="w-12 h-12 rounded-2xl bg-amber-50 dark:bg-amber-900/20 flex items-center justify-center mx-auto mb-3">
        <i class="fa-solid fa-circle-question text-amber-500 text-xl"></i>
      </div>
      <p class="text-sm font-semibold text-slate-800 dark:text-slate-200 mb-1">Producto no registrado</p>
      <p class="text-xs text-slate-500 dark:text-slate-400 mb-4">¿Desea crearlo?</p>
      <div class="flex items-center gap-3">
        <BaseButton variant="secondary" class="flex-1" @click="showMissingDialog = false">
          <i class="fa-solid fa-xmark mr-1"></i> No <span class="text-[10px] text-slate-400 ml-1">(Esc)</span>
        </BaseButton>
        <BaseButton variant="primary" class="flex-1" @click="confirmCreateFromSearch">
          <i class="fa-solid fa-check mr-1"></i> Sí <span class="text-[10px] text-brand-300 ml-1">(Enter)</span>
        </BaseButton>
      </div>
    </div>
  </BaseModal>

  <!-- Quick-create product modal -->
  <QuickCreateModal
    :show="showCreateModal"
    :barcode="createBarcode"
    :categories="categories"
    :next-gen-code="nextGenCode()"
    @close="showCreateModal = false"
    @created="onProductCreated"
  />

  <TicketModal :show="showTicket" :ticket="ticketData" @close="showTicket = false; nextTick(() => barcodeInput.value?.focus())" @emitir-factura="onEmitirFactura" />

  <BaseModal v-model="showSaleInfoModal" title="Detalle de venta" size="sm">
    <div v-if="saleInfoTarget" class="space-y-3">
      <div class="flex justify-between text-xs text-slate-500 dark:text-slate-400">
        <span>Ticket #{{ saleInfoTarget.ventaNumero || saleInfoTarget.id }}</span>
        <span>{{ saleInfoTarget.hora }}</span>
      </div>
      <div class="space-y-1">
        <div v-for="(item, i) in saleInfoTarget.items" :key="i" class="flex justify-between text-xs text-slate-700 dark:text-slate-300">
          <span class="flex-1 truncate">{{ item.nombre }}</span>
          <span class="w-16 text-right">{{ item.cantidad }} x {{ fc(item.precio_unitario) }}</span>
          <span class="w-20 text-right font-bold">{{ fc(item.cantidad * item.precio_unitario) }}</span>
        </div>
      </div>
      <div class="border-t border-slate-200 dark:border-slate-700 pt-2 space-y-1 text-xs">
        <div v-if="saleInfoTarget.descuento" class="flex justify-between text-slate-500">
          <span>Descuento</span>
          <span>- {{ fc(saleInfoTarget.descuento) }}</span>
        </div>
        <div class="flex justify-between font-bold text-slate-900 dark:text-white">
          <span>TOTAL</span>
          <span>{{ fc(saleInfoTarget.total) }}</span>
        </div>
        <div class="flex justify-between text-slate-500">
          <span>Medio de pago</span>
          <span class="capitalize">{{ saleInfoTarget.medio_pago }}</span>
        </div>
        <div class="flex justify-between text-slate-500">
          <span>Cliente</span>
          <span>{{ saleInfoTarget.cliente || 'Consumidor Final' }}</span>
        </div>
      </div>
      <div v-if="saleInfoTarget.id && !isNaN(saleInfoTarget.id)" class="pt-2 border-t border-slate-200 dark:border-slate-700">
        <button
          v-if="!facturaEmitida[ saleInfoTarget.id]"
          type="button"
          class="w-full py-2 px-3 text-xs font-medium rounded-lg transition-colors"
          :class="emitiendoFactura[ saleInfoTarget.id] ? 'bg-slate-100 text-slate-400 cursor-wait' : 'bg-brand-50 text-brand-700 hover:bg-brand-100 dark:bg-brand-900/20 dark:text-brand-300 dark:hover:bg-brand-900/30'"
          :disabled="emitiendoFactura[ saleInfoTarget.id]"
          @click="emitirFactura(saleInfoTarget)"
        >
          <i :class="emitiendoFactura[ saleInfoTarget.id] ? 'fa-solid fa-circle-notch fa-spin mr-1' : 'fa-solid fa-file-invoice mr-1'"></i>
          {{ emitiendoFactura[ saleInfoTarget.id] ? 'Emitiendo...' : 'Emitir Factura' }}
        </button>
        <div v-else class="text-xs text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
          <i class="fa-solid fa-check-circle"></i>
          Factura emitida
        </div>
      </div>
    </div>
  </BaseModal>

  <!-- QR interoperable BCRA Modal -->
  <BaseModal v-model="qiModal" title="Cobro con QR BCRA (todas las billeteras)" size="md" :close-on-esc="false" :close-on-backdrop="false">
    <div v-if="qiLoading" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-blue-50 dark:bg-blue-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-notch fa-spin text-blue-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-slate-700 dark:text-slate-200">Generando código QR...</p>
    </div>

    <div v-else-if="qiError" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-xmark text-red-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-red-700 dark:text-red-300 mb-2">Error al generar QR</p>
      <p class="text-xs text-slate-500 dark:text-slate-400 mb-4">{{ qiError }}</p>
      <BaseButton variant="secondary" @click="qiModal = false">Cerrar</BaseButton>
    </div>

    <div v-else-if="qiData" class="text-center">
      <div class="mb-4">
        <p class="text-lg font-bold text-slate-900 dark:text-white">{{ fc(qiData.monto) }}</p>
        <p class="text-xs text-slate-500 dark:text-slate-400">Venta #{{ qiData.venta_numero }}</p>
      </div>

      <div v-if="qiData.qr_image_url" class="bg-white rounded-xl p-4 inline-block mb-4">
        <img :src="qiData.qr_image_url" alt="QR BCRA" class="w-48 h-48 mx-auto" />
      </div>
      <div v-else-if="qiData.qr_data" class="bg-white rounded-xl p-4 inline-block mb-4">
        <p class="text-xs font-mono text-slate-600 break-all">{{ qiData.qr_data }}</p>
      </div>

      <div class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded-xl p-4 mb-4">
        <p class="text-xs text-emerald-700 dark:text-emerald-300">
          <i class="fa-solid fa-mobile-screen-button mr-1"></i>
          El cliente lo paga con cualquier billetera (Brubank, Personal Pay, MODO, MP). La transferencia
          llega directo a tu CBU/CVU. Confirmá el cobro cuando lo veas acreditado.
        </p>
      </div>

      <div class="flex items-center justify-center gap-3">
        <BaseButton variant="secondary" :disabled="qiConfirmando" @click="cancelQi">Cancelar</BaseButton>
        <BaseButton variant="primary" :loading="qiConfirmando" @click="confirmarQi">
          <i class="fa-solid fa-check mr-1"></i> Ya me pagaron
        </BaseButton>
      </div>
    </div>
  </BaseModal>

  <!-- MercadoPago QR Modal -->
  <BaseModal v-model="mpQrModal" title="Cobro con MercadoPago QR" size="md" :close-on-esc="false" :close-on-backdrop="false">
    <div v-if="mpQrLoading" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-blue-50 dark:bg-blue-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-notch fa-spin text-blue-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-slate-700 dark:text-slate-200">Generando código QR...</p>
    </div>

    <div v-else-if="mpQrError" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-xmark text-red-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-red-700 dark:text-red-300 mb-2">Error al generar QR</p>
      <p class="text-xs text-slate-500 dark:text-slate-400 mb-4">{{ mpQrError }}</p>
      <BaseButton variant="secondary" @click="mpQrModal = false">Cerrar</BaseButton>
    </div>

    <div v-else-if="mpQrData" class="text-center">
      <div class="mb-4">
        <p class="text-lg font-bold text-slate-900 dark:text-white">{{ fc(mpQrData.monto) }}</p>
        <p class="text-xs text-slate-500 dark:text-slate-400">Venta #{{ mpQrData.venta_numero }}</p>
      </div>

      <!-- Hybrid mode: show fixed QR collapsible + dynamic QR -->
      <!-- Hybrid mode: fixed QR collapsible + always show dynamic QR -->
      <div v-if="mpConfig.qr_fijo_modo === 'hibrido' && mpConfig.qr_fijo_url">
        <button
          class="flex items-center gap-2 text-xs text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 mb-2 transition-colors"
          @click="showFixedQr = !showFixedQr"
        >
          <i :class="['fa-solid', showFixedQr ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
          {{ showFixedQr ? 'Ocultar' : 'Mostrar' }} QR Fijo (fallback)
        </button>
        <div v-if="showFixedQr" class="bg-white rounded-xl p-3 mb-4">
          <p class="text-[10px] text-slate-500 mb-2">QR Fijo (para imprimir)</p>
          <img v-if="mpConfig.qr_fijo_url.startsWith('data:image') || mpConfig.qr_fijo_url.startsWith('http')" :src="mpConfig.qr_fijo_url" alt="QR Fijo" class="w-28 h-28 mx-auto" />
          <p v-else class="text-[8px] font-mono text-slate-600 break-all">{{ mpConfig.qr_fijo_url.substring(0, 100) }}...</p>
        </div>
        <!-- Dynamic QR always shown in hybrid mode -->
        <div v-if="mpQrData.qr_image_url" class="bg-white rounded-xl p-4 inline-block mb-4">
          <img :src="mpQrData.qr_image_url" alt="QR Dinámico" class="w-48 h-48 mx-auto" />
        </div>
        <div v-else-if="mpQrData.qr_data" class="bg-white rounded-xl p-4 inline-block mb-4">
          <p class="text-xs font-mono text-slate-600 break-all">{{ mpQrData.qr_data }}</p>
        </div>
      </div>

      <!-- Dynamic mode only -->
      <div v-else>
        <div v-if="mpQrData.qr_image_url" class="bg-white rounded-xl p-4 inline-block mb-4">
          <img :src="mpQrData.qr_image_url" alt="QR Code" class="w-48 h-48 mx-auto" />
        </div>
        <div v-else-if="mpQrData.qr_data" class="bg-white rounded-xl p-4 inline-block mb-4">
          <p class="text-xs font-mono text-slate-600 break-all">{{ mpQrData.qr_data }}</p>
        </div>
      </div>

      <div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-xl p-4 mb-4">
        <p class="text-xs text-blue-700 dark:text-blue-300">
          <i class="fa-solid fa-mobile-screen-button mr-1"></i>
          Escaneá el QR con la app de MercadoPago para pagar
        </p>
      </div>

      <div class="flex items-center justify-center gap-3">
        <div class="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></div>
        <p class="text-xs text-slate-500 dark:text-slate-400">Esperando pago...</p>
      </div>

      <BaseButton variant="secondary" class="mt-4" @click="cancelMpQr">Cancelar</BaseButton>
    </div>
  </BaseModal>

  <!-- MercadoPago POS (Smart Point) Modal -->
  <BaseModal v-model="mpPosModal" title="Cobro con Smart Point" size="md" :close-on-esc="false" :close-on-backdrop="false">
    <div v-if="mpPosLoading" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-blue-50 dark:bg-blue-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-notch fa-spin text-blue-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-slate-700 dark:text-slate-200">Enviando orden al dispositivo...</p>
    </div>

    <div v-else-if="mpPosError" class="text-center py-8">
      <div class="w-16 h-16 rounded-2xl bg-red-50 dark:bg-red-900/20 flex items-center justify-center mx-auto mb-4">
        <i class="fa-solid fa-circle-xmark text-red-500 text-2xl"></i>
      </div>
      <p class="text-sm font-semibold text-red-700 dark:text-red-300 mb-2">Error al enviar al POS</p>
      <p class="text-xs text-slate-500 dark:text-slate-400 mb-4">{{ mpPosError }}</p>
      <BaseButton variant="secondary" @click="mpPosModal = false">Cerrar</BaseButton>
    </div>

    <div v-else-if="mpPosData" class="text-center">
      <div class="mb-4">
        <p class="text-lg font-bold text-slate-900 dark:text-white">{{ fc(mpPosData.monto) }}</p>
        <p class="text-xs text-slate-500 dark:text-slate-400">Venta #{{ mpPosData.venta_numero }}</p>
      </div>

      <div class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded-xl p-4 mb-4">
        <p class="text-xs text-emerald-700 dark:text-emerald-300">
          <i class="fa-solid fa-check-circle mr-1"></i>
          Orden enviada al Smart Point
        </p>
      </div>

      <div class="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-xl p-4 mb-4">
        <p class="text-xs text-blue-700 dark:text-blue-300">
          <i class="fa-solid fa-mobile-button mr-1"></i>
          El cliente debe seleccionar el medio de pago en el dispositivo (débito, crédito, QR, NFC)
        </p>
      </div>

      <div class="flex items-center justify-center gap-3">
        <div class="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></div>
        <p class="text-xs text-slate-500 dark:text-slate-400">Esperando pago...</p>
      </div>

      <BaseButton variant="secondary" class="mt-4" @click="cancelMpPos">Cancelar</BaseButton>
    </div>
  </BaseModal>

  <!-- Modal Recarga -->
  <BaseModal v-model="showRecargaModal" title="Recarga de saldo" size="md" :hide-footer="true">
    <div v-if="!recargaCfg.producto_id" class="space-y-4">
      <div class="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-xl p-4">
        <div class="flex items-center gap-2 mb-2">
          <i class="fa-solid fa-triangle-exclamation text-amber-500"></i>
          <span class="font-semibold text-amber-700 dark:text-amber-300 text-sm">Falta configurar el producto de recarga</span>
        </div>
        <p class="text-xs text-amber-600 dark:text-amber-400">
          Andá a <strong>Ajustes → Servicio de Recargas</strong>, elegí el producto que representa la recarga
          y guardá. Después vas a poder cargarlo desde acá.
        </p>
        <p v-if="!puedeConfigurarRecargas" class="text-xs text-amber-600 dark:text-amber-400 mt-2">
          Necesitás que un administrador o encargado lo configure.
        </p>
      </div>
      <div class="flex gap-3 pt-2">
        <BaseButton variant="secondary" class="flex-1" @click="showRecargaModal = false">Cerrar</BaseButton>
        <BaseButton v-if="puedeConfigurarRecargas" variant="primary" class="flex-1" @click="irAAjustesRecargas">
          <i class="fa-solid fa-gear mr-1"></i> Ir a Ajustes
        </BaseButton>
      </div>
    </div>

    <div v-else class="space-y-5">
      <div class="bg-brand-50 dark:bg-brand-900/20 border border-brand-200 dark:border-brand-800 rounded-xl p-4 flex items-center justify-between">
        <div>
          <p class="text-[10px] uppercase tracking-wider text-brand-500 font-semibold">Se carga desde</p>
          <p class="text-sm font-bold text-brand-700 dark:text-brand-300">{{ medioPagoCargaLabel }}</p>
        </div>
        <div class="text-right">
          <p class="text-[10px] uppercase tracking-wider text-brand-500 font-semibold">Adicional</p>
          <p class="text-sm font-bold font-mono-data text-brand-700 dark:text-brand-300">{{ recargaCfg.adicional_pct }}%</p>
        </div>
      </div>

      <div>
        <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">Cuenta de salida (egreso en caja)</label>
        <select
          v-model="recargaForm.medio_pago_carga"
          class="w-full px-3 py-2 text-sm bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none transition"
        >
          <option value="">Usar configurada ({{ medioPagoCargaLabel }})</option>
          <option value="manual">Manual / Ninguna (no genera egreso en caja)</option>
          <option v-for="m in mediosPagoCargaDisponibles" :key="m.valor" :value="m.valor">{{ m.label }}</option>
        </select>
        <p class="text-[10px] text-slate-400 mt-1">
          Si el dinero sale de otra cuenta o de tu bolsillo, elegí "Manual / Ninguna" para que no se descuente de ninguna cuenta digital.
        </p>
      </div>

      <div>
        <label class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold block mb-1">Monto a cargar</label>
        <div class="relative">
          <span class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 font-semibold">$</span>
          <input
            v-model.number="recargaForm.monto"
            type="number"
            :step="recargaCfg.monto_base"
            :min="recargaCfg.monto_base"
            class="w-full pl-7 pr-3 py-2.5 text-2xl font-mono-data font-bold bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 outline-none transition"
            @input="validarMontoRecarga"
          >
        </div>
        <p v-if="recargaForm.error" class="text-xs text-red-600 dark:text-red-400 mt-1">
          <i class="fa-solid fa-circle-exclamation mr-1"></i>{{ recargaForm.error }}
        </p>
        <p v-else class="text-[10px] text-slate-400 mt-1">
          Solo múltiplos de {{ fc(recargaCfg.monto_base) }} (no se admiten recargas parciales).
        </p>
      </div>

      <div class="grid grid-cols-5 gap-2">
        <button
          v-for="n in [1, 2, 3, 5, 10]"
          :key="n"
          type="button"
          class="py-2 rounded-lg border text-xs font-bold transition-colors"
          :class="recargaForm.monto === recargaCfg.monto_base * n
            ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-900/30 dark:text-brand-300'
            : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800'"
          @click="setMontoRecarga(n)"
        >
          {{ fc(recargaCfg.monto_base * n) }}
        </button>
      </div>

      <div class="bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 rounded-xl p-4 space-y-2">
        <div class="flex items-center justify-between text-sm">
          <span class="text-slate-500 dark:text-slate-400">Se carga al cliente</span>
          <span class="font-mono-data font-bold text-slate-900 dark:text-white">{{ fc(recargaCalculo.monto_cargado) }}</span>
        </div>
        <div class="flex items-center justify-between text-sm">
          <span class="text-slate-500 dark:text-slate-400">Adicional ({{ recargaCfg.adicional_pct }}%)</span>
          <span class="font-mono-data font-bold text-emerald-600 dark:text-emerald-400">+{{ fc(recargaCalculo.adicional_monto) }}</span>
        </div>
        <div class="flex items-center justify-between text-base pt-2 border-t border-slate-200 dark:border-slate-700">
          <span class="font-semibold text-slate-700 dark:text-slate-300">Total a cobrar</span>
          <span class="font-mono-data font-bold text-brand-600 dark:text-brand-400 text-xl">{{ fc(recargaCalculo.total_cobrar) }}</span>
        </div>
      </div>

      <div class="flex gap-3 pt-2">
        <BaseButton variant="secondary" class="flex-1" @click="showRecargaModal = false">Cancelar</BaseButton>
        <BaseButton
          variant="primary"
          class="flex-1"
          :disabled="!recargaValido"
          @click="agregarRecargaAlCarrito"
        >
          <i class="fa-solid fa-plus mr-1"></i> Agregar al carrito
        </BaseButton>
      </div>
    </div>
  </BaseModal>

  <!-- Modal Apertura de Caja (mismo componente que usa el tab Caja) -->
  <AperturaCajaModal
    v-model="showAperturaModal"
    :ultimo-cierre="cajaStore.ultimoCierre"
    :saldos-ultimos="saldosUltimosCuentasPos"
    :loading="abriendoCaja"
    @confirmar="confirmarAperturaPos"
  />
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import { useProductosStore } from '@/stores/productos'
import { formatCurrency as fc, formatTimeShort, fechaLocalAR } from '@/composables/useUtils'
import { confirmar } from '@/composables/useConfirmar'
import { MEDIOS_CUENTA } from '@/composables/cajaCuentas'
import api from '@/services/api'
import { useCajaStore } from '@/stores/caja'
import { useCarritoStore } from '@/stores/carrito'
import { usePosPreferencesStore } from '@/stores/posPreferences'
import TicketModal from '@/components/layout/TicketModal.vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import KpiCard from '@/components/ui/KpiCard.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import QuickCreateModal from '@/components/pos/QuickCreateModal.vue'
import AperturaCajaModal from '@/components/caja/AperturaCajaModal.vue'
import { useSounds } from '@/composables/useSounds'
import { useConfetti } from '@/composables/useConfetti'
import { useOfflineSales, esIdTemporal } from '@/composables/useOfflineSales'
import { useOfflineSync } from '@/composables/useOfflineSync'
import { useOfflineCaja } from '@/composables/useOfflineCaja'
import { useRefrescoPeriodico } from '@/composables/useRefrescoPeriodico'
import { useBarcodeScanner } from '@/composables/useBarcodeScanner'

const auth = useAuthStore()
const toast = useToastStore()
const cajaStore = useCajaStore()

// Lo que dice el chip de caja. "CAJA ABIERTA" a secas no alcanzaba: hacía
// falta saber desde cuándo, y avisar si la que se ve cerrada es la de otro día
// (el servidor la da por cerrada con el cambio de fecha: el dueño la dejó
// abierta y la pantalla cambiaba sola sin explicar por qué).
const chipCaja = computed(() => {
  if (cajaStore.abierta) {
    const desde = cajaStore.desdeTexto
    return {
      variant: 'success',
      texto: desde ? `CAJA ABIERTA · desde ${desde}` : 'CAJA ABIERTA',
      titulo: '',
    }
  }
  if (cajaStore.cerroDeOtroDia) {
    return {
      variant: 'warning',
      texto: 'CAJA CERRADA (la de otro día)',
      titulo: 'Había una caja abierta de otro día: el servidor la cierra solo con el cambio de fecha y ese cierre ya quedó registrado. Hay que abrir la de hoy.',
    }
  }
  return { variant: 'danger', texto: 'CAJA CERRADA', titulo: '' }
})
const productosStore = useProductosStore()
const carritoStore = useCarritoStore()

const products = computed(() => productosStore.productos)
const categories = computed(() => productosStore.categorias)
const ofertas = computed(() => productosStore.ofertas)
const route = useRoute()
const { addPendingSale } = useOfflineSales()
const { sincronizarPendientes } = useOfflineSync()
const { postear: postearCaja } = useOfflineCaja()
// Refresca caja, catálogo y subida de pendientes cada 60 s sin que nadie toque
// nada: antes esto era un timer propio que solo refrescaba la caja.
useRefrescoPeriodico()
const router = useRouter()
const { playSale, playOpenCash } = useSounds()
const { firstSaleOfDay } = useConfetti()
const posPrefs = usePosPreferencesStore()

const posLookupCode = ref('')
const selectedPOSCategory = ref(null)
const filterPorKilo = ref(false)
const posVistaProductos = ref('grilla') // 'grilla' | 'lista'
const confirmando = ref(false)
const showTicket = ref(false)

// Apertura de caja desde el POS: el modal es el mismo que usa el tab Caja.
const showAperturaModal = ref(false)
const abriendoCaja = ref(false)
// Saldo del último cierre, solo como referencia. Las cuentas abren en 0.
const saldosUltimosCuentasPos = ref({})
let aperturaResolver = null

// MercadoPago QR states
const mpQrModal = ref(false)
const mpQrLoading = ref(false)
const mpQrData = ref(null)
const mpQrError = ref('')
const mpPollingInterval = ref(null)
const mpVentaId = ref(null)

const mpOrderId = ref(null)

// MercadoPago POS (Smart Point) states
const mpPosModal = ref(false)
const mpPosLoading = ref(false)
const mpPosData = ref(null)
const mpPosError = ref('')
const mpPosPollingInterval = ref(null)
const mpPosVentaId = ref(null)
const mpPosOrderId = ref(null)

// QR interoperable BCRA (cualquier billetera) states
const qiModal = ref(false)
const qiLoading = ref(false)
const qiData = ref(null)
const qiError = ref('')
const qiConfirmando = ref(false)
let qiVentaId = null
let qiVentaNumero = ''

const showStatsPanel = ref(false)
const ticketData = reactive({ items: [], numero: '', fecha: '', total: 0, descuento: 0, medio_pago: '', cliente: '', sucursal: '', venta_id: null })

// Selector de carrito: los carritos nombrados son la unidad de trabajo. "Mesa 1"
// y "Mesa 2" no son otra cosa que carritos con nombre.
const showCarritoMenu = ref(false)
const nombreNuevo = ref('')
const editandoNombre = ref(false)
const nombreEditado = ref('')
const nombreCarritoRef = ref(null)

const hasSuspicious = computed(() => carritoStore.sospechosos.length > 0)
const showSusWarning = ref(true)

const barcodeInput = ref(null)
const pagoSection = ref(null)
const confirmBtn = ref(null)
const barcodeHelpBtn = ref(null)
const showBarcodeHelp = ref(false)
const barcodeHelpPos = reactive({ top: null, left: null })

// Escáner de cámara (BarcodeDetector), el mismo composable de las vistas mobile
// de piso. Continuo: varios códigos seguidos sin reabrir la cámara.
const {
  scannerOpen,
  scannerError,
  videoEl,
  openScanner,
  closeCamera,
  detectedFlash,
} = useBarcodeScanner({
  continuous: true,
  cooldownMs: 600,
  onDetect: async (raw) => {
    // Cerrar el teclado virtual si estaba abierto: el foco del input después
    // de agregar al carrito lo volvería a abrir y taparía la vista.
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    await triggerPOSLookup({ code: raw })
  },
})

function openBarcodeHelp() {
  const el = barcodeHelpBtn.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  barcodeHelpPos.top = rect.bottom + 6
  barcodeHelpPos.left = Math.max(8, Math.min(rect.left, window.innerWidth - 248))
  showBarcodeHelp.value = true
}

function closeBarcodeHelp() {
  showBarcodeHelp.value = false
}

// Missing product dialog states
const showMissingDialog = ref(false)
const showCreateModal = ref(false)
const createBarcode = ref('')

// Codigo interno para los productos cargados a mano. Va con la hora y no con la
// cantidad de GEN- de la grilla: esa grilla viene filtrada y paginada, asi que el
// numero se repetia y el UNIQUE de productos.codigo_barras rechazaba el alta (la
// venta terminaba sin crear el producto). El prefijo GEN- se mantiene porque el
// POS y el cobro movil lo usan para marcar los productos manuales.
// Es funcion y no computed a proposito: un computed sin dependencias se cachea
// una vez y proponia el mismo codigo para dos productos seguidos.
const nextGenCode = () => `GEN-${String(Date.now()).slice(-8)}`

function handleTextSearchEnter() {
  const q = posLookupCode.value.trim()
  if (!q || filteredPOSProducts.value.length > 0) {
    // En modo texto con un único resultado, Enter lo agrega al carrito.
    if (q && filteredPOSProducts.value.length === 1) {
      addToCart(filteredPOSProducts.value[0])
      posLookupCode.value = ''
    }
    return
  }
  // Check if query looks like a barcode (mostly digits)
  createBarcode.value = /^\d{8,}$/.test(q) ? q : ''
  showMissingDialog.value = true
}

function confirmCreateFromSearch() {
  showMissingDialog.value = false
  showCreateModal.value = true
}

function onProductCreated(product) {
  // Add to local products list so it appears immediately
  products.value.push(product)
  // Clear search and select the new product
  posLookupCode.value = ''
  selectedPOSCategory.value = product.categoria_id || null
  toast.success(`${product.nombre} creado. Podés agregarlo al carrito desde la grilla.`)
  showCreateModal.value = false
  closeLookupPanel()
}

function crearCarrito() {
  const nombre = nombreNuevo.value.trim()
  const c = carritoStore.crear(nombre)
  if (!c) {
    toast.warning('No se pueden tener mas de 12 carritos abiertos a la vez')
    return
  }
  nombreNuevo.value = ''
  showCarritoMenu.value = false
  toast.info(`Carrito "${c.nombre}" listo`)
}

// Las flechas del header recorren los carritos en el orden en que estan
// abiertos y dan la vuelta. No hay "primer" ni "ultimo", asi que no se puede
// quedar trabado en un extremo. Pasa por activarCarrito y no por el store
// directo para respetar el bloqueo de un cobro en curso.
function moverCarrito(delta) {
  const lista = carritoStore.carritos
  if (lista.length < 2) return
  const i = lista.findIndex(c => c.id === carritoStore.activoId)
  const desde = i === -1 ? 0 : i
  const destino = lista[(desde + delta + lista.length) % lista.length]
  activarCarrito(destino.id)
}

function activarCarrito(id) {
  if (id === carritoStore.activoId) { showCarritoMenu.value = false; return }
  // Cambiar de carrito no pierde nada: el que se deja queda guardado solo. Lo
  // unico que no se puede interrumpir es una venta ya en curso ni un QR
  // esperando confirmacion del cliente.
  if (confirmando.value || mpQrModal.value || qiConfirmando.value) {
    toast.warning('Esperá a que termine el cobro actual antes de cambiar de carrito')
    return
  }
  const destino = carritoStore.carritos.find(c => c.id === id)
  carritoStore.activar(id)
  showCarritoMenu.value = false
  if (destino) toast.info(`Carrito "${destino.nombre}" — ${destino.items.length} producto(s)`)
}

function empezarRenombre() {
  editandoNombre.value = true
  nombreEditado.value = carritoStore.activo.nombre
  nextTick(() => {
    const el = nombreCarritoRef.value
    if (!el) return
    el.focus()
    el.select()
  })
}

function confirmarRenombre() {
  const nombre = nombreEditado.value.trim()
  if (nombre) carritoStore.renombrar(carritoStore.activoId, nombre)
  editandoNombre.value = false
}

async function eliminarCarrito(id) {
  const c = carritoStore.carritos.find(x => x.id === id)
  if (!c) return
  if (carritoStore.cantidadCarritos <= 1) {
    toast.warning('Siempre tiene que quedar al menos un carrito')
    return
  }
  if (!await confirmar({
    titulo: `¿Eliminar el carrito "${c.nombre}"?`,
    texto: c.items.length ? `Tiene ${c.items.length} producto(s) por ${fc(c.total)}.` : 'Está vacío.',
    aceptar: 'Eliminar carrito',
    peligro: true,
  })) return
  carritoStore.eliminar(id)
  toast.info(`Carrito "${c.nombre}" eliminado`)
}

async function cerrarCarrito(id) {
  const c = carritoStore.carritos.find(x => x.id === id)
  if (!c) return
  if (!c.items.length) { toast.warning('Ese carrito ya esta vacio'); return }
  if (!await confirmar({
    titulo: `¿Cerrar "${c.nombre}"?`,
    texto: `Se vacían sus ${c.items.length} producto(s) por ${fc(c.total)}.`,
    aceptar: 'Cerrar y vaciar',
    peligro: true,
  })) return
  carritoStore.cerrar(id)
  toast.info(`Carrito "${c.nombre}" cerrado`)
}

async function cerrarCarritoActual() {
  if (!cart.items.length) { toast.warning('El carrito esta vacio'); return }
  if (!await confirmar({
    titulo: `¿Vaciar el carrito "${carritoStore.activo.nombre}"?`,
    texto: `Tiene ${cart.items.length} producto(s) por ${fc(cart.total)}.`,
    aceptar: 'Vaciar carrito',
    peligro: true,
  })) return
  carritoStore.cerrar()
  toast.info(`Carrito "${carritoStore.activo.nombre}" vaciado`)
}

const lookupProduct = reactive({
  id: null,
  codigo_barras: '',
  nombre: '',
  marca: '',
  precio_venta: 0,
  precio_costo: 0,
  categoria_id: null,
  stock_actual: 0,
  _loading: false,
  _searched: false,
  _searchingExternal: false,
  _manualEntry: false,
  _manualNombre: '',
  _manualPrecio: 0,
  _manualQty: 1,
  _barcode: '',
  _qty: 1,
  _price: 0
})

const lookupBadges = ref([])

const pendingLookups = ref([])

const mediosPagoAll = [
  { value: 'efectivo', label: 'Efectivo', icon: 'fa-money-bill-wave' },
  { value: 'transferencia', label: 'Transf.', icon: 'fa-mobile-screen-button' },
  { value: 'mercadopago_qr', label: 'QR MP', icon: 'fa-brands fa-cc-mastercard' },
  { value: 'qr_interop', label: 'QR BCRA', icon: 'fa-wallet' },
  { value: 'mercadopago_pos', label: 'POS MP', icon: 'fa-solid fa-mobile-button' },
  { value: 'smartpoint', label: 'SmartPoint', icon: 'fa-solid fa-cash-register' },
  { value: 'cta_corriente', label: 'Cta. Cte.', icon: 'fa-file-invoice-dollar' }
]

const mediosPago = computed(() =>
  mediosPagoAll.filter(m => posPrefs.isPaymentMethodEnabled(m.value))
)

// Las columnas se arman según cuántos medios quedaron habilitados en Ajustes.
// Con `grid-cols-7` fijo, al deshabilitar la mayoría los que quedaban se
// achicaban y sobraba la fila entera. En el celular el tope sigue en 3 para
// que los botones no queden de a dos píxeles.
const columnasMediosPago = computed(() => {
  const n = Math.min(Math.max(mediosPago.value.length, 1), 7)
  const movil = { 1: 'grid-cols-1', 2: 'grid-cols-2', 3: 'grid-cols-3' }[Math.min(n, 3)]
  const escritorio = {
    1: 'sm:grid-cols-1', 2: 'sm:grid-cols-2', 3: 'sm:grid-cols-3',
    4: 'sm:grid-cols-4', 5: 'sm:grid-cols-5', 6: 'sm:grid-cols-6', 7: 'sm:grid-cols-7',
  }[n]
  return `${movil} ${escritorio}`
})

// El carrito solia ser un reactive() local de este componente, y por eso se
// perdia al navegar a otra tab: Vue destruia el componente y el carrito con el.
// Ahora vive en un store, asi que sobrevive al route change.
//
// El Proxy hace que las ~100 referencias a `cart.` de esta vista sigan
// apuntando al carrito activo sin tener que reescribirlas: cada acceso se
// resuelve contra `carritoStore.activo` en el momento. Cambiar de carrito es
// cambiar `activoId` y todas las referencias ya ven el nuevo.
const cart = new Proxy({}, {
  get: (_t, k) => carritoStore.activo[k],
  set: (_t, k, v) => { carritoStore.activo[k] = v; return true },
  deleteProperty: (_t, k) => { delete carritoStore.activo[k]; return true },
  has: (_t, k) => k in carritoStore.activo,
  ownKeys: () => Reflect.ownKeys(carritoStore.activo),
  getOwnPropertyDescriptor: (_t, k) => ({
    ...Object.getOwnPropertyDescriptor(carritoStore.activo, k),
    configurable: true,
  }),
})

// Si el dueño deshabilitó el medio elegido en el carrito (o el carrito quedó
// con uno que ya no existe), se vuelve al primero disponible: si no, el cobro
// se rompía contra un medio que ya no está en la grilla.
watch(mediosPago, (lista) => {
  if (lista.length && !lista.some(m => m.value === cart.medio_pago)) {
    cart.medio_pago = lista[0].value
  }
}, { immediate: true })

const stats = reactive({
  ventas_hoy: 84500,
  tickets_hoy: 12,
  ticket_promedio: 7041,
  efectivo: 52000,
  saldo_caja: 72000,
  saldo_cuentas: 0
})

const clientes = ref([])

const recibidoNum = computed(() => parseFloat(String(cart.recibido).replace(',', '.')) || 0)
const vuelto = computed(() => {
  if (cart.medio_pago !== 'efectivo' || recibidoNum.value <= 0) return 0
  return Math.max(0, recibidoNum.value - cart.total)
})
const falta = computed(() => {
  if (cart.medio_pago !== 'efectivo' || recibidoNum.value <= 0) return 0
  return Math.max(0, cart.total - recibidoNum.value)
})

const efectivoPagadoNum = computed(() => parseFloat(String(cart.efectivo_pagado).replace(',', '.')) || 0)
const restoMedio = computed(() => {
  if (cart.medio_pago === 'efectivo' || cart.medio_pago === 'cta_corriente') return 0
  return Math.max(0, cart.total - efectivoPagadoNum.value)
})
const mostrarPagoMixto = computed(() => cart.medio_pago !== 'efectivo' && cart.medio_pago !== 'cta_corriente' && cart.total > 0)

function sugerenciasRecibido() {
  if (cart.total <= 0) return []
  const billetes = [100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000]
  const total = Math.ceil(cart.total)
  const sug = []
  for (const b of billetes) {
    if (b >= total && !sug.includes(b)) sug.push(b)
  }
  if (cart.total <= 20000) {
    const exacto = cart.total
    if (!sug.includes(exacto) && exacto > 0) sug.unshift(exacto)
  }
  return sug.slice(0, 5)
}

function autoCompletarRecibido(valor) {
  cart.recibido = String(valor)
}

function vaciarRecibido() {
  cart.recibido = ''
}

const recentTransactions = ref([])
const editingVentaId = ref(null)
const showSaleInfoModal = ref(false)
const saleInfoTarget = ref(null)
const emitiendoFactura = reactive({})
const facturaEmitida = reactive({})

const bankConfig = reactive({ banco_nombre: '', banco_titular: '', banco_alias: '' })
const mpConfig = reactive({ qr_fijo_url: '', qr_fijo_modo: 'dinamico' })
const showFixedQr = ref(false)

// Helper to normalize string: lowercase + remove accents (tildes)
const normalizeStr = v => {
  if (v == null) return ''
  const s = String(v).toLowerCase()
  return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
}

// Detecta el modo del input unificado a partir de su valor.
function detectarModo(valor) {
  const v = String(valor ?? '').trim()
  if (!v) return 'vacio'
  if (v.startsWith('*')) return 'manual'
  if (/^\d{8,}$/.test(v)) return 'codigo'
  return 'texto'
}

const filteredPOSProducts = computed(() => {
  let list = products.value
  if (selectedPOSCategory.value) {
    list = list.filter(p => p.categoria_id === selectedPOSCategory.value)
  }
  if (filterPorKilo.value) {
    list = list.filter(p => p.tipo_venta === 'kilo')
  }
  // El filtro de texto solo aplica en modo texto (no código ni manual).
  const modo = detectarModo(posLookupCode.value)
  const q = modo === 'texto' ? normalizeStr(posLookupCode.value).trim() : ''
  if (q) {
    list = list.filter(p => {
      if (!p) return false
      const nombre = normalizeStr(p.nombre || '')
      const marca = normalizeStr(p.marca || '')
      const codigo = normalizeStr(p.codigo_barras || '')
      return nombre.includes(q) || marca.includes(q) || codigo.includes(q)
    })
  }
  return list
})

onMounted(async () => {
  localStorage.setItem('apex_user', JSON.stringify({ nombre: auth.currentUser?.nombre || auth.currentUser?.username || '' }))
  try {
    const [clis, cfg, posCfg] = await Promise.all([
      api.get('/api/clientes').catch(() => null),
      api.get('/api/config/ajustes').catch(() => null),
      api.get('/api/config/pos').catch(() => null)
    ])
    await productosStore.fetchAll()
    const cliItems = clis?.data || clis || []
    if (Array.isArray(cliItems)) clientes.value = cliItems
    if (cfg && typeof cfg === 'object') {
      if (cfg.banco_nombre) bankConfig.banco_nombre = cfg.banco_nombre.valor || ''
      if (cfg.banco_titular) bankConfig.banco_titular = cfg.banco_titular.valor || ''
      if (cfg.banco_alias) bankConfig.banco_alias = cfg.banco_alias.valor || ''
      if (cfg.mercadopago_qr_fijo_url) mpConfig.qr_fijo_url = cfg.mercadopago_qr_fijo_url.valor || ''
      if (cfg.mercadopago_qr_fijo_modo) mpConfig.qr_fijo_modo = cfg.mercadopago_qr_fijo_modo.valor || 'dinamico'
      // Carritos default de Ajustes: se respetan por nombre. Los que falten
      // (borrados o renombrados) se vuelven a crear aca en cada recarga.
      if (cfg.pos_carritos_default?.valor) {
        try {
          const nombres = JSON.parse(cfg.pos_carritos_default.valor)
          const creados = carritoStore.asegurarDefaults(nombres)
          if (creados > 0) toast.info(`${creados} carrito(s) por defecto restaurado(s): ${nombres.filter(n => carritoStore.carritos.some(c => c.nombre === n)).join(', ')}`)
        } catch { /* lista default corrupta: se ignora y se sigue con lo que hay */ }
      }
    }
    // Los medios de pago habilitados viven en el server (los marca el dueño en
    // Ajustes): se copian a las prefs locales para que el POS no muestre otros.
    if (posCfg && Array.isArray(posCfg.enabledPaymentMethods)) {
      posPrefs.setEnabledPaymentMethods(posCfg.enabledPaymentMethods)
    }
    // El default del panel lateral (mini dashboard) viene de Ajustes: se aplica
    // sólo si el usuario nunca lo tocó a mano, así no se le cierra en cada
    // recarga el panel que abrió a propósito.
    if (posCfg && typeof posCfg.showStatsPanel === 'boolean') {
      posPrefs.aplicarDefaultPanel(posCfg.showStatsPanel)
    }
  } catch { /* sin datos */ }

  cargarConfigRecarga()
  fetchPOSStats()
  fetchRecentTransactions()
  cajaStore.fetchEstado()
  // Sincroniza lo que quedó sin subir: ventas y operaciones de caja, en el
  // orden en que pasaron. Si no hay nada, no hace ni un request.
  sincronizarPendientes().then(result => {
    if (result.subidas > 0) {
      toast.success(`${result.subidas} operación(es) sincronizada(s) exitosamente.`)
    }
  })
  // Cargar preferencias visuales POS
  showStatsPanel.value = posPrefs.prefs.showStatsPanel
  posVistaProductos.value = posPrefs.prefs.productViewMode
  // Auto-sync catálogo si pasó >1h desde última descarga
  const lastSync = localStorage.getItem('catalogo_last_sync')
  const hour = 60 * 60 * 1000
  if (!lastSync || Date.now() - Number(lastSync) > hour) {
    api.post('/api/catalogo/descargar').then(() => {
      localStorage.setItem('catalogo_last_sync', String(Date.now()))
    }).catch(() => {})
  }
  await nextTick()
  barcodeInput.value?.focus()
  if (route.query.editVentaId) {
    loadSaleForEditing(Number(route.query.editVentaId))
    router.replace({ query: {} })
  }
})

onUnmounted(() => {
  if (mpPollingInterval.value) clearInterval(mpPollingInterval.value)
})

async function fetchPOSStats() {
  try {
    const [dash, cajaRes, cajaEst] = await Promise.all([
      api.get('/api/dashboard/resumen').catch(() => null),
      api.get('/api/caja/resumen').catch(() => null),
      api.get('/api/caja/estado').catch(() => null)
    ])
    if (dash) {
      stats.ventas_hoy = dash.ventas_hoy || 0
      stats.tickets_hoy = dash.cant_ventas_hoy || 0
      stats.ticket_promedio = dash.ticket_promedio || 0
    }
    if (cajaRes && cajaRes.desglose) {
      stats.efectivo = cajaRes.desglose.efectivo || 0
    }
    if (cajaEst) {
      // El KPI "Caja" es el efectivo del cajón; las cuentas digitales van aparte
      stats.saldo_caja = cajaEst.saldo_efectivo ?? cajaEst.saldo_actual ?? 0
      stats.saldo_cuentas = cajaEst.saldo_cuenta_total || 0
    }
  } catch { /* fallback to mock */ }
}

async function abrirCajaDesdePos() {
  if (cajaStore.abierta) return true
  await cajaStore.fetchUltimoCierre()
  await cargarSaldosCuentasSugeridosPos()
  showAperturaModal.value = true
  return await new Promise(resolve => { aperturaResolver = resolve })
}

// El modal se puede cerrar sin confirmar (Cancelar, X o Escape). Al POS le
// importa: abrir la caja es condición previa de cobrar, y si el promise queda
// colgado el cobro nunca arranca.
watch(showAperturaModal, (abierto) => {
  if (abierto || !aperturaResolver) return
  aperturaResolver(false)
  aperturaResolver = null
})

// El saldo del último cierre se guarda solo para mostrarlo al lado del input
// como referencia. Nunca se escribe en el formulario: si se precargara, un clic
// de más abriría la caja con un saldo que nadie vio.
async function cargarSaldosCuentasSugeridosPos() {
  const saldosUltimos = {}
  try {
    const data = await api.get('/api/caja/saldos-cuentas')
    const sugeridos = data?.saldos || {}
    MEDIOS_CUENTA.forEach(m => {
      if (sugeridos[m] != null) saldosUltimos[m] = Number(sugeridos[m]) || 0
    })
  } catch { /* sin sugeridos: quedan en 0 */ }
  saldosUltimosCuentasPos.value = saldosUltimos
}

async function confirmarAperturaPos(payload) {
  abriendoCaja.value = true
  try {
    // Sin conexión la apertura queda encolada y el POS arranca igual: el
    // servidor la registra cuando vuelva la red.
    const { encolada } = await postearCaja('/api/caja/apertura', {
      monto_inicial: payload.monto_inicial,
      monto_retiro: payload.monto_retiro,
      motivo_retiro: payload.motivo_retiro,
      saldos_cuentas: payload.saldos_cuentas,
    }, 'Apertura de caja')
    await cajaStore.fetchEstado()
    showAperturaModal.value = false
    playOpenCash()
    const nCuentas = Object.keys(payload.saldos_cuentas).length
    let msg = encolada
      ? 'Caja abierta sin conexión — se registra sola al volver'
      : `Caja abierta con ${fc(payload.fondo)}`
    if (!encolada && payload.monto_retiro > 0) msg += ` · te llevaste ${fc(payload.monto_retiro)}`
    if (nCuentas) msg += ` · ${nCuentas} cuenta${nCuentas > 1 ? 's' : ''} digital${nCuentas > 1 ? 'es' : ''} a controlar`
    toast.success(msg)
    if (aperturaResolver) { aperturaResolver(true); aperturaResolver = null }
  } catch (e) {
    toast.error('Error al abrir caja: ' + (e.message || ''))
  } finally {
    abriendoCaja.value = false
  }
}

async function fetchRecentTransactions() {
  try {
    // `estado` filtra contra los valores reales de la venta (pendiente |
    // confirmada | anulada). Pidiendo "completada" —que no existe— volvía la
    // lista vacía y el panel se quedaba en "Sin transacciones hoy" cada vez
    // que se recargaba la página; solo se veía algo cuando la venta recién
    // hecha se agregaba a mano en memoria.
    //
    // Pide sólo las del día, como pidió el dueño: `fecha_desde` es el día de
    // hoy en hora del negocio (el backend lo interpreta en Argentina), así que
    // el panel no se llena con lo de ayer ni se queda corto la madrugada.
    const hoy = fechaLocalAR(new Date())
    const ventas = await api.get(
      `/api/ventas?page_size=5&estado=confirmada&fecha_desde=${hoy}`
    ).catch(() => null)
    const items = ventas?.data || ventas || []
    if (Array.isArray(items)) {
      recentTransactions.value = items.map(v => ({
        id: v.id,
        ventaNumero: v.numero,
        cliente: v.cliente_nombre || null,
        total: v.total,
        subtotal: v.subtotal,
        descuento: v.descuento || 0,
        medio_pago: v.medio_pago,
        items: (v.items || []).map(i => ({
          producto_id: i.producto_id,
          nombre: i.producto_nombre,
          cantidad: i.cantidad,
          precio_unitario: i.precio_unitario
        })),
        itemCount: v.items ? v.items.length : 0,
        hora: v.fecha ? formatTimeShort(v.fecha) : '',
        createdAt: v.created_at ? new Date(v.created_at).getTime() : Date.now()
      }))
    }
  } catch { /* sin datos */ }
}

function selectProductForLookup(product) {
  Object.assign(lookupProduct, {
    id: product.id,
    codigo_barras: product.codigo_barras,
    nombre: product.nombre,
    marca: product.marca,
    precio_venta: product.precio_venta,
    precio_costo: product.precio_costo,
    categoria_id: product.categoria_id,
    stock_actual: product.stock_actual,
    _loading: false,
    _searched: true,
    _qty: 1,
    _price: product.precio_venta
  })
}

// Reenfocar el input solo con la cámara cerrada: en mobile el foco abre el
// teclado virtual y taparía el carrito/escáner después de cada lectura.
function refocusBarcode() {
  if (scannerOpen.value) return
  nextTick(() => barcodeInput.value?.focus())
}

async function triggerPOSLookup({ automatico = false, code = null } = {}) {
  const fromInput = code == null
  const raw = (code != null ? String(code) : posLookupCode.value).trim()
  if (!raw) return

  if (raw.startsWith('*')) {
    clearTimeout(timerEntradaManual)
    const parts = raw.split('*')
    const nombre = (parts[1] || '').trim()
    const precio = parseFloat(parts[2] || '0')
    if (!nombre || !(precio > 0)) {
      if (!automatico) toast.warning('Formato: *Nombre*Precio. Ej: *COCA 1.5L*1500')
      return
    }
    if (fromInput) posLookupCode.value = ''
    const cleanCode = `GEN-${String(Date.now()).slice(-8)}`
    const tempProd = {
      id: Date.now() + Math.random(),
      codigo_barras: cleanCode,
      nombre, marca: '', precio_venta: precio, precio_costo: 0,
      stock_actual: 0, categoria_id: categories.value[0]?.id || 1,
      _pending: true, _nombre: nombre, _precio: precio
    }
    products.value.push(tempProd)
    addToCart(tempProd, 1, precio)
    toast.info(`${nombre} → ${cleanCode}. Se creará al confirmar la venta.`)
    refocusBarcode()
    return
  }

  // 1. Buscar en base local primero
  const local = products.value.find(p => p.codigo_barras === raw)
  if (local) {
    addToCart(local)
    if (fromInput) posLookupCode.value = ''
    if (!lookupBadges.value.some(b => b.includes(raw))) {
      lookupBadges.value.unshift(raw)
      if (lookupBadges.value.length > 10) lookupBadges.value.pop()
    }
    refocusBarcode()
    return
  }

  // 2. No está en local, buscar en API - mostrar panel con animación
  if (fromInput) posLookupCode.value = ''
  const lookupId = Date.now()
  lookupProduct._searchingExternal = true
  lookupProduct._barcode = raw
  lookupProduct._manualEntry = false
  lookupProduct.id = null
  lookupProduct._searched = false

  try {
    const resp = await api.post('/api/productos/lookup', { barcode: raw }).catch(() => null)
    if (resp && resp.id) {
      const localHit = products.value.find(p => p.id === resp.id)
      if (!localHit) {
        products.value.push({
          id: resp.id,
          codigo_barras: resp.codigo_barras,
          nombre: resp.nombre,
          marca: resp.marca || '',
          precio_venta: resp.precio_venta || 0,
          stock_actual: resp.stock_actual || 0,
          categoria_id: null,
          tipo_venta: resp.tipo_venta || 'unidad',
          precio_por_kilo: resp.precio_por_kilo || null,
          precio_por_unidad: resp.precio_por_unidad || null,
          controla_stock: resp.controla_stock !== false
        })
      }
      addToCart(localHit || products.value[products.value.length - 1])
      if (fromInput) posLookupCode.value = ''
      if (!lookupBadges.value.some(b => b.includes(raw))) {
        lookupBadges.value.unshift(raw)
        if (lookupBadges.value.length > 10) lookupBadges.value.pop()
      }
      refocusBarcode()
      return
    }
    if (resp && resp.nombre) {
      // Encontrado en fuentes externas - mostrar en panel
      lookupProduct._searchingExternal = false
      lookupProduct.id = lookupId
      lookupProduct.codigo_barras = raw
      lookupProduct.nombre = resp.nombre
      lookupProduct.marca = resp.marca || ''
      lookupProduct.precio_venta = resp.precio_referencia || resp.precio_venta || 0
      lookupProduct.precio_costo = resp.precio_costo || 0
      lookupProduct.stock_actual = resp.stock_actual || 0
      lookupProduct.categoria_id = resp.categoria_id
      lookupProduct._qty = 1
      lookupProduct._price = lookupProduct.precio_venta
      lookupProduct._searched = true
      if (resp.comparacion) {
        lookupBadges.value = resp.comparacion.map(c => `${c.fuente}: ${fc(c.precio)}`)
      }
      // Guardar en pendientes por si el usuario sigue escaneando
      pendingLookups.value.push({
        id: lookupId,
        barcode: raw,
        nombre: resp.nombre,
        marca: resp.marca || '',
        precio: lookupProduct.precio_venta,
        fuente: resp.fuente,
        type: 'found'
      })
      if (pendingLookups.value.length > 10) pendingLookups.value.shift()
    } else {
      // No encontrado - mostrar manual entry en panel
      lookupProduct._searchingExternal = false
      lookupProduct._manualEntry = true
      lookupProduct._manualNombre = ''
      lookupProduct._manualPrecio = 0
      lookupProduct._manualQty = 1
      lookupProduct._barcode = raw
      // Guardar en pendientes
      pendingLookups.value.push({
        id: lookupId,
        barcode: raw,
        nombre: '',
        marca: '',
        precio: 0,
        fuente: null,
        type: 'manual'
      })
      if (pendingLookups.value.length > 10) pendingLookups.value.shift()
    }
  } catch {
    lookupProduct._searchingExternal = false
    lookupProduct._manualEntry = true
    lookupProduct._manualNombre = ''
    lookupProduct._manualPrecio = 0
    lookupProduct._manualQty = 1
    lookupProduct._barcode = raw
  }

  refocusBarcode()
}

function addPendingLookupToCart(lookupId) {
  const lookup = pendingLookups.value.find(l => l.id === lookupId)
  if (!lookup) return
  if (!lookup.nombre) {
    showManualEntryForPending(lookupId)
    return
  }
  const tempProd = {
    id: Date.now() + Math.random(),
    codigo_barras: lookup.barcode,
    nombre: lookup.nombre,
    marca: lookup.marca,
    precio_venta: lookup.precio,
    precio_costo: 0,
    stock_actual: 0,
    categoria_id: categories.value[0]?.id || 1,
    _pending: true
  }
  products.value.push(tempProd)
  addToCart(tempProd, 1, lookup.precio)
  pendingLookups.value = pendingLookups.value.filter(l => l.id !== lookupId)
  toast.info(`${lookup.nombre} agregado al carrito.`)
  // Si hay pendientes, mostrar siguiente en panel
  showNextPendingInPanel()
}

function showManualEntryForPending(lookupId) {
  const lookup = pendingLookups.value.find(l => l.id === lookupId)
  if (!lookup) return
  pendingLookups.value = pendingLookups.value.filter(l => l.id !== lookupId)
  lookupProduct._manualEntry = true
  lookupProduct._searchingExternal = false
  lookupProduct._barcode = lookup.barcode
  lookupProduct._manualNombre = ''
  lookupProduct._manualPrecio = lookup.precio || 0
  lookupProduct._manualQty = 1
  lookupProduct.id = null
  lookupProduct._searched = false
  nextTick(() => barcodeInput.value?.focus())
}

function showNextPendingInPanel() {
  if (pendingLookups.value.length === 0) {
    closeLookupPanel()
    return
  }
  const next = pendingLookups.value.shift()
  if (next.type === 'found') {
    lookupProduct._searchingExternal = false
    lookupProduct._manualEntry = false
    lookupProduct.id = next.id
    lookupProduct.codigo_barras = next.barcode
    lookupProduct.nombre = next.nombre
    lookupProduct.marca = next.marca
    lookupProduct.precio_venta = next.precio
    lookupProduct._qty = 1
    lookupProduct._price = next.precio
    lookupProduct._searched = true
  } else {
    lookupProduct._searchingExternal = false
    lookupProduct._manualEntry = true
    lookupProduct._barcode = next.barcode
    lookupProduct._manualNombre = ''
    lookupProduct._manualPrecio = next.precio || 0
    lookupProduct._manualQty = 1
    lookupProduct.id = null
    lookupProduct._searched = false
  }
}

function addFoundToCart() {
  const tempProd = {
    id: Date.now() + Math.random(),
    codigo_barras: lookupProduct.codigo_barras,
    nombre: lookupProduct.nombre,
    marca: lookupProduct.marca,
    precio_venta: lookupProduct._price || lookupProduct.precio_venta,
    precio_costo: 0,
    stock_actual: 0,
    categoria_id: categories.value[0]?.id || 1,
    _pending: true
  }
  products.value.push(tempProd)
  // Remove from pending
  pendingLookups.value = pendingLookups.value.filter(l => l.id !== lookupProduct.id)
  addToCart(tempProd, lookupProduct._qty, lookupProduct._price || lookupProduct.precio_venta)
  showNextPendingInPanel()
}

function closeLookupPanel() {
  lookupProduct._searchingExternal = false
  lookupProduct._manualEntry = false
  lookupProduct.id = null
  lookupProduct._searched = false
  lookupProduct._barcode = ''
}

// La entrada manual *Nombre*Precio se confirma sola cuando el operador deja de
// escribir. Antes se disparaba en el SEGUNDO '*', cuando el precio todavia no
// estaba tipeado: saltaba el aviso de formato y se borraba lo escrito.
const MS_ESPERA_ENTRADA_MANUAL = 700
let timerEntradaManual = null

function handlePOSInput() {
  const val = posLookupCode.value.trim()
  clearTimeout(timerEntradaManual)
  // Solo cuando ya hay algo despues del segundo '*': con el precio a medias se
  // sigue escribiendo y el input se deja como esta.
  if (val.startsWith('*') && /^\*[^*]+\*\d/.test(val)) {
    timerEntradaManual = setTimeout(() => triggerPOSLookup({ automatico: true }), MS_ESPERA_ENTRADA_MANUAL)
  }
  lookupProduct._searched = false
  lookupProduct.id = null
}

function handleUnifiedEnter() {
  const modo = detectarModo(posLookupCode.value)
  if (modo === 'manual' || modo === 'codigo') {
    triggerPOSLookup()
  } else {
    handleTextSearchEnter()
  }
}

function addManualToCart() {
  const nombre = lookupProduct._manualNombre?.trim()
  const precio = lookupProduct._manualPrecio || 0
  const qty = lookupProduct._manualQty || 1

  if (!nombre) {
    toast.error('Ingresá un nombre para el producto')
    return
  }
  if (precio <= 0) {
    toast.error('Ingresá un precio válido')
    return
  }

  const seq = products.value.filter(p => p.codigo_barras && (p.codigo_barras.startsWith('GEN-') || p.codigo_barras.startsWith('*MANUAL*'))).length + 1
  const cleanCode = `*MANUAL*${String(seq).padStart(6, '0')}`
  const tempProd = {
    id: Date.now() + Math.random(),
    codigo_barras: cleanCode,
    nombre, marca: '', precio_venta: precio, precio_costo: 0,
    stock_actual: 0, categoria_id: categories.value[0]?.id || 1,
    _pending: true, _nombre: nombre, _precio: precio
  }
  products.value.push(tempProd)
  addToCart(tempProd, qty, precio)
  toast.info(`${nombre} agregado. Se guardará como *MANUAL* al confirmar venta.`)
  // Remove from pending and show next
  const barcode = lookupProduct._barcode
  pendingLookups.value = pendingLookups.value.filter(l => l.barcode !== barcode)
  showNextPendingInPanel()
}

function addToCart(product, qty = 1, price = null) {
  const isManual = product._pending || (product.codigo_barras && (product.codigo_barras.startsWith('*MANUAL*') || product.codigo_barras.startsWith('GEN-')))
  const sinCtrlStock = product.controla_stock === false

  const oferta = ofertas.value.find(o => o.producto_id === product.id && o.activo)
  const factor = Math.max(1, Number(product.unidades_por_bulto) || 1)
  const precioUnidadLista = product.precio_unidad ?? product.precio_venta ?? 0
  const precioBultoLista = product.precio_bulto ?? (precioUnidadLista * factor)
  const basePrice = price || product.precio_por_kilo || precioUnidadLista || 0

  const existing = cart.items.find(i => i.producto_id === product.id && (i.unidad_pedido || 'unidad') === 'unidad')

  const newQty = (existing ? existing.cantidad : 0) + qty
  if (!isManual && !sinCtrlStock && product.stock_actual !== undefined && newQty > product.stock_actual) {
    toast.warning(`Stock insuficiente: ${product.stock_actual} disponibles. Se venderá igual y quedará bajo revisión.`)
  }

  if (existing) {
    existing.cantidad += qty
    if (!isManual && !sinCtrlStock && product.stock_actual !== undefined && existing.cantidad > product.stock_actual) existing._revision = true
    if (oferta && !isManual) existing.oferta = { ...oferta }
  } else {
    cart.items.push({
      producto_id: product.id,
      nombre: product.nombre,
      codigo_barras: product.codigo_barras,
      precio_unitario: basePrice,
      cantidad: qty,
      unidad_pedido: 'unidad',
      unidades_por_bulto: factor,
      precio_unidad_lista: precioUnidadLista,
      precio_bulto_lista: precioBultoLista,
      oferta: oferta && !isManual ? { ...oferta } : null,
      tipo_venta: product.tipo_venta || 'unidad',
      precio_kilo: product.precio_por_kilo || null,
      precio_unidad: product.precio_por_unidad || null,
      por_kilo: product.tipo_venta === 'kilo' || (product.tipo_venta === 'ambos' && basePrice === product.precio_por_kilo),
      peso: product.tipo_venta === 'kilo' ? (qty > 1 ? qty : 1) : null,
      _importe: product.tipo_venta === 'kilo' ? Math.round((qty > 1 ? qty : 1) * basePrice * 100) / 100 : null,
      _revision: !isManual && !sinCtrlStock && product.stock_actual !== undefined && qty > product.stock_actual,
    })
  }

  lookupProduct.id = null
  lookupProduct._searched = false
  recalcCart()
  nextTick(() => barcodeInput.value?.focus())
}

// --- Recargas de saldo -----------------------------------------------------
const showRecargaModal = ref(false)
const recargaCfg = ref({
  monto_base: 1000, adicional_pct: 10, medio_pago_carga: 'smartpoint',
  producto_id: null, producto: null, medios_pago_disponibles: []
})
const recargaForm = reactive({ monto: 1000, error: '', medio_pago_carga: '' })

const recargaHabilitada = computed(() => !!recargaCfg.value.producto_id)
const puedeConfigurarRecargas = computed(() => ['admin', 'encargado'].includes(auth.currentUser?.rol))
const medioPagoCargaLabel = computed(() => {
  const found = mediosPago.value.find(m => m.value === recargaCfg.value.medio_pago_carga)
  return found ? found.label : recargaCfg.value.medio_pago_carga
})
const mediosPagoCargaDisponibles = computed(() => [
  { valor: 'smartpoint', label: 'SmartPoint' },
  { valor: 'mercadopago_qr', label: 'MercadoPago QR' },
  { valor: 'mercadopago_pos', label: 'MercadoPago POS' },
  { valor: 'qr_interop', label: 'QR Interoperable' },
])
const recargaUnidades = computed(() => {
  const base = recargaCfg.value.monto_base || 1000
  const n = (recargaForm.monto || 0) / base
  return Number.isInteger(n) && n > 0 ? n : 0
})
const recargaCalculo = computed(() => {
  const base = recargaCfg.value.monto_base || 1000
  const pct = recargaCfg.value.adicional_pct ?? 10
  const cargado = base * recargaUnidades.value
  const adicional = Math.round(cargado * pct) / 100
  return { monto_cargado: cargado, adicional_monto: adicional, total_cobrar: cargado + adicional }
})
const recargaValido = computed(() => !!recargaCfg.value.producto_id && recargaUnidades.value > 0 && !recargaForm.error)

async function cargarConfigRecarga() {
  try {
    const data = await api.get('/api/recargas/config')
    if (data) {
      recargaCfg.value = { ...recargaCfg.value, ...data }
      if (!recargaForm.monto) recargaForm.monto = recargaCfg.value.monto_base
    }
  } catch { /* el POS sigue funcionando sin recargas */ }
}

function abrirModalRecarga() {
  recargaForm.error = ''
  if (!recargaForm.monto) recargaForm.monto = recargaCfg.value.monto_base
  showRecargaModal.value = true
}

function setMontoRecarga(n) {
  recargaForm.monto = recargaCfg.value.monto_base * n
  recargaForm.error = ''
}

function validarMontoRecarga() {
  const base = recargaCfg.value.monto_base || 1000
  const monto = recargaForm.monto || 0
  if (monto <= 0) {
    recargaForm.error = 'Ingresá un monto mayor a 0'
  } else if (monto % base !== 0) {
    recargaForm.error = `El monto debe ser múltiplo de ${fc(base)}`
  } else {
    recargaForm.error = ''
  }
}

function irAAjustesRecargas() {
  showRecargaModal.value = false
  router.push({ name: 'ajustes', query: { tab: 'recargas' } })
}

function agregarRecargaAlCarrito() {
  validarMontoRecarga()
  if (!recargaValido.value) return

  const unidades = recargaUnidades.value
  const precioUnitario = recargaCfg.value.precio_venta_unidad
    || Math.round((recargaCfg.value.monto_base * (1 + (recargaCfg.value.adicional_pct || 0) / 100)) * 100) / 100
  const nombre = `${recargaCfg.value.producto?.nombre || 'Recarga'} ${fc(recargaCalculo.value.monto_cargado)}`

  const medioPagoCargaSeleccionado = recargaForm.medio_pago_carga || ''

  const existing = cart.items.find(i => i.producto_id === recargaCfg.value.producto_id && i._recarga)
  if (existing) {
    existing.cantidad += unidades
    existing.nombre = `${recargaCfg.value.producto?.nombre || 'Recarga'} ${fc(recargaCalculo.value.monto_cargado)}`
    existing._recarga.medio_pago_carga = medioPagoCargaSeleccionado
  } else {
    cart.items.push({
      producto_id: recargaCfg.value.producto_id,
      nombre,
      codigo_barras: null,
      precio_unitario: precioUnitario,
      cantidad: unidades,
      oferta: null,
      tipo_venta: 'unidad',
      por_kilo: false,
      peso: null,
      medio_pago_carga: medioPagoCargaSeleccionado,
      _recarga: {
        monto_cargado: recargaCalculo.value.monto_cargado,
        adicional: recargaCalculo.value.adicional_monto,
        medio_pago_carga: medioPagoCargaSeleccionado
      }
    })
  }

  recalcCart()
  showRecargaModal.value = false
  toast.success(`Recarga de ${fc(recargaCalculo.value.monto_cargado)} agregada al carrito.`)
}

function handlePagoKeydown(event) {
  const pagos = mediosPago.value.map(m => m.value)
  const key = event.key
  if (key >= '1' && key <= '7') {
    // El atajo va hasta cuántos medios hay hoy: con menos de 7 habilitados,
    // la tecla que sobraba dejaba `medio_pago` en undefined.
    const idxAtajo = parseInt(key, 10) - 1
    if (idxAtajo < pagos.length) {
      event.preventDefault()
      cart.medio_pago = pagos[idxAtajo]
    }
  } else if (key === 'ArrowLeft') {
    event.preventDefault()
    const idx = pagos.indexOf(cart.medio_pago)
    cart.medio_pago = pagos[Math.max(0, idx - 1)]
  } else if (key === 'ArrowRight') {
    event.preventDefault()
    const idx = pagos.indexOf(cart.medio_pago)
    cart.medio_pago = pagos[Math.min(pagos.length - 1, idx + 1)]
  } else if (key === 'Enter') {
    event.preventDefault()
    if (!event.repeat) enfocarConfirmar()
  } else if (key === 'Tab') {
    if (event.shiftKey) {
      event.preventDefault()
      barcodeInput.value?.focus()
    } else if (cart.items.length) {
      event.preventDefault()
      enfocarConfirmar()
    }
  }
}

function enfocarConfirmar() {
  confirmBtn.value?.$el?.focus()
}

function handleBuscadorKeydown(event) {
  if (event.key !== 'Tab' || event.shiftKey || !cart.items.length) return
  const panelAbierto = lookupProduct._loading || lookupProduct._searchingExternal || lookupProduct.id || lookupProduct._searched || lookupProduct._manualEntry
  if (panelAbierto) return
  event.preventDefault()
  pagoSection.value?.focus()
}

function handleConfirmKeydown(event) {
  if (event.key === 'Tab' && event.shiftKey) {
    event.preventDefault()
    pagoSection.value?.focus()
  }
}

function totalLinea(i) {
  if (i.por_kilo) {
    if (i._importe != null && i._importe > 0) return i._importe
    return (i.precio_unitario || 0) * (i.peso || 0)
  }
  return (i.precio_unitario || 0) * (i.cantidad || 0)
}

function recalcCart() {
  carritoStore.tocar()
  cart.subtotal = cart.items.reduce((sum, i) => {
    const porKilo = i.por_kilo
    const qty = porKilo ? (i.peso || 0) : (i.cantidad || 0)
    const unitPrice = i.precio_unitario || 0
    let lineTotal = totalLinea(i)

    if (i.oferta && !porKilo) {
      const req = i.oferta.requiere_cantidad || 2
      if (qty >= req) {
        if (i.oferta.tipo === 'porcentaje') {
          const desc = lineTotal * (i.oferta.valor / 100)
          lineTotal = Math.max(0, lineTotal - desc)
        } else if (i.oferta.tipo === 'monto_fijo') {
          const mult = Math.floor(qty / req)
          const desc = i.oferta.valor * mult
          lineTotal = Math.max(0, lineTotal - desc)
        } else if (i.oferta.tipo === '2x1') {
          const mult = Math.floor(qty / req)
          lineTotal = unitPrice * (qty - mult)
        }
      }
    }

    i._precio_neto = qty > 0 ? lineTotal / qty : unitPrice

    return sum + lineTotal
  }, 0)
  cart.total = Math.max(0, cart.subtotal - (cart.descuento || 0))
}

function vaciarCarrito() {
  cart.items.splice(0, cart.items.length)
  recalcCart()
  cart.descuento = 0
  cart.cliente_id = ''
  cart.recibido = ''
  cart.efectivo_pagado = ''
}

function updateCartQty(idx, qty) {
  if (qty <= 0) {
    removeFromCart(idx)
    return
  }
  const item = cart.items[idx]
  const prod = products.value.find(p => p.id === item.producto_id)
  const isManual = prod?._pending || (prod?.codigo_barras && (prod.codigo_barras.startsWith('*MANUAL*') || prod.codigo_barras.startsWith('GEN-')))
  if (!isManual && prod && prod.controla_stock !== false && prod.stock_actual !== undefined && qty > prod.stock_actual) {
    toast.warning(`Stock insuficiente: ${prod.stock_actual} disponibles. Se venderá igual y quedará bajo revisión.`)
    item._revision = true
  } else {
    item._revision = false
  }
  item.cantidad = qty
  recalcCart()
}

function togglePorKilo(idx) {
  const item = cart.items[idx]
  item.por_kilo = !item.por_kilo
  if (item.por_kilo) {
    item.peso = 1
    item.precio_unitario = item.precio_kilo
    item._importe = item.precio_kilo || null
  } else {
    item.peso = null
    item._importe = null
    item.precio_unitario = item.precio_unidad
  }
  recalcCart()
}

function toggleUnidadPedido(idx) {
  const item = cart.items[idx]
  if (item.por_kilo) return
  const pasarABulto = (item.unidad_pedido || 'unidad') !== 'bulto'
  item.unidad_pedido = pasarABulto ? 'bulto' : 'unidad'
  const factor = Math.max(1, Number(item.unidades_por_bulto) || 1)
  const precioUnidad = item.precio_unidad_lista ?? item.precio_unitario ?? 0
  const precioBulto = item.precio_bulto_lista ?? (precioUnidad * factor)
  item.precio_unitario = pasarABulto ? precioBulto : precioUnidad
  recalcCart()
}

function toggleStatsPanel() {
  showStatsPanel.value = !showStatsPanel.value
  posPrefs.setShowStatsPanel(showStatsPanel.value)
}

function toggleProductViewMode() {
  posVistaProductos.value = posVistaProductos.value === 'grilla' ? 'lista' : 'grilla'
  posPrefs.setProductViewMode(posVistaProductos.value)
}

function updateCartPeso(idx, value) {
  const item = cart.items[idx]
  const peso = parseFloat(String(value).replace(',', '.')) || 0
  item.peso = peso > 0 ? peso : null
  item._importe = peso > 0 ? Math.round(peso * (item.precio_unitario || 0) * 100) / 100 : null
  recalcCart()
}

function updateCartImporte(idx, value) {
  const item = cart.items[idx]
  const importe = parseFloat(String(value).replace(',', '.')) || 0
  const precio = item.precio_unitario || 0
  if (importe > 0 && precio > 0) {
    item._importe = importe
    item.peso = Math.round((importe / precio) * 1000) / 1000
  } else if (importe > 0) {
    item._importe = importe
  } else {
    item._importe = null
    item.peso = null
  }
  recalcCart()
}

async function removeFromCart(idx) {
  const item = cart.items[idx]
  if (!item) return
  if (!await confirmar({
    titulo: `¿Quitar "${item.nombre || item.producto_nombre || 'producto'}"?`,
    texto: `Son ${fc(item.precio_venta * item.cantidad)} del carrito.`,
    aceptar: 'Quitar producto',
    peligro: true,
  })) return
  const pos = cart.items.indexOf(item)
  if (pos === -1) return
  cart.items.splice(pos, 1)
  recalcCart()
}

async function confirmarVenta() {
  if (confirmando.value) return
  if (!cart.items.length || cart.total <= 0) {
    if (!cart.items.length) toast.warning('El carrito está vacío')
    return
  }
  if (cart.medio_pago === 'efectivo' && cart.recibido && recibidoNum.value < cart.total) {
    toast.error(`El efectivo recibido no alcanza: faltan ${fc(falta.value)}`)
    return
  }
  if (mostrarPagoMixto.value && cart.efectivo_pagado && efectivoPagadoNum.value >= cart.total) {
    toast.error('Si paga todo en efectivo, seleccioná el medio Efectivo directamente')
    return
  }
  if (!cajaStore.abierta) {
    if (!(await abrirCajaDesdePos())) return
    return confirmarVenta()
  }

  confirmando.value = true
  let ventaNumero = ''
  let ventaTotal = cart.total
  let ventaResp = null

  try {
    for (const item of cart.items) {
      // El id temporal es la marca de "todavía no existe en la base": no
      // alcanza con `_pending`, que puede haberse perdido en un intento sin red.
      // El carrito se guarda en el navegador, así que tras un refresco el
      // producto temporal ya no está en `products`: los datos salen del ítem.
      if (!esIdTemporal(item.producto_id)) continue
      const prod = products.value.find(p => p.id === item.producto_id)
      const nombre = prod?._nombre || item.nombre || prod?.nombre
      if (!nombre) continue
      try {
        const resp = await api.post('/api/productos/pos', {
          codigo_barras: prod?.codigo_barras || item.codigo_barras || null,
          nombre,
          precio_venta: prod?._precio ?? item.precio_unitario ?? prod?.precio_venta ?? 0,
          precio_costo: 0, fuente: 'manual',
          cantidad_inicial: item.cantidad,
          categoria_id: prod?.categoria_id || 1
        })
        if (resp && resp.id) {
          item.producto_id = resp.id
          if (prod) {
            prod.id = resp.id
            prod.stock_actual = item.cantidad
            prod._pending = false
          }
          toast.info(`${nombre} creado con stock=${item.cantidad}. Tras la venta quedará en 0.`)
        }
      } catch {
        if (prod) prod.stock_actual = item.cantidad
      }
    }

    ventaResp = await api.post('/api/ventas', { cliente_id: cart.cliente_id || undefined })
    if (ventaResp && ventaResp.id) {
      const ventaId = ventaResp.id
      ventaNumero = ventaResp.numero || `#${ventaId}`

      for (const item of cart.items) {
        await api.post(`/api/ventas/${ventaId}/items`, {
          producto_id: item.producto_id,
          cantidad: item.cantidad,
          precio_unitario: item.por_kilo ? item.precio_unitario : (item._precio_neto || item.precio_unitario),
          oferta_tipo: item.oferta?.tipo || null,
          oferta_valor: item.oferta?.valor || null,
          oferta_info: item.oferta ? `${item.oferta.tipo === 'porcentaje' ? item.oferta.valor + '% OFF' : item.oferta.tipo === 'monto_fijo' ? '$' + item.oferta.valor + ' OFF' : '2x1'}` : null,
          por_kilo: item.por_kilo || false,
          peso: item.peso || null,
          importe: item.por_kilo && item._importe ? item._importe : null,
          medio_pago_carga: item.medio_pago_carga || null,
          unidad_pedido: item.unidad_pedido || 'unidad',
        })
      }

      // Si es MercadoPago QR o POS, generar orden y esperar pago
      if (cart.medio_pago === 'mercadopago_qr') {
        confirmando.value = false
        const montoQr = cart.total
        vaciarCarrito()
        await iniciarPagoMpQr(ventaId, ventaNumero, montoQr)
        nextTick(() => barcodeInput.value?.focus())
        return
      }

      if (cart.medio_pago === 'mercadopago_pos') {
        confirmando.value = false
        const montoQr = cart.total
        vaciarCarrito()
        await iniciarPagoMpPos(ventaId, ventaNumero, montoQr)
        nextTick(() => barcodeInput.value?.focus())
        return
      }

      if (cart.medio_pago === 'qr_interop') {
        confirmando.value = false
        const montoQi = mostrarPagoMixto.value ? restoMedio.value : cart.total
        const efectivoQi = mostrarPagoMixto.value ? efectivoPagadoNum.value : 0
        vaciarCarrito()
        await iniciarPagoQi(ventaId, ventaNumero, montoQi, efectivoQi)
        nextTick(() => barcodeInput.value?.focus())
        return
      }

      const confirmResp = await api.put(`/api/ventas/${ventaId}/confirmar`, {
        medio_pago: cart.medio_pago,
        efectivo_pagado: mostrarPagoMixto.value ? efectivoPagadoNum.value : 0,
        descuento: cart.descuento || 0,
        cliente_id: cart.cliente_id || undefined,
        comprador_cuit: cart.comprador_cuit || undefined
      })
      if (confirmResp && confirmResp.total) {
        ventaTotal = confirmResp.total
      }
      toast.success(`Venta ${ventaNumero} confirmada. Total: ${fc(ventaTotal)}`)
      playSale()
      firstSaleOfDay()
    } else {
      throw new Error('No se pudo crear la venta')
    }
  } catch (e) {
    if (!ventaResp) {
      if (e?.status) {
        toast.error(e.data?.detail || e.message || 'Error creando la venta')
      } else {
        const saleData = {
          cliente_id: cart.cliente_id || undefined,
          comprador_cuit: cart.comprador_cuit || undefined,
          items: cart.items.map(item => {
            const prod = products.value.find(p => p.id === item.producto_id)
            return {
              producto_id: item.producto_id,
              cantidad: item.cantidad,
              precio_unitario: item.por_kilo ? item.precio_unitario : (item._precio_neto || item.precio_unitario),
              oferta_tipo: item.oferta?.tipo || null,
              oferta_valor: item.oferta?.valor || null,
              oferta_info: item.oferta ? `${item.oferta.tipo === 'porcentaje' ? item.oferta.valor + '% OFF' : item.oferta.tipo === 'monto_fijo' ? '$' + item.oferta.valor + ' OFF' : '2x1'}` : null,
              por_kilo: item.por_kilo || false,
              peso: item.peso || null,
              importe: item.por_kilo && item._importe ? item._importe : null,
              medio_pago_carga: item.medio_pago_carga || null,
              // Un producto que no existía en la base al momento de cobrar se
              // guarda completo: el sync lo crea antes de meter el ítem, en vez
              // de mandar un id temporal que el backend rechaza con 422.
              producto_nuevo: esIdTemporal(item.producto_id) ? {
                codigo_barras: item.codigo_barras || prod?.codigo_barras || null,
                nombre: item.nombre || prod?.nombre || '',
                precio_venta: item.por_kilo ? item.precio_unitario : (item._precio_neto || item.precio_unitario),
                precio_costo: 0,
                fuente: 'manual',
                cantidad_inicial: item.cantidad,
                categoria_id: prod?.categoria_id || 1,
              } : null,
            }
          }),
          medio_pago: cart.medio_pago,
          efectivo_pagado: mostrarPagoMixto.value ? efectivoPagadoNum.value : 0,
          descuento: cart.descuento || 0,
        }
        addPendingSale(saleData)
        toast.warning('Sin conexión. Venta guardada para sincronizar después.')
        for (const item of cart.items) {
          const prod = products.value.find(p => p.id === item.producto_id)
          if (prod && !prod._pending) {
            prod.stock_actual = Math.max(0, prod.stock_actual - item.cantidad)
          }
        }
      }
    } else {
      toast.warning('Venta creada pero no confirmada en backend. Revisá en Ventas.')
    }
  }

  stats.ventas_hoy += ventaTotal
  stats.tickets_hoy += 1
  stats.ticket_promedio = Math.round(stats.ventas_hoy / stats.tickets_hoy)
  if (cart.medio_pago === 'efectivo') {
    stats.efectivo += ventaTotal
    stats.saldo_caja += ventaTotal
  }

  recentTransactions.value.unshift({
    id: ventaResp?.id || Date.now(),
    ventaNumero: ventaNumero || `#${Date.now().toString().slice(-6)}`,
    cliente: clientes.value.find(c => c.id === cart.cliente_id)?.nombre || null,
    total: ventaTotal,
    subtotal: cart.subtotal,
    descuento: cart.descuento || 0,
    medio_pago: cart.medio_pago,
    items: cart.items.map(i => ({ ...i })),
    itemCount: cart.items.length,
    hora: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }),
    createdAt: Date.now()
  })
  if (recentTransactions.value.length > 20) recentTransactions.value.pop()

  ticketData.numero = ventaNumero || `#${Date.now().toString().slice(-6)}`
  ticketData.fecha = new Date().toLocaleString('es-AR')
  ticketData.items = cart.items.map(i => ({ ...i }))
  ticketData.total = ventaTotal
  ticketData.descuento = cart.descuento
  ticketData.medio_pago = cart.medio_pago
  ticketData.cliente = clientes.value.find(c => c.id === cart.cliente_id)?.nombre || ''
  ticketData.venta_id = ventaResp?.id || null
  showTicket.value = true

  vaciarCarrito()
  confirmando.value = false
  productosStore.refreshProductos()
  nextTick(() => barcodeInput.value?.focus())
}

function viewSaleInfo(t) {
  saleInfoTarget.value = t
  showSaleInfoModal.value = true
}

async function emitirFactura(t) {
  if (!t.id || isNaN(t.id)) return
  emitiendoFactura[t.id] = true
  try {
    const resp = await api.post(`/api/facturacion/facturas/${t.id}/emitir`)
    if (resp && resp.estado === 'rechazada') {
      toast.error(`Factura rechazada: ${resp.error_message || 'verificar cert/key AFIP'}`)
      facturaEmitida[t.id] = false
    } else if (resp && resp.cae) {
      facturaEmitida[t.id] = true
      toast.success(`Factura emitida con CAE: ${resp.cae}`)
    } else if (resp && resp.error_message) {
      toast.warning(`Factura: ${resp.error_message}`)
      facturaEmitida[t.id] = true
    } else {
      toast.info('Factura procesada')
      facturaEmitida[t.id] = true
    }
  } catch (e) {
    toast.error(e.data?.detail || 'Error al emitir factura')
  }
  emitiendoFactura[t.id] = false
}

function reopenTicket(t) {
  ticketData.numero = t.ventaNumero || `#${t.id}`
  ticketData.fecha = t.hora || ''
  ticketData.items = t.items || []
  ticketData.total = t.total
  ticketData.descuento = t.descuento || 0
  ticketData.medio_pago = t.medio_pago
  ticketData.cliente = t.cliente || ''
  ticketData.venta_id = t.id || null
  showTicket.value = true
}

async function onEmitirFactura(ventaId) {
  if (!ventaId) return
  try {
    const resp = await api.post(`/api/facturacion/facturas/${ventaId}/emitir`)
    if (resp && resp.estado === 'rechazada') {
      toast.error(`Factura rechazada: ${resp.error_message || 'verificar AFIP'}`)
    } else if (resp && resp.cae) {
      toast.success(`CAE: ${resp.cae}`)
      ticketData.factura = `CAE: ${resp.cae}`
    } else {
      toast.info('Factura procesada')
    }
  } catch (e) {
    toast.error('Error al emitir factura')
  }
}

async function editSale(t) {
  if (Date.now() - t.createdAt > 60000) {
    toast.warning('Ya pasó el minuto para editar')
    return
  }
  editingVentaId.value = t.id
  try {
    await api.put(`/api/ventas/${t.id}/anular?edit=true`, {})
    toast.info('Venta original anulada. Editá el carrito y confirmá.')
  } catch {
    toast.error('No se pudo anular la venta original')
    editingVentaId.value = null
    return
  }
  // Editar una venta carga sus items en el carrito activo. Si ese carrito
  // tiene algo sin cobrar (por ejemplo el de una mesa), se aparta primero para
  // no pisarlo.
  if (cart.items.length) {
    const apartado = carritoStore.crear(`${carritoStore.activo.nombre} (sin cobrar)`)
    if (apartado) {
      carritoStore.activar(apartado.id)
      toast.info(`"${apartado.nombre}" quedó aparte con ${apartado.items.length} producto(s)`)
    }
  }
  cart.items = (t.items || []).map(i => ({ ...i }))
  cart.descuento = t.descuento || 0
  cart.medio_pago = t.medio_pago || 'efectivo'
  cart.cliente_id = ''
  recalcCart()
  toast.info(`Productos cargados. Editá y confirmá la venta.`)
  nextTick(() => barcodeInput.value?.focus())
}

async function loadSaleForEditing(ventaId) {
  try {
    const res = await api.get(`/api/ventas/${ventaId}`)
    const v = res?.data || res
    if (!v || !v.items) return
    await api.put(`/api/ventas/${ventaId}/anular?edit=true`, {})
    toast.info('Venta original anulada. Editá el carrito y confirmá.')
    if (cart.items.length) {
      const apartado = carritoStore.crear(`${carritoStore.activo.nombre} (sin cobrar)`)
      if (apartado) {
        carritoStore.activar(apartado.id)
        toast.info(`"${apartado.nombre}" quedó aparte con ${apartado.items.length} producto(s)`)
      }
    }
    cart.items = (v.items || []).map(i => ({
      producto_id: i.producto_id,
      nombre: i.producto_nombre,
      codigo_barras: '',
      precio_unitario: i.precio_unitario,
      cantidad: i.cantidad
    }))
    cart.descuento = v.descuento || 0
    cart.medio_pago = v.medio_pago || 'efectivo'
    cart.cliente_id = v.cliente_id || ''
    editingVentaId.value = ventaId
    recalcCart()
    toast.success(`Productos cargados. Editá y confirmá la venta.`)
    nextTick(() => barcodeInput.value?.focus())
  } catch {
    toast.error('No se pudo cargar la venta para edición')
  }
}

// MercadoPago QR functions
function generarQrImageUrl(qrData, size = 300) {
  if (!qrData) return null
  return `https://api.qrserver.com/v1/create-qr-code/?size=${size}x${size}&data=${encodeURIComponent(qrData)}`
}

async function iniciarPagoMpQr(ventaId, ventaNumero, monto) {
  mpQrLoading.value = true
  mpQrError.value = ''
  mpQrData.value = null
  mpVentaId.value = ventaId
  mpOrderId.value = null
  mpQrModal.value = true

  try {
    const resp = await api.post('/api/pagos/mercadopago/crear-orden', {
      venta_id: ventaId,
      descripcion: `Venta ${ventaNumero}`
    })
    if (resp && resp.success) {
      const qrData = resp.qr_data
      mpQrData.value = {
        order_id: resp.order_id,
        qr_data: qrData,
        qr_image_url: generarQrImageUrl(qrData),
        monto: monto,
        venta_numero: ventaNumero
      }
      mpOrderId.value = resp.order_id
      startMpPolling(ventaId, resp.order_id)
    } else {
      throw new Error(resp?.detail || 'Error al crear orden de pago')
    }
  } catch (e) {
    mpQrError.value = e.response?.data?.detail || e.message || 'Error desconocido'
  } finally {
    mpQrLoading.value = false
  }
}

function startMpPolling(ventaId, orderId) {
  if (mpPollingInterval.value) {
    clearInterval(mpPollingInterval.value)
  }
  mpPollingInterval.value = setInterval(async () => {
    try {
      const resp = await api.get(`/api/ventas/${ventaId}`)
      const venta = resp?.data || resp
      if (venta && venta.estado === 'confirmada') {
        clearInterval(mpPollingInterval.value)
        mpPollingInterval.value = null
        mpQrModal.value = false
        await onMpPagoConfirmado(ventaId, orderId)
      }
    } catch {
      // Ignore polling errors
    }
  }, 3000)
}

async function onMpPagoConfirmado(ventaId, orderId) {
  try {
    const resp = await api.get(`/api/ventas/${ventaId}`)
    const venta = resp?.data || resp
    if (venta && venta.estado === 'confirmada') {
      toast.success(`Pago confirmado! Venta ${venta.numero} completada.`)
      playSale()
      firstSaleOfDay()

      ticketData.numero = venta.numero
      ticketData.fecha = new Date().toLocaleString('es-AR')
      ticketData.items = venta.items || []
      ticketData.total = venta.total
      ticketData.descuento = venta.descuento || 0
      ticketData.medio_pago = 'mercadopago_qr'
      ticketData.cliente = venta.cliente_nombre || ''
      ticketData.venta_id = ventaId
      showTicket.value = true

      stats.ventas_hoy += venta.total
      stats.tickets_hoy += 1
      stats.ticket_promedio = Math.round(stats.ventas_hoy / stats.tickets_hoy)
      // El pago entra a la cuenta digital, no al cajón

      recentTransactions.value.unshift({
        id: ventaId,
        ventaNumero: venta.numero,
        cliente: venta.cliente_nombre || null,
        total: venta.total,
        subtotal: venta.subtotal,
        descuento: venta.descuento || 0,
        medio_pago: 'mercadopago_qr',
        items: (venta.items || []).map(i => ({
          producto_id: i.producto_id,
          nombre: i.producto_nombre,
          cantidad: i.cantidad,
          precio_unitario: i.precio_unitario
        })),
        itemCount: venta.items ? venta.items.length : 0,
        hora: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }),
        createdAt: Date.now()
      })
      if (recentTransactions.value.length > 20) recentTransactions.value.pop()

      vaciarCarrito()
    } else {
      toast.warning('Pago registrado pero venta no confirmada. Refrescando...')
      fetchRecentTransactions()
    }
  } catch {
    toast.warning('Pago recibido. Refrescando estado de venta...')
    fetchRecentTransactions()
  }
}

function cancelMpQr() {
  if (mpPollingInterval.value) {
    clearInterval(mpPollingInterval.value)
    mpPollingInterval.value = null
  }
  mpQrModal.value = false
  mpQrData.value = null
  mpVentaId.value = null
  mpOrderId.value = null
  toast.info('Cobro con QR cancelado')
}

// QR interoperable BCRA functions
async function iniciarPagoQi(ventaId, ventaNumero, monto, efectivoPagadoExtra) {
  qiLoading.value = true
  qiError.value = ''
  qiData.value = null
  qiVentaId = ventaId
  qiVentaNumero = ventaNumero
  qiModal.value = true

  try {
    const resp = await api.post('/api/pagos/interoperable/crear-orden', {
      venta_id: ventaId,
      monto: monto
    })
    if (resp && resp.success) {
      qiData.value = {
        qr_data: resp.qr_data,
        qr_image_url: generarQrImageUrl(resp.qr_data, 400),
        monto: monto,
        venta_numero: ventaNumero,
        efectivo_pagado: efectivoPagadoExtra || 0
      }
    } else {
      throw new Error(resp?.detail || 'Error al crear la orden')
    }
  } catch (e) {
    qiError.value = e.response?.data?.detail || e.data?.detail || e.message || 'Error desconocido'
  } finally {
    qiLoading.value = false
  }
}

async function confirmarQi() {
  if (!qiVentaId) return
  qiConfirmando.value = true
  try {
    const qiMonto = qiData.value?.monto || 0
    const efectivoExtra = qiData.value?.efectivo_pagado || 0
    const resp = await api.put(`/api/ventas/${qiVentaId}/confirmar`, {
      medio_pago: 'transferencia',
      efectivo_pagado: efectivoExtra,
      descuento: 0,
      cliente_id: undefined,
      comprador_cuit: undefined
    })
    qiModal.value = false
    toast.success(`Pago por transferencia confirmado. Total: ${fc(resp?.total || qiMonto)}`)
    playSale()
    firstSaleOfDay()

    const venta = await api.get(`/api/ventas/${qiVentaId}`)
    const v = venta?.data || venta
    if (v && v.numero) {
      ticketData.numero = v.numero
      ticketData.fecha = new Date().toLocaleString('es-AR')
      ticketData.items = v.items || []
      ticketData.total = v.total
      ticketData.descuento = v.descuento || 0
      ticketData.medio_pago = 'transferencia'
      ticketData.cliente = v.cliente_nombre || ''
      ticketData.venta_id = qiVentaId
      showTicket.value = true

      stats.ventas_hoy += v.total
      stats.tickets_hoy += 1
      stats.ticket_promedio = Math.round(stats.ventas_hoy / stats.tickets_hoy)
      // Transferencia: el saldo va a la cuenta, no al cajón

      recentTransactions.value.unshift({
        id: qiVentaId,
        ventaNumero: v.numero,
        cliente: v.cliente_nombre || null,
        total: v.total,
        subtotal: v.subtotal,
        descuento: v.descuento || 0,
        medio_pago: 'transferencia',
        items: (v.items || []).map(i => ({
          producto_id: i.producto_id,
          nombre: i.producto_nombre,
          cantidad: i.cantidad,
          precio_unitario: i.precio_unitario
        })),
        itemCount: v.items ? v.items.length : 0,
        hora: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }),
        createdAt: Date.now()
      })
      if (recentTransactions.value.length > 20) recentTransactions.value.pop()
    }
    qiVentaId = null
  } catch (e) {
    toast.error(e.response?.data?.detail || e.data?.detail || e.message || 'Error confirmando el pago')
  } finally {
    qiConfirmando.value = false
  }
}

function cancelQi() {
  qiModal.value = false
  qiData.value = null
  if (qiVentaId) {
    api.put(`/api/ventas/${qiVentaId}/anular`).catch(() => {})
    qiVentaId = null
  }
  qiVentaNumero = ''
  toast.info('Cobro con QR cancelado')
}

// Smart Point (POS MP) functions
async function iniciarPagoMpPos(ventaId, ventaNumero, monto) {
  mpPosLoading.value = true
  mpPosError.value = ''
  mpPosData.value = null
  mpPosVentaId.value = ventaId
  mpPosOrderId.value = null
  mpPosModal.value = true

  try {
    const resp = await api.post('/api/pagos/mercadopago/crear-orden-pos', {
      venta_id: ventaId,
      descripcion: `Venta ${ventaNumero}`
    })
    if (resp && resp.success) {
      mpPosData.value = {
        order_id: resp.order_id,
        status: resp.status,
        monto: monto,
        venta_numero: ventaNumero
      }
      mpPosOrderId.value = resp.order_id
      startMpPosPolling(ventaId, resp.order_id)
    } else {
      throw new Error(resp?.detail || 'Error al enviar orden al POS')
    }
  } catch (e) {
    mpPosError.value = e.response?.data?.detail || e.message || 'Error desconocido'
  } finally {
    mpPosLoading.value = false
  }
}

function startMpPosPolling(ventaId, orderId) {
  if (mpPosPollingInterval.value) {
    clearInterval(mpPosPollingInterval.value)
  }
  mpPosPollingInterval.value = setInterval(async () => {
    try {
      const resp = await api.get(`/api/ventas/${ventaId}`)
      const venta = resp?.data || resp
      if (venta && venta.estado === 'confirmada') {
        clearInterval(mpPosPollingInterval.value)
        mpPosPollingInterval.value = null
        mpPosModal.value = false
        await onMpPosPagoConfirmado(ventaId, orderId)
      }
    } catch {
      // Ignore polling errors
    }
  }, 3000)
}

async function onMpPosPagoConfirmado(ventaId, orderId) {
  try {
    const resp = await api.get(`/api/ventas/${ventaId}`)
    const venta = resp?.data || resp
    if (venta && venta.estado === 'confirmada') {
      toast.success(`Pago confirmado! Venta ${venta.numero} completada.`)
      playSale()
      firstSaleOfDay()

      ticketData.numero = venta.numero
      ticketData.fecha = new Date().toLocaleString('es-AR')
      ticketData.items = venta.items || []
      ticketData.total = venta.total
      ticketData.descuento = venta.descuento || 0
      ticketData.medio_pago = 'mercadopago_pos'
      ticketData.cliente = venta.cliente_nombre || ''
      ticketData.venta_id = ventaId
      showTicket.value = true

      stats.ventas_hoy += venta.total
      stats.tickets_hoy += 1
      stats.ticket_promedio = Math.round(stats.ventas_hoy / stats.tickets_hoy)
      // El pago entra a la cuenta digital, no al cajón

      recentTransactions.value.unshift({
        id: ventaId,
        ventaNumero: venta.numero,
        cliente: venta.cliente_nombre || null,
        total: venta.total,
        subtotal: venta.subtotal,
        descuento: venta.descuento || 0,
        medio_pago: 'mercadopago_pos',
        items: (venta.items || []).map(i => ({
          producto_id: i.producto_id,
          nombre: i.producto_nombre,
          cantidad: i.cantidad,
          precio_unitario: i.precio_unitario
        })),
        itemCount: venta.items ? venta.items.length : 0,
        hora: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }),
        createdAt: Date.now()
      })
      if (recentTransactions.value.length > 20) recentTransactions.value.pop()

      vaciarCarrito()
    } else {
      toast.warning('Pago registrado pero venta no confirmada. Refrescando...')
      fetchRecentTransactions()
    }
  } catch {
    toast.warning('Pago recibido. Refrescando estado de venta...')
    fetchRecentTransactions()
  }
}

function cancelMpPos() {
  if (mpPosPollingInterval.value) {
    clearInterval(mpPosPollingInterval.value)
    mpPosPollingInterval.value = null
  }
  mpPosModal.value = false
  mpPosData.value = null
  mpPosVentaId.value = null
  mpPosOrderId.value = null
  toast.info('Cobro con POS cancelado')
}
</script>

<style scoped>
@keyframes spin-slow {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

.animate-spin-slow {
  animation: spin-slow 3s linear infinite;
}

.lookup-external-searching {
  background: linear-gradient(90deg, #f97316, #fbbf24, #ea580c, #f97316);
  background-size: 200% 200%;
  animation: gradient-shift 2s ease infinite;
}

@keyframes gradient-shift {
  0% {
    background-position: 0% 50%;
  }
  50% {
    background-position: 100% 50%;
  }
  100% {
    background-position: 0% 50%;
  }
}
</style>
