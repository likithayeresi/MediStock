# MediStock: Cloud-Based Medical Inventory Management & Automated Stock Monitoring System

MediStock is a beginner-friendly, full-stack web application built with **Python Flask**, **Bootstrap 5**, **JavaScript**, and **AWS Cloud Services (DynamoDB, S3, IAM, and EC2)**.

It helps pharmacies and medical stores manage medicine stocks, track expiry dates, receive automatic low-stock and expiry warnings, export reports, and deploy to the cloud.

---

## 1. Key Features

- **User Authentication**: Registration, login, password hashing, and logout (`admin` / `admin123` pre-seeded for quick testing).
- **Interactive Dashboard**: Displays Total Medicines, Available Stock, Low-Stock Medicines, Expired Medicines, Nearing Expiry Medicines, and an Inventory Health Chart.
- **Medicine Management**: Add, view, update, delete, search by name/ID/category, filter by status, and adjust stock quantities (`+` / `-`) in real time.
- **Automatic Stock & Expiry Monitoring**: Highlights medicines below their minimum stock level, expired medicines, and medicines expiring within 30 days.
- **Reports & Amazon S3 Export**: View All Stock, Low-Stock, Expired, and Nearing Expiry reports, download as CSV, or upload directly to Amazon S3.
- **Email Alerts**: Dispatches email notifications via SMTP (with safe local simulation mode when SMTP is not configured).

---

## 2. Complete Folder Structure & File Explanations

```text
medistock/
├── app.py                     # Main Flask server & all web routes (login, dashboard, CRUD, reports, alerts)
├── config.py                  # Loads settings from .env (database mode, AWS region, email & threshold settings)
├── database.py                # Unified database layer: switches cleanly between Local SQLite & AWS DynamoDB
├── monitoring.py              # Automatic monitoring logic: calculates low-stock, out-of-stock, expired & near-expiry status
├── alerts.py                  # Sends SMTP email alerts, builds CSV reports, and uploads reports to Amazon S3
├── seed_data.py               # Adds a default admin account and 8 realistic sample medicines on first run
├── aws_setup.py               # One-time setup script to create DynamoDB tables & the S3 bucket in your AWS account
├── wsgi.py                    # Production entry point used by Gunicorn on AWS EC2
├── test_app.py                # Automated pytest suite verifying login, CRUD, monitoring, reports, and alerts
├── requirements.txt           # List of Python libraries to install via pip
├── .env.example               # Template for environment variables (copy to .env to customize)
├── .gitignore                 # Keeps venv, .env, local .db files, and caches out of Git
├── README.md                  # This guide: setup, VS Code instructions, and file explanations
├── AWS_DEPLOYMENT_GUIDE.md    # Step-by-step instructions to connect AWS IAM, DynamoDB, S3, and deploy on EC2
├── static/
│   ├── css/
│   │   └── style.css          # Custom medical theme (blue, white, and light-green) + responsive layout styles
│   └── js/
│       └── main.js            # Mobile sidebar toggle, live table search, +/- stock buttons, delete confirm, Chart.js
└── templates/
    ├── base.html              # Shared page layout with navigation sidebar, top bar, and alert notifications
    ├── login.html             # User login screen (with demo account details)
    ├── register.html          # New user registration screen
    ├── dashboard.html         # Main overview with 5 KPI cards, chart, recent logs, and warning tables
    ├── medicines.html         # Medicine inventory table with search, filters, +/- stock adjust, and actions
    ├── medicine_form.html     # Add / Edit medicine form
    ├── reports.html           # Tabbed reports (All, Low Stock, Expired, Nearing Expiry) with CSV & S3 buttons
    └── alerts.html            # Email notification trigger form, active alert counts, and alert history log
```

---

## 3. Installation Commands (Run Locally First)

Make sure **Python 3.10+** is installed on your computer.

### Windows (PowerShell or Command Prompt)
```powershell
cd medistock
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python app.py
```

### macOS / Linux
```bash
cd medistock
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Then open your browser and visit: **http://127.0.0.1:5000**

Log in with the pre-seeded demo account:
- **Username:** `admin`
- **Password:** `admin123`

Or click **Create an Account** on the login page to register your own user.

---

## 4. How to Run the Project in VS Code

1. Open **VS Code**.
2. Click **File -> Open Folder...** and select the `medistock` folder.
3. Install the official **Python** extension by Microsoft (if not already installed).
4. Open the integrated terminal in VS Code (**Terminal -> New Terminal** or press ``Ctrl + ` ``).
5. Create and activate the virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, then activate again.)*
6. Select the virtual environment interpreter in VS Code:
   - Press `Ctrl + Shift + P` -> type **Python: Select Interpreter** -> choose `.\venv\Scripts\python.exe`.
7. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
8. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
9. Start the Flask app:
   ```powershell
   python app.py
   ```
10. Hold `Ctrl` and click the `http://127.0.0.1:5000` link shown in the VS Code terminal to open MediStock in your browser.

---

## 5. Running Automated Tests

To verify all features locally using `pytest`:

```powershell
pytest -v
```

---

## 6. Connecting AWS & Deploying to EC2

Once you have tested MediStock locally, follow **[AWS_DEPLOYMENT_GUIDE.md](AWS_DEPLOYMENT_GUIDE.md)** for step-by-step instructions to:
1. Create an AWS IAM Role and Policy
2. Create Amazon DynamoDB tables (`aws_setup.py`)
3. Create an Amazon S3 bucket for reports
4. Launch and configure an AWS EC2 instance running Gunicorn + Nginx
