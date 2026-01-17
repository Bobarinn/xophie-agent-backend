# Auth + Verification Implementation Guide

This document describes how to add authentication, owner onboarding, account verification (SMS PIN), and patient verification flows to the existing FastAPI + Supabase backend. It also outlines future-proofing for OAuth providers like Google.

---

## 1) Current State (What Exists)

- **JWT auth** is already enforced in `get_current_user_context` via Supabase JWKS.
- **Login** endpoint exists: `POST /auth/login` (password grant via Supabase).
- **RBAC** is already implemented with role → permissions mapping.

What’s missing:
- Signup + onboarding flow for owners
- Account verification via SMS pin (or optional email)
- Patient verification flow (no password)
- OAuth provider login (future-ready)

---

## 2) Proposed Flows (High‑Level)

### A) Owner Signup + Onboarding
1. Owner signs up with email/password (Supabase Auth)
2. System sends **verification PIN via SMS**
3. Owner verifies PIN
4. Owner completes onboarding: org + default location details
5. Owner is assigned role = `owner`, default_location_id, and org_id

### B) Staff Signup (Invite)
1. Owner/admin creates **email‑only invite** (expires if not accepted)
2. Invitee accepts invite + sets password (Supabase)
3. If role requires location, invite must include `location_id`
4. Optional SMS verification (if phone is provided)

### C) Provider Creation + Optional Dentist Account
1. Admin creates provider record
2. Admin can toggle **"Create dentist account"**
3. If enabled, a dentist profile is created and **linked both ways**:
   - `providers.profile_id` points to `profiles.id`
   - `profiles.provider_id` points to `providers.provider_id`
4. Dentist profile gets role `dentist` and inherits provider location(s)

### D) Patient Verification (No Password)
1. After appointment booking, system sends **verification link**
2. Link prompts patient to enter **SMS PIN** before showing/editing details
3. PIN expires (e.g., 10 minutes)
4. Token is one‑time‑use, short‑lived

---

## 3) Data Model (New Tables)

### `sms_verification_codes`
Tracks OTPs for user or patient verification.

**Fields**
- `id UUID`
- `phone_number TEXT`
- `code_hash TEXT`
- `context TEXT` (e.g., `user_signup`, `patient_verify`)
- `entity_id UUID` (user_id or patient_id)
- `expires_at TIMESTAMPTZ`
- `used_at TIMESTAMPTZ`
- `created_at TIMESTAMPTZ`

### `patient_verification_tokens`
Stores a short‑lived token for patient links.

**Fields**
- `id UUID`
- `patient_id UUID`
- `appointment_id UUID`
- `token_hash TEXT`
- `expires_at TIMESTAMPTZ`
- `used_at TIMESTAMPTZ`
- `created_at TIMESTAMPTZ`

### `user_invites`
Tracks email‑only invitations for staff members.

**Fields**
- `invite_id UUID`
- `organization_id UUID`
- `email TEXT`
- `role TEXT`
- `location_id UUID` (required for manager/dentist/receptionist)
- `invited_by UUID`
- `token_hash TEXT`
- `expires_at TIMESTAMPTZ`
- `accepted_at TIMESTAMPTZ`
- `created_at TIMESTAMPTZ`

---

## 4) New API Endpoints

### Auth / Users

#### `POST /auth/signup`
Creates a Supabase user (email/password).  
Response: `user_id`, `needs_verification: true`

#### `POST /auth/request-verification`
Send SMS PIN to user phone.  
Body: `{ phone_number, context }`

#### `POST /auth/verify-pin`
Verify SMS PIN and mark verified.  
Body: `{ phone_number, code, context }`

#### `POST /auth/onboard`
Creates org + default location, sets role = owner  
Body: `{ org_name, location_name, timezone, address, phone }`

---

### User Invites

#### `POST /auth/invites`
Create email invite (owner/admin only).  
Body: `{ email, role, location_id? }`

#### `GET /auth/invites/verify?token=...`
Validates invite token and returns invite details.

#### `POST /auth/invites/accept`
Accept invite + create Supabase user + profile.  
Body: `{ token, password, full_name }`

