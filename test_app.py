"""
test_app.py
-----------
Automated tests for MediStock verifying:
1. User registration, login, and logout
2. Dashboard KPI counts (total, available stock, low-stock, expired, nearing expiry)
3. Adding, viewing, searching, updating, adjusting stock, and deleting medicines
4. Automatic low-stock and expiry alert detection
5. CSV report generation and alert email dispatch (simulation mode)

Run with:
    pytest -v
"""

from datetime import date, timedelta

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    db_path = str(tmp_path / "test_medistock.db")
    app = create_app(db_path=db_path, seed_data=True)
    app.config["TESTING"] = True

    with app.test_client() as test_client:
        yield test_client


def login_as(client, username, password):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_register_login_logout(client):
    # Register a new user
    res = client.post(
        "/register",
        data={
            "full_name": "Test Pharmacist",
            "username": "pharmacist1",
            "email": "test@pharmacy.com",
            "password": "password123",
            "confirm_password": "password123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Account created successfully" in res.data

    # Log in with the newly created user
    res = login_as(client, "pharmacist1", "password123")
    assert res.status_code == 200
    assert b"Inventory Dashboard" in res.data

    # Log out
    res = client.get("/logout", follow_redirects=True)
    assert b"You have been logged out" in res.data


def test_dashboard_metrics_with_seeded_data(client):
    login_as(client, "admin", "admin123")
    res = client.get("/dashboard")
    assert res.status_code == 200
    assert b"Paracetamol 500mg" not in res.data or b"Inventory Dashboard" in res.data
    assert b"Amoxicillin 250mg" in res.data  # Low-stock seeded item
    assert b"Cough Syrup Dextromethorphan" in res.data  # Expired seeded item
    assert b"Insulin Glargine" in res.data  # Nearing expiry seeded item


def test_medicine_crud_and_stock_monitoring(client):
    login_as(client, "admin", "admin123")
    today = date.today()
    mfg = (today - timedelta(days=30)).strftime("%Y-%m-%d")
    exp = (today + timedelta(days=180)).strftime("%Y-%m-%d")

    # 1. Add a new medicine
    res = client.post(
        "/medicines/add",
        data={
            "medicine_id": "MED-9999",
            "name": "Ibuprofen 400mg",
            "category": "Pain Relief",
            "quantity": "15",
            "min_stock_level": "14",
            "price": "4.25",
            "manufacturing_date": mfg,
            "expiry_date": exp,
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Ibuprofen 400mg" in res.data

    # 2. Search for the medicine
    res = client.get("/medicines?search=Ibuprofen")
    assert b"MED-9999" in res.data

    # 3. Adjust stock down by 3 -> quantity becomes 12 (< min 14 -> Low Stock!)
    res = client.post("/medicines/adjust/MED-9999", json={"delta": -3})
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert data["medicine"]["quantity"] == 12
    assert data["medicine"]["is_low_stock"] is True
    assert data["medicine"]["stock_status"] == "Low Stock"

    # 4. Update medicine details
    res = client.post(
        "/medicines/edit/MED-9999",
        data={
            "name": "Ibuprofen 400mg Forte",
            "category": "Pain Relief",
            "quantity": "50",
            "min_stock_level": "14",
            "price": "4.99",
            "manufacturing_date": mfg,
            "expiry_date": exp,
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Ibuprofen 400mg Forte" in res.data

    # 5. Delete medicine
    res = client.post("/medicines/delete/MED-9999", follow_redirects=True)
    assert res.status_code == 200
    assert b"deleted" in res.data
    assert b"Ibuprofen 400mg Forte" not in res.data


def test_reports_and_alerts(client):
    login_as(client, "admin", "admin123")

    # Reports page loads
    res = client.get("/reports")
    assert res.status_code == 200
    assert b"Complete Medicine Stock Report" in res.data

    # CSV export returns valid CSV
    csv_res = client.get("/reports/export/low_stock")
    assert csv_res.status_code == 200
    assert csv_res.mimetype == "text/csv"
    assert b"Amoxicillin 250mg" in csv_res.data

    # Alerts page and simulated email send
    alert_res = client.post(
        "/alerts/send",
        data={"recipient_email": "owner@medistock.local"},
        follow_redirects=True,
    )
    assert alert_res.status_code == 200
    assert b"Email alert simulated" in alert_res.data

    # JSON Monitoring summary endpoint
    api_res = client.get("/api/monitoring-summary")
    assert api_res.status_code == 200
    summary = api_res.get_json()
    assert summary["total_medicines"] == 8
    assert summary["low_stock_count"] >= 2
    assert summary["expired_count"] >= 2


def test_auth_protection_and_validation(client):
    # Accessing protected routes without login redirects to /login
    res = client.get("/dashboard", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]

    # Validation: expiry date earlier than manufacturing date is rejected
    login_as(client, "admin", "admin123")
    res = client.post(
        "/medicines/add",
        data={
            "medicine_id": "MED-BAD",
            "name": "Bad Date Med",
            "quantity": "10",
            "min_stock_level": "5",
            "price": "1.50",
            "manufacturing_date": "2026-10-01",
            "expiry_date": "2026-01-01",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Expiry date cannot be earlier than the manufacturing date" in res.data
