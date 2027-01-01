"""Contratos de impresión ESC/POS de Autoventa.

No hay arnés JS, así que se verifican las invariantes críticas del generador y
de la integración, las que rompen tickets en una impresora real.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PRINTER = RAIZ / "frontend" / "src" / "composables" / "useBluetoothPrinter.js"
SHEET = RAIZ / "frontend" / "src" / "components" / "autoventa" / "PrinterSheet.vue"
PREVIEW = RAIZ / "frontend" / "src" / "components" / "autoventa" / "TicketPreview.vue"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_no_usa_doble_ancho_que_desborda_el_papel():
    """GS ! 0x11 duplica el ancho y parte en dos líneas de 32/48 columnas."""
    texto = _texto(PRINTER)
    assert "0x11" not in texto, "volvió el modo 2x2 que desborda el ticket"
    assert "0x1D, 0x21, on ? 0x01 : 0x00" in texto, "doble altura sin cambiar ancho"
    assert "0x01" in texto


def test_chunks_ble_seguros_y_pagina_cp850():
    texto = _texto(PRINTER)
    assert "const CHUNK_BYTES = 20" in texto, "BLE default MTU exige chunks chicos"
    assert "0x1B, 0x74, 0x02" in texto, "sin ESC t 2 los acentos salen raros"
    assert "0000ffe0-0000-1000-8000-00805f9b34fb" in texto, "falta servicio BLE común (HM-10)"
    assert "PREFERRED_CHAR_UUIDS" in texto, "no prioriza características de escritura conocidas"


def test_cola_pendiente_se_imprime_al_conectar():
    texto = _texto(SHEET)
    assert "flushPendientes" in texto
    assert "await printer.connect()" in texto
    assert "printer.printPending()" in texto
    assert "printer.setEnabled(true)" in texto, "conectar debería dejar la impresora activa"


def test_ticket_preview_tiene_fallback_sistema():
    texto = _texto(PREVIEW)
    assert "imprimirSistema" in texto, "falta impresión por diálogo del sistema para USB/red/PDF"
    assert "window.print()" in texto or "w.print()" in texto
    assert "emit('imprimir')" in texto, "sigue estando el botón Bluetooth"


def test_firma_de_apex_al_pie_de_todos_los_tickets():
    marca = _texto(RAIZ / "frontend/src/config/marca.js")
    version = re.search(r"VERSION_SISTEMA = '([^']+)'", marca).group(1)
    assert "`Sist. Apex Jujuy v${VERSION_SISTEMA}`" in marca
    assert len(f"Sist. Apex Jujuy v{version}") <= 32, "no entra en papel de 58 mm"
    modal = RAIZ / "frontend/src/components/layout/TicketModal.vue"
    for archivo in (PRINTER, PREVIEW, modal):
        assert "FIRMA_TICKET" in _texto(archivo)


def test_detalles_del_ticket_salen_en_impresion_preview_modal_y_ajustes():
    printer = _texto(PRINTER)
    assert "export function detallesTicket(ticket)" in printer
    assert "Alias: ${v}" in printer and "Titular: ${v}" in printer and "Teléfono: ${v}" in printer
    assert "const detalles = detallesTicket(ticket)" in printer
    assert "ticket_aliases" in printer and "ticket_titulares" in printer and "ticket_telefonos" in printer

    preview = _texto(PREVIEW)
    assert "detallesTicket" in preview and "const detalles = detallesTicket(t)" in preview

    modal = _texto(RAIZ / "frontend/src/components/layout/TicketModal.vue")
    assert "detallesTicket = computed" in modal and "Alias: ${v}" in modal
    assert "v-for=\"d in detallesTicket\"" in modal

    ajustes = _texto(RAIZ / "frontend/src/views/AjustesView.vue")
    for clave in (
        "ticket_alias_1", "ticket_alias_2", "ticket_alias_3",
        "ticket_titular_1", "ticket_titular_2", "ticket_titular_3",
        "ticket_telefono_1", "ticket_telefono_2", "ticket_telefono_3",
    ):
        assert f"v-model=\"config.{clave}\"" in ajustes
        assert f"'{clave}'" in ajustes
    assert "Detalles para transferencias y contacto" in ajustes
    assert "hasta 3 de cada uno" in ajustes

    store = _texto(RAIZ / "frontend/src/stores/autoventa.js")
    assert "ticket_aliases: base.ticket_aliases || []" in store
    assert "ticket_aliases: resultado.ticket?.ticket_aliases" in store


def test_ticket_de_ventas_lleva_producto_y_fecha_legible():
    """La API manda `producto_nombre` y fecha ISO en UTC; el ticket usa `nombre`."""
    vista = _texto(RAIZ / "frontend/src/views/VentasView.vue")
    ticket = vista.split("function verTicket(row)")[1].split("showTicket.value = true")[0]
    assert "nombre: i.producto_nombre" in ticket
    assert "formatDateTime(row.fecha)" in ticket
