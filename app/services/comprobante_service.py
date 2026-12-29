"""Comprobantes imprimibles: numeración por tipo y generación de PDFs.

La numeración es `UNIQUE(tipo, numero)` y se calcula en la misma transacción que
crea el `Comprobante`. El binario no va a la base: se guarda en `data/documentos`
y `archivo_path` apunta al archivo.
"""

import logging
import os

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.comprobante import Comprobante
from app.models.pedido import Pedido
from app.models.reparto import Reparto
from app.services import consolidado_service, documentos_pdf, numero_service

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DOCS_DIR = os.path.join(PROJECT_ROOT, "data", "documentos")


def _guardar_archivo(pdf: bytes, tipo: str, numero: int) -> str:
    os.makedirs(DOCS_DIR, exist_ok=True)
    path = os.path.join(DOCS_DIR, f"{tipo}_{numero:06d}.pdf")
    with open(path, "wb") as archivo:
        archivo.write(pdf)
    return path


def _crear(db: Session, tipo: str, contenido_fn, *, pedido_id=None, reparto_id=None, sucursal_id=1):
    for _ in range(5):
        numero = numero_service.siguiente_numero_por_tipo(db, Comprobante, tipo)
        comprobante = Comprobante(
            tipo=tipo,
            numero=numero,
            sucursal_id=sucursal_id,
            pedido_id=pedido_id,
            reparto_id=reparto_id,
        )
        db.add(comprobante)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        pdf = contenido_fn(numero)
        comprobante.archivo_path = _guardar_archivo(pdf, tipo, numero)
        db.commit()
        db.refresh(comprobante)
        return comprobante, pdf
    raise ValueError(f"No se pudo numerar el comprobante {tipo}")


def boleta_existente(db: Session, pedido_id: int):
    return (
        db.query(Comprobante)
        .filter(Comprobante.tipo == "BOLETA_VENTA", Comprobante.pedido_id == pedido_id)
        .first()
    )


def remito_existente(db: Session, pedido_id: int):
    return (
        db.query(Comprobante)
        .filter(Comprobante.tipo == "REMITO", Comprobante.pedido_id == pedido_id)
        .first()
    )


def consolidado_existente(db: Session, reparto_id: int):
    return (
        db.query(Comprobante)
        .filter(Comprobante.tipo == "CONSOLIDADO_CARGA", Comprobante.reparto_id == reparto_id)
        .first()
    )


def generar_boleta(db: Session, pedido: Pedido, descuento=None):
    existente = boleta_existente(db, pedido.id)
    if existente:
        return existente, None
    return _crear(
        db, "BOLETA_VENTA",
        lambda numero: documentos_pdf.boleta_venta_pdf(
            pedido, numero, descuento=descuento
        ),
        pedido_id=pedido.id, sucursal_id=pedido.sucursal_id,
    )


def generar_remito(db: Session, pedido: Pedido):
    existente = remito_existente(db, pedido.id)
    if existente:
        return existente, None
    return _crear(
        db, "REMITO",
        lambda numero: documentos_pdf.remito_pdf(pedido, numero),
        pedido_id=pedido.id, sucursal_id=pedido.sucursal_id,
    )


def generar_consolidado(db: Session, reparto: Reparto):
    existente = consolidado_existente(db, reparto.id)
    filas = consolidado_service.calcular(db, reparto.id, "producto")
    if existente:
        # Mismo número, contenido al día: el reparto pudo cambiar desde entonces.
        pdf = documentos_pdf.consolidado_carga_pdf(reparto, filas)
        existente.archivo_path = _guardar_archivo(pdf, "CONSOLIDADO_CARGA", existente.numero)
        db.commit()
        return existente, pdf
    return _crear(
        db, "CONSOLIDADO_CARGA",
        lambda numero: documentos_pdf.consolidado_carga_pdf(reparto, filas),
        reparto_id=reparto.id, sucursal_id=reparto.sucursal_id,
    )


def pdf_de(db: Session, comprobante: Comprobante) -> bytes:
    """Bytes del PDF. Si el archivo no está, lo regenera según el tipo."""
    if comprobante.archivo_path and os.path.exists(comprobante.archivo_path):
        with open(comprobante.archivo_path, "rb") as archivo:
            return archivo.read()

    pedido = None
    if comprobante.pedido_id:
        pedido = db.query(Pedido).filter(Pedido.id == comprobante.pedido_id).first()

    if comprobante.tipo == "BOLETA_VENTA" and pedido:
        return documentos_pdf.boleta_venta_pdf(pedido, comprobante.numero)
    if comprobante.tipo == "REMITO" and pedido:
        return documentos_pdf.remito_pdf(pedido, comprobante.numero)
    if comprobante.tipo == "CONSOLIDADO_CARGA" and comprobante.reparto_id:
        reparto = db.query(Reparto).filter(Reparto.id == comprobante.reparto_id).first()
        if reparto:
            filas = consolidado_service.calcular(db, reparto.id, "producto")
            return documentos_pdf.consolidado_carga_pdf(reparto, filas)

    raise ValueError("No se pudo regenerar el PDF del comprobante")
