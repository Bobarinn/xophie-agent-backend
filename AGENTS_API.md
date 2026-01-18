# Agents API Endpoints

Complete API documentation for agent management endpoints.

**Base URL:** `/agents`

---

## 1. GET /agents/agent/config

Get agent configuration and organization details at call start.

**Authentication:** Requires `X-API-Key` header with valid agent API key.

**Query Parameters:**
- `agent_id` (required): Agent ID

**Use Case:** Called at the start of each call to get agent's system prompt, first message, voice ID, and organization/location details.

### Sample cURL

```bash
curl -X GET "https://api.example.com/agents/agent/config?agent_id=my-org-agent-123" \
  -H "X-API-Key: your-agent-api-key"
```

### Sample Response

```json
{
  "agent_id": "my-org-agent-123",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "system_prompt": "You are a helpful dental office assistant. Be friendly and professional.",
  "first_message": "Hello! Thank you for calling. How can I help you today?",
  "voice_id": "alloy",
  "agent_name": "Dental Assistant",
  "office_name": "Smile Dental",
  "organization": {
    "name": "Smile Dental Group",
    "timezone": "America/Los_Angeles",
    "transfer_number": "+1234567890",
    "phone": "+1234567890",
    "address": "123 Main St, Los Angeles, CA 90001",
    "email": "info@smiledental.com"
  },
  "location": {
    "name": "Downtown Location",
    "timezone": "America/Los_Angeles",
    "phone_number": "+1234567891",
    "address": "123 Main St, Los Angeles, CA 90001",
    "email": "downtown@smiledental.com"
  }
}
```

---

## 2. GET /agents

List agents for the current organization.

**Authentication:** Requires user authentication token (Bearer token).

**Permissions:** `agent:read`

**Query Parameters:**
- `location_id` (optional): Filter agents by specific location ID
  - If not provided:
    - Owners/Admins: See agents from all locations
    - Others: See agents from their assigned locations only

**Caching:** Results are cached for 5 minutes. Cache is invalidated when agents are created, updated, or deleted.

### Sample cURL

```bash
# List all agents (for owners/admins)
curl -X GET "https://api.example.com/agents" \
  -H "Authorization: Bearer your-access-token"

# List agents for a specific location
curl -X GET "https://api.example.com/agents?location_id=660e8400-e29b-41d4-a716-446655440001" \
  -H "Authorization: Bearer your-access-token"
```

### Sample Response

```json
[
  {
    "agent_id": "my-org-agent-123",
    "organization_id": "550e8400-e29b-41d4-a716-446655440000",
    "agent_name": "Dental Assistant",
    "office_name": "Smile Dental",
    "system_prompt": "You are a helpful dental office assistant. Be friendly and professional.",
    "first_message": "Hello! Thank you for calling. How can I help you today?",
    "voice_id": "alloy",
    "location_id": "660e8400-e29b-41d4-a716-446655440001",
    "created_at": "2024-01-15T10:30:00Z"
  },
  {
    "agent_id": "my-org-agent-456",
    "organization_id": "550e8400-e29b-41d4-a716-446655440000",
    "agent_name": "Receptionist Bot",
    "office_name": "Smile Dental",
    "system_prompt": "You are a professional receptionist assistant.",
    "first_message": "Good morning! How may I assist you?",
    "voice_id": "echo",
    "location_id": "660e8400-e29b-41d4-a716-446655440002",
    "created_at": "2024-01-16T14:20:00Z"
  }
]
```

---

## 3. GET /agents/by-location/{location_id}

Get the agent for a specific location.

**Authentication:** Requires user authentication token (Bearer token).

**Permissions:** `agent:read`

**Path Parameters:**
- `location_id` (required): Location UUID

**Use Case:** Frontend can call this when switching locations to get the agent configuration for that location.

**Response:**
- Returns the agent if one exists for the location
- Returns `null` if no agent exists for the location

### Sample cURL

