# Provider Schedule API Documentation

## Overview

The Provider Schedule API allows you to manage date-specific availability and blocking for providers. This is different from `working_hours` which defines weekly recurring schedules. Schedule blocks allow providers to:

- Block out time for lunch, meetings, or out-of-office periods
- Override working hours for specific dates
- Mark time as explicitly available outside normal working hours

**Default Behavior**: When no schedule exists for a day, the system defaults to the provider's `working_hours` for that day of the week.

---

## Endpoints

### 1. Get Provider Schedule

**GET** `/providers/{provider_id}/schedule`

Get schedule blocks and calculated availability for a date range.

**Query Parameters:**
- `start_date` (required): Start date in `YYYY-MM-DD` format
- `end_date` (required): End date in `YYYY-MM-DD` format (max 90 days from start_date)

**Response:**
```json
{
  "provider_id": "550e8400-e29b-41d4-a716-446655440000",
  "provider_name": "Dr. Smith",
  "start_date": "2026-01-15",
  "end_date": "2026-01-19",
  "days": [
    {
      "date": "2026-01-15",
      "working_hours_start": "09:00",
      "working_hours_end": "17:00",
      "blocks": [
        {
          "schedule_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
          "provider_id": "550e8400-e29b-41d4-a716-446655440000",
          "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
          "schedule_date": "2026-01-15",
          "start_time": "12:00:00",
          "end_time": "13:00:00",
          "is_blocked": true,
          "reason": "Lunch break",
          "created_at": "2026-01-10T10:30:00Z",
          "updated_at": "2026-01-10T10:30:00Z"
        }
      ],
      "available_slots": ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30", "13:00", "13:30", ...]
    }
  ]
}
```

**Frontend Usage Example:**
```typescript
// Fetch schedule for calendar view
const fetchSchedule = async (providerId: string, startDate: string, endDate: string) => {
  const response = await fetch(
    `/providers/${providerId}/schedule?start_date=${startDate}&end_date=${endDate}`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );
  return response.json();
};

// Use in calendar component
const schedule = await fetchSchedule(providerId, '2026-01-15', '2026-01-19');
schedule.days.forEach(day => {
  // Render calendar day with:
  // - Working hours (day.working_hours_start - day.working_hours_end)
  // - Blocked times (day.blocks where is_blocked=true)
  // - Available slots (day.available_slots)
});
```

---

### 2. Create Schedule Block

**POST** `/providers/{provider_id}/schedule/block`

Create a new schedule block (block or unblock time).

**Request Body:**
```json
{
  "schedule_date": "2026-01-15",
  "start_time": "12:00:00",
  "end_time": "13:00:00",
  "is_blocked": true,
  "reason": "Lunch break"
}
```

**Fields:**
- `schedule_date` (required): Date in `YYYY-MM-DD` format
- `start_time` (required): Start time in `HH:MM:SS` format
- `end_time` (required): End time in `HH:MM:SS` format (must be after start_time)
- `is_blocked` (optional, default: `true`): 
  - `true` = Block time (unavailable)
  - `false` = Explicitly available (overrides working_hours)
- `reason` (optional): Reason for the block (e.g., "Lunch", "Out of office", "Meeting")

**Response:** `201 Created`
```json
{
  "schedule_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "provider_id": "550e8400-e29b-41d4-a716-446655440000",
  "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
  "schedule_date": "2026-01-15",
  "start_time": "12:00:00",
  "end_time": "13:00:00",
  "is_blocked": true,
  "reason": "Lunch break",
  "created_at": "2026-01-10T10:30:00Z",
  "updated_at": "2026-01-10T10:30:00Z"
}
```

