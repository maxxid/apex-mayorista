"""Oficina: revisar los pedidos que entraron, confirmarlos e imprimirlos."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.routers import pedidos as router
from app.services import documentos_pdf, pedido_service

pypdf = pytest.importorskip("pypdf")

NOMBRE_LARGO = "Galletitas Surtidas Familiares Rellenas de Chocolate y Vainilla Edicion Aniversario X 850 G"


@pytest.fixture
def Sesion(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'p.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        ListaPrecio(id=1, nombre="General", es_default=True),
        Cliente(id=1, nombre="Kiosco", activo=True),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=5, activo=True),
        Producto(id=2, nombre=NOMBRE_LARGO, codigo_barras="2", precio_venta=100, precio_costo=50,
                 stock_actual=500, activo=True, unidades_por_bulto=12),
    ])
    s.commit()
    s.close()
    yield fabrica
    engine.dispose()


@pytest.fixture
def db(Sesion):
    s = Sesion()
    yield s
    s.close()


def _pedido(db, estado="CONFIRMADO", items=((1, 1, "unidad"),), dias=0):
    n = db.query(Pedido).count() + 1
    p = Pedido(numero=f"P-{n}", cliente_id=1, sucursal_id=1, preventista_id=1, estado=estado,
               fecha_pedido=datetime.now(timezone.utc) - timedelta(days=dias),
               condicion_pago="CONTRA_ENTREGA", origen="PREVENTA")
    for prod, cant, unidad in items:
        precio = 1000 if unidad == "bulto" else 100
        p.items.append(PedidoItem(producto_id=prod, cantidad=cant, unidad_pedido=unidad,
                                  precio_unitario=precio, subtotal=cant * precio))
    db.add(p)
    db.flush()
    pedido_service.recalcular_totales(db, p)
    db.commit()
    return p.id


def _pdf(db, ids, resumen=False, **k):
    return router.pipeline_pdf(
        router.PipelinePdfRequest(pedido_ids=ids, incluir_resumen=resumen, **k),
        db=db, user=db.get(Usuario, 1))


def _texto(resp):
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(BytesIO(resp.body)).pages)


def test_el_remito_se_puede_volver_a_imprimir(db):
    """Si la descarga falla o se moja el papel, el pedido ya está en Preparado."""
    pid = _pedido(db)
    _pdf(db, [pid])
    resp = _pdf(db, [pid], reimprimir=True)
    assert "P-1" in _texto(resp)
    assert db.get(Pedido, pid).estado == "PREPARADO"


@pytest.mark.parametrize("estado", ["BORRADOR", "CONFIRMADO", "ANULADO"])
def test_reimprimir_es_solo_para_los_ya_preparados(db, estado):
    pid = _pedido(db, estado)
    with pytest.raises(HTTPException) as e:
        _pdf(db, [pid], reimprimir=True)
    assert e.value.status_code == 400
    db.rollback()
    assert db.get(Pedido, pid).estado == estado


def test_la_hora_del_pdf_es_la_argentina(db, monkeypatch):
    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            # 30/12 01:30 en el servidor (UTC) = 29/12 22:30 acá.
            fijo = datetime(2026, 12, 30, 1, 30, tzinfo=timezone.utc)
            return fijo.astimezone(tz) if tz else fijo.replace(tzinfo=None)
    pid = _pedido(db)
    monkeypatch.setattr(documentos_pdf, "datetime", Reloj)
    texto = _texto(_pdf(db, [pid], resumen=True))
    assert "29/12/2026 22:30" in texto
    assert "30/12/2026" not in texto


def test_nombres_largos_no_se_pisan_con_el_precio(db):
    pid = _pedido(db, items=((2, 1, "unidad"),))
    texto = _texto(_pdf(db, [pid], resumen=True))
    assert NOMBRE_LARGO not in texto  # entra en más de un renglón
    assert NOMBRE_LARGO in " ".join(texto.split())


def test_nombre_con_simbolos_no_rompe_el_pdf(db):
    db.get(Producto, 1).nombre = "Fideos <b>N&3 & Salsa"
    db.commit()
    assert "Fideos <b>N&3 & Salsa" in _texto(_pdf(db, [_pedido(db)], resumen=True))


def test_el_papel_dice_cuantas_unidades_trae_el_bulto(db):
    pid = _pedido(db, items=((2, 3, "bulto"),))
    assert _texto(_pdf(db, [pid], resumen=True)).count("bulto x12") == 2


def test_stock_justo_va_para_el_pedido_que_entro_primero(db):
    nuevo = _pedido(db, "BORRADOR", ((1, 4, "unidad"),), dias=0)
    viejo = _pedido(db, "BORRADOR", ((1, 4, "unidad"),), dias=2)
    router.lote_pipeline(  # la pantalla manda primero el más nuevo
        router.LotePipelineRequest(accion="confirmar_con_stock", pedido_ids=[nuevo, viejo]),
        db=db, user=db.get(Usuario, 1))
    db.expire_all()
    assert db.get(Pedido, viejo).estado == "CONFIRMADO"
    assert db.get(Pedido, nuevo).estado == "BORRADOR"


def test_descartar_nuevos_no_anula_uno_recien_confirmado(Sesion, db):
    pid = _pedido(db, "BORRADOR")
    pedido = db.get(Pedido, pid)
    assert pedido.estado == "BORRADOR"
    otra = Sesion()
    pedido_service.confirmar(otra, otra.get(Pedido, pid))
    otra.close()
    r = pedido_service.aplicar_lote_pipeline(db, [pedido], "descartar_todos")
    db.expire_all()
    assert r["descartados"] == 0
    assert db.get(Pedido, pid).estado == "CONFIRMADO"


def test_confirmar_en_lote_no_cuenta_uno_que_confirmo_otro(Sesion, db):
    pid = _pedido(db, "BORRADOR")
    pedido = db.get(Pedido, pid)
    otra = Sesion()
    pedido_service.confirmar(otra, otra.get(Pedido, pid))
    otra.close()
    r = pedido_service.aplicar_lote_pipeline(db, [pedido], "confirmar_todos")
    assert r["confirmados"] == 0 and len(r["omitidos"]) == 1


@pytest.mark.parametrize("destino", ["PREPARADO", "ANULADO"])
def test_mover_con_la_pantalla_vieja_no_pisa_el_estado_real(Sesion, db, destino):
    pid = _pedido(db)
    pedido = db.get(Pedido, pid)
    assert pedido.estado == "CONFIRMADO"
    otra = Sesion()
    otra.get(Pedido, pid).estado = "EN_RUTA"
    otra.commit()
    otra.close()
    with pytest.raises(ValueError):
        pedido_service.mover_en_pipeline(db, pedido, destino)
    db.rollback()
    db.expire_all()
    assert db.get(Pedido, pid).estado == "EN_RUTA"


def test_pdf_no_prepara_un_pedido_que_se_reabrio_mientras_tanto(Sesion, db, monkeypatch):
    pid = _pedido(db)
    original = documentos_pdf.pedidos_confirmados_pdf

    def lento(pedidos, **k):
        def reabrir():
            otra = Sesion()
            try:
                pedido_service.reabrir(otra, otra.get(Pedido, pid))
                return True
            except Exception:
                otra.rollback()
            finally:
                otra.close()
        ex = ThreadPoolExecutor(1)
        f = ex.submit(reabrir)
        try:
            f.result(timeout=1)
        except Exception:
            pass
        lento.futuro = f
        return original(pedidos, **k)

    monkeypatch.setattr(documentos_pdf, "pedidos_confirmados_pdf", lento)
    _pdf(db, [pid])
    # Reabrirlo tuvo que esperar a que se imprima, y ahí avisa que ya se preparó.
    assert not lento.futuro.result(timeout=25)
    db.expire_all()
    p = db.get(Pedido, pid)
    assert p.estado == "PREPARADO" and p.remito_impreso


def test_tablero_con_muchos_entregados_no_los_manda_todos(db):
    db.bulk_save_objects([
        Pedido(numero=f"E-{i}", cliente_id=1, sucursal_id=1, preventista_id=1, estado="ENTREGADO",
               total=10, fecha_pedido=datetime.now(timezone.utc) - timedelta(days=i % 90))
        for i in range(300)
    ])
    db.commit()
    abierto = _pedido(db, dias=100)

    def ver(**k):
        args = dict(filtro="all", zona_id=None, preventista_id=None, search=None)
        return router.pipeline(**{**args, **k}, db=db, user=db.get(Usuario, 1)).data

    data = ver()
    col = {c["estado"]: c for c in data["columnas"]}
    assert len(col["ENTREGADO"]["pedidos"]) == 50
    assert col["ENTREGADO"]["cantidad"] == 300 and col["ENTREGADO"]["total"] == 3000
    assert data["resumen"]["entregados"] == 300 and data["resumen"]["monto_entregado"] == 3000
    assert data["resumen"]["total"] == 301
    assert [p["id"] for p in col["CONFIRMADO"]["pedidos"]] == [abierto]
    # Lo que no se muestra se encuentra buscando.
    encontrado = {c["estado"]: c for c in ver(search="E-299")["columnas"]}["ENTREGADO"]
    assert [p["numero"] for p in encontrado["pedidos"]] == ["E-299"]


def test_reparto_activo_no_deja_anular(db):
    pid = _pedido(db, "PREPARADO")
    db.add_all([Reparto(id=1, estado="PLANIFICADO", fecha=datetime.now(timezone.utc)),
                RepartoPedido(reparto_id=1, pedido_id=pid, orden=1)])
    db.commit()
    with pytest.raises(HTTPException) as e:
        router.mover_estado_pipeline(pid, router.EstadoPipelineRequest(estado="ANULADO"),
                                     db=db, user=db.get(Usuario, 1))
    assert "Repartos" in e.value.detail


# ── Dos A5 por hoja A4 ───────────────────────────────────────────────────

def _hojas(resp):
    return [p.extract_text() for p in pypdf.PdfReader(BytesIO(resp.body)).pages]


def test_dos_remitos_por_hoja_a4_apaisada(db):
    ids = [_pedido(db) for _ in range(5)]
    resp = _pdf(db, ids)
    paginas = pypdf.PdfReader(BytesIO(resp.body)).pages
    assert len(paginas) == 3
    caja = paginas[0].mediabox
    assert (round(caja.width), round(caja.height)) == (842, 595)
    hojas = _hojas(resp)
    assert "Pedido P-1" in hojas[0] and "Pedido P-2" in hojas[0]
    assert "Pedido P-3" in hojas[1] and "Pedido P-4" in hojas[1]
    assert " de " not in hojas[2].split("REMITO")[0]


def test_el_resumen_comparte_hoja_con_el_primer_remito(db):
    hojas = _hojas(_pdf(db, [_pedido(db)], resumen=True))
    assert len(hojas) == 1
    assert "RESUMEN DE PEDIDOS CONFIRMADOS" in hojas[0] and "REMITO" in hojas[0]


def test_pedido_largo_sigue_en_otra_media_hoja_numerada(db):
    largo = _pedido(db, items=tuple((1, 1, "unidad") for _ in range(45)))
    corto = _pedido(db)
    todo = "\n".join(_hojas(_pdf(db, [largo, corto])))
    assert "Pedido P-1 · hoja 1 de 2" in todo and "Pedido P-1 · hoja 2 de 2" in todo
    assert "Pedido P-2 · hoja" not in todo
    assert todo.count("Firma del cliente") == 2
