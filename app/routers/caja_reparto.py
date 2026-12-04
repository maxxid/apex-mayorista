"""Router de la caja de reparto: ver estado y rendir al cerrar."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData
from app.services import caja_reparto_service

router = APIRouter(prefix="/api/caja-reparto", tags=["Caja de Reparto"])

ROLES = ("admin", "encargado", "repartidor")


def _reparto_o_404(db: Session, reparto_id: int) -> Reparto:
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    return reparto


def _autorizar(user: Usuario, reparto: Reparto) -> None:
    if (user.rol or "").lower() == "repartidor" and reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés operar tus repartos")


@router.get("/reparto/{reparto_id}", response_model=RespuestaData)
def ver(
    reparto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    reparto = _reparto_o_404(db, reparto_id)
    _autorizar(user, reparto)
    return RespuestaData(data=caja_reparto_service.resumen(db, reparto))


@router.post("/reparto/{reparto_id}/cerrar", response_model=RespuestaData)
def cerrar(
    reparto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    reparto = _reparto_o_404(db, reparto_id)
    _autorizar(user, reparto)
    try:
        resumen = caja_reparto_service.cerrar(db, reparto, user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=resumen, message="Caja de reparto cerrada y rendida")
