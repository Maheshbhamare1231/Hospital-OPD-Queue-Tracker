from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.doctor import Doctor
from app.models.user import User, UserRole
from app.schemas.staff import (
    DoctorAccountResponse,
    DoctorCreateRequest,
    StaffAccountResponse,
    StaffCreateRequest,
)


router = APIRouter(
    prefix="/api/v1/staff",
    tags=["Staff Management"],
)


def check_clinic_admin(current_user: User):
    if current_user.clinic_id is None:
        raise HTTPException(
            status_code=403,
            detail="This administrator is not assigned to a clinic.",
        )


def check_email_available(db: Session, email: str):
    existing_user = db.scalar(
        select(User).where(
            func.lower(User.email) == email.lower()
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="This email is already registered.",
        )


@router.post(
    "/receptionists",
    response_model=StaffAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_receptionist(
    payload: StaffCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)

    email = str(payload.email).lower()
    check_email_available(db, email)

    receptionist = User(
        clinic_id=current_user.clinic_id,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=UserRole.RECEPTIONIST,
        is_active=True,
        is_verified=True,
    )

    try:
        db.add(receptionist)
        db.commit()
        db.refresh(receptionist)

        return receptionist

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not create receptionist. Check for duplicate details.",
        )


@router.post(
    "/doctors",
    response_model=DoctorAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_doctor(
    payload: DoctorCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)

    email = str(payload.email).lower()
    check_email_available(db, email)

    doctor_user = User(
        clinic_id=current_user.clinic_id,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=UserRole.DOCTOR,
        is_active=True,
        is_verified=True,
    )

    try:
        db.add(doctor_user)
        db.flush()

        doctor_profile = Doctor(
            clinic_id=current_user.clinic_id,
            user_id=doctor_user.id,
            specialization=payload.specialization.strip(),
            qualification=payload.qualification,
            registration_number=payload.registration_number,
            consultation_duration=payload.consultation_duration,
            is_available=True,
            is_active=True,
        )

        db.add(doctor_profile)
        db.commit()

        db.refresh(doctor_user)
        db.refresh(doctor_profile)

        return {
            "user": doctor_user,
            "doctor": doctor_profile,
        }

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not create doctor. Check for duplicate details.",
        )


@router.get(
    "",
    response_model=list[StaffAccountResponse],
)
def list_clinic_staff(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)

    staff = db.scalars(
        select(User)
        .where(
            User.clinic_id == current_user.clinic_id,
            User.role.in_([
                UserRole.RECEPTIONIST,
                UserRole.DOCTOR,
            ]),
        )
        .order_by(User.created_at.desc())
    ).all()

    return staff