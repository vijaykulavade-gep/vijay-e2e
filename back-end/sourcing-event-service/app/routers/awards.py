from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser, require_role
from app.schemas.award import AwardEventRequest, AwardResponse
from app.services import award_service

router = APIRouter(tags=["Awards"])


@router.post("/events/{event_id}/award", response_model=AwardResponse)
def award_event(
    event_id: UUID,
    body: AwardEventRequest,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> AwardResponse:
    event = award_service.award_event(db, event_id, body.supplier_id, actor)
    return AwardResponse.model_validate(event)


@router.get("/events/{event_id}/award", response_model=AwardResponse)
def get_award(
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "admin")),
    db: Session = Depends(get_db),
) -> AwardResponse:
    event = award_service.get_award(db, event_id, actor)
    return AwardResponse.model_validate(event)
