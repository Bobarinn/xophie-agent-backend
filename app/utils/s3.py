"""S3 utilities for generating presigned URLs and file storage."""
import logging
from typing import Optional
from urllib.parse import urlparse
import boto3
from botocore.exceptions import ClientError
from app.config import settings

logger = logging.getLogger(__name__)


def parse_s3_url(s3_url: str) -> tuple[str, str] | None:
    """
    Parse S3 URL into bucket and key.
    
    Supports multiple formats:
    - s3://bucket/key
    - https://bucket.s3.amazonaws.com/key
    - https://bucket.s3.region.amazonaws.com/key
    - https://s3.region.amazonaws.com/bucket/key
    - https://s3.amazonaws.com/bucket/key
    
    Args:
        s3_url: S3 URL in various formats
    
    Returns:
        Tuple of (bucket, key) or None if invalid
    """
    # Handle s3:// URLs
    if s3_url.startswith("s3://"):
        path = s3_url[5:]
        parts = path.split("/", 1)
        if len(parts) == 2:
            bucket, key = parts
            return (bucket, key)
        return None
    
    # Handle HTTPS URLs
    if s3_url.startswith("https://"):
        try:
            parsed = urlparse(s3_url)
            path = parsed.path.lstrip("/")
            
            # Format: https://bucket.s3.amazonaws.com/key
            # Format: https://bucket.s3.region.amazonaws.com/key
            if ".s3" in parsed.netloc and ".amazonaws.com" in parsed.netloc:
                # Extract bucket from hostname (before .s3)
                host_parts = parsed.netloc.split(".s3", 1)
                if len(host_parts) == 2 and path:
                    bucket = host_parts[0]
                    key = path
                    return (bucket, key)
            
            # Format: https://s3.region.amazonaws.com/bucket/key
            # Format: https://s3.amazonaws.com/bucket/key
            if parsed.netloc.startswith("s3") and ".amazonaws.com" in parsed.netloc:
                path_parts = path.split("/", 1)
                if len(path_parts) == 2:
                    bucket, key = path_parts
                    return (bucket, key)
        except Exception:
            return None
    
    return None


def generate_presigned_url(
    s3_url: str,
    expiration: int = 900,  # 15 minutes default
    aws_access_key_id: Optional[str] = None,
    aws_secret_access_key: Optional[str] = None,
    aws_region: Optional[str] = None,
) -> str:
    """
    Generate a presigned URL for an S3 object.
    
    This creates a temporary URL that allows access to a private S3 object
    without making it publicly accessible. Useful for giving temporary access
    to services like Deepgram for audio transcription.
    
    Supports multiple URL formats:
    - s3://bucket/key
    - https://bucket.s3.amazonaws.com/key
    
    Args:
        s3_url: S3 URL in various formats
        expiration: URL expiration time in seconds (default: 900 = 15 minutes)
        aws_access_key_id: AWS access key (defaults to settings)
        aws_secret_access_key: AWS secret key (defaults to settings)
        aws_region: AWS region (defaults to settings.aws_region)
    
    Returns:
        Presigned HTTPS URL
    
    Raises:
        ValueError: If S3 URL is invalid or AWS credentials are missing
        ClientError: If AWS operation fails
    """
    # Parse S3 URL (supports s3:// and https:// formats)
    parsed = parse_s3_url(s3_url)
    if not parsed:
        raise ValueError(f"Invalid S3 URL format: {s3_url}. Expected s3://bucket/key or https://bucket.s3.amazonaws.com/key")
    
    bucket, key = parsed
    
    # Use provided credentials or fall back to settings
    access_key = aws_access_key_id or settings.aws_access_key_id
    secret_key = aws_secret_access_key or settings.aws_secret_access_key
    region = aws_region or settings.aws_region
    
    if not access_key or not secret_key:
        raise ValueError(
            "AWS credentials not configured. Set AWS_ACCESS_KEY_ID and "
            "AWS_SECRET_ACCESS_KEY in environment variables."
        )
    
    # Create S3 client
    s3_client = boto3.client(
        "s3",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )
    
    try:
        # Generate presigned URL
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expiration,
        )
        return presigned_url
    except ClientError as e:
        raise ValueError(f"Failed to generate presigned URL for {s3_url}: {str(e)}")


