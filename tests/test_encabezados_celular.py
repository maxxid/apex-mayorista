"""En el celular, los botones del encabezado de cada pantalla no se cortan."""
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "frontend/src"
VISTAS = [
    "Auditoria", "Backups", "Caja", "Clientes", "Compras", "Facturacion",
    "Licencias", "Products", "Proveedores", "Reportes", "Usuarios", "Ventas",
]


@pytest.mark.parametrize("vista", VISTAS)
def test_usa_el_encabezado_compartido(vista):
    codigo = (SRC / f"views/{vista}View.vue").read_text(encoding="utf-8")
    assert codigo.count('class="encabezado-vista"') == 1


def test_los_botones_pasan_de_fila():
    css = (SRC / "assets/main.css").read_text(encoding="utf-8")
    acciones = css.split(".encabezado-acciones {")[1].split("}")[0]
    assert "flex-wrap" in acciones
