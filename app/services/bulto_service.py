"""Cálculo del descuento por bultos combinables.

Regla: los productos de un mismo grupo suman unidades base. Cada vez que se
completa el tamaño del grupo se aplica, a esas unidades, el precio de bulto
por unidad de cada producto. El resto queda a precio unidad.

La asignación de las unidades del bulto entre las líneas es proporcional a la
cantidad de cada una; así el descuento no depende del orden en que se agregaron
los productos.
"""

import math
from typing import Dict, List, Optional


def redondear(valor) -> float:
    """Igual que Math.round del navegador, para que los dos totales coincidan."""
    return math.floor(float(valor or 0) * 100 + 0.5 + 1e-7) / 100


_round2 = redondear


def calcular(items: List[dict]) -> dict:
    """Calcula el descuento de bulto mixto para una lista de líneas.

    Cada item debe traer:
      - grupo_bulto_id: int | None
      - grupo_bulto_nombre: str | None
      - grupo_unidades: int | None
      - producto_id
      - cantidad_base: unidades base que se llevan
      - precio_unidad: precio por unidad
      - precio_bulto_unidad: precio por unidad cuando se completa el bulto

    Devuelve ``{descuento, detalle, lineas}``.
    """
    grupos: Dict[int, dict] = {}
    for item in items:
        grupo_id = item.get("grupo_bulto_id")
        unidades_grupo = item.get("grupo_unidades")
        cantidad = float(item.get("cantidad_base") or 0)
        if not grupo_id or not unidades_grupo or cantidad <= 0:
            continue
        g = grupos.setdefault(int(grupo_id), {
            "grupo_id": int(grupo_id),
            "grupo_nombre": item.get("grupo_bulto_nombre") or "Bulto",
            "unidades_grupo": int(unidades_grupo),
            "items": [],
            "total_unidades": 0.0,
        })
        g["items"].append(item)
        g["total_unidades"] += cantidad

    detalle = []
    lineas: Dict[int, dict] = {}
    descuento_total = 0.0

    for g in grupos.values():
        n = g["unidades_grupo"]
        total = g["total_unidades"]
        if n <= 0 or total <= 0:
            continue

        bultos = int(total // n)
        unidades_bulto = bultos * n
        faltan = (n - (total % n)) % n
        monto_grupo = 0.0

        for item in g["items"]:
            qty = float(item.get("cantidad_base") or 0)
            precio_unidad = float(item.get("precio_unidad") or 0)
            precio_bulto = item.get("precio_bulto_unidad")
            precio_bulto = float(precio_bulto) if precio_bulto is not None else None

            if unidades_bulto > 0 and total > 0:
                asignado = unidades_bulto * qty / total
            else:
                asignado = 0.0
            asignado = min(qty, max(0.0, asignado))

            ahorro_unitario = 0.0
            if precio_bulto is not None and precio_bulto < precio_unidad:
                ahorro_unitario = precio_unidad - precio_bulto
            ahorro = asignado * ahorro_unitario
            monto_grupo += ahorro

            clave_linea = item.get("linea_id")
            if clave_linea is None:
                clave_linea = item.get("producto_id")
            lineas[clave_linea] = {
                "cantidad_bulto": round(asignado, 6),
                "cantidad_unidad": round(qty - asignado, 6),
                "descuento": _round2(ahorro),
            }

        detalle.append({
            "grupo_id": g["grupo_id"],
            "grupo_nombre": g["grupo_nombre"],
            "unidades": round(total, 6),
            "unidades_por_bulto": n,
            "bultos": bultos,
            "unidades_bulto": round(unidades_bulto, 6),
            "faltan": round(faltan, 6),
            "monto": _round2(monto_grupo),
        })
        descuento_total += monto_grupo

    return {
        "descuento": _round2(descuento_total),
        "detalle": detalle,
        "lineas": lineas,
    }


def descuento_desde_lineas(items: List[dict]) -> float:
    return calcular(items)["descuento"]
