<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { formatCurrency as fc, formatCurrencyShort as fcCorto, formatTimeShort } from '@/composables/useUtils'
import api from '@/services/api'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCard from '@/components/ui/BaseCard.vue'
import BaseSkeleton from '@/components/ui/BaseSkeleton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import BarrasRanking from '@/components/dashboard/BarrasRanking.vue'
import DashKpi from '@/components/dashboard/DashKpi.vue'
import TendenciaChart from '@/components/dashboard/TendenciaChart.vue'

const REFRESCO_MS = 60000
const ALERTAS_INICIALES = 3
const CLAVE_PERIODO = 'apex-dashboard-periodo'
const PERIODOS = [
  { value: 'hoy', label: 'Hoy', comparado: 'vs ayer a esta hora' },
  { value: '7dias', label: '7 días', comparado: 'vs 7 días previos' },
  { value: '30dias', label: '30 días', comparado: 'vs 30 días previos' },
  { value: 'mes', label: 'Este mes', comparado: 'vs mes anterior a esta altura' },
]
const SERIES = [
  { key: 'tomado', label: 'Pedidos tomados', trazo: 'stroke-brand-600 dark:stroke-brand-400', relleno: 'fill-brand-600 dark:fill-brand-400', fondo: 'bg-brand-600 dark:bg-brand-400' },
  { key: 'facturado', label: 'Entregado y facturado', trazo: 'stroke-[#f47230] dark:stroke-[#e76624]', relleno: 'fill-[#f47230] dark:fill-[#e76624]', fondo: 'bg-[#f47230] dark:bg-[#e76624]' },
]
const NIVELES = {
  danger: { icono: 'fa-circle-exclamation', color: 'text-red-600 dark:text-red-400', orden: 0 },
  warning: { icono: 'fa-triangle-exclamation', color: 'text-amber-600 dark:text-amber-400', orden: 1 },
  info: { icono: 'fa-circle-info', color: 'text-brand-600 dark:text-brand-400', orden: 2 },
}
const ESTADOS_RUTA = {
  PLANIFICADO: 'Planificada',
  EN_PREPARACION: 'En preparación',
  CARGADO: 'Cargada',
  EN_RUTA: 'En la calle',
}

const auth = useAuthStore()
const router = useRouter()

const guardado = localStorage.getItem(CLAVE_PERIODO)
const periodo = ref(PERIODOS.some((p) => p.value === guardado) ? guardado : '7dias')
const data = ref(null)
const lotes = ref(null)
const cargando = ref(false)
const error = ref('')
const actualizado = ref(null)
const verTodas = ref(false)
let pedidoActual = 0
let timer = null

const indicePeriodo = computed(() => PERIODOS.findIndex((p) => p.value === periodo.value))
const comparado = computed(() => PERIODOS.find((p) => p.value === data.value?.periodo)?.comparado || '')
const k = computed(() => data.value?.kpis || {})
const v = computed(() => data.value?.variacion || {})
const primeraCarga = computed(() => !data.value && !error.value)
const cambiandoPeriodo = computed(() => cargando.value && data.value && data.value.periodo !== periodo.value)
const propio = computed(() => data.value?.alcance === 'propio')

const columnasKpi = computed(() => {
  if (!data.value) return 'lg:grid-cols-3 2xl:grid-cols-6'
  const cantidad = 2 + (k.value.margen !== undefined) + (data.value.pipeline ? 2 : 0) + Boolean(data.value.cuentas)
  return {
    2: 'lg:grid-cols-2',
    4: 'lg:grid-cols-4',
    5: 'lg:grid-cols-5',
    6: 'lg:grid-cols-3 2xl:grid-cols-6',
  }[cantidad]
})

const saludo = computed(() => {
  const nombre = (auth.currentUser?.nombre || auth.currentUser?.username || '').split(' ')[0]
  const fecha = new Date().toLocaleDateString('es-AR', {
    weekday: 'long', day: 'numeric', month: 'long', timeZone: 'America/Argentina/Buenos_Aires',
  })
  return { nombre, fecha: fecha.charAt(0).toUpperCase() + fecha.slice(1) }
})

function puede(ruta) {
  const roles = ruta && router.resolve(ruta).meta.roles
  return Boolean(ruta) && (!roles || roles.includes(auth.currentUser?.rol))
}

