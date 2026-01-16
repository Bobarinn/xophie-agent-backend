"""
Call summary generation using OpenAI.

This module provides functionality to generate concise, actionable summaries
from call transcripts. Summaries are designed for dental practitioners to
quickly understand the outcome and key details of patient calls.
"""
import json
import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime
from openai import AsyncOpenAI

from app.config import settings
from app.supabase.client import get_admin_scoped_client
from app.utils.cache import _cache, entity_cache_key, CACHE_TTL
from app.utils.websocket_manager import manager as ws_manager

logger = logging.getLogger(__name__)

# Cache TTL for summaries (10 minutes - summaries don't change once generated)
SUMMARY_CACHE_TTL = 600

# System prompt for summary generation
SUMMARY_SYSTEM_PROMPT = """You are a medical assistant summarizing dental office phone calls for the dentist or attending staff.

Your summaries should be:
1. **Outcome-first**: Start with the main result (e.g., "Patient scheduled for cleaning on Jan 15th at 2 PM")
2. **Concise**: Maximum 3-4 sentences
3. **Actionable**: Include any required follow-ups or preparations
4. **Clinically relevant**: Highlight any symptoms, concerns, or special needs mentioned

Format:
- Lead with the appointment/outcome
- Include patient concerns or complaints if mentioned
- Note any special instructions or preparations needed
- Flag urgent issues or cancellations

Example:
"John Smith scheduled a root canal for January 20th at 10:00 AM with Dr. Garcia. Patient reports persistent pain in upper left molar for 2 weeks. Allergic to penicillin - use alternative antibiotics. Patient requested morning appointments only due to work schedule."

Do NOT include:
- Greetings or pleasantries from the call
- Filler words or redundant information
- The agent's responses unless clinically relevant
"""


async def generate_call_summary(call_id: str) -> Tuple[bool, str, Optional[str]]:
    """
    Generate a summary for a call using OpenAI.
    
    This function:
    1. Checks for final_transcript_id first, then rough_transcript_id
    2. Fetches the transcript content
    3. Sends to OpenAI for summary generation
    4. Updates the call record with the summary
    5. Broadcasts WebSocket event
    6. Invalidates cache
    
    Args:
        call_id: The UUID of the call to summarize
    
    Returns:
        Tuple of (success: bool, message: str, summary: Optional[str])
    """
    if not settings.openai_api_key:
        logger.error("OpenAI API key not configured")
        return (False, "OpenAI API key not configured", None)
    
    async with get_admin_scoped_client() as client:
        # Step 1: Get call record
        calls = await client.select(
            "calls",
            filters={"call_id": call_id},
            limit=1,
        )
        
        if not calls:
            return (False, f"Call not found: {call_id}", None)
        
        call = calls[0]
        organization_id = str(call["organization_id"])
        final_transcript_id = call.get("final_transcript_id")
        rough_transcript_id = call.get("rough_transcript_id")
        
        # Step 2: Determine which transcript to use
        transcript_id = None
        transcript_type = None
        
        if final_transcript_id:
            transcript_id = final_transcript_id
            transcript_type = "final"
            logger.info(f"Using final transcript {transcript_id} for call {call_id}")
        elif rough_transcript_id:
            transcript_id = rough_transcript_id
            transcript_type = "rough"
            logger.info(f"Using rough transcript {transcript_id} for call {call_id}")
        else:
            return (
                False, 
                f"No transcript available for call {call_id}. Both final_transcript_id and rough_transcript_id are null.",
                None
            )
        
        # Step 3: Fetch transcript content
        transcripts = await client.select(
            "call_transcripts",
            filters={"transcript_id": str(transcript_id)},
            limit=1,
        )
        
        if not transcripts:
            return (False, f"Transcript not found: {transcript_id}", None)
        
        transcript = transcripts[0]
        transcript_content = transcript.get("content")
        
        if not transcript_content:
            return (False, f"Transcript {transcript_id} has no content", None)
        
        # Step 4: Extract text from transcript content
        transcript_text = _extract_transcript_text(transcript_content, transcript_type)
        
        if not transcript_text or len(transcript_text.strip()) < 20:
            return (False, f"Transcript content too short or empty", None)
        
        # Step 5: Generate summary using OpenAI
        try:
            summary = await _call_openai_for_summary(transcript_text)
            
            if not summary:
                return (False, "OpenAI returned empty summary", None)
            
            logger.info(f"Generated summary for call {call_id}: {summary[:100]}...")
            
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return (False, f"OpenAI API error: {str(e)}", None)
        
        # Step 6: Update call record with summary
        await client.update(
            "calls",
            {"call_id": call_id},
            {"summary": summary},
        )
        
        # Step 7: Create call event
        await client.insert(
            "call_events",
            {
                "call_id": call_id,
                "organization_id": organization_id,
                "event_type": "summary_generated",
                "payload": {
                    "transcript_type": transcript_type,
                    "transcript_id": str(transcript_id),
                    "summary_length": len(summary),
                },
            },
        )
        
        # Step 8: Invalidate cache
        cache_key = entity_cache_key("calls", organization_id, call_id)
        await _cache.delete(cache_key)
        await _cache.delete(entity_cache_key("calls", organization_id, suffix="list"))
        
        # Step 9: Broadcast WebSocket event
        await ws_manager.broadcast_event(
            organization_id=organization_id,
            event_type="call_summary_generated",
            data={
                "call_id": call_id,
                "summary": summary,
                "transcript_type": transcript_type,
                "generated_at": datetime.utcnow().isoformat(),
            },
            entity_type="call",
            entity_id=call_id,
        )
        
        logger.info(f"✅ Summary generated and saved for call {call_id}")
        
        return (True, "Summary generated successfully", summary)


