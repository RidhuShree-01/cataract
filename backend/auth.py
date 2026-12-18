import os
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from database import get_db
from models import Doctor

password_hasher = PasswordHasher()
bearer_scheme = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(doctor: Doctor) -> str:
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret or len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must be configured with at least 32 characters.")
    expires = datetime.now(timezone.utc) + timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "30")))
    return jwt.encode(
        {"sub": str(doctor.id), "role": doctor.role, "exp": expires},
        secret,
        algorithm=ALGORITHM,
    )


def get_current_doctor(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Doctor:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    secret = os.getenv("JWT_SECRET_KEY")
    if not credentials or credentials.scheme.lower() != "bearer" or not secret or len(secret) < 32:
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, secret, algorithms=[ALGORITHM])
        subject = payload.get("sub")
        if payload.get("role") != "doctor" or not subject:
            raise unauthorized
        doctor_id = int(subject)
    except (JWTError, ValueError):
        raise unauthorized from None
    doctor = db.get(Doctor, doctor_id)
    if doctor is None or doctor.role != "doctor":
        raise unauthorized
    return doctor
