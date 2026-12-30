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
    # Un solo listado para todas las solapas: cambia de dónde salen las filas.
    assert VISTA.count("<ProductoFila") == 1
    assert "if (seccion.value === 'habitual') return habitualFilas.value" in VISTA
    assert VISTA.count('@restar="restar"') == 1


def test_productos_en_solapas_y_busqueda_en_todo_el_catalogo():
    assert "buscando ? 'div' : ProductosPorCategoria" in VISTA
    cuerpo = VISTA.split("const productosGrid = computed")[1].split("const barraEl")[0]
    assert cuerpo.index("catalogo.value.filter(p => coincideProducto(p, q))") < cuerpo.index("seccion.value")


def test_el_buscador_queda_fijo_en_celular():
    app = (RAIZ / "frontend/src/App.vue").read_text(encoding="utf-8")
    # Un contenedor con overflow auto/hidden entre medio anula el sticky.
    assert "ocultarBarra ? 'overflow-clip' : 'overflow-hidden'" in app
    assert "ocultarBarra ? '' : 'overflow-y-auto'" in app
    assert 'ref="barraEl" class="sticky top-0' in VISTA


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


CARRITO = (RAIZ / "frontend/src/components/pedido/CarritoPedido.vue").read_text(encoding="utf-8")
CAMPO = (RAIZ / "frontend/src/components/pedido/CampoCantidad.vue").read_text(encoding="utf-8")


def test_el_reloj_no_redibuja_la_pantalla():
    # Con el reloj en App, cada segundo se borraba lo que se escribía en un campo.
    app = (RAIZ / "frontend/src/App.vue").read_text(encoding="utf-8")
    header = (RAIZ / "frontend/src/components/layout/TheHeader.vue").read_text(encoding="utf-8")
    assert "toLocaleTimeString" not in app
    assert "clearInterval(reloj)" in header


def test_cantidad_se_escribe_en_lista_y_carrito():
    assert ':value="texto ?? formato(valor)"' in CAMPO
    assert 'inputmode="decimal"' in CAMPO
    assert "<CampoCantidad" in FILA and "<CampoCantidad" in CARRITO
    assert VISTA.count('@cantidad="escribirEnLista"') == 1


def test_carrito_vacia_y_confirma():
    assert 'aria-label="Vaciar carrito"' in CARRITO and "emit('confirmar')" in CARRITO
    vaciar = VISTA.split("async function vaciarCarrito")[1].split("\nfunction ")[0]
    assert "peligro: true" in vaciar and "{ items: [] }" in vaciar


def test_buscador_se_borra_con_un_toque():
    buscador = (RAIZ / "frontend/src/components/pedido/BuscadorPedido.vue").read_text(encoding="utf-8")
    assert 'aria-label="Borrar búsqueda"' in buscador
    assert VISTA.count("<BuscadorPedido") == 2


def test_entrega_en_el_dia_por_defecto():
    assert "const fechaEntrega = ref(hoyLocal())" in VISTA
    assert "return dia > hoy ? dia : hoy" in VISTA
    assert "fecha_entrega: fechaEntrega.value })))" in VISTA


def test_en_celular_sin_barra_y_con_menu():
    app = (RAIZ / "frontend/src/App.vue").read_text(encoding="utf-8")
    rutas = (RAIZ / "frontend/src/router/index.js").read_text(encoding="utf-8")
    assert "PedidoNuevoView.vue'), meta: { sinBarraMovil: true" in rutas
    assert "provide('abrirMenu'" in app and 'v-if="!ocultarBarra"' in app
    assert 'aria-label="Abrir menú"' in VISTA and "inject('abrirMenu'" in VISTA
