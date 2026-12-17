
from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.appointment import Appointment, AppointmentStatus
from app.models.clinic import Clinic
from app.models.doctor import Doctor
from app.models.patient import Patient
from app.models.queue_entry import QueueEntry, QueueStatus
from app.models.user import User, UserRole


def get_clinic_today(db: Session, clinic_id: UUID):
    clinic = db.get(Clinic, clinic_id)

    if not clinic or not clinic.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clinic not found or inactive.",
        )

    try:
        today = datetime.now(
            ZoneInfo(clinic.timezone)
        ).date()
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Clinic timezone configuration is invalid.",
        )

    return clinic, today


def get_staff_doctor(
    db: Session,
    current_user: User,
    doctor_id: UUID | None = None,
) -> Doctor:
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a clinic.",
        )

    if current_user.role == UserRole.DOCTOR:
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id,
                Doctor.clinic_id == current_user.clinic_id,
                Doctor.is_active.is_(True),
            )
        )

        if not doctor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found.",
            )

        if doctor_id is not None and doctor.id != doctor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own queue.",
            )

        return doctor

    if doctor_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select a doctor.",
        )

    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == doctor_id,
            Doctor.clinic_id == current_user.clinic_id,
            Doctor.is_active.is_(True),
        )
    )

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found in your clinic.",
        )

    return doctor


def serialize_queue_entry(
    db: Session,
    entry: QueueEntry,
) -> dict:
    result = db.execute(
        select(QueueEntry, Patient, Doctor, User, Appointment)
        .join(
            Patient,
            QueueEntry.patient_id == Patient.id,
        )
        .join(
            Doctor,
            QueueEntry.doctor_id == Doctor.id,
        )
        .join(
            User,
            Doctor.user_id == User.id,
        )
        .join(
            Appointment,
            QueueEntry.appointment_id == Appointment.id,
        )
        .where(QueueEntry.id == entry.id)
    ).one_or_none()

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Queue entry could not be loaded.",
        )

    queue_entry, patient, doctor, doctor_user, appointment = result

    return {
        "queue_entry_id": queue_entry.id,
        "appointment_id": appointment.id,
        "patient_id": patient.id,
        "patient_name": patient.full_name,
        "doctor_id": doctor.id,
        "doctor_name": doctor_user.full_name,
        "token_number": queue_entry.token_number,
        "queue_date": queue_entry.queue_date,
        "status": queue_entry.status,
        "estimated_wait_minutes": (
            queue_entry.estimated_wait_minutes or 0
        ),
        "scheduled_at": appointment.scheduled_at,
        "checked_in_at": queue_entry.checked_in_at,
        "called_at": queue_entry.called_at,
        "consultation_started_at": (
            queue_entry.consultation_started_at
        ),
        "completed_at": queue_entry.completed_at,
    }


def get_today_queue(
    db: Session,
    current_user: User,
    doctor_id: UUID | None = None,
) -> dict:
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a clinic.",
        )

    clinic, today = get_clinic_today(
        db,
        current_user.clinic_id,
    )

    doctor = get_staff_doctor(
        db=db,
        current_user=current_user,
        doctor_id=doctor_id,
    )

    results = db.execute(
        select(QueueEntry)
        .where(
            QueueEntry.clinic_id == clinic.id,
            QueueEntry.doctor_id == doctor.id,
            QueueEntry.queue_date == today,
        )
        .order_by(QueueEntry.token_number.asc())
    ).scalars().all()

    entries = [
        serialize_queue_entry(db, entry)
        for entry in results
    ]

    counts = {
        queue_status: sum(
            1
            for entry in results
            if entry.status == queue_status
        )
        for queue_status in QueueStatus
    }

    doctor_name = db.scalar(
        select(User.full_name).where(
            User.id == doctor.user_id
        )
    )

    return {
        "queue_date": today,
        "doctor_id": doctor.id,
        "doctor_name": doctor_name,
        "total_patients": len(entries),
        "waiting": counts[QueueStatus.WAITING],
        "called": counts[QueueStatus.CALLED],
        "in_consultation": counts[QueueStatus.IN_CONSULTATION],
        "completed": counts[QueueStatus.COMPLETED],
        "skipped": counts[QueueStatus.SKIPPED],
        "cancelled": counts[QueueStatus.CANCELLED],
        "entries": entries,
    }


