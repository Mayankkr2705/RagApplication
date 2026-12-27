"""Authentication routes: register, login, current user."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from .. import auth, db
from ..schemas import AuthResponse, LoginRequest, RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest) -> dict[str, Any]:
    existing = db.get_user_by_email(payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    password_hash = auth.hash_password(payload.password)
    user = db.create_user(name=payload.name, email=payload.email, password_hash=password_hash)
    token = auth.create_access_token(user_id=user["id"], email=user["email"])
    return {"token": token, "user": user}


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest) -> dict[str, Any]:
    record = db.get_user_by_email(payload.email)
    if not record or not auth.verify_password(payload.password, record["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user = {
        "id": record["id"],
        "name": record["name"],
        "email": record["email"],
        "created_at": record["created_at"],
    }
    token = auth.create_access_token(user_id=user["id"], email=user["email"])
    return {"token": token, "user": user}


@router.get("/me")
def me(current_user: dict[str, Any] = Depends(auth.get_current_user)) -> dict[str, Any]:
    return {"user": current_user}
