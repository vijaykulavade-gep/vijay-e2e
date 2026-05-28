from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser, require_role
from app.middleware.rate_limiter import buyer_limit, limiter
from app.models.event import EventStatus
from app.schemas.common import PaginatedResponse
from app.schemas.event import (
    CreateEventRequest,
    EventListParams,
    EventResponse,
    UpdateEventRequest,
)
from app.services import event_service
from app.services.event_service import CreateEventData, ListEventsFilters, UpdateEventData

router = APIRouter(prefix="/events", tags=["Sourcing Events"])


def _mask_for_supplier(response: EventResponse, actor: CurrentUser) -> EventResponse:
    """budget_ceiling is confidential — suppliers must not see it."""
    if actor.is_supplier():
        response.budget_ceiling = None
    return response


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(buyer_limit)
def create_event(
    request: Request,
    body: CreateEventRequest,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    data = CreateEventData(
        title=body.title,
        event_type=body.event_type,
        category_code=body.category_code,
        currency=body.currency,
        event_reference=body.event_reference,
        description=body.description,
        budget_ceiling=body.budget_ceiling,
        bidding_opens_at=body.bidding_opens_at,
        bidding_closes_at=body.bidding_closes_at,
    )
    event = event_service.create_event(db, data, actor)
    return EventResponse.model_validate(event)


@router.get("", response_model=PaginatedResponse[EventResponse])
def list_events(
    params: Annotated[EventListParams, Query()],
    actor: CurrentUser = Depends(require_role("buyer", "supplier", "admin")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventResponse]:
    filters = ListEventsFilters(
        status=params.status,
        category_code=params.category_code,
        page=params.page,
        page_size=params.page_size,
    )
    events, total = event_service.list_events(db, filters, actor)
    items = [
        _mask_for_supplier(EventResponse.model_validate(e), actor) for e in events
    ]
    pages = (total + params.page_size - 1) // params.page_size if total else 0
    return PaginatedResponse(
        items=items,
        total=total,
        page=params.page,
        page_size=params.page_size,
        pages=pages,
    )


@router.get("/{event_id}", response_model=EventResponse)
def get_event(
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "supplier", "admin")),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = event_service.get_event(db, event_id, actor)
    return _mask_for_supplier(EventResponse.model_validate(event), actor)


@router.patch("/{event_id}", response_model=EventResponse)
@limiter.limit(buyer_limit)
def update_event(
    request: Request,
    event_id: UUID,
    body: UpdateEventRequest,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    data = UpdateEventData(
        title=body.title,
        description=body.description,
        category_code=body.category_code,
        currency=body.currency,
        budget_ceiling=body.budget_ceiling,
        bidding_opens_at=body.bidding_opens_at,
        bidding_closes_at=body.bidding_closes_at,
    )
    event = event_service.update_event(db, event_id, data, actor)
    return EventResponse.model_validate(event)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(buyer_limit)
def delete_event(
    request: Request,
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> None:
    event_service.delete_event(db, event_id, actor)


# ---------------------------------------------------------------------------
# State-transition endpoints
# ---------------------------------------------------------------------------

@router.post("/{event_id}/publish", response_model=EventResponse)
@limiter.limit(buyer_limit)
def publish_event(
    request: Request,
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = event_service.transition_event(db, event_id, EventStatus.PUBLISHED, actor)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/open-bidding", response_model=EventResponse)
@limiter.limit(buyer_limit)
def open_bidding(
    request: Request,
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = event_service.transition_event(db, event_id, EventStatus.BIDDING_OPEN, actor)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/close-bidding", response_model=EventResponse)
@limiter.limit(buyer_limit)
def close_bidding(
    request: Request,
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = event_service.transition_event(db, event_id, EventStatus.BIDDING_CLOSED, actor)
    return EventResponse.model_validate(event)


@router.post("/{event_id}/cancel", response_model=EventResponse)
@limiter.limit(buyer_limit)
def cancel_event(
    request: Request,
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer")),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = event_service.transition_event(db, event_id, EventStatus.CANCELLED, actor)
    return EventResponse.model_validate(event)
