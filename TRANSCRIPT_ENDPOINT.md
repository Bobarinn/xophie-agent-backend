# Rough Transcript Endpoint

Endpoint for saving rough (real-time) transcripts from LiveKit agent calls.

**Note:** This endpoint is specifically for rough transcripts captured during the call. Final transcripts are processed separately via Deepgram batch transcription after the call ends.

## Endpoint

```
POST /calls/transcript/rough
```

## Authentication

Requires `X-API-Key` header with the agent API key (same key used for `/calls/create-from-agent`).

## Request

```bash
curl -X POST "http://localhost:8000/calls/transcript/rough" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-agent-api-key-here" \
  -d '{
    "room_name": "RM_xxx",
    "agent_id": "great-dental-agent",
    "organization_id": "org-uuid-here",
    "transcripts": [
      {
        "speaker": "user",
        "text": "Hi, I need an appointment",
        "timestamp": "2026-01-03T04:00:00.123456",
        "role": "user"
      },
      {
        "speaker": "agent",
        "text": "Hello! I would be happy to help.",
        "timestamp": "2026-01-03T04:00:01.456789",
        "role": "assistant"
      }
    ],
    "call_ended_at": "2026-01-03T04:05:00.123456",
    "total_turns": 2
  }'
```

## Response

```json
{
  "status": "success",
  "transcript_id": "uuid-here",
  "call_id": "uuid-here",
  "total_turns": 2
}
```

## Error Responses

- **401 Unauthorized**: Missing or invalid API key
- **404 Not Found**: Call not found for the given room_name
- **400 Bad Request**: Agent ID or organization ID mismatch

