# Test Scripts

## test_notifications.py

Quick test script for Email and SMS integrations.

### Prerequisites

1. **Email (Resend):**
   - Set `RESEND_API_KEY` environment variable
   - Optionally set `RESEND_FROM_EMAIL` and `RESEND_FROM_NAME`

2. **SMS (Twilio):**
   - Set `TWILIO_ACCOUNT_SID` environment variable
   - Set `TWILIO_AUTH_TOKEN` environment variable
   - Have a Twilio phone number to send from

### Usage

#### Test Basic Email

```bash
python scripts/test_notifications.py --email test@example.com
```

#### Test Basic SMS

```bash
python scripts/test_notifications.py --sms +1234567890 --from-phone +1987654321
```

#### Test Both Email and SMS

```bash
python scripts/test_notifications.py \
  --email test@example.com \
  --sms +1234567890 \
  --from-phone +1987654321
```

#### Test Appointment Confirmation Email

```bash
python scripts/test_notifications.py --appointment-email test@example.com
```

#### Test Appointment Confirmation SMS

```bash
python scripts/test_notifications.py \
  --appointment-sms +1234567890 \
  --from-phone +1987654321
```

### Phone Number Format

Phone numbers should be in E.164 format:
- ✅ `+1234567890` (US number)
- ✅ `+442071234567` (UK number)
- ❌ `(123) 456-7890` (will be normalized, but better to use E.164)

### Examples

```bash
# Test email integration
python scripts/test_notifications.py --email your-email@example.com

# Test SMS integration
python scripts/test_notifications.py --sms +15551234567 --from-phone +15559876543

# Test everything
python scripts/test_notifications.py \
  --email your-email@example.com \
  --sms +15551234567 \
  --from-phone +15559876543 \
  --appointment-email your-email@example.com \
  --appointment-sms +15551234567
```

### Troubleshooting

**Email not sending:**
- Check that `RESEND_API_KEY` is set
- Verify the API key is valid in Resend dashboard
- Check Resend logs for delivery status

**SMS not sending:**
- Check that `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` are set
- Verify credentials in Twilio console
- Ensure the `--from-phone` number is a valid Twilio number
- Check Twilio logs for delivery status

**Import errors:**
- Make sure you're running from the project root directory
- Ensure all dependencies are installed: `pip install -r requirements.txt`
