from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser, get_bearer_token, require_role
from app.middleware.rate_limiter import bid_limit, limiter
from app.schemas.bid import BidResponse, SubmitBidRequest, UpdateBidRequest
from app.services import bid_service
from app.services.bid_service import SubmitBidData, UpdateBidData

router = APIRouter(tags=["Bids"])


def _mask_snapshot(response: BidResponse, actor: CurrentUser) -> BidResponse:
    """eligibility_snapshot is for buyer/admin audit use only."""
    if actor.is_supplier():
        response.eligibility_snapshot = None
    return response


@router.post(
    "/events/{event_id}/bids",
    response_model=BidResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(bid_limit)
def submit_bid(
    request: Request,
    event_id: UUID,
    body: SubmitBidRequest,
    actor: CurrentUser = Depends(require_role("supplier")),
    bearer_token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> BidResponse:
    data = SubmitBidData(
        bid_amount=body.bid_amount,
        currency=body.currency,
        technical_proposal_url=body.technical_proposal_url,
        notes=body.notes,
    )
    bid = bid_service.submit_bid(db, event_id, data, actor, bearer_token)
    return _mask_snapshot(BidResponse.model_validate(bid), actor)


@router.get("/events/{event_id}/bids", response_model=list[BidResponse])
def list_bids(
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "supplier", "admin")),
    db: Session = Depends(get_db),
) -> list[BidResponse]:
    bids = bid_service.list_bids(db, event_id, actor)
    return [_mask_snapshot(BidResponse.model_validate(b), actor) for b in bids]


@router.get("/bids/{bid_id}", response_model=BidResponse)
def get_bid(
    bid_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "supplier", "admin")),
    db: Session = Depends(get_db),
) -> BidResponse:
    bid = bid_service.get_bid(db, bid_id, actor)
    return _mask_snapshot(BidResponse.model_validate(bid), actor)


@router.patch("/bids/{bid_id}", response_model=BidResponse)
@limiter.limit(bid_limit)
def update_bid(
    request: Request,
    bid_id: UUID,
    body: UpdateBidRequest,
    actor: CurrentUser = Depends(require_role("supplier")),
    db: Session = Depends(get_db),
) -> BidResponse:
    data = UpdateBidData(
        bid_amount=body.bid_amount,
        technical_proposal_url=body.technical_proposal_url,
        notes=body.notes,
    )
    bid = bid_service.update_bid(db, bid_id, data, actor)
    return _mask_snapshot(BidResponse.model_validate(bid), actor)


@router.delete("/bids/{bid_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_bid(
    bid_id: UUID,
    actor: CurrentUser = Depends(require_role("supplier")),
    db: Session = Depends(get_db),
) -> None:
    bid_service.withdraw_bid(db, bid_id, actor)
