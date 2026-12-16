
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.otp import (
    OTPRequest,
    OTPResponse,
    OTPVerifyRequest,
    OTPVerifyResponse,
)
from app.services.otp_service import (
    OTPRateLimitError,
    request_otp,
    verify_otp,
)


router = APIRouter(
    prefix="/api/v1/otp",
    tags=["OTP Verification"],
)


@router.post(
    "/request",
    response_model=OTPResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def request_patient_otp(
    payload: OTPRequest,
    db: Session = Depends(get_db),
):
    try:
        request_otp(
            db=db,
            phone=payload.phone,
            purpose=payload.purpose,
        )

        return OTPResponse(
            message="OTP generated. Check the backend terminal in development mode."
        )

    except OTPRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        )

    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OTP delivery service is not configured.",
        )


@router.post(
    "/verify",
    response_model=OTPVerifyResponse,
)
def verify_patient_otp(
    payload: OTPVerifyRequest,
    db: Session = Depends(get_db),
):
    verified = verify_otp(
        db=db,
        phone=payload.phone,
        purpose=payload.purpose,
        submitted_otp=payload.otp,
    )

    if not verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP.",
        )

    return OTPVerifyResponse(
        verified=True,
        message="Mobile number verified successfully.",
    )
