# Patient Appointment Verification Guide

This document explains how patients can securely view their appointment details via email verification.

---

## Overview

When a patient receives an appointment confirmation email, they get a link like:
```
https://app.xophie.ai/appointments/{appointment_id}
```

This link does **NOT** require login. Instead, when the page loads:
1. Frontend requests a verification code to be sent to the patient's email
2. Patient enters the 6-digit code from their email
3. On verification, appointment details are displayed

This approach:
- ✅ Links never expire (no token in URL)
- ✅ Secure (requires email access to view)
- ✅ Simple UX for patients (no login required)

---

## API Endpoints

### 1. Request Verification Code

**POST** `/appointments/{appointment_id}/request-verification`

Sends a 6-digit verification code to the patient's email.

#### Request
```bash
curl -X POST https://api.xophie.ai/appointments/{appointment_id}/request-verification
```

No request body required.

#### Response (Success)
```json
{
  "success": true,
  "message": "Verification code sent to your email",
  "masked_email": "j***n@g***.com",
  "expires_in_minutes": 10
}
```

#### Response (Error)
```json
{
  "detail": "Patient has no email on file. Please contact the office."
}
```

#### Possible Errors
| Status | Detail |
|--------|--------|
| 404 | Appointment not found |
| 400 | Appointment has no associated patient |
| 400 | Patient has no email on file |
| 503 | Email service is not configured |
| 500 | Failed to send verification code |

---

### 2. Verify Code & Get Appointment

**POST** `/appointments/{appointment_id}/verify-code`

Verifies the code and returns full appointment details.

#### Request
```bash
curl -X POST https://api.xophie.ai/appointments/{appointment_id}/verify-code \
  -H "Content-Type: application/json" \
  -d '{"code": "123456"}'
```

#### Request Body
```json
{
  "code": "123456"
}
```

| Field | Type | Description |
|-------|------|-------------|
| code | string | 6-digit verification code (required) |

#### Response (Success)
```json
{
  "success": true,
  "message": "Verification successful",
  "appointment": {
    "appointment_id": "uuid",
    "organization_id": "uuid",
    "patient_id": "uuid",
    "provider_id": "uuid",
    "appointment_date": "2026-02-15",
    "appointment_time": "10:30:00",
    "service_type_id": "uuid",
    "service_type": {
      "service_type_id": "uuid",
      "name": "Dental Cleaning",
      "duration_minutes": 60,
      "color": "#3b82f6",
      "preparation_instructions": "Please brush your teeth before arriving."
    },
    "location_id": "uuid",
    "status": "scheduled",
    "created_at": "2026-01-18T12:00:00Z",
    "patient": {
      "patient_id": "uuid",
      "full_name": "John Doe",
      "email": "john@example.com",
      "phone": "+1234567890",
      "date_of_birth": "1990-01-15",
      "address": "123 Main St",
      "insurance_provider": "Delta Dental",
      "insurance_id": "DD123456"
    }
  }
}
```

#### Response (Invalid Code)
```json
{
  "success": false,
  "message": "Invalid verification code",
  "appointment": null
}
```

#### Response (Expired Code)
```json
{
  "success": false,
  "message": "Verification code has expired",
  "appointment": null
}
```

---

## Frontend Implementation

### React/Next.js Example

