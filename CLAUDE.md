# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Status

Initial scaffold is in place and smoke-tested end-to-end: Django project `concession` with a single app `submittals` (models, admin, views, signals, Ollama client, management command, migrations, templates), plus `Dockerfile`, `docker-compose.yml`, `entrypoint.sh`, `.env.example`, and `requirements.txt`. `docker compose up --build` from a fresh clone produces a running system on port 1340 with the seeded superuser (`admin` / `piedmont`) and the seeded `concession-default` `Modelfile` row. A full request → Ollama generation → persisted response cycle was verified against `qwen2.5:3b` on CPU (~20 s per request for a short prompt).

Update this file as the code evolves — do not leave stale planning notes once they diverge from reality.

## Purpose

A **concession submittal app** with a two-step, human-in-the-loop workflow:

1. A logged-in user writes a free-text description of a problem and submits it (the "requester" step).
2. A logged-in user reviews the pending submission and **selects which `Modelfile` to use** to process it (the "engineer" step).
3. Django sends the description to Ollama using the model built from the chosen `Modelfile`.
4. The model's response — a formalized concession submittal whose tone and required sections are enforced by that `Modelfile` — is rendered back into the UI and persisted alongside the original submission.

"Requester" and "engineer" describe workflow *steps*, not user roles baked into the code. Any authenticated user can perform either step; who is *allowed* to do what is controlled entirely through Django admin's users and groups (see Auth). Do not hardcode role names, group names, or `@staff_member_required` decorators in view code.

The `Modelfile` selection step is load-bearing: different customer requests will get different `Modelfile`s (different tone, different required output structure), so the `Modelfile` catalog grows over time. Treat adding/renaming/removing a `Modelfile` as a product change, not a refactor.

Prompt shaping belongs in `Modelfile`s, not scattered across Django view code. When behavior needs to change, first ask: does the fix belong in a `Modelfile` (model behavior/tone/output shape), or in Django (routing, validation, persistence, engineer UI)?

## Tech Stack

- **Docker / Docker Compose** — the only supported way to run the app. **Single `docker-compose.yml`** for every environment; differences are `.env`-driven (see Deployment).
- **Django** — web layer, form handling, persistence, review UI, and the HTTP client that talks to Ollama. Auth is Django's built-in `auth` + admin; every view requires login, and all role/group/permission wiring is done at runtime through the admin UI, not in code (see Auth).
- **PostgreSQL** — runs as its own compose service. Data persists in a named volume. Credentials come from env vars.
- **Ollama** — runs as its own compose service, **CPU-only** (no GPU on the target host, 64 GB RAM available). Django reaches it over the compose network (`http://ollama:11434`), **not** `localhost`. Each `Modelfile` in the catalog is built into a named Ollama model; the engineer's selection resolves to one of those model names.
  - **Base model**: configured via env var `OLLAMA_BASE_MODEL`, default `qwen2.5:3b`. Chosen deliberately small for responsive CPU-only inference on a shared 64 GB host. If quality is insufficient, step up (e.g. `qwen2.5:7b`) by changing the env var — **no code changes required**.
  - **API version**: the `ollama_client` uses the **structured `/api/create` payload** (`{"model", "from", "system"}`), which requires **Ollama ≥ 0.20**. The older `{"name", "modelfile": "FROM ...\nSYSTEM ..."}` string-payload form is not supported. `/api/delete` similarly uses `{"model": ...}`, not `{"name": ...}`. If the Ollama image is pinned to an older version, `sync_modelfiles` will fail with `400 "neither 'from' or 'files' was specified"` — the fix is to upgrade Ollama, not to revert the client.
  - **Coexistence**: other projects on this host are already running Ollama. This project runs its **own** Ollama container inside compose. **Do not publish `11434` to the host** — keep it internal to the compose network so it cannot collide with any host-level Ollama or another project's Ollama container.
- **HTMX** — drives partial page updates for both the requester form and the engineer's review/selection UI. Prefer server-rendered Django templates returning HTML fragments over JSON + client-side rendering.
- **Port 1340** — the Django service is exposed on host port **1340**. Keep this consistent in `docker-compose.yml`, `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`, and documentation. Do not change it without updating all three.

## Architecture (intended)

Request flow for a submittal:

1. A logged-in user loads a Django template with an HTMX-enabled submission form at `/`.
2. They submit the problem description; HTMX POSTs to a Django view that validates and persists the submission in a **pending review** state, tagged with the submitting user.
3. A logged-in user opens the review view listing pending submissions and, for a given submission, **chooses a `Modelfile` from the catalog**.
4. The selection triggers a Django view that calls the Ollama HTTP API against the model name corresponding to the chosen `Modelfile`.
5. Django returns an HTML fragment containing the formatted submittal; HTMX swaps it into the target. The response — which `Modelfile` produced it, which user processed it, and a **snapshot of that `Modelfile`'s system text at processing time** — is persisted alongside the original submission for audit.

Key boundaries:

