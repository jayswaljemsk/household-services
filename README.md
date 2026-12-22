# A-Z Household Services

A web app for booking help around the home. Customers book a job such as plumbing or cleaning,
approved professionals accept it, and an admin keeps the whole thing in order.

**Live demo:** https://household-services-two.vercel.app. Pick a demo account on the sign-in page. The data is
made up and resets every night.

![The home page: a search box above an A to Z list of services](.github/screenshots/home.png)

## What it does

**Customers** search services by name or PIN code, compare professionals by rating, and book a
standard visit or a fixed-price package. They can ask for one professional by name or let anyone
take the job. They can change or cancel a request, close the job, leave a review, and pay on a
pretend payment page.

**Professionals** register with one service and upload an ID or certificate. Once approved, they
accept or reject requests, see today's jobs, close finished work and search their history.

**The admin** checks documents and approves or rejects professionals, manages services and
packages, searches everything, and blocks accounts. Blocking a professional puts their unfinished
jobs back in the open list, so no customer is left waiting.

Each role also has a summary page with charts.

| A booking, as the customer sees it | A professional's day |
| --- | --- |
| ![A job sheet with its status, address and history](.github/screenshots/request.png) | ![Today's jobs and requests waiting for an answer](.github/screenshots/professional.png) |

| Admin summary | On a phone |
| --- | --- |
| ![Bar charts of requests, ratings and payments](.github/screenshots/summary.png) | ![Three pages at phone width](.github/screenshots/phone.png) |

## Run it on your computer

You need Python 3.12 or newer. Nothing else has to be installed: the data goes into one SQLite
file, and the styles, charts and fonts are included.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
flask seed-demo
flask run
```

On macOS or Linux, use `source .venv/bin/activate` and `cp` instead. Then open
http://127.0.0.1:5000.

### Demo accounts

`flask seed-demo` creates these, along with 25 other made-up people and two months of bookings.

| Role | Email | Password |
| --- | --- | --- |
| Customer | `customer@demo.example` | `Try-the-demo-2026` |
| Professional | `professional@demo.example` | `Try-the-demo-2026` |
| Admin | `admin@demo.example` | `Try-the-demo-2026` |

The password comes from `DEMO_PASSWORD` in `.env`. It is public on purpose and only opens demo data.

### Start empty instead

Run `flask create-admin` in place of `flask seed-demo`. It asks for an email and password, or reads
them from `ADMIN_EMAIL` and `ADMIN_PASSWORD`. No password is written in the code.

| Command | What it does |
| --- | --- |
| `flask init-db` | Creates any missing tables |
| `flask create-admin` | Creates the admin, or sets a new password |
| `flask seed-demo` | Adds the demo data. `--reset` deletes everything first |

## How a request moves

```mermaid
stateDiagram-v2
    [*] --> requested: customer books
    requested --> assigned: professional accepts
    requested --> rejected: the professional asked for by name says no
    rejected --> requested: customer offers it to everyone
    assigned --> closed: customer or professional closes the job
    requested --> cancelled: customer cancels
    assigned --> cancelled: customer cancels
    closed --> [*]: review and pay
```

When a professional rejects an open request, it only leaves their own list and stays open for the
others. If two professionals accept at the same moment, the database lets exactly one of them have
the job. All of these rules live in [`services/lifecycle.py`](household/services/lifecycle.py).

## Database

```mermaid
erDiagram
    users ||--o| customers : "has profile"
    users ||--o| professionals : "has profile"
    services ||--o{ packages : offers
    services ||--o{ professionals : "is the trade of"
    professionals ||--o| documents : uploads
    customers ||--o{ service_requests : books
    services ||--o{ service_requests : "is booked in"
    packages |o--o{ service_requests : "is chosen in"
    professionals |o--o{ service_requests : "works on"
    service_requests ||--o{ request_events : "has history"
    service_requests ||--o{ declines : "is passed on in"
    professionals ||--o{ declines : makes
    service_requests ||--o| reviews : gets
    professionals ||--o{ reviews : receives
    service_requests ||--o| payments : "is paid by"
    users |o--o{ request_events : causes

    users {
        int id PK
        string email UK
        string password_hash
        string role "admin, customer or professional"
        bool is_blocked
        string blocked_reason
        int session_version
        datetime created_at
    }
    customers {
        int id PK
        int user_id FK
        string full_name
        string phone
        string address
        string city
        string pin_code
    }
    professionals {
        int id PK
        int user_id FK
        int service_id FK
        string full_name
        string phone
        string address
        string city
        string pin_code
        int experience_years
        string description
        string approval "pending, approved or rejected"
        string approval_note
        datetime reviewed_at
    }
    documents {
        int id PK
        int professional_id FK
        string filename
        string content_type
        int size_bytes
        blob data
        datetime uploaded_at
    }
    services {
        int id PK
        string name UK
        string description
        string icon
        int base_price
        int duration_minutes
        bool is_active
        datetime created_at
    }
    packages {
        int id PK
        int service_id FK
        string name
        string description
        int price
        int duration_minutes
        bool is_active
    }
    service_requests {
        int id PK
        int service_id FK
        int package_id FK "empty for a standard visit"
        int customer_id FK
        int professional_id FK "empty while open to all"
        string status
        date scheduled_date
        string slot
        string address
        string city
        string pin_code
        int price
        string notes
        datetime date_of_request
        datetime date_of_completion
    }
    request_events {
        int id PK
        int request_id FK
        int actor_id FK
        string message
        datetime created_at
    }
    declines {
        int request_id PK
        int professional_id PK
        datetime created_at
    }
    reviews {
        int id PK
        int request_id FK
        int professional_id FK
        int rating "1 to 5"
        string remarks
        datetime created_at
    }
    payments {
        int id PK
        int request_id FK
        int amount
        string card_last4
        string reference UK
        datetime paid_at
    }
```

One more table, `login_attempts`, stands alone and counts recent failed sign-ins.

## API

The JSON API uses the same login and the same rules as the pages. Errors come back as
`{"error": "..."}` with a matching status code.

| Method and path | Who | What it returns |
| --- | --- | --- |
| `GET /api/v1/services?q=&pin=` | Anyone | Services, filtered by text and PIN code |
| `GET /api/v1/services/<id>` | Anyone | One service with its packages |
| `GET /api/v1/professionals?service_id=&pin=` | Anyone | Approved professionals with their ratings, without contact details |
| `GET /api/v1/requests?status=&page=` | Signed in | The requests you may see, 20 at a time |
| `GET /api/v1/requests/<id>` | Signed in | One request |
| `POST /api/v1/requests` | Customer | Books a service and returns the new request |
| `GET /api/v1/summary` | Signed in | The numbers behind your summary charts |

To book, send `service_id`, `scheduled_date` (`2027-01-31`) and `slot` (`morning`, `afternoon` or
`evening`). `package_id`, `professional_id`, `notes`, `address`, `city` and `pin_code` are optional.
Because the API uses the login cookie, a `POST` also needs the page's CSRF token in an
`X-CSRFToken` header.

## Security

- Passwords are hashed with scrypt. After eight wrong tries, sign-in pauses for 15 minutes.
- Every change is a `POST` with a CSRF token.
- Each request checks both the role and the owner. Someone else's booking looks like a missing page.
- Phone numbers and street addresses are shared only while a job is assigned.
- Uploads are limited to 2 MB, recognised by their content and not their name, and open only for
  the admin and the person who sent them.
- The payment page accepts only published test cards and refuses real ones.
- Blocking an account, or changing its password, ends its other sessions at once.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest
```

139 tests cover sign-in, access between roles and between users, the request lifecycle, validation,
the API and the demo data. One of them follows every link as each role. GitHub runs them on both
SQLite and Postgres for every pull request.

## Project layout

```
household/
  __init__.py       creates the app
  config.py         settings from environment variables
  models.py         database tables
  forms.py          form fields and their checks
  access.py         who may open a page
  services/         the rules: lifecycle, accounts, catalogue, documents, reports
  blueprints/       pages for each role, and the JSON API
  templates/        Jinja2 pages
  seed.py, cli.py   demo data and setup commands
public/static/      styles, scripts, icons and fonts
tests/
```

## Hosting

The live demo runs on Vercel with a free Neon Postgres database. Vercel does not keep files between
visits, so a SQLite file would lose its data there. Setting `DATABASE_URL` switches the app to
Postgres with no code changes, and uploaded documents are stored in the database for the same reason.

| Variable | Needed in production | What it is for |
| --- | --- | --- |
| `SECRET_KEY` | Yes | Signs the login cookie. The app will not start without it |
| `DATABASE_URL` | Yes | The Postgres address |
| `DEMO_MODE` | For a demo | Shows the demo accounts and protects them from visitors |
| `DEMO_PASSWORD` | For a demo | The password of the demo accounts |
| `CRON_SECRET` | For a demo | Lets the nightly job reset the demo data |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | For a real site | Creates your own admin on each deployment |

## Built with

Flask, SQLAlchemy, Flask-Login, Flask-WTF, Jinja2, Bootstrap 5, Chart.js and SQLite. The typeface is
[Archivo](https://github.com/Omnibus-Type/Archivo) and the icons are from
[Bootstrap Icons](https://icons.getbootstrap.com).
