
from uuid import uuid4

import jwt
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.main import app
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)
from app.models import User


@pytest.fixture(scope="module")
def test_engine():
    from sqlalchemy.engine import make_url

    url = make_url(settings.DATABASE_URL).set(
        database="twiggy_genie_test"
    )

    engine = create_engine(url)

    assert engine.url.database == "twiggy_genie_test"

    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


@pytest.fixture
def client(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    TestSession = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )

    def override_get_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = (
        override_get_db
    )

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        transaction.rollback()
        connection.close()


@pytest.fixture
def user_data():
    return {
        "name": "Test User",
        "email": f"{uuid4().hex}@example.com",
        "password": "TestPassword@123",
        "city": "Delhi",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 500,
    }


def register(client, data):
    return client.post(
        "/api/auth/register",
        json=data,
    )


def auth_headers(token):
    return {
        "Authorization": f"Bearer {token}"
    }


def test_password_hashing():
    password = "TestPassword@123"
    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong", hashed)


def test_jwt_roundtrip():
    user_id = uuid4()
    token = create_access_token(user_id)

    assert decode_access_token(token) == user_id


def test_invalid_jwt():
    assert decode_access_token("invalid") is None


def test_expired_jwt():
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iat": 1,
            "exp": 2,
            "iss": "twiggy-genie",
            "aud": "twiggy-api",
            "type": "access",
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None


def test_register_user(client, user_data):
    response = register(client, user_data)

    assert response.status_code == 201
    body = response.json()

    assert "access_token" in body
    assert body["user"]["email"] == user_data["email"]
    assert "password" not in body["user"]
    assert "hashed_password" not in body["user"]


def test_duplicate_email(client, user_data):
    assert register(client, user_data).status_code == 201
    assert register(client, user_data).status_code == 409


def test_login(client, user_data):
    register(client, user_data)

    response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": user_data["password"],
        },
    )

    assert response.status_code == 200
    assert "access_token" in response.json()


def test_wrong_password(client, user_data):
    register(client, user_data)

    response = client.post(
        "/api/auth/login",
        json={
            "email": user_data["email"],
            "password": "wrongpassword",
        },
    )

    assert response.status_code == 401


def test_profile_without_token(client):
    response = client.get("/api/users/me")
    assert response.status_code == 401


def test_profile_invalid_token(client):
    response = client.get(
        "/api/users/me",
        headers=auth_headers("invalid"),
    )

    assert response.status_code == 401


def test_get_profile(client, user_data):
    token = register(
        client, user_data
    ).json()["access_token"]

    response = client.get(
        "/api/users/me",
        headers=auth_headers(token),
    )

    assert response.status_code == 200
    assert response.json()["diet"] == "veg"


def test_update_profile(client, user_data):
    token = register(
        client, user_data
    ).json()["access_token"]

    response = client.put(
        "/api/users/me",
        headers=auth_headers(token),
        json={
            "name": "Updated User",
            "diet": "jain",
            "allergens": ["dairy"],
            "default_budget": 400,
        },
    )

    assert response.status_code == 200
    assert response.json()["diet"] == "jain"
    assert response.json()["default_budget"] == 400


def test_invalid_email(client, user_data):
    user_data["email"] = "invalid-email"
    assert register(client, user_data).status_code == 422


def test_short_password(client, user_data):
    user_data["password"] = "123"
    assert register(client, user_data).status_code == 422


def test_invalid_budget(client, user_data):
    user_data["default_budget"] = 2500
    assert register(client, user_data).status_code == 422


def test_negative_budget(client, user_data):
    user_data["default_budget"] = -100
    assert register(client, user_data).status_code == 422


def test_invalid_diet(client, user_data):
    user_data["diet"] = "invalid"
    assert register(client, user_data).status_code == 422


def test_invalid_coordinates(client, user_data):
    user_data["lat"] = 200
    user_data["lng"] = 77

    assert register(client, user_data).status_code == 422


def test_incomplete_coordinates(client, user_data):
    user_data["lat"] = 28.6

    assert register(client, user_data).status_code == 422


def test_allergen_normalization(client, user_data):
    user_data["allergens"] = [
        "Peanut",
        "peanuts",
        "DAIRY",
    ]

    response = register(client, user_data)

    assert response.status_code == 201
    assert response.json()["user"]["allergens"] == [
        "dairy",
        "peanut",
    ]


def test_user_isolation(client, user_data):
    first = register(client, user_data).json()

    user_data["email"] = "second@example.com"
    user_data["name"] = "Second User"

    second = register(client, user_data).json()

    first_profile = client.get(
        "/api/users/me",
        headers=auth_headers(first["access_token"]),
    ).json()

    second_profile = client.get(
        "/api/users/me",
        headers=auth_headers(second["access_token"]),
    ).json()

    assert first_profile["id"] != second_profile["id"]
    assert first_profile["name"] == "Test User"
    assert second_profile["name"] == "Second User"


def test_test_token_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "ENABLE_TEST_TOKEN_ENDPOINT",
        True,
    )

    response = client.post(
        "/api/auth/test-token",
        json={
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 300,
        },
    )

    assert response.status_code == 200

    token = response.json()["token"]

    profile = client.get(
        "/api/users/me",
        headers=auth_headers(token),
    )

    assert profile.status_code == 200
    assert profile.json()["default_budget"] == 300


def test_test_token_disabled(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "ENABLE_TEST_TOKEN_ENDPOINT",
        False,
    )

    response = client.post(
        "/api/auth/test-token",
        json={},
    )

    assert response.status_code == 404
