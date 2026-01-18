# Verification Links Setup Guide

## How Verification Links Work

Verification links are constructed using your **frontend domain** and include a secure token as a query parameter.

---

## Link Format

### Patient Verification Link
```
{FRONTEND_URL}/patient/verify?token={secure_token}
```

**Example:**
```
https://app.yourdomain.com/patient/verify?token=abc123xyz...
```

### User Invite Link
```
{FRONTEND_URL}/auth/accept-invite?token={secure_token}
```

**Example:**
```
https://app.yourdomain.com/auth/accept-invite?token=xyz789abc...
```

---

## Configuration

### Environment Variable

Set `FRONTEND_URL` in your `.env` file:

```env
# Development
FRONTEND_URL=http://localhost:3000

# Production
FRONTEND_URL=https://app.yourdomain.com
```

### Where It's Used

The `FRONTEND_URL` is used in:

1. **Patient Verification Links** (line 828 in `app/routers/auth.py`)
   ```python
   verification_link = f"{settings.frontend_url}/patient/verify?token={token}"
   ```

2. **User Invite Links** (line 508 in `app/routers/auth.py`)
   ```python
   invite_link = f"{settings.frontend_url}/auth/accept-invite?token={token}"
   ```

3. **Appointment Confirmation Links** (in SMS/Email)
   ```python
   confirmation_link = f"{settings.frontend_url}/appointments/{appointment_id}"
   ```

4. **Onboarding Completion Links** (in email notifications)
   ```python
   dashboard_link = f"{settings.frontend_url}/dashboard"
   ```

---

## How It Works

### Step-by-Step Flow

1. **Backend Generates Token**
   ```python
   # Cryptographically secure token (256 bits)
   token = secrets.token_urlsafe(32)
   token_hash = hashlib.sha256(token.encode()).hexdigest()
   ```

2. **Backend Stores Hash**
   - Token hash is stored in database
   - Plaintext token is **never stored**

3. **Backend Creates Link**
   ```python
   verification_link = f"{settings.frontend_url}/patient/verify?token={token}"
   ```

4. **Link Sent to User**
   - Via email (for invites)
   - Via SMS (for patient verification)
   - Via email (for appointment confirmations)

5. **User Clicks Link**
   - Frontend receives token in URL query parameter
   - Frontend calls backend API with token

6. **Backend Validates Token**
   ```python
   # Hash the token from URL
   token_hash = hashlib.sha256(token.encode()).hexdigest()
   
   # Look up in database
   tokens = await client.select(
       "patient_verification_tokens",
       filters={"token_hash": token_hash},
   )
   
   # Check expiration and usage
   if expires_at < datetime.utcnow():
       raise HTTPException("Token expired")
   if used_at:
       raise HTTPException("Token already used")
   ```

---

## Frontend Implementation

### Patient Verification Page

Your frontend needs to handle the route: `/patient/verify`

```typescript
// pages/patient/verify.tsx (Next.js example)
import { useRouter } from 'next/router';
import { useEffect, useState } from 'react';

export default function PatientVerify() {
  const router = useRouter();
  const { token } = router.query;
  const [patientInfo, setPatientInfo] = useState(null);
  const [requiresPin, setRequiresPin] = useState(false);

  useEffect(() => {
    if (token) {
      // Step 1: View masked info
      fetch('/api/auth/patient/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token }),
      })
        .then(res => res.json())
        .then(data => {
          setPatientInfo(data);
          setRequiresPin(data.requires_pin);
        });
    }
  }, [token]);

  const handlePinVerification = async (phone: string, pin: string) => {
    // Step 2: Verify PIN
    const response = await fetch('/api/auth/patient/verify-pin', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        token,
        phone_number: phone,
        code: pin,
      }),
    });

    if (response.ok) {
      // Step 3: Allow updates
      setRequiresPin(false);
    }
  };

  return (
    <div>
      {patientInfo && (
        <>
          <h1>Patient Verification</h1>
          <p>Name: {patientInfo.masked_name}</p>
          <p>Phone: {patientInfo.masked_phone}</p>
          
          {requiresPin && (
            <PinVerificationForm 
              onSubmit={handlePinVerification}
            />
          )}
          
          {!requiresPin && (
            <PatientUpdateForm token={token} />
          )}
        </>
      )}
    </div>
  );
}
```

### User Invite Acceptance Page

Your frontend needs to handle the route: `/auth/accept-invite`

