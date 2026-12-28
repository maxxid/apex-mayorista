"""Cálculo de promociones: una sola regla para Nuevo Pedido y Autoventa.

`frontend/src/utils/promos.js` hace la misma cuenta para mostrar el carrito y
vender sin señal. Si se cambia una regla acá, hay que cambiarla allá
(`tests/test_flujo_precios.py` compara las dos).

Las cantidades se miden en unidades sueltas: un bulto de 12 cuenta como 12. Si
el producto se vende solo por bulto, se miden en bultos.

- `porcentaje`: `valor` % menos desde `requiere_cantidad`.
- `monto_fijo`: `valor` $ menos por cada `requiere_cantidad`.
- `2x1`: una gratis (descontada) por cada `requiere_cantidad`.
- `bonificacion`: se agregan `valor` sin cargo por cada `requiere_cantidad`.

Si un producto tiene varias ofertas vigentes se aplica una sola: la que más le
conviene al cliente. Con `restantes` la oferta alcanza hasta agotar su cupo.
"""

import math
from datetime import timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.oferta import Oferta
from app.services import oferta_service
from app.services.bulto_service import redondear


def _numero(valor) -> str:
    return f"{float(valor or 0):.2f}".rstrip("0").rstrip(".")


def texto(tipo: str, valor, requiere) -> str:
    n = int(requiere or 1)
    if tipo == "porcentaje":
        base = f"{_numero(valor)}% off"
        return base if n <= 1 else f"{base} llevando {n}"
    if tipo == "monto_fijo":
        base = f"${_numero(valor)} off"
        return f"{base} por unidad" if n <= 1 else f"{base} cada {n}"
    if tipo == "2x1":
        return f"{n}x{n - 1}"
    return f"{n}+{int(float(valor or 0))} gratis"


def ofertas_por_producto(db: Session, producto_ids) -> Dict[int, List[dict]]:
    """Ofertas vigentes y con cupo, listas para `calcular` y para el catálogo."""
    ids = list({pid for pid in (producto_ids or []) if pid is not None})
    if not ids:
        return {}
    salida: Dict[int, List[dict]] = {}
    for oferta in oferta_service.vigentes(db).filter(Oferta.producto_id.in_(ids)).order_by(Oferta.id):
        restantes = oferta_service.unidades_restantes(db, oferta)
        if restantes is not None and restantes <= 0:
            continue
        fin = oferta.fecha_fin
        if fin is not None and fin.tzinfo is None:
            fin = fin.replace(tzinfo=timezone.utc)
        salida.setdefault(oferta.producto_id, []).append({
            "id": oferta.id,
            "tipo": oferta.tipo,
            "valor": float(oferta.valor or 0),
            "requiere_cantidad": int(oferta.requiere_cantidad or 1),
            "restantes": restantes,
            "fecha_fin": fin.isoformat() if fin else None,
            "texto": texto(oferta.tipo, oferta.valor, oferta.requiere_cantidad),
        })
    return salida


def _evaluar(oferta: dict, medida: float, neto: float):
    """(descuento, unidades gratis, beneficio en $) de una oferta."""
    minimo = max(1, int(oferta["requiere_cantidad"] or 1))
    if medida < minimo or neto <= 0:
        return 0.0, 0, 0.0
    alcanza = medida
    if oferta.get("restantes") is not None:
        alcanza = min(medida, float(oferta["restantes"]))
    veces = math.floor(alcanza / minimo + 1e-9)
    valor = float(oferta["valor"] or 0)
    tipo = oferta["tipo"]
    descuento, gratis = 0.0, 0
    if tipo == "porcentaje":
        descuento = neto * alcanza / medida * valor / 100
    elif tipo == "monto_fijo":
        descuento = valor * veces
    elif tipo == "2x1":
        descuento = neto * veces / medida
    elif tipo == "bonificacion":
        gratis = int(valor) * veces
    descuento = redondear(min(neto, max(0.0, descuento)))
    return descuento, gratis, descuento + gratis * neto / medida


def calcular(lineas: List[dict], ofertas: Dict[int, List[dict]]) -> dict:
    """Aplica las ofertas a las líneas de un carrito.

    Cada línea trae `linea_id`, `producto_id`, `nombre`, `unidad`, `cantidad`,
    `factor` (unidades por bulto), `solo_bulto` y `neto` (importe ya con el
    descuento de bulto combinado).

    Devuelve `{descuento, lineas: {linea_id: {descuento, info}},
    bonificaciones: [...], detalle: [...]}`.
    """
    por_producto: Dict[int, List[dict]] = {}
    for linea in lineas:
        if float(linea.get("cantidad") or 0) > 0:
            por_producto.setdefault(linea["producto_id"], []).append(linea)

    salida = {"descuento": 0.0, "lineas": {}, "bonificaciones": [], "detalle": []}
    for producto_id, grupo in por_producto.items():
        medida = 0.0
        for linea in grupo:
            en_bulto = linea["unidad"] == "bulto" and not linea.get("solo_bulto")
            medida += float(linea["cantidad"]) * (float(linea.get("factor") or 1) if en_bulto else 1)
        neto = sum(float(linea["neto"] or 0) for linea in grupo)

        mejor, mejor_valor = None, 0.0
        for oferta in ofertas.get(producto_id) or []:
            descuento, gratis, beneficio = _evaluar(oferta, medida, neto)
            if beneficio > mejor_valor + 1e-9:
                mejor, mejor_valor = (oferta, descuento, gratis), beneficio
        if mejor is None:
            continue
        oferta, descuento, gratis = mejor
        info = f"{oferta['texto']} · oferta #{oferta['id']}"

        restante = descuento
        for i, linea in enumerate(grupo):
            if i == len(grupo) - 1:
                parte = redondear(restante)
            else:
                parte = redondear(descuento * float(linea["neto"] or 0) / neto)
                restante -= parte
            salida["lineas"][linea["linea_id"]] = {"descuento": parte, "info": info}
        salida["descuento"] = redondear(salida["descuento"] + descuento)
        if gratis > 0:
            salida["bonificaciones"].append({
                "producto_id": producto_id,
                "unidad": "bulto" if grupo[0].get("solo_bulto") else "unidad",
                "cantidad": gratis,
                "info": info,
            })
        salida["detalle"].append({
            "tipo": "oferta",
            "oferta_id": oferta["id"],
            "producto_id": producto_id,
            "nombre": grupo[0].get("nombre") or "Producto",
            "texto": oferta["texto"],
            "gratis": gratis,
            "monto": descuento,
        })
    return salida