```bash
curl -X GET "https://api.example.com/agents/by-location/660e8400-e29b-41d4-a716-446655440001" \
  -H "Authorization: Bearer your-access-token"
```

### Sample Response (Agent Found)

```json
{
  "agent_id": "my-org-agent-123",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "agent_name": "Dental Assistant",
  "office_name": "Smile Dental",
  "system_prompt": "You are a helpful dental office assistant. Be friendly and professional.",
  "first_message": "Hello! Thank you for calling. How can I help you today?",
  "voice_id": "alloy",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "created_at": "2024-01-15T10:30:00Z"
}
```

### Sample Response (No Agent Found)

```json
null
```

---

## 4. GET /agents/{agent_id}

Get a specific agent by ID.

**Authentication:** Requires user authentication token (Bearer token).

**Permissions:** `agent:read`

**Path Parameters:**
- `agent_id` (required): Agent ID

**Caching:** Response is cached. Cache is invalidated when the agent is updated or deleted.

### Sample cURL

```bash
curl -X GET "https://api.example.com/agents/my-org-agent-123" \
  -H "Authorization: Bearer your-access-token"
```

### Sample Response

```json
{
  "agent_id": "my-org-agent-123",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "agent_name": "Dental Assistant",
  "office_name": "Smile Dental",
  "system_prompt": "You are a helpful dental office assistant. Be friendly and professional.",
  "first_message": "Hello! Thank you for calling. How can I help you today?",
  "voice_id": "alloy",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "created_at": "2024-01-15T10:30:00Z"
}
```

---

## 5. POST /agents

Create a new agent.

**Authentication:** Requires user authentication token (Bearer token).

**Permissions:** `agent:write`

**Request Body:**
- `agent_name` (required): Display name for the agent (1-100 characters)
- `office_name` (required): Name of the dental office (1-100 characters)
- `system_prompt` (required): Agent behavior instructions (10-500 characters)
- `first_message` (required): Initial greeting message (5-200 characters)
- `voice_id` (optional): Voice ID for text-to-speech (max 100 characters)
- `location_id` (required): Location UUID for this agent

**Note:** The `agent_id` is automatically generated in the format: `{organization_id}-{random-hex}`

### Sample cURL

```bash
curl -X POST "https://api.example.com/agents" \
  -H "Authorization: Bearer your-access-token" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_name": "Dental Assistant",
    "office_name": "Smile Dental",
    "system_prompt": "You are a helpful dental office assistant. Be friendly and professional. Help patients schedule appointments and answer questions about services.",
    "first_message": "Hello! Thank you for calling Smile Dental. How can I help you today?",
    "voice_id": "alloy",
    "location_id": "660e8400-e29b-41d4-a716-446655440001"
  }'
```

### Sample Response

```json
{
  "agent_id": "550e8400-e29b-41d4-a716-446655440000-a1b2c3d4",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "agent_name": "Dental Assistant",
  "office_name": "Smile Dental",
  "system_prompt": "You are a helpful dental office assistant. Be friendly and professional. Help patients schedule appointments and answer questions about services.",
  "first_message": "Hello! Thank you for calling Smile Dental. How can I help you today?",
  "voice_id": "alloy",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "created_at": "2024-01-20T15:45:00Z"
}
```

**Status Code:** `201 Created`

---

## 6. PATCH /agents/{agent_id}

Update an agent.

**Authentication:** Requires user authentication token (Bearer token).

**Permissions:** `agent:write`

**Path Parameters:**
- `agent_id` (required): Agent ID

**Request Body:** All fields are optional. Only include fields you want to update.
- `agent_name` (optional): Display name for the agent (1-100 characters)
- `office_name` (optional): Name of the dental office (1-100 characters)
- `system_prompt` (optional): Agent behavior instructions (10-500 characters)
- `first_message` (optional): Initial greeting message (5-200 characters)
- `voice_id` (optional): Voice ID for text-to-speech (max 100 characters)
- `location_id` (optional): Location UUID for this agent

