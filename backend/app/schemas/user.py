"""
schemas/user.py

Pydantic v2 schemas for User request/response contracts.

Separation of concerns:
  UserCreate     — registration input (includes password)
  UserUpdate     — profile update input (no password field)
  PasswordChange — dedicated schema for password change flow
  UserResponse   — safe public representation (no hashed_password)
  UserInDB       — internal representation used by services only
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from app.schemas.validators import validate_timezone


class UserBase(BaseModel):
    """Shared fields between create and update schemas."""
    full_name: str = Field(
        ...,
        min_length=2,
        max_length=150,
        examples=["Jane Doe"],
    )
    timezone: str = Field(
        default="UTC",
        max_length=60,
        examples=["America/New_York", "UTC", "Asia/Kolkata"],
    )

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str) -> str:
        return validate_timezone(v)


class UserCreate(UserBase):
    """
    Registration request body.
    Password is validated here and never stored — only the hash is persisted.
    """
    email: EmailStr = Field(..., examples=["jane@example.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["Secure@123"])

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        from app.schemas.validators import validate_password_strength
        return validate_password_strength(v)


class UserUpdate(BaseModel):
    """
    Profile update request body.
    All fields are optional — PATCH semantics.
    """
    full_name: str | None = Field(
        default=None, min_length=2, max_length=150, examples=["Jane Smith"]
    )
    timezone: str | None = Field(
        default=None, max_length=60, examples=["Europe/London"]
    )

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, v: str | None) -> str | None:
        return " ".join(v.split()) if v else None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str | None) -> str | None:
        return validate_timezone(v) if v else None


class PasswordChange(BaseModel):
    """Dedicated schema for the change-password endpoint."""
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        from app.schemas.validators import validate_password_strength
        return validate_password_strength(v)

    @model_validator(mode="after")
    def passwords_must_match(self) -> PasswordChange:
        if self.new_password != self.confirm_password:
            raise ValueError("new_password and confirm_password do not match.")
        return self


class UserResponse(BaseModel):
    """
    Safe public representation of a user.
    hashed_password is NEVER included here.
    """
    model_config = {"from_attributes": True}

    id: str
    full_name: str
    email: str
    is_active: bool
    is_verified: bool
    timezone: str
    created_at: datetime
    updated_at: datetime


class UserInDB(UserResponse):
    """
    Internal representation used only within the service layer.
    Never serialized to an API response.
    """
    hashed_password: str
