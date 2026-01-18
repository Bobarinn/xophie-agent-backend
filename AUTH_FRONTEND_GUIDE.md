# Authentication & Onboarding Frontend Guide

Complete guide for implementing authentication, onboarding, invites, and patient verification flows in the frontend.

---

## Table of Contents

1. [Overview](#overview)
2. [Owner Signup & Onboarding Flow](#owner-signup--onboarding-flow)
3. [User Invite Flow](#user-invite-flow)
4. [Patient Verification Flow](#patient-verification-flow)
5. [API Endpoints Reference](#api-endpoints-reference)
6. [Best Practices](#best-practices)
7. [Error Handling](#error-handling)
8. [Security Considerations](#security-considerations)

---

## Overview

The authentication system supports:
- **Owner signup** with SMS verification
- **Staff invites** with location-based access
- **Patient verification** (no password required)
- **Secure token-based** verification flows

All endpoints are under `/auth` prefix.

---

## Owner Signup & Onboarding Flow

### Step-by-Step Flow

1. **Signup** → `POST /auth/signup`
2. **Request SMS Verification** → `POST /auth/request-verification`
3. **Verify PIN** → `POST /auth/verify-pin`
4. **Complete Onboarding** → `POST /auth/onboard`
5. **Login** → `POST /auth/login`

### Implementation Example

```typescript
// 1. Signup
const signupResponse = await fetch('/auth/signup', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    email: 'owner@example.com',
    password: 'SecurePassword123!',
    full_name: 'John Doe',
  }),
});

const { user_id, needs_verification } = await signupResponse.json();

// 2. Request SMS Verification
const verificationResponse = await fetch('/auth/request-verification', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    phone_number: '+1234567890', // E.164 format
    context: 'user_signup',
    entity_id: user_id,
  }),
});

// 3. User enters PIN from SMS
const pin = await getUserInput(); // Your PIN input UI

// 4. Verify PIN
const verifyResponse = await fetch('/auth/verify-pin', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    phone_number: '+1234567890',
    code: pin,
    context: 'user_signup',
    entity_id: user_id,
  }),
});

// 5. Complete Onboarding
const onboardResponse = await fetch('/auth/onboard', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${accessToken}`, // From signup or login
  },
  body: JSON.stringify({
    org_name: 'Smile Dental',
    location_name: 'Main Location',
    timezone: 'America/New_York',
    address: '123 Main St, City, State 12345',
    phone: '+1987654321',
  }),
});

// 6. Now user can login normally
const loginResponse = await fetch('/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    email: 'owner@example.com',
    password: 'SecurePassword123!',
  }),
});

const { access_token, refresh_token } = await loginResponse.json();
// Store tokens securely (e.g., httpOnly cookies or secure storage)
```

### UI Flow Recommendations

1. **Signup Page**
   - Email, password, full name fields
   - Password strength indicator
   - Submit → redirect to verification

2. **Verification Page**
   - Phone number input (with country code selector)
   - "Send Code" button
   - PIN input (6 digits, auto-focus next field)
   - "Verify" button
   - Resend code option (with rate limiting UI)

3. **Onboarding Page**
   - Organization details form
   - Location details
   - Submit → redirect to dashboard

---

## User Invite Flow

### Step-by-Step Flow

1. **Owner/Admin Creates Invite** → `POST /auth/invites`
2. **Invitee Receives Email** (with invite link)
3. **Invitee Clicks Link** → `GET /auth/invites/verify?token=...`
4. **Invitee Accepts** → `POST /auth/invites/accept`
5. **Invitee Can Login** → `POST /auth/login`

### Creating Invites (Owner/Admin Only)

```typescript
// Requires authentication and 'user:invite' permission
const createInvite = async (email: string, role: string, locationId?: string) => {
  const response = await fetch('/auth/invites', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${accessToken}`,
    },
    body: JSON.stringify({
      email,
      role, // 'receptionist', 'dentist', 'manager', 'admin'
      location_id: locationId, // Required for location-specific roles
      full_name: 'Optional Name',
    }),
  });

  const invite = await response.json();
  // invite.invite_link - send this to user via email
  // invite.expires_at - show expiry in UI
};
```

**Location Rules:**
- `owner` / `admin`: `location_id` optional (org-wide access)
- `manager` / `dentist` / `receptionist`: `location_id` **required**

### Accepting Invites

```typescript
// 1. Verify invite token (from email link)
const token = new URLSearchParams(window.location.search).get('token');

const verifyResponse = await fetch(`/auth/invites/verify?token=${token}`);
const { valid, email, role, location_id, organization_name } = await verifyResponse.json();

if (!valid) {
  // Show error: "Invite expired" or "Invalid invite"
  return;
}

// 2. Show acceptance form
// User enters: password, full_name

// 3. Accept invite
const acceptResponse = await fetch('/auth/invites/accept', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    token,
    password: 'SecurePassword123!',
    full_name: 'Jane Smith',
  }),
});

const { access_token, refresh_token, user_id } = await acceptResponse.json();
// Store tokens and redirect to dashboard
```

### UI Flow Recommendations

1. **Invite Creation (Admin Panel)**
   - Email input
   - Role selector (with location requirement indicator)
   - Location selector (if role requires it)
   - "Send Invite" button
   - Show pending invites list with expiry

2. **Invite Acceptance Page**
   - Verify token on page load
   - Show organization name and role
   - Password + confirm password fields
   - Full name input
   - "Accept Invite" button
   - Handle expired/invalid tokens gracefully

---

## Patient Verification Flow

### Step-by-Step Flow

1. **After Appointment Booking** → `POST /auth/patient/verification-link`
2. **Patient Receives SMS** (with PIN) and **Email** (with link)
3. **Patient Clicks Link** → `POST /auth/patient/verify` (view masked info)
4. **Patient Enters PIN** → `POST /auth/patient/verify-pin`
5. **Patient Updates Info** → `PATCH /auth/patient/verify`

### Creating Verification Link

```typescript
// After appointment is created (requires 'patient:read' permission)
const createVerification = async (patientId: string, appointmentId?: string) => {
  const response = await fetch('/auth/patient/verification-link', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${accessToken}`,
    },
    body: JSON.stringify({
      patient_id: patientId,
      appointment_id: appointmentId, // Optional
    }),
  });

  const { verification_link, token, expires_at } = await response.json();
  
  // Send verification_link to patient via email
  // Patient will receive SMS with PIN automatically
};
```

### Patient Verification UI

```typescript
// 1. Patient clicks link: /patient/verify?token=...
const token = new URLSearchParams(window.location.search).get('token');

