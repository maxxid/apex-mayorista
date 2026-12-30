<template>
  <div class="space-y-6">
    <div class="flex items-center justify-between">
      <div>
        <p class="text-sm text-slate-500 dark:text-slate-400">Gestión de clientes</p>
      </div>
      <div class="flex items-center gap-2">
        <BaseButton
          variant="secondary"
          size="sm"
          :loading="syncing"
          :disabled="syncing"
          @click="syncClients"
        >
          <i :class="syncing ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-sync'"></i>
          {{ syncing ? 'Sincronizando...' : 'Sincronizar' }}
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="$router.push('/mapa')">
          <i class="fa-solid fa-map"></i>
          Mapa
        </BaseButton>
        <BaseButton variant="primary" size="sm" @click="openCreateModal">
          <i class="fa-solid fa-plus text-sm"></i>
          Nuevo cliente
        </BaseButton>
      </div>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
      <div class="flex gap-2 lg:col-span-2">
        <BaseInput
          v-model="filtros.search"
          type="text"
          placeholder="Buscar por nombre o documento"
          class="flex-1"
          @keyup.enter="loadClients"
        />
        <BaseButton variant="secondary" size="sm" @click="loadClients">
          <i class="fa-solid fa-magnifying-glass"></i>
        </BaseButton>
      </div>
      <BaseSelect
        v-model="filtros.zona_id"
        :options="filtroZonaOptions"
        option-value="value"
        option-label="label"
      />
      <div class="grid grid-cols-2 gap-2">
        <BaseSelect
          v-model="filtros.dia_visita"
          :options="filtroDiaOptions"
          option-value="value"
          option-label="label"
        />
        <BaseSelect
          v-if="mostrarSelectorLista"
          v-model="filtros.lista_precio_id"
          :options="filtroListaOptions"
          option-value="value"
          option-label="label"
        />
      </div>
    </div>

    <BaseCard padding="none">
      <BaseTable
        :columns="[
          { key: 'codigo', label: 'Código' },
          { key: 'name', label: 'Nombre' },
          { key: 'docType', label: 'Doc. Tipo' },
          { key: 'docNumber', label: 'Doc. Número' },
          { key: 'phone', label: 'Teléfono' },
          { key: 'zona', label: 'Zona' },
          { key: 'geo', label: 'Geo', align: 'center' },
          { key: 'creditLimit', label: 'Límite crédito', align: 'right' },
          { key: 'balance', label: 'Saldo', align: 'right' },
          { key: 'actions', label: 'Acciones', align: 'right' },
        ]"
        :rows="clients"
        empty-title="Sin clientes"
        empty-text="No hay clientes registrados."
        empty-icon="fa-users-slash"
      >
        <template #codigo="{ row }">
          <span class="font-mono-data font-bold text-brand-600 dark:text-brand-400">{{ row.codigoCliente || '—' }}</span>
        </template>
        <template #name="{ row }">
          <span class="font-medium text-slate-900 dark:text-white">{{ row.name }}</span>
          <span class="block text-[11px]" :class="row.direccion ? 'text-slate-400' : 'text-amber-600 dark:text-amber-400'">{{ row.direccion || 'Sin dirección' }}</span>
        </template>
        <template #docType="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.docType }}</span>
        </template>
        <template #docNumber="{ row }">
          <span class="font-mono-data text-slate-700 dark:text-slate-300">{{ row.docNumber }}</span>
        </template>
        <template #phone="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.phone }}</span>
        </template>
        <template #zona="{ row }">
          <span class="text-xs text-slate-600 dark:text-slate-300">{{ row.zonaNombre || '—' }}</span>
        </template>
        <template #geo="{ row }">
          <i
            v-if="row.tieneGeo"
            class="fa-solid fa-location-dot text-emerald-500"
            :title="`${row.lat}, ${row.lng} (${row.geoPrecision || 'pin'})`"
          ></i>
          <i v-else class="fa-regular fa-circle text-slate-300" title="Sin coordenadas"></i>
        </template>
        <template #creditLimit="{ row }">
          <span class="font-mono-data text-slate-700 dark:text-slate-300">{{ formatCurrency(row.creditLimit) }}</span>
        </template>
        <template #balance="{ row }">
          <span
            class="font-mono-data font-semibold"
            :class="row.balance > row.creditLimit * 0.8 ? 'text-red-600 dark:text-red-400' : 'text-slate-700 dark:text-slate-300'"
          >
            {{ formatCurrency(row.balance) }}
          </span>
        </template>
        <template #actions="{ row }">
          <div class="flex items-center justify-end gap-2">
            <BaseButton
              v-if="row.phone"
              variant="ghost"
              size="sm"
              icon-only
              title="Agregar a contactos"
              aria-label="Agregar a contactos"
              @click="agregarContacto(row)"
            >
              <i class="fa-solid fa-address-card"></i>
            </BaseButton>
            <a
              v-if="row.phone"
              :href="waUrl(row)"
              target="_blank"
              rel="noopener"
              class="inline-flex items-center justify-center w-8 h-8 rounded-full bg-emerald-500 hover:bg-emerald-600 text-white transition-colors"
              title="WhatsApp"
            >
              <i class="fa-brands fa-whatsapp text-base"></i>
            </a>
            <BaseButton
              variant="ghost"
              size="sm"
              icon-only
              title="Editar"
              aria-label="Editar"
              @click="openEditModal(row)"
            >
              <i class="fa-solid fa-pen-to-square"></i>
            </BaseButton>
            <BaseButton
              variant="ghost"
              size="sm"
              icon-only
              title="Ver tickets"
              aria-label="Ver tickets"
              @click="openTicketsModal(row)"
            >
              <i class="fa-solid fa-ticket"></i>
            </BaseButton>
            <BaseButton
              v-if="row.balance > 0"
              variant="warning"
              size="sm"
              icon-only
              title="Cobrar deuda"
              aria-label="Cobrar deuda"
              @click="openCobroModal(row)"
            >
              <i class="fa-solid fa-hand-holding-dollar"></i>
            </BaseButton>
          </div>
        </template>
      </BaseTable>

      <div class="px-5 py-3 border-t border-slate-100 dark:border-slate-800 text-xs text-slate-500 dark:text-slate-400">
        {{ totalClientes > clients.length ? `Mostrando ${clients.length} de ${totalClientes} clientes. Usá el buscador para encontrar el resto.` : `${clients.length} cliente(s)` }}
      </div>
    </BaseCard>

    <BaseModal
      v-model="showModal"
      :title="editingClient ? 'Editar cliente' : 'Nuevo cliente'"
      size="lg"
    >
      <form class="space-y-4" @submit.prevent="saveClient">
        <BaseInput
          v-model="form.name"
          label="Nombre"
          type="text"
          placeholder="Nombre o razón social"
          required
        />
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <BaseSelect
            v-model="form.docType"
            label="Tipo documento"
            :options="[
              { value: '', label: 'Seleccionar' },
              { value: 'DNI', label: 'DNI' },
              { value: 'CUIT', label: 'CUIT' },
              { value: 'CUIL', label: 'CUIL' },
              { value: 'Pasaporte', label: 'Pasaporte' },
            ]"
            option-value="value"
            option-label="label"
          />
          <BaseInput
            v-model="form.docNumber"
            label="Número documento"
            type="text"
            placeholder="Número (opcional)"
            input-class="font-mono-data"
          />
        </div>
        <BaseInput
          v-model="form.direccion"
          label="Dirección"
          type="text"
          placeholder="Calle y número, barrio"
          hint="Es la que ve el repartidor en su Hoja de Ruta."
        />
        <div>
          <label class="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Teléfono</label>
          <div class="flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 overflow-hidden focus-within:border-brand-500">
            <span class="px-2.5 py-2 text-sm font-mono-data text-slate-400 bg-slate-50 dark:bg-slate-700/40 border-r border-slate-200 dark:border-slate-700">+549</span>
            <input
              v-model="form.phone"
              type="tel"
              placeholder="11 2345-6789"
              class="flex-1 px-2.5 py-2 text-sm bg-transparent text-slate-800 dark:text-slate-100 outline-none font-mono-data"
            />
          </div>
          <p class="text-[10px] text-slate-400 mt-1">Ingresá solo código de área y número (sin 0 ni 15).</p>
        </div>
        <BaseInput
          v-model.number="form.creditLimit"
          label="Límite de crédito"
          type="number"
          step="0.01"
          min="0"
          placeholder="0.00"
          required
          input-class="font-mono-data text-right"
        />

        <div class="border-t border-slate-100 dark:border-slate-800 pt-3 space-y-3">
          <p class="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">Distribución</p>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="flex items-end gap-1">
              <BaseSelect
                v-model="form.zona_id"
                label="Zona"
                :options="zonaFormOptions"
                option-value="value"
                option-label="label"
                class="flex-1"
                @update:model-value="cambioZona"
              />
              <BaseButton type="button" variant="secondary" size="sm" icon-only title="Agregar zona" @click="abrirZonaQuick">
                <i class="fa-solid fa-plus"></i>
              </BaseButton>
            </div>
            <div class="flex items-end gap-1">
              <BaseSelect
                v-model="form.subzona_id"
                label="Subzona (opcional)"
                :options="subzonaFormOptions"
                option-value="value"
                option-label="label"
                class="flex-1"
              />
              <BaseButton type="button" variant="secondary" size="sm" icon-only title="Agregar subzona" :disabled="!form.zona_id" @click="abrirSubzonaQuick">
                <i class="fa-solid fa-plus"></i>
              </BaseButton>
            </div>
            <BaseSelect
              v-if="mostrarSelectorLista"
              v-model="form.lista_precio_id"
              label="Lista de precio"
              :options="listaFormOptions"
              option-value="value"
              option-label="label"
            />
            <div v-else class="flex items-end text-xs text-slate-500 dark:text-slate-400 pb-2">
              Lista: <strong class="ml-1 text-slate-700 dark:text-slate-200">{{ listaDefaultNombre }}</strong>
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <BaseSelect
              v-model="form.dia_visita"
              label="Día de visita"
              :options="diaFormOptions"
              option-value="value"
              option-label="label"
            />
            <BaseSelect
              v-model="form.frecuencia"
              label="Frecuencia"
              :options="frecuenciaOptions"
              option-value="value"
              option-label="label"
            />
            <BaseSelect
              v-model="form.categoria_comercio"
              label="Categoría de comercio"
              :options="categoriaOptions"
              option-value="value"
              option-label="label"
            />
            <BaseInput
              v-model.number="form.orden"
              label="Orden en la zona"
              type="number"
              min="1"
              placeholder="Sugerido"
              input-class="font-mono-data text-right"
            />
          </div>
        </div>

        <div class="border-t border-slate-100 dark:border-slate-800 pt-3 space-y-2">
          <div class="flex items-center justify-between gap-2">
            <p class="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">Ubicación</p>
            <button
              type="button"
              class="text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-brand-600 text-white hover:bg-brand-700 transition disabled:opacity-50"
              :disabled="ubicando"
              @click="usarUbicacion"
            >
              <i :class="ubicando ? 'fa-solid fa-circle-notch animate-spin mr-1' : 'fa-solid fa-location-crosshairs mr-1'"></i>
              {{ ubicando ? 'Ubicando…' : 'Usar mi ubicación actual' }}
            </button>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <BaseInput
              v-model.number="form.lat"
              label="Latitud"
              type="number"
              step="any"
              placeholder="-24.185"
              input-class="font-mono-data text-right"
              @input="marcarPin"
            />
            <BaseInput
              v-model.number="form.lng"
              label="Longitud"
              type="number"
              step="any"
              placeholder="-65.299"
              input-class="font-mono-data text-right"
              @input="marcarPin"
            />
          </div>
          <p v-if="form.geo_precision" class="text-[10px] text-slate-400">
            Precisión guardada: <strong>{{ form.geo_precision }}</strong>
          </p>
          <p v-else class="text-[10px] text-slate-400">Las coordenadas son opcionales.</p>
        </div>

        <div class="flex justify-end gap-3 pt-2">
          <BaseButton type="button" variant="secondary" @click="showModal = false">
            Cancelar
          </BaseButton>
          <BaseButton
            type="submit"
            variant="primary"
            :loading="saving"
            :disabled="saving"
          >
            <i :class="saving ? 'fa-solid fa-circle-notch animate-spin' : editingClient ? 'fa-solid fa-check' : 'fa-solid fa-plus'"></i>
            {{ saving ? 'Guardando...' : editingClient ? 'Guardar cambios' : 'Crear cliente' }}
          </BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Alta rápida de zona -->
    <Teleport to="body">
      <div v-if="showZonaQuick" class="fixed inset-0 z-[120] bg-black/50 flex items-center justify-center p-3">
        <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Nueva zona</h2>
          <BaseInput v-model="nuevaZona.nombre" label="Nombre" placeholder="Ej: Centro" required />
          <BaseInput v-model="nuevaZona.codigo" label="Prefijo para clientes" placeholder="A" maxlength="3" required />
          <p class="text-[10px] text-slate-400">El prefijo se usa para armar el código del cliente (ej. A001).</p>
          <div class="flex gap-2 pt-1">
            <BaseButton type="button" variant="secondary" class="flex-1" @click="showZonaQuick = false">Cancelar</BaseButton>
            <BaseButton type="button" variant="primary" class="flex-1" :loading="guardandoZona" :disabled="guardandoZona || !nuevaZona.nombre.trim() || !nuevaZona.codigo.trim()" @click="crearZonaRapida">
              <i class="fa-solid fa-plus"></i> Crear zona
            </BaseButton>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- Alta rápida de subzona -->
    <Teleport to="body">
      <div v-if="showSubzonaQuick" class="fixed inset-0 z-[120] bg-black/50 flex items-center justify-center p-3">
        <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-2xl p-4 space-y-3">
          <h2 class="font-bold text-sm text-slate-800 dark:text-slate-100">Nueva subzona</h2>
          <p class="text-[11px] text-slate-500">Zona: <strong>{{ zonaSeleccionadaNombre }}</strong></p>
          <BaseInput v-model="nuevaSubzona.nombre" label="Nombre" placeholder="Ej: Norte" required />
          <BaseInput v-model="nuevaSubzona.codigo" label="Prefijo (opcional)" placeholder="a" maxlength="3" />
          <div class="flex gap-2 pt-1">
            <BaseButton type="button" variant="secondary" class="flex-1" @click="showSubzonaQuick = false">Cancelar</BaseButton>
            <BaseButton type="button" variant="primary" class="flex-1" :loading="guardandoZona" :disabled="guardandoZona || !nuevaSubzona.nombre.trim()" @click="crearSubzonaRapida">
              <i class="fa-solid fa-plus"></i> Crear subzona
            </BaseButton>
          </div>
        </div>
      </div>
    </Teleport>

    <BaseModal
      v-model="showTicketsModal"
      title="Historial de tickets"
      size="2xl"
      padding="none"
    >
      <div v-if="selectedClient" class="px-6 py-4 bg-slate-50 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800">
        <div class="flex items-center justify-between">
          <div>
            <span class="text-[10px] uppercase tracking-wider text-slate-500 dark:text-slate-400 font-semibold">Cliente</span>
            <p class="text-sm font-medium text-slate-900 dark:text-white">{{ selectedClient.name }}</p>
          </div>
          <div class="text-right">
            <span class="text-[10px] uppercase tracking-wider text-slate-500 dark:text-slate-400 font-semibold">Deuda total</span>
            <p
              class="text-sm font-mono-data font-semibold"
              :class="selectedClient.balance > 0 ? 'text-red-600 dark:text-red-400' : 'text-slate-700 dark:text-slate-300'"
            >
              {{ formatCurrency(selectedClient.balance) }}
            </p>
          </div>
        </div>
      </div>

      <div class="overflow-y-auto max-h-[50vh]">
        <div v-if="loadingTickets" class="flex items-center justify-center py-16">
          <i class="fa-solid fa-circle-notch animate-spin text-3xl text-brand-600"></i>
        </div>

        <EmptyState
          v-else-if="tickets.length === 0"
          icon="fa-ticket"
          title="Sin tickets registrados"
          text="No se encontraron tickets para este cliente."
        />

        <div v-else class="divide-y divide-slate-100 dark:divide-slate-800">
          <div v-for="ticket in tickets" :key="ticket.id">
            <div
              class="flex items-center px-6 py-3.5 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors cursor-pointer"
              @click="toggleTicket(ticket.id)"
            >
              <i
                class="fa-solid text-xs w-4 text-slate-400 transition-transform"
                :class="expandedTickets.has(ticket.id) ? 'fa-chevron-down' : 'fa-chevron-right'"
              ></i>
              <span class="font-mono-data text-slate-700 dark:text-slate-300 w-28">#{{ String(ticket.numero || ticket.id).padStart(6, '0') }}</span>
              <span class="text-sm text-slate-600 dark:text-slate-400 w-44">{{ ticket.fecha }}</span>
              <BaseBadge
                :variant="ticket.medio_pago === 'efectivo' ? 'success' : ticket.medio_pago === 'tarjeta' ? 'info' : ticket.medio_pago === 'transferencia' ? 'brand' : ticket.medio_pago === 'cuenta_corriente' || ticket.medio_pago === 'cta_cte' ? 'warning' : 'default'"
                size="sm"
              >
                {{ medioPagoLabel(ticket.medio_pago) }}
              </BaseBadge>
              <span class="ml-auto font-mono-data font-medium text-slate-900 dark:text-white">{{ formatCurrency(ticket.total) }}</span>
            </div>

            <div v-if="expandedTickets.has(ticket.id)" class="bg-slate-50/60 dark:bg-slate-800/30 px-6 py-3 border-t border-slate-100 dark:border-slate-800">
              <BaseTable
                :columns="[
                  { key: 'producto_nombre', label: 'Producto' },
                  { key: 'cantidad', label: 'Cantidad', align: 'center' },
                  { key: 'precio_unitario', label: 'Precio Unit.', align: 'right' },
                  { key: 'subtotal', label: 'Subtotal', align: 'right' },
                ]"
                :rows="ticket.items"
                compact
              >
                <template #cantidad="{ row }">
                  <span class="text-slate-600 dark:text-slate-400 text-center font-mono-data block">{{ row.cantidad }}</span>
                </template>
                <template #precio_unitario="{ row }">
                  <span class="text-slate-600 dark:text-slate-400 text-right font-mono-data block">{{ formatCurrency(row.precio_unitario) }}</span>
                </template>
                <template #subtotal="{ row }">
                  <span class="text-slate-900 dark:text-slate-100 text-right font-mono-data font-medium block">{{ formatCurrency(row.subtotal) }}</span>
                </template>
              </BaseTable>
            </div>
          </div>
        </div>
      </div>

      <div v-if="tickets.length > 0" class="px-6 py-3 border-t border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/50">
        <div class="flex items-center justify-between mb-3">
          <span class="text-sm font-semibold text-slate-700 dark:text-slate-200">Total deuda en tickets</span>
          <span class="text-sm font-mono-data font-semibold text-red-600 dark:text-red-400">{{ formatCurrency(totalDebt) }}</span>
        </div>
        <BaseButton variant="secondary" block @click="imprimirResumen">
          <i class="fa-solid fa-print"></i>
          Imprimir resumen
        </BaseButton>
      </div>
    </BaseModal>

    <BaseModal v-model="showCobroModal" :title="`Cobrar Deuda — ${cobroTarget?.name}`" size="md">
      <div class="space-y-4">
        <div class="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-center">
          <p class="text-xs uppercase tracking-wider text-red-500 font-semibold mb-1">Deuda actual</p>
          <p class="text-2xl font-mono-data font-bold text-red-600 dark:text-red-400">{{ formatCurrency(cobroTarget?.balance || 0) }}</p>
        </div>

        <BaseInput
          v-model="cobroMonto"
          label="Monto a cobrar"
          type="number"
          step="0.01"
          :min="0.01"
          :max="cobroTarget?.balance"
          placeholder="0.00"
        />
        <p class="text-xs text-slate-500 -mt-2">
          El monto no puede superar la deuda. Podés cobrar en partes.
        </p>

        <div
          class="rounded-xl border p-3 space-y-3"
          :class="cobroCajaAbierta
            ? 'border-emerald-200 dark:border-emerald-800 bg-emerald-50/60 dark:bg-emerald-900/10'
            : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40'"
        >
          <label class="flex items-start gap-2" :class="cobroCajaAbierta ? 'cursor-pointer' : 'cursor-not-allowed'">
            <input
              v-model="cobroRegistrarCaja"
              type="checkbox"
              class="mt-0.5 accent-brand-600"
              :disabled="!cobroCajaAbierta || cobrando"
            />
            <span>
              <span class="block text-xs font-bold text-slate-800 dark:text-slate-100">Registrar ingreso en caja central</span>
              <span class="block text-[10px] text-slate-500 dark:text-slate-400">
                {{ cobroCajaAbierta
                  ? 'El cobro entra al arqueo del día con el medio elegido.'
                  : 'La caja central está cerrada: el cobro solo baja la deuda del cliente.' }}
              </span>
            </span>
          </label>
          <BaseSelect
            v-if="cobroRegistrarCaja"
            v-model="cobroMedio"
            label="Medio de pago"
            :options="MEDIOS_ABONO"
            option-value="value"
            option-label="label"
            :disabled="cobrando"
          />
        </div>

        <BaseInput
          v-model="cobroNotas"
          label="Notas (opcional)"
          placeholder="Ej: Pago parcial, Pago total..."
        />

        <div v-if="cobroMonto > 0 && cobroMonto <= (cobroTarget?.balance || 0)" class="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 rounded-xl p-4 text-center">
          <p class="text-xs uppercase tracking-wider text-emerald-600 dark:text-emerald-400 font-semibold mb-1">Quedará debiendo</p>
          <p class="text-xl font-mono-data font-bold text-emerald-600 dark:text-emerald-400">{{ formatCurrency((cobroTarget?.balance || 0) - cobroMonto) }}</p>
        </div>

        <div class="flex gap-2 pt-2">
          <BaseButton variant="secondary" class="flex-1" @click="showCobroModal = false">
            Cancelar
          </BaseButton>
          <BaseButton variant="primary" class="flex-1" :disabled="cobrando || !cobroMonto" @click="confirmarCobro">
            <i :class="cobrando ? 'fa-solid fa-circle-notch animate-spin' : 'fa-solid fa-check'"></i>
            {{ cobrando ? 'Cobrando...' : 'Confirmar Cobro' }}
          </BaseButton>
        </div>
      </div>
    </BaseModal>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { formatCurrency } from '@/composables/useUtils'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseTable from '@/components/ui/BaseTable.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'
