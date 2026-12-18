from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import create_access_token, get_current_doctor, hash_password, verify_password
from database import get_db
from models import Doctor
from schemas import AuthResponse, DoctorLogin, DoctorPublic, DoctorRegister

router = APIRouter(tags=["authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: DoctorRegister, db: Session = Depends(get_db)):
    email = payload.email.lower()
    doctor = Doctor(name=payload.name.strip(), email=email, password_hash=hash_password(payload.password))
    db.add(doctor)
    try:
        db.commit()
        db.refresh(doctor)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from None
    return AuthResponse(access_token=create_access_token(doctor), doctor=DoctorPublic.model_validate(doctor))


@router.post("/login", response_model=AuthResponse)
def login(payload: DoctorLogin, db: Session = Depends(get_db)):
    doctor = db.scalar(select(Doctor).where(Doctor.email == payload.email.lower()))
    if doctor is None or not verify_password(payload.password, doctor.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return AuthResponse(access_token=create_access_token(doctor), doctor=DoctorPublic.model_validate(doctor))


@router.get("/doctors/me", response_model=DoctorPublic)
def get_profile(doctor: Doctor = Depends(get_current_doctor)):
    return doctor