// 2. View masked info (requires token only)
const viewResponse = await fetch('/auth/patient/verify', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ token }),
});

const {
  masked_name,
  masked_phone,
  masked_email,
  requires_pin,
  appointment_date,
  appointment_time,
} = await viewResponse.json();

// 3. Show PIN input form
const phone = await getUserPhoneInput(); // Patient enters their phone
const pin = await getUserPinInput(); // Patient enters PIN from SMS

// 4. Verify PIN
const verifyPinResponse = await fetch('/auth/patient/verify-pin', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    phone_number: phone,
    code: pin,
    token,
  }),
});

// 5. If verified, allow updates
const updateResponse = await fetch('/auth/patient/verify', {
  method: 'PATCH',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    token,
    full_name: 'Updated Name',
    email: 'updated@example.com',
    phone: '+1234567890',
  }),
});
```

### UI Flow Recommendations

1. **Verification Landing Page**
   - Show masked patient info
   - Show appointment details (if linked)
   - "Verify with PIN" button

2. **PIN Verification Page**
   - Phone number input (pre-filled if available)
   - PIN input (6 digits)
   - "Verify" button
   - Resend PIN option

3. **Update Info Page** (after PIN verification)
   - Editable fields: name, email, phone
   - "Save Changes" button
   - Success message

---

## API Endpoints Reference

### Authentication

#### `POST /auth/login`
**Purpose:** Login existing user  
**Auth:** None  
**Request:**
```json
{
  "email": "user@example.com",
  "password": "password123"
}
```
**Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "user_id": "uuid",
  "email": "user@example.com"
}
```

#### `POST /auth/signup`
**Purpose:** Create owner account  
**Auth:** None  
**Request:**
```json
{
  "email": "owner@example.com",
  "password": "SecurePassword123!",
  "full_name": "John Doe"
}
```
**Response:**
```json
{
  "user_id": "uuid",
  "email": "owner@example.com",
  "needs_verification": true,
  "access_token": null,
  "refresh_token": null
}
```

### SMS Verification

#### `POST /auth/request-verification`
**Purpose:** Request SMS PIN  
**Auth:** None  
**Request:**
```json
{
  "phone_number": "+1234567890",
  "context": "user_signup",
  "entity_id": "uuid" // Optional
}
```
**Response:**
```json
{
  "success": true,
  "message": "PIN sent successfully",
  "expires_in_seconds": 600
}
```

