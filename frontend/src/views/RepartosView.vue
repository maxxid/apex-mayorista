<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">Repartos</h1>
      <p class="text-xs text-slate-500 dark:text-slate-400">Armá la hoja de ruta y mirá el consolidado de carga.</p>
    </div>

    <!-- Armado -->
    <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-3">
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Fecha
          <input v-model="fecha" type="date" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" @change="cargarRepartos" />
        </label>
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Zona
          <select v-model="zonaId" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
            <option value="">Sin zona</option>
            <option v-for="z in zonas" :key="z.id" :value="z.id">{{ z.nombre }}</option>
          </select>
        </label>
        <label class="text-xs font-semibold text-slate-500 dark:text-slate-400">
          Repartidor
          <select v-model="repartidorId" class="mt-1 w-full px-2 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100">
            <option value="">Sin asignar</option>
            <option v-for="u in repartidores" :key="u.id" :value="u.id">{{ u.nombre }}</option>
          </select>
        </label>
        <div class="flex items-end gap-2">
          <button type="button" class="flex-1 px-3 py-2 rounded-lg bg-brand-600 text-white text-xs font-bold disabled:opacity-50" :disabled="!zonaId || armando" @click="armarAuto">
            <i class="fa-solid fa-wand-magic-sparkles mr-1"></i> Armar automático
          </button>
          <button type="button" class="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50" :disabled="armando" title="Crear un reparto y elegir los pedidos a mano" @click="crearVacio">
            Vacío
          </button>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <!-- Lista de repartos -->
      <div class="space-y-2">
        <p class="text-xs font-bold uppercase tracking-wider text-slate-400">Repartos del día</p>
        <button
          v-for="r in repartos"
          :key="r.id"
          type="button"
          class="w-full text-left rounded-xl border p-3 transition"
          :class="claseReparto(r)"
          @click="seleccionar(r)"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-semibold text-slate-800 dark:text-slate-100">#{{ r.id }} · {{ r.zona_nombre || 'Sin zona' }}</span>
            <span class="text-[9px] font-bold px-1.5 py-0.5 rounded" :class="claseEstadoReparto(r.estado)">{{ ESTADO[r.estado] || r.estado }}</span>
          </div>
          <p class="text-[11px] text-slate-400 mt-1">{{ r.paradas }} parada(s) · {{ r.repartidor_nombre || 'Sin repartidor' }}</p>
          <p
            v-if="textoEstadoReparto(r.estado)"
            class="text-[11px] font-semibold mt-1 flex items-center gap-1.5"
            :class="r.estado === 'EN_RUTA' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300'"
          >
            <i class="fa-solid" :class="r.estado === 'EN_RUTA' ? 'fa-truck-fast' : 'fa-flag-checkered'"></i>
            {{ textoEstadoReparto(r.estado) }}
          </p>
        </button>
        <p v-if="!repartos.length" class="text-xs text-slate-400 py-6 text-center">No hay repartos para la fecha.</p>
        <template v-if="otrosDias.length">
          <p class="pt-2 text-xs font-bold uppercase tracking-wider text-amber-600 dark:text-amber-400">Sin terminar de otros días</p>
          <button
            v-for="r in otrosDias"
            :key="r.id"
            type="button"
            class="w-full text-left rounded-xl border p-3 transition"
            :class="claseReparto(r, true)"
            @click="seleccionar(r)"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm font-semibold text-slate-800 dark:text-slate-100">#{{ r.id }} · {{ dia(r.fecha) }} · {{ r.zona_nombre || 'Sin zona' }}</span>
              <span class="text-[9px] font-bold px-1.5 py-0.5 rounded" :class="claseEstadoReparto(r.estado)">{{ ESTADO[r.estado] || r.estado }}</span>
            </div>
            <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{{ r.paradas }} parada(s) · {{ r.repartidor_nombre || 'Sin repartidor' }}</p>
            <p
              v-if="textoEstadoReparto(r.estado)"
              class="text-[11px] font-semibold mt-1 flex items-center gap-1.5"
              :class="r.estado === 'EN_RUTA' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300'"
            >
              <i class="fa-solid" :class="r.estado === 'EN_RUTA' ? 'fa-truck-fast' : 'fa-flag-checkered'"></i>
              {{ textoEstadoReparto(r.estado) }}
            </p>
          </button>
        </template>
      </div>

      <!-- Detalle -->
      <div v-if="detalle" class="lg:col-span-2 space-y-3">
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-3 space-y-2">
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Reparto #{{ detalle.id }}</span>
            <span class="text-[10px] font-bold px-2 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-600 dark:text-brand-300">{{ ESTADO[detalle.estado] || detalle.estado }}</span>
            <div class="ml-auto flex flex-wrap gap-1.5">
              <button v-if="siguienteEstado" type="button" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold disabled:opacity-50" :disabled="ocupado || !detalle.pedidos.length" @click="avanzar">
                Pasar a {{ ESTADO[siguienteEstado] }} <i class="fa-solid fa-arrow-right ml-0.5"></i>
              </button>
              <button v-if="detalle.estado === 'EN_PREPARACION'" type="button" class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cambiarEstado('PLANIFICADO')">
                Volver a planificado
              </button>
              <button v-if="detalle.estado === 'CARGADO'" type="button" class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300" @click="cambiarEstado('EN_PREPARACION')">
                Volver a preparación
              </button>
              <button v-if="sinSalir" type="button" class="px-3 py-1.5 rounded-lg border border-rose-200 dark:border-rose-900 text-xs font-semibold text-rose-600 dark:text-rose-400" @click="pideDescartar = true">
                Descartar
              </button>
            </div>
          </div>
          <div v-if="pideDescartar && sinSalir" class="flex flex-wrap items-center gap-2 rounded-lg bg-rose-50 dark:bg-rose-900/20 p-2 text-xs text-rose-700 dark:text-rose-300">
            <span class="flex-1 min-w-[180px]">
              ¿Descartar el reparto #{{ detalle.id }}?
              {{ detalle.pedidos.length ? `Sus ${detalle.pedidos.length} pedido(s) quedan libres para otro reparto.` : 'No tiene pedidos.' }}
            </span>
            <button type="button" class="px-3 py-1.5 rounded-lg bg-rose-600 text-white font-bold disabled:opacity-50" :disabled="ocupado" @click="descartar">Descartar</button>
            <button type="button" class="px-3 py-1.5 rounded-lg border border-rose-200 dark:border-rose-900 font-semibold" @click="pideDescartar = false">Cancelar</button>
          </div>
          <label v-if="sinSalir" class="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
            Sale el
            <input :value="fechaReparto" type="date" class="px-2 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100" @change="cambiarFecha($event.target)" />
            <span v-if="fechaReparto < hoy" class="text-amber-600 dark:text-amber-400">Esa fecha ya pasó: cambiala para que el repartidor lo vea el día que sale.</span>
          </label>
          <label v-if="detalle.estado !== 'CERRADO'" class="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
            Repartidor
            <select :value="detalle.repartidor_id ?? ''" :disabled="asignando || (detalle.estado === 'EN_RUTA' && !!detalle.repartidor_id)" class="px-2 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 disabled:opacity-60" @change="asignarRepartidor($event.target)">
              <option value="">Sin asignar</option>
              <option v-if="detalle.repartidor_id && !repartidores.some(u => u.id === detalle.repartidor_id)" :value="detalle.repartidor_id">{{ detalle.repartidor_nombre }}</option>
              <option v-for="u in repartidores" :key="u.id" :value="u.id">{{ u.nombre }}</option>
            </select>
            <span v-if="!detalle.repartidor_id" class="text-amber-600 dark:text-amber-400">Sin repartidor, nadie lo ve en su Hoja de Ruta.</span>
          </label>
          <p v-if="detalle.estado === 'CARGADO'" class="text-xs font-semibold text-sky-700 dark:text-sky-300">
            <i class="fa-solid fa-flag-checkered mr-1"></i>Listo para salir: cuando salga, pasalo a En ruta.
          </p>
          <div
            v-if="detalle.estado === 'EN_RUTA'"
            class="flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-900/20 px-3 py-2 text-xs text-emerald-800 dark:text-emerald-200"
          >
            <span class="min-w-0 flex-1">
              <i class="fa-solid fa-truck-fast mr-1"></i>En la calle: el repartidor lo ve en su Hoja de Ruta y lo cierra al rendir la caja.
            </span>
            <router-link
              to="/hoja-ruta"
              class="shrink-0 inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-3 py-1.5 font-bold hover:bg-emerald-700"
            >
              <i class="fa-solid fa-route"></i> Abrir Hoja de Ruta
            </router-link>
          </div>
          <div v-if="warnings.length" class="space-y-1">
            <p v-for="(w, i) in warnings" :key="i" class="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/20 rounded-lg p-2">{{ w }}</p>
          </div>
          <div
            v-if="pideSalirSinRepartidor && siguienteEstado === 'EN_RUTA'"
            class="flex flex-wrap items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-900/20 p-2 text-xs text-amber-800 dark:text-amber-200"
          >
            <span class="flex-1 min-w-[180px]">
              Este reparto no tiene repartidor: nadie lo va a ver en su Hoja de Ruta. ¿Sacarlo igual?
            </span>
            <button
              type="button"
              class="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-bold disabled:opacity-50"
              :disabled="ocupado"
              @click="confirmarSalidaSinRepartidor"
            >Sí, pasar a En ruta</button>
            <button
              type="button"
              class="px-3 py-1.5 rounded-lg border border-amber-300 dark:border-amber-800 font-semibold disabled:opacity-50"
              :disabled="ocupado"
              @click="pideSalirSinRepartidor = false"
            >Cancelar</button>
          </div>
        </div>

        <!-- Paradas -->
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-bold text-slate-800 dark:text-slate-100">Paradas</p>
              <p v-if="textoRecorrido" class="text-[11px] text-slate-500 dark:text-slate-400">{{ textoRecorrido }}</p>
            </div>
            <button
              v-if="puedeOrdenar"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="ordenando"
              @click="ordenarRecorrido"
            ><i class="fa-solid fa-route mr-1"></i> Mejorar recorrido</button>
            <button
              v-if="detalle.pedidos.length && ['EN_PREPARACION', 'CARGADO', 'EN_RUTA'].includes(detalle.estado)"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="!!imprimiendo"
              title="Remitos en el orden de las paradas"
              @click="imprimir('remitos')"
            ><i class="fa-solid mr-1" :class="imprimiendo === 'remitos' ? 'fa-circle-notch animate-spin' : 'fa-print'"></i> Remitos</button>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800">
            <div v-for="(p, idx) in detalle.pedidos" :key="p.pedido_id" class="px-3 py-2 flex items-center gap-2">
              <span class="w-6 h-6 rounded-full bg-slate-100 dark:bg-slate-800 text-[11px] font-bold flex items-center justify-center text-slate-600 dark:text-slate-300">{{ idx + 1 }}</span>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-medium text-slate-800 dark:text-slate-100 line-clamp-2 sm:line-clamp-1">{{ p.cliente_nombre }}</p>
                <p v-if="p.origen_recorrido === 'UBICADO'" class="text-[11px] font-medium text-brand-600 dark:text-brand-300">Nuevo en el recorrido: ubicado por cercanía</p>
                <p v-else-if="p.origen_recorrido === 'OPTIMIZADO'" class="text-[11px] font-medium text-brand-600 dark:text-brand-300">Ordenado por cercanía</p>
                <p v-else-if="p.origen_recorrido === 'SIN_DATO'" class="text-[11px] font-medium text-amber-600 dark:text-amber-400">Sin ubicación: acomodalo a mano</p>
                <p class="text-[11px] text-slate-400 flex items-center gap-1.5 min-w-0">
                  <span class="shrink-0">{{ p.numero }}</span>
                  <span
                    class="shrink-0 text-[9px] font-bold px-1 py-0.5 rounded"
                    :class="p.remito_impreso
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                      : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'"
                  >{{ p.remito_impreso ? 'Remito impreso' : 'Remito sin imprimir' }}</span>
                  <span class="truncate">· {{ p.direccion || 'Sin dirección' }}</span>
                </p>
                <p class="sm:hidden text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</p>
              </div>
              <span class="hidden sm:inline text-xs font-mono-data font-bold text-slate-700 dark:text-slate-200">{{ fc(p.total) }}</span>
              <div v-if="detalle.estado !== 'CERRADO'" class="flex gap-1">
                <button type="button" class="w-8 h-8 rounded-lg text-xs text-slate-500 dark:text-slate-400 hover:text-brand-600 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30" aria-label="Subir parada" :disabled="idx === 0" @click="mover(idx, -1)"><i class="fa-solid fa-chevron-up"></i></button>
                <button type="button" class="w-8 h-8 rounded-lg text-xs text-slate-500 dark:text-slate-400 hover:text-brand-600 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30" aria-label="Bajar parada" :disabled="idx === detalle.pedidos.length - 1" @click="mover(idx, 1)"><i class="fa-solid fa-chevron-down"></i></button>
              </div>
              <button v-if="editable" type="button" class="w-8 h-8 text-rose-500 disabled:opacity-40" aria-label="Quitar del reparto" :disabled="ocupado" @click="quitar(p.pedido_id)"><i class="fa-solid fa-xmark text-xs"></i></button>
            </div>
            <p v-if="!detalle.pedidos.length" class="px-3 py-6 text-center text-xs text-slate-400">Sin paradas. Agregá pedidos pendientes abajo.</p>
          </div>
        </div>

        <!-- Pendientes -->
        <div v-if="editable" class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-x-3 gap-y-1">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Pedidos pendientes</span>
            <label v-if="detalle.zona_id" class="ml-auto flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
              <input v-model="otrasZonas" type="checkbox" class="rounded border-slate-300" @change="cargarPendientes" /> Ver otras zonas
            </label>
            <button type="button" class="text-[11px] font-semibold text-brand-600 disabled:opacity-40" :class="detalle.zona_id ? '' : 'ml-auto'" :disabled="!seleccionPendientes.length || ocupado" @click="agregarPendientes">
              Agregar ({{ seleccionPendientes.length }})
            </button>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800 max-h-64 overflow-y-auto">
            <label v-for="p in pendientes" :key="p.id" class="px-3 py-2 flex items-center gap-2">
              <input v-model="seleccionPendientes" type="checkbox" :value="p.id" class="rounded border-slate-300" />
              <span class="min-w-0 flex-1">
                <span class="block text-sm text-slate-800 dark:text-slate-100 truncate">{{ p.cliente_nombre }}</span>
                <span class="flex items-center gap-1.5 text-[11px] text-slate-400 min-w-0">
                  <span class="shrink-0">{{ p.numero }}</span>
                  <span
                    class="shrink-0 text-[9px] font-bold px-1 py-0.5 rounded"
                    :class="p.estado === 'PREPARADO'
                      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                      : p.estado === 'REPROGRAMADO'
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'"
                    :title="ayudaEstadoPendiente(p.estado)"
                  >{{ p.estado }}</span>
                  <span class="truncate">· {{ p.direccion || 'Sin dirección' }}</span>
                </span>
                <span
                  v-if="p.estado === 'PREPARADO' || p.estado === 'REPROGRAMADO'"
                  class="block text-[10px] mt-0.5"
                  :class="p.estado === 'PREPARADO' ? 'text-emerald-700 dark:text-emerald-300' : 'text-amber-700 dark:text-amber-300'"
                >{{ p.estado === 'PREPARADO' ? 'Remito impreso · va aunque no sea su día de visita' : 'Quedó para otro reparto · cargalo si corresponde a esta zona' }}</span>
                <span v-if="p.motivo && detalle.zona_id" class="block text-[11px] text-amber-600 dark:text-amber-400">{{ p.motivo }}</span>
              </span>
              <span class="text-xs font-mono-data text-slate-600 dark:text-slate-300">{{ fc(p.total) }}</span>
            </label>
            <p v-if="!pendientes.length" class="px-3 py-5 text-center text-xs text-slate-400">No quedan pedidos para agregar.</p>
          </div>
        </div>

        <!-- Consolidado -->
        <div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div class="px-3 py-2 border-b border-slate-100 dark:border-slate-800 flex items-center gap-2">
            <span class="text-sm font-bold text-slate-800 dark:text-slate-100">Consolidado de carga</span>
            <select v-model="agrupamiento" class="ml-auto px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200" @change="cargarConsolidado">
              <option value="producto">Por producto</option>
              <option value="rubro">Por rubro</option>
              <option value="producto_lote">Por producto y lote</option>
            </select>
            <button
              v-if="detalle.pedidos.length"
              type="button"
              class="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300 disabled:opacity-50"
              :disabled="!!imprimiendo"
              @click="imprimir('carga')"
            ><i class="fa-solid mr-1" :class="imprimiendo === 'carga' ? 'fa-circle-notch animate-spin' : 'fa-print'"></i> Imprimir</button>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-slate-500 dark:text-slate-400 text-left border-b border-slate-100 dark:border-slate-800">
                  <th class="px-3 py-1.5">{{ agrupamiento === 'rubro' ? 'Rubro' : 'Producto' }}</th>
                  <th class="px-2 py-1.5 text-right">Unidades</th>
                  <th class="px-2 py-1.5 text-right">Bultos</th>
                  <th class="px-2 py-1.5 text-right">Stock</th>
                  <th class="px-3 py-1.5 text-right">Falta</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(f, i) in consolidado" :key="i" class="border-b border-slate-50 dark:border-slate-800/50">
                  <td class="px-3 py-1.5 text-slate-700 dark:text-slate-200">
                    <template v-if="agrupamiento === 'rubro'">{{ f.rubro }} <span class="text-slate-400">({{ f.productos?.length }} prod.)</span></template>
                    <template v-else>{{ f.producto_nombre }} <span v-if="f.lote_codigo" class="text-slate-400">· lote {{ f.lote_codigo }}</span></template>
                  </td>
                  <td class="px-2 py-1.5 text-right font-mono-data">{{ f.cantidad_unidades }}</td>
                  <td class="px-2 py-1.5 text-right font-mono-data">
                    <template v-if="agrupamiento !== 'rubro'">{{ f.cantidad_bultos }} b + {{ f.unidades_sueltas }} u</template>
                    <span v-else class="text-slate-400">—</span>
                  </td>
                  <td class="px-2 py-1.5 text-right font-mono-data text-slate-500 dark:text-slate-400">
                    {{ f.stock_actual ?? '—' }}
                    <span v-if="f.en_otros_repartos > 0" class="block text-[10px] text-amber-600 dark:text-amber-400 whitespace-nowrap">{{ f.en_otros_repartos }} en otro reparto</span>
                  </td>
                  <td class="px-3 py-1.5 text-right font-mono-data" :class="f.faltante > 0 ? 'text-red-500 font-bold' : 'text-slate-400'">{{ f.faltante ?? 0 }}</td>
                </tr>
                <tr v-if="!consolidado.length"><td colspan="5" class="px-3 py-6 text-center text-slate-400">Sin datos.</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import { formatCurrency as fc } from '@/composables/useUtils'

