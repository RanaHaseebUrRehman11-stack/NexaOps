# NexaOps

NexaOps is a multi-tenant, AI-ready SaaS backend for service-based businesses
such as gyms, salons, workshops, tailoring shops, tutors, and clinics.

The repository currently contains **Phase 1** (backend foundation and user CRUD),
**Phase 2** (authentication, authorization, RBAC, and multi-tenancy), and
**Phase 3** (business profile, operating hours, staff management, service
categories, services, and business dashboard APIs).

Booking/scheduling, customer marketplace, AI features, and frontend UI are
intentionally not implemented yet.

> **Security status:** Phases 2 and 3 implement the security foundation and
> tenant-isolated business management, covered by automated tests, but this
> project has **not** received an independent production security review. Do not
> describe it as production-ready without that review, deployment hardening,
> rate limiting, audit logging, and secret management.

## Technology stack

| Layer | Technology |
|---|---|
| Language | Python 3.13 |
| API framework | FastAPI |
| ASGI server | Uvicorn |
| ORM | SQLAlchemy 2.x |
| Database | PostgreSQL |
| Driver | psycopg 3 |
| Migrations | Alembic |
| Validation | Pydantic 2 / pydantic-settings |
| Password hashing | pwdlib with Argon2 |
| Tokens | PyJWT (HS256) |
| Tests | pytest + httpx2 |
| Local database | Docker Compose (PostgreSQL 18) |

## Folder structure

```
NexaOps/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── dependencies.py
│   │   │   └── security.py
│   │   ├── models/
│   │   │   ├── base.py
│   │   │   ├── business.py
│   │   │   ├── operating_hours.py
│   │   │   ├── refresh_token.py
│   │   │   ├── service.py
│   │   │   └── user.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── business.py
│   │   │   ├── dashboard.py
│   │   │   ├── operating_hours.py
│   │   │   ├── service.py
│   │   │   └── user.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── business_service.py
│   │   │   ├── dashboard_service.py
│   │   │   ├── operating_hours_service.py
│   │   │   ├── service_catalog_service.py
│   │   │   └── user_service.py
│   │   └── routers/
│   │       ├── auth.py
│   │       ├── businesses.py
│   │       ├── dashboard.py
│   │       ├── operating_hours.py
│   │       ├── service_categories.py
│   │       ├── services.py
│   │       └── users.py
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   │       ├── 2f09edbee165_create_users_table.py
│   │       ├── 9549f5ae7441_add_business_and_refresh_token_tables.py
│   │       └── b1f3c9a7d2e4_add_phase3_business_management.py
│   ├── scripts/
│   │   └── create_superadmin.py
│   └── tests/
│       ├── conftest.py
│       ├── test_auth.py
│       ├── test_authorization.py
│       ├── test_business_profile.py
│       ├── test_businesses.py
│       ├── test_dashboard.py
│       ├── test_health.py
│       ├── test_model.py
│       ├── test_models_phase2.py
│       ├── test_operating_hours.py
│       ├── test_phase3_models.py
│       ├── test_service_categories.py
│       ├── test_services.py
│       ├── test_session.py
│       ├── test_staff_management.py
│       └── test_users.py
├── docker/
│   └── docker-compose.yml
├── docs/
└── frontend/
```

`frontend/` and `docs/` are reserved for later phases.

## Phase 2 architecture

### Database relationships (ERD)

```
User 1 ──────< BusinessMember >────── 1 Business
  │                  │                    │
  │                  └── role/status      ├── 1 ──< BusinessOperatingHour
  │                                       ├── 1 ──< ServiceCategory
  │                                       └── 1 ──< Service
  │                                                  └── category_id ──> ServiceCategory
  │
  └── 1 ──────< RefreshToken
                    token_hash (SHA-256, unique)
                    family_id, jti, expires_at, revoked_at, replaced_by_id
```

Entities:

