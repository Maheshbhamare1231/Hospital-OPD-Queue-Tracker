from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.doctor import Doctor
from app.models.user import User, UserRole
from app.schemas.staff import (
    DoctorAccountResponse,
    DoctorCreateRequest,
    StaffAccountResponse,
    StaffCreateRequest,
    StaffPasswordResetRequest,
    StaffStatusUpdateRequest,
    StaffUpdateRequest,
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


def get_clinic_staff(
    db: Session,
    staff_id: UUID,
    current_user: User,
) -> User:
    staff = db.scalar(
        select(User).where(
            User.id == staff_id,
            User.clinic_id == current_user.clinic_id,
            User.role.in_([
                UserRole.RECEPTIONIST,
                UserRole.DOCTOR,
            ]),
        )
    )

    if staff is None:
        raise HTTPException(
            status_code=404,
            detail="Staff member not found in your clinic.",
        )

    return staff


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

    return db.scalars(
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


@router.patch(
    "/{staff_id}",
    response_model=StaffAccountResponse,
)
def update_staff(
    staff_id: UUID,
    payload: StaffUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)
    staff = get_clinic_staff(db, staff_id, current_user)

    if not payload.model_fields_set:
        raise HTTPException(
            status_code=400,
            detail="Provide at least one field to update.",
        )

    if "full_name" in payload.model_fields_set:
        if payload.full_name is None:
            raise HTTPException(
                status_code=422,
                detail="Full name cannot be null.",
            )

        cleaned_name = payload.full_name.strip()

        if len(cleaned_name) < 2:
            raise HTTPException(
                status_code=422,
                detail="Full name must contain at least 2 characters.",
            )

        staff.full_name = cleaned_name

    if "phone" in payload.model_fields_set:
        staff.phone = payload.phone

    db.commit()
    db.refresh(staff)

    return staff


@router.patch(
    "/{staff_id}/status",
    response_model=StaffAccountResponse,
)
def update_staff_status(
    staff_id: UUID,
    payload: StaffStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)

    if staff_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You cannot change your own account status here.",
        )

    staff = get_clinic_staff(db, staff_id, current_user)

    doctor_profile = None

    if staff.role == UserRole.DOCTOR:
        doctor_profile = db.scalar(
            select(Doctor).where(
                Doctor.user_id == staff.id,
                Doctor.clinic_id == current_user.clinic_id,
            )
        )

    staff.is_active = payload.is_active

    if doctor_profile:
        doctor_profile.is_active = payload.is_active

        if not payload.is_active:
            doctor_profile.is_available = False

    db.commit()
    db.refresh(staff)

    return staff


@router.patch(
    "/{staff_id}/password",
    response_model=StaffAccountResponse,
)
def reset_staff_password(
    staff_id: UUID,
    payload: StaffPasswordResetRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.CLINIC_ADMIN)
    ),
):
    check_clinic_admin(current_user)
    staff = get_clinic_staff(db, staff_id, current_user)

    staff.password_hash = hash_password(payload.new_password)

    db.commit()
    db.refresh(staff)

    return staff
