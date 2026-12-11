import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.auth.security import hash_password
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.services import caja_service, lote_service, venta_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db) -> Usuario:
    u = Usuario(
        username="admin_stock",
        password_hash=hash_password("admin"),
        nombre="Admin",
        rol="admin",
        activo=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _producto(db, *, stock=100, unidades_por_bulto=12) -> Producto:
    p = Producto(
        codigo_barras="779000009999",
        nombre="Producto test",
        precio_venta=10.0,
        precio_costo=6.0,
        stock_actual=0,
        controla_stock=True,
        unidades_por_bulto=unidades_por_bulto,
        activo=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    lote_service.crear_lote(db, producto_id=p.id, codigo_lote="L1", cantidad=stock)
    db.refresh(p)
    return p


def _vender(db, user, prod, cantidad, unidad="unidad"):
    venta = venta_service.crear_venta(db, usuario_id=user.id)
    venta_service.agregar_item(
        db, venta, prod.id, cantidad, precio_unitario=10.0, unidad_pedido=unidad
    )
    venta_service.confirmar_venta(
        db, venta, medio_pago="efectivo", usuario_id=user.id,
        verificar_caja=False, registrar_caja=False, emitir_afip=False,
    )
    return venta


def test_venta_unidades_descuenta_stock_una_sola_vez(db):
    user = _admin(db)
    prod = _producto(db, stock=100)

    _vender(db, user, prod, 2, "unidad")

    db.refresh(prod)
    assert prod.stock_actual == 98.0


def test_venta_bultos_descuenta_stock_una_sola_vez(db):
    user = _admin(db)
    prod = _producto(db, stock=100)

    _vender(db, user, prod, 2, "bulto")

    db.refresh(prod)
    assert prod.stock_actual == 76.0


def test_anular_venta_restaura_stock_una_sola_vez(db):
    user = _admin(db)
    prod = _producto(db, stock=100)
    caja_service.abrir_caja(db, monto_inicial=0, usuario_id=user.id, sucursal_id=1)

    venta = _vender(db, user, prod, 2, "unidad")
    db.refresh(prod)
    assert prod.stock_actual == 98.0

    venta_service.anular_venta(db, venta, usuario_id=user.id)

    db.refresh(prod)
    assert prod.stock_actual == 100.0
