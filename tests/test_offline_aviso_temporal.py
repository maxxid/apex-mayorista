"""Aviso superior de sin conexión: se muestra 3 segundos y se va para no tapar
el encabezado; los avisos con acciones pendientes siguen quedando visibles."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
INDICADOR = RAIZ / "frontend" / "src" / "components" / "layout" / "OfflineIndicator.vue"


def _texto():
    t = INDICADOR.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_aviso_superior_se_oculta_a_los_tres_segundos():
    t = _texto()
    assert "const AVISO_MS = 3000" in t
    assert "const avisoVisible = ref(false)" in t
    assert "v-if=\"showIndicator && avisoVisible\"" in t
    assert "setTimeout(() => {" in t
    assert "avisoVisible.value = false" in t
    assert "clearTimeout(ocultarTimer)" in t
    assert "watch([showIndicator, autoOcultar]" in t
    assert "{ immediate: true }" in t


def test_solo_se_oculta_solo_lo_informativo_y_no_lo_que_tiene_acciones():
    t = _texto()
    assert "isOffline.value || (!pendingSalesCount.value && !pendingCajaCount.value && !ventaRechazada.value && !pedidosStore.pendientesCount)" in t
    assert "avisoVisible.value = true" in t
    # Mientras siga sin conexión y cambie el contador, no se vuelve a mostrar.
    assert "if (!mostrarAntes || autoAntes === false) mostrarAvisoTemporal()" in t