- **Submit view vs. review view** are distinct URLs and templates, both `@login_required`, neither gated by role. Any authenticated user can reach either page; the admin decides who gets accounts. Do not fuse the views and do not add role checks in code.
- **Django ↔ Ollama** is the integration seam. Wrap the Ollama client in a single module so timeouts, retries, error handling, the base URL, and *model-name resolution from a `Modelfile` selection* all live in one place. Views do not instantiate HTTP clients directly.
- **The `Modelfile` catalog lives in the database** (see Data Model). There is no hand-maintained Python list of available `Modelfile`s. The engineer's dropdown, the Ollama build step, and the audit log all read from the same DB rows.
- **HTMX responses are HTML fragments**, with full-page renders reserved for initial loads. Keep a clear convention (e.g. `templates/partials/`) so it's obvious which templates are fragments.

## Data Model

The core DB model mirrors the fields of an Ollama `Modelfile` that matter to this app. Start minimal; extend when a real need appears.

```python
class Modelfile(models.Model):
    file_name = models.CharField(
        max_length=255,
        unique=True,
        validators=[RegexValidator(regex=r"^[a-z0-9][a-z0-9._-]*$", ...)],
    )  # e.g. "concession-default"
    system = models.TextField(blank=True)                       # SYSTEM prompt content
    date_created = models.DateTimeField(auto_now_add=True)
```

- **The DB row is the source of truth.** When a `Modelfile` is created or edited via Django admin, Django writes `modelfiles/<file_name>` to disk (for inspection) and invokes Ollama's `/api/create` endpoint so the model is available for the next request. Disk files are a derived artifact of the DB.
- **`file_name` doubles as the Ollama model name.** It is sent directly as the `model` field in Ollama's `/api/create` payload, which means Ollama's naming rules apply: lowercase alphanumeric with dots, underscores, or hyphens, must start with a letter or digit, no spaces. A `RegexValidator` enforces this at the form / admin layer (see `submittals/models.py`). Validators do not run on raw `.save()`, so Django admin is where the rule is actually enforced.
- **No `FROM` field yet.** The base model is global, set by `OLLAMA_BASE_MODEL`, and passed as the `from` field on every `/api/create` call. When/if different `Modelfile`s need different base models, add a `base_model` field then — not before.
- **`Submission` model** also lives here. A `Submission` has the original description, `submitted_by` (FK to `auth.User`), `submitted_at`, a nullable FK to the `Modelfile` that was chosen, `processed_by` (nullable FK to `auth.User`), `processed_at`, the model's response text, and a **snapshot of the chosen `Modelfile`'s `system` text at processing time**. The snapshot matters: editing a `Modelfile` later must not rewrite the history of past submissions.

### Initial seed

A single placeholder `Modelfile` row is seeded via a data migration on first run:

