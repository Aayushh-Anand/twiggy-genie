
import secrets
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas.auth import UserRegister
from app.schemas.user import UserProfile


class DuplicateEmailError(Exception):
    pass


# Used to reduce timing differences for unknown emails.
DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(32)
)


def get_user_by_email(
    db: Session,
    email: str,
) -> User | None:
    return db.scalar(
        select(User).where(
            User.email == email.strip().lower()
        )
    )


def register_user(
    db: Session,
    data: UserRegister,
) -> User:
    email = str(data.email).lower()

    if get_user_by_email(db, email):
        raise DuplicateEmailError()

    user_data = data.model_dump(
        exclude={"password", "email"}
    )

    user = User(
        **user_data,
        email=email,
        hashed_password=hash_password(
            data.password
        ),
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        if get_user_by_email(db, email):
            raise DuplicateEmailError()

        raise

    db.refresh(user)

    return user


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> User | None:
    user = get_user_by_email(db, email)

    stored_hash = (
        user.hashed_password
        if user
        else DUMMY_PASSWORD_HASH
    )

    valid_password = verify_password(
        password,
        stored_hash,
    )

    if not user or not valid_password:
        return None

    if not user.is_active:
        return None

    return user


def create_test_user(
    db: Session,
    profile: UserProfile,
) -> User:
    user = User(
        name="Evaluator User",
        email=f"eval-{uuid4().hex}@example.com",
        hashed_password=hash_password(
            secrets.token_urlsafe(32)
        ),
        **profile.model_dump(),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user
