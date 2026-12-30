"""Mapa de clientes: quién entra y las dos cosas que se rompen sin avisar."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
VISTA = (SRC / "views" / "MapaClientesView.vue").read_text(encoding="utf-8")


def _roles(texto, patron):
    return re.findall(r"'(\w+)'", re.search(patron, texto).group(1))


def test_menu_y_ruta_dejan_entrar_a_los_mismos_roles():
    router = (SRC / "router" / "index.js").read_text(encoding="utf-8")
    menu = (SRC / "config" / "navegacion.js").read_text(encoding="utf-8")
    ruta = _roles(router, r"path: '/mapa'.*?roles: \[([^\]]*)\]")
    assert ruta == _roles(menu, r"'/mapa': \{.*?roles: \[([^\]]*)\]")
    assert ruta == ["admin", "encargado", "preventista"]


def test_tocar_un_cliente_no_cierra_su_ficha():
    # El mapa cierra la ficha al tocarlo: el clic del punto no puede llegarle.
    assert "bubblingMouseEvents: false" in VISTA


def test_el_nombre_del_cliente_no_se_interpreta_como_html():
    assert "etiqueta.textContent = c.nombre" in VISTA
    assert "v-html" not in VISTA


def test_se_acredita_a_openstreetmap():
    assert "openstreetmap.org/copyright" in VISTA
