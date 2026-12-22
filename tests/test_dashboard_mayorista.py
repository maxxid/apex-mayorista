"""Dashboard mayorista: unidades base, comparativas, alcance por rol y alertas."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta, VentaItem
from app.models.visita_cliente import VisitaCliente
from app.models.zona import Zona
from app.routers import dashboard as router
from app.services import dashboard_mayorista_service as servicio

UTC = timezone.utc
# Martes 22/12/2026 12:00 en Argentina.
AHORA = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    s.add(Sucursal(id=1, nombre="Principal"))
    for i, rol in enumerate(("admin", "preventista", "preventista", "repartidor", "cajero"), 1):
        s.add(Usuario(id=i, username=f"u{i}", nombre=f"Usuario {i}", password_hash="x", rol=rol, activo=True))
    s.add(ListaPrecio(id=1, nombre="Lista general", es_default=True, activo=True))
    s.add(Zona(id=1, nombre="Centro", activo=True))
    s.add(Cliente(id=1, nombre="Kiosco Uno", zona_id=1, dia_visita=1, activo=True))
    s.add(Cliente(id=2, nombre="Almacén Dos", zona_id=1, dia_visita=1, activo=True,
                  saldo_cta_corriente=1500, limite_credito=1000))
    s.add(Producto(id=1, codigo_barras="A", nombre="Alfajor", precio_venta=100, precio_costo=60,
                   unidades_por_bulto=12, stock_actual=20, activo=True))
    s.commit()
    yield s
    s.close()


def _user(db, uid=1):
    return db.get(Usuario, uid)


def _venta(db, numero, fecha=AHORA, total=1000, usuario_id=1, cliente_id=1, notas=None,
           cantidad=1, unidad="bulto", estado="confirmada"):
    v = Venta(numero=numero, usuario_id=usuario_id, cliente_id=cliente_id, sucursal_id=1,
              estado=estado, subtotal=total, total=total, fecha=fecha, notas=notas)
    db.add(v)
    db.flush()
    db.add(VentaItem(venta_id=v.id, producto_id=1, cantidad=cantidad, precio_unitario=total / cantidad,
                     precio_costo=60, subtotal=total, unidad_pedido=unidad,
                     unidades_por_bulto=12 if unidad == "bulto" else None))
    db.commit()
    return v


def _pedido(db, numero, estado="CONFIRMADO", preventista_id=2, fecha=AHORA, cantidad=1,
            entregada=0, total=1000, venta_id=None):
    p = Pedido(numero=numero, cliente_id=1, preventista_id=preventista_id, estado=estado, sucursal_id=1,
               fecha_pedido=fecha, subtotal=total, total=total, venta_id=venta_id)
    db.add(p)
    db.flush()
    db.add(PedidoItem(pedido_id=p.id, producto_id=1, unidad_pedido="bulto", cantidad=cantidad,
                      cantidad_entregada=entregada, precio_unitario=total / cantidad, subtotal=total))
    db.commit()
    return p


def _res(db, uid=1, periodo="hoy"):
    return servicio.resumen(db, _user(db, uid), periodo, ahora=AHORA)


def test_margen_y_unidades_convierten_bultos(db):
    _venta(db, "V1", total=2000, cantidad=2)
    r = _res(db)
    assert r["kpis"]["margen"] == 2000 - 2 * 12 * 60
    assert r["kpis"]["margen_pct"] == 28.0
    assert r["productos"][0]["unidades"] == 24


def test_venta_por_unidad_no_se_multiplica(db):
    _venta(db, "V1", total=300, cantidad=3, unidad="unidad")
    r = _res(db)
    assert r["kpis"]["margen"] == 300 - 3 * 60
    assert r["productos"][0]["unidades"] == 3


def test_hoy_se_compara_con_ayer_a_la_misma_hora(db):
    _venta(db, "V1", total=1500)
    _venta(db, "V2", total=1000, fecha=AHORA - timedelta(days=1, hours=1))
    _venta(db, "V3", total=9000, fecha=AHORA - timedelta(hours=20))
    _venta(db, "V4", total=5000, estado="anulada")
    r = _res(db)
    assert r["kpis"]["facturado"] == 1500
    assert r["variacion"]["facturado"] == 50.0


def test_sin_base_anterior_no_inventa_variacion(db):
    _venta(db, "V1")
    assert _res(db)["variacion"]["facturado"] is None


def test_el_dia_es_argentino(db):
    _venta(db, "V1", total=700, fecha=datetime(2026, 12, 22, 2, 0, tzinfo=UTC))
    r = _res(db)
    assert r["kpis"]["facturado"] == 0
    puntos = {p["fecha"]: p["facturado"] for p in r["serie"]["puntos"]}
    assert puntos["2026-12-21"] == 700
    assert len(puntos) == 7


def test_ventana_del_mes_no_pisa_el_mes_actual():
    fin_marzo = datetime(2026, 3, 31, 15, 0, tzinfo=UTC)
    desde, _, desde_ant, hasta_ant = servicio.ventana("mes", fin_marzo)
    assert desde_ant == datetime(2026, 2, 1, 3, 0, tzinfo=UTC)
    assert hasta_ant == desde


def test_pipeline_valoriza_solo_lo_pendiente(db):
    _pedido(db, "P1", estado="REPROGRAMADO", cantidad=4, entregada=1, total=1000)
    fila = next(p for p in _res(db)["pipeline"] if p["estado"] == "REPROGRAMADO")
    assert fila["cantidad"] == 1 and fila["monto"] == 750


def test_borradores_y_anulados_no_son_pedidos_tomados(db):
    _pedido(db, "P1")
    _pedido(db, "P2", estado="BORRADOR")
    _pedido(db, "P3", estado="ANULADO")
    r = _res(db)
    assert r["kpis"]["pedidos"] == 1
    assert next(a for a in r["alertas"] if a["clave"] == "nuevos")["cantidad"] == 1


def test_faltante_para_pedidos_confirmados(db):
    _pedido(db, "P1", cantidad=2)
    r = _res(db)
    assert r["reposicion"]["productos"][0]["faltante"] == 4
    alerta = next(a for a in r["alertas"] if a["clave"] == "faltante")
    assert alerta["texto"].startswith("producto no alcanza")
    assert alerta["ruta"] == "/compras"


def test_preventista_ve_solo_lo_suyo_y_sin_margen(db):
    v = _venta(db, "V1", usuario_id=4, total=500)
    _pedido(db, "P1", preventista_id=2, estado="ENTREGADO", venta_id=v.id)
    _venta(db, "V2", usuario_id=4, total=300, notas="Pedido P1")
    _venta(db, "V3", usuario_id=1, total=9000)
    _pedido(db, "P2", preventista_id=3)
    r = _res(db, uid=2)
    assert r["alcance"] == "propio"
    assert r["kpis"]["facturado"] == 800
    assert r["kpis"]["pedidos"] == 1
    assert "margen" not in r["kpis"] and "margen" not in r["variacion"]
    assert r["cuentas"] is None and r["preventistas"] is None and r["reposicion"] is None


def test_repartidor_ve_solo_sus_rutas(db):
    db.add_all([Reparto(id=1, repartidor_id=4, estado="EN_RUTA", fecha=AHORA),
                Reparto(id=2, repartidor_id=3, estado="EN_RUTA", fecha=AHORA)])
    db.commit()
    r = _res(db, uid=4)
    assert [x["id"] for x in r["rutas"]] == [1]
    assert r["pipeline"] is None and r["cuentas"] is None


def test_cajero_ve_cuentas_pero_no_margen(db):
    r = _res(db, uid=5)
    assert r["cuentas"]["total"] == 1500
    assert "margen" not in r["kpis"]


def test_rutas_avance_y_caja_sin_rendir(db):
    p1, p2 = _pedido(db, "P1"), _pedido(db, "P2")
    db.add(Reparto(id=1, repartidor_id=4, zona_id=1, estado="EN_RUTA", fecha=AHORA))
    db.flush()
    db.add_all([
        RepartoPedido(reparto_id=1, pedido_id=p1.id, orden=1, estado_entrega="RECHAZADO"),
        RepartoPedido(reparto_id=1, pedido_id=p2.id, orden=2, estado_entrega="PENDIENTE"),
        CajaReparto(reparto_id=1, repartidor_id=4, estado="ABIERTA",
                    totales_por_medio={"efectivo": 300, "transferencia": 200},
                    created_at=AHORA - timedelta(days=2)),
    ])
    db.commit()
    r = _res(db)
    ruta = r["rutas"][0]
    assert (ruta["paradas"], ruta["visitadas"], ruta["rechazadas"]) == (2, 1, 1)
    assert ruta["cobrado"] == 500 and ruta["dias_sin_rendir"] == 2
    assert any(a["clave"] == "rendir" for a in r["alertas"])


def test_visitas_efectividad_motivos_y_agenda(db):
    db.add_all([
        VisitaCliente(cliente_id=1, usuario_id=2, fecha=AHORA, resultado="COMPRO"),
        VisitaCliente(cliente_id=2, usuario_id=2, fecha=AHORA - timedelta(days=2),
                      resultado="NO_COMPRO", motivo_no_compra="precio_alto: muy caro"),
        VisitaCliente(cliente_id=2, usuario_id=2, fecha=AHORA - timedelta(days=2), resultado="CERRADO"),
    ])
    db.commit()
    r = _res(db, periodo="7dias")
    assert r["kpis"]["visitas"] == 3 and r["kpis"]["efectividad"] == 33.3
    assert {m["clave"] for m in r["motivos"]} == {"precio_alto", "cerrado"}
    assert r["agenda"] == {"planificados": 2, "visitados": 1, "fuera_de_agenda": 0}
    assert r["preventistas"][0]["efectividad"] == 33


def test_zonas_con_cobertura(db):
    _venta(db, "V1", total=1000)
    zona = _res(db)["zonas"][0]
    assert zona == {"id": 1, "nombre": "Centro", "monto": 1000, "compradores": 1, "clientes": 2}


def test_clientes_dormidos(db):
    _venta(db, "V1", fecha=AHORA - timedelta(days=45))
    _venta(db, "V2", cliente_id=2, fecha=AHORA - timedelta(days=45))
    _venta(db, "V3", cliente_id=2, fecha=AHORA - timedelta(days=3))
    d = _res(db)["dormidos"]
    assert d["total"] == 1 and d["top"][0]["dias"] == 45


def test_credito_excedido(db):
    alerta = next(a for a in _res(db)["alertas"] if a["clave"] == "credito")
    assert alerta["cantidad"] == 1 and alerta["ruta"] == "/clientes"


@pytest.mark.parametrize("uid", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("periodo", servicio.PERIODOS)
def test_base_vacia_no_rompe_para_ningun_rol(db, uid, periodo):
    assert _res(db, uid, periodo)["kpis"]["facturado"] == 0


def test_endpoint_rechaza_periodo_invalido(db):
    with pytest.raises(HTTPException) as e:
        router.resumen_mayorista(periodo="siglo", db=db, user=_user(db))
    assert e.value.status_code == 400
