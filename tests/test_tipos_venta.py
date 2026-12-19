"""Tipos de venta por producto: unitaria y/o por bulto (ambos por defecto)."""

from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.security import hash_password
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Sucursal, Usuario
from app.routers import productos as productos_router
from app.schemas.producto import ProductoOut, ProductoUpdate
from app.services import (
    autoventa_service,
    pedido_service,
    precio_service,
    producto_service,
)

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_tv", nombre="Admin", password_hash=hash_password("x"),
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_tv").first()


def _cliente(db, doc="TV-CLI"):
    c = Cliente(
        nombre="Kiosco Tipos Venta", numero_documento=doc,
        limite_credito=0, saldo_cta_corriente=0, activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo="TV-1", precio_venta=100.0, factor=12,
              precio_unidad=100.0, precio_bulto=1000.0, stock=100.0, **flags):
    data = {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_venta,
        "unidades_por_bulto": factor,
        "precio_unidad": precio_unidad,
        "precio_bulto": precio_bulto,
        "cantidad_inicial": stock,
    }
    data.update(flags)
    return producto_service.crear_producto(db, data)


class TestTiposVentaProducto:
    def test_por_defecto_ambos_tipos_prendidos(self, db):
        p = _producto(db, "TV-DEF")
        assert p.venta_unidad is True
        assert p.venta_bulto is True
        out = ProductoOut.model_validate(p)
        assert out.venta_unidad is True
        assert out.venta_bulto is True

    def test_crear_solo_unitaria_o_solo_bulto(self, db):
        unitaria = _producto(db, "TV-UNI", venta_bulto=False)
        bulto = _producto(db, "TV-BUL", venta_unidad=False)
        assert (unitaria.venta_unidad, unitaria.venta_bulto) == (True, False)
        assert (bulto.venta_unidad, bulto.venta_bulto) == (False, True)

    def test_crear_rechaza_ambos_apagados(self, db):
        with pytest.raises(ValueError, match="al menos un tipo de venta"):
            _producto(db, "TV-NO", venta_unidad=False, venta_bulto=False)
        assert producto_service.obtener_por_barcode(db, "TV-NO") is None

    def test_actualizar_toggles_y_rechazar_ambos_apagados(self, db):
        p = _producto(db, "TV-UPD")

        producto_service.actualizar_producto(db, p, {"venta_unidad": False})
        assert (p.venta_unidad, p.venta_bulto) == (False, True)

        producto_service.actualizar_producto(
            db, p, {"venta_unidad": True, "venta_bulto": False}
        )
        assert (p.venta_unidad, p.venta_bulto) == (True, False)

        with pytest.raises(ValueError, match="al menos un tipo de venta"):
            producto_service.actualizar_producto(
                db, p, {"venta_unidad": False, "venta_bulto": False}
            )
        db.rollback()
        p = producto_service.obtener_producto(db, p.id)
        assert (p.venta_unidad, p.venta_bulto) == (True, False)

    def test_router_put_devuelve_400_si_ambos_apagados(self, db):
        p = _producto(db, "TV-HTTP")
        with pytest.raises(HTTPException) as exc:
            productos_router.actualizar(
                p.id, ProductoUpdate(venta_unidad=False, venta_bulto=False),
                db, _admin(db),
            )
        assert exc.value.status_code == 400


class TestTiposVentaCatalogoYVentas:
    def test_catalogo_expone_flags(self, db):
        p_u = _producto(db, "TV-CAT-U", venta_bulto=False)
        p_b = _producto(db, "TV-CAT-B", venta_unidad=False)
        filas, _ = pedido_service.catalogo_para_cliente(db, None, page=1, page_size=50)
        por_id = {f["id"]: f for f in filas}
        u = por_id[p_u.id]
        b = por_id[p_b.id]
        assert (u["venta_unidad"], u["venta_bulto"]) == (True, False)
        assert (b["venta_unidad"], b["venta_bulto"]) == (False, True)

    def test_venta_directa_valida_tipos(self, db):
        p = _producto(db, "TV-VAL", venta_unidad=False, venta_bulto=True)
        precio_service.validar_tipo_venta(p, "bulto")
        with pytest.raises(ValueError, match="unitari"):
            precio_service.validar_tipo_venta(p, "unidad")

    def test_pedido_rechaza_unidad_o_bulto_deshabilitados(self, db):
        cliente = _cliente(db)
        solo_bulto = _producto(db, "TV-PB", venta_unidad=False)
        solo_unidad = _producto(db, "TV-PU", venta_bulto=False)
        pedido = pedido_service.crear_borrador(db, cliente, _admin(db))

        with pytest.raises(ValueError, match="unitari"):
            pedido_service.agregar_item(db, pedido, solo_bulto, 1, "unidad")
        with pytest.raises(ValueError, match="bulto"):
            pedido_service.agregar_item(db, pedido, solo_unidad, 1, "bulto")

        item = pedido_service.agregar_item(db, pedido, solo_bulto, 1, "bulto")
        assert item.unidad_pedido == "bulto"
        assert item.precio_unitario == pytest.approx(1000.0)
        with pytest.raises(ValueError, match="unitari"):
            pedido_service.editar_item(db, pedido, item, unidad_pedido="unidad")

    def test_autoventa_rechaza_tipo_deshabilitado(self, db):
        admin = _admin(db)
        cliente = _cliente(db)
        p = _producto(db, "TV-AV", venta_unidad=False, venta_bulto=True)
        ruta = autoventa_service.iniciar_ruta(db, admin.id)

        with pytest.raises(ValueError, match="unitari"):
            autoventa_service.crear_autoventa(
                db,
                cliente_id=cliente.id,
                items=[{"producto_id": p.id, "cantidad": 1, "unidad_pedido": "unidad"}],
                condicion_pago="CONTRA_ENTREGA",
                cobros=[{"medio_pago": "efectivo", "monto": 100}],
                preventista_id=admin.id,
                reparto_id=ruta["reparto_id"],
            )

        resultado = autoventa_service.crear_autoventa(
            db,
            cliente_id=cliente.id,
            items=[{"producto_id": p.id, "cantidad": 1, "unidad_pedido": "bulto"}],
            condicion_pago="CONTRA_ENTREGA",
            cobros=[{"medio_pago": "efectivo", "monto": 1000}],
            preventista_id=admin.id,
            reparto_id=ruta["reparto_id"],
        )
        assert resultado["venta"]["total"] == pytest.approx(1000.0)


class TestTiposVentaUI:
    def test_modal_tiene_toggles_y_columna_precio_bulto(self):
        vista = (RAIZ / "frontend/src/views/ProductsView.vue").read_text(encoding="utf-8")
        assert 'label="Venta unitaria"' in vista
        assert 'label="Venta por bulto"' in vista
        assert "setTipoVenta('unidad'" in vista
        assert "setTipoVenta('bulto'" in vista
        assert "venta_unidad: true" in vista
        assert "venta_bulto: true" in vista
        assert "{ key: 'precio_bulto', label: 'Precio por bulto'" in vista
        assert '<template #precio_bulto="{ row }">' in vista

    def test_catalogos_respetan_tipos_de_venta(self):
        card = (RAIZ / "frontend/src/components/autoventa/ProductCard.vue").read_text(encoding="utf-8")
        pedido = (RAIZ / "frontend/src/views/PedidoNuevoView.vue").read_text(encoding="utf-8")
        assert "producto.venta_unidad !== false" in card
        assert "producto.venta_bulto !== false" in card
        assert "vendeUnidadProducto(p)" in pedido
        assert "vendeBultoProducto(p)" in pedido
