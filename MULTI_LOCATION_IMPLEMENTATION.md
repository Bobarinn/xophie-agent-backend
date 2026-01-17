# Multi-Location Implementation Guide

This document provides a comprehensive implementation plan for adding multi-location support to the Dental AI Operations Platform.

## Table of Contents

1. [Overview](#overview)
2. [Database Schema Changes](#database-schema-changes)
3. [Roles and Permissions](#roles-and-permissions)
4. [API Endpoints](#api-endpoints)
5. [Caching Updates](#caching-updates)
6. [WebSocket Updates](#websocket-updates)
7. [Rate Limiting](#rate-limiting)
8. [Migration Strategy](#migration-strategy)
9. [Frontend Considerations](#frontend-considerations)
10. [Testing Checklist](#testing-checklist)

---

## Overview

### Current State
- Each organization = one location
- All entities (agents, providers, patients, etc.) are scoped to `organization_id`
- No concept of locations within an organization

### Target State
- Organizations can have multiple locations
- Entities are scoped to both `organization_id` AND `location_id`
- Role-based location access:
  - **Owner**: Implicit access to all locations
  - **Manager**: Assigned to ONE location only
  - **Dentist/Receptionist**: Assigned to specific location(s)

### Key Principles
1. Owners always have access to all locations (implicit, no table entries)
2. Onboarding always creates an owner with a default location
3. Location creation is owner-only
4. Managers are limited to exactly one location
5. Backward compatibility: existing single-location orgs continue to work

---

## Database Schema Changes

### Phase 1: Create New Tables

```sql
-- ============================================================================
-- 1. CREATE LOCATIONS TABLE
-- ============================================================================

CREATE TABLE locations (
    location_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    address TEXT,
    city TEXT,
    state TEXT,
    zip_code TEXT,
    country TEXT DEFAULT 'US',
    phone_number TEXT,
    email TEXT,
    timezone TEXT DEFAULT 'UTC',
    is_active BOOLEAN DEFAULT TRUE,
    is_default BOOLEAN DEFAULT FALSE, -- Marks the default/main location
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT unique_location_name_per_org UNIQUE(organization_id, name)
);

-- Indexes
CREATE INDEX idx_locations_org ON locations(organization_id);
CREATE INDEX idx_locations_org_active ON locations(organization_id, is_active);
CREATE INDEX idx_locations_default ON locations(organization_id, is_default) WHERE is_default = TRUE;

-- Trigger for updated_at
CREATE OR REPLACE FUNCTION update_locations_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER locations_updated_at
    BEFORE UPDATE ON locations
    FOR EACH ROW
    EXECUTE FUNCTION update_locations_updated_at();

-- RLS Policies
ALTER TABLE locations ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can view locations in their organization"
    ON locations FOR SELECT
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

CREATE POLICY "Owners can insert locations"
    ON locations FOR INSERT
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));

CREATE POLICY "Owners can update locations"
    ON locations FOR UPDATE
    USING (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));

CREATE POLICY "Owners can delete locations"
    ON locations FOR DELETE
    USING (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));


-- ============================================================================
-- 2. CREATE USER LOCATION ACCESS TABLE
-- ============================================================================

CREATE TABLE user_location_access (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    location_id UUID NOT NULL REFERENCES locations(location_id) ON DELETE CASCADE,
    can_manage BOOLEAN DEFAULT FALSE, -- TRUE for managers
    granted_by UUID REFERENCES profiles(id),
    granted_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT unique_user_location UNIQUE(user_id, location_id)
);

-- Enforce: managers can only have ONE location (partial unique index)
CREATE UNIQUE INDEX idx_manager_single_location 
    ON user_location_access(user_id) 
    WHERE can_manage = TRUE;

-- Indexes
CREATE INDEX idx_user_location_access_user ON user_location_access(user_id);
CREATE INDEX idx_user_location_access_location ON user_location_access(location_id);

-- RLS Policies
ALTER TABLE user_location_access ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can view their own location access"
    ON user_location_access FOR SELECT
    USING (user_id = auth.uid());

CREATE POLICY "Owners can view all location access in org"
    ON user_location_access FOR SELECT
    USING (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );

CREATE POLICY "Owners can manage location access"
    ON user_location_access FOR ALL
    USING (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );
```

### Phase 2: Add location_id to Existing Tables

```sql
-- ============================================================================
-- 3. ADD location_id TO EXISTING TABLES
-- ============================================================================

-- Add location_id column to all location-scoped tables
-- Initially nullable for migration

-- Agents
ALTER TABLE agents ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_agents_location ON agents(location_id);

-- Providers
ALTER TABLE providers ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_providers_location ON providers(location_id);

-- Patients
ALTER TABLE patients ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_patients_location ON patients(location_id);

-- Appointments
ALTER TABLE appointments ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_appointments_location ON appointments(location_id);
CREATE INDEX idx_appointments_location_date ON appointments(location_id, appointment_date);

-- Phone Numbers
ALTER TABLE phone_numbers ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_phone_numbers_location ON phone_numbers(location_id);

-- Provider Schedules
ALTER TABLE provider_schedules ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_provider_schedules_location ON provider_schedules(location_id);

-- Service Types
ALTER TABLE service_types ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_service_types_location ON service_types(location_id);

-- Calls
ALTER TABLE calls ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_calls_location ON calls(location_id);

-- Knowledge Base Documents (optional - can be org-wide or location-specific)
ALTER TABLE knowledge_base_documents ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_kb_documents_location ON knowledge_base_documents(location_id);

-- Knowledge Base Chunks (inherits from document)
ALTER TABLE knowledge_base ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
CREATE INDEX idx_kb_location ON knowledge_base(location_id);
```

### Phase 3: Update Profiles Table

```sql
-- ============================================================================
-- 4. UPDATE PROFILES TABLE
-- ============================================================================

-- Add manager role to user_role enum
ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'manager' AFTER 'owner';

-- Add admin role for future flexibility
ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'admin' AFTER 'owner';

-- Optionally: Add default_location_id to profiles for quick access
ALTER TABLE profiles ADD COLUMN default_location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
```

### Phase 4: Data Migration

```sql
-- ============================================================================
-- 5. MIGRATE EXISTING DATA
-- ============================================================================

-- Step 1: Create default location for each existing organization
INSERT INTO locations (organization_id, name, timezone, is_active, is_default)
SELECT 
    organization_id,
    name || ' - Main Location',
    COALESCE(timezone, 'UTC'),
    TRUE,
    TRUE
FROM organizations
ON CONFLICT DO NOTHING;

-- Step 2: Get the location IDs we just created
-- (This will be done in the application or as separate queries)

-- Step 3: Backfill location_id for all entities
-- Run these one table at a time to avoid locking issues

UPDATE agents a
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = a.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE a.location_id IS NULL;

UPDATE providers p
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.location_id IS NULL;

UPDATE patients p
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.location_id IS NULL;

UPDATE appointments a
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = a.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE a.location_id IS NULL;

UPDATE phone_numbers pn
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = pn.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE pn.location_id IS NULL;

UPDATE provider_schedules ps
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = ps.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE ps.location_id IS NULL;

UPDATE service_types st
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = st.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE st.location_id IS NULL;

UPDATE calls c
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = c.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE c.location_id IS NULL;

-- Knowledge base documents (optional - leave NULL for org-wide)
-- Only update if you want all existing docs to be location-specific
-- UPDATE knowledge_base_documents kd
-- SET location_id = (
--     SELECT location_id 
--     FROM locations l 
--     WHERE l.organization_id = kd.organization_id 
--     AND l.is_default = TRUE
--     LIMIT 1
-- )
-- WHERE kd.location_id IS NULL;

-- Step 4: Set default_location_id for existing users
UPDATE profiles p
SET default_location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.default_location_id IS NULL AND p.organization_id IS NOT NULL;
```

### Phase 5: Add NOT NULL Constraints (After Migration)

```sql
-- ============================================================================
-- 6. ADD NOT NULL CONSTRAINTS (Run AFTER migration is verified)
-- ============================================================================

-- Only run these after confirming all data is migrated

ALTER TABLE agents ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE providers ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE patients ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE appointments ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE phone_numbers ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE provider_schedules ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE service_types ALTER COLUMN location_id SET NOT NULL;
ALTER TABLE calls ALTER COLUMN location_id SET NOT NULL;
-- Note: knowledge_base tables keep location_id nullable (org-wide docs allowed)
```

### Phase 6: Update Unique Constraints

```sql
-- ============================================================================
-- 7. UPDATE UNIQUE CONSTRAINTS
-- ============================================================================

-- Appointments: Update unique constraint to be per-location
ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_provider_id_appointment_date_appointment_time_key;
ALTER TABLE appointments ADD CONSTRAINT unique_appointment_slot 
    UNIQUE(location_id, provider_id, appointment_date, appointment_time);

-- Phone Numbers: One phone per location (not per org)
-- This may already exist or need updating depending on your schema
-- ALTER TABLE phone_numbers ADD CONSTRAINT unique_phone_per_location 
--     UNIQUE(location_id, phone_number);

-- Provider Schedules: Add location to unique constraint
ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS provider_schedules_provider_id_schedule_date_key;
ALTER TABLE provider_schedules ADD CONSTRAINT unique_schedule_block 
    UNIQUE(location_id, provider_id, schedule_date, start_time);
```

---

## Roles and Permissions

### Updated Role Enum

```python
# app/rbac/roles.py

class Role:
    """User roles."""
    OWNER = "owner"
    ADMIN = "admin"       # NEW: Org-wide admin, below owner
    MANAGER = "manager"   # NEW: Location manager
    DENTIST = "dentist"
    RECEPTIONIST = "receptionist"
```

### Updated Permissions

```python
# app/rbac/permissions.py

class Permission(str, Enum):
    """Permission enum for role-based access control."""

    # Organization permissions
    ORG_READ = "org:read"
    ORG_UPDATE = "org:update"

    # Location permissions (NEW)
    LOCATION_READ = "location:read"
    LOCATION_WRITE = "location:write"
    LOCATION_DELETE = "location:delete"
    LOCATION_ASSIGN = "location:assign"  # Assign users to locations

    # User permissions
    USER_INVITE = "user:invite"
    USER_ROLE_UPDATE = "user:role:update"
    USER_LIST = "user:list"
    USER_LOCATION_ASSIGN = "user:location:assign"  # NEW

    # Agent permissions
    AGENT_READ = "agent:read"
    AGENT_WRITE = "agent:write"

    # Provider permissions
    PROVIDER_READ = "provider:read"
    PROVIDER_WRITE = "provider:write"
    PROVIDER_DELETE = "provider:delete"
    PROVIDER_SCHEDULE_READ = "provider:schedule:read"
    PROVIDER_SCHEDULE_WRITE = "provider:schedule:write"

    # Patient permissions
    PATIENT_READ = "patient:read"
    PATIENT_WRITE = "patient:write"

    # Appointment permissions
    APPOINTMENT_READ = "appointment:read"
    APPOINTMENT_WRITE = "appointment:write"
    APPOINTMENT_CANCEL = "appointment:cancel"

    # Knowledge Base permissions
    KB_READ = "kb:read"
    KB_WRITE = "kb:write"
    KB_DELETE = "kb:delete"

    # Call permissions
    CALL_READ = "call:read"
    CALL_WRITE = "call:write"

    # Phone Number permissions
    PHONE_NUMBER_READ = "phone_number:read"
    PHONE_NUMBER_WRITE = "phone_number:write"

    # Service Type permissions
    SERVICE_TYPE_READ = "service_type:read"
    SERVICE_TYPE_WRITE = "service_type:write"

    # Analytics permissions (NEW)
    ANALYTICS_READ = "analytics:read"
    ANALYTICS_ORG_WIDE = "analytics:org_wide"  # View all locations
```

### Updated Role-Permission Mapping

```python
# app/rbac/roles.py

ROLE_PERMISSIONS: Dict[str, List[str]] = {
    Role.OWNER: ALL_PERMISSIONS,  # Owner has all permissions
    
    Role.ADMIN: [
        # Org-level (but not owner-only)
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
        Permission.LOCATION_WRITE.value,
        Permission.USER_INVITE.value,
        Permission.USER_ROLE_UPDATE.value,
        Permission.USER_LIST.value,
        Permission.USER_LOCATION_ASSIGN.value,
        # All entity permissions
        Permission.AGENT_READ.value,
        Permission.AGENT_WRITE.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PROVIDER_SCHEDULE_WRITE.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.KB_WRITE.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.PHONE_NUMBER_WRITE.value,
        Permission.SERVICE_TYPE_READ.value,
        Permission.SERVICE_TYPE_WRITE.value,
        Permission.ANALYTICS_READ.value,
        Permission.ANALYTICS_ORG_WIDE.value,
    ],
    
    Role.MANAGER: [
        # Location-level management
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
        Permission.USER_LIST.value,  # View users in their location
        # Full entity permissions (within location)
        Permission.AGENT_READ.value,
        Permission.AGENT_WRITE.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PROVIDER_SCHEDULE_WRITE.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.KB_WRITE.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.SERVICE_TYPE_READ.value,
        Permission.SERVICE_TYPE_WRITE.value,
        Permission.ANALYTICS_READ.value,
    ],
    
    Role.DENTIST: [
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
        Permission.AGENT_READ.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PROVIDER_SCHEDULE_WRITE.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.SERVICE_TYPE_READ.value,
    ],
    
    Role.RECEPTIONIST: [
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
        Permission.AGENT_READ.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.SERVICE_TYPE_READ.value,
    ],
}
```

---

## API Endpoints

### New Location Endpoints

| Method | Endpoint | Permission | Description |
|--------|----------|------------|-------------|
| GET | `/locations` | `location:read` | List all locations (filtered by access) |
| GET | `/locations/{location_id}` | `location:read` | Get location details |
| POST | `/locations` | `location:write` | Create new location (owner only) |
| PATCH | `/locations/{location_id}` | `location:write` | Update location |
| DELETE | `/locations/{location_id}` | `location:delete` | Delete location (owner only) |
| GET | `/locations/{location_id}/users` | `user:list` | List users with access to location |
| POST | `/locations/{location_id}/users` | `user:location:assign` | Assign user to location |
| DELETE | `/locations/{location_id}/users/{user_id}` | `user:location:assign` | Remove user from location |

### Updated Existing Endpoints

All existing list endpoints should add `location_id` query parameter:

| Endpoint | New Query Param | Behavior |
|----------|-----------------|----------|
| GET `/agents` | `?location_id=uuid` | Filter by location; owners see all if not specified |
| GET `/providers` | `?location_id=uuid` | Filter by location |
| GET `/patients` | `?location_id=uuid` | Filter by location |
| GET `/appointments` | `?location_id=uuid` | Filter by location |
| GET `/phone-numbers` | `?location_id=uuid` | Filter by location |
| GET `/service-types` | `?location_id=uuid` | Filter by location |
| GET `/calls` | `?location_id=uuid` | Filter by location |
| GET `/knowledge-base` | `?location_id=uuid` | Filter by location (null = org-wide) |

### Create Endpoints - Require location_id

All create endpoints should require `location_id` in request body:

| Endpoint | New Required Field |
|----------|-------------------|
| POST `/agents` | `location_id: UUID` |
| POST `/providers` | `location_id: UUID` |
| POST `/patients` | `location_id: UUID` |
| POST `/appointments` | `location_id: UUID` |
| POST `/phone-numbers/purchase` | `location_id: UUID` |
| POST `/service-types` | `location_id: UUID` |

### Analytics Endpoints Updates

| Method | Endpoint | Permission | Description |
|--------|----------|------------|-------------|
| GET | `/analytics/dashboard` | `analytics:read` | Location-filtered analytics |
| GET | `/analytics/organization` | `analytics:org_wide` | Org-wide analytics (owner/admin) |
| GET | `/analytics/locations` | `analytics:org_wide` | Per-location breakdown |
| GET | `/analytics/locations/{location_id}` | `analytics:read` | Specific location analytics |

### Updated Onboarding Endpoint

```
POST /org/onboard

Request:
{
  "name": "Dental Clinic",
  "timezone": "America/New_York",
  "full_name": "John Doe",
  "location_name": "Main Office"  // Optional, defaults to "{name} - Main Location"
}

Response:
{
  "organization": { ... },
  "location": { ... },  // Default location
  "message": "Organization created. You are the owner with access to all locations."
}
```

---

## Caching Updates

### New Cache Keys

```python
# app/utils/cache.py

# Add new cache TTLs
CACHE_TTL = {
    "default": 60,
    "organization": 600,
    "locations": 600,        # NEW: 10 minutes
    "agents": 300,
    "providers": 300,
    "patients": 120,
    "appointments": 60,
    "calls": 60,
    "phone_numbers": 600,
    "users": 300,
    "knowledge_base": 300,
    "analytics": 300,
    "user_location_access": 300,  # NEW
}
```

### Updated Cache Key Format

```python
# Cache key format: {entity_type}:{org_id}:{location_id}:{entity_id}:{suffix}

def entity_cache_key(
    entity_type: str,
    org_id: str,
    location_id: Optional[str] = None,  # NEW
    entity_id: Optional[str] = None,
    suffix: str = ""
) -> str:
    """Generate standardized cache key with optional location."""
    parts = [entity_type, org_id]
    if location_id:
        parts.append(f"loc:{location_id}")
    if entity_id:
        parts.append(entity_id)
    if suffix:
        parts.append(suffix)
    return ":".join(parts)

# Examples:
# "agents:org123:loc:loc456:list" - agents for specific location
# "agents:org123::list" - all agents for org (owner view)
# "providers:org123:loc:loc456:prov789" - specific provider
```

### New Cache Invalidation Functions

```python
# app/utils/cache.py

async def invalidate_location_cache(org_id: str, location_id: Optional[str] = None) -> int:
    """Invalidate location cache."""
    return await invalidate_entity_cache("locations", org_id, location_id)

async def invalidate_user_location_access_cache(org_id: str, user_id: Optional[str] = None) -> int:
    """Invalidate user location access cache."""
    return await invalidate_entity_cache("user_location_access", org_id, user_id)

# Update existing functions to accept location_id
async def invalidate_agents_cache(
    org_id: str,
    location_id: Optional[str] = None,
    agent_id: Optional[str] = None
) -> int:
    """Invalidate agents cache for an organization/location."""
    patterns = []
    if agent_id:
        patterns.append(f"agents:{org_id}:*:{agent_id}*")
    if location_id:
        patterns.append(f"agents:{org_id}:loc:{location_id}:*")
    patterns.append(f"agents:{org_id}:*list*")
    
    total_deleted = 0
    for pattern in patterns:
        deleted = await _cache.delete_pattern(pattern)
        total_deleted += deleted
    return total_deleted
```

---

## WebSocket Updates

### Updated Event Types

```python
# WebSocket event types with location context

# Location events (NEW)
"location_created"      # New location created
"location_updated"      # Location details updated
"location_deleted"      # Location deleted

# Updated existing events to include location_id
"agent_created"         # Include location_id in data
"agent_updated"
"provider_created"
"provider_updated"
"patient_created"
"patient_updated"
"appointment_created"
"appointment_updated"
"call_started"
"call_ended"
```

### Updated WebSocket Manager

```python
# app/utils/websocket_manager.py

class ConnectionManager:
    """Manages WebSocket connections per organization and location."""

    def __init__(self):
        # Map: organization_id -> Set[WebSocket]
        self.active_connections: dict[str, set[WebSocket]] = {}
        # NEW: Map: location_id -> Set[WebSocket]
        self.location_connections: dict[str, set[WebSocket]] = {}

    async def connect(
        self,
        websocket: WebSocket,
        organization_id: str,
        location_id: Optional[str] = None  # NEW
    ):
        """Connect with optional location scope."""
        await websocket.accept()
        
        # Add to organization connections
        if organization_id not in self.active_connections:
            self.active_connections[organization_id] = set()
        self.active_connections[organization_id].add(websocket)
        
        # Add to location connections if specified
        if location_id:
            if location_id not in self.location_connections:
                self.location_connections[location_id] = set()
            self.location_connections[location_id].add(websocket)

    async def broadcast_event(
        self,
        organization_id: str,
        event_type: str,
        data: dict,
        entity_type: str | None = None,
        entity_id: str | None = None,
        location_id: str | None = None,  # NEW
        broadcast_scope: str = "organization",  # "organization" | "location"
    ):
        """
        Broadcast event with location awareness.
        
        - broadcast_scope="organization": Broadcast to all org connections
        - broadcast_scope="location": Broadcast only to location connections
        """
        # Include location_id in event data
        if location_id:
            data["location_id"] = location_id
        
        message = {
            "type": event_type,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        if entity_type:
            message["entity_type"] = entity_type
        if entity_id:
            message["entity_id"] = entity_id
        if location_id:
            message["location_id"] = location_id

        # Determine broadcast target
        if broadcast_scope == "location" and location_id:
            connections = self.location_connections.get(location_id, set())
        else:
            connections = self.active_connections.get(organization_id, set())

        # Broadcast to connections
        disconnected = set()
        for connection in connections:
            try:
                await connection.send_json(message)
            except WebSocketDisconnect:
                disconnected.add(connection)
            except Exception:
                disconnected.add(connection)

        # Clean up disconnected
        for conn in disconnected:
            self.disconnect(conn)
```

### Updated WebSocket Endpoint

```python
# app/routers/websocket.py

@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(...),
    location_id: Optional[str] = Query(None),  # NEW: Optional location filter
):
    """
    WebSocket connection with optional location filtering.
    
    Query params:
    - token: JWT access token
    - location_id: Optional location ID to filter events
    """
    # Validate token and get user context
    user = await validate_ws_token(token)
    
    # Validate location access if specified
    if location_id:
        if not await can_access_location(user, location_id):
            await websocket.close(code=4003, reason="Location access denied")
            return
    
    await manager.connect(
        websocket,
        str(user.organization_id),
        location_id
    )
    
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
```

---

## Rate Limiting

### Updated Rate Limit Rules

```python
# app/utils/rate_limiter.py

# Add location-specific rate limits
route_overrides: dict[tuple[str, str], list[RateLimitRule]] = {
    # ... existing rules ...
    
    # Location endpoints
    ("POST", "/locations"): [
        RateLimitRule(
            name="location_create_user",
            limit=10,  # 10 locations per minute per user
            window_seconds=60,
            key_type="user",
        )
    ],
    ("POST", "/locations/*/users"): [
        RateLimitRule(
            name="location_assign_user",
            limit=30,  # 30 assignments per minute
            window_seconds=60,
            key_type="user",
        )
    ],
    
    # Analytics endpoints (potentially expensive)
    ("GET", "/analytics/organization"): [
        RateLimitRule(
            name="analytics_org_wide",
            limit=20,  # 20 requests per minute
            window_seconds=60,
            key_type="user",
        )
    ],
    ("GET", "/analytics/locations"): [
        RateLimitRule(
            name="analytics_locations",
            limit=20,
            window_seconds=60,
            key_type="user",
        )
    ],
}
```

---

## Migration Strategy

### Phase 1: Database Preparation (Week 1)
1. [ ] Run `migrations/001_add_multi_location_support.sql` on staging
2. [ ] This creates `locations` and `user_location_access` tables
3. [ ] Adds `location_id` columns (nullable) to all entity tables
4. [ ] Updates `user_role` enum with new roles (admin, manager)
5. [ ] Migrates existing data to default locations
6. [ ] Test on staging environment

### Phase 2: Constraints (Week 1-2, After Verification)
1. [ ] Run verification queries from migration file
2. [ ] Ensure all NULL counts are 0
3. [ ] Run `migrations/002_add_multi_location_constraints.sql`
4. [ ] This adds NOT NULL constraints and updates unique constraints

### Phase 3: Backend Code Updates (Week 2-3)
1. [ ] Create new location schemas (`app/schemas/location.py`)
2. [ ] Create location access utility (`app/auth/location_access.py`)
3. [ ] Create locations router (`app/routers/locations.py`)
4. [ ] Update existing routers to support `location_id` filtering
5. [ ] Update onboarding endpoint
6. [ ] Update caching
7. [ ] Update WebSocket manager
8. [ ] Update rate limiting
9. [ ] Update all schemas to include `location_id`

### Phase 4: Testing (Week 3)
1. [ ] Unit tests for location access
2. [ ] Integration tests for all endpoints
3. [ ] Test owner multi-location access
4. [ ] Test manager single-location restriction
5. [ ] Test cache invalidation
6. [ ] Test WebSocket events

### Phase 5: Frontend Updates (Week 3-4)
1. [ ] Add location selector component
2. [ ] Update all list views to support location filtering
3. [ ] Add location management UI for owners
4. [ ] Update onboarding flow
5. [ ] Add location assignment UI

### Phase 6: Finalization (Week 4)
1. [ ] Add NOT NULL constraints to `location_id` columns
2. [ ] Monitor for issues
3. [ ] Update documentation
4. [ ] Deploy to production

---

## Frontend Considerations

### Location Context

```typescript
// Store current location in context
interface LocationContext {
  locations: Location[];           // All accessible locations
  currentLocationId: string | null; // Selected location (null = all)
  setCurrentLocation: (id: string | null) => void;
  isOwner: boolean;                // Can see all locations
}

// Use in components
const { currentLocationId, locations, isOwner } = useLocationContext();

// API calls include location filter
const appointments = await api.get('/appointments', {
  params: { location_id: currentLocationId }
});
```

### Location Selector Component

```typescript
// Show for owners/admins with multiple locations
{locations.length > 1 && isOwner && (
  <LocationSelector
    locations={locations}
    value={currentLocationId}
    onChange={setCurrentLocation}
    showAllOption={true} // "All Locations" option
  />
)}
```

### Updated Create Forms

```typescript
// All create forms include location selector
<Form onSubmit={createProvider}>
  {/* Location selector (required) */}
  <LocationSelect
    locations={accessibleLocations}
    value={selectedLocationId}
    onChange={setSelectedLocationId}
    required
  />
  
  {/* Other fields */}
  <Input name="name" label="Provider Name" />
  ...
</Form>
```

---

## Testing Checklist

### Unit Tests
- [ ] Location access utility functions
- [ ] Cache key generation with location
- [ ] Permission checks with location context

### Integration Tests
- [ ] Owner can create locations
- [ ] Owner can see all locations
- [ ] Owner can view data from all locations
- [ ] Manager can only see assigned location
- [ ] Manager cannot access other locations
- [ ] Receptionist can only see assigned location(s)
- [ ] Location assignment works correctly
- [ ] Manager single-location constraint enforced
- [ ] Cache invalidation includes location context
- [ ] WebSocket events include location_id

### API Tests
- [ ] All list endpoints filter by location
- [ ] All create endpoints require location_id
- [ ] Analytics respects location access
- [ ] Onboarding creates default location
- [ ] Location CRUD operations work

### Edge Cases
- [ ] User with no location access
- [ ] Deleting a location with active data
- [ ] Changing user role with existing location assignments
- [ ] Org with single location (backward compatible)

---

## Files to Create/Modify

### New Files
- `app/schemas/location.py` - Location schemas
- `app/routers/locations.py` - Location endpoints
- `app/auth/location_access.py` - Location access utilities
- `migrations/001_add_multi_location_support.sql` - Main migration (tables, columns, data migration)
- `migrations/002_add_multi_location_constraints.sql` - NOT NULL and unique constraints (run after verification)

### Modified Files
- `app/rbac/permissions.py` - Add location permissions
- `app/rbac/roles.py` - Add manager role, update mappings
- `app/auth/deps.py` - Update UserContext with location
- `app/schemas/agent.py` - Add location_id
- `app/schemas/provider.py` - Add location_id
- `app/schemas/patient.py` - Add location_id
- `app/schemas/appointment.py` - Add location_id
- `app/schemas/phone_number.py` - Add location_id
- `app/schemas/service_type.py` - Add location_id
- `app/schemas/call.py` - Add location_id
- `app/schemas/analytics.py` - Add location analytics
- `app/routers/organization.py` - Update onboarding
- `app/routers/agents.py` - Add location filtering
- `app/routers/providers.py` - Add location filtering
- `app/routers/patients.py` - Add location filtering
- `app/routers/appointments.py` - Add location filtering
- `app/routers/phone_numbers.py` - Add location filtering
- `app/routers/service_types.py` - Add location filtering
- `app/routers/calls.py` - Add location filtering
- `app/routers/analytics.py` - Add location filtering, org-wide endpoint
- `app/routers/users.py` - Add location assignment
- `app/routers/websocket.py` - Add location filtering
- `app/utils/cache.py` - Update cache keys
- `app/utils/websocket_manager.py` - Add location connections
- `app/utils/rate_limiter.py` - Add location rate limits
- `app/main.py` - Register locations router

---

## Agent per Location (Required)

For multi-location correctness, each voice agent must be assigned to exactly one location.

**Backend requirements**
- `agents.location_id` is required and must belong to the agent’s organization.
- `GET /agents/agent/config` returns `location_id` + location details (timezone, phone_number, address).
- Agent endpoints must require `location_id` and enforce location scoping:
  - `POST /patients/agent`
  - `POST /patients/agent/lookup`
  - `GET /providers/agent`
  - `POST /providers/agent/available-slots`
  - `GET /service-types/agent`
  - `POST /appointments/agent`
  - `POST /appointments/agent/lookup`
  - `POST /appointments/agent/cancel`
  - `POST /calls/agent`
  - `POST /calls/agent/transcript/rough`
  - `POST /knowledge-base/agent/search`

**Agent runtime updates**
- Read `location_id` from `/agents/agent/config`.
- Send `location_id` on every agent API request.
- Use location timezone for date/time calculations.
- Use location phone number for call context (if needed).

---

## Next Steps

To complete the one‑agent‑per‑location rollout:

1. **Update agent runtime**  
   Use `location_id` from `/agents/agent/config` and include it in every agent request.
2. **Validate phone number → location mapping**  
   Ensure inbound `called_number` resolves to the correct location and agent.
3. **Fix remaining create forms (frontend)**  
   Update `provider-dialog` and `service-types-manager` to include `location_id` from context.
4. **Add location filtering to list pages**  
   Update hooks to accept `location_id` and pass `selectedLocationId` from context.
5. **Build location management UI in settings**  
   Create a comprehensive location management interface.
6. **Test thoroughly**  
   Ensure location switching properly filters all data, and agent calls stay within location scope.

---

## Summary

This implementation adds multi-location support while:

1. **Maintaining backward compatibility** - Existing single-location orgs work unchanged
2. **Keeping it simple** - Owners have implicit access, no complex access tables for them
3. **Enforcing security** - Managers/staff limited to assigned locations
4. **Supporting analytics** - Both per-location and org-wide views
5. **Enabling real-time updates** - WebSocket events include location context
6. **Optimizing performance** - Caching includes location context

