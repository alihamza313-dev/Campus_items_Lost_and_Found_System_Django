# Campus Lost & Found (Django version)

A university lost-and-found web app. Students post lost or found items, owners claim found items with private proof,
custodians review claims and hand items over after checking a student ID, and admins moderate users and listings.
This is a Django port of the PHP project: same features, same pages, same CSS and JavaScript.

## Run it (Windows, macOS or Linux)
```
python -m venv venv
venv\Scripts\activate          (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```
Open http://127.0.0.1:8000

Demo logins (password for all: `Demo@12345`):
| Role | Email |
|---|---|
| Admin | admin@pucit.edu.pk |
| Custodian | custodian@pucit.edu.pk |
| Student | ali@pucit.edu.pk, sara@pucit.edu.pk |

Make your own admin: `python manage.py create_admin`
Run the tests: `python manage.py test`

Only emails ending in `pucit.edu.pk` can register (change `ALLOWED_EMAIL_DOMAIN` in `config/settings.py`).
The default database is SQLite (no setup). For MySQL set the environment variable `USE_MYSQL=1` and fill in the DB settings in `config/settings.py`.

## Project structure (one app = one job)
| Folder | Job |
|---|---|
| `config/` | settings and the main URL list |
| `core/` | shared code: notifications, decorators, middleware, helpers, home/help pages |
| `accounts/` | users, register, login, dashboard, profile |
| `items/` | listings: categories, locations, items, photos, search |
| `claims/` | claims, private proof files, review, handover |
| `messaging/` | messages between users (with the permission rules) |
| `moderation/` | reports and the admin panel |
| `templates/`, `static/` | HTML pages, CSS and JS (the original ones) |

Every app has `models.py` (database tables), `views.py` (page logic), `urls.py` (addresses), `forms.py` (validation)
and `services.py` (business rules, kept apart from the views so they are easy to explain).

Features NOT included in this version (removed on request): rate limiting, email verification, audit log.

## Deploying
See `DEPLOY.md` for the GitHub and PythonAnywhere steps.
