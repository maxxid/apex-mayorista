"""Contrato de UI y cola offline: solo pedido y visita sin compra en Autoventa."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPONENTES = RAIZ / "frontend" / "src" / "components" / "autoventa"
STORE = RAIZ / "frontend" / "src" / "stores" / "autoventa.js"
VISTA = RAIZ / "frontend" / "src" / "views" / "AutoventaView.vue"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_store_permite_solo_pedido_y_encola_visita_sin_compra():
    t = _texto(STORE)
    assert "\ufffd" not in t
    assert "const esSoloPedido = computed(() => carrito.value.length > 0 && !hayEntregaAhora.value)" in t
    assert "const soloPedido = !entregaLineas.value.length" in t
    assert "Pasá al menos un producto a Entrega ahora" not in t
    assert "throw new Error('El total a entregar es inválido')" in t
    assert "function _encolarVisita(payload)" in t
    assert "tipo: 'visita'" in t
    assert "o.tipo === 'venta' || o.tipo === 'visita'" in t
    assert "function _sincronizarVisita(op)" in t
    assert "await api.post('/api/pedidos/visitas', payload)" in t
    assert "async function registrarVisitaNoCompra(" in t
    assert "{ cerrado: 'CERRADO', ausente: 'AUSENTE' }[motivoLimpio] || 'NO_COMPRO'" in t
    assert "motivo_no_compra: [motivoLimpio, String(detalle || '').trim()].filter(Boolean).join(': ')" in t
    assert "fecha: new Date().toISOString()" in t
    assert "idempotency_key: nuevaKey()" in t
    assert "reparto_id: ruta.value.reparto_id" in t
    assert "registrarVisitaNoCompra," in t
    assert "solo_pedido: true" in t
    # La venta/pedido offline conserva la hora real de la visita (COMPRO).
    assert "const fechaVisita = new Date().toISOString()" in t
    assert "fecha_visita: fecha" in t
    assert "_encolarVenta(payload, { pagaCon, fechaVisita })" in t
    # Sincronización de venta/pedido offline tolera pedido sin venta.
    assert "const soloPedido = Boolean(resultado.solo_pedido) || !resultado.venta" in t
    assert "op.pedido_numero = resultado.pedido?.numero || null" in t


def test_cart_sheet_confirma_solo_pedido_sin_pago_y_ofrece_no_compra():
    t = _texto(COMPONENTES / "CartSheet.vue")
    assert "\ufffd" not in t
    assert "const esSoloPedido = computed(() => !lineasEntrega.value.length && lineasPedido.value.length > 0)" in t
    assert "esSoloPedido.value\n    ? totalPedido.value > 0" in t
    assert "Confirmar pedido" in t
    assert "Guardar pedido offline" in t
    assert "Solo pedido: no se entrega ni se cobra ahora." in t
    assert "v-if=\"!esSoloPedido\"" in t
    assert "solo_pedido: true" in t
    assert "Pasá al menos un producto a" not in t
    assert "'no-compra'" in t
    assert "emit('no-compra')" in t
    assert "No compró" in t
    # Se mantiene el contrato de entrega parcial.
    assert "Confirmar parcial" in t
    assert "Guardar parcial offline" in t
    assert "Total entregado" in t


def test_pantalla_exito_distingue_solo_pedido():
    t = _texto(COMPONENTES / "SaleSuccessSheet.vue")
    assert "\ufffd" not in t
    assert "const esSoloPedido = computed(() => Boolean(props.resultado?.solo_pedido) || (!venta.value && Boolean(pedido.value)))" in t
    assert "const esParcial = computed(() => !esSoloPedido.value && pedido.value?.estado === 'REPROGRAMADO')" in t
    assert "Pedido registrado" in t
    assert "Pedido guardado offline" in t
    assert "Total pedido" in t
    assert "Sin entrega" in t
    assert "Sin cobro" in t
    assert "Seguir vendiendo" in t
    assert 'v-if="impresora.enabled && !esSoloPedido"' in t
    assert 'v-if="!esSoloPedido"' in t
    # Se mantiene el contrato de entrega parcial.
    assert "Entrega parcial registrada" in t
    assert "Entrega parcial guardada offline" in t
    assert "Total entregado" in t


def test_no_compra_sheet_motivos_scroll_lock_y_registro():
    t = _texto(COMPONENTES / "NoCompraSheet.vue")
    assert "\ufffd" not in t
    assert "import { useScrollLock } from '@/composables/useScrollLock'" in t
    assert "useScrollLock(() => props.open)" in t
    assert "overscroll-contain" in t
    assert "Visita sin compra" in t
    for motivo in ("sin_plata", "sin_stock", "sin_espacio", "precio_alto", "cerrado", "ausente", "otro"):
        assert f"key: '{motivo}'" in t
    assert "emit('registrar', { motivo: motivo.value, detalle: detalle.value.trim() })" in t
    assert "Registrar visita" in t
    assert "Guardar visita offline" in t
    assert "la visita se guarda con su hora real y se sincroniza al volver" in t
    assert "Se descartan los productos del carrito" in t


def test_autoventa_view_conecta_no_compra_y_limpia_cliente():
    t = _texto(VISTA)
    assert "\ufffd" not in t
    assert "import NoCompraSheet from '@/components/autoventa/NoCompraSheet.vue'" in t
    assert "const showNoCompra = ref(false)" in t
    assert "const registrandoNoCompra = ref(false)" in t
    assert "function abrirNoCompra()" in t
    assert "async function onRegistrarNoCompra({ motivo, detalle })" in t
    assert "await store.registrarVisitaNoCompra({" in t
    assert "const coords = await capturarCoords()" in t
    assert "await store.limpiarCliente()" in t
    assert '@no-compra="abrirNoCompra"' in t
    assert '@registrar="onRegistrarNoCompra"' in t
    assert ":guardando=\"registrandoNoCompra\"" in t
    assert "No compró" in t
    assert "Visita sin compra" in t
    assert "<NoCompraSheet" in t
    assert "Solo pedido · sin entrega ahora" in t


def test_offline_sheet_lista_pedidos_y_visitas():
    t = _texto(COMPONENTES / "OfflineSheet.vue")
    assert "\ufffd" not in t
    assert "op.tipo === 'visita'" in t
    assert "'Visita sin compra'" in t
    assert "op.solo_pedido ? `Pedido ${op.numero_local || ''}`" in t
    assert "store.operacionesRutaPendientes" in t
    assert "op.motivo_no_compra" in t
    assert "op.cliente_nombre" in t


def test_backend_visita_sin_compra_y_solo_pedido_son_contrato():
    servicio = _texto(RAIZ / "app" / "services" / "autoventa_service.py")
    visitas = _texto(RAIZ / "app" / "services" / "pedido_service.py")
    router_pedidos = _texto(RAIZ / "app" / "routers" / "pedidos.py")
    assert '"solo_pedido": True' in servicio
    assert "_asegurar_visita_compra(db, pedido, reparto.id, lat, lng, fecha_visita)" in servicio
    assert "def _resultado_existente_por_clave(" in servicio
    assert "def normalizar_fecha_visita(fecha=None)" in visitas
    assert "idempotency_key: Optional[str] = None" in visitas
    assert "reparto_id: Optional[int] = None" in visitas
    assert "fecha: Optional[datetime] = None" in router_pedidos
    assert "idempotency_key: Optional[str] = Field(None, max_length=64)" in router_pedidos
    router_autoventa = _texto(RAIZ / "app" / "routers" / "autoventa.py")
    assert "fecha_visita: Optional[datetime] = None" in router_autoventa
    assert "fecha_visita=body.fecha_visita" in router_autoventa
