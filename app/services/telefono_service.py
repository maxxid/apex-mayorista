"""Normalización de teléfonos argentinos a formato internacional.

Objetivo: `549` + código de área + número, sin `+`, espacios ni guiones.
Si el teléfono no se puede normalizar, se devuelve `None` y el caller conserva
lo que cargó el usuario (nunca se pierde el dato).
"""

import re
from typing import Optional

MOVIL_PREFIX = "15"
PAIS = "54"
MOVIL = "9"


def _solo_digitos(telefono) -> str:
    return re.sub(r"\D", "", str(telefono or ""))


def _quitar_prefijo_movil(numero: str) -> str:
    """Saca el `15` de celular, deduciendo el código de área (2-4 dígitos)."""
    if numero.startswith(MOVIL_PREFIX):
        # "15 2345-6789" sin área: se asume CABA (11).
        return "11" + numero[len(MOVIL_PREFIX):]
    for area_len in (2, 3, 4):
        if len(numero) > area_len + 2:
            area = numero[:area_len]
            if numero[area_len:area_len + 2] == MOVIL_PREFIX:
                local = numero[area_len + 2:]
                if len(local) >= 6:
                    return area + local
    return numero


def normalizar_telefono_ar(telefono) -> Optional[str]:
    """Devuelve `549XXXXXXXXXX` o `None` si no parece un número válido."""
    numero = _solo_digitos(telefono)
    if not numero:
        return None

    if numero.startswith(PAIS):
        numero = numero[len(PAIS):]
    if numero.startswith(MOVIL):
        numero = numero[len(MOVIL):]
    while numero.startswith("0"):
        numero = numero[1:]

    if not numero:
        return None

    numero = _quitar_prefijo_movil(numero)

    # Núcleo área + local: 8 a 11 dígitos cubre los formatos argentinos típicos.
    if len(numero) < 8 or len(numero) > 11:
        return None

    return f"{PAIS}{MOVIL}{numero}"
