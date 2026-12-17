"""
database.py
-----------
Unified database layer for MediStock.

Supports two storage backends using the exact same methods:
1. LocalSQLiteDatabase  -> Uses a local SQLite file (great for running locally without AWS).
2. DynamoDBDatabase     -> Uses Amazon DynamoDB via boto3 (for AWS cloud deployment).

Switch between them by setting USE_AWS_DYNAMODB=True or False in .env.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import sqlite3
import uuid

import boto3
from botocore.exceptions import ClientError

from config import Config


def _now_iso():
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _clean_dynamodb_item(item):
    """
    Convert DynamoDB Decimal values into standard Python int or float
    so Jinja templates and JSON responses can use them easily.
    """
    if not item:
        return None
    cleaned = {}
    for key, value in item.items():
        if isinstance(value, Decimal):
            cleaned[key] = int(value) if value % 1 == 0 else float(value)
        else:
            cleaned[key] = value
    return cleaned


class LocalSQLiteDatabase:
    """Local SQLite storage backend with the same interface as DynamoDBDatabase."""

    def __init__(self, db_path=None):
        self.db_path = db_path or Config.LOCAL_DB_PATH
        self.backend_name = "Local SQLite"
        self.init_tables()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Access columns by name like dictionaries
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_tables(self):
        """Create local database tables if they do not exist yet."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    role TEXT DEFAULT 'Pharmacist',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS medicines (
                    medicine_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT DEFAULT 'General',
                    quantity INTEGER NOT NULL,
                    min_stock_level INTEGER NOT NULL,
                    price REAL NOT NULL,
                    manufacturing_date TEXT NOT NULL,
                    expiry_date TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alert_logs (
                    alert_id TEXT PRIMARY KEY,
                    alert_type TEXT NOT NULL,
                    medicine_id TEXT,
                    medicine_name TEXT,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    # ---------- User Methods ----------

    def get_user(self, username):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username.strip().lower(),)
            ).fetchone()
            return dict(row) if row else None

    def create_user(self, username, password_hash, full_name, email, role="Pharmacist"):
        username_clean = username.strip().lower()
        if self.get_user(username_clean):
            return False
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, email, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username_clean, password_hash, full_name.strip(), email.strip(), role, _now_iso()),
            )
            conn.commit()
        return True

    def count_users(self):
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
            return row["total"] if row else 0

    # ---------- Medicine Methods ----------

    def get_all_medicines(self, search_query=""):
        with self._connect() as conn:
            if search_query:
                pattern = f"%{search_query.strip()}%"
                rows = conn.execute(
                    """
                    SELECT * FROM medicines
                    WHERE name LIKE ? OR medicine_id LIKE ? OR category LIKE ?
                    ORDER BY name ASC
                    """,
                    (pattern, pattern, pattern),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM medicines ORDER BY name ASC").fetchall()
            return [dict(row) for row in rows]

    def get_medicine(self, medicine_id):
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM medicines WHERE medicine_id = ?", (medicine_id.strip(),)
            ).fetchone()
            return dict(row) if row else None

    def add_medicine(self, medicine_data):
        med_id = medicine_data["medicine_id"].strip()
        if self.get_medicine(med_id):
            return False, f"Medicine ID '{med_id}' already exists."

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO medicines (
                    medicine_id, name, category, quantity, min_stock_level,
                    price, manufacturing_date, expiry_date, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    med_id,
                    medicine_data["name"].strip(),
                    medicine_data.get("category", "General").strip() or "General",
                    int(medicine_data["quantity"]),
                    int(medicine_data.get("min_stock_level", Config.DEFAULT_MIN_STOCK)),
                    float(medicine_data["price"]),
                    medicine_data["manufacturing_date"].strip(),
                    medicine_data["expiry_date"].strip(),
                    _now_iso(),
                ),
            )
            conn.commit()
        return True, "Medicine added successfully."

    def update_medicine(self, medicine_id, updated_data):
        med_id = medicine_id.strip()
        if not self.get_medicine(med_id):
            return False, f"Medicine ID '{med_id}' not found."

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE medicines
                SET name = ?, category = ?, quantity = ?, min_stock_level = ?,
                    price = ?, manufacturing_date = ?, expiry_date = ?, updated_at = ?
                WHERE medicine_id = ?
                """,
                (
                    updated_data["name"].strip(),
                    updated_data.get("category", "General").strip() or "General",
                    int(updated_data["quantity"]),
                    int(updated_data.get("min_stock_level", Config.DEFAULT_MIN_STOCK)),
                    float(updated_data["price"]),
                    updated_data["manufacturing_date"].strip(),
                    updated_data["expiry_date"].strip(),
                    _now_iso(),
                    med_id,
                ),
            )
            conn.commit()
        return True, "Medicine updated successfully."

    def delete_medicine(self, medicine_id):
        med_id = medicine_id.strip()
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM medicines WHERE medicine_id = ?", (med_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ---------- Alert Log Methods ----------

    def add_alert_log(self, alert_type, message, medicine_id="", medicine_name=""):
        alert_id = str(uuid.uuid4())[:8].upper()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alert_logs (alert_id, alert_type, medicine_id, medicine_name, message, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (alert_id, alert_type, medicine_id, medicine_name, message, _now_iso()),
            )
            conn.commit()
        return alert_id

    def get_alert_logs(self, limit=50):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alert_logs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(row) for row in rows]


class DynamoDBDatabase:
    """Amazon DynamoDB backend using boto3."""

    def __init__(self):
        self.backend_name = "Amazon DynamoDB"
        boto_kwargs = {"region_name": Config.AWS_REGION}

        # Use explicit keys if provided; otherwise boto3 automatically uses
        # the EC2 IAM Role or local AWS CLI profile (~/.aws/credentials).
        if Config.AWS_ACCESS_KEY_ID and Config.AWS_SECRET_ACCESS_KEY:
            boto_kwargs["aws_access_key_id"] = Config.AWS_ACCESS_KEY_ID
            boto_kwargs["aws_secret_access_key"] = Config.AWS_SECRET_ACCESS_KEY

        if Config.DYNAMODB_ENDPOINT_URL:
            boto_kwargs["endpoint_url"] = Config.DYNAMODB_ENDPOINT_URL

        self.dynamodb = boto3.resource("dynamodb", **boto_kwargs)
        self.users_table = self.dynamodb.Table(Config.DYNAMODB_USERS_TABLE)
        self.medicines_table = self.dynamodb.Table(Config.DYNAMODB_MEDICINES_TABLE)
        self.alerts_table = self.dynamodb.Table("MediStock_Alerts")

    # ---------- User Methods ----------

    def get_user(self, username):
        response = self.users_table.get_item(Key={"username": username.strip().lower()})
        return _clean_dynamodb_item(response.get("Item"))

    def create_user(self, username, password_hash, full_name, email, role="Pharmacist"):
        username_clean = username.strip().lower()
        try:
            self.users_table.put_item(
                Item={
                    "username": username_clean,
                    "password_hash": password_hash,
                    "full_name": full_name.strip(),
                    "email": email.strip(),
                    "role": role,
                    "created_at": _now_iso(),
                },
                ConditionExpression="attribute_not_exists(username)",
            )
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def count_users(self):
        response = self.users_table.scan(Select="COUNT")
        return response.get("Count", 0)

    # ---------- Medicine Methods ----------

    def get_all_medicines(self, search_query=""):
        items = []
        response = self.medicines_table.scan()
        items.extend(response.get("Items", []))

        # Handle DynamoDB pagination if table has many items
        while "LastEvaluatedKey" in response:
            response = self.medicines_table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
            items.extend(response.get("Items", []))

        cleaned = [_clean_dynamodb_item(item) for item in items]
        if search_query:
            q = search_query.strip().lower()
            cleaned = [
                m
                for m in cleaned
                if q in m.get("name", "").lower()
                or q in m.get("medicine_id", "").lower()
                or q in m.get("category", "").lower()
            ]
        cleaned.sort(key=lambda m: m.get("name", "").lower())
        return cleaned

    def get_medicine(self, medicine_id):
        response = self.medicines_table.get_item(Key={"medicine_id": medicine_id.strip()})
        return _clean_dynamodb_item(response.get("Item"))

    def add_medicine(self, medicine_data):
        med_id = medicine_data["medicine_id"].strip()
        try:
            self.medicines_table.put_item(
                Item={
                    "medicine_id": med_id,
                    "name": medicine_data["name"].strip(),
                    "category": medicine_data.get("category", "General").strip() or "General",
                    "quantity": int(medicine_data["quantity"]),
                    "min_stock_level": int(
                        medicine_data.get("min_stock_level", Config.DEFAULT_MIN_STOCK)
                    ),
                    # DynamoDB requires Decimal instead of Python float
                    "price": Decimal(str(round(float(medicine_data["price"]), 2))),
                    "manufacturing_date": medicine_data["manufacturing_date"].strip(),
                    "expiry_date": medicine_data["expiry_date"].strip(),
                    "updated_at": _now_iso(),
                },
                ConditionExpression="attribute_not_exists(medicine_id)",
            )
            return True, "Medicine added successfully."
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False, f"Medicine ID '{med_id}' already exists."
            raise

    def update_medicine(self, medicine_id, updated_data):
        med_id = medicine_id.strip()
        if not self.get_medicine(med_id):
            return False, f"Medicine ID '{med_id}' not found."

        self.medicines_table.put_item(
            Item={
                "medicine_id": med_id,
                "name": updated_data["name"].strip(),
                "category": updated_data.get("category", "General").strip() or "General",
                "quantity": int(updated_data["quantity"]),
                "min_stock_level": int(
                    updated_data.get("min_stock_level", Config.DEFAULT_MIN_STOCK)
                ),
                "price": Decimal(str(round(float(updated_data["price"]), 2))),
                "manufacturing_date": updated_data["manufacturing_date"].strip(),
                "expiry_date": updated_data["expiry_date"].strip(),
                "updated_at": _now_iso(),
            }
        )
        return True, "Medicine updated successfully."

    def delete_medicine(self, medicine_id):
        med_id = medicine_id.strip()
        if not self.get_medicine(med_id):
            return False
        self.medicines_table.delete_item(Key={"medicine_id": med_id})
        return True

    # ---------- Alert Log Methods ----------

    def add_alert_log(self, alert_type, message, medicine_id="", medicine_name=""):
        alert_id = str(uuid.uuid4())[:8].upper()
        try:
            self.alerts_table.put_item(
                Item={
                    "alert_id": alert_id,
                    "alert_type": alert_type,
                    "medicine_id": medicine_id,
                    "medicine_name": medicine_name,
                    "message": message,
                    "created_at": _now_iso(),
                }
            )
        except ClientError:
            # Do not crash if optional MediStock_Alerts table has not been created yet
            pass
        return alert_id

    def get_alert_logs(self, limit=50):
        try:
            response = self.alerts_table.scan()
            items = [_clean_dynamodb_item(i) for i in response.get("Items", [])]
            items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            return items[:limit]
        except ClientError:
            return []


def get_database(db_path=None):
    """Return either DynamoDBDatabase or LocalSQLiteDatabase based on configuration."""
    if Config.USE_AWS_DYNAMODB and db_path is None:
        return DynamoDBDatabase()
    return LocalSQLiteDatabase(db_path=db_path)
