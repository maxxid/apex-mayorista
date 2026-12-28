"""Precios y promociones: el mismo carrito cuesta lo mismo en todos lados."""

import json
import random
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.grupo_bulto import GrupoBulto
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta
from app.routers import grupos_bulto as router_grupos
from app.routers import listas_precios as router_listas
from app.services import (
    autoventa_service, bulto_service, entrega_service, oferta_service,
    pedido_service, precio_service, producto_service, promo_service,
)

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    # Igual que la app: sin autoflush.
    s = sessionmaker(bind=engine, autoflush=False)()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        ListaPrecio(id=1, nombre="General", es_default=True),
        ListaPrecio(id=2, nombre="Especial"),
        Cliente(id=1, nombre="Kiosco"),
        Cliente(id=2, nombre="Almacen", lista_precio_id=2),
    ])
    s.commit()
    yield s
    s.close()


def _prod(db, codigo, **extra):
    datos = dict(
        codigo_barras=codigo, nombre=codigo, precio_venta=100, precio_unidad=100,
        precio_bulto=1100, unidades_por_bulto=12, cantidad_inicial=1000,
    )
    return producto_service.crear_producto(db, {**datos, **extra})


def _oferta(db, producto, tipo, valor=0, cada=1, **extra):
    return oferta_service.crear_oferta(db, dict(
        producto_id=producto.id, tipo=tipo, valor=valor, requiere_cantidad=cada, **extra
    ))


def _pedido(db, items, cliente_id=1):
    p = pedido_service.crear_borrador(db, db.get(Cliente, cliente_id), db.get(Usuario, 1))
    for producto, cantidad, unidad in items:
        pedido_service.agregar_item(db, p, producto, cantidad, unidad)
    db.refresh(p)
    return p


def _autoventa(db, items, cliente_id=1, **extra):
    ruta = autoventa_service.obtener_ruta_activa(db, 1) or autoventa_service.iniciar_ruta(db, 1)
    return autoventa_service.crear_autoventa(
        db, cliente_id=cliente_id, preventista_id=1, reparto_id=ruta["reparto_id"],
        condicion_pago="CUENTA_CORRIENTE",
        items=[
            {"producto_id": p.id, "cantidad": c, "unidad_pedido": u} for p, c, u in items
        ],
        **extra,
    )


def _entregar(db, pedido):
    pedido_service.confirmar(db, pedido)
    reparto = Reparto(
        fecha=datetime.now(timezone.utc), sucursal_id=1, repartidor_id=1, estado="EN_RUTA"
    )
    db.add(reparto)
    db.flush()
    parada = RepartoPedido(reparto_id=reparto.id, pedido_id=pedido.id, orden=1)
    db.add(parada)
    pedido.estado = "EN_RUTA"
    db.commit()
    venta, _ = entrega_service.entregar(db, parada, "ENTREGADO", usuario_id=1)
    return venta


CASOS = [
    ("porcentaje", 10, 2, 2, "unidad", 180),
    ("porcentaje", 10, 2, 1, "unidad", 100),
    ("porcentaje", 10, 2, 1, "bulto", 990),
    ("monto_fijo", 20, 1, 5, "unidad", 400),
    ("monto_fijo", 50, 3, 7, "unidad", 600),
    ("2x1", 0, 2, 5, "unidad", 300),
    ("2x1", 0, 3, 6, "unidad", 400),
    ("bonificacion", 1, 10, 25, "unidad", 2500),
]


@pytest.mark.parametrize("tipo,valor,cada,cantidad,unidad,total", CASOS)
def test_oferta_igual_en_pedido_entrega_y_autoventa(db, tipo, valor, cada, cantidad, unidad, total):
    p = _prod(db, "A")
    _oferta(db, p, tipo, valor, cada)
    pedido = _pedido(db, [(p, cantidad, unidad)])
    assert pedido.total == total
    assert float(_autoventa(db, [(p, cantidad, unidad)])["venta"]["total"]) == total
    assert float(_entregar(db, pedido).total) == total