const route = useRoute()
const toast = useToastStore()

// Día argentino: después de las 21 el de UTC ya es mañana.
const hoy = new Date().toLocaleDateString('sv', { timeZone: 'America/Argentina/Buenos_Aires' })
const fecha = ref(hoy)
const zonas = ref([])
const repartidores = ref([])
const zonaId = ref('')
const repartidorId = ref('')
const repartos = ref([])
const detalle = ref(null)
const pendientes = ref([])
const seleccionPendientes = ref([])
const consolidado = ref([])
const agrupamiento = ref('producto')
const warnings = ref([])
const armando = ref(false)
const asignando = ref(false)
const ordenando = ref(false)
const otrosDias = ref([])
const otrasZonas = ref(false)
const ocupado = ref(false)
const imprimiendo = ref('')
const pideDescartar = ref(false)
const pideSalirSinRepartidor = ref(false)

const ESTADO = {
  PLANIFICADO: 'Planificado', EN_PREPARACION: 'En preparación', CARGADO: 'Cargado', EN_RUTA: 'En ruta', CERRADO: 'Cerrado',
}
const editable = computed(() => ['PLANIFICADO', 'EN_PREPARACION'].includes(detalle.value?.estado))
const sinSalir = computed(() => editable.value || detalle.value?.estado === 'CARGADO')
const fechaReparto = computed(() => String(detalle.value?.fecha || '').slice(0, 10))
function dia(f) { return String(f || '').slice(0, 10).split('-').reverse().slice(0, 2).join('/') }
function claseReparto(r, otroDia = false) {
  const base = 'w-full text-left rounded-xl border p-3 transition'
  const elegido = detalle.value?.id === r.id
  if (r.estado === 'EN_RUTA') {
    return `${base} border-emerald-300 dark:border-emerald-800 bg-emerald-50/60 dark:bg-emerald-900/10 ${elegido ? 'ring-1 ring-brand-400' : ''}`
  }
  if (r.estado === 'CARGADO') {
    return `${base} border-sky-300 dark:border-sky-800 bg-sky-50/50 dark:bg-sky-900/10 ${elegido ? 'ring-1 ring-brand-400' : ''}`
  }
  if (elegido) return `${base} border-brand-400 bg-white dark:bg-slate-900`
  if (otroDia) return `${base} border-amber-200 dark:border-amber-900/60 bg-white dark:bg-slate-900`
  return `${base} border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900`
}
function claseEstadoReparto(estado) {
  if (estado === 'EN_RUTA') return 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
  if (estado === 'CARGADO') return 'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-200'
  if (estado === 'EN_PREPARACION') return 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
  return 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
}
function textoEstadoReparto(estado) {
  if (estado === 'EN_RUTA') return 'En la calle · se cierra al rendir la caja'
  if (estado === 'CARGADO') return 'Listo para salir · pasalo a En ruta'
  return ''
}
function ayudaEstadoPendiente(estado) {
  if (estado === 'PREPARADO') return 'Remito impreso: se puede cargar aunque el cliente tenga otro día de visita'
  if (estado === 'REPROGRAMADO') return 'Quedó pendiente de otro reparto'
  return 'Confirmado: sigue la regla de zona y día de visita'
}

