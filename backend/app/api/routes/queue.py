
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.queue import (
    QueueActionResponse,
    QueueListResponse,
    QueueStatusUpdateRequest,
)
from app.services.queue_service import (
    call_next_patient,
    get_today_queue,
    update_queue_status,
)


router = APIRouter(
    prefix="/api/v1/queue",
    tags=["Queue Management"],
)


QUEUE_STAFF = [
    UserRole.CLINIC_ADMIN,
    UserRole.RECEPTIONIST,
    UserRole.DOCTOR,
]


@router.get(
    "/today",
    response_model=QueueListResponse,
    status_code=status.HTTP_200_OK,
)
def read_today_queue(
    doctor_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*QUEUE_STAFF)
    ),
):
    return get_today_queue(
        db=db,
        current_user=current_user,
        doctor_id=doctor_id,
    )


@router.post(
    "/next",
    response_model=QueueActionResponse,
    status_code=status.HTTP_200_OK,
)
def call_next(
    doctor_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*QUEUE_STAFF)
    ),
):
    return call_next_patient(
        db=db,
        current_user=current_user,
        doctor_id=doctor_id,
    )


@router.patch(
    "/{queue_entry_id}/status",
    response_model=QueueActionResponse,
    status_code=status.HTTP_200_OK,
)
def change_queue_status(
    queue_entry_id: UUID,
    payload: QueueStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*QUEUE_STAFF)
    ),
):
    return update_queue_status(
        db=db,
        current_user=current_user,
        queue_entry_id=queue_entry_id,
        new_status=payload.status,
    )
