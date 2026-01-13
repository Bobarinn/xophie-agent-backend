# Input Validation Guide

This document provides a comprehensive guide to the input validation system implemented in the dental application backend. Use this as a reference for implementing consistent validation on the frontend.

## Table of Contents

1. [Overview](#overview)
2. [Validation Architecture](#validation-architecture)
3. [Field Limits Reference](#field-limits-reference)
4. [Validation Rules by Entity](#validation-rules-by-entity)
5. [Error Response Format](#error-response-format)
6. [Frontend Implementation Guide](#frontend-implementation-guide)
7. [Best Practices](#best-practices)

---

## Overview

The backend uses a centralized validation system built on Pydantic v2. All input validation is:

- **Centralized**: Constants and validators are in dedicated utility files
- **Consistent**: Same rules apply across create/update operations
- **Secure**: Prevents XSS, SQL injection, and malformed data
- **Informative**: Returns clear error messages for invalid input

### Key Files

| File | Purpose |
|------|---------|
| `app/utils/validation_constants.py` | All field limits, regex patterns, error messages |
| `app/utils/validators.py` | Reusable validation functions and custom types |
| `app/schemas/*.py` | Entity-specific Pydantic models with validation |

---

## Validation Architecture

### Sanitization (Applied Automatically)

All string inputs are automatically:

1. **Trimmed**: Leading/trailing whitespace removed
2. **Normalized**: Multiple consecutive spaces collapsed to single space
3. **Checked for HTML**: HTML tags are rejected (XSS prevention)

### Validation Layers

```
Frontend Validation (optional, for UX)
         ↓
API Request Received
         ↓
Pydantic Schema Validation (automatic)
         ↓
Custom Field Validators (if defined)
         ↓
Business Logic Validation (in router)
         ↓
Database Constraints (final safety net)
```

---

## Field Limits Reference

### General String Limits

| Type | Min | Max | Description |
|------|-----|-----|-------------|
| Name | 1 | 100 | Names of entities (agents, offices, etc.) |
| Full Name | 2 | 100 | Person names |
| Description | 0 | 500 | Short descriptions |
| Content | 1 | 10,000 | General content text |
| Document | - | 1,000,000 | Large text documents (1MB) |

### Entity-Specific Limits

#### Agent

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| agent_name | string | 1 | 100 | No (default: "Assistant") | Display name |
| office_name | string | 1 | 100 | No (default: "Dental Office") | Office display name |
| system_prompt | string | 10 | 500 | Yes | **Token-critical** - keep concise! |
| first_message | string | 5 | 200 | Yes | Initial greeting |
| voice_id | string | - | 100 | No | TTS voice identifier |

#### Organization

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| name | string | 2 | 100 | Yes | Organization name |
| timezone | string | - | 50 | No (default: "UTC") | IANA format (e.g., "America/New_York") |
| transfer_number | string | - | 20 | No | E.164 format (e.g., "+14155551234") |
| logo_url | string | - | - | No | URL to logo image |
| full_name | string | 2 | 100 | No | Owner's name (on create) |

#### Patient

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| full_name | string | 2 | 100 | Yes | Patient's full name |
| date_of_birth | date | - | - | Yes | YYYY-MM-DD format, must be in past |
| phone | string | 10 | 20 | No | Flexible format accepted |
| email | string | - | 254 | No | Valid email format |

#### Provider

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| name | string | 2 | 100 | Yes | Provider's name |
| service_types | array | 1 | 20 items | Yes | Each item max 50 chars |
| working_hours | object | - | - | Yes | Day-keyed object with start/end times |

#### Appointment

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| patient_id | UUID | - | - | Yes | Valid UUID |
| provider_id | UUID | - | - | Yes | Valid UUID |
| appointment_date | date | - | - | Yes | YYYY-MM-DD format |
| appointment_time | time | - | - | Yes | HH:MM or HH:MM:SS format |
| service_type | string | 1 | 100 | No (default: "general") | Lowercased |
| status | string | - | - | No | One of allowed values |
| agent_id | string | - | - | No | If booked by agent |

#### User/Profile

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| full_name | string | 2 | 100 | No | User's full name |
| email | string | - | 254 | Required for invite | Valid email format |
| role | string | - | - | Required for invite | One of: owner, admin, receptionist |
| avatar_url | string | - | - | No | URL to avatar image |

#### Knowledge Base

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| topic | string | 1 | 200 | No | Category/topic |
| content | string | 10 | 50,000 | Yes (for text entry) | Knowledge content |
| query | string | 2 | 1,000 | Yes (for search) | Search query |

#### Call

| Field | Type | Min | Max | Required | Notes |
|-------|------|-----|-----|----------|-------|
| agent_id | string | - | - | Yes | Agent identifier |
| room_name | string | - | 200 | Yes | LiveKit room name |
| from_phone | string | - | 20 | Yes | Caller phone |
| to_phone | string | - | 20 | Yes | Called phone |
| sip_call_id | string | - | 200 | No | SIP tracking ID |
| status | string | - | - | No | One of allowed values |

### Pagination Limits

| Parameter | Min | Max | Default |
|-----------|-----|-----|---------|
| page | 1 | - | 1 |
| page_size/limit | 1 | 100 | 20 |

### File Upload Limits

| Type | Max Size |
|------|----------|
| Logo | 10 MB |
| Avatar | 10 MB |
| Document (KB) | 10 MB |

---

## Validation Rules by Entity

### Phone Number Formats

#### E.164 Format (Required for transfer_number)

```
Pattern: ^\+[1-9]\d{1,14}$
Examples: +14155551234, +442071234567
```

#### Flexible Format (Accepted for patient phone)

```
Accepted: (415) 555-1234, 415-555-1234, 4155551234, +1-415-555-1234
Normalized to: +14155551234 or 4155551234
```

### Email Format

```
Pattern: ^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$
Max Length: 254 characters
Always lowercased
```

### Date/Time Formats

```
Date: YYYY-MM-DD (ISO 8601)
Time: HH:MM or HH:MM:SS
DateTime: ISO 8601 with timezone (e.g., 2024-12-15T10:30:00Z)
```

### Timezone Format

```
Pattern: ^[A-Za-z]+(/[A-Za-z_]+)*$
Examples: UTC, America/New_York, Europe/London
```

### Allowed Enum Values

#### User Roles
```javascript
["owner", "admin", "receptionist"]
```

#### Appointment Status
```javascript
["scheduled", "confirmed", "completed", "cancelled", "no_show"]
```

#### Call Status
```javascript
["in_progress", "completed", "failed", "missed"]
```

#### KB Document Type
```javascript
["file", "text"]
```

#### KB Query Expansion Method
```javascript
["multi_query", "hyde"]
```

---

## Error Response Format

When validation fails, the API returns a 422 Unprocessable Entity response:

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "field_name"],
      "msg": "Human-readable error message",
      "input": "the-invalid-value"
    }
  ]
}
```

### Example Error Response

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "system_prompt"],
      "msg": "system_prompt must be at least 10 characters (got 5)",
      "input": "Hello"
    },
    {
      "type": "value_error",
      "loc": ["body", "transfer_number"],
      "msg": "Invalid phone number. Use E.164 format (e.g., +1234567890)",
      "input": "555-1234"
    }
  ]
}
```

---

## Frontend Implementation Guide

### TypeScript Type Definitions

```typescript
// Field limit constants (mirror backend)
export const FieldLimits = {
  // Agent
  AGENT_NAME_MIN: 1,
  AGENT_NAME_MAX: 100,
  OFFICE_NAME_MIN: 1,
  OFFICE_NAME_MAX: 100,
  SYSTEM_PROMPT_MIN: 10,
  SYSTEM_PROMPT_MAX: 500,
  FIRST_MESSAGE_MIN: 5,
  FIRST_MESSAGE_MAX: 200,
  VOICE_ID_MAX: 100,

  // Organization
  ORG_NAME_MIN: 2,
  ORG_NAME_MAX: 100,
  TIMEZONE_MAX: 50,
  TRANSFER_NUMBER_MAX: 20,

  // User/Profile
  FULL_NAME_MIN: 2,
  FULL_NAME_MAX: 100,
  EMAIL_MAX: 254,

  // Patient
  PATIENT_NAME_MIN: 2,
  PATIENT_NAME_MAX: 100,
  PHONE_MIN: 10,
  PHONE_MAX: 20,

  // Provider
  PROVIDER_NAME_MIN: 2,
  PROVIDER_NAME_MAX: 100,
  SERVICE_TYPE_MAX: 50,
  SERVICE_TYPES_MAX_COUNT: 20,

  // Appointment
  SERVICE_TYPE_MIN: 1,
  APPOINTMENT_SERVICE_TYPE_MAX: 100,

  // Knowledge Base
  KB_TOPIC_MIN: 1,
  KB_TOPIC_MAX: 200,
  KB_CONTENT_MIN: 10,
  KB_CONTENT_MAX: 50000,
  KB_SEARCH_QUERY_MIN: 2,
  KB_SEARCH_QUERY_MAX: 1000,

  // Pagination
  PAGE_MIN: 1,
  PAGE_SIZE_MIN: 1,
  PAGE_SIZE_MAX: 100,
  PAGE_SIZE_DEFAULT: 20,

  // File uploads (bytes)
  LOGO_MAX_SIZE: 10 * 1024 * 1024,
  AVATAR_MAX_SIZE: 10 * 1024 * 1024,
  DOCUMENT_MAX_SIZE: 10 * 1024 * 1024,
} as const;

// Regex patterns
export const Patterns = {
  EMAIL: /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/i,
  PHONE_E164: /^\+[1-9]\d{1,14}$/,
  PHONE_FLEXIBLE: /^[\+]?[(]?[0-9]{1,3}[)]?[-\s\.]?[(]?[0-9]{1,4}[)]?[-\s\.]?[0-9]{1,4}[-\s\.]?[0-9]{1,9}$/,
  TIMEZONE: /^[A-Za-z]+(?:\/[A-Za-z_]+)*$/,
  DATE_ISO: /^\d{4}-\d{2}-\d{2}$/,
  TIME_ISO: /^\d{2}:\d{2}(?::\d{2})?$/,
  SAFE_STRING: /^[^<>]*$/, // No HTML tags
};

// Allowed values
export const AllowedValues = {
  USER_ROLES: ['owner', 'admin', 'receptionist'] as const,
  APPOINTMENT_STATUSES: ['scheduled', 'confirmed', 'completed', 'cancelled', 'no_show'] as const,
  CALL_STATUSES: ['in_progress', 'completed', 'failed', 'missed'] as const,
  KB_DOCUMENT_TYPES: ['file', 'text'] as const,
  QUERY_EXPANSION_METHODS: ['multi_query', 'hyde'] as const,
};
```

### Validation Helper Functions

```typescript
// Sanitize string (trim and normalize whitespace)
export function sanitizeString(value: string | null | undefined): string {
  if (value == null) return '';
  return value.trim().replace(/\s+/g, ' ');
}

// Validate required field
export function validateRequired(value: string | null | undefined, fieldName: string): string {
  const sanitized = sanitizeString(value);
  if (!sanitized) {
    throw new Error(`${fieldName} is required`);
  }
  return sanitized;
}

// Validate string length
export function validateLength(
  value: string,
  minLength: number,
  maxLength: number,
  fieldName: string
): string {
  if (value.length < minLength) {
    throw new Error(`${fieldName} must be at least ${minLength} characters`);
  }
  if (value.length > maxLength) {
    throw new Error(`${fieldName} must be no more than ${maxLength} characters`);
  }
  return value;
}

// Validate email
export function validateEmail(value: string): string {
  const sanitized = sanitizeString(value).toLowerCase();
  if (!Patterns.EMAIL.test(sanitized)) {
    throw new Error('Invalid email address format');
  }
  if (sanitized.length > FieldLimits.EMAIL_MAX) {
    throw new Error(`Email must be no more than ${FieldLimits.EMAIL_MAX} characters`);
  }
  return sanitized;
}

// Validate phone (E.164)
export function validatePhoneE164(value: string): string {
  const sanitized = sanitizeString(value).replace(/[\s\-\.\(\)]/g, '');
  if (!Patterns.PHONE_E164.test(sanitized)) {
    throw new Error('Invalid phone number. Use E.164 format (e.g., +1234567890)');
  }
  return sanitized;
}

// Validate phone (flexible)
export function validatePhoneFlexible(value: string): string {
  const sanitized = sanitizeString(value).replace(/[\s\-\.\(\)]/g, '');
  if (!/^\+?\d{10,15}$/.test(sanitized)) {
    throw new Error('Invalid phone number format');
  }
  return sanitized;
}

// Check for HTML tags (security)
export function containsHtml(value: string): boolean {
  return /<[^>]+>/.test(value);
}

// Validate no HTML
export function validateNoHtml(value: string, fieldName: string): string {
  if (containsHtml(value)) {
    throw new Error(`${fieldName} must not contain HTML tags`);
  }
  return value;
}

// Validate date is not in future
export function validateDateNotFuture(value: Date, fieldName: string): Date {
  if (value > new Date()) {
    throw new Error(`${fieldName} cannot be in the future`);
  }
  return value;
}

// Validate allowed values (enum)
export function validateAllowedValue<T extends string>(
  value: T,
  allowed: readonly T[],
  fieldName: string
): T {
  if (!allowed.includes(value)) {
    throw new Error(`${fieldName} must be one of: ${allowed.join(', ')}`);
  }
  return value;
}
```

### React Form Validation Example

```tsx
import { useState } from 'react';
import { FieldLimits, validateEmail, validateLength, validateNoHtml, sanitizeString } from './validation';

interface AgentFormData {
  agent_name: string;
  office_name: string;
  system_prompt: string;
  first_message: string;
  voice_id: string;
}

interface FormErrors {
  agent_name?: string;
  office_name?: string;
  system_prompt?: string;
  first_message?: string;
  voice_id?: string;
}

function AgentForm() {
  const [formData, setFormData] = useState<AgentFormData>({
    agent_name: 'Assistant',
    office_name: 'Dental Office',
    system_prompt: '',
    first_message: '',
    voice_id: '',
  });
  const [errors, setErrors] = useState<FormErrors>({});

  const validateForm = (): boolean => {
    const newErrors: FormErrors = {};

    // Agent name
    try {
      const name = sanitizeString(formData.agent_name);
      validateNoHtml(name, 'Agent name');
      validateLength(name, FieldLimits.AGENT_NAME_MIN, FieldLimits.AGENT_NAME_MAX, 'Agent name');
    } catch (e) {
      newErrors.agent_name = (e as Error).message;
    }

    // Office name
    try {
      const office = sanitizeString(formData.office_name);
      validateNoHtml(office, 'Office name');
      validateLength(office, FieldLimits.OFFICE_NAME_MIN, FieldLimits.OFFICE_NAME_MAX, 'Office name');
    } catch (e) {
      newErrors.office_name = (e as Error).message;
    }

    // System prompt (required, with character counter)
    try {
      const prompt = sanitizeString(formData.system_prompt);
      if (!prompt) {
        throw new Error('System prompt is required');
      }
      validateNoHtml(prompt, 'System prompt');
      validateLength(prompt, FieldLimits.SYSTEM_PROMPT_MIN, FieldLimits.SYSTEM_PROMPT_MAX, 'System prompt');
    } catch (e) {
      newErrors.system_prompt = (e as Error).message;
    }

    // First message (required)
    try {
      const msg = sanitizeString(formData.first_message);
      if (!msg) {
        throw new Error('First message is required');
      }
      validateLength(msg, FieldLimits.FIRST_MESSAGE_MIN, FieldLimits.FIRST_MESSAGE_MAX, 'First message');
    } catch (e) {
      newErrors.first_message = (e as Error).message;
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;

    // Sanitize before sending
    const payload = {
      agent_name: sanitizeString(formData.agent_name),
      office_name: sanitizeString(formData.office_name),
      system_prompt: sanitizeString(formData.system_prompt),
      first_message: sanitizeString(formData.first_message),
      voice_id: sanitizeString(formData.voice_id) || undefined,
    };

    try {
      const response = await fetch('/api/agents', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorData = await response.json();
        // Handle backend validation errors
        if (errorData.detail && Array.isArray(errorData.detail)) {
          const backendErrors: FormErrors = {};
          for (const err of errorData.detail) {
            const field = err.loc[err.loc.length - 1] as keyof FormErrors;
            backendErrors[field] = err.msg;
          }
          setErrors(backendErrors);
        }
        return;
      }

      // Success
    } catch (error) {
      console.error('Request failed:', error);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      {/* Agent Name */}
      <div>
        <label>Agent Name</label>
        <input
          type="text"
          value={formData.agent_name}
          onChange={(e) => setFormData({ ...formData, agent_name: e.target.value })}
          maxLength={FieldLimits.AGENT_NAME_MAX}
        />
        {errors.agent_name && <span className="error">{errors.agent_name}</span>}
      </div>

      {/* System Prompt with character counter */}
      <div>
        <label>
          System Prompt
          <span className="counter">
            {formData.system_prompt.length}/{FieldLimits.SYSTEM_PROMPT_MAX}
          </span>
        </label>
        <textarea
          value={formData.system_prompt}
          onChange={(e) => setFormData({ ...formData, system_prompt: e.target.value })}
          maxLength={FieldLimits.SYSTEM_PROMPT_MAX}
          rows={4}
        />
        {errors.system_prompt && <span className="error">{errors.system_prompt}</span>}
        <p className="hint">Keep it concise (~2 paragraphs max) to reduce LLM token usage</p>
      </div>

      {/* First Message */}
      <div>
        <label>
          First Message
          <span className="counter">
            {formData.first_message.length}/{FieldLimits.FIRST_MESSAGE_MAX}
          </span>
        </label>
        <input
          type="text"
          value={formData.first_message}
          onChange={(e) => setFormData({ ...formData, first_message: e.target.value })}
          maxLength={FieldLimits.FIRST_MESSAGE_MAX}
        />
        {errors.first_message && <span className="error">{errors.first_message}</span>}
      </div>

      <button type="submit">Create Agent</button>
    </form>
  );
}
```

### Zod Schema Example (Alternative)

```typescript
import { z } from 'zod';
import { FieldLimits, Patterns } from './validation';

export const agentCreateSchema = z.object({
  agent_name: z
    .string()
    .trim()
    .min(FieldLimits.AGENT_NAME_MIN, 'Agent name is required')
    .max(FieldLimits.AGENT_NAME_MAX, `Max ${FieldLimits.AGENT_NAME_MAX} characters`)
    .refine((val) => !/<[^>]+>/.test(val), 'HTML tags not allowed'),
  
  office_name: z
    .string()
    .trim()
    .min(FieldLimits.OFFICE_NAME_MIN)
    .max(FieldLimits.OFFICE_NAME_MAX),
  
  system_prompt: z
    .string()
    .trim()
    .min(FieldLimits.SYSTEM_PROMPT_MIN, `Min ${FieldLimits.SYSTEM_PROMPT_MIN} characters`)
    .max(FieldLimits.SYSTEM_PROMPT_MAX, `Max ${FieldLimits.SYSTEM_PROMPT_MAX} characters for token efficiency`)
    .refine((val) => !/<[^>]+>/.test(val), 'HTML tags not allowed'),
  
  first_message: z
    .string()
    .trim()
    .min(FieldLimits.FIRST_MESSAGE_MIN)
    .max(FieldLimits.FIRST_MESSAGE_MAX),
  
  voice_id: z
    .string()
    .trim()
    .max(FieldLimits.VOICE_ID_MAX)
    .optional()
    .nullable(),
});

export const patientCreateSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(FieldLimits.PATIENT_NAME_MIN)
    .max(FieldLimits.PATIENT_NAME_MAX)
    .refine((val) => !/<[^>]+>/.test(val), 'HTML tags not allowed'),
  
  date_of_birth: z
    .string()
    .regex(Patterns.DATE_ISO, 'Use YYYY-MM-DD format')
    .refine((val) => new Date(val) <= new Date(), 'Cannot be in the future')
    .refine((val) => new Date(val).getFullYear() >= 1900, 'Must be after 1900'),
  
  phone: z
    .string()
    .trim()
    .min(FieldLimits.PHONE_MIN)
    .max(FieldLimits.PHONE_MAX)
    .optional()
    .nullable(),
  
  email: z
    .string()
    .email('Invalid email format')
    .max(FieldLimits.EMAIL_MAX)
    .transform((val) => val.toLowerCase())
    .optional()
    .nullable(),
});

export const organizationUpdateSchema = z.object({
  name: z
    .string()
    .trim()
    .min(FieldLimits.ORG_NAME_MIN)
    .max(FieldLimits.ORG_NAME_MAX)
    .optional(),
  
  timezone: z
    .string()
    .regex(Patterns.TIMEZONE, 'Invalid timezone format (use IANA format)')
    .max(FieldLimits.TIMEZONE_MAX)
    .optional(),
  
  transfer_number: z
    .string()
    .regex(Patterns.PHONE_E164, 'Use E.164 format (e.g., +1234567890)')
    .max(FieldLimits.TRANSFER_NUMBER_MAX)
    .optional()
    .nullable(),
});

// Usage
try {
  const validData = agentCreateSchema.parse(formData);
  // Submit to API
} catch (error) {
  if (error instanceof z.ZodError) {
    const fieldErrors = error.flatten().fieldErrors;
    // Display errors
  }
}
```

---

## Best Practices

### Frontend

1. **Always validate before submit** - Don't rely solely on backend validation
2. **Show character counters** - Especially for limited fields like system_prompt
3. **Trim input before validation** - Use `sanitizeString()` helper
4. **Display helpful error messages** - Match backend message format
5. **Use `maxLength` on inputs** - Prevent typing beyond limits
6. **Debounce validation** - For real-time validation UX

### Backend

1. **Never trust client input** - Always validate server-side
2. **Use centralized constants** - Import from `validation_constants.py`
3. **Sanitize all strings** - Strip whitespace, check for HTML
4. **Return descriptive errors** - Include field name and limit info
5. **Validate business logic** - Date ranges, enum values, etc.

### Security

1. **No HTML in user input** - Prevents XSS attacks
2. **Validate file types and sizes** - Prevent malicious uploads
3. **Use parameterized queries** - Supabase handles this automatically
4. **Validate UUIDs** - Prevents SQL injection via IDs

---

## Quick Reference Card

### Create Operations - Required Fields

| Entity | Required Fields |
|--------|----------------|
| Agent | system_prompt, first_message |
| Organization | name |
| Patient | full_name, date_of_birth |
| Provider | name, service_types, working_hours |
| Appointment | patient_id, provider_id, appointment_date, appointment_time |
| User Invite | email, role |
| KB Text Entry | content |
| Call | agent_id, livekit_room_name, from_phone, to_phone |

### Update Operations

All fields are optional in update operations. Only provided fields are validated and updated.

### Common Validation Patterns

```typescript
// Required string field
const value = sanitizeString(input);
if (!value) throw new Error('Field is required');
validateLength(value, MIN, MAX, 'Field name');
validateNoHtml(value, 'Field name');

// Optional string field
const value = sanitizeString(input);
if (value) {
  validateLength(value, MIN, MAX, 'Field name');
}

// Email field
const email = sanitizeString(input).toLowerCase();
if (email && !Patterns.EMAIL.test(email)) {
  throw new Error('Invalid email format');
}

// Phone field (E.164)
const phone = sanitizeString(input).replace(/[\s\-\.\(\)]/g, '');
if (phone && !Patterns.PHONE_E164.test(phone)) {
  throw new Error('Use E.164 format');
}

// Date field
const date = new Date(input);
if (isNaN(date.getTime())) {
  throw new Error('Invalid date format');
}
```

---

## Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2024-01-11 | Initial validation system implementation |

