# Agent Available Slots API

This document describes how to use the `/providers/agent/available-slots` endpoint from a LiveKit agent to find available appointment slots.

## Endpoint Overview

```
POST /providers/agent/available-slots
```

**Authentication**: `X-API-Key` header with your `AGENT_API_KEY`

## Request Schema

```python
{
    "organization_id": "uuid",          # REQUIRED - The organization to query
    "provider_id": "uuid",              # Optional - Filter to specific provider
    "service_type": "string",           # Optional - Filter by service (e.g., "cleaning")
    "specific_date": "YYYY-MM-DD",      # Optional - Specific date to check
    "start_date": "YYYY-MM-DD",         # Optional - Start of date range (default: today)
    "end_date": "YYYY-MM-DD",           # Optional - End of date range (default: +14 days)
    "time_of_day": "morning|afternoon|evening|any",  # Optional
    "min_time": "HH:MM",                # Optional - Earliest time (e.g., "09:00")
    "max_time": "HH:MM",                # Optional - Latest time (e.g., "17:00")
    "limit": 10                         # Optional - Max results (1-50, default: 10)
}
```

## Response Schema

```python
{
    "slots": [
        {
            "provider_id": "uuid",
            "provider_name": "Dr. Smith",
            "service_types": ["cleaning", "checkup"],
            "slot_date": "2026-01-15",
            "slot_time": "09:00",
            "datetime_iso": "2026-01-15T09:00:00"
        }
    ],
    "total_found": 47,
    "filters_applied": {"time_of_day": "morning"},
    "message": "Found 47 available slots. Earliest: Wednesday, January 15 at 09:00 with Dr. Smith."
}
```

## Time of Day Presets

| Value | Time Range |
|-------|------------|
| `morning` | 06:00 - 12:00 |
| `afternoon` | 12:00 - 17:00 |
| `evening` | 17:00 - 21:00 |
| `any` | 06:00 - 21:00 (default) |

---

## Python Agent Integration

### Basic Setup

```python
import httpx
from typing import Optional
from datetime import date

BACKEND_URL = "http://localhost:8000"  # or your production URL
AGENT_API_KEY = "your-agent-api-key"


class AppointmentSlotFinder:
    """Helper class for finding available appointment slots."""
    
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.headers = {
            "X-API-Key": AGENT_API_KEY,
            "Content-Type": "application/json",
        }
    
    async def find_slots(
        self,
        provider_id: Optional[str] = None,
        service_type: Optional[str] = None,
        specific_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        time_of_day: Optional[str] = None,
        min_time: Optional[str] = None,
        max_time: Optional[str] = None,
        limit: int = 10,
    ) -> dict:
        """
        Find available appointment slots.
        
        Args:
            provider_id: Filter to specific provider UUID
            service_type: Filter by service (e.g., "cleaning", "checkup")
            specific_date: Specific date in YYYY-MM-DD format
            start_date: Start of date range (YYYY-MM-DD)
            end_date: End of date range (YYYY-MM-DD)
            time_of_day: "morning", "afternoon", "evening", or "any"
            min_time: Earliest time in HH:MM format (e.g., "09:00")
            max_time: Latest time in HH:MM format (e.g., "17:00")
            limit: Maximum number of slots to return (1-50)
        
        Returns:
            Response dict with slots, total_found, and message
        """
        payload = {
            "organization_id": self.organization_id,
            "limit": limit,
        }
        
        # Add optional filters (only if provided)
        if provider_id:
            payload["provider_id"] = provider_id
        if service_type:
            payload["service_type"] = service_type
        if specific_date:
            payload["specific_date"] = specific_date
        if start_date:
            payload["start_date"] = start_date
        if end_date:
            payload["end_date"] = end_date
        if time_of_day:
            payload["time_of_day"] = time_of_day
        if min_time:
            payload["min_time"] = min_time
        if max_time:
            payload["max_time"] = max_time
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BACKEND_URL}/providers/agent/available-slots",
                headers=self.headers,
                json=payload,
                timeout=30.0,
            )
            response.raise_for_status()
            return response.json()
```

### Usage Examples

```python
# Initialize finder
finder = AppointmentSlotFinder(organization_id="your-org-uuid")


# Example 1: Get earliest available appointment
async def get_earliest_slot():
    result = await finder.find_slots(limit=1)
    if result["slots"]:
        slot = result["slots"][0]
        return f"Earliest slot: {slot['slot_date']} at {slot['slot_time']} with {slot['provider_name']}"
    return "No available slots found."


# Example 2: Find morning appointments for next week
async def get_morning_slots_next_week():
    from datetime import date, timedelta
    
    today = date.today()
    result = await finder.find_slots(
        start_date=today.isoformat(),
        end_date=(today + timedelta(days=7)).isoformat(),
        time_of_day="morning",
        limit=5,
    )
    return result


# Example 3: Find cleaning appointments with specific provider
async def get_cleaning_with_provider(provider_id: str):
    result = await finder.find_slots(
        provider_id=provider_id,
        service_type="cleaning",
        limit=3,
    )
    return result


# Example 4: Find appointment on specific date, afternoon only
async def get_slots_for_date(target_date: str):
    result = await finder.find_slots(
        specific_date=target_date,  # "2026-01-20"
        time_of_day="afternoon",
    )
    return result


# Example 5: Find slots after 2pm
async def get_after_2pm():
    result = await finder.find_slots(
        min_time="14:00",
        limit=10,
    )
    return result
```

### Tool Definition for LiveKit Agent

