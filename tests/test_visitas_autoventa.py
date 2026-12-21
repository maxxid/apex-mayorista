"""Visitas de clientes: fecha offline, idempotencia y vínculo con la ruta."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.security import hash_password
from app.database import Base
from app.models.cliente import Cliente
from app.models.usuario import Sucursal, Usuario
from app.models.visita_cliente import VisitaCliente
from app.routers import pedidos as pedidos_router
from app.routers.pedidos import VisitaRequest
from app.services import autoventa_service, pedido_service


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
        username="admin_visitas",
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
        nombre="Kiosco Visitas",
        tipo_documento="DNI",
        numero_documento="30999888",
        limite_credito=50000,
        saldo_cta_corriente=0,
        activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def test_registrar_visita_preserva_fecha_local_y_deduplica_por_clave(db):
    admin = _admin(db)
    cliente = _cliente(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    # 20/12/2026 13:45 en Argentina (UTC-3) = 16:45 UTC.
    fecha_local = datetime(2026, 12, 20, 13, 45, tzinfo=timezone(timedelta(hours=-3)))

    primera = pedido_service.registrar_visita(
        db,
        cliente,
        admin,
        "NO_COMPRO",
        motivo_no_compra="sin_stock: no se pudo ofrecer",
        lat=-34.6,
        lng=-58.4,
        fecha=fecha_local,
        idempotency_key="visita-offline-1",
        reparto_id=ruta["reparto_id"],
    )
    segunda = pedido_service.registrar_visita(
        db,
        cliente,
        admin,
        "NO_COMPRO",
        motivo_no_compra="sin_stock: no se pudo ofrecer",
        fecha=fecha_local,
        idempotency_key="visita-offline-1",
        reparto_id=ruta["reparto_id"],
    )

    assert segunda.id == primera.id
    assert db.query(VisitaCliente).count() == 1
    assert primera.resultado == "NO_COMPRO"
    assert primera.motivo_no_compra == "sin_stock: no se pudo ofrecer"
    assert primera.reparto_id == ruta["reparto_id"]
    assert primera.idempotency_key == "visita-offline-1"
    assert primera.fecha.replace(tzinfo=None) == datetime(2026, 12, 20, 16, 45)


def test_registrar_visita_sin_fecha_usa_ahora(db):
    admin = _admin(db)
    cliente = _cliente(db)
    antes = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=2)
    visita = pedido_service.registrar_visita(
        db, cliente, admin, "NO_COMPRO", motivo_no_compra="cerrado"
    )
    despues = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=2)
    assert antes <= visita.fecha.replace(tzinfo=None) <= despues


def test_visita_rechaza_resultado_invalido(db):
    admin = _admin(db)
    cliente = _cliente(db)
    with pytest.raises(ValueError, match="Resultado de visita inválido"):
        pedido_service.registrar_visita(db, cliente, admin, "TAL_VEZ")


def test_endpoint_visitas_acepta_ruta_fecha_y_clave_idempotente(db):
    admin = _admin(db)
    cliente = _cliente(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    fecha_local = datetime(2026, 12, 20, 10, 30, tzinfo=timezone(timedelta(hours=-3)))

    body = VisitaRequest(
        cliente_id=cliente.id,
        resultado="NO_COMPRO",
        motivo_no_compra="sin_stock: sin mercadería para ofrecer",
        lat=-34.6,
        lng=-58.4,
        fecha=fecha_local,
        idempotency_key="visita-api-1",
        reparto_id=ruta["reparto_id"],
    )
    primera = pedidos_router.registrar_visita(body, db=db, user=admin)
    segunda = pedidos_router.registrar_visita(body, db=db, user=admin)

    assert primera.data["id"] == segunda.data["id"]
    assert primera.data["resultado"] == "NO_COMPRO"
    assert db.query(VisitaCliente).count() == 1
    visita = db.query(VisitaCliente).first()
    assert visita.reparto_id == ruta["reparto_id"]
    assert visita.motivo_no_compra == "sin_stock: sin mercadería para ofrecer"
    assert visita.fecha.replace(tzinfo=None) == datetime(2026, 12, 20, 13, 30)


def test_endpoint_visitas_rechaza_ruta_inactiva(db):
    admin = _admin(db)
    cliente = _cliente(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    autoventa_service.cerrar_ruta(db, ruta["reparto_id"], admin.id)

    body = VisitaRequest(
        cliente_id=cliente.id,
        resultado="NO_COMPRO",
        motivo_no_compra="sin_plata: otro día",
        reparto_id=ruta["reparto_id"],
    )
    with pytest.raises(HTTPException) as exc:
        pedidos_router.registrar_visita(body, db=db, user=admin)
    assert exc.value.status_code == 400
    assert db.query(VisitaCliente).count() == 0


def test_endpoint_visitas_reintento_idempotente_funciona_con_ruta_cerrada(db):
    admin = _admin(db)
    cliente = _cliente(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)
    body = VisitaRequest(
        cliente_id=cliente.id,
        resultado="NO_COMPRO",
        motivo_no_compra="sin_stock: sin mercadería",
        idempotency_key="visita-retry-cerrada-1",
        reparto_id=ruta["reparto_id"],
    )
    primera = pedidos_router.registrar_visita(body, db=db, user=admin)
    autoventa_service.cerrar_ruta(db, ruta["reparto_id"], admin.id)

    segunda = pedidos_router.registrar_visita(body, db=db, user=admin)
    assert segunda.data["id"] == primera.data["id"]
    assert segunda.data["idempotente"] is True
    assert db.query(VisitaCliente).count() == 1

    otra = VisitaRequest(
        cliente_id=cliente.id,
        resultado="NO_COMPRO",
        motivo_no_compra="ausente",
        idempotency_key="visita-retry-cerrada-2",
        reparto_id=ruta["reparto_id"],
    )
    with pytest.raises(HTTPException) as exc:
        pedidos_router.registrar_visita(otra, db=db, user=admin)
    assert exc.value.status_code == 400
    assert db.query(VisitaCliente).count() == 1


def test_endpoint_visitas_valida_dueno_de_la_ruta(db):
    admin = _admin(db)
    otro = Usuario(
        username="preventista_visitas",
        password_hash=hash_password("x"),
        nombre="Otro",
        rol="preventista",
        activo=True,
    )
    db.add(otro)
    db.commit()
    db.refresh(otro)
    cliente = _cliente(db)
    ruta = autoventa_service.iniciar_ruta(db, admin.id)

    body = VisitaRequest(
        cliente_id=cliente.id,
        resultado="NO_COMPRO",
        motivo_no_compra="ausente",
        reparto_id=ruta["reparto_id"],
    )
    with pytest.raises(HTTPException) as exc:
        pedidos_router.registrar_visita(body, db=db, user=otro)
    assert exc.value.status_code == 403
    assert db.query(VisitaCliente).count() == 0