```tsx
// app/appointments/[id]/page.tsx

'use client';

import { useState, useEffect } from 'react';
import { useParams } from 'next/navigation';

interface VerificationState {
  step: 'loading' | 'enter_code' | 'verified' | 'error';
  maskedEmail?: string;
  errorMessage?: string;
  appointment?: AppointmentDetail;
}

export default function AppointmentVerificationPage() {
  const params = useParams();
  const appointmentId = params.id as string;
  
  const [state, setState] = useState<VerificationState>({ step: 'loading' });
  const [code, setCode] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Step 1: Request verification code on page load
  useEffect(() => {
    async function requestVerification() {
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/appointments/${appointmentId}/request-verification`,
          { method: 'POST' }
        );
        
        if (response.ok) {
          const data = await response.json();
          setState({
            step: 'enter_code',
            maskedEmail: data.masked_email,
          });
        } else {
          const error = await response.json();
          setState({
            step: 'error',
            errorMessage: error.detail || 'Unable to send verification code',
          });
        }
      } catch (err) {
        setState({
          step: 'error',
          errorMessage: 'Network error. Please try again.',
        });
      }
    }
    
    requestVerification();
  }, [appointmentId]);

  // Step 2: Verify code when user submits
  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    
    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/appointments/${appointmentId}/verify-code`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code }),
        }
      );
      
      const data = await response.json();
      
      if (data.success) {
        setState({
          step: 'verified',
          appointment: data.appointment,
        });
      } else {
        setState(prev => ({
          ...prev,
          errorMessage: data.message || 'Invalid code',
        }));
      }
    } catch (err) {
      setState(prev => ({
        ...prev,
        errorMessage: 'Network error. Please try again.',
      }));
    } finally {
      setIsSubmitting(false);
    }
  }

  // Resend code handler
  async function handleResend() {
    setState({ step: 'loading' });
    setCode('');
    
    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/appointments/${appointmentId}/request-verification`,
        { method: 'POST' }
      );
      
      if (response.ok) {
        const data = await response.json();
        setState({
          step: 'enter_code',
          maskedEmail: data.masked_email,
        });
      } else {
        const error = await response.json();
        setState({
          step: 'error',
          errorMessage: error.detail,
        });
      }
    } catch {
      setState({
        step: 'error',
        errorMessage: 'Failed to resend code',
      });
    }
  }

  // Render based on state
  if (state.step === 'loading') {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500" />
        <p className="ml-4">Sending verification code...</p>
      </div>
    );
  }

  if (state.step === 'error') {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen p-4">
        <div className="bg-red-50 border border-red-200 rounded-lg p-6 max-w-md">
          <h2 className="text-red-800 font-semibold text-lg mb-2">Unable to Verify</h2>
          <p className="text-red-600">{state.errorMessage}</p>
          <p className="mt-4 text-gray-600">
            Please contact the dental office for assistance.
          </p>
        </div>
      </div>
    );
  }

  if (state.step === 'enter_code') {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen p-4">
        <div className="bg-white shadow-lg rounded-2xl p-8 max-w-md w-full">
          <div className="text-center mb-6">
            <div className="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <span className="text-3xl">📧</span>
            </div>
            <h1 className="text-2xl font-semibold text-gray-900">Verify Your Identity</h1>
            <p className="text-gray-600 mt-2">
              We've sent a verification code to<br />
              <strong>{state.maskedEmail}</strong>
            </p>
          </div>
          
          <form onSubmit={handleVerify}>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Enter 6-digit code
            </label>
            <input
              type="text"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="000000"
              className="w-full text-center text-3xl font-mono tracking-widest border border-gray-300 rounded-lg p-4 focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              maxLength={6}
              autoComplete="one-time-code"
              inputMode="numeric"
            />
            
            {state.errorMessage && (
              <p className="text-red-600 text-sm mt-2">{state.errorMessage}</p>
            )}
            
            <button
              type="submit"
              disabled={code.length !== 6 || isSubmitting}
              className="w-full mt-6 bg-blue-600 text-white py-3 px-4 rounded-lg font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSubmitting ? 'Verifying...' : 'Verify Code'}
            </button>
          </form>
          
          <div className="mt-6 text-center">
            <button
              onClick={handleResend}
              className="text-blue-600 hover:text-blue-800 text-sm"
            >
              Didn't receive the code? Resend
            </button>
          </div>
          
          <p className="text-xs text-gray-500 text-center mt-4">
            Code expires in 10 minutes
          </p>
        </div>
      </div>
    );
  }

  if (state.step === 'verified' && state.appointment) {
    const apt = state.appointment;
    return (
      <div className="min-h-screen bg-gray-50 py-8 px-4">
        <div className="max-w-2xl mx-auto">
          <div className="bg-white shadow-lg rounded-2xl overflow-hidden">
            {/* Header */}
            <div className="bg-gradient-to-r from-blue-500 to-teal-500 p-6 text-white">
              <div className="flex items-center gap-3">
                <span className="text-3xl">✓</span>
                <div>
                  <h1 className="text-2xl font-semibold">Appointment Confirmed</h1>
                  <p className="opacity-90">Your appointment details</p>
                </div>
              </div>
            </div>
            
            {/* Details */}
            <div className="p-6 space-y-6">
              {/* Date & Time */}
              <div className="flex items-start gap-4">
                <div className="w-12 h-12 bg-blue-100 rounded-lg flex items-center justify-center">
                  <span className="text-2xl">📅</span>
                </div>
                <div>
                  <h3 className="font-medium text-gray-900">Date & Time</h3>
                  <p className="text-lg">{apt.appointment_date}</p>
                  <p className="text-gray-600">{apt.appointment_time}</p>
                </div>
              </div>
              
              {/* Service */}
              {apt.service_type && (
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-green-100 rounded-lg flex items-center justify-center">
                    <span className="text-2xl">🦷</span>
                  </div>
                  <div>
                    <h3 className="font-medium text-gray-900">Service</h3>
                    <p className="text-lg">{apt.service_type.name}</p>
                    <p className="text-gray-600">{apt.service_type.duration_minutes} minutes</p>
                  </div>
                </div>
              )}
              
              {/* Preparation Instructions */}
              {apt.service_type?.preparation_instructions && (
                <div className="bg-yellow-50 border-l-4 border-yellow-400 p-4 rounded">
                  <h3 className="font-medium text-yellow-800">Preparation Instructions</h3>
                  <p className="text-yellow-700 mt-1">{apt.service_type.preparation_instructions}</p>
                </div>
              )}
              
              {/* Patient Info */}
              {apt.patient && (
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 bg-purple-100 rounded-lg flex items-center justify-center">
                    <span className="text-2xl">👤</span>
                  </div>
                  <div>
                    <h3 className="font-medium text-gray-900">Patient</h3>
                    <p className="text-lg">{apt.patient.full_name}</p>
                    {apt.patient.phone && <p className="text-gray-600">{apt.patient.phone}</p>}
                  </div>
                </div>
              )}
              
              {/* Status */}
              <div className="flex items-center gap-2 pt-4 border-t">
                <span className={`px-3 py-1 rounded-full text-sm font-medium ${
                  apt.status === 'confirmed' ? 'bg-green-100 text-green-800' :
                  apt.status === 'scheduled' ? 'bg-blue-100 text-blue-800' :
                  apt.status === 'cancelled' ? 'bg-red-100 text-red-800' :
                  'bg-gray-100 text-gray-800'
                }`}>
                  {apt.status.charAt(0).toUpperCase() + apt.status.slice(1)}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return null;
}
```

---

## Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          PATIENT APPOINTMENT VERIFICATION                     │
└─────────────────────────────────────────────────────────────────────────────┘

    Patient receives email with link:
    https://app.xophie.ai/appointments/{appointment_id}
                        │
                        ▼
    ┌─────────────────────────────────────────┐
    │  Frontend: /appointments/[id]/page.tsx  │
    │  (useEffect on page load)               │
    └─────────────────────────────────────────┘
                        │
                        ▼
    ┌─────────────────────────────────────────┐
    │  POST /appointments/{id}/request-verification  │
    │  (No auth required)                     │
    └─────────────────────────────────────────┘
                        │
                        ▼
    ┌─────────────────────────────────────────┐
    │  Backend:                               │
    │  1. Lookup appointment → patient        │
    │  2. Generate 6-digit code               │
    │  3. Store hashed code in DB             │
    │  4. Send email with code                │
    │  5. Return masked email                 │
    └─────────────────────────────────────────┘
                        │
                        ▼
    ┌─────────────────────────────────────────┐
    │  Frontend shows:                        │
    │  "We've sent a code to j***n@g***.com"  │
    │  [______] Enter code                    │
    │  [Verify] button                        │
    └─────────────────────────────────────────┘
                        │
                        ▼ (Patient enters code)
    ┌─────────────────────────────────────────┐
    │  POST /appointments/{id}/verify-code    │
    │  { "code": "123456" }                   │
    └─────────────────────────────────────────┘
                        │
           ┌────────────┴────────────┐
           │                         │
           ▼                         ▼
    ┌──────────────┐          ┌──────────────┐
    │   INVALID    │          │    VALID     │
    │ Show error:  │          │ Return full  │
    │ "Wrong code" │          │ appointment  │
    │ Allow retry  │          │ details      │
    └──────────────┘          └──────────────┘
                                     │
                                     ▼
                        ┌─────────────────────────────┐
                        │  Frontend displays:         │
                        │  - Date & time              │
                        │  - Service type             │
                        │  - Provider name            │
                        │  - Preparation instructions │
                        │  - Status                   │
                        └─────────────────────────────┘
```

---

## Security Considerations

### 1. Code Expiration
- Codes expire after **10 minutes**
- Expired codes cannot be used
- New code can be requested (resend button)

### 2. One-Time Use
- Each code can only be used once
- After successful verification, code is marked as used

### 3. Rate Limiting
- Consider implementing rate limiting on `/request-verification`
- Prevents abuse/spam to patient emails

### 4. No Sensitive Data in URL
- Appointment ID is in URL (acceptable)
- Verification code is entered by user (not in URL)
- Full details only returned after verification

### 5. Masked Email
- Patient sees masked email (e.g., `j***n@g***.com`)
- Confirms they'll receive the code
- Doesn't expose full email to potential attackers

---

## Database Migration

Run this migration to create the email verification codes table:

```sql
-- migrations/005_email_verification_codes.sql

CREATE TABLE IF NOT EXISTS email_verification_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    context TEXT NOT NULL,
    entity_id UUID,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_email_verification_codes_email_context 
ON email_verification_codes(email, context);

CREATE INDEX IF NOT EXISTS idx_email_verification_codes_entity_id 
ON email_verification_codes(entity_id);

ALTER TABLE email_verification_codes DISABLE ROW LEVEL SECURITY;
```

---

## Testing

### 1. Test Request Verification
```bash
curl -X POST http://localhost:8000/appointments/{appointment_id}/request-verification
```

Expected: Verification email sent, masked email returned.

### 2. Test Verify Code (Success)
```bash
curl -X POST http://localhost:8000/appointments/{appointment_id}/verify-code \
  -H "Content-Type: application/json" \
  -d '{"code": "123456"}'
```

Expected: `success: true` with full appointment details.

### 3. Test Verify Code (Invalid)
```bash
curl -X POST http://localhost:8000/appointments/{appointment_id}/verify-code \
  -H "Content-Type: application/json" \
  -d '{"code": "000000"}'
```

Expected: `success: false` with error message.

---

## Summary

| Endpoint | Method | Auth | Purpose |
|----------|--------|------|---------|
| `/appointments/{id}/request-verification` | POST | None | Send verification code to patient email |
| `/appointments/{id}/verify-code` | POST | None | Verify code and return appointment details |

**Key Points:**
- Links use appointment ID (never expire)
- Security is at access time (email verification)
- Simple UX for patients (no login required)
- Codes expire in 10 minutes
- Codes are one-time use
