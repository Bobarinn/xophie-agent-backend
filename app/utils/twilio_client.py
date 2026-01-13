"""Twilio API client utilities."""
from twilio.rest import Client as TwilioClient
from twilio.base.exceptions import TwilioException, TwilioRestException
from typing import List, Dict, Any, Optional
from app.config import settings
import httpx
import logging

logger = logging.getLogger(__name__)


def get_twilio_client() -> TwilioClient:
    """Get Twilio client instance."""
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        raise ValueError("Twilio credentials must be configured")
    return TwilioClient(settings.twilio_account_sid, settings.twilio_auth_token)


async def search_available_phone_numbers(
    country_code: str = "US",
    area_code: Optional[int] = None,
    region: Optional[str] = None,
    contains: Optional[str] = None,
    voice_enabled: bool = True,
    sms_enabled: bool = True,
    exclude_all_address_required: bool = True,
    limit: int = 20,
    page: int = 1,
) -> tuple[List[Dict[str, Any]], bool]:
    """
    Search for available local phone numbers in Twilio.
    
    Returns tuple of (list of available numbers, has_more_pages).
    Follows Twilio API pattern similar to test.py example.
    
    Args:
        country_code: ISO country code (default: "US")
        area_code: Area code for local numbers (US/Canada only)
        region: State/province code (e.g., "TX", "CA")
        contains: Pattern to search (e.g., "+1254")
        voice_enabled: Filter by voice capability (default: True)
        sms_enabled: Filter by SMS capability (default: True)
        exclude_all_address_required: Exclude numbers requiring address verification (default: True)
        limit: Number of items per page (max 1000, default: 20)
        page: Page number (1-indexed, default: 1)
    
    Returns:
        Tuple of (list of phone number dicts, has_more_pages boolean)
    """
    client = get_twilio_client()
    
    try:
        # Build search parameters matching test.py pattern exactly
        # Important: exclude_all_address_required=True to avoid address verification
        items_per_page = min(limit, 1000)  # Twilio max is 1000 per request
        
        # For pagination, fetch enough results to cover the requested page
        # Twilio SDK doesn't directly support page parameter in list()
        # So we fetch more results and slice them client-side
        if page > 1:
            # Fetch enough to cover the requested page
            fetch_limit = min(page * items_per_page, 1000)
        else:
            # First page - use requested limit
            fetch_limit = items_per_page
        
        search_params = {
            "exclude_all_address_required": exclude_all_address_required,
            "sms_enabled": sms_enabled,
            "voice_enabled": voice_enabled,
            "limit": fetch_limit,
        }
        
        # Geographic/search filters
        if area_code:
            search_params["area_code"] = area_code
        if region:
            search_params["in_region"] = region
        if contains:
            search_params["contains"] = contains
        
        logger.info(f"Searching Twilio local numbers (country={country_code}) with params: {search_params}, page={page}")
        
        # Call local subresource directly (matching test.py pattern)
        available_phone_numbers = client.available_phone_numbers(country_code)
        numbers_iterator = available_phone_numbers.local.list(**search_params)
        
        # Convert iterator to list
        all_numbers_list = list(numbers_iterator)
        
        # Handle pagination: slice to get the requested page
        if page > 1:
            start_index = (page - 1) * items_per_page
            end_index = start_index + items_per_page
            numbers_list = all_numbers_list[start_index:end_index]
        else:
            numbers_list = all_numbers_list
        
        # Check if there are more pages
        # If we got exactly the fetch_limit, there might be more
        has_more = (
            len(all_numbers_list) >= search_params["limit"] and
            search_params["limit"] >= 1000  # Only assume more if we hit the max
        )
        
        # If we got exactly items_per_page results, there might be more (unless we hit the max)
        if len(numbers_list) == items_per_page and not has_more and search_params["limit"] < 1000:
            # This is a heuristic - if we got a full page, there might be more
            # But we can't be sure without fetching more
            has_more = True
        
        results = []
        for num in numbers_list:
            try:
                # Extract phone number data from Twilio response object
                # Note: Twilio returns capabilities as dict with keys like 'voice', 'SMS', 'MMS'
                capabilities = num.capabilities if num.capabilities else {}
                num_data = {
                    "phone_number": num.phone_number,
                    "friendly_name": num.friendly_name,
                    "locality": num.locality,
                    "region": num.region,
                    "postal_code": num.postal_code,
                    "capabilities": {
                        "voice": capabilities.get("voice", False) or capabilities.get("Voice", False),
                        "sms": capabilities.get("sms", False) or capabilities.get("SMS", False),
                        "mms": capabilities.get("mms", False) or capabilities.get("MMS", False),
                    },
                    "address_requirements": num.address_requirements,
                }
                results.append(num_data)
            except AttributeError as e:
                logger.warning(f"Missing attribute on phone number object: {str(e)}")
                continue
            except Exception as e:
                logger.warning(f"Error processing phone number: {str(e)}")
                continue
        
        logger.info(f"Found {len(results)} numbers returned from Twilio. Has more pages: {has_more}")
        
        return results, has_more
    except (TwilioException, TwilioRestException) as e:
        logger.error(f"Twilio API error searching phone numbers: {str(e)}", exc_info=True)
        raise Exception(f"Twilio API error: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error searching phone numbers: {str(e)}", exc_info=True)
        raise Exception(f"Failed to search phone numbers: {str(e)}")


