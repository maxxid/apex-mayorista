/**
 * Almacenamiento local para el modo offline de Autoventa.
 *
 * Usa IndexedDB (catálogos grandes) y cae a localStorage si el navegador no
 * lo soporta o la operación falla. Las claves son strings; los valores JSON.
 */

const DB_NAME = 'apex-autoventa-offline'
const DB_VERSION = 1
const STORE = 'kv'
const LS_PREFIX = 'apex-autoventa-offline:'

let dbPromise = null

function _tieneIdb() {
  try { return typeof indexedDB !== 'undefined' && indexedDB !== null } catch { return false }
}

function _open() {
  if (!_tieneIdb()) return Promise.reject(new Error('IndexedDB no disponible'))
  if (dbPromise) return dbPromise
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE)
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return dbPromise
}

function _lsGet(key) {
  try {
    const raw = localStorage.getItem(LS_PREFIX + key)
    return raw ? JSON.parse(raw) : undefined
  } catch { return undefined }
}

function _lsSet(key, value) {
  try { localStorage.setItem(LS_PREFIX + key, JSON.stringify(value)) } catch { /* cuota */ }
}

export async function offlineSet(key, value) {
  try {
    const db = await _open()
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite')
      tx.objectStore(STORE).put(value, key)
      tx.oncomplete = resolve
      tx.onerror = () => reject(tx.error)
    })
  } catch {
    _lsSet(key, value)
  }
}

export async function offlineGet(key) {
  try {
    const db = await _open()
    const value = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly')
      const req = tx.objectStore(STORE).get(key)
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => reject(req.error)
    })
    if (value !== undefined) return value
  } catch { /* fallback */ }
  return _lsGet(key)
}

export async function offlineDel(key) {
  try {
    const db = await _open()
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite')
      tx.objectStore(STORE).delete(key)
      tx.oncomplete = resolve
      tx.onerror = () => reject(tx.error)
    })
  } catch { /* noop */ }
  try { localStorage.removeItem(LS_PREFIX + key) } catch { /* noop */ }
}
