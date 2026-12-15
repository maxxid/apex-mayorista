import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.auth.security import hash_password
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.usuario import Sucursal, Usuario
from app.routers import productos as productos_router
from app.schemas.producto import ProductoUpdate
from app.services import precio_service, producto_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_precio", nombre="Admin", password_hash=hash_password("x"),
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_precio").first()


def _lista(db):
    return db.query(ListaPrecio).first()


def _producto(db, codigo, precio_venta=0.0, precio_unidad=None, precio_bulto=None,
              factor=12, activo=True):
    p = producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_venta,
        "precio_unidad": precio_unidad,
        "precio_bulto": precio_bulto,
        "unidades_por_bulto": factor,
        "cantidad_inicial": 0,
    })
    if not activo:
        p.activo = False
        db.commit()
    return p


def _fila(db, producto_id):
    return (
        db.query(PrecioProducto)
        .filter(
            PrecioProducto.producto_id == producto_id,
            PrecioProducto.lista_precio_id == _lista(db).id,
        )
        .first()
    )


def test_editar_solo_precio_venta_sincroniza_lista_y_conserva_bulto(db):
    p = _producto(db, "PR-1", precio_venta=100, precio_unidad=100, precio_bulto=1200)

    producto_service.actualizar_producto(db, p, {"precio_venta": 150})

    assert p.precio_venta == 150
    fila = _fila(db, p.id)
    assert fila.precio_unidad == 150
    assert fila.precio_bulto == 1200
    assert precio_service.resolver_precio(db, p, "unidad") == 150
    assert precio_service.resolver_precio(db, p, "bulto") == 1200


def test_editar_solo_precio_venta_sin_fila_usa_nuevo_precio(db):
    p = _producto(db, "PR-2", precio_venta=80, precio_unidad=None, precio_bulto=None)
    assert _fila(db, p.id) is None

    producto_service.actualizar_producto(db, p, {"precio_venta": 95})

    assert p.precio_venta == 95
    assert precio_service.resolver_precio(db, p, "unidad") == 95


def test_editar_solo_precio_unidad_no_borra_bulto(db):
    p = _producto(db, "PR-3", precio_venta=100, precio_unidad=100, precio_bulto=1200)

    producto_service.actualizar_producto(db, p, {"precio_unidad": 110})

    fila = _fila(db, p.id)
    assert p.precio_venta == 100
    assert fila.precio_unidad == 110
    assert fila.precio_bulto == 1200


def test_editar_solo_precio_bulto_no_toca_unidad(db):
    p = _producto(db, "PR-4", precio_venta=100, precio_unidad=90, precio_bulto=1200)

    producto_service.actualizar_producto(db, p, {"precio_bulto": 1300})

    fila = _fila(db, p.id)
    assert fila.precio_unidad == 90
    assert fila.precio_bulto == 1300


def test_precio_unidad_vacio_usa_precio_venta_y_bulto_se_puede_limpiar(db):
    p = _producto(db, "PR-5", precio_venta=100, precio_unidad=90, precio_bulto=1200)

    producto_service.actualizar_producto(
        db, p, {"precio_venta": 200, "precio_unidad": None, "precio_bulto": None}
    )

    fila = _fila(db, p.id)
    assert fila.precio_unidad == 200
    assert fila.precio_bulto is None


def test_respuesta_del_put_incluye_precios_guardados(db):
    admin = _admin(db)
    p = _producto(db, "PR-6", precio_venta=100, precio_unidad=100, precio_bulto=1200)

    resp = productos_router.actualizar(
        p.id, ProductoUpdate(precio_venta=175), db, admin
    )

    assert resp.data.precio_venta == 175
    assert resp.data.precio_unidad == 175
    assert resp.data.precio_bulto == 1200


def test_aumento_masivo_incluye_productos_sin_fila_en_la_lista(db):
    lista = _lista(db)
    con_fila = _producto(db, "AUM-1", precio_venta=100, precio_unidad=100, precio_bulto=1200)
    sin_fila = _producto(db, "AUM-2", precio_venta=200, precio_unidad=None, precio_bulto=None)
    _producto(db, "AUM-3", precio_venta=0, precio_unidad=None, precio_bulto=None)
    _producto(db, "AUM-4", precio_venta=500, precio_unidad=500, activo=False)

    filas = precio_service.previsualizar_aumento(db, lista.id, 10)
    por_id = {f["producto_id"]: f for f in filas}
    assert set(por_id) == {con_fila.id, sin_fila.id}
    assert por_id[con_fila.id]["precio_unidad_nuevo"] == 110
    assert por_id[con_fila.id]["precio_bulto_nuevo"] == 1320
    assert por_id[sin_fila.id]["precio_unidad_viejo"] == 200
    assert por_id[sin_fila.id]["precio_unidad_nuevo"] == 220

    afectados = precio_service.aplicar_aumento(db, lista.id, 10)
    assert afectados == 2

    fila_nueva = _fila(db, sin_fila.id)
    assert fila_nueva is not None
    assert fila_nueva.precio_unidad == 220
    assert fila_nueva.precio_bulto is None
    assert precio_service.resolver_precio(db, sin_fila, "unidad") == 220
    assert precio_service.resolver_precio(db, con_fila, "bulto") == 1320
