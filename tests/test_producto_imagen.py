"""Imágenes de productos: guardado local y set/clear de imagen_url."""

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Sucursal, Usuario
from app.auth.security import hash_password
from app.services import producto_imagen_service, producto_service


PNG_MINIMO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_guardar_imagen_valida_y_servir(tmp_path, monkeypatch):
    monkeypatch.setattr(producto_imagen_service, "IMAGENES_DIR", str(tmp_path))
    url = producto_imagen_service.guardar_imagen(7, PNG_MINIMO, "image/png")
    assert url.startswith("/media/productos/producto_7_")
    assert url.endswith(".png")
    filename = url.rsplit("/", 1)[-1]
    ruta = producto_imagen_service.ruta_archivo(filename)
    assert ruta and os.path.isfile(ruta)
    assert ".." not in ruta
    assert producto_imagen_service.ruta_archivo("../secreto.png") is None

    producto_imagen_service.eliminar_si_local(url)
    assert not os.path.exists(ruta)


def test_guardar_imagen_rechaza_tipo_invalido_o_falso(monkeypatch, tmp_path):
    monkeypatch.setattr(producto_imagen_service, "IMAGENES_DIR", str(tmp_path))
    with pytest.raises(ValueError):
        producto_imagen_service.guardar_imagen(1, PNG_MINIMO, "application/pdf")
    with pytest.raises(ValueError):
        producto_imagen_service.guardar_imagen(1, b"no es una imagen", "image/png")
    with pytest.raises(ValueError):
        producto_imagen_service.guardar_imagen(1, b"", "image/png")


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_img", nombre="Admin", password_hash=hash_password("x"),
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def test_actualizar_producto_permite_set_y_clear_de_imagen_url(db):
    p = producto_service.crear_producto(db, {
        "codigo_barras": "IMG-1",
        "nombre": "Producto con imagen",
        "precio_venta": 100,
        "cantidad_inicial": 0,
    })
    producto_service.actualizar_producto(db, p, {"imagen_url": "https://cdn.ejemplo/imagen.jpg"})
    assert p.imagen_url == "https://cdn.ejemplo/imagen.jpg"

    producto_service.actualizar_producto(db, p, {"imagen_url": None})
    assert p.imagen_url is None

    producto_service.actualizar_producto(db, p, {"imagen_url": "   "})
    assert p.imagen_url is None
