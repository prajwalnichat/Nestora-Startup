
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
DB_PATH = ROOT_DIR / "nestora.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
IMAGES_DIR = BASE_DIR / "static" / "images"
REPORTS_DIR = BASE_DIR / "static" / "reports"

SECRET_KEY = os.environ.get("NESTORA_SECRET_KEY", "nestora-prop-shield-dev-secret-2026-key")
SESSION_COOKIE_NAME = "nestora_session"

BRAND_NAME = "Nestora"
BRAND_TAGLINE = "Your Property, Our Responsibility."
BRAND_SUBTITLE = "Rent, Design, Inspect and Maintain Your Property – All Under One Roof."
SUPPORT_PHONE = "+91 80 4568 9200"
SUPPORT_WHATSAPP = "918045689200"
SUPPORT_EMAIL = "care@nestora.in"
OFFICE_ADDRESS = "100 Feet Road, Indiranagar, Bengaluru 560038"

for d in (UPLOAD_DIR, IMAGES_DIR, REPORTS_DIR):
    d.mkdir(parents=True, exist_ok=True)
