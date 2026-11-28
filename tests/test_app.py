from fastapi.testclient import TestClient

from app.main import app


def test_public_pages_render():
    with TestClient(app) as client:
        for path in [
            "/",
            "/rent",
            "/rent?city=Bengaluru&bhk=3",
            "/properties/1",
            "/list-property",
            "/interior-design",
            "/waterproofing",
            "/property-inspection",
            "/property-management",
            "/contact",
            "/reports/1",
            "/login",
            "/signup",
        ]:
            resp = client.get(path)
            assert resp.status_code == 200, f"Failed on {path}"


def test_pdf_report_download():
    with TestClient(app) as client:
        resp = client.get("/reports/1/pdf")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF")


def test_inspection_disclaimer_present():
    with TestClient(app) as client:
        resp = client.get("/property-inspection")
        assert "Thermal scanning alone" in resp.text
        assert "Specialist Structural Assessment" in resp.text


def test_demo_login_and_dashboards():
    with TestClient(app) as client:
        r = client.post("/auth/demo-login", data={"role": "customer"}, follow_redirects=True)
        assert r.status_code == 200
        assert "Customer" in r.text

        fav = client.post("/api/favorites/2/toggle")
        assert fav.status_code == 200
        assert fav.json()["ok"] is True

        r = client.post("/auth/demo-login", data={"role": "owner"}, follow_redirects=True)
        assert r.status_code == 200
        assert "Property Owner Portal" in r.text

        r = client.post("/auth/demo-login", data={"role": "admin"}, follow_redirects=True)
        assert r.status_code == 200
        assert "Admin Control Panel" in r.text


def test_owner_listing_and_admin_report_flow():
    with TestClient(app) as client:
        client.post("/auth/demo-login", data={"role": "owner"})
        prop_res = client.post(
            "/api/properties",
            data={
                "title": "Test Garden 2 BHK",
                "city": "Bengaluru",
                "locality": "Jayanagar",
                "address": "4th Block, Jayanagar, Bengaluru",
                "property_type": "Apartment",
                "bhk": "2",
                "furnishing": "Furnished",
                "monthly_rent": "38000",
                "security_deposit": "120000",
                "description": "Bright flat near park.",
            },
            follow_redirects=True,
        )
        assert prop_res.status_code == 200
        assert "Test Garden 2 BHK" in prop_res.text

        client.post("/auth/demo-login", data={"role": "admin"})
        rep_res = client.post(
            "/admin/reports/create",
            data={
                "property_title": "Test Garden 2 BHK",
                "property_address": "4th Block, Jayanagar, Bengaluru",
                "inspector_name": "Er. Karthik Rao",
                "condition_score": "88",
                "overall_risk": "Low",
                "summary": "Clean inspection.",
                "visual_findings": "No cracks.",
                "thermal_findings": "Uniform profile.",
                "defect_area": "Kitchen Sink",
                "defect_description": "Minor gasket wear.",
                "defect_solution": "Replace gasket.",
                "estimated_cost": "1500",
            },
            follow_redirects=True,
        )
        assert rep_res.status_code == 200
        assert "published" in rep_res.text


def test_booking_enquiry_and_contact_submission():
    with TestClient(app) as client:
        e = client.post(
            "/api/enquiries",
            data={
                "property_id": "1",
                "name": "Visit Tester",
                "email": "visit@example.com",
                "phone": "+91 98111 22334",
                "enquiry_type": "visit",
                "visit_date": "2026-12-12",
                "visit_time": "10:00 AM - 12:00 PM",
                "message": "Looking to move in soon.",
                "redirect_to": "/properties/1",
            },
            follow_redirects=True,
        )
        assert e.status_code == 200
        assert "Property visit scheduled" in e.text

        b = client.post(
            "/api/bookings",
            data={
                "category": "Property Inspection",
                "service_type": "Gold 360° Thermal & Health Checkup",
                "customer_name": "Test User",
                "customer_email": "test@example.com",
                "customer_phone": "+91 99999 88888",
                "property_address": "MG Road, Bengaluru",
                "city": "Bengaluru",
                "bhk": "2 BHK",
                "preferred_date": "2026-12-10",
                "redirect_to": "/property-inspection",
            },
            follow_redirects=True,
        )
        assert b.status_code == 200
        assert "Property Inspection booking received" in b.text

        c = client.post(
            "/api/contact",
            data={
                "name": "Lead Tester",
                "email": "lead@example.com",
                "phone": "+91 98888 77777",
                "subject": "Waterproofing quote",
                "service_interest": "Waterproofing",
                "message": "Terrace leakage check needed.",
                "redirect_to": "/contact",
            },
            follow_redirects=True,
        )
        assert c.status_code == 200
        assert "Thank you!" in c.text