import EmptyState from '@/components/ui/EmptyState.vue'

const toast = useToastStore()

const syncing = ref(false)
const saving = ref(false)

const clients = ref([])
const totalClientes = ref(0)
const zonas = ref([])
const subzonas = ref([])
const listas = ref([])
const ubicando = ref(false)
const showZonaQuick = ref(false)
const showSubzonaQuick = ref(false)
const guardandoZona = ref(false)
const nuevaZona = reactive({ nombre: '', codigo: '' })
const nuevaSubzona = reactive({ nombre: '', codigo: '' })

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const FRECUENCIAS = [
  { value: '', label: 'Sin definir' },
  { value: 'semanal', label: 'Semanal' },
  { value: 'quincenal', label: 'Quincenal' },
  { value: 'mensual', label: 'Mensual' },
  { value: 'a_pedido', label: 'A pedido' },
]
const CATEGORIAS = [
  { value: '', label: 'Sin definir' },
  { value: 'kiosco', label: 'Kiosco' },
  { value: 'almacen', label: 'Almacén' },
  { value: 'supermercado', label: 'Supermercado' },
  { value: 'bar', label: 'Bar' },
  { value: 'otros', label: 'Otros' },
]

const filtros = reactive({
  search: '',
  zona_id: '',
  dia_visita: '',
  lista_precio_id: '',
})

