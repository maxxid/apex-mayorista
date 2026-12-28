"""Flujo de compras: recibir, pagar, deshacer y lo que se le debe al proveedor."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models import Sucursal
from app.models.categoria import Categoria
from app.models.compra import Compra
from app.models.movimiento_caja import MovimientoCaja
from app.models.movimiento_stock import MovimientoStock
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proveedor_pago import DeudaProveedor, PagoProveedor
from app.models.usuario import Usuario
from app.routers import compras, proveedores
from app.services import caja_service, lote_service, precio_service, producto_service
from app.services import proveedor_pago_service as pp


class Mundo:
    def __init__(self, db):
        self.db = db
        self.user = Usuario(username="enc", nombre="Encargado", password_hash="x", rol="encargado", activo=True)
        self.prov = Proveedor(nombre="Distribuidora")
        cat = Categoria(nombre="General")
        db.add_all([Sucursal(id=1, nombre="Principal"), self.user, self.prov, cat])
        db.commit()
        self.papas = producto_service.crear_producto(db, {
            "nombre": "Papas", "codigo_barras": "111", "categoria_id": cat.id,
            "precio_venta": 100, "unidades_por_bulto": 12,
        })

    def comprar(self, cantidad=10, precio=50, item=None, **extra):
        extra.setdefault("recibir_directo", True)
        fila = {"producto_id": self.papas.id, "producto": "Papas", "cantidad": cantidad, "precio": precio}
        fila.update(item or {})
        return compras.crear(
            compras.CompraCreate(proveedor_id=self.prov.id, items=[fila], **extra), self.db, self.user
        )

    def stock(self):
        self.db.refresh(self.papas)
        lotes = producto_service._suma_lotes_activos(self.db, self.papas.id)
        assert self.papas.stock_actual == lotes, "el stock visible no coincide con los lotes"
        return lotes

    def saldo(self):
        self.db.refresh(self.prov)
        return self.prov.saldo_cta_corriente


@pytest.fixture
def m():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine, autoflush=False)()  # igual que la app
    yield Mundo(s)
    s.close()


def test_recibir_suma_el_stock_una_sola_vez(m):
    m.comprar(10)
    assert m.stock() == 10
    m.comprar(5)
    assert m.stock() == 15
    ultimo = m.db.query(MovimientoStock).order_by(MovimientoStock.id.desc()).first()
    assert (ultimo.stock_anterior, ultimo.stock_resultante, ultimo.cantidad) == (10, 15, 5)
    assert ultimo.lote_id


def test_un_pedido_se_recibe_en_dos_entregas(m):
    r = m.comprar(10, recibir_directo=False).data
    assert m.stock() == 0 and m.saldo() == 0 and m.papas.stock_transito == 10
    item = str(r["items"][0]["id"])
    r = compras.recibir(r["id"], {"cantidades": {item: 4}}, m.db, m.user).data
    assert r["estado"] == "parcial" and m.stock() == 4 and m.saldo() == 200
    r = compras.recibir(r["id"], None, m.db, m.user).data
    assert r["estado"] == "recibida" and m.stock() == 10 and m.saldo() == 500
    assert m.papas.stock_transito == 0
    with pytest.raises(HTTPException):
        compras.recibir(r["id"], None, m.db, m.user)


@pytest.mark.parametrize("cantidad", [0, -1, 11, "x"])
def test_no_se_recibe_una_cantidad_invalida(m, cantidad):
    r = m.comprar(10, recibir_directo=False).data
    with pytest.raises(HTTPException):
        compras.recibir(r["id"], {"cantidades": {str(r["items"][0]["id"]): cantidad}}, m.db, m.user)
    assert m.stock() == 0


def test_cancelar_el_faltante_conserva_lo_recibido_y_su_deuda(m):
    r = m.comprar(10, recibir_directo=False).data
    compras.recibir(r["id"], {"cantidades": {str(r["items"][0]["id"]): 4}}, m.db, m.user)
    r = compras.anular(r["id"], m.db, m.user).data
    assert r["estado"] == "recibida" and r["items"][0]["pendiente_recibir"] == 0
    assert "Papas: 6 u de 10" in r["notas"]
    assert m.stock() == 4 and m.saldo() == 200 and m.papas.stock_transito == 0


def test_anular_un_pedido_sin_recibir(m):
    r = m.comprar(10, recibir_directo=False).data
    assert compras.anular(r["id"], m.db, m.user).data["estado"] == "anulada"
    assert m.stock() == 0 and m.saldo() == 0 and m.papas.stock_transito == 0


def test_anular_una_compra_recibida_devuelve_stock_costo_y_deuda(m):
    m.comprar(10, 50)
    r = m.comprar(100, 80).data
    assert m.papas.precio_costo == 80
    compras.anular(r["id"], m.db, m.user)
    assert m.stock() == 10 and m.saldo() == 500 and m.papas.precio_costo == 50


def test_no_se_anula_si_ya_salio_mercaderia(m):
    r = m.comprar(10).data
    lote_service.ajustar_lote(m.db, m.papas.id, -1)
    m.db.commit()
    with pytest.raises(HTTPException) as e:
        compras.anular(r["id"], m.db, m.user)
    assert "Ya se movió mercadería" in e.value.detail
    assert m.stock() == 9 and m.saldo() == 500


def test_pagar_con_caja_salda_la_compra(m):
    caja_service.abrir_caja(m.db, 10000, m.user.id)
    r = m.comprar(10, 50, pagar_con_caja=True).data
    assert m.saldo() == 0
    assert m.db.query(DeudaProveedor).one().estado == "cancelada"
    assert caja_service.obtener_saldo_por_medio(m.db)["efectivo"]["esperado"] == 9500
    with pytest.raises(HTTPException) as e:
        compras.anular(r["id"], m.db, m.user)
    assert "Anulá el pago" in e.value.detail

    pago = m.db.query(PagoProveedor).one()
    proveedores.anular_pago(m.prov.id, pago.id, proveedores.AnularRequest(), m.db, m.user)
    assert m.saldo() == 500 and m.db.query(DeudaProveedor).one().estado == "pendiente"
    assert caja_service.obtener_saldo_por_medio(m.db)["efectivo"]["esperado"] == 10000
    compras.anular(r["id"], m.db, m.user)
    assert m.stock() == 0 and m.saldo() == 0


def test_un_pago_parcial_se_descuenta_una_sola_vez(m):
    m.comprar(10, 60)
    deuda = m.db.query(DeudaProveedor).one()
    pp.registrar_pago(m.db, m.prov.id, 200, m.user.id, deuda_id=deuda.id, afecta_arqueo=False)
    assert m.prov.saldo_cta_corriente == 400
    pp.registrar_pago(m.db, m.prov.id, 100, m.user.id, afecta_arqueo=False)
    estado = pp.estado_cuenta(m.db, m.prov.id)
    assert estado["saldo"] == 300 and estado["pagado_a_cuenta"] == 100


@pytest.mark.parametrize("monto,saldo,aplicado", [(500, 0, True), (300, 200, False)])
def test_un_pago_desde_caja_baja_la_deuda_y_se_puede_borrar(m, monto, saldo, aplicado):
    m.comprar(10, 50)
    caja_service.abrir_caja(m.db, 10000, m.user.id)
    mov = caja_service.registrar_pago_proveedor(m.db, monto, m.user.id, proveedor_id=m.prov.id, proveedor_nombre="D")
    assert m.saldo() == saldo
    assert bool(m.db.query(PagoProveedor).one().deuda_id) is aplicado
    caja_service.eliminar_pago_proveedor(m.db, mov.id)
    assert m.saldo() == 500 and m.db.query(PagoProveedor).one().anulado
    assert m.db.query(MovimientoCaja).filter_by(referencia_tipo="pago_proveedor").count() == 0


def test_no_se_anula_un_pago_de_una_caja_ya_cerrada(m):
    m.comprar(10, 50)
    caja_service.abrir_caja(m.db, 10000, m.user.id)
    caja_service.registrar_pago_proveedor(m.db, 500, m.user.id, proveedor_id=m.prov.id, proveedor_nombre="D")
    caja_service.cerrar_todo(m.db, m.user.id)
    pago = m.db.query(PagoProveedor).one()
    with pytest.raises(HTTPException) as e:
        proveedores.anular_pago(m.prov.id, pago.id, proveedores.AnularRequest(), m.db, m.user)
    assert "ya se cerró" in e.value.detail


def test_el_precio_de_venta_cambia_solo_si_se_pide(m):
    m.comprar(item={"precio_venta": 180})
    assert m.papas.precio_venta == 100
    r = m.comprar(item={"precio_venta": 180, "cambiar_precio_venta": True})
    m.db.refresh(m.papas)
    assert m.papas.precio_venta == 180
    assert precio_service.resolver_precio(m.db, m.papas) == 180
    assert "1 precio(s) de venta" in r.message


@pytest.mark.parametrize("item", [
    {"cantidad": 0}, {"cantidad": -5}, {"cantidad": "x"}, {"precio": -1},
    {"unidades_por_bulto": 0.5}, {"cambiar_precio_venta": True, "precio_venta": 0},
])
def test_un_item_invalido_no_deja_una_compra_a_medias(m, item):
    with pytest.raises(HTTPException) as e:
        m.comprar(item=item)
    assert e.value.status_code == 400
    assert m.db.query(Compra).count() == 0


def test_proveedor_inexistente_o_sin_productos(m):
    for datos in ({"proveedor_id": 99, "items": [{"producto": "Papas"}]}, {"proveedor_id": m.prov.id}):
        with pytest.raises(HTTPException):
            compras.crear(compras.CompraCreate(recibir_directo=True, **datos), m.db, m.user)
    assert m.db.query(Compra).count() == 0


def test_producto_nuevo_guarda_unidades_por_bulto(m):
    m.comprar(item={"producto_id": None, "producto": "Galletas Nuevas", "unidades_por_bulto": 24, "precio_venta": 90})
    nuevo = m.db.query(Producto).filter(Producto.nombre.ilike("galletas nuevas")).one()
    assert nuevo.unidades_por_bulto == 24 and nuevo.stock_actual == 10


def test_los_proveedores_inactivos_se_pueden_recuperar(m):
    proveedores.actualizar(m.prov.id, proveedores.ProveedorUpdate(activo=False), m.db, m.user)
    assert proveedores.listar(None, 1, 50, False, m.db, m.user).total == 0
    assert proveedores.listar(None, 1, 50, True, m.db, m.user).total == 1


def test_bajar_stock_actualiza_el_numero_visible(m):
    from app.services import edicion_rapida_service
    m.comprar(10)
    edicion_rapida_service.guardar_fila(m.db, m.papas, {}, m.user.id, stock_nuevo=7, stock_visto=10)
    assert m.stock() == 7
    ultimo = m.db.query(MovimientoStock).order_by(MovimientoStock.id.desc()).first()
    assert (ultimo.stock_anterior, ultimo.stock_resultante) == (10, 7)
