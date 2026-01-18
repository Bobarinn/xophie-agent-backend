# Notifications Setup Guide

Complete setup guide for SMS and Email notifications using Twilio (SMS) and Resend (Email).

---

## Overview

The notification system supports:
- **SMS Notifications** via Twilio
- **Email Notifications** via Resend
- **Event-based triggers** for onboarding, appointments, location creation, etc.

---

## 1. Install Dependencies

Add the required packages to your `requirements.txt`:

```txt
twilio>=8.0.0
resend>=2.0.0
```

Then install:

```bash
pip install twilio resend
```

---

## 2. Environment Variables

Add the following to your `.env` file:

### Twilio Configuration (for SMS)

```env
# Twilio Account Credentials (from Twilio Console)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_twilio_auth_token_here
```

**How to get Twilio credentials:**
1. Sign up at https://www.twilio.com/
2. Go to Console Dashboard
3. Copy your **Account SID** and **Auth Token**
4. Purchase a phone number from Twilio (needed for sending SMS)

### Resend Configuration (for Email)

```env
# Resend API Key (from Resend Dashboard)
RESEND_API_KEY=re_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Default sender email (must be verified in Resend)
RESEND_FROM_EMAIL=noreply@yourdomain.com

# Default sender name (optional)
RESEND_FROM_NAME=Dental Office
```

**How to get Resend credentials:**
1. Sign up at https://resend.com/
2. Go to API Keys section
3. Create a new API key
4. Copy the API key (starts with `re_`)
5. Verify your domain or use Resend's test domain
6. Add a verified email address as `RESEND_FROM_EMAIL`

**Note:** For production, you should:
- Verify your own domain in Resend
- Use an email from your verified domain (e.g., `noreply@yourdomain.com`)
- Set up SPF, DKIM, and DMARC records (Resend will guide you)

---

## 3. Verify Configuration

The system will automatically check if services are configured:

- **SMS**: Checks for `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`
- **Email**: Checks for `RESEND_API_KEY` and `RESEND_FROM_EMAIL`

If not configured, notifications will be skipped gracefully (logged but not sent).

---

## 4. Available Notification Events

### Onboarding Completion

**Triggered when:** Organization onboarding is completed

**Sends:**
- Email to organization owner with welcome message and next steps

**Usage:**
```python
from app.utils.event_notifications import trigger_onboarding_completion_notification_background

trigger_onboarding_completion_notification_background(
    organization_id="org-uuid",
    organization_name="Smile Dental",
    owner_email="owner@example.com",
    owner_name="John Doe",
    location_name="Main Location",
)
```

**Already integrated in:** `POST /org/onboard`

---

### Appointment Booking

**Triggered when:** Appointment is created

**Sends:**
- SMS confirmation to patient (if phone number available)
- Email confirmation to patient (if email available)

**Usage:**
```python
from app.utils.event_notifications import send_appointment_booking_notification

results = await send_appointment_booking_notification(
    appointment_id="apt-uuid",
    organization_id="org-uuid",
    patient_id="patient-uuid",
    patient_name="Jane Doe",
    patient_phone="+1234567890",
    patient_email="jane@example.com",
    appointment_date="2024-01-20",
    appointment_time="10:00:00",
    provider_name="Dr. Smith",
    service_name="Cleaning",
    practice_name="Smile Dental",
    org_twilio_phone="+1987654321",
    send_sms=True,
    send_email=True,
)
```

**Already integrated in:** `POST /appointments` and `POST /appointments/agent`

---

### Appointment Cancellation

**Triggered when:** Appointment is cancelled

**Sends:**
- SMS notification to patient (if phone number available)
- Email notification to patient (if email available)

**Usage:**
```python
from app.utils.event_notifications import send_appointment_cancellation_notification

results = await send_appointment_cancellation_notification(
    appointment_id="apt-uuid",
    organization_id="org-uuid",
    patient_id="patient-uuid",
    patient_name="Jane Doe",
    patient_phone="+1234567890",
    patient_email="jane@example.com",
    appointment_date="2024-01-20",
    appointment_time="10:00:00",
    service_name="Cleaning",
    practice_name="Smile Dental",
    practice_phone="+1987654321",
    org_twilio_phone="+1987654321",
    cancellation_reason="Patient requested",
    send_sms=True,
    send_email=True,
)
```

