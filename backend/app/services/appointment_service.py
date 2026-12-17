
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.appointment import (
    Appointment,
    AppointmentStatus,
    BookingSource,
)
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.enums import OTPPurpose
from app.models.otp_verification import OTPVerification
from app.models.patient import Patient
from app.models.queue_entry import QueueEntry, QueueStatus
from app.schemas.appointment import OnlineAppointmentRequest


OTP_BOOKING_WINDOW_MINUTES = 10


class AppointmentBookingError(Exception):
    def __init__(self, message: str, status_code: int):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def book_online_appointment(
    db: Session,
    payload: OnlineAppointmentRequest,
) -> tuple[Appointment, QueueEntry, Clinic]:

    now = datetime.now(timezone.utc)

    try:
        # 1. Find the active clinic.
        clinic = db.scalar(
            select(Clinic).where(
                Clinic.slug == payload.clinic_slug,
                Clinic.is_active.is_(True),
            )
        )

        if not clinic:
            raise AppointmentBookingError(
                "Clinic not found or inactive.",
                404,
            )

        # 2. Validate clinic timezone.
        try:
            clinic_timezone = ZoneInfo(clinic.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise AppointmentBookingError(
                "Clinic timezone configuration is invalid.",
                500,
            )

        # 3. Reject appointments scheduled in the past.
        scheduled_at_utc = payload.scheduled_at.astimezone(timezone.utc)

        if scheduled_at_utc <= now:
            raise AppointmentBookingError(
                "Appointment date and time must be in the future.",
                400,
            )

        # 4. Find the patient registered with this clinic.
        patient = db.scalar(
            select(Patient).where(
                Patient.clinic_id == clinic.id,
                Patient.phone == payload.phone,
                Patient.is_active.is_(True),
            )
        )

        if not patient:
            raise AppointmentBookingError(
                "Patient not found. Please register with this clinic first.",
                404,
            )

        # 5. Lock the most recent verified, unused appointment OTP.
        otp_record = db.scalar(
            select(OTPVerification)
            .where(
                OTPVerification.phone == payload.phone,
                OTPVerification.purpose
                == OTPPurpose.APPOINTMENT_TRACKING,
                OTPVerification.is_verified.is_(True),
                OTPVerification.patient_id.is_(None),
                OTPVerification.verified_at.is_not(None),
                OTPVerification.verified_at
                >= now - timedelta(
                    minutes=OTP_BOOKING_WINDOW_MINUTES
                ),
            )
            .order_by(OTPVerification.verified_at.desc())
            .limit(1)
            .with_for_update()
        )

        if not otp_record:
            raise AppointmentBookingError(
                "Please verify your mobile number with a fresh appointment OTP.",
                400,
            )

        # 6. Lock the doctor row.
        # This serializes token allocation for this doctor.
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
            raise AppointmentBookingError(
                "Doctor not found or currently unavailable.",
                404,
            )

        # 7. Calculate the queue date in the clinic's timezone.
        queue_date = scheduled_at_utc.astimezone(
            clinic_timezone
        ).date()

        # 8. Find the last token for this doctor on this date.
        last_token = db.scalar(
            select(func.max(QueueEntry.token_number)).where(
                QueueEntry.clinic_id == clinic.id,
                QueueEntry.doctor_id == doctor.id,
                QueueEntry.queue_date == queue_date,
            )
        )

        token_number = (last_token or 0) + 1

        # 9. Estimate waiting time using active queue entries.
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

        # 10. Create appointment.
        appointment = Appointment(
            clinic_id=clinic.id,
            patient_id=patient.id,
            doctor_id=doctor.id,
            booking_reference=secrets.token_urlsafe(12),
            scheduled_at=scheduled_at_utc,
            status=AppointmentStatus.SCHEDULED,
            booking_source=BookingSource.ONLINE,
            reason=payload.reason,
        )

        db.add(appointment)
        db.flush()

        # 11. Create queue entry.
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

        # 12. Consume OTP by linking it to this patient.
        otp_record.patient_id = patient.id

        # 13. Save everything in one transaction.
        db.commit()

        db.refresh(appointment)
        db.refresh(queue_entry)

        return appointment, queue_entry, clinic

    except AppointmentBookingError:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise AppointmentBookingError(
            "Booking could not be completed. Please try again.",
            409,
        )

    except Exception:
        db.rollback()
        raise
