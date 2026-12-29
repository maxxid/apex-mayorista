"""Servicio de configuración del sistema.

Lee y escribe settings en la tabla `configuraciones`.
Las variables de entorno tienen prioridad sobre la DB.
"""

import os
from typing import Optional
from sqlalchemy.orm import Session
from app.models.configuracion import Configuracion


def get_config(db: Session, clave: str) -> Optional[str]:
    """Lee un valor de configuración de la DB."""
    cfg = db.query(Configuracion).filter(Configuracion.clave == clave).first()
    if not cfg:
        return None
    return cfg.valor_texto or cfg.valor


def get_config_int(db: Session, clave: str, default: int = 0) -> int:
    v = get_config(db, clave)
    if v is None:
        return default
    try:
        return int(v)
    except (ValueError, TypeError):
        return default


def set_config(db: Session, clave: str, valor: str, descripcion: str = ""):
    """Escribe o actualiza un valor de configuración."""
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"set_config: clave={clave}, valor_len={len(valor)}, descripcion={descripcion[:50] if descripcion else ''}")
    cfg = db.query(Configuracion).filter(Configuracion.clave == clave).first()
    if cfg:
        if len(valor) > 450:
            cfg.valor_texto = valor
            cfg.valor = "[texto largo]"
        else:
            cfg.valor = valor
            cfg.valor_texto = None
        if descripcion:
            cfg.descripcion = descripcion
    else:
        if len(valor) > 450:
            cfg = Configuracion(clave=clave, valor="[texto largo]", valor_texto=valor, descripcion=descripcion)
        else:
            cfg = Configuracion(clave=clave, valor=valor, descripcion=descripcion)
        db.add(cfg)
    db.flush()
    db.commit()
    logger.info(f"set_config: committed OK, id={cfg.id if cfg else 'N/A'}")


def delete_config(db: Session, clave: str) -> bool:
    """Borra una configuración si existe. Devuelve True si la encontró."""
    cfg = db.query(Configuracion).filter(Configuracion.clave == clave).first()
    if not cfg:
        return False
    db.delete(cfg)
    db.commit()
    return True


def get_factura_auto_por_medio(db: Session, medio_pago: str) -> bool:
    """Retorna True si la factura debe emitirse automáticamente para este medio de pago."""
    key = f"factura_auto_{medio_pago}"
    valor = get_config(db, key)
    if valor is None:
        return medio_pago in ("mercadopago_qr", "mercadopago_pos")
    return valor == "true"


def get_caja_cierre_automatico(db: Session) -> bool:
    """Retorna True si el cierre automático por cambio de día está habilitado.
    
    Default: True (habilitado). Se puede desactivar desde Ajustes.
    """
    valor = get_config(db, "caja_cierre_automatico")
    if valor is None:
        return True
    return valor == "true"


def get_caja_cierre_automatico_hora(db: Session) -> int:
    """Retorna la hora (0-23) en zona Argentina a la que se considera el cambio de día para el cierre automático.
    
    Default: 6 (06:00 AM). Significa que el día comercial va de 06:00 a 06:00 del día siguiente.
    """
    return get_config_int(db, "caja_cierre_automatico_hora", 6)


def get_afip_config(db: Session) -> dict:
    """Lee toda la configuración de AFIP desde la DB + entorno."""
    return {
        "mode": os.getenv("AFIP_MODE") or get_config(db, "afip_mode") or "testing",
        "cuit": os.getenv("AFIP_CUIT") or get_config(db, "afip_cuit") or "",
        "pto_vta": int(os.getenv("AFIP_PTO_VTA") or get_config(db, "afip_pto_vta") or "1"),
        "cert": get_config(db, "afip_cert") or os.getenv("AFIP_CERT", ""),
        # La clave privada NO se guarda en la DB: solo archivo en el servidor
        # (secrets manager / archivo 600) apuntado por AFIP_KEY.
        "key": os.getenv("AFIP_KEY", ""),
    }
