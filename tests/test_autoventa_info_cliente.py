"""Contrato de UI: el icono de la inicial del cliente en Autoventa abre su info."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPONENTES = RAIZ / "frontend" / "src" / "components" / "autoventa"
VISTA = RAIZ / "frontend" / "src" / "views" / "AutoventaView.vue"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_client_bar_avatar_abre_info_y_texto_sigue_cambiando_cliente():
    t = _texto(COMPONENTES / "ClientBar.vue")
    assert "defineEmits(['elegir', 'cobrar-saldo', 'info'])" in t
    assert '''@click="$emit('info')"''' in t
    assert "Ver información de" in t
    assert "fa-circle-info" in t or "fa-info" in t
    assert '''@click="$emit('elegir')"''' in t
    assert "Cambiar" in t


def test_picker_avatar_abre_info_sin_seleccionar_el_cliente():
    t = _texto(COMPONENTES / "ClientPickerSheet.vue")
    assert "defineEmits(['close', 'seleccionar', 'info'])" in t
    assert "function verInfo(c)" in t
    assert "emit('info', c)" in t
    assert '@click.stop="verInfo(c)"' in t
    assert '@click="elegir(c)"' in t
    assert "Ver información de" in t


def test_client_info_sheet_muestra_datos_y_actualiza_online():
    t = _texto(COMPONENTES / "ClientInfoSheet.vue")
    assert "defineEmits(['close', 'cobrado', 'guardado'])" in t
    assert "api.get(`/api/clientes/${id}`)" in t
    assert "saldo_cta_corriente" in t
    assert "limite_credito" in t
    assert "lista_precio_nombre" in t
    assert "zona_nombre" in t
    assert "dia_visita" in t
    assert "frecuencia" in t
    assert "categoria_comercio" in t
    assert "telefono" in t
    assert "direccion" in t
    assert "wa.me" in t
    assert "Sin conexión: mostrando datos guardados." in t
    assert "Cliente creado sin conexión" in t
    assert "gap-632" not in t


def test_direccion_abre_submodal_con_copiar_y_maps():
    info = _texto(COMPONENTES / "ClientInfoSheet.vue")
    addr = _texto(COMPONENTES / "ClientAddressSheet.vue")
    assert "import ClientAddressSheet from '@/components/autoventa/ClientAddressSheet.vue'" in info
    assert "const showDireccion = ref(false)" in info
    assert "function onClickDireccion()" in info
    assert "showDireccion.value = true" in info
    assert '@click="onClickDireccion"' in info
    assert "<ClientAddressSheet" in info
    assert ':open="showDireccion"' in info
    assert "defineEmits(['close', 'edit'])" in addr
    assert "navigator.clipboard?.writeText" in addr
    assert "document.execCommand('copy')" in addr
    assert "https://www.google.com/maps/search/?api=1&query=" in addr
    assert "Copiar dirección" in addr
    assert "Abrir en Maps" in addr
    assert ":disabled=\"!direccion\"" in addr


def test_cuenta_corriente_abre_modal_con_desglose_y_cobro():
    info = _texto(COMPONENTES / "ClientInfoSheet.vue")
    cc = _texto(COMPONENTES / "ClientCuentaCorrienteSheet.vue")
    assert "import ClientCuentaCorrienteSheet from '@/components/autoventa/ClientCuentaCorrienteSheet.vue'" in info
    assert "const showCuenta = ref(false)" in info
    assert '@click="showCuenta = true"' in info
    assert "<ClientCuentaCorrienteSheet" in info
    assert '@cobrado="onCuentaCobrada"' in info
    assert "Ver detalle y cobrar" in info
    assert "api.get(`/api/clientes/${id}/cuenta-corriente`)" in cc
    assert "store.cobrarSaldo({" in cc
    assert "clienteId: clienteId.value" in cc
    assert "saldoActual: saldo.value" in cc
    assert "saldo_sin_pedidos" in cc
    assert "Deuda por pedidos" in cc
    assert "it.producto_nombre" in cc
    assert "fc(p.pendiente)" in cc
    assert "Saldar deuda" in cc
    assert "Cobrar todo (" in cc


def test_autoventa_actualiza_saldo_tras_cobro_en_info_y_picker():
    vista = _texto(VISTA)
    picker = _texto(COMPONENTES / "ClientPickerSheet.vue")
    store = _texto(RAIZ / "frontend" / "src" / "stores" / "autoventa.js")
    assert "function onInfoClienteCobrado(data)" in vista
    assert 'ultimoCobroCliente.value = {' in vista
    assert ':ultimo-cobro="ultimoCobroCliente"' in vista
    assert '@cobrado="onInfoClienteCobrado"' in vista
    assert "ultimoCobro: { type: Object, default: null }" in picker
    assert "watch(() => props.ultimoCobro" in picker
    assert "saldo_cta_corriente: Number(cobro.saldo_cta_corriente ?? cobro.saldo ?? 0)" in picker
    assert "clienteId = null, saldoActual = null" in store
    assert "cliente_id: objetivoId" in store


def test_fila_direccion_siempre_visible_y_botones_edicion():
    info = _texto(COMPONENTES / "ClientInfoSheet.vue")
    edit = _texto(COMPONENTES / "ClientEditSheet.vue")
    # La fila de dirección ya no se oculta cuando el cliente no tiene dirección.
    assert "Sin dirección cargada" in info
    assert '@click="onClickDireccion"' in info
    assert "puedeEditar" in info
    assert 'aria-label="Editar datos del cliente"' in info
    assert 'aria-label="Editar contacto"' in info
    assert 'aria-label="Editar visita y datos"' in info
    assert 'aria-label="Editar lista y crédito"' in info
    assert "import ClientEditSheet from '@/components/autoventa/ClientEditSheet.vue'" in info
    assert '<ClientEditSheet' in info
    assert '@guardado="onClienteGuardado"' in info
    assert "api.put(`/api/clientes/${id}`, payload)" in edit
    assert "seccion === 'contacto'" in edit
    assert "seccion === 'visita'" in edit
    assert "seccion === 'basicos'" in edit
    assert "Lista y crédito" in edit
    assert "v-else" in edit
    assert "form.direccion" in edit
    assert "Guardar cambios" in edit
    assert "soloLectura" in edit


def test_edicion_cliente_actualiza_barra_y_picker():
    vista = _texto(VISTA)
    picker = _texto(COMPONENTES / "ClientPickerSheet.vue")
    assert "function onInfoClienteGuardado(data)" in vista
    assert "store.cliente = { ...store.cliente, ...datos, id }" in vista
    assert 'ultimaEdicionCliente.value = { ...datos, id, ts: Date.now() }' in vista
    assert ':ultima-edicion="ultimaEdicionCliente"' in vista
    assert '@guardado="onInfoClienteGuardado"' in vista
    assert "ultimaEdicion: { type: Object, default: null }" in picker
    assert "watch(() => props.ultimaEdicion" in picker


def test_boton_historial_abre_modal_con_pedidos_resumen_y_detalles():
    info = _texto(COMPONENTES / "ClientInfoSheet.vue")
    hist = _texto(COMPONENTES / "ClientHistorySheet.vue")
    assert "import ClientHistorySheet from '@/components/autoventa/ClientHistorySheet.vue'" in info
    assert "const showHistorial = ref(false)" in info
    assert '@click="showHistorial = true"' in info
    assert 'aria-label="Ver historial de pedidos del cliente"' in info
    assert "Historial" in info
    assert "<ClientHistorySheet" in info
    assert ':open="showHistorial"' in info
    assert '@close="showHistorial = false"' in info
    assert "defineEmits(['close'])" in hist
    assert "api.get(`/api/clientes/${id}/historial`, { limite: 50 })" in hist
    assert "resumen.importe_total" in hist
    assert "resumen.ticket_promedio" in hist
    assert "resumen.ultimo_pedido" in hist
    assert "top_productos" in hist
    assert "Más pedidos" in hist
    assert "Pedidos" in hist
    assert "it.producto_nombre" in hist
    assert "it.unidad_pedido === 'bulto'" in hist
    assert "fc(p.total)" in hist
    assert "Sin pedidos registrados." in hist
    assert "togglePedido(p.id)" in hist
    assert "Number(p.descuento) > 0" in hist
    assert "Number(p.descuento) > 301" not in hist


def test_autoventa_view_conecta_bar_picker_carrito_y_sheet():
    t = _texto(VISTA)
    assert "import ClientInfoSheet from '@/components/autoventa/ClientInfoSheet.vue'" in t
    assert "const showClienteInfo = ref(false)" in t
    assert "function abrirInfoCliente(c = null)" in t
    assert '@info="abrirInfoCliente()"' in t
    assert '@info="abrirInfoCliente"' in t
    assert '@info-cliente="abrirInfoCliente(store.cliente)"' in t
    assert "<ClientInfoSheet" in t
    assert ':cliente="clienteInfo"' in t
    assert '@close="showClienteInfo = false"' in t


def test_cart_sheet_reenvia_info_del_cliente_compacto():
    t = _texto(COMPONENTES / "CartSheet.vue")
    assert "'info-cliente'" in t
    assert '''@info="emit('info-cliente')"''' in t