async function cargar() {
  const id = ++pedidoActual
  cargando.value = true
  try {
    const [resumen, alertasLotes] = await Promise.all([
      api.get('/api/dashboard/mayorista', { periodo: periodo.value }),
      api.get('/api/dashboard/alertas-lotes').catch(() => null),
    ])
    if (id !== pedidoActual) return
    data.value = resumen
    lotes.value = alertasLotes
    actualizado.value = new Date()
    error.value = ''
  } catch (e) {
    if (id !== pedidoActual) return
    error.value = e?.data?.detail || e?.message || 'No se pudo cargar el tablero'
    if (data.value) periodo.value = data.value.periodo
  } finally {
    if (id === pedidoActual) cargando.value = false
  }
}

function elegirPeriodo(p) {
  if (periodo.value === p) return
  periodo.value = p
  try { localStorage.setItem(CLAVE_PERIODO, p) } catch {}
  cargar()
}

function refrescarSiVisible() {
  if (document.visibilityState === 'visible' && navigator.onLine && !cargando.value) cargar()
}

onMounted(() => {
  cargar()
  timer = setInterval(refrescarSiVisible, REFRESCO_MS)
})
onUnmounted(() => {
  clearInterval(timer)
  pedidoActual++
})

const alertas = computed(() => {
  const salida = [...(data.value?.alertas || [])]
  const t = lotes.value?.totales
  if (t?.vencidos > 0) {
    salida.push({ clave: 'lotes_vencidos', nivel: 'danger', cantidad: t.vencidos, texto: 'lote(s) vencido(s) con stock' })
  }
  if (t?.por_vencer_7d > 0) {
    salida.push({ clave: 'lotes_7d', nivel: 'danger', cantidad: t.por_vencer_7d, texto: 'lote(s) vence(n) en los próximos 7 días' })
  } else if (t?.por_vencer_15d > 0) {
    salida.push({ clave: 'lotes_15d', nivel: 'warning', cantidad: t.por_vencer_15d, texto: 'lote(s) vence(n) en los próximos 15 días' })
  }
  return salida.sort((a, b) => NIVELES[a.nivel].orden - NIVELES[b.nivel].orden)
})

const alertasVisibles = computed(() => (verTodas.value ? alertas.value : alertas.value.slice(0, ALERTAS_INICIALES)))

const totalEnCurso = computed(() => (data.value?.pipeline || []).reduce((s, p) => s + p.monto, 0))
const filasPipeline = computed(() => (data.value?.pipeline || []).map((p) => ({
  id: p.estado,
  label: p.label,
  valor: p.monto,
  texto: fcCorto(p.monto),
  detalle: plural(p.cantidad, 'pedido', 'pedidos'),
})))
const filasZonas = computed(() => (data.value?.zonas || []).map((z) => ({
  id: z.id ?? 'sin',
  label: z.nombre,
  valor: z.monto,
  texto: fc(z.monto),
  detalle: propio.value
    ? plural(z.compradores, 'cliente te compró', 'clientes te compraron')
    : `Compraron ${z.compradores} de ${plural(z.clientes, 'cliente', 'clientes')}`,
})))
const filasPreventistas = computed(() => (data.value?.preventistas || []).map((p) => ({
  id: p.id ?? 'sin',
  label: p.nombre,
  valor: p.monto,
  texto: fc(p.monto),
  detalle: [
    plural(p.pedidos, 'pedido', 'pedidos'),
    p.visitas ? `${plural(p.visitas, 'visita', 'visitas')}, ${p.efectividad}% con compra` : 'sin visitas registradas',
  ].join(' · '),
})))
const filasProductos = computed(() => (data.value?.productos || []).map((p) => ({
  id: p.id, label: p.nombre, valor: p.monto, texto: fc(p.monto), detalle: enBultos(p.unidades, p.unidades_por_bulto),
})))
const filasMotivos = computed(() => (data.value?.motivos || []).map((m) => ({
  id: m.clave, label: m.nombre, valor: m.cantidad, texto: String(m.cantidad),
})))
const haySerie = computed(() => (data.value?.serie?.puntos || []).some((p) => p.tomado || p.facturado))
const seriesVisibles = computed(() => (data.value?.pipeline ? SERIES : SERIES.slice(1)))
const agendaPct = computed(() => {
  const a = data.value?.agenda
  return a?.planificados ? Math.round((a.visitados / a.planificados) * 100) : 0
})

