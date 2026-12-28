"""Armado de mensajes de WhatsApp para el preventista (funciones puras)."""

import re
from urllib.parse import quote

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _money(valor) -> str:
    return "${:,.0f}".format(float(valor or 0)).replace(",", ".")


def _telefono_digits(telefono):
    return re.sub(r"\D", "", str(telefono or ""))


def construir_url_wa(telefono, mensaje) -> str:
    """URL de wa.me lista para abrir. None si no hay teléfono normalizado."""
    if mensaje is None:
        return None
    digitos = _telefono_digits(telefono)
    if len(digitos) < 12 or not digitos.startswith("549"):
        return None
    return f"https://wa.me/{digitos}?text={quote(mensaje)}"


def armar_mensaje_habituales(cliente, items_habitual, preventista_nombre) -> str:
    nombre_cliente = getattr(cliente, "nombre", "cliente")
    lineas = [
        f"Hola {nombre_cliente}! Soy {preventista_nombre}, "
        "te paso los precios actualizados de los productos que solés pedir:",
        "",
    ]
    for item in items_habitual:
        nombre = item.get("producto_nombre") or "Producto"
        unidad = _money(item.get("precio_unidad"))
        texto = f"• {nombre} — {unidad}/u"
        precio_bulto = item.get("precio_bulto")
        factor = item.get("unidades_por_bulto") or 1
        if precio_bulto and float(factor) > 1:
            texto += f" · bulto x{int(factor)} {_money(precio_bulto)}"
        lineas.append(texto)
    lineas.extend(["", "Cualquier cosa me avisás y te lo cargo. ¡Gracias!"])
    return "\n".join(lineas)


def armar_mensaje_promo(cliente, oferta, producto, preventista_nombre) -> str:
    nombre_cliente = getattr(cliente, "nombre", "cliente")
    nombre_producto = getattr(producto, "nombre", "Producto")
    descripcion = getattr(oferta, "descripcion", None)
    if not descripcion:
        from app.services.promo_service import texto

        if oferta.tipo == "2x1":
            descripcion = f"{texto(oferta.tipo, oferta.valor, oferta.requiere_cantidad)} en {nombre_producto}"
        elif oferta.tipo == "porcentaje":
            descripcion = f"{texto(oferta.tipo, oferta.valor, oferta.requiere_cantidad)} en {nombre_producto}"
        elif oferta.tipo == "monto_fijo":
            descripcion = f"{_money(oferta.valor)} off en {nombre_producto}"
        elif oferta.tipo == "bonificacion":
            descripcion = (
                f"Comprá {oferta.requiere_cantidad} y te bonifico {int(oferta.valor)} "
                f"de {nombre_producto}"
            )
        else:
            descripcion = f"Promo en {nombre_producto}"
    return (
        f"Hola {nombre_cliente}! Soy {preventista_nombre}, "
        f"tengo una promo para vos: {descripcion}. ¿Te la cargo?"
    )


def armar_mensaje_saludo(cliente, preventista_nombre, dia_visita_str=None) -> str:
    nombre_cliente = getattr(cliente, "nombre", "cliente")
    dia = dia_visita_str or ""
    if dia:
        return (
            f"Hola {nombre_cliente}! Soy {preventista_nombre}. "
            f"Paso por tu zona el {dia}, ¿necesitás que te lleve algo?"
        )
    return (
        f"Hola {nombre_cliente}! Soy {preventista_nombre}. "
        "¿Necesitás que te lleve algo hoy?"
    )


def nombre_dia(dia) -> str:
    try:
        return DIAS[int(dia)]
    except (TypeError, ValueError, IndexError):
        return ""
