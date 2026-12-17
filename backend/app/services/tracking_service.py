
from sqlalchemy.orm import Session

from app.models.appointment import Appointment
from app.models.queue_entry import QueueEntry
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.user import User


def get_appointment_tracking(
    db: Session,
    booking_reference: str,
):
    result = (
        db.query(
            Appointment,
            QueueEntry,
            Clinic,
            Doctor,
            User,
        )
        .join(
            QueueEntry,
            QueueEntry.appointment_id == Appointment.id,
        )
        .join(
            Clinic,
            Clinic.id == Appointment.clinic_id,
        )
        .join(
            Doctor,
            Doctor.id == Appointment.doctor_id,
        )
        .join(
            User,
            User.id == Doctor.user_id,
        )
        .filter(
            Appointment.booking_reference == booking_reference
        )
        .first()
    )

    if result is None:
        return None

    appointment, queue_entry, clinic, doctor, doctor_user = result

    return {
        "booking_reference": appointment.booking_reference,
        "clinic_name": clinic.name,
        "doctor_name": doctor_user.full_name,
        "doctor_specialization": doctor.specialization,
        "scheduled_at": appointment.scheduled_at,
        "appointment_status": appointment.status.value,
        "booking_source": appointment.booking_source.value,
        "token_number": queue_entry.token_number,
        "queue_status": queue_entry.status.value,
        "estimated_wait_minutes": (
            queue_entry.estimated_wait_minutes or 0
        ),
        "message": "Appointment tracking details retrieved successfully.",
    }
