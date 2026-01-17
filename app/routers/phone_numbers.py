"""Phone number routes for Twilio and LiveKit integration with caching."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from typing import Optional
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.schemas.phone_number import (
    PhoneNumberPurchaseRequest,
    PhoneNumberResponse,
    AvailablePhoneNumber,
    PhoneNumberSearchResponse,
    PaginationMeta,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.twilio_client import (
    search_available_phone_numbers,
    purchase_phone_number,
    create_or_get_twilio_sip_trunk,
    configure_trunk_origination,
    associate_phone_with_trunk,
    release_phone_number,
)
from app.utils.livekit_client import (
    create_inbound_trunk,
    create_dispatch_rule,
    delete_inbound_trunk,
    delete_dispatch_rule,
)
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_phone_numbers_cache,
    CACHE_TTL,
)
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/phone-numbers", tags=["phone-numbers"])


@router.get("/search", response_model=PhoneNumberSearchResponse)
async def search_phone_numbers(
    country_code: str = "US",
    area_code: Optional[int] = None,
    region: Optional[str] = None,
    contains: Optional[str] = None,
    voice_enabled: bool = True,
    sms_enabled: bool = True,
    exclude_all_address_required: bool = True,
    page: int = 1,
    limit: int = 20,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("phone_number:read")),
):
    """
    Search for available local phone numbers in Twilio with pagination support.
    
    This endpoint allows users to search for phone numbers before purchasing.
    Returns a paginated list of available numbers with their details (capabilities, location, etc.).
    
    Args:
        country_code: ISO country code (default: "US")
        area_code: Area code for local numbers (US/Canada only)
        region: State/province code (e.g., "TX", "CA")
        contains: Pattern to search (e.g., "+1254")
        voice_enabled: Filter by voice capability (default: True)
        sms_enabled: Filter by SMS capability (default: True)
        exclude_all_address_required: Exclude numbers requiring address verification (default: True)
        page: Page number (1-indexed, default: 1)
        limit: Number of results per page (default: 20, max: 1000)
    """
    # Validate pagination parameters
    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page must be >= 1",
        )
    if limit < 1 or limit > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Limit must be between 1 and 1000",
        )
    
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Twilio is not configured. Please contact administrator.",
        )
    
    try:
        available_numbers_data, has_more = await search_available_phone_numbers(
            country_code=country_code,
            area_code=area_code,
            region=region,
            contains=contains,
            voice_enabled=voice_enabled,
            sms_enabled=sms_enabled,
            exclude_all_address_required=exclude_all_address_required,
            limit=limit,
            page=page,
        )
        
        # Convert to Pydantic models
        available_numbers = [
            AvailablePhoneNumber(**num) for num in available_numbers_data
        ]
        
        # Build pagination metadata
        pagination = PaginationMeta(
            page=page,
            limit=limit,
            total_count=None,  # Twilio doesn't provide total count easily
            has_next=has_more,
            has_previous=page > 1,
            total_pages=None,  # Can't calculate without total_count
        )
        
        return PhoneNumberSearchResponse(
            available_numbers=available_numbers,
            count=len(available_numbers),
            pagination=pagination,
        )
    except Exception as e:
        logger.error(f"Failed to search phone numbers: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search phone numbers: {str(e)}",
        )


@router.post("/purchase", response_model=PhoneNumberResponse, status_code=status.HTTP_201_CREATED)
async def purchase_and_configure_phone_number(
    data: PhoneNumberPurchaseRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("phone_number:write")),
):
    """
    Purchase a phone number from Twilio and configure it for LiveKit.
    
    This endpoint performs the following operations:
    1. Checks if organization already has an active phone number (only one allowed)
    2. Purchases the phone number from Twilio
    3. Creates or retrieves a Twilio SIP trunk
    4. Associates the phone number with the trunk
    5. Configures trunk origination to route calls to LiveKit
    6. Creates an inbound trunk in LiveKit
    7. Creates a dispatch rule in LiveKit with organization_id and agent_id metadata
    8. Stores everything in the database
    
    The dispatch rule will route calls to rooms with metadata/attributes containing:
    - organization_id: For identifying the organization
    - agent_id: For identifying which agent to use
    - phone_number: The number that was called
    
    Your LiveKit agent can read these attributes from the room metadata to identify
    which organization and agent configuration to use.
    
    IMPORTANT: Each location can only have ONE active phone number at a time.
    To purchase a new number for a location, you must first release the existing active number.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    if not data.location_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="location_id is required to purchase a phone number",
        )

    # Check if location already has an active phone number
    async with get_admin_scoped_client() as client:
        existing_phones = await client.select(
            "phone_numbers",
            filters={
                "organization_id": str(user.organization_id),
                "location_id": str(data.location_id),
                "status": "active",
            },
            limit=1,
        )
        
        if existing_phones:
            existing_phone = existing_phones[0]
            logger.warning(
                f"Purchase blocked: Location {data.location_id} already has active phone number: {existing_phone.get('phone_number')}"
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Location already has an active phone number: {existing_phone.get('phone_number')}. "
                    "Only one active phone number per location is allowed. "
                    "Please release the existing phone number before purchasing a new one."
                ),
            )
        
        logger.info(f"Validation passed: Location {data.location_id} has no active phone numbers. Proceeding with purchase.")
    
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        missing = []
        if not settings.twilio_account_sid:
            missing.append("TWILIO_ACCOUNT_SID")
        if not settings.twilio_auth_token:
            missing.append("TWILIO_AUTH_TOKEN")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Twilio is not configured. Missing: {', '.join(missing)}. Please add these to your .env file.",
        )
    
    if not settings.livekit_url or not settings.livekit_api_key or not settings.livekit_api_secret:
        missing = []
        if not settings.livekit_url:
            missing.append("LIVEKIT_URL")
        if not settings.livekit_api_key:
            missing.append("LIVEKIT_API_KEY")
        if not settings.livekit_api_secret:
            missing.append("LIVEKIT_API_SECRET")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LiveKit is not configured. Missing: {', '.join(missing)}. Please add these to your .env file. You can find these in your LiveKit Cloud project settings.",
        )
    
    # Handle LIVEKIT_SIP_DOMAIN - remove 'sip:' prefix if present
    livekit_sip_domain = settings.livekit_sip_domain
    if livekit_sip_domain:
        # Remove 'sip:' prefix if present
        if livekit_sip_domain.startswith("sip:"):
            livekit_sip_domain = livekit_sip_domain[4:]  # Remove 'sip:' prefix
            logger.info(f"Removed 'sip:' prefix from LIVEKIT_SIP_DOMAIN. Using: {livekit_sip_domain}")
    else:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="LIVEKIT_SIP_DOMAIN must be configured. This should be your LiveKit SIP domain without the 'sip:' prefix (e.g., 'your-project.sip.livekit.cloud'). You can find this in your LiveKit Cloud project settings.",
        )
    
    # Validate location access
    async with get_user_scoped_client(user.access_token) as client:
        await ensure_location_access(user, client, str(data.location_id))

    # Get or validate agent_id
    agent_id = data.agent_id
    if agent_id:
        # Verify agent belongs to organization
        async with get_user_scoped_client(user.access_token) as client:
            agents = await client.select(
                "agents",
                filters={
                    "agent_id": agent_id,
                    "organization_id": str(user.organization_id),
                },
                limit=1,
            )
            if not agents:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Agent '{agent_id}' not found in your organization",
                )
    else:
        # Get default agent for organization
        async with get_user_scoped_client(user.access_token) as client:
            agents = await client.select(
                "agents",
                filters={"organization_id": str(user.organization_id)},
                limit=1,
            )
            if agents:
                agent_id = agents[0]["agent_id"]
            else:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No agent found. Please create an agent first or specify agent_id.",
                )
    
    async with get_admin_scoped_client() as client:
        twilio_phone_sid = None
        twilio_trunk_sid = None
        livekit_trunk_id = None
        dispatch_rule_id = None
        
        try:
            # Step 1: Purchase phone number from Twilio
            logger.info(f"📞 Purchasing phone number: {data.phone_number}")
            twilio_number = await purchase_phone_number(data.phone_number)
            twilio_phone_sid = twilio_number["sid"]
            
            # Step 2: Create or get Twilio SIP trunk
            logger.info(f"🔗 Creating/retrieving Twilio SIP trunk for organization {user.organization_id}")
            twilio_trunk = await create_or_get_twilio_sip_trunk(str(user.organization_id))
            twilio_trunk_sid = twilio_trunk["trunk_sid"]
            
            # Step 3: Configure trunk origination to route to LiveKit
            logger.info(f"🔧 Configuring trunk origination to LiveKit: {livekit_sip_domain}")
            await configure_trunk_origination(twilio_trunk_sid, livekit_sip_domain)
            
            # Step 4: Associate phone number with trunk
            logger.info(f"📎 Associating phone number {twilio_phone_sid} with trunk {twilio_trunk_sid}")
            await associate_phone_with_trunk(twilio_trunk_sid, twilio_phone_sid)
            
            # Step 5: Create inbound trunk in LiveKit
            logger.info(f"🎯 Creating LiveKit inbound trunk for {data.phone_number}")
            livekit_trunk = await create_inbound_trunk(data.phone_number)
            livekit_trunk_id = livekit_trunk["sip_trunk_id"]
            
            # Step 6: Create dispatch rule in LiveKit with org/agent metadata
            logger.info(f"📋 Creating LiveKit dispatch rule with org={user.organization_id}, agent={agent_id}")
            dispatch_rule = await create_dispatch_rule(
                organization_id=str(user.organization_id),
                agent_id=agent_id,
                phone_number=data.phone_number,
                trunk_ids=[livekit_trunk_id],  # Match only this trunk
                location_id=str(data.location_id),
            )
            dispatch_rule_id = dispatch_rule["sip_dispatch_rule_id"]
            
            # Step 7: Store in database
            logger.info("💾 Storing phone number record in database")
            phone_records = await client.insert(
                "phone_numbers",
                {
                    "organization_id": str(user.organization_id),
                    "location_id": str(data.location_id),
                    "agent_id": agent_id,
                    "phone_number": data.phone_number,
                    "twilio_phone_number_sid": twilio_phone_sid,
                    "twilio_trunk_sid": twilio_trunk_sid,
                    "twilio_account_sid": settings.twilio_account_sid,
                    "country_code": data.country_code,
                    "capabilities": twilio_number.get("capabilities", {}),
                    "livekit_inbound_trunk_id": livekit_trunk_id,
                    "livekit_dispatch_rule_id": dispatch_rule_id,
                    "status": "active",
                    "monthly_cost": None,  # Could fetch from Twilio pricing API if needed
                },
            )
            
            if not phone_records:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to store phone number record",
                )
            
            phone_record = phone_records[0]
            
            log_audit(
                user,
                "/phone-numbers/purchase",
                "create",
                "phone_number",
                str(phone_record["phone_number_id"]),
            )
            
            # Invalidate cache
            await invalidate_phone_numbers_cache(str(user.organization_id))
            
            logger.info(f"✅ Successfully purchased and configured phone number: {data.phone_number}")
            
            return PhoneNumberResponse(**phone_record)
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            # Cleanup on failure (try to release resources)
            logger.error(f"❌ Error purchasing phone number: {str(e)}")
            
            # Attempt cleanup (best effort, don't fail if cleanup fails)
            try:
                if livekit_trunk_id:
                    logger.info(f"🧹 Cleaning up LiveKit inbound trunk: {livekit_trunk_id}")
                    await delete_inbound_trunk(livekit_trunk_id)
            except Exception as cleanup_error:
                logger.warning(f"Failed to cleanup LiveKit trunk: {cleanup_error}")
            
            try:
                if dispatch_rule_id:
                    logger.info(f"🧹 Cleaning up LiveKit dispatch rule: {dispatch_rule_id}")
                    await delete_dispatch_rule(dispatch_rule_id)
            except Exception as cleanup_error:
                logger.warning(f"Failed to cleanup LiveKit dispatch rule: {cleanup_error}")
            
            try:
                if twilio_phone_sid:
                    logger.info(f"🧹 Releasing Twilio phone number: {twilio_phone_sid}")
                    await release_phone_number(twilio_phone_sid)
            except Exception as cleanup_error:
                logger.warning(f"Failed to release Twilio phone number: {cleanup_error}")
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to purchase and configure phone number: {str(e)}",
            )


