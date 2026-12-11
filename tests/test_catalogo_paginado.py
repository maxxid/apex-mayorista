import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.categoria import Categoria
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.producto import Producto
from app.models.subzona import Subzona
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import clientes as router_clientes
from app.services import pedido_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_cat", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db):
    return db.query(Usuario).filter(Usuario.username == "admin_cat").first()


def _cliente(db, nombre="Kiosco", zona=None, subzona=None, orden=None):
    lista = db.query(ListaPrecio).first()
    c = Cliente(
        nombre=nombre,
        numero_documento=f"DOC-{nombre}",
        zona_id=zona.id if zona else None,
        subzona_id=subzona.id if subzona else None,
        orden=orden,
        lista_precio_id=lista.id,
        activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, nombre, categoria=None, marca=None, precio=100.0, codigo=None):
    p = Producto(
        codigo_barras=codigo or f"COD-{nombre}",
        nombre=nombre,
        marca=marca,
        categoria_id=categoria.id if categoria else None,
        precio_venta=precio,
        stock_actual=10,
        controla_stock=True,
        activo=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def test_catalogo_pagina_y_total(db):
    cliente = _cliente(db)
    for i in range(5):
        _producto(db, f"Producto {i:02d}")

    filas, total = pedido_service.catalogo_para_cliente(
        db, cliente, page=1, page_size=2
    )
    assert total == 5
    assert len(filas) == 2
    assert filas[0]["nombre"] == "Producto 00"

    filas2, total2 = pedido_service.catalogo_para_cliente(
        db, cliente, page=3, page_size=2
    )
    assert total2 == 5
    assert len(filas2) == 1
    assert filas2[0]["nombre"] == "Producto 04"


def test_catalogo_busqueda_servidor_encuentra_fuera_de_pagina(db):
    cliente = _cliente(db)
    for i in range(10):
        _producto(db, f"Producto {i:02d}")
    _producto(db, "Zeta Especial", codigo="Z-999")

    filas, total = pedido_service.catalogo_para_cliente(
        db, cliente, search="Zeta", page=1, page_size=2
    )
    assert total == 1
    assert [f["nombre"] for f in filas] == ["Zeta Especial"]


def test_catalogo_filtra_categoria_y_marca(db):
    cliente = _cliente(db)
    bebidas = Categoria(nombre="Bebidas", activo=True)
    almacen = Categoria(nombre="Almacén", activo=True)
    db.add_all([bebidas, almacen])
    db.commit()
    _producto(db, "Coca", categoria=bebidas, marca="Coca-Cola")
    _producto(db, "Pepsi", categoria=bebidas, marca="Pepsi")
    _producto(db, "Arroz", categoria=almacen, marca="Gallo")

    filas, total = pedido_service.catalogo_para_cliente(
        db, cliente, categoria_id=bebidas.id
    )
    assert total == 2
    assert {f["nombre"] for f in filas} == {"Coca", "Pepsi"}
    assert all(f["categoria_id"] == bebidas.id for f in filas)

    filas, total = pedido_service.catalogo_para_cliente(
        db, cliente, marca="Pepsi"
    )
    assert total == 1
    assert filas[0]["nombre"] == "Pepsi"


def test_catalogo_ordena_por_precio_de_la_lista(db):
    cliente = _cliente(db)
    caro = _producto(db, "Caro", precio=100)
    barato = _producto(db, "Barato", precio=100)
    lista = db.query(ListaPrecio).first()
    db.add_all([
        PrecioProducto(producto_id=caro.id, lista_precio_id=lista.id, precio_unidad=500, activo=True),
        PrecioProducto(producto_id=barato.id, lista_precio_id=lista.id, precio_unidad=100, activo=True),
    ])
    db.commit()

    filas, _ = pedido_service.catalogo_para_cliente(
        db, cliente, orden="precio_asc"
    )
    assert [f["nombre"] for f in filas] == ["Barato", "Caro"]

    filas, _ = pedido_service.catalogo_para_cliente(
        db, cliente, orden="precio_desc"
    )
    assert [f["nombre"] for f in filas] == ["Caro", "Barato"]


def test_catalogo_precios_por_ids(db):
    cliente = _cliente(db)
    a = _producto(db, "Uno")
    _producto(db, "Dos")

    filas = pedido_service.catalogo_por_ids(db, cliente, [a.id])
    assert len(filas) == 1
    assert filas[0]["id"] == a.id


def test_clientes_busca_por_codigo_de_cliente(db):
    zona = Zona(nombre="Zona A", codigo="A", activo=True)
    db.add(zona)
    db.commit()
    sub = Subzona(zona_id=zona.id, nombre="Norte", codigo="a", activo=True)
    db.add(sub)
    db.commit()
    cliente = _cliente(db, "Kiosco Código", zona=zona, subzona=sub, orden=1)
    assert cliente.codigo_cliente == "Aa001"

    resp = router_clientes.listar(
        search="Aa001", zona_id=None, subzona_id=None, sin_zona=False,
        dia_visita=None, lista_precio_id=None, order_by="codigo",
        page=1, page_size=50, db=db, user=_user(db),
    )
    assert [c["nombre"] for c in resp.data] == ["Kiosco Código"]


def test_clientes_filtra_sin_zona(db):
    zona = Zona(nombre="Zona A", codigo="A", activo=True)
    db.add(zona)
    db.commit()
    _cliente(db, "Con zona", zona=zona, orden=1)
    _cliente(db, "Sin zona")

    resp = router_clientes.listar(
        search=None, zona_id=None, subzona_id=None, sin_zona=True,
        dia_visita=None, lista_precio_id=None, order_by="codigo",
        page=1, page_size=50, db=db, user=_user(db),
    )
    assert [c["nombre"] for c in resp.data] == ["Sin zona"]
