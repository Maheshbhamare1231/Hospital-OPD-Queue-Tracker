
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.appointment import (
    OnlineAppointmentRequest,
    WalkInAppointmentRequest,
    AppointmentBookingResponse,
    AppointmentTrackingResponse,
)
from app.services.appointment_service import (
    book_online_appointment,
    AppointmentBookingError,
)
from app.services.tracking_service import get_appointment_tracking
from app.services.walk_in_service import (
    book_walk_in_appointment,
    WalkInBookingError,
)


router = APIRouter(
    prefix="/api/v1/appointments",
    tags=["Appointments"],
)


@router.post(
    "/online",
    response_model=AppointmentBookingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_online_appointment(
    payload: OnlineAppointmentRequest,
    db: Session = Depends(get_db),
):
    try:
        appointment, queue_entry, clinic = book_online_appointment(
            db=db,
            payload=payload,
        )

        return AppointmentBookingResponse(
            appointment_id=appointment.id,
            booking_reference=appointment.booking_reference,
            clinic_name=clinic.name,
            doctor_id=appointment.doctor_id,
            scheduled_at=appointment.scheduled_at,
            appointment_status=appointment.status.value,
            booking_source=appointment.booking_source.value,
            token_number=queue_entry.token_number,
            queue_status=queue_entry.status.value,
            estimated_wait_minutes=(
                queue_entry.estimated_wait_minutes or 0
            ),
            message="Appointment booked successfully.",
        )

    except AppointmentBookingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )


@router.get(
    "/track/{booking_reference}",
    response_model=AppointmentTrackingResponse,
)
def track_appointment(
    booking_reference: str,
    db: Session = Depends(get_db),
):
    tracking_data = get_appointment_tracking(
        db=db,
        booking_reference=booking_reference,
    )

    if tracking_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found. Please check your booking reference.",
        )

    return tracking_data


@router.post(
    "/walk-in",
    response_model=AppointmentBookingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_walk_in_appointment(
    payload: WalkInAppointmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(
            UserRole.RECEPTIONIST,
            UserRole.CLINIC_ADMIN,
        )
    ),
):
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your staff account is not assigned to a clinic.",
        )

    try:
        appointment, queue_entry, clinic = book_walk_in_appointment(
            db=db,
            clinic_id=current_user.clinic_id,
            created_by_user_id=current_user.id,
            payload=payload,
        )

        return AppointmentBookingResponse(
            appointment_id=appointment.id,
            booking_reference=appointment.booking_reference,
            clinic_name=clinic.name,
            doctor_id=appointment.doctor_id,
            scheduled_at=appointment.scheduled_at,
            appointment_status=appointment.status.value,
            booking_source=appointment.booking_source.value,
            token_number=queue_entry.token_number,
            queue_status=queue_entry.status.value,
            estimated_wait_minutes=(
                queue_entry.estimated_wait_minutes or 0
            ),
            message="Walk-in appointment booked successfully.",
        )

    except WalkInBookingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )
