# Nestora — Complete Property Management & Home Services Platform (Python + FastAPI)

> **Your Property, Our Responsibility.**
> *Rent, Design, Inspect and Maintain Your Property – All Under One Roof.*

## Tech Stack
- **Backend:** Python 3.11 + FastAPI + Jinja2 + SQLite (`nestora.db`)
- **PDF Engine:** ReportLab (`GET /reports/{id}/pdf` generates downloadable Property Health Reports with optical & thermal captures)
- **Authentication:** Signed HTTP-only cookies (`itsdangerous`) + PBKDF2-SHA256 password hashing
- **Frontend:** Responsive custom CSS design system (Navy `#0F2544` & Teal `#0D9488`) + interactive vanilla JS (Before/After slider, 2D/3D switcher, Interior Budget Estimator, Favourite toggles, Dashboard tabs)

## Quick Start

```powershell
# Install dependencies (if not already installed)
pip install -r requirements.txt

# Start the FastAPI server
python -m uvicorn app.main:app --reload --port 8000
```

Then open **http://127.0.0.1:8000** in your browser.

## Demo Accounts (or use One-Click Demo Login on `/login`)
- **Customer / Tenant:** `customer@nestora.in` / `demo123`
- **Property Owner:** `owner@nestora.in` / `demo123`
- **Admin Operations:** `admin@nestora.in` / `admin123`

## Run Automated Tests
```powershell
python -m pytest -v
```
