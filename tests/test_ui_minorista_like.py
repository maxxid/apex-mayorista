"""UI alineada con Apex Minorista.

- Movimiento compartido (ventanas, filas, datos) y respeto por reducir movimiento.
- Tabla/ventana/inputs modernizados, diálogo de confirmación propio en vez de confirm().
- Login rediseñado y arranque sin parpadeo de login adentro de la app.
- Marca/ícono del sidebar y header sin el viejo simulador.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "frontend" / "src"
VISTAS = SRC / "views"
UI = SRC / "components" / "ui"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def test_movimiento_compartido_en_main_css():
    t = _texto(SRC / "assets" / "main.css")
    assert ".ventana-enter-active" in t
    assert ".ventana-panel" in t
    assert ".fila-enter-active" in t
    assert ".fila-move" in t
    assert ".datos-listos" in t
    assert "prefers-reduced-motion: reduce" in t


def test_confirm_dialog_propio_montado_y_sin_confirm_nativo():
    for nombre in ("ConfirmDialog.vue",):
        assert (UI / nombre).exists()
    assert (SRC / "composables" / "useConfirmar.js").exists()
    assert (SRC / "composables" / "pilaModales.js").exists()
    app = _texto(SRC / "App.vue")
    assert "import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'" in app
    assert "<ConfirmDialog />" in app

    # En las vistas ya no queda ningún confirm() del navegador (ignorando comentarios).
    for archivo in VISTAS.glob("*.vue"):
        texto = _texto(archivo)
        texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)
        texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
        for i, linea in enumerate(texto.splitlines(), 1):
            codigo = linea.split("//", 1)[0]
            assert not re.search(r"(?<![\w.])confirm\s*\(", codigo), f"{archivo.name}:{i}: {linea.strip()}"


def test_piezas_compartidas_modernizadas():
    tabla = _texto(UI / "BaseTable.vue")
    assert "TransitionGroup" in tabla
    assert "filtrado:" in tabla and "error:" in tabla
    assert "reintentar" in tabla and "limpiar-filtros" in tabla
    assert "dense:" in tabla  # se conserva compatibilidad con ProductsView

    modal = _texto(UI / "BaseModal.vue")
    assert "pilaModales" in modal and "ventana-panel" in modal
    assert "fullMobile" in modal and "hideFooter" in modal

    inp = _texto(UI / "BaseInput.vue")
    assert "inputAttrs" in inp and "focusEnd" in inp
    assert '<slot name="hint">{{ hint }}</slot>' in inp

    sel = _texto(UI / "BaseSelect.vue")
    assert "ariaLabel" in sel and '<slot name="hint">{{ hint }}</slot>' in sel

    anim = _texto(UI / "AnimatedNumber.vue")
    assert "prefers-reduced-motion" in anim and "onUnmounted" in anim

    toast = _texto(SRC / "components" / "layout" / "ToastContainer.vue")
    assert "toast.action" in toast
    assert "action: options.action" in _texto(SRC / "stores" / "toasts.js")


def test_login_y_arranque_sin_parpadeo():
    login = _texto(VISTAS / "LoginView.vue")
    assert "login-bg" in login and "login-card" in login
    assert "Apex Mayorista" in login
    assert 'placeholder="usuario"' in login and 'placeholder="admin"' not in login
    assert "auth.offline" in login
    assert "Sin conexión con el servidor" in login
    assert "activatingLicense" in login

    auth = _texto(SRC / "stores" / "auth.js")
    assert "activatingLicense" in auth
    assert "function ensureInitialized()" in auth
    assert "tienePermiso" in auth  # no se pierde el permiso especial mayorista

    router = _texto(SRC / "router" / "index.js")
    assert "await auth.ensureInitialized()" in router
    assert "setTimeout(() => { pageLoading.value = true }, 150)" in router

    app = _texto(SRC / "App.vue")
    assert "await auth.ensureInitialized()" in app
    assert "await router.isReady()" in app
    assert "rutasListas" in app and "transicionPagina" in app
    assert "TRANSICION_OPACIDAD" in app
    assert 'class="contents"' in app
    # No se rompe el aviso de actualización del service worker.
    assert "mostrarAvisoActualizacion" in app and "SKIP_WAITING" in app


def test_marca_sidebar_header_e_index():
    sidebar = _texto(SRC / "components" / "layout" / "TheSidebar.vue")
    assert "from-brand-500 to-brand-700" in sidebar
    assert "fa-cubes-stacked" in sidebar
    assert "Apex Mayorista" in sidebar

    header = _texto(SRC / "components" / "layout" / "TheHeader.vue")
    assert ">Simulador<" not in header and ">API Real<" not in header
    assert "pipeline: 'Pipeline'" in header
    assert "autoventa: 'Autoventa'" in header
    # En mobile el título cede espacio y los iconos de la derecha no se achican.
    assert "min-w-0 flex-1" in header
    assert "flex shrink-0 items-center gap-1.5 sm:gap-4" in header
    campana = _texto(SRC / "components" / "layout" / "NotificationBell.vue")
    assert 'class="relative shrink-0"' in campana
    assert "w-9 h-9 shrink-0" in campana
    assert "fixed left-3 right-3 top-[4.5rem] sm:absolute" in campana

    index = _texto(RAIZ / "frontend" / "index.html")
    assert 'name="theme-color" content="#059669"' in index
    # Se mantiene el registro sin caché HTTP del service worker.
    assert "updateViaCache: 'none'" in index
