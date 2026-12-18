from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=6, max_length=128)


class DoctorCreateRequest(StaffCreateRequest):
    specialization: str = Field(min_length=2, max_length=120)
    qualification: str | None = Field(default=None, max_length=200)
    registration_number: str | None = Field(default=None, max_length=100)
    consultation_duration: int = Field(default=15, ge=5, le=120)


class StaffAccountResponse(BaseModel):
    id: UUID
    clinic_id: UUID | None
    full_name: str
    email: EmailStr
    phone: str | None
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DoctorProfileResponse(BaseModel):
    id: UUID
    specialization: str
    qualification: str | None
    registration_number: str | None
    consultation_duration: int
    is_available: bool
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class DoctorAccountResponse(BaseModel):
    user: StaffAccountResponse
    doctor: DoctorProfileResponse


class StaffUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=20)


class StaffStatusUpdateRequest(BaseModel):
    is_active: bool


class StaffPasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=6, max_length=128)