- `file_name`: `concession-default`
- `system`: empty (uses the base model's default behavior — this is the "default Modelfile from ollama" starting point)
- Engineers replace/extend this as real customer `Modelfile`s are defined.

## Modelfile lifecycle

1. Engineer logs into Django admin and creates or edits a `Modelfile` row.
2. On save, a signal / admin `save_model` override writes `modelfiles/<file_name>` containing:
   ```
   FROM <OLLAMA_BASE_MODEL>
   SYSTEM """<system>"""
   ```
   and runs `ollama create <file_name> -f modelfiles/<file_name>` against the Ollama service.
3. On container startup, a management command (`manage.py sync_modelfiles`) re-materializes every `Modelfile` row to disk and runs `ollama create` for each, so a fresh clone / rebuilt container / wiped Ollama volume recovers without manual intervention.
4. Deleting a `Modelfile` row removes it from Ollama (`ollama rm <file_name>`) and from disk.

`ollama create` is idempotent — rerunning with the same name replaces the prior definition. Editing disk files by hand without rerunning `ollama create` has no effect on live requests; the signal / admin hook is what drives the rebuild.

## Auth

The app ships with **auth empty except for a single seeded superuser**. Everything else — additional users, groups, permissions, who-can-do-what — is managed at runtime through Django admin. The codebase does **not** know the names of any groups or roles.

- **Every view is `@login_required`.** There is no public, unauthenticated page. Users without an account get redirected to the login page.
- **No `@staff_member_required`, no `@permission_required`, no `user.groups.filter(name=...)` checks, no custom `Meta.permissions`.** Adding any of these is a violation of this design — if a future need seems to require it, raise it with the human before coding it.
- **No data migration, signal, or startup hook creates groups or non-superuser accounts.** "Do not program groups into the app."
- **The seeded superuser** is created on first container start by the entrypoint, from env vars:
  - `DJANGO_SUPERUSER_USERNAME=admin`
  - `DJANGO_SUPERUSER_PASSWORD=piedmont`
  - `DJANGO_SUPERUSER_EMAIL` (any placeholder)
  The entrypoint checks whether a user with that username already exists and creates it only if absent — so restarts are idempotent and changing the password through admin later is not clobbered.
- **These credentials are development defaults.** On pacsdocker, override `DJANGO_SUPERUSER_PASSWORD` in the production `.env`, or create the superuser manually and leave the env vars unset so the entrypoint skips seeding.
- **All further user management** (creating additional users, organizing them into groups, granting Django's built-in model permissions, toggling `is_staff` for admin access) happens in `/admin/` at runtime. The human drives this; Claude does not.
- **During development**, just use `admin` / `piedmont` for everything. Do not invent additional test users in code or fixtures.

## Deployment

**One `docker-compose.yml` for every environment.** Do **not** create `docker-compose.dev.yml` / `.prod.yml` / override files. Environment differences are driven entirely by `.env`.

| | Development | Production |
|---|---|---|
| URL | `http://localhost:1340/` | `http://pacsdocker:1340/` or `http://10.22.1.31:1340/` |
| `DEBUG` | `1` | `0` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | `pacsdocker,10.22.1.31,localhost` |
| `CSRF_TRUSTED_ORIGINS` | `http://localhost:1340` | `http://pacsdocker:1340,http://10.22.1.31:1340` |
| `.env` source | `.env` (gitignored), seeded from `.env.example` | `.env` on pacsdocker, managed out-of-band |

Fixed requirements on the compose file regardless of environment:

- Django binds to `0.0.0.0` inside the container; port mapping is `"1340:<django-internal-port>"`. **Never** publish on `127.0.0.1:1340` — that breaks remote access on pacsdocker.
- Ollama's `11434` is **not** published to the host (see Tech Stack — coexistence).
- PostgreSQL data lives in a **named volume**; the compose file does not bind-mount the Postgres data directory into the repo.
- Ollama's `/root/.ollama` lives in a **named volume** so base-model pulls survive `docker compose down`.
- Static files must work with `DEBUG=0` from day one — do not rely on Django's dev-mode static serving.

Practical consequences:

- The same `docker compose up` command runs locally and on pacsdocker. If something only works locally, that is a bug in the compose file or env handling, not a reason to add a second compose file.
- Secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`, etc.) are env vars. `.env` is gitignored; `.env.example` is committed with safe localhost defaults.

## Commands

First-time setup on any host (localhost or pacsdocker):

```bash
cp .env.example .env      # edit for prod: ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, SECRET_KEY, DJANGO_SUPERUSER_PASSWORD
docker compose up --build -d
```

That single `up` command runs migrations, seeds the superuser, collects static files, rebuilds every Modelfile in Ollama, and starts gunicorn. First start is slow because Ollama has to pull `qwen2.5:3b` (~2 GB) into the `ollama_data` volume — subsequent starts are fast.

Everyday commands:

- `docker compose up --build -d` — start / rebuild. Same command locally and on pacsdocker.
- `docker compose down` — stop everything. Named volumes (`postgres_data`, `ollama_data`, `static_files`) persist.
- `docker compose down -v` — stop **and wipe** all volumes. You will re-pull qwen2.5:3b next start.
- `docker compose logs -f web` / `docker compose logs -f ollama` / `docker compose logs -f db` — tail a service.
- `docker compose exec web python manage.py migrate` — run migrations manually (normally the entrypoint does this).
- `docker compose exec web python manage.py sync_modelfiles` — re-materialize every `Modelfile` row to disk + Ollama. Use after restoring a DB backup or wiping the Ollama volume. The entrypoint runs this too but tolerates failure (if Ollama wasn't ready yet), so you may need to rerun manually.
- `docker compose exec web python manage.py createsuperuser` — create an **additional** superuser. Not normally needed — the entrypoint seeds `admin` / `piedmont` from env vars on first start.
- `docker compose exec web python manage.py test [submittals.tests.TestClass.test_name]` — run the test suite or a single test. (Test suite not yet written.)
- `docker compose exec web python manage.py shell` — Django shell for quick inspection.
- `docker compose exec ollama ollama list` — inspect which models are currently registered in the Ollama service.
- `docker compose exec ollama ollama pull "$OLLAMA_BASE_MODEL"` — manually pull the base model if `sync_modelfiles` can't.

When adding or changing commands, update this section in the same commit.

## Conventions

- **Never hardcode `localhost` for Ollama.** Inside compose, the hostname is the service name (`ollama`). Use `OLLAMA_BASE_URL` with a compose-friendly default.
- **Port 1340 is canonical.** If a command, setting, or doc references a different host port for the Django service, that is a bug.
- **`Modelfile` DB row is the source of truth.** Files on disk and Ollama's internal registry are derived artifacts; `sync_modelfiles` must be able to recreate them from the DB at any time.
- **Modelfile changes require a rebuild**, driven by a signal / admin hook. Editing the disk file by hand without rerunning `ollama create` has no effect on live requests.
- **Snapshot `system` text on processing.** The `Submission` row stores a copy of the chosen `Modelfile`'s `system` text at the moment of processing, so later edits to the `Modelfile` don't rewrite history.
- **One compose file, env-driven differences.** If you feel the urge to create a second compose file, fix the env handling instead.
- **HTMX + Django CSRF**: include the CSRF token in HTMX requests (typically via `hx-headers` or a global config). Expect this to be a recurring gotcha.
- **Engineer's `Modelfile` selection is auditable.** When debugging "why did the output look wrong," the first question is "which `Modelfile` was used, and what was its `system` text at that time?" — which is why both are stored on the `Submission`.
