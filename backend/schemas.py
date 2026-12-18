from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DoctorRegister(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class DoctorLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class DoctorPublic(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str

    model_config = ConfigDict(from_attributes=True)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    doctor: DoctorPublic


class PatientCreate(BaseModel):
    patient_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    age: int = Field(ge=0, le=120)
    gender: Literal["female", "male", "other", "prefer_not_to_say"]
    medical_history: str | None = Field(default=None, max_length=2000)


class PatientPublic(BaseModel):
    id: int
    patient_id: str
    name: str
    age: int
    gender: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PatientDetail(PatientPublic):
    medical_history: str | None
    examinations: list["ExaminationPublic"] = Field(default_factory=list)


class ExaminationPublic(BaseModel):
    id: int
    patient_id: str
    patient_name: str
    examination_date: datetime
    observations: str | None
    prediction: str | None = None
    confidence: float | None = None
    model_version: str | None = None
    severity: str | None = None


class PredictionResponse(ExaminationPublic):
    pass


PatientDetail.model_rebuild()
