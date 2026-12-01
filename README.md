# Django Blog with Authentication

A full-stack blog: a Django REST backend and a Next.js frontend. It started as the capstone of a
Django REST Framework course and was then rebuilt into something that can actually be deployed —
real content, object storage for media, a background worker and passwordless sign-in.

## What it does

- **Passwordless sign-in.** Email + TOTP (`pyotp`), JWT access/refresh tokens, django-axes for
  throttling. No passwords to store.
- **Blog.** Posts with rich content, headings extracted into a table of contents, categories,
  comments, likes, shares and view counters.
- **Authoring.** Create and edit posts from the UI; thumbnails upload straight to the object store
  through a presigned URL, and the backend only accepts keys inside the author's own folder.
- **Profiles.** Public profile page (`/@/username`), avatar and banner, account settings.
- **Analytics.** Daily aggregation jobs on Celery beat, so dashboards do not scan the whole table.

## Stack

| Layer | Choice |
| --- | --- |
| API | Django 4.2, Django REST Framework 3.15, djoser, SimpleJWT |
| Async | Celery 5 + Redis, django-celery-beat, django-celery-results |
| Data | PostgreSQL 16 |
| Media | `django-storages` against any S3-compatible store (AWS S3, Cloudflare R2, Backblaze B2, MinIO), served through a CDN |
| Web | Next.js 15 (pages router), React 19, Tailwind CSS, Redux |
| Runtime | Docker Compose for local development |

## Architecture

```
.
├── apps/
│   ├── authentication/   custom user model, OTP login, JWT helpers
│   ├── user_profile/     profiles, avatar and banner uploads
│   ├── blog/             posts, categories, headings, comments, analytics
│   ├── media/            media rows, storage helpers, upload key rules
│   └── newsletter/       contact form
├── core/                 settings, Celery app, ASGI entrypoint, storage backends
├── frontend/             Next.js app
├── scripts/              demo data, legacy import, local OTP helper
└── docker-compose.yaml
```

Two boundaries matter:

- **The browser never holds the API key.** Next.js API routes (`frontend/src/pages/api/**`) read the
  JWT from an httpOnly cookie and forward the request to Django with the `API-Key` header. That is
  also where upload keys are validated before a presigned URL is issued.
- **Media is not served by Django.** Every file lives in the object store under a key that is
  namespaced per user, and public URLs are composed from environment values only, so switching
  provider is a configuration change.

## Running it locally

```bash
cp env.sample .env      # fill in the values
docker compose up -d
```

| Service | URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| API | http://localhost:8003 |
| PostgreSQL | localhost:5435 |
| Redis | localhost:6381 |

Celery worker and beat run as separate services in the same compose file.

## Demo data

The content on the site is generated, not scraped: 30 posts across 10 categories, each with a
thumbnail, realistic dates and named authors.

```bash
docker compose exec -T blog_w_authentication_backend python manage.py migrate
docker compose exec -T blog_w_authentication_backend python scripts/seed_demo_authors.py
docker compose exec -T blog_w_authentication_backend python scripts/seed_demo_posts.py --reset
```

The order matters: the seed assigns posts to the authors created by the previous step, and creates
the categories if they do not exist yet, so it works on a freshly migrated database.

## Signing in

Login is passwordless, so there is nothing to type but the emailed code. In development the email
backend prints it to the container log; you can also compute the current code directly:

```bash
docker compose exec -T blog_w_authentication_backend python scripts/get_login_otp.py <username>
```

## Configuration

`env.sample` documents every variable. The interesting ones:

- `VALID_API_KEYS` — comma separated API keys accepted by the `API-Key` header.
- `USE_S3` plus the `AWS_*` block — switches media storage between the local filesystem and any
  S3-compatible provider; `AWS_S3_ENDPOINT_URL` and `AWS_S3_ADDRESSING_STYLE` cover R2, B2 and MinIO.
- `MEDIA_PUBLIC_BASE_URL` / `AWS_CLOUDFRONT_DOMAIN` — the public base for media URLs.
- `EMAIL_*` — SMTP for the OTP email.

## Tests

```bash
docker compose exec -T blog_w_authentication_backend python manage.py test
```

## Project documents

`odd/tasks/` holds the working documents behind this repo: the restoration plan, the demo content
pass and the production plan, with the evidence collected at each step.
