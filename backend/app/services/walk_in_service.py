
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.appointment import Appointment, AppointmentStatus, BookingSource
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.queue_entry import QueueEntry, QueueStatus
from app.schemas.appointment import WalkInAppointmentRequest


class WalkInBookingError(Exception):
    def __init__(self, message: str, status_code: int):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def book_walk_in_appointment(
    db: Session,
    clinic_id: UUID,
    created_by_user_id: UUID,
    payload: WalkInAppointmentRequest,
):
    now = datetime.now(timezone.utc)

    try:
        # 1. Verify the clinic.
        clinic = db.get(Clinic, clinic_id)

        if not clinic or not clinic.is_active:
            raise WalkInBookingError(
                "Clinic not found or inactive.",
                404,
            )

        try:
            clinic_timezone = ZoneInfo(clinic.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise WalkInBookingError(
                "Clinic timezone configuration is invalid.",
                500,
            )

        # 2. Validate appointment time.
        scheduled_at_utc = payload.scheduled_at.astimezone(timezone.utc)

        if scheduled_at_utc < now - timedelta(minutes=5):
            raise WalkInBookingError(
                "Walk-in appointment time cannot be in the past.",
                400,
            )

        # 3. Lock the doctor to serialize token allocation.
        doctor = db.scalar(
            select(Doctor)
            .where(
                Doctor.id == payload.doctor_id,
                Doctor.clinic_id == clinic.id,
                Doctor.is_active.is_(True),
                Doctor.is_available.is_(True),
            )
            .with_for_update()
        )

        if not doctor:
            raise WalkInBookingError(
                "Doctor not found or currently unavailable.",
                404,
            )

        # 4. Find an existing patient in this clinic.
        patient = db.scalar(
            select(Patient).where(
                Patient.clinic_id == clinic.id,
                Patient.phone == payload.phone,
            )
        )

        if patient and not patient.is_active:
            raise WalkInBookingError(
                "This patient account is inactive.",
                409,
            )

        # 5. Register a new patient if not found.
        if not patient:
            patient = Patient(
                clinic_id=clinic.id,
                full_name=payload.full_name,
                phone=payload.phone,
                is_phone_verified=False,
                is_active=True,
            )

            db.add(patient)
            db.flush()

        # 6. Calculate queue date in clinic timezone.
        queue_date = scheduled_at_utc.astimezone(
            clinic_timezone
        ).date()

        # 7. Generate the next token.
        last_token = db.scalar(
            select(func.max(QueueEntry.token_number)).where(
                QueueEntry.clinic_id == clinic.id,
                QueueEntry.doctor_id == doctor.id,
                QueueEntry.queue_date == queue_date,
            )
        )

        token_number = (last_token or 0) + 1

        # 8. Calculate estimated waiting time.
        active_statuses = [
            QueueStatus.WAITING,
            QueueStatus.CALLED,
            QueueStatus.IN_CONSULTATION,
        ]

        patients_ahead = db.scalar(
            select(func.count())
            .select_from(QueueEntry)
            .where(
                QueueEntry.clinic_id == clinic.id,
                QueueEntry.doctor_id == doctor.id,
                QueueEntry.queue_date == queue_date,
                QueueEntry.status.in_(active_statuses),
            )
        ) or 0

        estimated_wait = (
            patients_ahead * doctor.consultation_duration
        )

        # 9. Create the walk-in appointment.
        appointment = Appointment(
            clinic_id=clinic.id,
            patient_id=patient.id,
            doctor_id=doctor.id,
            created_by_user_id=created_by_user_id,
            booking_reference=secrets.token_urlsafe(12),
            scheduled_at=scheduled_at_utc,
            status=AppointmentStatus.SCHEDULED,
            booking_source=BookingSource.WALK_IN,
            reason=payload.reason,

        )

        db.add(appointment)
        db.flush()

        # 10. Create the queue entry.
        queue_entry = QueueEntry(
            clinic_id=clinic.id,
            appointment_id=appointment.id,
            patient_id=patient.id,
            doctor_id=doctor.id,
            queue_date=queue_date,
            token_number=token_number,
            status=QueueStatus.WAITING,
            estimated_wait_minutes=estimated_wait,
        )

        db.add(queue_entry)

        # 11. Save everything together.
        db.commit()

        db.refresh(appointment)
        db.refresh(queue_entry)

        return appointment, queue_entry, clinic

    except WalkInBookingError:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise WalkInBookingError(
            "Walk-in booking could not be completed. Please try again.",
            409,
        )

    except Exception:
        db.rollback()
        raise
