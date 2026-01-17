---
title: HIPAA Audit Logging Guide
description: App-wide audit logging blueprint for HIPAA readiness (events, schema, retention, and enforcement).
---

# HIPAA Audit Logging Guide

This guide describes how to implement app‑wide audit logging for HIPAA compliance readiness across the entire backend. It covers **what to log**, **where to log**, **how to store it**, and **how to secure and retain it**.

> Note: This is not legal advice. Treat this as a technical blueprint to support HIPAA readiness and discuss final policy requirements with compliance counsel.

---

## 1) Goals (What HIPAA Expects)

HIPAA Security Rule requires **audit controls** to record and examine activity in information systems that contain or use ePHI. At a minimum, you need:

- **Who** performed the action (user/patient/system)
- **What** was accessed or changed (resource + entity id)
- **When** it happened (UTC timestamp)
- **Where** it happened (IP, device, user agent)
- **Outcome** (success/failure)
- **Why** it happened (request path, action type)

---

## 2) What to Log (Coverage Matrix)

Log **every request** (success + failure) and add **entity‑level** details for mutations.

### Auth + Identity
- Sign‑in / sign‑up / password reset / token refresh
- MFA/SMS verification success/failure
- Invite accept / role change
- Account lockouts or suspicious activity flags

### CRUD Endpoints (All)
- `GET` list + detail
- `POST` create
- `PATCH` update
- `DELETE` delete
- Uploads, exports, imports

### System Events
- WebSocket connect/disconnect
- Rate limit triggers
- Permissions failures (403)
- 401 auth failures

### ePHI‑Sensitive
- Patient records (PHI)
- Calls + transcripts
- Appointments
- Knowledge base documents that contain PHI
- Phone numbers tied to patient context

---

## 3) Audit Log Schema (Recommended)

Create a dedicated `audit_logs` table with **immutable append‑only** writes.

**Recommended fields**
- `audit_id UUID`
- `organization_id UUID`
- `location_id UUID` (nullable for org‑wide)
- `actor_type TEXT` (`user`, `patient`, `system`)
- `actor_id UUID` (nullable for system)
- `actor_role TEXT` (role at time of action)
- `action TEXT` (`login`, `create`, `update`, `delete`, `read`, `verify_pin`, etc.)
- `resource_type TEXT` (`patient`, `appointment`, `call`, etc.)
- `resource_id UUID` (nullable for list actions)
- `request_id TEXT` (correlate logs across services)
- `path TEXT`
- `method TEXT`
- `status_code INT`
- `success BOOLEAN`
- `ip_address TEXT`
- `user_agent TEXT`
- `metadata JSONB` (diffs, filters, payload summary)
- `created_at TIMESTAMPTZ`

**Privacy tip:** do **not** log raw PHI fields. Store deltas or field names only, or use redaction.

---

## 4) Where to Log (Layering Strategy)

### A) Middleware (Required)
Log **every request** at the HTTP layer (including failures).

Capture:
- method, path, status, duration, request_id, org_id, user_id, ip, user_agent

### B) Router Helpers (For Mutations)
Augment with entity details:
- resource_type, resource_id, action (`create`, `update`, `delete`)
- field names changed (not raw values)

### C) Background/Async Jobs
Log for:
- syncs, exports, automated reminders, nightly jobs

---

## 5) HIPAA‑Ready Policies (Minimum)

- **Retention:** 6 years minimum
- **Immutable:** no updates or deletes except legal hold
- **Access Control:** audit logs are admin/owner only
- **Separation:** restrict audit log table from normal app access
- **Encryption:** at rest + in transit

---

## 6) Suggested Implementation Steps

1. **Create `audit_logs` table** (SQL migration)
2. Add **request logging middleware**
3. Add **utility helper** for entity logging (create/update/delete)
4. Standardize **request_id** injection per request
5. Update critical endpoints to call audit helper
6. Apply **RLS policy** (only owner/admin access)
7. Add retention policy + archiving strategy

---

## 7) Sample SQL (Table + Indexes)

```sql
CREATE TABLE audit_logs (
  audit_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
  location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL,
  actor_type TEXT NOT NULL,
  actor_id UUID,
  actor_role TEXT,
  action TEXT NOT NULL,
  resource_type TEXT,
  resource_id UUID,
  request_id TEXT,
  path TEXT NOT NULL,
  method TEXT NOT NULL,
  status_code INT NOT NULL,
  success BOOLEAN NOT NULL DEFAULT TRUE,
  ip_address TEXT,
  user_agent TEXT,
  metadata JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_org ON audit_logs(organization_id);
CREATE INDEX idx_audit_location ON audit_logs(location_id);
CREATE INDEX idx_audit_resource ON audit_logs(resource_type, resource_id);
CREATE INDEX idx_audit_actor ON audit_logs(actor_type, actor_id);
CREATE INDEX idx_audit_created_at ON audit_logs(created_at DESC);

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Only owner/admin can read audit logs
CREATE POLICY "Audit logs read (owner/admin)"
ON audit_logs FOR SELECT
USING (
  organization_id IN (
    SELECT organization_id FROM profiles
    WHERE id = auth.uid()
      AND role IN ('owner','admin')
  )
);

-- Disallow updates/deletes from clients
CREATE POLICY "Audit logs insert (server only)"
ON audit_logs FOR INSERT
WITH CHECK (true);
```

---

## 8) FastAPI Middleware (Recommended)

Log **every request** at the middleware level.

**What it should include:**
- request_id (generate UUID)
- start_time / duration
- user_id, org_id, role (if available)
- status_code
- method, path, ip, user_agent

**Failure logging:** ensure exceptions are captured and logged with `success=false`.

---

## 9) Entity‑Level Audit Helper

Create a helper like:
- `log_audit(user, path, action, resource_type, resource_id, metadata)`

Use it in:
- `create_*` endpoints (`action=create`)
- `update_*` endpoints (`action=update`)
- `delete_*` endpoints (`action=delete`)

Add `metadata` for:
- fields changed
- location_id
- filters used (for list + search)

---

## 10) Redaction Guidance

Never log raw PHI:
- diagnosis details
- full transcript text
- SSNs / DOB / insurance numbers

Instead log:
- field names changed
- lengths or counts
- masked values (e.g., last 4 digits)

---

## 11) Audit Log API (Optional)

- `GET /audit-logs` for owner/admin
- `GET /audit-logs/{id}` for detail
- filters: date range, actor, resource_type, location_id

---

## 12) Validation Checklist

- [ ] Every request produces one audit record
- [ ] Mutations include resource_id and action
- [ ] 401/403 errors are logged
- [ ] Audit logs are immutable
- [ ] Access restricted to owner/admin
- [ ] No PHI in metadata
- [ ] Retention policy ≥ 6 years

---

If you want, I can generate the migration file and middleware implementation next.

