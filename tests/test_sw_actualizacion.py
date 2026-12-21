"""Service worker: la versión nueva espera y se avisa con un botón en vez de
recargar la app sola a los pocos segundos de abrirla."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SW = RAIZ / "frontend" / "public" / "sw.js"
APP = RAIZ / "frontend" / "src" / "App.vue"
INDEX = RAIZ / "frontend" / "index.html"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_sw_no_toma_el_control_solo_al_instalarse():
    t = _texto(SW)
    assert "\ufffd" not in t
    inicio = t.index("addEventListener('install'")
    fin = t.index("})", inicio)
    bloque_install = t[inicio:fin]
    assert "self.skipWaiting()" not in bloque_install
    # El botón "Actualizar" de la app sigue pudiendo activarlo a pedido.
    assert "if (event.data === 'SKIP_WAITING') self.skipWaiting()" in t


def test_app_avisa_version_nueva_sin_recargar_sola():
    t = _texto(APP)
    assert "\ufffd" not in t
    assert "window.location.reload()" in t
    # El reload ya no está colgado directo de controllerchange: solo si la
    # persona tocó "Actualizar" (o como red de seguridad del pedido).
    assert "function onControllerChange" not in t
    assert "onControllerChange()" not in t
    assert "const swUpdateDisponible = ref(false)" in t
    assert "function mostrarAvisoActualizacion()" in t
    assert "function aplicarActualizacion()" in t
    assert "function descartarActualizacion()" in t
    assert "waiting.postMessage('SKIP_WAITING')" in t
    assert "recargandoPorActualizacion" in t
    assert "reg.addEventListener('updatefound'" in t
    assert "nuevo.state === 'installed'" in t
    assert "swRegistro.update().catch(() => {})" in t
    assert "Nueva versión disponible" in t
    assert ">Actualizar</button>" in t
    assert 'aria-label="Descartar aviso de actualización"' in t
    assert "revisarActualizacionSw()" in t
    assert "configurarServiceWorker()" in t


def test_index_registra_sw_sin_cache_http():
    t = _texto(INDEX)
    assert "navigator.serviceWorker.register('/app/sw.js', { updateViaCache: 'none' })" in t
