# Logo Upload Setup Guide

## Overview

Organization logos can now be uploaded and stored in S3 with public-read ACL, making them accessible via public URLs without presigned URLs. Logos are cached on the backend to reduce server load.

## AWS Setup Required

### 1. IAM Permissions

Your IAM user/role needs the following permissions for the upload bucket:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:PutObjectAcl",
        "s3:GetObject",
        "s3:DeleteObject"
      ],
      "Resource": "arn:aws:s3:::your-bucket/logos/*"
    }
  ]
}
```

### 2. Bucket Policy (Optional but Recommended)

To ensure logos are publicly readable, add this bucket policy to your S3 bucket:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadLogos",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::your-bucket/logos/*"
    }
  ]
}
```

**Note**: We use ACL='public-read' in the code, so this policy is optional but provides an extra security layer.

### 3. Block Public Access Settings

If you're using the bucket policy above, you'll need to allow public access:
- Go to your S3 bucket → Permissions → Block public access
- Uncheck "Block all public access" OR
- Uncheck "Block public access to buckets and objects granted through new access control lists (ACLs)"

**Important**: This only affects the `logos/*` prefix. The rest of your bucket remains private.

## Database Migration

Run the migration to add the `logo_url` column:

```sql
-- Run in Supabase SQL Editor
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS logo_url TEXT;
```

Or use the migration file:
```bash
# Run migrations/add_logo_url_to_organizations.sql in Supabase SQL Editor
```

## Environment Variables

No new environment variables needed! Uses existing upload credentials:
- `AWS_ACCESS_KEY_ID_UPLOAD`
- `AWS_SECRET_ACCESS_KEY_UPLOAD`
- `AWS_S3_BUCKET_UPLOAD`
- `AWS_REGION_UPLOAD` (optional, defaults to us-east-1)

## API Usage

### GET /org

Returns organization data including `logo_url` (public URL). Cached for 10 minutes.

**Response:**
```json
{
  "organization_id": "uuid",
  "name": "Dental Clinic",
  "timezone": "America/New_York",
  "transfer_number": "+1234567890",
  "logo_url": "https://bucket.s3.region.amazonaws.com/logos/org-id/logo.png",
  "created_at": "2024-01-01T00:00:00Z"
}
```

### PATCH /org (with logo upload)

Update organization including logo upload. Uses `multipart/form-data`.

**Request (cURL):**
```bash
curl -X PATCH "http://localhost:8000/org" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "name=Updated Clinic Name" \
  -F "timezone=America/Los_Angeles" \
  -F "logo=@/path/to/logo.png"
```

**Request (JavaScript/TypeScript):**
```typescript
const formData = new FormData();
formData.append('name', 'Updated Clinic Name');
formData.append('timezone', 'America/Los_Angeles');
formData.append('logo', logoFile); // File object

const response = await fetch('/org', {
  method: 'PATCH',
  headers: {
    'Authorization': `Bearer ${token}`,
  },
  body: formData,
});
```

**Supported Logo Formats:**
- PNG, JPG, JPEG, SVG, WEBP, GIF
- Maximum file size: 5MB

**Notes:**
- Uploading a new logo automatically replaces the old one
- Old logo is deleted from S3 when a new one is uploaded
- To update other fields without changing logo, simply omit the `logo` field
- Cache is automatically invalidated when organization is updated

### Removing Logo

To remove a logo, you'll need to use a JSON-based update (future enhancement) or make a direct database update. For now, logos can only be replaced, not removed via the API.

## File Storage Structure

Logos are stored in S3 with the following structure:
```
logos/{organization_id}/logo.{ext}
```

Example:
```
logos/123e4567-e89b-12d3-a456-426614174000/logo.png
```

Public URL format:
- **us-east-1**: `https://bucket.s3.amazonaws.com/logos/org-id/logo.png`
- **Other regions**: `https://bucket.s3.region.amazonaws.com/logos/org-id/logo.png`

## Caching

- **GET /org**: Cached for 10 minutes (600 seconds)
- Cache key: `get_organization:{organization_id}`
- Cache is automatically invalidated on PATCH update
- Cache reduces database queries and improves response time

## Security Considerations

1. **Public Access**: Logos are publicly readable, so don't upload sensitive information
2. **File Validation**: Only image formats are accepted (PNG, JPG, SVG, WEBP, GIF)
3. **File Size Limit**: 5MB maximum to prevent abuse
4. **Organization Isolation**: Logos are stored per organization, isolated by path structure

## Troubleshooting

### Logo not displaying

1. Check S3 bucket policy allows public read access
2. Verify ACL='public-read' was set (check object properties in S3 console)
3. Check the URL format matches your region (us-east-1 uses different format)
4. Verify the bucket's Block Public Access settings

### Upload fails

1. Check IAM permissions include `s3:PutObjectAcl`
2. Verify AWS credentials are configured correctly
3. Check file size (max 5MB)
4. Verify file format is supported

### Cache not updating

- Cache automatically invalidates on PATCH update
- If cache seems stale, wait up to 10 minutes for expiration
- Check logs for cache invalidation messages
