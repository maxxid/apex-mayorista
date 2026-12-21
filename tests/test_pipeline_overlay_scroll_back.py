"""Pipeline: el detalle bloquea el scroll de fondo y el botón atrás de Android
cierra el overlay (detalle o modal de arriba) en vez de irse de la pantalla."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VISTA = RAIZ / "frontend" / "src" / "views" / "PipelineView.vue"


def _texto():
    t = VISTA.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_detalle_y_modales_bloquean_el_scroll_de_fondo():
    t = _texto()
    assert "import { useScrollLock } from '@/composables/useScrollLock'" in t
    assert "const overlayAbierto = computed(() =>" in t
    for flag in ("showDetalle.value", "showWarnings.value", "showAnular.value",
                 "showDescartarLote.value", "showResultadoLote.value"):
        assert flag in t
    assert "useScrollLock(overlayAbierto)" in t
    # El panel de detalle conserva su propio scroll y no encadena al fondo.
    assert "flex-1 overflow-y-auto overscroll-contain p-4 space-y-4" in t


def test_boton_atras_cierra_overlay_con_historial():
    t = _texto()
    assert "const OVERLAY_ESTADO = '__pipelineOverlay'" in t
    assert "const pilaOverlays = []" in t
    assert "window.history.pushState(" in t
    assert "window.history.back()" in t
    assert "window.addEventListener('popstate', onPopStatePipeline)" in t
    assert "window.removeEventListener('popstate', onPopStatePipeline)" in t
    assert "function onPopStatePipeline()" in t
    assert "function cerrarOverlayUI(nombre)" in t
    assert "function cerrarOverlaysParaNavegar()" in t
    assert "{ flush: 'sync' }" in t
    assert "ignorarPopstate" in t
    assert "cerrandoDesdeAtras" in t
    # Si se navega a Hoja de Ruta, la entrada del overlay se reemplaza para que
    # "atrás" vuelva a Pipeline y no a un detalle fantasma.
    assert "const conEntradaOverlay = pilaOverlays.length > 0" in t
    assert "if (conEntradaOverlay) router.replace('/hoja-ruta')" in t
    assert "else router.push('/hoja-ruta')" in t
    assert "window.history.replaceState(estado, '')" in t
