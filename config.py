"""
config.py
---------
Central configuration file for MediStock.
Reads settings from environment variables (or a .env file if present)
so the same code works both locally and on AWS EC2.
"""

import os
from dotenv import load_dotenv

# Load variables from .env file into os.environ
load_dotenv()

# Base folder of this project
BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _str_to_bool(value, default=False):
    """Helper function to convert environment text ('true'/'false') into Python bool."""
    if value is None:
        return default
    return str(value).strip().lower() in ("true", "1", "yes", "on")


class Config:
    """Application settings used by Flask, Database, AWS, and Email modules."""

    # Flask security key (used to encrypt login session cookies)
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "medistock-dev-secret-key-change-in-prod")
    DEBUG = _str_to_bool(os.getenv("FLASK_DEBUG"), default=True)
    PORT = int(os.getenv("PORT", "5000"))

    # Local SQLite database file path (used when USE_AWS_DYNAMODB is False)
    LOCAL_DB_PATH = os.getenv("LOCAL_DB_PATH", os.path.join(BASE_DIR, "medistock_local.db"))

    # Local directory for saving exported CSV reports
    EXPORTS_DIR = os.path.join(BASE_DIR, "exports")

    # AWS Database toggle
    USE_AWS_DYNAMODB = _str_to_bool(os.getenv("USE_AWS_DYNAMODB"), default=False)
    AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
    AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "").strip() or None
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "").strip() or None

    # DynamoDB table names
    DYNAMODB_USERS_TABLE = os.getenv("DYNAMODB_USERS_TABLE", "MediStock_Users")
    DYNAMODB_MEDICINES_TABLE = os.getenv("DYNAMODB_MEDICINES_TABLE", "MediStock_Medicines")
    DYNAMODB_ENDPOINT_URL = os.getenv("DYNAMODB_ENDPOINT_URL", "").strip() or None

    # Amazon S3 settings for storing generated reports
    USE_AWS_S3 = _str_to_bool(os.getenv("USE_AWS_S3"), default=False)
    S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "medistock-reports-bucket")

    # Stock & Expiry monitoring defaults
    DEFAULT_MIN_STOCK = int(os.getenv("DEFAULT_MIN_STOCK", "20"))
    EXPIRY_WARNING_DAYS = int(os.getenv("EXPIRY_WARNING_DAYS", "30"))

    # Email notification settings (SMTP)
    ENABLE_EMAIL_ALERTS = _str_to_bool(os.getenv("ENABLE_EMAIL_ALERTS"), default=False)
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    ALERT_RECIPIENT_EMAIL = os.getenv("ALERT_RECIPIENT_EMAIL", "").strip()
