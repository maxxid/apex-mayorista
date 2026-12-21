"""Autoventa: el botón atrás de Android cierra el sheet/modal de arriba
(carrito, clientes, ficha y sub-sheets, filtros, éxito, etc.) en vez de
salirse de la pantalla."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPOSABLE = RAIZ / "frontend" / "src" / "composables" / "useOverlayHistory.js"
VISTA = RAIZ / "frontend" / "src" / "views" / "AutoventaView.vue"
FICHA = RAIZ / "frontend" / "src" / "components" / "autoventa" / "ClientInfoSheet.vue"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_composable_comparte_pila_e_historial_entre_componentes():
    t = _texto(COMPOSABLE)
    assert "const OVERLAY_KEY = '__overlayHist'" in t
    assert "const pila = []" in t
    assert "export function useOverlayHistory(fuente)" in t
    assert "window.addEventListener('popstate', onPopState)" in t
    assert "window.history.pushState(" in t
    assert "window.history.back()" in t
    assert "queueMicrotask(() => {" in t
    assert "ignorarPop" in t
    assert "{ flush: 'sync', immediate: true }" in t
    assert "onUnmounted(() => {" in t
    assert "delete copia[OVERLAY_KEY]" in t
    # Cierra el overlay de arriba (el último abierto) con su callback.
    assert "const entrada = pila.pop()" in t
    assert "entrada.cerrar()" in t
    # Al desmontar por navegación no llama history.back() (no pelea con el router).
    assert "limpiarMarcaEstado()" in t


def test_autoventa_registra_todos_sus_sheets_y_modales():
    t = _texto(VISTA)
    assert "import { useOverlayHistory } from '@/composables/useOverlayHistory'" in t
    assert "useOverlayHistory(() => [" in t
    for key in ("carrito", "clientes", "filtros", "info", "noCompra", "impresora",
                "offline", "caja", "cobrarSaldo", "exito", "ticket",
                "stockConfirm", "reintentar"):
        assert f"key: '{key}'" in t
    assert "cerrar: () => cerrarFiltros()" in t
    assert "cerrar: () => { nuevaVenta() }" in t
    assert "cerrar: () => volverDelStock()" in t
    assert "cerrar: () => cancelarReintento()" in t
    assert "if (!registrandoNoCompra.value) showNoCompra.value = false" in t


def test_ficha_del_cliente_registra_sus_subsheets():
    t = _texto(FICHA)
    assert "import { useOverlayHistory } from '@/composables/useOverlayHistory'" in t
    assert "useOverlayHistory(() => [" in t
    for key in ("info-direccion", "info-cuenta", "info-editar", "info-historial"):
        assert f"key: '{key}'" in t
    for flag in ("showDireccion.value = false", "showCuenta.value = false",
                 "showEditar.value = false", "showHistorial.value = false"):
        assert flag in t