```python
from livekit.agents import llm

# Define the tool for the agent
available_slots_tool = llm.FunctionTool(
    name="find_available_appointments",
    description="""Find available appointment slots. Use this when the user asks about:
    - Available appointments
    - Scheduling an appointment
    - When they can come in
    - Earliest/soonest availability
    - Appointments on a specific date or time
    
    Returns a list of available time slots sorted by earliest first.""",
    parameters={
        "type": "object",
        "properties": {
            "service_type": {
                "type": "string",
                "description": "Type of service (e.g., 'cleaning', 'checkup', 'filling', 'extraction'). Optional.",
            },
            "specific_date": {
                "type": "string",
                "description": "Specific date in YYYY-MM-DD format. Use for 'tomorrow', 'next Monday', etc.",
            },
            "time_of_day": {
                "type": "string",
                "enum": ["morning", "afternoon", "evening", "any"],
                "description": "Time preference. morning=6am-12pm, afternoon=12pm-5pm, evening=5pm-9pm",
            },
            "min_time": {
                "type": "string",
                "description": "Earliest acceptable time in HH:MM format (e.g., '14:00' for 2pm)",
            },
            "provider_name": {
                "type": "string", 
                "description": "Name of specific provider/doctor if requested",
            },
        },
        "required": [],
    },
)


async def handle_find_appointments(params: dict, ctx) -> str:
    """Handle the find_available_appointments tool call."""
    finder = AppointmentSlotFinder(organization_id=ctx.organization_id)
    
    try:
        result = await finder.find_slots(
            service_type=params.get("service_type"),
            specific_date=params.get("specific_date"),
            time_of_day=params.get("time_of_day"),
            min_time=params.get("min_time"),
            # Note: provider_name would need to be resolved to provider_id first
            limit=5,
        )
        
        # Return the message for natural language response
        return result["message"]
        
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 422:
            return "I couldn't process that request. Please try being more specific."
        return "I'm having trouble checking availability right now. Please try again."
    except Exception as e:
        return f"Sorry, I couldn't check availability: {str(e)}"
```

---

## Common Errors & Troubleshooting

### 1. **422 Unprocessable Entity**

**Cause**: Invalid request data

**Common Issues**:
- `organization_id` is missing or not a valid UUID
- `specific_date` format is wrong (use `YYYY-MM-DD`)
- `time_of_day` is not one of: `morning`, `afternoon`, `evening`, `any`
- `min_time`/`max_time` format is wrong (use `HH:MM`)
- `limit` is out of range (must be 1-50)

**Fix**: Validate inputs before sending:
```python
from datetime import datetime

def validate_date(date_str: str) -> bool:
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False

def validate_time(time_str: str) -> bool:
    try:
        datetime.strptime(time_str, "%H:%M")
        return True
    except ValueError:
        return False
```

### 2. **401 Unauthorized**

**Cause**: Missing or invalid API key

**Fix**: Ensure `X-API-Key` header is set:
```python
headers = {"X-API-Key": AGENT_API_KEY}
```

### 3. **Empty Results**

**Causes**:
- No providers work on the requested day
- All slots are booked
- Date is in the past
- Filters are too restrictive

**Debugging**:
```python
# Start with no filters to see all slots
result = await finder.find_slots()
print(f"Total without filters: {result['total_found']}")

# Then add filters one by one
result = await finder.find_slots(time_of_day="morning")
print(f"Morning only: {result['total_found']}")
```

### 4. **Conflicting Parameters**

**Avoid these combinations**:

| Combination | Issue | Solution |
|-------------|-------|----------|
| `specific_date` + `start_date`/`end_date` | `specific_date` overrides range | Use one or the other |
| `time_of_day` + `min_time`/`max_time` | May conflict | `min_time`/`max_time` override `time_of_day` preset |
| `min_time` > `max_time` | Invalid range | Returns empty results |
| Past `specific_date` | Can't book past | Returns empty results |

### 5. **Date Range Limits**

- Maximum date range: **60 days**
- Default range: **14 days from start_date**
- Past dates are automatically adjusted to today

---

## Best Practices

### 1. **Start Broad, Then Narrow**

```python
# First, check if ANY slots exist
result = await finder.find_slots(limit=1)
if not result["slots"]:
    return "Unfortunately, we're fully booked for the next 2 weeks."

# Then apply user's preferences
result = await finder.find_slots(
    time_of_day=user_preference,
    limit=3,
)
```

### 2. **Use the Message Field**

The `message` field provides a natural language summary:
```python
result = await finder.find_slots(...)
# Use this directly in your response
agent_response = result["message"]
# "Found 5 available slots. Earliest: Monday, January 13 at 09:00 with Dr. Smith."
```

### 3. **Handle Provider Names**

If user asks for a specific provider by name, you need to resolve it first:
```python
async def find_provider_by_name(name: str) -> Optional[str]:
    # Query your providers endpoint
    # Return provider_id if found, None otherwise
    pass

provider_id = await find_provider_by_name("Dr. Smith")
if provider_id:
    result = await finder.find_slots(provider_id=provider_id)
else:
    return "I couldn't find a provider with that name."
```

### 4. **Parse User Intent**

```python
# User: "Can I come in tomorrow morning?"
result = await finder.find_slots(
    specific_date=(date.today() + timedelta(days=1)).isoformat(),
    time_of_day="morning",
)

# User: "What's your earliest opening?"
result = await finder.find_slots(limit=1)

# User: "I need a cleaning appointment sometime next week"
result = await finder.find_slots(
    service_type="cleaning",
    start_date=date.today().isoformat(),
    end_date=(date.today() + timedelta(days=7)).isoformat(),
)
```

---

## Rate Limits

- No specific rate limit on this endpoint
- Recommended: Add 100-200ms delay between rapid successive calls
- Cache results if making multiple queries for the same parameters

---

## Changelog

- **2026-01-12**: Initial release with date/time/provider/service filtering

