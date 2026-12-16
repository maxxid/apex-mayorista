"""Catálogo sin cliente: usa la lista de precios default."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.auth.security import hash_password
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Sucursal, Usuario
from app.routers import pedidos as router_pedidos
from app.services import pedido_service, producto_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_cat", nombre="Admin", password_hash=hash_password("x"),
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _producto(db, codigo="CAT-1", precio_venta=100, precio_unidad=150, precio_bulto=1800):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_venta,
        "unidades_por_bulto": 12,
        "precio_unidad": precio_unidad,
        "precio_bulto": precio_bulto,
        "cantidad_inicial": 10,
    })


def test_catalogo_sin_cliente_usa_lista_default(db):
    p = _producto(db)
    filas, total = pedido_service.catalogo_para_cliente(db, None, page=1, page_size=50)
    assert total == 1
    fila = filas[0]
    assert fila["id"] == p.id
    assert fila["precio_unidad"] == pytest.approx(150)
    assert fila["precio_bulto"] == pytest.approx(1800)
    assert fila["disponible"] == pytest.approx(10)


def test_router_catalogo_acepta_cliente_id_none(db):
    admin = db.query(Usuario).filter(Usuario.username == "admin_cat").first()
    _producto(db, "CAT-2")
    resp = router_pedidos.catalogo(
        cliente_id=None, search=None, categoria_id=None, marca=None,
        solo_stock=False, stock_bajo=False, orden="nombre_asc",
        page=1, page_size=50, db=db, user=admin,
    )
    assert resp.total == 1
    assert resp.data[0]["precio_unidad"] == pytest.approx(150)

    filas = pedido_service.catalogo_por_ids(db, None, [resp.data[0]["id"]])
    assert filas[0]["precio_unidad"] == pytest.approx(150)
