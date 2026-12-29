"""Pipeline: PDF de pedidos confirmados (tickets) con o sin resumen; al
generarlo pasan solos a Preparado y quedan con el remito impreso."""

from io import BytesIO

import pytest
from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.auditoria import Auditoria
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import pedidos as router_pedidos
from app.routers.pedidos import PipelinePdfRequest
from app.services import documentos_pdf, pedido_service, producto_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_pdf", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="prev_pdf", nombre="Preventista", password_hash="x",
                            rol="preventista", activo=True))
        session.add(Usuario(username="prev_pdf_otro", nombre="Otro", password_hash="x",
                            rol="preventista", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.add(Zona(id=1, nombre="Centro", activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db, username):
    return db.query(Usuario).filter(Usuario.username == username).first()


def _cliente(db, nombre, doc):
    c = Cliente(nombre=nombre, tipo_documento="DNI", numero_documento=doc,
                direccion=f"Calle {doc}", telefono="3884000000", zona_id=1,
                activo=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo, precio, stock=100):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio,
        "unidades_por_bulto": 12,
        "precio_unidad": precio,
        "cantidad_inicial": stock,
    })


def _pedido(db, cliente, preventista, items, confirmar=True):
    p = pedido_service.crear_borrador(db, cliente, preventista)
    for producto, cantidad in items:
        pedido_service.agregar_item(db, p, producto, cantidad, "unidad")
    db.refresh(p)
    if confirmar:
        pedido_service.mover_en_pipeline(db, p, "CONFIRMADO")
    db.refresh(p)
    return p


def _texto_paginas(resp):
    reader = PdfReader(BytesIO(resp.body))
    return [page.extract_text() or "" for page in reader.pages]


def test_pdf_confirmados_genera_tickets_y_pasa_a_preparado(db):
    admin = _user(db, "admin_pdf")
    prev = _user(db, "prev_pdf")
    c1 = _cliente(db, "Kiosco Norte", "30111222")
    c2 = _cliente(db, "Almacén Sur", "30111223")
    a = _producto(db, "PDF-A", 1000.0)
    b = _producto(db, "PDF-B", 500.0)

    p1 = _pedido(db, c1, prev, [(a, 2)])
    p2 = _pedido(db, c2, prev, [(b, 3)])
    borrador = _pedido(db, c2, prev, [(a, 1)], confirmar=False)

    resp = router_pedidos.pipeline_pdf(
        PipelinePdfRequest(
            pedido_ids=[p1.id, p2.id, borrador.id, 99999],
            incluir_resumen=False,
        ),
        db=db, user=admin,
    )

    assert resp.status_code == 200
    assert resp.media_type == "application/pdf"
    assert resp.body[:5] == b"%PDF-"
    assert resp.headers["X-Pedidos-Incluidos"] == "2"
    assert resp.headers["X-Pedidos-Omitidos"] == "2"
    assert "pedidos_confirmados_" in resp.headers["Content-Disposition"]
    assert "resumen" not in resp.headers["Content-Disposition"]

    paginas = _texto_paginas(resp)
    assert len(paginas) == 1  # dos remitos A5 en una hoja A4
    assert paginas[0].count("REMITO / BOLETA DE ENTREGA") == 2
    assert p1.numero in paginas[0] and "Kiosco Norte" in paginas[0]
    assert "REMITO / BOLETA DE ENTREGA" in paginas[0]
    assert a.nombre in paginas[0]
    assert p2.numero in paginas[0] and "Almacén Sur" in paginas[0]
    assert b.nombre in paginas[0]
    assert "RESUMEN DE PEDIDOS CONFIRMADOS" not in "\n".join(paginas)

    for p in (p1, p2, borrador):
        db.refresh(p)
    assert p1.estado == "PREPARADO" and p1.remito_impreso is True
    assert p2.estado == "PREPARADO" and p2.remito_impreso is True
    assert borrador.estado == "BORRADOR" and borrador.remito_impreso is False

    eventos = db.query(Auditoria).filter(Auditoria.tipo == "pedido_estado_pipeline").all()
    assert len(eventos) == 2
    assert all('"hasta": "PREPARADO"' in (e.detalle or "") for e in eventos)
    assert all('"lote": "pdf_pedidos"' in (e.detalle or "") for e in eventos)
    assert db.query(Auditoria).filter(Auditoria.tipo == "pedido_remito_impreso").count() == 2


def test_pdf_con_resumen_agrega_pagina_de_listado_y_productos(db):
    admin = _user(db, "admin_pdf")
    prev = _user(db, "prev_pdf")
    c1 = _cliente(db, "Kiosco Norte", "30111222")
    c2 = _cliente(db, "Almacén Sur", "30111223")
    a = _producto(db, "PDF-A", 1000.0)
    b = _producto(db, "PDF-B", 500.0)

    p1 = _pedido(db, c1, prev, [(a, 2), (b, 1)])
    p2 = _pedido(db, c2, prev, [(a, 1)])
    p3 = _pedido(db, c2, prev, [(b, 2)])

    resp = router_pedidos.pipeline_pdf(
        PipelinePdfRequest(
            pedido_ids=[p1.id, p2.id, p3.id],
            incluir_resumen=True,
        ),
        db=db, user=admin,
    )
    assert resp.status_code == 200
    assert "pedidos_confirmados_resumen_" in resp.headers["Content-Disposition"]
    paginas = _texto_paginas(resp)
    assert len(paginas) == 2  # resumen + 3 remitos, dos por hoja
    resumen, primer_remito = paginas[0].split("REMITO / BOLETA DE ENTREGA")
    assert "RESUMEN DE PEDIDOS CONFIRMADOS" in resumen
    assert "3 pedido(s)" in resumen
    for numero in (p1.numero, p2.numero, p3.numero):
        assert numero in resumen
    assert "Kiosco Norte" in resumen and "Almacén Sur" in resumen
    assert "TOTAL" in resumen
    assert "4.500,00" in resumen  # total general 2500 + 1000 + 1000
    assert "Productos a preparar" in resumen
    assert a.nombre in resumen and b.nombre in resumen
    # Los remitos siguen al resumen, en orden
    assert p1.numero in primer_remito
    assert paginas[1].count("REMITO / BOLETA DE ENTREGA") == 2
    assert paginas[1].index(p2.numero) < paginas[1].index(p3.numero)


def test_pdf_sin_reportlab_no_mueve_estado(db, monkeypatch):
    admin = _user(db, "admin_pdf")
    prev = _user(db, "prev_pdf")
    c1 = _cliente(db, "Kiosco Norte", "30111222")
    a = _producto(db, "PDF-A", 1000.0)
    p1 = _pedido(db, c1, prev, [(a, 2)])

    monkeypatch.setattr(documentos_pdf, "REPORTLAB_DISPONIBLE", False)
    with pytest.raises(HTTPException) as exc:
        router_pedidos.pipeline_pdf(
            PipelinePdfRequest(pedido_ids=[p1.id]), db=db, user=admin
        )
    assert exc.value.status_code == 503
    db.refresh(p1)
    assert p1.estado == "CONFIRMADO"
    assert p1.remito_impreso is False
    assert db.query(Auditoria).count() == 0


def test_pdf_valida_permisos_y_estado(db):
    admin = _user(db, "admin_pdf")
    prev = _user(db, "prev_pdf")
    otro = _user(db, "prev_pdf_otro")
    c1 = _cliente(db, "Kiosco Norte", "30111222")
    a = _producto(db, "PDF-A", 1000.0)
    propio = _pedido(db, c1, prev, [(a, 1)])
    ajeno = _pedido(db, c1, otro, [(a, 1)])
    borrador = _pedido(db, c1, prev, [(a, 1)], confirmar=False)

    with pytest.raises(HTTPException) as exc:
        router_pedidos.pipeline_pdf(
            PipelinePdfRequest(pedido_ids=[propio.id, ajeno.id]), db=db, user=prev
        )
    assert exc.value.status_code == 403
    db.refresh(propio)
    db.refresh(ajeno)
    assert propio.estado == "CONFIRMADO" and ajeno.estado == "CONFIRMADO"

    with pytest.raises(HTTPException) as exc:
        router_pedidos.pipeline_pdf(PipelinePdfRequest(pedido_ids=[]), db=db, user=admin)
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        router_pedidos.pipeline_pdf(
            PipelinePdfRequest(pedido_ids=[borrador.id, 88888]), db=db, user=admin
        )
    assert exc.value.status_code == 400
    db.refresh(borrador)
    assert borrador.estado == "BORRADOR"

    ok = router_pedidos.pipeline_pdf(
        PipelinePdfRequest(pedido_ids=[propio.id]), db=db, user=prev
    )
    assert ok.status_code == 200
    db.refresh(propio)
    assert propio.estado == "PREPARADO" and propio.remito_impreso is True
