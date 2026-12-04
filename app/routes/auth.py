from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, unauthorized
from app.db.database import get_session
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import DUMMY_HASH, create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, session: Session = Depends(get_session, scope="function")) -> TokenResponse:
    user = session.scalar(select(UserRow).where(UserRow.username == payload.username))
    valid = verify_password(payload.password.get_secret_value(), user.hashed_password if user else DUMMY_HASH)
    if not valid or user is None or not user.is_active:
        raise unauthorized()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserResponse)
def profile(user: UserRow = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)
