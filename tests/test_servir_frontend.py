"""Cómo se entrega la app: nada fuera de dist y sin versiones viejas trabadas."""
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.main import app

RAIZ = Path(__file__).resolve().parents[1]
DIST = (RAIZ / "frontend" / "dist").resolve()
SERVIR = next(r.endpoint for r in app.routes if getattr(r, "path", "") == "/app/{full_path:path}")
RAIZ_APP = next(r.endpoint for r in app.routes if getattr(r, "path", "") == "/app")


def _correr(corrutina):
    """La función no espera nada: se corre sin event loop (la suite bloquea la red)."""
    with pytest.raises(StopIteration) as fin:
        corrutina.send(None)
    return fin.value.value


def _estado(full_path):
    try:
        corrutina = SERVIR(full_path)
        corrutina.send(None)
    except StopIteration as fin:
        return Path(fin.value.path).resolve()
    except HTTPException as e:
        return e.status_code


@pytest.mark.parametrize("ruta", [
    "../package.json",
    "../../app/config.py",
    "assets/../../../app/config.py",
    "../dist-otra/x.js",
    (RAIZ / "app" / "config.py").as_posix(),
    "/etc/passwd",
    "assets/x\0.js",
])
def test_no_entrega_archivos_fuera_de_la_app(ruta):
    assert _estado(ruta) == 404


def test_barra_invertida_no_sale_de_la_app():
    # En Windows es separador; en Linux es un nombre que no existe.
    assert _estado("..\\..\\app\\config.py") in (404, DIST / "index.html")


@pytest.mark.parametrize("ruta", ["", "pedidos/nuevo", "index.html", "sw.js"])
def test_la_pagina_principal_se_revisa_siempre(ruta):
    r = _correr(SERVIR(ruta))
    assert r.headers["cache-control"] == "no-cache"
    esperado = "sw.js" if ruta == "sw.js" else "index.html"
    assert Path(r.path).name == esperado


def test_app_sin_barra_tambien_se_revisa():
    assert _correr(RAIZ_APP()).headers["cache-control"] == "no-cache"


def test_un_archivo_que_ya_no_existe_da_404():
    assert _estado("assets/NoExiste-abc123.js") == 404


def test_los_archivos_con_hash_se_guardan():
    archivo = next((DIST / "assets").glob("*.js")).name
    r = _correr(SERVIR(f"assets/{archivo}"))
    assert Path(r.path).name == archivo
    assert "immutable" in r.headers["cache-control"]


def test_si_falla_la_carga_hay_salida():
    app_vue = (RAIZ / "frontend/src/App.vue").read_text(encoding="utf-8")
    router = (RAIZ / "frontend/src/router/index.js").read_text(encoding="utf-8")
    assert 'v-if="fallaCarga"' in app_vue and '@click="reintentarCarga"' in app_vue
    assert "k.endsWith('-static')" in router, "no borrar los datos offline"
