"""Despacho: modal de remitos (PDF / Impresora BT) y acceso a la ubicación.

Los contratos verifican lo que no puede romperse: todo botón de remito pasa
por el modal, la impresión Bluetooth usa el mismo generador ESC/POS térmico y
la ubicación aparece como botón chico solo en la solapa Por entregar.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESPACHO = RAIZ / "frontend" / "src" / "views" / "DespachoView.vue"
TARJETA = RAIZ / "frontend" / "src" / "components" / "despacho" / "PedidoTarjeta.vue"
PRINTER = RAIZ / "frontend" / "src" / "composables" / "useBluetoothPrinter.js"
ROUTER = RAIZ / "app" / "routers" / "despacho.py"


def _texto(path):
    t = path.read_text(encoding="utf-8")
    assert "\ufffd" not in t, f"mojibake en {path}"
    return t


def test_botones_de_remito_abren_modal_con_pdf_e_impresora_bt():
    texto = _texto(DESPACHO)
    assert len(re.findall(r'@click="abrirRemito\(', texto)) >= 3, "algún Remito sigue yendo directo al PDF"
    assert not re.search(r"\bimprimir\(", texto), "no debe quedar el atajo viejo que salteaba el modal"
    assert 'titulo="Remitos' not in texto or "tituloRemito" in texto

    modal = texto.split('<PosSheet :model-value="remito !== null"', 1)[1].split("</PosSheet>", 1)[0]
    assert "sacarRemitoPdf" in modal and "imprimirRemitosBt" in modal
    assert re.search(r"</i>\s*PDF", modal)
    assert "Impresora BT" in modal
    assert "printer.supported.value" in modal, "en navegadores sin Web Bluetooth debe explicar que use PDF"


def test_impresora_bt_arma_un_remito_termico_y_marca_impreso():
    texto = _texto(PRINTER)
    assert "export function buildRemitoEscPos" in texto
    assert "REMITO / BOLETA DE ENTREGA" in texto
    assert "Firma cliente:" in texto
    assert "hayEntregas" in texto, "debe remitir solo lo entregado si hubo entrega parcial"
    assert "printRemito" in texto
    assert "printer.printRemito(p, negocio.value)" in _texto(DESPACHO)
    assert "/api/despacho/remitos/impresos" in _texto(DESPACHO)

    router = _texto(ROUTER)
    assert '@router.post("/remitos/impresos"' in router
    assert "marcar_remitos_impresos(db, pedidos, True)" in router


def test_como_llegar_modificar_y_descartar_son_solo_icono_con_etiqueta():
    vista = _texto(DESPACHO)
    tarjeta = _texto(TARJETA)

    modificar = next(l for l in vista.splitlines() if 'aria-label="Modificar"' in l)
    assert "w-11 h-11 px-0" in modificar and "fa-pen" in modificar
    assert ">Modificar<" not in modificar, "el botón Modificar debe ser solo ícono"

    assert "soloIcono: true" in vista, "Descartar debe marcarse como solo ícono"
    descartar = next(l for l in vista.splitlines() if "retroceso(p).soloIcono ? 'w-11 px-0'" in l)
    assert ':aria-label="retroceso(p).label"' in descartar and "!retroceso(p).soloIcono" in descartar

    como_llegar = next(l for l in tarjeta.splitlines() if 'aria-label="Cómo llegar"' in l)
    assert "w-11 h-11 px-0" in como_llegar and "fa-diamond-turn-right" in como_llegar
    assert ">Cómo llegar<" not in como_llegar, "el botón Cómo llegar debe ser solo ícono"


def test_ubicacion_es_boton_chico_en_la_calle_y_abre_google_maps():
    despacho = _texto(DESPACHO)
    assert despacho.count(':mostrar-ubicacion="solapa === \'entregar\'"') >= 2
    calle = despacho.split('v-if="miosEnCalleVisibles.length"', 1)[1].split("</template>", 1)[0]
    assert ':mostrar-ubicacion="true"' in calle

    tarjeta = _texto(TARJETA)
    assert "mostrarUbicacion" in tarjeta
    assert "https://www.google.com/maps/dir/?api=1&destination=" in tarjeta
    assert 'v-if="mostrarUbicacion && mapa"' in tarjeta
    assert 'target="_blank"' in tarjeta and 'rel="noopener"' in tarjeta
    assert 'aria-label="`Ver ubicación de entrega de' in tarjeta
    assert "class=\"ubicacion\"" in tarjeta
    assert re.search(r"\.ubicacion\s*\{[^}]*@apply w-10", tarjeta), "el botón de ubicación debe ser chico"
    assert "Cerrar detalle" not in tarjeta
