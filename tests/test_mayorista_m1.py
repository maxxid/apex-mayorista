"""Fase M1 — precios por lista, bultos y actualización masiva.

Cubre la resolución de precio (unidad/bulto/fallback), la venta por bulto con
descuento de stock en unidades base, la no-regresión de la venta por unidad y
la vista previa + aplicación de un aumento porcentual sobre una lista.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  registra todos los modelos
from app.database import Base
from app.models.usuario import Sucursal, Usuario
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.services import caja_service, precio_service, producto_service, venta_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.flush()
        session.add(Usuario(
            username="admin_m1", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _usuario(db):
    return db.query(Usuario).filter(Usuario.username == "admin_m1").first()


def _producto(db, codigo, precio_venta=100.0, factor=1, precio_unidad=None,
              precio_bulto=None, stock=100.0):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_venta,
        "unidades_por_bulto": factor,
        "precio_unidad": precio_unidad,
        "precio_bulto": precio_bulto,
        "cantidad_inicial": stock,
        "categoria_id": None,
    })


def _venta(db):
    return venta_service.crear_venta(db, usuario_id=_usuario(db).id, sucursal_id=1)


class TestResolverPrecio:
    def test_unidad_usa_precio_de_la_lista(self, db):
        p = _producto(db, "RES-1", precio_venta=100, factor=12,
                      precio_unidad=90, precio_bulto=1000)
        assert precio_service.resolver_precio(db, p, "unidad") == 90

    def test_bulto_usa_precio_bulto_cargado(self, db):
        p = _producto(db, "RES-2", precio_venta=100, factor=12,
                      precio_unidad=90, precio_bulto=1000)
        assert precio_service.resolver_precio(db, p, "bulto") == 1000

    def test_bulto_sin_precio_bulto_cae_a_unidad_por_factor(self, db):
        p = _producto(db, "RES-3", precio_venta=100, factor=6,
                      precio_unidad=50, precio_bulto=None)
        assert precio_service.resolver_precio(db, p, "bulto") == 300

    def test_fallback_a_precio_venta_sin_precio_en_la_lista(self, db):
        p = _producto(db, "RES-4", precio_venta=80, factor=6)
        assert precio_service.resolver_precio(db, p, "unidad") == 80
        assert precio_service.resolver_precio(db, p, "bulto") == 480


class TestVentaPorBulto:
    def test_dos_bultos_descuentan_24_y_cobran_2_por_precio_bulto(self, db):
        caja_service.abrir_caja(db, 0.0, _usuario(db).id)
        p = _producto(db, "BUL-1", precio_venta=100, factor=12,
                      precio_unidad=100, precio_bulto=1200, stock=100)

        venta = _venta(db)
        item = venta_service.agregar_item(
            db, venta, p.id, cantidad=2, unidad_pedido="bulto"
        )
        venta = venta_service.confirmar_venta(db, venta, medio_pago="efectivo")

        assert item.unidad_pedido == "bulto"
        assert item.unidades_por_bulto == 12
        assert item.precio_unitario == 1200
        assert item.subtotal == 2400
        assert venta.total == 2400
        assert producto_service._suma_lotes_activos(db, p.id) == 76

    def test_venta_por_unidad_no_cambia(self, db):
        caja_service.abrir_caja(db, 0.0, _usuario(db).id)
        p = _producto(db, "UNI-1", precio_venta=100, factor=12, stock=100)

        venta = _venta(db)
        item = venta_service.agregar_item(db, venta, p.id, cantidad=3)
        venta = venta_service.confirmar_venta(db, venta, medio_pago="efectivo")

        assert item.unidad_pedido == "unidad"
        assert item.unidades_por_bulto is None
        assert item.precio_unitario == 100
        assert venta.total == 300
        assert producto_service._suma_lotes_activos(db, p.id) == 97


class TestAumentoMasivo:
    def test_preview_y_aplicar_10_por_ciento(self, db):
        lista = precio_service.obtener_lista_default(db)
        _producto(db, "AUM-1", precio_venta=100, factor=12,
                  precio_unidad=100, precio_bulto=1200)
        _producto(db, "AUM-2", precio_venta=200, factor=6,
                  precio_unidad=200, precio_bulto=2400)

        filas = precio_service.previsualizar_aumento(db, lista.id, 10)
        por_nombre = {f["nombre"].lower(): f for f in filas}
        f1 = por_nombre["producto aum-1"]
        assert f1["precio_unidad_viejo"] == 100
        assert f1["precio_unidad_nuevo"] == 110
        assert f1["precio_bulto_nuevo"] == 1320

        afectados = precio_service.aplicar_aumento(db, lista.id, 10)
        assert afectados == 2

        precios = {
            pp.producto_id: pp
            for pp in db.query(PrecioProducto).filter(
                PrecioProducto.lista_precio_id == lista.id
            ).all()
        }
        valores_unidad = sorted(pp.precio_unidad for pp in precios.values())
        assert valores_unidad == [110, 220]
