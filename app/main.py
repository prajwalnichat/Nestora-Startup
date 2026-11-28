import json
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.auth import create_session_token, get_session_user_id, hash_password, verify_password
from app.config import (
    BASE_DIR,
    BRAND_NAME,
    BRAND_SUBTITLE,
    BRAND_TAGLINE,
    OFFICE_ADDRESS,
    SESSION_COOKIE_NAME,
    SUPPORT_EMAIL,
    SUPPORT_PHONE,
    SUPPORT_WHATSAPP,
    UPLOAD_DIR,
)
from app.database import get_db, init_db, row_to_dict, rows_to_list, seed_db
from app.pdf_generator import generate_inspection_pdf

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_db()
    yield


app = FastAPI(title=f"{BRAND_NAME} — Property Management & Home Services Platform", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    user_id = get_session_user_id(request)
    if not user_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, name, email, phone, role, city, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return row_to_dict(row)


def get_user_favorite_ids(user_id: Optional[int]) -> List[int]:
    if not user_id:
        return []
    with get_db() as conn:
        rows = conn.execute("SELECT property_id FROM favorites WHERE user_id = ?", (user_id,)).fetchall()
        return [r[0] for r in rows]


def base_context(request: Request, page_title: str = "", active_nav: str = "") -> Dict[str, Any]:
    user = get_current_user(request)
    fav_ids = get_user_favorite_ids(user["id"]) if user else []
    return {
        "request": request,
        "user": user,
        "fav_ids": fav_ids,
        "page_title": page_title or f"{BRAND_NAME} — {BRAND_TAGLINE}",
        "active_nav": active_nav,
        "brand_name": BRAND_NAME,
        "brand_tagline": BRAND_TAGLINE,
        "brand_subtitle": BRAND_SUBTITLE,
        "support_phone": SUPPORT_PHONE,
        "support_whatsapp": SUPPORT_WHATSAPP,
        "support_email": SUPPORT_EMAIL,
        "office_address": OFFICE_ADDRESS,
        "flash_msg": request.query_params.get("msg", ""),
        "flash_type": request.query_params.get("msg_type", "success"),
    }


async def save_uploaded_files(files: List[UploadFile], fallback: Optional[List[str]] = None) -> List[str]:
    saved_urls: List[str] = []
    for f in files:
        if not f or not f.filename:
            continue
        ext = Path(f.filename).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        fname = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}{ext}"
        dest = UPLOAD_DIR / fname
        content = await f.read()
        if content:
            dest.write_bytes(content)
            saved_urls.append(f"/static/uploads/{fname}")
    if not saved_urls and fallback:
        return fallback
    return saved_urls


def _redirect_with_msg(url: str, msg: str, msg_type: str = "success") -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    from urllib.parse import quote_plus
    return RedirectResponse(url=f"{url}{sep}msg={quote_plus(msg)}&msg_type={msg_type}", status_code=303)


# ---------------------------------------------------------------------------
# Public Pages
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    ctx = base_context(request, f"{BRAND_NAME} — {BRAND_TAGLINE}", "home")
    with get_db() as conn:
        featured = rows_to_list(
            conn.execute(
                "SELECT * FROM properties WHERE status = 'approved' ORDER BY is_featured DESC, views_count DESC LIMIT 6"
            ).fetchall()
        )
        cities = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT city FROM properties WHERE status = 'approved' ORDER BY city"
            ).fetchall()
        ]
        sample_report = row_to_dict(
            conn.execute("SELECT * FROM inspection_reports ORDER BY id ASC LIMIT 1").fetchone()
        )
    ctx.update({"featured_properties": featured, "cities": cities, "sample_report": sample_report})
    return templates.TemplateResponse(request, "pages/home.html", ctx)


