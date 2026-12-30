"""Código interno de productos (ej. 11107 = Papas jamón serrano x gr).

- Se guarda en `productos.codigo_interno` (opcional, texto, indexado).
- El alta/edición/edición rápida lo guardan y permiten limpiarlo.
- Se busca igual que nombre, marca o código de barras en `/api/productos` y en
  el catálogo de pedidos, y en pedidos el código interno exacto va primero.
- Viaja en el catálogo offline (snapshot local) para que la búsqueda funcione
  sin señal; la migración de arranque agrega la columna a bases existentes.
"""

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - registra todas las tablas en Base.metadata
from app.database import Base
from app.models.lista_precio import ListaPrecio
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.routers import productos as productos_router
from app.schemas.producto import (
    EdicionRapidaRequest,
    ProductoCreate,
    ProductoOut,
    ProductoUpdate,
)
from app.services import catalogo_local, pedido_service, producto_service

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            id=1, username="admin_ci", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db):
    return db.query(Usuario).filter(Usuario.id == 1).first()


def _alta(db, nombre, codigo_barras, codigo_interno=None):
    data = ProductoCreate(
        nombre=nombre,
        codigo_barras=codigo_barras,
        codigo_interno=codigo_interno,
        precio_venta=100.0,
        precio_costo=50.0,
    )
    return productos_router.crear(data, db, _user(db)).data


def test_crear_editar_y_limpiar_codigo_interno(db):
    creado = _alta(db, "Papas jamon serrano x gr", "7790001111111", " 11107 ")
    assert creado.codigo_interno == "11107"
    assert ProductoOut.model_validate(creado).codigo_interno == "11107"

    editado = productos_router.actualizar(
        creado.id, ProductoUpdate(codigo_interno="A-22"), db, _user(db),
    ).data
    assert editado.codigo_interno == "A-22"

    limpio = productos_router.actualizar(
        creado.id, ProductoUpdate(codigo_interno="   "), db, _user(db),
    ).data
    assert limpio.codigo_interno is None
    db.expire_all()
    assert db.get(Producto, creado.id).codigo_interno is None


def test_listar_productos_busca_por_codigo_interno(db):
    papas = _alta(db, "Papas jamon serrano x gr", "7790001111111", "11107")
    _alta(db, "Otra cosa", "7790002222222", "22222")

    filas, total = producto_service.listar_productos(db, search="11107", page_size=50)
    assert total == 1
    assert [p.id for p in filas] == [papas.id]

    filas, total = producto_service.listar_productos(db, search="111", page_size=50)
    assert total == 1
    assert filas[0].codigo_interno == "11107"


def test_catalogo_pedidos_busca_por_codigo_interno_y_lo_prioriza(db):
    # Otro producto tiene 11107 dentro del código de barras y va primero por nombre.
    _alta(db, "Aaa producto con numero en barras", "7791110700001")
    papas = _alta(db, "Papas jamon serrano x gr", "7790001111111", "11107")
    _alta(db, "Zzz otro", "7790002222222", "99999")

    filas, total = pedido_service.catalogo_para_cliente(
        db, None, search="11107", page=1, page_size=50,
    )
    assert total == 2
    assert filas[0]["id"] == papas.id
    assert filas[0]["codigo_interno"] == "11107"
    assert filas[1]["codigo_interno"] is None

    # La búsqueda por nombre/marca sigue funcionando igual que antes.
    por_nombre, _ = pedido_service.catalogo_para_cliente(
        db, None, search="jamon", page=1, page_size=50,
    )
    assert [f["id"] for f in por_nombre] == [papas.id]


def test_snapshot_local_incluye_codigo_interno(db):
    papas = _alta(db, "Papas jamon serrano x gr", "7790001111111", "11107")
    snap = catalogo_local.snapshot_local(db)
    fila = next(p for p in snap["productos"] if p["id"] == papas.id)
    assert fila["codigo_interno"] == "11107"


def test_edicion_rapida_guarda_y_limpia_codigo_interno(db):
    p = _alta(db, "Producto", "7790001111111")
    r = productos_router.edicion_rapida(
        EdicionRapidaRequest(filas=[{"id": p.id, "codigo_interno": "11107"}]),
        db, _user(db),
    ).data
    assert r["guardados"][0]["codigo_interno"] == "11107"

    r = productos_router.edicion_rapida(
        EdicionRapidaRequest(filas=[{"id": p.id, "codigo_interno": ""}]),
        db, _user(db),
    ).data
    assert r["guardados"][0]["codigo_interno"] is None
    db.expire_all()
    assert db.get(Producto, p.id).codigo_interno is None


def test_migracion_arranque_agrega_columna_codigo_interno():
    main = (RAIZ / "app" / "main.py").read_text(encoding="utf-8")
    assert "ALTER TABLE productos ADD COLUMN codigo_interno VARCHAR(50)" in main
    assert "CREATE INDEX IF NOT EXISTS ix_productos_codigo_interno" in main