const listasActivas = computed(() => listas.value.filter(l => l.activo !== false))
const mostrarSelectorLista = computed(() => listasActivas.value.length > 1)
const listaDefault = computed(() => listasActivas.value.find(l => l.es_default) || listasActivas.value[0] || null)
const listaDefaultNombre = computed(() => listaDefault.value?.nombre || 'Lista general')

const zonaFormOptions = computed(() => [
  { value: '', label: 'Sin zona' },
  ...zonas.value.map(z => ({ value: z.id, label: z.codigo ? `${z.codigo} · ${z.nombre}` : z.nombre })),
])
const subzonaFormOptions = computed(() => {
  const zonaId = form.zona_id === '' || form.zona_id == null ? null : Number(form.zona_id)
  return [
    { value: '', label: 'Sin subzona' },
    ...subzonas.value
      .filter(s => s.activo !== false && (zonaId == null || s.zona_id === zonaId))
      .map(s => ({ value: s.id, label: `${s.codigo || ''} · ${s.nombre}` })),
  ]
})
const zonaSeleccionadaNombre = computed(() => {
  const z = zonas.value.find(z => z.id === Number(form.zona_id))
  return z ? z.nombre : '—'
})
const listaFormOptions = computed(() => [
  { value: '', label: 'Sin lista' },
  ...listasActivas.value.map(l => ({ value: l.id, label: l.nombre })),
])
const diaFormOptions = computed(() => [
  { value: '', label: 'Sin día fijo' },
  ...DIAS.map((label, i) => ({ value: i, label })),
])
const frecuenciaOptions = FRECUENCIAS
const categoriaOptions = CATEGORIAS