@app.get("/rent", response_class=HTMLResponse)
def rent_page(
    request: Request,
    q: str = "",
    city: str = "",
    property_type: str = "",
    bhk: str = "",
    furnishing: str = "",
    max_rent: str = "",
    max_deposit: str = "",
    sort: str = "featured",
):
    ctx = base_context(request, f"Rent Verified Flats & Homes — {BRAND_NAME}", "rent")
    query = "SELECT p.*, u.name AS owner_name FROM properties p JOIN users u ON p.owner_id = u.id WHERE p.status = 'approved'"
    params: List[Any] = []

    if q.strip():
        like_q = f"%{q.strip()}%"
        query += " AND (p.title LIKE ? OR p.city LIKE ? OR p.locality LIKE ? OR p.address LIKE ?)"
        params.extend([like_q, like_q, like_q, like_q])
    if city.strip():
        query += " AND LOWER(p.city) = LOWER(?)"
        params.append(city.strip())
    if property_type.strip():
        query += " AND LOWER(p.property_type) = LOWER(?)"
        params.append(property_type.strip())
    if bhk.strip():
        if bhk.strip() == "4+":
            query += " AND p.bhk >= 4"
        elif bhk.strip().isdigit():
            query += " AND p.bhk = ?"
            params.append(int(bhk.strip()))
    if furnishing.strip():
        query += " AND LOWER(p.furnishing) = LOWER(?)"
        params.append(furnishing.strip())
    if max_rent.strip() and max_rent.strip().isdigit():
        query += " AND p.monthly_rent <= ?"
        params.append(int(max_rent.strip()))
    if max_deposit.strip() and max_deposit.strip().isdigit():
        query += " AND p.security_deposit <= ?"
        params.append(int(max_deposit.strip()))

    sort_map = {
        "featured": "p.is_featured DESC, p.views_count DESC",
        "rent_asc": "p.monthly_rent ASC",
        "rent_desc": "p.monthly_rent DESC",
        "newest": "p.id DESC",
    }
    query += f" ORDER BY {sort_map.get(sort, sort_map['featured'])}"

    with get_db() as conn:
        properties = rows_to_list(conn.execute(query, params).fetchall())
        cities = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT city FROM properties WHERE status = 'approved' ORDER BY city"
            ).fetchall()
        ]

    ctx.update({
        "properties": properties,
        "cities": cities,
        "filters": {
            "q": q,
            "city": city,
            "property_type": property_type,
            "bhk": bhk,
            "furnishing": furnishing,
            "max_rent": max_rent,
            "max_deposit": max_deposit,
            "sort": sort,
        },
        "properties_json": json.dumps([
            {
                "id": p["id"],
                "title": p["title"],
                "city": p["city"],
                "locality": p["locality"],
                "rent": p["monthly_rent"],
                "bhk": p["bhk"],
                "lat": p["latitude"],
                "lng": p["longitude"],
                "image": p["images"][0] if p["images"] else "/static/images/property-2bhk.png",
            }
            for p in properties
        ]),
    })
    return templates.TemplateResponse(request, "pages/rent.html", ctx)


@app.get("/properties/{property_id}", response_class=HTMLResponse)
def property_detail(request: Request, property_id: int):
    with get_db() as conn:
        prop = row_to_dict(
            conn.execute(
                """
                SELECT p.*, u.name AS owner_name, u.phone AS owner_phone, u.email AS owner_email
                FROM properties p JOIN users u ON p.owner_id = u.id
                WHERE p.id = ?
                """,
                (property_id,),
            ).fetchone()
        )
        if not prop:
            raise HTTPException(status_code=404, detail="Property not found")
        conn.execute("UPDATE properties SET views_count = views_count + 1 WHERE id = ?", (property_id,))
        linked_report = row_to_dict(
            conn.execute(
                "SELECT id, report_code, condition_score, overall_risk, inspection_date FROM inspection_reports WHERE property_id = ? ORDER BY id DESC LIMIT 1",
                (property_id,),
            ).fetchone()
        )
        similar = rows_to_list(
            conn.execute(
                "SELECT * FROM properties WHERE status = 'approved' AND id != ? ORDER BY (city = ?) DESC, is_featured DESC LIMIT 3",
                (property_id, prop["city"]),
            ).fetchall()
        )

    ctx = base_context(request, f"{prop['title']} — {BRAND_NAME}", "rent")
    ctx.update({"prop": prop, "linked_report": linked_report, "similar_properties": similar})
    return templates.TemplateResponse(request, "pages/property_detail.html", ctx)


@app.get("/list-property", response_class=HTMLResponse)
def list_property_page(request: Request):
    ctx = base_context(request, f"List Your Property — {BRAND_NAME}", "list-property")
    return templates.TemplateResponse(request, "pages/list_property.html", ctx)


@app.get("/interior-design", response_class=HTMLResponse)
def interior_design_page(request: Request):
    ctx = base_context(request, f"Interior Designing Services — {BRAND_NAME}", "interior")
    return templates.TemplateResponse(request, "pages/interior_design.html", ctx)


@app.get("/waterproofing", response_class=HTMLResponse)
def waterproofing_page(request: Request):
    ctx = base_context(request, f"Waterproofing & Leakage Solutions — {BRAND_NAME}", "waterproofing")
    return templates.TemplateResponse(request, "pages/waterproofing.html", ctx)


@app.get("/property-inspection", response_class=HTMLResponse)
def property_inspection_page(request: Request):
    ctx = base_context(request, f"Property Health Checkup & Thermal Inspection — {BRAND_NAME}", "inspection")
    with get_db() as conn:
        reports = rows_to_list(conn.execute("SELECT * FROM inspection_reports ORDER BY id ASC").fetchall())
    ctx.update({"sample_reports": reports, "featured_report": reports[0] if reports else None})
    return templates.TemplateResponse(request, "pages/property_inspection.html", ctx)