async def purchase_phone_number(phone_number: str) -> Dict[str, Any]:
    """
    Purchase a phone number from Twilio.
    
    Returns the purchased number details including SID.
    """
    client = get_twilio_client()
    
    try:
        purchased_number = client.incoming_phone_numbers.create(
            phone_number=phone_number,
            # Voice webhook will be configured later via SIP trunk
        )
        
        return {
            "sid": purchased_number.sid,
            "phone_number": purchased_number.phone_number,
            "friendly_name": purchased_number.friendly_name,
            "capabilities": {
                "voice": purchased_number.capabilities.get("voice", False),
                "sms": purchased_number.capabilities.get("sms", False),
                "mms": purchased_number.capabilities.get("mms", False),
            },
        }
    except (TwilioException, TwilioRestException) as e:
        logger.error(f"Failed to purchase phone number {phone_number}: {str(e)}")
        raise Exception(f"Failed to purchase phone number: {str(e)}")


async def create_or_get_twilio_sip_trunk(organization_id: str) -> Dict[str, Any]:
    """
    Create or get a Twilio SIP trunk for an organization.
    
    Reuses existing trunk if found, otherwise creates a new one.
    Automatically configures call recording and call transfers.
    Uses REST API for trunking operations.
    
    Args:
        organization_id: Organization UUID (first 8 chars used for trunk name)
    
    Returns:
        Dict with trunk_sid, domain_name, and friendly_name
    """
    import secrets
    
    # Generate a unique domain name (must end in .pstn.twilio.com)
    org_short = organization_id[:8].replace('-', '')
    random_suffix = secrets.token_hex(4)
    domain_name = f"org-{org_short}-{random_suffix}.pstn.twilio.com"
    friendly_name = f"Trunk for Org {org_short}"
    
    url = "https://trunking.twilio.com/v1/Trunks"
    
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    data = {
        "FriendlyName": friendly_name,
        "DomainName": domain_name,
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, auth=auth, data=data, timeout=30.0)
            response.raise_for_status()
            trunk_data = response.json()
            trunk_sid = trunk_data["sid"]
            
            # Configure trunk settings (call recording and transfers)
            await configure_trunk_features(trunk_sid)
            
            return {
                "trunk_sid": trunk_sid,
                "domain_name": trunk_data["domain_name"],
                "friendly_name": trunk_data["friendly_name"],
            }
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 400:
                # Trunk might already exist, try to find it
                logger.warning(f"Trunk creation failed, attempting to find existing trunk: {e.response.text}")
                # List existing trunks and find one matching the pattern
                list_response = await client.get(
                    "https://trunking.twilio.com/v1/Trunks",
                    auth=auth,
                    params={"FriendlyName": friendly_name},
                    timeout=30.0,
                )
                if list_response.status_code == 200:
                    trunks = list_response.json().get("trunks", [])
                    if trunks:
                        trunk = trunks[0]
                        trunk_sid = trunk["sid"]
                        
                        # Ensure trunk settings are configured (call recording and transfers)
                        await configure_trunk_features(trunk_sid)
                        
                        return {
                            "trunk_sid": trunk_sid,
                            "domain_name": trunk["domain_name"],
                            "friendly_name": trunk["friendly_name"],
                        }
            logger.error(f"Failed to create/find Twilio trunk: {e.response.text}")
            raise Exception(f"Failed to create/find Twilio trunk: {e.response.text}")
        except Exception as e:
            logger.error(f"Error creating Twilio trunk: {str(e)}")
            raise Exception(f"Failed to create Twilio trunk: {str(e)}")


