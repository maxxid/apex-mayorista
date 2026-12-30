<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toasts'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseButton from '@/components/ui/BaseButton.vue'

const auth = useAuthStore()
const toast = useToastStore()
const router = useRouter()
const route = useRoute()

const showPassword = ref(false)
const copied = ref(false)
const copyError = ref('')
const usernameError = ref('')
const passwordError = ref('')
const licenseFieldError = ref('')
const shake = ref(false)
const reintentando = ref(false)
const campoUsuario = ref(null)
const campoPassword = ref(null)

let copyTimer = null
let shakeTimer = null

const rasgos = [
  { icono: 'fa-solid fa-bolt', texto: 'Preventa y Autoventa en segundos' },
  { icono: 'fa-solid fa-vault', texto: 'Reparto y hoja de ruta ordenados' },
  { icono: 'fa-solid fa-tags', texto: 'Caja y rendición sin sorpresas' },
]

const destino = computed(() => {
  const r = route.query.redirect
  return typeof r === 'string' && r.startsWith('/') && !r.startsWith('//') ? r : '/dashboard'
})

const estado = computed(() => {
  if (!auth.licenseChecked) return 'cargando'
  if (!auth.hasLicense || !auth.licenseValid) return 'licencia'
  if (auth.offline) return 'offline'
  return 'login'
})

const licenciaVencida = computed(() => auth.licenseChecked && auth.hasLicense && !auth.licenseValid)

const titulo = computed(() => ({
  cargando: 'Verificando licencia',
  licencia: 'Activar licencia',
  offline: 'Sin conexión',
  login: 'Ingresar a Apex Mayorista',
}[estado.value]))

const subtitulo = computed(() => ({
  cargando: 'Estamos comprobando el estado de tu licencia…',
  licencia: licenciaVencida.value
    ? 'Tu licencia expiró. Ingresá una clave nueva para continuar.'
    : 'Ingresá la clave que te dio tu proveedor para habilitar el sistema.',
  offline: 'Sin conexión con el servidor: no podemos verificar tu usuario mientras no haya red.',
  login: 'Preventa, Autoventa, reparto y caja',
}[estado.value]))

const eyebrow = computed(() => ({
  cargando: 'Verificando',
  licencia: 'Licencia',
  offline: 'Sin red',
  login: 'Acceso',
}[estado.value]))

const eyebrowIcono = computed(() => ({
  cargando: 'fa-solid fa-circle-notch animate-spin',
  licencia: 'fa-solid fa-key',
  offline: 'fa-solid fa-wifi',
  login: 'fa-solid fa-lock',
}[estado.value]))

const estadoMarca = computed(() => ({
  cargando: 'Verificando sistema…',
  licencia: 'Licencia pendiente de activación',
  offline: 'Sin conexión · se reintenta al volver la red',
  login: 'Sistema disponible',
}[estado.value]))

const claveLista = computed(() => Boolean((auth.licenseKey || '').trim()) && !auth.activatingLicense)

function enfocarUsuario() {
  if (window.matchMedia('(pointer: fine)').matches) campoUsuario.value?.focus()
}

onMounted(() => {
  auth.loginForm.password = ''
  auth.loginError = ''
  showPassword.value = false
  usernameError.value = ''
  passwordError.value = ''
  licenseFieldError.value = ''
  if (auth.authenticated) {
    router.replace(destino.value)
    return
  }
  if (auth.licenseChecked && auth.hasLicense && auth.licenseValid && !auth.offline) {
    nextTick(enfocarUsuario)
  }
})

onUnmounted(() => {
  clearTimeout(copyTimer)
  clearTimeout(shakeTimer)
})

watch(() => auth.loginError, val => {
  if (!val) return
  shake.value = false
  nextTick(() => { shake.value = true })
  clearTimeout(shakeTimer)
  shakeTimer = setTimeout(() => { shake.value = false }, 480)
})

function alEscribirUsuario() {
  usernameError.value = ''
  auth.loginError = ''
}

function alEscribirPassword() {
  passwordError.value = ''
  auth.loginError = ''
}

function alEscribirLicencia() {
  licenseFieldError.value = ''
  auth.licenseError = ''
}

