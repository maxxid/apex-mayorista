import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.auth.security import hash_password
from app.models.cliente import Cliente
from app.models.grupo_bulto import GrupoBulto
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.routers import grupos_bulto as router_grupos
from app.routers.grupos_bulto import AsignarProductosRequest, GrupoBultoCreate
from app.services import autoventa_service, bulto_service, lote_service, pedido_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_bulto", nombre="Admin", password_hash=hash_password("x"),
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_bulto").first()


def _grupo(db, nombre="Alfajores", unidades=12):
    g = GrupoBulto(nombre=nombre, unidades_por_bulto=unidades, activo=True)
    db.add(g)
    db.commit()
    db.refresh(g)
    return g


def _producto(db, grupo, nombre, codigo, unidad, bulto_unit, stock=100):
    p = Producto(
        codigo_barras=codigo,
        nombre=nombre,
        precio_venta=unidad,
        stock_actual=0,
        controla_stock=True,
        unidades_por_bulto=12,
        grupo_bulto_id=grupo.id,
        activo=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    lista = db.query(ListaPrecio).first()
    db.add(PrecioProducto(
        producto_id=p.id,
        lista_precio_id=lista.id,
        precio_unidad=unidad,
        precio_bulto=bulto_unit * 12,
        activo=True,
    ))
    db.commit()
    lote_service.crear_lote(db, producto_id=p.id, codigo_lote="L1", cantidad=stock)
    db.refresh(p)
    return p


def _cliente(db):
    lista = db.query(ListaPrecio).first()
    c = Cliente(
        nombre="Kiosco Bulto",
        numero_documento="BULTO-1",
        lista_precio_id=lista.id,
        activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def test_bulto_calcula_completos_y_resto_proporcional():
    items = [
        {"linea_id": 0, "producto_id": 1, "grupo_bulto_id": 1, "grupo_bulto_nombre": "Alfajores",
         "grupo_unidades": 12, "cantidad_base": 10, "precio_unidad": 100, "precio_bulto_unidad": 90},
        {"linea_id": 1, "producto_id": 2, "grupo_bulto_id": 1, "grupo_bulto_nombre": "Alfajores",
         "grupo_unidades": 12, "cantidad_base": 4, "precio_unidad": 200, "precio_bulto_unidad": 180},
    ]
    calc = bulto_service.calcular(items)
    assert calc["detalle"][0]["bultos"] == 1
    assert calc["detalle"][0]["unidades_bulto"] == 12
    assert calc["detalle"][0]["faltan"] == 10
    assert calc["descuento"] == pytest.approx(154.29, abs=0.01)
    assert calc["lineas"][0]["cantidad_bulto"] == pytest.approx(8.571428)
    assert calc["lineas"][1]["cantidad_bulto"] == pytest.approx(3.428571)


def test_bulto_sin_grupo_no_descuenta():
    calc = bulto_service.calcular([
        {"linea_id": 0, "grupo_bulto_id": None, "cantidad_base": 20,
         "precio_unidad": 100, "precio_bulto_unidad": 90},
    ])
    assert calc["descuento"] == 0
    assert calc["detalle"] == []


def test_autoventa_aplica_descuento_de_bulto_mixto(db):
    admin = _admin(db)
    cliente = _cliente(db)
    grupo = _grupo(db)
    a = _producto(db, grupo, "Alfajor A", "A-1", 100, 90)
    b = _producto(db, grupo, "Alfajor B", "B-1", 200, 180)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[
            {"producto_id": a.id, "cantidad": 10, "unidad_pedido": "unidad"},
            {"producto_id": b.id, "cantidad": 4, "unidad_pedido": "unidad"},
        ],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 1645.71}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    assert resultado["venta"]["total"] == pytest.approx(1645.71, abs=0.01)
    ticket = resultado["ticket"]
    assert ticket["subtotal"] == 1800.0
    assert ticket["descuento"] == pytest.approx(154.29, abs=0.01)
    assert ticket["descuento_detalle"][0]["grupo_nombre"] == "Alfajores"
    assert ticket["descuento_detalle"][0]["bultos"] == 1


def test_autoventa_offline_usa_descuento_congelado(db):
    admin = _admin(db)
    cliente = _cliente(db)
    grupo = _grupo(db)
    a = _producto(db, grupo, "Alfajor A", "A-2", 100, 90)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": a.id,
            "cantidad": 10,
            "unidad_pedido": "unidad",
            "precio_unitario": 100,
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 900}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        offline_sync=True,
        descuento_bulto=100.0,
        descuento_detalle=[{"grupo_nombre": "Alfajores", "monto": 100.0}],
    )

    assert resultado["venta"]["total"] == 900.0
    assert resultado["ticket"]["descuento"] == 100.0


def test_catalogo_incluye_grupo_y_precio_bulto_unidad(db):
    cliente = _cliente(db)
    grupo = _grupo(db)
    _producto(db, grupo, "Alfajor A", "A-3", 100, 90)

    filas, _ = pedido_service.catalogo_para_cliente(db, cliente)
    fila = filas[0]
    assert fila["grupo_bulto_id"] == grupo.id
    assert fila["grupo_bulto_nombre"] == "Alfajores"
    assert fila["grupo_bulto_unidades"] == 12
    assert fila["precio_bulto_unidad"] == pytest.approx(90)


def test_crud_y_asignacion_de_grupo(db):
    admin = _admin(db)
    grupo = _grupo(db)
    cliente = _cliente(db)
    a = _producto(db, grupo, "Alfajor A", "A-4", 100, 90)

    grupos = router_grupos.listar(db, admin)
    assert grupos.total == 1
    assert grupos.data[0]["cantidad_productos"] == 1

    asignados = router_grupos.asignar_productos(
        grupo.id, AsignarProductosRequest(producto_ids=[a.id]), db, admin
    )
    assert asignados.data["asignados"] == 1

    productos = router_grupos.productos_del_grupo(
        grupo.id, search=None, page=1, page_size=50, db=db, user=admin
    )
    assert productos.total == 1

    router_grupos.quitar_producto(grupo.id, a.id, db, admin)
    db.refresh(a)
    assert a.grupo_bulto_id is None

    eliminado = router_grupos.eliminar(grupo.id, db, admin)
    assert eliminado.data["id"] == grupo.id
