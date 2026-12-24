import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.security import hash_password
from app.database import Base
from app.models.lista_precio import ListaPrecio
from app.models.movimiento_stock import MovimientoStock
from app.models.usuario import Sucursal, Usuario
from app.routers.productos import edicion_rapida
from app.schemas.producto import EdicionRapidaRequest
from app.services import precio_service, producto_service, stock_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.add_all([
        Sucursal(id=1, nombre="Principal"),
        Usuario(username="enc", nombre="Enc", password_hash=hash_password("x"),
                rol="encargado", activo=True),
        ListaPrecio(nombre="General", es_default=True, activo=True),
    ])
    session.commit()
    yield session
    session.close()


def _prod(db, codigo, **extra):
    datos = {"codigo_barras": codigo, "nombre": f"Producto {codigo}", "marca": "Lays",
             "precio_venta": 100, "precio_costo": 50, "precio_unidad": 100,
             "precio_bulto": 1000, "unidades_por_bulto": 12, "cantidad_inicial": 10}
    return producto_service.crear_producto(db, {**datos, **extra})


def _guardar(db, *filas):
    return edicion_rapida(EdicionRapidaRequest(filas=list(filas)), db,
                          db.query(Usuario).first()).data


def test_guarda_solo_lo_que_cambio(db):
    p = _prod(db, "1")
    r = _guardar(db, {"id": p.id, "precio_unidad": 150})
    fila = r["guardados"][0]
    assert (fila["precio_unidad"], fila["precio_venta"]) == (150, 150)
    assert (fila["precio_bulto"], fila["precio_costo"], fila["stock_actual"]) == (1000, 50, 10)
    assert fila["marca"] == "Lays"
    assert "proveedor_ids" not in fila
    assert db.query(MovimientoStock).filter_by(referencia_tipo="ajuste_manual").count() == 0


def test_precio_de_lista_distinto_no_pisa_precio_venta(db):
    p = _prod(db, "1", precio_unidad=90)
    fila = _guardar(db, {"id": p.id, "precio_unidad": 95})["guardados"][0]
    assert (fila["precio_unidad"], fila["precio_venta"]) == (95, 100)


def test_vaciar_bulto_y_marca(db):
    p = _prod(db, "1")
    fila = _guardar(db, {"id": p.id, "precio_bulto": None, "marca": ""})["guardados"][0]
    assert fila["precio_bulto"] is None and fila["marca"] == ""
    assert precio_service.resolver_precio(db, p, "bulto") == 1200


@pytest.mark.parametrize("nuevo,tipo,cantidad", [(25, "entrada", 15), (4, "salida", 6), (0, "salida", 10)])
def test_stock_genera_movimiento(db, nuevo, tipo, cantidad):
    p = _prod(db, "1")
    fila = _guardar(db, {"id": p.id, "stock_nuevo": nuevo, "stock_visto": 10})["guardados"][0]
    assert fila["stock_actual"] == nuevo
    mov = db.query(MovimientoStock).filter_by(referencia_tipo="ajuste_manual").one()
    assert (mov.tipo, mov.cantidad, mov.stock_anterior, mov.stock_resultante) == (tipo, cantidad, 10, nuevo)


def test_stock_que_cambio_no_se_pisa(db):
    p = _prod(db, "1")
    stock_service.ajustar_stock_por_lote(db, p.id, -3, "salida", 1, referencia_tipo="venta")
    r = _guardar(db, {"id": p.id, "precio_unidad": 150, "stock_nuevo": 20, "stock_visto": 10})
    assert r["guardados"] == []
    assert r["errores"][0]["stock_actual"] == 7
    db.refresh(p)
    assert p.precio_venta == 100 and p.stock_actual == 7


def test_codigo_repetido_no_frena_las_demas_filas(db):
    a, b, c = _prod(db, "1"), _prod(db, "2"), _prod(db, "3")
    ids = a.id, b.id, c.id
    r = _guardar(db, {"id": ids[0], "precio_costo": 60}, {"id": ids[1], "codigo_barras": "1"},
                 {"id": ids[2], "precio_costo": 70})
    assert [g["id"] for g in r["guardados"]] == [ids[0], ids[2]]
    assert r["errores"][0]["id"] == ids[1] and "código 1" in r["errores"][0]["detalle"]


@pytest.mark.parametrize("campo", [{"precio_unidad": -1}, {"stock_nuevo": -1},
                                   {"unidades_por_bulto": 0}, {"nombre": ""}])
def test_rechaza_valores_invalidos(campo):
    with pytest.raises(ValidationError):
        EdicionRapidaRequest(filas=[{"id": 1, **campo}])
