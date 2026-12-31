"""Despacho: la solapa Entrego yo separa lo mío de lo que falta tomar."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESPACHO = RAIZ / "frontend" / "src" / "views" / "DespachoView.vue"
SERVICIO = RAIZ / "app" / "services" / "despacho_service.py"
ROUTER = RAIZ / "app" / "routers" / "despacho.py"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def test_solapas_nuevas_y_clasificacion():
    t = _texto(DESPACHO)
    assert "{ key: 'nuevos', label: 'Nuevos', labelLargo: 'Nuevos'" in t
    assert "{ key: 'armar', label: 'Armar', labelLargo: 'Para armar'" in t
    assert "{ key: 'entregar', label: 'Entregar', labelLargo: 'Por entregar'" in t
    assert "{ key: 'mio', label: 'Entrego yo', labelLargo: 'Entrego yo'" in t
    assert "const ESTADOS_SIN_SALIR = ['PLANIFICADO', 'EN_PREPARACION', 'CARGADO']" in t
    assert "const esMioEnCalle = p => Boolean(p.reparto?.mio && p.reparto.estado === 'EN_RUTA')" in t
    assert "const esMioSinSalir = p => Boolean(p.reparto?.mio && ESTADOS_SIN_SALIR.includes(p.reparto.estado))" in t
    assert "if (key === 'mio') return esMio(p)" in t
    assert "if (key === 'entregar') return ['PREPARADO', 'REPROGRAMADO', 'EN_RUTA'].includes(p.estado) && !esMio(p)" in t
    assert "grid-cols-4" in t
    assert "{{ s.label }}<span" in t


def test_entrego_yo_muestra_en_la_calle_y_sin_salir():
    t = _texto(DESPACHO)
    assert "v-if=\"miosEnCalleVisibles.length\"" in t
    assert "v-if=\"miosSinSalirVisibles.length\"" in t
    assert "En la calle" in t and "Sin salir" in t
    assert "En tu hoja de ruta #" in t
    assert "En hoja de ruta #" in t and "sin asignar" in t
    assert "Salir a entregar" in t and "salirReparto(p)" in t
    assert "Ver en Repartos" not in t and "verReparto" not in t
    assert "const puedeSalirReparto = p => {" in t
    assert "['PLANIFICADO', 'EN_PREPARACION', 'CARGADO'].includes(p.reparto?.estado)" in t
    assert "v-if=\"lugar === MIO && misRepartos.length\"" in t
    assert "v-if=\"!miosEnCalle.length\"" in t
    assert "soltar(todosMiosEnCalle)" in t


def test_entrego_yo_tiene_mercaderia_remitos_y_mejor_ruta_en_el_pie():
    t = _texto(DESPACHO)
    assert "const pedidosMio = computed(() => deLaSolapa.value.filter(esMio))" in t
    assert "const mostrarPieMio = computed(() => enEntregoYo.value && pedidosMio.value.length > 0)" in t
    pie = t.split('<footer v-else-if="mostrarPieMio"', 1)[1].split("</footer>", 1)[0]
    assert "verMercaderiaMio" in pie and "Mercadería" in pie
    assert "abrirRemito(pedidosMio)" in pie and "Remitos" in pie
    assert "abrirMiRuta" in pie and "Mejor ruta" in pie
    assert "abrirHojaRuta" not in pie


def test_mejor_ruta_en_entrego_yo_ordena_mis_repartos_sin_ir_a_repartos():
    t = _texto(DESPACHO)
    assert "const miRuta = ref(null)" in t
    assert "/api/despacho/recorrido/preview" in t
    assert "/api/despacho/recorrido/aplicar" in t
    assert "const ESTADO_REPARTO = { PLANIFICADO: 'Sin salir', EN_PREPARACION: 'En preparación', CARGADO: 'Cargado', EN_RUTA: 'En la calle' }" in t
    assert 'titulo="Mejor ruta"' in t
    assert "v-for=\"r in miRuta.preview.repartos\"" in t
    assert "aplicarMiRuta" in t and "Aplicar orden" in t
    assert "Reordena las paradas pendientes de tus repartos. Las ya visitadas no se mueven." in t
    assert "{ key: 'miRuta', abierto: miRuta.value !== null, cerrar: cerrarMiRuta }" in t
    assert "const miRutaInicio = ref(null)" in t and "const ubicandoMiRuta = ref(false)" in t
    assert "cuerpo.inicio_lat = miRutaInicio.value.lat" in t and "cuerpo.inicio_lng = miRutaInicio.value.lng" in t
    assert "Punto de partida" in t and "Usar mi ubicación" in t and "Usar depósito" in t
    assert "navigator.geolocation.getCurrentPosition" in t
    assert "textoDistanciaRuta(r, miRutaInicio ? 'tu ubicación' : 'el depósito')" in t
    assert "const hayDeposito = computed(() => Boolean(miRuta.value?.preview?.deposito_configurado))" in t
    assert "const guardandoDeposito = ref(false)" in t
    assert "async function guardarDepositoRuta()" in t
    assert "/api/config/ajustes" in t and "clave: 'deposito_lat'" in t and "clave: 'deposito_lng'" in t
    assert "Guardar como depósito" in t and "Sin depósito configurado: se mide entre paradas" in t
    assert "{{ inicioRutaTexto }}" in t
    assert "hayDeposito ? 'Usar depósito' : 'Quitar ubicación'" in t


def test_entrego_yo_tiene_buscador_para_muchos_pedidos():
    t = _texto(DESPACHO)
    assert "const busquedaMio = ref('')" in t
    assert "const normalizarBusqueda = texto => String(texto || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase()" in t
    assert "const mostrarBuscadorMio = computed(() => enEntregoYo.value && pedidosMio.value.length > 0)" in t
    assert "const miosEnCalleVisibles = computed(() => miosEnCalle.value.filter(coincideBusquedaMio))" in t
    assert "const miosSinSalirVisibles = computed(() => miosSinSalir.value.filter(coincideBusquedaMio))" in t
    assert "const sinResultadosMio = computed(() => Boolean(busquedaMioActiva.value) && !totalVisiblesMio.value)" in t
    assert 'placeholder="Buscar cliente, pedido o dirección"' in t
    assert 'aria-label="Buscar en Entrego yo"' in t
    assert 'aria-label="Limpiar búsqueda"' in t
    assert "v-for=\"p in miosEnCalleVisibles\"" in t and "v-for=\"p in miosSinSalirVisibles\"" in t
    assert "v-if=\"sinResultadosMio\"" in t and "Limpiar búsqueda" in t
    assert "busquedaMio.value = ''" in t.split("function abrirLugar(id)", 1)[1].split("const dia =", 1)[0]
    assert "router.push({ path: '/repartos'" not in t.split("async function aplicarMiRuta()", 1)[1].split("async function alEntregar", 1)[0]


def test_por_entregar_solo_sin_tomar_y_otros():
    t = _texto(DESPACHO)
    assert "v-if=\"solapa === 'entregar' && libres.length\"" in t
    assert "<h2 v-if=\"solapa === 'entregar' && libres.length\" class=\"titulo\">Sin tomar</h2>" in t
    assert "v-if=\"puedeLiberar(p) || puedeSalirReparto(p)\" #acciones" in t
    assert "const puedeLiberar = p => ['admin', 'encargado'].includes(auth.currentUser?.rol) &&" in t
    assert "['EN_RUTA', 'PLANIFICADO', 'EN_PREPARACION'].includes(p.reparto?.estado)" in t
    assert "v-if=\"puedeSalirReparto(p)\" type=\"button\" class=\"pos-btn-primary h-11 px-4 text-sm\"" in t


def test_tarjeta_global_entrego_yo():
    t = _texto(DESPACHO)
    assert "v-if=\"misRepartos.length || todosMiosSinSalir.length\"" in t
    assert ">Entrego yo</span>" in t
    assert "{{ textoMio }}" in t
    assert "const todosMiosEnCalle = computed(() => pedidos.value.filter(esMioEnCalle))" in t
    assert "const todosMiosSinSalir = computed(() => pedidos.value.filter(esMioSinSalir))" in t


def test_despacho_muestra_zonas_activas_aunque_esten_vacias():
    t = _texto(DESPACHO)
    assert "const zonasCatalogo = ref([])" in t
    assert "zonasCatalogo.value = data.zonas || []" in t
    assert "for (const z of zonasCatalogo.value) mapa.set(z.id, { id: z.id, nombre: z.nombre || 'Zona', pedidos: [] })" in t
    assert 'v-if="!pedidos.length && !error"' in t
    router = _texto(ROUTER)
    assert "from app.models.zona import Zona" in router
    assert 'db.query(Zona).filter(Zona.activo == True).order_by(Zona.nombre).all()' in router
    assert '"zonas": [' in router


def test_backend_soltar_libera_planificados_y_en_preparacion_pero_no_cargados():
    servicio = _texto(SERVICIO)
    assert 'ESTADOS_PARA_SOLTAR = ("EN_RUTA", "PLANIFICADO", "EN_PREPARACION")' in servicio
    assert 'if reparto.estado == "CARGADO":' in servicio
    assert "volvelo a preparación en Repartos" in servicio
    assert "reparto_service._soltar(reparto, parada)" in servicio
    assert 'ESTADOS_REPARTO_RECORRIDO = ("PLANIFICADO", "EN_PREPARACION", "CARGADO", "EN_RUTA")' in servicio
    assert "def repartos_de_pedidos_para_recorrido" in servicio
    router = _texto(ROUTER)
    assert 'antes = {p.id: p.estado for p in _pedidos(db, data.pedido_ids)}' in router
    assert 'antes.get(pedido_id, "EN_RUTA")' in router
    assert '@router.post("/recorrido/preview"' in router
    assert '@router.post("/recorrido/aplicar"' in router
    assert "recorrido_service.mejorar_pendientes(db, reparto, inicio=inicio)" in router
    assert "def salir_reparto" in servicio
    assert "caja_reparto_service.asegurar_abierta(db, reparto)" in servicio
    assert '@router.post("/reparto/{reparto_id}/salir"' in router
    assert "despacho_service.salir_reparto" in router
    assert "class RecorridoRequest(IdsRequest):" in router
    assert "def _inicio_recorrido(data)" in router
    assert "inicio=inicio" in router and "mejorar_pendientes(db, reparto, inicio=inicio)" in router
    assert '"deposito_configurado": recorrido_service.deposito(db) is not None' in router