def _extract_transcript_text(content: Any, transcript_type: str) -> str:
    """
    Extract plain text from transcript content.
    
    Handles different transcript formats:
    - Final (Deepgram): content.paragraphs.transcript or content.transcript
    - Rough (agent): list of {speaker, text, timestamp} objects
    """
    if not content:
        return ""
    
    # Handle string content
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            return content  # Already plain text
    
    # Final transcript from Deepgram
    if transcript_type == "final":
        # Try content.paragraphs.transcript (our stored format)
        if isinstance(content, dict):
            if "transcript" in content:
                return content["transcript"]
            if "paragraphs" in content:
                paragraphs = content["paragraphs"]
                if isinstance(paragraphs, dict) and "transcript" in paragraphs:
                    return paragraphs["transcript"]
                if isinstance(paragraphs, list):
                    # Build transcript from paragraphs
                    sentences = []
                    for para in paragraphs:
                        if isinstance(para, dict) and "sentences" in para:
                            for sent in para["sentences"]:
                                if isinstance(sent, dict) and "text" in sent:
                                    sentences.append(sent["text"])
                    return " ".join(sentences)
        return str(content)
    
    # Rough transcript from agent
    if transcript_type == "rough":
        if isinstance(content, list):
            lines = []
            for item in content:
                if isinstance(item, dict):
                    speaker = item.get("speaker", "unknown").upper()
                    text = item.get("text", "")
                    if text:
                        lines.append(f"{speaker}: {text}")
            return "\n".join(lines)
        return str(content)
    
    # Fallback
    return str(content) if content else ""


async def _call_openai_for_summary(transcript_text: str) -> str:
    """
    Call OpenAI API to generate a summary.
    
    Args:
        transcript_text: The full transcript text
    
    Returns:
        Generated summary string
    """
    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    
    # Truncate very long transcripts to avoid token limits
    max_chars = 12000  # Roughly ~3000 tokens
    if len(transcript_text) > max_chars:
        transcript_text = transcript_text[:max_chars] + "\n\n[Transcript truncated for summary generation]"
    
    response = await openai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": f"Please summarize this dental office phone call:\n\n{transcript_text}"},
        ],
        max_tokens=300,
        temperature=0.3,  # Lower temperature for more consistent summaries
    )
    
    summary = response.choices[0].message.content
    return summary.strip() if summary else ""


async def get_cached_summary(call_id: str, organization_id: str) -> Optional[str]:
    """
    Get cached summary for a call, or fetch from database.
    
    Args:
        call_id: The call UUID
        organization_id: The organization UUID
    
    Returns:
        Summary string or None
    """
    cache_key = entity_cache_key("call_summary", organization_id, call_id)
    
    # Check cache
    cached = await _cache.get(cache_key)
    if cached is not None:
        return cached
    
    # Fetch from database
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"call_id": call_id},
            select="summary",
            limit=1,
        )
        
        if calls and calls[0].get("summary"):
            summary = calls[0]["summary"]
            await _cache.set(cache_key, summary, SUMMARY_CACHE_TTL)
            return summary
    
    return None