@app.get("/property-management", response_class=HTMLResponse)
def property_management_page(request: Request):
    ctx = base_context(request, f"Property Maintenance & Management — {BRAND_NAME}", "management")
    return templates.TemplateResponse(request, "pages/property_management.html", ctx)


@app.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request):
    ctx = base_context(request, f"Contact Us — {BRAND_NAME}", "contact")
    return templates.TemplateResponse(request, "pages/contact.html", ctx)


@app.get("/reports/{report_id}", response_class=HTMLResponse)
def view_inspection_report(request: Request, report_id: int):
    with get_db() as conn:
        report = row_to_dict(conn.execute("SELECT * FROM inspection_reports WHERE id = ?", (report_id,)).fetchone())
    if not report:
        raise HTTPException(status_code=404, detail="Inspection report not found")
    ctx = base_context(request, f"Property Health Report {report['report_code']} — {BRAND_NAME}", "inspection")
    ctx.update({"report": report})
    return templates.TemplateResponse(request, "pages/report_detail.html", ctx)


@app.get("/reports/{report_id}/pdf")
def download_inspection_report_pdf(report_id: int):
    with get_db() as conn:
        report = row_to_dict(conn.execute("SELECT * FROM inspection_reports WHERE id = ?", (report_id,)).fetchone())
    if not report:
        raise HTTPException(status_code=404, detail="Inspection report not found")
    pdf_bytes = generate_inspection_pdf(report)
    filename = f"{report['report_code']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/dashboard"):
    ctx = base_context(request, f"Sign In — {BRAND_NAME}", "")
    ctx["next_url"] = next
    return templates.TemplateResponse(request, "pages/login.html", ctx)