#### `DELETE /auth/invites/{invite_id}`
Cancel invite (owner/admin only).

---

### Provider + Dentist Link

#### `POST /providers`
Add optional fields:
- `create_dentist_account: boolean`
- `dentist_email?: string`
- `dentist_full_name?: string`

If `create_dentist_account` is `true`, create a dentist profile and link it:
- `providers.profile_id`
- `profiles.provider_id`

---

### Patient Verification

#### `POST /patient/verification-link`
Creates a token and sends link + SMS PIN to patient  
Body: `{ patient_id, appointment_id }`

#### `POST /patient/verify-pin`
Verify PIN for patient context  
Body: `{ phone_number, code, token }`

#### `GET /patient/verify?token=...`
Returns masked patient info + “PIN required”  
Only allows completion after valid PIN

#### `PATCH /patient/verify`
Allows patient to update limited fields (name, email, phone)  
Requires `token` + verified PIN

---

## 5) SMS Verification Logic

- Generate a 6‑digit PIN
- Hash it (`bcrypt` or `sha256+salt`)
- Save hash in `sms_verification_codes`
- TTL: 10 minutes
- Mark `used_at` on successful verification
- Rate limit by phone + IP (e.g., 5 per hour)

---

## 6) Security & Expiration

- Verification links are **short‑lived** (10–30 min)
- Tokens are **one‑time**: mark `used_at`
- PIN required **even with link**
- If token is expired or used, return 401

---

## 7) Future OAuth (Google, etc.)

**Design now so later OAuth is easy:**

- Store `auth_provider` in profiles (`email`, `google`, etc.)
- Add `/auth/oauth/start` and `/auth/oauth/callback`
- Use Supabase OAuth (preferred) to avoid custom token handling

---

## 8) Suggested Implementation Notes

- Use Supabase Auth for user creation + JWT validation
- Store phone verification state in `profiles` (e.g., `phone_verified`)
- For patients, do **not** create Supabase Auth users
- Limit patient updates to safe fields only
- For dentist‑linked providers, keep a **bidirectional link** so the provider
  and the profile stay in sync

---

## 9) Example UX

### Owner Signup:
1. Email + password
2. Enter phone, get SMS PIN
3. Verify PIN
4. Fill org + location details

### Invite Acceptance:
1. Invitee opens email link
2. Sets password + full name
3. Account activates and gets access to assigned location(s)

### Provider Creation with Dentist Account:
1. Admin creates provider
2. Toggles “Create dentist account”
3. Dentist receives invite (email) or account is created directly

### Patient Verification:
1. Patient receives link + PIN
2. Click link → input PIN
3. Update details

---

## 10) Open Questions to Decide

- Should SMS be mandatory for all users?
- Should patient verification require both token + pin?
- Should PIN be replaced by magic link for email‑verified patients?
- Should dentist account creation be immediate or invite‑based?

---

## 11) Invite Flow Details (Recommended)

### Why invites should be **pending** until accepted
- Safer: no orphaned profiles for unverified emails
- Cleaner: avoids unused profiles in your org
- Aligns with least‑privilege onboarding

### Recommended Implementation
1. Create `user_invites` row with `token_hash` + `expires_at`
2. Send email with invite link (token)
3. Invitee sets password and accepts
4. Create Supabase user + profile **only on acceptance**
5. On expiry or cancel: delete invite (no profile exists)

### Alternative (less ideal)
Create profile as `inactive` and delete on expiry. This adds complexity
and increases risk of stale data.

---

## 12) Location Rules on Invite

- `owner` and `admin`: no location required (org‑wide access)
- `manager`: **location required** (exactly one)
- `dentist` and `receptionist`: location required (one or more)

If role requires location and none is provided, return 400.

---

## 13) Email Provider Suggestions

Developer‑friendly providers:
- **Resend** (simple API + nice templates)
- **Postmark** (great deliverability, easy setup)
- **SendGrid** (widely used, more config)

Resend is the fastest to integrate for a small team.

---

If you want, I can draft the SQL migrations, schemas, and FastAPI router skeletons for invites + provider linking next.