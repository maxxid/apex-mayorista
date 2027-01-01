import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.auth.security import hash_password
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.comprobante import Comprobante
from app.models.movimiento_caja import MovimientoCaja
from app.models.movimiento_stock import MovimientoStock
from app.models.producto import Producto
from app.models.pedido import Pedido
from app.models.reparto import Reparto
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta
from app.routers import clientes as router_clientes
from app.routers.clientes import ClienteCreate
from app.services import autoventa_service, config_service, lote_service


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
        username="admin_autoventa",
        password_hash=hash_password("admin"),
        nombre="Admin",
        rol="admin",
        activo=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _cliente(db) -> Cliente:
    c = Cliente(
        nombre="Kiosco Nuevo",
        tipo_documento="DNI",
        numero_documento="30111222",
        limite_credito=50000,
        saldo_cta_corriente=0,
        activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, nombre="Coca 500ml", stock=100, precio=1000.0, unidades_por_bulto=12, codigo="779000000001") -> Producto:
    p = Producto(
        codigo_barras=codigo,
        nombre=nombre,
        precio_venta=precio,
        precio_costo=600.0,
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


def _abrir_caja_sucursal(db, usuario_id=1, monto_inicial=0):
    from app.services import caja_service
    caja_service.abrir_caja(
        db, monto_inicial=monto_inicial, usuario_id=usuario_id, sucursal_id=1
    )


def _venta_basica(db, admin, cliente, prod, *, condicion="CONTRA_ENTREGA", cobros=None, cantidad=1, unidad="unidad", clave=None):
    ruta = autoventa_service.iniciar_ruta(db, admin.id, monto_inicial=0)
    if cobros is None and condicion != "CUENTA_CORRIENTE":
        cobros = [{"medio_pago": "efectivo", "monto": cantidad * 1000.0}]
    return autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": cantidad, "unidad_pedido": unidad}],
        condicion_pago=condicion,
        cobros=cobros,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key=clave,
    )


def test_iniciar_ruta_crea_reparto_y_caja(db):
    admin = _admin(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id, monto_inicial=5000)

    assert ruta["reparto_id"]
    assert ruta["estado"] == "EN_RUTA"
    assert ruta["caja"]["estado"] == "ABIERTA"
    assert ruta["caja"]["monto_inicial"] == 5000.0
    assert ruta["caja"]["total"] == 0

    reparto = db.query(Reparto).filter(Reparto.id == ruta["reparto_id"]).first()
    assert reparto.origen == "AUTOVENTA"
    assert reparto.estado == "EN_RUTA"


def test_autoventa_crea_pedido_venta_y_descuenta_stock(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 2, "unidad_pedido": "unidad"}],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 2000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    venta = db.query(Venta).filter(Venta.id == resultado["venta"]["id"]).first()
    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    prod_db = db.query(Producto).filter(Producto.id == prod.id).first()

    assert venta is not None
    assert venta.estado == "confirmada"
    assert venta.total == 2000.0
    assert venta.medio_pago == "efectivo"
    assert pedido is not None
    assert pedido.origen == "AUTOVENTA"
    assert pedido.estado == "ENTREGADO"
    assert pedido.venta_id == venta.id
    assert prod_db.stock_actual == 48.0

    movimiento = db.query(MovimientoStock).filter(
        MovimientoStock.referencia_tipo == "venta",
        MovimientoStock.referencia_id == venta.id,
    ).first()
    assert movimiento.stock_anterior == 50.0
    assert movimiento.stock_resultante == 48.0

    # No generó movimientos de caja de sucursal
    movs = db.query(MovimientoCaja).filter(MovimientoCaja.referencia_id == venta.id).all()
    assert movs == []

    # Sí registró cobro en caja de reparto
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert caja.totales_por_medio["efectivo"] == 2000.0


def test_autoventa_bulto_descuenta_unidades_base(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=100, precio=100.0, unidades_por_bulto=12)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 2, "unidad_pedido": "bulto"}],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 2400}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    prod_db = db.query(Producto).filter(Producto.id == prod.id).first()
    # 2 bultos * 12 unidades = 24
    assert prod_db.stock_actual == 76.0