const SIGUIENTE = { PLANIFICADO: 'EN_PREPARACION', EN_PREPARACION: 'CARGADO', CARGADO: 'EN_RUTA' }
const siguienteEstado = computed(() => detalle.value ? SIGUIENTE[detalle.value.estado] : null)

function _lista(resp) { return Array.isArray(resp) ? resp : (resp?.data || []) }
function _obj(resp) { return resp?.data && !Array.isArray(resp.data) ? resp.data : resp }

async function cargarCatalogos() {
  try {
    const [zs, us] = await Promise.all([
      api.get('/api/zonas', { solo_activas: true }).catch(() => []),
      api.get('/api/repartos/repartidores').catch(() => []),
    ])
    zonas.value = _lista(zs)
    repartidores.value = _lista(us)
  } catch { /* catálogos opcionales */ }
}

async function cargarRepartos() {
  try {
    const [delDia, abiertos] = await Promise.all([
      api.get('/api/repartos', { fecha: fecha.value }),
      api.get('/api/repartos', { sin_terminar: true }),
    ])
    repartos.value = _lista(delDia)
    const ids = new Set(repartos.value.map(r => r.id))
    otrosDias.value = _lista(abiertos).filter(r => !ids.has(r.id))
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar los repartos')
  }
}

async function crearVacio() {
  if (armando.value) return
  armando.value = true
  try {
    const resp = await api.post('/api/repartos', {
      fecha: fecha.value,
      zona_id: zonaId.value ? Number(zonaId.value) : null,
      repartidor_id: repartidorId.value ? Number(repartidorId.value) : null,
    })
    const r = _obj(resp)
    await cargarRepartos()
    await seleccionar(r)
  } catch (e) {
    toast.error(e?.message || 'No se pudo crear el reparto')
  } finally {
    armando.value = false
  }
}

