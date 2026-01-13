# Call Creation Migration Guide

## Overview

This migration changes how call records are created. Previously, call records were created from webhook events, but due to timing issues (metadata not available in webhooks), calls are now created directly by the LiveKit agent when it updates room metadata.

## Changes Made

### 1. Database Migration (SQL Enum)

**File:** `migrations/add_call_status_enum.sql`

Added a `call_status` enum type for type safety:
- `in_progress` (default)
- `completed`
- `failed`
- `cancelled`

**Action Required:** Run the SQL migration in your Supabase SQL editor:
```sql
-- See migrations/add_call_status_enum.sql for the full migration
```

### 2. New Endpoint: `/calls/create-from-agent`

**File:** `app/routers/calls.py`

New endpoint that the LiveKit agent calls to create call records:
- **Endpoint:** `POST /calls/create-from-agent`
- **Authentication:** None (called by trusted agent service - consider adding API key auth for production)
- **Request Body:**
  ```json
  {
    "agent_id": "great-dental-agent",
    "organization_id": "uuid",
    "call_started_at": "2026-01-02T20:42:33.466068",
    "room_name": "CALL_+12544474042_rzoL3FaXMdUw",
    "to_phone": "optional",
    "sip_call_id": "optional"
  }
  ```
- **Features:**
  - Extracts `from_phone` from room name pattern: `CALL_<phone>_<random>`
  - Validates agent exists and belongs to organization
  - Idempotent (returns existing call if room_name already exists)
  - Creates call event for audit trail

### 3. Updated Webhook Handlers

**File:** `app/routers/webhooks.py`

**`handle_room_started`:**
- **Changed:** No longer creates call records
- **New behavior:** Only logs the event and checks if call exists
- **Reason:** Calls are now created by the agent endpoint

**`handle_room_finished`:**
- **Status:** Uses enum value `"completed"` (already correct)
- **No changes needed** - already updates existing calls

**Other handlers:**
- All handlers continue to work with existing calls
- They only UPDATE calls, never create them

### 4. New Schema

**File:** `app/schemas/call.py`

Added `CallCreateFromAgentRequest` schema for the new endpoint.

## Integration Steps

### 1. Run Database Migration

Execute the SQL in `migrations/add_call_status_enum.sql` in your Supabase SQL editor.

### 2. Configure API Key Authentication

**Generate a secure API key:**
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
# or
openssl rand -hex 32
```

**Add to backend `.env` file:**
```bash
AGENT_API_KEY=your-generated-secure-key-here
```

**Add to agent `.env.local` file:**
```bash
AGENT_API_KEY=your-generated-secure-key-here
BACKEND_URL=http://localhost:8000  # or your production URL
```

**Security Notes:**
- Use the same key in both backend and agent
- Generate a strong random key (32+ characters)
- Never commit keys to git
- Use environment variables or secret management in production
- Rotate keys periodically

### 3. Update LiveKit Agent Code

In your LiveKit agent Python code, after updating room metadata, add:

```python
import httpx
import os
from datetime import datetime

# After updating room metadata in your agent code
backend_url = os.getenv("BACKEND_URL", "http://localhost:8000")
api_key = os.getenv("AGENT_API_KEY")

if not api_key:
    logger.warning("AGENT_API_KEY not set - call creation may fail")

try:
    async with httpx.AsyncClient() as client:
        headers = {
            "Content-Type": "application/json",
        }
        if api_key:
            headers["X-API-Key"] = api_key
        
        response = await client.post(
            f"{backend_url}/calls/create-from-agent",
            json={
                "agent_id": agent_id,
                "organization_id": db.organization_id,
                "call_started_at": datetime.now().isoformat(),
                "room_name": ctx.room.name,
                # Optional:
                # "to_phone": "your-main-phone-number",
                # "sip_call_id": sip_call_id,
            },
            headers=headers,
            timeout=5.0,
        )
        if response.status_code == 201:
            result = response.json()
            logger.info(f"Call record created: {result.get('call_id')}")
        elif response.status_code == 200:
            # Call already exists (idempotent)
            result = response.json()
            logger.info(f"Call record already exists: {result.get('call_id')}")
        elif response.status_code == 401:
            logger.error(f"Authentication failed - check AGENT_API_KEY")
        else:
            logger.warning(f"Failed to create call record: {response.status_code} - {response.text}")
except Exception as e:
    logger.error(f"Error creating call record: {e}")
    # Don't fail the call if this fails - it's not critical
```

### 4. Configure Backend URL

Make sure your agent can reach your FastAPI backend:
- Use environment variable for the backend URL (see example above)
- Use HTTPS in production
- Handle network errors gracefully

### 5. Test the Flow

1. Make a test call
2. Verify the agent calls `/calls/create-from-agent`
3. Check that call record is created in database
4. Verify webhook events update the call (not create new ones)

## Benefits

1. **Timing:** Agent has all information when creating the call record
2. **Reliability:** Direct API call is more predictable than webhook timing
3. **Data Integrity:** Status enum prevents invalid status values
4. **Simplicity:** Webhooks only update, not create

## Backward Compatibility

- Existing `/calls` POST endpoint still works for manual call creation
- Webhook handlers still work - they just update existing calls
- No breaking changes to existing API contracts

## API Key Authentication

The `/calls/create-from-agent` endpoint is protected with API key authentication:
- **Header:** `X-API-Key`
- **Config:** Set `AGENT_API_KEY` in environment variables
- **Development:** If `AGENT_API_KEY` is not set, authentication is disabled (with a warning)

**Security Features:**
- Constant-time comparison (prevents timing attacks)
- Strong key validation
- Clear error messages

## Future Enhancements

1. ~~**API Key Authentication:**~~ ✅ Implemented
2. **Error Handling:** Add retry logic in agent code
3. **Monitoring:** Add metrics/alerts for failed call creation
4. **To Phone Number:** Pass `to_phone` from agent or extract from SIP config
5. **Rate Limiting:** Add rate limiting to prevent abuse