**To integrate:** Add to `POST /appointments/{appointment_id}/cancel` and `POST /appointments/agent/cancel`

---

### Location Creation

**Triggered when:** New location is created

**Sends:**
- Email to organization owner notifying about new location and agent creation

**Usage:**
```python
from app.utils.event_notifications import trigger_location_created_notification_background

trigger_location_created_notification_background(
    organization_id="org-uuid",
    location_id="location-uuid",
    location_name="Downtown Location",
    owner_email="owner@example.com",
)
```

**Already integrated in:** `POST /locations`

---

## 5. Testing Notifications

### Test Email Sending

```python
from app.utils.email import send_email

success, message, email_id = await send_email(
    to_email="test@example.com",
    subject="Test Email",
    html_body="<h1>This is a test</h1>",
    text_body="This is a test",
)

print(f"Success: {success}, Message: {message}, ID: {email_id}")
```

### Test SMS Sending

```python
from app.utils.sms import send_sms

success, message, sms_sid = await send_sms(
    to_phone="+1234567890",
    message="This is a test SMS",
    from_phone="+1987654321",  # Your Twilio number
)

print(f"Success: {success}, Message: {message}, SID: {sms_sid}")
```

---

## 6. Customization

### Email Templates

Email templates are built in the notification functions. To customize:

1. **Onboarding Email**: Edit `send_onboarding_completion_notification()` in `app/utils/event_notifications.py`
2. **Appointment Email**: Edit `build_appointment_confirmation_email()` in `app/utils/email.py`
3. **Cancellation Email**: Edit `send_appointment_cancellation_notification()` in `app/utils/event_notifications.py`

### SMS Templates

SMS templates are built in the notification functions. To customize:

1. **Appointment SMS**: Edit `build_appointment_confirmation_message()` in `app/utils/sms.py`
2. **Cancellation SMS**: Edit `send_appointment_cancellation_notification()` in `app/utils/event_notifications.py`

---

## 7. Error Handling

The notification system is designed to be resilient:

- **Missing credentials**: Notifications are skipped, logged, but don't fail the main operation
- **Send failures**: Errors are logged and returned in the results dict
- **Background tasks**: Use fire-and-forget pattern, errors are logged but don't block

All notification attempts are logged to the audit log for compliance.

---

## 8. Production Checklist

- [ ] Twilio account created and phone number purchased
- [ ] Resend account created and domain verified
- [ ] Environment variables set in production `.env`
- [ ] Test email sent successfully
- [ ] Test SMS sent successfully
- [ ] SPF/DKIM/DMARC records configured for email domain (Resend)
- [ ] Monitor notification logs for errors
- [ ] Set up alerts for notification failures (optional)

---

## 9. Troubleshooting

### Email Not Sending

1. **Check Resend API key**: Verify `RESEND_API_KEY` is set correctly
2. **Check from email**: Verify `RESEND_FROM_EMAIL` is verified in Resend
3. **Check domain verification**: For production, ensure domain is verified
4. **Check logs**: Look for error messages in application logs

### SMS Not Sending

1. **Check Twilio credentials**: Verify `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`
2. **Check phone number**: Ensure organization has a Twilio phone number configured
3. **Check phone format**: Phone numbers should be in E.164 format (+1234567890)
4. **Check Twilio console**: Look for errors in Twilio message logs
5. **Check account balance**: Ensure Twilio account has sufficient balance

---

## 10. Cost Considerations

### Twilio SMS
- **Pricing**: ~$0.0075 per SMS in US (varies by country)
- **Free tier**: $15.50 credit for new accounts

### Resend Email
- **Pricing**: 
  - Free tier: 3,000 emails/month
  - Pro: $20/month for 50,000 emails
  - Pay-as-you-go: $0.30 per 1,000 emails after free tier
- **Free tier**: Perfect for development and small deployments

---

## 11. Security Best Practices

1. **Never commit API keys**: Keep all credentials in `.env` file (already in `.gitignore`)
2. **Rotate keys regularly**: Update API keys periodically
3. **Use environment-specific keys**: Different keys for dev/staging/production
4. **Monitor usage**: Set up alerts for unusual activity
5. **Rate limiting**: Already implemented in the API

---

## Support

- **Twilio Docs**: https://www.twilio.com/docs
- **Resend Docs**: https://resend.com/docs
- **Resend API Reference**: https://resend.com/docs/api-reference
