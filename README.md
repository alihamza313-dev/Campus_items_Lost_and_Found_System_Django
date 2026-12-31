# Campus Lost & Found

A web application where university students report lost items, post found items and get them back to their owners
through a reviewed, in-person handover.

Built with Django. It is a port of an earlier PHP version and keeps the same features, pages and design.

## Features
- **Listings:** post lost or found items with category, location, date and up to 4 photos. Search and filter them.
- **Claims:** an owner claims a found item with a private description and an optional proof file.
- **Review and handover:** custodians approve or reject claims with a written reason, schedule a pickup and complete it after checking a student ID.
- **Private evidence:** the finder's hidden detail and claim proofs are visible only to the people involved and to staff.
- **Messaging:** users can message each other about a listing, under permission rules.
- **Moderation:** users can report listings, messages and users. Admins review reports, remove content and suspend accounts.
- **Admin panel:** manage users and roles, listings, categories and locations.
- **Admin approval of new accounts:** a new registration cannot log in until an admin approves it.
- **Notifications** for claim and handover updates.

Roles: `student`, `custodian`, `admin`. Registration is limited to university email addresses, and an admin approves each new account.

## Tech stack
Python 3.10+, Django, SQLite (MySQL optional), Pillow, WhiteNoise, Gunicorn.

## Getting started
```
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py create_admin    # create your admin account
python manage.py runserver
```
Open http://127.0.0.1:8000.

### Optional demo data (local use only)
```
python manage.py seed_demo
```
Creates sample users (`admin@`, `custodian@`, `ali@`, `sara@` at the university domain) and three listings.
The command prints a random password once. To choose your own, put `DEMO_PASSWORD=...` in your `.env` file (see below).
Do not run it on a public site.

### Run the tests
```
python manage.py test
```

## Configuration
Settings are read from environment variables (see `config/settings.py`).
For local work, copy `.env.example` to `.env` and edit it. The `.env` file is private and is not committed to git.
Real environment variables take priority over the file.

| Variable | Purpose | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | secret key (required when `DEBUG` is off) | development key |
| `DJANGO_DEBUG` | `True` or `False` | `True` |
| `DJANGO_ALLOWED_HOSTS` | comma-separated hostnames | localhost only |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | site addresses with `https://` | none |
| `ALLOWED_EMAIL_DOMAIN` | email domain allowed to register | `pucit.edu.pk` |
| `USE_MYSQL` | set to `1` to use MySQL | SQLite |

## Project structure
| Folder | Responsibility |
|---|---|
| `config/` | settings, main URL list, WSGI entry point |
| `core/` | shared code: notifications, decorators, middleware, helpers, home and help pages |
| `accounts/` | custom user model, register, login, dashboard, profile |
| `items/` | categories, locations, listings, photos, search |
| `claims/` | claims, private evidence, review, handover |
| `messaging/` | messages and the rules for who may message whom |
| `moderation/` | reports and the admin panel |
| `templates/`, `static/` | HTML templates, CSS and JavaScript |

Each app contains `models.py` (tables), `views.py` (request handling), `urls.py` (routes), `forms.py` (validation)
and `services.py` (business rules).

Uploaded listing photos are stored in `media/items/`. Private proof files are stored in `private_storage/evidence/`
and are served only through a permission-checked view. Neither folder is committed to git.

## Notes
- Search uses a simple text match instead of MySQL full-text search.
- Rate limiting, email verification and audit logging are intentionally not included. Admin approval is used instead of email verification to confirm that new users belong to the university.
