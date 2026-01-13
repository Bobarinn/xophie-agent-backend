# New API Endpoints - Frontend Integration Guide

This document provides a comprehensive guide for frontend developers on how to use the newly added API endpoints.

## Table of Contents

1. [Analytics Dashboard](#analytics-dashboard)
2. [Knowledge Base Enhancements](#knowledge-base-enhancements)
3. [Patient Appointments](#patient-appointments)
4. [Provider Schedule](#provider-schedule)

---

## Analytics Dashboard

### GET /analytics/dashboard

Get dashboard metrics and activity feed for the current organization.

**Endpoint:** `GET /analytics/dashboard`

**Query Parameters:**
- `filter_date` (optional): Filter activity feed by specific date (YYYY-MM-DD format). Metrics are always calculated for today.

**Required Permission:** `appointment:read`

**Example Request:**
```typescript
async function getDashboardAnalytics(token: string, filterDate?: string) {
  const url = new URL('http://localhost:8000/analytics/dashboard');
  if (filterDate) {
    url.searchParams.append('filter_date', filterDate);
  }

  const response = await fetch(url.toString(), {
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to fetch dashboard analytics');
  }

  return await response.json();
}

// Usage
const analytics = await getDashboardAnalytics(accessToken);
// Or with date filter
const analytics = await getDashboardAnalytics(accessToken, '2024-01-15');
```

**Response Structure:**
```typescript
interface DashboardResponse {
  metrics: {
    calls_today: number;           // Placeholder (0) until call logs implemented
    appointments_booked: number;   // Count of appointments booked today
    missed_calls: number;          // Placeholder (0) until call logs implemented
    ai_success_rate: number;       // Placeholder value
  };
  activity_feed: Array<{
    id: string;                    // Appointment ID
    type: 'appointment_booked' | 'appointment_cancelled' | 'call_missed' | 'call_answered';
    message: string;               // Human-readable message
    timestamp: string;             // ISO 8601 datetime
    metadata: {
      appointment_id?: string;
      patient_name?: string;
      appointment_date?: string;
      appointment_time?: string;
      provider_name?: string;
    };
  }>;
}
```

**Example Response:**
```json
{
  "metrics": {
    "calls_today": 0,
    "appointments_booked": 8,
    "missed_calls": 0,
    "ai_success_rate": 100.0
  },
  "activity_feed": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "type": "appointment_booked",
      "message": "Appointment booked: Jane Doe with Dr. Smith",
      "timestamp": "2024-01-01T10:00:00Z",
      "metadata": {
        "appointment_id": "550e8400-e29b-41d4-a716-446655440000",
        "patient_name": "Jane Doe",
        "appointment_date": "2024-01-05",
        "appointment_time": "10:00:00",
        "provider_name": "Dr. Smith"
      }
    },
    {
      "id": "660e8400-e29b-41d4-a716-446655440001",
      "type": "appointment_cancelled",
      "message": "Appointment cancelled: John Doe with Dr. Jones",
      "timestamp": "2024-01-01T09:30:00Z",
      "metadata": {
        "appointment_id": "660e8400-e29b-41d4-a716-446655440001",
        "patient_name": "John Doe",
        "appointment_date": "2024-01-03",
        "appointment_time": "14:00:00",
        "provider_name": "Dr. Jones"
      }
    }
  ]
}
```

**React Hook Example:**
```typescript
import { useState, useEffect } from 'react';

function useDashboardAnalytics(token: string | null, filterDate?: string) {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }

    async function fetchAnalytics() {
      try {
        setLoading(true);
        setError(null);
        const result = await getDashboardAnalytics(token, filterDate);
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to fetch analytics');
        setData(null);
      } finally {
        setLoading(false);
      }
    }

    fetchAnalytics();
  }, [token, filterDate]);

  return { data, loading, error };
}

// Usage in component
function Dashboard() {
  const { token } = useAuth();
  const { data, loading, error } = useDashboardAnalytics(token);

  if (loading) return <div>Loading dashboard...</div>;
  if (error) return <div>Error: {error}</div>;
  if (!data) return null;

  return (
    <div>
      <h2>Dashboard Metrics</h2>
      <div>
        <p>Appointments Booked Today: {data.metrics.appointments_booked}</p>
        <p>AI Success Rate: {data.metrics.ai_success_rate}%</p>
      </div>
      
      <h3>Recent Activity</h3>
      <ul>
        {data.activity_feed.map(activity => (
          <li key={activity.id}>
            <span>{activity.message}</span>
            <span>{new Date(activity.timestamp).toLocaleString()}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

---

## Knowledge Base Enhancements

### GET /knowledge-base

List all knowledge base entries for the organization with pagination.

**Endpoint:** `GET /knowledge-base`

**Query Parameters:**
- `topic` (optional): Filter by topic (case-insensitive substring match)
- `page` (default: 1): Page number
- `page_size` (default: 20): Number of items per page

**Required Permission:** `kb:read`

**Example Request:**
```typescript
async function listKnowledgeBase(
  token: string,
  options?: { topic?: string; page?: number; pageSize?: number }
) {
  const url = new URL('http://localhost:8000/knowledge-base');
  if (options?.topic) {
    url.searchParams.append('topic', options.topic);
  }
  if (options?.page) {
    url.searchParams.append('page', options.page.toString());
  }
  if (options?.pageSize) {
    url.searchParams.append('page_size', options.pageSize.toString());
  }

  const response = await fetch(url.toString(), {
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to fetch knowledge base entries');
  }

  return await response.json();
}

// Usage
const entries = await listKnowledgeBase(accessToken);
// With filters
const entries = await listKnowledgeBase(accessToken, {
  topic: 'cancellation',
  page: 1,
  pageSize: 10
});
```

**Response Structure:**
```typescript
interface KnowledgeBaseListResponse {
  items: Array<{
    id: string;
    organization_id: string;
    topic: string | null;
    content: string;
    created_at: string;
  }>;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
```

**Example Response:**
```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "organization_id": "660e8400-e29b-41d4-a716-446655440001",
      "topic": "Cancellation Policy",
      "content": "Patients must cancel appointments at least 24 hours in advance...",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 50,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```

### PATCH /knowledge-base/{id}

Update an existing knowledge base entry.

**Endpoint:** `PATCH /knowledge-base/{id}`

**Path Parameters:**
- `id` (required): UUID of the knowledge base entry

**Request Body:**
```typescript
interface KnowledgeBaseUpdate {
  topic?: string;      // Optional: Update topic
  content?: string;    // Optional: Update content
}
```

**Required Permission:** `kb:write`

**Example Request:**
```typescript
async function updateKnowledgeBaseEntry(
  token: string,
  entryId: string,
  updates: { topic?: string; content?: string }
) {
  const response = await fetch(
    `http://localhost:8000/knowledge-base/${entryId}`,
    {
      method: 'PATCH',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(updates),
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to update knowledge base entry');
  }

  return await response.json();
}

// Usage
const updated = await updateKnowledgeBaseEntry(accessToken, entryId, {
  topic: 'Updated Cancellation Policy',
  content: 'Patients must cancel 48 hours in advance...'
});

// Or update only one field
const updated = await updateKnowledgeBaseEntry(accessToken, entryId, {
  content: 'New content here...'
});
```

**Response:** Updated knowledge base entry object (same structure as GET response)

**React Component Example:**
```typescript
function KnowledgeBaseEditor({ entryId, token }: { entryId: string; token: string }) {
  const [topic, setTopic] = useState('');
  const [content, setContent] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async () => {
    try {
      setSaving(true);
      setError(null);
      await updateKnowledgeBaseEntry(token, entryId, { topic, content });
      // Show success message or navigate away
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <input
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
        placeholder="Topic"
      />
      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="Content"
      />
      {error && <div className="error">{error}</div>}
      <button onClick={handleSave} disabled={saving}>
        {saving ? 'Saving...' : 'Save'}
      </button>
    </div>
  );
}
```

---

## Patient Appointments

### GET /patients/{patient_id}/appointments

Get all appointments for a specific patient.

**Endpoint:** `GET /patients/{patient_id}/appointments`

**Path Parameters:**
- `patient_id` (required): UUID of the patient

**Required Permission:** `appointment:read`

**Example Request:**
```typescript
async function getPatientAppointments(token: string, patientId: string) {
  const response = await fetch(
    `http://localhost:8000/patients/${patientId}/appointments`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to fetch patient appointments');
  }

  return await response.json();
}

// Usage
const appointments = await getPatientAppointments(accessToken, patientId);
```

**Response Structure:**
```typescript
interface Appointment {
  appointment_id: string;
  organization_id: string;
  patient_id: string;
  provider_id: string;
  appointment_date: string;      // YYYY-MM-DD
  appointment_time: string;      // HH:MM:SS
  service_type: string;
  status: 'scheduled' | 'cancelled' | 'completed';
  agent_id: string | null;
  created_at: string;
}

// Response is an array of Appointment objects
type PatientAppointmentsResponse = Appointment[];
```

**Example Response:**
```json
[
  {
    "appointment_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "660e8400-e29b-41d4-a716-446655440001",
    "patient_id": "770e8400-e29b-41d4-a716-446655440002",
    "provider_id": "880e8400-e29b-41d4-a716-446655440003",
    "appointment_date": "2024-01-15",
    "appointment_time": "10:00:00",
    "service_type": "cleaning",
    "status": "scheduled",
    "agent_id": "org-123-default",
    "created_at": "2024-01-01T00:00:00Z"
  },
  {
    "appointment_id": "990e8400-e29b-41d4-a716-446655440004",
    "organization_id": "660e8400-e29b-41d4-a716-446655440001",
    "patient_id": "770e8400-e29b-41d4-a716-446655440002",
    "provider_id": "880e8400-e29b-41d4-a716-446655440003",
    "appointment_date": "2024-01-20",
    "appointment_time": "14:00:00",
    "service_type": "checkup",
    "status": "scheduled",
    "agent_id": null,
    "created_at": "2024-01-02T00:00:00Z"
  }
]
```

**React Component Example:**
```typescript
function PatientAppointmentsList({ patientId, token }: { patientId: string; token: string }) {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchAppointments() {
      try {
        setLoading(true);
        const data = await getPatientAppointments(token, patientId);
        setAppointments(data);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load appointments');
        setAppointments([]);
      } finally {
        setLoading(false);
      }
    }

    fetchAppointments();
  }, [patientId, token]);

  if (loading) return <div>Loading appointments...</div>;
  if (error) return <div>Error: {error}</div>;

  return (
    <div>
      <h3>Appointment History</h3>
      <ul>
        {appointments.map(apt => (
          <li key={apt.appointment_id}>
            <div>
              <strong>Date:</strong> {apt.appointment_date}
            </div>
            <div>
              <strong>Time:</strong> {apt.appointment_time}
            </div>
            <div>
              <strong>Service:</strong> {apt.service_type}
            </div>
            <div>
              <strong>Status:</strong> {apt.status}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

---

## Provider Schedule

### GET /providers/{provider_id}/schedule

Get provider's schedule for a date range, including appointments and available slots.

**Endpoint:** `GET /providers/{provider_id}/schedule`

**Path Parameters:**
- `provider_id` (required): UUID of the provider

**Query Parameters:**
- `start_date` (required): Start date for schedule (YYYY-MM-DD format)
- `end_date` (required): End date for schedule (YYYY-MM-DD format)

**Required Permission:** `provider:read`

**Example Request:**
```typescript
async function getProviderSchedule(
  token: string,
  providerId: string,
  startDate: string,
  endDate: string
) {
  const url = new URL(`http://localhost:8000/providers/${providerId}/schedule`);
  url.searchParams.append('start_date', startDate);
  url.searchParams.append('end_date', endDate);

  const response = await fetch(url.toString(), {
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to fetch provider schedule');
  }

  return await response.json();
}

// Usage
const schedule = await getProviderSchedule(
  accessToken,
  providerId,
  '2024-01-15',
  '2024-01-22'
);
```

**Response Structure:**
```typescript
interface AppointmentSlot {
  appointment_id: string;
  time: string;              // HH:MM:SS format
  patient_name: string;
  service_type: string;
  status: string;
}

interface DaySchedule {
  date: string;              // YYYY-MM-DD
  appointments: AppointmentSlot[];
  available_slots: string[]; // Array of time strings (HH:MM format)
}

interface ProviderScheduleResponse {
  provider_id: string;
  provider_name: string;
  schedule: DaySchedule[];
}
```

**Example Response:**
```json
{
  "provider_id": "880e8400-e29b-41d4-a716-446655440003",
  "provider_name": "Dr. Smith",
  "schedule": [
    {
      "date": "2024-01-15",
      "appointments": [
        {
          "appointment_id": "550e8400-e29b-41d4-a716-446655440000",
          "time": "10:00:00",
          "patient_name": "Jane Doe",
          "service_type": "cleaning",
          "status": "scheduled"
        }
      ],
      "available_slots": [
        "09:00",
        "09:30",
        "11:00",
        "11:30",
        "14:00",
        "14:30",
        "15:00"
      ]
    },
    {
      "date": "2024-01-16",
      "appointments": [],
      "available_slots": [
        "09:00",
        "09:30",
        "10:00",
        "10:30",
        "11:00",
        "11:30",
        "14:00",
        "14:30",
        "15:00",
        "15:30",
        "16:00"
      ]
    }
  ]
}
```

**React Component Example:**
```typescript
function ProviderScheduleView({ providerId, token }: { providerId: string; token: string }) {
  const [schedule, setSchedule] = useState<ProviderScheduleResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [startDate, setStartDate] = useState(() => {
    const date = new Date();
    return date.toISOString().split('T')[0];
  });
  const [endDate, setEndDate] = useState(() => {
    const date = new Date();
    date.setDate(date.getDate() + 7);
    return date.toISOString().split('T')[0];
  });

  const loadSchedule = async () => {
    try {
      setLoading(true);
      const data = await getProviderSchedule(token, providerId, startDate, endDate);
      setSchedule(data);
    } catch (err) {
      console.error('Failed to load schedule:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSchedule();
  }, [providerId, startDate, endDate]);

  if (loading) return <div>Loading schedule...</div>;
  if (!schedule) return <div>No schedule data</div>;

  return (
    <div>
      <h2>{schedule.provider_name} - Schedule</h2>
      
      <div>
        <label>
          Start Date:
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </label>
        <label>
          End Date:
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </label>
        <button onClick={loadSchedule}>Refresh</button>
      </div>

      <div>
        {schedule.schedule.map(day => (
          <div key={day.date} style={{ marginBottom: '2rem' }}>
            <h3>{new Date(day.date).toLocaleDateString()}</h3>
            
            <div>
              <h4>Appointments ({day.appointments.length})</h4>
              {day.appointments.length === 0 ? (
                <p>No appointments</p>
              ) : (
                <ul>
                  {day.appointments.map(apt => (
                    <li key={apt.appointment_id}>
                      {apt.time} - {apt.patient_name} ({apt.service_type})
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div>
              <h4>Available Slots ({day.available_slots.length})</h4>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                {day.available_slots.map(slot => (
                  <span
                    key={slot}
                    style={{
                      padding: '0.5rem',
                      border: '1px solid #ccc',
                      borderRadius: '4px',
                      cursor: 'pointer',
                    }}
                    onClick={() => {
                      // Handle slot selection for booking
                      console.log(`Selected slot: ${slot} on ${day.date}`);
                    }}
                  >
                    {slot}
                  </span>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
```

**Calendar View Example:**
```typescript
function ProviderScheduleCalendar({ providerId, token }: { providerId: string; token: string }) {
  const [schedule, setSchedule] = useState<ProviderScheduleResponse | null>(null);
  const [selectedDate, setSelectedDate] = useState(new Date());

  // Load schedule for current week
  useEffect(() => {
    const start = new Date(selectedDate);
    start.setDate(start.getDate() - start.getDay()); // Start of week
    const end = new Date(start);
    end.setDate(end.getDate() + 6); // End of week

    getProviderSchedule(
      token,
      providerId,
      start.toISOString().split('T')[0],
      end.toISOString().split('T')[0]
    ).then(setSchedule);
  }, [providerId, selectedDate, token]);

  if (!schedule) return <div>Loading...</div>;

  return (
    <div className="schedule-calendar">
      {schedule.schedule.map(day => {
        const dayData = schedule.schedule.find(d => d.date === day.date);
        if (!dayData) return null;

        return (
          <div key={day.date} className="day-column">
            <h4>{new Date(day.date).toLocaleDateString('en-US', { weekday: 'short' })}</h4>
            <div className="appointments">
              {dayData.appointments.map(apt => (
                <div key={apt.appointment_id} className="appointment-block">
                  {apt.time} - {apt.patient_name}
                </div>
              ))}
            </div>
            <div className="available-slots">
              {dayData.available_slots.map(slot => (
                <div key={slot} className="slot">{slot}</div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
```

---

## Error Handling

All endpoints follow the standard error response format:

```typescript
interface ErrorResponse {
  detail: string;
}
```

**Common HTTP Status Codes:**
- `200 OK`: Successful GET/PATCH request
- `400 Bad Request`: Invalid request parameters
- `401 Unauthorized`: Missing or invalid authentication token
- `403 Forbidden`: Insufficient permissions
- `404 Not Found`: Resource not found

**Error Handling Pattern:**
```typescript
async function handleApiCall<T>(
  apiCall: () => Promise<T>
): Promise<{ data: T | null; error: string | null }> {
  try {
    const data = await apiCall();
    return { data, error: null };
  } catch (err) {
    if (err instanceof Error) {
      return { data: null, error: err.message };
    }
    return { data: null, error: 'An unexpected error occurred' };
  }
}

// Usage
const { data, error } = await handleApiCall(() =>
  getDashboardAnalytics(token)
);

if (error) {
  // Show error message to user
  console.error(error);
} else if (data) {
  // Use data
  console.log(data);
}
```

---

## TypeScript Types

For convenience, here are all the TypeScript interfaces in one place:

```typescript
// Analytics
interface DashboardMetrics {
  calls_today: number;
  appointments_booked: number;
  missed_calls: number;
  ai_success_rate: number;
}

interface ActivityFeedItem {
  id: string;
  type: 'appointment_booked' | 'appointment_cancelled' | 'call_missed' | 'call_answered';
  message: string;
  timestamp: string;
  metadata: {
    appointment_id?: string;
    patient_name?: string;
    appointment_date?: string;
    appointment_time?: string;
    provider_name?: string;
  };
}

interface DashboardResponse {
  metrics: DashboardMetrics;
  activity_feed: ActivityFeedItem[];
}

// Knowledge Base
interface KnowledgeBaseEntry {
  id: string;
  organization_id: string;
  topic: string | null;
  content: string;
  created_at: string;
}

interface KnowledgeBaseListResponse {
  items: KnowledgeBaseEntry[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

// Patient Appointments
interface Appointment {
  appointment_id: string;
  organization_id: string;
  patient_id: string;
  provider_id: string;
  appointment_date: string;
  appointment_time: string;
  service_type: string;
  status: 'scheduled' | 'cancelled' | 'completed';
  agent_id: string | null;
  created_at: string;
}

// Provider Schedule
interface AppointmentSlot {
  appointment_id: string;
  time: string;
  patient_name: string;
  service_type: string;
  status: string;
}

interface DaySchedule {
  date: string;
  appointments: AppointmentSlot[];
  available_slots: string[];
}

interface ProviderScheduleResponse {
  provider_id: string;
  provider_name: string;
  schedule: DaySchedule[];
}
```

---

## Best Practices

1. **Always handle errors**: Wrap API calls in try-catch blocks or use error handling utilities
2. **Show loading states**: Display loading indicators while fetching data
3. **Cache responses**: Consider caching responses to reduce API calls (especially for dashboard data)
4. **Pagination**: Use pagination for knowledge base list to improve performance
5. **Date formatting**: Use consistent date formatting (YYYY-MM-DD for dates, HH:MM for times)
6. **Permission checks**: Check user permissions client-side to show/hide UI elements (but trust server-side enforcement)
7. **Refresh data**: Implement refresh mechanisms for real-time data (polling or WebSocket when available)

---

**Last Updated:** 2024-12-30  
**API Version:** 1.2.0

