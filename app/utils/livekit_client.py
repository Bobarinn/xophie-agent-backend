"""LiveKit API client for managing SIP trunks and dispatch rules."""
import json
import logging
from typing import Dict, Any, Optional, List
from app.config import settings

logger = logging.getLogger(__name__)


async def get_livekit_api():
    """Get LiveKit API client instance."""
    from livekit import api
    
    if not settings.livekit_url or not settings.livekit_api_key or not settings.livekit_api_secret:
        raise ValueError("LiveKit credentials must be configured")
    
    # LiveKit URL should be HTTP/HTTPS (not WSS) for API calls
    livekit_url = settings.livekit_url.replace("wss://", "https://").replace("ws://", "http://")
    
    # Initialize LiveKit API client
    livekit_api = api.LiveKitAPI(
        url=livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )
    
    return livekit_api


async def create_inbound_trunk(phone_number: str) -> Dict[str, Any]:
    """
    Create an inbound trunk in LiveKit for a phone number.
    
    Args:
        phone_number: E.164 format phone number (e.g., +1234567890)
    
    Returns:
        Dict with sip_trunk_id and other details
    """
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        # Create trunk info
        trunk = api.SIPInboundTrunkInfo(
            name=f"Inbound trunk for {phone_number}",
            numbers=[phone_number],
        )
        
        # Create request
        request = api.CreateSIPInboundTrunkRequest(
            trunk=trunk
        )
        
        # Create trunk
        trunk_response = await livekit_api.sip.create_sip_inbound_trunk(request)
        
        logger.info(f"Created LiveKit inbound trunk: {trunk_response.sip_trunk_id}")
        
        return {
            "sip_trunk_id": trunk_response.sip_trunk_id,
            "name": trunk_response.name,
            "numbers": list(trunk_response.numbers),
        }
    except Exception as e:
        logger.error(f"Failed to create LiveKit inbound trunk: {str(e)}")
        raise Exception(f"Failed to create LiveKit inbound trunk: {str(e)}")
    finally:
        await livekit_api.aclose()


