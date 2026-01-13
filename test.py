# Download the helper library from https://www.twilio.com/docs/python/install
import os
from twilio.rest import Client

# Find your Account SID and Auth Token at twilio.com/console
# and set the environment variables. See http://twil.io/secure
account_sid = os.environ["TWILIO_ACCOUNT_SID"]
auth_token = os.environ["TWILIO_AUTH_TOKEN"]
client = Client(account_sid, auth_token)

locals = client.available_phone_numbers("US").local.list(
    exclude_all_address_required=True, sms_enabled=True, voice_enabled=True, limit=20, area_code=254
)

for record in locals:
    print(record.__dict__)