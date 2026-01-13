#!/usr/bin/env python3
"""
Voice Import Script

Fetches voice metadata from Cartesia and/or ElevenLabs APIs, downloads preview audio,
uploads to S3, and stores voice data in Supabase.

Usage:
    # Import Cartesia voices
    python scripts/import_voices.py --source cartesia --ids "id1,id2,id3"
    
    # Import ElevenLabs voices
    python scripts/import_voices.py --source elevenlabs --ids "id1,id2,id3"
    
    # Import from a file (one ID per line)
    python scripts/import_voices.py --source cartesia --file voice_ids.txt
    
    # Skip S3 upload (use original preview URLs - not recommended for Cartesia)
    python scripts/import_voices.py --source elevenlabs --ids "id1" --skip-s3

Environment Variables Required:
    - SUPABASE_URL: Your Supabase project URL
    - SUPABASE_SERVICE_ROLE_KEY: Service role key for admin access
    - CARTESIA_API_KEY: Cartesia API key (if importing Cartesia voices)
    - ELEVENLABS_API_KEY: ElevenLabs API key (if importing ElevenLabs voices)
    - AWS_ACCESS_KEY_ID: AWS access key for S3
    - AWS_SECRET_ACCESS_KEY: AWS secret key for S3
    - AWS_S3_BUCKET: S3 bucket name (default: xophie)
    - AWS_REGION: AWS region (default: us-east-1)
"""

import os
import sys
import argparse
import asyncio
import httpx
import boto3
from datetime import datetime
from typing import Optional
from botocore.exceptions import ClientError
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

# AWS Configuration
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_S3_BUCKET = os.getenv("AWS_S3_BUCKET", "xophie")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# API endpoints
CARTESIA_BASE_URL = "https://api.cartesia.ai"
CARTESIA_API_VERSION = "2025-04-16"
ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1"


def get_s3_client():
    """Get S3 client with configured credentials."""
    if not AWS_ACCESS_KEY_ID or not AWS_SECRET_ACCESS_KEY:
        return None
    
    return boto3.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        region_name=AWS_REGION,
    )


def upload_to_s3(s3_client, file_content: bytes, s3_key: str, content_type: str = "audio/mpeg") -> Optional[str]:
    """
    Upload file content to S3 and return public URL.
    
    Args:
        s3_client: Boto3 S3 client
        file_content: Binary content to upload
        s3_key: S3 object key (path)
        content_type: MIME type of the file
    
    Returns:
        Public S3 URL or None if upload failed
    """
    try:
        s3_client.put_object(
            Bucket=AWS_S3_BUCKET,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
        )
        
        # Build public URL
        if AWS_REGION == "us-east-1":
            public_url = f"https://{AWS_S3_BUCKET}.s3.amazonaws.com/{s3_key}"
        else:
            public_url = f"https://{AWS_S3_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{s3_key}"
        
        return public_url
        
    except ClientError as e:
        print(f"❌ S3 upload failed: {e}")
        return None


