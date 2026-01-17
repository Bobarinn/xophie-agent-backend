# API Documentation for Frontend Developers

This document provides a comprehensive guide for frontend developers integrating with the Dental AI Operations Platform FastAPI backend.

## Table of Contents

1. [Overview](#overview)
2. [Authentication](#authentication)
3. [Base URL & Environment](#base-url--environment)
4. [API Endpoints](#api-endpoints)
5. [Error Handling](#error-handling)
6. [Data Models](#data-models)
7. [Multi-tenancy & Permissions](#multi-tenancy--permissions)
8. [Common Patterns](#common-patterns)
9. [Examples](#examples)

## Overview

The API is a RESTful service built with FastAPI. All endpoints return JSON and use standard HTTP status codes. The API enforces:

- **Authentication**: Bearer token authentication on all endpoints (except `/health`)
- **Multi-tenancy**: Automatic tenant isolation based on authenticated user's organization
- **RBAC**: Role-based access control with permission checks

### Key Concepts

- **Organization**: Each user belongs to one organization (tenant)
- **Role**: Users have roles (owner, dentist, receptionist) with different permissions
- **Permission**: Actions are controlled by permissions, not directly by roles

## Authentication

### Getting an Access Token

Users authenticate via Supabase Auth (client-side). The frontend receives a JWT access token that must be included in all API requests.

### Using the Token

Include the token in the `Authorization` header:

```typescript
const headers = {
  'Authorization': `Bearer ${accessToken}`,
  'Content-Type': 'application/json'
};
```

### Token Expiration

Tokens expire after a set period (configured in Supabase). Handle 401 responses by refreshing the token or redirecting to login.

### Example: Authenticated Request

```typescript
async function fetchUserInfo(accessToken: string) {
  const response = await fetch('http://localhost:8000/me', {
    headers: {
      'Authorization': `Bearer ${accessToken}`,
    },
  });
  
  if (!response.ok) {
    throw new Error('Failed to fetch user info');
  }
  
  return await response.json();
}
```

## Base URL & Environment

### Development
```
http://localhost:8000
```

### Production
```
https://api.yourdomain.com
```

### API Documentation
- Swagger UI: `{baseUrl}/docs`
- ReDoc: `{baseUrl}/redoc`

## API Endpoints

### Health & Meta

#### GET /health
Health check endpoint (no auth required).

**Response:**
```json
{
  "ok": true
}
```

#### GET /me
Get current authenticated user's profile and organization info.

**Response:**
```json
{
  "user_id": "uuid",
  "organization_id": "uuid",
  "role": "owner",
  "full_name": "John Doe",
  "avatar_url": "https://...",
  "organization_name": "Dental Clinic"
}
```

---

### Organization

#### POST /org/onboard
Create a new organization and assign the caller as owner. Only works if user doesn't already belong to an organization.

**What this endpoint does:**
1. Creates a new organization
2. Creates or updates the user's profile with `organization_id`, `role="owner"`, and `full_name`
3. Fetches the user's email from Supabase Auth and adds it to the profile
4. Automatically creates a default agent for the organization (agent_id is derived from the organization name)

**Request:**
```json
{
  "name": "Dental Clinic",
  "timezone": "America/New_York",
  "full_name": "John Doe"
}
```

**Request Fields:**
- `name` (required): Organization name
- `timezone` (required): Organization timezone (e.g., "America/New_York")
- `full_name` (optional): Full name of the user creating the organization

**Response:** `201 Created`
```json
{
  "organization_id": "uuid",
  "name": "Dental Clinic",
  "timezone": "America/New_York",
  "created_at": "2024-01-01T00:00:00Z"
}
```

**Errors:**
- `400`: User already belongs to an organization
- `401`: Invalid or missing authentication token

#### GET /org
Get current user's organization.

**Response:**
```json
{
  "organization_id": "uuid",
  "name": "Dental Clinic",
  "timezone": "America/New_York",
  "created_at": "2024-01-01T00:00:00Z"
}
```

#### PATCH /org
Update organization details.

**Request:**
```json
{
  "name": "Updated Clinic Name",
  "timezone": "America/Los_Angeles"
}
```

**Response:** Updated organization object

---

### Users

#### POST /users/profile
Create or update the current user's profile. This endpoint can be called before onboarding to create the initial profile, or to update profile information (you dont have to call this during onbaording as this is already part of the onboarding endpoint, this is useful only for user profile management after onboarding).

**Request:**
```json
{
  "full_name": "John Doe",
  "avatar_url": "https://example.com/avatar.jpg"
}
```

**Request Fields:**
- `full_name` (optional): User's full name
- `avatar_url` (optional): URL to user's avatar image

**Note:** The user's email is automatically fetched from Supabase Auth and added to the profile. You don't need to provide it in the request.

**Response:** `201 Created`
```json
{
  "id": "uuid",
  "organization_id": null,
  "full_name": "John Doe",
  "role": "owner",
  "email": "user@example.com",
  "avatar_url": "https://example.com/avatar.jpg",
  "created_at": "2024-01-01T00:00:00Z"
}
```

**Note:** If the profile already exists, it will be updated with the provided fields. The default role is "owner" for new profiles.

#### GET /users
List users in the organization (paginated).

**Query Parameters:**
- `page` (default: 1)
- `page_size` (default: 20)

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "full_name": "John Doe",
      "role": "dentist",
      "email": "john@example.com",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 10,
  "page": 1,
  "page_size": 20,
  "total_pages": 1
}
```

**Note:** The `email` field is now included in the response. If the email is not in the profiles table, it will be fetched from Supabase Auth.

#### POST /users/invite
Invite a user to the organization via email.

**Request:**
```json
{
  "email": "user@example.com",
  "role": "receptionist"
}
```

**Response:** `201 Created`
```json
{
  "message": "User invited successfully",
  "user_id": "uuid"
}
```

**Required Permission:** `user:invite`

#### PATCH /users/{user_id}/role
Update a user's role.

**Request:**
```json
{
  "role": "dentist"
}
```

**Response:**
```json
{
  "message": "Role updated successfully",
  "user_id": "uuid"
}
```

**Required Permission:** `user:role:update`

---

### Agents

#### GET /agents
List all agents for the organization.

**Response:**
```json
[
  {
    "agent_id": "org-uuid-default",
    "organization_id": "uuid",
    "agent_name": "Assistant",
    "office_name": "Dental Office",
    "system_prompt": "You are a helpful...",
    "first_message": "Hello! How can I help?",
    "voice_id": "voice-123",
    "created_at": "2024-01-01T00:00:00Z"
  }
]
```

#### GET /agents/{agent_id}
Get a specific agent.

**Response:** Single agent object

#### POST /agents
Create a new agent.

**Request:**
```json
{
  "agent_name": "Receptionist Bot",
  "office_name": "Dental Clinic",
  "system_prompt": "You are a dental office assistant...",
  "first_message": "Hello! How can I help you today?",
  "voice_id": "voice-456"
}
```

**Response:** `201 Created` - Agent object

**Required Permission:** `agent:write`

#### PATCH /agents/{agent_id}
Update an agent.

**Request:** Partial agent object (only fields to update)

**Response:** Updated agent object

**Required Permission:** `agent:write`

---

### Providers

#### GET /providers
List all providers.

**Response:**
```json
[
  {
    "provider_id": "uuid",
    "organization_id": "uuid",
    "name": "Dr. Smith",
    "service_types": ["cleaning", "filling"],
    "working_hours": {
      "monday": {"start": "09:00", "end": "17:00"},
      "tuesday": {"start": "09:00", "end": "17:00"}
    },
    "created_at": "2024-01-01T00:00:00Z"
  }
]
```

#### POST /providers
Create a provider.

**Request:**
```json
{
  "name": "Dr. Smith",
  "service_types": ["cleaning", "filling", "extraction"],
  "working_hours": {
    "monday": {"start": "09:00", "end": "17:00", "available": true},
    "tuesday": {"start": "09:00", "end": "17:00", "available": true},
    "wednesday": {"start": "09:00", "end": "17:00", "available": true},
    "thursday": {"start": "09:00", "end": "17:00", "available": true},
    "friday": {"start": "09:00", "end": "17:00", "available": true},
    "saturday": {"available": false},
    "sunday": {"available": false}
  }
}
```

**Response:** `201 Created` - Provider object

**Required Permission:** `provider:write`

#### PATCH /providers/{provider_id}
Update a provider.

**Request:** Partial provider object

**Response:** Updated provider object

**Required Permission:** `provider:write`

#### DELETE /providers/{provider_id}
Delete a provider.

**Response:** `204 No Content`

**Required Permission:** `provider:delete`

#### GET /providers/{provider_id}/schedule
Get provider's schedule for a date range, including appointments and available slots.

**Query Parameters:**
- `start_date` (required): Start date for schedule (YYYY-MM-DD format)
- `end_date` (required): End date for schedule (YYYY-MM-DD format)

**Response:**
```json
{
  "provider_id": "uuid",
  "provider_name": "Dr. Smith",
  "schedule": [
    {
      "date": "2024-01-05",
      "appointments": [
        {
          "appointment_id": "uuid",
          "time": "10:00:00",
          "patient_name": "Jane Doe",
          "service_type": "cleaning",
          "status": "scheduled"
        }
      ],
      "available_slots": [
        "09:00",
        "11:00",
        "14:00"
      ]
    }
  ]
}
```

**Notes:**
- Available slots are calculated based on provider's working hours minus booked appointments
- Slots are generated in 30-minute intervals
- Only non-cancelled appointments are considered when calculating available slots

**Required Permission:** `provider:read`

---

### Analytics

#### GET /analytics/dashboard
Get dashboard metrics and latest appointments.

**Query Parameters:**
- `period` (optional, default: `"today"`): Time period for metrics. Options: `today`, `yesterday`, `this_month`, `last_month`, `last_3_months`, `last_6_months`, `last_12_months`

**Sample cURL:**
```bash
curl -X GET "https://your-api.com/analytics/dashboard?period=this_month" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Response:**
```json
{
  "metrics": {
    "number_of_calls": {
      "value": 15,
      "percent_change": 25.0
    },
    "number_of_appointments": {
      "value": 8,
      "percent_change": -12.5
    },
    "average_call_duration": {
      "value": 145.32,
      "percent_change": 5.2
    }
  },
  "latest_appointments": [
    {
      "appointment_id": "550e8400-e29b-41d4-a716-446655440000",
      "patient_name": "Jane Doe",
      "provider_name": "Dr. Smith",
      "appointment_date": "2024-01-15",
      "appointment_time": "10:00:00",
      "status": "scheduled",
      "created_at": "2024-01-10T14:30:00"
    },
    {
      "appointment_id": "550e8400-e29b-41d4-a716-446655440001",
      "patient_name": "John Smith",
      "provider_name": "Dr. Johnson",
      "appointment_date": "2024-01-16",
      "appointment_time": "14:30:00",
      "status": "scheduled",
      "created_at": "2024-01-09T09:15:00"
    }
  ]
}
```

**Response Fields:**
- `metrics.number_of_calls`: Call count for the period with percent change from previous period
- `metrics.number_of_appointments`: Appointments created in the period with percent change
- `metrics.average_call_duration`: Average call duration in seconds with percent change
- `latest_appointments`: Up to 5 upcoming active appointments (not cancelled, date >= today)

**Notes:**
- Percent change is calculated by comparing the current period to the equivalent previous period
- Positive percent_change indicates increase, negative indicates decrease
- Response is cached for 5 minutes

**Required Permission:** `appointment:read`

---

### Patients

#### GET /patients
List patients with optional search.

**Query Parameters:**
- `search` (optional): Search by name, email, or phone
- `page` (default: 1)
- `page_size` (default: 20)

**Response:**
```json
{
  "items": [
    {
      "patient_id": "uuid",
      "organization_id": "uuid",
      "full_name": "Jane Doe",
      "date_of_birth": "1990-01-01",
      "phone": "+1234567890",
      "email": "jane@example.com",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 50,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```

#### GET /patients/{patient_id}
Get a specific patient.

**Response:** Patient object

#### GET /patients/{patient_id}/appointments
Get all appointments for a specific patient.

**Response:**
```json
[
  {
    "appointment_id": "uuid",
    "organization_id": "uuid",
    "patient_id": "uuid",
    "provider_id": "uuid",
    "appointment_date": "2024-01-05",
    "appointment_time": "10:00:00",
    "service_type": "cleaning",
    "status": "scheduled",
    "created_at": "2024-01-01T00:00:00Z"
  }
]
```

**Required Permission:** `appointment:read`

#### POST /patients
Create a patient.

**Request:**
```json
{
  "full_name": "Jane Doe",
  "date_of_birth": "1990-01-01",
  "phone": "+1234567890",
  "email": "jane@example.com"
}
```

**Response:** `201 Created` - Patient object

**Required Permission:** `patient:write`

#### PATCH /patients/{patient_id}
Update a patient.

**Request:** Partial patient object

**Response:** Updated patient object

**Required Permission:** `patient:write`

---

### Appointments

#### GET /appointments
List appointments, optionally filtered by date.

**Query Parameters:**
- `date` (optional): Filter by date (YYYY-MM-DD format)

**Response:**
```json
[
  {
    "appointment_id": "uuid",
    "organization_id": "uuid",
    "agent_id": "org-uuid-default",
    "patient_id": "uuid",
    "provider_id": "uuid",
    "appointment_date": "2024-12-25",
    "appointment_time": "10:00:00",
    "service_type": "cleaning",
    "status": "scheduled",
    "created_at": "2024-01-01T00:00:00Z"
  }
]
```

#### GET /appointments/{appointment_id}
Get a specific appointment.

**Response:** Appointment object

#### POST /appointments
Create an appointment. Automatically checks for conflicts.

**Request:**
```json
{
  "patient_id": "uuid",
  "provider_id": "uuid",
  "appointment_date": "2024-12-25",
  "appointment_time": "10:00:00",
  "service_type": "cleaning",
  "agent_id": "org-uuid-default"
}
```

**Response:** `201 Created` - Appointment object

**Errors:**
- `409 Conflict`: Appointment slot already booked

**Required Permission:** `appointment:write`

#### PATCH /appointments/{appointment_id}
Update an appointment.

**Request:** Partial appointment object

**Response:** Updated appointment object

**Errors:**
- `409 Conflict`: If updating date/time/provider causes a conflict

**Required Permission:** `appointment:write`

#### POST /appointments/{appointment_id}/cancel
Cancel an appointment (sets status to "cancelled").

**Response:** Updated appointment object

**Required Permission:** `appointment:cancel`

---

### Knowledge Base

#### GET /knowledge-base
List all knowledge base entries (paginated).

**Query Parameters:**
- `topic` (optional): Filter by topic (case-insensitive substring match)
- `page` (default: 1)
- `page_size` (default: 20)

**Response:**
```json
{
  "items": [
    {
      "id": "uuid",
      "organization_id": "uuid",
      "topic": "Cancellation Policy",
      "content": "Patients must cancel 24 hours in advance...",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 50,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```

**Required Permission:** `kb:read`

#### GET /knowledge-base/search
Search knowledge base entries.

**Query Parameters:**
- `query`: Search query string
- `limit` (default: 10): Maximum results to return

**Response:**
```json
[
  {
    "id": "uuid",
    "organization_id": "uuid",
    "topic": "Cancellation Policy",
    "content": "Patients must cancel 24 hours in advance...",
    "created_at": "2024-01-01T00:00:00Z"
  }
]
```

**Required Permission:** `kb:read`

#### POST /knowledge-base/upload
Create a knowledge base entry.

**Request:**
```json
{
  "topic": "Cancellation Policy",
  "content": "Patients must cancel appointments at least 24 hours in advance..."
}
```

**Response:** `201 Created` - Knowledge base entry object

**Required Permission:** `kb:write`

#### PATCH /knowledge-base/{id}
Update a knowledge base entry.

**Request:**
```json
{
  "topic": "Updated Topic",
  "content": "Updated content..."
}
```

**Response:** Updated knowledge base entry object

**Required Permission:** `kb:write`

#### DELETE /knowledge-base/{id}
Delete a knowledge base entry.

**Response:** `204 No Content`

**Required Permission:** `kb:delete`

---

## Error Handling

### Standard Error Response

All errors follow this format:

```json
{
  "detail": "Error message describing what went wrong"
}
```

### HTTP Status Codes

- `200 OK`: Successful GET/PATCH request
- `201 Created`: Successful POST request
- `204 No Content`: Successful DELETE request
- `400 Bad Request`: Invalid request data
- `401 Unauthorized`: Missing or invalid authentication token
- `403 Forbidden`: Insufficient permissions
- `404 Not Found`: Resource not found
- `409 Conflict`: Resource conflict (e.g., appointment slot already booked)
- `500 Internal Server Error`: Server error

### Common Error Scenarios

#### 401 Unauthorized
```json
{
  "detail": "Invalid token: missing user ID"
}
```
**Action:** Refresh token or redirect to login

#### 403 Forbidden
```json
{
  "detail": "Insufficient permissions. Required: ['agent:write']"
}
```
**Action:** Check user's role and required permissions

#### 404 Not Found
```json
{
  "detail": "User does not belong to an organization"
}
```
**Action:** User needs to onboard organization first

```json
{
  "detail": "Profile not found. Please create your profile first by calling POST /users/profile"
}
```
**Action:** User needs to create their profile first by calling `POST /users/profile`

#### 409 Conflict
```json
{
  "detail": "Appointment slot already booked"
}
```
**Action:** Show error to user, suggest alternative times

### Error Handling Example

```typescript
async function createAppointment(data: AppointmentCreate, token: string) {
  try {
    const response = await fetch('http://localhost:8000/appointments', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json();
      
      if (response.status === 409) {
        throw new AppointmentConflictError(error.detail);
      } else if (response.status === 401) {
        throw new AuthenticationError('Please log in again');
      } else if (response.status === 403) {
        throw new PermissionError(error.detail);
      } else {
        throw new Error(error.detail || 'Failed to create appointment');
      }
    }

    return await response.json();
  } catch (error) {
    // Handle error
    console.error('Failed to create appointment:', error);
    throw error;
  }
}
```

## Data Models

### Organization
```typescript
interface Organization {
  organization_id: string;  // UUID
  name: string;
  timezone: string;
  created_at: string;  // ISO 8601 datetime
}
```

### User Profile
```typescript
interface UserProfile {
  id: string;  // UUID
  organization_id: string | null;  // UUID
  full_name: string | null;
  role: 'owner' | 'dentist' | 'receptionist';
  email: string | null;  // Fetched from Supabase Auth
  avatar_url: string | null;
  created_at: string;  // ISO 8601 datetime
}
```

### Agent
```typescript
interface Agent {
  agent_id: string;
  organization_id: string;  // UUID
  agent_name: string;
  office_name: string;
  system_prompt: string;
  first_message: string;
  voice_id: string | null;
  created_at: string;  // ISO 8601 datetime
}
```

### Provider
```typescript
interface Provider {
  provider_id: string;  // UUID
  organization_id: string;  // UUID
  name: string;
  service_types: string[];
  working_hours: {
    [day: string]: {
      start?: string;  // HH:MM format
      end?: string;    // HH:MM format
      available: boolean;
    };
  };
  created_at: string;  // ISO 8601 datetime
}
```

### Patient
```typescript
interface Patient {
  patient_id: string;  // UUID
  organization_id: string;  // UUID
  full_name: string;
  date_of_birth: string;  // YYYY-MM-DD
  phone: string | null;
  email: string | null;
  created_at: string;  // ISO 8601 datetime
}
```

### Appointment
```typescript
interface Appointment {
  appointment_id: string;  // UUID
  organization_id: string;  // UUID
  agent_id: string | null;
  patient_id: string;  // UUID
  provider_id: string;  // UUID
  appointment_date: string;  // YYYY-MM-DD
  appointment_time: string;  // HH:MM:SS
  service_type: string;
  status: 'scheduled' | 'cancelled' | 'completed';
  created_at: string;  // ISO 8601 datetime
}
```

### Knowledge Base Entry
```typescript
interface KnowledgeBaseEntry {
  id: string;  // UUID
  organization_id: string;  // UUID
  topic: string | null;
  content: string;
  created_at: string;  // ISO 8601 datetime
}
```

### Dashboard Analytics
```typescript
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
  timestamp: string;  // ISO 8601 datetime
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
```

### Provider Schedule
```typescript
interface AppointmentSlot {
  appointment_id: string;  // UUID
  time: string;  // HH:MM:SS format
  patient_name: string;
  service_type: string;
  status: string;
}

interface DaySchedule {
  date: string;  // YYYY-MM-DD
  appointments: AppointmentSlot[];
  available_slots: string[];  // Array of time strings (HH:MM format)
}

interface ProviderScheduleResponse {
  provider_id: string;  // UUID
  provider_name: string;
  schedule: DaySchedule[];
}
```

### Paginated Response
```typescript
interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
```

## Multi-tenancy & Permissions

### Tenant Isolation

- All data is automatically scoped to the authenticated user's organization
- You **never** need to pass `organization_id` in requests (it's derived from the token)
- The API enforces tenant isolation on every request

### Roles & Permissions

#### Roles
- **owner**: Full access to all features
- **dentist**: Can manage patients, appointments, read providers/agents/kb
- **receptionist**: Can manage patients, appointments, read providers/agents/kb

#### Permission-Based Access

Endpoints require specific permissions. If a user's role doesn't have the required permission, they'll receive a `403 Forbidden` response.

**Common Permissions:**
- `org:read`, `org:update`
- `user:list`, `user:invite`, `user:role:update`
- `agent:read`, `agent:write`
- `provider:read`, `provider:write`, `provider:delete`
- `patient:read`, `patient:write`
- `appointment:read`, `appointment:write`, `appointment:cancel`
- `kb:read`, `kb:write`, `kb:delete`

### Checking Permissions Client-Side

While the API enforces permissions server-side, you can check permissions client-side to show/hide UI elements:

```typescript
// Example permission check helper
function hasPermission(userRole: string, permission: string): boolean {
  const rolePermissions: Record<string, string[]> = {
    owner: ['*'],  // All permissions
    dentist: [
      'org:read',
      'agent:read',
      'provider:read',
      'provider:write',
      'patient:read',
      'patient:write',
      'appointment:read',
      'appointment:write',
      'appointment:cancel',
      'kb:read',
    ],
    receptionist: [
      'org:read',
      'agent:read',
      'provider:read',
      'provider:write',
      'patient:read',
      'patient:write',
      'appointment:read',
      'appointment:write',
      'appointment:cancel',
      'kb:read',
    ],
  };

  const permissions = rolePermissions[userRole] || [];
  return permissions.includes('*') || permissions.includes(permission);
}
```

## Common Patterns

### 1. User Onboarding Flow

```typescript
// Step 1: Create user profile (optional, can be done before onboarding)
async function createProfile(token: string, fullName?: string) {
  const response = await fetch('http://localhost:8000/users/profile', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ full_name: fullName }),
  });
  
  if (!response.ok) {
    throw new Error('Failed to create profile');
  }
  
  return await response.json();
}

// Step 2: Onboard organization (creates org, updates profile, creates default agent)
async function onboardOrganization(token: string, orgName: string, timezone: string, fullName?: string) {
  const response = await fetch('http://localhost:8000/org/onboard', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      name: orgName,
      timezone: timezone,
      full_name: fullName,
    }),
  });
  
  if (!response.ok) {
    throw new Error('Failed to onboard organization');
  }
  
  return await response.json();
}
```

### 2. Fetching Current User Info

```typescript
async function getCurrentUser(token: string) {
  const response = await fetch('http://localhost:8000/me', {
    headers: { 'Authorization': `Bearer ${token}` },
  });
  
  if (response.status === 404) {
    // Profile doesn't exist - create it first
    throw new Error('Profile not found. Please create your profile first.');
  }
  
  if (!response.ok) {
    throw new Error('Failed to fetch user');
  }
  
  return await response.json();
}
```

### 3. Handling Pagination

```typescript
async function fetchPatients(token: string, page: number = 1, search?: string) {
  const params = new URLSearchParams({
    page: page.toString(),
    page_size: '20',
  });
  
  if (search) {
    params.append('search', search);
  }
  
  const response = await fetch(
    `http://localhost:8000/patients?${params}`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
    }
  );
  
  return await response.json();
}
```

### 4. Creating Resources

```typescript
async function createPatient(token: string, patientData: PatientCreate) {
  const response = await fetch('http://localhost:8000/patients', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(patientData),
  });
  
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail);
  }
  
  return await response.json();
}
```

### 5. Updating Resources

```typescript
async function updatePatient(
  token: string,
  patientId: string,
  updates: Partial<Patient>
) {
  const response = await fetch(`http://localhost:8000/patients/${patientId}`, {
    method: 'PATCH',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(updates),
  });
  
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail);
  }
  
  return await response.json();
}
```

### 6. Handling Conflicts

```typescript
async function createAppointment(token: string, appointmentData: AppointmentCreate) {
  try {
    const response = await fetch('http://localhost:8000/appointments', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(appointmentData),
    });
    
    if (response.status === 409) {
      // Handle conflict - show error message
      const error = await response.json();
      alert(`Conflict: ${error.detail}`);
      return null;
    }
    
    if (!response.ok) {
      throw new Error('Failed to create appointment');
    }
    
    return await response.json();
  } catch (error) {
    console.error('Error creating appointment:', error);
    throw error;
  }
}
```

## Examples

### Complete Example: Appointment Booking Flow

```typescript
// 1. Fetch available providers
async function getProviders(token: string) {
  const response = await fetch('http://localhost:8000/providers', {
    headers: { 'Authorization': `Bearer ${token}` },
  });
  return await response.json();
}

