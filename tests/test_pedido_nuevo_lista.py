"""Vista de lista de Nuevo Pedido: contrato entre la pantalla y sus renglones."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
VISTA = (RAIZ / "frontend/src/views/PedidoNuevoView.vue").read_text(encoding="utf-8")
FILA = (RAIZ / "frontend/src/components/pedido/ProductoFila.vue").read_text(encoding="utf-8")


def test_se_elige_la_vista_y_queda_guardada():
    assert "'apex-pedido-vista'" in VISTA
    assert "Ver en lista" in VISTA and "Ver en grilla" in VISTA
    # La grilla sigue estando.
    assert "grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4" in VISTA


def test_lista_en_habitual_y_en_catalogo():
    assert VISTA.count("<ProductoFila") == 2
    assert 'v-for="p in habitualFilas"' in VISTA
    assert VISTA.count('@restar="restar"') == 2


def test_el_boton_deja_lugar_a_la_cantidad():
    assert '<span v-if="!t.cantidad" class="mas"' in FILA
    assert '<span v-if="t.cantidad > 0" class="pedido">' in FILA
    assert "'+1u'" in FILA and "'+1b'" in FILA
    assert "props.vendeUnidad" in FILA and "props.vendeBulto" in FILA


def test_no_cuenta_bonificaciones_y_muestra_bultos_combinados():
    cuerpo = VISTA.split("const cantidadesPorLinea")[1].split("function datosFila")[0]
    assert "if (i.es_bonificacion) continue" in cuerpo
    # Los combinables se guardan en unidades: hay que devolverlos como bultos.
    assert "seCombina(p)" in cuerpo and "Math.floor(unidades / factor)" in cuerpo


def test_respeta_menos_movimiento():
    assert "prefers-reduced-motion: reduce" in FILA
