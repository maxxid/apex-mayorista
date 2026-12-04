<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between gap-3">
      <div>
        <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">Zonas</h1>
        <p class="text-xs text-slate-500 dark:text-slate-400">Días de reparto por zona.</p>
      </div>
      <BaseButton variant="primary" size="sm" @click="abrirNueva">
        <i class="fa-solid fa-plus text-sm"></i>
        Nueva zona
      </BaseButton>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      <div
        v-for="z in zonas"
        :key="z.id"
        class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-4 space-y-2"
      >
        <div class="flex items-center gap-2">
          <span class="w-4 h-4 rounded-full border border-slate-200 shrink-0" :style="{ background: z.color || '#cbd5e1' }"></span>
          <span class="font-semibold text-slate-900 dark:text-white truncate">{{ z.nombre }}</span>
          <BaseBadge v-if="!z.activo" variant="default" size="xs" class="ml-auto">inactiva</BaseBadge>
        </div>
        <div class="flex flex-wrap gap-1">
          <span
            v-for="d in z.dias_reparto"
            :key="d"
            class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300"
          >{{ DIAS[d] }}</span>
          <span v-if="!z.dias_reparto.length" class="text-[11px] text-slate-400">Sin días asignados</span>
        </div>
        <div class="flex justify-end pt-1">
          <BaseButton variant="ghost" size="sm" icon-only title="Editar" @click="abrirEditar(z)">
            <i class="fa-solid fa-pen-to-square"></i>
          </BaseButton>
        </div>
      </div>
      <div v-if="!zonas.length" class="sm:col-span-2 lg:col-span-3 text-center text-sm text-slate-400 py-10">
        No hay zonas cargadas.
      </div>
    </div>

    <BaseModal v-model="showModal" :title="editando ? 'Editar zona' : 'Nueva zona'" size="md">
      <form class="space-y-4" @submit.prevent="guardar">
        <BaseInput v-model="form.nombre" label="Nombre" placeholder="Ej: Centro" required />

        <div>
          <p class="text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Días de reparto</p>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="(label, i) in DIAS"
              :key="i"
              type="button"
              class="px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition"
              :class="form.dias_reparto.includes(i)
                ? 'bg-brand-600 border-brand-600 text-white'
                : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300'"
              @click="toggleDia(i)"
            >{{ label }}</button>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <label class="text-xs font-semibold text-slate-600 dark:text-slate-300">Color</label>
          <input v-model="form.color" type="color" class="w-12 h-9 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent" />
          <button
            type="button"
            class="text-xs text-slate-400 hover:text-slate-600"
            @click="form.color = '#3b82f6'"
          >Usar azul</button>
        </div>

        <label class="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
          <input v-model="form.activo" type="checkbox" class="rounded border-slate-300" />
          Activa
        </label>

        <div class="flex justify-end gap-3 pt-1">
          <BaseButton type="button" variant="secondary" @click="showModal = false">Cancelar</BaseButton>
          <BaseButton type="submit" variant="primary" :loading="guardando" :disabled="guardando || !form.nombre.trim()">
            <i class="fa-solid fa-check"></i>
            {{ editando ? 'Guardar cambios' : 'Crear zona' }}
          </BaseButton>
        </div>
      </form>
    </BaseModal>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import api from '@/services/api'
import { useToastStore } from '@/stores/toasts'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseModal from '@/components/ui/BaseModal.vue'
import BaseBadge from '@/components/ui/BaseBadge.vue'

const toast = useToastStore()
const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

const zonas = ref([])
const showModal = ref(false)
const editando = ref(null)
const guardando = ref(false)

const form = reactive({ nombre: '', dias_reparto: [], color: '#3b82f6', activo: true })

async function cargar() {
  try {
    const data = await api.get('/api/zonas')
    zonas.value = Array.isArray(data) ? data : (data?.data || [])
  } catch (e) {
    toast.error(e?.message || 'No se pudieron cargar las zonas')
  }
}

function abrirNueva() {
  editando.value = null
  Object.assign(form, { nombre: '', dias_reparto: [], color: '#3b82f6', activo: true })
  showModal.value = true
}

function abrirEditar(zona) {
  editando.value = zona
  Object.assign(form, {
    nombre: zona.nombre,
    dias_reparto: [...(zona.dias_reparto || [])],
    color: zona.color || '#3b82f6',
    activo: zona.activo !== false,
  })
  showModal.value = true
}

function toggleDia(dia) {
  const idx = form.dias_reparto.indexOf(dia)
  if (idx === -1) form.dias_reparto.push(dia)
  else form.dias_reparto.splice(idx, 1)
}

async function guardar() {
  const payload = {
    nombre: form.nombre.trim(),
    dias_reparto: [...form.dias_reparto].sort((a, b) => a - b),
    color: form.color || null,
    activo: form.activo,
  }
  guardando.value = true
  try {
    if (editando.value) {
      const actualizada = await api.put(`/api/zonas/${editando.value.id}`, payload)
      const idx = zonas.value.findIndex(z => z.id === editando.value.id)
      if (idx !== -1) zonas.value[idx] = actualizada
      toast.success('Zona actualizada')
    } else {
      const nueva = await api.post('/api/zonas', payload)
      zonas.value.push(nueva)
      toast.success('Zona creada')
    }
    showModal.value = false
  } catch (e) {
    toast.error(e?.data?.detail || 'No se pudo guardar la zona')
  } finally {
    guardando.value = false
  }
}

onMounted(cargar)
</script>
