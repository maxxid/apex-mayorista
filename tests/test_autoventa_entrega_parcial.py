"""Contrato de UI y payload para entrega parcial en Autoventa."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPONENTES = RAIZ / "frontend" / "src" / "components" / "autoventa"
STORE = RAIZ / "frontend" / "src" / "stores" / "autoventa.js"
VISTA = RAIZ / "frontend" / "src" / "views" / "AutoventaView.vue"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_store_separa_pedido_entrega_y_envia_cantidad_entregada():
    t = _texto(STORE)
    assert "\ufffd" not in t
    assert "cantidadEntrega: 0" in t
    assert "cantidad_entregada: _entregaLinea(l)" in t
    assert "totalEntrega" in t
    assert "hayPendiente" in t
    assert "function setCantidadPendiente(line, cantidad)" in t
    assert "function setCantidadEntrega(line, cantidad)" in t
    assert "function moverLineaEntrega(line, entregar)" in t
    assert "function entregarTodo()" in t
    assert "function volverTodoPedido()" in t
    assert "if (entregada > totalLinea)" in t
    assert "tieneEntrega" in t
    assert "descuento_bulto: descuentoBultoEntrega.value" in t
    assert "descuento_pedido: descuentoBulto.value" in t
    assert "estado: esParcial ? 'REPROGRAMADO' : 'ENTREGADO'" in t


def test_cart_sheet_separador_drag_y_pago_con_total_entregado():
    t = _texto(COMPONENTES / "CartSheet.vue")
    assert 'data-drop-zone="pedido"' in t
    assert 'data-drop-zone="entrega"' in t
    assert "Entrega ahora" in t
    assert "LONG_PRESS_MS" in t
    assert "onTouchStart($event, l, 'pedido')" in t
    assert "onMouseDown($event, l, 'entrega')" in t
    assert "window.addEventListener('touchmove', onWindowTouchMove" in t
    assert "document.elementFromPoint" in t
    assert "store.setCantidadPendiente(l, $event)" in t
    assert "store.setCantidadEntrega(l, $event)" in t
    assert "store.moverLineaEntrega(l, true)" in t
    assert "store.moverLineaEntrega(l, false)" in t
    assert "store.entregarTodo()" in t
    assert "store.totalEntrega" in t
    assert "store.subtotalEntrega" in t
    assert "store.descuentoBultoEntrega" in t
    assert "Total entregado" in t
    assert "Total pedido" in t
    assert "pagaCon = total" in t
    assert "pagaCon = totalPedido" in t
    assert "Confirmar parcial" in t
    assert "Guardar parcial offline" in t


def test_pantalla_exito_avisa_entrega_parcial():
    t = _texto(COMPONENTES / "SaleSuccessSheet.vue")
    assert "REPROGRAMADO" in t
    assert "esParcial" in t
    assert "Entrega parcial registrada" in t
    assert "Entrega parcial guardada offline" in t
    assert "Total entregado" in t
    assert "pendientePedido" in t


def test_vista_muestra_total_a_entregar_cuando_hay_pendientes():
    t = _texto(VISTA)
    assert "store.hayPendiente" in t
    assert "store.totalEntrega" in t
    assert "A entregar ahora" in t


def test_router_y_servicio_aceptan_entrega_parcial():
    router = _texto(RAIZ / "app" / "routers" / "autoventa.py")
    servicio = _texto(RAIZ / "app" / "services" / "autoventa_service.py")
    assert "cantidad_entregada: Optional[float] = None" in router
    assert "descuento_pedido: Optional[float] = None" in router
    assert "descuento_pedido=body.descuento_pedido" in router
    assert "cantidad_entregada=r[\"cantidad_entregada\"]" in servicio
    assert "if r[\"cantidad_entregada\"] <= 0:" in servicio
    assert "pedido.estado = \"REPROGRAMADO\"" in servicio
