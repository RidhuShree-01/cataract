# CataractAI

CataractAI is an ophthalmology-focused clinical decision-support application. It contains a responsive browser frontend and a FastAPI backend with doctor authentication, per-doctor patient records, examination history, private image storage, PDF reports, and a MobileNetV2 training/inference pipeline.

## Important status and clinical limitations

- **No trained cataract model or dataset is included.** The API deliberately returns HTTP 503 for analysis until a compatible trained model and class metadata have been installed. It never substitutes a mock or random prediction.
- The supplied training script is a research starting point, not clinical validation. It creates patient-disjoint training, validation, and held-out test sets and records test metrics. Independent clinical validation, calibration, regulatory/privacy review, and workflow verification are still required before clinical use.
- Severity is not implemented and is never inferred by this project.
- This is a local development foundation, not a production-ready medical-record system. Before production, add HTTPS, clinician identity verification/invite-only enrollment, database migrations, managed key storage/rotation, backup and retention policies, audit logging, rate limiting, deployment hardening, and applicable healthcare/privacy compliance review.

## Project structure

```text
cataract/
├── frontend/
│   ├── index.html              # Authentication, dashboard, patients, examinations, analysis
│   ├── styles.css              # Responsive medical interface
│   └── app.js                  # REST client, UI behavior, upload validation/preview
├── backend/
│   ├── main.py                 # FastAPI app, CORS, startup, routers
│   ├── database.py             # SQLAlchemy engine/session
│   ├── models.py               # doctors, patients, examinations, prediction_results
│   ├── schemas.py              # Validated API request/response models
│   ├── auth.py                 # Argon2 password hashing and JWT authentication
│   ├── routes/                 # Authentication, patients, prediction, history, reports
│   ├── services/               # Image validation/private storage and model inference
│   └── ai_model/
│       ├── train.py            # Patient-separated MobileNetV2 training/evaluation
│       ├── predict.py          # Inference entry point
│       └── preprocess.py       # Image preprocessing
├── dataset/README.md           # Dataset manifest and patient grouping contract
├── model/                      # Created by training; no model is bundled
├── .env.example
└── requirements.txt
```

## Setup on Windows

Install MySQL Server first. Open a MySQL client as an administrator and create a local database/user (change the example password):

```sql
CREATE DATABASE cataractai CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'cataract_user'@'localhost' IDENTIFIED BY 'replace_with_a_long_unique_password';
GRANT ALL PRIVILEGES ON cataractai.* TO 'cataract_user'@'localhost';
```

From PowerShell:

```powershell
cd C:\Users\DELL\Desktop\cataract
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example backend\.env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the printed random value into `JWT_SECRET_KEY` in `backend\.env`. Set `DATABASE_URL` there to the MySQL password you created. Do not commit `backend\.env`.

Recent TensorFlow releases do not support native Windows for training/inference. The Windows dependency list therefore omits TensorFlow on Windows; use WSL2 (Ubuntu) for the AI-enabled backend and training. The API can run on Windows without a model, but `/predict` will explicitly return 503 until inference is configured. For WSL2, create a Linux virtual environment and install the same `requirements.txt` there; TensorFlow is included on Linux.

## Start the application

Run the API from a PowerShell terminal with the virtual environment active:

```powershell
cd C:\Users\DELL\Desktop\cataract\backend
uvicorn main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

Run the static frontend from a second terminal:

```powershell
cd C:\Users\DELL\Desktop\cataract
py -m http.server 5500 --directory frontend
```

Open `http://127.0.0.1:5500`. The API is at `http://127.0.0.1:8000`; interactive API documentation is at `http://127.0.0.1:8000/docs`. CORS allows the two localhost frontend origins by default. Change `CORS_ORIGINS` in `backend\.env` for a different development origin.

The database schema is created on first API startup. `create_all` is for this initial local project only; use a migration tool such as Alembic before evolving a deployed schema. The static frontend currently loads Tailwind CSS, Lucide icons, and fonts from CDNs for development; bundle and self-host these assets for production.

## Train a model (only after acquiring an appropriate dataset)

Review the data requirements in [dataset/README.md](dataset/README.md). Place a manifest at `dataset/manifest.csv`; it must have `image_path,label,patient_id`, both `normal` and `cataract` labels, and stable patient grouping keys. Keep source patient identifiers out of the manifest. The model weights and evaluation outputs are generated locally and are not committed.

On Linux/WSL2, from the project root and with the AI-enabled environment active:

```bash
python backend/ai_model/train.py --manifest dataset/manifest.csv --output model --epochs 15
```

The script saves `model/cataract_mobilenetv2.keras`, `model/classes.json`, and `model/evaluation.json`. It refuses patient overlap across splits or missing labels in a split. The test metrics are not a claim of clinical performance; review dataset quality, class balance, subgroup performance, calibration, and independent validation before any clinical use. Restart the API after installing the model.

## API routes

- `POST /register`, `POST /login`, `GET /doctors/me`
- `POST /patients`, `GET /patients`, `GET /patients/{patient_id}`
- `POST /predict` (multipart: `image`, `patient_id`, optional `observations`)
- `GET /examinations`, `GET /examinations/{id}`
- `GET /reports/{id}` (PDF)
- `GET /health`

JWT bearer authentication is required for patient, inference, examination, and report routes. Doctors can access only their own records. Passwords are Argon2-hashed. Uploaded files are constrained by extension, content decode, dimensions, and a 10 MB limit; stored images are re-encoded to strip metadata, use random names, remain in private local storage, and are not exposed as static assets. SQLAlchemy parameter logging is hidden, and the documented Uvicorn command disables access logs to avoid recording patient IDs from request paths. AI-generated classifications and model confidence are saved only after successful inference. Confidence is a model score and should not be interpreted as a clinically calibrated probability.

## Frontend behavior

The frontend does not contain sample patient records or fake outputs. It sends requests to the REST API, keeps the short-lived bearer token in `sessionStorage` for the current tab, and holds loaded patient data only in page memory. It accepts JPG/JPEG/PNG files up to 10 MB and previews them locally before upload. A failed/unavailable inference request shows an error rather than a prediction.
