# Twilio A2P 10DLC Setup Guide

## What is A2P 10DLC?

A2P (Application-to-Person) 10DLC (10-Digit Long Code) is a regulatory requirement in the United States for sending SMS messages to US phone numbers from US phone numbers.

**Important:** If you're sending SMS to US numbers from a US number, you **must** complete A2P 10DLC registration, or your messages will fail with error code 30034.

## Error 30034 Explained

When you see error 30034 in Twilio:
- **Error:** Messages sent to US numbers will not be delivered if they are sent from numbers that are not associated with an approved A2P 10DLC Campaign
- **Cause:** Your US 10DLC number is not registered with an A2P campaign
- **Solution:** Complete A2P 10DLC registration

## Solutions

### Option 1: Register for A2P 10DLC (Recommended for Production)

This is required if you want to send SMS to US numbers from US numbers in production.

**Steps:**

1. **Go to Twilio Console:**
   - Visit: https://console.twilio.com/us1/develop/sms/regulatory-compliance/a2p-onboarding

2. **Complete Registration:**
   - Register your business
   - Create a Brand (your business entity)
   - Create a Campaign (what you're sending messages for)
   - Associate your phone number with the campaign

3. **Wait for Approval:**
   - Brand registration: Usually instant
   - Campaign approval: Can take 1-3 business days

**Guides:**
- [How to register for A2P 10DLC](https://support.twilio.com/hc/en-us/articles/1260801864489-How-do-I-register-to-use-A2P-10DLC-messaging-)
- [How to check registration status](https://support.twilio.com/hc/en-us/articles/4418081745179-How-do-I-check-that-I-have-completed-US-A2P-10DLC-registration-)
- [Video: Resolving Error 30034](https://twil.io/resolve30034)

### Option 2: Use a Toll-Free Number (No Registration Needed)

Toll-Free numbers (800, 888, 877, 866, 855, 844) don't require A2P 10DLC registration.

**Steps:**
1. Purchase a Toll-Free number in Twilio Console
2. Use it as your `from_phone` when sending SMS
3. No registration needed!

**Limitations:**
- Slightly higher cost per message
- May have lower throughput limits

### Option 3: Use a Short Code (Requires Approval)

Short codes (5-6 digit numbers) are approved for high-volume messaging but require Twilio approval.

**Steps:**
1. Request a short code from Twilio
2. Complete approval process (can take weeks)
3. Use for high-volume messaging

**Best for:** High-volume messaging campaigns

### Option 4: Send to Non-US Numbers

A2P 10DLC only applies to US-to-US messaging. If you're sending to international numbers, no registration is needed.

## Testing Without A2P 10DLC

If you need to test SMS functionality before completing A2P 10DLC registration:

1. **Use a Toll-Free number** (no registration needed)
2. **Send to international numbers** (no A2P 10DLC required)
3. **Use Twilio's test credentials** (for development only)

## Quick Check: Do I Need A2P 10DLC?

- ✅ **Yes, you need it if:**
  - Sending SMS to US numbers
  - Using a US 10DLC number as sender
  - Production environment

- ❌ **No, you don't need it if:**
  - Using a Toll-Free number
  - Sending to non-US numbers
  - Using a Short Code (has its own approval process)

## Registration Checklist

1. [ ] Go to Twilio Console → A2P 10DLC Onboarding
2. [ ] Register your Business/Brand
3. [ ] Create a Campaign
4. [ ] Associate your phone number with the campaign
5. [ ] Wait for campaign approval (1-3 business days)
6. [ ] Test sending SMS

## Cost Considerations

- **A2P 10DLC Registration:** Free
- **Campaign Registration:** Free
- **Monthly Brand Fee:** ~$4/month per brand
- **Campaign Fee:** ~$10/month per campaign
- **Per-Message Cost:** Standard SMS rates apply

## Troubleshooting

### "Campaign not approved yet"
- Wait 1-3 business days for approval
- Check campaign status in Twilio Console

### "Brand registration failed"
- Ensure business information is accurate
- Verify business entity details

### "Number not associated with campaign"
- Make sure you've added your number to the campaign
- Check Messaging Service configuration

## Resources

- [Twilio A2P 10DLC Documentation](https://www.twilio.com/docs/messaging/a2p-10dlc)
- [A2P 10DLC Console](https://console.twilio.com/us1/develop/sms/regulatory-compliance/a2p-onboarding)
- [Error 30034 Support Article](https://support.twilio.com/hc/en-us/articles/1260801864489)
- [Resolve Error 30034 Video](https://twil.io/resolve30034)

## For This Project

If you're building a dental appointment system:

1. **For Production:** Complete A2P 10DLC registration
   - Brand: Your dental practice name
   - Campaign: "Appointment Notifications" or "Healthcare Communications"

2. **For Testing:** Use a Toll-Free number or send to international numbers

3. **Update your code:** Once registered, your existing code will work automatically - no code changes needed!
