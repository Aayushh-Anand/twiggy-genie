
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

from app.schemas.user import (
    UserProfile,
    UserResponse,
)


class UserRegister(UserProfile):
    name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr = Field(max_length=255)

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    @field_validator("password", mode="before")
    @classmethod
    def validate_password(cls, value):
        if isinstance(value, str):
            if value != value.strip():
                raise ValueError(
                    "Password cannot start or end with whitespace"
                )

        return value


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=255)

    password: str = Field(
        min_length=1,
        max_length=128,
    )


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class TestTokenRequest(UserProfile):
    pass


class TestTokenResponse(BaseModel):
    token: str