#### `POST /auth/verify-pin`
**Purpose:** Verify SMS PIN  
**Auth:** None  
**Request:**
```json
{
  "phone_number": "+1234567890",
  "code": "123456",
  "context": "user_signup",
  "entity_id": "uuid" // Optional
}
```
**Response:**
```json
{
  "success": true,
  "message": "PIN verified successfully",
  "verified": true
}
```

### Onboarding

#### `POST /auth/onboard`
**Purpose:** Complete onboarding (create org + location)  
**Auth:** Required (Bearer token)  
**Request:**
```json
{
  "org_name": "Smile Dental",
  "location_name": "Main Location",
  "timezone": "America/New_York",
  "address": "123 Main St",
  "phone": "+1987654321"
}
```
**Response:**
```json
{
  "success": true,
  "organization_id": "uuid",
  "location_id": "uuid",
  "message": "Onboarding completed successfully"
}
```

### User Invites

#### `POST /auth/invites`
**Purpose:** Create user invite  
**Auth:** Required + `user:invite` permission  
**Request:**
```json
{
  "email": "staff@example.com",
  "role": "receptionist",
  "location_id": "uuid", // Required for location-specific roles
  "full_name": "Jane Smith" // Optional
}
```
**Response:**
```json
{
  "invite_id": "uuid",
  "email": "staff@example.com",
  "role": "receptionist",
  "location_id": "uuid",
  "expires_at": "2024-01-20T12:00:00Z",
  "invite_link": "https://app.example.com/auth/accept-invite?token=..."
}
```

#### `GET /auth/invites/verify?token=...`
**Purpose:** Verify invite token  
**Auth:** None  
**Response:**
```json
{
  "valid": true,
  "invite_id": "uuid",
  "email": "staff@example.com",
  "role": "receptionist",
  "location_id": "uuid",
  "organization_name": "Smile Dental",
  "message": "Invite is valid"
}
```

#### `POST /auth/invites/accept`
**Purpose:** Accept invite and create account  
**Auth:** None  
**Request:**
```json
{
  "token": "invite-token",
  "password": "SecurePassword123!",
  "full_name": "Jane Smith"
}
```
**Response:**
```json
{
  "success": true,
  "user_id": "uuid",
  "email": "staff@example.com",
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "message": "Account created successfully"
}
```

#### `DELETE /auth/invites/{invite_id}`
**Purpose:** Cancel invite  
**Auth:** Required + `user:invite` permission

### Patient Verification

#### `POST /auth/patient/verification-link`
**Purpose:** Create patient verification link  
**Auth:** Required + `patient:read` permission  
**Request:**
```json
{
  "patient_id": "uuid",
  "appointment_id": "uuid" // Optional
}
```
**Response:**
```json
{
  "success": true,
  "verification_link": "https://app.example.com/patient/verify?token=...",
  "token": "token-string", // Remove in production
  "expires_at": "2024-01-20T12:30:00Z"
}
```

#### `POST /auth/patient/verify-pin`
**Purpose:** Verify PIN for patient verification  
**Auth:** None  
**Request:**
```json
{
  "phone_number": "+1234567890",
  "code": "123456",
  "token": "verification-token"
}
```
**Response:**
```json
{
  "success": true,
  "verified": true,
  "patient_id": "uuid",
  "message": "PIN verified successfully"
}
```

#### `POST /auth/patient/verify`
**Purpose:** View masked patient info  
**Auth:** None  
**Request:**
```json
{
  "token": "verification-token"
}
```
**Response:**
```json
{
  "patient_id": "uuid",
  "masked_name": "J*** D**",
  "masked_phone": "+1***-***-1234",
  "masked_email": "j***@example.com",
  "requires_pin": true,
  "appointment_date": "2024-01-20",
  "appointment_time": "10:00:00"
}
```

#### `PATCH /auth/patient/verify`
**Purpose:** Update patient info (requires verified PIN)  
**Auth:** None  
**Request:**
```json
{
  "token": "verification-token",
  "full_name": "Updated Name",
  "email": "updated@example.com",
  "phone": "+1234567890"
}
```
**Response:**
```json
{
  "success": true,
  "patient_id": "uuid",
  "message": "Patient information updated successfully"
}
```

---

## Best Practices

### 1. Token Storage

**DO:**
- Store `access_token` in memory (React state) or httpOnly cookies
- Store `refresh_token` in httpOnly cookies (more secure)
- Clear tokens on logout

**DON'T:**
- Store tokens in localStorage (XSS risk)
- Store tokens in sessionStorage (tab isolation issues)
- Log tokens to console