def test_bonificacion_descuenta_stock_y_sale_en_el_ticket(db):
    p = _prod(db, "A", cantidad_inicial=100)
    _oferta(db, p, "bonificacion", 1, 10)
    resultado = _autoventa(db, [(p, 2, "bulto")])
    db.refresh(p)
    assert p.stock_actual == 100 - 24 - 2
    gratis = [i for i in resultado["ticket"]["items"] if i["bonificacion"]]
    assert [(i["cantidad"], i["subtotal"]) for i in gratis] == [(2, 0)]


def test_bonificacion_vendida_sin_senal_respeta_lo_entregado(db):
    p = _prod(db, "A", cantidad_inicial=100)
    r = _autoventa(
        db, [(p, 10, "unidad")], offline_sync=True, forzar_stock=True,
        descuento_bulto=0, descuento_pedido=0,
        bonificaciones=[{"producto_id": p.id, "unidad": "unidad", "cantidad": 1,
                         "cantidad_entregada": 1, "info": "10+1 gratis · oferta #9"}],
    )
    db.refresh(p)
    assert p.stock_actual == 89
    assert r["pedido"]["estado"] == "ENTREGADO"


def test_grupo_mezclado_descuenta_en_nuevo_pedido(db):
    g = GrupoBulto(nombre="Alfajores", unidades_por_bulto=12)
    db.add(g)
    db.commit()
    a, b = _prod(db, "A", grupo_bulto_id=g.id), _prod(db, "B", grupo_bulto_id=g.id)
    items = [(a, 7, "unidad"), (b, 5, "unidad")]
    pedido = _pedido(db, items)
    assert pedido.total == 1100
    assert pedido.descuento_detalle[0]["bultos"] == 1
    assert float(_autoventa(db, items)["venta"]["total"]) == 1100
    assert _pedido(db, [(a, 7, "unidad"), (b, 4, "unidad")]).total == 1100

    # Un bulto entero se guarda en unidades y cuesta lo mismo.
    entero = _pedido(db, [(a, 1, "bulto")])
    assert (entero.items[0].cantidad, entero.items[0].unidad_pedido) == (12, "unidad")
    assert entero.total == 1100
    pedido_service.eliminar_item(db, pedido, pedido.items[0])
    db.refresh(pedido)
    assert pedido.total == 500


def test_agregar_dos_veces_suma_en_el_mismo_renglon(db):
    p = _prod(db, "A")
    pedido = _pedido(db, [(p, 1, "unidad"), (p, 2, "unidad"), (p, 1, "bulto")])
    assert [(i.cantidad, i.unidad_pedido) for i in pedido.items] == [(3, "unidad"), (1, "bulto")]
    assert pedido.total == 1400


def test_oferta_con_fecha_de_fin_se_puede_entregar(db):
    p = _prod(db, "A")
    _oferta(db, p, "porcentaje", 10, fecha_fin=datetime.now(timezone.utc) + timedelta(days=1))
    db.expire_all()
    assert float(_entregar(db, _pedido(db, [(p, 2, "unidad")])).total) == 180


def test_oferta_vencida_no_se_aplica(db):
    p = _prod(db, "A")
    ayer = datetime.now(timezone.utc) - timedelta(days=1)
    _oferta(db, p, "porcentaje", 10, fecha_inicio=ayer - timedelta(days=5), fecha_fin=ayer)
    assert _pedido(db, [(p, 2, "unidad")]).total == 200


def test_varias_ofertas_gana_la_mejor_para_el_cliente(db):
    p = _prod(db, "A")
    _oferta(db, p, "porcentaje", 5, 2)
    _oferta(db, p, "porcentaje", 20, 10)
    assert _pedido(db, [(p, 3, "unidad")]).total == 285
    assert _pedido(db, [(p, 10, "unidad")]).total == 800


def test_cupo_de_la_oferta(db):
    p = _prod(db, "A")
    o = _oferta(db, p, "porcentaje", 50, 1, max_unidades=12)
    # 10 vendidas; quedan 2 con descuento.
    _autoventa(db, [(p, 10, "unidad")])
    pedido = _pedido(db, [(p, 5, "unidad")])
    assert pedido.total == 400
    # Prometidas en un pedido confirmado: ya no queda cupo para otro.
    pedido_service.confirmar(db, pedido)
    assert _pedido(db, [(p, 5, "unidad")]).total == 500
    _entregar(db, pedido)
    db.refresh(o)
    assert (o.unidades_vendidas, o.activo) == (12, False)