**Frontend Usage Example:**
```typescript
// Block time (lunch, meeting, etc.)
const blockTime = async (providerId: string, date: string, startTime: string, endTime: string, reason?: string) => {
  const response = await fetch(`/providers/${providerId}/schedule/block`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      schedule_date: date,
      start_time: startTime,
      end_time: endTime,
      is_blocked: true,
      reason: reason || 'Blocked',
    }),
  });
  return response.json();
};

// Mark time as explicitly available (outside working hours)
const markAvailable = async (providerId: string, date: string, startTime: string, endTime: string) => {
  const response = await fetch(`/providers/${providerId}/schedule/block`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      schedule_date: date,
      start_time: startTime,
      end_time: endTime,
      is_blocked: false,
      reason: 'Extended hours',
    }),
  });
  return response.json();
};
```

---

### 3. Update Schedule Block

**PATCH** `/providers/{provider_id}/schedule/{schedule_id}`

Update an existing schedule block.

**Request Body:** (all fields optional)
```json
{
  "start_time": "12:30:00",
  "end_time": "13:30:00",
  "is_blocked": true,
  "reason": "Extended lunch"
}
```

**Response:** Updated schedule block object

**Frontend Usage Example:**
```typescript
const updateBlock = async (
  providerId: string,
  scheduleId: string,
  updates: {
    start_time?: string;
    end_time?: string;
    is_blocked?: boolean;
    reason?: string;
  }
) => {
  const response = await fetch(`/providers/${providerId}/schedule/${scheduleId}`, {
    method: 'PATCH',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(updates),
  });
  return response.json();
};
```

---

### 4. Delete Schedule Block

**DELETE** `/providers/{provider_id}/schedule/{schedule_id}`

Delete a schedule block (unblock time).

**Response:** `204 No Content`

**Frontend Usage Example:**
```typescript
const unblockTime = async (providerId: string, scheduleId: string) => {
  const response = await fetch(`/providers/${providerId}/schedule/${scheduleId}`, {
    method: 'DELETE',
    headers: {
      'Authorization': `Bearer ${token}`,
    },
  });
  return response.status === 204;
};
```

---

## Calendar Display Integration

### Recommended Frontend Flow

1. **Load Schedule**: Fetch schedule for the visible calendar range
2. **Display Working Hours**: Show provider's working hours as the default available range
3. **Render Blocks**: Overlay blocked times (red/unavailable) and explicit availability (green/available)
4. **Handle Interactions**:
   - Click to create block
   - Drag to resize block
   - Click to edit/delete block

### Example Calendar Component Structure

```typescript
interface CalendarDay {
  date: string;
  workingHours: { start: string; end: string } | null;
  blocks: ScheduleBlock[];
  availableSlots: string[];
}

// Render logic
days.forEach(day => {
  // 1. Draw working hours background (light green)
  if (day.workingHours) {
    drawTimeRange(day.workingHours.start, day.workingHours.end, 'available');
  }
  
  // 2. Draw blocked times (red overlay)
  day.blocks
    .filter(b => b.is_blocked)
    .forEach(block => {
      drawTimeRange(block.start_time, block.end_time, 'blocked', block.reason);
    });
  
  // 3. Draw explicit availability (green overlay)
  day.blocks
    .filter(b => !b.is_blocked)
    .forEach(block => {
      drawTimeRange(block.start_time, block.end_time, 'explicit-available');
    });
  
  // 4. Show available slots as clickable time slots
  day.availableSlots.forEach(slot => {
    renderTimeSlot(slot, onClick: () => createAppointment(slot));
  });
});
```

---

## Error Responses

- **400 Bad Request**: Invalid date range, time range, or date format
- **404 Not Found**: Provider or schedule block not found
- **409 Conflict**: Overlapping blocked time slots
- **401 Unauthorized**: Missing or invalid authentication token
- **403 Forbidden**: Insufficient permissions (`provider:schedule:read` or `provider:schedule:write`)

---

## WebSocket Events

Real-time updates are broadcast when schedule blocks are created, updated, or deleted:

- `provider_schedule_created`
- `provider_schedule_updated`
- `provider_schedule_deleted`

Listen to these events to update the calendar UI in real-time without polling.

---

## Permissions

- **View Schedule**: `provider:schedule:read` (Dentist, Receptionist, Owner)
- **Manage Schedule**: `provider:schedule:write` (Dentist, Receptionist, Owner)

