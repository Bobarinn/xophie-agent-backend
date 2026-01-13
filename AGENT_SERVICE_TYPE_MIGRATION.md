# Agent Code Migration: Service Type Updates

This document outlines all the changes needed in the LiveKit agent code (`main.py`) to accommodate the migration from text-based `service_type` to UUID-based `service_type_id` referencing the `service_types` table.

---

## Summary of Breaking Changes

| Component | Old Behavior | New Behavior |
|-----------|--------------|--------------|
| `providers.service_types` | `TEXT[]` array of strings | `service_type_ids UUID[]` |
| `appointments.service_type` | `TEXT` string | `service_type_id UUID` (FK) |
| Appointment duration | Hardcoded `30` minutes | Dynamic from `service_types.duration_minutes` |
| Provider filtering | `contains("service_types", [name])` | Lookup ID first, then check array contains |

---

## Changes Required

### 1. Add Service Type Lookup Helper (~Line 290)

**Location**: After the `DatabaseHelper.__init__` method

**Issue**: Need a helper method to lookup service type by name and get its details (ID, duration, etc.)

**Add this new method:**

```python
async def lookup_service_type_by_name(self, name: str) -> Optional[Dict]:
    """
    Look up a service type by name for this organization.
    Returns service type dict with service_type_id, name, duration_minutes, etc.
    Returns None if not found.
    """
    try:
        client = self._ensure_client()
        organization_id = self._ensure_organization_id()
        
        response = (
            client.table("service_types")
            .select("service_type_id, name, duration_minutes, is_active, requires_consultation, min_notice_hours, preparation_instructions")
            .eq("organization_id", organization_id)
            .ilike("name", name)  # Case-insensitive match
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        
        if response.data:
            return response.data[0]
        
        # Try partial match if exact match fails
        response = (
            client.table("service_types")
            .select("service_type_id, name, duration_minutes, is_active, requires_consultation, min_notice_hours, preparation_instructions")
            .eq("organization_id", organization_id)
            .ilike("name", f"%{name}%")
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        
        return response.data[0] if response.data else None
        
    except Exception as e:
        logger.error(f"Error looking up service type '{name}': {e}")
        return None


async def get_all_service_types(self) -> List[Dict]:
    """
    Get all active service types for this organization.
    Returns list of service type dicts.
    """
    try:
        client = self._ensure_client()
        organization_id = self._ensure_organization_id()
        
        response = (
            client.table("service_types")
            .select("service_type_id, name, duration_minutes, description, requires_consultation, min_notice_hours, preparation_instructions")
            .eq("organization_id", organization_id)
            .eq("is_active", True)
            .order("display_order", desc=False)
            .execute()
        )
        
        return response.data or []
        
    except Exception as e:
        logger.error(f"Error fetching service types: {e}")
        return []
```

---

### 2. Update `_find_available_slots_fallback` (~Line 460-600)

**Issue**: Uses old `service_types` text array on providers table.

**Current code:**
```python
providers_query = (
    client.table("providers")
    .select("*")
    .eq("organization_id", organization_id)
)

if service_type:
    providers_query = providers_query.contains("service_types", [service_type])
```

**Updated code:**
```python
# First, look up service_type_id from name
service_type_id = None
if service_type:
    service_type_data = await self.lookup_service_type_by_name(service_type)
    if service_type_data:
        service_type_id = service_type_data["service_type_id"]
    else:
        return f"I'm sorry, we don't currently offer {service_type} appointments. Would you like to hear what services we do offer?"

# Get providers
providers_query = (
    client.table("providers")
    .select("*")
    .eq("organization_id", organization_id)
)

# Filter by service_type_id if we found one
if service_type_id:
    providers_query = providers_query.contains("service_type_ids", [service_type_id])
```

---

### 3. Update `create_appointment` (~Line 600-750)

**Issue**: 
1. Uses `service_type` text field instead of `service_type_id` UUID
2. Uses hardcoded `APPOINTMENT_DURATION_MINUTES` instead of dynamic duration
3. Provider filtering uses old `service_types` text array

**Current code (provider lookup):**
```python
providers_response = (
    client.table("providers")
    .select("provider_id")
    .eq("organization_id", organization_id)
    .contains("service_types", [service_type_pref])
    .limit(1)
    .execute()
)
```

**Updated code (provider lookup):**
```python
# Look up service type to get ID and duration
service_type_data = await self.lookup_service_type_by_name(service_type_pref)
if not service_type_data:
    return (False, f"I'm sorry, we don't offer {service_type_pref} appointments. Would you like to hear what services we provide?")

service_type_id = service_type_data["service_type_id"]
duration_minutes = service_type_data.get("duration_minutes", 30)

# Check min_notice_hours if applicable
min_notice = service_type_data.get("min_notice_hours", 0)
if min_notice > 0:
    org_timezone = self.organization_timezone or "UTC"
    tz = ZoneInfo(org_timezone)
    now = datetime.now(tz)
    appointment_datetime = datetime.strptime(f"{appointment_date_str} {appointment_time_str}", "%Y-%m-%d %H:%M:%S")
    appointment_datetime_tz = appointment_datetime.replace(tzinfo=tz)
    hours_until = (appointment_datetime_tz - now).total_seconds() / 3600
    if hours_until < min_notice:
        return (False, f"This service requires at least {min_notice} hours advance notice. Please choose a later time.")

# Find provider that offers this service type
providers_response = (
    client.table("providers")
    .select("provider_id")
    .eq("organization_id", organization_id)
    .contains("service_type_ids", [service_type_id])
    .limit(1)
    .execute()
)
```

