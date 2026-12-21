import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '@/services/api'
import { useAuthStore } from '@/stores/auth'

// Preferencias de interfaz por usuario. La fuente de verdad es la cuenta
// (`/api/auth/preferencias`); localStorage es solo caché por username para
// arrancar rápido y seguir funcionando en la calle sin conexión.
const PREFIX = 'apex-user-prefs-'
const DEFAULTS = { autoventa_vista: 'grilla' }
const VISTAS = ['grilla', 'lista']

function _clave(username) { return `${PREFIX}${username}` }
function _online() { return typeof navigator === 'undefined' || navigator.onLine !== false }

function _leerLocal(username) {
  if (!username) return null
  try {
    const raw = JSON.parse(localStorage.getItem(_clave(username)) || 'null')
    return raw && typeof raw === 'object' ? raw : null
  } catch { return null }
}

function _guardarLocal(username, datos) {
  if (!username) return
  try { localStorage.setItem(_clave(username), JSON.stringify(datos)) } catch { /* sin cuota */ }
}

function _normalizar(datos) {
  const out = { ...DEFAULTS }
  if (datos && typeof datos === 'object' && !Array.isArray(datos)) {
    for (const [k, v] of Object.entries(datos)) out[k] = v
  }
  if (!VISTAS.includes(out.autoventa_vista)) out.autoventa_vista = DEFAULTS.autoventa_vista
  return out
}

export const useUserPreferencesStore = defineStore('userPreferences', () => {
  const auth = useAuthStore()
  const _usuario = () => auth.currentUser?.username || ''
  const prefs = ref(_normalizar(_leerLocal(_usuario())?.valores))
  let guardando = Promise.resolve()
  let cambios = 0

  async function cargar() {
    const username = _usuario()
    if (!username) {
      prefs.value = { ...DEFAULTS }
      return prefs.value
    }
    const local = _leerLocal(username)
    prefs.value = _normalizar(local?.valores)
    const version = cambios

    // Si hay un cambio hecho sin conexión, se empuja antes de leer el servidor.
    if (local?.pendiente) {
      if (!_online()) return prefs.value
      try {
        const resp = await api.put('/api/auth/preferencias', {
          preferencias: { autoventa_vista: prefs.value.autoventa_vista },
        })
        if (_usuario() !== username || cambios !== version) return prefs.value
        prefs.value = _normalizar({ ...prefs.value, ...resp, autoventa_vista: prefs.value.autoventa_vista })
        _guardarLocal(username, { valores: { ...prefs.value }, pendiente: false })
      } catch { /* seguirá pendiente en la copia local */ }
      return prefs.value
    }

    if (!_online()) return prefs.value
    try {
      const resp = await api.get('/api/auth/preferencias')
      // Si el usuario tocó el botón mientras cargaba, su elección manda.
      if (_usuario() !== username || cambios !== version) return prefs.value
      prefs.value = _normalizar(resp)
      _guardarLocal(username, { valores: { ...prefs.value }, pendiente: false })
    } catch { /* sin red o servidor caído: vale la copia local */ }
    return prefs.value
  }

  function _encolarGuardado(username, clave) {
    guardando = guardando.then(async () => {
      if (_usuario() !== username || !_online()) return
      const valor = prefs.value[clave]
      try {
        const resp = await api.put('/api/auth/preferencias', { preferencias: { [clave]: valor } })
        if (_usuario() !== username) return
        // Solo confirmamos si el usuario no volvió a cambiar la preferencia
        // mientras el PUT estaba en vuelo.
        if (prefs.value[clave] === valor) {
          prefs.value = _normalizar({ ...prefs.value, ...resp, [clave]: prefs.value[clave] })
          _guardarLocal(username, { valores: { ...prefs.value }, pendiente: false })
        }
      } catch { /* queda pendiente en la copia local para el próximo cargar */ }
    })
    return guardando
  }

  async function set(clave, valor) {
    cambios += 1
    prefs.value = _normalizar({ ...prefs.value, [clave]: valor })
    const username = _usuario()
    if (!username) return prefs.value
    _guardarLocal(username, { valores: { ...prefs.value }, pendiente: true })
    if (!_online()) return prefs.value
    await _encolarGuardado(username, clave)
    return prefs.value
  }

  async function setVistaAutoventa(vista) {
    return set('autoventa_vista', vista === 'lista' ? 'lista' : 'grilla')
  }

  return { prefs, cargar, set, setVistaAutoventa }
})
