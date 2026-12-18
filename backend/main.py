from contextlib import asynccontextmanager
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).resolve().parent / ".env")

from database import Base, engine  # noqa: E402
from routes.auth import router as auth_router  # noqa: E402
from routes.examinations import router as examinations_router  # noqa: E402
from routes.patients import router as patients_router  # noqa: E402
from routes.predictions import router as predictions_router  # noqa: E402
from routes.reports import router as reports_router  # noqa: E402
import models  # noqa: E402,F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret or len(secret) < 32 or secret.startswith("replace_with_"):
        raise RuntimeError("Set JWT_SECRET_KEY to a random value of at least 32 characters in backend/.env.")
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="CataractAI API",
    description="Authenticated clinical record and cataract image decision-support API.",
    version="0.1.0",
    lifespan=lifespan,
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router)
app.include_router(patients_router)
app.include_router(predictions_router)
app.include_router(examinations_router)
app.include_router(reports_router)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
