
import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class OnlineAppointmentRequest(BaseModel):
    clinic_slug: str = Field(min_length=2, max_length=100)
    doctor_id: UUID
    phone: str
    scheduled_at: datetime
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("clinic_slug")
    @classmethod
    def clean_clinic_slug(cls, value: str) -> str:
        value = value.strip().lower()

        if not value:
            raise ValueError("Clinic slug cannot be empty.")

        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = re.sub(r"[\s()-]", "", value)

        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise ValueError(
                "Enter a valid international phone number, "
                "e.g. +919876543210"
            )

        return value

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Appointment date and time must include a timezone."
            )

        return value

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None


class AppointmentBookingResponse(BaseModel):
    appointment_id: UUID
    booking_reference: str
    clinic_name: str
    doctor_id: UUID
    scheduled_at: datetime
    appointment_status: str
    booking_source: str
    token_number: int
    queue_status: str
    estimated_wait_minutes: int
    message: str

class AppointmentTrackingResponse(BaseModel):
    booking_reference: str
    clinic_name: str
    doctor_name: str
    doctor_specialization: str
    scheduled_at: datetime
    appointment_status: str
    booking_source: str
    token_number: int
    queue_status: str
    estimated_wait_minutes: int
    message: str

class WalkInAppointmentRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    phone: str
    doctor_id: UUID
    scheduled_at: datetime
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError(
                "Patient name must contain at least 2 characters."
            )
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = re.sub(r"[\s()-]", "", value)

        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise ValueError("Enter a valid international phone number.")

        return value

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Appointment date and time must include a timezone."
            )
        return value

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None
