"""Reportes y rankings: un bulto son varias unidades, y el trimestre anterior es el anterior."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta, VentaItem
from app.routers import dashboard as dash

UTC = timezone.utc
AHORA = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(dash, "HOY", lambda: AHORA)
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    s.add(Sucursal(id=1, nombre="Principal"))
    s.add(Usuario(id=1, username="a", nombre="A", password_hash="x", rol="admin", activo=True))
    s.add(Producto(id=1, codigo_barras="A", nombre="Alfajor", precio_costo=60, unidades_por_bulto=12,
                   stock_actual=48, activo=True))
    s.add(Producto(id=2, codigo_barras="B", nombre="Agua", precio_costo=50, unidades_por_bulto=6,
                   stock_actual=9999, activo=True))
    s.commit()
    yield s
    s.close()


def _venta(db, numero, producto_id=1, cantidad=2, total=2000, unidad="bulto", upb=12, costo=60, fecha=AHORA):
    v = Venta(numero=numero, usuario_id=1, sucursal_id=1, estado="confirmada",
              subtotal=total, total=total, fecha=fecha)
    db.add(v)
    db.flush()
    db.add(VentaItem(venta_id=v.id, producto_id=producto_id, cantidad=cantidad, precio_unitario=total / cantidad,
                     precio_costo=costo, subtotal=total, unidad_pedido=unidad, unidades_por_bulto=upb))
    db.commit()


def _llamar(fn, db, **kw):
    return fn(db=db, user=db.get(Usuario, 1), **kw).data


def test_semanal_mensual_y_trimestral_costean_el_bulto_entero(db):
    _venta(db, "V1")
    costo = 2 * 12 * 60
    semana = _llamar(dash.semanal, db)
    assert semana["costo_actual"] == costo and semana["margen_actual"] == 2000 - costo
    assert sum(d["costo"] for d in semana["dias"]) == costo
    assert _llamar(dash.mensual, db)["margen_actual"] == 2000 - costo
    assert _llamar(dash.trimestral, db)["meses"][2]["margen"] == 2000 - costo


def test_ranking_ordena_por_unidades_reales(db):
    _venta(db, "V1")
    _venta(db, "V2", producto_id=2, cantidad=10, unidad="unidad", upb=None, costo=50)
    for datos in (_llamar(dash.semanal, db)["top_productos_semana"],
                  _llamar(dash.mensual, db)["top_productos"],
                  _llamar(dash.trimestral, db)["top_productos"]):
        assert [(p["id"], p["cantidad"]) for p in datos] == [(1, 24), (2, 10)]


def test_bulto_sin_cantidad_guardada_usa_la_del_producto(db):
    _venta(db, "V1", upb=None)
    assert _llamar(dash.mensual, db)["costo_actual"] == 2 * 12 * 60


def test_categoria_y_ritmo_de_stock_tambien_convierten(db):
    _venta(db, "V1")
    fila = _llamar(dash.por_categoria, db, periodo="mes", metrica="importe", limite=10)["categorias"][0]
    assert (fila["cantidad"], fila["costo"]) == (24, 1440)
    stock = _llamar(dash.stock_por_velocidad, db, dias=30, limite=10, solo_criticos=False)
    assert next(p for p in stock["productos"] if p["id"] == 1)["vendido_periodo"] == 24


def test_top_de_telegram_en_unidades(db):
    from app.services import telegram_bot_service
    _venta(db, "V1", fecha=datetime.now(UTC))
    assert "24 u." in telegram_bot_service._h_top(db)


@pytest.mark.parametrize("ahora,dentro,fuera", [
    (AHORA, datetime(2026, 8, 10, 15, tzinfo=UTC), datetime(2025, 8, 10, 15, tzinfo=UTC)),
    (datetime(2026, 2, 10, 15, tzinfo=UTC), datetime(2025, 11, 5, 15, tzinfo=UTC), datetime(2026, 11, 5, 15, tzinfo=UTC)),
])
def test_trimestre_anterior(db, monkeypatch, ahora, dentro, fuera):
    monkeypatch.setattr(dash, "HOY", lambda: ahora)
    _venta(db, "V1", fecha=dentro, total=700)
    _venta(db, "V2", fecha=fuera, total=9000)
    assert _llamar(dash.trimestral, db)["ventas_anterior"] == 700


def test_trimestre_anterior_no_incluye_el_mes_siguiente(db):
    _venta(db, "V1", fecha=datetime(2026, 10, 5, 15, tzinfo=UTC), total=900)
    datos = _llamar(dash.trimestral, db)
    assert datos["ventas_actual"] == 900 and datos["ventas_anterior"] == 0


def test_sin_periodo_anterior_no_inventa_porcentaje(db):
    _venta(db, "V1")
    for fn in (dash.semanal, dash.mensual, dash.trimestral):
        assert _llamar(fn, db)["diff_ventas_pct"] is None


def test_reportes_no_trae_productos_de_ejemplo():
    vue = Path(__file__).resolve().parent.parent / "frontend" / "src" / "views" / "ReportesView.vue"
    assert "Leche entera" not in vue.read_text(encoding="utf-8")