async function doLogin() {
  if (auth.loggingIn) return
  usernameError.value = ''
  passwordError.value = ''
  const usuario = (auth.loginForm.username || '').trim()
  const clave = auth.loginForm.password || ''
  if (!usuario) usernameError.value = 'Ingresá tu usuario.'
  if (!clave) passwordError.value = 'Ingresá tu contraseña.'
  if (usernameError.value || passwordError.value) {
    if (usernameError.value) campoUsuario.value?.focus()
    else campoPassword.value?.focus()
    return
  }
  auth.loginForm.username = usuario
  const ok = await auth.handleLogin()
  if (ok) {
    toast.success(`Bienvenido, ${auth.currentUser?.nombre || usuario}`)
    router.push(destino.value)
  }
}

async function activarLicencia() {
  if (auth.activatingLicense) return
  auth.licenseError = ''
  if (!(auth.licenseKey || '').trim()) {
    licenseFieldError.value = 'Ingresá la clave de licencia.'
    return
  }
  licenseFieldError.value = ''
  await auth.activateLicense()
  if (!auth.licenseError) {
    await nextTick()
    enfocarUsuario()
  }
}

async function reintentarConexion() {
  if (reintentando.value) return
  reintentando.value = true
  try {
    await auth.revalidar()
    if (auth.authenticated) {
      router.replace(destino.value)
      return
    }
    if (!auth.offline) {
      toast.success('Conexión restablecida')
      await nextTick()
      enfocarUsuario()
    } else {
      toast.info('Seguimos sin conexión con el servidor')
    }
  } finally {
    reintentando.value = false
  }
}

async function copyMachineId() {
  if (!auth.machineId) return
  copyError.value = ''
  try {
    if (!navigator.clipboard?.writeText) throw new Error('Portapapeles no disponible')
    await navigator.clipboard.writeText(auth.machineId)
    copied.value = true
    clearTimeout(copyTimer)
    copyTimer = setTimeout(() => { copied.value = false }, 2200)
  } catch {
    copied.value = false
    copyError.value = 'No se pudo copiar. Seleccioná el ID y copialo a mano.'
  }
}
</script>