@router.get("", response_model=list[PhoneNumberResponse])
async def list_phone_numbers(
    location_id: Optional[UUID] = None,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("phone_number:read")),
):
    """
    List all phone numbers for the organization.
    
    Response is cached for 10 minutes. Cache is invalidated on purchase/release.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    org_id = str(user.organization_id)
    cache_key = entity_cache_key(
        "phone_numbers",
        org_id,
        suffix="list",
        location_id=str(location_id) if location_id else None,
    )
    
    # Try cache first
    cached_data = await _cache.get(cache_key)
    if cached_data is not None:
        logger.debug(f"Cache hit: phone_numbers list for org {org_id}")
        return cached_data
    
    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": org_id, **location_filters}
        phone_numbers = await client.select(
            "phone_numbers",
            filters=filters,
            order="purchased_at.desc",
        )
    
    result = [PhoneNumberResponse(**pn) for pn in phone_numbers]
    
    # Cache the result
    await _cache.set(cache_key, result, CACHE_TTL["phone_numbers"])
    
    return result


@router.get("/{phone_number_id}", response_model=PhoneNumberResponse)
async def get_phone_number(
    phone_number_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("phone_number:read")),
):
    """Get details of a specific phone number."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        phone_numbers = await client.select(
            "phone_numbers",
            filters={
                "phone_number_id": str(phone_number_id),
                "organization_id": str(user.organization_id),
            },
            limit=1,
        )
    
    if not phone_numbers:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Phone number not found",
        )

    async with get_user_scoped_client(user.access_token) as client:
        location_value = phone_numbers[0].get("location_id")
        if location_value:
            await ensure_location_access(user, client, str(location_value))

    return PhoneNumberResponse(**phone_numbers[0])