**Current code (appointment insert):**
```python
appointment_response = (
    client.table("appointments")
    .insert(
        {
            "organization_id": organization_id,
            "agent_id": self.agent_id,
            "patient_id": patient_id,
            "provider_id": provider_id,
            "appointment_date": appointment_date_str,
            "appointment_time": appointment_time_str,
            "service_type": service_type_pref,  # OLD: text field
            "status": "scheduled",
        }
    )
    .execute()
)
```

**Updated code (appointment insert):**
```python
appointment_response = (
    client.table("appointments")
    .insert(
        {
            "organization_id": organization_id,
            "agent_id": self.agent_id,
            "patient_id": patient_id,
            "provider_id": provider_id,
            "appointment_date": appointment_date_str,
            "appointment_time": appointment_time_str,
            "service_type_id": service_type_id,  # NEW: UUID reference
            "status": "scheduled",
        }
    )
    .execute()
)
```

**Current code (schedule block):**
```python
end_datetime = appointment_datetime + timedelta(minutes=APPOINTMENT_DURATION_MINUTES)
```

**Updated code (schedule block):**
```python
# Use duration from service type instead of hardcoded value
end_datetime = appointment_datetime + timedelta(minutes=duration_minutes)
```

---

### 4. Update `get_providers` (~Line 750-820)

**Issue**: 
1. Uses old `service_types` text array for filtering
2. Reads services from old text array field

**Current code:**
```python
if service_type:
    query = query.contains("service_types", [service_type])

# ...

for provider in response.data:
    name = provider.get("name", "Unknown")
    services = provider.get("service_types", [])  # OLD: text array
```

**Updated code:**
```python
# Look up service type ID if filtering
service_type_id = None
if service_type:
    service_type_data = await self.lookup_service_type_by_name(service_type)
    if service_type_data:
        service_type_id = service_type_data["service_type_id"]
    else:
        return f"I'm sorry, we don't offer {service_type} at this time."

if service_type_id:
    query = query.contains("service_type_ids", [service_type_id])

# ...

# Fetch all service types for this organization to map IDs to names
all_service_types = await self.get_all_service_types()
service_types_map = {st["service_type_id"]: st for st in all_service_types}

for provider in response.data:
    name = provider.get("name", "Unknown")
    
    # Map service_type_ids to service names
    service_type_ids = provider.get("service_type_ids", [])
    services = []
    for st_id in service_type_ids:
        if st_id in service_types_map:
            services.append(service_types_map[st_id]["name"])
```

---

### 5. Update `lookup_appointments` (~Line 900-1000)

**Issue**: Response includes `service_type` text field which is now deprecated.

**Current code:**
```python
service = apt.get("service_type", "general")
```

**Updated code:**
```python
# Get service type name from service_type_id
service_type_id = apt.get("service_type_id")
service = "general"  # Fallback

if service_type_id:
    # Look up service type name
    service_type_response = (
        client.table("service_types")
        .select("name")
        .eq("service_type_id", service_type_id)
        .limit(1)
        .execute()
    )
    if service_type_response.data:
        service = service_type_response.data[0]["name"]
else:
    # Fallback to legacy field during migration
    service = apt.get("service_type_legacy", "general")
```

**Optimization**: Batch fetch service types at the start:
```python
# At the start of lookup_appointments, fetch all service types for mapping
all_service_types = await self.get_all_service_types()
service_types_map = {st["service_type_id"]: st["name"] for st in all_service_types}

# Then in the loop:
service_type_id = apt.get("service_type_id")
service = service_types_map.get(service_type_id, apt.get("service_type_legacy", "general"))
```

---

### 6. Add New Tool: `get_service_types` (~After line 1050)

**Why**: Agent should be able to list available services to help callers.

**Add this new tool:**
```python
@function_tool
async def get_service_types(self, ctx: RunContext) -> str:
    """
    Get list of all available service types offered by this dental office.
    
    Use this when:
    - Patient asks "what services do you offer?"
    - Patient is unsure what type of appointment they need
    - You need to suggest appointment types to the patient
    
    Returns a list of services with descriptions and durations.
    """
    logger.info("Getting available service types")
    try:
        service_types = await self.db.get_all_service_types()
        
        if not service_types:
            return "I'm sorry, I don't have information about our services right now. Please contact the office directly."
        
        # Format for voice-friendly output
        services_list = []
        for st in service_types:
            name = st.get("name", "Unknown")
            duration = st.get("duration_minutes", 30)
            description = st.get("description", "")
            
            if description:
                services_list.append(f"{name} (about {duration} minutes) - {description}")
            else:
                services_list.append(f"{name} (about {duration} minutes)")
        
        if len(services_list) == 1:
            return f"We offer {services_list[0]}."
        else:
            services_text = ", ".join(services_list[:-1]) + f", and {services_list[-1]}"
            return f"We offer the following services: {services_text}."
            
    except Exception as e:
        logger.error(f"Error getting service types: {e}")
        return "I'm sorry, I'm having trouble accessing our service information right now."
```

