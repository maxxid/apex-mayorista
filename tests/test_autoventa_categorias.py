"""La tira de categorías de Autoventa oculta las categorías sin productos activos."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _texto(rel):
    return (RAIZ / rel).read_text(encoding="utf-8")


def test_rail_filtra_categorias_vacias():
    texto = _texto("frontend/src/views/AutoventaView.vue")
    bloque = texto[texto.index("const rail = computed"):texto.index("const esHabituales")]
    assert "Number(c.cantidad_productos || 0) <= 0" in bloque
    assert "continue" in bloque


def test_backend_cuenta_solo_productos_activos():
    texto = _texto("app/routers/categorias.py")
    assert "sum(1 for p in cat.productos if p.activo)" in texto
    assert "cat.cantidad_productos = len(cat.productos)" not in texto


def test_offline_calcula_cantidad_real_por_categoria():
    texto = _texto("frontend/src/stores/autoventa.js")
    assert "mapa.get(p.categoria_id).cantidad_productos += 1" in texto