@app.post("/login")
def login_submit(
    email: str = Form(...),
    password: str = Form(...),
    next_url: str = Form("/dashboard"),
):
    with get_db() as conn:
        user = row_to_dict(conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email.strip(),)).fetchone())
    if not user or not verify_password(password, user["password_hash"]):
        return _redirect_with_msg("/login", "Invalid email or password. Try the demo sign-in buttons below.", "error")

    token = create_session_token(user["id"], user["role"])
    target = next_url if next_url.startswith("/") else f"/dashboard/{user['role']}"
    if target == "/dashboard":
        target = f"/dashboard/{user['role']}"
    resp = _redirect_with_msg(target, f"Welcome back, {user['name']}!")
    resp.set_cookie(SESSION_COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return resp


@app.post("/auth/demo-login")
def demo_login(role: str = Form(...)):
    email_map = {
        "customer": "customer@nestora.in",
        "owner": "owner@nestora.in",
        "admin": "admin@nestora.in",
    }
    target_email = email_map.get(role, "customer@nestora.in")
    with get_db() as conn:
        user = row_to_dict(conn.execute("SELECT * FROM users WHERE email = ?", (target_email,)).fetchone())
    if not user:
        return _redirect_with_msg("/login", "Demo account unavailable.", "error")
    token = create_session_token(user["id"], user["role"])
    resp = _redirect_with_msg(f"/dashboard/{user['role']}", f"Signed in as {user['name']} ({user['role'].title()})")
    resp.set_cookie(SESSION_COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return resp


@app.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request):
    ctx = base_context(request, f"Create Account — {BRAND_NAME}", "")
    return templates.TemplateResponse(request, "pages/signup.html", ctx)


@app.post("/signup")
def signup_submit(
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    city: str = Form("Bengaluru"),
    role: str = Form("customer"),
    password: str = Form(...),
):
    safe_role = role if role in {"customer", "owner"} else "customer"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email.strip(),)).fetchone()
        if existing:
            return _redirect_with_msg("/signup", "An account with this email already exists. Please sign in.", "error")
        cur = conn.execute(
            "INSERT INTO users (name, email, phone, password_hash, role, city, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name.strip(), email.strip().lower(), phone.strip(), hash_password(password), safe_role, city.strip(), now),
        )
        new_id = cur.lastrowid

    token = create_session_token(new_id, safe_role)
    resp = _redirect_with_msg(f"/dashboard/{safe_role}", f"Account created! Welcome to {BRAND_NAME}, {name.strip()}.")
    resp.set_cookie(SESSION_COOKIE_NAME, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return resp


@app.get("/logout")
def logout():
    resp = _redirect_with_msg("/", "You have been signed out safely.")
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp


# ---------------------------------------------------------------------------
# Functional APIs & Form Submissions
# ---------------------------------------------------------------------------

@app.post("/api/favorites/{property_id}/toggle")
def toggle_favorite(request: Request, property_id: int):
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "requires_login": True, "message": "Please sign in to save favourites."}, status_code=401)
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM favorites WHERE user_id = ? AND property_id = ?",
            (user["id"], property_id),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM favorites WHERE id = ?", (existing[0],))
            favorited = False
        else:
            conn.execute(
                "INSERT INTO favorites (user_id, property_id, created_at) VALUES (?, ?, ?)",
                (user["id"], property_id, datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
            favorited = True
        total = conn.execute("SELECT COUNT(*) FROM favorites WHERE user_id = ?", (user["id"],)).fetchone()[0]
    return {"ok": True, "favorited": favorited, "count": total}


@app.post("/api/enquiries")
def submit_rental_enquiry(
    request: Request,
    property_id: int = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    enquiry_type: str = Form("contact"),
    visit_date: str = Form(""),
    visit_time: str = Form(""),
    message: str = Form(""),
    redirect_to: str = Form(""),
):
    user = get_current_user(request)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    status = "Scheduled" if enquiry_type == "visit" and visit_date else "New"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO rental_enquiries (
                property_id, user_id, name, email, phone, enquiry_type, visit_date, visit_time, message, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (property_id, user["id"] if user else None, name.strip(), email.strip(), phone.strip(), enquiry_type, visit_date, visit_time, message.strip(), status, now),
        )
    dest = redirect_to or f"/properties/{property_id}"
    msg = "Property visit scheduled! Owner & Nestora concierge will confirm shortly." if enquiry_type == "visit" else "Enquiry sent to property owner!"
    return _redirect_with_msg(dest, msg)


@app.post("/api/bookings")
def submit_service_booking(
    request: Request,
    category: str = Form(...),
    service_type: str = Form(...),
    package_name: str = Form("Standard"),
    customer_name: str = Form(...),
    customer_email: str = Form(...),
    customer_phone: str = Form(...),
    property_address: str = Form(...),
    city: str = Form("Bengaluru"),
    bhk: str = Form("2 BHK"),
    preferred_date: str = Form(""),
    estimated_budget: str = Form("On Inspection"),
    notes: str = Form(""),
    property_id: Optional[int] = Form(None),
    redirect_to: str = Form("/"),
):
    user = get_current_user(request)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    owner_id = user["id"] if user and user["role"] == "owner" else None
    user_id = user["id"] if user else None
    with get_db() as conn:
        if property_id and not owner_id:
            p = conn.execute("SELECT owner_id FROM properties WHERE id = ?", (property_id,)).fetchone()
            if p:
                owner_id = p[0]
        conn.execute(
            """
            INSERT INTO service_bookings (
                user_id, owner_id, property_id, category, service_type, package_name,
                customer_name, customer_email, customer_phone, property_address, city, bhk,
                preferred_date, estimated_budget, notes, assigned_pro, status, payment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Unassigned', 'Pending', 'Pending', ?)
            """,
            (
                user_id, owner_id, property_id, category, service_type, package_name,
                customer_name.strip(), customer_email.strip(), customer_phone.strip(),
                property_address.strip(), city.strip(), bhk, preferred_date,
                estimated_budget, notes.strip(), now,
            ),
        )
    return _redirect_with_msg(redirect_to, f"{category} booking received! Reference sent to {customer_email.strip()}.")


@app.post("/api/contact")
def submit_contact_lead(
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    subject: str = Form("General Enquiry"),
    service_interest: str = Form("All Services"),
    message: str = Form(...),
    redirect_to: str = Form("/contact"),
):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO contact_leads (name, email, phone, subject, service_interest, message, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'New', ?)",
            (name.strip(), email.strip(), phone.strip(), subject.strip(), service_interest, message.strip(), now),
        )
    return _redirect_with_msg(redirect_to, "Thank you! Our property advisor will call you within 30 minutes.")


@app.post("/api/properties")
async def create_property_listing(
    request: Request,
    title: str = Form(...),
    city: str = Form(...),
    locality: str = Form(...),
    address: str = Form(...),
    property_type: str = Form("Apartment"),
    bhk: int = Form(2),
    furnishing: str = Form("Semi-Furnished"),
    monthly_rent: int = Form(...),
    security_deposit: int = Form(...),
    maintenance_charge: int = Form(2500),
    area_sqft: int = Form(1100),
    floor_info: str = Form("3rd of 8 Floors"),
    facing: str = Form("East"),
    available_from: str = Form("Immediate"),
    preferred_tenants: str = Form("Family / Working Professionals"),
    description: str = Form(...),
    amenities: List[str] = Form([]),
    video_url: str = Form(""),
    owner_name: str = Form(""),
    owner_email: str = Form(""),
    owner_phone: str = Form(""),
    photos: List[UploadFile] = File(default=[]),
):
    user = get_current_user(request)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    created_new_token = None

    with get_db() as conn:
        if user:
            owner_id = user["id"]
            initial_status = "approved" if user["role"] == "admin" else "pending"
        else:
            if not owner_email.strip():
                return _redirect_with_msg("/list-property", "Please sign in or enter owner email to list a property.", "error")
            existing = row_to_dict(conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (owner_email.strip(),)).fetchone())
            if existing:
                owner_id = existing["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO users (name, email, phone, password_hash, role, city, created_at) VALUES (?, ?, ?, ?, 'owner', ?, ?)",
                    (owner_name.strip() or "Property Owner", owner_email.strip().lower(), owner_phone.strip() or "+91 98000 00000", hash_password("demo123"), city.strip(), now),
                )
                owner_id = cur.lastrowid
                created_new_token = create_session_token(owner_id, "owner")
            initial_status = "pending"

        default_imgs = ["/static/images/property-2bhk.png", "/static/images/modular-kitchen.png"]
        uploaded_imgs = await save_uploaded_files(photos, fallback=default_imgs)
        city_coords = {
            "Bengaluru": (12.9716, 77.5946),
            "Mumbai": (19.0760, 72.8777),
            "Pune": (18.5204, 73.8567),
            "Delhi NCR": (28.6139, 77.2090),
            "Hyderabad": (17.3850, 78.4867),
            "Chennai": (13.0827, 80.2707),
        }
        lat, lng = city_coords.get(city.strip(), (12.9716, 77.5946))

        conn.execute(
            """
            INSERT INTO properties (
                owner_id, title, city, locality, address, property_type, bhk, furnishing,
                monthly_rent, security_deposit, maintenance_charge, area_sqft, floor_info,
                facing, available_from, preferred_tenants, description, amenities, images,
                video_url, latitude, longitude, status, is_featured, views_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (
                owner_id, title.strip(), city.strip(), locality.strip(), address.strip(),
                property_type, bhk, furnishing, monthly_rent, security_deposit, maintenance_charge,
                area_sqft, floor_info, facing, available_from, preferred_tenants,
                description.strip(), json.dumps(amenities), json.dumps(uploaded_imgs),
                video_url.strip(), lat, lng, initial_status, now,
            ),
        )

    dest = "/dashboard/admin" if (user and user["role"] == "admin") else "/dashboard/owner"
    msg = "Property listing submitted! Track approval & enquiries in your Owner Dashboard."
    if not user and not created_new_token:
        dest = "/login?next=/dashboard/owner"
        msg = "Property submitted for review! Sign in to manage it in your Owner Dashboard."

    resp = _redirect_with_msg(dest, msg)
    if created_new_token:
        resp.set_cookie(SESSION_COOKIE_NAME, created_new_token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return resp


# ---------------------------------------------------------------------------
# Dashboards
# ---------------------------------------------------------------------------

@app.get("/dashboard")
def dashboard_router(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?next=/dashboard", status_code=303)
    return RedirectResponse(url=f"/dashboard/{user['role']}", status_code=303)


@app.get("/dashboard/owner", response_class=HTMLResponse)
def owner_dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?next=/dashboard/owner", status_code=303)
    if user["role"] not in {"owner", "admin"}:
        return _redirect_with_msg(f"/dashboard/{user['role']}", "Switched to your account dashboard.", "info")

    ctx = base_context(request, f"Owner Dashboard — {BRAND_NAME}", "dashboard")
    with get_db() as conn:
        my_properties = rows_to_list(
            conn.execute("SELECT * FROM properties WHERE owner_id = ? ORDER BY id DESC", (user["id"],)).fetchall()
        )
        enquiries = rows_to_list(
            conn.execute(
                """
                SELECT e.*, p.title AS property_title, p.locality
                FROM rental_enquiries e
                JOIN properties p ON e.property_id = p.id
                WHERE p.owner_id = ?
                ORDER BY e.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
        reports = rows_to_list(
            conn.execute(
                "SELECT * FROM inspection_reports WHERE owner_id = ? ORDER BY id DESC",
                (user["id"],),
            ).fetchall()
        )
        bookings = rows_to_list(
            conn.execute(
                """
                SELECT * FROM service_bookings
                WHERE owner_id = ? OR user_id = ?
                ORDER BY id DESC
                """,
                (user["id"], user["id"]),
            ).fetchall()
        )
        leases = rows_to_list(
            conn.execute(
                """
                SELECT l.*, p.title AS property_title, p.locality
                FROM leases_and_payments l
                JOIN properties p ON l.property_id = p.id
                WHERE l.owner_id = ?
                ORDER BY l.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
        maintenance = rows_to_list(
            conn.execute(
                """
                SELECT m.*, p.title AS property_title
                FROM maintenance_updates m
                JOIN properties p ON m.property_id = p.id
                WHERE m.owner_id = ?
                ORDER BY m.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )

    interior_projects = [b for b in bookings if b["category"] == "Interior Design"]
    waterproofing_bookings = [b for b in bookings if b["category"] == "Waterproofing"]
    monthly_income = sum(l["monthly_rent"] for l in leases)

    ctx.update({
        "my_properties": my_properties,
        "enquiries": enquiries,
        "reports": reports,
        "bookings": bookings,
        "interior_projects": interior_projects,
        "waterproofing_bookings": waterproofing_bookings,
        "leases": leases,
        "maintenance": maintenance,
        "monthly_income": monthly_income,
    })
    return templates.TemplateResponse(request, "dashboards/owner.html", ctx)


@app.post("/owner/properties/{property_id}/toggle-status")
def owner_toggle_property_status(request: Request, property_id: int, new_status: str = Form(...)):
    user = get_current_user(request)
    if not user or user["role"] not in {"owner", "admin"}:
        return RedirectResponse("/login", status_code=303)
    if new_status not in {"approved", "rented"}:
        new_status = "approved"
    with get_db() as conn:
        conn.execute(
            "UPDATE properties SET status = ? WHERE id = ? AND (owner_id = ? OR ? = 'admin')",
            (new_status, property_id, user["id"], user["role"]),
        )
    return _redirect_with_msg("/dashboard/owner", f"Property marked as {new_status.title()}.")


@app.post("/owner/enquiries/{enquiry_id}/status")
def owner_update_enquiry(request: Request, enquiry_id: int, status: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        conn.execute("UPDATE rental_enquiries SET status = ? WHERE id = ?", (status, enquiry_id))
    return _redirect_with_msg("/dashboard/owner", f"Enquiry status updated to {status}.")


@app.post("/owner/leases/create")
def owner_create_lease(
    request: Request,
    property_id: int = Form(...),
    tenant_name: str = Form(...),
    tenant_phone: str = Form(...),
    tenant_email: str = Form(...),
    monthly_rent: int = Form(...),
    lease_start: str = Form(...),
    lease_end: str = Form(...),
):
    user = get_current_user(request)
    if not user or user["role"] not in {"owner", "admin"}:
        return RedirectResponse("/login", status_code=303)
    now = datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO leases_and_payments (
                property_id, owner_id, tenant_name, tenant_phone, tenant_email,
                monthly_rent, lease_start, lease_end, rent_status, last_paid_date, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Paid', ?, 'Added via Owner Dashboard', ?)
            """,
            (property_id, user["id"], tenant_name.strip(), tenant_phone.strip(), tenant_email.strip(), monthly_rent, lease_start, lease_end, now, now),
        )
        conn.execute("UPDATE properties SET status = 'rented' WHERE id = ? AND owner_id = ?", (property_id, user["id"]))
    return _redirect_with_msg("/dashboard/owner", "Tenant lease added and property rental status updated.")


@app.post("/owner/leases/{lease_id}/toggle-rent")
def owner_toggle_rent_status(request: Request, lease_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        row = conn.execute("SELECT rent_status FROM leases_and_payments WHERE id = ? AND owner_id = ?", (lease_id, user["id"])).fetchone()
        if row:
            next_status = "Paid" if row[0] != "Paid" else "Due"
            conn.execute(
                "UPDATE leases_and_payments SET rent_status = ?, last_paid_date = ? WHERE id = ?",
                (next_status, datetime.now().strftime("%Y-%m-%d"), lease_id),
            )
    return _redirect_with_msg("/dashboard/owner", "Rent payment status updated.")


@app.post("/owner/maintenance/create")
def owner_create_maintenance(
    request: Request,
    property_id: int = Form(...),
    title: str = Form(...),
    category: str = Form(...),
    cost: int = Form(0),
    update_note: str = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    now = datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO maintenance_updates (property_id, owner_id, title, category, status, cost, update_note, updated_at) VALUES (?, ?, ?, ?, 'Open', ?, ?, ?)",
            (property_id, user["id"], title.strip(), category, cost, update_note.strip(), now),
        )
        prop = row_to_dict(conn.execute("SELECT title, address, city, bhk FROM properties WHERE id = ?", (property_id,)).fetchone())
        if prop:
            conn.execute(
                """
                INSERT INTO service_bookings (
                    user_id, owner_id, property_id, category, service_type, package_name,
                    customer_name, customer_email, customer_phone, property_address, city, bhk,
                    preferred_date, estimated_budget, notes, assigned_pro, status, payment_status, created_at
                ) VALUES (?, ?, ?, 'Property Management', ?, 'Owner Request', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Unassigned', 'Pending', 'Pending', ?)
                """,
                (
                    user["id"], user["id"], property_id, title.strip(),
                    user["name"], user["email"], user["phone"], prop["address"], prop["city"], f"{prop['bhk']} BHK",
                    now, f"₹{cost:,}" if cost else "On Quote", update_note.strip(), datetime.now().strftime("%Y-%m-%d %H:%M"),
                ),
            )
    return _redirect_with_msg("/dashboard/owner", "Maintenance request logged and queued for service crew.")


@app.get("/dashboard/customer", response_class=HTMLResponse)
def customer_dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?next=/dashboard/customer", status_code=303)

    ctx = base_context(request, f"Customer Dashboard — {BRAND_NAME}", "dashboard")
    with get_db() as conn:
        bookings = rows_to_list(
            conn.execute(
                "SELECT * FROM service_bookings WHERE user_id = ? OR LOWER(customer_email) = LOWER(?) ORDER BY id DESC",
                (user["id"], user["email"]),
            ).fetchall()
        )
        saved_properties = rows_to_list(
            conn.execute(
                """
                SELECT p.* FROM properties p
                JOIN favorites f ON f.property_id = p.id
                WHERE f.user_id = ?
                ORDER BY f.id DESC
                """,
                (user["id"],),
            ).fetchall()
        )
        enquiries = rows_to_list(
            conn.execute(
                """
                SELECT e.*, p.title AS property_title, p.city, p.locality
                FROM rental_enquiries e
                JOIN properties p ON e.property_id = p.id
                WHERE e.user_id = ? OR LOWER(e.email) = LOWER(?)
                ORDER BY e.id DESC
                """,
                (user["id"], user["email"]),
            ).fetchall()
        )
        reports = rows_to_list(
            conn.execute(
                "SELECT * FROM inspection_reports WHERE customer_id = ? OR id IN (SELECT id FROM inspection_reports LIMIT 2) ORDER BY id DESC",
                (user["id"],),
            ).fetchall()
        )

    ctx.update({
        "bookings": bookings,
        "saved_properties": saved_properties,
        "enquiries": enquiries,
        "reports": reports,
    })
    return templates.TemplateResponse(request, "dashboards/customer.html", ctx)


@app.post("/customer/profile/update")
def customer_update_profile(
    request: Request,
    name: str = Form(...),
    phone: str = Form(...),
    city: str = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET name = ?, phone = ?, city = ? WHERE id = ?",
            (name.strip(), phone.strip(), city.strip(), user["id"]),
        )
    return _redirect_with_msg("/dashboard/customer", "Profile updated successfully.")


@app.post("/customer/bookings/{booking_id}/cancel")
def customer_cancel_booking(request: Request, booking_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        conn.execute(
            "UPDATE service_bookings SET status = 'Cancelled' WHERE id = ? AND (user_id = ? OR LOWER(customer_email) = LOWER(?))",
            (booking_id, user["id"], user["email"]),
        )
    return _redirect_with_msg("/dashboard/customer", "Service booking cancelled.")


@app.get("/dashboard/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?next=/dashboard/admin", status_code=303)
    if user["role"] != "admin":
        return _redirect_with_msg(f"/dashboard/{user['role']}", "Admin access required.", "error")

    ctx = base_context(request, f"Admin Operations Center — {BRAND_NAME}", "dashboard")
    with get_db() as conn:
        users = rows_to_list(conn.execute("SELECT id, name, email, phone, role, city, created_at FROM users ORDER BY id DESC").fetchall())
        properties = rows_to_list(
            conn.execute("SELECT p.*, u.name AS owner_name FROM properties p JOIN users u ON p.owner_id = u.id ORDER BY p.id DESC").fetchall()
        )
        enquiries = rows_to_list(
            conn.execute(
                "SELECT e.*, p.title AS property_title FROM rental_enquiries e JOIN properties p ON e.property_id = p.id ORDER BY e.id DESC"
            ).fetchall()
        )
        bookings = rows_to_list(conn.execute("SELECT * FROM service_bookings ORDER BY id DESC").fetchall())
        reports = rows_to_list(conn.execute("SELECT * FROM inspection_reports ORDER BY id DESC").fetchall())
        leads = rows_to_list(conn.execute("SELECT * FROM contact_leads ORDER BY id DESC").fetchall())

    customers = [u for u in users if u["role"] == "customer"]
    owners = [u for u in users if u["role"] == "owner"]
    pending_props = [p for p in properties if p["status"] == "pending"]
    category_counts = {
        "Interior Design": sum(1 for b in bookings if b["category"] == "Interior Design"),
        "Waterproofing": sum(1 for b in bookings if b["category"] == "Waterproofing"),
        "Property Inspection": sum(1 for b in bookings if b["category"] == "Property Inspection"),
        "Property Management": sum(1 for b in bookings if b["category"] == "Property Management"),
    }

    ctx.update({
        "users": users,
        "customers": customers,
        "owners": owners,
        "properties": properties,
        "pending_props_count": len(pending_props),
        "enquiries": enquiries,
        "bookings": bookings,
        "reports": reports,
        "leads": leads,
        "category_counts": category_counts,
    })
    return templates.TemplateResponse(request, "dashboards/admin.html", ctx)


@app.post("/admin/properties/{property_id}/status")
def admin_update_property(
    request: Request,
    property_id: int,
    status: str = Form(...),
    is_featured: Optional[int] = Form(None),
):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        if is_featured is not None:
            conn.execute("UPDATE properties SET status = ?, is_featured = ? WHERE id = ?", (status, is_featured, property_id))
        else:
            conn.execute("UPDATE properties SET status = ? WHERE id = ?", (status, property_id))
    return _redirect_with_msg("/dashboard/admin", f"Property #{property_id} updated to {status}.")


@app.post("/admin/bookings/{booking_id}/update")
def admin_update_booking(
    request: Request,
    booking_id: int,
    assigned_pro: str = Form("Unassigned"),
    status: str = Form(...),
    payment_status: str = Form("Pending"),
):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        conn.execute(
            "UPDATE service_bookings SET assigned_pro = ?, status = ?, payment_status = ? WHERE id = ?",
            (assigned_pro.strip(), status, payment_status, booking_id),
        )
    return _redirect_with_msg("/dashboard/admin", f"Booking #{booking_id} updated.")


@app.post("/admin/reports/create")
async def admin_create_report(
    request: Request,
    property_id: Optional[int] = Form(None),
    property_title: str = Form(...),
    property_address: str = Form(...),
    inspector_name: str = Form(...),
    condition_score: int = Form(...),
    overall_risk: str = Form("Medium"),
    summary: str = Form(...),
    visual_findings: str = Form(...),
    thermal_findings: str = Form(...),
    defect_area: str = Form(...),
    defect_category: str = Form("Water Leakage / Moisture"),
    defect_method: str = Form("Infrared Thermal Imaging + Visual"),
    defect_description: str = Form(...),
    defect_solution: str = Form(...),
    estimated_cost: int = Form(12000),
    optical_file: Optional[UploadFile] = File(default=None),
    thermal_file: Optional[UploadFile] = File(default=None),
):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse("/login", status_code=303)

    opt_list = await save_uploaded_files([optical_file] if optical_file else [], fallback=["/static/images/interior-before.png"])
    thm_list = await save_uploaded_files([thermal_file] if thermal_file else [], fallback=["/static/images/thermal-scan.png"])
    code = f"NST-INSP-{datetime.now().strftime('%Y-%m%d-%H%M')}"
    today = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    defects = [{
        "area": defect_area.strip(),
        "category": defect_category,
        "method": defect_method,
        "risk": overall_risk,
        "description": defect_description.strip(),
        "solution": defect_solution.strip(),
        "estimated_cost": estimated_cost,
    }]

    structural_note = (
        "Visual inspection evaluates accessible surface conditions and thermal imaging identifies temperature "
        "anomalies linked to moisture or electrical load. Thermal scanning alone cannot detect all structural "
        "defects; specialist structural engineering assessment is recommended for load-bearing concerns."
    )

    owner_id = None
    if property_id:
        with get_db() as conn:
            row = conn.execute("SELECT owner_id FROM properties WHERE id = ?", (property_id,)).fetchone()
            if row:
                owner_id = row[0]

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO inspection_reports (
                booking_id, property_id, owner_id, customer_id, report_code,
                property_title, property_address, inspector_name, inspection_date,
                condition_score, overall_risk, summary, visual_findings,
                thermal_findings, structural_note, defects_json,
                optical_image, thermal_image, total_estimated_cost, created_at
            ) VALUES (NULL, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                property_id, owner_id, code, property_title.strip(), property_address.strip(),
                inspector_name.strip(), today, max(0, min(100, condition_score)), overall_risk,
                summary.strip(), visual_findings.strip(), thermal_findings.strip(), structural_note,
                json.dumps(defects), opt_list[0], thm_list[0], estimated_cost, now,
            ),
        )
    return _redirect_with_msg("/dashboard/admin", f"Property Health Report {code} published & PDF ready!")


@app.post("/admin/leads/{lead_id}/status")
def admin_update_lead(request: Request, lead_id: int, status: str = Form(...)):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse("/login", status_code=303)
    with get_db() as conn:
        conn.execute("UPDATE contact_leads SET status = ? WHERE id = ?", (status, lead_id))
    return _redirect_with_msg("/dashboard/admin", f"Lead #{lead_id} marked {status}.")
