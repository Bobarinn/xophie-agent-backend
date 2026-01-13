
## Instruction for AI Code Writer: FastAPI Operational Backend (Multi-tenant + RBAC)

You are building the Python FastAPI “Operational Backend” for a **multi-tenant Dental AI Operations Platform (white-label SaaS)**. Clinics deploy a custom AI voice receptionist (LiveKit Agents) that books appointments and answers FAQs. The voice worker talks **directly to Supabase** for ultra-low latency; this backend serves the **web dashboard + admin workflows**.

### 1) App Description (context)

This platform lets dental practices:

* Provision a dedicated phone number via **LiveKit SIP**
* Route inbound calls to an AI voice agent
* Configure agent behavior per clinic (system prompt, greeting, voice)
* Manage clinic operations via dashboard:

  * providers + working hours
  * patients
  * appointments
  * knowledge base content (handbook/policies) for RAG

### 2) Goals

* Provide a secure REST API for the Next.js dashboard.
* Enforce **authentication + tenant isolation** on **EVERY** request.
* Enforce **role-based authorization** for sensitive operations.
* Use Supabase Auth for identity and verify JWT server-side.
* Use Supabase RLS as the primary guardrail, but also enforce org + role checks in FastAPI (defense-in-depth).
* Prefer **least privilege**:

  * normal CRUD uses the **user’s JWT** (RLS enforced)
  * use **service role** only for privileged server-side tasks (invites, admin-only workflows)

### 3) Tech Stack

* Python 3.11+
* FastAPI
* pydantic v2
* httpx (AsyncClient)
* pyjwt or python-jose (JWT verify)
* Supabase JWKS verification (cache keys)
* PostgREST calls via httpx (recommended) or supabase-py
* Env vars:

  * SUPABASE_URL
  * SUPABASE_ANON_KEY
  * SUPABASE_SERVICE_ROLE_KEY (server only)
  * SUPABASE_JWKS_URL (or derive from SUPABASE_URL)
  * OPENAI_API_KEY (optional embeddings)
  * APP_ENV, CORS_ORIGINS

### 4) Multi-Tenancy Model

* Each user belongs to an org via: `public.profiles.organization_id`.
* All business tables are scoped by organization_id:

  * organizations, agents, providers, appointments, patients, knowledge_base
* The API must **never trust organization_id from the client**.

  * Derive org from authenticated user’s profile record.
* Only exception:

  * `POST /org/onboard` allows a new org creation (first-time onboarding), then assigns the caller as owner.

### 5) Authentication

* Client sends: `Authorization: Bearer <supabase_access_token>`
* Server MUST:

  1. Verify JWT signature using Supabase JWKS
  2. Extract `sub` as user_id
  3. Load profile row from `public.profiles` where `id = user_id`
  4. If missing → deny
* Attach `UserContext` to request:
  `{ user_id, organization_id, role }`

### 6) Roles + RBAC (simple today, extensible tomorrow)

#### Current roles (start with these)

* `owner`
* `dentist`
* `receptionist`

#### Design requirement (important)

Implement RBAC in a way that supports **easy future changes**:

* adding new roles (e.g., `office_manager`, `billing`)
* changing permissions per role
* removing permissions
  WITHOUT rewriting routers.

#### RBAC approach (must implement)

Use a **permission-based system internally**, even if roles are only 3 for now.

1. Define a Permission enum/strings (example):

* `org:read`, `org:update`
* `user:invite`, `user:role:update`, `user:list`
* `agent:read`, `agent:write`
* `provider:read`, `provider:write`, `provider:delete`
* `patient:read`, `patient:write`
* `appointment:read`, `appointment:write`, `appointment:cancel`
* `kb:read`, `kb:write`, `kb:delete`

2. Define a ROLE → PERMISSIONS mapping in code (single place).
   Example mapping (recommended):

* owner: all permissions
* dentist:

  * org:read
  * agent:read
  * provider:read (optionally provider:write if you want doctors editing schedules)
  * patient:read, patient:write
  * appointment:read, appointment:write, appointment:cancel
  * kb:read
* receptionist:

  * org:read
  * agent:read
  * provider:read (optionally provider:write)
  * patient:read, patient:write
  * appointment:read, appointment:write, appointment:cancel
  * kb:read

3. Implement `require_permissions(*perms)` dependency (NOT role checks directly in endpoints).

* Endpoints should say: `Depends(require_permissions("agent:write"))`
* This makes future RBAC updates trivial.

#### Role storage

* `profiles.role` is `user_role` enum.
* Align enum values to: `owner`, `dentist`, `receptionist`.

### 7) Security Requirements

* Enforce Supabase RLS (assume policies exist) but still enforce org checks in API.
* Validate ALL inputs with Pydantic.
* Add structured audit logs for create/update/delete:

  * user_id, organization_id, route, entity_id, action
* Never return secrets (service role key).
* Configure strict CORS allowlist.
* Pagination for list endpoints.
* Friendly errors:

  * appointment slot conflict → HTTP 409