```typescript
// pages/auth/accept-invite.tsx (Next.js example)
import { useRouter } from 'next/router';
import { useEffect, useState } from 'react';

export default function AcceptInvite() {
  const router = useRouter();
  const { token } = router.query;
  const [inviteInfo, setInviteInfo] = useState(null);

  useEffect(() => {
    if (token) {
      // Verify invite token
      fetch(`/api/auth/invites/verify?token=${token}`)
        .then(res => res.json())
        .then(data => {
          if (data.valid) {
            setInviteInfo(data);
          } else {
            // Show error: "Invite expired" or "Invalid invite"
          }
        });
    }
  }, [token]);

  const handleAccept = async (password: string, fullName: string) => {
    const response = await fetch('/api/auth/invites/accept', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        token,
        password,
        full_name: fullName,
      }),
    });

    if (response.ok) {
      const { access_token, refresh_token } = await response.json();
      // Store tokens and redirect to dashboard
      localStorage.setItem('access_token', access_token);
      router.push('/dashboard');
    }
  };

  return (
    <div>
      {inviteInfo && (
        <>
          <h1>Accept Invitation</h1>
          <p>Organization: {inviteInfo.organization_name}</p>
          <p>Role: {inviteInfo.role}</p>
          <p>Email: {inviteInfo.email}</p>
          
          <InviteAcceptanceForm onSubmit={handleAccept} />
        </>
      )}
    </div>
  );
}
```

---

## Domain Setup

### Development

```env
FRONTEND_URL=http://localhost:3000
```

### Production

```env
FRONTEND_URL=https://app.yourdomain.com
```

**Important:**
- Use `https://` in production (not `http://`)
- Include the full domain (no trailing slash)
- Ensure your frontend is accessible at this URL

---

## Security Considerations

### 1. HTTPS Required in Production

Always use HTTPS in production:
```env
# ✅ Good
FRONTEND_URL=https://app.yourdomain.com

# ❌ Bad
FRONTEND_URL=http://app.yourdomain.com
```

### 2. Token in URL

Tokens appear in URLs, which means:
- ✅ **Secure**: Tokens are cryptographically secure (can't be guessed)
- ✅ **HTTPS**: Encrypted in transit
- ⚠️ **Browser History**: Tokens may appear in browser history
- ⚠️ **Referrer Headers**: Tokens may appear in referrer headers

**Mitigation:**
- Tokens expire quickly (30 minutes)
- Tokens are one-time use
- PIN verification still required

### 3. Frontend Route Protection

Your frontend should:
- Validate token on page load
- Handle expired/invalid tokens gracefully
- Clear token from URL after use (if possible)
- Use `replaceState` to remove token from URL after verification

```typescript
// After successful verification, remove token from URL
window.history.replaceState({}, '', '/patient/verify');
```

---

## Testing

### Test Patient Verification Link

1. Create a patient verification link via API:
   ```bash
   curl -X POST http://localhost:8000/auth/patient/verification-link \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "patient_id": "patient-uuid",
       "appointment_id": "appointment-uuid"
     }'
   ```

2. Response includes `verification_link`:
   ```json
   {
     "verification_link": "http://localhost:3000/patient/verify?token=abc123...",
     "token": "abc123...",
     "expires_at": "2024-01-20T12:30:00Z"
   }
   ```

3. Open link in browser (should load your frontend)

4. Frontend should extract token and call backend API

### Test User Invite Link

1. Create an invite via API:
   ```bash
   curl -X POST http://localhost:8000/auth/invites \
     -H "Authorization: Bearer YOUR_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "email": "staff@example.com",
       "role": "receptionist",
       "location_id": "location-uuid"
     }'
   ```

2. Response includes `invite_link`:
   ```json
   {
     "invite_link": "http://localhost:3000/auth/accept-invite?token=xyz789...",
     "expires_at": "2024-01-27T12:00:00Z"
   }
   ```

3. Send this link to the user via email

4. User clicks link → frontend loads → user accepts invite

---

## Troubleshooting

### Links Point to Wrong Domain

**Problem:** Links use `http://localhost:3000` in production

**Solution:** Set `FRONTEND_URL` environment variable:
```env
FRONTEND_URL=https://app.yourdomain.com
```

### Frontend Route Not Found

**Problem:** Clicking link shows 404

**Solution:** Ensure your frontend has the route:
- `/patient/verify` for patient verification
- `/auth/accept-invite` for user invites

### Token Not Working

**Problem:** Token validation fails

**Possible Causes:**
1. Token expired (30 minutes)
2. Token already used (one-time use)
3. Token hash mismatch (rare, indicates corruption)

**Solution:**
- Check token expiry time
- Check if token was already used
- Generate new verification link

### CORS Errors

**Problem:** Frontend can't call backend API

**Solution:** Ensure CORS is configured:
```env
CORS_ORIGINS=https://app.yourdomain.com,https://www.yourdomain.com
```

---

## Summary

✅ **Verification links use your domain** via `FRONTEND_URL` environment variable

✅ **Links are secure** - cryptographically secure tokens, HTTPS, expiration, one-time use

✅ **Frontend handles routing** - your frontend must implement the routes:
- `/patient/verify?token=...`
- `/auth/accept-invite?token=...`

✅ **Backend validates tokens** - frontend calls backend API with token for validation

Set `FRONTEND_URL` to your production domain and ensure your frontend implements the verification pages!
