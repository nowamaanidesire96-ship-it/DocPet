# DocPet

DocPet is a livestock-health support application for cattle, goats and donkeys. It provides symptom-based guidance, photo-assisted assessments, user accounts and herd records.

## Repository layout

- `backend/` — FastAPI service, database access, authentication and photo-assessment endpoint.
- `backend/static/index.html` — browser interface served by the API.
- `mobile/` — phone-oriented interface source supplied in the phone archive.

The phone archive currently contains the same browser interface and a backend entry point, not a native Android project or APK. The shared web interface is retained in `mobile/` so Android packaging can be added as a separate step without duplicating the server implementation.

## Run locally

```bash
cd backend
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-key"  # required for photo assessment only
uvicorn main:app --reload
```

Open http://localhost:8000.

## Configuration

- `DATABASE_URL` — SQLAlchemy database URL; defaults to local SQLite.
- `ANTHROPIC_API_KEY` — required for photo assessments.
- `MODEL` — optional model override.
- `DAILY_PHOTOS` — daily photo-assessment limit per account (default: 10).
- `PORT` — HTTP port (default: 8000).

## Docker

Build from the backend directory:

```bash
docker build -t docpet .
docker run --rm -p 8000:8000 -e ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" docpet
```

For production, configure a persistent PostgreSQL database, HTTPS, secret management, backups, monitoring, account verification and password-reset workflows. Have a qualified veterinarian review all disease guidance before public use. Photo outputs are decision support, not veterinary diagnoses.

## Deploy to Vercel

The uploaded project is a Python FastAPI application (not a Go app). The Vercel
entry point and rewrite configuration are included at the repository root.
Import this repository in Vercel and deploy from the project root; Vercel will
install dependencies from `requirements.txt`.

Before the first deployment, add these environment variables in the Vercel
project settings:

- `DATABASE_URL` — a persistent PostgreSQL connection URL. Do not use the
  default SQLite database in serverless production because its filesystem is
  temporary.
- `ANTHROPIC_API_KEY` — optional; required only for photo assessments.

Redeploy after adding or changing environment variables. The symptom guidance
and account/animal record features require the database; photo assessments also
require the Anthropic key. Never commit either value to GitHub.

## Current limitations

- The supplied phone archive is a responsive web interface, not a native Android Studio project.
- The current backend does not yet implement password reset or email verification.
- Production security, privacy, clinical validation and offline synchronization need further work before deployment to real farmers.
