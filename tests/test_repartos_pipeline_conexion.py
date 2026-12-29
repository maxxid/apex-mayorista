"""Puente Pipeline ↔ Repartos ↔ Hoja de Ruta.

- Un pedido PREPARADO (ticket/remito impreso desde Pipeline) aparece como
  pendiente para cargar en un reparto de su zona, aunque el cliente tenga otro
  día de visita; CONFIRMADO/REPROGRAMADO siguen la regla de zona + día.
- Volver un reparto a PLANIFICADO no baja a CONFIRMADO un pedido cuyo remito ya
  se imprimió.
- Un pedido en un reparto activo no se puede anular ni bajar a Confirmado desde
  Pipeline: primero se quita desde Repartos.
- El flujo completo: Preparado → Repartos → EN_RUTA (abre caja) → entrega en
  Hoja de Ruta genera Venta y deja el pedido ENTREGADO.
- El detalle del pedido informa su reparto activo (id, estado, zona) y cada
  parada informa si el ticket/remito ya se imprimió.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.producto import Producto
from app.models.reparto import RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.services import entrega_service, pedido_service, producto_service, reparto_service

FECHA = datetime(2026, 12, 7, tzinfo=timezone.utc)
DIA = FECHA.weekday()


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_con", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="rep_con", nombre="Repartidor", password_hash="x",
                            rol="repartidor", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_con").first()


def _rep(db):
    return db.query(Usuario).filter(Usuario.username == "rep_con").first()


def _zona(db):
    zona = Zona(nombre="Centro", dias_reparto=[DIA], activo=True)
    db.add(zona)
    db.commit()
    db.refresh(zona)
    return zona


def _cliente(db, doc, zona, dia=None):
    c = Cliente(
        nombre=f"Cliente {doc}", numero_documento=doc, zona_id=zona.id,
        dia_visita=DIA if dia is None else dia, activo=True,
        limite_credito=0, saldo_cta_corriente=0,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo="CON-P", stock=100):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": 100,
        "precio_unidad": 100,
        "unidades_por_bulto": 12,
        "cantidad_inicial": stock,
    })


def _pedido(db, cliente, producto, confirmar=True):
    p = pedido_service.crear_borrador(db, cliente, _admin(db), condicion_pago="CONTRA_ENTREGA")
    pedido_service.agregar_item(db, p, producto, 2, "unidad")
    if confirmar:
        pedido_service.mover_en_pipeline(db, p, "CONFIRMADO")
    db.refresh(p)
    return p


def _marcar_preparado(db, pedido):
    """Simula la generación del PDF de confirmados (como hace pipeline/pdf)."""
    pedido.estado = "PREPARADO"
    pedido.remito_impreso = True
    db.commit()
    db.refresh(pedido)
    return pedido


def test_pendientes_y_armado_incluyen_preparados_de_cualquier_dia(db):
    zona = _zona(db)
    prod = _producto(db)
    c_dia = _cliente(db, "DIA-1", zona)
    c_otro = _cliente(db, "OTRO-1", zona, dia=(DIA + 1) % 7)

    conf_dia = _pedido(db, c_dia, prod)
    conf_otro = _pedido(db, c_otro, prod)          # confirmado otro día: no
    prep_dia = _marcar_preparado(db, _pedido(db, c_dia, prod))
    prep_otro = _marcar_preparado(db, _pedido(db, c_otro, prod))  # preparado: sí
    reprogramado_dia = _pedido(db, c_dia, prod)
    reprogramado_dia.estado = "REPROGRAMADO"
    db.commit()

    pendientes = reparto_service.pedidos_pendientes_para_zona(db, FECHA, zona.id)
    ids = {p.id for p in pendientes}
    assert conf_dia.id in ids
    assert prep_dia.id in ids
    assert prep_otro.id in ids
    assert reprogramado_dia.id in ids
    assert conf_otro.id not in ids

    reparto = reparto_service.armar_por_zona_y_dia(db, FECHA, zona, repartidor=_rep(db))
    assert {rp.pedido_id for rp in reparto.pedidos} == ids

    # Ya cargados en el reparto, dejan de estar pendientes
    assert reparto_service.pedidos_pendientes_para_zona(db, FECHA, zona.id) == []


def test_volver_a_planificado_conserva_preparado_con_remito_impreso(db):
    zona = _zona(db)
    prod = _producto(db)
    cliente = _cliente(db, "REM-1", zona)

    con_remito = _marcar_preparado(db, _pedido(db, cliente, prod))
    sin_remito = _pedido(db, cliente, prod)

    reparto = reparto_service.crear(db, FECHA, zona=zona)
    reparto_service.agregar_pedido(db, reparto, con_remito)
    reparto_service.agregar_pedido(db, reparto, sin_remito)

    reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
    reparto_service.cambiar_estado(db, reparto, "PLANIFICADO")
    db.refresh(con_remito)
    db.refresh(sin_remito)
    assert con_remito.estado == "PREPARADO"
    assert sin_remito.estado == "CONFIRMADO"


def test_pipeline_no_anula_ni_baja_pedido_en_reparto_activo(db):
    zona = _zona(db)
    prod = _producto(db)
    cliente = _cliente(db, "BLOQ-1", zona)

    pedido = _marcar_preparado(db, _pedido(db, cliente, prod))
    reparto = reparto_service.crear(db, FECHA, zona=zona)
    reparto_service.agregar_pedido(db, reparto, pedido)

    with pytest.raises(ValueError, match=f"reparto #{reparto.id}"):
        pedido_service.mover_en_pipeline(db, pedido, "ANULADO")
    with pytest.raises(ValueError, match="reparto"):
        pedido_service.mover_en_pipeline(db, pedido, "CONFIRMADO")
    with pytest.raises(ValueError, match="reparto"):
        pedido_service.anular(db, pedido, "sin stock")
    db.refresh(pedido)
    assert pedido.estado == "PREPARADO"

    # Quitado del reparto, Pipeline vuelve a poder operar sobre él
    reparto_service.quitar_pedido(db, reparto, pedido.id)
    pedido, _ = pedido_service.mover_en_pipeline(db, pedido, "ANULADO", motivo="sin stock")
    assert pedido.estado == "ANULADO"


def test_contrato_repartos_muestra_estado_de_pedidos_preparados():
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent
    servicio = (raiz / "app" / "services" / "reparto_service.py").read_text(encoding="utf-8")
    pedidos_svc = (raiz / "app" / "services" / "pedido_service.py").read_text(encoding="utf-8")
    vista = (raiz / "frontend" / "src" / "views" / "RepartosView.vue").read_text(encoding="utf-8")

    assert 'condiciones = [Pedido.estado == "PREPARADO"]' in servicio
    assert "def reparto_activo_de_pedido(db: Session, pedido_id: int)" in servicio
    assert 'return "PREPARADO" if pedido.remito_impreso else "CONFIRMADO"' in servicio
    assert "def _validar_sin_reparto_activo(db: Session, pedido: Pedido, accion: str)" in pedidos_svc
    assert 'p.estado === \'PREPARADO\'' in vista
    assert "{{ p.estado }}" in vista


def test_flujo_preparado_reparto_en_ruta_y_entrega_en_hoja_de_ruta(db):
    zona = _zona(db)
    prod = _producto(db, stock=100)
    cliente = _cliente(db, "FLU-1", zona)
    pedido = _marcar_preparado(db, _pedido(db, cliente, prod))

    reparto = reparto_service.armar_por_zona_y_dia(db, FECHA, zona, repartidor=_rep(db))
    assert {rp.pedido_id for rp in reparto.pedidos} == {pedido.id}

    reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
    reparto_service.cambiar_estado(db, reparto, "CARGADO")
    reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
    db.refresh(pedido)
    assert pedido.estado == "EN_RUTA"
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    assert caja is not None and caja.estado == "ABIERTA"

    rp = db.query(RepartoPedido).filter(
        RepartoPedido.reparto_id == reparto.id,
        RepartoPedido.pedido_id == pedido.id,
    ).first()
    venta, _warnings = entrega_service.entregar(db, rp, "ENTREGADO", usuario_id=_rep(db).id)
    assert venta is not None and venta.total == 200
    db.refresh(pedido)
    assert pedido.estado == "ENTREGADO"
    assert pedido.venta_id == venta.id
    db.refresh(rp)
    assert rp.estado_entrega == "ENTREGADO"
    assert db.query(Producto).filter(Producto.id == prod.id).first().stock_actual == 98


def test_detalle_pedido_informa_reparto_activo_y_remito_impreso_en_parada(db):
    from app.routers import pedidos as router_pedidos
    from app.routers import repartos as router_repartos

    zona = _zona(db)
    prod = _producto(db)
    cliente = _cliente(db, "RUTA-DET-1", zona)
    pedido = _marcar_preparado(db, _pedido(db, cliente, prod))

    # Sin reparto, el detalle no inventa un reparto activo.
    assert router_pedidos.obtener(pedido.id, db=db, user=_admin(db)).data["reparto_activo"] is None

    reparto = reparto_service.crear(db, FECHA, zona=zona)
    reparto_service.agregar_pedido(db, reparto, pedido)

    data = router_pedidos.obtener(pedido.id, db=db, user=_admin(db)).data
    activo = data["reparto_activo"]
    assert activo["id"] == reparto.id
    assert activo["estado"] == "PLANIFICADO"
    assert activo["zona_nombre"] == "Centro"
    assert activo["fecha"] == FECHA.date().isoformat()

    rp = reparto_service.reparto_activo_de_pedido(db, pedido.id)
    parada = router_repartos._rp_to_dict(rp)
    assert parada["remito_impreso"] is True
    assert parada["estado_pedido"] == "PREPARADO"

    # Al quitar la parada el pedido deja de estar en un reparto activo.
    reparto_service.quitar_pedido(db, reparto, pedido.id)
    assert router_pedidos.obtener(pedido.id, db=db, user=_admin(db)).data["reparto_activo"] is None

    # De vuelta en el reparto, el detalle acompaña el estado hasta la calle.
    reparto_service.agregar_pedido(db, reparto, pedido)
    reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
    reparto_service.cambiar_estado(db, reparto, "CARGADO")
    reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
    activo = router_pedidos.obtener(pedido.id, db=db, user=_admin(db)).data["reparto_activo"]
    assert activo["id"] == reparto.id
    assert activo["estado"] == "EN_RUTA"


def test_contrato_tramo_a_pipeline_hoja_ruta_y_repartos():
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent
    pipeline = (raiz / "frontend" / "src" / "views" / "PipelineView.vue").read_text(encoding="utf-8")
    hoja = (raiz / "frontend" / "src" / "views" / "HojaRutaView.vue").read_text(encoding="utf-8")
    repartos = (raiz / "frontend" / "src" / "views" / "RepartosView.vue").read_text(encoding="utf-8")

    # Pipeline: el detalle muestra el reparto activo y lleva a Repartos.
    assert "detalle.reparto_activo" in pipeline
    assert "En reparto #{{ detalle.reparto_activo.id }}" in pipeline
    assert "irARepartos" in pipeline
    assert "router.replace('/repartos')" in pipeline

    # Hoja de Ruta: cierre con confirmación inline y estado del remito por parada.
    assert "pideCerrar" in hoja
    assert "¿Cerrar el reparto y rendir la caja?" in hoja
    assert "p.remito_impreso" in hoja
    assert "Remito impreso" in hoja
    assert "Remito sin imprimir" in hoja
    assert "confirm(" not in hoja

    # Repartos: resalta en la calle / listo para salir, y distingue pendientes.
    assert "claseReparto" in repartos
    assert "Listo para salir" in repartos
    assert "En la calle" in repartos
    assert "Remito impreso" in repartos
    assert "ayudaEstadoPendiente" in repartos
    assert "confirm(" not in repartos