def test_autoventa_cta_corriente_no_cobra_en_caja(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
        condicion_pago="CUENTA_CORRIENTE",
        cobros=None,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    cliente_db = db.query(Cliente).filter(Cliente.id == cliente.id).first()
    venta = db.query(Venta).first()
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert cliente_db.saldo_cta_corriente == 1000.0
    assert venta.medio_pago == "cta_corriente"
    assert caja.totales_por_medio == {}


def test_autoventa_cuenta_corriente_con_cobros_falla(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    with pytest.raises(ValueError, match="cuenta corriente"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
            condicion_pago="CUENTA_CORRIENTE",
            cobros=[{"medio_pago": "efectivo", "monto": 1000}],
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )
    assert db.query(Venta).count() == 0


def test_autoventa_sin_cobros_falla(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    with pytest.raises(ValueError, match="al menos un cobro"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
            condicion_pago="CONTRA_ENTREGA",
            cobros=None,
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )
    assert db.query(Venta).count() == 0
    assert db.query(Pedido).count() == 0


def test_autoventa_cobros_que_no_coinciden_falla(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    with pytest.raises(ValueError, match="cobros suman"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
            condicion_pago="CONTRA_ENTREGA",
            cobros=[{"medio_pago": "efectivo", "monto": 900}],
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )
    assert db.query(Venta).count() == 0
    assert db.query(Pedido).count() == 0


def test_autoventa_pide_confirmacion_si_falta_stock(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=1)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    datos = dict(
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 2, "unidad_pedido": "unidad"}],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 2000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    with pytest.raises(autoventa_service.RequiereConfirmacionStock) as exc:
        autoventa_service.crear_autoventa(db, **datos)
    assert "insuficiente" in exc.value.warnings[0].lower()
    assert db.query(Venta).count() == 0

    resultado = autoventa_service.crear_autoventa(db, **datos, forzar_stock=True)
    assert resultado["venta"]["id"]
    assert db.query(Venta).count() == 1
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == -1.0


def test_autoventa_transferencia_usa_el_medio_del_cobro(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
        condicion_pago="TRANSFERENCIA",
        cobros=[{"monto": 1000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    venta = db.query(Venta).first()
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert venta.medio_pago == "transferencia"
    assert caja.totales_por_medio == {"transferencia": 1000.0}


def test_autoventa_pago_mixto(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[
            {"medio_pago": "efectivo", "monto": 600},
            {"medio_pago": "transferencia", "monto": 400},
        ],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    venta = db.query(Venta).first()
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert venta.medio_pago == "mixto"
    assert caja.totales_por_medio == {"efectivo": 600.0, "transferencia": 400.0}


def test_autoventa_idempotente_no_duplica(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    primero = _venta_basica(db, admin, cliente, prod, cantidad=2, clave="tap-123")
    segundo = _venta_basica(db, admin, cliente, prod, cantidad=2, clave="tap-123")

    assert primero["venta"]["id"] == segundo["venta"]["id"]
    assert segundo["idempotente"] is True
    assert db.query(Venta).count() == 1
    assert db.query(Pedido).count() == 1
    prop = db.query(Producto).filter(Producto.id == prod.id).first()
    assert prop.stock_actual == 48.0


def test_nombre_del_ticket_se_elige_en_ajustes(db):
    assert autoventa_service.datos_negocio(db)["negocio_nombre"] == "Apex Mayorista"
    config_service.set_config(db, "empresa_nombre", "Perez Juan SRL")
    assert autoventa_service.datos_negocio(db)["negocio_nombre"] == "Perez Juan SRL"
    config_service.set_config(db, "ticket_nombre", " Distribuidora San Martín ")
    assert autoventa_service.datos_negocio(db)["negocio_nombre"] == "Distribuidora San Martín"
    config_service.set_config(db, "ticket_nombre", "  ")
    assert autoventa_service.datos_negocio(db)["negocio_nombre"] == "Perez Juan SRL"


def test_detalles_del_ticket_hasta_tres_de_cada_uno(db):
    assert autoventa_service.datos_negocio(db)["ticket_aliases"] == []
    assert autoventa_service.datos_negocio(db)["ticket_titulares"] == []
    assert autoventa_service.datos_negocio(db)["ticket_telefonos"] == []
    valores = {
        "ticket_alias_1": " alias.uno ", "ticket_alias_2": "alias.dos", "ticket_alias_3": "alias.tres",
        "ticket_titular_1": "Juan Pérez", "ticket_titular_3": "Ana Gómez",
        "ticket_telefono_1": "3884000001", "ticket_telefono_2": "3884000002",
    }
    for clave, valor in valores.items():
        config_service.set_config(db, clave, valor)
    negocio = autoventa_service.datos_negocio(db)
    assert negocio["ticket_aliases"] == ["alias.uno", "alias.dos", "alias.tres"]
    assert negocio["ticket_titulares"] == ["Juan Pérez", "Ana Gómez"]
    assert negocio["ticket_telefonos"] == ["3884000001", "3884000002"]

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)
    ticket = _venta_basica(db, admin, cliente, prod)["ticket"]
    assert ticket["ticket_aliases"] == ["alias.uno", "alias.dos", "alias.tres"]
    assert ticket["ticket_titulares"] == ["Juan Pérez", "Ana Gómez"]
    assert ticket["ticket_telefonos"] == ["3884000001", "3884000002"]


def test_ticket_usa_datos_del_negocio_y_fecha_local(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)
    config_service.set_config(db, "empresa_nombre", "Distribuidora Apex")
    config_service.set_config(db, "empresa_domicilio", "Av. Siempre Viva 123")
    config_service.set_config(db, "empresa_telefono", "3884000000")

    resultado = _venta_basica(db, admin, cliente, prod)
    ticket = resultado["ticket"]

    assert ticket["negocio_nombre"] == "Distribuidora Apex"
    assert ticket["negocio_direccion"] == "Av. Siempre Viva 123"
    assert ticket["negocio_telefono"] == "3884000000"
    assert ticket["fecha"].endswith("-03:00")
    assert ticket["cliente_nombre"] == "Kiosco Nuevo"
    assert ticket["total"] == 1000.0
    assert db.query(Comprobante).count() == 1

    venta = db.query(Venta).first()
    fecha_local = venta.fecha.replace(tzinfo=timezone.utc).astimezone(
        timezone(timedelta(hours=-3))
    )
    assert ticket["fecha"].startswith(fecha_local.date().isoformat())


def test_cerrar_ruta_rinde_a_caja_sucursal(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    _abrir_caja_sucursal(db, usuario_id=admin.id)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 1000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    resumen = autoventa_service.cerrar_ruta(db, ruta["reparto_id"], admin.id)
    assert resumen["estado"] == "CERRADA"
    assert resumen["total"] == 1000.0

    ingresos = db.query(MovimientoCaja).filter(
        MovimientoCaja.tipo == "ingreso",
        MovimientoCaja.medio_pago == "efectivo",
        MovimientoCaja.referencia_tipo == "rendicion_reparto",
    ).all()
    assert len(ingresos) == 1
    assert ingresos[0].monto == 1000.0


def test_autoventa_sin_ruta_falla(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50)

    with pytest.raises(ValueError, match="ruta"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{"producto_id": prod.id, "cantidad": 1, "unidad_pedido": "unidad"}],
            condicion_pago="CONTRA_ENTREGA",
            cobros=[{"medio_pago": "efectivo", "monto": 1000}],
            preventista_id=admin.id,
            reparto_id=99999,
        )


def test_autoventa_offline_usa_precio_congelado(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 2,
            "unidad_pedido": "unidad",
            "precio_unitario": 777.0,
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 1554}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        offline_sync=True,
    )

    venta = db.query(Venta).filter(Venta.id == resultado["venta"]["id"]).first()
    assert venta.total == 1554.0
    assert resultado["ticket"]["items"][0]["precio_unitario"] == 777.0


def test_cliente_creado_idempotente(db):
    admin = _admin(db)
    data = ClienteCreate(
        nombre="Kiosco Idempotente",
        numero_documento="IDEM-100",
        idempotency_key="cli-offline-1",
    )
    primero = router_clientes.crear(data, db, admin)
    segundo = router_clientes.crear(data, db, admin)

    assert primero.data["id"] == segundo.data["id"]
    assert db.query(Cliente).filter(Cliente.nombre == "Kiosco Idempotente").count() == 1


def test_autoventa_entrega_parcial_cobra_y_descuenta_solo_entregado(db):
    from app.models.pedido import Pedido, PedidoItem
    from app.models.venta import VentaItem

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)

    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 10,
            "cantidad_entregada": 4,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 4000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    assert resultado["venta"]["total"] == 4000.0
    assert resultado["pedido"]["estado"] == "REPROGRAMADO"
    assert resultado["pedido"]["total_pedido"] == 10000.0
    assert resultado["pedido"]["total_entregado"] == 4000.0
    assert resultado["ticket"]["total"] == 4000.0
    assert resultado["ticket"]["items"][0]["cantidad"] == 4.0

    venta = db.query(Venta).filter(Venta.id == resultado["venta"]["id"]).first()
    venta_items = db.query(VentaItem).filter(VentaItem.venta_id == venta.id).all()
    assert len(venta_items) == 1
    assert venta_items[0].cantidad == 4.0
    assert venta_items[0].subtotal == 4000.0

    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    assert pedido.estado == "REPROGRAMADO"
    assert pedido.fecha_entrega is None
    assert pedido.total == 10000.0
    item = db.query(PedidoItem).filter(PedidoItem.pedido_id == pedido.id).first()
    assert item.cantidad == 10.0
    assert item.cantidad_entregada == 4.0

    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 46.0
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert caja.totales_por_medio["efectivo"] == 4000.0


def test_autoventa_entrega_parcial_cta_corriente_suma_solo_entregado(db):
    from app.models.pedido import Pedido

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 5,
            "cantidad_entregada": 2,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CUENTA_CORRIENTE",
        cobros=None,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    db.refresh(cliente)
    assert cliente.saldo_cta_corriente == 2000.0
    assert resultado["venta"]["total"] == 2000.0
    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    assert pedido.estado == "REPROGRAMADO"
    assert pedido.total == 5000.0


def test_autoventa_entrega_parcial_valida_cantidades(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    with pytest.raises(ValueError, match="no puede superar"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{
                "producto_id": prod.id,
                "cantidad": 2,
                "cantidad_entregada": 3,
                "unidad_pedido": "unidad",
            }],
            condicion_pago="CONTRA_ENTREGA",
            cobros=[{"medio_pago": "efectivo", "monto": 3000}],
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )

    with pytest.raises(ValueError, match="negativa"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{
                "producto_id": prod.id,
                "cantidad": 2,
                "cantidad_entregada": -1,
                "unidad_pedido": "unidad",
            }],
            condicion_pago="CONTRA_ENTREGA",
            cobros=[{"medio_pago": "efectivo", "monto": 1000}],
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )

    # Un intento sin entrega ya no falla: se registra como solo pedido.
    assert db.query(Venta).count() == 0
    assert db.query(Pedido).count() == 0


def test_autoventa_entrega_parcial_multiples_items_y_boleta(db):
    from app.models.pedido import Pedido, PedidoItem
    from app.models.venta import VentaItem

    admin = _admin(db)
    cliente = _cliente(db)
    entregado = _producto(db, nombre="Producto entregado", stock=50, precio=1000.0, codigo="PARCIAL-1")
    pendiente = _producto(db, nombre="Producto pendiente", stock=20, precio=500.0, codigo="PARCIAL-2")
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[
            {
                "producto_id": entregado.id,
                "cantidad": 10,
                "cantidad_entregada": 4,
                "unidad_pedido": "unidad",
            },
            {
                "producto_id": pendiente.id,
                "cantidad": 6,
                "cantidad_entregada": 0,
                "unidad_pedido": "unidad",
            },
        ],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 4000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    assert resultado["venta"]["total"] == 4000.0
    assert resultado["pedido"]["total_pedido"] == 13000.0
    assert resultado["pedido"]["total_entregado"] == 4000.0
    assert len(resultado["ticket"]["items"]) == 1
    assert resultado["ticket"]["items"][0]["nombre"] == db.query(Producto).filter(
        Producto.id == entregado.id
    ).first().nombre

    venta = db.query(Venta).filter(Venta.id == resultado["venta"]["id"]).first()
    assert db.query(VentaItem).filter(VentaItem.venta_id == venta.id).count() == 1
    assert db.query(Producto).filter(Producto.id == entregado.id).first().stock_actual == 46.0
    assert db.query(Producto).filter(Producto.id == pendiente.id).first().stock_actual == 20.0
    assert db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first().estado == "REPROGRAMADO"
    assert db.query(PedidoItem).filter(PedidoItem.pedido_id == resultado["pedido"]["id"]).count() == 2
    assert db.query(Comprobante).filter(
        Comprobante.tipo == "BOLETA_VENTA",
        Comprobante.pedido_id == resultado["pedido"]["id"],
    ).count() == 1


def test_autoventa_entrega_parcial_idempotente_no_duplica(db):
    from app.models.pedido import Pedido

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    datos = dict(
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 10,
            "cantidad_entregada": 4,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 4000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="parcial-idem-1",
    )

    primero = autoventa_service.crear_autoventa(db, **datos)
    segundo = autoventa_service.crear_autoventa(db, **datos)

    assert segundo["idempotente"] is True
    assert segundo["venta"]["id"] == primero["venta"]["id"]
    assert segundo["pedido"]["estado"] == "REPROGRAMADO"
    assert segundo["pedido"]["total_pedido"] == 10000.0
    assert segundo["pedido"]["total_entregado"] == 4000.0
    assert db.query(Venta).count() == 1
    assert db.query(Pedido).count() == 1
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 46.0
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert caja.totales_por_medio["efectivo"] == 4000.0


def test_autoventa_entrega_parcial_solo_advierte_stock_de_lo_entregado(db):
    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=1, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    base = dict(
        cliente_id=cliente.id,
        condicion_pago="CONTRA_ENTREGA",
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )

    with pytest.raises(autoventa_service.RequiereConfirmacionStock):
        autoventa_service.crear_autoventa(
            db,
            items=[{
                "producto_id": prod.id,
                "cantidad": 10,
                "cantidad_entregada": 2,
                "unidad_pedido": "unidad",
            }],
            cobros=[{"medio_pago": "efectivo", "monto": 2000}],
            **base,
        )

    resultado = autoventa_service.crear_autoventa(
        db,
        items=[{
            "producto_id": prod.id,
            "cantidad": 10,
            "cantidad_entregada": 1,
            "unidad_pedido": "unidad",
        }],
        cobros=[{"medio_pago": "efectivo", "monto": 1000}],
        **base,
    )
    assert resultado["venta"]["total"] == 1000.0
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 0.0


def test_autoventa_parcial_remanente_se_entrega_en_reparto(db):
    from app.models.pedido import Pedido, PedidoItem
    from app.services import entrega_service, reparto_service

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 10,
            "cantidad_entregada": 4,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 4000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )
    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    assert pedido.estado == "REPROGRAMADO"

    reparto = reparto_service.crear(db, datetime.now(timezone.utc))
    reparto_pedido = reparto_service.agregar_pedido(db, reparto, pedido)
    for estado in ("EN_PREPARACION", "CARGADO", "EN_RUTA"):
        reparto_service.cambiar_estado(db, reparto, estado)

    venta2, _warnings = entrega_service.entregar(db, reparto_pedido, "ENTREGADO")

    assert venta2 is not None
    assert venta2.total == 6000.0
    db.refresh(pedido)
    assert pedido.estado == "ENTREGADO"
    item = db.query(PedidoItem).filter(PedidoItem.pedido_id == pedido.id).first()
    assert item.cantidad_entregada == 10.0
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 40.0


def test_autoventa_solo_pedido_crea_pedido_sin_venta_ni_movimientos(db):
    from app.models.pedido import PedidoItem
    from app.models.visita_cliente import VisitaCliente

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=0, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 10,
            "cantidad_entregada": 0,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 10000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        lat=-34.6,
        lng=-58.4,
        idempotency_key="solo-pedido-1",
    )

    assert resultado["solo_pedido"] is True
    assert resultado["venta"] is None
    assert resultado["ticket"] is None
    assert resultado["warnings"] == []
    assert resultado["pedido"]["estado"] == "CONFIRMADO"
    assert resultado["pedido"]["total_pedido"] == 10000.0
    assert resultado["pedido"]["total_entregado"] == 0.0

    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    assert pedido.estado == "CONFIRMADO"
    assert pedido.venta_id is None
    assert pedido.fecha_entrega is None
    assert pedido.origen == "AUTOVENTA"
    item = db.query(PedidoItem).filter(PedidoItem.pedido_id == pedido.id).first()
    assert item.cantidad == 10.0
    assert item.cantidad_entregada == 0.0

    assert db.query(Venta).count() == 0
    assert db.query(Comprobante).count() == 0
    assert db.query(MovimientoStock).count() == 0
    assert db.query(MovimientoCaja).count() == 0
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 0.0
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == ruta["reparto_id"]).first()
    assert caja.totales_por_medio in ({}, None)
    assert caja.estado == "ABIERTA"
    db.refresh(cliente)
    assert cliente.saldo_cta_corriente == 0.0

    visitas = db.query(VisitaCliente).filter(VisitaCliente.pedido_id == pedido.id).all()
    assert len(visitas) == 1
    assert visitas[0].resultado == "COMPRO"
    assert visitas[0].cliente_id == cliente.id
    assert visitas[0].usuario_id == admin.id
    assert visitas[0].reparto_id == ruta["reparto_id"]
    assert visitas[0].lat == -34.6


def test_autoventa_solo_pedido_idempotente_no_duplica(db):
    from app.models.visita_cliente import VisitaCliente

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    datos = dict(
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 5,
            "cantidad_entregada": 0,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=None,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="solo-idem-1",
    )

    primero = autoventa_service.crear_autoventa(db, **datos)
    segundo = autoventa_service.crear_autoventa(db, **datos)

    assert segundo.get("idempotente") is True
    assert segundo["solo_pedido"] is True
    assert segundo["venta"] is None
    assert segundo["pedido"]["id"] == primero["pedido"]["id"]
    assert segundo["pedido"]["estado"] == "CONFIRMADO"
    assert db.query(Pedido).count() == 1
    assert db.query(Venta).count() == 0
    assert db.query(VisitaCliente).filter(
        VisitaCliente.pedido_id == primero["pedido"]["id"]
    ).count() == 1
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 50.0


def test_autoventa_registra_visita_compra_en_venta_y_parcial(db):
    from app.models.visita_cliente import VisitaCliente

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    venta = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 2,
            "cantidad_entregada": 2,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 2000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="visita-venta-1",
    )
    # Reintento idempotente: no duplica la visita.
    autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 2,
            "cantidad_entregada": 2,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 2000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="visita-venta-1",
    )
    parcial = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 3,
            "cantidad_entregada": 1,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 1000}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="visita-parcial-1",
    )

    for resultado in (venta, parcial):
        visitas = db.query(VisitaCliente).filter(
            VisitaCliente.pedido_id == resultado["pedido"]["id"]
        ).all()
        assert len(visitas) == 1
        assert visitas[0].resultado == "COMPRO"
        assert visitas[0].reparto_id == ruta["reparto_id"]
        assert visitas[0].cliente_id == cliente.id
    assert db.query(VisitaCliente).count() == 2
    assert db.query(Venta).count() == 2