### 2. Error Handling

```typescript
const handleApiError = (error: any) => {
  if (error.status === 401) {
    // Token expired - redirect to login
    clearTokens();
    redirect('/login');
  } else if (error.status === 403) {
    // Insufficient permissions
    showError('You do not have permission to perform this action');
  } else if (error.status === 400) {
    // Validation error
    const message = error.body?.detail || 'Invalid request';
    showError(message);
  } else {
    // Generic error
    showError('An error occurred. Please try again.');
  }
};
```

### 3. Phone Number Formatting

Always use E.164 format (`+1234567890`):
```typescript
import { parsePhoneNumber } from 'libphonenumber-js';

const formatPhone = (phone: string): string => {
  try {
    const parsed = parsePhoneNumber(phone, 'US');
    return parsed.format('E.164');
  } catch {
    return phone; // Fallback
  }
};
```

### 4. PIN Input UX

```typescript
// Auto-advance to next field
const handlePinInput = (index: number, value: string) => {
  if (value.length === 1 && index < 5) {
    // Focus next input
    inputs[index + 1].focus();
  }
};

// Auto-submit on complete
const handlePinComplete = (pin: string) => {
  if (pin.length === 6) {
    verifyPin(pin);
  }
};
```

### 5. Rate Limiting UI

Show user-friendly messages:
- "Too many requests. Please wait 1 minute."
- "Verification code sent. Check your phone."
- "Resend available in 30 seconds."

### 6. Loading States

Always show loading indicators:
- During API calls
- During token verification
- During form submissions

### 7. Token Expiry Handling

```typescript
// Check token expiry before making requests
const isTokenExpired = (token: string): boolean => {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]));
    return payload.exp * 1000 < Date.now();
  } catch {
    return true;
  }
};

// Refresh token if expired
if (isTokenExpired(accessToken)) {
  await refreshToken();
}
```

---

## Error Handling

### Common Error Codes

| Status | Meaning | Action |
|--------|---------|--------|
| 400 | Bad Request | Show validation error message |
| 401 | Unauthorized | Redirect to login, clear tokens |
| 403 | Forbidden | Show permission error |
| 404 | Not Found | Show "Resource not found" |
| 409 | Conflict | Show conflict message (e.g., "Email already exists") |
| 429 | Too Many Requests | Show rate limit message |
| 500 | Server Error | Show generic error, log for support |

### Error Response Format

```json
{
  "detail": "Error message here"
}
```

### Handling Specific Errors

```typescript
// Signup errors
if (error.detail.includes('already registered')) {
  showError('This email is already registered. Please login instead.');
}

// Verification errors
if (error.detail.includes('expired')) {
  showError('Verification code has expired. Please request a new one.');
}

// Invite errors
if (error.detail.includes('expired')) {
  showError('This invite has expired. Please contact your administrator.');
}
```

---

## Security Considerations

### 1. Never Expose Tokens

- Don't log tokens
- Don't include tokens in URLs
- Don't store tokens in plain text

### 2. HTTPS Only

- Always use HTTPS in production
- Don't send tokens over HTTP

### 3. Token Refresh

- Implement automatic token refresh
- Handle refresh failures gracefully

### 4. CSRF Protection

- Use CSRF tokens for state-changing operations
- Validate origin headers

### 5. Input Validation

- Validate all inputs on frontend
- Don't trust client-side validation alone
- Sanitize user inputs

### 6. Rate Limiting

- Implement client-side rate limiting
- Show user-friendly messages
- Disable buttons during cooldown

### 7. PIN Security

- Don't log PINs
- Clear PIN inputs after use
- Show PIN input as password field (masked)

---

## Testing Checklist

- [ ] Owner signup flow works end-to-end
- [ ] SMS verification sends and verifies correctly
- [ ] Onboarding creates org and location
- [ ] Invite creation requires proper permissions
- [ ] Invite acceptance works with valid token
- [ ] Expired invites are rejected
- [ ] Patient verification link works
- [ ] Patient PIN verification works
- [ ] Patient info updates work
- [ ] Error handling shows appropriate messages
- [ ] Token expiry is handled gracefully
- [ ] Rate limiting is respected

---

## Support

For issues or questions:
1. Check error messages in API responses
2. Review audit logs (if accessible)
3. Check network tab for request/response details
4. Contact backend team with error details

---

## Additional Resources

- [Supabase Auth Docs](https://supabase.com/docs/guides/auth)
- [Twilio SMS Docs](https://www.twilio.com/docs/sms)
- [Resend Email Docs](https://resend.com/docs)