### 8) Supabase Schema (source of truth)

Use exactly these tables/fields:

organizations:

* organization_id uuid PK
* name text
* timezone text default 'UTC'
* created_at timestamptz

agents:

* agent_id text PK (used by LiveKit dispatch metadata)
* organization_id uuid FK → organizations
* agent_name text default 'Assistant'
* office_name text default 'Dental Office'
* system_prompt text
* first_message text
* voice_id text nullable
* created_at timestamptz

providers:

* provider_id uuid PK
* organization_id uuid FK
* name text
* service_types text[]
* working_hours jsonb
* created_at timestamptz

patients:

* patient_id uuid PK
* organization_id uuid FK
* full_name text
* date_of_birth date
* phone text nullable
* email text nullable
* created_at timestamptz

appointments:

* appointment_id uuid PK
* organization_id uuid FK
* agent_id text nullable FK → agents(agent_id)
* patient_id uuid FK → patients
* provider_id uuid FK → providers
* appointment_date date
* appointment_time time
* service_type text default 'general'
* status text default 'scheduled'
* created_at timestamptz
* UNIQUE(provider_id, appointment_date, appointment_time)
* index (organization_id, appointment_date)

knowledge_base:

* id uuid PK
* organization_id uuid FK
* topic text nullable
* content text
* embedding vector nullable (pgvector)
* created_at timestamptz
* index (organization_id)

profiles:

* id uuid PK → auth.users.id
* organization_id uuid nullable
* full_name text nullable
* role user_role default 'receptionist'
* avatar_url text nullable
* created_at timestamptz

### 9) API Routes (permission-based)

Implement routes with permissions (not hardcoded roles):

Health / Meta

* GET /health -> { ok: true }
* GET /me -> profile + org summary + role

Organization

* POST /org/onboard  (permission: `org:update`)

  * create org
  * set caller profile.organization_id
  * set caller role = owner
  * optionally create a default agent record
* GET /org (permission: `org:read`)
* PATCH /org (permission: `org:update`)

Users

* GET /users (permission: `user:list`)
* POST /users/invite (permission: `user:invite`)

  * invite email + role
  * use service role for Supabase admin invite ONLY
  * still enforce org + permission checks in FastAPI
* PATCH /users/{user_id}/role (permission: `user:role:update`)

Agents

* GET /agents (permission: `agent:read`)
* GET /agents/{agent_id} (permission: `agent:read`)
* POST /agents (permission: `agent:write`)
* PATCH /agents/{agent_id} (permission: `agent:write`)

Providers

* GET /providers (permission: `provider:read`)
* POST /providers (permission: `provider:write`)
* PATCH /providers/{provider_id} (permission: `provider:write`)
* DELETE /providers/{provider_id} (permission: `provider:delete`) (optional — likely owner only)

Patients

* GET /patients?search=... (permission: `patient:read`)
* GET /patients/{patient_id} (permission: `patient:read`)
* POST /patients (permission: `patient:write`)
* PATCH /patients/{patient_id} (permission: `patient:write`)

Appointments

* GET /appointments?date=YYYY-MM-DD (permission: `appointment:read`)
* GET /appointments/{appointment_id} (permission: `appointment:read`)
* POST /appointments (permission: `appointment:write`)

  * enforce conflict check; return 409 on unique violation
* PATCH /appointments/{appointment_id} (permission: `appointment:write`)
* POST /appointments/{appointment_id}/cancel (permission: `appointment:cancel`) (or PATCH status)

Knowledge Base

* GET /knowledge-base/search?query=... (permission: `kb:read`)
* POST /knowledge-base/upload (permission: `kb:write`)
* DELETE /knowledge-base/{id} (permission: `kb:delete`)

### 10) Supabase Client Strategy

Build wrapper:

* **user_scoped** client: uses incoming user JWT → PostgREST (RLS enforced)
* **admin_scoped** client: service role key → only for privileged tasks (invites/onboard helpers)

For normal CRUD:

* always call Supabase using user token
* additionally verify returned rows match context.organization_id (defense in depth)

### 11) Deliverable (complete project skeleton)

Generate a complete FastAPI project:

* `app/main.py` (app init, routers, CORS)
* `app/config.py` (settings/env)
* `app/auth/jwt.py` (JWKS verify + cache)
* `app/auth/deps.py`:

  * `get_current_user_context()`
  * `require_permissions(...)`
* `app/rbac/permissions.py` (permission constants)
* `app/rbac/roles.py` (role → permissions mapping)
* `app/supabase/client.py` (user/admin PostgREST wrappers)
* `app/routers/*.py` (grouped routes)
* `app/schemas/*.py` (pydantic models)
* `app/utils/logging.py` (audit logger)
* `README.md` (env + run commands + manual test checklist)

Implementation requirements:

* async endpoints
* OpenAPI docs
* consistent error handling
* pagination helpers
* clean, modular code to support RBAC expansion



create a documention.md file that lists a developer friendly doc of the whole architecture is something a frontned developer can use when developing. Do this at the end