async def create_dispatch_rule(
    organization_id: str,
    agent_id: str,
    phone_number: str,
    trunk_ids: Optional[List[str]] = None,
    location_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Create a dispatch rule in LiveKit that routes calls to rooms with metadata and room config.
    
    The dispatch rule will create rooms with:
    - Room prefix: "CALL" (consistent with codebase requirements)
    - Room config: Contains agent configuration with metadata
    - Attributes and metadata: Contains organization_id, agent_id, and phone_number
    
    Args:
        organization_id: Organization UUID
        agent_id: Agent ID from database
        phone_number: Phone number this rule applies to
        trunk_ids: Optional list of trunk IDs to match (if None, matches all trunks)
    
    Returns:
        Dict with sip_dispatch_rule_id and other details
    """
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        # Room prefix must be "CALL" to match codebase requirements
        room_prefix = "CALL"
        
        # Create dispatch rule individual (creates new room for each caller)
        dispatch_rule_individual = api.SIPDispatchRuleIndividual(
            room_prefix=room_prefix,
        )
        
        # Create dispatch rule
        dispatch_rule = api.SIPDispatchRule(
            dispatch_rule_individual=dispatch_rule_individual,
        )
        
        # Prepare agent metadata (JSON string format)
        agent_metadata = json.dumps({
            "agent_id": agent_id,
            "organization_id": organization_id,
            "phone_number": phone_number,
            "location_id": location_id,
        })
        
        # Create room config with agents array
        # The agent_name should be a LiveKit agent identifier
        # Using "inbound-dental-agent" as the agent name
        agent_name = "inbound-dental-agent"
        
        # Create room config with agent dispatch configuration
        # RoomConfiguration.agents expects a list of RoomAgentDispatch objects
        room_config = api.RoomConfiguration(
            agents=[
                api.RoomAgentDispatch(
                    agent_name=agent_name,
                    metadata=agent_metadata,
                )
            ]
        )
        
        # Create dispatch rule info with metadata, attributes, and room config
        dispatch_rule_info = api.SIPDispatchRuleInfo(
            rule=dispatch_rule,
            name=f"Dispatch rule for {phone_number}",
            trunk_ids=trunk_ids or [],  # Empty list means match all trunks
            # Room config tells LiveKit which agent to use
            room_config=room_config,
            # Attributes are key-value pairs that will be set on SIP participants
            attributes={
                "organization_id": organization_id,
                "agent_id": agent_id,
                "phone_number": phone_number,
                "location_id": location_id,
            },
            # Metadata can also be used for room metadata (JSON string)
            metadata=json.dumps({
                "organization_id": organization_id,
                "agent_id": agent_id,
                "phone_number": phone_number,
                "location_id": location_id,
            }),
        )
        
        # Create request
        request = api.CreateSIPDispatchRuleRequest(
            dispatch_rule=dispatch_rule_info
        )
        
        # Create dispatch rule
        dispatch_rule_response = await livekit_api.sip.create_sip_dispatch_rule(request)
        
        logger.info(f"Created LiveKit dispatch rule: {dispatch_rule_response.sip_dispatch_rule_id}")
        
        return {
            "sip_dispatch_rule_id": dispatch_rule_response.sip_dispatch_rule_id,
            "name": dispatch_rule_response.name,
            "trunk_ids": list(dispatch_rule_response.trunk_ids) if dispatch_rule_response.trunk_ids else [],
        }
    except Exception as e:
        logger.error(f"Failed to create LiveKit dispatch rule: {str(e)}")
        raise Exception(f"Failed to create LiveKit dispatch rule: {str(e)}")
    finally:
        await livekit_api.aclose()


async def delete_inbound_trunk(sip_trunk_id: str) -> None:
    """
    Delete an inbound trunk from LiveKit.
    
    Args:
        sip_trunk_id: LiveKit inbound trunk ID
    """
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        request = api.DeleteSIPTrunkRequest(
            sip_trunk_id=sip_trunk_id
        )
        
        await livekit_api.sip.delete_sip_trunk(request)
        
        logger.info(f"Deleted LiveKit inbound trunk: {sip_trunk_id}")
    except Exception as e:
        logger.error(f"Failed to delete LiveKit inbound trunk {sip_trunk_id}: {str(e)}")
        raise Exception(f"Failed to delete LiveKit inbound trunk: {str(e)}")
    finally:
        await livekit_api.aclose()


async def delete_dispatch_rule(sip_dispatch_rule_id: str) -> None:
    """
    Delete a dispatch rule from LiveKit.
    
    Args:
        sip_dispatch_rule_id: LiveKit dispatch rule ID
    """
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        request = api.DeleteSIPDispatchRuleRequest(
            sip_dispatch_rule_id=sip_dispatch_rule_id
        )
        
        await livekit_api.sip.delete_sip_dispatch_rule(request)
        
        logger.info(f"Deleted LiveKit dispatch rule: {sip_dispatch_rule_id}")
    except Exception as e:
        logger.error(f"Failed to delete LiveKit dispatch rule {sip_dispatch_rule_id}: {str(e)}")
        raise Exception(f"Failed to delete LiveKit dispatch rule: {str(e)}")
    finally:
        await livekit_api.aclose()


async def list_inbound_trunks() -> List[Dict[str, Any]]:
    """List all inbound trunks in LiveKit."""
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        request = api.ListSIPInboundTrunkRequest()
        response = await livekit_api.sip.list_sip_inbound_trunk(request)
        
        trunks = []
        for trunk in response.items:
            trunks.append({
                "sip_trunk_id": trunk.sip_trunk_id,
                "name": trunk.name,
                "numbers": list(trunk.numbers),
            })
        
        return trunks
    except Exception as e:
        logger.error(f"Failed to list LiveKit inbound trunks: {str(e)}")
        raise Exception(f"Failed to list LiveKit inbound trunks: {str(e)}")
    finally:
        await livekit_api.aclose()


async def list_dispatch_rules() -> List[Dict[str, Any]]:
    """List all dispatch rules in LiveKit."""
    from livekit import api
    
    livekit_api = await get_livekit_api()
    
    try:
        request = api.ListSIPDispatchRuleRequest()
        response = await livekit_api.sip.list_sip_dispatch_rule(request)
        
        rules = []
        for rule in response.items:
            rules.append({
                "sip_dispatch_rule_id": rule.sip_dispatch_rule_id,
                "name": rule.name,
                "trunk_ids": list(rule.trunk_ids) if rule.trunk_ids else [],
            })
        
        return rules
    except Exception as e:
        logger.error(f"Failed to list LiveKit dispatch rules: {str(e)}")
        raise Exception(f"Failed to list LiveKit dispatch rules: {str(e)}")
    finally:
        await livekit_api.aclose()

