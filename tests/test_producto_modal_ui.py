"""Contrato del rediseño del modal de producto (Productos)."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VISTA = RAIZ / "frontend" / "src" / "views" / "ProductsView.vue"
BASE_INPUT = RAIZ / "frontend" / "src" / "components" / "ui" / "BaseInput.vue"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_modal_edicion_usa_tamano_amplio_y_tabs():
    t = _texto(VISTA)
    assert 'size="3xl" :padding="false"' in t
    assert "activeTab === 'proveedores'" in t
    assert "activeTab === 'lotes'" in t
    assert "<ProductoProveedoresManager" in t
    assert "<ProductoLotesManager" in t


def test_precio_bulto_es_total_con_ayuda_por_unidad():
    t = _texto(VISTA)
    assert 'label="Precio del bulto (total)"' in t
    assert "Cargá el precio del <strong>bulto completo</strong>" in t
    assert "precioBultoUnidad" in t
    assert "precioBultoSugerido" in t
    assert "por unidad." in t


def test_base_input_expone_slot_hint():
    t = _texto(BASE_INPUT)
    assert '<slot name="hint">{{ hint }}</slot>' in t
    assert "$slots.hint" in t