const filtroZonaOptions = computed(() => [
  { value: '', label: 'Todas las zonas' },
  ...zonas.value.map(z => ({ value: z.id, label: z.nombre })),
])
const filtroDiaOptions = computed(() => [
  { value: '', label: 'Todos los días' },
  ...DIAS.map((label, i) => ({ value: i, label })),
])
const filtroListaOptions = computed(() => [
  { value: '', label: 'Todas las listas' },
  ...listasActivas.value.map(l => ({ value: l.id, label: l.nombre })),
])

function apiToClient(item) {
  return {
    id: item.id,
    name: item.nombre || '',
    docType: item.tipo_documento || '',
    docNumber: item.numero_documento || '',
    phone: item.telefono || '',
    email: item.email || '',
    creditLimit: item.limite_credito || 0,
    balance: item.saldo_cta_corriente || 0,
    notas: item.notas || '',
    direccion: item.direccion || '',
    activo: item.activo !== false,
    zonaId: item.zona_id ?? '',
    zonaNombre: item.zona_nombre || '',
    subzonaId: item.subzona_id ?? '',
    orden: item.orden ?? '',
    codigoCliente: item.codigo_cliente || '',
    listaId: item.lista_precio_id ?? '',
    categoria: item.categoria_comercio || '',
    diaVisita: item.dia_visita ?? '',
    frecuencia: item.frecuencia || '',
    lat: item.lat ?? null,
    lng: item.lng ?? null,
    geoPrecision: item.geo_precision || '',
    tieneGeo: item.tiene_geo === true,
  }
}

