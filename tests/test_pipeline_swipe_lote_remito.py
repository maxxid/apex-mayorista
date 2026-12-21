"""Pipeline: columna Nuevos, swipe de tarjetas, menú de lote por columna y
remito impreso. Contrato de UI + backend."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VISTA = RAIZ / "frontend" / "src" / "views" / "PipelineView.vue"
HISTORIAL = RAIZ / "frontend" / "src" / "components" / "autoventa" / "ClientHistorySheet.vue"
SERVICIO = RAIZ / "app" / "services" / "pedido_service.py"
ROUTER = RAIZ / "app" / "routers" / "pedidos.py"
MODELO = RAIZ / "app" / "models" / "pedido.py"
MAIN = RAIZ / "app" / "main.py"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_pipeline_renombra_borrador_a_nuevos():
    t = _texto(VISTA)
    assert "BORRADOR: 'Nuevo'" in t
    assert "Borrador" not in t
    assert _texto(SERVICIO).count('("BORRADOR", "Nuevos")') == 1
    assert "BORRADOR: 'Nuevo'" in _texto(HISTORIAL)


def test_tarjetas_tienen_swipe_derecha_confirma_e_izquierda_descarta():
    t = _texto(VISTA)
    assert "const SWIPE_UMBRAL = 72" in t
    assert "derecha: { estado: 'CONFIRMADO', label: 'Confirmar'" in t
    assert "izquierda: { estado: 'ANULADO', label: 'Descartar'" in t
    assert "function onSwipeStart(e, p)" in t
    assert "function onSwipeMove(e, p)" in t
    assert "function onSwipeEnd(e, p)" in t
    assert "@pointerdown=\"onSwipeStart($event, p)\"" in t
    assert "@pointermove=\"onSwipeMove($event, p)\"" in t
    assert "@pointerup=\"onSwipeEnd($event, p)\"" in t
    assert "@pointercancel=\"onSwipeCancel($event, p)\"" in t
    assert "touch-pan-y" in t
    assert "translateX(${s.dx}px)" in t
    assert "function onCardClick(p)" in t
    assert "suprimirClickHasta" in t
    assert "intentarMover(p, accion.estado)" in t
    # El arrastre nativo queda para el tablero ancho de escritorio.
    assert ':draggable="!esAngosto && movimientos(p.estado).length > 0"' in t


def test_pantallas_angostas_una_columna_por_vez_con_pestanias():
    t = _texto(VISTA)
    assert "const esAngosto = ref(" in t
    assert "matchMedia('(max-width: 1023px)')" in t
    assert "const columnaActiva = ref('BORRADOR')" in t
    assert "const columnasVisibles = computed" in t
    assert "v-for=\"col in columnasVisibles\"" in t
    assert "v-for=\"col in columnas\"" in t
    assert "@click=\"columnaActiva = col.estado\"" in t


def test_menu_de_columna_nuevos_con_acciones_en_lote():
    t = _texto(VISTA)
    assert "function toggleMenuColumna(e, estado)" in t
    assert 'aria-label="Opciones de pedidos nuevos"' in t
    assert "fa-ellipsis-vertical" in t
    assert "ejecutarLote('confirmar_todos', col)" in t
    assert "ejecutarLote('confirmar_con_stock', col)" in t
    assert "pedirDescartarLote(col)" in t
    assert "Confirmar todo" in t
    assert "Confirmar solo stock disponible" in t
    assert "Descartar todo" in t
    assert "/api/pedidos/pipeline/lote" in t
    assert "showDescartarLote" in t
    assert "showResultadoLote" in t
    assert "resultadoLote.omitidos" in t
    assert "resultadoLote.con_warnings" in t
    assert "function confirmarDescartarLote()" in t


def test_remito_impreso_visible_y_marcable_desde_pipeline():
    t = _texto(VISTA)
    assert 'v-if="p.remito_impreso"' in t
    assert "Remito impreso" in t
    assert "toggleRemitoImpreso(detalle)" in t
    assert "/remito-impreso" in t
    assert "Remito {{ detalle.remito_impreso ? 'impreso' : 'sin imprimir' }}" in t


def test_backend_lote_y_remito_impreso():
    servicio = _texto(SERVICIO)
    router = _texto(ROUTER)
    modelo = _texto(MODELO)
    main = _texto(MAIN)

    assert 'ACCIONES_LOTE_PIPELINE = ("confirmar_todos", "confirmar_con_stock", "descartar_todos")' in servicio
    assert "def aplicar_lote_pipeline(" in servicio
    assert "def warnings_stock(db: Session, pedido: Pedido)" in servicio
    assert "def marcar_remitos_impresos(db: Session, pedidos: List[Pedido], impreso: bool = True)" in servicio
    assert '"motivo": faltantes[0].replace(" Se puede confirmar igual.", "")' in servicio

    assert '@router.post("/pipeline/lote"' in router
    assert '@router.post("/remitos-impresos"' in router
    assert '@router.post("/{pedido_id}/remito-impreso"' in router
    assert '"remito_impreso": bool(p.remito_impreso)' in router
    assert '"lote": accion' in router
    assert "class LotePipelineRequest(BaseModel)" in router

    assert "remito_impreso = Column(Boolean, nullable=False, default=False)" in modelo
    assert "ALTER TABLE pedidos ADD COLUMN remito_impreso BOOLEAN NOT NULL DEFAULT 0" in main
