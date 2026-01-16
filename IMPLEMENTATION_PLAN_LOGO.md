# Logo Upload Implementation Plan

## Overview
Add logo upload functionality to organizations with:
- File upload to S3 with public-read ACL (no presigned URLs needed)
- Caching for organization data retrieval
- Support for GET and PATCH endpoints

## AWS Setup Required

### 1. S3 Bucket Configuration
Your existing bucket (`AWS_S3_BUCKET_UPLOAD`) can be used, OR you can use a separate bucket.

**Option A: Use existing bucket (Recommended)**
- Use the same bucket as knowledge base files
- Logos will be stored in `logos/` prefix (different from `knowledge-base/`)
- Grant public-read ACL only to `logos/*` objects

**Option B: Separate bucket**
- Create a new bucket specifically for logos
- Configure bucket policy for public read access to all objects

### 2. Required AWS Permissions
Your IAM user/role needs:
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

### 3. Bucket Policy (Optional but Recommended)
If you want to ensure logos are publicly readable, add this bucket policy:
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

**Note**: We'll use ACL='public-read' in code, so this policy is optional but provides an extra layer.

## Implementation Steps

1. ✅ Create migration to add `logo_url` column to organizations table
2. ✅ Add S3 function for uploading logos with public-read ACL
3. ✅ Update organization schemas to include logo_url
4. ✅ Update GET endpoint with caching
5. ✅ Update PATCH endpoint to handle file upload + JSON fields
6. ✅ Add cache invalidation on update

## File Structure
- Storage path: `logos/{organization_id}/logo.{ext}`
- Public URL format: `https://{bucket}.s3.{region}.amazonaws.com/logos/{organization_id}/logo.{ext}`
- Supported formats: PNG, JPG, JPEG, SVG, WEBP
- Max file size: 5MB (reasonable for logos)

## Caching Strategy
- Cache organization data by organization_id
- TTL: 10 minutes (org data changes less frequently than analytics)
- Invalidate cache on PATCH update
- Cache key: `get_organization:{organization_id}`