def test_vender_sin_llegar_al_minimo_no_gasta_cupo(db):
    p = _prod(db, "A")
    o = _oferta(db, p, "porcentaje", 10, 6, max_unidades=20)
    _autoventa(db, [(p, 2, "unidad")])
    db.refresh(o)
    assert o.unidades_vendidas == 0


def test_se_puede_quitar_fecha_y_tope(db):
    p = _prod(db, "A")
    o = _oferta(db, p, "porcentaje", 10, max_unidades=5,
                fecha_fin=datetime.now(timezone.utc) + timedelta(days=1))
    oferta_service.actualizar_oferta(db, o, {"fecha_fin": None, "max_unidades": None})
    assert (o.fecha_fin, o.max_unidades) == (None, None)


@pytest.mark.parametrize("tipo,valor,cada", [
    ("porcentaje", 0, 1), ("porcentaje", 150, 1), ("monto_fijo", 0, 1),
    ("2x1", 0, 1), ("bonificacion", 0, 10), ("bonificacion", 1.5, 10),
])
def test_ofertas_mal_cargadas_se_rechazan(db, tipo, valor, cada):
    with pytest.raises(ValueError):
        _oferta(db, _prod(db, "A"), tipo, valor, cada)


def test_no_se_vende_sin_precio(db):
    p = _prod(db, "A", precio_venta=0, precio_unidad=0, precio_bulto=None)
    with pytest.raises(ValueError, match="no tiene precio"):
        _pedido(db, [(p, 1, "unidad")])
    with pytest.raises(ValueError, match="no tiene precio"):
        _autoventa(db, [(p, 1, "unidad")])


def test_lista_sin_el_producto_usa_la_general(db):
    p = _prod(db, "A")
    db.query(PrecioProducto).filter_by(producto_id=p.id).update({"precio_unidad": 130, "precio_bulto": 1400})
    db.commit()
    especial = db.get(Cliente, 2)
    assert precio_service.resolver_precio(db, p, "bulto", cliente=especial) == 1400
    fila = pedido_service.catalogo_por_ids(db, especial, [p.id])[0]
    assert (fila["precio_unidad"], fila["precio_bulto"]) == (130, 1400)

    db.add(PrecioProducto(producto_id=p.id, lista_precio_id=2, precio_unidad=90))
    db.commit()
    assert precio_service.resolver_precio(db, p, cliente=especial) == 90
    db.get(ListaPrecio, 2).activo = False
    db.commit()
    assert precio_service.resolver_precio(db, p, cliente=especial) == 130


def test_aumento_general_mueve_el_precio_venta(db):
    igual, distinto = _prod(db, "A"), _prod(db, "B", precio_venta=80)
    precio_service.aplicar_aumento(db, 1, 10)
    db.expire_all()
    assert (igual.precio_venta, distinto.precio_venta) == (110, 80)
    precio_service.aplicar_aumento(db, 2, 10)
    db.expire_all()
    assert igual.precio_venta == 110
    assert precio_service.resolver_precio(db, igual, cliente=db.get(Cliente, 2)) == 121


def test_aumento_redondeado_a_cien_no_deja_en_cero(db):
    _prod(db, "A", precio_venta=1234, precio_unidad=1234, precio_bulto=None)
    _prod(db, "B", precio_venta=30, precio_unidad=30, precio_bulto=None)
    filas = {f["nombre"]: f["precio_unidad_nuevo"]
             for f in precio_service.previsualizar_aumento(db, 1, 10, -2)}
    assert filas == {"A": 1400, "B": 33}


def test_lista_general_no_se_desactiva(db):
    with pytest.raises(HTTPException) as e:
        router_listas.actualizar(
            1, router_listas.ListaPrecioUpdate(activo=False), db=db, user=db.get(Usuario, 1)
        )
    assert e.value.status_code == 400


def test_grupo_avisa_productos_que_no_descuentan(db):
    g = GrupoBulto(nombre="G", unidades_por_bulto=12)
    db.add(g)
    db.commit()
    a, b = _prod(db, "A"), _prod(db, "B", precio_bulto=None)
    r = router_grupos.asignar_productos(
        g.id, router_grupos.AsignarProductosRequest(producto_ids=[a.id, b.id]),
        db=db, user=db.get(Usuario, 1),
    )
    assert r.data["sin_descuento"] == ["B"]


