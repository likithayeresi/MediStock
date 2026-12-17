"""
monitoring.py
-------------
Automatic stock and expiry monitoring logic for MediStock.

Analyzes every medicine record to compute:
- Low-stock status (quantity < min_stock_level) and Out-of-stock (quantity == 0)
- Expiry status (Expired vs. Nearing Expiry vs. Safe)
- Dashboard KPI summary numbers
"""

from datetime import date, datetime

from config import Config


def parse_date(date_str):
    """Convert a 'YYYY-MM-DD' string into a Python date object."""
    return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()


def evaluate_medicine(medicine, today=None, expiry_warning_days=None):
    """
    Return a copy of the medicine dictionary enriched with live status flags:
    - is_out_of_stock
    - is_low_stock
    - is_expired
    - is_nearing_expiry
    - days_to_expiry
    - stock_badge / expiry_badge (for color-coded Bootstrap UI badges)
    """
    today = today or date.today()
    warning_days = (
        Config.EXPIRY_WARNING_DAYS if expiry_warning_days is None else expiry_warning_days
    )

    med = dict(medicine)
    qty = int(med.get("quantity", 0))
    min_level = int(med.get("min_stock_level", Config.DEFAULT_MIN_STOCK))

    # 1. Stock level check
    med["is_out_of_stock"] = qty <= 0
    med["is_low_stock"] = qty < min_level

    if med["is_out_of_stock"]:
        med["stock_status"] = "Out of Stock"
        med["stock_badge"] = "danger"
    elif med["is_low_stock"]:
        med["stock_status"] = "Low Stock"
        med["stock_badge"] = "warning"
    else:
        med["stock_status"] = "In Stock"
        med["stock_badge"] = "success"

    # 2. Expiry date check
    try:
        exp_date = parse_date(med["expiry_date"])
        days_left = (exp_date - today).days
    except (ValueError, KeyError, TypeError):
        days_left = 0

    med["days_to_expiry"] = days_left
    med["is_expired"] = days_left < 0
    med["is_nearing_expiry"] = 0 <= days_left <= warning_days

    if med["is_expired"]:
        med["expiry_status"] = "Expired"
        med["expiry_badge"] = "danger"
    elif med["is_nearing_expiry"]:
        med["expiry_status"] = f"Expiring in {days_left}d"
        med["expiry_badge"] = "warning"
    else:
        med["expiry_status"] = "Valid"
        med["expiry_badge"] = "success"

    # Combined priority flag for easy row highlighting
    med["needs_attention"] = med["is_expired"] or med["is_low_stock"] or med["is_nearing_expiry"]
    return med


def analyze_inventory(medicines, today=None, expiry_warning_days=None):
    """
    Evaluate all medicines and build summary counts and filtered lists
    for the Dashboard, Alerts, and Reports pages.
    """
    evaluated = [
        evaluate_medicine(m, today=today, expiry_warning_days=expiry_warning_days)
        for m in medicines
    ]

    low_stock_list = [m for m in evaluated if m["is_low_stock"]]
    expired_list = [m for m in evaluated if m["is_expired"]]
    nearing_expiry_list = [m for m in evaluated if m["is_nearing_expiry"]]
    in_stock_list = [m for m in evaluated if not m["is_out_of_stock"]]

    total_units = sum(int(m.get("quantity", 0)) for m in evaluated)
    total_inventory_value = round(
        sum(int(m.get("quantity", 0)) * float(m.get("price", 0)) for m in evaluated), 2
    )

    summary = {
        "total_medicines": len(evaluated),
        "available_stock_units": total_units,
        "available_medicine_types": len(in_stock_list),
        "low_stock_count": len(low_stock_list),
        "expired_count": len(expired_list),
        "nearing_expiry_count": len(nearing_expiry_list),
        "healthy_count": len(
            [m for m in evaluated if not m["is_low_stock"] and not m["is_expired"] and not m["is_nearing_expiry"]]
        ),
        "total_inventory_value": total_inventory_value,
    }

    return {
        "medicines": evaluated,
        "summary": summary,
        "low_stock": low_stock_list,
        "expired": expired_list,
        "nearing_expiry": nearing_expiry_list,
    }