// 2. Check available slots for a provider on a date
async function getAppointmentsForDate(token: string, date: string) {
  const response = await fetch(
    `http://localhost:8000/appointments?date=${date}`,
    {
      headers: { 'Authorization': `Bearer ${token}` },
    }
  );
  return await response.json();
}

// 3. Create appointment
async function bookAppointment(
  token: string,
  patientId: string,
  providerId: string,
  date: string,
  time: string
) {
  const response = await fetch('http://localhost:8000/appointments', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      patient_id: patientId,
      provider_id: providerId,
      appointment_date: date,
      appointment_time: time,
      service_type: 'cleaning',
    }),
  });
  
  if (response.status === 409) {
    throw new Error('This time slot is already booked');
  }
  
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail);
  }
  
  return await response.json();
}

// Usage
const token = 'your-access-token';
const providers = await getProviders(token);
const appointments = await getAppointmentsForDate(token, '2024-12-25');
const newAppointment = await bookAppointment(
  token,
  'patient-uuid',
  'provider-uuid',
  '2024-12-25',
  '10:00:00'
);
```

### Example: React Hook for API Calls

```typescript
import { useState, useEffect } from 'react';

function useApi<T>(url: string, token: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }

    async function fetchData() {
      try {
        setLoading(true);
        const response = await fetch(url, {
          headers: { 'Authorization': `Bearer ${token}` },
        });

        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.detail || 'Request failed');
        }

        const result = await response.json();
        setData(result);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
        setData(null);
      } finally {
        setLoading(false);
      }
    }

    fetchData();
  }, [url, token]);

  return { data, loading, error };
}