def convert_s3_to_url(s3_url: str, use_presigned: bool = True) -> str:
    """
    Convert S3 URL to HTTPS URL (presigned or public).
    
    Supports multiple input formats:
    - s3://bucket/key
    - https://bucket.s3.amazonaws.com/key
    
    Args:
        s3_url: S3 URL in various formats
        use_presigned: If True, generate presigned URL. If False, use public URL format.
    
    Returns:
        HTTPS URL (presigned or public format)
    """
    # Try to parse as S3 URL (supports both s3:// and https:// formats)
    parsed = parse_s3_url(s3_url)
    
    if not parsed:
        # Not a valid S3 URL, return as-is (might be a different type of URL)
        return s3_url
    
    bucket, key = parsed
    
    if use_presigned:
        try:
            # Generate presigned URL using s3:// format for the function
            s3_format_url = f"s3://{bucket}/{key}"
            return generate_presigned_url(s3_format_url)
        except (ValueError, ClientError) as e:
            # Fall back to public URL format if presigned fails
            print(f"⚠️  Failed to generate presigned URL, falling back to public URL format: {e}")
    
    # Fallback to public URL format
    return f"https://{bucket}.s3.amazonaws.com/{key}"


def get_s3_client():
    """
    Get S3 client configured with unified AWS credentials.
    
    Returns:
        boto3 S3 client configured with AWS credentials
    
    Raises:
        ValueError: If AWS credentials or bucket are not configured
    """
    access_key = settings.aws_access_key_id
    secret_key = settings.aws_secret_access_key
    region = settings.aws_region or "us-east-1"
    
    if not access_key or not secret_key:
        raise ValueError(
            "AWS credentials not configured. Set AWS_ACCESS_KEY_ID and "
            "AWS_SECRET_ACCESS_KEY in environment variables."
        )
    
    if not settings.aws_s3_bucket:
        raise ValueError(
            "AWS S3 bucket not configured. Set AWS_S3_BUCKET in environment variables."
        )
    
    return boto3.client(
        "s3",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )


def upload_file_to_s3(
    file_content: bytes,
    file_name: str,
    organization_id: str,
    document_id: str,
    content_type: Optional[str] = None,
) -> str:
    """
    Upload a file to S3 bucket for knowledge base storage.
    
    Files are stored with the following path structure:
    knowledge-base/{organization_id}/{document_id}/{file_name}
    
    Args:
        file_content: File content as bytes
        file_name: Original filename
        organization_id: Organization UUID (for path organization)
        document_id: Document UUID (for path organization)
        content_type: MIME type of the file (e.g., 'application/pdf', 'text/plain')
                     If not provided, will be inferred from file extension
    
    Returns:
        S3 URL in format: s3://bucket/key
    
    Raises:
        ValueError: If AWS credentials, bucket, or required params are missing
        ClientError: If S3 upload fails
    """
    if not settings.aws_s3_bucket:
        raise ValueError(
            "AWS S3 bucket not configured. Set AWS_S3_BUCKET in environment variables."
        )
    
    # Determine content type if not provided
    if not content_type:
        file_ext = file_name.split('.')[-1].lower() if '.' in file_name else ''
        content_type_map = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'doc': 'application/msword',
            'txt': 'text/plain',
        }
        content_type = content_type_map.get(file_ext, 'application/octet-stream')
    
    # Generate S3 key (path)
    # Format: knowledge-base/{organization_id}/{document_id}/{sanitized_file_name}
    import re
    # Sanitize filename (remove special characters, keep only alphanumeric, dash, underscore, dot)
    sanitized_name = re.sub(r'[^a-zA-Z0-9._-]', '_', file_name)
    s3_key = f"knowledge-base/{organization_id}/{document_id}/{sanitized_name}"
    
    s3_client = get_s3_client()
    bucket = settings.aws_s3_bucket
    
    try:
        # Upload file to S3
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
            Metadata={
                'organization_id': organization_id,
                'document_id': document_id,
                'original_filename': file_name,
            }
        )
        
        s3_url = f"s3://{bucket}/{s3_key}"
        logger.info(f"✅ Uploaded file to S3: {s3_url}")
        return s3_url
        
    except ClientError as e:
        logger.error(f"Failed to upload file to S3: {str(e)}", exc_info=True)
        raise ValueError(f"Failed to upload file to S3: {str(e)}")


def delete_file_from_s3(s3_url: str) -> bool:
    """
    Delete a file from S3 bucket.
    
    Args:
        s3_url: S3 URL in format s3://bucket/key or https://bucket.s3.amazonaws.com/key
    
    Returns:
        True if deleted successfully, False if file not found or error occurred
    
    Raises:
        ValueError: If S3 URL is invalid or AWS credentials are missing
    """
    parsed = parse_s3_url(s3_url)
    if not parsed:
        logger.warning(f"Invalid S3 URL format: {s3_url}")
        return False
    
    bucket, key = parsed
    
    s3_client = get_s3_client()
    
    try:
        s3_client.delete_object(Bucket=bucket, Key=key)
        logger.info(f"✅ Deleted file from S3: s3://{bucket}/{key}")
        return True
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == 'NoSuchKey':
            logger.warning(f"File not found in S3: {s3_url}")
            return False
        logger.error(f"Failed to delete file from S3: {str(e)}", exc_info=True)
        return False


