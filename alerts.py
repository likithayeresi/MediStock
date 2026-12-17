"""
alerts.py
---------
Handles:
1. Email notifications for low-stock and expiry alerts (via SMTP).
2. Generating CSV reports and optionally uploading them to Amazon S3.
"""

import csv
from datetime import datetime
from email.message import EmailMessage
import io
import os
import smtplib

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from config import Config


def build_alert_email_body(analysis):
    """Create a clear, human-readable email body summarizing stock & expiry warnings."""
    low_stock = analysis["low_stock"]
    expired = analysis["expired"]
    nearing = analysis["nearing_expiry"]

    lines = [
        "MediStock Automated Inventory Alert Report",
        f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 55,
        "",
    ]

    if expired:
        lines.append(f"[CRITICAL] EXPIRED MEDICINES ({len(expired)}):")
        for med in expired:
            lines.append(
                f"  - {med['name']} (ID: {med['medicine_id']}) | Qty: {med['quantity']} | Expired: {med['expiry_date']}"
            )
        lines.append("")

    if low_stock:
        lines.append(f"[WARNING] LOW STOCK MEDICINES ({len(low_stock)}):")
        for med in low_stock:
            lines.append(
                f"  - {med['name']} (ID: {med['medicine_id']}) | Qty: {med['quantity']} (Min: {med['min_stock_level']})"
            )
        lines.append("")

    if nearing:
        lines.append(f"[NOTICE] MEDICINES NEARING EXPIRY ({len(nearing)}):")
        for med in nearing:
            lines.append(
                f"  - {med['name']} (ID: {med['medicine_id']}) | Days left: {med['days_to_expiry']} | Expiry: {med['expiry_date']}"
            )
        lines.append("")

    if not (expired or low_stock or nearing):
        lines.append("All medicines are healthy in stock and within valid expiry dates.")

    lines.append("Please log in to the MediStock dashboard to take action.")
    return "\n".join(lines)


def send_alert_email(analysis, db=None, recipient_override=None):
    """
    Send an email alert if ENABLE_EMAIL_ALERTS=True and SMTP settings are filled.
    Otherwise, record a simulated alert in the database/logs so beginners can test safely.

    Returns a tuple: (success: bool, status_message: str)
    """
    recipient = (recipient_override or Config.ALERT_RECIPIENT_EMAIL).strip()
    body = build_alert_email_body(analysis)
    summary = analysis["summary"]
    subject = (
        f"[MediStock Alert] {summary['low_stock_count']} Low Stock, "
        f"{summary['expired_count']} Expired, {summary['nearing_expiry_count']} Nearing Expiry"
    )

    if not Config.ENABLE_EMAIL_ALERTS:
        msg = (
            "Email alert simulated (set ENABLE_EMAIL_ALERTS=True and SMTP settings in .env "
            "to deliver real emails)."
        )
        if db:
            db.add_alert_log("EMAIL_SIMULATED", f"{subject} -> {msg}")
        return True, msg

    if not (Config.SMTP_USER and Config.SMTP_PASSWORD and recipient):
        msg = "SMTP credentials or ALERT_RECIPIENT_EMAIL are missing in .env."
        if db:
            db.add_alert_log("EMAIL_FAILED", msg)
        return False, msg

    try:
        email_msg = EmailMessage()
        email_msg["Subject"] = subject
        email_msg["From"] = Config.SMTP_USER
        email_msg["To"] = recipient
        email_msg.set_content(body)

        with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
            server.send_message(email_msg)

        msg = f"Alert email sent successfully to {recipient}."
        if db:
            db.add_alert_log("EMAIL_SENT", msg)
        return True, msg
    except Exception as exc:
        msg = f"Failed to send email: {exc}"
        if db:
            db.add_alert_log("EMAIL_FAILED", msg)
        return False, msg


def generate_csv_content(medicines):
    """Convert a list of medicine dictionaries into CSV text."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "Medicine ID",
            "Name",
            "Category",
            "Quantity",
            "Min Stock Level",
            "Price",
            "Manufacturing Date",
            "Expiry Date",
            "Stock Status",
            "Expiry Status",
        ]
    )

    for med in medicines:
        writer.writerow(
            [
                med.get("medicine_id", ""),
                med.get("name", ""),
                med.get("category", "General"),
                med.get("quantity", 0),
                med.get("min_stock_level", Config.DEFAULT_MIN_STOCK),
                med.get("price", 0.0),
                med.get("manufacturing_date", ""),
                med.get("expiry_date", ""),
                med.get("stock_status", ""),
                med.get("expiry_status", ""),
            ]
        )

    return output.getvalue()


def save_report_file(report_name, csv_content):
    """
    Save the generated CSV report locally in exports/, and if USE_AWS_S3=True,
    upload it to Amazon S3 as well.

    Returns dict with local_path and optional s3_url/status.
    """
    os.makedirs(Config.EXPORTS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"medistock_{report_name}_{timestamp}.csv"
    local_path = os.path.join(Config.EXPORTS_DIR, filename)

    with open(local_path, "w", encoding="utf-8", newline="") as file:
        file.write(csv_content)

    result = {
        "filename": filename,
        "local_path": local_path,
        "s3_uploaded": False,
        "s3_message": "Saved locally (set USE_AWS_S3=True in .env to also upload to Amazon S3).",
    }

    if Config.USE_AWS_S3:
        try:
            boto_kwargs = {"region_name": Config.AWS_REGION}
            if Config.AWS_ACCESS_KEY_ID and Config.AWS_SECRET_ACCESS_KEY:
                boto_kwargs["aws_access_key_id"] = Config.AWS_ACCESS_KEY_ID
                boto_kwargs["aws_secret_access_key"] = Config.AWS_SECRET_ACCESS_KEY

            s3_client = boto3.client("s3", **boto_kwargs)
            s3_key = f"reports/{filename}"
            s3_client.put_object(
                Bucket=Config.S3_BUCKET_NAME,
                Key=s3_key,
                Body=csv_content.encode("utf-8"),
                ContentType="text/csv",
            )
            result["s3_uploaded"] = True
            result["s3_message"] = f"Uploaded to s3://{Config.S3_BUCKET_NAME}/{s3_key}"
        except (BotoCoreError, ClientError) as exc:
            result["s3_message"] = f"S3 upload failed: {exc}"

    return result
