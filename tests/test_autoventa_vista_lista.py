"""Contrato de UI: botón Lista/Grilla en Autoventa con preferencia por usuario."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPONENTES = RAIZ / "frontend" / "src" / "components" / "autoventa"
VISTA = RAIZ / "frontend" / "src" / "views" / "AutoventaView.vue"
PREFS = RAIZ / "frontend" / "src" / "stores" / "userPreferences.js"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_store_de_preferencias_guarda_en_usuario_con_cache_por_username():
    t = _texto(PREFS)
    assert "\ufffd" not in t
    assert "autoventa_vista: 'grilla'" in t
    assert "const VISTAS = ['grilla', 'lista']" in t
    assert "const PREFIX = 'apex-user-prefs-'" in t
    assert "api.get('/api/auth/preferencias')" in t
    assert "api.put('/api/auth/preferencias'" in t
    assert "pendiente: true" in t
    assert "if (local?.pendiente)" in t
    assert "function setVistaAutoventa(vista)" in t
    assert "vista === 'lista' ? 'lista' : 'grilla'" in t


def test_vista_autoventa_tiene_boton_lista_grilla_al_lado_de_filtrar():
    t = _texto(VISTA)
    assert "import { useUserPreferencesStore } from '@/stores/userPreferences'" in t
    assert "const prefs = useUserPreferencesStore()" in t
    assert "const vistaProductos = computed(" in t
    assert "function toggleVistaProductos()" in t
    assert "prefs.setVistaAutoventa(vistaProductos.value === 'grilla' ? 'lista' : 'grilla')" in t
    assert "prefs.cargar()" in t

    filtro = t.index("Filtrar y ordenar")
    toggle = t.index('@click="toggleVistaProductos"')
    contador = t.index("ml-auto font-mono-data")
    assert filtro < toggle < contador
    assert "fa-list" in t and "fa-table-cells" in t
    assert "vistaProductos === 'grilla' ? 'Lista' : 'Grilla'" in t

    assert "vistaProductos === 'lista'" in t
    assert "grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4" in t


def test_lista_usa_la_fila_de_nuevo_pedido_con_imagen():
    t = _texto(VISTA)
    assert 'v-bind="datosFila(p)"' in t and "conImagen: true" in t
    fila = _texto(RAIZ / "frontend/src/components/pedido/ProductoFila.vue")
    assert '<ProductoImagen v-if="conImagen"' in fila
    # Nuevo Pedido sigue sin imagen.
    assert "conImagen" not in _texto(RAIZ / "frontend/src/views/PedidoNuevoView.vue")


def test_habituales_llevan_imagen_y_ofertas_al_carrito():
    t = _texto(VISTA)
    bloque = t[t.index("store.habituales.map(h =>"):t.index("if (store.filtros.soloStock)")]
    assert "imagen_url: h.imagen_url" in bloque
    assert "ofertas: h.ofertas" in bloque
    assert '"imagen_url": producto.imagen_url' in _texto(RAIZ / "app/routers/clientes.py")


def test_backend_expone_preferencias_del_usuario_autenticado():
    router = _texto(RAIZ / "app" / "routers" / "auth.py")
    modelo = _texto(RAIZ / "app" / "models" / "usuario.py")
    assert "preferencias = Column(Text, nullable=False, default=\"{}\")" in modelo
    assert '@router.get("/preferencias"' in router
    assert '@router.put("/preferencias"' in router
    assert "def obtener_preferencias(user: Usuario = Depends(get_current_user))" in router
    assert "def actualizar_preferencias(" in router
    assert 'nuevas["autoventa_vista"] not in ("grilla", "lista")' in router
    assert '"preferencias": preferencias_de(user)' in router
