from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser, get_bearer_token, require_role
from app.middleware.rate_limiter import invitation_limit, limiter
from app.models.invitation import InvitationStatus
from app.schemas.invitation import InvitationResponse, InviteSupplierRequest
from app.services import invitation_service

router = APIRouter(tags=["Invitations"])


def _mask_snapshot(response: InvitationResponse, actor: CurrentUser) -> InvitationResponse:
    """eligibility_snapshot is for buyer/admin audit use only."""
    if actor.is_supplier():
        response.eligibility_snapshot = None
    return response


# ---------------------------------------------------------------------------
# Buyer actions — nested under /events/{event_id}
# ---------------------------------------------------------------------------

@router.post(
    "/events/{event_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(invitation_limit)
def invite_supplier(
    request: Request,
    event_id: UUID,
    body: InviteSupplierRequest,
    actor: CurrentUser = Depends(require_role("buyer")),
    bearer_token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.invite_supplier(
        db, event_id, body.supplier_id, actor, bearer_token
    )
    return InvitationResponse.model_validate(inv)


@router.get("/events/{event_id}/invitations", response_model=list[InvitationResponse])
def list_invitations(
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "admin")),
    db: Session = Depends(get_db),
) -> list[InvitationResponse]:
    invitations = invitation_service.list_invitations(db, event_id, actor)
    return [InvitationResponse.model_validate(i) for i in invitations]


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_invitation(
    invitation_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> None:
    invitation_service.withdraw_invitation(db, invitation_id, actor)


# ---------------------------------------------------------------------------
# Supplier actions — respond to own invitation
# ---------------------------------------------------------------------------

@router.post(
    "/invitations/{invitation_id}/accept",
    response_model=InvitationResponse,
)
def accept_invitation(
    invitation_id: UUID,
    actor: CurrentUser = Depends(require_role("supplier")),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.respond_to_invitation(
        db, invitation_id, InvitationStatus.ACCEPTED, actor
    )
    return _mask_snapshot(InvitationResponse.model_validate(inv), actor)


@router.post(
    "/invitations/{invitation_id}/decline",
    response_model=InvitationResponse,
)
def decline_invitation(
    invitation_id: UUID,
    actor: CurrentUser = Depends(require_role("supplier")),
    db: Session = Depends(get_db),
) -> InvitationResponse:
    inv = invitation_service.respond_to_invitation(
        db, invitation_id, InvitationStatus.DECLINED, actor
    )
    return _mask_snapshot(InvitationResponse.model_validate(inv), actor)
