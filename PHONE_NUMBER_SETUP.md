# Phone Number Setup and Management Guide

Complete guide for purchasing Twilio phone numbers, configuring SIP trunks, and integrating with LiveKit for automated call handling.

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Environment Setup](#environment-setup)
4. [Complete Flow](#complete-flow)
5. [API Endpoints](#api-endpoints)
6. [Database Schema](#database-schema)
7. [Integration with LiveKit Agent](#integration-with-livekit-agent)
8. [Troubleshooting](#troubleshooting)

## Overview

This system allows dental offices to:
1. **Search** for available phone numbers in Twilio
2. **Purchase** phone numbers programmatically
3. **Configure** Twilio SIP trunks automatically
4. **Link** phone numbers to LiveKit for AI agent handling
5. **Create** dispatch rules that route calls with organization/agent metadata
6. **Manage** phone numbers (list, view details, release)

When a call comes in to a purchased number:
- Twilio receives the call
- Routes it through the SIP trunk to LiveKit
- LiveKit creates a room based on the dispatch rule
- The dispatch rule includes metadata (`organization_id`, `agent_id`, `phone_number`)
- Your LiveKit agent reads this metadata and uses the correct configuration

## Prerequisites

### 1. Install Dependencies

First, install the required Python packages:

```bash
pip install -r requirements.txt
```

This will install:
- `twilio==9.0.0` - Twilio SDK for phone number management
- `livekit-api==1.1.0` - LiveKit SDK for SIP trunk and dispatch rule management

### 2. Twilio Account Setup

1. **Create a Twilio Account**: Sign up at [Twilio](https://www.twilio.com/)
2. **Verify Your Account**: Complete email and phone verification
3. **Add Payment Method**: Required to purchase phone numbers (move from trial to full account)
4. **Get Credentials**:
   - Account SID: Found in [Twilio Console Dashboard](https://console.twilio.com/)
   - Auth Token: Found in [Twilio Console Dashboard](https://console.twilio.com/)
5. **Enable Elastic SIP Trunking**: May need to enable in your Twilio account settings

### 2. LiveKit Account Setup

1. **Create a LiveKit Account**: Sign up at [LiveKit Cloud](https://cloud.livekit.io/) or set up self-hosted
2. **Get Credentials**:
   - LiveKit URL: Your project URL (e.g., `https://your-project.livekit.cloud` or `wss://your-project.livekit.cloud`)
   - API Key: Found in [Project Settings](https://cloud.livekit.io/projects/p_/settings/project)
   - API Secret: Found in [Project Settings](https://cloud.livekit.io/projects/p_/settings/project)
3. **Get SIP Domain**: Found in [Project Settings](https://cloud.livekit.io/projects/p_/settings/project)
   - Format: `your-project.sip.livekit.cloud` (without `sip:` prefix)

### 3. Database Migration

Run the migration to create the `phone_numbers` table:

```bash
# Connect to your Supabase database and run:
psql -h your-db-host -U postgres -d postgres -f migrations/create_phone_numbers_table.sql
```

Or use the Supabase SQL editor to execute the migration file.

## Environment Setup

Add the following to your `.env` file:

```env
# Twilio Configuration
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_auth_token_here

# LiveKit Configuration
LIVEKIT_URL=https://your-project.livekit.cloud
# OR for WSS format: LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
LIVEKIT_SIP_DOMAIN=your-project.sip.livekit.cloud

# Webhook Base URL (must be publicly accessible)
WEBHOOK_BASE_URL=https://your-backend-url.com
```

## Complete Flow

### Step 1: Search for Available Phone Numbers

**Endpoint**: `GET /phone-numbers/search`

Search for available phone numbers before purchasing. This helps users find numbers that match their preferences (area code, region, capabilities, etc.).

**Features**:
- ✅ **Pagination Support**: Navigate through multiple pages of results
- ✅ **Capability Filtering**: Filter by voice and/or SMS capabilities
- ✅ **Geographic Filtering**: Search by area code, region, or pattern

**Example Request (First Page)**:
```bash
curl -X GET "http://localhost:8000/phone-numbers/search?country_code=US&area_code=254&region=TX&phone_number_type=local&voice_enabled=true&sms_enabled=true&page=1&limit=20" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

**Example Request (Second Page)**:
```bash
curl -X GET "http://localhost:8000/phone-numbers/search?country_code=US&area_code=254&region=TX&phone_number_type=local&voice_enabled=true&sms_enabled=true&page=2&limit=20" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

**Example Response with Pagination**:
```json
{
  "available_numbers": [
    {
      "phone_number": "+12543222161",
      "friendly_name": "(254) 322-2161",
      "locality": "Turnersville",
      "region": "TX",
      "postal_code": null,
      "capabilities": {
        "voice": true,
        "sms": true,
        "mms": false
      },
      "address_requirements": "none"
    },
    {
      "phone_number": "+12543222205",
      "friendly_name": "(254) 322-2205",
      "locality": "Turnersville",
      "region": "TX",
      "postal_code": null,
      "capabilities": {
        "voice": true,
        "sms": true,
        "mms": false
      },
      "address_requirements": "none"
    }
  ],
  "count": 2,
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_count": null,
    "has_next": true,
    "has_previous": false,
    "total_pages": null
  }
}
```

**Query Parameters**:
- `country_code` (required): ISO country code (e.g., "US")
- `area_code` (optional): Area code for local numbers
- `region` (optional): State/province code (e.g., "CA", "TX")
- `contains` (optional): Pattern to search (e.g., "+1415555", "222")
- `phone_number_type` (optional): "local", "toll_free", or "mobile" (default: "local")
- `voice_enabled` (optional): Filter by voice capability (default: true)
- `sms_enabled` (optional): Filter by SMS capability (default: false)
- `page` (optional): Page number (1-indexed, default: 1)
- `limit` (optional): Number of results per page (default: 20, max: 1000)

**Pagination Details**:
- **Page numbering**: Pages are 1-indexed (first page is `page=1`)
- **Limit**: Maximum 1000 results per page (Twilio API limit)
- **Has Next**: `true` if there are more results available on the next page
- **Has Previous**: `true` if there are previous pages (i.e., `page > 1`)
- **Total Count**: Not provided by Twilio API (always `null`)
- **Total Pages**: Cannot be calculated without total count (always `null`)

**Frontend Pagination Implementation**:
```javascript
// Example: Fetch first page
const response = await fetch('/phone-numbers/search?page=1&limit=20&country_code=US&voice_enabled=true&sms_enabled=true', {
  headers: { 'Authorization': `Bearer ${token}` }
});

const data = await response.json();

// Check if more pages available
if (data.pagination.has_next) {
  // Show "Next" button
  // Fetch next page with: page=${data.pagination.page + 1}
}

// Check if previous pages available
if (data.pagination.has_previous) {
  // Show "Previous" button
  // Fetch previous page with: page=${data.pagination.page - 1}
}

// Display results
data.available_numbers.forEach(number => {
  console.log(number.phone_number, number.capabilities);
});
```

### Step 2: Purchase and Configure Phone Number

**Endpoint**: `POST /phone-numbers/purchase`

This endpoint performs all the setup automatically:

1. **Purchases** the phone number from Twilio
2. **Creates/retrieves** a Twilio SIP trunk for the organization
3. **Associates** the phone number with the trunk
4. **Configures** trunk origination to route calls to LiveKit
5. **Creates** a LiveKit inbound trunk
6. **Creates** a LiveKit dispatch rule with organization/agent metadata
7. **Stores** everything in the database

**Example Request**:
```bash
curl -X POST "http://localhost:8000/phone-numbers/purchase" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "phone_number": "+14155551234",
    "agent_id": "great-dental-agent",
    "country_code": "US"
  }'
```

**Example Response**:
```json
{
  "phone_number_id": "550e8400-e29b-41d4-a716-446655440000",
  "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
  "agent_id": "great-dental-agent",
  "phone_number": "+14155551234",
  "twilio_phone_number_sid": "PNxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "twilio_trunk_sid": "TKxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "twilio_account_sid": "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "country_code": "US",
  "region": "CA",
  "locality": "San Francisco",
  "capabilities": {
    "voice": true,
    "sms": false,
    "mms": false
  },
  "livekit_inbound_trunk_id": "STxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "livekit_dispatch_rule_id": "DRxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "status": "active",
  "monthly_cost": null,
  "purchased_at": "2026-01-09T21:00:00Z",
  "created_at": "2026-01-09T21:00:00Z",
  "updated_at": "2026-01-09T21:00:00Z"
}
```

**Request Body**:
- `phone_number` (required): E.164 format phone number (e.g., "+14155551234")
- `agent_id` (optional): Agent ID to link this number to. If not provided, uses the organization's default agent.
- `country_code` (required): ISO country code (e.g., "US")

**What Happens Behind the Scenes**:

1. **Twilio Phone Number Purchase**:
   - Calls Twilio API to purchase the number
   - Returns phone number SID (`PN...`)

2. **Twilio SIP Trunk Creation**:
   - Creates or retrieves a SIP trunk for the organization
   - Trunk domain format: `org-{org_id_short}-{random}.pstn.twilio.com`
   - Returns trunk SID (`TK...`)

3. **Twilio Trunk Origination Configuration**:
   - Configures the trunk to route calls to LiveKit
   - Sets origination URL: `sip:{LIVEKIT_SIP_DOMAIN}`
   - Example: `sip:your-project.sip.livekit.cloud`

4. **Phone Number Association**:
   - Associates the purchased phone number with the SIP trunk
   - This enables routing from the phone number → trunk → LiveKit

5. **LiveKit Inbound Trunk Creation**:
   - Creates an inbound trunk in LiveKit that accepts calls for this phone number
   - Returns LiveKit trunk ID (`ST...`)

6. **LiveKit Dispatch Rule Creation**:
   - Creates a dispatch rule that routes calls to rooms
   - Room prefix format: `CALL-{org_short}-{agent_short}-{phone_last4}`
   - Example: `CALL-0d11371f-greatde-1234`
   - Sets attributes/metadata on SIP participants:
     - `organization_id`: Organization UUID
     - `agent_id`: Agent ID
     - `phone_number`: The called number
   - Returns dispatch rule ID (`DR...`)

7. **Database Storage**:
   - Stores all IDs and configuration in `phone_numbers` table
   - Links phone number to organization and agent

### Step 3: List Phone Numbers

**Endpoint**: `GET /phone-numbers`

List all phone numbers for the organization.

**Example Request**:
```bash
curl -X GET "http://localhost:8000/phone-numbers" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

**Example Response**:
```json
[
  {
    "phone_number_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "agent_id": "great-dental-agent",
    "phone_number": "+14155551234",
    "twilio_phone_number_sid": "PNxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "twilio_trunk_sid": "TKxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "country_code": "US",
    "region": "CA",
    "locality": "San Francisco",
    "capabilities": {
      "voice": true,
      "sms": false,
      "mms": false
    },
    "livekit_inbound_trunk_id": "STxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "livekit_dispatch_rule_id": "DRxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    "status": "active",
    "monthly_cost": null,
    "purchased_at": "2026-01-09T21:00:00Z",
    "created_at": "2026-01-09T21:00:00Z",
    "updated_at": "2026-01-09T21:00:00Z"
  }
]
```

### Step 4: Get Phone Number Details

**Endpoint**: `GET /phone-numbers/{phone_number_id}`

Get detailed information about a specific phone number.

**Example Request**:
```bash
curl -X GET "http://localhost:8000/phone-numbers/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

### Step 5: Release Phone Number (Optional)

**Endpoint**: `DELETE /phone-numbers/{phone_number_id}`

Release a phone number. This will:
- Delete the LiveKit dispatch rule
- Delete the LiveKit inbound trunk
- Release the phone number from Twilio
- Delete the record from the database

**WARNING**: This action cannot be undone!

**Example Request**:
```bash
curl -X DELETE "http://localhost:8000/phone-numbers/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

## API Endpoints

### Summary Table

| Method | Endpoint | Description | Permission Required |
|--------|----------|-------------|---------------------|
| GET | `/phone-numbers/search` | Search for available phone numbers (with pagination) | `phone_number:read` |
| POST | `/phone-numbers/purchase` | Purchase and configure a phone number | `phone_number:write` |
| GET | `/phone-numbers` | List all phone numbers for organization | `phone_number:read` |
| GET | `/phone-numbers/{id}` | Get phone number details | `phone_number:read` |
| DELETE | `/phone-numbers/{id}` | Release a phone number | `phone_number:write` |

**Note**: The `/phone-numbers/search` endpoint supports pagination with `page` and `limit` query parameters. See the [Search Endpoint](#step-1-search-for-available-phone-numbers) section for details.

## Database Schema

### `phone_numbers` Table

```sql
CREATE TABLE phone_numbers (
    phone_number_id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(organization_id),
    agent_id TEXT REFERENCES agents(agent_id),
    phone_number TEXT NOT NULL UNIQUE,
    twilio_phone_number_sid TEXT NOT NULL UNIQUE,
    twilio_trunk_sid TEXT,
    twilio_account_sid TEXT NOT NULL,
    country_code TEXT NOT NULL,
    region TEXT,
    locality TEXT,
    capabilities JSONB,
    livekit_inbound_trunk_id TEXT,
    livekit_dispatch_rule_id TEXT,
    status TEXT DEFAULT 'active',
    monthly_cost DECIMAL(10, 2),
    purchased_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
```

**Key Fields**:
- `phone_number`: E.164 format (e.g., "+14155551234")
- `twilio_phone_number_sid`: Twilio's unique identifier for the number
- `twilio_trunk_sid`: Twilio SIP trunk SID
- `livekit_inbound_trunk_id`: LiveKit inbound trunk ID
- `livekit_dispatch_rule_id`: LiveKit dispatch rule ID
- `agent_id`: Links to the agent that handles calls to this number
- `organization_id`: Multi-tenant isolation

**RLS Policies**: All queries are automatically scoped to the user's organization.

## Integration with LiveKit Agent

When a call comes in to a purchased number, the following happens:

### 1. Call Flow

```
Caller → Twilio → SIP Trunk → LiveKit → Room Created → Agent Joins
```

1. **Caller dials** the purchased phone number
2. **Twilio receives** the call and routes it through the SIP trunk
3. **SIP trunk forwards** the call to LiveKit using the configured origination URL
4. **LiveKit receives** the SIP INVITE and authenticates the inbound trunk
5. **Dispatch rule matches** and creates a new room
6. **Room metadata** includes:
   - `organization_id`: Which organization owns this number
   - `agent_id`: Which agent configuration to use
   - `phone_number`: The number that was called
7. **SIP participant** (caller) joins the room
8. **LiveKit agent** reads room metadata and:
   - Identifies the organization
   - Loads the correct agent configuration
   - Joins the room and handles the call

### 2. Agent Implementation

Your LiveKit agent should read the room metadata to identify the organization and agent:

```python
from livekit.agents import AgentSession

async def on_enter(self, ctx: AgentSession):
    # Read room metadata
    room_metadata = ctx.room.metadata
    
    # Extract organization and agent info
    organization_id = room_metadata.get("organization_id")
    agent_id = room_metadata.get("agent_id")
    phone_number = room_metadata.get("phone_number")
    
    # Use this to load the correct configuration
    config = await load_agent_config(organization_id, agent_id)
    
    # Or read from participant attributes (also set by dispatch rule)
    sip_participant = ctx.room.remote_participants.values()[0]  # First participant is usually the caller
    if sip_participant:
        organization_id = sip_participant.attributes.get("organization_id")
        agent_id = sip_participant.attributes.get("agent_id")
```

**Room Name Pattern**:
The dispatch rule creates rooms with names like:
- `CALL-0d11371f-greatde-1234-{random}`

This makes it easy to identify which organization and agent a room belongs to just from the room name.

**Room Metadata vs Participant Attributes**:
- **Room Metadata**: Set via dispatch rule `metadata` field (JSON string)
- **Participant Attributes**: Set via dispatch rule `attributes` field (key-value pairs)

Both are available, but participant attributes are easier to access in some SDKs.

## Troubleshooting

### Common Issues

#### 1. "Twilio is not configured" Error

**Solution**: Ensure `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` are set in `.env`.

#### 2. "LiveKit is not configured" Error

**Solution**: Ensure `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and `LIVEKIT_SIP_DOMAIN` are set in `.env`.

#### 3. "Phone number already associated with another trunk" Error

**Solution**: The phone number is already associated with a different trunk. You may need to:
- Release the number first
- Or use a different phone number

#### 4. "Agent not found" Error

**Solution**: 
- Ensure the agent exists in your organization
- Or don't provide `agent_id` to use the default agent
- Create an agent first if none exists

#### 5. Calls Not Reaching LiveKit

**Checklist**:
- ✅ Twilio trunk origination URL is set correctly (`sip:{LIVEKIT_SIP_DOMAIN}`)
- ✅ Phone number is associated with the trunk
- ✅ LiveKit inbound trunk exists for the phone number
- ✅ Dispatch rule exists and matches the trunk
- ✅ `LIVEKIT_SIP_DOMAIN` is correct (without `sip:` prefix)

#### 6. Agent Not Joining Rooms

**Checklist**:
- ✅ Room metadata includes `organization_id` and `agent_id`
- ✅ Agent is configured to read room metadata
- ✅ Agent has access to the organization's data
- ✅ Agent service is running and connected to LiveKit

### Debugging Steps

1. **Check Twilio Console**:
   - Verify phone number is purchased
   - Verify trunk exists and has origination URL set
   - Verify phone number is associated with trunk
   - Check call logs for routing information

2. **Check LiveKit Dashboard**:
   - Verify inbound trunk exists
   - Verify dispatch rule exists
   - Check room creation in real-time
   - Verify room metadata/attributes

3. **Check Database**:
   ```sql
   SELECT * FROM phone_numbers 
   WHERE organization_id = 'your-org-id';
   ```
   
   Verify all IDs are populated correctly.

4. **Check Logs**:
   - Backend logs show each step of the purchase process
   - LiveKit agent logs show room joining and metadata reading
   - Twilio webhooks (if configured) show call events

### Error Recovery

If purchase fails partway through, the system attempts automatic cleanup:
- ✅ Releases Twilio phone number
- ✅ Deletes LiveKit inbound trunk
- ✅ Deletes LiveKit dispatch rule

However, manual cleanup may be needed:
1. Check Twilio Console for orphaned numbers/trunks
2. Check LiveKit Dashboard for orphaned trunks/rules
3. Clean up database records manually if needed

## Security Considerations

1. **Authentication**: All endpoints require valid JWT token
2. **Authorization**: RBAC permissions enforced (`phone_number:read`, `phone_number:write`)
3. **Multi-tenancy**: RLS policies ensure organization isolation
4. **Credentials**: Never expose Twilio or LiveKit credentials in frontend
5. **API Keys**: Store securely in environment variables, never commit to git

## Costs

- **Twilio Phone Numbers**: ~$1-2/month per number (varies by country/type)
- **Twilio SIP Trunking**: ~$0.004/minute for calls
- **LiveKit**: Check [LiveKit pricing](https://livekit.io/pricing) for your usage

## Next Steps

1. **Purchase your first phone number** using the API
2. **Test incoming calls** by dialing the purchased number
3. **Monitor call logs** in Twilio and LiveKit dashboards
4. **Update agent configuration** as needed
5. **Purchase additional numbers** for different agents/locations

## Support

For issues with:
- **Twilio**: See [Twilio Support](https://support.twilio.com/)
- **LiveKit**: See [LiveKit Documentation](https://docs.livekit.io/)
- **This Implementation**: Check logs and troubleshooting section above