// Usage
function PatientsList({ token }: { token: string }) {
  const { data, loading, error } = useApi<PaginatedResponse<Patient>>(
    'http://localhost:8000/patients?page=1&page_size=20',
    token
  );

  if (loading) return <div>Loading...</div>;
  if (error) return <div>Error: {error}</div>;
  if (!data) return null;

  return (
    <div>
      {data.items.map(patient => (
        <div key={patient.patient_id}>{patient.full_name}</div>
      ))}
    </div>
  );
}
```

## Best Practices

1. **Always include Authorization header** on authenticated requests
2. **Handle 401 errors** by refreshing token or redirecting to login
3. **Check permissions client-side** to show/hide UI elements (but trust server-side enforcement)
4. **Use pagination** for list endpoints to avoid loading too much data
5. **Handle conflicts gracefully** (especially for appointments)
6. **Validate data client-side** before sending to API
7. **Use TypeScript types** for type safety
8. **Cache user info** (`/me` endpoint) to avoid repeated requests
9. **Handle loading and error states** in your UI
10. **Use consistent error handling** across your application

## Support

For API issues or questions:
- Check the Swagger docs at `/docs`
- Review error messages for specific guidance
- Ensure your Supabase schema matches the expected structure
- Verify RLS policies are configured correctly

---

**Last Updated:** 2024-12-30
**API Version:** 1.2.0

## Changelog

### Version 1.2.0 (2024-12-30)
- Added `GET /analytics/dashboard` endpoint for dashboard metrics and activity feed
- Added `GET /knowledge-base` endpoint to list all knowledge base entries (paginated)
- Added `PATCH /knowledge-base/{id}` endpoint to update knowledge base entries
- Added `GET /patients/{patient_id}/appointments` endpoint to get patient appointment history
- Added `GET /providers/{provider_id}/schedule` endpoint to get provider schedule with available slots

### Version 1.1.0 (2024-12-30)
- Added `POST /auth/login` endpoint for backend authentication
- Added `POST /users/profile` endpoint for profile creation/updates
- Updated `POST /org/onboard` to:
  - Accept `full_name` parameter
  - Automatically create/update user profile
  - Automatically create default agent
  - Fetch email from Supabase Auth
- Updated `GET /users` to include email in response
- Updated `GET /me` to handle missing profiles gracefully
- Added `email` field to User Profile data model