function _numOrNull(valor) {
  return valor === '' || valor === null || valor === undefined ? null : Number(valor)
}
function _strOrNull(valor) {
  return valor === '' || valor === null || valor === undefined ? null : valor
}
function _telefonoLocal(valor) {
  let digitos = String(valor || '').replace(/\D/g, '')
  if (digitos.startsWith('549')) digitos = digitos.slice(3)
  else if (digitos.startsWith('54')) digitos = digitos.slice(2)
  return digitos
}
function _telefonoCompleto(local) {
  const digitos = String(local || '').replace(/\D/g, '')
  if (!digitos) return null
  return `+549${digitos}`
}

function formToPayload() {
  return {
    nombre: form.name,
    tipo_documento: form.docType || 'DNI',
    numero_documento: _strOrNull(String(form.docNumber || '').trim()),
    direccion: _strOrNull(String(form.direccion || '').trim()),
    telefono: _telefonoCompleto(form.phone),
    limite_credito: form.creditLimit,
    zona_id: _numOrNull(form.zona_id),
    subzona_id: _numOrNull(form.subzona_id),
    orden: _numOrNull(form.orden),
    lista_precio_id: _numOrNull(form.lista_precio_id),
    categoria_comercio: _strOrNull(form.categoria_comercio),
    dia_visita: _numOrNull(form.dia_visita),
    frecuencia: _strOrNull(form.frecuencia),
    lat: _numOrNull(form.lat),
    lng: _numOrNull(form.lng),
    geo_precision: form.lat != null && form.lng != null ? (form.geo_precision || 'pin') : null,
  }
}

