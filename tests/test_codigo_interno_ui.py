"""Contrato de UI del código interno en pedidos.

- El buscador de productos (Nuevo Pedido y Autoventa) tiene al lado un botón
  solo-icono de calculadora que enfoca el buscador, selecciona lo escrito y
  abre el teclado numérico (inputmode="numeric").
- El código interno se busca en el catálogo online y en los filtros locales
  (offline, habituales) pero NO se muestra en las tarjetas/filas de pedidos.
- En Productos se carga desde el formulario y desde la edición rápida.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "frontend" / "src"


def _texto(rel):
    t = (SRC / rel).read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {rel}"
    return t


def test_utilidad_busqueda_incluye_codigo_interno_y_prioriza():
    util = _texto("utils/busquedaProductos.js")
    assert "p?.codigo_interno" in util
    assert "export function coincideProducto" in util
    assert "export function priorizarCodigoInterno" in util
    assert "codigo.startsWith(q)" in util
    assert "codigo === q" in util


def test_composable_calculadora_enfoca_selecciona_y_modo_numerico():
    comp = _texto("composables/useBuscadorCodigo.js")
    assert "export function useBuscadorCodigo" in comp
    assert "modoNumerico.value = true" in comp
    assert "document.activeElement === el" in comp
    assert "el.focus()" in comp
    assert "el.select()" in comp
    assert "modoNumerico.value = false" in comp
    assert "nextTick" in comp


def test_buscador_pedido_boton_calculadora_solo_icono():
    b = _texto("components/pedido/BuscadorPedido.vue")
    assert "calculadora: { type: Boolean, default: false }" in b
    assert "useBuscadorCodigo" in b
    assert ':inputmode="modoNumerico ? \'numeric\' : \'search\'"' in b
    assert ':pattern="modoNumerico ? \'[0-9]*\' : undefined"' in b
    assert 'aria-label="Buscar por código interno"' in b
    assert "fa-solid fa-calculator" in b
    assert '@blur="alSalirCampo"' in b
    assert '@click="alternarNumerico"' in b
    assert '@mousedown.prevent' in b, "sin esto el botón no se puede apagar"


def test_pedido_nuevo_calculadora_solo_en_productos_y_busca_codigo_interno():
    v = _texto("views/PedidoNuevoView.vue")
    cliente = re.search(r'<BuscadorPedido v-model="busquedaCliente"[^>]*>', v)
    producto = re.search(r'<BuscadorPedido v-if="chip !== \'habitual\'" v-model="searchProducto"[^>]*>', v)
    assert cliente and "calculadora" not in cliente.group(0)
    assert producto and "calculadora" in producto.group(0)
    assert "coincideProducto" in v and "priorizarCodigoInterno" in v


def test_autoventa_y_store_filtran_por_codigo_interno():
    v = _texto("views/AutoventaView.vue")
    assert "useBuscadorCodigo" in v
    assert "coincideProducto" in v and "priorizarCodigoInterno" in v
    assert 'aria-label="Buscar por código interno"' in v
    assert "fa-solid fa-calculator" in v
    assert "modoBusquedaNumerica ? 'numeric' : 'search'" in v
    assert "campoBusqueda" in v and "alSalirBusqueda" in v

    store = _texto("stores/autoventa.js")
    assert "coincideProducto" in store and "priorizarCodigoInterno" in store
    assert "coincideProducto(p, q)" in store
    assert "priorizarCodigoInterno(base, q)" in store


def test_grilla_de_pedidos_no_muestra_codigo_interno():
    fila = _texto("components/pedido/ProductoFila.vue")
    card = _texto("components/autoventa/ProductCard.vue")
    assert "codigo_interno" not in fila
    assert "codigo_interno" not in card


def test_products_view_y_edicion_rapida_tienen_codigo_interno():
    p = _texto("views/ProductsView.vue")
    assert "codigo_interno: ''" in p
    assert "codigo_interno: product.codigo_interno || ''" in p
    assert "payload.codigo_interno = String(form.codigo_interno || '').trim() || null" in p
    assert "normalizeStr(p.codigo_interno).includes(q)" in p
    assert 'label="Código interno"' in p
    assert "form.codigo_interno" in p

    r = _texto("components/products/ProductosEdicionRapida.vue")
    assert "key: 'codigo_interno'" in r
    assert "label: 'Cód. interno'" in r
    assert "['codigo_barras', 'codigo_interno']" in r