---

### 7. Update Constants (~Line 45)

**Issue**: Hardcoded duration is now dynamic per service type.

**Current code:**
```python
APPOINTMENT_DURATION_MINUTES = 30  # Standard appointment duration
```

**Updated code:**
```python
DEFAULT_APPOINTMENT_DURATION_MINUTES = 30  # Fallback if service type duration not available
```

Then update all references from `APPOINTMENT_DURATION_MINUTES` to use service type duration with fallback.

---

### 8. Update Schedule Block Creation (~Line 720)

**Issue**: Uses old `service_type` text in reason.

**Current code:**
```python
client.table("provider_schedules").insert({
    # ...
    "reason": f"Appointment: {patient_info.get('service_type', 'general')}",
}).execute()
```

**Updated code:**
```python
# Use service type name from lookup
service_type_name = service_type_data.get("name", "general") if service_type_data else "general"

client.table("provider_schedules").insert({
    # ...
    "reason": f"Appointment: {service_type_name}",
}).execute()
```

---

## Migration Checklist

- [ ] Add `lookup_service_type_by_name()` helper method
- [ ] Add `get_all_service_types()` helper method
- [ ] Update `_find_available_slots_fallback()` to use `service_type_ids`
- [ ] Update `create_appointment()` to:
  - [ ] Look up service_type_id from name
  - [ ] Use dynamic duration from service type
  - [ ] Check min_notice_hours constraint
  - [ ] Insert `service_type_id` instead of `service_type`
  - [ ] Filter providers by `service_type_ids`
- [ ] Update `get_providers()` to:
  - [ ] Filter by `service_type_ids`
  - [ ] Map service_type_ids to names for display
- [ ] Update `lookup_appointments()` to fetch service type names
- [ ] Add `get_service_types` tool
- [ ] Rename `APPOINTMENT_DURATION_MINUTES` to `DEFAULT_APPOINTMENT_DURATION_MINUTES`
- [ ] Update schedule block creation to use service type name

---

## Backend API Changes (COMPLETED)

The backend endpoint `/providers/agent/available-slots` has been updated to be **duration-aware**:

### Breaking Change: `service_type` is now REQUIRED

The agent MUST always send `service_type` with every availability request.

### New Request Format

```json
{
  "organization_id": "uuid",
  "service_type": "cleaning",  // REQUIRED - used to get duration
  "specific_date": "2026-01-15",
  "provider_id": "uuid",       // Optional
  "time_of_day": "morning",    // Optional
  "limit": 10
}
```

### New Response Format

```json
{
  "slots": [
    {
      "slot_time": "09:00",
      "provider_id": "uuid",
      "provider_name": "Dr. Smith",
      "service_types": ["cleaning", "checkup"],
      "slot_date": "2026-01-15",
      "datetime_iso": "2026-01-15T09:00:00",
      "duration_minutes": 45  // NEW: Duration of the requested service
    }
  ],
  "total_found": 5,
  "filters_applied": {...},
  "message": "Found 5 available slots for Cleaning...",
  "service_type_id": "uuid",           // NEW
  "service_type_name": "Cleaning",     // NEW
  "service_duration_minutes": 45       // NEW
}
```

### Duration-Aware Logic Implemented

1. **Looks up service type** to get `duration_minutes` and `min_notice_hours`
2. **Returns error** if service type not found or not active
3. **Overlap checking** uses: `slot_start < existing_end AND slot_end > existing_start`
4. **Considers existing appointments' durations** (not just start times)
5. **Respects min_notice_hours** constraint from service type

### Error Cases

| Scenario | Response |
|----------|----------|
| `service_type` not provided | `422` validation error |
| Service type not found | `400` with message "Service type 'xyz' not found" |
| No providers offer service | Empty slots with helpful message |

---

## Testing Recommendations

1. **Test service type lookup**: Verify `lookup_service_type_by_name()` works with exact and partial matches
2. **Test appointment booking**: Book appointments for different service types and verify correct duration is used
3. **Test provider filtering**: Verify providers are correctly filtered by service type
4. **Test min_notice_hours**: Attempt to book a service with notice requirements too close to current time
5. **Test fallback**: Verify graceful handling when service type name doesn't match any record

---

## Rollback Plan

If issues arise, the migration includes `service_type_legacy` fields for backward compatibility:

1. `appointments.service_type_legacy` - Contains old text value
2. `providers.service_types_legacy` - Contains old text array

The agent code can fall back to these fields if `service_type_id` or `service_type_ids` are null.