class VoiceImporter:
    """Handles fetching voices from APIs and storing in Supabase."""
    
    def __init__(self, skip_s3: bool = False):
        self.http_client: Optional[httpx.AsyncClient] = None
        self.s3_client = None if skip_s3 else get_s3_client()
        self.skip_s3 = skip_s3
    
    async def __aenter__(self):
        self.http_client = httpx.AsyncClient(timeout=60.0)  # Longer timeout for audio downloads
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.http_client:
            await self.http_client.aclose()
    
    async def download_audio(self, url: str, headers: Optional[dict] = None) -> Optional[bytes]:
        """Download audio file from URL."""
        try:
            response = await self.http_client.get(url, headers=headers, follow_redirects=True)
            if response.status_code == 200:
                return response.content
            else:
                print(f"   ⚠️  Failed to download audio: {response.status_code}")
                return None
        except Exception as e:
            print(f"   ⚠️  Error downloading audio: {e}")
            return None
    
    async def upload_preview_to_s3(self, source: str, external_id: str, preview_url: str, auth_headers: Optional[dict] = None) -> Optional[str]:
        """
        Download preview audio and upload to S3.
        
        Args:
            source: 'cartesia' or 'elevenlabs'
            external_id: The voice ID from the provider
            preview_url: Original preview URL to download from
            auth_headers: Optional auth headers for downloading (needed for Cartesia)
        
        Returns:
            Public S3 URL or None if failed
        """
        if self.skip_s3 or not self.s3_client:
            return None
        
        if not preview_url:
            return None
        
        print(f"   📥 Downloading preview audio...")
        audio_content = await self.download_audio(preview_url, headers=auth_headers)
        
        if not audio_content:
            return None
        
        # Determine file extension from content or URL
        file_ext = "mp3"  # Default to mp3
        if ".wav" in preview_url.lower():
            file_ext = "wav"
        elif ".ogg" in preview_url.lower():
            file_ext = "ogg"
        
        content_type_map = {
            "mp3": "audio/mpeg",
            "wav": "audio/wav",
            "ogg": "audio/ogg",
        }
        
        # S3 key: voices/{source}/{external_id}.{ext}
        s3_key = f"voices/{source}/{external_id}.{file_ext}"
        content_type = content_type_map.get(file_ext, "audio/mpeg")
        
        print(f"   📤 Uploading to S3: {s3_key}")
        public_url = upload_to_s3(self.s3_client, audio_content, s3_key, content_type)
        
        if public_url:
            print(f"   ✅ Uploaded: {public_url}")
        
        return public_url
    
    async def fetch_cartesia_voice(self, voice_id: str) -> Optional[dict]:
        """Fetch voice details from Cartesia API."""
        if not CARTESIA_API_KEY:
            print("❌ CARTESIA_API_KEY not set")
            return None
        
        url = f"{CARTESIA_BASE_URL}/voices/{voice_id}"
        headers = {
            "Authorization": f"Bearer {CARTESIA_API_KEY}",
            "Cartesia-Version": CARTESIA_API_VERSION,
        }
        params = {"expand[]": "preview_file_url"}
        
        try:
            response = await self.http_client.get(url, headers=headers, params=params)
            
            if response.status_code == 200:
                data = response.json()
                
                original_preview_url = data.get("preview_file_url")
                preview_url = original_preview_url
                
                # Upload preview to S3 (Cartesia requires auth to access previews)
                if original_preview_url and self.s3_client:
                    s3_url = await self.upload_preview_to_s3(
                        source="cartesia",
                        external_id=voice_id,
                        preview_url=original_preview_url,
                        auth_headers=headers,  # Cartesia requires auth
                    )
                    if s3_url:
                        preview_url = s3_url
                
                return {
                    "external_id": data.get("id"),
                    "source": "cartesia",
                    "name": data.get("name", "Unknown"),
                    "description": data.get("description"),
                    "preview_url": preview_url,
                    "language": data.get("language"),
                    "gender": data.get("gender"),
                    "labels": {},
                    "is_active": True,
                }
            else:
                print(f"❌ Failed to fetch Cartesia voice {voice_id}: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ Error fetching Cartesia voice {voice_id}: {e}")
            return None
    
    async def fetch_elevenlabs_voice(self, voice_id: str) -> Optional[dict]:
        """Fetch voice details from ElevenLabs API."""
        if not ELEVENLABS_API_KEY:
            print("❌ ELEVENLABS_API_KEY not set")
            return None
        
        url = f"{ELEVENLABS_BASE_URL}/voices/{voice_id}"
        headers = {
            "xi-api-key": ELEVENLABS_API_KEY,
        }
        
        try:
            response = await self.http_client.get(url, headers=headers)
            
            if response.status_code == 200:
                data = response.json()
                
                # Extract labels as dict
                labels = data.get("labels", {})
                
                # Try to extract gender from labels
                gender = labels.get("gender") or labels.get("Gender")
                
                # Try to extract language from labels or verified_languages
                language = None
                verified_langs = data.get("verified_languages", [])
                if verified_langs and len(verified_langs) > 0:
                    language = verified_langs[0].get("language")
                if not language:
                    language = labels.get("language") or labels.get("Language")
                
                # Build description from labels if no description
                description = data.get("description")
                if not description and labels:
                    # Create description from labels
                    label_parts = [f"{k}: {v}" for k, v in labels.items()]
                    description = ", ".join(label_parts) if label_parts else None
                
                original_preview_url = data.get("preview_url")
                preview_url = original_preview_url
                
                # Upload preview to S3 (ElevenLabs previews are public, no auth needed)
                if original_preview_url and self.s3_client:
                    s3_url = await self.upload_preview_to_s3(
                        source="elevenlabs",
                        external_id=voice_id,
                        preview_url=original_preview_url,
                        auth_headers=None,  # ElevenLabs previews are public
                    )
                    if s3_url:
                        preview_url = s3_url
                
                return {
                    "external_id": data.get("voice_id"),
                    "source": "elevenlabs",
                    "name": data.get("name", "Unknown"),
                    "description": description,
                    "preview_url": preview_url,
                    "language": language,
                    "gender": gender,
                    "labels": labels,
                    "is_active": True,
                }
            else:
                print(f"❌ Failed to fetch ElevenLabs voice {voice_id}: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"❌ Error fetching ElevenLabs voice {voice_id}: {e}")
            return None
    
    async def save_to_supabase(self, voice_data: dict) -> bool:
        """
        Save or update voice in Supabase.
        
        Uses upsert - if a voice with the same external_id and source exists,
        it will be updated. Otherwise, a new record is created.
        """
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            print("❌ SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY not set")
            return False
        
        # Supabase REST API endpoint with upsert
        # on_conflict specifies which columns to check for conflicts
        url = f"{SUPABASE_URL}/rest/v1/voices?on_conflict=external_id,source"
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",  # Upsert: update on conflict
        }
        
        # Add updated_at timestamp
        voice_data["updated_at"] = datetime.utcnow().isoformat()
        
        try:
            response = await self.http_client.post(url, headers=headers, json=voice_data)
            
            if response.status_code in (200, 201):
                print(f"✅ Saved voice: {voice_data['name']} ({voice_data['source']})")
                return True
            elif response.status_code == 409:
                # Conflict - try update instead
                print(f"   ℹ️  Voice exists, updating...")
                return await self.update_in_supabase(voice_data)
            else:
                print(f"❌ Failed to save voice {voice_data['name']}: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Error saving voice to Supabase: {e}")
            return False
    
    async def update_in_supabase(self, voice_data: dict) -> bool:
        """Update existing voice in Supabase by external_id and source."""
        external_id = voice_data["external_id"]
        source = voice_data["source"]
        
        url = f"{SUPABASE_URL}/rest/v1/voices?external_id=eq.{external_id}&source=eq.{source}"
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        
        try:
            response = await self.http_client.patch(url, headers=headers, json=voice_data)
            
            if response.status_code in (200, 204):
                print(f"✅ Updated voice: {voice_data['name']} ({voice_data['source']})")
                return True
            else:
                print(f"❌ Failed to update voice {voice_data['name']}: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Error updating voice in Supabase: {e}")
            return False
    
    async def import_voices(self, voice_ids: list[str], source: str) -> dict:
        """
        Import multiple voices from the specified source.
        
        Args:
            voice_ids: List of voice IDs to import
            source: 'cartesia' or 'elevenlabs'
        
        Returns:
            Dict with success/failure counts
        """
        results = {"success": 0, "failed": 0, "skipped": 0}
        
        fetch_func = (
            self.fetch_cartesia_voice if source == "cartesia" 
            else self.fetch_elevenlabs_voice
        )
        
        s3_status = "enabled" if self.s3_client else "disabled (--skip-s3 or missing credentials)"
        print(f"\n🎤 Importing {len(voice_ids)} voices from {source.upper()}...")
        print(f"📦 S3 upload: {s3_status}\n")
        
        for i, voice_id in enumerate(voice_ids, 1):
            voice_id = voice_id.strip()
            if not voice_id:
                results["skipped"] += 1
                continue
            
            print(f"[{i}/{len(voice_ids)}] 📥 Fetching voice: {voice_id}")
            voice_data = await fetch_func(voice_id)
            
            if voice_data:
                saved = await self.save_to_supabase(voice_data)
                if saved:
                    results["success"] += 1
                else:
                    results["failed"] += 1
            else:
                results["failed"] += 1
            
            # Small delay to avoid rate limiting
            await asyncio.sleep(0.3)
            print()  # Empty line between voices
        
        return results


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Import voices from Cartesia or ElevenLabs into Supabase",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Import Cartesia voices by IDs
  python scripts/import_voices.py --source cartesia --ids "abc123,def456,ghi789"
  
  # Import ElevenLabs voices by IDs
  python scripts/import_voices.py --source elevenlabs --ids "voice1,voice2"
  
  # Import from a file (one ID per line)
  python scripts/import_voices.py --source cartesia --file cartesia_voice_ids.txt
  
  # Skip S3 upload (use original preview URLs)
  python scripts/import_voices.py --source elevenlabs --ids "voice1" --skip-s3
        """
    )
    
    parser.add_argument(
        "--source",
        type=str,
        required=True,
        choices=["cartesia", "elevenlabs"],
        help="Voice provider source: 'cartesia' or 'elevenlabs'"
    )
    
    parser.add_argument(
        "--ids",
        type=str,
        help="Comma-separated list of voice IDs"
    )
    
    parser.add_argument(
        "--file",
        type=str,
        help="Path to file containing voice IDs (one per line)"
    )
    
    parser.add_argument(
        "--skip-s3",
        action="store_true",
        help="Skip S3 upload, use original preview URLs (not recommended for Cartesia)"
    )
    
    args = parser.parse_args()
    
    if not args.ids and not args.file:
        parser.error("Either --ids or --file must be provided")
    
    return args


async def main():
    """Main entry point."""
    args = parse_args()
    
    # Collect voice IDs
    voice_ids = []
    
    if args.ids:
        voice_ids.extend(args.ids.split(","))
    
    if args.file:
        try:
            with open(args.file, "r") as f:
                file_ids = [line.strip() for line in f if line.strip()]
                voice_ids.extend(file_ids)
        except FileNotFoundError:
            print(f"❌ File not found: {args.file}")
            sys.exit(1)
    
    # Remove duplicates while preserving order
    voice_ids = list(dict.fromkeys(voice_ids))
    
    if not voice_ids:
        print("❌ No voice IDs provided")
        sys.exit(1)
    
    # Validate environment
    if args.source == "cartesia" and not CARTESIA_API_KEY:
        print("❌ CARTESIA_API_KEY environment variable not set")
        sys.exit(1)
    
    if args.source == "elevenlabs" and not ELEVENLABS_API_KEY:
        print("❌ ELEVENLABS_API_KEY environment variable not set")
        sys.exit(1)
    
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        print("❌ SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set")
        sys.exit(1)
    
    # Warn if S3 not configured but not skipped
    if not args.skip_s3 and (not AWS_ACCESS_KEY_ID or not AWS_SECRET_ACCESS_KEY):
        print("⚠️  AWS credentials not set - S3 upload will be skipped")
        print("   Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY to enable S3 upload")
        print("   Or use --skip-s3 to suppress this warning\n")
    
    # Run import
    async with VoiceImporter(skip_s3=args.skip_s3) as importer:
        results = await importer.import_voices(voice_ids, args.source)
    
    # Print summary
    print("\n" + "=" * 50)
    print("📊 Import Summary")
    print("=" * 50)
    print(f"   ✅ Success: {results['success']}")
    print(f"   ❌ Failed:  {results['failed']}")
    print(f"   ⏭️  Skipped: {results['skipped']}")
    print("=" * 50)
    
    # Exit with error code if any failures
    if results["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
