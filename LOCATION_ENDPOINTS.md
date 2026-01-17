---
title: Multi-Location API & UX Guide
description: Endpoints, usage patterns, and frontend UX considerations for multi-location support.
---

# Multi-Location API & UX Guide

This guide covers multi-location endpoints, request/response examples, and UX recommendations to deliver a great admin and staff experience.

## Core Concepts

- **Owner/Admin**: Implicit access to all locations.
- **Manager**: Assigned to exactly one location.
- **Staff (Dentist/Receptionist)**: Assigned to one or more locations.
- **Location filters**: Most list endpoints accept `location_id`.
- **Create endpoints**: Require `location_id` in the request body.

## Roles & Permissions

### Roles

- **owner**: Full access to all permissions (org-wide + location).
- **admin**: Full operational access, including org-wide analytics and location management.
- **manager**: Location-scoped management (assigned to one location).
- **dentist**: Clinical data access for assigned locations.
- **receptionist**: Scheduling + patient access for assigned locations.

### Permission Keys

- `org:read`, `org:update`
- `location:read`, `location:write`, `location:delete`, `location:assign`
- `user:invite`, `user:role:update`, `user:list`, `user:location:assign`
- `agent:read`, `agent:write`
- `provider:read`, `provider:write`, `provider:delete`
- `provider:schedule:read`, `provider:schedule:write`
- `patient:read`, `patient:write`
- `appointment:read`, `appointment:write`, `appointment:cancel`
- `kb:read`, `kb:write`, `kb:delete`
- `call:read`, `call:write`
- `phone_number:read`, `phone_number:write`
- `service_type:read`, `service_type:write`, `service_type:delete`
- `analytics:read`, `analytics:org_wide`

### Role → Permissions Map (frontend reference)

| Role | Permissions |
|---|---|
| `owner` | **All permissions** |
| `admin` | `org:read`, `org:update`, `location:*`, `user:*`, `agent:*`, `provider:*`, `provider:schedule:*`, `patient:*`, `appointment:*`, `kb:*`, `call:*`, `phone_number:*`, `service_type:*`, `analytics:*` |
| `manager` | `org:read`, `location:read`, `user:list`, `agent:*`, `provider:*`, `provider:schedule:*`, `patient:*`, `appointment:*`, `kb:read`, `kb:write`, `call:read`, `phone_number:*`, `service_type:read`, `service_type:write`, `analytics:read` |
| `dentist` | `org:read`, `location:read`, `agent:read`, `provider:*`, `provider:schedule:*`, `patient:*`, `appointment:*`, `kb:read`, `call:read`, `phone_number:read`, `service_type:read` |
| `receptionist` | `org:read`, `location:read`, `agent:read`, `provider:*`, `provider:schedule:*`, `patient:*`, `appointment:*`, `kb:read`, `call:read`, `phone_number:read`, `service_type:read`, `service_type:write` |

## Location Endpoints

### List locations
`GET /locations`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  https://api.yourdomain.com/locations
```

**Response**
```json
[
  {
    "location_id": "uuid",
    "organization_id": "uuid",
    "name": "Main Location",
    "timezone": "America/New_York",
    "is_active": true,
    "is_default": true
  }
]
```

### Create location (owner/admin)
`POST /locations`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Downtown Office",
    "timezone": "America/Los_Angeles"
  }' \
  https://api.yourdomain.com/locations
```

**Response**
```json
{
  "location_id": "uuid",
  "organization_id": "uuid",
  "name": "Downtown Office",
  "timezone": "America/Los_Angeles",
  "is_active": true,
  "is_default": false,
  "created_at": "2025-01-16T18:22:11.123Z",
  "updated_at": "2025-01-16T18:22:11.123Z"
}
```

### Update location (owner/admin)
`PATCH /locations/{location_id}`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -X PATCH \
  -d '{
    "name": "Downtown Office",
    "address": "123 Main St",
    "city": "Austin",
    "state": "TX",
    "zip_code": "78701",
    "timezone": "America/Chicago",
    "is_active": true
  }' \
  https://api.yourdomain.com/locations/<LOCATION_ID>
