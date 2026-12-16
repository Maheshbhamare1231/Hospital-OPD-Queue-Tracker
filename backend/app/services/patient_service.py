
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.clinic import Clinic
from app.models.patient import Patient
from app.models.otp_verification import OTPVerification
from app.models.enums import OTPPurpose
from app.schemas.patient import PatientRegistrationRequest


OTP_REGISTRATION_WINDOW_MINUTES = 10


class PatientRegistrationError(Exception):
    def __init__(self, message: str, status_code: int):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def register_patient(
    db: Session,
    payload: PatientRegistrationRequest,
) -> tuple[Patient, Clinic]:

    now = datetime.now(timezone.utc)

    try:
        # Find the clinic and ensure it is active.
        clinic = db.scalar(
            select(Clinic).where(
                Clinic.slug == payload.clinic_slug,
                Clinic.is_active.is_(True),
            )
        )

        if not clinic:
            raise PatientRegistrationError(
                "Clinic not found or inactive.",
                404,
            )

        # Prevent duplicate patient registration in this clinic.
        existing_patient = db.scalar(
            select(Patient).where(
                Patient.clinic_id == clinic.id,
                Patient.phone == payload.phone,
            )
        )

        if existing_patient:
            raise PatientRegistrationError(
                "A patient with this mobile number is already registered.",
                409,
            )

        # Lock the most recent verified registration OTP.
        otp_record = db.scalar(
            select(OTPVerification)
            .where(
                OTPVerification.phone == payload.phone,
                OTPVerification.purpose
                == OTPPurpose.PATIENT_REGISTRATION,
                OTPVerification.is_verified.is_(True),
                OTPVerification.patient_id.is_(None),
                OTPVerification.verified_at.is_not(None),
                OTPVerification.verified_at
                >= now - timedelta(
                    minutes=OTP_REGISTRATION_WINDOW_MINUTES
                ),
            )
            .order_by(OTPVerification.verified_at.desc())
            .limit(1)
            .with_for_update()
        )

        if not otp_record:
            raise PatientRegistrationError(
                "Please verify your mobile number with a fresh registration OTP.",
                400,
            )

        patient = Patient(
            clinic_id=clinic.id,
            full_name=payload.full_name,
            phone=payload.phone,
            email=str(payload.email) if payload.email else None,
            date_of_birth=payload.date_of_birth,
            gender=payload.gender,
            is_phone_verified=True,
            is_active=True,
        )

        db.add(patient)
        db.flush()

        # Consume the verified OTP by linking it to this patient.
        otp_record.patient_id = patient.id

        db.commit()
        db.refresh(patient)

        return patient, clinic

    except PatientRegistrationError:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise PatientRegistrationError(
            "A patient with this mobile number is already registered.",
            409,
        )

    except Exception:
        db.rollback()
        raise