const tickets = ref([])
const loadingTickets = ref(false)
const expandedTickets = ref(new Set())

const showModal = ref(false)
const showTicketsModal = ref(false)
const showCobroModal = ref(false)
const editingClient = ref(null)
const selectedClient = ref(null)
const cobroTarget = ref(null)
const cobroMonto = ref(0)
const cobroNotas = ref('')
const cobrando = ref(false)
const cobroMedio = ref('efectivo')
const cobroRegistrarCaja = ref(false)
const cobroCajaAbierta = ref(false)

const MEDIOS_ABONO = [
  { value: 'efectivo', label: 'Efectivo' },
  { value: 'transferencia', label: 'Transferencia' },
  { value: 'debito', label: 'Débito' },
  { value: 'credito', label: 'Crédito' },
  { value: 'mercadopago_qr', label: 'QR MercadoPago' },
  { value: 'mercadopago_pos', label: 'POS MercadoPago' },
  { value: 'smartpoint', label: 'SmartPoint' },
  { value: 'qr_interop', label: 'QR BCRA' },
]

const form = reactive({
  name: '',
  docType: '',
  docNumber: '',
  direccion: '',
  phone: '',
  creditLimit: 0,
  zona_id: '',
  subzona_id: '',
  orden: '',
  lista_precio_id: '',
  categoria_comercio: '',
  dia_visita: '',
  frecuencia: '',
  lat: null,
  lng: null,
  geo_precision: '',
})

const totalDebt = computed(() => {
  return tickets.value.reduce((sum, t) => sum + (parseFloat(t.total) || 0), 0)
})

const MEDIO_PAGO_LABELS = {
  efectivo: 'Efectivo',
  tarjeta: 'Tarjeta',
  transferencia: 'Transferencia',
  cuenta_corriente: 'Cta. cte.',
  cta_cte: 'Cta. cte.',
}

function medioPagoLabel(value) {
  return MEDIO_PAGO_LABELS[value] || value || '—'
}

function toggleTicket(id) {
  const next = new Set(expandedTickets.value)
  if (next.has(id)) {
    next.delete(id)
  } else {
    next.add(id)
  }
  expandedTickets.value = next
}

function _filas(resp) {
  const items = resp?.data || resp || []
  return Array.isArray(items) ? items : []
}

async function loadCatalogs() {
  try {
    const [zs, ls, ss] = await Promise.all([
      api.get('/api/zonas', { solo_activas: true }).catch(() => []),
      api.get('/api/listas-precios').catch(() => []),
      api.get('/api/subzonas', { solo_activas: true }).catch(() => []),
    ])
    zonas.value = _filas(zs)
    listas.value = _filas(ls)
    subzonas.value = _filas(ss)
  } catch { /* sin catálogos */ }
}

async function loadClients() {
  const params = { page_size: 1000 }
  if (filtros.search?.trim()) params.search = filtros.search.trim()
  if (filtros.zona_id !== '' && filtros.zona_id != null) params.zona_id = Number(filtros.zona_id)
  if (filtros.dia_visita !== '' && filtros.dia_visita != null) params.dia_visita = Number(filtros.dia_visita)
  if (filtros.lista_precio_id !== '' && filtros.lista_precio_id != null) params.lista_precio_id = Number(filtros.lista_precio_id)
  try {
    const resp = await api.getFull('/api/clientes', params)
    clients.value = _filas(resp).map(apiToClient)
    totalClientes.value = resp?.total ?? clients.value.length
  } catch { /* sin datos */ }
}

onMounted(async () => {
  await Promise.all([loadCatalogs(), loadClients()])
})

watch(
  () => [filtros.zona_id, filtros.dia_visita, filtros.lista_precio_id],
  () => { loadClients() },
)

async function syncClients() {
  syncing.value = true
  try {
    await Promise.all([loadCatalogs(), loadClients()])
  } finally {
    syncing.value = false
  }
}

