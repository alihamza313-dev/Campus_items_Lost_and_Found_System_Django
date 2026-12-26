"""
Django settings for the Campus Lost & Found project.

This one file replaces the PHP files:  config/app.php, config/limits.php, .env, app/database.php
Every setting has a short comment so you can explain it in your viva.
"""
import os
from pathlib import Path

# BASE_DIR is the project folder (the one that contains manage.py)
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Read a ".env" file (if there is one) next to manage.py.
# Each line looks like  NAME=value . Real environment variables always win over the file.
# The .env file is private and is never pushed to GitHub (see .gitignore).
# ---------------------------------------------------------------------------
def load_env_file(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


load_env_file(BASE_DIR / ".env")

# ---------------------------------------------------------------------------
# Basic settings
# ---------------------------------------------------------------------------
# For a real deployment, set a secret key in the environment. This default is only for local work.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-secret-key-change-it-before-deploying")

# DEBUG = True shows detailed error pages and serves uploaded images (good for development).
# Set DJANGO_DEBUG=False in production.
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"

# Refuse to start a real (DEBUG=False) site with the public default secret key.
if not DEBUG and SECRET_KEY.startswith("dev-only"):
    raise RuntimeError("Set the DJANGO_SECRET_KEY environment variable before running with DJANGO_DEBUG=False.")

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"] + [
    h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h
]

# ---------------------------------------------------------------------------
# Our own settings (these used to be in config/app.php and config/limits.php)
# ---------------------------------------------------------------------------
APP_NAME = "Campus Lost & Found"
ALLOWED_EMAIL_DOMAIN = os.environ.get("ALLOWED_EMAIL_DOMAIN", "pucit.edu.pk")  # only these emails may register
PASSWORD_MIN_LENGTH = 8

# ---------------------------------------------------------------------------
# Applications. Each of our apps handles one part of the project.
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # --- our apps ---
    "core",        # shared tools: notifications, helpers, home/help pages
    "accounts",    # users, registration, login, profile
    "items",       # lost / found listings, search, images
    "claims",      # claims, private evidence, custodian review, handovers
    "messaging",   # private messages between users
    "moderation",  # reports + the whole admin panel
]

# Middleware = small pieces of code that run on every request/response, in this order.
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",                # serves CSS/JS when DEBUG is False (deployment)
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",                 # CSRF protection for every POST form
    "django.contrib.auth.middleware.AuthenticationMiddleware",   # puts the logged-in user in request.user
    "django.contrib.messages.middleware.MessageMiddleware",      # flash messages ("Listing posted")
    "core.middleware.LogoutDeactivatedMiddleware",               # deactivated accounts are logged out
    "core.middleware.SecurityHeadersMiddleware",                 # same security headers as the PHP project
    "core.middleware.ErrorPagesMiddleware",                      # shows our own 403 / 404 pages
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],   # all our HTML files live in the "templates" folder
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",   # gives every page the app name, unread counts, etc.
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# By default we use SQLite: no installation needed, the database is one file (db.sqlite3).
# The PHP project used MySQL. To use MySQL instead:
#   1) pip install mysqlclient
#   2) create the database (see README), then start the server with:  USE_MYSQL=1
if os.environ.get("USE_MYSQL") == "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("DB_NAME", "clf_db"),
            "USER": os.environ.get("DB_USER", "clf_user"),
            "PASSWORD": os.environ.get("DB_PASS", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Users and login
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"   # we use our own User model (see accounts/models.py)

# Log out after 30 minutes of no activity (same as the PHP project)
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True   # every click refreshes the 30 minutes
SESSION_COOKIE_NAME = "clf_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

CSRF_FAILURE_VIEW = "core.views.csrf_failure"   # a failed CSRF check shows our 403 page

# ---------------------------------------------------------------------------
# Language, time zone
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"   # same as the PHP project
USE_I18N = True
USE_TZ = True                # Django stores times in UTC and shows them in TIME_ZONE

# ---------------------------------------------------------------------------
# Static files (CSS, JS) and uploaded files
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"   # only used when you run "collectstatic" for deployment
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Public listing photos: saved in media/items/ and shown at /uploads/items/<name>
MEDIA_URL = "/uploads/"
MEDIA_ROOT = BASE_DIR / "media"

# Private proof files: saved OUTSIDE the public folders. They can only be opened through a view that
# checks permissions (claims/views.py -> evidence_file).
PRIVATE_EVIDENCE_DIR = BASE_DIR / "private_storage" / "evidence"

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
# Development: emails are PRINTED in the terminal where "runserver" is running.
# (The PHP project wrote them to storage/logs/mail.log.)
# For real emails, switch to the SMTP backend and fill EMAIL_HOST etc.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "Campus Lost & Found <no-reply@campus-lost-found.local>"

# ---------------------------------------------------------------------------
# Deployment (only active when DJANGO_DEBUG=False)
# ---------------------------------------------------------------------------
# Your site address with https, for example  https://yourname.pythonanywhere.com  (comma separated if several)
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

if not DEBUG:
    SESSION_COOKIE_SECURE = True      # cookies are only sent over https
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")   # the host's proxy tells us the request was https
