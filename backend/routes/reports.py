from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from auth import get_current_doctor
from database import get_db
from models import Doctor, Examination

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{examination_id}")
def download_report(
    examination_id: int,
    doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    exam = db.scalar(
        select(Examination)
        .where(Examination.id == examination_id, Examination.doctor_id == doctor.id)
        .options(joinedload(Examination.patient), joinedload(Examination.prediction_result))
    )
    if exam is None or exam.prediction_result is None:
        raise HTTPException(status_code=404, detail="Examination report not found.")
    image_path = exam.image_path
    if not image_path or not Path(image_path).is_file():
        raise HTTPException(status_code=404, detail="The examination image is no longer available.")

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title="CataractAI Examination Report",
    )
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#17485a")
    styles["Heading2"].textColor = colors.HexColor("#257f83")
    result = exam.prediction_result
    patient = exam.patient
    story = [
        Paragraph("CataractAI Examination Report", styles["Title"]),
        Paragraph("AI-assisted clinical decision support · Not a diagnosis", styles["Normal"]),
        Spacer(1, 16),
        Paragraph("Patient and examination", styles["Heading2"]),
    ]
    details = [
        ["Patient ID", escape(patient.patient_id), "Examination ID", str(exam.id)],
        ["Patient name", escape(patient.name), "Age / gender", f"{patient.age} / {escape(patient.gender)}"],
        ["Examination date", exam.created_at.strftime("%Y-%m-%d %H:%M UTC"), "Doctor", escape(doctor.name)],
    ]
    table = Table(details, colWidths=[1.05 * inch, 2.35 * inch, 1.15 * inch, 2.05 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0f6f7")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f0f6f7")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#334d5b")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce7ea")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([table, Spacer(1, 15), Paragraph("Model output", styles["Heading2"])])
    story.extend([
        Paragraph(f"Classification: <b>{escape(result.prediction)}</b>", styles["Normal"]),
        Paragraph(f"Confidence: {result.confidence * 100:.1f}%", styles["Normal"]),
        Paragraph(f"Model version: {escape(result.model_version)}", styles["Normal"]),
    ])
    if result.severity:
        story.append(Paragraph(f"Severity: {escape(result.severity)}", styles["Normal"]))
    story.extend([Spacer(1, 12), Paragraph("Uploaded eye image", styles["Heading2"])])
    report_image = Image(image_path, width=3.0 * inch, height=2.2 * inch, kind="proportional")
    story.extend([report_image, Spacer(1, 10), Paragraph("Doctor's observations", styles["Heading2"])])
    story.append(Paragraph(escape(exam.observations or "No observations recorded."), styles["Normal"]))
    story.extend([
        Spacer(1, 18),
        Paragraph(
            "This AI-generated classification is decision-support information only. "
            "It is not a diagnosis and must be interpreted by a qualified clinician "
            "alongside a complete clinical examination.",
            styles["Italic"],
        ),
    ])
    document.build(story)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="cataractai-report-{exam.id}.pdf"'},
    )
