
import re
from datetime import date

from pydantic import BaseModel, EmailStr, Field, field_validator


class PatientRegistrationRequest(BaseModel):
    clinic_slug: str = Field(min_length=2, max_length=100)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str
    email: EmailStr | None = None
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)

    @field_validator("clinic_slug", "full_name")
    @classmethod
    def clean_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = re.sub(r"[\s()-]", "", value)
        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise ValueError(
                "Enter a valid international phone number, e.g. +919876543210"
            )
        return value

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip().lower()
        allowed = {"male", "female", "other", "prefer_not_to_say"}

        if value not in allowed:
            raise ValueError(
                "Gender must be male, female, other, or prefer_not_to_say."
            )

        return value


class PatientRegistrationResponse(BaseModel):
    patient_id: str
    clinic_name: str
    full_name: str
    phone: str
    is_phone_verified: bool
    message: str
