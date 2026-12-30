"""Identidad de color: verde para Apex Mayorista, morado/indigo para Minorista.

El verde es el del ícono PWA actual (#059669, emerald-600). La paleta `brand`
de Tailwind alimenta botones, navegación activa, foco, toggles y badges; los
pocos colores hardcodeados de marca (login, CSS base y theme-color) siguen el
mismo verde. Los colores semánticos de categorías/medios de pago no se tocan.
"""

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend"
TAILWIND = FRONT / "tailwind.config.js"
MAIN_CSS = FRONT / "src" / "assets" / "main.css"
LOGIN = FRONT / "src" / "views" / "LoginView.vue"
INDEX = FRONT / "index.html"
MANIFEST = FRONT / "public" / "manifest.json"
ICONOS = FRONT / "generate-icons.cjs"
SIDEBAR = FRONT / "src" / "components" / "layout" / "TheSidebar.vue"
HELP = FRONT / "src" / "components" / "layout" / "HelpModal.vue"

MORADOS_HEX = (
    "#6366f1", "#4f46e5", "#4338ca", "#3730a3", "#312e81", "#1e1b4b",
    "#818cf8", "#a5b4fc", "#c7d2fe", "#e0e7ff", "#eef2ff", "#f5f3ff",
    "#7c3aed", "#6d28d9", "#5b21b6", "#8b5cf6",
)


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def test_brand_es_el_verde_del_icono():
    tw = _texto(TAILWIND)
    assert "Verde del ícono de Apex Mayorista (#059669, emerald-600)" in tw
    assert "500: '#10b981'" in tw
    assert "600: '#059669'" in tw
    assert "700: '#047857'" in tw
    assert "900: '#064e3b'" in tw
    for morado in MORADOS_HEX:
        assert morado not in tw, f"quedó morado de marca en tailwind.config.js: {morado}"
    assert "rgba(99, 102, 241" not in tw
    assert "rgba(16, 185, 129, 0.16)" in tw


def test_icono_manifiesto_y_theme_color_verdes():
    assert "const FONDO = [5, 150, 105]; // emerald-600 #059669" in _texto(ICONOS)
    manifest = json.loads(_texto(MANIFEST))
    assert manifest["theme_color"] == "#059669"
    assert manifest["background_color"] == "#064e3b"
    index = _texto(INDEX)
    assert '<meta name="theme-color" content="#059669" media="(prefers-color-scheme: light)">' in index
    assert "#6366f1" not in index


def test_main_css_sin_morado_en_tokens_de_marca():
    css = _texto(MAIN_CSS)
    assert "--bg-active: #ecfdf5;" in css
    assert "--border-focus: #059669;" in css
    assert "--border-focus: #34d399;" in css
    assert "rgba(5, 150, 105, 0.35)" in css
    for morado in ("#6366f1", "#4f46e5", "#4338ca", "#7c3aed", "#818cf8", "#eef2ff", "#312e81",
                   "99, 102, 241", "129, 140, 248", "124, 58, 237"):
        assert morado not in css, f"quedó morado en main.css: {morado}"


def test_login_verde_sin_indigo_ni_fucsia():
    login = _texto(LOGIN)
    assert "from-brand-300 via-emerald-200 to-teal-300" in login
    assert "bg-teal-500/15" in login
    assert "radial-gradient(circle, #059669 0%, rgba(5, 150, 105, 0) 68%)" in login
    assert "linear-gradient(135deg, #10b981 0%, #059669 48%, #047857 100%)" in login
    assert "rgba(52, 211, 153, 0.28)" in login
    for prohibido in ("indigo", "fuchsia", "violet", "#4f46e5", "#7c3aed", "rgba(99, 102, 241"):
        assert prohibido not in login, f"quedó morado en LoginView: {prohibido}"


def test_sidebar_y_ayuda_usan_brand():
    sidebar = _texto(SIDEBAR)
    assert "from-brand-500 to-brand-700" in sidebar
    assert "fa-cubes-stacked" in sidebar
    help_modal = _texto(HELP)
    assert "bg-brand-50 dark:bg-brand-900/20 border border-brand-100 dark:border-brand-800" in help_modal
    assert "text-indigo-" not in help_modal