```

**Response**
```json
{
  "location_id": "uuid",
  "organization_id": "uuid",
  "name": "Downtown Office",
  "address": "123 Main St",
  "city": "Austin",
  "state": "TX",
  "zip_code": "78701",
  "timezone": "America/Chicago",
  "is_active": true,
  "is_default": false,
  "created_at": "2025-01-16T18:22:11.123Z",
  "updated_at": "2025-01-16T20:05:44.456Z"
}
```

### Assign user to location (owner/admin)
`POST /locations/{location_id}/users/{user_id}`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -X POST https://api.yourdomain.com/locations/<LOCATION_ID>/users/<USER_ID>
```

**Response**
```json
{
  "message": "User assigned to location",
  "user_id": "uuid",
  "location_id": "uuid",
  "can_manage": false
}
```

### Remove user from location
`DELETE /locations/{location_id}/users/{user_id}`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -X DELETE https://api.yourdomain.com/locations/<LOCATION_ID>/users/<USER_ID>
```

**Response**
```json
{
  "message": "User removed from location",
  "user_id": "uuid",
  "location_id": "uuid"
}
```

## Location-Aware Endpoints

### List endpoints with `location_id` filter

| Endpoint | Query Param |
|---|---|
| `GET /agents` | `location_id` |
| `GET /providers` | `location_id` |
| `GET /patients` | `location_id` |
| `GET /appointments` | `location_id` |
| `GET /calls` | `location_id` |
| `GET /phone-numbers` | `location_id` |
| `GET /service-types` | `location_id` |
| `GET /knowledge-base` | `location_id` |
| `GET /knowledge-base/documents` | `location_id` |
| `GET /analytics/dashboard` | `location_id` |

Example:
```bash
curl -H "Authorization: Bearer <TOKEN>" \
  "https://api.yourdomain.com/appointments?location_id=<LOCATION_ID>"
```

### Create endpoints (require `location_id`)

| Endpoint | Field |
|---|---|
| `POST /agents` | `location_id` |
| `POST /providers` | `location_id` |
| `POST /patients` | `location_id` |
| `POST /appointments` | `location_id` |
| `POST /phone-numbers/purchase` | `location_id` |
| `POST /service-types` | `location_id` |
| `POST /knowledge-base/text` | `location_id` |
| `POST /knowledge-base/upload` | `location_id` (form field) |

## Analytics Endpoints

### Location dashboard
`GET /analytics/dashboard?location_id=<LOCATION_ID>&period=today`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  "https://api.yourdomain.com/analytics/dashboard?location_id=<LOCATION_ID>&period=today"
```

### Organization-wide analytics (owner/admin)
`GET /analytics/organization?period=this_month`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  "https://api.yourdomain.com/analytics/organization?period=this_month"
```

### Per-location analytics list (owner/admin)
`GET /analytics/locations?period=this_month`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  "https://api.yourdomain.com/analytics/locations?period=this_month"
```

## Knowledge Base Location Enforcement

### Text entry
`POST /knowledge-base/text`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "Office Policies",
    "content": "Our office hours are 9-5.",
    "location_id": "<LOCATION_ID>"
  }' \
  https://api.yourdomain.com/knowledge-base/text
```

### File upload (multipart)
`POST /knowledge-base/upload`

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  -F "file=@/path/to/file.pdf" \
  -F "topic=Office Policies" \
  -F "location_id=<LOCATION_ID>" \
  https://api.yourdomain.com/knowledge-base/upload
```

## WebSocket Considerations

Clients can connect with optional `location_id`:

```
ws://api.yourdomain.com/ws/updates?token=<TOKEN>&location_id=<LOCATION_ID>
```

Location-scoped events include `location_id` and use `broadcast_scope="location"`.

## UX Recommendations

### 1) Location Selector
- Show only for owner/admin or users with >1 assigned location.
- Include an “All Locations” option for owners/admins.

### 2) Default Location
- Persist `default_location_id` from profile.
- Auto-select on login.
- Remember last selected location in local storage.

### 3) Manager Experience
- Hide location selector if only one assigned location.
- Lock location for all create forms.

### 4) Staff Experience
- If multiple locations assigned, allow switching.
- Show current location in header.

### 5) Analytics
- Owner/admin sees an org‑wide dashboard and per‑location breakdown.
- Managers/staff see only their assigned location.

### 6) Error Handling
If location access is denied, show:
“You don’t have access to this location. Contact your owner/admin.”

---

If you want a Postman collection or UI wireframes, I can add those next.

