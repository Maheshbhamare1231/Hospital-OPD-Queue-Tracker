
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.otp_verification import OTPVerification
from app.models.enums import OTPPurpose


logger = logging.getLogger(__name__)

OTP_EXPIRY_MINUTES = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_DAILY_LIMIT = 5
OTP_MAX_ATTEMPTS = 5


class OTPRateLimitError(Exception):
    pass


def _hash_otp(phone: str, purpose: OTPPurpose, otp: str) -> str:
    message = f"{phone}:{purpose.value}:{otp}".encode("utf-8")
    secret = settings.OTP_SECRET.encode("utf-8")

    return hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()


def _send_otp(phone: str, otp: str) -> None:
    # Console delivery is strictly for local development.
    if (
        settings.APP_ENV != "development"
        or settings.OTP_DELIVERY_MODE != "console"
    ):
        raise RuntimeError("SMS provider is not configured.")

    logger.warning(
        "DEVELOPMENT OTP for phone ending %s: %s",
        phone[-4:],
        otp,
    )


def request_otp(
    db: Session,
    phone: str,
    purpose: OTPPurpose,
) -> None:
    now = datetime.now(timezone.utc)

    if (
        settings.APP_ENV != "development"
        or settings.OTP_DELIVERY_MODE != "console"
    ):
        raise RuntimeError("SMS provider is not configured.")

    recent_otp = db.scalar(
        select(OTPVerification)
        .where(
            OTPVerification.phone == phone,
            OTPVerification.purpose == purpose,
            OTPVerification.created_at
            >= now - timedelta(seconds=OTP_RESEND_COOLDOWN_SECONDS),
        )
        .order_by(OTPVerification.created_at.desc())
        .limit(1)
    )

    if recent_otp:
        raise OTPRateLimitError(
            "Please wait before requesting another OTP."
        )

    daily_count = db.scalar(
        select(func.count())
        .select_from(OTPVerification)
        .where(
            OTPVerification.phone == phone,
            OTPVerification.purpose == purpose,
            OTPVerification.created_at >= now - timedelta(days=1),
        )
    ) or 0

    if daily_count >= OTP_DAILY_LIMIT:
        raise OTPRateLimitError(
            "Daily OTP request limit reached."
        )

    otp = f"{secrets.randbelow(1_000_000):06d}"

    # Invalidate older unverified OTPs for this phone and purpose.
    db.query(OTPVerification).filter(
        OTPVerification.phone == phone,
        OTPVerification.purpose == purpose,
        OTPVerification.is_verified.is_(False),
    ).update(
        {
            OTPVerification.expires_at: now,
            OTPVerification.attempts: OTPVerification.max_attempts,
        },
        synchronize_session=False,
    )

    record = OTPVerification(
        phone=phone,
        otp_hash=_hash_otp(phone, purpose, otp),
        purpose=purpose,
        expires_at=now + timedelta(minutes=OTP_EXPIRY_MINUTES),
        attempts=0,
        max_attempts=OTP_MAX_ATTEMPTS,
    )

    try:
        db.add(record)
        db.commit()
        _send_otp(phone, otp)
    except Exception:
        db.rollback()
        raise


def verify_otp(
    db: Session,
    phone: str,
    purpose: OTPPurpose,
    submitted_otp: str,
) -> bool:
    now = datetime.now(timezone.utc)

    record = db.scalar(
        select(OTPVerification)
        .where(
            OTPVerification.phone == phone,
            OTPVerification.purpose == purpose,
            OTPVerification.is_verified.is_(False),
        )
        .order_by(OTPVerification.created_at.desc())
        .limit(1)
        .with_for_update()
    )

    if not record:
        return False

    # Handle expired OTPs and exhausted attempts.
    if (
        record.expires_at <= now
        or record.attempts >= record.max_attempts
    ):
        db.commit()
        return False

    record.attempts += 1

    expected_hash = _hash_otp(
        phone,
        purpose,
        submitted_otp,
    )

    if not hmac.compare_digest(record.otp_hash, expected_hash):
        db.commit()
        return False

    record.is_verified = True
    record.verified_at = now

    db.commit()
    return True