async function armarAuto() {
  if (!zonaId.value || armando.value) return
  armando.value = true
  try {
    const resp = await api.post('/api/repartos', {
      fecha: fecha.value,
      zona_id: Number(zonaId.value),
      repartidor_id: repartidorId.value ? Number(repartidorId.value) : null,
      armar_por_zona: true,
    })
    const r = _obj(resp)
    await cargarRepartos()
    await seleccionar(r)
    toast.success(`${r.paradas} pedido(s) en la hoja de ruta`)
  } catch (e) {
    toast.error(e?.message || 'No se pudo armar el reparto')
  } finally {
    armando.value = false
  }
}

async function seleccionar(r) {
  warnings.value = []
  pideDescartar.value = false
  pideSalirSinRepartidor.value = false
  try {
    const resp = await api.get(`/api/repartos/${r.id}`)
    detalle.value = _obj(resp)
    seleccionPendientes.value = []
    await Promise.all([cargarConsolidado(), cargarPendientes()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo abrir el reparto')
  }
}

async function cargarConsolidado() {
  if (!detalle.value) return
  try {
    const resp = await api.get(`/api/repartos/${detalle.value.id}/consolidado`, { agrupar_por: agrupamiento.value })
    consolidado.value = _lista(resp)
  } catch (e) {
    toast.error(e?.message || 'No se pudo calcular el consolidado')
  }
}

async function cargarPendientes() {
  if (!editable.value) { pendientes.value = []; return }
  const params = { fecha: fechaReparto.value, todos: true, otras_zonas: otrasZonas.value }
  if (detalle.value.zona_id) params.zona_id = detalle.value.zona_id
  try {
    pendientes.value = _lista(await api.get('/api/repartos/pendientes', params))
  } catch (e) {
    pendientes.value = []
    toast.error(e?.message || 'No se pudieron cargar los pedidos pendientes')
  }
}

async function agregarPendientes() {
  if (!seleccionPendientes.value.length || ocupado.value) return
  ocupado.value = true
  try {
    const resp = await api.post(`/api/repartos/${detalle.value.id}/pedidos`, { pedido_ids: seleccionPendientes.value })
    detalle.value = _obj(resp)
    seleccionPendientes.value = []
    await Promise.all([cargarConsolidado(), cargarPendientes()])
    await cargarRepartos()
  } catch (e) {
    toast.error(e?.message || 'No se pudieron agregar los pedidos')
    cargarPendientes()
  } finally {
    ocupado.value = false
  }
}

async function quitar(pedidoId) {
  if (ocupado.value) return
  ocupado.value = true
  try {
    const resp = await api.delete(`/api/repartos/${detalle.value.id}/pedidos/${pedidoId}`)
    detalle.value = _obj(resp)
    await Promise.all([cargarConsolidado(), cargarPendientes(), cargarRepartos()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo quitar')
  } finally {
    ocupado.value = false
  }
}

// Las flechas responden al toque y se guarda el último orden: con varios toques
// seguidos no se pierde ninguno.
let guardandoOrden = false
let ordenPendiente = null

function mover(idx, delta) {
  const paradas = [...detalle.value.pedidos]
  const j = idx + delta
  if (j < 0 || j >= paradas.length) return
  ;[paradas[idx], paradas[j]] = [paradas[j], paradas[idx]]
  const orden = {}
  paradas.forEach((p, i) => { orden[p.pedido_id] = i + 1 })
  detalle.value = { ...detalle.value, pedidos: paradas }
  ordenPendiente = { id: detalle.value.id, orden }
  guardarOrden()
}

async function guardarOrden() {
  if (guardandoOrden) return
  guardandoOrden = true
  try {
    while (ordenPendiente) {
      const { id, orden } = ordenPendiente
      ordenPendiente = null
      try {
        const nuevo = _obj(await api.put(`/api/repartos/${id}/orden`, { orden }))
        if (!ordenPendiente && detalle.value?.id === id) detalle.value = nuevo
      } catch (e) {
        ordenPendiente = null
        toast.error(e?.message || 'No se pudo reordenar')
        if (detalle.value?.id === id) await seleccionar({ id })
      }
    }
  } finally {
    guardandoOrden = false
  }
}

const puedeOrdenar = computed(() =>
  detalle.value?.pedidos.length > 1
  && ['PLANIFICADO', 'EN_PREPARACION'].includes(detalle.value.estado))
const textoRecorrido = computed(() => {
  const n = detalle.value?.recorridos_aprendidos
  if (n == null || !detalle.value.pedidos.length) return ''
  if (!n) return 'Primera vez en esta zona: las paradas se ordenan por cercanía y se aprende del orden en que entregue el repartidor.'
  return `Recorrido aprendido ${n === 1 ? 'del último reparto' : `de los últimos ${n} repartos`} de la zona.`
})

async function ordenarRecorrido() {
  ordenando.value = true
  try {
    const resp = await api.postFull(`/api/repartos/${detalle.value.id}/mejorar-recorrido`, {})
    detalle.value = resp.data
    toast.success(resp.message || 'Recorrido mejorado')
  } catch (e) {
    toast.error(e?.message || 'No se pudo mejorar el recorrido')
  } finally {
    ordenando.value = false
  }
}

async function cambiarEstado(estado) {
  if (ocupado.value) return
  ocupado.value = true
  pideSalirSinRepartidor.value = false
  try {
    const resp = await api.post(`/api/repartos/${detalle.value.id}/estado`, { estado })
    const data = _obj(resp)
    detalle.value = data.reparto
    warnings.value = data.warnings || []
    await Promise.all([cargarRepartos(), cargarConsolidado(), cargarPendientes()])
  } catch (e) {
    toast.error(e?.message || 'No se pudo cambiar el estado')
  } finally {
    ocupado.value = false
  }
}

async function cambiarFecha(input) {
  if (!input.value) { input.value = fechaReparto.value; return }
  try {
    detalle.value = _obj(await api.put(`/api/repartos/${detalle.value.id}/fecha`, { fecha: input.value }))
    toast.success('Fecha actualizada')
    await Promise.all([cargarRepartos(), cargarPendientes()])
  } catch (e) {
    input.value = fechaReparto.value
    toast.error(e?.message || 'No se pudo cambiar la fecha')
  }
}

async function descartar() {
  if (ocupado.value) return
  ocupado.value = true
  const id = detalle.value.id
  try {
    await api.delete(`/api/repartos/${id}`)
    detalle.value = null
    pideDescartar.value = false
    toast.success(`Reparto #${id} descartado`)
    await cargarRepartos()
  } catch (e) {
    toast.error(e?.message || 'No se pudo descartar el reparto')
  } finally {
    ocupado.value = false
  }
}

// ── Papeles ─────────────────────────────────────────────────────────────
async function imprimir(que) {
  if (imprimiendo.value) return
  imprimiendo.value = que
  const r = detalle.value
  try {
    const blob = que === 'carga'
      ? await api.request('POST', `/api/comprobantes/reparto/${r.id}/consolidado/pdf`, {}, null, { responseType: 'blob' })
      : await api.request('POST', '/api/pedidos/pipeline/pdf',
        { pedido_ids: r.pedidos.map(p => p.pedido_id), reimprimir: true }, null, { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${que === 'carga' ? 'carga' : 'remitos'}_reparto_${r.id}.pdf`
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    if (que === 'remitos') {
      // El PDF ya marca los remitos como impresos: refrescamos las paradas.
      try {
        const actualizado = _obj(await api.get(`/api/repartos/${r.id}`))
        if (detalle.value?.id === r.id) detalle.value = actualizado
      } catch { /* el PDF ya se descargó */ }
    }
  } catch (e) {
    let mensaje = e?.message
    try { mensaje = JSON.parse(e.data.detail).detail || mensaje } catch { /* no era JSON */ }
    toast.error(mensaje || 'No se pudo generar el PDF')
  } finally {
    imprimiendo.value = ''
  }
}

function avanzar() {
  if (!siguienteEstado.value) return
  if (siguienteEstado.value === 'EN_RUTA' && !detalle.value.repartidor_id) {
    pideSalirSinRepartidor.value = true
    return
  }
  cambiarEstado(siguienteEstado.value)
}

function confirmarSalidaSinRepartidor() {
  pideSalirSinRepartidor.value = false
  if (siguienteEstado.value === 'EN_RUTA' && !ocupado.value) cambiarEstado('EN_RUTA')
}

async function asignarRepartidor(select) {
  asignando.value = true
  try {
    const resp = await api.put(`/api/repartos/${detalle.value.id}/repartidor`, {
      repartidor_id: select.value ? Number(select.value) : null,
    })
    detalle.value = _obj(resp)
    pideSalirSinRepartidor.value = false
    toast.success('Repartidor actualizado')
    await cargarRepartos()
  } catch (e) {
    select.value = detalle.value.repartidor_id ?? ''
    toast.error(e?.message || 'No se pudo asignar el repartidor')
  } finally {
    asignando.value = false
  }
}

onMounted(async () => {
  await cargarCatalogos()
  await cargarRepartos()
  const repartoId = Number(route.query.reparto)
  if (repartoId) {
    const r = [...repartos.value, ...otrosDias.value].find(x => x.id === repartoId)
    if (r) await seleccionar(r)
  }
})
</script>
