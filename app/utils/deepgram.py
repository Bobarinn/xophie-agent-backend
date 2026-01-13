"""Deepgram API client for batch transcription."""
import httpx
from typing import Optional, Dict, Any
from app.config import settings
from app.supabase.client import get_admin_scoped_client


class DeepgramClient:
    """Client for Deepgram batch transcription API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or getattr(settings, "deepgram_api_key", None)
        if not self.api_key:
            raise ValueError("Deepgram API key is required")
        self.base_url = "https://api.deepgram.com/v1/listen"

    async def transcribe_url(
        self,
        audio_url: str,
        callback_url: Optional[str] = None,
        model: str = "nova-2",
        smart_format: bool = True,
        diarize: bool = True,
        punctuate: bool = True,
        utterances: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Submit audio URL to Deepgram for transcription.
        
        Args:
            audio_url: URL of the audio file to transcribe
            callback_url: Optional webhook URL to receive transcription results
            model: Deepgram model to use (default: nova-2)
            smart_format: Enable smart formatting
            diarize: Enable speaker diarization
            punctuate: Enable punctuation
            utterances: Return utterances with timestamps
            **kwargs: Additional Deepgram API parameters
        
        Returns:
            Dict with request_id (if callback) or transcription results
        """
        params = {
            "model": model,
            "smart_format": "true" if smart_format else "false",
            "diarize": "true" if diarize else "false",
            "punctuate": "true" if punctuate else "false",
            "utterances": "true" if utterances else "false",
        }
        
        if callback_url:
            # Deepgram requires the callback URL to be properly URL-encoded
            # httpx will automatically encode it
            params["callback"] = callback_url
            # callback_method is optional - Deepgram defaults to POST
            # Not including it to avoid "Invalid query string" errors

        # Add any additional parameters
        params.update(kwargs)

        headers = {
            "Authorization": f"Token {self.api_key}",  # Deepgram requires "Token " prefix
            "Content-Type": "application/json",
        }

        payload = {"url": audio_url}

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Log the actual request URL for debugging
            # httpx will automatically URL-encode the params
            request = client.build_request("POST", self.base_url, params=params, headers=headers, json=payload)
            print(f"🔍 Deepgram request URL: {request.url}")
            
            response = await client.post(
                self.base_url,
                headers=headers,
                params=params,
                json=payload,
            )

            if response.status_code != 200:
                error_msg = response.text or f"HTTP {response.status_code}"
                raise Exception(f"Deepgram API error: {error_msg}")

            return response.json()


async def transcribe_audio_url(
    audio_url: str,
    callback_url: Optional[str] = None,
    **kwargs,
) -> Dict[str, Any]:
    """
    Convenience function to transcribe an audio URL.
    
    Args:
        audio_url: URL of the audio file
        callback_url: Optional webhook URL for async transcription
        **kwargs: Additional Deepgram parameters
    
    Returns:
        Transcription results or request_id if callback is used
    """
    client = DeepgramClient()
    return await client.transcribe_url(audio_url, callback_url=callback_url, **kwargs)


async def submit_audio_for_transcription(
    audio_url: str,
    callback_url: str,
    call_id: str,
    model: str = "nova-3-medical",
) -> Dict[str, Any]:
    """
    Submit audio URL to Deepgram for batch transcription with callback.
    
    This is a high-level function designed for use in webhook handlers.
    It submits audio to Deepgram with medical model defaults and callback configuration.
    After successful submission, it saves the Deepgram request_id (transcript ID) to the calls table.
    
    Args:
        audio_url: URL of the audio file to transcribe (can be presigned S3 URL)
        callback_url: Webhook URL to receive transcription results
        call_id: UUID of the call record to update with deepgram_transcript_id
        model: Deepgram model to use (default: nova-3-medical)
    
    Returns:
        Dict containing request_id and response from Deepgram
    
    Raises:
        Exception: If Deepgram API call fails or database update fails
    """
    # Submit to Deepgram
    response = await transcribe_audio_url(
        audio_url=audio_url,
        callback_url=callback_url,
        model=model,
        smart_format=True,
        diarize=True,
        punctuate=True,
        utterances=True,
    )
    
    # Extract request_id (Deepgram transcript ID)
    request_id = response.get("request_id")
    
    # Save deepgram_transcript_id to calls table
    if request_id:
        async with get_admin_scoped_client() as client:
            await client.update(
                "calls",
                {"call_id": call_id},
                {"deepgram_transcript_id": request_id},
            )
    
    return response

