"""Pipeline: menú PDF en Confirmado (pedidos / pedidos + resumen), paso
automático a Preparado y sin barra inferior de Caja."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VISTA = RAIZ / "frontend" / "src" / "views" / "PipelineView.vue"
BOTTOM_NAV = RAIZ / "frontend" / "src" / "components" / "layout" / "TheBottomNav.vue"
PDF = RAIZ / "app" / "services" / "documentos_pdf.py"
ROUTER = RAIZ / "app" / "routers" / "pedidos.py"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t
    return t


def test_pipeline_confirmado_tiene_menu_pdf_y_pasa_a_preparado():
    t = _texto(VISTA)
    assert "aria-label=\"Opciones de pedidos confirmados\"" in t
    assert "generarPdfConfirmados(col, false)" in t
    assert "generarPdfConfirmados(col, true)" in t
    assert "PDF pedidos" in t
    assert "PDF pedidos + resumen" in t
    assert "fa-file-pdf" in t
    assert "async function generarPdfConfirmados(col, incluirResumen = false, reimprimir = false)" in t
    assert "'/api/pedidos/pipeline/pdf'" in t
    assert "incluir_resumen: !!incluirResumen" in t
    assert "responseType: 'blob'" in t
    assert "window.URL.createObjectURL(blob)" in t
    assert "link.download = nombre" in t
    assert "'pedidos_confirmados'" in t and "_resumen" in t
    assert "pasaron a Preparado" in t
    assert "const generandoPdf = ref(false)" in t
    # Se mantiene el menú de Nuevos y su contrato.
    assert 'aria-label="Opciones de pedidos nuevos"' in t
    assert "ejecutarLote('confirmar_todos', col)" in t


def test_pdf_backend_genera_tickets_y_transiciona():
    pdf = _texto(PDF)
    router = _texto(ROUTER)
    assert "def pedidos_confirmados_pdf(pedidos, incluir_resumen: bool = False) -> bytes" in pdf
    assert "def _story_pedido_entrega(pedido)" in pdf
    assert "def _story_resumen_pedidos(pedidos)" in pdf
    assert "RESUMEN DE PEDIDOS CONFIRMADOS" in pdf
    assert "Productos a preparar" in pdf
    assert "FrameBreak()" in pdf  # dos A5 por hoja A4
    assert "def _story_documento(" in pdf

    assert '@router.post("/pipeline/pdf")' in router
    assert "class PipelinePdfRequest(BaseModel)" in router
    assert "documentos_pdf.pedidos_confirmados_pdf(" in router
    assert 'pedido.estado = "PREPARADO"' in router
    assert "pedido.remito_impreso = True" in router
    assert '"hasta": "PREPARADO"' in router
    assert '"lote": "pdf_pedidos"' in router
    assert '"X-Pedidos-Incluidos"' in router
    assert "Content-Disposition" in router


def test_barra_inferior_sin_boton_caja():
    t = _texto(BOTTOM_NAV)
    assert "'/caja'" not in t
    assert "label: 'Caja'" not in t
    assert "fa-vault" not in t
    assert 'v-if="visibles.length"' in t
