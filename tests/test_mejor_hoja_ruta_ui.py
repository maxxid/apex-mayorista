"""Mejor hoja de ruta: botón en Despacho, vista previa y continuidad en Repartos."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESPACHO = RAIZ / "frontend" / "src" / "views" / "DespachoView.vue"
REPARTOS = RAIZ / "frontend" / "src" / "views" / "RepartosView.vue"
ROUTER_DESPACHO = RAIZ / "app" / "routers" / "despacho.py"
ROUTER_REPARTOS = RAIZ / "app" / "routers" / "repartos.py"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def test_boton_mejor_ruta_en_por_entregar_solo_para_gestion():
    t = _texto(DESPACHO)
    assert "const puedePlanificarRuta = computed(() => ['admin', 'encargado'].includes(auth.currentUser?.rol))" in t
    boton = next(l for l in t.splitlines() if "Mejor ruta" in l and "<button" in l)
    assert "solapa === 'entregar' && puedePlanificarRuta" in boton
    assert "abrirHojaRuta(paraMasivo)" in boton
    assert "fa-route" in boton


def test_modal_mejor_hoja_de_ruta_muestra_orden_y_crea_reparto():
    t = _texto(DESPACHO)
    modal = t.split('titulo="Mejor hoja de ruta"', 1)[1].split("</PosSheet>", 1)[0]
    assert "cargarPreviewHojaRuta" in modal and "crearHojaRuta" in modal
    assert "textoMetodoRuta(hojaRuta.preview)" in modal
    assert "textoDistanciaRuta(hojaRuta.preview)" in modal
    assert "Sale del depósito y termina en la última parada." in modal
    assert "Sin depósito configurado" in modal
    assert "Repartidor (opcional)" in modal
    assert "Armar hoja de ruta" in modal
    assert "v-for=\"p in hojaRuta.preview.paradas\"" in modal
    assert "Paradas ordenadas por cercanía desde el depósito." in t

    assert "/api/despacho/hoja-ruta/preview" in t
    assert "/api/despacho/hoja-ruta" in t
    assert "repartidor_id: hojaRepartidor.value ? Number(hojaRepartidor.value) : null" in t
    assert "path: '/repartos', query: { reparto: repartoId }" not in t
    assert "Queda en «Los llevan otros» y se hace salir desde «Entrego yo», sin pasar por Repartos." in t
    assert "{ key: 'hojaRuta', abierto: hojaRuta.value !== null, cerrar: cerrarHojaRuta }" in t


def test_repartos_abre_el_reparto_recien_armado_y_permite_mejorar_recorrido():
    t = _texto(REPARTOS)
    assert "const repartoId = Number(route.query.reparto)" in t
    assert "if (r) await seleccionar(r)" in t
    assert "/mejorar-recorrido" in t
    assert "Mejorar recorrido" in t
    assert "['PLANIFICADO', 'EN_PREPARACION'].includes(detalle.value.estado)" in t
    assert "las paradas se ordenan por cercanía" in t

    router = _texto(ROUTER_REPARTOS)
    assert '@router.post("/{reparto_id}/mejorar-recorrido"' in router
    assert "recorrido_service.mejorar(db, reparto)" in router


def test_ajustes_permite_cargar_el_deposito():
    ajustes = _texto(RAIZ / "frontend" / "src" / "views" / "AjustesView.vue")
    assert "deposito_lat: ''" in ajustes and "deposito_lng: ''" in ajustes
    assert "const DEPOSITO_KEYS = ['deposito_lat', 'deposito_lng']" in ajustes
    assert "Depósito / punto de partida de reparto" in ajustes
    assert "usarMiUbicacionDeposito" in ajustes
    assert "guardarDeposito" in ajustes
    assert "enlaceDeposito" in ajustes
    assert "navigator.geolocation.getCurrentPosition" in ajustes
    assert "/api/config/ajustes" in ajustes


def test_backend_expone_preview_y_creacion_de_hoja_de_ruta():
    t = _texto(ROUTER_DESPACHO)
    assert '@router.post("/hoja-ruta/preview"' in t
    assert '@router.post("/hoja-ruta"' in t
    assert "despacho_service.armar_hoja_ruta" in t
    assert "require_role(*ROLES_LIBERAN)" in t.split('@router.post("/hoja-ruta"', 1)[1][:600]
    assert "reparto_service.repartidores_activos(db)" in t