def generate_presigned_url_for_upload(
    s3_url: str,
    expiration: int = 3600,  # 1 hour default for downloads
) -> str:
    """
    Generate a presigned URL for downloading a knowledge base file.
    
    Args:
        s3_url: S3 URL in format s3://bucket/key or https://bucket.s3.amazonaws.com/key
        expiration: URL expiration time in seconds (default: 3600 = 1 hour)
    
    Returns:
        Presigned HTTPS URL for downloading the file
    
    Raises:
        ValueError: If S3 URL is invalid or AWS credentials are missing
    """
    parsed = parse_s3_url(s3_url)
    if not parsed:
        raise ValueError(f"Invalid S3 URL format: {s3_url}")
    
    bucket, key = parsed
    
    s3_client = get_s3_client()
    
    try:
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expiration,
        )
        return presigned_url
    except ClientError as e:
        raise ValueError(f"Failed to generate presigned URL for {s3_url}: {str(e)}")


def upload_logo_to_s3(
    file_content: bytes,
    organization_id: str,
    file_extension: str,
    content_type: Optional[str] = None,
) -> str:
    """
    Upload organization logo to S3.
    
    Logos are stored in the logos/ prefix and made publicly accessible via bucket policy
    (not ACL, as the bucket has ACLs disabled). This is appropriate for logos that should
    be viewable by all organization members.
    
    Files are stored with the following path structure:
    logos/{organization_id}/logo.{ext}
    
    Args:
        file_content: Logo file content as bytes
        organization_id: Organization UUID (for path organization)
        file_extension: File extension (e.g., 'png', 'jpg', 'svg') - will be lowercased
        content_type: MIME type of the file (e.g., 'image/png', 'image/jpeg')
                     If not provided, will be inferred from file extension
    
    Returns:
        Public HTTPS URL to the logo (format: https://bucket.s3.region.amazonaws.com/logos/org_id/logo.ext)
    
    Raises:
        ValueError: If AWS credentials, bucket, or required params are missing
        ClientError: If S3 upload fails
    """
    if not settings.aws_s3_bucket:
        raise ValueError(
            "AWS S3 bucket not configured. Set AWS_S3_BUCKET in environment variables."
        )
    
    # Normalize extension
    file_ext = file_extension.lower().lstrip('.')
    
    # Determine content type if not provided
    if not content_type:
        content_type_map = {
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'svg': 'image/svg+xml',
            'webp': 'image/webp',
            'gif': 'image/gif',
        }
        content_type = content_type_map.get(file_ext, 'image/png')
    
    # Generate S3 key (path)
    # Format: logos/{organization_id}/logo.{ext}
    s3_key = f"logos/{organization_id}/logo.{file_ext}"
    
    s3_client = get_s3_client()
    bucket = settings.aws_s3_bucket
    region = settings.aws_region or "us-east-1"
    
    try:
        # Upload file to S3 (public access is granted via bucket policy, not ACL)
        # The bucket policy makes logos/* publicly readable
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
            # Note: ACL is not used - bucket policy handles public access
            Metadata={
                'organization_id': organization_id,
                'type': 'logo',
            }
        )
        
        # Generate public URL
        # Format depends on region:
        # - us-east-1: https://bucket.s3.amazonaws.com/key
        # - Other regions: https://bucket.s3.region.amazonaws.com/key
        if region == "us-east-1":
            public_url = f"https://{bucket}.s3.amazonaws.com/{s3_key}"
        else:
            public_url = f"https://{bucket}.s3.{region}.amazonaws.com/{s3_key}"
        
        logger.info(f"✅ Uploaded logo to S3: {public_url}")
        return public_url
        
    except ClientError as e:
        logger.error(f"Failed to upload logo to S3: {str(e)}", exc_info=True)
        raise ValueError(f"Failed to upload logo to S3: {str(e)}")