<template>
  <div class="login-bg pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
    <div class="login-grid absolute inset-0"></div>
    <span class="login-orb login-orb-a"></span>
    <span class="login-orb login-orb-b"></span>
    <span class="login-orb login-orb-c"></span>
    <div class="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_28%,rgba(2,6,23,0.92)_100%)]"></div>
  </div>

  <main class="dark relative z-10 w-full max-w-[980px]">
    <Transition
      enter-active-class="transition duration-700 ease-out-expo"
      enter-from-class="opacity-0 translate-y-8 scale-[0.96]"
      enter-to-class="opacity-100 translate-y-0 scale-100"
      appear
    >
      <section class="login-card relative grid overflow-hidden rounded-[28px] border border-white/10 bg-slate-900/70 shadow-[0_35px_90px_-25px_rgba(0,0,0,0.9)] backdrop-blur-2xl lg:grid-cols-[1.02fr_1fr]">
        <aside class="relative hidden flex-col justify-between overflow-hidden border-r border-white/10 bg-gradient-to-br from-brand-600/25 via-slate-950/40 to-slate-950/70 p-10 lg:flex">
          <div class="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-brand-500/25 blur-3xl"></div>
          <div class="pointer-events-none absolute -left-24 bottom-0 h-64 w-64 rounded-full bg-fuchsia-500/15 blur-3xl"></div>

          <div class="relative">
            <div class="flex items-center gap-3">
              <div class="relative">
                <span class="logo-halo absolute inset-0 rounded-2xl bg-brand-500/60 blur-lg"></span>
                <div class="relative flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-400 to-brand-700 text-xl text-white shadow-lg shadow-brand-900/50 ring-1 ring-white/20">
                  <i class="fa-solid fa-cubes-stacked"></i>
                </div>
              </div>
              <div>
                <p class="font-display text-lg font-bold leading-none text-white">Apex Mayorista</p>
                <p class="mt-1 text-[10px] font-semibold uppercase tracking-[0.32em] text-slate-400">Distribución</p>
              </div>
            </div>

            <p class="mt-14 font-display text-4xl font-bold leading-[1.08] text-white">
              Tu distribución,<br>
              <span class="bg-gradient-to-r from-brand-300 via-indigo-200 to-fuchsia-300 bg-clip-text text-transparent">en orden.</span>
            </p>
            <p class="mt-4 max-w-xs text-sm leading-relaxed text-slate-300">
              Preventa, Autoventa, reparto y caja en un solo lugar. Entrás y seguís despachando.
            </p>
          </div>

          <ul class="relative mt-12 space-y-3">
            <li v-for="f in rasgos" :key="f.texto" class="flex items-center gap-3 text-sm text-slate-200">
              <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-brand-300">
                <i :class="f.icono" class="text-xs"></i>
              </span>
              {{ f.texto }}
            </li>
          </ul>

          <div class="relative mt-12 flex items-center gap-2.5 text-xs font-medium text-slate-400">
            <span class="relative flex h-2 w-2">
              <span v-if="estado === 'login'" class="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75"></span>
              <span
                class="relative inline-flex h-2 w-2 rounded-full"
                :class="estado === 'login' ? 'bg-emerald-400' : (estado === 'cargando' ? 'bg-brand-400' : 'bg-amber-400')"
              ></span>
            </span>
            {{ estadoMarca }}
          </div>
        </aside>

        <div class="relative flex flex-col p-6 sm:p-10">
          <div class="mb-8 flex items-center gap-3 lg:hidden">
            <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-lg shadow-brand-900/40 ring-1 ring-white/20">
              <i class="fa-solid fa-cubes-stacked"></i>
            </div>
            <div>
              <p class="font-display text-base font-bold leading-none text-white">Apex Mayorista</p>
              <p class="mt-0.5 text-[9px] font-semibold uppercase tracking-[0.28em] text-slate-400">Distribución</p>
            </div>
          </div>

          <div class="mb-7">
            <span class="inline-flex items-center gap-2 rounded-full border border-brand-400/20 bg-brand-500/10 px-3 py-1 text-[10px] font-bold uppercase tracking-[0.2em] text-brand-200">
              <i :class="eyebrowIcono" class="text-[10px]"></i>{{ eyebrow }}
            </span>
            <h1 class="mt-4 font-display text-2xl font-bold leading-tight text-white sm:text-[28px]">{{ titulo }}</h1>
            <p class="mt-2 text-sm leading-relaxed" :class="licenciaVencida ? 'font-medium text-red-300' : 'text-slate-400'">
              {{ subtitulo }}
            </p>
          </div>

          <div
            v-if="auth.licenseOk"
            role="status"
            class="mb-5 flex items-start gap-3 rounded-2xl border border-emerald-400/25 bg-emerald-500/10 p-3.5"
          >
            <span class="pop-check flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-300">
              <i class="fa-solid fa-check text-sm"></i>
            </span>
            <div class="min-w-0">
              <p class="text-sm font-semibold text-emerald-200">{{ auth.licenseOk }}</p>
              <p class="text-xs text-emerald-300/80">Ya podés ingresar con tu usuario.</p>
            </div>
          </div>

          <Transition name="auth-swap" mode="out-in">
            <!-- Verificando licencia -->
            <div v-if="estado === 'cargando'" key="cargando" class="space-y-4 py-2">
              <div class="relative mx-auto h-14 w-14">
                <span class="absolute inset-0 rounded-full border-2 border-white/10"></span>
                <span class="absolute inset-0 animate-spin rounded-full border-2 border-transparent border-t-brand-400 border-r-brand-400/40"></span>
                <span class="absolute inset-0 flex items-center justify-center text-brand-300">
                  <i class="fa-solid fa-cubes-stacked"></i>
                </span>
              </div>
              <div class="skeleton h-11 rounded-xl opacity-60"></div>
              <div class="skeleton h-11 rounded-xl opacity-40"></div>
              <p class="text-center text-xs text-slate-400">Verificando licencia…</p>
            </div>

            <!-- Activar licencia -->
            <div v-else-if="estado === 'licencia'" key="licencia" class="space-y-5">
              <div v-if="auth.machineId" class="rounded-2xl border border-white/10 bg-white/[0.04] p-4 transition-colors duration-300 hover:border-white/20">
                <div class="flex items-center justify-between gap-3">
                  <div class="min-w-0">
                    <p class="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">ID de esta máquina</p>
                    <code class="mt-1.5 block select-all break-all font-mono-data text-[13px] font-semibold text-slate-100">{{ auth.machineId }}</code>
                  </div>
                  <button
                    type="button"
                    class="inline-flex min-h-[44px] shrink-0 items-center justify-center gap-2 rounded-xl border px-4 text-xs font-semibold transition-all duration-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400/60"
                    :class="copied
                      ? 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200'
                      : 'border-white/15 bg-white/5 text-slate-200 hover:border-brand-400/40 hover:bg-brand-500/10 hover:text-white'"
                    @click="copyMachineId"
                  >
                    <i class="fa-solid transition-transform duration-300" :class="copied ? 'fa-check scale-110' : 'fa-copy'"></i>
                    {{ copied ? 'Copiado' : 'Copiar ID' }}
                  </button>
                </div>
                <p class="mt-3 text-xs leading-relaxed text-slate-400">Enviá este ID a tu proveedor para recibir la clave.</p>
                <p v-if="copyError" role="alert" class="mt-2 text-xs font-medium text-red-300">{{ copyError }}</p>
                <span class="sr-only" role="status" aria-live="polite">{{ copied ? 'ID copiado al portapapeles' : '' }}</span>
              </div>

              <div class="group">
                <BaseInput
                  v-model="auth.licenseKey"
                  label="Clave de licencia"
                  placeholder="APX-XXXX-XXXX-XXXX"
                  size="lg"
                  required
                  :loading="auth.activatingLicense"
                  :error="licenseFieldError || auth.licenseError"
                  :input-attrs="{ autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false' }"
                  input-class="font-mono uppercase text-center tracking-wider"
                  @update:model-value="alEscribirLicencia"
                  @enter="activarLicencia"
                />
              </div>

              <BaseButton
                variant="primary"
                block
                size="lg"
                class="btn-ingresar !min-h-[48px]"
                :loading="auth.activatingLicense"
                :disabled="!claveLista"
                @click="activarLicencia"
              >
                <i class="fa-solid fa-key"></i>
                {{ auth.activatingLicense ? 'Activando…' : 'Activar licencia' }}
              </BaseButton>

              <p class="text-center text-xs leading-relaxed text-slate-400">
                ¿No tenés la clave? Pedísela a tu proveedor indicando el ID de máquina.
              </p>
            </div>

            <!-- Sin conexión -->
            <div v-else-if="estado === 'offline'" key="offline" class="space-y-5 text-center">
              <div class="relative mx-auto flex h-20 w-20 items-center justify-center">
                <span class="absolute inset-0 rounded-full bg-amber-400/10 animate-pulse"></span>
                <span class="absolute inset-2 rounded-full border border-amber-300/30"></span>
                <i class="fa-solid fa-wifi text-2xl text-amber-300"></i>
                <span class="absolute left-1/2 top-1/2 h-[2px] w-9 -translate-x-1/2 -translate-y-1/2 -rotate-45 rounded-full bg-amber-300"></span>
              </div>
              <div class="space-y-2">
                <p class="text-sm leading-relaxed text-slate-200">
                  Sin conexión con el servidor. Para ingresar con tu usuario y contraseña, primero tiene que volver la conexión.
                </p>
                <p class="text-xs leading-relaxed text-slate-400">
                  Si ya habías iniciado sesión en este equipo, la app entra sola con esa última sesión.
                  Cuando vuelva la conexión, podés reintentar.
                </p>
              </div>
              <BaseButton
                variant="secondary"
                block
                size="lg"
                class="!min-h-[48px] !border-white/10 !bg-white/5 !text-slate-100 hover:!bg-white/10"
                :loading="reintentando"
                @click="reintentarConexion"
              >
                <i class="fa-solid fa-arrows-rotate"></i>
                {{ reintentando ? 'Reintentando…' : 'Reintentar conexión' }}
              </BaseButton>
            </div>

            <!-- Ingreso -->
            <form v-else key="login" class="space-y-5" novalidate :class="{ 'animate-shake': shake }" @submit.prevent="doLogin">
              <BaseInput
                ref="campoUsuario"
                v-model="auth.loginForm.username"
                class="group"
                label="Usuario"
                placeholder="admin"
                size="lg"
                required
                :error="usernameError"
                :input-attrs="{ autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false' }"
                @update:model-value="alEscribirUsuario"
                @enter="campoPassword?.focus()"
              >
                <template #prefix>
                  <i class="fa-regular fa-user text-base text-slate-400 transition-all duration-300 group-focus-within:scale-110 group-focus-within:text-brand-300"></i>
                </template>
              </BaseInput>

              <div class="group relative">
                <BaseInput
                  ref="campoPassword"
                  v-model="auth.loginForm.password"
                  label="Contraseña"
                  :type="showPassword ? 'text' : 'password'"
                  placeholder="Tu contraseña"
                  size="lg"
                  required
                  :error="passwordError"
                  :input-attrs="{ autocomplete: 'current-password' }"
                  input-class="pr-12"
                  @update:model-value="alEscribirPassword"
                >
                  <template #prefix>
                    <i class="fa-solid fa-key text-sm text-slate-400 transition-all duration-300 group-focus-within:scale-110 group-focus-within:text-brand-300"></i>
                  </template>
                </BaseInput>
                <button
                  type="button"
                  class="absolute right-1.5 top-[24px] flex h-11 w-11 items-center justify-center rounded-lg transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400/60"
                  :class="showPassword ? 'text-brand-300' : 'text-slate-400 hover:text-white'"
                  :aria-label="showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'"
                  :aria-pressed="showPassword"
                  @click="showPassword = !showPassword"
                >
                  <i class="fa-solid transition-transform duration-300" :class="showPassword ? 'fa-eye-slash scale-110' : 'fa-eye'"></i>
                </button>
              </div>

              <div
                v-if="auth.loginError"
                role="alert"
                class="flex items-center gap-2.5 rounded-xl border border-red-400/25 bg-red-500/10 px-3.5 py-3 text-xs font-medium text-red-200"
              >
                <i class="fa-solid fa-triangle-exclamation text-red-300"></i>
                <span>{{ auth.loginError }}</span>
              </div>

              <BaseButton
                variant="primary"
                block
                size="lg"
                type="submit"
                class="btn-ingresar group !min-h-[48px]"
                :loading="auth.loggingIn"
              >
                <span>{{ auth.loggingIn ? 'Ingresando…' : 'Ingresar' }}</span>
                <i
                  class="fa-solid transition-transform duration-300"
                  :class="auth.loggingIn ? 'fa-circle-notch animate-spin' : 'fa-arrow-right group-hover:translate-x-1'"
                ></i>
              </BaseButton>

              <p class="text-center text-xs text-slate-400">
                Presioná
                <kbd class="mx-0.5 inline-flex items-center rounded-md border border-white/10 bg-white/[0.06] px-1.5 py-0.5 font-mono-data text-[11px] font-medium text-slate-200">Enter</kbd>
                para ingresar
              </p>

              <div class="flex items-start gap-2.5 rounded-xl border border-white/[0.07] bg-white/[0.03] px-3.5 py-3 text-xs leading-relaxed text-slate-400">
                <i class="fa-solid fa-circle-question mt-0.5 text-slate-400"></i>
                <span>¿No podés ingresar? Pedile a un administrador que revise tu usuario.</span>
              </div>
            </form>
          </Transition>

          <p class="mt-7 text-center text-[11px] tracking-wide text-slate-500">
            Apex Mayorista · Gestión mayorista
          </p>
        </div>
      </section>
    </Transition>
  </main>