- **User** — platform identity. Columns remain exactly as in Phase 1.
- **Business** — tenant boundary. Phase 3 adds profile/contact/address fields,
  a unique `slug`, `timezone`, and `is_active`.
- **BusinessMember** — connects a user to a business with a business-specific
  role and membership status. `UNIQUE(business_id, user_id)` prevents duplicates.
- **BusinessOperatingHour** — one row per `(business, day_of_week)` (0=Monday).
  Stores local wall-clock `open_time`/`close_time` plus `is_closed`.
- **ServiceCategory** — business-owned grouping of services.
  `UNIQUE(business_id, name)`.
- **Service** — business-owned service with category, duration, price, currency,
  and active flag. `UNIQUE(business_id, name)`; FK to category is `RESTRICT`.
- **RefreshToken** — persisted refresh-token metadata. Only a SHA-256 hash of
  the raw JWT is stored; plaintext refresh tokens are never stored.

### Role model

`User.role` is the **platform** role. Only `SUPER_ADMIN` is used for platform
privileges. Public registration always forces `CUSTOMER`.

`BusinessMember.role` is the **business-scoped** role and is authoritative for
tenant authorization:

- `BUSINESS_OWNER`
- `STAFF`
- `CUSTOMER`

The Phase 1 `UserRole` values `BUSINESS_OWNER`, `STAFF`, and `CUSTOMER` are kept
for schema compatibility but are not used to authorize business access. This
prevents a single global role from leaking across tenants.

Super Admins are platform administrators but **do not bypass tenant isolation**.
They can manage platform users, but business data still requires an active
membership.

### Permission matrix

| Capability | SUPER_ADMIN | Business OWNER | Business STAFF | Business CUSTOMER |
|---|---:|---:|---:|---:|
| List/search all users | yes | no | no | no |
| Create users via admin endpoint | yes | no | no | no |
| Read/update own profile | yes | yes | yes | yes |
| Read another user's profile | yes | no | no | no |
| Create a business | yes | yes | yes | yes |
| View a business | membership required | yes | yes | yes |
| List business members | membership required | yes | yes | no |
| Add business members | membership required | yes | no | no |
| Assign platform roles | provisioning only | no | no | no |

Creating a business is a trusted authenticated workflow: the creator becomes
`BUSINESS_OWNER` of that new business. No public endpoint can grant ownership of
an existing business.

### Multi-tenancy and tenant isolation

Every future business-owned resource must be scoped to a `Business`. Business
endpoints take `business_id` from the URL path, never from an untrusted body.

The reusable `get_business_context` dependency:

1. Requires a valid access token.
2. Loads the business and the caller's membership.
3. Requires `MembershipStatus.ACTIVE`.
4. Returns **404** when the business does not exist or the caller is not an
   active member. This avoids disclosing cross-tenant resource existence.
5. Role-specific dependencies then return **403** only after membership has been
   established.

Role dependencies:

- `require_super_admin`
- `require_business_membership` (any active member)
- `require_business_owner`
- `require_business_staff` (OWNER or STAFF)
- `require_business_customer` (OWNER, STAFF, or CUSTOMER)

### Authentication flow

1. **Register** — `POST /auth/register` accepts full name, email, and password.
   The platform role is forced to `CUSTOMER`. The response contains the user and
   an access/refresh token pair.
2. **Login** — `POST /auth/login` verifies the Argon2 hash. Unknown email, wrong
   password, and inactive account all return the same generic `401` message.
3. **Access token** — signed JWT, 15 minutes by default.
   Claims: `sub`, `type=access`, `jti`, `iat`, `exp`, `iss`, `aud`.
4. **Refresh token** — signed JWT, 7 days by default.
   Claims include `type=refresh`, `jti`, and `family_id`.
5. **Refresh rotation** — `POST /auth/refresh` validates signature, issuer,
   audience, expiry, token type, user subject, family ID, and the stored hash.
   The old token is marked revoked and linked to its replacement.
