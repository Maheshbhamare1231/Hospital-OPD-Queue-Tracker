
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.patient import (
    PatientRegistrationRequest,
    PatientRegistrationResponse,
)
from app.services.patient_service import (
    PatientRegistrationError,
    register_patient,
)


router = APIRouter(
    prefix="/api/v1/patients",
    tags=["Patient Registration"],
)


@router.post(
    "/register",
    response_model=PatientRegistrationResponse,
    status_code=201,
)
def register_new_patient(
    payload: PatientRegistrationRequest,
    db: Session = Depends(get_db),
):
    try:
        patient, clinic = register_patient(db, payload)

        return PatientRegistrationResponse(
            patient_id=str(patient.id),
            clinic_name=clinic.name,
            full_name=patient.full_name,
            phone=patient.phone,
            is_phone_verified=patient.is_phone_verified,
            message="Patient registered successfully.",
        )

    except PatientRegistrationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        )