def call_next_patient(
    db: Session,
    current_user: User,
    doctor_id: UUID | None = None,
) -> dict:
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a clinic.",
        )

    clinic, today = get_clinic_today(
        db,
        current_user.clinic_id,
    )

    doctor = get_staff_doctor(
        db=db,
        current_user=current_user,
        doctor_id=doctor_id,
    )

    try:
        # Serialize queue operations for this doctor.
        locked_doctor = db.scalar(
            select(Doctor)
            .where(
                Doctor.id == doctor.id,
                Doctor.clinic_id == clinic.id,
                Doctor.is_active.is_(True),
            )
            .with_for_update()
        )

        if not locked_doctor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor not found.",
            )

        active_entry = db.scalar(
            select(QueueEntry.id)
            .where(
                QueueEntry.clinic_id == clinic.id,
                QueueEntry.doctor_id == doctor.id,
                QueueEntry.queue_date == today,
                QueueEntry.status.in_([
                    QueueStatus.CALLED,
                    QueueStatus.IN_CONSULTATION,
                ]),
            )
            .limit(1)
        )

        if active_entry:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A patient is already called or in consultation. "
                    "Update that patient's status first."
                ),
            )

        next_entry = db.scalar(
            select(QueueEntry)
            .where(
                QueueEntry.clinic_id == clinic.id,
                QueueEntry.doctor_id == doctor.id,
                QueueEntry.queue_date == today,
                QueueEntry.status == QueueStatus.WAITING,
            )
            .order_by(QueueEntry.token_number.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )

        if not next_entry:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No waiting patients are available.",
            )

        now = datetime.now(timezone.utc)

        next_entry.status = QueueStatus.CALLED
        next_entry.called_at = now
        next_entry.checked_in_at = now

        appointment = db.get(
            Appointment,
            next_entry.appointment_id,
        )

        if appointment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related appointment not found.",
            )

        appointment.status = AppointmentStatus.CHECKED_IN

        db.flush()

        response = {
            "message": "Next patient called successfully.",
            "entry": serialize_queue_entry(db, next_entry),
        }

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise



def update_queue_status(
    db: Session,
    current_user: User,
    queue_entry_id: UUID,
    new_status: QueueStatus,
) -> dict:
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not assigned to a clinic.",
        )

    try:
        # First, read the entry without locking it to identify its doctor.
        entry_info = db.execute(
            select(
                QueueEntry.doctor_id,
                QueueEntry.clinic_id,
            ).where(
                QueueEntry.id == queue_entry_id,
                QueueEntry.clinic_id == current_user.clinic_id,
            )
        ).one_or_none()

        if not entry_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Queue entry not found.",
            )

        # Verify the user's access to this doctor's queue.
        doctor = get_staff_doctor(
            db=db,
            current_user=current_user,
            doctor_id=entry_info.doctor_id,
        )

        # Always lock the doctor first.
        locked_doctor = db.scalar(
            select(Doctor)
            .where(
                Doctor.id == doctor.id,
                Doctor.clinic_id == current_user.clinic_id,
                Doctor.is_active.is_(True),
            )
            .with_for_update()
        )

        if not locked_doctor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor not found.",
            )

        # Then lock the queue entry.
        entry = db.scalar(
            select(QueueEntry)
            .where(
                QueueEntry.id == queue_entry_id,
                QueueEntry.clinic_id == current_user.clinic_id,
                QueueEntry.doctor_id == doctor.id,
            )
            .with_for_update()
        )

        if not entry:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Queue entry not found.",
            )

        transitions = {
            QueueStatus.WAITING: [
                QueueStatus.CANCELLED,
            ],
            QueueStatus.CALLED: [
                QueueStatus.IN_CONSULTATION,
                QueueStatus.WAITING,
                QueueStatus.SKIPPED,
            ],
            QueueStatus.IN_CONSULTATION: [
                QueueStatus.COMPLETED,
            ],
        }

        if new_status not in transitions.get(entry.status, []):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot change queue status from "
                    f"'{entry.status.value}' to '{new_status.value}'."
                ),
            )

        now = datetime.now(timezone.utc)

        if new_status == QueueStatus.CALLED:
            entry.called_at = now
            entry.checked_in_at = now

        elif new_status == QueueStatus.WAITING:
            entry.called_at = None

        elif new_status == QueueStatus.IN_CONSULTATION:
            entry.consultation_started_at = now

        elif new_status == QueueStatus.COMPLETED:
            entry.completed_at = now

        entry.status = new_status

        appointment = db.get(
            Appointment,
            entry.appointment_id,
        )

        if appointment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related appointment not found.",
            )

        appointment_status_map = {
            QueueStatus.WAITING: AppointmentStatus.SCHEDULED,
            QueueStatus.CALLED: AppointmentStatus.CHECKED_IN,
            QueueStatus.IN_CONSULTATION: (
                AppointmentStatus.IN_CONSULTATION
            ),
            QueueStatus.COMPLETED: AppointmentStatus.COMPLETED,
            QueueStatus.SKIPPED: AppointmentStatus.NO_SHOW,
            QueueStatus.CANCELLED: AppointmentStatus.CANCELLED,
        }

        appointment.status = appointment_status_map[new_status]

        db.flush()

        response = {
            "message": "Queue status updated successfully.",
            "entry": serialize_queue_entry(db, entry),
        }

        db.commit()
        return response

    except Exception:
        db.rollback()
        raise
