"""Router de Comprobantes: PDFs de boleta, remito y consolidado de carga."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.comprobante import Comprobante
from app.models.pedido import Pedido
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.services import comprobante_service, documentos_pdf

router = APIRouter(prefix="/api/comprobantes", tags=["Comprobantes"])

ROLES_LECTURA = ("admin", "encargado", "repartidor")


def _pdf_response(pdf: bytes, filename: str) -> Response:
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _guard_reportlab(fn):
    try:
        return fn()
    except documentos_pdf.ReportlabNoDisponible as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/{comprobante_id}/pdf")
def pdf(
    comprobante_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    comprobante = db.query(Comprobante).filter(Comprobante.id == comprobante_id).first()
    if not comprobante:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado")
    pdf_bytes = _guard_reportlab(lambda: comprobante_service.pdf_de(db, comprobante))
    return _pdf_response(pdf_bytes, f"{comprobante.tipo}_{comprobante.numero:06d}.pdf")


@router.post("/reparto/{reparto_id}/consolidado/pdf")
def consolidado_pdf(
    reparto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    if (user.rol or "").lower() == "repartidor" and reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés ver tus repartos")
    comprobante, pdf_bytes = _guard_reportlab(lambda: comprobante_service.generar_consolidado(db, reparto))
    if pdf_bytes is None:
        pdf_bytes = _guard_reportlab(lambda: comprobante_service.pdf_de(db, comprobante))
    return _pdf_response(pdf_bytes, f"consolidado_reparto_{reparto.id}.pdf")


@router.post("/pedido/{pedido_id}/boleta/pdf")
def boleta_pdf(
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    comprobante, pdf_bytes = _guard_reportlab(lambda: comprobante_service.generar_boleta(db, pedido))
    if pdf_bytes is None:
        pdf_bytes = _guard_reportlab(lambda: comprobante_service.pdf_de(db, comprobante))
    return _pdf_response(pdf_bytes, f"boleta_{pedido.numero}.pdf")


@router.post("/pedido/{pedido_id}/remito/pdf")
def remito_pdf(
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    comprobante, pdf_bytes = _guard_reportlab(lambda: comprobante_service.generar_remito(db, pedido))
    if pdf_bytes is None:
        pdf_bytes = _guard_reportlab(lambda: comprobante_service.pdf_de(db, comprobante))
    return _pdf_response(pdf_bytes, f"remito_{pedido.numero}.pdf")