def test_autoventa_solo_pedido_se_puede_cargar_en_reparto_y_entregar(db):
    from app.models.pedido import Pedido, PedidoItem
    from app.services import entrega_service, reparto_service

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=20, precio=500.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    resultado = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 4,
            "cantidad_entregada": 0,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=None,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
    )
    pedido = db.query(Pedido).filter(Pedido.id == resultado["pedido"]["id"]).first()
    assert pedido.estado == "CONFIRMADO"

    reparto = reparto_service.crear(db, datetime.now(timezone.utc))
    reparto_pedido = reparto_service.agregar_pedido(db, reparto, pedido)
    for estado in ("EN_PREPARACION", "CARGADO", "EN_RUTA"):
        reparto_service.cambiar_estado(db, reparto, estado)

    venta2, _warnings = entrega_service.entregar(db, reparto_pedido, "ENTREGADO")

    assert venta2 is not None
    assert venta2.total == 2000.0
    db.refresh(pedido)
    assert pedido.estado == "ENTREGADO"
    item = db.query(PedidoItem).filter(PedidoItem.pedido_id == pedido.id).first()
    assert item.cantidad_entregada == 4.0
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 16.0


def test_autoventa_offline_preserva_fecha_visita_compra(db):
    from app.models.visita_cliente import VisitaCliente

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    # 20/12/2026 13:45 en Argentina (UTC-3) = 16:45 UTC.
    fecha_local = datetime(2026, 12, 20, 13, 45, tzinfo=timezone(timedelta(hours=-3)))
    esperado = datetime(2026, 12, 20, 16, 45)
    item_solo = [{
        "producto_id": prod.id,
        "cantidad": 2,
        "cantidad_entregada": 0,
        "unidad_pedido": "unidad",
    }]
    datos_solo = dict(
        cliente_id=cliente.id,
        items=item_solo,
        condicion_pago="CONTRA_ENTREGA",
        cobros=None,
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="offline-fecha-solo",
        offline_sync=True,
        forzar_stock=True,
        fecha_visita=fecha_local,
    )
    solo = autoventa_service.crear_autoventa(db, **datos_solo)
    venta = autoventa_service.crear_autoventa(
        db,
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 1,
            "cantidad_entregada": 1,
            "unidad_pedido": "unidad",
            "precio_unitario": 1000.0,
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=[{"medio_pago": "efectivo", "monto": 1000.0}],
        preventista_id=admin.id,
        reparto_id=ruta["reparto_id"],
        idempotency_key="offline-fecha-venta",
        offline_sync=True,
        forzar_stock=True,
        fecha_visita=fecha_local,
    )
    # El reintento idempotente no duplica la visita ni pisa su fecha.
    reintento = autoventa_service.crear_autoventa(db, **datos_solo)

    assert reintento["idempotente"] is True
    visitas_solo = db.query(VisitaCliente).filter(
        VisitaCliente.pedido_id == solo["pedido"]["id"]
    ).all()
    visitas_venta = db.query(VisitaCliente).filter(
        VisitaCliente.pedido_id == venta["pedido"]["id"]
    ).all()
    assert len(visitas_solo) == 1
    assert len(visitas_venta) == 1
    assert visitas_solo[0].resultado == "COMPRO"
    assert visitas_solo[0].fecha.replace(tzinfo=None) == esperado
    assert visitas_venta[0].fecha.replace(tzinfo=None) == esperado
    assert db.query(VisitaCliente).count() == 2

    with pytest.raises(ValueError, match="fecha de la visita es inválida"):
        autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=item_solo,
            condicion_pago="CONTRA_ENTREGA",
            cobros=None,
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
            idempotency_key="offline-fecha-invalida",
            offline_sync=True,
            fecha_visita="no-es-una-fecha",
        )
    assert db.query(Pedido).filter(Pedido.idempotency_key == "offline-fecha-invalida").first() is None


