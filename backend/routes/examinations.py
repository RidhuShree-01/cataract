from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from auth import get_current_doctor
from database import get_db
from models import Doctor, Examination, Patient
from schemas import ExaminationPublic

router = APIRouter(prefix="/examinations", tags=["examinations"])


def as_public(examination: Examination) -> ExaminationPublic:
    result = examination.prediction_result
    return ExaminationPublic(
        id=examination.id,
        patient_id=examination.patient.patient_id,
        patient_name=examination.patient.name,
        examination_date=examination.created_at,
        observations=examination.observations,
        prediction=result.prediction if result else None,
        confidence=result.confidence if result else None,
        model_version=result.model_version if result else None,
        severity=result.severity if result else None,
    )


@router.get("", response_model=list[ExaminationPublic])
def list_examinations(
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    examinations = db.scalars(
        select(Examination)
        .where(Examination.doctor_id == doctor.id)
        .options(joinedload(Examination.patient), joinedload(Examination.prediction_result))
        .order_by(Examination.created_at.desc())
        .limit(500)
    ).unique().all()
    return [as_public(exam) for exam in examinations]


@router.get("/{examination_id}", response_model=ExaminationPublic)
def get_examination(
    examination_id: int,
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    exam = db.scalar(
        select(Examination)
        .where(Examination.id == examination_id, Examination.doctor_id == doctor.id)
        .options(joinedload(Examination.patient), joinedload(Examination.prediction_result))
    )
    if exam is None:
        raise HTTPException(status_code=404, detail="Examination not found.")
    return as_public(exam)
