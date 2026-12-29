"""Script de reconciliación `productos.stock_actual` vs lotes activos.

- Dry-run por defecto: informa los desfasajes sin tocar la base.
- `--aplicar` corrige solo `stock_actual` desde los lotes (los lotes son la
  verdad) y solo en productos que controlan stock y tienen lotes.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.lote import Lote
from app.models.producto import Producto
from scripts import sincronizar_stock


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _producto(db, codigo, stock, controla=True):
    p = Producto(
        codigo_barras=codigo,
        nombre=f"Producto {codigo}",
        precio_venta=100.0,
        controla_stock=controla,
        stock_actual=stock,
        activo=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _lote(db, producto, cantidad, activo=True):
    lote = Lote(
        producto_id=producto.id,
        codigo_lote="L-1",
        cantidad_inicial=cantidad,
        cantidad_actual=cantidad,
        activo=activo,
    )
    db.add(lote)
    db.commit()
    db.refresh(lote)
    return lote


def test_dry_run_informa_desfasajes_sin_modificar(db):
    desfasado = _producto(db, "S-1", stock=10)
    _lote(db, desfasado, 7)
    ok = _producto(db, "S-2", stock=5)
    _lote(db, ok, 5)

    res = sincronizar_stock.sincronizar_stock(db, aplicar=False)

    assert res["revisados"] == 2
    assert res["consistentes"] == 1
    assert res["desfasados"] == 1
    assert res["corregidos"] == 0
    assert res["cambios"][0]["id"] == desfasado.id
    assert res["cambios"][0]["actual"] == 10
    assert res["cambios"][0]["lotes"] == 7
    assert res["cambios"][0]["diff"] == 3
    db.refresh(desfasado)
    assert desfasado.stock_actual == 10  # dry-run no tocó la columna


def test_aplicar_corrige_solo_productos_con_lotes_y_control_stock(db):
    # Columna por encima de los lotes y columna por debajo: ambas se corrigen.
    encima = _producto(db, "S-3", stock=10)
    _lote(db, encima, 7)
    debajo = _producto(db, "S-4", stock=2)
    _lote(db, debajo, 9)
    # Un lote inactivo no suma; la columna queda en la suma de activos.
    con_inactivo = _producto(db, "S-5", stock=8)
    _lote(db, con_inactivo, 3)
    _lote(db, con_inactivo, 99, activo=False)
    # Sin lotes: el script no lo inventa ni lo pone en cero.
    sin_lotes = _producto(db, "S-6", stock=4)
    # No controla stock: se deja igual aunque tenga lotes.
    sin_control = _producto(db, "S-7", stock=15, controla=False)
    _lote(db, sin_control, 2)

    res = sincronizar_stock.sincronizar_stock(db, aplicar=True)

    assert res["aplicado"] is True
    assert res["desfasados"] == 3
    assert res["corregidos"] == 3
    db.refresh(encima); db.refresh(debajo); db.refresh(con_inactivo)
    db.refresh(sin_lotes); db.refresh(sin_control)
    assert encima.stock_actual == 7
    assert debajo.stock_actual == 9
    assert con_inactivo.stock_actual == 3
    assert sin_lotes.stock_actual == 4
    assert sin_control.stock_actual == 15

    # Idempotente: una segunda pasada no encuentra nada para corregir.
    res2 = sincronizar_stock.sincronizar_stock(db, aplicar=True)
    assert res2["desfasados"] == 0
    assert res2["corregidos"] == 0


def test_main_es_dry_run_por_defecto_y_aplicar_guarda(db, monkeypatch, capsys):
    import app.database as database

    p = _producto(db, "S-8", stock=10)
    _lote(db, p, 6)
    monkeypatch.setattr(database, "SessionLocal", lambda: db)

    assert sincronizar_stock.main([]) == 0
    assert "Dry-run" in capsys.readouterr().out
    assert db.get(Producto, p.id).stock_actual == 10

    assert sincronizar_stock.main(["--aplicar"]) == 0
    assert db.get(Producto, p.id).stock_actual == 6
