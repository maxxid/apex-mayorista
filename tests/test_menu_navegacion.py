"""Orden y agrupación del menú principal (sidebar / hamburguesa mobile).

El menú sigue el flujo de trabajo del mayorista y no una lista plana: primero
lo comercial y el reparto, después catálogo/stock, caja y al final la
administración del sistema. Los links ocultos del MVP se filtran al renderizar
pero siguen declarados para poder reactivarlos sin tocar el menú.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NAV = RAIZ / "frontend" / "src" / "config" / "navegacion.js"
SIDEBAR = RAIZ / "frontend" / "src" / "components" / "layout" / "TheSidebar.vue"

# Visibles hoy (POS_HABILITADO=false y HIDDEN_MVP_LINKS), por sección y en orden.
GRUPOS_ESPERADOS = [
    ("Comercial", ["/autoventa", "/pedidos/nuevo", "/despacho", "/pipeline", "/pedidos/colgados", "/clientes", "/mapa"]),
    ("Reparto", ["/repartos", "/hoja-ruta", "/zonas"]),
    ("Catálogo y stock", ["/products", "/grupos-bulto", "/listas-precios", "/compras", "/proveedores"]),
    ("Caja y facturación", ["/caja", "/ventas", "/facturacion"]),
    ("Administración", ["/reportes", "/usuarios", "/backups", "/auditoria", "/licencias", "/ajustes"]),
]


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def _bloques():
    t = _texto(NAV)
    cuerpo = t.split("export const DEFAULT_BLOCKS = [", 1)[1].split("\n]", 1)[0]
    bloques = []
    for linea in cuerpo.splitlines():
        m = re.search(r"type:\s*'(\w+)'", linea)
        if not m:
            continue
        tipo = m.group(1)
        if tipo == "link":
            bloques.append(("link", re.search(r"to:\s*'([^']+)'", linea).group(1)))
        elif tipo == "subtitle":
            bloques.append(("subtitle", re.search(r"text:\s*'([^']+)'", linea).group(1)))
        elif tipo == "separator":
            bloques.append(("separator", None))
    return bloques


def _link_meta():
    t = _texto(NAV)
    cuerpo = t.split("export const LINK_META = {", 1)[1].split("\n}", 1)[0]
    return dict(re.findall(r"'(/[^']+)':\s*\{([^}]*)\}", cuerpo))


def _ocultos():
    t = _texto(NAV)
    cuerpo = t.split("export const HIDDEN_MVP_LINKS = [", 1)[1].split("\n]", 1)[0]
    return set(re.findall(r"'(/[^']+)'", cuerpo))


def test_dashboard_primero_y_secciones_en_orden():
    bloques = _bloques()
    assert bloques[0] == ("link", "/dashboard")
    assert bloques[1] == ("link", "/pos"), "el POS debe seguir listo para reactivar el flag"
    subtitulos = [valor for tipo, valor in bloques if tipo == "subtitle"]
    assert subtitulos == [nombre for nombre, _ in GRUPOS_ESPERADOS] + ["Vista Móvil"]
    assert "Gestión" not in subtitulos


def test_cada_seccion_tiene_los_links_visibles_en_orden():
    ocultos = _ocultos()
    assert {"/pos", "/calendario", "/recategorizar", "/etiquetas-precios", "/precios-online",
            "/cobrar", "/cargar-mercaderia", "/control-stock", "/sectores"} <= ocultos

    grupos = {}
    actual = None
    for tipo, valor in _bloques():
        if tipo == "subtitle":
            actual = valor
            grupos[actual] = []
        elif tipo == "link" and actual and valor not in ocultos:
            grupos[actual].append(valor)

    for nombre, links in GRUPOS_ESPERADOS:
        assert grupos[nombre] == links, f"sección {nombre} fuera de orden"


def test_todos_los_links_declarados_una_sola_vez():
    meta = set(_link_meta())
    links = [valor for tipo, valor in _bloques() if tipo == "link"]
    assert len(links) == len(set(links)), "hay links repetidos en el menú"
    assert set(links) == meta, "LINK_META y DEFAULT_BLOCKS se desincronizaron"


def test_lo_operativo_no_queda_atenuado():
    meta = _link_meta()
    for to in ("/pedidos/colgados", "/zonas", "/listas-precios", "/facturacion", "/reportes"):
        assert "muted: true" not in meta[to], f"{to} es operativo y no debe verse apagado"
    for to in ("/backups", "/usuarios", "/licencias", "/ajustes", "/auditoria"):
        assert "muted: true" in meta[to]


def test_los_subtitulos_respiran_en_el_sidebar():
    sidebar = _texto(SIDEBAR)
    assert "px-2 pt-3 pb-1 text-[10px] font-semibold text-slate-500 uppercase tracking-widest" in sidebar