def test_router_autoventa_acepta_fecha_visita_offline(db):
    from app.models.visita_cliente import VisitaCliente
    from app.routers import autoventa as autoventa_router
    from app.routers.autoventa import AutoventaRequest

    admin = _admin(db)
    cliente = _cliente(db)
    prod = _producto(db, stock=50, precio=1000.0)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    # 20/12/2026 13:45 en Argentina (UTC-3) = 16:45 UTC.
    fecha_local = datetime(2026, 12, 20, 13, 45, tzinfo=timezone(timedelta(hours=-3)))

    body = AutoventaRequest(
        cliente_id=cliente.id,
        items=[{
            "producto_id": prod.id,
            "cantidad": 2,
            "cantidad_entregada": 0,
            "unidad_pedido": "unidad",
        }],
        condicion_pago="CONTRA_ENTREGA",
        cobros=None,
        idempotency_key="router-fecha-visita-1",
        reparto_id=ruta["reparto_id"],
        offline_sync=True,
        forzar_stock=True,
        fecha_visita=fecha_local,
    )
    respuesta = autoventa_router.crear(body, db=db, user=admin)

    assert respuesta.data["solo_pedido"] is True
    assert respuesta.message == "Pedido registrado"
    visita = db.query(VisitaCliente).filter(
        VisitaCliente.pedido_id == respuesta.data["pedido"]["id"]
    ).one()
    assert visita.resultado == "COMPRO"
    assert visita.fecha.replace(tzinfo=None) == datetime(2026, 12, 20, 16, 45)