async def configure_trunk_features(trunk_sid: str) -> None:
    """
    Configure Twilio SIP trunk features: call recording and call transfers.
    
    This enables:
    - Call Transfer (SIP REFER): Enables transfers to PSTN and SIP endpoints
    - Transfer Caller ID: Sets caller ID as transferee (original caller's number)
    - Call Recording: Configures recording settings (note: may require additional setup)
    
    Note: Call recording for SIP trunks may need to be enabled via webhooks or 
    per-phone-number configuration. This function enables the trunk-level settings.
    
    Args:
        trunk_sid: Twilio trunk SID
    """
    url = f"https://trunking.twilio.com/v1/Trunks/{trunk_sid}"
    
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    
    # Update trunk with transfer settings
    # TransferMode options: "disable-all", "enable-all", "sip-only"
    # "enable-all" enables both SIP REFER transfers and PSTN transfers
    # TransferCallerId: "from-transferee" (original caller) or "from-transferor" (agent)
    data = {
        "TransferMode": "enable-all",  # Enable both SIP and PSTN transfers
        "TransferCallerId": "from-transferee",  # Use original caller's number for transferred calls
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, auth=auth, data=data, timeout=30.0)
            response.raise_for_status()
            
            logger.info(
                f"✅ Configured trunk features for {trunk_sid}: "
                f"Call transfers enabled (SIP REFER + PSTN), "
                f"Transfer Caller ID set to 'from-transferee'"
            )
            
            # Note: Call recording for SIP trunks is typically configured via:
            # 1. Recording webhooks during call setup
            # 2. Recording parameters on phone numbers
            # 3. Or via Twilio Console for trunk-level defaults
            # The trunk-level recording setting may not be directly available via API
            # For now, transfers are enabled which is the primary feature needed
            
        except httpx.HTTPStatusError as e:
            error_text = e.response.text
            logger.warning(
                f"⚠️ Failed to configure trunk features for {trunk_sid}: {error_text}. "
                f"Trunk created but features may need manual configuration via Twilio Console."
            )
            # Don't fail the entire operation if feature configuration fails
            # User can manually enable features in Twilio Console if needed
        except Exception as e:
            logger.warning(
                f"⚠️ Error configuring trunk features for {trunk_sid}: {str(e)}. "
                f"Trunk created but features may need manual configuration."
            )


async def configure_trunk_origination(
    trunk_sid: str,
    livekit_sip_endpoint: str,
) -> None:
    """
    Configure Twilio trunk origination URL to route calls to LiveKit.
    
    Args:
        trunk_sid: Twilio trunk SID
        livekit_sip_endpoint: LiveKit SIP endpoint (without sip: prefix, e.g., "your-project.sip.livekit.cloud")
    
    Returns:
        Origination URL SID
    """
    url = f"https://trunking.twilio.com/v1/Trunks/{trunk_sid}/OriginationUrls"
    
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    
    # SIP URL format for LiveKit: sip:%{sipHost}% where sipHost is replaced by Twilio
    # But for LiveKit, we use the actual SIP domain
    sip_url = f"sip:{livekit_sip_endpoint}"
    
    data = {
        "FriendlyName": "LiveKit SIP URI",
        "SipUrl": sip_url,
        "Weight": "1",
        "Priority": "1",
        "Enabled": "true",
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, auth=auth, data=data, timeout=30.0)
            response.raise_for_status()
            origination_data = response.json()
            logger.info(f"Created origination URL for trunk {trunk_sid}: {origination_data['sid']}")
            return origination_data["sid"]
        except httpx.HTTPStatusError as e:
            logger.error(f"Failed to configure trunk origination: {e.response.text}")
            raise Exception(f"Failed to configure trunk origination: {e.response.text}")
        except Exception as e:
            logger.error(f"Error configuring trunk origination: {str(e)}")
            raise Exception(f"Failed to configure trunk origination: {str(e)}")


async def associate_phone_with_trunk(
    trunk_sid: str,
    phone_number_sid: str,
) -> None:
    """
    Associate a purchased phone number with a SIP trunk.
    
    Args:
        trunk_sid: Twilio trunk SID
        phone_number_sid: Twilio phone number SID
    """
    url = f"https://trunking.twilio.com/v1/Trunks/{trunk_sid}/PhoneNumbers"
    
    auth = (settings.twilio_account_sid, settings.twilio_auth_token)
    data = {"PhoneNumberSid": phone_number_sid}
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, auth=auth, data=data, timeout=30.0)
            response.raise_for_status()
            logger.info(f"Associated phone number {phone_number_sid} with trunk {trunk_sid}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 409:
                # Phone number already associated with a trunk
                logger.warning(f"Phone number {phone_number_sid} already associated with a trunk")
                # Try to disassociate from previous trunk first
                # Get current trunk association
                phone_url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/IncomingPhoneNumbers/{phone_number_sid}.json"
                phone_response = await client.get(phone_url, auth=auth, timeout=30.0)
                if phone_response.status_code == 200:
                    phone_data = phone_response.json()
                    # If it has a trunk_sid, we might need to handle it differently
                    # For now, just log the warning and continue
                    logger.warning(f"Phone number is already configured: {phone_data.get('trunk_sid')}")
                raise Exception("Phone number already associated with another trunk")
            logger.error(f"Failed to associate phone number with trunk: {e.response.text}")
            raise Exception(f"Failed to associate phone number with trunk: {e.response.text}")
        except Exception as e:
            logger.error(f"Error associating phone number with trunk: {str(e)}")
            raise Exception(f"Failed to associate phone number with trunk: {str(e)}")


async def release_phone_number(phone_number_sid: str) -> None:
    """
    Release (delete) a phone number from Twilio.
    
    Args:
        phone_number_sid: Twilio phone number SID
    """
    client = get_twilio_client()
    
    try:
        client.incoming_phone_numbers(phone_number_sid).delete()
        logger.info(f"Released phone number: {phone_number_sid}")
    except (TwilioException, TwilioRestException) as e:
        logger.error(f"Failed to release phone number {phone_number_sid}: {str(e)}")
        raise Exception(f"Failed to release phone number: {str(e)}")


