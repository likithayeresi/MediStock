"""
app.py
------
Main Flask application for MediStock:
Cloud-Based Medical Inventory Management and Automated Stock Monitoring System.

Run locally:
    python app.py
"""

from functools import wraps
import uuid

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from alerts import generate_csv_content, save_report_file, send_alert_email
from config import Config
from database import get_database
from monitoring import analyze_inventory, evaluate_medicine, parse_date
from seed_data import seed_initial_data


def login_required(view_func):
    """Decorator that protects routes so only logged-in users can access them."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "username" not in session:
            flash("Please log in to access MediStock.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped_view


def _log_medicine_warnings(db, med):
    """Automatically write alert log entries when a medicine is low stock or expired."""
    evaluated = evaluate_medicine(med)
    if evaluated["is_expired"]:
        db.add_alert_log(
            "EXPIRED",
            f"{evaluated['name']} expired on {evaluated['expiry_date']}.",
            medicine_id=evaluated["medicine_id"],
            medicine_name=evaluated["name"],
        )
    elif evaluated["is_nearing_expiry"]:
        db.add_alert_log(
            "EXPIRY_WARNING",
            f"{evaluated['name']} expires in {evaluated['days_to_expiry']} day(s).",
            medicine_id=evaluated["medicine_id"],
            medicine_name=evaluated["name"],
        )

    if evaluated["is_out_of_stock"]:
        db.add_alert_log(
            "OUT_OF_STOCK",
            f"{evaluated['name']} is out of stock (0 units left).",
            medicine_id=evaluated["medicine_id"],
            medicine_name=evaluated["name"],
        )
    elif evaluated["is_low_stock"]:
        db.add_alert_log(
            "LOW_STOCK",
            f"{evaluated['name']} dropped to {evaluated['quantity']} units (min: {evaluated['min_stock_level']}).",
            medicine_id=evaluated["medicine_id"],
            medicine_name=evaluated["name"],
        )


def _validate_medicine_form(form_data, existing_id=None):
    """Validate add/edit medicine form fields and return (data_dict, error_message)."""
    med_id = (existing_id or form_data.get("medicine_id", "")).strip()
    if not med_id:
        med_id = f"MED-{str(uuid.uuid4())[:4].upper()}"

    name = form_data.get("name", "").strip()
    category = form_data.get("category", "General").strip() or "General"
    mfg_date_str = form_data.get("manufacturing_date", "").strip()
    exp_date_str = form_data.get("expiry_date", "").strip()

    if not name:
        return None, "Medicine name is required."

    try:
        quantity = int(form_data.get("quantity", 0))
        min_stock_level = int(form_data.get("min_stock_level", Config.DEFAULT_MIN_STOCK))
        price = float(form_data.get("price", 0))
    except ValueError:
        return None, "Quantity, minimum stock level, and price must be valid numbers."

    if quantity < 0 or min_stock_level < 0 or price < 0:
        return None, "Quantity, minimum stock level, and price cannot be negative."

    try:
        mfg_date = parse_date(mfg_date_str)
        exp_date = parse_date(exp_date_str)
    except ValueError:
        return None, "Please enter valid Manufacturing and Expiry dates (YYYY-MM-DD)."

    if exp_date < mfg_date:
        return None, "Expiry date cannot be earlier than the manufacturing date."

    return {
        "medicine_id": med_id,
        "name": name,
        "category": category,
        "quantity": quantity,
        "min_stock_level": min_stock_level,
        "price": round(price, 2),
        "manufacturing_date": mfg_date_str,
        "expiry_date": exp_date_str,
    }, None


def create_app(db_path=None, seed_data=True):
    """Application factory that creates and configures the Flask app."""
    app = Flask(__name__)
    app.config.from_object(Config)

    # Connect to either Local SQLite or Amazon DynamoDB
    db = get_database(db_path=db_path)
    app.extensions["medistock_db"] = db

    if seed_data:
        seed_initial_data(db)

    @app.context_processor
    def inject_global_context():
        """Make common status values available to every HTML template (sidebar badges, etc.)."""
        ctx = {
            "db_backend": db.backend_name,
            "s3_enabled": Config.USE_AWS_S3,
            "email_enabled": Config.ENABLE_EMAIL_ALERTS,
            "expiry_warning_days": Config.EXPIRY_WARNING_DAYS,
            "alert_badge_count": 0,
        }
        if "username" in session:
            analysis = analyze_inventory(db.get_all_medicines())
            s = analysis["summary"]
            ctx["alert_badge_count"] = (
                s["low_stock_count"] + s["expired_count"] + s["nearing_expiry_count"]
            )
        return ctx

    # ==================== Authentication Routes ====================

    @app.route("/")
    def index():
        if "username" in session:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if "username" in session:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")

            user = db.get_user(username)
            if user and check_password_hash(user["password_hash"], password):
                session["username"] = user["username"]
                session["full_name"] = user.get("full_name", user["username"])
                session["role"] = user.get("role", "Pharmacist")
                flash(f"Welcome back, {session['full_name']}!", "success")
                return redirect(url_for("dashboard"))

            flash("Invalid username or password. Please try again.", "danger")

        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if "username" in session:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            username = request.form.get("username", "").strip().lower()
            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not (full_name and username and email and password):
                flash("All fields are required for registration.", "danger")
                return render_template("register.html")

            if len(password) < 6:
                flash("Password must be at least 6 characters long.", "danger")
                return render_template("register.html")

            if password != confirm_password:
                flash("Passwords do not match.", "danger")
                return render_template("register.html")

            password_hash = generate_password_hash(password)
            created = db.create_user(
                username=username,
                password_hash=password_hash,
                full_name=full_name,
                email=email,
            )
            if not created:
                flash(f"Username '{username}' is already taken.", "warning")
                return render_template("register.html")

            flash("Account created successfully! Please log in.", "success")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    # ==================== Dashboard Route ====================

    @app.route("/dashboard")
    @login_required
    def dashboard():
        medicines = db.get_all_medicines()
        analysis = analyze_inventory(medicines)
        recent_logs = db.get_alert_logs(limit=6)
        return render_template(
            "dashboard.html",
            summary=analysis["summary"],
            low_stock=analysis["low_stock"],
            expired=analysis["expired"],
            nearing_expiry=analysis["nearing_expiry"],
            recent_logs=recent_logs,
        )

    # ==================== Medicine Management Routes ====================

    @app.route("/medicines")
    @login_required
    def medicines_list():
        search_query = request.args.get("search", "").strip()
        status_filter = request.args.get("filter", "all").strip()

        raw_medicines = db.get_all_medicines(search_query=search_query)
        analysis = analyze_inventory(raw_medicines)
        items = analysis["medicines"]

        if status_filter == "low_stock":
            items = [m for m in items if m["is_low_stock"]]
        elif status_filter == "expired":
            items = [m for m in items if m["is_expired"]]
        elif status_filter == "nearing_expiry":
            items = [m for m in items if m["is_nearing_expiry"]]
        elif status_filter == "in_stock":
            items = [m for m in items if not m["is_low_stock"] and not m["is_expired"]]

        return render_template(
            "medicines.html",
            medicines=items,
            summary=analysis["summary"],
            search_query=search_query,
            status_filter=status_filter,
        )

    @app.route("/medicines/add", methods=["GET", "POST"])
    @login_required
    def add_medicine():
        if request.method == "POST":
            med_data, error = _validate_medicine_form(request.form)
            if error:
                flash(error, "danger")
                return render_template("medicine_form.html", mode="add", medicine=request.form)

            success, message = db.add_medicine(med_data)
            if not success:
                flash(message, "danger")
                return render_template("medicine_form.html", mode="add", medicine=request.form)

            _log_medicine_warnings(db, med_data)
            flash(f"Medicine '{med_data['name']}' added successfully!", "success")
            return redirect(url_for("medicines_list"))

        return render_template(
            "medicine_form.html",
            mode="add",
            medicine={"min_stock_level": Config.DEFAULT_MIN_STOCK},
        )

    @app.route("/medicines/edit/<medicine_id>", methods=["GET", "POST"])
    @login_required
    def edit_medicine(medicine_id):
        existing = db.get_medicine(medicine_id)
        if not existing:
            flash(f"Medicine '{medicine_id}' was not found.", "danger")
            return redirect(url_for("medicines_list"))

        if request.method == "POST":
            med_data, error = _validate_medicine_form(request.form, existing_id=medicine_id)
            if error:
                flash(error, "danger")
                return render_template("medicine_form.html", mode="edit", medicine=med_data or existing)

            success, message = db.update_medicine(medicine_id, med_data)
            if not success:
                flash(message, "danger")
                return render_template("medicine_form.html", mode="edit", medicine=med_data)

            _log_medicine_warnings(db, med_data)
            flash(f"Medicine '{med_data['name']}' updated successfully!", "success")
            return redirect(url_for("medicines_list"))

        return render_template("medicine_form.html", mode="edit", medicine=existing)

    @app.route("/medicines/adjust/<medicine_id>", methods=["POST"])
    @login_required
    def adjust_stock(medicine_id):
        existing = db.get_medicine(medicine_id)
        if not existing:
            if request.is_json:
                return jsonify({"error": "Medicine not found"}), 404
            flash("Medicine not found.", "danger")
            return redirect(url_for("medicines_list"))

        try:
            if request.is_json:
                delta = int(request.get_json().get("delta", 0))
            else:
                delta = int(request.form.get("delta", 0))
        except (TypeError, ValueError):
            if request.is_json:
                return jsonify({"error": "Invalid stock adjustment amount"}), 400
            flash("Invalid stock adjustment amount.", "danger")
            return redirect(url_for("medicines_list"))

        new_qty = max(0, int(existing["quantity"]) + delta)
        updated = dict(existing)
        updated["quantity"] = new_qty

        db.update_medicine(medicine_id, updated)
        evaluated = evaluate_medicine(updated)

        if evaluated["is_low_stock"]:
            _log_medicine_warnings(db, updated)

        if request.is_json:
            return jsonify({"success": True, "medicine": evaluated})

        action_word = "added to" if delta >= 0 else "removed from"
        flash(
            f"Updated {updated['name']} stock ({abs(delta)} {action_word} inventory; new qty: {new_qty}).",
            "info" if not evaluated["is_low_stock"] else "warning",
        )
        return redirect(url_for("medicines_list"))

    @app.route("/medicines/delete/<medicine_id>", methods=["POST"])
    @login_required
    def delete_medicine(medicine_id):
        deleted = db.delete_medicine(medicine_id)
        if deleted:
            flash(f"Medicine '{medicine_id}' deleted.", "info")
        else:
            flash(f"Medicine '{medicine_id}' could not be found.", "warning")
        return redirect(url_for("medicines_list"))

    # ==================== Reports & S3 Export Routes ====================

    @app.route("/reports")
    @login_required
    def reports():
        medicines = db.get_all_medicines()
        analysis = analyze_inventory(medicines)
        return render_template(
            "reports.html",
            summary=analysis["summary"],
            all_medicines=analysis["medicines"],
            low_stock=analysis["low_stock"],
            expired=analysis["expired"],
            nearing_expiry=analysis["nearing_expiry"],
        )

    def _get_report_rows(report_type):
        analysis = analyze_inventory(db.get_all_medicines())
        mapping = {
            "all": analysis["medicines"],
            "low_stock": analysis["low_stock"],
            "expired": analysis["expired"],
            "nearing_expiry": analysis["nearing_expiry"],
        }
        return mapping.get(report_type, analysis["medicines"])

    @app.route("/reports/export/<report_type>")
    @login_required
    def export_report(report_type):
        rows = _get_report_rows(report_type)
        csv_content = generate_csv_content(rows)
        saved = save_report_file(report_type, csv_content)

        return Response(
            csv_content,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename={saved['filename']}"
            },
        )

    @app.route("/reports/upload-s3/<report_type>", methods=["POST"])
    @login_required
    def upload_report_s3(report_type):
        rows = _get_report_rows(report_type)
        csv_content = generate_csv_content(rows)
        saved = save_report_file(report_type, csv_content)

        db.add_alert_log(
            "REPORT_EXPORT",
            f"Generated {report_type} report ({saved['filename']}): {saved['s3_message']}",
        )
        flash(
            f"Report '{saved['filename']}' saved! {saved['s3_message']}",
            "success" if saved["s3_uploaded"] else "info",
        )
        return redirect(url_for("reports"))

    # ==================== Alerts & Email Monitoring Routes ====================

    @app.route("/alerts")
    @login_required
    def alerts_page():
        analysis = analyze_inventory(db.get_all_medicines())
        logs = db.get_alert_logs(limit=40)
        return render_template(
            "alerts.html",
            summary=analysis["summary"],
            low_stock=analysis["low_stock"],
            expired=analysis["expired"],
            nearing_expiry=analysis["nearing_expiry"],
            logs=logs,
            default_recipient=Config.ALERT_RECIPIENT_EMAIL,
        )

    @app.route("/alerts/send", methods=["POST"])
    @login_required
    def send_alerts_now():
        recipient = request.form.get("recipient_email", "").strip() or None
        analysis = analyze_inventory(db.get_all_medicines())

        for med in analysis["low_stock"] + analysis["expired"]:
            _log_medicine_warnings(db, med)

        success, message = send_alert_email(analysis, db=db, recipient_override=recipient)
        flash(message, "success" if success else "danger")
        return redirect(url_for("alerts_page"))

    # ==================== JSON Summary API for Charts ====================

    @app.route("/api/monitoring-summary")
    @login_required
    def api_monitoring_summary():
        analysis = analyze_inventory(db.get_all_medicines())
        return jsonify(analysis["summary"])

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