</template>

<style scoped>
.login-bg {
  background: #05070f;
}
.login-grid {
  background-image:
    linear-gradient(rgba(148, 163, 184, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(148, 163, 184, 0.07) 1px, transparent 1px);
  background-size: 46px 46px;
  -webkit-mask-image: radial-gradient(ellipse 75% 65% at 50% 45%, #000 20%, transparent 78%);
  mask-image: radial-gradient(ellipse 75% 65% at 50% 45%, #000 20%, transparent 78%);
}
.login-orb {
  position: absolute;
  border-radius: 9999px;
  filter: blur(90px);
  opacity: 0.55;
  will-change: transform;
}
.login-orb-a {
  width: 430px;
  height: 430px;
  left: -130px;
  top: -150px;
  background: radial-gradient(circle, #4f46e5 0%, rgba(79, 70, 229, 0) 68%);
  animation: flotarA 16s ease-in-out infinite alternate;
}
.login-orb-b {
  width: 540px;
  height: 540px;
  right: -190px;
  bottom: -230px;
  background: radial-gradient(circle, #7c3aed 0%, rgba(124, 58, 237, 0) 68%);
  animation: flotarB 21s ease-in-out infinite alternate;
}
.login-orb-c {
  width: 330px;
  height: 330px;
  left: 46%;
  top: 56%;
  opacity: 0.28;
  background: radial-gradient(circle, #10b981 0%, rgba(16, 185, 129, 0) 68%);
  animation: flotarC 25s ease-in-out infinite alternate;
}
@keyframes flotarA {
  to { transform: translate3d(64px, 42px, 0) scale(1.08); }
}
@keyframes flotarB {
  to { transform: translate3d(-70px, -46px, 0) scale(1.06); }
}
@keyframes flotarC {
  to { transform: translate3d(48px, -56px, 0) scale(1.12); }
}

.login-card::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 1;
  border-radius: inherit;
  padding: 1px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.22), rgba(255, 255, 255, 0) 32%, rgba(129, 140, 248, 0.28) 100%);
  -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
  mask-composite: exclude;
  pointer-events: none;
}

.logo-halo {
  animation: halo 4.5s ease-in-out infinite;
}
@keyframes halo {
  0%, 100% { opacity: 0.45; transform: scale(1); }
  50% { opacity: 0.85; transform: scale(1.15); }
}

.auth-swap-enter-active,
.auth-swap-leave-active {
  transition: opacity 220ms cubic-bezier(0.16, 1, 0.3, 1), transform 260ms cubic-bezier(0.16, 1, 0.3, 1);
}
.auth-swap-enter-from {
  opacity: 0;
  transform: translateY(10px) scale(0.985);
}
.auth-swap-leave-to {
  opacity: 0;
  transform: translateY(-6px) scale(0.99);
}

.btn-ingresar {
  position: relative;
  background: linear-gradient(135deg, #4f46e5 0%, #6366f1 48%, #7c3aed 100%);
  box-shadow: 0 14px 32px -12px rgba(99, 102, 241, 0.75);
}
.btn-ingresar::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(105deg, transparent 35%, rgba(255, 255, 255, 0.28) 50%, transparent 65%);
  transform: translateX(-130%);
  transition: transform 700ms cubic-bezier(0.16, 1, 0.3, 1);
  pointer-events: none;
}
.btn-ingresar:hover::after {
  transform: translateX(130%);
}
.btn-ingresar:hover {
  box-shadow: 0 18px 40px -12px rgba(99, 102, 241, 0.9);
}

.animate-shake {
  animation: sacudida 460ms cubic-bezier(0.36, 0.07, 0.19, 0.97);
}
@keyframes sacudida {
  10%, 90% { transform: translateX(-2px); }
  20%, 80% { transform: translateX(4px); }
  30%, 50%, 70% { transform: translateX(-6px); }
  40%, 60% { transform: translateX(6px); }
}

.pop-check {
  animation: popCheck 420ms cubic-bezier(0.34, 1.56, 0.64, 1);
}
@keyframes popCheck {
  0% { transform: scale(0); opacity: 0; }
  70% { transform: scale(1.15); }
  100% { transform: scale(1); opacity: 1; }
}

@media (prefers-reduced-motion: reduce) {
  .login-orb,
  .logo-halo,
  .pop-check,
  .animate-shake {
    animation: none !important;
  }
  .btn-ingresar::after {
    display: none;
  }
}
</style>
