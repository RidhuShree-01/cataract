from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from auth import get_current_doctor
from database import get_db
from models import Doctor, Examination, Patient
from schemas import ExaminationPublic, PatientCreate, PatientDetail, PatientPublic

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientPublic, status_code=201)
def create_patient(
    payload: PatientCreate,
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    patient = Patient(doctor_id=doctor.id, **payload.model_dump())
    db.add(patient)
    try:
        db.commit()
        db.refresh(patient)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A patient with this ID already exists in your records.") from None
    return patient


@router.get("", response_model=list[PatientPublic])
def list_patients(
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Patient)
        .where(Patient.doctor_id == doctor.id)
        .order_by(Patient.created_at.desc())
        .limit(500)
    ).all()


@router.get("/{patient_id}", response_model=PatientDetail)
def get_patient(
    patient_id: str,
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient)
        .where(Patient.doctor_id == doctor.id, Patient.patient_id == patient_id)
        .options(selectinload(Patient.examinations).selectinload(Examination.prediction_result))
    )
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient record not found.")
    examinations = [
        ExaminationPublic(
            id=exam.id,
            patient_id=patient.patient_id,
            patient_name=patient.name,
            examination_date=exam.created_at,
            observations=exam.observations,
            prediction=exam.prediction_result.prediction if exam.prediction_result else None,
            confidence=exam.prediction_result.confidence if exam.prediction_result else None,
            model_version=exam.prediction_result.model_version if exam.prediction_result else None,
            severity=exam.prediction_result.severity if exam.prediction_result else None,
        )
        for exam in sorted(patient.examinations, key=lambda item: item.created_at, reverse=True)
    ]
    return PatientDetail(
        id=patient.id,
        patient_id=patient.patient_id,
        name=patient.name,
        age=patient.age,
        gender=patient.gender,
        created_at=patient.created_at,
        medical_history=patient.medical_history,
        examinations=examinations,
    )