6. **Reuse detection** — presenting an already-revoked refresh token revokes the
   entire token family and returns `401`.
7. **Logout** — `POST /auth/logout` requires a valid access token and revokes the
   supplied refresh token's family.
8. **Current user** — `GET /auth/me` requires a valid access token.

Token security properties:

- JWT signature, expiry, issuer, audience, and token type are validated.
- Refresh tokens are stored only as SHA-256 hashes.
- Refresh rotation uses a database row lock (`SELECT ... FOR UPDATE`) to reduce
  concurrent-rotation races.
- Passwords are never returned by any API response.
- Tokens and passwords are never logged.

**Known limitation:** access tokens are stateless. Logout revokes refresh tokens
but does not immediately invalidate an already-issued access token; it remains
valid until its short expiry. Immediate access-token revocation would require a
denylist or DB-backed session check.

## Phase 3 architecture

### Business profile

`Business` gains `slug`, `description`, `category`, `email`, `phone`, `website`,
`address`, `city`, `country`, `logo_url`, `timezone`, and `is_active`.

- `slug` is required, globally unique, and validated as lowercase
  `[a-z0-9-]`. When a client does not supply one, it is derived from `name`
  (`sunrise-gym`) with a numeric suffix on collision.
- `timezone` must be a valid IANA name (validated with `zoneinfo`); default
  `UTC`.
- `website`/`logo_url` must be absolute `http(s)` URLs; `email` uses `EmailStr`.
- Profile/contact/address/category fields are updated through a single partial
  `PATCH`, which rejects unknown fields and empty payloads.
- Activation is a separate owner-only endpoint so deactivation never hides the
  business from its owner (they can reactivate it).

### Operating hours

- One row per `(business_id, day_of_week)` with `day_of_week` 0–6.
- The full week is replaced atomically with `PUT`; the request must contain
  exactly one entry for each day.
- Open days require `open_time < close_time`; closed days store `NULL` times.
  This is enforced in Pydantic **and** by a database CHECK constraint.
- Times are local wall-clock values interpreted in the business `timezone`.
  Overnight ranges and appointment availability are deliberately out of scope.

### Staff management

- Reuses `BusinessMember`; a user may belong to many businesses.
- Only `BUSINESS_OWNER` can add, update, or remove memberships. `STAFF` and
  `CUSTOMER` can read the roster where permitted but cannot mutate it.
- Adding an existing user defaults to `ACTIVE`; passing `status=INVITED` models
  a pending invitation. There is no email delivery/acceptance flow yet.
- Role and status are the only mutable membership fields; platform
  `User.role`/`is_active` are never accepted here, so no platform privilege can
  be escalated through a business endpoint.
- An owner cannot change or remove their own membership, which also protects the
  last active owner from being orphaned.
- Removing a membership deletes only the `BusinessMember` row; the `User`
  account is preserved.

### Service catalog

- Categories and services are always queried with `business_id` from the URL,
  so a guessed id from another tenant returns `404`.
- Service `category_id` must reference a category owned by the same business;
  cross-tenant or missing categories are rejected with `422`.
- A category with services cannot be deleted (`409`); deactivate it instead.
- Validation: non-negative price (`NUMERIC(10,2)`), duration 1–1440 minutes,
  ISO-4217 `currency` (uppercased), non-blank names. CHECK constraints back the
  app-level validation for price and duration.

### Permission matrix (Phase 3)

| Capability | OWNER | STAFF | CUSTOMER |
|---|---:|---:|---:|
| Read business profile, hours, catalog | yes | yes | yes |
| Update profile / status | yes | no | no |
| Manage staff memberships | yes | no | no |
| Manage operating hours | yes | yes | no |
| Create/update/delete categories & services | yes | yes | no |
| Read dashboard | yes | yes | no |

All access still requires an `ACTIVE` membership, and Super Admins do not bypass
tenant isolation.

### Dashboard

