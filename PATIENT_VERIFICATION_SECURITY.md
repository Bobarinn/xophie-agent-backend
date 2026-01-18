# Patient Verification Security Model

## Overview

Patient verification tokens use a **defense-in-depth** security approach with multiple layers of protection, even though RLS is disabled at the database level.

---

## Security Layers

### 1. **Cryptographically Secure Token Generation**

```python
# Line 811 in app/routers/auth.py
token = secrets.token_urlsafe(32)  # 32 bytes = 256 bits of entropy
token_hash = hashlib.sha256(token.encode()).hexdigest()
```

**Protection:**
- Uses `secrets.token_urlsafe()` (cryptographically secure random)
- 32 bytes = **256 bits of entropy** (virtually impossible to guess)
- Token is **hashed before storage** (SHA-256)
- Even if database is compromised, tokens can't be reverse-engineered

**Attack Prevention:**
- ❌ **Brute force guessing**: 2^256 possible tokens = computationally infeasible
- ❌ **Database dump**: Only hashes stored, not plaintext tokens

---

### 2. **Short-Lived Token Expiration**

```python
# Line 813 in app/routers/auth.py
expires_at = datetime.utcnow() + timedelta(minutes=30)  # 30 minute expiry
```

**Protection:**
- Tokens expire after **30 minutes**
- Expired tokens are rejected even if valid hash

**Attack Prevention:**
- ❌ **Token reuse**: Expired tokens are invalid
- ❌ **Long-term exposure**: Even if token is leaked, it expires quickly

---

### 3. **One-Time Use Enforcement**

```python
# Lines 899-920 in app/routers/auth.py
if token_record.get("used_at"):
    raise HTTPException("Verification token has already been used")

# After successful use:
await admin_client.update(
    "patient_verification_tokens",
    {"id": token_record["id"]},
    {"used_at": datetime.utcnow().isoformat()},
)
```

**Protection:**
- Tokens are marked as `used_at` after first successful use
- Used tokens cannot be reused

**Attack Prevention:**
- ❌ **Token replay**: Once used, token is invalid
- ❌ **Multiple access attempts**: Token can only be used once

---

### 4. **PIN Verification Required**

Even with a valid token, **PIN verification is mandatory**:

```python
# Step 1: View masked info (requires token)
POST /auth/patient/verify
Body: { "token": "..." }
Response: { "masked_name": "J*** D**", "requires_pin": true }

# Step 2: Verify PIN (requires token + PIN)
POST /auth/patient/verify-pin
Body: { "token": "...", "phone_number": "+1234567890", "code": "123456" }

# Step 3: Update info (requires token + verified PIN)
PATCH /auth/patient/verify
Body: { "token": "...", "full_name": "..." }
```

**Protection:**
- Token alone only shows **masked information** (e.g., "J*** D**")
- Full access requires **both token AND PIN**
- PIN is sent via SMS to patient's phone number
- PIN expires in 10 minutes
- PIN is hashed before storage

**Attack Prevention:**
- ❌ **Token-only access**: Token alone doesn't grant full access
- ❌ **Phone number spoofing**: PIN sent to registered phone
- ❌ **PIN brute force**: Rate limiting + 6-digit PIN (1M combinations, but limited attempts)

---

### 5. **Service Role Access Only**

```python
# Line 816 in app/routers/auth.py
async with get_admin_scoped_client() as admin_client:  # Uses service role
    await admin_client.insert("patient_verification_tokens", {...})
```

**Protection:**
- Database table is **only accessible via service role key**
- Service role key is **never exposed to clients**
- Public endpoints use service role internally

**Attack Prevention:**
- ❌ **Direct database access**: Public users can't query the table directly
- ❌ **SQL injection**: Service role bypasses RLS, but queries are parameterized
- ❌ **Token enumeration**: Can't list all tokens without service role

---

### 6. **HTTPS Encryption**

**Protection:**
- All communication is encrypted via HTTPS/TLS
- Tokens are never transmitted in plaintext over network

**Attack Prevention:**
- ❌ **Man-in-the-middle**: HTTPS prevents token interception
- ❌ **Network sniffing**: Encrypted traffic can't be read

---

### 7. **Rate Limiting**

**Protection:**
- API endpoints have rate limiting (configured in FastAPI)
- Prevents brute force attacks on tokens/PINs

**Attack Prevention:**
- ❌ **Token brute force**: Limited attempts per IP/time
- ❌ **PIN brute force**: Limited attempts per phone/time

---

### 8. **Masked Data Display**

```python
# Lines 950-980 in app/routers/auth.py
def mask_name(name: str) -> str:
    return f"{name[0]}*** {parts[-1][0]}***"  # "J*** D**"

def mask_phone(phone: str) -> str:
    return f"{phone[:2]}***-***{phone[-4:]}"  # "+1***-***-1234"
```

**Protection:**
- Token alone only shows **masked information**
- Full details require PIN verification

**Attack Prevention:**
- ❌ **Information disclosure**: Token leak doesn't expose full patient data
- ❌ **Privacy violation**: Only masked data visible without PIN

---

### 9. **Audit Logging**

```python
# Line 857 in app/routers/auth.py
log_audit(
    user,
    "/auth/patient/verification-link",
    "create",
    "patient_verification",
    str(data.patient_id),
    {"appointment_id": str(data.appointment_id) if data.appointment_id else None},
)
```

**Protection:**
- All token creation/usage is logged
- Enables security monitoring and forensics

