import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.auth import hash_password
from app.config import DB_PATH


@contextmanager
def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'customer',
                city TEXT DEFAULT 'Bengaluru',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                city TEXT NOT NULL,
                locality TEXT NOT NULL,
                address TEXT NOT NULL,
                property_type TEXT NOT NULL,
                bhk INTEGER NOT NULL,
                furnishing TEXT NOT NULL,
                monthly_rent INTEGER NOT NULL,
                security_deposit INTEGER NOT NULL,
                maintenance_charge INTEGER DEFAULT 2500,
                area_sqft INTEGER NOT NULL,
                floor_info TEXT DEFAULT '4th of 12 Floors',
                facing TEXT DEFAULT 'East',
                available_from TEXT DEFAULT 'Immediate',
                preferred_tenants TEXT DEFAULT 'Family / Working Professionals',
                description TEXT NOT NULL,
                amenities TEXT NOT NULL,
                images TEXT NOT NULL,
                video_url TEXT DEFAULT '',
                latitude REAL DEFAULT 12.9716,
                longitude REAL DEFAULT 77.5946,
                status TEXT NOT NULL DEFAULT 'approved',
                is_featured INTEGER NOT NULL DEFAULT 0,
                views_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (owner_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                property_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(user_id, property_id),
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS rental_enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER NOT NULL,
                user_id INTEGER,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                enquiry_type TEXT NOT NULL DEFAULT 'contact',
                visit_date TEXT DEFAULT '',
                visit_time TEXT DEFAULT '',
                message TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'New',
                created_at TEXT NOT NULL,
                FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS service_bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                owner_id INTEGER,
                property_id INTEGER,
                category TEXT NOT NULL,
                service_type TEXT NOT NULL,
                package_name TEXT DEFAULT '',
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                property_address TEXT NOT NULL,
                city TEXT NOT NULL DEFAULT 'Bengaluru',
                bhk TEXT DEFAULT '2 BHK',
                preferred_date TEXT DEFAULT '',
                estimated_budget TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                assigned_pro TEXT DEFAULT 'Unassigned',
                status TEXT NOT NULL DEFAULT 'Pending',
                payment_status TEXT NOT NULL DEFAULT 'Pending',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inspection_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id INTEGER,
                property_id INTEGER,
                owner_id INTEGER,
                customer_id INTEGER,
                report_code TEXT UNIQUE NOT NULL,
                property_title TEXT NOT NULL,
                property_address TEXT NOT NULL,
                inspector_name TEXT NOT NULL,
                inspection_date TEXT NOT NULL,
                condition_score INTEGER NOT NULL,
                overall_risk TEXT NOT NULL,
                summary TEXT NOT NULL,
                visual_findings TEXT NOT NULL,
                thermal_findings TEXT NOT NULL,
                structural_note TEXT NOT NULL,
                defects_json TEXT NOT NULL,
                optical_image TEXT NOT NULL,
                thermal_image TEXT NOT NULL,
                total_estimated_cost INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS leases_and_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER NOT NULL,
                owner_id INTEGER NOT NULL,
                tenant_name TEXT NOT NULL,
                tenant_phone TEXT NOT NULL,
                tenant_email TEXT NOT NULL,
                monthly_rent INTEGER NOT NULL,
                lease_start TEXT NOT NULL,
                lease_end TEXT NOT NULL,
                rent_status TEXT NOT NULL DEFAULT 'Paid',
                last_paid_date TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS maintenance_updates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                property_id INTEGER NOT NULL,
                owner_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                cost INTEGER DEFAULT 0,
                update_note TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS contact_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                subject TEXT NOT NULL,
                service_interest TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'New',
                created_at TEXT NOT NULL
            );
            """
        )


def seed_db() -> None:
    with get_db() as conn:
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count > 0:
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        users = [
            ("Aarav Mehta", "customer@nestora.in", "+91 98450 11223", hash_password("demo123"), "customer", "Bengaluru", now),
            ("Rohan Deshmukh", "owner@nestora.in", "+91 98201 44556", hash_password("demo123"), "owner", "Bengaluru", now),
            ("Priya Nair", "owner2@nestora.in", "+91 99001 77889", hash_password("demo123"), "owner", "Mumbai", now),
            ("Vikram Malhotra", "admin@nestora.in", "+91 80 4568 9200", hash_password("admin123"), "admin", "Bengaluru", now),
        ]
        conn.executemany(
            "INSERT INTO users (name, email, phone, password_hash, role, city, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            users,
        )

        customer_id = conn.execute("SELECT id FROM users WHERE email = 'customer@nestora.in'").fetchone()[0]
        owner1_id = conn.execute("SELECT id FROM users WHERE email = 'owner@nestora.in'").fetchone()[0]
        owner2_id = conn.execute("SELECT id FROM users WHERE email = 'owner2@nestora.in'").fetchone()[0]

        properties = [
            (
                owner1_id,
                "Skyline Vista 3 BHK Residence",
                "Bengaluru",
                "Indiranagar",
                "12th Main, HAL 2nd Stage, Indiranagar, Bengaluru",
                "Apartment",
                3,
                "Furnished",
                68000,
                250000,
                4500,
                1850,
                "9th of 14 Floors",
                "North-East",
                "Immediate",
                "Family / Corporate Tenants",
                "Sun-drenched corner 3 BHK with Italian marble living room, modular kitchen, smart climate control, and recently certified Nestora Property Health Score.",
                json.dumps(["Covered Parking", "24x7 Security", "Power Backup", "Gym & Pool", "Modular Kitchen", "Balcony", "Thermal Certified"]),
                json.dumps(["/static/images/hero-apartment.png", "/static/images/modular-kitchen.png", "/static/images/property-3bhk.png"]),
                "https://www.youtube.com/embed/dQw4w9WgXcQ",
                12.9784,
                77.6408,
                "approved",
                1,
                342,
                now,
            ),
            (
                owner1_id,
                "The Atelier 2 BHK Urban Flat",
                "Bengaluru",
                "Koramangala",
                "4th Block, Near Sony Signal, Koramangala, Bengaluru",
                "Apartment",
                2,
                "Furnished",
                46000,
                180000,
                3200,
                1280,
                "5th of 8 Floors",
                "East",
                "1st Dec 2026",
                "Working Professionals / Family",
                "Designer-curated 2 BHK featuring acoustic glazed windows, oak-finished wardrobes, walk-in utility balcony, and zero-brokerage direct owner management.",
                json.dumps(["Lift", "Covered Parking", "High-Speed Fiber Ready", "Modular Kitchen", "CCTV", "24x7 Water"]),
                json.dumps(["/static/images/property-2bhk.png", "/static/images/modular-kitchen.png", "/static/images/interior-after.png"]),
                "",
                12.9352,
                77.6245,
                "approved",
                1,
                289,
                now,
            ),
            (
                owner2_id,
                "Bandra Crest Sea-Breeze Penthouse",
                "Mumbai",
                "Bandra West",
                "Pali Hill Road, Bandra West, Mumbai",
                "Penthouse",
                3,
                "Furnished",
                135000,
                500000,
                8500,
                2400,
                "16th of 16 Floors",
                "West",
                "Immediate",
                "Family / Expats",
                "Top-floor luxury penthouse with landscaped wrap-around terrace, freshly waterproofed elastomeric roof membrane, and bespoke teakwood interiors.",
                json.dumps(["Private Terrace", "Concierge", "2 Car Parking", "Clubhouse", "Power Backup", "Waterproof Certified"]),
                json.dumps(["/static/images/property-3bhk.png", "/static/images/hero-apartment.png", "/static/images/waterproofing-terrace.png"]),
                "",
                19.0607,
                72.8266,
                "approved",
                1,
                415,
                now,
            ),
            (
                owner2_id,
                "Powai Lakeview 2 BHK Modern Suite",
                "Mumbai",
                "Powai",
                "Hiranandani Gardens, Powai, Mumbai",
                "Apartment",
                2,
                "Semi-Furnished",
                58000,
                200000,
                4000,
                1150,
                "11th of 22 Floors",
                "North",
                "Immediate",
                "Family / Bachelors",
                "Well-ventilated semi-furnished 2 BHK with chimney, wardrobes, split AC units, and 5-minute walk to tech parks and cafes.",
                json.dumps(["Swimming Pool", "Gym", "Jogging Track", "Intercom", "Gas Pipeline", "Lift"]),
                json.dumps(["/static/images/modular-kitchen.png", "/static/images/property-2bhk.png"]),
                "",
                19.1197,
                72.9051,
                "approved",
                1,
                198,
                now,
            ),
            (
                owner1_id,
                "Whitefield Tech Park 1 BHK Studio",
                "Bengaluru",
                "Whitefield",
                "ITPL Main Road, Brookefield, Bengaluru",
                "Studio",
                1,
                "Furnished",
                26500,
                90000,
                1800,
                680,
                "3rd of 6 Floors",
                "East",
                "Immediate",
                "Working Professionals",
                "Smart compact 1 BHK studio designed for tech professionals with ergonomic workstation, sleek pantry, and weekly housekeeping option.",
                json.dumps(["Power Backup", "Lift", "Biometric Entry", "Bike Parking", "Washing Machine"]),
                json.dumps(["/static/images/interior-after.png", "/static/images/property-2bhk.png"]),
                "",
                12.9698,
                77.7499,
                "approved",
                0,
                156,
                now,
            ),
            (
                owner2_id,
                "Koregaon Park Courtyard 4 BHK Villa",
                "Pune",
                "Koregaon Park",
                "Lane 7, Koregaon Park, Pune",
                "Villa",
                4,
                "Semi-Furnished",
                95000,
                350000,
                5000,
                3100,
                "Ground + 1 Villa",
                "South-East",
                "15th Dec 2026",
                "Family",
                "Independent gated villa with private lawn, newly completed bathroom & basement waterproofing, and quarterly preventive maintenance coverage.",
                json.dumps(["Private Garden", "2 Car Garage", "Solar Water Heater", "Pet Friendly", "Servant Quarter"]),
                json.dumps(["/static/images/hero-apartment.png", "/static/images/waterproofing-terrace.png"]),
                "",
                18.5362,
                73.8940,
                "approved",
                0,
                122,
                now,
            ),
            (
                owner1_id,
                "HSR Layout Sector 2 Sunlit 2 BHK",
                "Bengaluru",
                "HSR Layout",
                "27th Main, Sector 2, HSR Layout, Bengaluru",
                "Apartment",
                2,
                "Unfurnished",
                34000,
                120000,
                2200,
                1180,
                "2nd of 5 Floors",
                "North",
                "Immediate",
                "Family / Working Professionals",
                "Spacious unfurnished 2 BHK ideal for tenants bringing custom furniture, recently painted and inspected for electrical and plumbing safety.",
                json.dumps(["Covered Parking", "Lift", "Cauvery Water", "CCTV"]),
                json.dumps(["/static/images/interior-before.png", "/static/images/property-2bhk.png"]),
                "",
                12.9121,
                77.6446,
                "pending",
                0,
                45,
                now,
            ),
        ]

        conn.executemany(
            """
            INSERT INTO properties (
                owner_id, title, city, locality, address, property_type, bhk, furnishing,
                monthly_rent, security_deposit, maintenance_charge, area_sqft, floor_info,
                facing, available_from, preferred_tenants, description, amenities, images,
                video_url, latitude, longitude, status, is_featured, views_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            properties,
        )

        prop_ids = [r[0] for r in conn.execute("SELECT id FROM properties ORDER BY id").fetchall()]

        conn.execute(
            "INSERT INTO favorites (user_id, property_id, created_at) VALUES (?, ?, ?)",
            (customer_id, prop_ids[0], now),
        )
        conn.execute(
            "INSERT INTO favorites (user_id, property_id, created_at) VALUES (?, ?, ?)",
            (customer_id, prop_ids[2], now),
        )

        enquiries = [
            (prop_ids[0], customer_id, "Aarav Mehta", "customer@nestora.in", "+91 98450 11223", "visit", "2026-12-02", "11:00 AM", "Interested in a 24-month corporate lease. Would love to inspect the balcony & parking.", "Scheduled", now),
            (prop_ids[1], None, "Sneha Kulkarni", "sneha.k@example.com", "+91 97400 33112", "contact", "", "", "Is pet policy flexible for a small indoor cat?", "New", now),
            (prop_ids[2], customer_id, "Aarav Mehta", "customer@nestora.in", "+91 98450 11223", "visit", "2026-12-05", "04:30 PM", "Checking move-in availability for December.", "New", now),
        ]
        conn.executemany(
            """
            INSERT INTO rental_enquiries (
                property_id, user_id, name, email, phone, enquiry_type, visit_date, visit_time, message, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            enquiries,
        )

        bookings = [
            (customer_id, owner1_id, prop_ids[0], "Property Inspection", "Comprehensive Thermal & Health Checkup", "Gold 360 Audit", "Aarav Mehta", "customer@nestora.in", "+91 98450 11223", "12th Main, Indiranagar, Bengaluru", "Bengaluru", "3 BHK", "2026-11-20", "₹4,999", "Pre-lease thermal moisture & electrical safety inspection.", "Er. Karthik Rao (Certified Thermographer)", "Completed", "Paid", now),
            (None, owner1_id, prop_ids[1], "Interior Design", "Full Home Interior Design", "Premium Contemporary", "Rohan Deshmukh", "owner@nestora.in", "+91 98201 44556", "4th Block, Koramangala, Bengaluru", "Bengaluru", "2 BHK", "2026-12-01", "₹6,50,000", "Living room fluted paneling, modular kitchen & false ceiling lighting.", "Studio Arch & Co.", "In Progress", "Paid", now),
            (customer_id, owner2_id, prop_ids[2], "Waterproofing", "Terrace & Bathroom Waterproofing", "Elastomeric Shield", "Aarav Mehta", "customer@nestora.in", "+91 98450 11223", "Pali Hill Road, Bandra West, Mumbai", "Mumbai", "3 BHK", "2026-12-04", "₹38,500", "Check northeast terrace parapet and master bath tile joints.", "Er. Sameer Kulkarni", "Professional Assigned", "Quoted", now),
            (None, owner1_id, prop_ids[4], "Property Management", "Deep Cleaning & AC Preventive Care", "NRI Care Annual Plan", "Rohan Deshmukh", "owner@nestora.in", "+91 98201 44556", "ITPL Main Road, Whitefield, Bengaluru", "Bengaluru", "1 BHK", "2026-12-06", "₹4,200", "Quarterly tenant handover deep cleaning and plumbing check.", "Nestora Care Crew #4", "Confirmed", "Paid", now),
        ]
        conn.executemany(
            """
            INSERT INTO service_bookings (
                user_id, owner_id, property_id, category, service_type, package_name,
                customer_name, customer_email, customer_phone, property_address, city, bhk,
                preferred_date, estimated_budget, notes, assigned_pro, status, payment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            bookings,
        )

        defects_sample_1 = [
            {
                "area": "Master Bathroom & Adjoining Bedroom Wall",
                "category": "Water Leakage / Seepage",
                "method": "Infrared Thermal Imaging + Pinless Moisture Meter",
                "risk": "High",
                "description": "Cold thermal anomaly (4.3°C delta) detected along lower skirting and shower corner grout; moisture meter reads 68% relative saturation behind tile bed.",
                "solution": "Epoxy tile-joint re-grouting, PU pressure injection sealing at trap perimeter, and breathable anti-damp primer.",
                "estimated_cost": 16500,
            },
            {
                "area": "Utility Balcony Ceiling Slab",
                "category": "Dampness & Hairline Plaster Crack",
                "method": "Visual Inspection + Thermal Scan",
                "risk": "Medium",
                "description": "Surface efflorescence and 1.2mm plaster shrinkage crack near rainwater downtake elbow; minor cool thermal halo.",
                "solution": "Seal external downtake sleeve with elastomeric polyurethane sealant and repaint ceiling with waterproof exterior coat.",
                "estimated_cost": 7500,
            },
            {
                "area": "Main Distribution Board (DB)",
                "category": "Electrical Safety",
                "method": "Thermal Hotspot Scan + Socket Polarity Tester",
                "risk": "Low",
                "description": "Geyser MCB terminal running 6°C warmer than adjacent breakers under load; ELCB trip test passed at 28ms.",
                "solution": "Tighten MCB copper busbar lugs and replace oxidized 20A terminal screw during routine service.",
                "estimated_cost": 1800,
            },
            {
                "area": "Living & Dining Structural Columns",
                "category": "Structural Visual Check",
                "method": "Visual Inspection",
                "risk": "Low",
                "description": "No diagonal shear cracks, spalling concrete, or exposed corroded rebar observed in visible columns and beams.",
                "solution": "No corrective work required. Monitor annually; consult a licensed structural engineer if slab deflection ever appears.",
                "estimated_cost": 0,
            },
        ]

        defects_sample_2 = [
            {
                "area": "Kitchen Sink Trap & Under-Counter Wall",
                "category": "Plumbing & Moisture",
                "method": "Visual Inspection + Thermal Scan",
                "risk": "Medium",
                "description": "Slow weeping at PVC P-trap collar creating localized dampness on rear masonry.",
                "solution": "Replace P-trap gasket, install stainless steel braided supply lines, and apply waterproof cementitious slurry behind carcass.",
                "estimated_cost": 5200,
            },
            {
                "area": "Living Room False Ceiling",
                "category": "Ceiling & Flooring",
                "method": "Visual Inspection",
                "risk": "Low",
                "description": "Minor gypsum tape seam line near AC diffuser; vitrified floor tiles have zero hollow sounding.",
                "solution": "Touch up gypsum putty seam and apply matte acrylic ceiling coat.",
                "estimated_cost": 3200,
            },
        ]

        reports = [
            (
                1,
                prop_ids[0],
                owner1_id,
                customer_id,
                "NST-INSP-2026-084",
                "Skyline Vista 3 BHK Residence",
                "12th Main, HAL 2nd Stage, Indiranagar, Bengaluru",
                "Er. Karthik Rao (Level-II Thermographer)",
                "2026-11-20",
                76,
                "Medium",
                "Overall structure and flooring are in healthy condition. Thermal imaging identified concealed bathroom tile-bed moisture before visible paint peeling occurred, allowing targeted non-destructive repair.",
                "Visual survey covered all walls, ceilings, window sills, plumbing traps, DB panel, and accessible structural columns. Two hairline plaster cracks and one damp skirting patch noted.",
                "FLIR high-resolution infrared scan detected a 4.3°C cooler subsurface moisture plume behind master bath wall tiles and a mild 6°C thermal hotspot at the geyser MCB terminal.",
                "IMPORTANT SCOPE NOTE: Thermal imaging detects surface temperature anomalies caused by moisture or electrical heat, and visual inspection evaluates accessible finishes. Thermal scanning alone cannot detect all internal structural defects; load-bearing integrity requires specialist structural assessment (core/rebar/NDT testing) when warranted.",
                json.dumps(defects_sample_1),
                "/static/images/interior-before.png",
                "/static/images/thermal-scan.png",
                25800,
                now,
            ),
            (
                None,
                prop_ids[1],
                owner1_id,
                customer_id,
                "NST-INSP-2026-091",
                "The Atelier 2 BHK Urban Flat",
                "4th Block, Koramangala, Bengaluru",
                "Er. Ananya Verma (Senior Building Auditor)",
                "2026-11-24",
                89,
                "Low",
                "Very good pre-handover property health. Only minor kitchen trap weeping and cosmetic ceiling seam touch-up recommended.",
                "Clean masonry, zero wall dampness in bedrooms, grounded 3-pin sockets verified across all 14 points.",
                "Uniform thermal profile across exterior walls and terrace-level ceiling; isolated cool spot limited to kitchen sink cabinet rear wall.",
                "Thermal imaging supplements visual inspection and moisture metering; it does not replace intrusive or structural engineering load assessments.",
                json.dumps(defects_sample_2),
                "/static/images/modular-kitchen.png",
                "/static/images/thermal-scan.png",
                8400,
                now,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO inspection_reports (
                booking_id, property_id, owner_id, customer_id, report_code,
                property_title, property_address, inspector_name, inspection_date,
                condition_score, overall_risk, summary, visual_findings,
                thermal_findings, structural_note, defects_json,
                optical_image, thermal_image, total_estimated_cost, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            reports,
        )

        leases = [
            (prop_ids[0], owner1_id, "Siddharth Menon", "+91 98802 55661", "siddharth.m@example.com", 68000, "2026-01-01", "2027-12-31", "Paid", "2026-11-03", "Rent auto-settled via Nestora Escrow; society maintenance cleared.", now),
            (prop_ids[4], owner1_id, "Neha Kapoor", "+91 97310 88992", "neha.kapoor@example.com", 26500, "2026-06-01", "2027-05-31", "Due", "2026-10-05", "November rent reminder sent automatically via WhatsApp.", now),
            (prop_ids[3], owner2_id, "Devika Joshi", "+91 98204 12121", "devika.j@example.com", 58000, "2026-03-15", "2027-03-14", "Paid", "2026-11-02", "Zero pending dues.", now),
        ]
        conn.executemany(
            """
            INSERT INTO leases_and_payments (
                property_id, owner_id, tenant_name, tenant_phone, tenant_email,
                monthly_rent, lease_start, lease_end, rent_status, last_paid_date, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            leases,
        )

        updates = [
            (prop_ids[0], owner1_id, "Master Bathroom Epoxy Grouting", "Waterproofing", "In Progress", 16500, "Technician team scheduled for grout extraction and PU injection based on thermal report NST-INSP-2026-084.", "2026-11-25"),
            (prop_ids[4], owner1_id, "Quarterly Deep Cleaning & AC Filter Service", "Cleaning & HVAC", "Completed", 3500, "Completed with photo verification shared to owner.", "2026-11-18"),
            (prop_ids[1], owner1_id, "Modular Kitchen Chimney & Lighting Install", "Interior & Electrical", "Completed", 24000, "Installed 1200 m3/hr baffle filter chimney and warm under-cabinet LED strips.", "2026-11-14"),
        ]
        conn.executemany(
            """
            INSERT INTO maintenance_updates (
                property_id, owner_id, title, category, status, cost, update_note, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            updates,
        )


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    d = dict(row)
    for key in ("amenities", "images", "defects_json"):
        if key in d and isinstance(d[key], str):
            try:
                d[key] = json.loads(d[key])
            except json.JSONDecodeError:
                pass
    return d


def rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [row_to_dict(r) for r in rows]
