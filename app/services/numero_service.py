"""
Helper de numeración secuencial reutilizable.

Generaliza el patrón de `venta_service.generar_numero`: toma la última fila y
calcula el siguiente número. Pensado para llamarse dentro de la misma
transacción que crea el registro, de modo que el número no se repita.
"""

from sqlalchemy import func


def siguiente_numero(db, modelo, prefijo="P"):
    """Devuelve el próximo número con formato `<prefijo>-<n>` (para Pedido)."""
    ultima = db.query(modelo).order_by(modelo.id.desc()).first()
    if ultima is not None:
        try:
            num = int(str(ultima.numero).split("-")[-1]) + 1
        except (ValueError, IndexError):
            num = ultima.id + 1
    else:
        num = 1
    return f"{prefijo}-{num}"


def siguiente_numero_por_tipo(db, modelo, tipo):
    """Devuelve el próximo entero para un contador por tipo (para Comprobante)."""
    maximo = db.query(func.max(modelo.numero)).filter(modelo.tipo == tipo).scalar()
    return int(maximo or 0) + 1