### Sample cURL

```bash
curl -X PATCH "https://api.example.com/agents/my-org-agent-123" \
  -H "Authorization: Bearer your-access-token" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_name": "Updated Assistant Name",
    "voice_id": "echo"
  }'
```

### Sample Response

```json
{
  "agent_id": "my-org-agent-123",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "agent_name": "Updated Assistant Name",
  "office_name": "Smile Dental",
  "system_prompt": "You are a helpful dental office assistant. Be friendly and professional.",
  "first_message": "Hello! Thank you for calling. How can I help you today?",
  "voice_id": "echo",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "created_at": "2024-01-15T10:30:00Z"
}
```

**Status Code:** `200 OK`

---

## Error Responses

### 400 Bad Request

```json
{
  "detail": "Agent is missing location_id. Each agent must be assigned to a single location."
}
```

### 401 Unauthorized

```json
{
  "detail": "Not authenticated"
}
```

### 403 Forbidden

```json
{
  "detail": "Not enough permissions"
}
```

### 404 Not Found

```json
{
  "detail": "Agent not found"
}
```

or

```json
{
  "detail": "User does not belong to an organization"
}
```

### 500 Internal Server Error

```json
{
  "detail": "Failed to create agent"
}
```

---

## Field Validation Rules

### agent_name
- **Required:** Yes (for create)
- **Length:** 1-100 characters
- **Validation:** Sanitized, no HTML allowed

### office_name
- **Required:** Yes (for create)
- **Length:** 1-100 characters
- **Validation:** Sanitized, no HTML allowed

### system_prompt
- **Required:** Yes (for create)
- **Length:** 10-500 characters
- **Validation:** Sanitized, no HTML allowed
- **Note:** Keep concise (~2 paragraphs max) to control token usage

### first_message
- **Required:** Yes (for create)
- **Length:** 5-200 characters
- **Validation:** Sanitized

### voice_id
- **Required:** No
- **Length:** Max 100 characters
- **Examples:** "alloy", "echo", "onyx"

### location_id
- **Required:** Yes (for create)
- **Type:** UUID
- **Note:** Must be a valid location that the user has access to

---

## WebSocket Events

When agents are created or updated, WebSocket events are broadcast:

### agent_created

```json
{
  "event_type": "agent_created",
  "data": {
    "agent_id": "my-org-agent-123",
    "agent_name": "Dental Assistant",
    "office_name": "Smile Dental",
    "system_prompt": "...",
    "first_message": "...",
    "voice_id": "alloy",
    "location_id": "660e8400-e29b-41d4-a716-446655440001"
  },
  "entity_type": "agent",
  "entity_id": "my-org-agent-123",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "broadcast_scope": "location"
}
```

### agent_updated

```json
{
  "event_type": "agent_updated",
  "data": {
    "agent_id": "my-org-agent-123",
    "agent_name": "Updated Assistant Name",
    "office_name": "Smile Dental",
    "system_prompt": "...",
    "first_message": "...",
    "voice_id": "echo",
    "changes": ["agent_name", "voice_id"],
    "location_id": "660e8400-e29b-41d4-a716-446655440001"
  },
  "entity_type": "agent",
  "entity_id": "my-org-agent-123",
  "location_id": "660e8400-e29b-41d4-a716-446655440001",
  "broadcast_scope": "location"
}
```

---

## Notes

1. **Location Filtering:** All endpoints respect location-based access control. Users can only see/modify agents for locations they have access to.

2. **Caching:** List and get endpoints are cached for 5 minutes. Cache is automatically invalidated on create/update operations.

3. **Agent ID Format:** Automatically generated as `{organization_id}-{8-char-hex}`

4. **One Agent Per Location:** Each agent must be assigned to exactly one location. The `/agents/by-location/{location_id}` endpoint is useful for frontend to get the agent for the current location.

5. **Real-time Updates:** WebSocket events are broadcast when agents are created or updated, scoped to the location.
