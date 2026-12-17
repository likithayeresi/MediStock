"""
wsgi.py
-------
WSGI entry point for production deployment with Gunicorn on AWS EC2.
Example command:
    gunicorn --bind 0.0.0.0:5000 wsgi:app
"""

from app import app

if __name__ == "__main__":
    app.run()
