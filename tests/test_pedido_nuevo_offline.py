"""Tramo B — pedidos de preventa offline (Nuevo Pedido).

Contrato de la vista, el store y el indicador global:
- Nuevo Pedido cachea cartera/catálogos/habitual/ofertas y permite cargar el
  carrito local sin señal; el borrador local sobrevive a recargas.
- Al confirmar sin red se encola con `idempotency_key` y se sincroniza por
  `POST /api/pedidos/offline`; también encola visitas sin compra.
- El indicador global muestra los pedidos de preventa pendientes y los sube al
  reconectar o con "Sincronizar ahora".
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
STORE = RAIZ / "frontend" / "src" / "stores" / "pedidoNuevo.js"
VISTA = RAIZ / "frontend" / "src" / "views" / "PedidoNuevoView.vue"
INDICADOR = RAIZ / "frontend" / "src" / "components" / "layout" / "OfflineIndicator.vue"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_store_offline_pedido_nuevo():
    t = _texto(STORE)
    assert "/api/pedidos/offline" in t
    assert "/api/pedidos/visitas" in t
    assert "idempotency_key" in t
    assert "recalcularPedidoLocal" in t
    assert "lineaDesdeProducto" in t
    assert "calcularBulto" in t and "calcularOfertas" in t
    assert "apex-pedido-nuevo-cola" in t
    assert "pdn:clientes" in t or "PREFIJO_OFFLINE" in t
    assert "catalogo" in t and "offlineSet" in t and "offlineGet" in t
    assert "prepararOffline" in t
    assert "sincronizarCola" in t
    assert "encolarVisita" in t
    assert "descartar(opId)" in t or "function descartar(" in t


def test_vista_pedido_nuevo_offline():
    t = _texto(VISTA)
    assert "usePedidoNuevoStore" in t
    assert "Preparar offline" in t
    assert "Guardar sin conexión" in t
    assert "Pedido guardado sin conexión" in t
    assert "modoLocal" in t
    assert "pasarALocal" in t
    assert "retomarPedidoLocal" in t
    assert "agregarLocal" in t
    assert "fijarCantidadLocal" in t
    assert "guardarDatosLocal" in t
    assert "armarPayloadOffline" in t
    assert "doConfirmarLocal" in t
    assert "offline.encolarPedido" in t
    assert "offline.encolarVisita" in t
    assert "offline.sincronizarCola" in t
    assert "offline.borrarBorrador" in t
    assert "Sin conexión: usás la cartera y los catálogos descargados" in t


def test_indicador_global_muestra_y_sincroniza_pedidos():
    t = _texto(INDICADOR)
    assert "usePedidoNuevoStore" in t
    assert "pedidosStore.pendientesCount" in t
    assert "pedidosStore.sincronizarCola({ forzar: true })" in t
    assert "pedido(s) de preventa sin subir" in t
    assert "apex-pedido-nuevo-updated" in t
