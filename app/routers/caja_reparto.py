"""Router de la caja de reparto: ver estado y rendir al cerrar."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData
from app.services import auditoria_service, caja_reparto_service

router = APIRouter(prefix="/api/caja-reparto", tags=["Caja de Reparto"])

ROLES_GESTION = ("admin", "encargado", "cajero")
ROLES = ROLES_GESTION + ("repartidor", "preventista")


def _reparto_o_404(db: Session, reparto_id: int) -> Reparto:
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    return reparto


def _autorizar(user: Usuario, reparto: Reparto) -> None:
    if (user.rol or "").lower() in ("repartidor", "preventista") and reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés operar tus repartos")


@router.get("/abiertas", response_model=RespuestaData)
def abiertas(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    """Cajas de ruta abiertas (preventistas y repartidores) para rendir desde caja central."""
    return RespuestaData(data=caja_reparto_service.listar_abiertas(db))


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
    try:
        auditoria_service.registrar(db, user.id, "rendicion_caja_reparto", None, None, {
            "reparto_id": reparto_id,
            "origen": reparto.origen,
            "total": resumen.get("total", 0),
            "totales_por_medio": resumen.get("totales_por_medio", {}),
        })
    except Exception:
        pass
    return RespuestaData(data=resumen, message="Caja de reparto cerrada y rendida")