@pytest.mark.skipif(shutil.which("node") is None, reason="hace falta node")
def test_el_telefono_y_el_servidor_calculan_lo_mismo(tmp_path):
    azar = random.Random(7)
    carritos = []
    for _ in range(400):
        lineas = []
        for pid in range(1, azar.randint(2, 6)):
            factor = azar.choice([1, 6, 12])
            precio = round(azar.uniform(50, 3000), 2)
            bulto = round(precio * factor * azar.uniform(0.8, 1), 2)
            en_grupo = azar.random() < 0.5
            solo_bulto = not en_grupo and azar.random() < 0.2
            unidad = "bulto" if solo_bulto or (not en_grupo and azar.random() < 0.3) else "unidad"
            ofertas = []
            for i in range(azar.choice([0, 1, 1, 2])):
                tipo = azar.choice(["porcentaje", "monto_fijo", "2x1", "bonificacion"])
                cada = azar.randint(2, 8)
                valor = azar.randint(1, 3) if tipo == "bonificacion" else azar.randint(1, 60)
                ofertas.append({
                    "id": pid * 10 + i, "tipo": tipo, "valor": valor, "requiere_cantidad": cada,
                    "restantes": azar.choice([None, None, 5, 20]), "fecha_fin": None,
                    "texto": promo_service.texto(tipo, valor, cada),
                })
            lineas.append({
                "producto_id": pid, "nombre": f"P{pid}", "unidad": unidad,
                "cantidad": azar.randint(1, 30), "unidades_por_bulto": factor,
                "precio_unidad": precio,
                "precio_unitario": bulto if unidad == "bulto" else precio,
                "precio_bulto_unidad": round(bulto / factor, 6),
                "grupo_bulto_id": azar.choice([1, 2]) if en_grupo else None,
                "grupo_bulto_unidades": 12 if en_grupo else None,
                "grupo_bulto_nombre": "G", "venta_unidad": not solo_bulto, "ofertas": ofertas,
            })
        carritos.append(lineas)

    modulo = tmp_path / "promos.mjs"
    modulo.write_text(
        (RAIZ / "frontend/src/utils/promos.js").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "carritos.json").write_text(json.dumps(carritos), encoding="utf-8")
    (tmp_path / "correr.mjs").write_text(
        "import fs from 'fs'; import { calcularDescuentos } from './promos.mjs';"
        "const c = JSON.parse(fs.readFileSync('carritos.json', 'utf8'));"
        "console.log(JSON.stringify(c.map(l => { const r = calcularDescuentos(l);"
        "return [r.descuento, r.bonificaciones.map(b => [b.producto_id, b.unidad, b.cantidad, b.info])] })))",
        encoding="utf-8",
    )
    salida = subprocess.run(
        ["node", "correr.mjs"], cwd=tmp_path, capture_output=True, encoding="utf-8", check=True
    )
    telefono = json.loads(salida.stdout)

    for lineas, (descuento, gratis) in zip(carritos, telefono):
        bulto = bulto_service.calcular([{
            "linea_id": i, "producto_id": l["producto_id"], "grupo_bulto_id": l["grupo_bulto_id"],
            "grupo_unidades": l["grupo_bulto_unidades"], "cantidad_base": l["cantidad"],
            "precio_unidad": l["precio_unidad"], "precio_bulto_unidad": l["precio_bulto_unidad"],
        } for i, l in enumerate(lineas)])
        promo = promo_service.calcular([{
            "linea_id": i, "producto_id": l["producto_id"], "nombre": l["nombre"],
            "unidad": l["unidad"], "cantidad": l["cantidad"], "factor": l["unidades_por_bulto"],
            "solo_bulto": not l["venta_unidad"],
            "neto": round(l["cantidad"] * l["precio_unitario"], 2)
            - bulto["lineas"].get(i, {}).get("descuento", 0),
        } for i, l in enumerate(lineas)], {l["producto_id"]: l["ofertas"] for l in lineas})
        assert descuento == pytest.approx(bulto["descuento"] + promo["descuento"], abs=0.011)
        assert gratis == [
            [b["producto_id"], b["unidad"], b["cantidad"], b["info"]]
            for b in promo["bonificaciones"]
        ]
