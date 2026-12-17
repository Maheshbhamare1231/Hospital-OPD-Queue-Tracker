
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    StaffLoginRequest,
    StaffLoginResponse,
    StaffUserResponse,
)
from app.services.auth_service import authenticate_staff


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Staff Authentication"],
)


@router.post(
    "/login",
    response_model=StaffLoginResponse,
)
def staff_login(
    payload: StaffLoginRequest,
    db: Session = Depends(get_db),
):

    user = authenticate_staff(
        db=db,
        email=str(payload.email),
        password=payload.password,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(str(user.id))

    return StaffLoginResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user,
    )


@router.get(
    "/me",
    response_model=StaffUserResponse,
)
def get_staff_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user
