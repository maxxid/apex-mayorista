"""Contrato: los sheets de Autoventa bloquean el scroll del fondo mientras están abiertos."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMPONENTES = RAIZ / "frontend" / "src" / "components" / "autoventa"
COMPOSABLE = RAIZ / "frontend" / "src" / "composables" / "useScrollLock.js"


def _texto(path):
    return path.read_text(encoding="utf-8")


def test_composable_bloquea_body_html_y_contenedores_del_shell():
    t = _texto(COMPOSABLE)
    assert "export function useScrollLock" in t
    assert "body.style.overflow = 'hidden'" in t
    assert "html.style.overflow = 'hidden'" in t
    assert "querySelectorAll('#app .overflow-y-auto, #app .overflow-auto')" in t
    assert "item.el.style.overflowY = 'hidden'" in t
    assert "document.body.style.overflow = prev.body.overflow" in t
    assert "lockCount" in t
    assert "onUnmounted" in t


def test_sheets_de_cliente_y_autoventa_usan_scroll_lock():
    archivos = [
        "ClientInfoSheet.vue",
        "ClientAddressSheet.vue",
        "ClientCuentaCorrienteSheet.vue",
        "ClientEditSheet.vue",
        "ClientHistorySheet.vue",
        "ClientPickerSheet.vue",
        "CartSheet.vue",
        "CobrarSaldoSheet.vue",
        "NoCompraSheet.vue",
    ]
    for nombre in archivos:
        t = _texto(COMPONENTES / nombre)
        assert "import { useScrollLock } from '@/composables/useScrollLock'" in t, nombre
        assert "useScrollLock(() => props.open)" in t, nombre
        # La lista del selector de cliente se desplaza dentro de ClientesPorVisita.
        lista = _texto(COMPONENTES.parent / "ui" / "ClientesPorVisita.vue") if "<ClientesPorVisita" in t else t
        assert "overscroll-contain" in lista, nombre
