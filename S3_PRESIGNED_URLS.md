# S3 Presigned URL Utility

Utility module for generating presigned URLs for private S3 objects.

## Overview

Presigned URLs provide temporary access to private S3 objects without making them publicly accessible. This is useful for:
- Giving Deepgram access to audio files for transcription
- Providing temporary access to other services
- Secure file sharing with expiration

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

This will install `boto3` for AWS S3 operations.

### 2. Configure AWS Credentials

Add to your `.env` file:

```bash
AWS_ACCESS_KEY_ID=your-access-key-id
AWS_SECRET_ACCESS_KEY=your-secret-access-key
AWS_REGION=us-east-1  # Optional, defaults to us-east-1
```

### 3. AWS IAM Permissions

**IMPORTANT:** Your AWS credentials need `s3:GetObject` permission. These credentials should be **different** from your LiveKit Egress credentials.

The LiveKit Egress credentials are used by LiveKit to upload files, but your backend needs separate credentials with read permissions to generate presigned URLs.

**Required IAM Policy:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject"
      ],
      "Resource": "arn:aws:s3:::your-bucket-name/*"
    }
  ]
}
```

**Common Issue:** If you see `AccessDenied` errors mentioning `livekit_egress` user, it means your `.env` file is using LiveKit Egress credentials instead of credentials with read permissions. See `AWS_S3_PERMISSIONS.md` for detailed setup instructions.

## Usage

### Basic Usage

```python
from app.utils.s3 import generate_presigned_url, convert_s3_to_url

# Generate presigned URL (expires in 15 minutes by default)
presigned_url = generate_presigned_url("s3://bucket-name/path/to/file.ogg")

# Or use the convenience function
url = convert_s3_to_url("s3://bucket-name/path/to/file.ogg", use_presigned=True)
```

### Custom Expiration

```python
from app.utils.s3 import generate_presigned_url

# Generate presigned URL that expires in 30 minutes (1800 seconds)
presigned_url = generate_presigned_url(
    "s3://bucket-name/path/to/file.ogg",
    expiration=1800
)
```

### Parse S3 URL

```python
from app.utils.s3 import parse_s3_url

bucket, key = parse_s3_url("s3://bucket-name/path/to/file.ogg")
# Returns: ("bucket-name", "path/to/file.ogg")
```

## Integration

The utility is automatically used in the `handle_egress_ended` webhook handler:

1. Egress uploads file to S3 as `s3://bucket/key`
2. Webhook receives the S3 location
3. Utility generates presigned URL (expires in 15 minutes)
4. Presigned URL is sent to Deepgram for transcription
5. Permanent S3 location is stored in database (not the presigned URL)
6. URL expires automatically after 15 minutes

## Security

- **Temporary Access**: Presigned URLs expire after 15 minutes (configurable)
- **Private by Default**: S3 objects remain private
- **No Public Access**: No need to make buckets public
- **Automatic Expiration**: No need to manually revoke access

## Functions

### `generate_presigned_url(s3_url, expiration=900, ...)`

Generates a presigned URL for an S3 object.

**Parameters:**
- `s3_url`: S3 URL in format `s3://bucket/key`
- `expiration`: Expiration time in seconds (default: 900 = 15 minutes)
- `aws_access_key_id`: Optional, defaults to `settings.aws_access_key_id`
- `aws_secret_access_key`: Optional, defaults to `settings.aws_secret_access_key`
- `aws_region`: Optional, defaults to `settings.aws_region`

**Returns:** Presigned HTTPS URL

**Raises:**
- `ValueError`: If S3 URL is invalid or credentials are missing
- `ClientError`: If AWS operation fails

### `convert_s3_to_url(s3_url, use_presigned=True)`

Converts S3 URL to HTTPS URL (presigned or public format).

**Parameters:**
- `s3_url`: S3 URL or existing HTTPS URL
- `use_presigned`: If True, generate presigned URL. If False, use public URL format.

**Returns:** HTTPS URL

### `parse_s3_url(s3_url)`

Parses S3 URL into bucket and key tuple.

**Parameters:**
- `s3_url`: S3 URL in format `s3://bucket/key`

**Returns:** Tuple of `(bucket, key)` or `None` if invalid

## Example: Using in Other Endpoints

```python
from app.utils.s3 import generate_presigned_url
from fastapi import HTTPException

@router.get("/audio/{call_id}/url")
async def get_audio_url(call_id: UUID):
    # Get call from database
    call = get_call(call_id)
    
    if not call.audio_recording_url:
        raise HTTPException(404, "No audio recording")
    
    # Generate presigned URL for temporary access
    try:
        presigned_url = generate_presigned_url(
            call.audio_recording_url,
            expiration=3600  # 1 hour
        )
        return {"url": presigned_url, "expires_in": 3600}
    except ValueError as e:
        raise HTTPException(500, f"Failed to generate URL: {e}")
```