`GET /businesses/{business_id}/dashboard` returns the business profile summary
plus active/total staff, active/total categories, active/total services, and the
number of open days per week. Counts are computed with correlated scalar
subqueries in a single statement, avoiding per-row N+1 queries.

## API endpoints

### Authentication

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/register` | Public | Register a CUSTOMER and return tokens |
| POST | `/auth/login` | Public | Verify credentials and return tokens |
| POST | `/auth/refresh` | Refresh token | Rotate refresh token and return new pair |
| POST | `/auth/logout` | Access token | Revoke the refresh-token family |
| GET | `/auth/me` | Access token | Return the current user |

### Users

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/users` | SUPER_ADMIN | Create a CUSTOMER user |
| GET | `/users` | SUPER_ADMIN | List users (`skip`, `limit`) |
| GET | `/users/by-email?email=...` | SUPER_ADMIN | Find a user by email |
| GET | `/users/{user_id}` | Self or SUPER_ADMIN | Read a user |
| PATCH | `/users/{user_id}` | Self or SUPER_ADMIN | Update name, email, or password |

`role` and `is_active` are server-controlled and rejected if supplied by clients.

### Businesses

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/businesses` | Any authenticated user | Create a business; caller becomes OWNER |
| GET | `/businesses` | Any authenticated user | List businesses where caller is an active member |
| GET | `/businesses/{business_id}` | Active member | Read a business |
| PATCH | `/businesses/{business_id}` | OWNER | Update profile, contact, address, category, timezone |
| PATCH | `/businesses/{business_id}/status` | OWNER | Activate or deactivate the business |

### Staff and memberships

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/businesses/{business_id}/members` | OWNER or STAFF | List all memberships |
| GET | `/businesses/{business_id}/staff` | OWNER or STAFF | List owner/staff only |
| POST | `/businesses/{business_id}/members` | OWNER | Add an existing user (`role`, optional `status`) |
| PATCH | `/businesses/{business_id}/members/{user_id}` | OWNER | Change role or status |
| DELETE | `/businesses/{business_id}/members/{user_id}` | OWNER | Remove membership (keeps user) |

### Operating hours

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/businesses/{business_id}/operating-hours` | Active member | Read the weekly schedule |
| PUT | `/businesses/{business_id}/operating-hours` | OWNER or STAFF | Replace all 7 days atomically |

### Service categories

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/businesses/{business_id}/service-categories` | OWNER or STAFF | Create a category |
| GET | `/businesses/{business_id}/service-categories` | Active member | List categories (`is_active` filter) |
| GET | `/businesses/{business_id}/service-categories/{category_id}` | Active member | Read a category |
| PATCH | `/businesses/{business_id}/service-categories/{category_id}` | OWNER or STAFF | Update a category |
| DELETE | `/businesses/{business_id}/service-categories/{category_id}` | OWNER or STAFF | Delete if unused (`409` otherwise) |

### Services

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/businesses/{business_id}/services` | OWNER or STAFF | Create a service |
| GET | `/businesses/{business_id}/services` | Active member | List services (`category_id`, `is_active`) |
| GET | `/businesses/{business_id}/services/{service_id}` | Active member | Read a service |
| PATCH | `/businesses/{business_id}/services/{service_id}` | OWNER or STAFF | Update a service |
| PATCH | `/businesses/{business_id}/services/{service_id}/price` | OWNER or STAFF | Update price |
| PATCH | `/businesses/{business_id}/services/{service_id}/duration` | OWNER or STAFF | Update duration |
| DELETE | `/businesses/{business_id}/services/{service_id}` | OWNER or STAFF | Delete a service |

### Dashboard

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/businesses/{business_id}/dashboard` | OWNER or STAFF | Operational counts for the business |

### Health

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Liveness message |
| GET | `/health/db` | Verifies the database connection |

## Environment variables

Copy `backend/.env.example` to `backend/.env` and set local values:

```dotenv
DATABASE_URL=postgresql://nexaops_user:your_local_password@localhost:5432/nexaops

# REQUIRED for the API to start. At least 32 characters.
# Generate with:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
SECRET_KEY=replace-with-a-generated-secret

JWT_ALGORITHM=HS256
JWT_ISSUER=nexaops
JWT_AUDIENCE=nexaops-api
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

OPENAI_API_KEY=

POSTGRES_USER=nexaops_user
POSTGRES_PASSWORD=your_local_password
POSTGRES_DB=nexaops
POSTGRES_PORT=5432
```

Never commit `.env`. The API fails closed at startup if `SECRET_KEY` is missing
or shorter than 32 characters. OS environment variables override `.env`.

## Local setup

### 1. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

From `backend/`:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env` and set `DATABASE_URL`, `SECRET_KEY`, and the PostgreSQL
values. Generate a secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 4. Start PostgreSQL

Docker Compose (recommended):

```powershell
docker compose --env-file backend/.env -f docker/docker-compose.yml up -d
docker compose --env-file backend/.env -f docker/docker-compose.yml ps
```

The database is stored in the named volume `nexaops_postgres_data`. Do not use
`docker compose down -v` unless you intentionally want to delete local data.

If port `5432` is already used by another PostgreSQL instance, set
`POSTGRES_PORT=5433` and update `DATABASE_URL` accordingly.

### 5. Run migrations

From `backend/`:

```powershell
alembic current
alembic history
alembic upgrade head
alembic current
```

Expected current revision: `b1f3c9a7d2e4 (head)`.

### 6. Provision a Super Admin

Super Admin accounts are **not** available through public registration. Use the
provisioning script from `backend/`:

```powershell
python -m scripts.create_superadmin --email admin@example.com --full-name "Platform Admin"
```

The password is read interactively and is never placed in shell history. If the
email already exists, the script promotes that user to `SUPER_ADMIN`.

### 7. Run the API

From `backend/`:

```powershell
uvicorn app.main:app --reload
```

- API: <http://127.0.0.1:8000>
- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>
- Database health: <http://127.0.0.1:8000/health/db>

In Swagger, use the **Authorize** button with `Bearer <access_token>` to call
protected endpoints.

## Database migrations

```powershell
alembic current       # applied revision
alembic heads         # latest revision
alembic history       # full history
alembic upgrade head  # apply pending migrations
```

Migration history:

- `2f09edbee165` — create `users`.
- `9549f5ae7441` — add `businesses`, `business_members`, `refresh_tokens`, and
  the `business_role`/`membership_status` enums. Additive; does not touch
  `users`.
- `b1f3c9a7d2e4` — Phase 3. Adds the business profile columns (backfilling
  unique slugs for existing businesses), and creates `business_operating_hours`,
  `service_categories`, and `services`. Additive; does not drop any Phase 1/2
  table or row.

Downgrade behaviour:

- `alembic downgrade 9549f5ae7441` removes only Phase 3 tables/columns and
  preserves users, businesses, and memberships. Existing business rows survive
  (their Phase 3 columns are removed).
- `alembic downgrade 2f09edbee165` removes Phase 2 tables and enums while
  preserving user rows.
- `alembic downgrade base` removes all tables and enums and is destructive.

The Phase 3 migration was validated on an isolated database with pre-existing
Phase 2 rows: `upgrade 9549f5ae7441` → insert user/business/member →
`upgrade head` (slug backfilled to `business-1`) → `downgrade 9549f5ae7441`
(rows preserved) → `upgrade head` → `downgrade base` → `upgrade head`.
`alembic check` reports **no new upgrade operations**, confirming the models and
migrations are in sync. Always test downgrades on a disposable database.

## Running tests

From `backend/`:

```powershell
pytest
```

The suite uses a dedicated PostgreSQL database named `nexaops_test`, derived
from `DATABASE_URL` by replacing the database name. It never touches the
development database `nexaops`.

- The database user must be allowed to create databases. Otherwise create
  `nexaops_test` manually.
- The test database schema is reset automatically before the session.
- Tests set a test-only `SECRET_KEY`; no real secret is required.
- Phase 1 tests were preserved and updated to authenticate; their original
  assertions were not weakened.
- Phase 3 adds coverage for profile CRUD, slugs, operating hours, staff
  management, role restrictions, category/service CRUD, price/duration
  validation, cross-tenant isolation, and dashboard statistics.

Current result: **184 passed**.

## Security checks implemented

- Argon2 password hashing and verification via `pwdlib`.
- Generic login failure message for unknown email, wrong password, and inactive
  account; dummy hash verification reduces timing differences.
- JWT signature, expiry, issuer, audience, and token-type validation.
- Short-lived access tokens and longer-lived rotating refresh tokens.
- Refresh tokens stored as SHA-256 hashes only.
- Refresh-token reuse detection revokes the whole token family.
- Logout revokes refresh-token families.
- Public registration cannot set platform roles or business roles.
- Business member payloads reject platform-level fields and role values.
- Business access requires an active membership; missing membership and missing
  business both return `404` to prevent cross-tenant existence leaks.
- Super Admins do not bypass business membership.
- Every Phase 3 resource is filtered by `(id, business_id)`; guessed ids from
  another tenant return `404`.
- Business profile/status and staff mutations require `BUSINESS_OWNER`; catalog
  writes require `OWNER`/`STAFF`; all reads require an active membership.
- A service's category must belong to the same business; cross-tenant category
  references are rejected.
- Membership endpoints accept only business roles/statuses, so platform
  `SUPER_ADMIN` and `User` fields cannot be changed through them.
- Owners cannot modify their own membership, protecting the last active owner.
- Removing a membership never deletes the user account.
- Business slugs are unique; price, duration, and currency are validated in both
  Pydantic and database CHECK constraints.
- User listing/searching requires `SUPER_ADMIN`.
- Sensitive fields are never serialized in API responses.
- Secrets are loaded from environment variables; the API fails closed without a
  strong `SECRET_KEY`.
- No passwords, tokens, or API keys are logged.

## Remaining risks and limitations

- No independent production security review has been performed.
- Access tokens cannot be revoked before expiry; only refresh tokens are
  revocable.
- No rate limiting or account lockout is implemented.
- No email verification or password-reset flow is implemented.
- No audit log for administrative actions is implemented.
- No CSRF protection is needed for the current token-in-header API, but browser
  clients must avoid storing tokens in insecure locations.
- Staff invitations are membership rows with `status=INVITED`; there is no email
  delivery or acceptance workflow yet.
- Operating hours support one range per day in the business timezone; overnight
  ranges, holiday exceptions, and booking availability are Phase 4+ work.
- There is no business deletion endpoint in Phase 3 (deactivate instead), which
  avoids accidental destructive operations.
- Dashboard covers operational counts only; no revenue or booking analytics.
- No audit log for business/staff/catalog changes is implemented yet.
- `PATCH /users/{user_id}` allows an authenticated user to change their own
  password without re-entering the current password.
- The `docs/` and `frontend/` directories are placeholders for later phases.

## Roadmap

- **Phase 1 (complete):** backend foundation, PostgreSQL, user model/CRUD,
  Argon2 hashing, migrations, Docker Compose, tests, documentation.
- **Phase 2 (complete):** JWT authentication, refresh rotation/revocation,
  RBAC dependencies, `Business`/`BusinessMember` multi-tenancy, tenant isolation,
  tests, documentation.
- **Phase 3 (complete):** business profile management, operating hours, staff
  management, service categories, services, and business dashboard APIs, with
  tenant isolation, validation, migrations, tests, and documentation.
- **Phase 4 (not started):** booking/scheduling, availability, customer
  marketplace, revenue analytics, AI features, and frontend.
