# AWS S3 Permissions for Presigned URLs

## Issue

When generating presigned URLs for Deepgram transcription, you're getting an `AccessDenied` error:

```
User: arn:aws:iam::085122410756:user/livekit_egress is not authorized to perform: s3:GetObject
```

## Root Cause

The AWS credentials in your `.env` file (`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`) are associated with the `livekit_egress` IAM user, which only has permissions to **upload** files to S3 (for LiveKit Egress), but **not** to read them (required for presigned URLs).

## Solution

You need to create a separate IAM user (or use existing credentials) that has `s3:GetObject` permission on your S3 bucket, and use those credentials in your `.env` file.

### Step 1: Create IAM User with Read Permissions

1. Go to AWS IAM Console → Users → Create User
2. Name it something like `dental-backend-s3-reader`
3. **Attach a policy** with the following permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject"
      ],
      "Resource": "arn:aws:s3:::xophie/*"
    }
  ]
}
```

**Note:** Replace `xophie` with your actual bucket name.

### Step 2: Create Access Keys

1. Go to the user you just created
2. Click "Security credentials" tab
3. Click "Create access key"
4. Choose "Application running outside AWS" (or "Command Line Interface (CLI)")
5. **Save the Access Key ID and Secret Access Key** - you'll need these

### Step 3: Update .env File

Add/update these variables in your `.env` file:

```bash
# AWS S3 credentials for generating presigned URLs (needs s3:GetObject permission)
AWS_ACCESS_KEY_ID=AKIA...  # New access key from Step 2
AWS_SECRET_ACCESS_KEY=...  # New secret key from Step 2
AWS_REGION=us-east-2       # Your bucket's region (check the error - it shows us-east-2)
```

**Important:** These should be **different** from the LiveKit Egress credentials. The LiveKit Egress credentials are used by LiveKit to upload files, but you need separate credentials with read permissions for your backend to generate presigned URLs.

### Step 4: Restart Your Backend

After updating the `.env` file, restart your FastAPI backend:

```bash
# Stop the current server (Ctrl+C)
# Then restart
uvicorn app.main:app --reload
```

## Verification

After updating the credentials, you should see:

1. ✅ Presigned URLs are generated successfully
2. ✅ Presigned URLs work when pasted in browser (no Access Denied)
3. ✅ Deepgram API calls succeed (the "Invalid query string" error should go away once Deepgram can access the file)

## Alternative: Use IAM Role (Recommended for Production)

For production deployments (e.g., on EC2, ECS, Lambda), consider using IAM roles instead of access keys:

1. Create an IAM role with `s3:GetObject` permission
2. Attach the role to your compute instance/service
3. The AWS SDK will automatically use the role credentials (no need for access keys in `.env`)

## Security Best Practices

1. **Least Privilege**: Only grant `s3:GetObject` permission (not `s3:*` or `s3:PutObject`)
2. **Scope to Bucket**: Use `arn:aws:s3:::bucket-name/*` (not `arn:aws:s3:::*`)
3. **Rotate Keys**: Regularly rotate access keys
4. **Use Roles in Production**: Prefer IAM roles over access keys for production
5. **Separate Credentials**: Keep LiveKit Egress credentials separate from backend credentials

## Troubleshooting

### Still Getting Access Denied?

1. **Check Bucket Policy**: Ensure there's no bucket policy explicitly denying access
2. **Check Region**: Make sure `AWS_REGION` matches your bucket's region (error shows `us-east-2`)
3. **Verify Credentials**: Double-check that the access key ID and secret key are correct
4. **Check IAM Policy**: Ensure the policy is attached to the correct user

### How to Check Your Bucket's Region

```bash
aws s3api get-bucket-location --bucket xophie
```

Or check in the AWS S3 Console → Your bucket → Properties → AWS Region.


