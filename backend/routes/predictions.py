from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_doctor
from database import get_db
from models import Doctor, Examination, Patient, PredictionResult
from schemas import PredictionResponse
from services.images import ImageValidationError, save_private_image, validate_image
from services.inference import ModelUnavailableError, predict_image

router = APIRouter(tags=["inference"])
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@router.post("/predict", response_model=PredictionResponse)
async def predict(
    patient_id: str = Form(..., min_length=1, max_length=64),
    observations: str = Form(default="", max_length=2000),
    image: UploadFile = File(...),
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient).where(
            Patient.doctor_id == doctor.id,
            Patient.patient_id == patient_id,
        )
    )
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    content = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 10 MB or smaller.")
    try:
        validate_image(image.filename or "", content)
    except ImageValidationError as error:
        raise HTTPException(status_code=415, detail=str(error)) from None

    try:
        result = predict_image(content)
    except ModelUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None

    stored_path = save_private_image(content, image.filename or "")
    examination = Examination(
        doctor_id=doctor.id,
        patient_db_id=patient.id,
        image_path=str(stored_path),
        observations=observations.strip() or None,
    )
    examination.prediction_result = PredictionResult(
        prediction=result["prediction"],
        confidence=result["confidence"],
        model_version=result["model_version"],
        severity=None,
    )
    try:
        db.add(examination)
        db.commit()
        db.refresh(examination)
        db.refresh(examination.prediction_result)
    except Exception:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise

    return PredictionResponse(
        id=examination.id,
        examination_id=examination.id,
        patient_id=patient.patient_id,
        patient_name=patient.name,
        examination_date=examination.created_at,
        observations=examination.observations,
        prediction=examination.prediction_result.prediction,
        confidence=examination.prediction_result.confidence,
        model_version=examination.prediction_result.model_version,
        severity=None,
    )
