"""
seed_data.py
------------
Populates MediStock with a default demo user and realistic sample medicines
when the database is empty.

Using dates relative to today ensures that Dashboard alerts for
healthy stock, low stock, nearing expiry, and expired items always work
out of the box for testing.
"""

from datetime import date, timedelta
from werkzeug.security import generate_password_hash


def get_sample_medicines(today=None):
    """Return 8 sample medicines covering all stock and expiry states."""
    today = today or date.today()

    def fmt(days_offset):
        return (today + timedelta(days=days_offset)).strftime("%Y-%m-%d")

    return [
        {
            "medicine_id": "MED-1001",
            "name": "Paracetamol 500mg",
            "category": "Pain Relief",
            "quantity": 180,
            "min_stock_level": 30,
            "price": 2.50,
            "manufacturing_date": fmt(-180),
            "expiry_date": fmt(365),
        },
        {
            "medicine_id": "MED-1002",
            "name": "Amoxicillin 250mg",
            "category": "Antibiotic",
            "quantity": 12,  # Low stock (< 25)
            "min_stock_level": 25,
            "price": 6.75,
            "manufacturing_date": fmt(-120),
            "expiry_date": fmt(240),
        },
        {
            "medicine_id": "MED-1003",
            "name": "Insulin Glargine 100U/ml",
            "category": "Diabetes",
            "quantity": 40,
            "min_stock_level": 15,
            "price": 32.00,
            "manufacturing_date": fmt(-300),
            "expiry_date": fmt(12),  # Nearing expiry (<= 30 days)
        },
        {
            "medicine_id": "MED-1004",
            "name": "Cough Syrup Dextromethorphan",
            "category": "Syrup",
            "quantity": 18,
            "min_stock_level": 10,
            "price": 8.40,
            "manufacturing_date": fmt(-400),
            "expiry_date": fmt(-15),  # Expired
        },
        {
            "medicine_id": "MED-1005",
            "name": "Azithromycin 500mg",
            "category": "Antibiotic",
            "quantity": 0,  # Out of stock & low stock
            "min_stock_level": 20,
            "price": 9.20,
            "manufacturing_date": fmt(-90),
            "expiry_date": fmt(290),
        },
        {
            "medicine_id": "MED-1006",
            "name": "Cetirizine 10mg",
            "category": "Allergy",
            "quantity": 95,
            "min_stock_level": 20,
            "price": 3.10,
            "manufacturing_date": fmt(-150),
            "expiry_date": fmt(420),
        },
        {
            "medicine_id": "MED-1007",
            "name": "Vitamin D3 60000 IU",
            "category": "Supplement",
            "quantity": 9,  # Low stock + Nearing expiry
            "min_stock_level": 15,
            "price": 5.50,
            "manufacturing_date": fmt(-330),
            "expiry_date": fmt(21),
        },
        {
            "medicine_id": "MED-1008",
            "name": "Aspirin 75mg",
            "category": "Cardiac",
            "quantity": 25,
            "min_stock_level": 20,
            "price": 1.80,
            "manufacturing_date": fmt(-450),
            "expiry_date": fmt(-40),  # Expired
        },
    ]


def seed_initial_data(db):
    """
    Create a default demo user (admin / admin123) and sample medicines
    only if the database currently has no users and no medicines.
    """
    if db.count_users() == 0:
        db.create_user(
            username="admin",
            password_hash=generate_password_hash("admin123"),
            full_name="Store Administrator",
            email="admin@medistock.local",
            role="Admin",
        )

    existing_medicines = db.get_all_medicines()
    if len(existing_medicines) == 0:
        for med in get_sample_medicines():
            db.add_medicine(med)
        db.add_alert_log(
            "SYSTEM_SEED",
            "Loaded 8 sample medicines for testing stock and expiry alerts.",
        )