def delete_logo_from_s3(logo_url: str) -> bool:
    """
    Delete organization logo from S3.
    
    Args:
        logo_url: Public URL or S3 URL of the logo
    
    Returns:
        True if deleted successfully, False if file not found or error occurred
    """
    parsed = parse_s3_url(logo_url)
    if not parsed:
        logger.warning(f"Invalid S3 URL format: {logo_url}")
        return False
    
    bucket, key = parsed
    
    s3_client = get_s3_client()
    
    try:
        s3_client.delete_object(Bucket=bucket, Key=key)
        logger.info(f"✅ Deleted logo from S3: s3://{bucket}/{key}")
        return True
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == 'NoSuchKey':
            logger.warning(f"Logo not found in S3: {logo_url}")
            return False
        logger.error(f"Failed to delete logo from S3: {str(e)}", exc_info=True)
        return False


def upload_avatar_to_s3(
    file_content: bytes,
    organization_id: str,
    user_id: str,
    file_extension: str,
    content_type: Optional[str] = None,
) -> str:
    """
    Upload user avatar to S3.
    
    Avatars are stored in the avatars/ prefix and made publicly accessible via bucket policy
    (not ACL, as the bucket has ACLs disabled). This allows avatars to be viewed by anyone
    with the URL, which is suitable for user profile pictures.
    
    Files are stored with the following path structure:
    avatars/{organization_id}/{user_id}/avatar.{ext}
    
    Args:
        file_content: Avatar file content as bytes
        organization_id: Organization UUID (for path organization)
        user_id: User UUID (for path organization)
        file_extension: File extension (e.g., 'png', 'jpg', 'svg') - will be lowercased
        content_type: MIME type of the file (e.g., 'image/png', 'image/jpeg')
                     If not provided, will be inferred from file extension
    
    Returns:
        Public HTTPS URL to the avatar (format: https://bucket.s3.region.amazonaws.com/avatars/org_id/user_id/avatar.ext)
    
    Raises:
        ValueError: If AWS credentials, bucket, or required params are missing
        ClientError: If S3 upload fails
    """
    if not settings.aws_s3_bucket:
        raise ValueError(
            "AWS S3 bucket not configured. Set AWS_S3_BUCKET in environment variables."
        )
    
    # Normalize extension
    file_ext = file_extension.lower().lstrip('.')
    
    # Determine content type if not provided
    if not content_type:
        content_type_map = {
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'svg': 'image/svg+xml',
            'webp': 'image/webp',
            'gif': 'image/gif',
        }
        content_type = content_type_map.get(file_ext, 'image/png')
    
    # Generate S3 key (path)
    # Format: avatars/{organization_id}/{user_id}/avatar.{ext}
    s3_key = f"avatars/{organization_id}/{user_id}/avatar.{file_ext}"
    
    s3_client = get_s3_client()
    bucket = settings.aws_s3_bucket
    region = settings.aws_region or "us-east-1"
    
    try:
        # Upload file to S3 (public access is granted via bucket policy, not ACL)
        # The bucket policy makes avatars/* publicly readable
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
            # Note: ACL is not used - bucket policy handles public access
            Metadata={
                'organization_id': organization_id,
                'user_id': user_id,
                'type': 'avatar',
            }
        )
        
        # Generate public URL
        # Format depends on region:
        # - us-east-1: https://bucket.s3.amazonaws.com/key
        # - Other regions: https://bucket.s3.region.amazonaws.com/key
        if region == "us-east-1":
            public_url = f"https://{bucket}.s3.amazonaws.com/{s3_key}"
        else:
            public_url = f"https://{bucket}.s3.{region}.amazonaws.com/{s3_key}"
        
        logger.info(f"✅ Uploaded avatar to S3: {public_url}")
        return public_url
        
    except ClientError as e:
        logger.error(f"Failed to upload avatar to S3: {str(e)}", exc_info=True)
        raise ValueError(f"Failed to upload avatar to S3: {str(e)}")


def delete_avatar_from_s3(avatar_url: str) -> bool:
    """
    Delete user avatar from S3.
    
    Args:
        avatar_url: Public URL or S3 URL of the avatar
    
    Returns:
        True if deleted successfully, False if file not found or error occurred
    """
    parsed = parse_s3_url(avatar_url)
    if not parsed:
        logger.warning(f"Invalid S3 URL format: {avatar_url}")
        return False
    
    bucket, key = parsed
    
    s3_client = get_s3_client()
    
    try:
        s3_client.delete_object(Bucket=bucket, Key=key)
        logger.info(f"✅ Deleted avatar from S3: s3://{bucket}/{key}")
        return True
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == 'NoSuchKey':
            logger.warning(f"Avatar not found in S3: {avatar_url}")
            return False
        logger.error(f"Failed to delete avatar from S3: {str(e)}", exc_info=True)
        return False

