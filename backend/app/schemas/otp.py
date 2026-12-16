
import re

from pydantic import BaseModel, Field, field_validator

from app.models.enums import OTPPurpose


class OTPRequest(BaseModel):
    phone: str
    purpose: OTPPurpose

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = re.sub(r"[\s()-]", "", value)

        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise ValueError(
                "Enter a valid international phone number, e.g. +919876543210"
            )

        return value


class OTPVerifyRequest(OTPRequest):
    otp: str = Field(pattern=r"^\d{6}$")


class OTPResponse(BaseModel):
    message: str


class OTPVerifyResponse(BaseModel):
    verified: bool
    message: str