function openCreateModal() {
  editingClient.value = null
  form.name = ''
  form.docType = ''
  form.docNumber = ''
  form.direccion = ''
  form.phone = ''
  form.creditLimit = 0
  form.zona_id = ''
  form.subzona_id = ''
  form.orden = ''
  form.lista_precio_id = !mostrarSelectorLista.value && listaDefault.value ? listaDefault.value.id : ''
  form.categoria_comercio = ''
  form.dia_visita = ''
  form.frecuencia = ''
  form.lat = null
  form.lng = null
  form.geo_precision = ''
  showModal.value = true
}

function openEditModal(client) {
  editingClient.value = client
  form.name = client.name
  form.docType = client.docType
  form.docNumber = client.docNumber
  form.direccion = client.direccion
  form.phone = _telefonoLocal(client.phone)
  form.creditLimit = client.creditLimit
  form.zona_id = client.zonaId
  form.subzona_id = client.subzonaId
  form.orden = client.orden
  form.lista_precio_id = client.listaId || (!mostrarSelectorLista.value && listaDefault.value ? listaDefault.value.id : '')
  form.categoria_comercio = client.categoria
  form.dia_visita = client.diaVisita
  form.frecuencia = client.frecuencia
  form.lat = client.lat
  form.lng = client.lng
  form.geo_precision = client.geoPrecision
  showModal.value = true
}

async function cambioZona() {
  form.subzona_id = ''
  if (form.zona_id === '' || form.zona_id == null || form.orden) return
  try {
    const resp = await api.get('/api/clientes/proximo-orden', { zona_id: Number(form.zona_id) })
    form.orden = resp?.orden ?? ''
  } catch { /* sugerencia opcional */ }
}

function abrirZonaQuick() {
  nuevaZona.nombre = ''
  nuevaZona.codigo = ''
  showZonaQuick.value = true
}

function abrirSubzonaQuick() {
  if (!form.zona_id) { toast.warning('Elegí una zona primero'); return }
  nuevaSubzona.nombre = ''
  nuevaSubzona.codigo = ''
  showSubzonaQuick.value = true
}

async function crearZonaRapida() {
  if (!nuevaZona.nombre.trim() || !nuevaZona.codigo.trim()) return
  guardandoZona.value = true
  try {
    const zona = await api.post('/api/zonas', {
      nombre: nuevaZona.nombre.trim(),
      codigo: nuevaZona.codigo.trim(),
      activo: true,
    })
    zonas.value.push(zona)
    form.zona_id = zona.id
    form.subzona_id = ''
    if (!form.orden) {
      try {
        const prox = await api.get('/api/clientes/proximo-orden', { zona_id: zona.id })
        form.orden = prox?.orden ?? ''
      } catch { /* opcional */ }
    }
    showZonaQuick.value = false
    toast.success('Zona creada')
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo crear la zona')
  } finally {
    guardandoZona.value = false
  }
}

async function crearSubzonaRapida() {
  if (!form.zona_id || !nuevaSubzona.nombre.trim()) return
  guardandoZona.value = true
  try {
    const sub = await api.post('/api/subzonas', {
      zona_id: Number(form.zona_id),
      nombre: nuevaSubzona.nombre.trim(),
      codigo: nuevaSubzona.codigo.trim() || null,
    })
    subzonas.value.push(sub)
    form.subzona_id = sub.id
    showSubzonaQuick.value = false
    toast.success('Subzona creada')
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo crear la subzona')
  } finally {
    guardandoZona.value = false
  }
}

function usarUbicacion() {
  if (!navigator.geolocation) {
    toast.warning('Este dispositivo no soporta geolocalización. Cargá las coordenadas a mano.')
    return
  }
  ubicando.value = true
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      form.lat = Number(pos.coords.latitude.toFixed(6))
      form.lng = Number(pos.coords.longitude.toFixed(6))
      form.geo_precision = 'gps'
      ubicando.value = false
      toast.success('Ubicación capturada')
    },
    () => {
      ubicando.value = false
      toast.warning('No pudimos obtener tu ubicación. Podés pegar latitud y longitud a mano.')
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
  )
}

function marcarPin() {
  const tiene = form.lat != null && form.lng != null && form.lat !== '' && form.lng !== ''
  form.geo_precision = tiene ? 'pin' : ''
}

function _telefonoConMas(telefono) {
  const digitos = String(telefono || '').replace(/\D/g, '')
  if (!digitos) return ''
  return digitos.startsWith('549') ? `+${digitos}` : `+549${digitos}`
}

function _vcardCliente(cliente) {
  const nombre = String(cliente.name || 'Cliente').replace(/[\r\n]/g, ' ')
  const tel = _telefonoConMas(cliente.phone)
  const lineas = [
    'BEGIN:VCARD',
    'VERSION:3.0',
    `FN:${nombre}`,
    `N:;${nombre};;;`,
    `TEL;TYPE=CELL:${tel}`,
  ]
  if (cliente.zonaNombre) lineas.push(`ORG:${cliente.zonaNombre}`)
  if (cliente.direccion) lineas.push(`ADR;TYPE=WORK:;;${cliente.direccion};;;;`)
  if (cliente.codigoCliente) lineas.push(`NOTE:Código ${cliente.codigoCliente}`)
  lineas.push('END:VCARD')
  return lineas.join('\r\n')
}

function _descargarVcard(blob, cliente) {
  const url = URL.createObjectURL(blob)
  const nombreArchivo = `${cliente.codigoCliente || 'cliente'}-${String(cliente.name || 'contacto').replace(/[^\w]+/g, '_').slice(0, 30)}.vcf`
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombreArchivo
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
  toast.success('Contacto descargado; abrilo para agregarlo a la agenda')
}