function plural(n, uno, varios) {
  return `${Number(n || 0).toLocaleString('es-AR')} ${n === 1 ? uno : varios}`
}

function num(n) {
  return Number(n || 0).toLocaleString('es-AR', { maximumFractionDigits: 2 })
}

function enBultos(unidades, porBulto) {
  const u = Number(unidades || 0)
  if (!(porBulto > 1) || u < porBulto) return `${num(u)} u`
  const bultos = Math.floor(u / porBulto)
  const resto = u - bultos * porBulto
  return plural(bultos, 'bulto', 'bultos') + (resto > 0.001 ? ` + ${num(resto)} u` : '')
}

function pctRuta(r) {
  return r.paradas ? Math.round((r.visitadas / r.paradas) * 100) : 0
}

function usoCredito(c) {
  return c.limite > 0 ? Math.round((c.saldo / c.limite) * 100) : null
}

function verProducto(f) {
  router.push({ name: 'products', query: { editar: f.id } })
}
</script>

<template>
  <div class="space-y-5">
    <header class="flex flex-col md:flex-row md:items-end justify-between gap-4">
      <div>
        <h1 class="text-xl font-bold text-slate-900 dark:text-white">Hola{{ saludo.nombre ? `, ${saludo.nombre}` : '' }}</h1>
        <p class="text-sm text-slate-500 dark:text-slate-400">
          {{ saludo.fecha }}<template v-if="propio"> · Tu actividad</template>
        </p>
      </div>
      <div class="flex items-center gap-2">
        <div class="relative grid grid-cols-4 flex-1 md:flex-none md:w-[340px] p-1 rounded-xl bg-slate-200/70 dark:bg-slate-800" role="group" aria-label="Período">
          <span
            class="absolute inset-y-1 left-1 rounded-lg bg-white dark:bg-slate-700 shadow-sm transition-transform duration-300 ease-out-expo"
            style="width: calc((100% - 0.5rem) / 4)"
            :style="{ transform: `translateX(${indicePeriodo * 100}%)` }"
          ></span>
          <button
            v-for="p in PERIODOS"
            :key="p.value"
            type="button"
            class="relative min-h-[44px] text-xs font-semibold rounded-lg transition-colors outline-none whitespace-nowrap focus-visible:ring-2 focus-visible:ring-brand-500/50"
            :class="periodo === p.value ? 'text-brand-700 dark:text-white' : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'"
            :aria-pressed="periodo === p.value"
            @click="elegirPeriodo(p.value)"
          >
            {{ p.label }}
          </button>
        </div>
        <BaseButton variant="secondary" size="sm" class="min-h-[44px] min-w-[44px]" :disabled="cargando" aria-label="Actualizar" title="Actualizar" @click="cargar">
          <i class="fa-solid fa-arrows-rotate" :class="cargando ? 'animate-spin' : ''"></i>
        </BaseButton>
      </div>
    </header>

    <Transition name="aparece">
      <div
        v-if="error"
        role="alert"
        class="flex items-center gap-3 px-4 py-3 rounded-xl border border-red-200 dark:border-red-800/50 bg-red-50 dark:bg-red-900/20 text-sm text-red-700 dark:text-red-300"
      >
        <i class="fa-solid fa-plug-circle-xmark"></i>
        <span class="flex-1">
          {{ error }}<template v-if="data">. Estás viendo los datos de las {{ formatTimeShort(actualizado) }}.</template>
        </span>
        <button type="button" class="font-semibold underline underline-offset-2" @click="cargar">Reintentar</button>
      </div>
    </Transition>

    <div v-if="data || primeraCarga" class="space-y-5 transition-opacity duration-300" :class="cambiandoPeriodo ? 'opacity-50' : ''" :aria-busy="cargando">
      <section v-if="alertas.length" aria-label="Para resolver">
        <TransitionGroup name="aparece" tag="div" class="grid sm:grid-cols-2 xl:grid-cols-3 gap-2">
          <component
            :is="puede(a.ruta) ? 'button' : 'div'"
            v-for="a in alertasVisibles"
            :key="a.clave"
            :type="puede(a.ruta) ? 'button' : undefined"
            class="group flex items-center gap-3 min-h-[48px] px-4 py-2.5 rounded-xl border border-slate-200/70 dark:border-slate-700/70 bg-white dark:bg-slate-900 text-left text-sm outline-none transition-colors"
            :class="puede(a.ruta) ? 'hover:border-brand-300 dark:hover:border-brand-600 focus-visible:ring-2 focus-visible:ring-brand-500/50' : ''"
            @click="puede(a.ruta) && router.push(a.ruta)"
          >
            <i class="fa-solid" :class="[NIVELES[a.nivel].icono, NIVELES[a.nivel].color]"></i>
            <span class="flex-1 text-slate-600 dark:text-slate-300">
              <strong class="text-slate-900 dark:text-white tabular-nums">{{ a.cantidad }}</strong> {{ a.texto }}
            </span>
            <i v-if="puede(a.ruta)" class="fa-solid fa-chevron-right text-xs text-slate-400 transition-transform group-hover:translate-x-0.5"></i>
          </component>
        </TransitionGroup>
        <button
          v-if="alertas.length > ALERTAS_INICIALES"
          type="button"
          class="mt-1 min-h-[44px] px-1 text-xs font-semibold text-brand-600 dark:text-brand-400 hover:underline underline-offset-2"
          :aria-expanded="verTodas"
          @click="verTodas = !verTodas"
        >
          {{ verTodas ? 'Ver menos' : `Ver ${alertas.length - ALERTAS_INICIALES} más para resolver` }}
        </button>
      </section>

      <section class="grid grid-cols-2 gap-3 sm:gap-4" :class="columnasKpi" aria-label="Indicadores">
        <DashKpi
          class="entra" style="--i: 0" icon="fa-file-invoice-dollar" label="Facturado" prefix="$ "
          :value="k.facturado" :loading="primeraCarga" :variacion="v.facturado" :comparado="comparado"
          :detalle="plural(k.ventas, 'venta', 'ventas')"
        />
        <DashKpi
          v-if="primeraCarga || k.margen !== undefined"
          class="entra" style="--i: 1" icon="fa-coins" label="Ganancia bruta" prefix="$ "
          :value="k.margen" :loading="primeraCarga" :variacion="v.margen" :comparado="comparado"
          :detalle="k.sin_costo > 0 ? `Inflada: ${fcCorto(k.sin_costo)} vendidos sin costo cargado` : `${num(k.margen_pct)}% de margen`"
        />
        <DashKpi
          v-if="primeraCarga || data.pipeline"
          class="entra" style="--i: 2" icon="fa-clipboard-list" label="Pedidos tomados"
          :value="k.pedidos" :loading="primeraCarga" :variacion="v.pedidos" :comparado="comparado"
          :detalle="k.pedidos ? `${fcCorto(k.pedidos_monto)}, promedio ${fcCorto(k.pedido_promedio)}` : 'Sin pedidos en el período'"
        />
        <DashKpi
          class="entra" style="--i: 3" icon="fa-store" label="Compradores"
          :value="k.compradores" :loading="primeraCarga" :variacion="v.compradores" :comparado="comparado"
          :detalle="propio ? '' : `de ${plural(k.clientes_activos, 'activo', 'activos')}`"
        />
        <DashKpi
          v-if="primeraCarga || data.pipeline"
          class="entra" style="--i: 4" icon="fa-route" label="Efectividad" suffix="%"
          :value="k.efectividad" :loading="primeraCarga"
          :detalle="k.visitas ? `${k.visitas_compro} de ${plural(k.visitas, 'visita', 'visitas')} con compra` : 'Sin visitas registradas'"
        />
        <DashKpi
          v-if="primeraCarga || data.cuentas"
          class="entra" style="--i: 5" icon="fa-hand-holding-dollar" label="Por cobrar hoy" prefix="$ "
          :value="data?.cuentas?.total" :loading="primeraCarga"
          :detalle="plural(data?.cuentas?.deudores, 'cliente debe', 'clientes deben')"
        />
      </section>

      <div v-if="primeraCarga" class="grid lg:grid-cols-3 gap-5">
        <BaseSkeleton class="h-80 rounded-xl lg:col-span-2" />
        <BaseSkeleton class="h-80 rounded-xl" />
      </div>

      <template v-else>
        <div class="grid lg:grid-cols-3 gap-5">
          <BaseCard class="entra lg:col-span-2" :class="data.pipeline ? '' : 'lg:col-span-3'" style="--i: 3">
            <h2 class="titulo">{{ data.pipeline ? 'Lo que se vende y lo que se entrega' : 'Lo que entregaste' }}</h2>
            <p class="bajada">{{ data.pipeline ? 'Por día. Si los pedidos crecen y las entregas no, el reparto es el cuello de botella.' : 'Facturado por día' }}</p>
            <TendenciaChart v-if="haySerie" :puntos="data.serie.puntos" :series="seriesVisibles" />
            <EmptyState v-else icon="fa-chart-line" title="Todavía no hay movimiento" text="Cuando se tomen pedidos o se hagan entregas, vas a ver la curva acá." compact />
          </BaseCard>

          <BaseCard v-if="data.pipeline" class="entra" style="--i: 4">
            <div class="flex items-start justify-between gap-3">
              <h2 class="titulo">Pedidos en curso</h2>
              <button v-if="puede('/pipeline')" type="button" class="enlace" @click="router.push('/pipeline')">Pipeline</button>
            </div>
            <p class="bajada">{{ fc(totalEnCurso) }} por entregar, ahora</p>
            <BarrasRanking :filas="filasPipeline" :clickable="puede('/pipeline')" @select="router.push('/pipeline')" />
          </BaseCard>
        </div>

        <div class="grid lg:grid-cols-2 gap-5">
          <BaseCard class="entra" style="--i: 5">
            <div class="flex items-start justify-between gap-3">
              <h2 class="titulo">Rutas abiertas</h2>
              <button v-if="puede('/repartos')" type="button" class="enlace" @click="router.push('/repartos')">Repartos</button>
              <button v-else-if="puede('/hoja-ruta')" type="button" class="enlace" @click="router.push('/hoja-ruta')">Hoja de ruta</button>
            </div>
            <div v-if="data.agenda?.planificados" class="mt-3 pb-4 border-b border-slate-100 dark:border-slate-800">
              <p class="flex items-baseline justify-between text-sm">
                <span class="text-slate-600 dark:text-slate-300">Clientes con visita hoy</span>
                <strong class="tabular-nums text-slate-900 dark:text-white">{{ data.agenda.visitados }} de {{ data.agenda.planificados }} visitados</strong>
              </p>
              <div class="riel"><div class="avance" :style="{ width: `${agendaPct}%` }"></div></div>
            </div>
            <ul v-if="data.rutas.length" class="mt-2 divide-y divide-slate-100 dark:divide-slate-800">
              <li v-for="r in data.rutas.slice(0, 6)" :key="r.id" class="py-3">
                <div class="flex items-baseline justify-between gap-3 text-sm">
                  <span class="min-w-0 truncate">
                    <strong class="font-semibold text-slate-900 dark:text-white">{{ r.responsable || 'Sin repartidor' }}</strong>
                    <span class="text-slate-500 dark:text-slate-400"> · {{ r.origen === 'AUTOVENTA' ? 'Autoventa' : (r.zona || `Reparto #${r.id}`) }}</span>
                  </span>
                  <span class="tabular-nums font-semibold text-slate-900 dark:text-white whitespace-nowrap">{{ r.caja_abierta ? fc(r.cobrado) : '' }}</span>
                </div>
                <div v-if="r.paradas && r.origen !== 'AUTOVENTA'" class="riel"><div class="avance" :style="{ width: `${pctRuta(r)}%` }"></div></div>
                <p class="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  {{ ESTADOS_RUTA[r.estado] || r.estado }}
                  <template v-if="r.paradas && r.origen !== 'AUTOVENTA'"> · {{ r.visitadas }} de {{ plural(r.paradas, 'parada', 'paradas') }}</template>
                  <template v-if="r.rechazadas"> · {{ plural(r.rechazadas, 'rechazo', 'rechazos') }}</template>
                  <span v-if="r.dias_sin_rendir > 0" class="font-semibold text-red-600 dark:text-red-400">
                    · <i class="fa-solid fa-circle-exclamation"></i> hace {{ plural(r.dias_sin_rendir, 'día', 'días') }} sin rendir
                  </span>
                </p>
              </li>
            </ul>
            <p v-if="data.rutas.length > 6" class="text-xs text-slate-500 dark:text-slate-400">y {{ data.rutas.length - 6 }} más</p>
            <EmptyState v-if="!data.rutas.length" icon="fa-truck" title="No hay rutas abiertas" text="Los repartos y las autoventas en curso aparecen acá con su avance y lo cobrado." compact />
          </BaseCard>

          <BaseCard v-if="data.reposicion" class="entra" style="--i: 6">
            <div class="flex items-start justify-between gap-3">
              <h2 class="titulo">Qué reponer</h2>
              <button v-if="puede('/compras')" type="button" class="enlace" @click="router.push('/compras')">Compras</button>
            </div>
            <p class="bajada">Lo que falta para cumplir pedidos y lo que se agota en 7 días</p>
            <ul v-if="data.reposicion.productos.length" class="divide-y divide-slate-100 dark:divide-slate-800">
              <li v-for="p in data.reposicion.productos" :key="p.id" class="py-2.5 flex items-center justify-between gap-3">
                <div class="min-w-0">
                  <p class="text-sm font-medium text-slate-800 dark:text-slate-100 truncate">{{ p.nombre }}</p>
                  <p class="text-xs text-slate-500 dark:text-slate-400">
                    Hay {{ enBultos(p.stock, p.unidades_por_bulto) }}<template v-if="p.comprometido">, pedidos {{ enBultos(p.comprometido, p.unidades_por_bulto) }}</template><template v-if="p.en_transito">, en camino {{ enBultos(p.en_transito, p.unidades_por_bulto) }}</template>
                  </p>
                </div>
                <span class="text-xs font-semibold text-right whitespace-nowrap" :class="p.faltante ? NIVELES.danger.color : NIVELES.warning.color">
                  <i class="fa-solid" :class="p.faltante ? NIVELES.danger.icono : NIVELES.warning.icono"></i>
                  <template v-if="p.faltante"> Faltan {{ enBultos(p.faltante, p.unidades_por_bulto) }}</template>
                  <template v-else-if="p.dias < 1"> Se agota hoy</template>
                  <template v-else> Alcanza {{ plural(Math.round(p.dias), 'día', 'días') }}</template>
                </span>
              </li>
            </ul>
            <EmptyState v-else icon="fa-circle-check" title="El stock alcanza" text="Cubre los pedidos confirmados y al menos una semana de venta al ritmo actual." compact />
          </BaseCard>
        </div>

        <div class="grid lg:grid-cols-2 gap-5">
          <BaseCard class="entra" style="--i: 7">
            <h2 class="titulo">Venta por zona</h2>
            <p class="bajada">Facturado y cobertura de la cartera</p>
            <BarrasRanking v-if="filasZonas.length" :filas="filasZonas" />
            <EmptyState v-else icon="fa-map-location-dot" title="Sin zonas para mostrar" text="Asigná una zona a tus clientes para comparar." compact />
          </BaseCard>
          <BaseCard v-if="data.preventistas" class="entra" style="--i: 8">
            <h2 class="titulo">Preventistas</h2>
            <p class="bajada">Pedidos tomados y visitas que terminaron en compra</p>
            <BarrasRanking v-if="filasPreventistas.length" :filas="filasPreventistas" />
            <EmptyState v-else icon="fa-user-tie" title="Sin actividad en el período" text="Probá con un período más largo." compact />
          </BaseCard>
          <BaseCard class="entra" style="--i: 9">
            <h2 class="titulo">Productos que más facturan</h2>
            <p class="bajada">Con las cantidades en bultos</p>
            <BarrasRanking v-if="filasProductos.length" :filas="filasProductos" clickable @select="verProducto" />
            <EmptyState v-else icon="fa-boxes-stacked" title="Sin ventas en el período" text="Probá con un período más largo." compact />
          </BaseCard>
          <BaseCard v-if="data.motivos" class="entra" style="--i: 10">
            <h2 class="titulo">Por qué no compraron</h2>
            <p class="bajada">Visitas sin compra, por motivo</p>
            <BarrasRanking v-if="filasMotivos.length" :filas="filasMotivos" />
            <EmptyState v-else icon="fa-comment-slash" title="Sin visitas perdidas" text="Los motivos se cargan con el botón “No compró” al tomar pedidos o en Autoventa." compact />
          </BaseCard>
          <BaseCard v-if="data.cuentas" class="entra" style="--i: 11">
            <div class="flex items-start justify-between gap-3">
              <h2 class="titulo">Quién te debe más</h2>
              <button v-if="puede('/clientes')" type="button" class="enlace" @click="router.push('/clientes')">Clientes</button>
            </div>
            <p class="bajada">Saldo de cuenta corriente y uso del límite</p>
            <ul v-if="data.cuentas.top.length" class="divide-y divide-slate-100 dark:divide-slate-800">
              <li v-for="c in data.cuentas.top" :key="c.id" class="py-2.5 flex items-center justify-between gap-3 text-sm">
                <span class="font-medium text-slate-800 dark:text-slate-100 truncate">{{ c.nombre }}</span>
                <span class="text-right whitespace-nowrap">
                  <strong class="tabular-nums text-slate-900 dark:text-white">{{ fc(c.saldo) }}</strong>
                  <span class="block text-xs" :class="usoCredito(c) > 100 ? 'font-semibold text-red-600 dark:text-red-400' : 'text-slate-500 dark:text-slate-400'">
                    <i v-if="usoCredito(c) > 100" class="fa-solid fa-circle-exclamation"></i>
                    {{ usoCredito(c) === null ? 'Sin límite cargado' : `${usoCredito(c)}% del límite` }}
                  </span>
                </span>
              </li>
            </ul>
            <EmptyState v-else icon="fa-circle-check" title="Nadie te debe" text="No hay saldos de cuenta corriente pendientes." compact />
          </BaseCard>
          <BaseCard v-if="data.dormidos" class="entra" style="--i: 12">
            <h2 class="titulo">Clientes para recuperar</h2>
            <p class="bajada">{{ data.dormidos.total ? `${plural(data.dormidos.total, 'cliente', 'clientes')} sin comprar hace más de ${data.dormidos.dias} días` : `Compraban y llevan más de ${data.dormidos.dias} días sin hacerlo` }}</p>
            <ul v-if="data.dormidos.top.length" class="divide-y divide-slate-100 dark:divide-slate-800">
              <li v-for="c in data.dormidos.top" :key="c.id" class="py-2.5 flex items-center justify-between gap-3 text-sm">
                <span class="font-medium text-slate-800 dark:text-slate-100 truncate">{{ c.nombre }}</span>
                <span class="text-right whitespace-nowrap">
                  <strong class="text-slate-900 dark:text-white">Hace {{ c.dias }} días</strong>
                  <span class="block text-xs text-slate-500 dark:text-slate-400">Compró {{ fcCorto(c.comprado) }} en total</span>
                </span>
              </li>
            </ul>
            <EmptyState v-else icon="fa-circle-check" title="No se te durmió ninguno" text="Todos los que compraron alguna vez volvieron en el último mes." compact />
          </BaseCard>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.titulo {
  @apply text-sm font-bold tracking-normal text-slate-900 dark:text-white;
}
.bajada {
  @apply text-xs text-slate-500 dark:text-slate-400 mt-0.5 mb-4;
}
.enlace {
  @apply inline-flex items-start min-h-[44px] -mb-6 pl-4 text-xs font-semibold text-brand-600 dark:text-brand-400 hover:underline underline-offset-2 whitespace-nowrap relative;
}
.riel {
  @apply h-2 mt-2 rounded-r bg-slate-100 dark:bg-slate-800;
}
.avance {
  @apply h-full rounded-r bg-brand-600 dark:bg-brand-400 transition-[width] duration-500 ease-out-expo;
}
.entra {
  animation: entra 450ms cubic-bezier(0.16, 1, 0.3, 1) both;
  animation-delay: calc(var(--i, 0) * 45ms);
}
@keyframes entra {
  from {
    opacity: 0;
    transform: translateY(12px);
  }
}
.aparece-move,
.aparece-enter-active,
.aparece-leave-active {
  transition: opacity 250ms ease, transform 300ms cubic-bezier(0.16, 1, 0.3, 1);
}
.aparece-enter-from,
.aparece-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .entra {
    animation: none;
  }
}
</style>
