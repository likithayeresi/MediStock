# AWS Cloud Integration & EC2 Deployment Guide for MediStock

This beginner-friendly guide walks you through connecting MediStock to **Amazon DynamoDB**, **Amazon S3**, **AWS IAM**, and hosting it on **Amazon EC2**.

---

## Architecture Overview

- **Amazon EC2**: Virtual server in the cloud running Flask + Gunicorn (+ Nginx).
- **Amazon DynamoDB**: Managed NoSQL database storing `MediStock_Users`, `MediStock_Medicines`, and `MediStock_Alerts`.
- **Amazon S3**: Cloud object storage for saving exported CSV stock and expiry reports.
- **AWS IAM Role**: Grants the EC2 instance secure permission to access DynamoDB and S3 without storing AWS secret keys on the server.

---

## Step 1: Create an AWS IAM Role for EC2

1. Sign in to the **AWS Management Console** and open **IAM**.
2. Go to **Policies -> Create policy -> JSON** and paste this policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "MediStockDynamoDBAccess",
      "Effect": "Allow",
      "Action": [
        "dynamodb:CreateTable",
        "dynamodb:DescribeTable",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:DeleteItem",
        "dynamodb:Scan",
        "dynamodb:Query"
      ],
      "Resource": "arn:aws:dynamodb:*:*:table/MediStock_*"
    },
    {
      "Sid": "MediStockS3Access",
      "Effect": "Allow",
      "Action": [
        "s3:CreateBucket",
        "s3:HeadBucket",
        "s3:ListBucket",
        "s3:PutObject",
        "s3:GetObject"
      ],
      "Resource": [
        "arn:aws:s3:::medistock-reports-*",
        "arn:aws:s3:::medistock-reports-*/*"
      ]
    }
  ]
}
```

3. Name the policy `MediStockAppPolicy` and click **Create policy**.
4. Go to **Roles -> Create role**:
   - Trusted entity type: **AWS service**
   - Use case: **EC2**
   - Attach policy: `MediStockAppPolicy`
   - Role name: `MediStockEC2Role`
   - Click **Create role**.

*(Note: If you want to test AWS DynamoDB/S3 from your local laptop first instead of EC2, create an IAM User with `MediStockAppPolicy`, generate an Access Key, and put `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` into your local `.env`. On EC2, leave those keys blank and use the IAM Role instead!)*

---

## Step 2: Launch an Amazon EC2 Instance

1. Open **EC2** in the AWS Console and click **Launch instance**.
2. Choose **Ubuntu Server 24.04 LTS** (or 22.04 LTS), instance type **t2.micro** or **t3.micro** (Free Tier eligible).
3. Create or select a **Key pair** (`.pem` file) so you can connect via SSH.
4. Under **Network settings (Security Group)**, allow:
   - **SSH (port 22)** from *My IP*
   - **HTTP (port 80)** from *Anywhere (0.0.0.0/0)*
   - *(Optional for direct testing)* **Custom TCP (port 5000)** from *My IP*
5. Expand **Advanced details -> IAM instance profile** and select **`MediStockEC2Role`**.
6. Click **Launch instance**.

---

## Step 3: Connect to EC2 & Install Dependencies

Connect from your terminal using SSH:

```bash
ssh -i /path/to/your-key.pem ubuntu@YOUR_EC2_PUBLIC_IP
```

Update Ubuntu and install Python, pip, venv, Git, and Nginx:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv git nginx
```

---

## Step 4: Upload MediStock & Configure `.env`

Copy your `medistock` folder to the EC2 server (using `git clone` or `scp`):

```bash
# Example using scp from your local machine:
scp -i /path/to/your-key.pem -r ./medistock ubuntu@YOUR_EC2_PUBLIC_IP:~/medistock
```

Then on the EC2 server:

```bash
cd ~/medistock
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
```

Update `.env` with your production values:

```ini
FLASK_SECRET_KEY=replace-with-a-long-random-secret-string
FLASK_DEBUG=False
PORT=5000

USE_AWS_DYNAMODB=True
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=

DYNAMODB_USERS_TABLE=MediStock_Users
DYNAMODB_MEDICINES_TABLE=MediStock_Medicines

USE_AWS_S3=True
S3_BUCKET_NAME=medistock-reports-yourname-2026

DEFAULT_MIN_STOCK=20
EXPIRY_WARNING_DAYS=30

# Optional Email Alerts (e.g., Gmail App Password)
ENABLE_EMAIL_ALERTS=True
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-16-char-app-password
ALERT_RECIPIENT_EMAIL=pharmacy-manager@example.com
```

*(Note: S3 bucket names must be globally unique across all of AWS, so include your name or a unique number in `S3_BUCKET_NAME`, e.g., `medistock-reports-yourname-2026`, matching the `medistock-reports-*` pattern in the IAM policy.)*

---

## Step 5: Create DynamoDB Tables & S3 Bucket

Run the included setup script once from inside your activated virtual environment:

```bash
python aws_setup.py
```

You should see:
- `[OK] DynamoDB table 'MediStock_Users' is active.`
- `[OK] DynamoDB table 'MediStock_Medicines' is active.`
- `[OK] DynamoDB table 'MediStock_Alerts' is active.`
- `[OK] S3 bucket '...' created.`

---

## Step 6: Run MediStock with Gunicorn + Systemd (24/7 Service)

Test Gunicorn manually first:

```bash
gunicorn --bind 0.0.0.0:5000 wsgi:app
```

Press `Ctrl + C` once verified, then create a background `systemd` service so MediStock starts automatically on reboot:

```bash
sudo nano /etc/systemd/system/medistock.service
```

Paste:

```ini
[Unit]
Description=Gunicorn instance to serve MediStock
After=network.target

[Service]
User=ubuntu
Group=www-data
WorkingDirectory=/home/ubuntu/medistock
Environment="PATH=/home/ubuntu/medistock/venv/bin"
ExecStart=/home/ubuntu/medistock/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:5000 wsgi:app
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl start medistock
sudo systemctl enable medistock
sudo systemctl status medistock
```

---

## Step 7: Configure Nginx as Reverse Proxy (Port 80)

Create an Nginx configuration file:

```bash
sudo nano /etc/nginx/sites-available/medistock
```

Paste:

```nginx
server {
    listen 80;
    server_name _;

    location / {
        include proxy_params;
        proxy_pass http://127.0.0.1:5000;
    }
}
```

Enable the site and restart Nginx:

```bash
sudo ln -s /etc/nginx/sites-available/medistock /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

Now open **`http://YOUR_EC2_PUBLIC_IP`** in your browser! Your MediStock application is live on AWS EC2 with Amazon DynamoDB and Amazon S3!