async function agregarContacto(cliente) {
  if (!cliente.phone) {
    toast.warning('Cargá un teléfono para agendar el contacto')
    return
  }
  const vcard = _vcardCliente(cliente)
  const blob = new Blob([vcard], { type: 'text/vcard;charset=utf-8' })
  try {
    const archivo = new File([blob], `${cliente.codigoCliente || 'cliente'}.vcf`, { type: 'text/vcard' })
    if (navigator.canShare && navigator.canShare({ files: [archivo] })) {
      await navigator.share({ files: [archivo], title: cliente.name })
      toast.success('Contacto listo para agendar')
      return
    }
  } catch { /* si el usuario cancela o no soporta, se descarga */ }
  _descargarVcard(blob, cliente)
}

function waUrl(client) {
  const phone = (client.phone || '').replace(/\D/g, '')
  if (!phone) return '#'
  let msg = `Hola ${client.name}, tu saldo actual es ${formatCurrency(client.balance)}.`
  if (client.balance > 0) {
    msg += ' ¿Podemos coordinar el pago?'
  } else {
    msg += ' Todo al día. ¡Gracias!'
  }
  return `https://wa.me/${phone}?text=${encodeURIComponent(msg)}`
}

async function openTicketsModal(client) {
  selectedClient.value = client
  showTicketsModal.value = true
  tickets.value = []
  expandedTickets.value = new Set()
  loadingTickets.value = true
  try {
    const data = await api.get(`/api/ventas?cliente_id=${client.id}`)
    if (Array.isArray(data)) tickets.value = data
  } catch {
    toast.error('Error al cargar el historial de tickets')
  } finally {
    loadingTickets.value = false
  }
}

function openCobroModal(client) {
  cobroTarget.value = client
  cobroMonto.value = 0
  cobroNotas.value = ''
  cobroMedio.value = 'efectivo'
  cobroRegistrarCaja.value = false
  cobroCajaAbierta.value = false
  showCobroModal.value = true
  cargarEstadoCajaCobro()
}

async function cargarEstadoCajaCobro() {
  try {
    const estado = await api.get('/api/caja/estado')
    cobroCajaAbierta.value = !!estado?.abierta
    cobroRegistrarCaja.value = cobroCajaAbierta.value
  } catch {
    cobroCajaAbierta.value = false
    cobroRegistrarCaja.value = false
  }
}

async function confirmarCobro() {
  if (!cobroMonto.value || cobroMonto.value <= 0) {
    toast.warning('Ingresá un monto válido')
    return
  }
  if (cobroMonto.value > (cobroTarget.value?.balance || 0)) {
    toast.warning('El monto no puede superar la deuda')
    return
  }
  cobrando.value = true
  try {
    const resp = await api.post(`/api/clientes/${cobroTarget.value.id}/abonar`, {
      monto: parseFloat(cobroMonto.value),
      notas: cobroNotas.value || null,
      medio_pago: cobroMedio.value,
      registrar_en_caja: cobroRegistrarCaja.value,
    })
    const updatedClient = apiToClient(resp?.data || resp)
    const idx = clients.value.findIndex(c => c.id === cobroTarget.value.id)
    if (idx !== -1) {
      clients.value[idx] = { ...clients.value[idx], ...updatedClient }
    }
    toast.success(`Cobro registrado: ${formatCurrency(cobroMonto.value)}${cobroRegistrarCaja.value ? ' · ingreso en caja central' : ''}`)
    showCobroModal.value = false
  } catch (e) {
    toast.error(e.data?.detail || e.message || 'Error al registrar el cobro')
  } finally {
    cobrando.value = false
  }
}

async function saveClient() {
  if (!editingClient.value && !form.zona_id) {
    toast.warning('Elegí o creá una zona para el cliente')
    return
  }
  saving.value = true
  try {
    if (editingClient.value) {
      const resp = await api.put(`/api/clientes/${editingClient.value.id}`, formToPayload())
      Object.assign(editingClient.value, apiToClient(resp?.data || resp))
      toast.success('Cliente actualizado')
    } else {
      const resp = await api.post('/api/clientes', formToPayload())
      clients.value.push(apiToClient(resp?.data || resp))
      toast.success('Cliente creado')
    }
    showModal.value = false
  } catch (e) {
    toast.error(e?.data?.detail || 'Error al guardar el cliente')
  } finally {
    saving.value = false
  }
}

function imprimirResumen() {
  if (!selectedClient.value || tickets.value.length === 0) return

  const lines = []
  lines.push(`Resumen de tickets — ${selectedClient.value.name}`)
  lines.push(`Deuda total: ${formatCurrency(selectedClient.value.balance)}`)
  lines.push('')
  lines.push('Ticket # | Fecha | Medio de pago | Total')
  lines.push('-'.repeat(60))

  for (const t of tickets.value) {
    const num = String(t.numero || t.id).padStart(6, '0')
    lines.push(`#${num} | ${t.fecha} | ${medioPagoLabel(t.medio_pago)} | ${formatCurrency(t.total)}`)

    if (t.items && t.items.length) {
      for (const item of t.items) {
        lines.push(`  - ${item.producto_nombre} x${item.cantidad} | ${formatCurrency(item.precio_unitario)} c/u | ${formatCurrency(item.subtotal)}`)
      }
    }
  }

  lines.push('')
  lines.push(`Total acumulado: ${formatCurrency(totalDebt.value)}`)

  const win = window.open('', '_blank', 'width=600,height=600')
  if (win) {
    win.document.write(`<pre style="font-family:monospace;font-size:13px;padding:24px;white-space:pre-wrap">${lines.join('\n')}</pre>`)
    win.document.close()
    win.print()
  }
}
</script>
