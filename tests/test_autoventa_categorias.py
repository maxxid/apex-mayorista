"""Las solapas de categorías de Autoventa ocultan las categorías sin productos activos."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _texto(rel):
    return (RAIZ / rel).read_text(encoding="utf-8")


def test_solapas_filtran_categorias_vacias():
    texto = _texto("frontend/src/views/AutoventaView.vue")
    bloque = texto[texto.index("const secciones = computed"):texto.index("const categoriaActivaLabel")]
    assert "Number(c.cantidad_productos || 0) <= 0" in bloque
    assert "continue" in bloque


def test_productos_en_solapas_y_busqueda_en_todo_el_catalogo():
    vista = _texto("frontend/src/views/AutoventaView.vue")
    assert "buscando ? 'div' : ProductosPorCategoria" in vista
    store = _texto("frontend/src/stores/autoventa.js")
    filtro = store[store.index("function _categoriaFiltro"):store.index("function _anotarCompleto")]
    assert "busqueda.value.trim() ||" in filtro
    assert store.count("_categoriaFiltro()") == 4


def test_respuesta_vieja_no_pisa_la_solapa_abierta():
    store = _texto("frontend/src/stores/autoventa.js")
    assert "const turno = ++pedidoCatalogo" in store
    assert store.count("turno !== pedidoCatalogo") == 3


def test_backend_cuenta_solo_productos_activos():
    texto = _texto("app/routers/categorias.py")
    assert "sum(1 for p in cat.productos if p.activo)" in texto
    assert "cat.cantidad_productos = len(cat.productos)" not in texto


def test_offline_calcula_cantidad_real_por_categoria():
    texto = _texto("frontend/src/stores/autoventa.js")
    assert "mapa.get(p.categoria_id).cantidad_productos += 1" in texto