**Attack Prevention:**
- ✅ **Detection**: Unusual patterns can be detected
- ✅ **Forensics**: Audit trail for security incidents

---

## Attack Scenarios & Mitigations

### Scenario 1: Attacker Guesses Token

**Attack:**
- Attacker tries random tokens to access patient data

**Mitigation:**
- ✅ **256-bit entropy**: 2^256 possible tokens = computationally infeasible
- ✅ **Rate limiting**: Limited attempts per IP
- ✅ **Masked data**: Even with valid token, only masked info shown
- ✅ **PIN required**: Full access requires PIN

**Result:** ❌ Attack fails

---

### Scenario 2: Attacker Intercepts Token in Email/Link

**Attack:**
- Attacker intercepts verification link sent to patient

**Mitigation:**
- ✅ **HTTPS**: Link transmitted over encrypted connection
- ✅ **Short expiry**: Token expires in 30 minutes
- ✅ **One-time use**: Token invalidated after first use
- ✅ **PIN required**: Attacker still needs PIN from patient's phone
- ✅ **Masked data**: Token alone only shows masked info

**Result:** ❌ Attack partially succeeds (sees masked data), but can't access full info without PIN

---

### Scenario 3: Attacker Compromises Database

**Attack:**
- Attacker gains access to database and reads `patient_verification_tokens` table

**Mitigation:**
- ✅ **Hashed tokens**: Only token hashes stored, not plaintext
- ✅ **Can't reverse hash**: SHA-256 is one-way function
- ✅ **Expired tokens**: Old tokens are expired
- ✅ **Used tokens**: Used tokens are marked and invalid
- ✅ **PIN still required**: Even with token, PIN needed

**Result:** ❌ Attack fails - can't use hashed tokens, and PIN is separate

---

### Scenario 4: Attacker Brute Forces PIN

**Attack:**
- Attacker has valid token and tries to guess PIN

**Mitigation:**
- ✅ **Rate limiting**: Limited attempts per phone/time
- ✅ **10-minute expiry**: PIN expires quickly
- ✅ **6-digit PIN**: 1M combinations, but limited attempts
- ✅ **Phone verification**: PIN sent to registered phone only

**Result:** ❌ Attack fails due to rate limiting and expiry

---

### Scenario 5: Attacker Uses Expired/Used Token

**Attack:**
- Attacker tries to use expired or already-used token

**Mitigation:**
- ✅ **Expiration check**: `expires_at < datetime.utcnow()`
- ✅ **Used check**: `used_at IS NOT NULL`
- ✅ **Application validation**: Both checks in application code

**Result:** ❌ Attack fails - token rejected

---

## Why RLS is Disabled

RLS is disabled because:

1. **Public Endpoints**: Endpoints are accessed without authentication
2. **Service Role Access**: Backend uses service role (bypasses RLS anyway)
3. **Application-Level Security**: Security is enforced in application code, not database
4. **Token-Based Access**: Access is controlled via token verification, not user identity

**This is secure because:**
- ✅ Tokens are cryptographically secure (can't be guessed)
- ✅ Tokens are hashed (can't be reverse-engineered)
- ✅ Tokens expire quickly (30 minutes)
- ✅ Tokens are one-time use
- ✅ PIN verification required
- ✅ Service role only access
- ✅ Rate limiting prevents brute force

---

## Security Best Practices

### For Developers

1. **Never log tokens**: Tokens should never appear in logs
2. **Use HTTPS only**: All token transmission must be encrypted
3. **Short expiry**: Keep token expiry short (30 minutes is good)
4. **One-time use**: Always mark tokens as used after successful operation
5. **Rate limiting**: Implement rate limiting on all verification endpoints
6. **Audit logging**: Log all token creation/usage for security monitoring

### For Production

1. **Remove token from response**: Line 869 in `app/routers/auth.py` has `token=token` - remove this in production
2. **Monitor for abuse**: Set up alerts for unusual token creation patterns
3. **Regular token cleanup**: Periodically delete expired/used tokens
4. **PIN complexity**: Consider increasing PIN length if needed
5. **SMS security**: Ensure SMS provider has proper security measures

---

## Comparison: RLS vs Application-Level Security

| Aspect | RLS (Database) | Application-Level (Current) |
|--------|----------------|---------------------------|
| **Access Control** | Based on user identity | Based on token verification |
| **Public Endpoints** | Requires workarounds | Works naturally |
| **Token-Based** | Not designed for tokens | Designed for tokens |
| **Flexibility** | Less flexible | More flexible |
| **Performance** | Database overhead | Application overhead |
| **Security** | Database-level | Application-level |

**For token-based systems, application-level security is more appropriate** because:
- Tokens don't map to user identities
- Public endpoints don't have user context
- Token verification is application logic, not database logic

---

## Summary

Patient verification tokens are **highly secure** despite RLS being disabled because:

1. ✅ **Cryptographically secure** token generation (256-bit entropy)
2. ✅ **Hashed storage** (SHA-256, can't reverse)
3. ✅ **Short expiry** (30 minutes)
4. ✅ **One-time use** (marked as used)
5. ✅ **PIN verification** (additional factor required)
6. ✅ **Service role only** (database access restricted)
7. ✅ **HTTPS encryption** (network protection)
8. ✅ **Rate limiting** (brute force prevention)
9. ✅ **Masked data** (limited info without PIN)
10. ✅ **Audit logging** (security monitoring)

**This is a defense-in-depth approach** - multiple layers of security ensure that even if one layer fails, others protect the system.
