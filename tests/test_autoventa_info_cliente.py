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
    assert "defineEmits(['close'])" in t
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