@router.delete("/{phone_number_id}", status_code=status.HTTP_204_NO_CONTENT)
async def release_phone_number_endpoint(
    phone_number_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("phone_number:write")),
):
    """
    Release a phone number (delete from Twilio, LiveKit, and database).
    
    WARNING: This will release the phone number and all associated resources.
    This action cannot be undone.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_admin_scoped_client() as client:
        # Get phone number details
        phone_numbers = await client.select(
            "phone_numbers",
            filters={
                "phone_number_id": str(phone_number_id),
                "organization_id": str(user.organization_id),
            },
        )
        
        if not phone_numbers:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Phone number not found",
            )
        
        phone_record = phone_numbers[0]
        twilio_phone_sid = phone_record.get("twilio_phone_number_sid")
        livekit_trunk_id = phone_record.get("livekit_inbound_trunk_id")
        dispatch_rule_id = phone_record.get("livekit_dispatch_rule_id")
        
        # Cleanup in reverse order of creation
        errors = []
        
        # Delete dispatch rule from LiveKit
        if dispatch_rule_id:
            try:
                logger.info(f"🗑️ Deleting LiveKit dispatch rule: {dispatch_rule_id}")
                await delete_dispatch_rule(dispatch_rule_id)
            except Exception as e:
                logger.error(f"Failed to delete LiveKit dispatch rule: {str(e)}")
                errors.append(f"Failed to delete LiveKit dispatch rule: {str(e)}")
        
        # Delete inbound trunk from LiveKit
        if livekit_trunk_id:
            try:
                logger.info(f"🗑️ Deleting LiveKit inbound trunk: {livekit_trunk_id}")
                await delete_inbound_trunk(livekit_trunk_id)
            except Exception as e:
                logger.error(f"Failed to delete LiveKit inbound trunk: {str(e)}")
                errors.append(f"Failed to delete LiveKit inbound trunk: {str(e)}")
        
        # Release phone number from Twilio
        if twilio_phone_sid:
            try:
                logger.info(f"🗑️ Releasing Twilio phone number: {twilio_phone_sid}")
                await release_phone_number(twilio_phone_sid)
            except Exception as e:
                logger.error(f"Failed to release Twilio phone number: {str(e)}")
                errors.append(f"Failed to release Twilio phone number: {str(e)}")
        
        # Delete from database
        try:
            await client.delete(
                "phone_numbers",
                {"phone_number_id": str(phone_number_id)},
            )
        except Exception as e:
            logger.error(f"Failed to delete phone number from database: {str(e)}")
            errors.append(f"Failed to delete from database: {str(e)}")
        
        if errors:
            # Some cleanup failed, but continue
            logger.warning(f"Phone number released with some cleanup errors: {errors}")
        
        log_audit(
            user,
            f"/phone-numbers/{phone_number_id}",
            "delete",
            "phone_number",
            str(phone_number_id),
        )
        
        # Invalidate cache
        await invalidate_phone_numbers_cache(str(user.organization_id), str(phone_number_id))
    
    return None

