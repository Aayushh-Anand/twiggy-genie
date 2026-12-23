
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token

from app.schemas.auth import (
    UserRegister,
    UserLogin,
    TokenResponse,
    TestTokenRequest,
    TestTokenResponse,
)

from app.services.auth_service import (
    DuplicateEmailError,
    register_user,
    authenticate_user,
    create_test_user,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserRegister,
    db: Session = Depends(get_db),
):
    try:
        user = register_user(db, data)

    except DuplicateEmailError:
        raise HTTPException(
            status_code=409,
            detail="Email already registered",
        )

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": user,
    }


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    data: UserLogin,
    db: Session = Depends(get_db),
):
    user = authenticate_user(
        db,
        str(data.email),
        data.password,
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": user,
    }


@router.post(
    "/test-token",
    response_model=TestTokenResponse,
)
def test_token(
    profile: TestTokenRequest,
    db: Session = Depends(get_db),
):
    if not settings.ENABLE_TEST_TOKEN_ENDPOINT:
        raise HTTPException(
            status_code=404,
            detail="Not found",
        )

    user = create_test_user(db, profile)

    return {
        "token": create_access_token(user.id)
    }
